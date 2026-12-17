"""Generate every runtime file from settings.yaml:

* runtime/config.yaml                mihomo home config (providers, groups, listeners)
* runtime/proxychains/<task>.conf    proxychains4 config per task/layer/protocol
* runtime/tasks.tsv                  name / mixed port / socks port table
* runtime/aliases.sh                 shell functions (px1, sx1, ...)
* bin/aliases/pxN, bin/aliases/sxN   drop-in executables for any shell

The heavy lifting (which providers, which layers, which combined tasks) is
already done by ``settings.load_settings``.  This module only turns the
expanded task list into mihomo YAML and per-task proxychains files.
"""
from string import Template

import yaml

from .paths import (
    ALIASES_DIR,
    ALIASES_SH,
    CONFIG_FILE,
    PROVIDERS_DIR,
    PROXYCHAINS_DIR,
    PROXYCHAINS_TMPL,
    RUNTIME_DIR,
    TASKS_FILE,
    ensure_dirs,
)
from .settings import (
    SettingsError,
    connect_host,
    load_settings,
    protocol_provider_names,
    subscription_sources,
)


# ------------------------------------------------------------------ proxies

def build_static_proxies(s: dict) -> list[dict]:
    """Combine `static_proxies` (full mihomo dicts) and `shadowsocks` shortcuts."""
    proxies = [dict(p) for p in (s.get("static_proxies") or [])]

    for i, ss in enumerate(s.get("shadowsocks") or [], 1):
        ss = dict(ss or {})
        name = ss.get("name") or f"ss-{i}"
        proxies.append(
            {
                "name": name,
                "type": ss.get("type", "ss"),
                "server": ss["server"],
                "port": int(ss["port"]),
                "cipher": ss.get("cipher", "chacha20-ietf-poly1305"),
                "password": ss["password"],
                "udp": bool(ss.get("udp", True)),
            }
        )

    seen = set()
    for p in proxies:
        if p["name"] in seen:
            raise SettingsError(f"duplicate static/shadowsocks proxy name: {p['name']}")
        seen.add(p["name"])
    return proxies


def _layer_proxy_name(layer_name: str) -> str:
    return f"layer-{layer_name}-node"


def build_layer_proxies(s: dict) -> list[dict]:
    """Build the mihomo proxy entries for socks5 / WireGuard layers."""
    proxies: list[dict] = []
    for name, layer in (s.get("layers") or {}).items():
        if not layer.get("enabled"):
            continue
        kind = layer.get("kind", "socks5")
        if kind == "protocol":
            continue
        if kind == "auto":
            from .warp import profile_proxy

            kind = "wireguard" if profile_proxy(s, layer) else "socks5"

        if kind == "wireguard":
            from .warp import profile_proxy

            proxy = profile_proxy(s, layer)
            if not proxy:
                raise SettingsError(
                    f"layers.{name}: kind 'wireguard' needs a wgcf profile. "
                    "Run: ./proxbox-cli warp --setup  (or set layers.warp.wg_profile)"
                )
            proxy["name"] = _layer_proxy_name(name)
            proxies.append(proxy)
            continue

        proxy = {
            "name": _layer_proxy_name(name),
            "type": "socks5",
            "server": layer.get("server") or "127.0.0.1",
            "port": int(layer.get("port") or 0),
            "udp": bool(layer.get("udp", False)),
        }
        if layer.get("username"):
            proxy["username"] = layer["username"]
        if layer.get("password"):
            proxy["password"] = layer["password"]
        proxies.append(proxy)
    return proxies


# ---------------------------------------------------------------- providers

def _provider_name(path_base: str, layer: str) -> str:
    return f"{path_base}__{layer}"


def build_provider_configs(s: dict) -> dict:
    """Every provider mihomo needs, including per-layer chained clones."""
    gen = s["general"]
    health = {
        "enable": True,
        "url": gen["health_check_url"],
        "interval": gen["health_check_interval"],
        "lazy": True,
        "expected-status": 204,
    }

    known = [src["name"] for src in subscription_sources(s)] + protocol_provider_names(s)
    providers: dict[str, dict] = {}
    for name in known:
        providers[name] = {
            "type": "file",
            "path": str(PROVIDERS_DIR / f"{name}.yaml"),
            "health-check": dict(health),
        }

    # A chained task uses providers named `<base>__<layer>` with the very same
    # provider file but a `dialer-proxy` pointing at the layer group.
    for task in s["tasks"]:
        if task.get("kind") != "chain":
            continue
        layer = task.get("layer")
        if not layer:
            continue
        for provider_name in task.get("providers") or []:
            if provider_name in providers:
                continue
            base = provider_name.rsplit("__", 1)[0]
            if base not in known:
                continue
            providers[provider_name] = {
                "type": "file",
                "path": str(PROVIDERS_DIR / f"{base}.yaml"),
                "dialer-proxy": f"layer-{layer}",
                "health-check": dict(health),
            }
    return providers


# ------------------------------------------------------------------ groups

def _group_type(task: dict, gen: dict, fast: dict) -> dict:
    """Return the strategy-specific fields of a proxy group."""
    strategy = task["strategy"]
    if strategy in ("url-test", "fallback"):
        g = {
            "type": strategy,
            "url": gen["health_check_url"],
            "interval": gen["health_check_interval"],
        }
        if strategy == "url-test":
            g.update(
                tolerance=int(fast.get("tolerance_ms", 0)),
                lazy=bool(fast.get("lazy", False)),
            )
            if fast.get("enabled", True):
                g["expected-status"] = 204
        return g
    if strategy == "load-balance":
        return {
            "type": "load-balance",
            "url": gen["health_check_url"],
            "interval": gen["health_check_interval"],
            "strategy": task.get("lb_strategy", "round-robin"),
        }
    return {"type": "select"}


def _build_group(task: dict, s: dict, static_names: list[str]) -> dict:
    gen = s["general"]
    fast = s.get("fastest") or {}
    g = {"name": task["name"]}
    g.update(_group_type(task, gen, fast))

    if task.get("kind") == "layer":
        layer = s["layers"][task["layer"]]
        if layer.get("kind") == "protocol":
            if task.get("filter"):
                g["filter"] = task["filter"]
            g["use"] = list(task.get("providers") or [])
        else:
            g["proxies"] = [_layer_proxy_name(task["layer"]), "DIRECT"]
        return g

    if task.get("filter"):
        g["filter"] = task["filter"]
    if task.get("providers"):
        g["use"] = list(task["providers"])
    # User-owned static proxies are selectable in direct (non-chained) tasks.
    # Never add them to protocol/layer groups: those are named after their
    # provider (proto-vmess, ...) and mihomo rejects a group that both has
    # `proxies` and shares its name with a provider ("duplicate provider name").
    if static_names and task.get("kind") == "task":
        g["proxies"] = list(static_names)
    return g


# ---------------------------------------------------------------- mihomo cfg

def build_mihomo_config(s: dict) -> dict:
    """Map expanded settings.yaml → a mihomo configuration dict."""
    gen = s["general"]
    static = build_static_proxies(s)
    # Layer bridges are infrastructure: they are used as dialers and in their
    # own layer-<name> group, never injected into task groups (that would
    # bypass country filters and pick the layer instead of a real node).
    layer_proxies = build_layer_proxies(s)
    static_names = [p["name"] for p in static]

    groups = [_build_group(task, s, static_names) for task in s["tasks"]]
    proxies = static + layer_proxies
    listeners = []
    for task in s["tasks"]:
        listeners.append(
            {
                "name": f"in-{task['name']}",
                "type": "mixed",  # SOCKS5 + HTTP on one port
                "listen": gen["listen"],
                "port": task["port"],
                "proxy": task["name"],  # bind this port directly to the group
            }
        )
        if task.get("socks_port"):
            listeners.append(
                {
                    "name": f"socks-{task['name']}",
                    "type": "socks",  # SOCKS5-only port (for ALL_PROXY / sx)
                    "listen": gen["listen"],
                    "port": task["socks_port"],
                    "proxy": task["name"],
                    "udp": True,
                }
            )

    cfg = {
        "mode": "rule",
        "log-level": gen["log_level"],
        # Every listener binds 0.0.0.0 by default so the server IP works too.
        "allow-lan": True,
        "bind-address": "*",
        "external-controller": f"{gen['controller_host']}:{gen['controller_port']}",
        "secret": gen["controller_secret"],
        "proxy-providers": build_provider_configs(s),
        "proxy-groups": groups,
        "listeners": listeners,
        # listeners above use `proxy:` binding and never hit the rules engine;
        # MATCH,DIRECT is just a safe fallback for anything else.
        "rules": ["MATCH,DIRECT"],
    }
    if proxies:
        cfg["proxies"] = proxies
    return cfg


# ---------------------------------------------------------------- aliases

def _write_aliases(s: dict) -> list[str]:
    """Generate per-task shell functions and executable wrappers."""
    ALIASES_DIR.mkdir(parents=True, exist_ok=True)
    # drop only previously generated wrappers (never touch mihomo itself)
    for old in list(ALIASES_DIR.glob("px*")) + list(ALIASES_DIR.glob("sx*")):
        if old.is_file():
            old.unlink()

    tasks = s["tasks"]
    lines = [
        "# ProxBox generated shell helpers — DO NOT EDIT BY HAND.",
        "# Source it:   source runtime/aliases.sh",
        f'PROXBOX_ROOT="{RUNTIME_DIR.parent}"',
        "export PROXBOX_ROOT",
        'export PATH="$PROXBOX_ROOT/bin/aliases:$PROXBOX_ROOT:$PATH"',
        "",
        'px()  { "$PROXBOX_ROOT/px" "$@"; }',
        'sx()  { "$PROXBOX_ROOT/sx" "$@"; }',
        'pxip() { "$PROXBOX_ROOT/px" "${1:-1}" curl -s --max-time 20 https://api.ipify.org; echo; }',
        'pxlist() { "$PROXBOX_ROOT/proxbox-cli" status; }',
        # every config view shows the live node + latency (ms)
        'pxconfigs() { "$PROXBOX_ROOT/proxbox-cli" configs "$@"; }',
        'pxfastest() { "$PROXBOX_ROOT/proxbox-cli" fastest "$@"; }',
        'pxlayers() { "$PROXBOX_ROOT/proxbox-cli" layers "$@"; }',
        'pxprotocols() { "$PROXBOX_ROOT/proxbox-cli" protocols "$@"; }',
        'pxselftest() { "$PROXBOX_ROOT/proxbox-cli" selftest "$@"; }',
        'pxupdate() { "$PROXBOX_ROOT/update.sh" "$@"; }',
        'pxupgrade() { "$PROXBOX_ROOT/update.sh" "$@"; }',
        "",
    ]

    written = []
    for i, t in enumerate(tasks, 1):
        name = t["name"]
        lines.append(f'px{i}()  {{ "$PROXBOX_ROOT/px" {name!r} "$@"; }}')
        if t.get("socks_port"):
            lines.append(f'sx{i}()  {{ "$PROXBOX_ROOT/sx" {name!r} "$@"; }}')

        body = (
            "#!/usr/bin/env bash\n"
            "# ProxBox generated wrapper — DO NOT EDIT BY HAND.\n"
            "set -euo pipefail\n"
            'ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"\n'
            f'exec "$ROOT/px" "{name}" "$@"\n'
        )
        p = ALIASES_DIR / f"px{i}"
        p.write_text(body, encoding="utf-8")
        p.chmod(0o755)
        written.append(str(p))

        if t.get("socks_port"):
            body = (
                "#!/usr/bin/env bash\n"
                "# ProxBox generated wrapper — DO NOT EDIT BY HAND.\n"
                "set -euo pipefail\n"
                'ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"\n'
                f'exec "$ROOT/sx" "{name}" "$@"\n'
            )
            p = ALIASES_DIR / f"sx{i}"
            p.write_text(body, encoding="utf-8")
            p.chmod(0o755)
            written.append(str(p))

    ALIASES_SH.write_text("\n".join(lines) + "\n", encoding="utf-8")
    written.append(str(ALIASES_SH))
    return written


def _write_tasks_tsv(s: dict) -> str:
    rows = ["name\tport\tsocks_port"]
    for t in s["tasks"]:
        rows.append(f"{t['name']}\t{t['port']}\t{t.get('socks_port', '')}")
    TASKS_FILE.write_text("\n".join(rows) + "\n", encoding="utf-8")
    return str(TASKS_FILE)


def generate_configs(settings_path=None) -> list:
    """Regenerate every runtime file. Returns list of written paths."""
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    s = load_settings(settings_path)

    # make sure every base and protocol provider has an (empty) file so mihomo
    # can start before the first download.
    for src in subscription_sources(s):
        p = PROVIDERS_DIR / f"{src['name']}.yaml"
        if not p.exists():
            p.write_text("proxies: []\n", encoding="utf-8")
    for name in protocol_provider_names(s):
        p = PROVIDERS_DIR / f"{name}.yaml"
        if not p.exists():
            p.write_text("proxies: []\n", encoding="utf-8")

    # 1) mihomo config
    cfg = build_mihomo_config(s)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False, default_flow_style=False)

    # 2) proxychains config per task/layer/protocol
    tmpl = Template(PROXYCHAINS_TMPL.read_text(encoding="utf-8"))
    written = [str(CONFIG_FILE)]
    # proxychains runs on this machine, so always connect over loopback even
    # when mihomo binds 0.0.0.0 (other machines use http://SERVER_IP:<port>).
    local_host = connect_host(s["general"]["listen"])
    for index, t in enumerate(s["tasks"], 1):
        out = PROXYCHAINS_DIR / f"{t['name']}.conf"
        out.write_text(
            tmpl.substitute(
                CONF_PATH=out,
                LISTEN=local_host,
                PORT=t["port"],
                TASK_NAME=t["name"],
                TASK_INDEX=index,
            ),
            encoding="utf-8",
        )
        written.append(str(out))

    # 2b) live configuration snapshot (current node + latency in ms).
    # Best effort: at setup time mihomo may not be running yet.
    try:
        from . import views

        data = views.write_snapshot(s)
        if data.get("rows"):
            written.append(str(views.CONFIGS_TSV))
            written.append(str(views.CONFIGS_JSON))
    except Exception:  # noqa: BLE001 — snapshot is informational only
        pass

    # 3) port table + aliases
    written.append(_write_tasks_tsv(s))
    written.extend(_write_aliases(s))
    return written
