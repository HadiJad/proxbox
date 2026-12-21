"""Automatic dead/timed-out node pruning.

Free public nodes die all the time.  mihomo keeps a per-node health history
(``history`` entries with ``delay`` in ms; ``0`` means timeout/dead).  This
module turns that live history into persistent cleanup:

* nodes whose latest health check timed out (and have at least
  ``prune.min_failures`` failed entries) are removed from their source
  provider files under ``runtime/providers/<source>.yaml``;
* nodes whose latest measured latency is above the hard ``650ms`` ceiling
  (or a lower configured ``prune.max_delay_ms``) are removed as ``slow`` so
  they are never used by mihomo or fastest selection;
* untested nodes (no history yet) are preserved — only confirmed failures or
  over-limit measurements are removed;
* per-protocol providers are rebuilt, runtime configs regenerated, mihomo
  providers reloaded and ``fastest.*`` / ``configs.*`` refreshed;
* ``prune.max_remove_percent`` optionally caps how many nodes one source can
  lose in a single run (0 = no cap).

The same entry point is used by ``proxbox-cli prune``, the CLI update/test/
run hooks and the Django dashboard refresh/cleanup button.
"""
from __future__ import annotations

import copy
from pathlib import Path

import yaml

from . import views
from .controller import ControllerError
from .paths import FASTEST_TXT, FASTEST_YAML, PROVIDERS_DIR, ensure_dirs
from .settings import subscription_sources

TRIGGER_FLAGS = {
    "refresh": "after_refresh",
    "run": "after_run",
    "test": "after_test",
}

# Hard policy ceiling: no node slower than 650ms may ever be used, even if a
# user explicitly configures a larger/zero value.
HARD_MAX_DELAY_MS = 650


def _effective_max_delay(max_delay_ms) -> int:
    try:
        value = int(max_delay_ms)
    except (TypeError, ValueError):
        value = HARD_MAX_DELAY_MS
    if value <= 0 or value > HARD_MAX_DELAY_MS:
        return HARD_MAX_DELAY_MS
    return value


def _history(node: dict) -> list[dict]:
    raw = node.get("history") if isinstance(node, dict) else None
    if not isinstance(raw, list):
        return []
    return [entry for entry in raw if isinstance(entry, dict)]


def _delay(entry: dict) -> int:
    try:
        return int(entry.get("delay") or 0)
    except (TypeError, ValueError):
        return 0


def failure_count(node: dict) -> int:
    """Number of timed-out (delay <= 0) entries in a node health history."""
    return sum(1 for entry in _history(node) if _delay(entry) <= 0)


def latest_history_delay(node: dict) -> int:
    entries = _history(node)
    if not entries:
        return -1
    return _delay(entries[-1])


def node_issue(
    node: dict,
    min_failures: int = 1,
    *,
    max_delay_ms: int = HARD_MAX_DELAY_MS,
) -> str | None:
    """Return ``"timeout"``, ``"slow"`` or ``None`` for a node.

    * A node with no history is untested and preserved.
    * A latest positive measurement above ``max_delay_ms`` is ``slow``
      (even if mihomo still marks it alive); the hard maximum is 650ms.
    * A newest timeout counts as dead when enough failed history exists and
      the node is not marked alive.
    * A successful newer measurement protects the node from stale failures.
    """
    if not isinstance(node, dict):
        return None
    entries = _history(node)
    if not entries:
        return None
    limit = _effective_max_delay(max_delay_ms)
    latest = _delay(entries[-1])
    if latest > 0:
        if latest > limit:
            return "slow"
        return None
    if node.get("alive") is True:
        return None
    required = max(1, int(min_failures or 1))
    if failure_count(node) >= required:
        return "timeout"
    return None


def is_dead(
    node: dict,
    min_failures: int = 1,
    *,
    max_delay_ms: int = HARD_MAX_DELAY_MS,
) -> bool:
    """True for a confirmed dead/timed-out node or one above the hard ms cap."""
    return node_issue(node, min_failures, max_delay_ms=max_delay_ms) is not None


def _credential(proxy: dict) -> str:
    for key in ("uuid", "password", "username"):
        value = str(proxy.get(key) or "").strip()
        if value:
            return value
    return ""


def _endpoint_key(proxy: dict) -> tuple:
    try:
        port = int(proxy.get("port") or 0)
    except (TypeError, ValueError):
        port = 0
    return (
        str(proxy.get("type") or "").strip().lower(),
        str(proxy.get("server") or "").strip().lower(),
        port,
        _credential(proxy),
    )


def _named_key(proxy: dict) -> tuple:
    return (str(proxy.get("name") or "").strip(),) + _endpoint_key(proxy)


def collect_dead(
    settings: dict,
    controller=None,
    *,
    min_failures: int | None = None,
    max_delay_ms: int | None = None,
) -> list[dict]:
    """Inspect every mihomo provider and return dead/slow (over-650ms) nodes."""
    prune_cfg = settings.get("prune") or {}
    if min_failures is None:
        min_failures = int(prune_cfg.get("min_failures") or 1)
    if max_delay_ms is None:
        max_delay_ms = prune_cfg.get("max_delay_ms", HARD_MAX_DELAY_MS)
    max_delay_ms = _effective_max_delay(max_delay_ms)
    if controller is None:
        from .fastest import controller_from_settings

        controller = controller_from_settings(settings)

    dead: list[dict] = []
    seen: set[tuple] = set()
    try:
        providers = controller.providers()
    except ControllerError:
        raise
    for prov in providers:
        name = str(prov.get("name") or "")
        if not name or name == "default":
            continue
        try:
            info = controller.provider_info(name)
        except ControllerError:
            continue
        for proxy in info.get("proxies") or []:
            if not isinstance(proxy, dict) or not proxy.get("name"):
                continue
            reason = node_issue(proxy, min_failures, max_delay_ms=max_delay_ms)
            if reason is None:
                continue
            key = (name, _named_key(proxy))
            if key in seen:
                continue
            seen.add(key)
            dead.append(
                {
                    "provider": name,
                    "name": str(proxy.get("name") or ""),
                    "type": str(proxy.get("type") or ""),
                    "server": str(proxy.get("server") or ""),
                    "port": int(proxy.get("port") or 0),
                    "failures": failure_count(proxy),
                    "delay_ms": max(0, latest_history_delay(proxy)),
                    "reason": reason,
                    "endpoint": _endpoint_key(proxy),
                    "named": _named_key(proxy),
                }
            )
    return dead


def _matches_dead(proxy: dict, dead_endpoints: set[tuple], dead_named: set[tuple]) -> bool:
    if not isinstance(proxy, dict):
        return False
    if _named_key(proxy) in dead_named:
        return True
    return _endpoint_key(proxy) in dead_endpoints


def _load_provider(path: Path) -> list[dict] | None:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001 — broken cache is left untouched
        return None
    proxies = data.get("proxies") if isinstance(data, dict) else None
    if not isinstance(proxies, list):
        return None
    return proxies


def run_prune(
    settings: dict,
    controller=None,
    *,
    settings_path=None,
    trigger: str = "manual",
    dry_run: bool = False,
    healthcheck: bool = False,
    reload: bool = True,
    write_artifacts: bool = True,
    timeout: int | None = None,
    respect_enabled: bool = True,
) -> dict:
    """Detect dead nodes, remove them from source caches and reload.

    ``trigger`` is one of ``manual``, ``refresh``, ``run`` or ``test``.  The
    automatic triggers honour ``prune.enabled`` and the matching
    ``prune.after_*`` flag; an explicit ``prune`` command (``manual``) always
    runs unless ``respect_enabled`` is true and pruning is disabled.

    Returns a JSON-friendly stats dict; controller failures are reported in
    ``{"ok": False, "error": ...}`` instead of raising so callers (dashboard,
    test hooks) can continue cleanly.
    """
    prune_cfg = settings.get("prune") or {}
    max_delay_ms = _effective_max_delay(
        prune_cfg.get("max_delay_ms", HARD_MAX_DELAY_MS)
    )
    base = {
        "ok": True,
        "trigger": trigger,
        "dry_run": bool(dry_run),
        "dead_detected": 0,
        "slow_detected": 0,
        "max_delay_ms": max_delay_ms,
        "removed": 0,
        "sources": [],
        "counts": {},
        "reloaded": False,
        "artifacts": {"txt": str(FASTEST_TXT), "yaml": str(FASTEST_YAML)},
        "healthcheck": {"ran": False, "providers": [], "errors": []},
    }
    if respect_enabled and not bool(prune_cfg.get("enabled", True)):
        base["skipped"] = "prune.enabled is false"
        return base
    flag = TRIGGER_FLAGS.get(str(trigger or "").lower())
    if flag and not bool(prune_cfg.get(flag, True)):
        base["skipped"] = f"prune.{flag} is false"
        return base

    if controller is None:
        try:
            from .fastest import controller_from_settings

            controller = controller_from_settings(settings)
        except Exception as exc:  # noqa: BLE001
            base.update({"ok": False, "error": str(exc)})
            return base

    if healthcheck:
        base["healthcheck"]["ran"] = True
        want_timeout = int(
            timeout
            if timeout is not None
            else prune_cfg.get("healthcheck_timeout", 60)
        )
        for src in subscription_sources(settings):
            path = PROVIDERS_DIR / f"{src['name']}.yaml"
            if not path.is_file():
                continue
            base["healthcheck"]["providers"].append(src["name"])
            try:
                controller.provider_healthcheck(src["name"], timeout=want_timeout)
            except ControllerError as exc:
                base["healthcheck"]["errors"].append(
                    {"provider": src["name"], "error": str(exc)}
                )
            except Exception as exc:  # noqa: BLE001
                base["healthcheck"]["errors"].append(
                    {"provider": src["name"], "error": str(exc)}
                )

    try:
        dead = collect_dead(
            settings,
            controller,
            min_failures=int(prune_cfg.get("min_failures") or 1),
            max_delay_ms=max_delay_ms,
        )
    except Exception as exc:  # noqa: BLE001
        base.update({"ok": False, "error": str(exc)})
        return base

    base["dead_detected"] = len(dead)
    base["slow_detected"] = sum(1 for item in dead if item.get("reason") == "slow")
    base["dead"] = [
        {
            "provider": item["provider"],
            "name": item["name"],
            "type": item["type"],
            "server": item["server"],
            "port": item["port"],
            "failures": item["failures"],
            "delay_ms": item.get("delay_ms", 0),
            "reason": item["reason"],
        }
        for item in dead[:200]
    ]
    if not dead:
        return base

    dead_endpoints = {item["endpoint"] for item in dead}
    dead_named = {item["named"] for item in dead}
    max_pct = int(prune_cfg.get("max_remove_percent") or 0)

    changed_files: list[tuple[str, Path, list[dict]]] = []
    for src in subscription_sources(settings):
        path = PROVIDERS_DIR / f"{src['name']}.yaml"
        if not path.is_file():
            continue
        proxies = _load_provider(path)
        if not proxies:
            continue
        total = len(proxies)
        candidate_idx = [
            index
            for index, proxy in enumerate(proxies)
            if _matches_dead(proxy, dead_endpoints, dead_named)
        ]
        if not candidate_idx:
            continue
        capped = False
        if max_pct > 0:
            allowed = max(0, (total * max_pct) // 100)
            if len(candidate_idx) > allowed:
                candidate_idx = candidate_idx[:allowed]
                capped = True
        if not candidate_idx:
            base["sources"].append(
                {
                    "name": src["name"],
                    "before": total,
                    "after": total,
                    "removed": 0,
                    "capped": capped,
                    "nodes": [],
                }
            )
            continue
        remove = set(candidate_idx)
        removed_nodes = [
            {
                "name": str(proxies[index].get("name") or ""),
                "server": str(proxies[index].get("server") or ""),
                "port": int(proxies[index].get("port") or 0),
                "type": str(proxies[index].get("type") or ""),
            }
            for index in candidate_idx
            if isinstance(proxies[index], dict)
        ]
        kept = [proxy for index, proxy in enumerate(proxies) if index not in remove]
        changed_files.append((src["name"], path, kept))
        base["sources"].append(
            {
                "name": src["name"],
                "before": total,
                "after": len(kept),
                "removed": len(proxies) - len(kept),
                "capped": capped,
                "nodes": removed_nodes[:50],
            }
        )

    base["removed"] = sum(item["removed"] for item in base["sources"])
    if dry_run or not changed_files:
        base["artifacts"]["skipped"] = True
        return base

    ensure_dirs()
    from .fetcher import rebuild_protocol_providers, write_provider_file

    for _name, _path, kept in changed_files:
        write_provider_file(_path.stem, kept)

    try:
        base["counts"] = rebuild_protocol_providers(settings)
    except Exception as exc:  # noqa: BLE001
        base.setdefault("errors", []).append(f"provider rebuild: {exc}")

    config_written: list[str] = []
    try:
        from .configgen import generate_configs

        config_written = generate_configs(settings_path) or []
    except Exception as exc:  # noqa: BLE001
        base.setdefault("errors", []).append(f"config regeneration: {exc}")
    base["config_written"] = config_written

    if reload:
        try:
            names = controller.update_all_providers()
            base["reloaded"] = True
            base["reloaded_providers"] = names
            # Regenerated runtime/config.yaml may contain new/deleted
            # listeners; a best-effort config reload applies both.
            try:
                from .paths import CONFIG_FILE

                controller.reload_config(str(CONFIG_FILE))
                base["config_reloaded"] = True
            except Exception:  # noqa: BLE001 — provider reload is already applied
                base["config_reloaded"] = False
        except Exception:
            try:
                from .paths import CONFIG_FILE

                controller.reload_config(str(CONFIG_FILE))
                base["reloaded"] = True
                base["config_reloaded"] = True
            except Exception as exc:  # noqa: BLE001
                base["reloaded"] = False
                base.setdefault("errors", []).append(f"mihomo reload: {exc}")

    if write_artifacts:
        try:
            from . import fastest as fastest_policy

            nodes = fastest_policy.collect_nodes(controller)
            fastest_policy.write_fastest(
                nodes,
                settings,
                limit=int((settings.get("fastest") or {}).get("top_n", 15)),
            )
            base["alive"] = sum(1 for node in nodes if node.get("alive"))
        except Exception as exc:  # noqa: BLE001
            base.setdefault("errors", []).append(f"fastest artifacts: {exc}")
        try:
            views.write_snapshot(settings, controller)
        except Exception as exc:  # noqa: BLE001
            base.setdefault("errors", []).append(f"snapshot: {exc}")

    return base


def summary_text(stats: dict) -> str:
    """One-line human summary for CLI/status output."""
    if not stats.get("ok"):
        return f"prune failed: {stats.get('error') or 'unknown error'}"
    if stats.get("skipped"):
        return f"prune skipped ({stats['skipped']})"
    removed = int(stats.get("removed") or 0)
    dead = int(stats.get("dead_detected") or 0)
    if stats.get("dry_run"):
        return (
            f"prune dry-run: {dead} dead/slow (>{stats.get('max_delay_ms', 650)}ms) detected, "
            f"{removed} would be removed from "
            f"{len([s for s in stats.get('sources') or [] if s.get('removed')])} source(s)"
        )
    if removed:
        sources = ", ".join(
            f"{item['name']}=-{item['removed']}"
            for item in stats.get("sources") or []
            if item.get("removed")
        )
        return (
            f"prune removed {removed} dead/slow (>{stats.get('max_delay_ms', 650)}ms) "
            f"node(s): {sources}"
        )
    return (
        f"prune: {dead} dead/slow (>{stats.get('max_delay_ms', 650)}ms) detected, "
        "nothing removed from cached sources"
    )
