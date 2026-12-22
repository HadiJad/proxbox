import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from proxbox import discovery, fetcher
from proxbox.fetcher import body_to_proxies
from proxbox.protocols import parse_plain, parse_uri, protocol_matches
from proxbox.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent


VMESS_JSON = {
    "v": "2",
    "ps": "v2ray-free",
    "add": "8.8.8.8",
    "port": "443",
    "id": "11111111-1111-1111-1111-111111111111",
    "aid": "0",
    "net": "ws",
    "host": "example.com",
    "path": "/",
    "tls": "tls",
}


class FastestPolicyTests(unittest.TestCase):
    def _fake_controller(self, proxies):
        class FakeController:
            def providers(self):
                return [{"name": "default"}, {"name": "src"}]

            def provider_info(self, name):
                return {"proxies": proxies if name == "src" else []}

        return FakeController()

    def test_collect_nodes_excludes_dead_and_over_650ms(self):
        from proxbox import fastest

        proxies = [
            {"name": "dead", "type": "ss", "alive": False, "history": [{"delay": 0}]},
            {"name": "fast", "type": "ss", "alive": True, "history": [{"delay": 120}]},
            {"name": "edge650", "type": "ss", "alive": True, "history": [{"delay": 650}]},
            {"name": "slow700", "type": "ss", "alive": True, "history": [{"delay": 700}]},
            {"name": "untested", "type": "ss", "history": []},
        ]
        c = self._fake_controller(proxies)
        nodes = {n["name"]: n for n in fastest.collect_nodes(c)}
        self.assertTrue(nodes["fast"]["alive"])
        self.assertTrue(nodes["edge650"]["alive"])
        self.assertFalse(nodes["slow700"]["alive"])
        self.assertTrue(nodes["slow700"]["slow"])
        self.assertFalse(nodes["dead"]["alive"])
        self.assertFalse(nodes["untested"]["alive"])
        # Explicit >650 cap is hard-clamped to 650ms.
        nodes = {n["name"]: n for n in fastest.collect_nodes(c, max_delay_ms=900)}
        self.assertFalse(nodes["slow700"]["alive"])
        self.assertTrue(nodes["edge650"]["alive"])
        # Lower explicit cap is respected.
        nodes = {n["name"]: n for n in fastest.collect_nodes(c, max_delay_ms=500)}
        self.assertFalse(nodes["edge650"]["alive"])
        self.assertTrue(nodes["fast"]["alive"])

    def test_best_for_and_write_fastest_never_select_slow_or_dead(self):
        from proxbox import fastest

        nodes = [
            {"name": "dead", "provider": "src", "alive": False, "delay": 10},
            {"name": "slow", "provider": "src", "alive": True, "delay": 700},
            {"name": "edge", "provider": "src", "alive": True, "delay": 650},
            {"name": "fast", "provider": "src", "alive": True, "delay": 100},
            {"name": "mid", "provider": "src", "alive": True, "delay": 400},
        ]
        best = fastest._best_for({"filter": ""}, nodes, set(), 900)
        self.assertEqual(best["name"], "fast")
        best400 = fastest._best_for({"filter": ""}, nodes, set(), 400)
        self.assertEqual(best400["name"], "fast")
        # If only the slow node matches, None is returned even if marked alive.
        only_slow = [{"name": "slow", "provider": "src", "alive": True, "delay": 700}]
        self.assertIsNone(fastest._best_for({"filter": ""}, only_slow, set(), 900))

        with tempfile.TemporaryDirectory() as tmp:
            txt_path = Path(tmp) / "fastest.txt"
            yaml_path = Path(tmp) / "fastest.yaml"
            with mock.patch.object(fastest, "FASTEST_TXT", txt_path), \
                 mock.patch.object(fastest, "FASTEST_YAML", yaml_path), \
                 mock.patch.object(fastest, "_proxy_defs", return_value={}):
                fastest.write_fastest(
                    nodes,
                    {"fastest": {"max_delay_ms": 900, "top_n": 10}},
                )
            text = txt_path.read_text(encoding="utf-8")
            self.assertIn("650ms", text)
            self.assertIn("fast", text)
            self.assertIn("mid", text)
            self.assertIn("edge", text)
            lines = [line for line in text.splitlines() if "  slow" in line]
            self.assertEqual(lines, [])
            self.assertNotIn("dead", [line.split()[-1] for line in text.splitlines() if line.strip() and not line.startswith("#")])


class ProtocolV2raySocksMixedTests(unittest.TestCase):
    def test_parse_socks_mixed_and_v2ray(self):
        mixed = parse_uri("mixed://8.8.8.8:8080")
        self.assertEqual(mixed["type"], "socks5")
        self.assertEqual(mixed["protocol"], "mixed")
        self.assertEqual(mixed["port"], 8080)

        socks = parse_uri("socks://user:pass@8.8.4.4:1080")
        self.assertEqual(socks["type"], "socks5")
        self.assertEqual(socks["protocol"], "socks")
        self.assertEqual((socks["username"], socks["password"]), ("user", "pass"))

        socks5h = parse_uri("socks5h://8.8.4.4:1080")
        self.assertEqual(socks5h["type"], "socks5")
        self.assertEqual(socks5h["protocol"], "socks")

        plain = parse_plain("8.8.8.8:9999", "mixed")
        self.assertEqual((plain["type"], plain["protocol"]), ("socks5", "mixed"))

        payload = base64.b64encode(json.dumps(VMESS_JSON).encode()).decode()
        v2 = parse_uri("v2ray://" + payload)
        self.assertEqual(v2["type"], "vmess")
        self.assertEqual(v2["protocol"], "v2ray")
        self.assertEqual(v2["server"], "8.8.8.8")

    def test_protocol_matches_family_aliases(self):
        vless = {"type": "vless", "server": "8.8.8.8", "port": 443}
        vmess = {"type": "vmess", "server": "8.8.8.8", "port": 443, "protocol": "v2ray"}
        socks5 = {"type": "socks5", "server": "8.8.8.8", "port": 1080}
        socks_label = {"type": "socks5", "server": "8.8.8.8", "port": 1080, "protocol": "socks"}
        mixed = {"type": "socks5", "server": "8.8.8.8", "port": 8080, "protocol": "mixed"}
        self.assertTrue(protocol_matches(vless, {"v2ray"}))
        self.assertTrue(protocol_matches(vmess, {"v2ray"}))
        self.assertTrue(protocol_matches(vmess, {"vmess"}))
        self.assertTrue(protocol_matches(socks5, {"socks"}))
        self.assertTrue(protocol_matches(socks_label, {"socks5"}))
        self.assertTrue(protocol_matches(mixed, {"mixed"}))
        self.assertFalse(protocol_matches(socks5, {"mixed"}))
        # A mixed listener also accepts SOCKS5 clients.
        self.assertTrue(protocol_matches(mixed, {"socks"}))
        self.assertFalse(protocol_matches(vmess, {"mixed"}))

    def test_body_to_proxies_and_rebuild_buckets(self):
        body = "8.8.8.8:1010\n8.8.4.4:1011\n"
        proxies = body_to_proxies(body, protocols=["mixed"], plain_scheme="mixed", label="mixed", max_nodes=10)
        self.assertEqual(len(proxies), 2)
        self.assertTrue(all(p["type"] == "socks5" and p["protocol"] == "mixed" for p in proxies))

        socks_body = "8.8.8.8:1080\n"
        socks = body_to_proxies(socks_body, protocols=["socks5", "socks"], plain_scheme="socks", label="socks", max_nodes=10)
        self.assertEqual(len(socks), 1)
        self.assertEqual(socks[0]["protocol"], "socks")

        with tempfile.TemporaryDirectory() as tmp:
            providers = Path(tmp)
            source = {
                "proxies": [
                    {"name": "vmess-node", "type": "vmess", "server": "8.8.8.8", "port": 443, "uuid": "11111111-1111-1111-1111-111111111111"},
                    {"name": "socks-node", "type": "socks5", "server": "8.8.4.4", "port": 1080, "protocol": "socks"},
                    {"name": "mixed-node", "type": "socks5", "server": "9.9.9.9", "port": 8080, "protocol": "mixed"},
                ]
            }
            (providers / "fg-src.yaml").write_text(yaml.safe_dump(source), encoding="utf-8")
            settings = {"protocols": {"enabled": ["vmess", "vless", "v2ray", "socks5", "socks", "mixed"], "max_per_provider": 50}}
            with mock.patch.object(fetcher, "PROVIDERS_DIR", providers), \
                 mock.patch.object(fetcher, "ensure_dirs", lambda: None), \
                 mock.patch.object(fetcher, "subscription_sources", return_value=[{"name": "fg-src"}]):
                counts = fetcher.rebuild_protocol_providers(settings)
            self.assertEqual(counts["proto-v2ray"], 1)
            # mixed is a SOCKS5 wire listener too, so it feeds socks/socks5.
            self.assertEqual(counts["proto-socks"], 2)
            self.assertEqual(counts["proto-socks5"], 2)
            self.assertEqual(counts["proto-mixed"], 1)
            mixed_yaml = yaml.safe_load((providers / "proto-mixed.yaml").read_text(encoding="utf-8"))
            self.assertEqual(mixed_yaml["proxies"][0]["name"], "mixed-node")
            socks_yaml = yaml.safe_load((providers / "proto-socks.yaml").read_text(encoding="utf-8"))
            self.assertEqual({p["name"] for p in socks_yaml["proxies"]}, {"socks-node", "mixed-node"})
            v2_yaml = yaml.safe_load((providers / "proto-v2ray.yaml").read_text(encoding="utf-8"))
            self.assertEqual(v2_yaml["proxies"][0]["name"], "vmess-node")


class DiscoveryTests(unittest.TestCase):
    def _ss_link(self, host="1.1.1.1", port=8388, name="ss-one"):
        creds = base64.urlsafe_b64encode(b"aes-256-gcm:secret").decode().rstrip("=")
        return f"ss://{creds}@{host}:{port}#{name}"

    def _vmess_link(self, host="8.8.8.8", port="443", name="vm-one"):
        payload = dict(VMESS_JSON)
        payload.update({"ps": name, "add": host, "port": str(port)})
        return "vmess://" + base64.b64encode(json.dumps(payload).encode()).decode()

    def test_discover_section_fetches_filters_reachable_low_ms(self):
        settings = {
            "discovery": {
                "shadowsocks_sources": ["https://example.test/ss.txt"],
                "max_ms": 650,
                "limit": 2,
                "timeout": 0.5,
                "workers": 2,
            }
        }
        body = "\n".join(
            [
                self._ss_link("1.1.1.1", 8388, "ss-fast"),
                self._ss_link("8.8.8.8", 443, "ss-slow"),
                self._vmess_link(),
            ]
        )
        latency = {"1.1.1.1": 120.0, "8.8.8.8": 900.0}
        with mock.patch.object(discovery, "_fetch_text", return_value=body) as fetch, \
             mock.patch.object(discovery, "_port", side_effect=lambda h, p, timeout=2.0: latency.get(str(h))):
            result = discovery.discover_section(
                settings, "shadowsocks", max_ms=650, limit=2, timeout=0.5, workers=2
            )
        fetch.assert_called_once()
        self.assertTrue(result["fetched"])
        self.assertEqual(result["fetched_sources"], 1)
        self.assertEqual(result["configured_sources"], 1)
        self.assertEqual(result["candidates"], 2)
        self.assertEqual(result["reachable"], 2)
        self.assertEqual(len(result["accepted"]), 1)
        accepted = result["accepted"][0]
        self.assertEqual(accepted["type"], "ss")
        self.assertEqual(accepted["server"], "1.1.1.1")
        self.assertEqual(accepted["port"], 8388)
        self.assertEqual(accepted["latency_ms"], 120.0)
        self.assertTrue(accepted["free"])
        self.assertEqual(result["best_ms"], 120.0)

    def test_discover_section_accepts_v2ray_family_and_share_links(self):
        settings = {
            "discovery": {
                "v2ray_sources": [
                    self._vmess_link("9.9.9.9", 443, "vm-direct"),
                    "https://example.test/v2ray.txt",
                ],
                "limit": 5,
            }
        }
        body = "\n".join(
            [
                self._vmess_link("8.8.4.4", 8443, "vm-list"),
                self._ss_link(),
            ]
        )
        with mock.patch.object(discovery, "_fetch_text", return_value=body), \
             mock.patch.object(discovery, "_port", return_value=95.0):
            result = discovery.discover_section(
                settings, "v2ray", max_ms=650, limit=5, timeout=0.5, workers=2
            )
        self.assertEqual(result["configured_sources"], 2)
        self.assertEqual(result["fetched_sources"], 2)
        self.assertEqual(result["candidates"], 2)
        self.assertEqual(len(result["accepted"]), 2)
        self.assertTrue(all(p["type"] == "vmess" for p in result["accepted"]))
        self.assertEqual({p["server"] for p in result["accepted"]}, {"9.9.9.9", "8.8.4.4"})

    def test_discover_section_dedupes_and_handles_source_errors(self):
        settings = {
            "discovery": {
                "shadowsocks_sources": [
                    "https://example.test/fail.txt",
                    self._ss_link("1.1.1.1", 8388, "dup-a"),
                    self._ss_link("1.1.1.1", 8388, "dup-b"),
                ]
            }
        }

        def fake_fetch(url, timeout):
            raise RuntimeError("offline")

        with mock.patch.object(discovery, "_fetch_text", side_effect=fake_fetch), \
             mock.patch.object(discovery, "_port", return_value=80.0):
            result = discovery.discover_section(
                settings, "shadowsocks", max_ms=650, limit=5, timeout=0.5, workers=2
            )
        self.assertFalse(result["errors"] == [])
        self.assertEqual(result["candidates"], 1)
        self.assertEqual(len(result["accepted"]), 1)
        self.assertTrue(any("offline" in err for err in result["errors"]))

    def test_apply_discovery_preserves_comments_merges_and_strips_metadata(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.yaml"
            path.write_text(
                "# top comment\n"
                "general:\n"
                "  listen: 0.0.0.0  # keep inline\n"
                "web:\n"
                "  port: 8009\n"
                "tasks:\n"
                "  - name: all\n"
                "    protocol: ss\n"
                "    port: 1180\n"
                "    strategy: url-test\n",
                encoding="utf-8",
            )
            result = {
                "generated": "2026-01-01 00:00:00",
                "shadowsocks": {
                    "fetched": True,
                    "accepted": [
                        {
                            "name": "ss-fast",
                            "type": "ss",
                            "server": "1.1.1.1",
                            "port": 8388,
                            "cipher": "aes-256-gcm",
                            "password": "secret",
                            "latency_ms": 120.0,
                            "source": "https://example.test/ss",
                            "free": True,
                        }
                    ],
                },
                "v2ray": {
                    "fetched": True,
                    "accepted": [
                        {
                            "name": "vm-fast",
                            "type": "vmess",
                            "server": "8.8.8.8",
                            "port": 443,
                            "uuid": "11111111-1111-1111-1111-111111111111",
                            "latency_ms": 88.0,
                            "source": "https://example.test/vm",
                            "free": True,
                        }
                    ],
                },
            }
            applied = discovery.apply_discovery(result, path)
            self.assertTrue(applied["updated"])
            text = path.read_text(encoding="utf-8")
            self.assertIn("# top comment", text)
            self.assertIn("# keep inline", text)
            self.assertEqual(text.count("\ndiscovered:"), 1)
            parsed = yaml.safe_load(text)
            self.assertEqual(parsed["discovered"]["shadowsocks"][0]["server"], "1.1.1.1")
            self.assertEqual(parsed["discovered"]["v2ray"][0]["server"], "8.8.8.8")

            # Second apply replaces the managed block rather than duplicating it.
            discovery.apply_discovery(result, path)
            text2 = path.read_text(encoding="utf-8")
            self.assertEqual(text2.count("\ndiscovered:"), 1)
            self.assertIn("# top comment", text2)

            settings = load_settings(path)
            static = {p["name"]: p for p in settings["static_proxies"]}
            self.assertIn("ss-fast", static)
            self.assertIn("vm-fast", static)
            for proxy in static.values():
                for metadata in ("latency_ms", "source", "free", "kind", "section", "discovered"):
                    self.assertNotIn(metadata, proxy)

    def test_apply_discovery_keeps_previous_entries_when_fetch_fails_or_partial(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "settings.yaml"
            path.write_text(
                "general:\n  port: 8009\n"
                "tasks:\n  - name: t1\n    port: 1180\n    strategy: url-test\n",
                encoding="utf-8",
            )
            base = {
                "generated": "run-1",
                "shadowsocks": {
                    "fetched": True,
                    "accepted": [
                        {"name": "ss-old", "type": "ss", "server": "1.1.1.1", "port": 8388, "password": "p"}
                    ],
                },
                "v2ray": {
                    "fetched": True,
                    "accepted": [
                        {"name": "vm-old", "type": "vmess", "server": "8.8.8.8", "port": 443, "uuid": "u"}
                    ],
                },
            }
            discovery.apply_discovery(base, path)
            # Failed fetch retains previous entries for that section.
            failed = {
                "generated": "run-2",
                "shadowsocks": {"fetched": False, "accepted": []},
                "v2ray": {
                    "fetched": True,
                    "accepted": [
                        {"name": "vm-new", "type": "vmess", "server": "9.9.9.9", "port": 443, "uuid": "u2"}
                    ],
                },
            }
            discovery.apply_discovery(failed, path)
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            self.assertEqual(data["discovered"]["shadowsocks"][0]["name"], "ss-old")
            self.assertEqual(
                [p["name"] for p in data["discovered"]["v2ray"]],
                ["vm-new", "vm-old"],
            )
            # Partial run (only shadowsocks) keeps the v2ray section untouched.
            partial = {
                "generated": "run-3",
                "shadowsocks": {
                    "fetched": True,
                    "accepted": [
                        {"name": "ss-new", "type": "ss", "server": "2.2.2.2", "port": 8388, "password": "q"}
                    ],
                },
            }
            discovery.apply_discovery(partial, path)
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
            self.assertEqual(data["discovered"]["v2ray"][0]["name"], "vm-new")
            self.assertEqual(data["discovered"]["shadowsocks"][0]["name"], "ss-new")

    def test_run_discovery_kinds_and_status(self):
        settings = {
            "discovery": {
                "enabled": True,
                "max_ms": 700,
                "limit": 4,
                "timeout": 0.5,
                "workers": 2,
                "shadowsocks_sources": ["https://example.test/ss"],
                "v2ray_sources": ["https://example.test/vm"],
            }
        }
        fake_ss = {"kind": "shadowsocks", "fetched": True, "accepted": [{"name": "x"}]}
        fake_vm = {"kind": "v2ray", "fetched": True, "accepted": []}
        with mock.patch.object(discovery, "discover_section", side_effect=[fake_ss, fake_vm]) as section:
            result = discovery.run_discovery(settings, kinds=["shadowsocks", "v2ray"])
        self.assertEqual(section.call_count, 2)
        self.assertEqual(result["accepted"], {"shadowsocks": 1, "v2ray": 0})
        self.assertEqual(result["max_ms"], 650)
        only_vm = discovery.run_discovery(settings, kinds=["vless"])
        self.assertIn("v2ray", only_vm)
        self.assertNotIn("shadowsocks", only_vm)

        st = discovery.status(settings)
        self.assertTrue(st["ok"])
        self.assertEqual(st["max_ms"], 650)
        self.assertEqual(st["shadowsocks"]["configured_sources"], 1)
        self.assertEqual(st["v2ray"]["configured_sources"], 1)
        self.assertNotIn("binaries", st)


class CliDiscoverySmokeTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "proxbox.cli", *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=45,
        )

    def test_help_lists_discover_and_new_protocols(self):
        proc = self.run_cli("help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.lower()
        for marker in (
            "discover",
            "shadowsocks",
            "v2ray",
            "socks",
            "mixed",
            "discovery",
            "650ms",
            "include_dead",
            "/api/discovery",
        ):
            self.assertIn(marker, out)
        for args in (("discover", "--help"), ("protocols", "--help")):
            sub = self.run_cli(*args)
            self.assertEqual(sub.returncode, 0, sub.stderr)
        self.assertIn("--dry-run", self.run_cli("discover", "--help").stdout)
        self.assertIn("--apply", self.run_cli("discover", "--help").stdout)

    def test_status_mentions_free_discovery(self):
        proc = self.run_cli("status")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Free discovery", proc.stdout)
        self.assertIn("shadowsocks", proc.stdout)
        self.assertIn("v2ray", proc.stdout)
        self.assertIn("max_ms=650", proc.stdout)


class DashboardDiscoveryApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        web_dir = str(ROOT / "web")
        if web_dir not in sys.path:
            sys.path.insert(0, web_dir)
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "proxbox_web.settings")
        try:
            import django

            django.setup()
        except Exception as exc:  # pragma: no cover
            raise unittest.SkipTest(f"Django unavailable: {exc}")

    def test_discovery_endpoints(self):
        from django.test import RequestFactory
        from dashboard import views

        factory = RequestFactory()
        settings = {
            "discovery": {
                "enabled": True,
                "max_ms": 800,
                "limit": 8,
                "timeout": 2.0,
                "workers": 16,
                "shadowsocks_sources": ["https://example.test/ss"],
                "v2ray_sources": ["https://example.test/vm"],
            }
        }
        with mock.patch.object(views, "load_settings", return_value=settings):
            res = views.api_discovery_status(factory.get("/api/discovery/status"))
            self.assertEqual(res.status_code, 200)
            data = json.loads(res.content.decode("utf-8"))
            self.assertTrue(data["ok"])
            self.assertEqual(data["discovery"]["max_ms"], 650)
            self.assertIn("shadowsocks", data["discovery"])
            self.assertIn("v2ray", data["discovery"])
            self.assertNotIn("binaries", data["discovery"])

            with mock.patch(
                "proxbox.discovery.run_discovery",
                return_value={
                    "ok": True,
                    "max_ms": 650,
                    "limit": 8,
                    "shadowsocks": {"accepted": []},
                    "v2ray": {"accepted": []},
                },
            ) as run:
                post = views.api_discovery(
                    factory.post(
                        "/api/discovery",
                        data=json.dumps({"apply": False}),
                        content_type="application/json",
                    )
                )
            self.assertEqual(post.status_code, 200)
            post_data = json.loads(post.content.decode("utf-8"))
            self.assertTrue(post_data["ok"])
            run.assert_called_once()
            self.assertEqual(views.api_discovery(factory.put("/api/discovery")).status_code, 405)

    def test_dashboard_index_surfaces_discovery_and_dead_filter(self):
        from django.test import RequestFactory
        from dashboard import views

        html = views.index(RequestFactory().get("/")).content.decode("utf-8")
        for marker in (
            'id="discoveryPanel"',
            'id="discBtn"',
            'id="discDryBtn"',
            'id="showDeadBox"',
            "/api/discovery",
            "include_dead=1",
            "renderDiscovery(",
            "discoverNow(",
            "disc.title",
        ):
            self.assertIn(marker, html)


if __name__ == "__main__":
    unittest.main()
