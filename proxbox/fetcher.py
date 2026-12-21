"""Download, parse and cache subscription sources.

A free subscription nowadays is a mix of Shadowsocks, VMess, VLESS
(including XTLS-Reality), Trojan, Hysteria2, TUIC, AnyTLS and Clash YAML.
This module downloads every configured source with Python (which survives
strict CDN checks where mihomo's Go TLS client sometimes does not), sanitises
the nodes, and writes:

* ``runtime/providers/<source>.yaml``      one provider per source
* ``runtime/providers/proto-<protocol>.yaml`` aggregated per protocol
* ``runtime/providers/proto-reality.yaml``  the VLESS Reality subset

The per-protocol files are what the generated ``proto-*`` and ``layer-*``
groups consume, so adding a protocol never changes the rest of the project.

Offline mode (``refresh_sources(..., offline=True)``) never touches the
network: it keeps the existing cache and, when the cache is missing, restores
the bundled ``seeds/providers/*.yaml`` files.
"""
from __future__ import annotations

import os
import re
import urllib.request

import yaml

from .paths import PROVIDERS_DIR, SEEDS_DIR, ensure_dirs
from .protocols import (
    decode_subscription_body,
    dedupe,
    is_quic,
    is_reality,
    parse_subscription,
    parse_uri,
    protocol_matches,
    protocol_of,
    sanitize_proxy,
)
from .settings import (
    FETCH_PROTOCOLS,
    protocol_provider_names,
    subscription_sources,
)

PROTO_ORDER = tuple(FETCH_PROTOCOLS)


# --------------------------------------------------------------- networking

def fetch_text(url: str, user_agent: str, timeout: int = 30) -> str:
    """GET a URL with a browser-like UA (some free CDNs require it)."""
    req = urllib.request.Request(
        url, headers={"User-Agent": user_agent, "Accept": "*/*"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status} from {url}")
        return resp.read().decode("utf-8", "replace")


def _urls(src: dict) -> list[str]:
    out = [src.get("url"), src.get("mirror_url")]
    out.extend(src.get("mirrors") or [])
    return [u for u in out if u]


def fetch_source(src: dict, timeout: int = 30) -> tuple[str, str]:
    """Fetch one source, trying its main URL then every mirror."""
    last_err = None
    for url in _urls(src):
        try:
            return fetch_text(url, src["user_agent"], timeout), url
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"source '{src['name']}' unreachable: {last_err}")


def fetch_subscription(settings: dict, timeout: int = 30) -> tuple[str, str]:
    """Fetch the first reachable source. Returns (body, source_url)."""
    last_err = None
    for src in subscription_sources(settings):
        try:
            return fetch_source(src, timeout)
        except Exception as e:  # noqa: BLE001
            last_err = e
    raise RuntimeError(f"subscription unreachable: {last_err}")


# ------------------------------------------------------------------ parsing

def _looks_like_yaml(text: str) -> bool:
    head = text[:4000]
    if re.search(r"(?m)^\s*proxies\s*:", head):
        return True
    return head.lstrip().startswith(("{", "proxies"))


def _yaml_proxies(body: str) -> list[dict] | None:
    """Return a Clash ``proxies:`` list, or None when the body is not YAML."""
    if not _looks_like_yaml(body):
        return None
    try:
        data = yaml.safe_load(body)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(data, dict) or not isinstance(data.get("proxies"), list):
        return None
    proxies = []
    for raw in data["proxies"]:
        proxy = sanitize_proxy(raw if isinstance(raw, dict) else None)
        if proxy:
            proxies.append(proxy)
    return proxies


def _apply_filter(proxies: list[dict], exclude_filter: str = "", ports=None) -> list[dict]:
    out = proxies
    if ports:
        allowed = {int(p) for p in ports}
        out = [p for p in out if int(p.get("port") or 0) in allowed]
    if not exclude_filter:
        return out
    try:
        rx = re.compile(exclude_filter)
    except re.error:
        rx = re.compile(re.escape(exclude_filter))
    return [p for p in out if not rx.search(p.get("name", ""))]


def _cap_proxies(proxies: list[dict], max_nodes: int) -> list[dict]:
    """Balance a source across protocols so one huge list cannot flood it."""
    if max_nodes <= 0 or len(proxies) <= max_nodes:
        return proxies
    groups: dict[str, list[dict]] = {}
    for proxy in proxies:
        groups.setdefault(protocol_of(proxy), []).append(proxy)
    per_type = max(15, max_nodes // max(1, len(groups)))
    out: list[dict] = []
    leftovers: list[dict] = []
    for items in groups.values():
        out.extend(items[:per_type])
        leftovers.extend(items[per_type:])
    if len(out) < max_nodes:
        out.extend(leftovers[: max_nodes - len(out)])
    return out[:max_nodes]


def body_to_proxies(
    body: str,
    exclude_filter: str = "",
    protocols: list[str] | tuple[str, ...] | None = None,
    max_nodes: int = 0,
    plain_scheme: str = "http",
    label: str = "",
    ports: list[int] | tuple[int, ...] | None = None,
) -> list[dict]:
    """Turn a subscription body (Clash YAML or share-link list) into proxies."""
    wanted = {str(p).lower() for p in (protocols or FETCH_PROTOCOLS) if p != "reality"}
    proxies = _yaml_proxies(body)
    if proxies is None:
        proxies = parse_subscription(body, tuple(wanted), plain_scheme=plain_scheme)
    if label:
        # A source can force one protocol label (e.g. a Burp-compatible HTTP
        # list).  The wire type stays "http"/"socks5" so mihomo can use it.
        for proxy in proxies:
            proxy["protocol"] = label
    proxies = [p for p in proxies if protocol_matches(p, wanted)]
    proxies = _apply_filter(proxies, exclude_filter, ports)
    proxies = _cap_proxies(proxies, max_nodes)
    return dedupe(proxies)


def decode_subscription(body: str) -> list[str]:
    """Decode a base64 (or plain) subscription payload into URI lines."""
    text = decode_subscription_body(body)
    return [ln.strip() for ln in text.splitlines() if "://" in ln and not ln.startswith("#")]


# --------------------------------------------------------------- providers

def provider_file(name: str):
    return PROVIDERS_DIR / f"{name}.yaml"


def count_provider(path) -> int:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return 0
    return len([p for p in (data.get("proxies") or []) if isinstance(p, dict)])


def write_provider_file(name: str, proxies: list[dict]) -> str:
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    path = provider_file(name)
    tmp = path.with_suffix(".yaml.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(
            {"proxies": proxies},
            f,
            allow_unicode=True,
            sort_keys=False,
            default_flow_style=False,
        )
    os.replace(tmp, path)
    return str(path)


def _load_provider(path) -> list[dict]:
    try:
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    except Exception:  # noqa: BLE001
        return []
    return [p for p in (data.get("proxies") or []) if isinstance(p, dict)]


def rebuild_protocol_providers(s: dict) -> dict[str, int]:
    """Aggregate every source cache into ``proto-<protocol>.yaml`` files.

    This is cheap (local files only), runs on every setup/update, and also
    repairs the protocol files in offline mode.
    """
    ensure_dirs()
    limits = int((s.get("protocols") or {}).get("max_per_provider", 400))
    buckets: dict[str, list[dict]] = {name: [] for name in protocol_provider_names(s)}

    for src in subscription_sources(s):
        for proxy in _load_provider(provider_file(src["name"])):
            ptype = str(proxy.get("type") or "").lower()
            label = protocol_of(proxy)
            labels = {ptype, label}
            if ptype in ("vless", "vmess") or is_reality(proxy):
                labels.add("v2ray")
            if ptype in ("socks5", "socks4") or label in ("socks", "socks5"):
                labels.add("socks")
            if ptype in ("socks5", "socks4"):
                labels.add("socks5")
            if is_reality(proxy):
                labels.add("reality")
            if is_quic(proxy):
                labels.add("quic")
            for item in labels:
                bucket = f"proto-{item}"
                if bucket in buckets:
                    buckets[bucket].append(proxy)

    counts: dict[str, int] = {}
    for name, items in buckets.items():
        items = dedupe(items)
        if limits > 0:
            items = _cap_proxies(items, limits)
        write_provider_file(name, items)
        counts[name] = len(items)
    return counts


def restore_seeds(s: dict, force: bool = False) -> list[str]:
    """Copy bundled seed providers into runtime when the cache is missing."""
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    if not SEEDS_DIR.is_dir():
        return written
    wanted = {src["name"] for src in subscription_sources(s)}
    wanted.update(protocol_provider_names(s))
    for seed in sorted(SEEDS_DIR.glob("*.yaml")):
        name = seed.stem
        if name not in wanted:
            continue
        dest = provider_file(name)
        if force or not dest.exists() or count_provider(dest) == 0:
            dest.write_bytes(seed.read_bytes())
            written.append(str(dest))
    return written


# ---------------------------------------------------------------- refresh

def refresh_sources(
    settings: dict,
    timeout: int = 30,
    offline: bool = False,
    only_names: set[str] | list[str] | tuple[str, ...] | None = None,
    progress=None,
) -> list[dict]:
    """Download every configured source and rewrite its local provider file.

    A failed source never destroys its previous cache — the old file stays.
    In offline mode nothing is downloaded; cached/seed files are used.
    ``only_names`` restricts the refresh to the given provider/source names
    (used by the dashboard's per-protocol refresh button).
    ``progress(result)`` is called after every source (dashboard live status).
    Returns one result dict per source: {name, ok, nodes, error, offline}.
    """
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    if offline:
        restore_seeds(settings)
    wanted_names = {str(n) for n in only_names} if only_names else None

    results: list[dict] = []

    def record(result: dict) -> None:
        results.append(result)
        if progress is not None:
            try:
                progress(result)
            except Exception:  # noqa: BLE001 — progress reporting must never break a refresh
                pass

    for src in subscription_sources(settings):
        if wanted_names is not None and src["name"] not in wanted_names:
            continue
        if offline:
            path = provider_file(src["name"])
            nodes = count_provider(path)
            if nodes > 0:
                record(
                    {
                        "name": src["name"],
                        "ok": True,
                        "nodes": nodes,
                        "path": str(path),
                        "url": "offline cache",
                        "offline": True,
                    }
                )
            else:
                record(
                    {
                        "name": src["name"],
                        "ok": False,
                        "nodes": 0,
                        "error": "offline mode and no cached/seed provider file",
                        "offline": True,
                    }
                )
            continue
        try:
            body, used_url = fetch_source(src, timeout)
            proxies = body_to_proxies(
                body,
                exclude_filter=src.get("exclude_filter", ""),
                protocols=src.get("protocols"),
                max_nodes=src.get("max_nodes", 0),
                plain_scheme=src.get("default_protocol", "http"),
                label=src.get("label", ""),
                ports=src.get("ports"),
            )
            if not proxies:
                raise RuntimeError("no usable proxy parsed from source")
            path = write_provider_file(src["name"], proxies)
            record(
                {
                    "name": src["name"],
                    "ok": True,
                    "nodes": len(proxies),
                    "path": path,
                    "url": used_url,
                }
            )
        except Exception as e:  # noqa: BLE001
            record({"name": src["name"], "ok": False, "nodes": 0, "error": str(e)})

    # Keep the protocol providers in sync even when every download failed or
    # when running completely offline.
    try:
        rebuild_protocol_providers(settings)
    except Exception:  # noqa: BLE001 — provider files are best effort
        pass
    return results


def source_summary(settings: dict, offline: bool = False, timeout: int = 30) -> dict:
    """Fetch + parse (or read cached) sources; return protocol statistics."""
    sources = subscription_sources(settings)
    if offline:
        proxies = []
        used = "offline cache"
        for src in sources:
            proxies.extend(_load_provider(provider_file(src["name"])))
    else:
        body, used = fetch_subscription(settings, timeout)
        proxies = body_to_proxies(body)
        if not proxies:
            raise RuntimeError("no usable proxy parsed from subscription")

    by_type: dict[str, int] = {}
    countries: dict[str, int] = {}
    for p in proxies:
        label = protocol_of(p) or p["type"]
        by_type[label] = by_type.get(label, 0) + 1
        key = p["name"].strip()[:24]
        countries[key] = countries.get(key, 0) + 1
    return {
        "source": used,
        "total_lines": len(decode_subscription(body if not offline else "")),
        "parsed_nodes": len(proxies),
        "by_type": dict(sorted(by_type.items())),
        "sample_countries": dict(sorted(countries.items(), key=lambda kv: -kv[1])[:10]),
    }


def export_seeds(s: dict, max_nodes: int = 0) -> list[str]:
    """Copy the current provider cache into seeds/ for offline reinstall."""
    ensure_dirs()
    SEEDS_DIR.mkdir(parents=True, exist_ok=True)
    written: list[str] = []
    for name in [src["name"] for src in subscription_sources(s)] + protocol_provider_names(s):
        src = provider_file(name)
        if not src.exists():
            continue
        proxies = _load_provider(src)
        if not proxies:
            continue
        if max_nodes > 0:
            proxies = _cap_proxies(proxies, max_nodes)
        proxies = dedupe(proxies)
        if not proxies:
            continue
        dest = SEEDS_DIR / f"{name}.yaml"
        dest.write_text(
            yaml.safe_dump(
                {"proxies": proxies},
                allow_unicode=True,
                sort_keys=False,
                default_flow_style=False,
            ),
            encoding="utf-8",
        )
        written.append(str(dest))
    return written
