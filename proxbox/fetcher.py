"""Download, parse and cache subscription sources.

mihomo itself can pull HTTP providers, but on some networks its Go TLS
client cannot reach Cloudflare (TLS handshake timeouts) while Python/curl
work fine. So ProxBox downloads each source itself, converts it to a clean
mihomo `proxies:` YAML file and points mihomo at that local file. This also
makes every source independently refreshable and inspectable.
"""
import base64
import os
import re
import urllib.parse
import urllib.request

import yaml

from . import PROVIDER_NAME  # noqa: F401  (kept for future use)
from .paths import PROVIDERS_DIR, ensure_dirs
from .settings import subscription_sources

SS_PREFIX = "ss://"


def fetch_text(url: str, user_agent: str, timeout: int = 30) -> str:
    """GET a URL with a browser-like UA (Cloudflare requires it)."""
    req = urllib.request.Request(url, headers={"User-Agent": user_agent, "Accept": "*/*"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        if resp.status != 200:
            raise RuntimeError(f"HTTP {resp.status} from {url}")
        return resp.read().decode("utf-8", "replace")


def fetch_source(src: dict, timeout: int = 30) -> tuple[str, str]:
    """Fetch one source, trying its main URL then its mirror."""
    last_err = None
    for url in (src["url"], src.get("mirror_url")):
        if not url:
            continue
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


def decode_subscription(body: str) -> list[str]:
    """Decode base64 (or plain) subscription payload into ss:// lines."""
    text = body.strip()
    try:
        padded = text + "=" * (-len(text) % 4)
        raw = base64.b64decode(padded, validate=False)
        decoded = raw.decode("utf-8", "replace")
    except Exception:  # noqa: BLE001
        decoded = text  # some providers return plain lists
    return [ln.strip() for ln in decoded.splitlines() if ln.strip().lower().startswith(SS_PREFIX)]


def parse_ss_uri(uri: str) -> dict | None:
    """Parse SIP002-style  ss://BASE64(method:pass)@host:port#name  URIs."""
    try:
        rest = uri[len(SS_PREFIX):]
        name = ""
        if "#" in rest:
            rest, name = rest.split("#", 1)
        name = urllib.parse.unquote(name).strip()

        userinfo, hostport = rest.rsplit("@", 1)
        try:
            padded = userinfo + "=" * (-len(userinfo) % 4)
            method, password = base64.b64decode(padded, validate=False).decode().split(":", 1)
        except Exception:  # noqa: BLE001
            method, password = urllib.parse.unquote(userinfo).split(":", 1)

        host, port = hostport.rsplit(":", 1)
        return {
            "name": name or f"{host}:{port}",
            "server": host,
            "port": int(port),
            "method": method,
            "password": password,
        }
    except Exception:  # noqa: BLE001
        return None  # skip malformed entries


def body_to_proxies(body: str, exclude_filter: str = "") -> list[dict]:
    """Turn a subscription body (base64 ss:// list OR clash yaml) into
    mihomo proxy dicts."""
    text = body.strip()

    # 1) Clash-style YAML providers already contain a ready-made proxies list.
    try:
        data = yaml.safe_load(text)
        if isinstance(data, dict) and isinstance(data.get("proxies"), list):
            proxies = [dict(p) for p in data["proxies"] if isinstance(p, dict) and p.get("name")]
            return _dedupe(_apply_filter(proxies, exclude_filter))
    except Exception:  # noqa: BLE001
        pass

    # 2) Base64 / plain ss:// list
    proxies = []
    for uri in decode_subscription(body):
        node = parse_ss_uri(uri)
        if not node:
            continue
        proxies.append(
            {
                "name": node["name"],
                "type": "ss",
                "server": node["server"],
                "port": node["port"],
                "cipher": node["method"],
                "password": node["password"],
                "udp": True,
            }
        )
    return _dedupe(_apply_filter(proxies, exclude_filter))


def _apply_filter(proxies: list[dict], exclude_filter: str) -> list[dict]:
    if not exclude_filter:
        return proxies
    rx = re.compile(exclude_filter)
    return [p for p in proxies if not rx.search(p.get("name", ""))]


def _dedupe(proxies: list[dict]) -> list[dict]:
    """mihomo dislikes duplicate proxy names inside one provider."""
    seen: dict[str, int] = {}
    out = []
    for p in proxies:
        name = p["name"]
        if name in seen:
            seen[name] += 1
            p = dict(p, name=f"{name}-dup{seen[name]}")
        else:
            seen[name] = 0
        out.append(p)
    return out


def provider_file(name: str):
    return PROVIDERS_DIR / f"{name}.yaml"


def write_provider_file(name: str, proxies: list[dict]) -> str:
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    path = provider_file(name)
    tmp = path.with_suffix(".yaml.tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        yaml.safe_dump(
            {"proxies": proxies}, f, allow_unicode=True, sort_keys=False, default_flow_style=False
        )
    os.replace(tmp, path)
    return str(path)


def refresh_sources(settings: dict, timeout: int = 30) -> list[dict]:
    """Download every configured source and rewrite its local provider file.

    A failed source never destroys its previous cache — the old file stays.
    Returns one result dict per source: {name, ok, nodes, error}.
    """
    ensure_dirs()
    PROVIDERS_DIR.mkdir(parents=True, exist_ok=True)
    results = []
    for src in subscription_sources(settings):
        try:
            body, used_url = fetch_source(src, timeout)
            proxies = body_to_proxies(body, src.get("exclude_filter", ""))
            if not proxies:
                raise RuntimeError("no usable proxy parsed from source")
            path = write_provider_file(src["name"], proxies)
            results.append(
                {"name": src["name"], "ok": True, "nodes": len(proxies), "path": path, "url": used_url}
            )
        except Exception as e:  # noqa: BLE001
            results.append({"name": src["name"], "ok": False, "nodes": 0, "error": str(e)})
    return results


def source_summary(settings: dict) -> dict:
    """Fetch + parse the first reachable subscription; return stats."""
    body, source = fetch_subscription(settings)
    proxies = body_to_proxies(body)
    countries: dict[str, int] = {}
    for p in proxies:
        key = p["name"].strip()[:24]
        countries[key] = countries.get(key, 0) + 1
    return {
        "source": source,
        "total_lines": len(decode_subscription(body)),
        "parsed_nodes": len(proxies),
        "sample_countries": dict(sorted(countries.items(), key=lambda kv: -kv[1])[:10]),
    }
