import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from proxbox import configgen
from proxbox.settings import load_settings

ROOT = Path(__file__).resolve().parent.parent


class SettingsAndConfiggenTests(unittest.TestCase):
    def test_shipped_settings_loads_cleanly(self):
        settings = load_settings(ROOT / "settings.yaml")
        self.assertTrue(settings["subscriptions"])
        self.assertGreaterEqual(len(settings["discovery"]["shadowsocks_sources"]), 1)
        self.assertGreaterEqual(len(settings["discovery"]["v2ray_sources"]), 1)
        self.assertLessEqual(settings["discovery"]["max_ms"], 650)
        self.assertEqual(
            set(settings["layers"].keys()),
            {"tor", "dnstunnel", "v2ray"},
        )
        self.assertTrue(all(task["name"] for task in settings["tasks"]))

    def test_generate_configs_writes_mihomo_and_proxychains(self):
        settings = load_settings(ROOT / "settings.yaml")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            providers = root / "providers"
            proxychains = root / "proxychains"
            aliases = root / "aliases"
            for directory in (providers, proxychains, aliases):
                directory.mkdir()
            mapping = {
                "RUNTIME_DIR": root,
                "PROVIDERS_DIR": providers,
                "PROXYCHAINS_DIR": proxychains,
                "PROXYCHAINS_TMPL": ROOT / "templates" / "proxychains.conf.tmpl",
                "CONFIG_FILE": root / "config.yaml",
                "TASKS_FILE": root / "tasks.tsv",
                "ALIASES_DIR": aliases,
                "ALIASES_SH": root / "aliases.sh",
            }
            patches = [mock.patch.object(configgen, name, value) for name, value in mapping.items()]
            with mock.patch.object(configgen, "ensure_dirs", lambda: None):
                for patch in patches:
                    patch.start()
                try:
                    written = configgen.generate_configs(ROOT / "settings.yaml")
                finally:
                    for patch in reversed(patches):
                        patch.stop()
            config_yaml = yaml.safe_load((root / "config.yaml").read_text(encoding="utf-8"))
            self.assertIn("proxy-groups", config_yaml)
            self.assertIn("listeners", config_yaml)
            self.assertTrue(config_yaml["listeners"])
            self.assertIn(str(root / "config.yaml"), written)
            task = settings["tasks"][0]
            self.assertTrue((root / "proxychains" / f"{task['name']}.conf").is_file())


class CliSmokeTests(unittest.TestCase):
    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, "-m", "proxbox.cli", *args],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=45,
        )

    def test_help_lists_new_discovery_prune_and_protocols(self):
        proc = self.run_cli("help")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = proc.stdout.lower()
        for marker in (
            "discover",
            "prune",
            "shadowsocks",
            "v2ray",
            "socks",
            "mixed",
            "650ms",
            "include_dead",
            "/api/discovery",
        ):
            self.assertIn(marker, out)

    def test_subcommand_help_and_wrapper_syntax(self):
        for args in (("prune", "--help"), ("discover", "--help"), ("protocols", "--help")):
            proc = self.run_cli(*args)
            self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("--dry-run", self.run_cli("prune", "--help").stdout)
        self.assertIn("--apply", self.run_cli("discover", "--help").stdout)

        for script, command in (
            ("start.sh", "start"),
            ("status.sh", "status"),
            ("stop.sh", "stop"),
        ):
            text = (ROOT / script).read_text(encoding="utf-8")
            self.assertIn(f'proxbox-cli" {command}', text)
            self.assertNotIn("${0##*/}", text)
        for script in (
            "start.sh",
            "stop.sh",
            "status.sh",
            "install.sh",
            "update.sh",
            "uninstall.sh",
            "aliases.sh",
        ):
            proc = subprocess.run(
                ["bash", "-n", str(ROOT / script)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(proc.returncode, 0, f"{script}: {proc.stderr}")

    def test_status_mentions_prune_and_free_discovery(self):
        proc = self.run_cli("status")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("Auto-prune", proc.stdout)
        self.assertIn("Free discovery", proc.stdout)
        self.assertIn("shadowsocks", proc.stdout)
        self.assertIn("v2ray", proc.stdout)
        self.assertIn("650ms", proc.stdout)
        self.assertIn("max_delay_ms=650ms", proc.stdout)
        self.assertIn(">650ms", proc.stdout)

    def test_discover_status_json_shape(self):
        proc = self.run_cli("discover", "--status", "--json")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        data = json.loads(proc.stdout)
        self.assertTrue(data["ok"])
        self.assertLessEqual(data["max_ms"], 650)
        for section in ("shadowsocks", "v2ray"):
            self.assertIn(section, data)
            self.assertGreaterEqual(data[section]["configured_sources"], 1)
            self.assertIn("applied", data[section])
        self.assertNotIn("binaries", data)


class DashboardApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        web_dir = str(ROOT / "web")
        if web_dir not in sys.path:
            sys.path.insert(0, web_dir)
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "proxbox_web.settings")
        try:
            import django

            django.setup()
        except Exception as exc:  # pragma: no cover - optional dependency
            raise unittest.SkipTest(f"Django unavailable: {exc}")

    def test_servers_payload_has_discovery_and_no_removed_panel(self):
        from django.test import RequestFactory
        from dashboard import views

        factory = RequestFactory()
        payload = json.loads(
            views.api_servers(factory.get("/api/servers")).content.decode("utf-8")
        )
        self.assertTrue(payload["ok"])
        self.assertIn("discovery", payload)
        self.assertIn("include_dead", payload)
        self.assertIn("hidden_dead", payload)
        html = views.index(factory.get("/")).content.decode("utf-8")
        for marker in (
            'id="prunePanel"',
            'id="discoveryPanel"',
            'id="showDeadBox"',
            'id="discBtn"',
            'id="discDryBtn"',
            "/api/discovery",
            "/api/prune",
            "include_dead=1",
            "renderDiscovery(",
            "state.includeDead",
        ):
            self.assertIn(marker, html)

    def test_dead_servers_hidden_by_default_and_include_dead_opt_in(self):
        from django.test import RequestFactory
        from dashboard import views

        rows = [
            {"name": "alive", "protocol": "ss", "provider": "proto-ss", "delay": 40,
             "alive": True, "status": "alive", "rank": 1, "id": "ss-1"},
            {"name": "unknown", "protocol": "ss", "provider": "proto-ss", "delay": 0,
             "alive": False, "status": "unknown", "rank": 2, "id": "ss-2"},
            {"name": "dead", "protocol": "ss", "provider": "proto-ss", "delay": 0,
             "alive": False, "status": "dead", "rank": 3, "id": "ss-3"},
        ]
        summaries = [{"name": "ss", "provider": "proto-ss", "nodes": 3, "alive": 1, "fastest": 40}]
        factory = RequestFactory()
        settings = {"prune": {}, "discovery": {"enabled": True}}
        with mock.patch.object(views, "load_settings", return_value=settings), \
             mock.patch.object(views, "_collect_servers", return_value=(rows, summaries, True, None, None)), \
             mock.patch.object(views, "_collect_tasks", return_value=[]):
            default = json.loads(
                views.api_servers(factory.get("/api/servers")).content.decode("utf-8")
            )
            self.assertEqual([s["name"] for s in default["servers"]], ["alive", "unknown"])
            self.assertEqual(default["hidden_dead"], 1)
            self.assertEqual(default["total_servers"], 2)
            self.assertEqual(default["all_servers"], 3)
            self.assertFalse(default["include_dead"])

            shown = json.loads(
                views.api_servers(factory.get("/api/servers?include_dead=1")).content.decode("utf-8")
            )
            self.assertEqual([s["name"] for s in shown["servers"]], ["alive", "unknown", "dead"])
            self.assertEqual(shown["hidden_dead"], 0)
            self.assertTrue(shown["include_dead"])

            shown_alias = json.loads(
                views.api_servers(factory.get("/api/servers?show_dead=true")).content.decode("utf-8")
            )
            self.assertEqual(len(shown_alias["servers"]), 3)

    def test_healthz_returns_ok(self):
        from django.test import RequestFactory
        from dashboard import views

        response = views.healthz(RequestFactory().get("/healthz"))
        self.assertEqual(response.status_code, 200)
        data = json.loads(response.content.decode("utf-8"))
        self.assertTrue(data["ok"])


if __name__ == "__main__":
    unittest.main()
