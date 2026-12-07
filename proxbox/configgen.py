"""Generate all runtime configuration from settings.yaml:

* runtime/config.yaml               → mihomo home config (providers, groups, listeners)
* runtime/proxychains/<task>.conf   → ready-made proxychains4 config per task
* runtime/tasks.tsv                 → name / mixed port / socks port table
* runtime/aliases.sh               → shell functions (px1, sx1, ...)
* bin/aliases/pxN, bin/aliases/sxN  → drop-in executables for any shell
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
from .settings import SettingsError, load_settings, subscription_sources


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


def build_mihomo_config(s: dict) -> dict:
    """Map settings.yaml → a mihomo configuration dict."""
    gen = s["general"]
    fast = s.get("fastest") or {}
    fast_enabled = bool(fast.get("enabled", True))
    tolerance = int(fast.get("tolerance_ms", 0)) if fast_enabled else 100
    lazy = bool(fast.get("lazy", False)) if fast_enabled else True
    tasks = s["tasks"]
    proxies = build_static_proxies(s)
    proxy_names = [p["name"] for p in proxies]

    groups, listeners = [], []
    for t in tasks:
        g = {"name": t["name"], "include-all-providers": True}
        if t.get("filter"):
            g["filter"] = t["filter"]
        if proxy_names:
            # your own SS/static servers are selectable in every group
            g["proxies"] = list(proxy_names)

        strategy = t["strategy"]
        if strategy in ("url-test", "fallback"):
            g.update(
                type=strategy,
                url=gen["health_check_url"],
                interval=gen["health_check_interval"],
            )
            if strategy == "url-test":
                # tolerance 0 + lazy false = always switch to the lowest-ms
                # alive node, as soon as health history says it is faster.
                g.update(tolerance=tolerance, lazy=lazy)
                if fast_enabled:
                    g["expected-status"] = 204
        elif strategy == "load-balance":
            g.update(
                type="load-balance",
                url=gen["health_check_url"],
                interval=gen["health_check_interval"],
                strategy=t.get("lb_strategy", "round-robin"),
            )
        else:  # select
            g.update(type="select")
        groups.append(g)

        listeners.append(
            {
                "name": f"in-{t['name']}",
                "type": "mixed",  # SOCKS5 + HTTP on one port
                "listen": gen["listen"],
                "port": t["port"],
                "proxy": t["name"],  # bind this port directly to the group
            }
        )
        if t.get("socks_port"):
            listeners.append(
                {
                    "name": f"socks-{t['name']}",
                    "type": "socks",  # SOCKS5-only port (for ALL_PROXY / sx)
                    "listen": gen["listen"],
                    "port": t["socks_port"],
                    "proxy": t["name"],
                    "udp": True,
                }
            )

    providers = {}
    for src in subscription_sources(s):
        provider = {
            "type": "file",
            "path": str(PROVIDERS_DIR / f"{src['name']}.yaml"),
            "health-check": {
                "enable": True,
                "url": gen["health_check_url"],
                "interval": gen["health_check_interval"],
                "lazy": True,
                "expected-status": 204,
            },
        }
        providers[src["name"]] = provider

    cfg = {
        "mode": "rule",
        "log-level": gen["log_level"],
        "allow-lan": False,
        "external-controller": f"{gen['controller_host']}:{gen['controller_port']}",
        "secret": gen["controller_secret"],
        "proxy-providers": providers,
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

    # make sure every provider has at least an (empty) file so mihomo starts
    for src in subscription_sources(s):
        p = PROVIDERS_DIR / f"{src['name']}.yaml"
        if not p.exists():
            p.write_text("proxies: []\n", encoding="utf-8")

    # 1) mihomo config
    cfg = build_mihomo_config(s)
    with open(CONFIG_FILE, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg, f, allow_unicode=True, sort_keys=False, default_flow_style=False)

    # 2) proxychains config per task
    tmpl = Template(PROXYCHAINS_TMPL.read_text(encoding="utf-8"))
    written = [str(CONFIG_FILE)]
    for t in s["tasks"]:
        out = PROXYCHAINS_DIR / f"{t['name']}.conf"
        out.write_text(
            tmpl.substitute(CONF_PATH=out, LISTEN=s["general"]["listen"], PORT=t["port"]),
            encoding="utf-8",
        )
        written.append(str(out))

    # 3) port table + aliases
    written.append(_write_tasks_tsv(s))
    written.extend(_write_aliases(s))
    return written
