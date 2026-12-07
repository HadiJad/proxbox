"""Tiny REST client for mihomo's external-controller API."""
import json
import urllib.error
import urllib.parse
import urllib.request

from . import PROVIDER_NAME


class ControllerError(Exception):
    pass


class Controller:
    def __init__(self, host: str, port: int, secret: str, timeout: int = 10):
        self.base = f"http://{host}:{port}"
        self.secret = secret
        self.timeout = timeout

    def _request(
        self, method: str, path: str, payload: dict | None = None, timeout: int | None = None
    ) -> dict | None:
        req = urllib.request.Request(
            self.base + path,
            method=method,
            data=json.dumps(payload).encode() if payload is not None else None,
            headers={"Authorization": f"Bearer {self.secret}"},
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout or self.timeout) as resp:
                body = resp.read().decode("utf-8", "replace")
                return json.loads(body) if body else None
        except urllib.error.HTTPError as e:
            raise ControllerError(f"HTTP {e.code} on {path}") from e
        except urllib.error.URLError as e:
            raise ControllerError(f"controller unreachable ({e.reason})") from e
        except TimeoutError as e:
            raise ControllerError(f"controller timeout on {path} ({timeout or self.timeout}s)") from e

    def proxies(self) -> dict:
        return self._request("GET", "/proxies") or {}

    def group(self, name: str) -> dict:
        data = self.proxies().get("proxies", {})
        if name not in data:
            raise ControllerError(f"group '{name}' not found")
        return data[name]

    def switch(self, group: str, node: str) -> None:
        self._request("PUT", f"/proxies/{urllib.parse.quote(group)}", {"name": node})

    def update_provider(self, name: str = PROVIDER_NAME) -> None:
        self._request(
            "PUT", f"/providers/proxies/{urllib.parse.quote(name)}", timeout=60
        )

    def provider_info(self, name: str = PROVIDER_NAME) -> dict:
        return self._request("GET", f"/providers/proxies/{urllib.parse.quote(name)}") or {}

    def provider_healthcheck(self, name: str, timeout: int = 90) -> None:
        """Ask mihomo to re-test every node of one proxy-provider now."""
        self._request(
            "GET",
            f"/providers/proxies/{urllib.parse.quote(name)}/healthcheck",
            timeout=timeout,
        )

    def proxy_delay(
        self, name: str, url: str, timeout: int = 5000
    ) -> int:
        """Return the current delay (ms) of one proxy; 0 when it is dead."""
        q = urllib.parse.quote
        path = (
            f"/proxies/{q(name)}/delay?url={q(url, safe='')}&timeout={timeout}"
        )
        data = self._request(
            "GET", path, timeout=max(10, timeout // 1000 + 10)
        ) or {}
        try:
            return int(data.get("delay") or 0)
        except (TypeError, ValueError):
            return 0

    def providers(self) -> list[dict]:
        """Return every configured proxy-provider with its stats."""
        data = self._request("GET", "/providers/proxies") or {}
        out = []
        for name, info in (data.get("providers") or {}).items():
            if isinstance(info, dict):
                out.append({"name": name, **info})
        return sorted(out, key=lambda p: p["name"])

    def update_all_providers(self) -> list[str]:
        names = []
        for prov in self.providers():
            # skip only the built-in "default" provider (DIRECT/REJECT/groups)
            if prov.get("name") == "default":
                continue
            self.update_provider(prov["name"])
            names.append(prov["name"])
        return names

    def reload_config(self, path: str) -> None:
        """Ask mihomo to re-read a config file from disk."""
        import urllib.parse as _u

        self._request(
            "PUT",
            f"/configs?force=true&path={_u.quote(path)}",
            payload={"path": path},
            timeout=60,
        )

    def group_delay(self, group: str, url: str, timeout: int = 5000) -> dict:
        """Trigger a health check for every node of a group and return delays."""
        q = urllib.parse.quote
        path = (
            f"/group/{q(group)}/delay?url={q(url, safe='')}&timeout={timeout}"
        )
        return self._request("GET", path, timeout=max(10, timeout // 1000 + 10)) or {}
