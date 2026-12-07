"""Load and validate settings.yaml (the single user-editable file)."""
import re
from pathlib import Path

import yaml

DEFAULTS = {
    "subscription": {
        "url": "https://shadowmere.xyz/api/b64sub/",
        "mirror_url": "https://old.shadowmere.akiel.dev/api/b64sub",
        "user_agent": (
            "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
            "(KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        ),
        "interval_seconds": 1800,
        "exclude_filter": "",
    },
    # Optional: several sources at once. Each entry becomes its own mihomo
    # proxy-provider; all of them feed every task group. If empty, the single
    # `subscription:` block above is used (kept for backwards compatibility).
    "subscriptions": [],
    "general": {
        "listen": "127.0.0.1",
        "log_level": "info",
        "controller_host": "127.0.0.1",
        "controller_port": 9090,
        "controller_secret": "proxbox-change-me",
        "health_check_url": "https://www.gstatic.com/generate_204",
        "health_check_interval": 300,
    },
    # Fastest-server policy. Every generated group prefers the alive node with
    # the lowest latency (ms); `proxbox-cli fastest/maintain` enforce it live.
    "fastest": {
        "enabled": True,
        "tolerance_ms": 0,
        "lazy": False,
        "stale_after_seconds": 600,
        "top_n": 15,
        "max_delay_ms": 0,
        "replace_slower": True,
        "slower_margin_ms": 50,
        "watchdog_minutes": 2,
    },
    "tasks": [],
    # Your own dedicated proxies. `static_proxies` accepts full mihomo proxy
    # dicts; `shadowsocks` is a shorter shortcut for plain SS servers.
    "static_proxies": [],
    "shadowsocks": [],
}

STRATEGIES = ("url-test", "select", "fallback", "load-balance")
PROVIDER_NAME_RE = re.compile(r"[^A-Za-z0-9_.-]+")


class SettingsError(Exception):
    pass


def load_settings(path: Path | None = None) -> dict:
    """Read settings.yaml, merge shallowly with defaults, validate tasks."""
    p = Path(path) if path else _settings_file()
    if not p.exists():
        raise SettingsError(
            f"settings file not found: {p}\n"
            f"Run './proxbox-cli setup' or reinstall the project."
        )
    with open(p, "r", encoding="utf-8") as f:
        user = yaml.safe_load(f) or {}

    merged = {}
    for key, default_value in DEFAULTS.items():
        merged[key] = {**default_value, **(user.get(key) or {})} if isinstance(
            default_value, dict
        ) else user.get(key, default_value)

    tasks = merged.get("tasks") or []
    if not tasks:
        raise SettingsError(
            "no tasks defined in settings.yaml (at least one entry under 'tasks:' is required)"
        )

    names, ports, socks_ports = [], [], []
    for i, t in enumerate(tasks, 1):
        for field in ("name", "port", "strategy"):
            if field not in t:
                raise SettingsError(f"task #{i} is missing required field '{field}'")
        if t["strategy"] not in STRATEGIES:
            raise SettingsError(
                f"task '{t['name']}': strategy must be one of {', '.join(STRATEGIES)}"
            )
        try:
            t["port"] = int(t["port"])
        except (TypeError, ValueError):
            raise SettingsError(f"task '{t['name']}': port must be an integer")
        if not (1024 <= t["port"] <= 65535):
            raise SettingsError(
                f"task '{t['name']}': port {t['port']} out of range (use 1024-65535)"
            )
        if t["name"] in names:
            raise SettingsError(f"duplicate task name: {t['name']}")
        if t.get("socks_port") is not None:
            try:
                t["socks_port"] = int(t["socks_port"])
            except (TypeError, ValueError):
                raise SettingsError(f"task '{t['name']}': socks_port must be an integer")
            if not (1024 <= t["socks_port"] <= 65535):
                raise SettingsError(
                    f"task '{t['name']}': socks_port {t['socks_port']} out of range (1024-65535)"
                )
            socks_ports.append(t["socks_port"])
        names.append(t["name"])
        ports.append(t["port"])

    all_ports = ports + socks_ports
    if len(all_ports) != len(set(all_ports)):
        raise SettingsError(f"duplicate ports in tasks/socks_port: {all_ports}")

    # Validate each optional subscription entry.
    seen = set()
    for i, src in enumerate(subscription_sources(merged), 1):
        if not src.get("url"):
            raise SettingsError(f"subscription #{i} is missing 'url'")
        if src["name"] in seen:
            raise SettingsError(f"duplicate subscription name: {src['name']}")
        seen.add(src["name"])

    # Validate the Shadowsocks shortcut list.
    for i, ss in enumerate(merged.get("shadowsocks") or [], 1):
        for field in ("server", "port", "password"):
            if field not in ss:
                raise SettingsError(f"shadowsocks #{i} is missing '{field}'")

    _validate_fastest(merged["fastest"])
    return merged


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
        try:
            fast[key] = int(fast.get(key, DEFAULTS["fastest"][key]))
        except (TypeError, ValueError):
            raise SettingsError(f"fastest.{key} must be an integer")
    if fast["tolerance_ms"] < 0:
        raise SettingsError("fastest.tolerance_ms must be >= 0")
    if fast["top_n"] < 1:
        raise SettingsError("fastest.top_n must be >= 1")
    if fast["watchdog_minutes"] < 1:
        raise SettingsError("fastest.watchdog_minutes must be >= 1")


def subscription_sources(s: dict) -> list[dict]:
    """Return every configured subscription as a normalized provider dict.

    New style: a `subscriptions:` list (one provider per entry).
    Old style: a single `subscription:` mapping — still fully supported.
    """
    raw = s.get("subscriptions") or []
    if not raw:
        sub = s["subscription"]
        raw = [{"name": "shadowmere", **sub}]

    base = s["subscription"]
    out = []
    for i, item in enumerate(raw, 1):
        item = dict(item or {})
        name = str(item.get("name") or f"source{i}")
        name = PROVIDER_NAME_RE.sub("_", name).strip("_") or f"source{i}"
        out.append(
            {
                "name": name,
                "url": item.get("url") or "",
                "mirror_url": item.get("mirror_url", base.get("mirror_url")),
                "user_agent": item.get("user_agent") or base["user_agent"],
                "interval_seconds": int(
                    item.get("interval_seconds", base.get("interval_seconds", 1800))
                ),
                "exclude_filter": item.get(
                    "exclude_filter", base.get("exclude_filter", "")
                ),
            }
        )
    return out


def _settings_file() -> Path:
    from .paths import SETTINGS_FILE  # local import to avoid cycle
    return SETTINGS_FILE
