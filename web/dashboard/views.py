"""ProxBox Django dashboard views.

Everything here is deliberately stateless.  The page reads:

* settings.yaml (through ``proxbox.settings.load_settings``),
* ``runtime/providers/proto-*.yaml`` (cached definitions, server/port),
* mihomo's controller API (live alive/delay history).

The refresh endpoint reuses the existing fetcher and health-check code.  It
runs in a background thread and exposes a tiny job-status endpoint so the
browser never blocks on a slow free-source download.
"""
from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import datetime

import yaml
from django.http import HttpRequest, HttpResponseNotAllowed, JsonResponse
from django.shortcuts import render
from django.views.decorators.csrf import ensure_csrf_cookie

from proxbox import __version__
from proxbox import fastest as fastest_policy
from proxbox import views as runtime_views
from proxbox.configgen import generate_configs
from proxbox.controller import Controller, ControllerError
from proxbox.fetcher import (
    count_provider,
    provider_file,
    rebuild_protocol_providers,
    refresh_sources,
)
from proxbox.paths import CONFIG_FILE, PROVIDERS_DIR
from proxbox.settings import (
    load_settings,
    normalize_protocol,
    protocol_provider_names,
    subscription_sources,
)

_JOB_LOCK = threading.Lock()
_JOBS: dict[str, dict] = {}
_JOB_ORDER: list[str] = []
_ACTIVE_JOB: str | None = None
_MAX_JOBS = 30
_LAST_PRUNE: dict | None = None
_LAST_DISCOVERY: dict | None = None


# --------------------------------------------------------------- helpers


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _controller(settings: dict) -> Controller:
    general = settings["general"]
    return Controller(
        general["controller_host"],
        general["controller_port"],
        general["controller_secret"],
    )


def _prune_status(settings: dict) -> dict:
    pr = settings.get("prune") or {}
    max_delay = int(pr.get("max_delay_ms") or 650)
    if max_delay <= 0 or max_delay > 650:
        max_delay = 650
    return {
        "enabled": bool(pr.get("enabled", True)),
        "after_refresh": bool(pr.get("after_refresh", True)),
        "after_run": bool(pr.get("after_run", True)),
        "after_test": bool(pr.get("after_test", True)),
        "min_failures": int(pr.get("min_failures") or 1),
        "max_delay_ms": max_delay,
        "max_remove_percent": int(pr.get("max_remove_percent") or 0),
        "last": _LAST_PRUNE,
        "endpoint": "/api/prune",
    }


def _discovery_status(settings: dict) -> dict:
    try:
        from proxbox import discovery

        data = discovery.status(settings)
    except Exception as exc:  # noqa: BLE001
        data = {"ok": False, "error": str(exc)}
    data["last"] = _LAST_DISCOVERY
    data["endpoint"] = "/api/discovery"
    return data


def _protocol_from_provider(provider: str) -> str:
    return provider[len("proto-") :] if provider.startswith("proto-") else provider


def _load_provider_defs(provider: str) -> dict[str, dict]:
    path = PROVIDERS_DIR / f"{provider}.yaml"
    if not path.exists():
        return {}
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 — a broken cache must not kill the UI
        return {}
    return {
        str(item["name"]): item
        for item in (data.get("proxies") or [])
        if isinstance(item, dict) and item.get("name")
    }


def _node_status(proxy: dict, delay: int) -> str:
    if bool(proxy.get("alive")) and delay > 0:
        return "alive"
    if proxy.get("alive") is False or (proxy.get("history") and delay <= 0):
        return "dead"
    return "unknown"


def _sort_key(item: dict) -> tuple:
    if item["alive"]:
        return (0, item["delay"] or 10**9, item["protocol"], item["name"].lower())
    if item["delay"] > 0:
        return (1, item["delay"], item["protocol"], item["name"].lower())
    if item["status"] == "dead":
        return (2, 10**9, item["protocol"], item["name"].lower())
    return (3, 10**9, item["protocol"], item["name"].lower())


def _protocol_task_index(settings: dict) -> dict[str, tuple[int, dict]]:
    out: dict[str, tuple[int, dict]] = {}
    for index, task in enumerate(settings["tasks"], 1):
        proto = str(task.get("protocol") or "").lower()
        if proto and task.get("kind") == "protocol":
            out.setdefault(proto, (index, task))
    return out


def _collect_servers(settings: dict):
    """Return (server rows, protocol summaries, controller/error flags)."""
    providers_order = protocol_provider_names(settings)
    protocol_names = [_protocol_from_provider(name) for name in providers_order]
    controller_ok = False
    error: str | None = None
    controller: Controller | None = None
    try:
        controller = _controller(settings)
        controller.providers()
        controller_ok = True
    except ControllerError as exc:
        error = str(exc)

    provider_map: dict[str, dict] = {}
    if controller_ok and controller is not None:
        try:
            provider_map = {
                str(item.get("name")): item
                for item in controller.providers()
                if item.get("name")
            }
        except ControllerError as exc:  # pragma: no cover - race with mihomo stop
            error = str(exc)
            controller_ok = False

    rows: list[dict] = []
    task_index = _protocol_task_index(settings)
    for provider in providers_order:
        proto = _protocol_from_provider(provider)
        task_id = task_index.get(proto, (None, {}))[0]
        defs = _load_provider_defs(provider)
        raw_nodes: list[dict] = []
        if controller_ok and controller is not None and provider in provider_map:
            try:
                raw_nodes = controller.provider_info(provider).get("proxies") or []
            except ControllerError:
                raw_nodes = [dict(item) for item in defs.values()]
        else:
            raw_nodes = [dict(item) for item in defs.values()]

        for proxy in raw_nodes:
            if not isinstance(proxy, dict) or not proxy.get("name"):
                continue
            name = str(proxy["name"])
            definition = defs.get(name) or {}
            delay, _stamp = runtime_views.latest_delay(proxy)
            status = _node_status(proxy, delay)
            rows.append(
                {
                    "name": name,
                    "protocol": proto,
                    "provider": provider,
                    "type": proxy.get("type") or definition.get("type") or "?",
                    "server": definition.get("server") or proxy.get("server") or "",
                    "port": definition.get("port") or proxy.get("port") or "",
                    "delay": int(delay or 0),
                    "alive": status == "alive",
                    "status": status,
                    "task_id": task_id,
                }
            )

    rows.sort(key=_sort_key)
    for rank, item in enumerate(rows, 1):
        item["rank"] = rank
        item["id"] = f"{item['protocol']}-{rank}"

    summaries: list[dict] = []
    for proto in protocol_names:
        items = [row for row in rows if row["protocol"] == proto]
        alive = [row for row in items if row["alive"]]
        fastest = min((row["delay"] for row in alive), default=0)
        index, task = task_index.get(proto, (None, {}))
        summaries.append(
            {
                "name": proto,
                "provider": f"proto-{proto}",
                "nodes": len(items),
                "alive": len(alive),
                "fastest": fastest,
                "task_id": index,
                "task_name": task.get("name") or "",
                "mixed_port": task.get("port") or "",
                "socks_port": task.get("socks_port") or "",
                "px": f"./px {index}" if index else "",
                "sx": f"./sx {index}" if index and task.get("socks_port") else "",
                "proxychains": (
                    f"proxychains4 -f runtime/proxychains/{task['name']}.conf <command>"
                    if task.get("name")
                    else ""
                ),
            }
        )
    return rows, summaries, controller_ok, error, controller


def _collect_tasks(settings: dict, controller: Controller | None) -> list[dict]:
    try:
        snapshot = runtime_views.write_snapshot(settings, controller)
    except Exception:  # noqa: BLE001 — the task table is still useful without ms
        snapshot = {"rows": [], "ok": False, "error": "snapshot unavailable"}
    tasks: list[dict] = []
    for row in snapshot.get("rows") or []:
        index = row.get("index")
        proto = row.get("protocol") or ""
        if not proto and row.get("layer"):
            proto = f"layer:{row['layer']}"
        proto = proto or "mixed"
        tasks.append(
            {
                "id": index,
                "name": row.get("name") or "",
                "protocol": proto,
                "kind": row.get("kind") or "task",
                "mixed_port": row.get("mixed_port") or "",
                "socks_port": row.get("socks_port") or "",
                "strategy": row.get("strategy") or "",
                "node": row.get("node") or "-",
                "delay": int(row.get("delay") or 0),
                "status": row.get("status") or "unknown",
                "px": f"./px {index}" if index else "",
                "sx": f"./sx {index}" if index and row.get("socks_port") else "",
                "proxychains": (
                    f"proxychains4 -f runtime/proxychains/{row.get('name')}.conf "
                    "<command>"
                    if row.get("name")
                    else ""
                ),
            }
        )
    tasks.sort(
        key=lambda item: (
            0 if item["status"] == "alive" else 1 if item["delay"] > 0 else 2,
            item["delay"] or 10**9,
            item["id"] if item["id"] is not None else 10**9,
        )
    )
    return tasks


def _truthy(value) -> bool:
    if isinstance(value, bool):
        return value
    return str(value or "").strip().lower() in ("1", "true", "yes", "on")


def _build_payload(
    protocol_filter: str = "all", limit: int = 0, include_dead: bool = False
) -> dict:
    settings = load_settings()
    rows, summaries, controller_ok, error, controller = _collect_servers(settings)
    tasks = _collect_tasks(settings, controller)

    matched = rows
    if protocol_filter not in ("", "all"):
        matched = [row for row in rows if row["protocol"] == protocol_filter]
    dead = [row for row in matched if row["status"] == "dead"]
    # Default web filter: hide dead servers unless explicitly requested.
    visible = matched if include_dead else [row for row in matched if row["status"] != "dead"]
    total_visible = len(visible)
    filtered = visible
    if limit > 0:
        filtered = filtered[:limit]
    return {
        "ok": True,
        "version": __version__,
        "generated": _now(),
        "controller": controller_ok,
        "error": error,
        "protocol": protocol_filter or "all",
        "protocols": summaries,
        "servers": filtered,
        "total_servers": total_visible,
        "all_servers": len(matched),
        "hidden_dead": 0 if include_dead else len(dead),
        "include_dead": include_dead,
        "tasks": tasks,
        "prune": _prune_status(settings),
        "discovery": _discovery_status(settings),
    }


# --------------------------------------------------------------- page/API


@ensure_csrf_cookie
def index(request: HttpRequest):
    error = None
    protocols: list[str] = []
    web = {"host": "0.0.0.0", "port": 8009}
    discovery_status: dict = {}
    try:
        settings = load_settings()
        protocols = [
            _protocol_from_provider(name)
            for name in protocol_provider_names(settings)
        ]
        web = settings.get("web") or web
        discovery_status = _discovery_status(settings)
    except Exception as exc:  # noqa: BLE001 — show the error inside the page
        error = str(exc)
    return render(
        request,
        "dashboard/index.html",
        {
            "version": __version__,
            "protocols": protocols,
            "web": web,
            "discovery": discovery_status,
            "error": error,
        },
    )


def api_servers(request: HttpRequest) -> JsonResponse:
    protocol = str(request.GET.get("protocol") or "all").strip().lower()
    try:
        limit = int(request.GET.get("limit") or 0)
    except (TypeError, ValueError):
        limit = 0
    include_dead = _truthy(request.GET.get("include_dead")) or _truthy(
        request.GET.get("show_dead")
    )
    try:
        payload = _build_payload(protocol, max(0, limit), include_dead=include_dead)
    except Exception as exc:  # noqa: BLE001
        return JsonResponse(
            {"ok": False, "error": str(exc), "servers": [], "protocols": [], "tasks": []},
            status=500,
        )
    return JsonResponse(payload, json_dumps_params={"ensure_ascii": False})


def healthz(request: HttpRequest) -> JsonResponse:
    try:
        settings = load_settings()
        return JsonResponse({"ok": True, "version": __version__, "web": settings["web"]})
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


# --------------------------------------------------------------- refresh jobs


def _job_snapshot(job: dict) -> dict:
    return {
        "id": job["id"],
        "protocol": job["protocol"],
        "status": job["status"],
        "started": job["started"],
        "finished": job.get("finished"),
        "steps": list(job.get("steps") or []),
        "result": job.get("result"),
        "error": job.get("error"),
    }


def _step(job: dict, message: str) -> None:
    with _JOB_LOCK:
        job["steps"].append({"time": _now(), "message": message})
        if len(job["steps"]) > 200:
            del job["steps"][:-200]


def _source_names_for_protocol(settings: dict, protocol: str) -> set[str] | None:
    """Return the sources that can contribute to ``protocol``.

    ``None`` means "refresh every source" (used for ``all`` and for derived
    protocols whose nodes can come from several wire types).
    """
    if protocol == "all":
        return None
    derived = {
        "quic": {"hysteria2", "tuic", "vless", "vmess"},
        "reality": {"vless"},
    }
    wanted = derived.get(protocol, {protocol})
    names: set[str] = set()
    for src in subscription_sources(settings):
        protos = {str(p).lower() for p in (src.get("protocols") or [])}
        if protos & wanted:
            names.add(src["name"])
            continue
        if protocol in (src.get("label"), src.get("default_protocol")):
            names.add(src["name"])
    return names or None


def _run_refresh(job_id: str, protocol: str) -> None:
    global _ACTIVE_JOB
    job = _JOBS.get(job_id)
    if not job:
        return
    try:
        settings = load_settings()
        providers_order = protocol_provider_names(settings)
        target_providers = (
            providers_order
            if protocol == "all"
            else [f"proto-{protocol}"]
        )
        only_names = _source_names_for_protocol(settings, protocol)
        _step(job, "loading settings.yaml")
        _step(
            job,
            f"refreshing free sources ({len(only_names) if only_names else 'all'} selected"
            f" for protocol {protocol})",
        )

        def report_source(result: dict) -> None:
            if result.get("ok"):
                _step(
                    job,
                    f"source {result.get('name')}: {int(result.get('nodes') or 0)} nodes",
                )
            else:
                _step(
                    job,
                    f"source {result.get('name')} failed: {result.get('error')}",
                )

        results = refresh_sources(
            settings, timeout=20, only_names=only_names, progress=report_source
        )
        good = [item for item in results if item.get("ok")]
        _step(
            job,
            f"sources: {len(good)}/{len(results)} ok, "
            f"{sum(int(item.get('nodes') or 0) for item in good)} nodes cached",
        )
        counts = rebuild_protocol_providers(settings)
        _step(job, "protocol providers rebuilt: " + ", ".join(
            f"{name}={count}" for name, count in counts.items()
        ))
        try:
            generate_configs()
            _step(job, "runtime config regenerated (new protocols/tasks are now loadable)")
        except Exception as exc:  # noqa: BLE001 — keep the cached providers usable
            _step(job, f"config regeneration skipped: {exc}")

        controller: Controller | None = None
        mihomo_ok = False
        updated: list[str] = []
        healthchecked: list[dict] = []
        prune_result: dict | None = None
        try:
            controller = _controller(settings)
            try:
                controller.reload_config(str(CONFIG_FILE))
                _step(job, "mihomo config reloaded from disk")
            except ControllerError as exc:
                _step(job, f"mihomo config reload skipped: {exc}")
            if protocol == "all":
                updated = controller.update_all_providers()
            else:
                provider = f"proto-{protocol}"
                controller.update_provider(provider)
                updated = [provider]
            mihomo_ok = True
            _step(job, "mihomo reloaded: " + ", ".join(updated))
        except ControllerError as exc:
            _step(job, f"mihomo not reachable, provider files only: {exc}")

        if controller is not None and mihomo_ok:
            for provider in target_providers:
                count = count_provider(provider_file(provider))
                if count <= 0:
                    continue
                _step(job, f"health-checking {provider} ({count} nodes) ...")
                started = time.monotonic()
                try:
                    controller.provider_healthcheck(provider, timeout=120)
                    healthchecked.append(
                        {
                            "provider": provider,
                            "nodes": count,
                            "seconds": round(time.monotonic() - started, 1),
                            "ok": True,
                        }
                    )
                except ControllerError as exc:
                    healthchecked.append(
                        {
                            "provider": provider,
                            "nodes": count,
                            "ok": False,
                            "error": str(exc),
                        }
                    )
                    _step(job, f"health-check failed for {provider}: {exc}")

            # Automatic dead/timed-out pruning after the refresh health-checks.
            global _LAST_PRUNE
            try:
                from proxbox.prune import run_prune, summary_text

                prune_result = run_prune(
                    settings,
                    controller,
                    trigger="refresh",
                    timeout=15,
                    write_artifacts=True,
                )
                _LAST_PRUNE = prune_result
                _step(job, summary_text(prune_result))
                if prune_result.get("ok") and prune_result.get("removed"):
                    for item in prune_result.get("sources") or []:
                        if item.get("removed"):
                            _step(
                                job,
                                f"pruned {item.get('removed')} dead node(s) from "
                                f"{item.get('name')} "
                                f"({item.get('before')} → {item.get('after')})",
                            )
            except Exception as exc:  # noqa: BLE001
                _step(job, f"auto-prune skipped: {exc}")

            if protocol == "all":
                try:
                    nodes = fastest_policy.collect_nodes(controller)
                    fastest_policy.write_fastest(
                        nodes, settings, limit=int(settings["fastest"]["top_n"])
                    )
                    _step(
                        job,
                        f"fastest ranking updated ({sum(1 for n in nodes if n['alive'])} alive)",
                    )
                except Exception as exc:  # noqa: BLE001
                    _step(job, f"fastest ranking skipped: {exc}")
                try:
                    runtime_views.write_snapshot(settings, controller)
                except Exception:  # noqa: BLE001
                    pass
                try:
                    stats = fastest_policy.maintain(
                        settings, controller, quiet=True, force_all=False, timeout=5
                    )
                    if stats.get("switches"):
                        _step(job, f"fastest policy switched {len(stats['switches'])} config(s)")
                except Exception as exc:  # noqa: BLE001
                    _step(job, f"fastest policy skipped: {exc}")
            else:
                _step(job, f"single-protocol refresh: {protocol} delays updated")

        result = {
            "sources": [
                {
                    "name": item.get("name"),
                    "ok": bool(item.get("ok")),
                    "nodes": int(item.get("nodes") or 0),
                    "error": item.get("error"),
                }
                for item in results
            ],
            "counts": counts,
            "updated_providers": updated,
            "healthchecked": healthchecked,
            "mihomo": mihomo_ok,
            "prune": prune_result,
        }
        with _JOB_LOCK:
            job["result"] = result
            job["status"] = "done"
            job["finished"] = _now()
        _step(job, "refresh complete")
    except Exception as exc:  # noqa: BLE001
        with _JOB_LOCK:
            job["status"] = "error"
            job["error"] = str(exc)
            job["finished"] = _now()
        _step(job, f"refresh failed: {exc}")
    finally:
        with _JOB_LOCK:
            if _ACTIVE_JOB == job_id:
                _ACTIVE_JOB = None


def api_refresh(request: HttpRequest) -> JsonResponse:
    global _ACTIVE_JOB
    if request.method != "POST":
        return HttpResponseNotAllowed(["POST"])
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        body = {}
    protocol = normalize_protocol(body.get("protocol") or "all")
    if not protocol:
        protocol = "all"
    try:
        settings = load_settings()
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
    valid = {"all"} | {
        _protocol_from_provider(name) for name in protocol_provider_names(settings)
    }
    if protocol not in valid:
        return JsonResponse(
            {"ok": False, "error": f"unknown protocol '{protocol}'", "protocols": sorted(valid)},
            status=400,
        )

    with _JOB_LOCK:
        if _ACTIVE_JOB and _JOBS.get(_ACTIVE_JOB, {}).get("status") == "running":
            return JsonResponse(
                {
                    "ok": False,
                    "error": "a refresh is already running",
                    "job": _job_snapshot(_JOBS[_ACTIVE_JOB]),
                },
                status=409,
            )
        job_id = uuid.uuid4().hex[:12]
        job = {
            "id": job_id,
            "protocol": protocol,
            "status": "running",
            "started": _now(),
            "finished": None,
            "steps": [],
            "result": None,
            "error": None,
        }
        _JOBS[job_id] = job
        _JOB_ORDER.append(job_id)
        while len(_JOB_ORDER) > _MAX_JOBS:
            old = _JOB_ORDER.pop(0)
            if old != _ACTIVE_JOB:
                _JOBS.pop(old, None)
        _ACTIVE_JOB = job_id

    threading.Thread(
        target=_run_refresh, args=(job_id, protocol), name=f"proxbox-refresh-{job_id}", daemon=True
    ).start()
    return JsonResponse({"ok": True, "job": _job_snapshot(job)})


def api_refresh_status(request: HttpRequest) -> JsonResponse:
    job_id = str(request.GET.get("job") or _ACTIVE_JOB or "")
    with _JOB_LOCK:
        job = _JOBS.get(job_id)
        if not job:
            return JsonResponse({"ok": False, "error": "job not found"}, status=404)
        return JsonResponse({"ok": True, "job": _job_snapshot(job)})


# ----------------------------------------------------------- prune / discovery


def api_prune(request: HttpRequest) -> JsonResponse:
    """GET: prune status.  POST {dry_run?, healthcheck?}: prune dead nodes now."""
    global _LAST_PRUNE
    try:
        settings = load_settings()
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
    if request.method == "GET":
        return JsonResponse(
            {"ok": True, "prune": _prune_status(settings)},
            json_dumps_params={"ensure_ascii": False},
        )
    if request.method != "POST":
        return HttpResponseNotAllowed(["GET", "POST"])
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        body = {}
    dry_run = bool(body.get("dry_run") or body.get("dryRun"))
    healthcheck = bool(body.get("healthcheck"))
    try:
        controller = _controller(settings)
    except Exception:  # noqa: BLE001
        controller = None
    from proxbox.prune import run_prune

    try:
        stats = run_prune(
            settings,
            controller,
            trigger="manual",
            dry_run=dry_run,
            healthcheck=healthcheck,
            timeout=None,
            respect_enabled=False,
        )
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
    if not dry_run:
        _LAST_PRUNE = stats
    return JsonResponse(
        {
            "ok": bool(stats.get("ok")),
            "prune": stats,
            "summary": _prune_status(settings),
        },
        json_dumps_params={"ensure_ascii": False},
    )


def api_discovery_status(request: HttpRequest) -> JsonResponse:
    """Cheap discovery configuration + local-tool availability (no network)."""
    try:
        settings = load_settings()
        return JsonResponse(
            {
                "ok": True,
                "discovery": _discovery_status(settings),
                "last": _LAST_DISCOVERY,
            },
            json_dumps_params={"ensure_ascii": False},
        )
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)


def api_discovery(request: HttpRequest) -> JsonResponse:
    """GET: status.  POST {apply?, max_ms?, limit?, kinds?}: discover free nodes."""
    global _LAST_DISCOVERY
    if request.method == "GET":
        return api_discovery_status(request)
    if request.method != "POST":
        return HttpResponseNotAllowed(["GET", "POST"])
    try:
        settings = load_settings()
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (ValueError, UnicodeDecodeError):
        body = {}
    apply = bool(body.get("apply", True))
    dry_run = bool(body.get("dry_run") or body.get("dryRun"))
    kinds = body.get("kinds")
    if isinstance(kinds, str):
        kinds = [k.strip() for k in kinds.split(",") if k.strip()]
    elif not isinstance(kinds, list):
        kinds = None
    from proxbox import discovery

    try:
        result = discovery.run_discovery(
            settings,
            max_ms=int(body["max_ms"]) if body.get("max_ms") is not None else None,
            limit=int(body["limit"]) if body.get("limit") is not None else None,
            timeout=float(body["timeout"]) if body.get("timeout") is not None else None,
            workers=int(body["workers"]) if body.get("workers") is not None else None,
            kinds=kinds,
        )
        if apply and not dry_run:
            try:
                result["applied"] = discovery.apply_discovery(result)
                try:
                    generate_configs()
                    result["config_regenerated"] = True
                except Exception as exc:  # noqa: BLE001
                    result["config_error"] = str(exc)
                try:
                    controller = _controller(settings)
                    controller.reload_config(str(CONFIG_FILE))
                    result["mihomo_reloaded"] = True
                except Exception:  # noqa: BLE001
                    result["mihomo_reloaded"] = False
            except Exception as exc:  # noqa: BLE001
                result["apply_error"] = str(exc)
    except Exception as exc:  # noqa: BLE001
        return JsonResponse({"ok": False, "error": str(exc)}, status=500)
    result["ok"] = not result.get("apply_error")
    _LAST_DISCOVERY = result
    try:
        settings = load_settings()
    except Exception:  # noqa: BLE001
        pass
    return JsonResponse(
        {
            **result,
            "discovery": _discovery_status(settings),
        },
        json_dumps_params={"ensure_ascii": False},
    )
