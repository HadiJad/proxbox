"""Fastest-server policy shared by the CLI, config generation and cron.

The latency numbers come from mihomo itself (the same health history that
`url-test` uses), so `proxbox-cli fastest`, the generated groups and the
watchdog all agree on what "fastest" means: **lowest delay in ms**, with a
hard prohibition on dead nodes and any node slower than **650ms** (a lower
limit may be configured via ``fastest.max_delay_ms``).

Public entry points:

* ``collect_nodes``   – rank every provider node by latency (alive first).
* ``write_fastest``   – write runtime/fastest.txt + runtime/fastest.yaml.
* ``maintain``        – keep every task on the fastest alive node and
                        replace nodes that died; used by start/update/cron.
"""
from __future__ import annotations

import re
import time
from datetime import datetime

import yaml

from . import views
from .controller import Controller, ControllerError
from .paths import FASTEST_TXT, FASTEST_YAML, PROVIDERS_DIR, RUNTIME_DIR
from .settings import protocol_provider_names, subscription_sources

# Hard ceiling: nodes above this latency are never usable/advertised/selected.
HARD_MAX_DELAY_MS = 650


def effective_max_delay(max_delay_ms, *, default: int = HARD_MAX_DELAY_MS) -> int:
    """Return an effective latency cap that can never exceed 650ms."""
    try:
        value = int(max_delay_ms)
    except (TypeError, ValueError):
        value = default
    if value <= 0 or value > HARD_MAX_DELAY_MS:
        return HARD_MAX_DELAY_MS
    return value


def controller_from_settings(s: dict) -> Controller:
    g = s["general"]
    return Controller(g["controller_host"], g["controller_port"], g["controller_secret"])


# ------------------------------------------------------------------ ranking

def _latest_delay(node: dict) -> tuple[int, str | None]:
    """Return (newest positive delay, its timestamp) from a proxy history."""
    return views.latest_delay(node)


def _age_seconds(stamp: str | None) -> float | None:
    """Age of an RFC3339 timestamp in seconds (None = unparseable)."""
    if not stamp:
        return None
    try:
        text = re.sub(r"(\.\d{6})\d+", r"\1", str(stamp))
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        when = datetime.fromisoformat(text)
        if when.tzinfo is None:
            when = when.astimezone()
        return max(0.0, (datetime.now(when.tzinfo) - when).total_seconds())
    except (TypeError, ValueError):
        return None


def _providers(c: Controller) -> list[dict]:
    return [p for p in c.providers() if p.get("name") != "default"]


def refresh_latency(c: Controller, timeout: int = 90) -> None:
    """Ask mihomo to health-check every node of every provider now."""
    for prov in _providers(c):
        try:
            c.provider_healthcheck(prov["name"], timeout=timeout)
        except ControllerError:
            continue


def collect_nodes(
    c: Controller,
    regex: str = "",
    refresh: bool = False,
    timeout: int = 90,
    stale_after: int = 0,
    max_delay_ms: int | None = None,
) -> list[dict]:
    """Return one dict per provider node, sorted fastest-alive first.

    Each item: {name, provider, delay, alive, type}.  ``alive`` requires a
    positive measured delay at or below ``max_delay_ms`` (capped hard at
    650ms), so a dead, untested or over-650ms node is never alive/usable.
    ``stale_after`` (seconds) marks a node whose newest latency is too old as
    not-alive, so the watchdog re-tests it.
    """
    limit = effective_max_delay(
        HARD_MAX_DELAY_MS if max_delay_ms is None else max_delay_ms
    )
    if refresh:
        refresh_latency(c, timeout)

    rx = None
    if regex:
        try:
            rx = re.compile(regex, re.I)
        except re.error:
            rx = re.compile(re.escape(regex), re.I)

    nodes: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for prov in _providers(c):
        try:
            info = c.provider_info(prov["name"])
        except ControllerError:
            continue
        for p in info.get("proxies") or []:
            if not isinstance(p, dict):
                continue
            name = str(p.get("name") or "")
            if not name or (prov["name"], name) in seen:
                continue
            if rx and not rx.search(name):
                continue
            seen.add((prov["name"], name))
            delay, stamp = _latest_delay(p)
            alive = bool(p.get("alive")) and 0 < delay <= limit
            if alive and stale_after > 0:
                age = _age_seconds(stamp)
                if age is not None and age > stale_after:
                    alive = False
            nodes.append(
                {
                    "name": name,
                    "provider": prov["name"],
                    "delay": delay,
                    "alive": alive,
                    "slow": delay > limit,
                    "type": p.get("type") or "?",
                }
            )

    nodes.sort(
        key=lambda n: (
            0 if n["alive"] else 1,
            n["delay"] if n["alive"] else 10**9,
            n["name"].lower(),
            n["provider"],
        )
    )
    return nodes


# ------------------------------------------------------------------ artifacts

def _proxy_defs(s: dict) -> dict[str, dict]:
    """Load the full proxy definition of every provider node (for fastest.yaml)."""
    defs: dict[str, dict] = {}
    names = [src["name"] for src in subscription_sources(s)] + protocol_provider_names(s)
    for name in names:
        path = PROVIDERS_DIR / f"{name}.yaml"
        if not path.exists():
            continue
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        except Exception:  # noqa: BLE001
            continue
        for p in data.get("proxies") or []:
            if isinstance(p, dict) and p.get("name") and p["name"] not in defs:
                defs[p["name"]] = p
    # user-owned/static proxies may also be ranked and selected
    try:
        from .configgen import build_static_proxies

        for p in build_static_proxies(s):
            defs.setdefault(p["name"], p)
    except Exception:  # noqa: BLE001
        pass
    return defs


def write_fastest(nodes: list[dict], s: dict, limit: int | None = None) -> tuple[str, str]:
    """Write the fastest-server artifacts and return (txt_path, yaml_path).

    ``fastest.txt``  – human ranking: rank / ms / status / provider / node
    ``fastest.yaml`` – full mihomo ``proxies:`` list of the same fastest nodes
    """
    if limit is None:
        limit = int(s.get("fastest", {}).get("top_n", 15))
    max_delay = effective_max_delay(
        (s.get("fastest") or {}).get("max_delay_ms", HARD_MAX_DELAY_MS)
    )
    alive = [
        n for n in nodes
        if n.get("alive") and 0 < int(n.get("delay") or 0) <= max_delay
    ]
    # provider-aware ranking can contain the same node name through a direct
    # provider and through a chained provider; keep the fastest occurrence.
    unique: list[dict] = []
    seen_names: set[str] = set()
    for node in alive:
        if node["name"] in seen_names:
            continue
        seen_names.add(node["name"])
        unique.append(node)
    alive = unique
    top = alive[:limit] if limit and limit > 0 else alive

    stamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    txt = [
        f"# ProxBox fastest servers — generated {stamp}",
        f"# {len(alive)} alive / {len(nodes)} total; lowest delay (ms) first; "
        f"hard cutoff {max_delay}ms (dead/slow never used)",
        f"# {'rank':>4}  {'ms':>6}  {'status':<7}  {'provider':<12}  node",
    ]
    for rank, n in enumerate(top, 1):
        txt.append(
            f"  {rank:>4}  {n['delay']:>6}  {'alive' if n['alive'] else 'dead':<7}  "
            f"{n['provider']:<12}  {n['name']}"
        )
    if not top:
        txt.append("  (no node with a measured latency yet — run: ./proxbox-cli fastest --refresh)")
    FASTEST_TXT.write_text("\n".join(txt) + "\n", encoding="utf-8")

    defs = _proxy_defs(s)
    proxies = [defs[n["name"]] for n in top if n["name"] in defs]
    header = (
        f"# ProxBox fastest servers — generated {stamp}\n"
        f"# sorted by lowest latency (ms); usable as a mihomo `proxy-provider` file\n"
    )
    FASTEST_YAML.write_text(
        header
        + yaml.safe_dump(
            {"proxies": proxies},
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        ),
        encoding="utf-8",
    )
    return str(FASTEST_TXT), str(FASTEST_YAML)


# ------------------------------------------------------------------ applying

def matches_task(task: dict, name: str) -> bool:
    filt = task.get("filter") or ""
    if not filt:
        return True
    try:
        return re.search(filt, name, re.I) is not None
    except re.error:
        return True


def _best_for(
    task: dict,
    nodes: list[dict],
    allowed: set[str],
    max_delay: int,
    allowed_providers: set[str] | None = None,
) -> dict | None:
    """Fastest alive node that belongs to the group and matches its filter.

    Nodes with no positive delay or above the effective cutoff (hard-capped
    at 650ms) are never returned, including when no node fits the limit.
    """
    cap = effective_max_delay(max_delay if max_delay and max_delay > 0 else HARD_MAX_DELAY_MS)
    alive = [
        n
        for n in nodes
        if n.get("alive")
        and 0 < int(n.get("delay") or 0) <= cap
        and (not allowed or n["name"] in allowed)
        and (not allowed_providers or n["provider"] in allowed_providers)
        and matches_task(task, n["name"])
    ]
    if not alive:
        return None
    # Node dicts are expected to be sorted fastest-first; keep deterministic
    # even if a caller passes an arbitrary order.
    alive.sort(key=lambda n: (int(n.get("delay") or 0), str(n.get("name") or "").lower()))
    return alive[0]


def switch_node(c: Controller, task: dict, node: str) -> None:
    """Switch one select group to ``node`` (validates group membership)."""
    g = c.group(task["name"])
    if node not in (g.get("all") or []):
        raise ControllerError(
            f"node '{node}' is not part of group '{task['name']}' "
            "(it does not match the task filter)"
        )
    c.switch(task["name"], node)


def best_node_for_task(
    c: Controller,
    task: dict,
    nodes: list[dict],
    max_delay: int = 0,
) -> dict | None:
    allowed = set(c.group(task["name"]).get("all") or [])
    return _best_for(
        task, nodes, allowed, max_delay, set(task.get("providers") or [])
    )


# ------------------------------------------------------------------ maintain

def maintain(
    s: dict,
    c: Controller | None = None,
    quiet: bool = False,
    refresh: bool = False,
    force_all: bool = False,
    dry_run: bool = False,
    timeout: float = 20.0,
    write: bool = True,
) -> dict:
    """Enforce the fastest-server policy for every task.

    * select groups: switch to the fastest alive node when the current one is
      dead, missing, or (with ``replace_slower``) much slower than the best.
    * url-test / fallback: trigger a health check when the current node died;
      mihomo then picks the fastest alive node by itself.
    * load-balance: health-check only, no pinning.

    Returns a JSON-friendly stats dict. ``force_all`` pins every select group
    to its fastest node even when the current one is still alive.
    """
    fast = s.get("fastest") or {}
    max_delay = effective_max_delay(fast.get("max_delay_ms", HARD_MAX_DELAY_MS))
    margin = int(fast.get("slower_margin_ms", 50))
    replace_slower = bool(fast.get("replace_slower", True))
    url = s["general"]["health_check_url"]

    c = c or controller_from_settings(s)
    deadline = time.time() + max(0.0, timeout)
    nodes: list[dict] = []
    stale_after = int(fast.get("stale_after_seconds", 0))
    while True:
        nodes = collect_nodes(
            c,
            refresh=refresh,
            stale_after=stale_after,
            max_delay_ms=max_delay,
        )
        if nodes or time.time() >= deadline:
            break
        time.sleep(2)

    by_key = {(n["provider"], n["name"]): n for n in nodes}
    by_name = {n["name"]: n for n in nodes}

    def _lookup(task: dict, node_name: str) -> dict | None:
        for provider in task.get("providers") or []:
            found = by_key.get((provider, node_name))
            if found is not None:
                return found
        return by_name.get(node_name)

    try:
        groups = c.proxies().get("proxies", {})
    except ControllerError as e:
        if not quiet:
            print(f"[!!] controller: {e}")
        return {
            "nodes": len(nodes),
            "switches": [],
            "dead": [],
            "tested": [],
            "error": str(e),
        }

    switches: list[dict] = []
    dead: list[dict] = []
    tested: list[str] = []

    for t in s["tasks"]:
        name = t["name"]
        if t.get("managed") is False:
            # standalone layer listeners have a single node and no provider
            continue
        g = groups.get(name)
        if not g:
            dead.append({"task": name, "reason": "group missing"})
            continue
        current = g.get("now") or ""
        cur = _lookup(t, current)
        cur_delay = cur["delay"] if cur else 0
        cur_alive = bool(cur and cur["alive"])

        # current node is a static/private proxy that is not in a provider:
        # probe it once instead of assuming it is dead.
        if current and cur is None:
            try:
                probe = c.proxy_delay(current, url)
            except ControllerError:
                probe = -1  # unknown -> do not churn
            if probe >= 0:
                cur_delay, cur_alive = probe, 0 < probe <= max_delay
            else:
                cur_alive = True

        allowed = set(g.get("all") or [])
        best = _best_for(
            t, nodes, allowed, max_delay, set(t.get("providers") or [])
        )
        current_dead = bool(current) and not cur_alive

        if not current and t["strategy"] == "select":
            current_dead = True

        if t["strategy"] == "select":
            replace = False
            reason = ""
            if best and not current:
                replace, reason = True, "no node selected"
            elif best and current_dead and best["name"] != current:
                replace, reason = True, "current node is dead"
            elif best and force_all and best["name"] != current:
                replace, reason = True, "force fastest"
            elif (
                best
                and replace_slower
                and cur_alive
                and best["name"] != current
                and cur_delay > best["delay"] + margin
            ):
                replace, reason = True, "faster node available"

            if replace and best:
                if dry_run:
                    switches.append(
                        {
                            "task": name,
                            "from": current or "-",
                            "to": best["name"],
                            "delay": best["delay"],
                            "reason": reason,
                            "dry_run": True,
                        }
                    )
                else:
                    try:
                        c.switch(name, best["name"])
                        switches.append(
                            {
                                "task": name,
                                "from": current or "-",
                                "to": best["name"],
                                "delay": best["delay"],
                                "reason": reason,
                            }
                        )
                    except ControllerError as e:
                        dead.append({"task": name, "reason": f"switch failed: {e}"})
            elif not best and allowed:
                dead.append({"task": name, "reason": "no alive matching node"})
                if not dry_run and nodes:
                    try:
                        c.group_delay(name, url)
                        tested.append(name)
                    except ControllerError:
                        pass

        else:  # url-test / fallback / load-balance
            if current_dead:
                if not dry_run:
                    try:
                        c.group_delay(name, url)
                        tested.append(name)
                    except ControllerError:
                        pass
                dead.append({"task": name, "node": current, "reason": "re-tested"})
            elif not best and allowed:
                dead.append({"task": name, "reason": "no alive matching node"})

    if write:
        try:
            write_fastest(nodes, s, limit=int(fast.get("top_n", 15)))
        except Exception:  # noqa: BLE001 — artifacts are best effort
            pass
        try:
            # keep runtime/configs.tsv + configs.json (node + ms per task)
            # in sync for `proxbox-cli configs`, `px -l` and `sx -l`.
            views.write_snapshot(s, c)
        except Exception:  # noqa: BLE001 — informational cache only
            pass

    return {
        "nodes": len(nodes),
        "alive": sum(1 for n in nodes if n["alive"]),
        "switches": switches,
        "dead": dead,
        "tested": tested,
        "fastest": [
            {"name": n["name"], "delay": n["delay"]} for n in nodes if n["alive"]
        ][: int(fast.get("top_n", 15))],
        "artifacts": {
            "txt": str(FASTEST_TXT),
            "yaml": str(FASTEST_YAML),
            "dir": str(RUNTIME_DIR),
        },
    }
