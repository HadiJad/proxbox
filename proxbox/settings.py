"""Load and validate settings.yaml (the single user-editable file).

Besides the plain settings, this module derives everything that follows from
them:

* the list of subscription sources (per-source protocol filters + node caps),
* the per-protocol mihomo providers (``proto-vless``, ``proto-reality``, ...),
* the standalone protocol tasks,
* the external transport layers (Tor / DNS tunnel / local V2Ray),
* one chained copy of every task per enabled layer (``task1-eu-via-tor``).

Everything downstream (config generation, proxychains files, latency views,
fastest policy, px/sx wrappers) simply consumes ``s["tasks"]`` and therefore
sees the layers, protocols and combined configurations automatically.
"""
from __future__ import annotations

import copy
import re
import socket
from pathlib import Path

import yaml

# Protocols the fetcher can parse and write into mihomo provider files.
# privoxy/burp/pac are HTTP/SOCKS wire formats with their own label; quic is
# the derived QUIC subset (Hysteria2/TUIC/VLESS type=quic).
FETCH_PROTOCOLS = (
    "ss",
    "vmess",
    "vless",
    "v2ray",
    "trojan",
    "hysteria2",
    "tuic",
    "anytls",
    "ssr",
    "socks",
    "socks5",
    "mixed",
    "http",
    "privoxy",
    "burp",
    "quic",
    "pac",
)

# Parse aliases used in share-links / user settings.
PROTOCOL_ALIASES = {
    "hy2": "hysteria2",
    "hysteria-2": "hysteria2",
    "shadowsocks": "ss",
    "shadowsocksr": "ssr",
    "v2ray-core": "v2ray",
    "xray": "v2ray",
    "xray-core": "v2ray",
    "socks": "socks",
    "socks5": "socks5",
    "socks5h": "socks5",
    "socks4": "socks4",
    "mix": "mixed",
    "mixed-proxy": "mixed",
    "mixed-socks": "mixed",
    "mixed-http": "mixed",
    "reality": "reality",
    "burpsuite": "burp",
    "burp-suite": "burp",
    "burps": "burp",
    "privoxy-http": "privoxy",
    "proxy": "http",
    "https": "http",
    "http3": "quic",
    "h3": "quic",
    "quic": "quic",
    "pac-file": "pac",
}

LAYER_DEFAULTS = {
    # Tor: the standard local SOCKS5 endpoint. Enable it after installing Tor
    # (`sudo apt install tor`) or point it at a Tor SOCKS bridge.
    "tor": {
        "enabled": False,
        "kind": "socks5",
        "server": "127.0.0.1",
        "port": 9050,
        "listen_port": 1151,
        "socks_port": 2151,
        "port_offset": 100,
        "udp": False,
        "chain": [],
        "start_command": "",
        "stop_command": "",
        "description": "Tor SOCKS5 (127.0.0.1:9050)",
    },
    # DNS tunnel: a local SOCKS5 bridge produced by dnstt-client / slipstream.
    "dnstunnel": {
        "enabled": False,
        "kind": "socks5",
        "server": "127.0.0.1",
        "port": 7300,
        "listen_port": 1153,
        "socks_port": 2153,
        "port_offset": 300,
        "udp": False,
        "chain": [],
        "start_command": "",
        "stop_command": "",
        "description": "DNS tunnel local SOCKS bridge",
    },
    # V2Ray/Xray: a local SOCKS inbound (xray/v2ray), useful when the core
    # speaks a protocol mihomo does not support.
    "v2ray": {
        "enabled": False,
        "kind": "socks5",
        "server": "127.0.0.1",
        "port": 10808,
        "listen_port": 1154,
        "socks_port": 2154,
        "port_offset": 400,
        "udp": True,
        "chain": [],
        "start_command": "",
        "stop_command": "",
        "description": "V2Ray/Xray local SOCKS inbound",
    },
}

DEFAULTS = {
    "subscription": {
        "url": "https://shadowmere.xyz/api/b64sub/",
        "mirror_url": "https://cdn.jsdelivr.net/gh/shadowmere/sub@main/b64sub",
        "user_agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "interval_seconds": 1800,
        "exclude_filter": "",
        "protocols": list(FETCH_PROTOCOLS),
        "max_nodes": 200,
    },
    # Optional: several free sources at once. Each entry becomes its own mihomo
    # proxy-provider and also feeds the per-protocol providers.
    "subscriptions": [],
    "general": {
        # 0.0.0.0 = expose every proxy port on all interfaces (server IP +
        # loopback). Set "127.0.0.1" to keep them local-only.
        "listen": "0.0.0.0",
        "log_level": "info",
        "controller_host": "127.0.0.1",
        "controller_port": 9090,
        "controller_secret": "proxbox-change-me",
        "health_check_url": "https://www.gstatic.com/generate_204",
        "health_check_interval": 300,
    },
    "fastest": {
        "enabled": True,
        "tolerance_ms": 0,
        "lazy": False,
        "stale_after_seconds": 600,
        "top_n": 15,
        # Hard latency ceiling: dead nodes and nodes slower than 650ms are
        # never selected (and are removed by automatic prune).  A lower value
        # may be configured, but nothing above 650ms is ever usable.
        "max_delay_ms": 650,
        "replace_slower": True,
        "slower_margin_ms": 50,
        "watchdog_minutes": 2,
    },
    "protocols": {
        # These become proto-<name>.yaml providers. `reality` is added
        # automatically as a subset of VLESS nodes.
        "enabled": list(FETCH_PROTOCOLS),
        "max_per_provider": 400,
        # Ready-made standalone configs: one port/group per protocol.
        "standalone": [
            {"name": "proto-reality", "protocol": "reality", "port": 1101, "socks_port": 2101, "strategy": "url-test"},
            {"name": "proto-vless", "protocol": "vless", "port": 1102, "socks_port": 2102, "strategy": "url-test"},
            {"name": "proto-hysteria2", "protocol": "hysteria2", "port": 1103, "socks_port": 2103, "strategy": "url-test"},
            {"name": "proto-vmess", "protocol": "vmess", "port": 1104, "socks_port": 2104, "strategy": "url-test"},
            {"name": "proto-trojan", "protocol": "trojan", "port": 1105, "socks_port": 2105, "strategy": "url-test"},
            {"name": "proto-ss", "protocol": "ss", "port": 1106, "socks_port": 2106, "strategy": "url-test"},
            {"name": "proto-anytls", "protocol": "anytls", "port": 1107, "socks_port": 2107, "strategy": "url-test"},
            {"name": "proto-tuic", "protocol": "tuic", "port": 1108, "socks_port": 2108, "strategy": "url-test"},
            {"name": "proto-privoxy", "protocol": "privoxy", "port": 1109, "socks_port": 2109, "strategy": "url-test"},
            {"name": "proto-burp", "protocol": "burp", "port": 1110, "socks_port": 2110, "strategy": "url-test"},
            {"name": "proto-quic", "protocol": "quic", "port": 1111, "socks_port": 2111, "strategy": "url-test"},
            {"name": "proto-pac", "protocol": "pac", "port": 1112, "socks_port": 2112, "strategy": "url-test"},
            {"name": "proto-http", "protocol": "http", "port": 1113, "socks_port": 2113, "strategy": "url-test"},
            {"name": "proto-socks5", "protocol": "socks5", "port": 1114, "socks_port": 2114, "strategy": "url-test"},
            {"name": "proto-v2ray", "protocol": "v2ray", "port": 1115, "socks_port": 2115, "strategy": "url-test"},
            {"name": "proto-socks", "protocol": "socks", "port": 1116, "socks_port": 2116, "strategy": "url-test"},
            {"name": "proto-mixed", "protocol": "mixed", "port": 1117, "socks_port": 2117, "strategy": "url-test"},
        ],
    },
    "layers": copy.deepcopy(LAYER_DEFAULTS),
    # Layers applied to every task by default. Task-level `chain:` overrides it.
    # Entries whose layer is not available (auto + closed port) are skipped, so
    # this is safe on a machine without Tor/DNS/V2Ray installed.
    "chain_layers": ["tor", "dnstunnel", "v2ray"],
    "tasks": [],
    "static_proxies": [],
    "shadowsocks": [],
    # Automatic dead/timed-out node pruning (after refresh/run/health tests).
    "prune": {
        "enabled": True,
        "after_refresh": True,
        "after_run": True,
        "after_test": True,
        "min_failures": 1,
        "max_remove_percent": 0,   # 0 = no cap; otherwise never remove more than N% per run
        # Nodes whose latest measured latency is above this (hard maximum
        # 650ms) are treated as dead/slow and removed too.
        "max_delay_ms": 650,
    },
    # Free low-latency Shadowsocks / V2Ray source discovery.
    "discovery": {
        "enabled": True,
        "max_ms": 650,
        "limit": 8,
        "timeout": 2.0,
        "workers": 16,
        "shadowsocks_sources": [
            "https://raw.githubusercontent.com/mahdibland/SSAggregator/master/sub/sub_merge.txt",
            "https://raw.githubusercontent.com/Pawdroid/Free-servers/main/sub",
            "https://raw.githubusercontent.com/roosterkid/openproxylist/main/V2RAY_RAW.txt",
        ],
        "v2ray_sources": [
            "https://raw.githubusercontent.com/mahdibland/V2RayAggregator/master/Eternity.txt",
            "https://raw.githubusercontent.com/Pawdroid/Free-servers/main/sub",
            "https://raw.githubusercontent.com/roosterkid/openproxylist/main/V2RAY_RAW.txt",
            "https://raw.githubusercontent.com/aiboboxx/v2rayfree/main/sub",
        ],
    },
    # Django dashboard (./proxbox-cli web / ./web.sh).  Bind to loopback if
    # you do not want the UI reachable from other machines.
    "web": {
        "host": "0.0.0.0",
        "port": 8009,
        "secret": "proxbox-web-change-me",
    },
}

STRATEGIES = ("url-test", "select", "fallback", "load-balance")
PROVIDER_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")
PROTOCOL_NAME_RE = re.compile(r"[^a-z0-9-]+")


class SettingsError(Exception):
    pass


def _deep_merge(base, user):
    """Recursively merge user values over defaults (dicts only)."""
    if isinstance(base, dict) and isinstance(user, dict):
        out = {k: copy.deepcopy(v) for k, v in base.items()}
        for key, value in user.items():
            if isinstance(out.get(key), dict) and isinstance(value, dict):
                out[key] = _deep_merge(out[key], value)
            else:
                out[key] = copy.deepcopy(value)
        return out
    return copy.deepcopy(user)


WILDCARD_BIND = {"", "*", "0.0.0.0", "::", "[::]"}


def connect_host(host) -> str:
    """Return a host local clients can connect to.

    Wildcard bind addresses (``0.0.0.0`` / ``::`` / ``*``) are reachable on
    every interface; local proxychains/test clients use loopback instead.
    """
    value = str(host or "").strip()
    return "127.0.0.1" if value in WILDCARD_BIND else value


def _bool(value, default=False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    return str(value).strip().lower() in ("1", "true", "yes", "on", "auto")


def _int(value, default, label="value") -> int:
    try:
        return int(value)
    except (TypeError, ValueError):
        raise SettingsError(f"{label} must be an integer")


def _as_list(value) -> list:
    if value is None or value == "":
        return []
    if isinstance(value, (list, tuple, set)):
        return list(value)
    if isinstance(value, str):
        return [part.strip() for part in value.split(",") if part.strip()]
    return [value]


def normalize_protocol(value) -> str:
    text = str(value or "").strip().lower()
    text = PROTOCOL_NAME_RE.sub("-", text)
    return PROTOCOL_ALIASES.get(text, text)


def _protocols_from(value, default=None) -> list[str]:
    out = []
    for item in _as_list(value if value is not None else default):
        proto = normalize_protocol(item)
        if proto and proto not in out:
            out.append(proto)
    return out


def load_settings(path: Path | None = None) -> dict:
    """Read settings.yaml, merge defaults, validate and expand derived tasks."""
    p = Path(path) if path else _settings_file()
    if not p.exists():
        raise SettingsError(
            f"settings file not found: {p}\n"
            f"Run './proxbox-cli setup' or reinstall the project."
        )
    with open(p, "r", encoding="utf-8") as f:
        user = yaml.safe_load(f) or {}

    merged = _deep_merge(DEFAULTS, user)
    _merge_discovered_sections(merged)

    # ---- general --------------------------------------------------------
    general = merged.setdefault("general", {})
    listen = str(general.get("listen") or "0.0.0.0").strip()
    if listen in ("", "*"):
        listen = "0.0.0.0"
    general["listen"] = listen
    general["controller_host"] = str(general.get("controller_host") or "127.0.0.1").strip()

    # ---- protocols ------------------------------------------------------
    protocols = merged.setdefault("protocols", {})
    protocols["enabled"] = _protocols_from(
        protocols.get("enabled"), FETCH_PROTOCOLS
    )
    protocols["max_per_provider"] = _int(
        protocols.get("max_per_provider", 400),
        400,
        "protocols.max_per_provider",
    )
    protocols["standalone"] = _normalize_standalone(protocols.get("standalone"))

    # ---- layers ---------------------------------------------------------
    layers = merged.setdefault("layers", {})
    for name, default in LAYER_DEFAULTS.items():
        layer = layers.get(name)
        if not isinstance(layer, dict):
            layer = copy.deepcopy(default)
            layers[name] = layer
        # keep defaults for anything the user did not set
        for key, value in default.items():
            layer.setdefault(key, copy.deepcopy(value))
        layer["enabled"] = _resolve_enabled(layer)
        for key in ("port", "listen_port", "socks_port", "port_offset"):
            layer[key] = _int(layer.get(key, default[key]), default[key], f"layers.{name}.{key}")
        layer["chain"] = _as_list(layer.get("chain"))
        layer["udp"] = _bool(layer.get("udp"), bool(default.get("udp")))
        if layer["kind"] not in ("socks5", "auto", "protocol"):
            raise SettingsError(
                f"layers.{name}.kind must be socks5, auto or protocol"
            )

    merged["chain_layers"] = [str(x) for x in _as_list(merged.get("chain_layers"))]

    # ---- tasks ----------------------------------------------------------
    raw_tasks = merged.get("tasks") or []
    if not raw_tasks:
        raise SettingsError(
            "no tasks defined in settings.yaml (at least one entry under 'tasks:' is required)"
        )
    for i, task in enumerate(raw_tasks, 1):
        if not isinstance(task, dict):
            raise SettingsError(f"task #{i} must be a mapping")
        for field in ("name", "port", "strategy"):
            if field not in task:
                raise SettingsError(f"task #{i} is missing required field '{field}'")

    # validate sources before deriving provider names
    sources = subscription_sources(merged)
    seen_sources = set()
    for i, src in enumerate(sources, 1):
        if not src.get("url"):
            raise SettingsError(f"subscription #{i} is missing 'url'")
        if src["name"] in seen_sources:
            raise SettingsError(f"duplicate subscription name: {src['name']}")
        seen_sources.add(src["name"])

    merged["tasks"] = _expand_tasks(merged, sources)

    # ---- validation -----------------------------------------------------
    _validate_tasks(merged["tasks"])
    _validate_fastest(merged["fastest"])
    _validate_prune(merged)
    _validate_discovery(merged)

    # Django dashboard defaults.
    web = merged.setdefault("web", {})
    for key, value in DEFAULTS["web"].items():
        web.setdefault(key, value)
    web["port"] = _int(web.get("port", 8009), 8009, "web.port")
    if not (1 <= web["port"] <= 65535):
        raise SettingsError("web.port out of range (1-65535)")
    web["host"] = str(web.get("host") or "0.0.0.0")
    web["secret"] = str(web.get("secret") or "")

    # Validate the Shadowsocks shortcut list.
    for i, ss in enumerate(merged.get("shadowsocks") or [], 1):
        for field in ("server", "port", "password"):
            if field not in ss:
                raise SettingsError(f"shadowsocks #{i} is missing '{field}'")

    return merged


def _merge_discovered_sections(merged: dict) -> None:
    """Merge the managed ``discovered:`` block into ``static_proxies``.

    The block is written by ``proxbox-cli discover --apply`` / the dashboard
    discovery button.  Keeping it separate lets us update discovered nodes
    without rewriting or losing the user's comments in settings.yaml.
    Discovered Shadowsocks and V2Ray entries are full mihomo proxy dicts; any
    discovery metadata (latency/source) is stripped before merging.
    """
    raw = merged.get("discovered")
    if not isinstance(raw, dict):
        return
    static = [dict(p) for p in (merged.get("static_proxies") or []) if isinstance(p, dict)]
    meta_keys = {
        "latency_ms", "latency", "ms", "free", "source", "source_url",
        "discovered", "kind", "section",
    }
    seen_keys: set[tuple] = set()
    names: set[str] = set()
    for proxy in static:
        name = str(proxy.get("name") or "")
        if name:
            names.add(name)
        seen_keys.add(
            (
                str(proxy.get("type") or ""),
                str(proxy.get("server") or ""),
                str(proxy.get("port") or ""),
                str(proxy.get("uuid") or proxy.get("password") or proxy.get("username") or ""),
            )
        )
    for section in ("shadowsocks", "v2ray"):
        entries = raw.get(section)
        if isinstance(entries, dict):
            entries = entries.get("proxies") or entries.get("servers") or entries.get("nodes") or []
        if not isinstance(entries, list):
            continue
        for item in entries:
            if not isinstance(item, dict):
                continue
            proxy = {k: v for k, v in item.items() if k not in meta_keys}
            if not proxy.get("name") or not proxy.get("server") or not proxy.get("port"):
                continue
            key = (
                str(proxy.get("type") or ""),
                str(proxy.get("server") or ""),
                str(proxy.get("port") or ""),
                str(proxy.get("uuid") or proxy.get("password") or proxy.get("username") or ""),
            )
            if key in seen_keys:
                continue
            name = str(proxy["name"])
            if name in names:
                i = 2
                while f"{name} #{i}" in names:
                    i += 1
                name = f"{name} #{i}"
                proxy["name"] = name
            names.add(name)
            seen_keys.add(key)
            static.append(proxy)
    merged["static_proxies"] = static


def _validate_prune(merged: dict) -> None:
    prune = merged.setdefault("prune", copy.deepcopy(DEFAULTS["prune"]))
    for key, value in DEFAULTS["prune"].items():
        prune.setdefault(key, copy.deepcopy(value))
    for key in ("enabled", "after_refresh", "after_run", "after_test"):
        prune[key] = _bool(prune.get(key), bool(DEFAULTS["prune"][key]))
    for key in ("min_failures", "max_remove_percent", "max_delay_ms"):
        prune[key] = _int(prune.get(key, DEFAULTS["prune"][key]), DEFAULTS["prune"][key], f"prune.{key}")
    if prune["min_failures"] < 1:
        raise SettingsError("prune.min_failures must be >= 1")
    if not (0 <= prune["max_remove_percent"] <= 100):
        raise SettingsError("prune.max_remove_percent must be between 0 and 100")
    # Hard policy: slow nodes above 650ms are always pruned; a lower cap is
    # allowed, but values <= 0 or above 650 are normalised to 650.
    if prune["max_delay_ms"] <= 0 or prune["max_delay_ms"] > 650:
        prune["max_delay_ms"] = 650


def _validate_discovery(merged: dict) -> None:
    disc = merged.setdefault("discovery", copy.deepcopy(DEFAULTS["discovery"]))
    for key, value in DEFAULTS["discovery"].items():
        disc.setdefault(key, copy.deepcopy(value))
    disc["enabled"] = _bool(disc.get("enabled"), True)
    disc["max_ms"] = _int(disc.get("max_ms", 650), 650, "discovery.max_ms")
    disc["limit"] = _int(disc.get("limit", 8), 8, "discovery.limit")
    if disc["max_ms"] < 1:
        raise SettingsError("discovery.max_ms must be >= 1")
    if disc["max_ms"] > 650:
        disc["max_ms"] = 650
    if disc["limit"] < 1:
        raise SettingsError("discovery.limit must be >= 1")
    try:
        disc["timeout"] = float(disc.get("timeout", 2.0))
    except (TypeError, ValueError):
        raise SettingsError("discovery.timeout must be a number")
    if disc["timeout"] <= 0:
        raise SettingsError("discovery.timeout must be > 0")
    disc["workers"] = _int(disc.get("workers", 16), 16, "discovery.workers")
    if disc["workers"] < 1:
        raise SettingsError("discovery.workers must be >= 1")
    for key in ("shadowsocks_sources", "v2ray_sources"):
        disc[key] = [str(item) for item in _as_list(disc.get(key)) if str(item).strip()]


def _resolve_enabled(layer: dict) -> bool:
    value = layer.get("enabled", False)
    if isinstance(value, str) and value.strip().lower() not in ("1", "true", "yes", "on", "false", "0", "no", "off", ""):
        if value.strip().lower() == "auto":
            return _port_open(str(layer.get("server") or "127.0.0.1"), int(layer.get("port") or 0))
    return _bool(value, False)


def _port_open(host: str, port: int, timeout: float = 0.2) -> bool:
    if not (1 <= port <= 65535):
        return False
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def _normalize_standalone(items) -> list[dict]:
    out = []
    for index, item in enumerate(_as_list(items), 1):
        if isinstance(item, str):
            item = {"protocol": item}
        if not isinstance(item, dict):
            raise SettingsError(f"protocols.standalone #{index} must be a mapping")
        proto = normalize_protocol(item.get("protocol") or item.get("name") or "")
        if not proto:
            raise SettingsError(f"protocols.standalone #{index} is missing 'protocol'")
        entry = dict(item)
        entry["protocol"] = proto
        entry["name"] = str(item.get("name") or f"proto-{proto}")
        entry.setdefault("strategy", "url-test")
        out.append(entry)
    return out


def _expand_tasks(s: dict, sources: list[dict]) -> list[dict]:
    """Add provider refs, protocol tasks, layer tasks and chained variants."""
    source_names = [src["name"] for src in sources]
    proto_names = protocol_provider_names(s)
    valid_providers = list(dict.fromkeys(source_names + proto_names))

    # ---- user tasks -----------------------------------------------------
    base: list[dict] = []
    for raw in s["tasks"]:
        task = dict(raw)
        proto = normalize_protocol(task.get("protocol") or "")
        if proto:
            provider = f"proto-{proto}"
            if provider not in valid_providers:
                raise SettingsError(
                    f"task '{task['name']}': protocol '{proto}' is not enabled "
                    f"(enable it under protocols.enabled)"
                )
            task["protocol"] = proto
            task["providers"] = [provider]
        elif task.get("providers"):
            task["providers"] = [str(p) for p in _as_list(task.get("providers"))]
            unknown = [p for p in task["providers"] if p not in valid_providers]
            if unknown:
                raise SettingsError(
                    f"task '{task['name']}': unknown provider(s) {unknown}; "
                    f"known: {valid_providers}"
                )
        else:
            task["providers"] = list(source_names)
        task["managed"] = _bool(task.get("managed"), True)
        task.setdefault("kind", "task")
        base.append(task)

    # ---- standalone protocol configs -----------------------------------
    for item in s["protocols"]["standalone"]:
        proto = normalize_protocol(item["protocol"])
        if proto != "reality" and proto not in s["protocols"]["enabled"]:
            raise SettingsError(
                f"protocols.standalone '{item['name']}': protocol '{proto}' "
                "is not listed under protocols.enabled"
            )
        for field in ("port", "strategy"):
            if field not in item:
                raise SettingsError(
                    f"protocols.standalone '{item['name']}' is missing '{field}'"
                )
        task = {
            "name": str(item["name"]),
            "port": item["port"],
            "socks_port": item.get("socks_port"),
            "strategy": item["strategy"],
            "filter": item.get("filter", ""),
            "protocol": proto,
            "providers": [f"proto-{proto}"],
            "managed": True,
            "kind": "protocol",
        }
        if item.get("lb_strategy"):
            task["lb_strategy"] = item["lb_strategy"]
        base.append(task)

    # ---- external transport layers (standalone use) --------------------
    layer_tasks: list[dict] = []
    for name, layer in s["layers"].items():
        if not layer.get("enabled"):
            continue
        kind = layer["kind"]
        task = {
            "name": f"layer-{name}",
            "port": layer["listen_port"],
            "socks_port": layer["socks_port"],
            "strategy": "select",
            "filter": "",
            "providers": [],
            "managed": False,
            "kind": "layer",
            "layer": name,
        }
        if kind == "protocol":
            protos = _protocols_from(layer.get("protocols") or ["reality"])
            task["protocols"] = protos
            task["providers"] = [f"proto-{p}" for p in protos]
            task["strategy"] = layer.get("strategy", "url-test")
            task["managed"] = True
        layer_tasks.append(task)

    # ---- combined configs: every task through an enabled layer ----------
    enabled_layers = {
        name: layer for name, layer in s["layers"].items() if layer.get("enabled")
    }
    # A layer may also request its own targets: `chain: all` or a task list.
    layer_targets: dict[str, set[str] | None] = {}
    for name, layer in s["layers"].items():
        targets = _as_list(layer.get("chain"))
        if not targets:
            continue
        if {"all", "*"} & set(targets):
            layer_targets[name] = None
        else:
            layer_targets[name] = set(targets)

    chained: list[dict] = []
    for task in base:
        chain = task.get("chain") if "chain" in task else s.get("chain_layers")
        chain = _as_list(chain)
        for layer_name, targets in layer_targets.items():
            if layer_name in chain:
                continue
            if (targets is None or task["name"] in targets) and layer_name in enabled_layers:
                chain.append(layer_name)
        for layer_name in chain:
            layer_name = str(layer_name)
            if layer_name not in s["layers"]:
                raise SettingsError(
                    f"task '{task['name']}': unknown chain layer '{layer_name}'"
                )
            layer = enabled_layers.get(layer_name)
            if layer is None:
                # Layer not available on this machine (enabled: auto + port
                # closed). Keep the task unattached instead of failing the
                # whole project; it appears automatically once the layer is up.
                continue
            offset = int(layer["port_offset"])
            port = int(task["port"]) + offset
            socks = task.get("socks_port")
            socks = int(socks) + offset if socks else None
            child = dict(task)
            child.update(
                name=f"{task['name']}-via-{layer_name}",
                port=port,
                socks_port=socks,
                providers=[f"{p}__{layer_name}" for p in task["providers"]],
                managed=True,
                kind="chain",
                layer=layer_name,
                chain_of=task["name"],
            )
            # do not inherit the task-level chain recursively
            child.pop("chain", None)
            chained.append(child)

    return base + layer_tasks + chained


def _validate_tasks(tasks: list[dict]) -> None:
    names: list[str] = []
    ports: list[int] = []
    for index, task in enumerate(tasks, 1):
        name = str(task.get("name") or "")
        if not name:
            raise SettingsError(f"task #{index} has an empty name")
        if task["strategy"] not in STRATEGIES:
            raise SettingsError(
                f"task '{name}': strategy must be one of {', '.join(STRATEGIES)}"
            )
        task["port"] = _int(task.get("port"), 0, f"task '{name}' port")
        if not (1024 <= task["port"] <= 65535):
            raise SettingsError(
                f"task '{name}': port {task['port']} out of range (use 1024-65535)"
            )
        if task.get("socks_port") is not None:
            task["socks_port"] = _int(
                task["socks_port"], 0, f"task '{name}' socks_port"
            )
            if not (1024 <= task["socks_port"] <= 65535):
                raise SettingsError(
                    f"task '{name}': socks_port {task['socks_port']} out of range (1024-65535)"
                )
        if name in names:
            raise SettingsError(f"duplicate task name: {name}")
        names.append(name)
        ports.append(task["port"])
        if task.get("socks_port"):
            ports.append(task["socks_port"])
    if len(ports) != len(set(ports)):
        dupes = sorted({p for p in ports if ports.count(p) > 1})
        raise SettingsError(
            "duplicate ports across tasks (including generated layer/chain tasks): "
            f"{dupes}. Change the task port, layer port_offset or layer listen_port."
        )


def _validate_fastest(fast: dict) -> None:
    """Coerce numeric fastest-policy fields and reject impossible values."""
    ints = (
        "tolerance_ms",
        "stale_after_seconds",
        "top_n",
        "max_delay_ms",
        "slower_margin_ms",
        "watchdog_minutes",
    )
    for key in ints:
        fast[key] = _int(fast.get(key, DEFAULTS["fastest"][key]), DEFAULTS["fastest"][key], f"fastest.{key}")
    if fast["tolerance_ms"] < 0:
        raise SettingsError("fastest.tolerance_ms must be >= 0")
    if fast["top_n"] < 1:
        raise SettingsError("fastest.top_n must be >= 1")
    if fast["watchdog_minutes"] < 1:
        raise SettingsError("fastest.watchdog_minutes must be >= 1")
    # Never use nodes above 650ms.  A stricter (lower) limit is preserved;
    # 0/negative/no-limit and anything above 650 clamp to the hard 650ms cap.
    if fast["max_delay_ms"] <= 0 or fast["max_delay_ms"] > 650:
        fast["max_delay_ms"] = 650


# --------------------------------------------------------------- providers

def protocol_provider_names(s: dict) -> list[str]:
    """Return the deterministic per-protocol provider names.

    ``proto-reality`` is always present: it is the VLESS subset that carries
    XTLS-Reality parameters.
    """
    protocols = s.setdefault("protocols", {})
    enabled = _protocols_from(protocols.get("enabled"), FETCH_PROTOCOLS)
    names: list[str] = []
    for proto in list(enabled) + ["reality"]:
        provider = f"proto-{proto}"
        if provider not in names:
            names.append(provider)
    return names


def provider_names(s: dict) -> list[str]:
    """Every base provider (sources + protocols), in a stable order."""
    return [src["name"] for src in subscription_sources(s)] + protocol_provider_names(s)


def subscription_sources(s: dict) -> list[dict]:
    """Return every configured subscription as a normalized provider dict.

    New style: a ``subscriptions:`` list (one provider per entry).
    Old style: a single ``subscription:`` mapping — still fully supported.
    """
    raw = s.get("subscriptions") or []
    base = s.get("subscription") or DEFAULTS["subscription"]
    if not raw:
        raw = [{"name": "shadowmere", **base}]

    out = []
    for i, item in enumerate(raw, 1):
        item = dict(item or {})
        if item.get("enabled") is False:
            continue
        name = str(item.get("name") or f"source{i}")
        name = PROVIDER_NAME_RE.sub("_", name).strip("_") or f"source{i}"
        protocols = _protocols_from(item.get("protocols"), FETCH_PROTOCOLS)
        # reality is derived from vless; never request it from a source
        protocols = [p for p in protocols if p != "reality"]
        default_protocol = normalize_protocol(
            item.get("default_protocol") or item.get("plain_scheme") or "http"
        ) or "http"
        label = normalize_protocol(item.get("label") or "")
        ports: list[int] = []
        for value in _as_list(item.get("ports")):
            try:
                port = int(value)
            except (TypeError, ValueError):
                raise SettingsError(f"subscription '{name}': ports must be integers")
            if not (1 <= port <= 65535):
                raise SettingsError(f"subscription '{name}': port {port} out of range")
            if port not in ports:
                ports.append(port)
        try:
            max_nodes = int(item.get("max_nodes", base.get("max_nodes", 200)))
        except (TypeError, ValueError):
            raise SettingsError(f"subscription '{name}': max_nodes must be an integer")
        out.append(
            {
                "name": name,
                "url": item.get("url") or "",
                "mirror_url": item.get("mirror_url", base.get("mirror_url")),
                "user_agent": item.get("user_agent") or base.get("user_agent"),
                "interval_seconds": int(
                    item.get("interval_seconds", base.get("interval_seconds", 1800))
                ),
                "exclude_filter": item.get(
                    "exclude_filter", base.get("exclude_filter", "")
                ),
                "protocols": protocols or list(FETCH_PROTOCOLS),
                "default_protocol": default_protocol,
                "label": label,
                "ports": ports,
                "max_nodes": max(0, max_nodes),
            }
        )
    return out


def _settings_file() -> Path:
    from .paths import SETTINGS_FILE  # local import to avoid cycle

    return SETTINGS_FILE
