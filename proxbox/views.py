"""Shared runtime views: every task's config + its live latency in milliseconds.

The CLI (`configs`, `status`, `list`, `sources`), the fastest-server watchdog
and the generated `px -l` / `sx -l` screens all use this module, so the
"current node + ms" numbers are identical everywhere.

`runtime/configs.tsv` and `runtime/configs.json` are refreshed whenever the CLI
has a live controller connection. They are a *cache*: if mihomo is stopped the
view still works and prints `ms n/a` instead of failing.
"""
from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path

from .controller import Controller, ControllerError
from .paths import CONFIGS_JSON, CONFIGS_TSV, PROXYCHAINS_DIR

STATUS_ALIVE = "alive"
STATUS_DEAD = "dead"
STATUS_UNKNOWN = "unknown"


def latest_delay(node: dict) -> tuple[int, str | None]:
    """Return (newest positive delay in ms, its timestamp) from a proxy dict."""
    for entry in reversed(node.get("history") or []):
        try:
            delay = int(entry.get("delay") or 0)
        except (TypeError, ValueError):
            delay = 0
        if delay > 0:
            return delay, entry.get("time")
    return 0, None


def controller_from_settings(s: dict) -> Controller:
    g = s["general"]
    return Controller(g["controller_host"], g["controller_port"], g["controller_secret"])


def snapshot(s: dict, c: Controller | None = None) -> dict:
    """Return ``{"ok": bool, "error": str|None, "rows": [...]}``.

    Each row is one task with its generated config path and the live node:
    ``index, name, mixed_port, socks_port, strategy, filter, config,
    node, delay, alive, node_count``.
    """
    c = c or controller_from_settings(s)
    try:
        proxies = c.proxies().get("proxies") or {}
        error = None
    except ControllerError as exc:
        proxies = {}
        error = str(exc)

    # mihomo's /proxies endpoint only lists groups + built-ins. Provider nodes
    # (with their latency history) live under /providers/proxies/<name>.
    # Keep a per-provider map so a chained task ("...-via-tor") reports the
    # latency measured through its own chain, not the direct node's latency.
    provider_nodes: dict[str, dict[str, dict]] = {}
    nodes: dict[str, dict] = {}
    if not error:
        for prov in c.providers():
            if prov.get("name") == "default":
                continue
            try:
                info = c.provider_info(prov["name"])
            except ControllerError:
                continue
            current: dict[str, dict] = {}
            for proxy in info.get("proxies") or []:
                if isinstance(proxy, dict) and proxy.get("name"):
                    current[proxy["name"]] = proxy
                    nodes.setdefault(proxy["name"], proxy)
            provider_nodes[prov["name"]] = current
    # static/own proxies can still appear directly in /proxies
    direct_nodes: dict[str, dict] = {}
    for name, proxy in proxies.items():
        if isinstance(proxy, dict) and proxy.get("history") is not None:
            direct_nodes[name] = proxy
            nodes.setdefault(name, proxy)

    rows = []
    for index, task in enumerate(s["tasks"], 1):
        group = proxies.get(task["name"]) or {}
        now = str(group.get("now") or "-")
        node = {}
        for provider in task.get("providers") or []:
            node = provider_nodes.get(provider, {}).get(now) or {}
            if node:
                break
        if not node:
            node = direct_nodes.get(now) or nodes.get(now) or {}
        delay, _stamp = latest_delay(node)
        if error:
            status = STATUS_UNKNOWN
        elif now == "-":
            status = STATUS_UNKNOWN
        elif node and node.get("alive") and delay > 0:
            status = STATUS_ALIVE
        elif node:
            status = STATUS_DEAD
        else:
            # the selected node is a static proxy that has no history yet
            status = STATUS_UNKNOWN
        rows.append(
            {
                "index": index,
                "name": task["name"],
                "mixed_port": task["port"],
                "socks_port": task.get("socks_port") or "",
                "strategy": task["strategy"],
                "filter": task.get("filter") or "",
                "kind": task.get("kind") or "task",
                "layer": task.get("layer") or "",
                "protocol": task.get("protocol") or "",
                "chain_of": task.get("chain_of") or "",
                "config": str(PROXYCHAINS_DIR / f"{task['name']}.conf"),
                "node": now,
                "delay": delay,
                "alive": status == STATUS_ALIVE,
                "status": status,
                "node_count": len(group.get("all") or []),
            }
        )
    return {"ok": error is None, "error": error, "rows": rows, "generated": _stamp_now()}


def provider_fastest(s: dict, source_name: str, c: Controller | None = None) -> dict:
    """Return the fastest measured node of one provider (for `sources`)."""
    c = c or controller_from_settings(s)
    info = c.provider_info(source_name)
    best = None
    for proxy in info.get("proxies") or []:
        if not isinstance(proxy, dict):
            continue
        delay, _stamp = latest_delay(proxy)
        if delay <= 0 or not proxy.get("alive"):
            continue
        item = {"name": proxy.get("name") or "?", "delay": delay, "type": proxy.get("type") or "?"}
        if best is None or delay < best["delay"]:
            best = item
    return best or {"name": "-", "delay": 0, "type": "-"}


def write_configs(rows: list[dict], path_tsv: Path = CONFIGS_TSV, path_json: Path = CONFIGS_JSON) -> None:
    """Write the shared config snapshot (TSV for awk, JSON for scripts/UI)."""
    stamp = _stamp_now()
    header = (
        "# ProxBox config snapshot — generated {stamp}\n"
        "# index / name / mixed / socks / strategy / delay_ms / status / node / config\n"
    ).format(stamp=stamp)
    lines = [header.rstrip("\n")]
    for row in rows:
        lines.append(
            "\t".join(
                str(row.get(key, ""))
                for key in (
                    "index",
                    "name",
                    "mixed_port",
                    "socks_port",
                    "strategy",
                    "delay",
                    "status",
                    "node",
                    "config",
                )
            )
        )
    path_tsv.write_text("\n".join(lines) + "\n", encoding="utf-8")
    path_json.write_text(
        json.dumps({"generated": stamp, "rows": rows}, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def write_snapshot(s: dict, c: Controller | None = None) -> dict:
    """Take a snapshot and persist it; never raises because of mihomo downtime."""
    data = snapshot(s, c)
    try:
        write_configs(data["rows"])
    except OSError:
        pass
    return data


def _stamp_now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")
