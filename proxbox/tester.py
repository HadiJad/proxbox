"""Connectivity tests: exit-IP through each task port + direct IP."""
import requests

# checked in order — the second avoids rate limits of the first
EXIT_IP_URLS = ("https://api.ipify.org", "https://checkip.amazonaws.com")


def exit_ip(port: int, listen: str = "127.0.0.1", timeout: int = 20) -> str:
    """Return the public IP seen by the internet when going through
    the local SOCKS5 listener on <listen>:<port> (DNS resolved remotely)."""
    proxies = {
        "http": f"socks5h://{listen}:{port}",
        "https": f"socks5h://{listen}:{port}",
    }
    last_err: Exception = RuntimeError("no url tried")
    # free public nodes are flaky: give each URL two chances
    for _attempt in range(2):
        for url in EXIT_IP_URLS:
            try:
                r = requests.get(url, proxies=proxies, timeout=timeout)
                r.raise_for_status()
                return r.text.strip()
            except Exception as e:  # noqa: BLE001
                last_err = e
    raise last_err


def direct_ip(timeout: int = 10) -> str:
    """Return the server's real public IP (no proxy).
    Uses a different provider than the proxy-path check to avoid
    shared rate limits."""
    r = requests.get("https://checkip.amazonaws.com", timeout=timeout)
    r.raise_for_status()
    return r.text.strip()
