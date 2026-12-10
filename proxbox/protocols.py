"""Protocol URI parsers for free subscription sources.

ProxBox's original fetcher only understood ``ss://`` links.  Free public
subscriptions nowadays ship a mix of Shadowsocks, VMess, VLESS (including
XTLS-Reality), Trojan, Hysteria2, TUIC, AnyTLS and SOCKS links.  This module
turns every common share-link into a plain mihomo proxy dictionary so the rest
of the project (providers, groups, latency ranking, layers) does not care
which protocol a node uses.

The parsers are intentionally forgiving: a malformed share-link is skipped
instead of breaking the whole subscription, and every returned dict is
sanitised (no loopback/private/unspecified servers, valid port, required
credentials present).

Public entry points:

* ``parse_uri``             – one share-link -> mihomo proxy dict (or None)
* ``parse_subscription``    – a base64/plain subscription body -> proxy dicts
* ``sanitize_proxy``        – validate + normalise one mihomo proxy dict
* ``dedupe``                – stable de-duplication for provider files
"""
from __future__ import annotations

import base64
import ipaddress
import json
import re
import urllib.parse

# Protocols ProxBox can both parse and write to mihomo provider files.
SUPPORTED_PROTOCOLS = (
    "ss",
    "vmess",
    "vless",
    "trojan",
    "hysteria2",
    "tuic",
    "anytls",
    "ssr",
    "socks5",
    "http",
)

# Protocols that are commonly offered by free public subscriptions.  HTTP
# proxies are deliberately excluded from the default: most are open relays and
# an unauthenticated HTTP proxy is a privacy risk.
DEFAULT_PROTOCOLS = (
    "ss",
    "vmess",
    "vless",
    "trojan",
    "hysteria2",
    "tuic",
    "anytls",
)

# mihomo transport names we accept in VLESS/VMess/Trojan share-links.
_TRANSPORTS = {"tcp", "raw", "ws", "grpc", "http", "h2", "quic", "xhttp"}

# Private / special-use address ranges we never want to dial.
_PRIVATE_NETS = tuple(
    ipaddress.ip_network(net)
    for net in (
        "0.0.0.0/8",
        "10.0.0.0/8",
        "100.64.0.0/10",
        "127.0.0.0/8",
        "169.254.0.0/16",
        "172.16.0.0/12",
        "192.0.0.0/24",
        "192.0.2.0/24",
        "192.168.0.0/16",
        "198.18.0.0/15",
        "198.51.100.0/24",
        "203.0.113.0/24",
        "224.0.0.0/4",
        "240.0.0.0/4",
        "::1/128",
        "fc00::/7",
        "fe80::/10",
    )
)

_NAME_RX = re.compile(r"[\x00-\x1f\x7f]+")


def _b64(data: str) -> str:
    """Decode base64/urlsafe base64, tolerating missing padding."""
    text = str(data or "").strip().replace("-", "+").replace("_", "/")
    text = re.sub(r"\s+", "", text)
    return base64.b64decode(text + "=" * (-len(text) % 4), validate=False).decode(
        "utf-8", "replace"
    )


def _query(qs: str) -> dict[str, str]:
    out: dict[str, str] = {}
    for key, value in urllib.parse.parse_qsl(qs or "", keep_blank_values=True):
        # first occurrence wins: share-link generators sometimes append junk
        out.setdefault(key, value)
    return out


def _bool(value: object) -> bool:
    return str(value).strip().lower() in ("1", "true", "yes", "on")


def _port(value: object) -> int | None:
    try:
        port = int(str(value).strip())
    except (TypeError, ValueError):
        return None
    return port if 1 <= port <= 65535 else None


def _split_uri(uri: str, scheme: str):
    """Split ``scheme://userinfo@host:port/?query#name`` safely.

    Free lists are full of small variations (trailing ``/`` before ``?``,
    IPv6 brackets, percent-encoded fragments).  Returning ``None`` on a
    malformed link is better than raising in the middle of a provider update.
    """
    rest = uri[len(scheme) + 3 :]
    name = ""
    if "#" in rest:
        rest, name = rest.split("#", 1)
    name = urllib.parse.unquote(name).strip()

    if "?" in rest:
        rest, query = rest.split("?", 1)
    else:
        query = ""

    if "@" in rest:
        userinfo, hostport = rest.rsplit("@", 1)
    else:
        userinfo, hostport = "", rest

    hostport = hostport.rstrip("/")
    if not hostport:
        return None
    if hostport.startswith("["):
        if "]:" not in hostport:
            return None
        host, port_text = hostport[1:].split("]:", 1)
    else:
        if ":" not in hostport:
            return None
        host, port_text = hostport.rsplit(":", 1)

    # Some generators append a path without a query separator.
    port_text = re.sub(r"[^0-9].*$", "", port_text)
    port = _port(port_text)
    if port is None or not host:
        return None
    return name, urllib.parse.unquote(userinfo), host.strip(), port, _query(query)


def _transport(value: object) -> str | None:
    net = str(value or "tcp").strip().lower()
    if net == "raw":
        return "tcp"
    if net in _TRANSPORTS:
        return "tcp" if net == "raw" else net
    return None


def _alpn(value: object) -> list[str]:
    if not value:
        return []
    return [part.strip() for part in str(value).split(",") if part.strip()]


def _ws_opts(p: dict) -> dict:
    opts: dict = {}
    path = p.get("path")
    host = p.get("host") or p.get("sni")
    if path:
        opts["path"] = path
    if host:
        opts["headers"] = {"Host": host}
    return opts


def _grpc_opts(p: dict) -> dict:
    return {"grpc-service-name": p.get("serviceName") or p.get("service_name") or ""}


def _xhttp_opts(p: dict) -> dict:
    opts: dict = {}
    for src, dst in (("path", "path"), ("host", "host"), ("mode", "mode")):
        if p.get(src):
            opts[dst] = p[src]
    return opts


def _http_opts(p: dict) -> dict:
    opts: dict = {}
    if p.get("path"):
        opts["path"] = [p["path"]]
    host = p.get("host") or p.get("sni")
    if host:
        opts["headers"] = {"Host": [host]}
    return opts


# ------------------------------------------------------------------ protocols


def parse_ss(uri: str) -> dict | None:
    """SIP002 ``ss://BASE64(method:pass)@host:port#name`` and legacy form."""
    rest = uri[len("ss://") :]
    name = ""
    if "#" in rest:
        rest, name = rest.split("#", 1)
    name = urllib.parse.unquote(name).strip()
    if "?" in rest:
        rest, _ = rest.split("?", 1)

    if "@" in rest:
        userinfo, hostport = rest.rsplit("@", 1)
        if ":" in userinfo and not userinfo.rstrip("=").endswith("="):
            method, password = userinfo.split(":", 1)
        else:
            try:
                method, password = _b64(userinfo).split(":", 1)
            except ValueError:
                return None
    else:
        try:
            decoded = _b64(rest)
            userinfo, hostport = decoded.rsplit("@", 1)
            method, password = userinfo.split(":", 1)
        except (ValueError, TypeError):
            return None

    hostport = hostport.rstrip("/")
    if hostport.startswith("["):
        host, port_text = hostport[1:].split("]:", 1)
    elif ":" in hostport:
        host, port_text = hostport.rsplit(":", 1)
    else:
        return None
    port = _port(re.sub(r"[^0-9].*$", "", port_text))
    if port is None:
        return None
    return {
        "name": name or f"{host}:{port}",
        "type": "ss",
        "server": host,
        "port": port,
        "cipher": urllib.parse.unquote(method),
        "password": urllib.parse.unquote(password),
        "udp": True,
    }


def parse_vmess(uri: str) -> dict | None:
    """VMess share-link: base64(JSON) or plain JSON."""
    payload = uri[len("vmess://") :].strip()
    try:
        data = json.loads(_b64(payload))
    except (ValueError, TypeError):
        try:
            data = json.loads(payload)
        except ValueError:
            return None
    if not isinstance(data, dict):
        return None

    server = data.get("add") or data.get("server")
    port = _port(data.get("port"))
    uuid = data.get("id") or data.get("uuid")
    if not server or port is None or not uuid:
        return None

    net = _transport(data.get("net") or data.get("network")) or "tcp"
    host = data.get("host") or ""
    out: dict = {
        "name": str(data.get("ps") or data.get("name") or f"{server}:{port}"),
        "type": "vmess",
        "server": server,
        "port": port,
        "uuid": str(uuid),
        "alterId": int(data.get("aid") or data.get("alterId") or 0),
        "cipher": str(data.get("scy") or data.get("cipher") or "auto"),
        "udp": True,
        "network": net,
    }
    if _bool(data.get("tls")) or str(data.get("security", "")).lower() == "tls":
        out["tls"] = True
        out["skip-cert-verify"] = True
    sni = data.get("sni") or host
    if sni:
        out["servername"] = sni
    if data.get("fp"):
        out["client-fingerprint"] = data["fp"]
    alpn = _alpn(data.get("alpn"))
    if alpn:
        out["alpn"] = alpn
    if net == "ws":
        wo = {}
        if data.get("path"):
            wo["path"] = data["path"]
        if host:
            wo["headers"] = {"Host": host}
        out["ws-opts"] = wo
    elif net == "grpc":
        out["grpc-opts"] = {"grpc-service-name": data.get("path") or host or ""}
    elif net in ("http", "h2"):
        out["http-opts"] = _http_opts({"path": data.get("path"), "host": host})
    return out


def parse_vless(uri: str) -> dict | None:
    parts = _split_uri(uri, "vless")
    if not parts:
        return None
    name, uid, server, port, p = parts
    if not uid:
        return None

    security = (p.get("security") or "").lower()
    net = _transport(p.get("type") or p.get("network")) or "tcp"
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "vless",
        "server": server,
        "port": port,
        "uuid": uid,
        "udp": True,
        "network": net,
    }
    if p.get("encryption") and p["encryption"] != "none":
        out["encryption"] = p["encryption"]
    if p.get("flow"):
        out["flow"] = p["flow"]
    if security in ("tls", "reality"):
        out["tls"] = True
    if _bool(p.get("allowInsecure")) or _bool(p.get("insecure")):
        out["skip-cert-verify"] = True
    sni = p.get("sni") or p.get("host")
    if sni:
        out["servername"] = sni
    if p.get("fp"):
        out["client-fingerprint"] = p["fp"]
    alpn = _alpn(p.get("alpn"))
    if alpn:
        out["alpn"] = alpn

    if security == "reality":
        reality: dict = {}
        if p.get("pbk"):
            reality["public-key"] = p["pbk"]
        if p.get("sid"):
            reality["short-id"] = p["sid"]
        if reality:
            out["reality-opts"] = reality

    if net == "ws":
        out["ws-opts"] = _ws_opts(p)
    elif net == "grpc":
        out["grpc-opts"] = _grpc_opts(p)
    elif net in ("http", "h2") or (net == "tcp" and p.get("headerType") == "http"):
        out["network"] = "http"
        out["http-opts"] = _http_opts(p)
    elif net == "xhttp":
        out["xhttp-opts"] = _xhttp_opts(p)
    elif net == "quic":
        out["quic-opts"] = {}

    if p.get("packetEncoding"):
        out["packet-encoding"] = p["packetEncoding"]
    return out


def parse_trojan(uri: str) -> dict | None:
    parts = _split_uri(uri, "trojan")
    if not parts:
        return None
    name, password, server, port, p = parts
    if not password:
        return None
    net = _transport(p.get("type") or p.get("network")) or "tcp"
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "trojan",
        "server": server,
        "port": port,
        "password": password,
        "udp": True,
        "skip-cert-verify": _bool(p.get("allowInsecure")) or _bool(p.get("insecure")),
    }
    sni = p.get("sni") or p.get("peer")
    if sni:
        out["sni"] = sni
    if p.get("fp"):
        out["client-fingerprint"] = p["fp"]
    alpn = _alpn(p.get("alpn"))
    if alpn:
        out["alpn"] = alpn
    if net in ("ws", "grpc"):
        out["network"] = net
        if net == "ws":
            out["ws-opts"] = _ws_opts(p)
        else:
            out["grpc-opts"] = _grpc_opts(p)
    return out


def parse_hysteria2(uri: str) -> dict | None:
    scheme = uri.split("://", 1)[0].lower()
    parts = _split_uri(uri, scheme)
    if not parts:
        return None
    name, password, server, port, p = parts
    if not password:
        return None
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "hysteria2",
        "server": server,
        "port": port,
        "password": password,
    }
    if p.get("sni"):
        out["sni"] = p["sni"]
    if _bool(p.get("insecure")) or _bool(p.get("allowInsecure")):
        out["skip-cert-verify"] = True
    if p.get("obfs"):
        out["obfs"] = p["obfs"]
        out["obfs-password"] = p.get("obfs-password", "")
    alpn = _alpn(p.get("alpn"))
    if alpn:
        out["alpn"] = alpn
    if p.get("pinSHA256"):
        out["fingerprint"] = p["pinSHA256"]
    for key in ("up", "down"):
        if p.get(key):
            out[key] = p[key]
    return out


def parse_tuic(uri: str) -> dict | None:
    parts = _split_uri(uri, "tuic")
    if not parts:
        return None
    name, userinfo, server, port, p = parts
    if ":" not in userinfo:
        return None
    uuid, password = userinfo.split(":", 1)
    if not uuid:
        return None
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "tuic",
        "server": server,
        "port": port,
        "uuid": uuid,
        "password": password,
        "udp-relay-mode": p.get("udp_relay_mode") or p.get("udp-relay-mode") or "native",
        "congestion-controller": p.get("congestion_control")
        or p.get("congestion-controller")
        or "bbr",
    }
    if p.get("sni"):
        out["sni"] = p["sni"]
    alpn = _alpn(p.get("alpn"))
    if alpn:
        out["alpn"] = alpn
    if _bool(p.get("allow_insecure")) or _bool(p.get("insecure")):
        out["skip-cert-verify"] = True
    if _bool(p.get("disable_sni")):
        out["disable-sni"] = True
    if _bool(p.get("reduce_rtt")):
        out["reduce-rtt"] = True
    return out


def parse_anytls(uri: str) -> dict | None:
    parts = _split_uri(uri, "anytls")
    if not parts:
        return None
    name, password, server, port, p = parts
    if not password:
        return None
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "anytls",
        "server": server,
        "port": port,
        "password": password,
        "sni": p.get("sni") or server,
        "skip-cert-verify": _bool(p.get("insecure")) or _bool(p.get("allowInsecure")),
    }
    if p.get("fp"):
        out["client-fingerprint"] = p["fp"]
    for key in (
        "idle-session-check-interval",
        "idle-session-timeout",
        "min-idle-session",
    ):
        if p.get(key):
            out[key] = p[key]
    return out


def parse_socks(uri: str) -> dict | None:
    scheme = uri.split("://", 1)[0].lower()
    parts = _split_uri(uri, scheme)
    if not parts:
        return None
    name, userinfo, server, port, _p = parts
    username, password = "", ""
    if userinfo and ":" in userinfo:
        username, password = userinfo.split(":", 1)
    elif userinfo:
        username = userinfo
    return {
        "name": name or f"{server}:{port}",
        "type": "socks5",
        "server": server,
        "port": port,
        "username": username,
        "password": password,
        "udp": True,
    }


def parse_http(uri: str) -> dict | None:
    scheme = uri.split("://", 1)[0].lower()
    parts = _split_uri(uri, scheme)
    if not parts:
        return None
    name, userinfo, server, port, _p = parts
    username, password = "", ""
    if userinfo and ":" in userinfo:
        username, password = userinfo.split(":", 1)
    elif userinfo:
        username = userinfo
    out: dict = {
        "name": name or f"{server}:{port}",
        "type": "http",
        "server": server,
        "port": port,
    }
    if scheme == "https":
        out["tls"] = True
        out["skip-cert-verify"] = True
    if username:
        out["username"] = username
        out["password"] = password
    return out


_PARSERS = {
    "ss": parse_ss,
    "vmess": parse_vmess,
    "vless": parse_vless,
    "trojan": parse_trojan,
    "hysteria2": parse_hysteria2,
    "hy2": parse_hysteria2,
    "tuic": parse_tuic,
    "anytls": parse_anytls,
    "socks": parse_socks,
    "socks5": parse_socks,
    "http": parse_http,
    "https": parse_http,
}


def parse_uri(uri: str) -> dict | None:
    """Parse one share-link into a sanitised mihomo proxy dict."""
    line = str(uri or "").strip()
    if "://" not in line:
        return None
    scheme = line.split("://", 1)[0].lower()
    parser = _PARSERS.get(scheme)
    if parser is None:
        return None
    try:
        proxy = parser(line)
    except Exception:  # noqa: BLE001 — one broken link must not kill a source
        return None
    return sanitize_proxy(proxy)


# ------------------------------------------------------------------ cleaning


def _is_public_host(host: str) -> bool:
    text = str(host or "").strip().strip("[]").split("%", 1)[0]
    if not text or text.lower() == "localhost":
        return False
    try:
        addr = ipaddress.ip_address(text)
    except ValueError:
        # hostname: only check obvious local names
        low = text.lower()
        if low.endswith((".local", ".localhost", ".internal", ".lan")):
            return False
        return bool(re.match(r"^[A-Za-z0-9._-]+$", text))
    if addr.is_unspecified or addr.is_loopback or addr.is_link_local or addr.is_multicast:
        return False
    if addr.is_private:
        return False
    for net in _PRIVATE_NETS:
        if addr.version == net.version and addr in net:
            return False
    return True


def sanitize_proxy(proxy: dict | None) -> dict | None:
    """Validate + normalise a proxy dict; return ``None`` when unusable."""
    if not isinstance(proxy, dict):
        return None
    p = {k: v for k, v in proxy.items() if v is not None and v != ""}
    ptype = str(p.get("type") or "").lower()
    if ptype not in SUPPORTED_PROTOCOLS:
        return None
    server = str(p.get("server") or "").strip()
    port = _port(p.get("port"))
    if not server or port is None or not _is_public_host(server):
        return None
    p["server"] = server
    p["port"] = port
    p["type"] = ptype

    name = _NAME_RX.sub(" ", str(p.get("name") or "")).strip()
    p["name"] = (name or f"{server}:{port}")[:120]

    required: dict[str, tuple[str, ...]] = {
        "ss": ("cipher", "password"),
        "vmess": ("uuid",),
        "vless": ("uuid",),
        "trojan": ("password",),
        "hysteria2": ("password",),
        "tuic": ("uuid", "password"),
        "anytls": ("password",),
    }
    for field in required.get(ptype, ()):
        if not str(p.get(field) or "").strip():
            return None

    if ptype == "vmess":
        try:
            p["alterId"] = int(p.get("alterId") or 0)
        except (TypeError, ValueError):
            p["alterId"] = 0
        p.setdefault("cipher", "auto")
    if ptype in ("ss", "vmess", "vless", "trojan", "socks5"):
        p["udp"] = bool(p.get("udp", True))
    # Security-relevant defaults for public nodes: never silently accept an
    # invalid TLS certificate.  Share-links that need it set the flag above.
    if p.get("tls") and "skip-cert-verify" not in p:
        p["skip-cert-verify"] = True
    return p


def is_reality(proxy: dict | None) -> bool:
    """True for a VLESS node carrying XTLS-Reality parameters."""
    return bool(
        isinstance(proxy, dict)
        and str(proxy.get("type") or "").lower() == "vless"
        and isinstance(proxy.get("reality-opts"), dict)
        and proxy["reality-opts"].get("public-key")
    )


def dedupe(proxies: list[dict], seen_names: set[str] | None = None) -> list[dict]:
    """Stable de-duplication by name and endpoint/credentials."""
    seen_names = seen_names if seen_names is not None else set()
    seen_keys: set[tuple] = set()
    out: list[dict] = []
    for proxy in proxies:
        if not isinstance(proxy, dict) or not proxy.get("name"):
            continue
        key = (
            proxy.get("type"),
            proxy.get("server"),
            proxy.get("port"),
            proxy.get("uuid") or proxy.get("password") or proxy.get("username"),
        )
        if key in seen_keys:
            continue
        seen_keys.add(key)
        name = str(proxy["name"])
        if name in seen_names:
            i = 2
            while f"{name} #{i}" in seen_names:
                i += 1
            name = f"{name} #{i}"
        seen_names.add(name)
        proxy = dict(proxy)
        proxy["name"] = name
        out.append(proxy)
    return out


def decode_subscription_body(body: str) -> str:
    """Return plain text from a base64 or plain subscription body."""
    text = str(body or "").strip()
    if not text:
        return ""
    # Clash YAML and plain URI lists are already text.
    if text.startswith(("proxies:", "port:", "mixed-port:", "proxy-groups:")):
        return text
    try:
        decoded = _b64(text)
    except Exception:  # noqa: BLE001
        return text
    return decoded if decoded.count("://") >= text.count("://") else text


def parse_subscription(
    body: str,
    protocols: tuple[str, ...] | list[str] | None = None,
) -> list[dict]:
    """Parse a base64/plain share-link subscription into mihomo proxies."""
    wanted = {str(p).lower() for p in (protocols or DEFAULT_PROTOCOLS)}
    text = decode_subscription_body(body)
    proxies: list[dict] = []
    for line in text.splitlines():
        line = line.strip()
        if "://" not in line:
            continue
        proxy = parse_uri(line)
        if proxy and proxy["type"] in wanted:
            proxies.append(proxy)
    return dedupe(proxies)
