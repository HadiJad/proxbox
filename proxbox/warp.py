"""Cloudflare WARP helper.

Two supported modes:

* ``kind: socks5``  – run ``warp-plus`` (or any local WARP SOCKS bridge) on
  127.0.0.1:<port>.  ``proxbox-cli warp --start`` starts it when the binary is
  available.
* ``kind: wireguard`` – let mihomo speak WireGuard natively using a free
  ``wgcf`` profile.  ``proxbox-cli warp --setup`` registers a free WARP
  account and writes ``runtime/warp/wgcf-profile.conf``.

Everything here is best-effort: WARP endpoints are blocked on some networks,
so a failed test is reported clearly instead of breaking the whole config.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import signal
import subprocess
import time
import urllib.request

from .paths import BIN_DIR, PROJECT_ROOT, RUNTIME_DIR, WARP_DIR, ensure_dirs

WGCF_VERSION = "2.3.1"
WGCF_URL = (
    "https://github.com/ViRb3/wgcf/releases/download/"
    f"v{WGCF_VERSION}/wgcf_{WGCF_VERSION}_linux_amd64"
)
WGCF_BIN = BIN_DIR / "wgcf"
PROFILE_NAME = "wgcf-profile.conf"


def _http_download(url: str, dest, timeout: int = 120) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": "ProxBox/wgcf"})
    with urllib.request.urlopen(req, timeout=timeout) as resp, open(dest, "wb") as f:
        shutil.copyfileobj(resp, f)


def ensure_wgcf() -> str:
    """Return the wgcf binary path, downloading it on first use."""
    ensure_dirs()
    if WGCF_BIN.exists() and os.access(WGCF_BIN, os.X_OK):
        return str(WGCF_BIN)
    BIN_DIR.mkdir(parents=True, exist_ok=True)
    _http_download(WGCF_URL, WGCF_BIN)
    WGCF_BIN.chmod(0o755)
    return str(WGCF_BIN)


def _profile_path(s: dict, layer: dict | None = None):
    raw = (layer or {}).get("wg_profile") or "runtime/warp/wgcf-profile.conf"
    path = PROJECT_ROOT / str(raw)
    return path


def parse_profile(path) -> dict:
    """Parse a wgcf WireGuard profile into a mihomo proxy dict (no name)."""
    text = path.read_text(encoding="utf-8")
    section = ""
    values: dict[str, str] = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            section = line[1:-1].lower()
            continue
        if "=" not in line:
            continue
        key, value = line.split("=", 1)
        values[f"{section}.{key.strip().lower()}"] = value.strip()

    endpoint = values.get("peer.endpoint") or "engage.cloudflareclient.com:2408"
    if endpoint.startswith("["):
        host, port = endpoint[1:].split("]:", 1)
    else:
        host, port = endpoint.rsplit(":", 1)

    addresses = [
        a.strip() for a in (values.get("interface.address") or "").split(",") if a.strip()
    ]
    ipv4 = next((a.split("/")[0] for a in addresses if ":" not in a), "")
    ipv6 = next((a.split("/")[0] for a in addresses if ":" in a), "")
    dns = [
        d.strip()
        for d in (values.get("interface.dns") or "1.1.1.1,1.0.0.1").split(",")
        if d.strip()
    ]
    try:
        mtu = int(values.get("interface.mtu") or 1280)
    except ValueError:
        mtu = 1280

    proxy = {
        "type": "wireguard",
        "server": host,
        "port": int(port),
        "private-key": values.get("interface.privatekey", ""),
        "public-key": values.get("peer.publickey", ""),
        "udp": True,
        "mtu": mtu,
        "remote-dns-resolve": True,
        "dns": dns,
    }
    if ipv4:
        proxy["ip"] = ipv4
    if ipv6:
        proxy["ipv6"] = ipv6
    if not proxy["private-key"] or not proxy["public-key"]:
        raise ValueError(f"{path} is not a valid wgcf WireGuard profile")
    return proxy


def profile_proxy(s: dict, layer: dict) -> dict | None:
    path = _profile_path(s, layer)
    if not path.is_file():
        return None
    try:
        return parse_profile(path)
    except Exception:  # noqa: BLE001 — a broken profile must not break configtest
        return None


# --------------------------------------------------------------------- setup

def setup(s: dict, force: bool = False) -> dict:
    """Register a free WARP account and generate the WireGuard profile."""
    ensure_dirs()
    WARP_DIR.mkdir(parents=True, exist_ok=True)
    layer = (s.get("layers") or {}).get("warp") or {}
    profile = _profile_path(s, layer)
    profile.parent.mkdir(parents=True, exist_ok=True)
    if profile.is_file() and not force:
        return {"ok": True, "profile": str(profile), "created": False}

    wgcf = ensure_wgcf()
    account = profile.parent / "wgcf-account.toml"
    if force or not account.exists():
        subprocess.run(
            [wgcf, "register"],
            cwd=str(profile.parent),
            input="y\n",
            text=True,
            capture_output=True,
            timeout=120,
            check=False,
        )
    generated = subprocess.run(
        [wgcf, "generate"],
        cwd=str(profile.parent),
        capture_output=True,
        text=True,
        timeout=120,
        check=False,
    )
    if not profile.is_file():
        return {
            "ok": False,
            "profile": str(profile),
            "error": (generated.stderr or generated.stdout or "wgcf generate failed").strip(),
        }

    proxy = parse_profile(profile)
    # keep a ready-to-use snippet for docs / copy-paste
    (profile.parent / "mihomo-proxy.yaml").write_text(
        json.dumps(proxy, indent=2), encoding="utf-8"
    )
    return {"ok": True, "profile": str(profile), "created": True, "proxy": proxy}


# -------------------------------------------------------------------- running

def _pid_file(name: str):
    from .paths import LAYERS_DIR

    return LAYERS_DIR / f"{name}.pid"


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
        return True
    except OSError:
        return False


def running(name: str) -> bool:
    path = _pid_file(name)
    if not path.exists():
        return False
    try:
        return _alive(int(path.read_text().strip()))
    except (OSError, ValueError):
        return False


def _warp_plus() -> str | None:
    for candidate in (BIN_DIR / "warp-plus", shutil.which("warp-plus")):
        if candidate and os.access(candidate, os.X_OK):
            return str(candidate)
    return None


def start(s: dict, name: str = "warp") -> dict:
    """Start a local layer process (warp-plus for WARP, start_command otherwise)."""
    ensure_dirs()
    layer = (s.get("layers") or {}).get(name)
    if not layer:
        raise RuntimeError(f"unknown layer '{name}'")
    if running(name):
        return {"ok": True, "already_running": True, "pid": _pid_file(name).read_text().strip()}

    command = (layer.get("start_command") or "").strip()
    if name == "warp" and layer.get("kind") in ("socks5", "auto") and not command:
        binary = _warp_plus()
        profile = _profile_path(s, layer)
        if not binary:
            raise RuntimeError(
                "warp-plus is not installed. Download it into bin/warp-plus, or set "
                "layers.warp.start_command; alternatively run ./proxbox-cli warp --setup "
                "and set layers.warp.kind: wireguard (mihomo-native)."
            )
        command = (
            f"{binary} --wgconf {profile} -b {layer.get('server', '127.0.0.1')}:"
            f"{layer.get('port', 40000)}"
        )
    if not command:
        raise RuntimeError(
            f"layers.{name}.start_command is empty — start the service yourself or "
            "set start_command/stop_command in settings.yaml"
        )

    log_dir = RUNTIME_DIR / "layers"
    log_dir.mkdir(parents=True, exist_ok=True)
    log = open(log_dir / f"{name}.log", "ab")
    proc = subprocess.Popen(
        command,
        shell=True,
        stdout=log,
        stderr=subprocess.STDOUT,
        start_new_session=True,
    )
    _pid_file(name).write_text(str(proc.pid))
    time.sleep(1)
    return {"ok": True, "pid": proc.pid, "command": command, "log": str(log_dir / f"{name}.log")}


def stop(s: dict, name: str = "warp") -> dict:
    layer = (s.get("layers") or {}).get(name) or {}
    command = (layer.get("stop_command") or "").strip()
    if command:
        subprocess.run(command, shell=True, check=False)
    path = _pid_file(name)
    if not path.exists():
        return {"ok": True, "stopped": False}
    try:
        pid = int(path.read_text().strip())
    except ValueError:
        path.unlink(missing_ok=True)
        return {"ok": True, "stopped": False}
    try:
        os.kill(pid, signal.SIGTERM)
        for _ in range(20):
            if not _alive(pid):
                break
            time.sleep(0.2)
        if _alive(pid):
            os.kill(pid, signal.SIGKILL)
    except OSError:
        pass
    path.unlink(missing_ok=True)
    return {"ok": True, "stopped": True, "pid": pid}


def status(s: dict) -> list[dict]:
    layers = s.get("layers") or {}
    out = []
    for name, layer in layers.items():
        out.append(
            {
                "name": name,
                "enabled": bool(layer.get("enabled")),
                "kind": layer.get("kind"),
                "endpoint": f"{layer.get('server')}:{layer.get('port')}",
                "running": running(name),
                "listen_port": layer.get("listen_port"),
                "profile": str(_profile_path(s, layer)) if name == "warp" else "",
            }
        )
    return out
