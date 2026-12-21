"""ProxBox management CLI.

Run via the `proxbox-cli` wrapper (uses the project's isolated venv).

Commands:
    setup            regenerate runtime configs from settings.yaml
    start            start mihomo (systemd unit if installed, else background)
    stop             stop mihomo
    restart          restart mihomo
    status           show service/port summary sorted by latency (ms)
    list             show proxy groups, selected node and node counts
    switch G N       manually select NODE inside GROUP (select strategy)
    pick [TASK]      auto-select the fastest ALIVE node for select groups
    update           refresh every source + reload mihomo providers now
    autoupdate       install/remove the automatic refresh cron job
    sources          show sources, intervals and cached node counts
    test             show exit IP for every task port (plus direct IP)
    run TASK -- CMD  execute a command through proxychains4 for a task
    list-sources     preview what the subscription currently contains
    protocols        show per-protocol node counts + fastest ms (v2ray/socks/mixed included)
    prune            remove confirmed dead/timed-out servers from provider caches
    discover         find free low-ms Shadowsocks/V2Ray servers from public sources
    web              run the Django dashboard (all protocols + ms, port 8009)
    doctor           full health/environment check
    where            print important project paths
    help             show full help or help for one command (e.g. `help status`)
"""
import argparse
import json
import os
import shutil
import signal
import socket
import subprocess
import sys
import time

from . import __version__
from . import fastest as fastest_policy
from . import views
from .paths import (
    ALIASES_DIR,
    ALIASES_SH,
    CONFIGS_JSON,
    CONFIGS_TSV,
    CONFIG_FILE,
    FASTEST_TXT,
    FASTEST_YAML,
    LOGS_DIR,
    MIHOMO_BIN,
    MIHOMO_LOG,
    MIHOMO_PID,
    PROVIDERS_DIR,
    PROXYCHAINS_DIR,
    PROJECT_ROOT,
    RUNTIME_DIR,
    SERVICE_FILE,
    TASKS_FILE,
    ensure_dirs,
)
from .settings import SettingsError, connect_host, load_settings
from .configgen import generate_configs
from .controller import Controller, ControllerError
from .tester import direct_ip, exit_ip

GREEN, RED, YELLOW, DIM, BOLD, END = (
    "\033[92m", "\033[91m", "\033[93m", "\033[2m", "\033[1m", "\033[0m",
)


def say(tag: str, color: str, msg: str) -> None:
    print(f"{color}[{tag}]{END} {msg}")


def info(msg): say("--", DIM, msg)
def ok(msg): say("OK", GREEN, msg)
def warn(msg): say("!!", YELLOW, msg)
def fail(msg): say("XX", RED, msg)


def port_open(port: int, host: str = "127.0.0.1", timeout: float = 1.0) -> bool:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return True
    except OSError:
        return False


def mihomo_version() -> str:
    try:
        out = subprocess.run([str(MIHOMO_BIN), "-v"], capture_output=True, text=True, timeout=10)
        return out.stdout.splitlines()[0].strip() if MIHOMO_BIN.exists() else ""
    except Exception:  # noqa: BLE001
        return ""


def controller(settings) -> Controller:
    g = settings["general"]
    return Controller(g["controller_host"], g["controller_port"], g["controller_secret"])


def service_mode() -> str:
    return "systemd" if SERVICE_FILE.exists() else "background"


def pid_alive() -> bool:
    if not MIHOMO_PID.exists():
        return False
    try:
        pid = int(MIHOMO_PID.read_text().strip())
        os.kill(pid, 0)
        return True
    except (OSError, ValueError):
        return False


# ---------------------------------------------------------------- commands

def cmd_setup(args) -> None:
    ensure_dirs()
    from .fetcher import refresh_sources, rebuild_protocol_providers

    offline = bool(getattr(args, "offline", False))
    s = load_settings(getattr(args, "settings", None))
    if offline:
        info("offline mode — no downloads; using runtime/providers/ and seeds/providers/")
    for r in refresh_sources(s, offline=offline):
        if r["ok"]:
            ok(f"source '{r['name']}': {r['nodes']} nodes cached → {r['path']}")
        else:
            warn(f"source '{r['name']}': download failed ({r['error']}) — keeping old cache")
    counts = rebuild_protocol_providers(s)
    info("protocol providers: " + ", ".join(f"{name}={count}" for name, count in counts.items()))
    written = generate_configs(getattr(args, "settings", None))
    ok("runtime configuration generated from settings.yaml")
    for p in written:
        info(f"  {p}")
    print()
    info("all configs + current node + latency (ms): ./proxbox-cli configs")
    info("protocols: ./proxbox-cli protocols   |   layers: ./proxbox-cli layers")
    info("next: ./proxbox-cli start    (or sudo ./install.sh for auto-start)")
    info("shortcuts: px -l   |   sx -l   |   source ./aliases.sh")
    info("global usage: proxychains4 -f runtime/proxychains/<task>.conf <command>")


def cmd_start(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    mode = service_mode()
    if mode == "systemd":
        prefix = ["sudo"] if os.geteuid() != 0 else []
        subprocess.run(prefix + ["systemctl", "start", "proxbox"], check=False)
        time.sleep(2)
        st = subprocess.run(["systemctl", "is-active", "proxbox"], capture_output=True, text=True)
        if st.stdout.strip() == "active":
            ok("proxbox systemd service started")
        else:
            fail("systemd service failed to start — check: journalctl -u proxbox -e")
            sys.exit(1)
    else:
        if pid_alive():
            ok(f"mihomo already running (pid {MIHOMO_PID.read_text().strip()})")
        else:
            ensure_dirs()
            log = open(MIHOMO_LOG, "ab")
            proc = subprocess.Popen(
                [str(MIHOMO_BIN), "-d", str(RUNTIME_DIR)],
                stdout=log, stderr=subprocess.STDOUT, start_new_session=True,
            )
            MIHOMO_PID.write_text(str(proc.pid))
            info(f"started mihomo in background (pid {proc.pid})")

    # wait until every task port is listening
    deadline = time.time() + 30
    pending = {p for t in s["tasks"] for p in (t["port"], t.get("socks_port")) if p}
    while pending and time.time() < deadline:
        pending = {p for p in pending if not port_open(p)}
        if pending:
            time.sleep(1)
    if pending:
        warn(f"ports not listening yet: {sorted(pending)} — check log: {MIHOMO_LOG}")
    else:
        ok("all task ports are listening")

    # select groups have no automatic health picking — choose a live node now.
    try:
        _autopick_select(s, timeout=20)
    except ControllerError as e:
        warn(f"auto-pick skipped: {e}")


def cmd_stop(args) -> None:
    if service_mode() == "systemd":
        prefix = ["sudo"] if os.geteuid() != 0 else []
        subprocess.run(prefix + ["systemctl", "stop", "proxbox"], check=False)
        ok("proxbox systemd service stopped")
        return
    if pid_alive():
        pid = int(MIHOMO_PID.read_text().strip())
        os.kill(pid, signal.SIGTERM)
        for _ in range(10):
            if not pid_alive():
                break
            time.sleep(0.5)
        if pid_alive():
            os.kill(pid, signal.SIGKILL)
        ok(f"mihomo stopped (pid {pid})")
    else:
        info("mihomo is not running (no live pid file)")
    MIHOMO_PID.unlink(missing_ok=True)


def cmd_restart(args) -> None:
    cmd_stop(args)
    time.sleep(1)
    cmd_start(args)


def _ms_text(row: dict) -> str:
    """Colored `123ms` / `dead` / `ms n/a` for one snapshot row."""
    delay = int(row.get("delay") or 0)
    if delay > 0:
        return f"{GREEN}{delay}ms{END}"
    if row.get("status") == "dead":
        return f"{RED}dead{END}"
    return f"{DIM}ms n/a{END}"


def _latency_sort_key(row: dict) -> tuple:
    """Sort rows fastest first: measured ms, then dead, then unknown/no-ms."""
    delay = int(row.get("delay") or 0)
    if delay > 0:
        return (0, delay)
    if row.get("status") == "dead":
        return (1, 0)
    return (2, 0)


def _print_prune_discovery_status(s: dict) -> None:
    pr = s.get("prune") or {}
    states = (
        f"after_refresh={'on' if pr.get('after_refresh', True) else 'off'}, "
        f"after_run={'on' if pr.get('after_run', True) else 'off'}, "
        f"after_test={'on' if pr.get('after_test', True) else 'off'}"
    )
    print(
        f"{BOLD}Auto-prune (dead/timeout/>650ms){END}: "
        f"{'enabled' if pr.get('enabled', True) else 'disabled'} "
        f"({states}, min_failures={pr.get('min_failures', 1)}, "
        f"max_delay_ms={pr.get('max_delay_ms', 650)}ms) "
        "— remove now: ./proxbox-cli prune --dry-run"
    )
    try:
        from . import discovery

        st = discovery.status(s)
        ss = st.get("shadowsocks") or {}
        v2 = st.get("v2ray") or {}
        print(
            f"{BOLD}Free discovery{END}: "
            f"{'enabled' if st.get('enabled') else 'disabled'} "
            f"(max_ms={st.get('max_ms')}, limit={st.get('limit')}) — "
            f"shadowsocks sources={ss.get('configured_sources', 0)} "
            f"applied={ss.get('applied', 0)}, "
            f"v2ray sources={v2.get('configured_sources', 0)} "
            f"applied={v2.get('applied', 0)}"
        )
    except Exception as exc:  # noqa: BLE001
        warn(f"discovery status unavailable: {exc}")
    info(
        "free v2ray/socks/mixed protocols: "
        + ", ".join(
            p
            for p in ("v2ray", "socks", "mixed")
            if p in set((s.get("protocols") or {}).get("enabled") or [])
        )
    )


def cmd_status(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    mode = service_mode()
    snap = views.write_snapshot(s)
    by_name = {r["name"]: r for r in snap.get("rows", [])}
    tasks = sorted(s["tasks"], key=lambda t: _latency_sort_key(by_name.get(t["name"], {})))
    print(f"{BOLD}ProxBox v{__version__}{END} — service mode: {mode}")
    info(f"binary : {mihomo_version() or 'NOT FOUND'}")
    if mode == "systemd":
        st = subprocess.run(["systemctl", "is-active", "proxbox"], capture_output=True, text=True)
        print(f"  systemd : {st.stdout.strip()}")
    else:
        print(f"  process : {'running (pid ' + MIHOMO_PID.read_text().strip() + ')' if pid_alive() else 'stopped'}")
    _print_prune_discovery_status(s)
    if not snap.get("ok"):
        warn(f"controller unavailable ({snap.get('error')}) — latency shows ms n/a")
    info("id = config index (use with px/sx) — sorted by latency (ms), fastest first")
    for t in tasks:
        state = f"{GREEN}listening{END}" if port_open(t["port"]) else f"{RED}closed{END}"
        row = by_name.get(t["name"], {})
        idx = row.get("index", "-")
        line = f"  [{idx:>2}]  port {t['port']:<5} [{state}{END}]  {t['name']}  ({t['strategy']})"
        if t.get("socks_port"):
            sstate = f"{GREEN}listening{END}" if port_open(t["socks_port"]) else f"{RED}closed{END}"
            line += f"   socks {t['socks_port']} [{sstate}{END}]"
        line += f"   → {row.get('node', '-')} ({_ms_text(row)})"
        print(line)
    info(f"config snapshot: {CONFIGS_TSV}   (all configs: ./proxbox-cli configs)")
    info(f"log: {MIHOMO_LOG}")


def cmd_list(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    try:
        c = controller(s)
        data = c.proxies()["proxies"]
    except ControllerError as e:
        fail(f"controller: {e}")
        info("is mihomo running?  ./proxbox-cli start")
        sys.exit(1)
    snap = views.write_snapshot(s, c)
    by_name = {r["name"]: r for r in snap.get("rows", [])}
    for t in s["tasks"]:
        g = data.get(t["name"])
        if not g:
            warn(f"group '{t['name']}' not present in controller")
            continue
        now = g.get("now", "-")
        nodes = g.get("all", [])
        delay = int(by_name.get(t["name"], {}).get("delay") or 0)
        ms = f"{GREEN}{delay}ms{END}" if delay > 0 else f"{DIM}ms n/a{END}"
        print(f"{BOLD}{t['name']}{END} ({t['strategy']}, port {t['port']}) "
              f"→ current: {GREEN}{now}{END} ({ms})   [{len(nodes)} nodes]")
        if getattr(args, "verbose", False):
            for n in nodes:
                mark = "→" if n == now else " "
                detail = ""
                if n == now and delay > 0:
                    detail = f"  {delay}ms"
                print(f"   {mark} {n}{detail}")
    try:
        provs = c.providers()
        for prov in provs:
            info(f"provider '{prov.get('name', '?')}': "
                 f"{len(prov.get('proxies', []))} nodes, "
                 f"interval={prov.get('interval', '?')}s, "
                 f"updatedAt={prov.get('updatedAt', '?')}")
    except ControllerError:
        pass


def cmd_switch(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    c = controller(s)
    try:
        c.switch(args.group, args.node)
        g = c.group(args.group)
    except ControllerError as e:
        fail(str(e))
        sys.exit(1)
    if g.get("now") != args.node:
        warn(f"switch sent but group still reports '{g.get('now')}'")
    else:
        ok(f"{args.group} → {args.node}")
    views.write_snapshot(s, c)


def _alive_nodes(c: Controller, regex: str = "") -> list[tuple[int, str]]:
    """Collect (delay, name) for every provider node that passed health-check."""
    return [
        (n["delay"], n["name"])
        for n in fastest_policy.collect_nodes(c, regex)
        if n["alive"]
    ]


def _autopick_select(s: dict, timeout: float = 20.0, quiet: bool = False) -> None:
    """Pin every select task to the fastest alive node (lowest ms).

    Also re-tests url-test groups whose current node died. Shared with
    start/update/maintain so the policy is identical everywhere.
    """
    stats = fastest_policy.maintain(
        s, quiet=quiet, force_all=True, timeout=timeout
    )
    if quiet:
        return
    for sw in stats.get("switches", []):
        ok(f"{sw['task']} → {sw['to']} ({sw['delay']}ms, fastest — {sw['reason']})")
    for d in stats.get("dead", []):
        warn(f"{d['task']}: {d['reason']}"
             + (f" (was {d.get('node')})" if d.get("node") else ""))


def cmd_pick(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    c = controller(s)
    if args.task:
        targets = [
            t for t in s["tasks"]
            if t["name"] == args.task or str(t["port"]) == args.task
        ]
    else:
        targets = [t for t in s["tasks"] if t["strategy"] == "select"]
    if not targets:
        fail(f"no matching task '{args.task}'")
        sys.exit(1)
    rc = 0
    for t in targets:
        if t["strategy"] != "select":
            warn(f"{t['name']} is '{t['strategy']}' — auto-selects already")
            continue
        nodes = _alive_nodes(c, args.regex or t.get("filter", ""))
        if not nodes:
            # no health history yet (fresh reload) — ask mihomo to test the
            # group's nodes now, then look again
            try:
                c.group_delay(t["name"], s["general"]["health_check_url"])
            except ControllerError:
                pass
            nodes = _alive_nodes(c, args.regex or t.get("filter", ""))
        if not nodes:
            fail(f"{t['name']}: no alive node matched — run ./proxbox-cli list -v")
            rc = 1
            continue
        try:
            c.switch(t["name"], nodes[0][1])
        except ControllerError as e:
            fail(f"{t['name']}: {e}")
            rc = 1
            continue
        ok(f"{t['name']} → {nodes[0][1]} ({nodes[0][0]}ms)")
    views.write_snapshot(s, c)
    if rc:
        sys.exit(rc)


def cmd_fastest(args) -> None:
    """Rank servers by latency, show them with ms, and optionally apply one."""
    s = load_settings(getattr(args, "settings", None))
    c = controller(s)
    try:
        all_nodes = fastest_policy.collect_nodes(
            c, refresh=getattr(args, "refresh", False)
        )
    except ControllerError as e:
        fail(f"controller: {e}")
        info("is mihomo running?  ./proxbox-cli start")
        sys.exit(1)

    # keep the on-disk artifacts complete even when the display is filtered
    try:
        fastest_policy.write_fastest(all_nodes, s, limit=s["fastest"]["top_n"])
    except Exception as e:  # noqa: BLE001
        warn(f"could not write fastest artifacts: {e}")

    if getattr(args, "refresh", False):
        _maybe_prune(s, "test", c, quiet=True)

    task = None
    nodes = all_nodes
    requested_task = getattr(args, "task", None) or getattr(args, "pick", None)
    if requested_task:
        task = _find_task(s, requested_task)
        try:
            allowed = set(c.group(task["name"]).get("all") or [])
        except ControllerError as e:
            fail(f"{task['name']}: {e}")
            sys.exit(1)
        nodes = [
            n
            for n in all_nodes
            if n["name"] in allowed and fastest_policy.matches_task(task, n["name"])
        ]

    rx = getattr(args, "regex", None)
    if rx:
        import re as _re

        try:
            pattern = _re.compile(rx, _re.I)
        except _re.error:
            pattern = _re.compile(_re.escape(rx), _re.I)
        nodes = [n for n in nodes if pattern.search(n["name"])]

    alive = [n for n in nodes if n["alive"]]
    limit = getattr(args, "limit", None)
    if limit is None:
        limit = s["fastest"]["top_n"]
    shown = alive[:limit] if limit and limit > 0 else alive

    if getattr(args, "json", False):
        print(json.dumps(
            {
                "total": len(nodes),
                "alive": len(alive),
                "fastest": shown,
                "artifacts": {"txt": str(FASTEST_TXT), "yaml": str(FASTEST_YAML)},
            },
            ensure_ascii=False,
            indent=2,
        ))
    else:
        print(f"{BOLD}Fastest servers — lowest latency (ms) first{END}")
        if task:
            info(f"filtered to task '{task['name']}' (port {task['port']})")
        print(f"  {'rank':>4}  {'ms':>6}  {'status':<7}  {'provider':<12}  node")
        print(f"  {'-'*4}  {'-'*6}  {'-'*7}  {'-'*12}  {'-'*40}")
        if not shown:
            warn("no measured alive node yet — try: ./proxbox-cli fastest --refresh")
        for rank, n in enumerate(shown, 1):
            status = f"{GREEN}{'alive':<7}{END}"
            print(
                f"  {rank:>4}  {n['delay']:>6}  {status}  "
                f"{n['provider']:<12}  {n['name']}"
            )
        print()
        info(f"{len(alive)} alive / {len(nodes)} nodes shown (total ranked: {len(all_nodes)})")
        info(f"full ranking: {FASTEST_TXT}   mihomo provider: {FASTEST_YAML}")

    if getattr(args, "best_all", False):
        stats = fastest_policy.maintain(
            s, c=c, quiet=True, force_all=True, write=False
        )
        if not stats.get("switches"):
            info("all select groups already use their fastest alive node")
        for sw in stats.get("switches", []):
            ok(f"{sw['task']} → {sw['to']} ({sw['delay']}ms, fastest)")
        for d in stats.get("dead", []):
            warn(f"{d['task']}: {d['reason']}")
        return

    index = int(getattr(args, "index", 1) or 1)
    target = None
    if getattr(args, "pick", None):
        target = _find_task(s, args.pick)
    elif sys.stdin.isatty() and not getattr(args, "json", False):
        try:
            choice = input(
                f"Apply one of the top {len(shown)} servers? "
                "Enter rank (empty = skip): "
            ).strip()
        except EOFError:
            choice = ""
        if not choice:
            return
        try:
            index = int(choice)
        except ValueError:
            fail(f"'{choice}' is not a rank number")
            sys.exit(1)
        if not (1 <= index <= len(shown)):
            fail(f"rank must be between 1 and {len(shown)}")
            sys.exit(1)
        target = task or _prompt_task(s, default="task2-fastest")
    else:
        return

    if target is None:
        return
    if not shown:
        fail("nothing to apply")
        sys.exit(1)
    if not (1 <= index <= len(shown)):
        fail(f"--index must be between 1 and {len(shown)}")
        sys.exit(1)

    chosen = shown[index - 1]
    if target["strategy"] != "select":
        warn(
            f"{target['name']} uses strategy '{target['strategy']}' — "
            "mihomo may re-pick automatically; switching anyway"
        )
    try:
        fastest_policy.switch_node(c, target, chosen["name"])
    except ControllerError as e:
        fail(str(e))
        sys.exit(1)
    ok(
        f"{target['name']} → {chosen['name']} "
        f"({chosen['delay']}ms, rank #{index})"
    )
    views.write_snapshot(s, c)


def _find_task(s: dict, key: str) -> dict:
    key = str(key).strip()
    for i, t in enumerate(s["tasks"], 1):
        if key in (t["name"], str(t["port"]), str(t.get("socks_port"))):
            return t
    if key.isdigit() and 1 <= int(key) <= len(s["tasks"]):
        return s["tasks"][int(key) - 1]
    fail(f"unknown task '{key}' — known: {[t['name'] for t in s['tasks']]}")
    sys.exit(1)


def _prompt_task(s: dict, default: str = "") -> dict:
    print(f"{BOLD}Choose a config/task to pin{END}")
    for i, t in enumerate(s["tasks"], 1):
        print(f"  {i:>2}  {t['name']:<19} port {t['port']:<5} {t['strategy']}")
    try:
        choice = input(
            f"Task name/number/port [{default or s['tasks'][0]['name']}]: "
        ).strip()
    except EOFError:
        choice = ""
    if not choice:
        choice = default or s["tasks"][0]["name"]
    return _find_task(s, choice)


def cmd_maintain(args) -> None:
    """Apply the fastest-server policy now (replace dead/slow nodes)."""
    s = load_settings(getattr(args, "settings", None))
    try:
        stats = fastest_policy.maintain(
            s,
            quiet=getattr(args, "quiet", False),
            refresh=getattr(args, "refresh", False),
            force_all=getattr(args, "all", False),
            dry_run=getattr(args, "dry_run", False),
        )
    except ControllerError as e:
        fail(f"controller: {e}")
        info("is mihomo running?  ./proxbox-cli start")
        sys.exit(1)
    if getattr(args, "json", False):
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return
    if getattr(args, "quiet", False):
        return

    print(f"{BOLD}Fastest-server policy{END} — {stats.get('alive', 0)} alive / "
          f"{stats.get('nodes', 0)} ranked")
    if stats.get("error"):
        fail(stats["error"])
        sys.exit(1)
    for sw in stats.get("switches", []):
        verb = "would switch" if sw.get("dry_run") else "switched"
        ok(
            f"{sw['task']}: {verb} {sw['from']} → {sw['to']} "
            f"({sw['delay']}ms, {sw['reason']})"
        )
    for name in stats.get("tested", []):
        info(f"{name}: dead node re-tested; mihomo re-picks the fastest alive node")
    for d in stats.get("dead", []):
        if d.get("reason") == "re-tested":
            continue
        warn(f"{d['task']}: {d['reason']}")
    if not stats.get("switches") and not stats.get("dead"):
        ok("every task already uses its fastest alive node")
    for n in stats.get("fastest", [])[:5]:
        info(f"  {n['delay']:>5}ms  {n['name']}")
    info(f"ranking: {stats.get('artifacts', {}).get('txt', FASTEST_TXT)}")


def _maybe_prune(
    s: dict,
    trigger: str,
    c: Controller | None = None,
    *,
    quiet: bool = True,
    healthcheck: bool = False,
) -> dict | None:
    """Run automatic dead-node pruning; never break the calling command."""
    try:
        from .prune import run_prune

        stats = run_prune(
            s,
            c,
            trigger=trigger,
            healthcheck=healthcheck,
            timeout=15,
        )
        if not quiet:
            from .prune import summary_text

            info(summary_text(stats))
        return stats
    except Exception as exc:  # noqa: BLE001
        if not quiet:
            warn(f"auto-prune skipped: {exc}")
        return None


def cmd_prune(args) -> None:
    """Remove confirmed dead/timed-out nodes and refresh runtime artifacts."""
    s = load_settings(getattr(args, "settings", None))
    c = None
    try:
        c = controller(s)
    except Exception:  # noqa: BLE001
        c = None
    from .prune import run_prune, summary_text

    stats = run_prune(
        s,
        c,
        settings_path=getattr(args, "settings", None),
        trigger="manual",
        dry_run=bool(getattr(args, "dry_run", False)),
        healthcheck=bool(getattr(args, "healthcheck", False)),
        reload=not bool(getattr(args, "no_reload", False)),
        write_artifacts=not bool(getattr(args, "no_artifacts", False)),
        timeout=getattr(args, "timeout", None),
        respect_enabled=False,
    )
    if getattr(args, "json", False):
        print(json.dumps(stats, ensure_ascii=False, indent=2))
        return
    if stats.get("skipped"):
        info(summary_text(stats))
        return
    if not stats.get("ok"):
        fail(summary_text(stats))
        sys.exit(1)
    if stats.get("dry_run"):
        info(summary_text(stats))
    elif stats.get("removed"):
        ok(summary_text(stats))
    else:
        info(summary_text(stats))
    for item in stats.get("sources") or []:
        if item.get("removed"):
            info(
                f"  {item['name']}: {item['before']} → {item['after']} "
                f"(-{item['removed']}{', capped' if item.get('capped') else ''})"
            )
    for err in stats.get("errors") or []:
        warn(str(err))
    if getattr(args, "healthcheck", False):
        info(
            f"health-checked {len(stats.get('healthcheck', {}).get('providers') or [])} "
            "provider(s)"
        )
    info("dead/timed-out/>650ms nodes are pruned automatically after refresh/run/test:")
    info("  settings.yaml: prune.enabled / after_refresh / after_run / after_test / max_delay_ms")


def cmd_discover(args) -> None:
    """Find free low-ms Shadowsocks / V2Ray servers from public sources."""
    s = load_settings(getattr(args, "settings", None))
    from . import discovery

    if getattr(args, "status", False):
        data = discovery.status(s)
        if getattr(args, "json", False):
            print(json.dumps(data, ensure_ascii=False, indent=2))
        else:
            _print_discovery_status(data)
        return

    kinds = getattr(args, "kind", None) or None
    if kinds:
        flat = set()
        for item in kinds:
            for part in str(item).split(","):
                token = part.strip().lower()
                if token in ("all", ""):
                    flat.update({"shadowsocks", "v2ray"})
                elif token in ("shadowsocks", "ss"):
                    flat.add("shadowsocks")
                elif token in ("v2ray", "vless", "vmess"):
                    flat.add("v2ray")
                else:
                    fail(
                        f"unknown discovery kind '{token}' "
                        "(shadowsocks, v2ray, all)"
                    )
                    sys.exit(2)
        kinds = sorted(flat)
    result = discovery.run_discovery(
        s,
        max_ms=getattr(args, "max_ms", None),
        limit=getattr(args, "limit", None),
        timeout=getattr(args, "timeout", None),
        workers=getattr(args, "workers", None),
        kinds=kinds,
    )
    if getattr(args, "apply", False) and not getattr(args, "dry_run", False):
        try:
            applied = discovery.apply_discovery(result, getattr(args, "settings", None))
            result["applied"] = applied
            # Regenerate runtime configs so newly discovered proxies load.
            try:
                generate_configs(getattr(args, "settings", None))
            except Exception as exc:  # noqa: BLE001
                result["config_error"] = str(exc)
            try:
                controller(load_settings(getattr(args, "settings", None))).reload_config(
                    str(CONFIG_FILE)
                )
            except Exception:  # noqa: BLE001 — mihomo may not be running
                pass
        except Exception as exc:  # noqa: BLE001
            result["apply_error"] = str(exc)
    if getattr(args, "json", False):
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return
    _print_discovery_result(result)


def _print_discovery_status(data: dict) -> None:
    print(f"{BOLD}ProxBox discovery — free Shadowsocks / V2Ray sources{END}")
    info(
        f"enabled={data.get('enabled')} max_ms={data.get('max_ms')} "
        f"limit={data.get('limit')} timeout={data.get('timeout')}s "
        f"workers={data.get('workers')}"
    )
    for name in ("shadowsocks", "v2ray"):
        sec = data.get(name) or {}
        info(
            f"  {name}: configured sources={sec.get('configured_sources', 0)}, "
            f"applied proxies={sec.get('applied', 0)}"
        )
    info("probe + add reachable proxies: ./proxbox-cli discover --apply")


def _print_discovery_result(result: dict) -> None:
    print(f"{BOLD}ProxBox free Shadowsocks / V2Ray discovery{END} — {result.get('generated', '')}")
    info(
        f"threshold max_ms={result.get('max_ms')} limit={result.get('limit')} "
        f"timeout={result.get('timeout')}s workers={result.get('workers')}"
    )
    for name in ("shadowsocks", "v2ray"):
        sec = result.get(name) or {}
        if not sec:
            continue
        kept = sec.get("accepted") or []
        if kept:
            ok(
                f"{name}: {len(kept)} proxy(ies) ≤ {result['max_ms']}ms "
                f"(sources={sec.get('fetched_sources', 0)}/"
                f"{sec.get('configured_sources', 0)}, "
                f"candidates={sec.get('candidates')}, "
                f"reachable={sec.get('reachable')})"
            )
            for item in kept:
                info(
                    f"  {item.get('latency_ms')}ms  {item.get('server')}:{item.get('port')}  "
                    f"{item.get('type', '-')}  {item.get('name')}"
                )
        else:
            warn(
                f"{name}: no reachable proxy ≤ {result['max_ms']}ms "
                f"(sources={sec.get('fetched_sources', 0)}/"
                f"{sec.get('configured_sources', 0)}, "
                f"candidates={sec.get('candidates', 0)}, "
                f"errors={len(sec.get('errors') or [])})"
            )
        for err in sec.get("errors") or []:
            warn(f"  {err}")
    if result.get("apply_error"):
        fail(f"apply failed: {result['apply_error']}")
    elif result.get("applied"):
        ok(f"applied discovered proxies to {result['applied'].get('path')}")
    elif result.get("config_error"):
        warn(f"config regeneration skipped: {result['config_error']}")
    else:
        info("write discovered proxies: ./proxbox-cli discover --apply")


def cmd_update(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    quiet = getattr(args, "quiet", False)
    offline = bool(getattr(args, "offline", False))
    from .fetcher import refresh_sources, rebuild_protocol_providers

    if offline and not quiet:
        info("offline mode — reloading cached/seed providers only")
    results = refresh_sources(s, offline=offline)
    ok_any = False
    for r in results:
        if r["ok"]:
            if not quiet:
                ok(f"source '{r['name']}': {r['nodes']} nodes downloaded → {r['path']}")
            ok_any = True
        else:
            if not quiet:
                warn(f"source '{r['name']}': failed ({r['error']}) — old cache kept")
    if not ok_any:
        fail("no source could be refreshed — check network / settings.yaml (or use --offline)")
        sys.exit(1)
    try:
        counts = rebuild_protocol_providers(s)
        if not quiet:
            info("protocol providers: " + ", ".join(f"{n}={c}" for n, c in counts.items()))
    except Exception:  # noqa: BLE001
        pass

    c = controller(s)
    reloaded = False
    try:
        names = c.update_all_providers()
        if names:
            if not quiet:
                for name in names:
                    ok(f"mihomo reloaded provider '{name}' from cache")
            reloaded = True
    except ControllerError as e:
        if not quiet:
            warn(f"provider reload failed ({e}) — falling back to full config reload")
    if not reloaded:
        try:
            c.reload_config(str(CONFIG_FILE))
            if not quiet:
                ok("mihomo config reloaded from disk")
        except ControllerError as e:
            fail(str(e))
            sys.exit(1)

    # automatic dead/timed-out pruning after source refresh/reload
    _maybe_prune(s, "refresh", c, quiet=not quiet)

    # automatic part of the policy: lowest-ms nodes + replace dead servers
    stats = fastest_policy.maintain(
        s, c=c, quiet=True, force_all=True, timeout=10, refresh=False
    )
    if not quiet:
        for sw in stats.get("switches", []):
            ok(f"{sw['task']} → {sw['to']} ({sw['delay']}ms, fastest)")
        for d in stats.get("dead", []):
            warn(f"{d['task']}: {d['reason']}")
        if not stats.get("switches"):
            ok("all select groups already on their fastest alive node")
        info(f"fastest ranking: {FASTEST_TXT}")


def cmd_sources(args) -> None:
    """Show every configured subscription with its auto-update state and ms."""
    s = load_settings(getattr(args, "settings", None))
    from .settings import subscription_sources
    from .fetcher import provider_file
    import yaml

    c = controller(s)
    for src in subscription_sources(s):
        p = provider_file(src["name"])
        count = "?"
        if p.exists():
            try:
                count = len((yaml.safe_load(p.read_text(encoding="utf-8")) or {}).get("proxies") or [])
            except Exception:  # noqa: BLE001
                count = "?"
        print(f"{BOLD}{src['name']}{END}")
        info(f"  url      : {src['url']}")
        info(f"  interval : {src['interval_seconds']}s (auto-refresh timer)")
        info(f"  protocols: {', '.join(src.get('protocols') or [])}   max_nodes: {src.get('max_nodes', 0)}")
        info(f"  cache    : {p} ({count} nodes)")
        try:
            fast = views.provider_fastest(s, src["name"], c)
            if fast["delay"] > 0:
                info(f"  fastest  : {fast['name']} ({GREEN}{fast['delay']}ms{END}, {fast['type']})")
            else:
                info("  fastest  : ms n/a — run: ./proxbox-cli fastest --refresh")
        except ControllerError:
            info("  fastest  : ms n/a — mihomo is not running")

    # per-protocol providers (vless / reality / hysteria2 / ...)
    from .settings import protocol_provider_names
    from .fetcher import count_provider

    print(f"\n{BOLD}Protocol providers{END}")
    for name in protocol_provider_names(s):
        count = count_provider(provider_file(name))
        try:
            fast = views.provider_fastest(s, name, c) if count else {"delay": 0}
            ms = f"{GREEN}{fast['delay']}ms{END}" if fast.get("delay", 0) > 0 else f"{DIM}ms n/a{END}"
        except ControllerError:
            ms = f"{DIM}ms n/a{END}"
        print(f"  {name:<16} {count:>5} nodes   fastest {ms}")

    info("force a refresh now: ./proxbox-cli update   (auto-prunes dead nodes after refresh)")
    info("free low-ms discovery: ./proxbox-cli discover --apply  (Shadowsocks / V2Ray)")
    info("full ranking with ms: ./proxbox-cli fastest   |   all configs: ./proxbox-cli configs")
    info("protocol view: ./proxbox-cli protocols          |   layers: ./proxbox-cli layers")


def _layer_dir():
    from pathlib import Path

    return Path(RUNTIME_DIR) / "layers"


def _layer_pid(name: str):
    return _layer_dir() / f"{name}.pid"


def _layer_running(name: str) -> bool:
    pid_file = _layer_pid(name)
    if not pid_file.exists():
        return False
    try:
        os.kill(int(pid_file.read_text().strip()), 0)
        return True
    except (OSError, ValueError):
        return False


def cmd_layers(args) -> None:
    """Show/test the external transport layers (Tor, DNS tunnel, V2Ray)."""
    s = load_settings(getattr(args, "settings", None))
    layers = s.get("layers") or {}
    if getattr(args, "start", None):
        name = args.start
        layer = layers.get(name)
        if not layer:
            fail(f"unknown layer '{name}' — configured: {', '.join(layers) or '(none)'}")
            sys.exit(1)
        command = str(layer.get("start_command") or "").strip()
        if not command:
            fail(
                f"layers.{name}.start_command is empty — start the local service "
                "yourself or set start_command in settings.yaml"
            )
            sys.exit(1)
        layer_dir = _layer_dir()
        layer_dir.mkdir(parents=True, exist_ok=True)
        log = open(layer_dir / f"{name}.log", "ab")
        proc = subprocess.Popen(
            ["/bin/sh", "-c", command],
            stdout=log,
            stderr=subprocess.STDOUT,
            cwd=str(PROJECT_ROOT),
            start_new_session=True,
        )
        _layer_pid(name).write_text(str(proc.pid), encoding="utf-8")
        ok(f"layer '{name}' started (pid {proc.pid})")
        return
    if getattr(args, "stop", None):
        name = args.stop
        layer = layers.get(name) or {}
        command = str(layer.get("stop_command") or "").strip()
        stopped = False
        if command:
            subprocess.run(["/bin/sh", "-c", command], cwd=str(PROJECT_ROOT), check=False)
            stopped = True
        pid_file = _layer_pid(name)
        if pid_file.exists():
            try:
                os.kill(int(pid_file.read_text().strip()), signal.SIGTERM)
                stopped = True
            except (OSError, ValueError):
                pass
            pid_file.unlink(missing_ok=True)
        ok(f"layer '{name}' stopped" if stopped else f"layer '{name}' was not running")
        return

    try:
        c = controller(s)
        health = s["general"]["health_check_url"]
    except Exception:  # noqa: BLE001
        c = None
        health = ""
    rows = []
    for name, layer in layers.items():
        endpoint = f"{layer.get('server')}:{layer.get('port')}"
        opened = port_open(int(layer.get("port") or 0), str(layer.get("server") or "127.0.0.1"), 0.3)
        delay = -1
        if c is not None and layer.get("enabled"):
            try:
                delay = c.proxy_delay(f"layer-{name}", health, timeout=5000)
            except ControllerError:
                delay = -1
        chain_targets = [
            t["chain_of"] for t in s["tasks"] if t.get("layer") == name and t.get("kind") == "chain"
        ]
        rows.append(
            {
                "name": name,
                "enabled": bool(layer.get("enabled")),
                "kind": layer.get("kind"),
                "endpoint": endpoint,
                "open": opened,
                "running": _layer_running(name),
                "delay": delay,
                "listen_port": layer.get("listen_port"),
                "socks_port": layer.get("socks_port"),
                "chain_targets": chain_targets,
                "start_command": layer.get("start_command") or "",
            }
        )

    if getattr(args, "json", False):
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    print(f"{BOLD}ProxBox layers — Tor / DNS tunnel / V2Ray{END}")
    print(
        f"  {'layer':<10} {'on':<4} {'kind':<9} {'endpoint':<22} "
        f"{'open':<6} {'ms':>6}  standalone / chain"
    )
    print(f"  {'-'*10} {'-'*4} {'-'*9} {'-'*22} {'-'*6} {'-'*6}  {'-'*25}")
    for row in rows:
        state = f"{GREEN}yes{END}" if row["enabled"] else f"{DIM}no{END}"
        opened = f"{GREEN}yes{END}" if row["open"] else f"{RED}no{END}"
        ms = f"{row['delay']}ms" if row["delay"] > 0 else "-"
        extra = f"ports {row['listen_port']}/{row['socks_port']}"
        if row["chain_targets"]:
            extra += f"; chained: {len(row['chain_targets'])} task(s)"
        print(
            f"  {row['name']:<10} {state:<12} {row['kind']:<9} {row['endpoint']:<22} "
            f"{opened:<15} {ms:>6}  {extra}"
        )
    print()
    info("enable a layer: set  layers.<name>.enabled: true  (or 'auto') in settings.yaml")
    info("chain every task through it: chain_layers: [tor]   or per task: chain: [tor]")
    info("start a configured process: ./proxbox-cli layers --start tor")
    info("Tor: install with 'sudo apt install tor' (endpoint 127.0.0.1:9050)")
    info("DNS tunnel / V2Ray: point layers.<name>.port at your local SOCKS5 bridge")
    info("after editing settings.yaml: ./proxbox-cli setup && ./proxbox-cli restart")


def cmd_protocols(args) -> None:
    """Show each protocol provider with node counts and fastest latency."""
    s = load_settings(getattr(args, "settings", None))
    from .settings import protocol_provider_names
    from .fetcher import provider_file, count_provider

    names = protocol_provider_names(s)
    c = None
    try:
        c = controller(s)
    except Exception:  # noqa: BLE001
        c = None
    if getattr(args, "test", False) and c is not None:
        info("health-checking every protocol provider (this can take a while) ...")
        for name in names:
            try:
                c.provider_healthcheck(name, timeout=30)
            except ControllerError:
                pass
        _maybe_prune(s, "test", c, quiet=True)

    rows = []
    for name in names:
        path = provider_file(name)
        count = count_provider(path) if path.exists() else 0
        fastest = {"name": "-", "delay": 0, "type": "-"}
        if c is not None and count:
            try:
                fastest = views.provider_fastest(s, name, c)
            except ControllerError:
                pass
        rows.append({"provider": name, "nodes": count, **fastest})

    if getattr(args, "json", False):
        print(json.dumps(rows, ensure_ascii=False, indent=2))
        return

    print(f"{BOLD}ProxBox protocols — free nodes ranked by latency (ms){END}")
    print(f"  {'provider':<16} {'nodes':>6}  {'fastest ms':>10}  node")
    print(f"  {'-'*16} {'-'*6}  {'-'*10}  {'-'*34}")
    for row in rows:
        delay = row.get("delay") or 0
        ms = f"{GREEN}{delay}{END}" if delay > 0 else f"{DIM}-{END}"
        print(
            f"  {row['provider']:<16} {row['nodes']:>6}  {ms:>19}  {row.get('name', '-')}"
        )
    print()
    empty = [row["provider"] for row in rows if not row.get("nodes")]
    if empty:
        info(
            "empty provider(s): " + ", ".join(empty)
            + " — their groups use empty-fallback: REJECT instead of silently "
            "falling back to DIRECT (add a live node or refresh sources)"
        )
    info("free v2ray/socks/mixed families are included (proto-v2ray, proto-socks, proto-mixed)")
    info("dead/timed-out nodes are auto-pruned after health tests: ./proxbox-cli prune --dry-run")
    info("standalone configs are included in: ./proxbox-cli configs")
    info("re-test now: ./proxbox-cli protocols --test")
    info("raw ranking: ./proxbox-cli fastest")


def cmd_seed(args) -> None:
    """Export/restore provider caches for fully offline installs."""
    s = load_settings(getattr(args, "settings", None))
    from .fetcher import export_seeds, restore_seeds, rebuild_protocol_providers
    from .paths import SEEDS_DIR

    if getattr(args, "export", False):
        written = export_seeds(s, max_nodes=getattr(args, "limit", 0) or 0)
        ok(f"exported {len(written)} provider file(s) to {SEEDS_DIR}")
        for path in written:
            info(f"  {path}")
        return
    if getattr(args, "restore", False):
        written = restore_seeds(s, force=True)
        rebuild_protocol_providers(s)
        ok(f"restored {len(written)} provider file(s) from {SEEDS_DIR}")
        for path in written:
            info(f"  {path}")
        return

    files = sorted(SEEDS_DIR.glob("*.yaml")) if SEEDS_DIR.is_dir() else []
    if files:
        ok(f"seed directory: {SEEDS_DIR} ({len(files)} file(s))")
        for path in files:
            info(f"  {path.name}")
    else:
        warn(f"no seeds yet: {SEEDS_DIR}")
    info("export current cache: ./proxbox-cli seed --export --limit 80")
    info("restore seeds       : ./proxbox-cli seed --restore")
    info("offline install     : ./install.sh --offline")


def cmd_selftest(args) -> None:
    """One-shot check of protocols, layers and every task's exit IP."""
    s = load_settings(getattr(args, "settings", None))
    from .settings import protocol_provider_names
    from .fetcher import provider_file, count_provider

    if getattr(args, "json", False):
        data = {"protocols": {}, "layers": {}, "tasks": {}}
        for name in protocol_provider_names(s):
            data["protocols"][name] = count_provider(provider_file(name))
        for name, layer in (s.get("layers") or {}).items():
            data["layers"][name] = {
                "enabled": bool(layer.get("enabled")),
                "open": port_open(int(layer.get("port") or 0), str(layer.get("server") or "127.0.0.1"), 0.3),
            }
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print(f"{BOLD}ProxBox self-test{END}")
    ok(f"binary: {mihomo_version() or 'NOT FOUND'}")
    from .settings import subscription_sources

    for src in subscription_sources(s):
        path = provider_file(src["name"])
        count = count_provider(path) if path.exists() else 0
        (ok if count else warn)(f"source '{src['name']}': {count} cached node(s)")
    for name in protocol_provider_names(s):
        count = count_provider(provider_file(name))
        (ok if count else info)(f"protocol '{name}': {count} node(s)")

    for name, layer in (s.get("layers") or {}).items():
        opened = port_open(int(layer.get("port") or 0), str(layer.get("server") or "127.0.0.1"), 0.3)
        state = "enabled" if layer.get("enabled") else "disabled"
        line = f"layer '{name}' ({state}, {layer.get('kind')}): {layer.get('server')}:{layer.get('port')}"
        if opened:
            ok(line + " — port open")
        elif layer.get("enabled"):
            warn(line + " — enabled but port is closed")
        else:
            info(line + " — port closed (enable after installing the service)")

    if not getattr(args, "quick", False):
        print()
        info("testing exit IP of every config (this may take a minute) ...")
        limit = getattr(args, "limit", 0) or 0
        targets = s["tasks"][:limit] if limit else s["tasks"]
        failed = 0
        for t in targets:
            if not port_open(t["port"]):
                (warn if t.get("managed") is False else fail)(f"{t['name']}: port {t['port']} closed")
                failed += 1
                continue
            started = time.monotonic()
            try:
                ip = exit_ip(t["port"], connect_host(s["general"]["listen"]))
                elapsed = int((time.monotonic() - started) * 1000)
                print(f"  {t['name']:<24} {GREEN}{ip}{END} ({elapsed}ms)")
            except Exception as e:  # noqa: BLE001
                elapsed = int((time.monotonic() - started) * 1000)
                print(f"  {t['name']:<24} {RED}FAILED{END} ({elapsed}ms) — {e}")
                failed += 1
        if failed:
            warn(f"{failed} config(s) failed — free nodes/layers can be down; try ./proxbox-cli fastest --refresh")
        else:
            ok("all tested configs returned an exit IP")
    info("per-config node + ms: ./proxbox-cli configs")


def cmd_configs(args) -> None:
    """Show every generated config with the live node and its latency in ms."""
    s = load_settings(getattr(args, "settings", None))
    c = controller(s)
    if getattr(args, "refresh", False):
        info("re-testing every provider node (this can take a while) ...")
        try:
            fastest_policy.refresh_latency(c)
        except ControllerError as e:
            warn(f"health check failed: {e}")
    data = views.write_snapshot(s, c)
    if getattr(args, "json", False):
        print(json.dumps(data, ensure_ascii=False, indent=2))
        return

    print(f"{BOLD}ProxBox configs — current node + latency (ms){END}")
    if not data.get("ok"):
        warn(f"mihomo controller unavailable ({data.get('error')}) — live ms is not available")
        info("start mihomo with: ./proxbox-cli start")
    info("id = mixed port (use with px/sx) — sorted by latency (ms), fastest first")
    print(
        f"  {'id':>4}  {'name':<19} {'socks':<6} "
        f"{'strategy':<11} {'ms':>7}  {'status':<7} node"
    )
    print(
        f"  {'-'*4}  {'-'*19} {'-'*6} {'-'*11} {'-'*7}  "
        f"{'-'*7} {'-'*30}"
    )
    rows = sorted(
        data.get("rows", []),
        key=lambda r: (_latency_sort_key(r), str(r.get("name") or "")),
    )
    for row in rows:
        delay = int(row.get("delay") or 0)
        ms = f"{delay}" if delay > 0 else "-"
        status = row.get("status", "unknown")
        colored = {
            "alive": f"{GREEN}{'alive':<7}{END}",
            "dead": f"{RED}{'dead':<7}{END}",
        }.get(status, f"{DIM}{'unknown':<7}{END}")
        print(
            f"  {str(row['mixed_port']):>4}  {row['name']:<19} "
            f"{str(row['socks_port'] or '-'):<6} {row['strategy']:<11} "
            f"{ms:>7}  {colored} {row.get('node', '-')}"
        )
        info(f"      config: {row['config']}")
    print()
    info(f"mihomo config : {CONFIG_FILE}")
    info(f"snapshot      : {CONFIGS_TSV}")
    info(f"snapshot json : {CONFIGS_JSON}")
    info(f"fastest rank  : {FASTEST_TXT}")
    info("global use    : proxychains4 -f runtime/proxychains/<task>.conf <command>")
    info("                                (works from any directory)")


def cmd_upgrade(args) -> None:
    """Self-update: git pull + reinstall, preserving settings.yaml/runtime."""
    from . import updater

    try:
        report = updater.check(fetch=not getattr(args, "no_fetch", False))
    except updater.UpdateError as e:
        fail(str(e))
        sys.exit(1)

    if getattr(args, "json", False):
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{BOLD}ProxBox updater{END} — installed version v{report['version']}")
        for label, key in (
            ("root", "root"),
            ("remote", "remote"),
            ("branch", "branch"),
            ("upstream", "upstream"),
            ("commit", "commit"),
        ):
            info(f"  {label:<8}: {report.get(key)}")
        if report.get("dirty"):
            warn("  working tree: local changes present")
        if report.get("update_available"):
            warn(f"  status  : {report['behind']} new commit(s) available")
        else:
            ok("  status  : already up to date")

    if getattr(args, "check", False):
        sys.exit(0 if not report.get("update_available") else 2)

    must_pull = bool(report.get("update_available")) or bool(getattr(args, "ref", None))
    if not must_pull and not getattr(args, "force", False):
        if not getattr(args, "no_install", False):
            info(
                "nothing to update. To rebuild configs anyway: "
                "./install.sh --refresh"
            )
        return

    if report.get("dirty") and not (getattr(args, "stash", False) or getattr(args, "force", False)):
        fail(
            "local changes block the update. Commit them, or run "
            "./proxbox-cli upgrade --stash"
        )
        sys.exit(1)

    try:
        pulled = updater.pull(
            ref=getattr(args, "ref", None), stash=getattr(args, "stash", False)
        )
    except updater.UpdateError as e:
        fail(str(e))
        sys.exit(1)

    if pulled.get("changed"):
        ok(f"code updated: {pulled['before'][:7]} → {pulled['after'][:7]}")
    else:
        ok("already at the requested commit")
    if pulled.get("stash"):
        if pulled.get("stash_restored"):
            info(f"local changes restored from stash '{pulled['stash']}'")
        else:
            warn(
                f"stash '{pulled['stash']}' could not be restored automatically — "
                "inspect it with: git stash list"
            )

    if getattr(args, "no_install", False):
        info("--no-install given — apply the new code later with: ./install.sh --refresh")
        return

    info(
        "reinstalling: venv deps, runtime configs, protocols, cron, "
        "systemd, global commands ..."
    )
    rc = updater.reinstall()
    if rc != 0:
        fail(
            f"install.sh --refresh failed (exit {rc}). The code is updated; fix the "
            "error and run ./install.sh --refresh again."
        )
        sys.exit(rc)
    ok(f"ProxBox updated to v{updater.current_version()} and reinstalled")


def cmd_shims(args) -> None:
    """Install or remove the global commands (proxychains4, px, sx, proxbox)."""
    if getattr(args, "remove", False):
        script = PROJECT_ROOT / "uninstall.sh"
        cmd = ["bash", str(script), "--shims-only"]
    else:
        script = PROJECT_ROOT / "install.sh"
        cmd = ["bash", str(script), "--shims-only"]
    if not script.exists():
        fail(f"missing script: {script}")
        sys.exit(1)
    rc = subprocess.run(cmd, cwd=str(PROJECT_ROOT), check=False).returncode
    sys.exit(rc)


def cmd_autoupdate(args) -> None:
    """Install/remove user cron jobs: source refresh + fastest watchdog."""
    import subprocess

    update_marker = "# proxbox-autoupdate"
    watch_marker = "# proxbox-watchdog"
    markers = (update_marker, watch_marker)
    root = str(PROJECT_ROOT)
    log = f"{root}/logs/autoupdate.log"
    watch_log = f"{root}/logs/watchdog.log"
    s = load_settings(getattr(args, "settings", None))

    try:
        current = subprocess.run(
            ["crontab", "-l"], capture_output=True, text=True
        ).stdout
    except FileNotFoundError:
        fail("crontab not found — install cron or use the systemd timer")
        sys.exit(1)
    lines = [ln for ln in current.splitlines() if not any(m in ln for m in markers)]

    if args.remove:
        subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=False)
        ok("autoupdate + watchdog cron jobs removed")
        return

    if not args.install:
        hits = [ln for ln in current.splitlines() if any(m in ln for m in markers)]
        if hits:
            ok("automatic jobs are installed:")
            for ln in hits:
                print("  " + ln)
        else:
            warn("automatic jobs are NOT installed — run: ./proxbox-cli autoupdate --install")
        return

    flock = f"flock -n {root}/runtime/autoupdate.lock " if shutil.which("flock") else ""
    watch_flock = f"flock -n {root}/runtime/watchdog.lock " if shutil.which("flock") else ""
    step = _cron_step(s)
    watch_step = max(1, min(59, int(s["fastest"]["watchdog_minutes"])))
    update_entry = (
        f"*/{step} * * * * "
        f"cd {root} && {flock}{root}/proxbox-cli update --quiet "
        f">>{log} 2>&1 {update_marker}"
    )
    watch_entry = (
        f"*/{watch_step} * * * * "
        f"cd {root} && {watch_flock}{root}/proxbox-cli maintain --quiet "
        f">>{watch_log} 2>&1 {watch_marker}"
    )
    lines.extend([update_entry, watch_entry])
    subprocess.run(["crontab", "-"], input="\n".join(lines) + "\n", text=True, check=False)
    ok("automatic faster-server policy installed (user cron)")
    info(f"source refresh : {update_entry}")
    info(f"dead/slow watch: {watch_entry}")
    info(f"logs: {log}  |  {watch_log}")


def _cron_step(s: dict) -> int:
    """Turn the fastest configured source interval into a */N minute step."""
    try:
        from .settings import subscription_sources

        minutes = max(
            1, min(src["interval_seconds"] for src in subscription_sources(s)) // 60
        )
    except Exception:  # noqa: BLE001
        minutes = 30
    if minutes > 59:
        minutes = 59
    return minutes


def cmd_test(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    if not args.skip_direct:
        try:
            started = time.monotonic()
            ip = direct_ip()
            elapsed = int((time.monotonic() - started) * 1000)
            print(f"{BOLD}direct (no proxy){END} : {ip} ({elapsed}ms)")
        except Exception as e:  # noqa: BLE001
            warn(f"direct check failed: {e}")
    for t in s["tasks"]:
        started = time.monotonic()
        try:
            ip = exit_ip(t["port"], connect_host(s["general"]["listen"]))
            elapsed = int((time.monotonic() - started) * 1000)
            print(f"{BOLD}{t['name']}{END} (:{t['port']}) : {GREEN}{ip}{END} ({elapsed}ms)")
        except Exception as e:  # noqa: BLE001
            elapsed = int((time.monotonic() - started) * 1000)
            print(f"{BOLD}{t['name']}{END} (:{t['port']}) : {RED}FAILED{END} ({elapsed}ms) — {e}")
    _maybe_prune(s, "test", quiet=False)
    info("these IPs must differ from the direct IP above")
    info("node latency (ms) per task: ./proxbox-cli configs")


def cmd_run(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    key = args.task.lower()
    task = next(
        (t for t in s["tasks"] if t["name"].lower() == key or str(t["port"]) == key),
        None,
    )
    # numeric index (./proxbox-cli run 1 -- ...)
    if task is None and key.isdigit() and 1 <= int(key) <= len(s["tasks"]):
        task = s["tasks"][int(key) - 1]
    if task is None:
        fail(f"unknown task '{args.task}' — known: {[t['name'] for t in s['tasks']]}")
        sys.exit(1)
    if not shutil.which("proxychains4"):
        fail("proxychains4 is not installed — run: sudo apt install proxychains4")
        info("alternatives: ./proxbox-cli test  |  curl --socks5-hostname 127.0.0.1:%d ..." % task["port"])
        sys.exit(1)
    conf = PROXYCHAINS_DIR / f"{task['name']}.conf"
    if not conf.exists():
        fail(f"{conf} missing — run: ./proxbox-cli setup")
        sys.exit(1)
    cmd = args.command
    if not cmd:
        fail("no command given — usage: ./proxbox-cli run task1-eu -- curl https://api.ipify.org")
        sys.exit(1)
    info(f"via {task['name']} (:{task['port']}): {' '.join(cmd)}")
    try:
        proc = subprocess.run(["proxychains4", "-f", str(conf), *cmd])
        code = int(proc.returncode)
    except KeyboardInterrupt:
        code = 130
    # Automatic dead/timed-out pruning after the run (and after its exit).
    try:
        from .prune import run_prune

        run_prune(s, controller(s), trigger="run", timeout=15)
    except Exception:  # noqa: BLE001
        pass
    sys.exit(code)


def cmd_list_sources(args) -> None:
    from .fetcher import source_summary
    s = load_settings(getattr(args, "settings", None))
    try:
        st = source_summary(s)
    except Exception as e:  # noqa: BLE001
        fail(f"subscription fetch failed: {e}")
        info("tried main URL and mirror; check internet access and settings.yaml user_agent")
        sys.exit(1)
    ok(f"subscription reachable via: {st['source']}")
    info(f"URI lines: {st['total_lines']}   parsed nodes: {st['parsed_nodes']}")
    if st.get("by_type"):
        info("by protocol: " + ", ".join(f"{k}={v}" for k, v in st["by_type"].items()))
    print("sample node names:")
    for name, count in st["sample_countries"].items():
        print(f"   {count:>4} x {name}")
    info("current node + latency (ms) for every config: ./proxbox-cli configs")


def cmd_doctor(args) -> None:
    results = []

    def check(name, fn, critical=True):
        try:
            detail = fn()
            results.append((name, True, detail, critical))
            ok(f"{name}" + (f" — {detail}" if detail else ""))
        except Exception as e:  # noqa: BLE001
            results.append((name, False, str(e), critical))
            (fail if critical else warn)(f"{name} — {e}")

    check("python", lambda: f"{sys.version.split()[0]}")
    check("mihomo binary", lambda: mihomo_version() or (_ for _ in ()).throw(RuntimeError("bin/mihomo missing or not executable")))
    check("runtime generated", lambda: (
        f"config.yaml + {len(list(PROXYCHAINS_DIR.glob('*.conf')))} proxychains files"
        if CONFIG_FILE.exists() and list(PROXYCHAINS_DIR.glob('*.conf'))
        else (_ for _ in ()).throw(RuntimeError("run ./proxbox-cli setup"))
    ))

    s = load_settings(getattr(args, "settings", None))
    all_ports = [p for t in s["tasks"] for p in (t["port"], t.get("socks_port")) if p]
    check("task ports listening", lambda: "all listening" if all(
        port_open(p) for p in all_ports
    ) else (_ for _ in ()).throw(RuntimeError(
        f"closed: {[p for p in all_ports if not port_open(p)]} — ./proxbox-cli start"
    )))

    def _ctrl():
        controller(s).proxies()
        return "controller API OK"
    check("controller API", _ctrl, critical=False)

    def _sub():
        from .fetcher import source_summary
        st = source_summary(s, offline=getattr(args, "offline", False))
        types = ", ".join(f"{k}={v}" for k, v in st.get("by_type", {}).items())
        return f"{st['parsed_nodes']} nodes via {st['source']}" + (f" ({types})" if types else "")
    check("subscription reachable", _sub, critical=False)

    def _protocols():
        from .fetcher import provider_file, count_provider
        from .settings import protocol_provider_names

        counts = {n: count_provider(provider_file(n)) for n in protocol_provider_names(s)}
        total = sum(counts.values())
        return ", ".join(f"{n.replace('proto-', '')}={c}" for n, c in counts.items()) + f" (total {total})"
    check("protocol providers", _protocols, critical=False)

    def _layers():
        layers = s.get("layers") or {}
        enabled = [n for n, l in layers.items() if l.get("enabled")]
        if not enabled:
            return "no external layer enabled (Tor/DNS/V2Ray) — optional"
        detail = []
        for name in enabled:
            layer = layers[name]
            opened = port_open(int(layer.get("port") or 0), str(layer.get("server") or "127.0.0.1"), 0.3)
            detail.append(f"{name}={'open' if opened else 'CLOSED'}")
        return ", ".join(detail)
    check("layers (optional)", _layers, critical=False)

    def _prune_discovery():
        from . import discovery

        pr = s.get("prune") or {}
        st = discovery.status(s)
        ss = st.get("shadowsocks") or {}
        v2 = st.get("v2ray") or {}
        return (
            f"prune={'on' if pr.get('enabled', True) else 'off'} "
            f"(refresh/run/test, dead/timeout/{pr.get('max_delay_ms', 650)}ms); "
            f"discovery={'on' if st.get('enabled') else 'off'} "
            f"max_ms={st.get('max_ms')} — "
            f"shadowsocks={ss.get('configured_sources', 0)} sources "
            f"({ss.get('applied', 0)} applied), "
            f"v2ray={v2.get('configured_sources', 0)} sources "
            f"({v2.get('applied', 0)} applied)"
        )
    check("auto-prune + free discovery", _prune_discovery, critical=False)

    check("proxychains4 installed", lambda: (
        "found" if shutil.which("proxychains4")
        else (_ for _ in ()).throw(RuntimeError("sudo apt install proxychains4"))
    ), critical=False)

    def _wrapper():
        wrapper = PROJECT_ROOT / "proxychains4"
        if not wrapper.exists():
            raise RuntimeError("proxychains4 wrapper missing — run ./install.sh --refresh")
        return f"global wrapper: {wrapper}"
    check("global proxychains wrapper", _wrapper, critical=False)

    def _configs():
        snap = views.write_snapshot(s)
        if not snap.get("ok"):
            raise RuntimeError(f"controller unavailable: {snap.get('error')}")
        alive = [r for r in snap["rows"] if r.get("status") == "alive"]
        fastest = min(alive, key=lambda r: r["delay"]) if alive else None
        if fastest:
            return (
                f"{len(alive)}/{len(snap['rows'])} tasks alive; "
                f"fastest: {fastest['name']} ({fastest['delay']}ms)"
            )
        return "no measured alive node yet — run ./proxbox-cli fastest --refresh"
    check("config view + latency", _configs, critical=False)

    def _exit():
        t = s["tasks"][0]
        started = time.monotonic()
        ip = exit_ip(t["port"], connect_host(s["general"]["listen"]))
        elapsed = int((time.monotonic() - started) * 1000)
        return f"exit IP via {t['name']}: {ip} ({elapsed}ms)"
    check("proxy path works", _exit, critical=False)

    critical_failed = [r for r in results if not r[1] and r[3]]
    print()
    if critical_failed:
        fail(f"{len(critical_failed)} critical check(s) failed — fix above, then re-run doctor")
        sys.exit(1)
    ok("all critical checks passed")


def cmd_web(args) -> None:
    """Run the Django dashboard (default http://0.0.0.0:8009/)."""
    s = load_settings(getattr(args, "settings", None))
    web = s.get("web") or {}
    host = getattr(args, "host", None) or web.get("host") or "0.0.0.0"
    port = int(getattr(args, "port", None) or web.get("port") or 8009)
    manage = PROJECT_ROOT / "web" / "manage.py"
    if not manage.exists():
        fail(f"web dashboard not found: {manage}")
        sys.exit(1)
    if not (1 <= port <= 65535):
        warn(f"web port {port} is outside the valid TCP range 1-65535")
        sys.exit(2)
    try:
        import django  # noqa: F401
    except ImportError:
        fail("Django is not installed in the venv — run: ./venv/bin/pip install -r requirements.txt")
        sys.exit(1)
    if host in ("0.0.0.0", "::"):
        ok(f"dashboard: http://<server-ip>:{port}/  (local: http://127.0.0.1:{port}/)")
    else:
        ok(f"dashboard: http://{host}:{port}/")
    info(
        "bind: " + host + f":{port}  "
        "(API: /api/servers, /api/refresh, /api/prune, /api/discovery, /healthz)"
    )
    info("dashboard shows protocols/servers with ms, auto-prune and discovery controls.")
    info("Ctrl+C stops the web server; mihomo keeps running.")
    cmd = [sys.executable, str(manage), "runserver", f"{host}:{port}", "--noreload"]
    try:
        subprocess.run(cmd, cwd=str(PROJECT_ROOT / "web"), check=False)
    except KeyboardInterrupt:
        info("dashboard stopped")


def cmd_where(args) -> None:
    for label, path in [
        ("project root", PROJECT_ROOT),
        ("settings (edit me)", PROJECT_ROOT / "settings.yaml"),
        ("mihomo binary", MIHOMO_BIN),
        ("generated mihomo config", CONFIG_FILE),
        ("proxychains configs", PROXYCHAINS_DIR),
        ("global proxychains wrapper", PROJECT_ROOT / "proxychains4"),
        ("shell aliases (source me)", ALIASES_SH),
        ("executable aliases", ALIASES_DIR),
        ("task/port table", TASKS_FILE),
        ("live configs + ms (tsv)", CONFIGS_TSV),
        ("live configs + ms (json)", CONFIGS_JSON),
        ("fastest servers (txt)", FASTEST_TXT),
        ("fastest servers (yaml)", FASTEST_YAML),
        ("protocol providers", PROVIDERS_DIR / "proto-reality.yaml"),
        ("discovered free configs", PROJECT_ROOT / "runtime" / "discovered"),
        ("discovery module", PROJECT_ROOT / "proxbox" / "discovery.py"),
        ("web dashboard (Django)", PROJECT_ROOT / "web"),
        ("web wrapper", PROJECT_ROOT / "web.sh"),
        ("offline seeds", PROJECT_ROOT / "seeds" / "providers"),
        ("self-updater", PROJECT_ROOT / "update.sh"),
        ("installer", PROJECT_ROOT / "install.sh"),
        ("mihomo log", MIHOMO_LOG),
        ("docs (fa)", PROJECT_ROOT / "docs" / "TUTORIAL.fa.md"),
        ("docs (en)", PROJECT_ROOT / "docs" / "TUTORIAL.en.md"),
    ]:
        print(f"{BOLD}{label:<26}{END} {path}")


# ---------------------------------------------------------------- main

def _help_tasks_table() -> str:
    """Dynamic task/port table embedded in `proxbox-cli -h`."""
    try:
        s = load_settings()
    except Exception:  # noqa: BLE001
        return "  (settings.yaml not readable yet — run ./proxbox-cli setup after editing it)"
    lines = [
        f"  {'#':>2}  {'name':<19} {'mixed':<6} {'socks':<6} {'strategy':<12} filter",
        f"  {'-'*2}  {'-'*19} {'-'*6} {'-'*6} {'-'*12} {'-'*24}",
    ]
    for i, t in enumerate(s["tasks"], 1):
        filt = (t.get("filter") or "(all nodes)")[:34]
        lines.append(
            f"  {i:>2}  {t['name']:<19} {t['port']:<6} "
            f"{str(t.get('socks_port', '-')):<6} {t['strategy']:<12} {filt}"
        )
    return "\n".join(lines)


def _help_epilog() -> str:
    root = PROJECT_ROOT
    tasks = _help_tasks_table()
    return f"""
QUICK START
  ./proxbox-cli setup          # download sources -> runtime/providers/*.yaml + build runtime/
  ./proxbox-cli start          # start mihomo
  ./proxbox-cli status         # task ports/nodes/ms + prune/discovery summary
  ./proxbox-cli configs        # every config + current node + latency (ms)
  ./proxbox-cli protocols      # v2ray/vless/vmess/reality/socks/mixed/... + fastest ms
  ./proxbox-cli prune          # remove confirmed dead/timed-out/>650ms nodes (also automatic)
  ./proxbox-cli discover --apply  # find free low-ms Shadowsocks / V2Ray servers
  ./proxbox-cli web            # Django dashboard (dead servers hidden by default) on :8009
  ./proxbox-cli layers         # Tor/DNS/V2Ray layers + chains (optional)
  ./proxbox-cli selftest       # one-shot test of sources/protocols/layers/configs
  ./px 1 curl -s https://api.ipify.org
  ./sx 1 curl -s https://api.ipify.org
  ./proxbox-cli doctor         # full health check
  ./proxbox-cli help status    # detailed help for one command

GLOBAL USE  (works from ANY directory after ./install.sh)
  proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
  proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
  proxychains4 --task task1-eu curl -s https://api.ipify.org
  ~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
  proxychains4 --help-tasks    # list tasks
  px ... | sx ... | proxbox ... | proxbox-web ...  are installed globally as well
  (the wrapper resolves project-relative -f paths and always execs /usr/bin/proxychains4)

CONFIGS + LATENCY (ms)
  ./proxbox-cli configs                 # all tasks sorted by ms (fastest first); id = mixed port
  ./proxbox-cli configs --refresh       # re-test now, then show fresh ms
  ./proxbox-cli configs --json          # runtime/configs.json format
  ./proxbox-cli status                  # ports + current node + ms (sorted by ms)
  ./proxbox-cli list                    # groups + current node + ms
  ./proxbox-cli list -v                 # every node (current node shows ms)
  ./proxbox-cli sources                 # sources + fastest node per source + ms
  ./proxbox-cli test                    # exit IP + round-trip time in ms
  ./proxbox-cli fastest                 # full ranking, lowest ms first
  px -l | sx -l                         # task table read from runtime/configs.tsv
  files: runtime/configs.tsv | runtime/configs.json | runtime/fastest.txt

WEB DASHBOARD  (Django, default :8009)
  ./proxbox-cli web                 # http://SERVER_IP:8009/
  ./web.sh                          # same, from any shell
  ./proxbox-cli web --host 127.0.0.1 --port 8009   # local-only
  settings.yaml: web.host, web.port (valid range 1-65535; 80009 is above the maximum TCP port, use 8009)
  The page lists every live protocol/server with ms (lowest first), hides dead
  servers by default (opt in with the "show dead" filter or ?include_dead=1 on
  the API), shows task IDs for ./px / ./sx / proxychains4, and has refresh-all /
  refresh-protocol / prune-dead / discover-free buttons (background job + live
  status). APIs: /api/servers, /api/refresh, /api/refresh/status, /api/prune,
  /api/discovery, /api/discovery/status, /healthz.

SELF-UPDATE  (keeps settings.yaml and runtime/providers/)
  ./update.sh                 # git pull + reinstall + restart
  ./update.sh --check         # report only (exit 2 = update available)
  ./update.sh --stash         # stash local changes, update, restore
  ./install.sh --update       # same updater from the installer
  ./install.sh --refresh      # rebuild current checkout (no git pull)
  ./proxbox-cli upgrade       # same as ./update.sh
  ./proxbox-cli upgrade --check --json

FASTEST SERVERS  (always lowest ms first — the same policy as the auto part)
  ./proxbox-cli fastest                   # ranked servers + interactive pick
  ./proxbox-cli fastest -n 25 --refresh   # re-test now, show top 25 with ms
  ./proxbox-cli fastest --task task5-japan # only servers usable by that config
  ./proxbox-cli fastest --pick task2-fastest --index 1   # pin rank #1 (fastest)
  ./proxbox-cli fastest --best-all        # pin every select group to its fastest
  ./proxbox-cli maintain                  # replace dead/slow servers right now
  ./proxbox-cli prune                     # delete dead/timed-out servers from caches
  ./proxbox-cli prune --dry-run --json    # preview only (auto after refresh/run/test)
  hard policy: never use dead servers or servers above 650ms (lower allowed;
  0/>650 config values clamp to 650ms); auto-prune removes them.
  ./proxbox-cli maintain --all --dry-run  # preview the fastest-node switches
  ranking files: runtime/fastest.txt (human) | runtime/fastest.yaml (mihomo)
  auto: `autoupdate --install` refreshes sources + runs the watchdog every
  fastest.watchdog_minutes (default 2 min); url-test groups always re-pick the
  lowest-ms alive node, select groups are repaired when their server dies.

PROTOCOLS + LAYERS  (all free; combined configs are generated automatically)
  ./proxbox-cli protocols                 # node count + fastest ms per protocol
  ./proxbox-cli protocols --test          # refresh health history, then rank
  ./proxbox-cli layers                    # Tor/DNS/V2Ray endpoint + open/closed
  ./proxbox-cli layers --test             # measure each layer's latency
  ./proxbox-cli layers --start tor        # run layers.tor.start_command
  ./proxbox-cli selftest --quick          # sources + protocol/layer port status
  ./proxbox-cli selftest                  # + exit IP and round-trip ms per config

  protocol providers (one file each, free nodes from every source):
    ss vmess vless v2ray trojan hysteria2 tuic anytls socks5 socks mixed http
    + privoxy burp quic (Hysteria2/TUIC/VLESS QUIC subset) pac (PAC files)
    + reality (VLESS XTLS subset)
    v2ray = additive family (vless/vmess/reality); socks = SOCKS5 family;
    mixed = mixed HTTP+SOCKS5 source/listener label (SOCKS5 wire type).
    standalone configs: proto-reality, proto-vless, proto-hysteria2, proto-vmess,
    proto-trojan, proto-ss, proto-anytls, proto-tuic, proto-privoxy, proto-burp,
    proto-quic, proto-pac, proto-http, proto-socks5, proto-v2ray, proto-socks,
    proto-mixed (ports in `configs`)

  automatic dead/slow-node cleanup (settings.yaml: prune.*):
    after refresh (dashboard/update), run (run command exits) or health test
    (test/protocols --test/fastest --refresh) confirmed timed-out nodes
    (health history delay <= 0, min_failures) and measured servers above
    max_delay_ms (hard cap 650ms) are removed from source caches; untested
    nodes are kept. Configs/providers/fastest ranking rebuild and mihomo
    reloads automatically. Manual: ./proxbox-cli prune [--dry-run]

  free endpoint discovery (settings.yaml: discovery.*):
    ./proxbox-cli discover --status     # configured sources + applied counts
    ./proxbox-cli discover --apply      # fetch free Shadowsocks/V2Ray sources,
                                         # TCP-probe candidates <= discovery.max_ms,
                                         # keep the fastest limit entries and save
                                         # them into the managed discovered: block
                                         # of settings.yaml (then rebuild configs)
    discovery.shadowsocks_sources / discovery.v2ray_sources accept public
    subscription URLs or individual ss:// / vless:// / vmess:// share links.
    A failed source keeps its previously applied entries; nothing is faked.

  external layers (optional local bridges):
    tor       127.0.0.1:9050   (sudo apt install tor)
    dnstunnel 127.0.0.1:7300   (dnstt-client / slipstream SOCKS)
    v2ray     127.0.0.1:10808  (xray/v2ray local SOCKS inbound)
    enable in settings.yaml: layers.<name>.enabled: true   (or "auto")
    chain every config through it:      chain_layers: [tor]
    chain only one task:                add   chain: [tor]   to that task
    combined configs appear as:         task1-eu-via-tor  (own port + ms)
    note: a layer needs its local service; `layers --test` shows exactly what is open.

OFFLINE  (no internet needed after the first cache/seed)
  ./install.sh --offline                  # use seeds/providers/ if runtime/ is empty
  ./proxbox-cli setup --offline           # rebuild configs from local cache only
  ./proxbox-cli update --offline          # reload cached providers into mihomo
  ./proxbox-cli seed --export --limit 80  # save current cache into seeds/providers/
  ./proxbox-cli seed --restore            # copy seeds back into runtime/providers/

TASKS / PORTS  (generated from settings.yaml -> tasks:)
{tasks}
  mixed port  = SOCKS5 + HTTP on one port  -> proxychains4, curl -x http://..., etc.
  socks port  = SOCKS5-only port           -> ./sx, ALL_PROXY=socks5h://..., curl --socks5-hostname
  strategy    = url-test (fastest alive) | select (manual) | fallback | load-balance (rotating IPs)
  group `select` can be switched with:  ./proxbox-cli switch <group> "<node>"
                                        ./proxbox-cli pick [group]   (fastest alive, automatic)

SHORTCUTS  (from anywhere after install.sh; ./px still works inside the project)
  px -l                               list tasks + current node + ms
  px  <task|port|index> <command>     run through proxychains4
  sx  <task|port|index> <command>     run through the task's SOCKS5 port
  px 4 curl ...         sx 4 curl ...           (index)
  px task4-us curl ...  sx 1084 curl ...        (name / mixed port / socks port)
  source ./aliases.sh     px1..pxN, sx1..sxN, pxip, pxlist, pxconfigs, pxfastest
  bin/aliases/px1 .. pxN  executable wrappers (also on PATH after source ./aliases.sh)

  Examples:
    ./px 13 curl -s https://api.ipify.org      # load-balance task = different exit IPs
    ./sx 5 git clone https://github.com/x/y    # static Go binaries / *_PROXY-aware tools
    curl --socks5-hostname 127.0.0.1:2081 https://api.ipify.org

WINDOWS (WSL2)  —  ports are reachable from Windows, px/sx are WSL-only
  ProxBox runs unchanged inside WSL2; WSL2 localhost forwarding exposes the
  same 127.0.0.1:<port> to Windows apps (FoxyProxy, browsers, curl.exe).
    1) inside WSL :  ./proxbox-cli start      (keeps the distro running)
    2) Windows    :  curl.exe -x http://127.0.0.1:1081 https://api.ipify.org
    3) FoxyProxy  :  type HTTP or SOCKS5, host 127.0.0.1,
                     port 1081 (mixed) or 2081 (SOCKS5-only)
    4) Windows system proxy (HTTP only): Settings -> Proxy -> 127.0.0.1:1081
  proxychains4 / px / sx / `run` work ONLY inside WSL (LD_PRELOAD, Unix env).
  If 127.0.0.1 does not answer from Windows: %UserProfile%\\.wslconfig ->
  [wsl2] localhostForwarding=true, then `wsl --shutdown` and start again.
  Full guide: README.en.md section 11  |  README.fa.md section 11

SETTINGS.YAML REFERENCE  (the only file you normally edit)
  subscription:            single source (backwards compatible)
    url                  base64 ss:// list or clash yaml URL
    mirror_url           fallback URL used by list-sources/doctor
    user_agent           browser-like UA (some free CDNs require it)
    interval_seconds     auto-refresh period in seconds (default 1800 = 30 min)
    exclude_filter       regex of node names to drop (e.g. "(?i)iran|tehran")

  subscriptions: []        OPTIONAL several sources at once (replaces `subscription:`)
    - name: source1
      url: https://...
      interval_seconds: 1800
      exclude_filter: ""
      protocols: [ss, vmess, vless, trojan, hysteria2, tuic, anytls]
      max_nodes: 200       # cap after balancing across protocols

  general:
    listen               bind address for proxy ports (default 0.0.0.0 = server IP + loopback)
    log_level            debug | info | warning | error | silent
    controller_host      mihomo REST API host (127.0.0.1)
    controller_port      mihomo REST API port (9090)
    controller_secret    REST API secret (change it)
    health_check_url     latency/health target measured through each node
    health_check_interval seconds between node health checks (default 300)

  fastest:                 ALWAYS choose the lowest-ms alive server
    enabled              true = enforce the fastest-server policy
    tolerance_ms         0 = switch as soon as a faster node exists (ms)
    lazy                 false = re-test url-test groups every interval
    stale_after_seconds  re-test a node without fresh latency after this time
    top_n                how many servers `fastest` / fastest.yaml keep
    max_delay_ms         hard cutoff: never use dead servers or servers above
                         650ms; lower allowed, 0/>650 clamp to 650
    replace_slower       replace a live but much slower select node
    slower_margin_ms     how many ms slower before replacing a live node
    watchdog_minutes     cron interval that replaces dead/slow nodes (default 2)

  protocols:               per-protocol providers + standalone configs
    enabled              [ss, vmess, vless, v2ray, trojan, hysteria2, tuic, anytls, socks5, socks, mixed]
    max_per_provider      cap of nodes kept in each proto-*.yaml (default 400)
    standalone           list of (name, protocol, port, socks_port, strategy)
                         (reality is derived from VLESS nodes automatically)

  layers:                  optional local transport layers
    <name>.enabled       true | false | auto (auto = enable when its port is open)
    <name>.kind          socks5 | auto | protocol
    <name>.server/port   local SOCKS endpoint, e.g. tor 127.0.0.1:9050
    <name>.listen_port   standalone mixed port generated for the layer
    <name>.socks_port    standalone SOCKS5-only port
    <name>.port_offset   chained configs use task.port + port_offset
    <name>.chain         [] | all task names (overrides chain_layers)
  chain_layers: []         e.g. [tor] = every task also gets a -via-tor config

  prune:                   automatic dead/timed-out/>650ms node removal
    enabled              true = automatic pruning active
    after_refresh        prune after refresh (default true)
    after_run            prune after `run` exits (default true)
    after_test           prune after health tests (default true)
    min_failures         failed history entries needed before removal (default 1)
    max_delay_ms         remove measured nodes above this ms (hard cap 650;
                         lower allowed, 0/>650 clamp to 650)
    max_remove_percent   cap removed per source per run (0 = no cap)

  discovery:               free low-ms Shadowsocks / V2Ray discovery
    enabled, max_ms (hard cap 650), limit, timeout, workers
    shadowsocks_sources  public URLs / ss:// share links feeding the ss provider
    v2ray_sources        public URLs / vless:// / vmess:// links for V2Ray family

  tasks:                   each task = mixed port + optional socks port + proxy group
    - name               group + proxychains file name (runtime/proxychains/<name>.conf)
      port               mixed SOCKS5+HTTP port (1024-65535, unique)
      socks_port         OPTIONAL SOCKS5-only port (unique; used by ./sx)
      strategy           url-test | select | fallback | load-balance
      filter             regex on node names (country/city); "" = all nodes
      lb_strategy        only for load-balance: round-robin | consistent-hashing | sticky-sessions
      protocol           OPTIONAL use only one protocol provider (reality, vless, ...)
      providers          OPTIONAL explicit provider list (source/proto names)
      chain              OPTIONAL layers for this task only, e.g. [tor]

  shadowsocks: []         OPTIONAL own Shadowsocks servers (shortcut)
    - name: my-ss
      server: 1.2.3.4
      port: 8388
      cipher: chacha20-ietf-poly1305
      password: "STRONG-PASSWORD"
      udp: true

  static_proxies: []      OPTIONAL full mihomo proxy dicts (ss, vmess, vless, trojan, hysteria2, ...)
                          Your own servers appear in EVERY task group and can be selected.
                          Discovered proxies are merged here automatically.

SOURCES / AUTO-UPDATE
  Sources are downloaded by Python (reliable behind strict CDNs), parsed into
  runtime/providers/<name>.yaml, and mihomo reads those local `type: file` providers.
    ./proxbox-cli update                download all sources now + reload mihomo
    ./proxbox-cli maintain              enforce fastest policy / replace dead nodes
    ./proxbox-cli sources               show source, interval, cache file, node count
    ./proxbox-cli autoupdate            show the cron jobs (refresh + watchdog)
    ./proxbox-cli autoupdate --install  install cron: refresh every interval_seconds
                                        + watchdog every fastest.watchdog_minutes
    ./proxbox-cli autoupdate --remove   remove both cron jobs
    logs/autoupdate.log                 source refresh output
    logs/watchdog.log                   dead/slow node replacement output

GENERATED FILES (do not edit by hand; regenerate with ./proxbox-cli setup)
  runtime/config.yaml                 mihomo config (providers, groups, listeners)
  runtime/providers/<name>.yaml       cached subscription nodes (YAML `proxies:`)
  runtime/providers/proto-*.yaml      per-protocol providers (vless, reality, ...)
  runtime/fastest.yaml                fastest alive servers (lowest ms first)
  runtime/fastest.txt                 human-readable rank / ms / provider / node
  runtime/configs.tsv                 all configs + current node + ms (px/sx -l)
  runtime/configs.json                same snapshot as JSON
  runtime/proxychains/<task>.conf     proxychains4 config per task (absolute path)
  runtime/tasks.tsv                   index / name / mixed port / socks port
  runtime/aliases.sh                  source-able shell functions px1..pxN, sx1..sxN
  seeds/providers/*.yaml              offline seed cache (see `seed --export`)
  bin/aliases/px1 .. pxN, sx1 .. sxN  executable shortcuts
  proxychains4                        global wrapper (project-relative -f paths)
  update.sh                           self-updater (git pull + reinstall)
  logs/                               mihomo.log, autoupdate.log, watchdog.log

GLOBAL COMMANDS (installed by install.sh into /usr/local/bin or ~/.local/bin)
  proxychains4   wrapper that resolves runtime/proxychains/*.conf from any cwd
  px / sx        proxychains4 / SOCKS5 runners
  proxbox        the management CLI (same as ./proxbox-cli)
  proxbox-update same as ./update.sh
  opx            OpenCode through one task's proxy
  compatibility  ~/proxbox and ~/proxybox point at the project root

DOCUMENTATION
  docs/PROJECT.fa.md      complete Persian reference (architecture, settings, extension)
  docs/PROJECT.en.md      complete English reference (same content)
  README.fa.md / README.en.md                 overview
  docs/TUTORIAL.fa.md / docs/TUTORIAL.en.md   step-by-step tutorial
  Project root: {root}

MORE HELP
  ./proxbox-cli help                show this full guide (also `-h` / `--help`)
  ./proxbox-cli <command> -h        detailed options for one command
  ./proxbox-cli fastest -h          fastest-server list / interactive pick
  ./proxbox-cli maintain -h         dead/slow node replacement policy
  ./proxbox-cli prune -h            automatic dead/timed-out/>650ms removal
  ./proxbox-cli discover -h         free Shadowsocks / V2Ray discovery
  ./px -h   /   ./sx -h             shortcut usage and task table
"""


def cmd_help(args) -> None:
    """Show the full guide or help for one command (``proxbox-cli help status``)."""
    parser = build_parser()
    topic = getattr(args, "topic", None)
    if not topic:
        parser.print_help()
        return
    topic = str(topic).strip()
    sub_action = next(
        (a for a in parser._actions if isinstance(a, argparse._SubParsersAction)), None
    )
    choices = getattr(sub_action, "choices", {}) or {}
    if topic not in choices:
        matches = [name for name in choices if name.startswith(topic)]
        if len(matches) == 1:
            topic = matches[0]
        else:
            fail(f"unknown help topic '{topic}' (try: ./proxbox-cli help)")
            sys.exit(2)
    try:
        parser.parse_args([topic, "--help"])
    except SystemExit as exc:
        if exc.code not in (0, None):
            raise


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="proxbox-cli",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            f"ProxBox v{__version__} — self-contained mihomo proxy manager.\n"
            "Auto-updating subscription sources + proxychains4/SOCKS5 helpers,\n"
            "free Shadowsocks/V2Ray discovery, automatic dead/>650ms pruning, and a\n"
            "self-contained Django dashboard behind stable mixed/SOCKS5 ports.\n"
            "Run `./proxbox-cli -h` or `./proxbox-cli help` for the full guide "
            "(tasks, settings, px/sx, shadowsocks, discovery)."
        ),
        epilog=_help_epilog(),
        add_help=True,
    )
    p.add_argument("--version", action="version", version=f"ProxBox {__version__}")
    p.add_argument("--settings", help="alternative settings.yaml path", default=None)
    sub = p.add_subparsers(dest="command", required=True, title="commands", metavar="<command>")

    hp = sub.add_parser(
        "help",
        help="show full help or help for one command (e.g. `help status`)",
        description="Show the full ProxBox guide, or `help <command>` for a "
                    "specific command (for example: ./proxbox-cli help status).",
    )
    hp.add_argument("topic", nargs="?", help="command name (e.g. status, setup, discover)")
    hp.set_defaults(func=cmd_help)

    stp = sub.add_parser(
        "setup",
        help="download sources + regenerate runtime/ from settings.yaml",
        description="Download every subscription (cached to runtime/providers/*.yaml) and "
                    "regenerate mihomo config, proxychains configs, tasks.tsv and aliases. "
                    "--offline uses only the cached/seed providers (no network).",
    )
    stp.add_argument("--offline", action="store_true",
                     help="do not download; use runtime/providers/ and seeds/providers/")
    stp.set_defaults(func=cmd_setup)

    sub.add_parser("start", help="start mihomo (systemd if installed, else background)",
                   description="Start the systemd unit when it exists, otherwise run mihomo "
                               "in the background. Select groups are auto-picked to a live node.").set_defaults(func=cmd_start)
    sub.add_parser("stop", help="stop mihomo").set_defaults(func=cmd_stop)
    sub.add_parser("restart", help="stop + start mihomo").set_defaults(func=cmd_restart)
    sub.add_parser(
        "status",
        help="show service, mixed/socks port status, prune and discovery status",
        description="Show mihomo service/process, mixed/socks port status, "
                    "auto-prune and free Shadowsocks/V2Ray discovery status, "
                    "then every task port/node/latency (ms), sorted by ms.",
    ).set_defaults(func=cmd_status)

    wp = sub.add_parser(
        "web",
        help="run the Django dashboard (live protocols + ms, dead servers hidden, port 8009)",
        description="Start the ProxBox Django dashboard. It lists every live protocol/server "
                    "with latency in ms (lowest first, dead servers hidden by default with "
                    "an opt-in show-dead toggle), shows task IDs usable with ./px, "
                    "./sx and proxychains4, and offers buttons to refresh all sources or "
                    "one protocol, prune dead nodes, and discover free Shadowsocks/V2Ray "
                    "servers. APIs include /api/servers (pass include_dead=1 to include "
                    "dead nodes), /api/refresh, /api/refresh/status, /api/prune, "
                    "/api/discovery, /api/discovery/status, /healthz. "
                    "Default bind: 0.0.0.0:8009 (settings.yaml: web.host/web.port).",
    )
    wp.add_argument("--host", help="bind address (default: web.host, 0.0.0.0)")
    wp.add_argument("--port", type=int, help="TCP port (default: web.port, 8009)")
    wp.set_defaults(func=cmd_web)

    lp = sub.add_parser("list", help="show tasks, selected node and node counts")
    lp.add_argument("-v", "--verbose", action="store_true", help="list every node name in each group")
    lp.set_defaults(func=cmd_list)

    sp = sub.add_parser("switch", help="manually select a node inside a select group")
    sp.add_argument("group", help="task/group name (must use strategy: select)")
    sp.add_argument("node", help="exact node name (copy it from: ./proxbox-cli list -v)")
    sp.set_defaults(func=cmd_switch)

    pk = sub.add_parser("pick", help="auto-pick the fastest ALIVE node for select groups",
                        description="Queries mihomo health history (and triggers a group delay "
                                    "test if needed), then switches each select group to the "
                                    "fastest alive node matching the task filter.")
    pk.add_argument("task", nargs="?", help="task name/port; omit to fix every select task")
    pk.add_argument("--regex", help="override the task's node-name filter (regex)")
    pk.set_defaults(func=cmd_pick)

    fp = sub.add_parser(
        "fastest",
        aliases=["top"],
        help="show fastest servers with their ms and optionally apply one",
        description="Rank every subscription node by its measured latency (the "
                    "same health history url-test uses) and print them lowest-ms "
                    "first. Interactive mode lets you pick a rank and pin it to a "
                    "task/config. Artifacts: runtime/fastest.txt + fastest.yaml.",
    )
    fp.add_argument("-n", "--limit", type=int, default=None,
                    help="show only the top N servers (0 = all; default: fastest.top_n)")
    fp.add_argument("--regex", help="only nodes whose name matches this regex")
    fp.add_argument("--refresh", action="store_true",
                    help="ask mihomo to re-test every node now (slower, freshest ms)")
    fp.add_argument("--json", action="store_true", help="machine-readable output")
    fp.add_argument("--task", help="only show nodes usable by this task (applies its filter)")
    fp.add_argument("--pick", metavar="TASK",
                    help="non-interactive: apply the chosen rank to this task")
    fp.add_argument("--index", type=int, default=1,
                    help="rank to apply with --pick (default: 1 = fastest)")
    fp.add_argument("--best-all", action="store_true",
                    help="pin every select group to its own fastest alive node")
    fp.set_defaults(func=cmd_fastest)

    mp = sub.add_parser(
        "maintain",
        aliases=["watchdog"],
        help="apply the fastest policy now (replace dead/>650ms servers)",
        description="Re-rank nodes by ms and repair every task: dead select nodes "
                    "and nodes above 650ms are never used (replaced with the fastest "
                    "alive match), url-test/fallback groups are re-tested, and "
                    "runtime/fastest.* is refreshed. "
                    "Installed in cron by `autoupdate --install` every "
                    "fastest.watchdog_minutes.",
    )
    mp.add_argument("--refresh", action="store_true", help="re-test all nodes now")
    mp.add_argument("--all", action="store_true",
                    help="pin every select group to its fastest node even if alive")
    mp.add_argument("--dry-run", action="store_true", help="show actions without switching")
    mp.add_argument("--quiet", action="store_true", help="no output (for cron)")
    mp.add_argument("--json", action="store_true", help="machine-readable output")
    mp.set_defaults(func=cmd_maintain)

    up = sub.add_parser("update", help="refresh subscription sources now + reload mihomo providers",
                        description="Python downloads each source reliably, rewrites "
                                    "runtime/providers/*.yaml, reloads mihomo providers, "
                                    "auto-prunes confirmed dead/timed-out/>650ms nodes, "
                                    "re-picks the fastest alive nodes (lowest ms) and "
                                    "replaces servers that died. To update ProxBox itself "
                                    "use: ./proxbox-cli upgrade")
    up.add_argument("--quiet", action="store_true",
                    help="no output (used by the automatic cron job)")
    up.add_argument("--offline", action="store_true",
                    help="reload cached/seed providers without downloading")
    up.set_defaults(func=cmd_update)
    prp = sub.add_parser(
        "prune",
        help="remove confirmed dead/timed-out/>650ms servers from provider caches",
        description="Inspect mihomo provider health history and remove nodes whose "
                    "latest check timed out (delay <= 0 with prune.min_failures failures) "
                    "or whose measured delay is above max_delay_ms (hard ceiling 650ms; "
                    "dead or >650ms servers are never used). Untested nodes are preserved. "
                    "Rebuilds protocol providers, runtime configs and fastest ranking, "
                    "reloads mihomo, refreshes snapshot. Runs automatically after "
                    "refresh/run/test unless disabled in settings.yaml prune.*. "
                    "--dry-run previews counts without writing.",
    )
    prp.add_argument("--dry-run", action="store_true", help="only report what would be removed")
    prp.add_argument("--healthcheck", action="store_true",
                     help="health-check source providers first (slower, fresh history)")
    prp.add_argument("--no-reload", action="store_true", help="do not reload mihomo providers/config")
    prp.add_argument("--no-artifacts", action="store_true", help="skip fastest/snapshot artifacts")
    prp.add_argument("--timeout", type=int, default=None, help="health-check timeout (seconds)")
    prp.add_argument("--json", action="store_true", help="machine-readable output")
    prp.set_defaults(func=cmd_prune)

    dsp = sub.add_parser(
        "discover",
        aliases=["discovery"],
        help="find free low-ms Shadowsocks / V2Ray servers",
        description="Fetch free public subscription URLs and share links configured in "
                    "discovery.shadowsocks_sources / discovery.v2ray_sources, parse "
                    "Shadowsocks and V2Ray family servers, measure TCP latency, keep "
                    "reachable servers at or below discovery.max_ms (hard cap 650ms), "
                    "and with --apply save them into the managed discovered: block "
                    "in settings.yaml, then rebuild runtime configs.",
    )
    dsp.add_argument("--apply", action="store_true",
                     help="write accepted endpoints into settings.yaml discovered: block")
    dsp.add_argument("--dry-run", action="store_true", help="probe only; do not update settings")
    dsp.add_argument("--status", action="store_true", help="show configured discovery state (no network)")
    dsp.add_argument("--kind", action="append", metavar="KIND",
                     help="shadowsocks | v2ray | all (repeatable/comma-separated)")
    dsp.add_argument("--max-ms", type=int, default=None, help="override discovery.max_ms")
    dsp.add_argument("--limit", type=int, default=None, help="max accepted endpoints per family")
    dsp.add_argument("--timeout", type=float, default=None, help="TCP probe timeout seconds")
    dsp.add_argument("--workers", type=int, default=None, help="concurrent probes")
    dsp.add_argument("--json", action="store_true", help="machine-readable output")
    dsp.set_defaults(func=cmd_discover)

    au = sub.add_parser("autoupdate", help="install/remove/show the automatic refresh + watchdog cron jobs",
                        description="Two user cron jobs: source refresh every "
                                    "subscription.interval_seconds (default 1800s = 30 min), "
                                    "and the fastest-server watchdog every "
                                    "fastest.watchdog_minutes (default 2 min) which "
                                    "replaces dead/slow nodes.")
    au.add_argument("--install", action="store_true", help="install both cron jobs")
    au.add_argument("--remove", action="store_true", help="remove both cron jobs")
    au.set_defaults(func=cmd_autoupdate)

    sub.add_parser("sources", help="show sources, refresh interval and cached node counts").set_defaults(func=cmd_sources)

    tp = sub.add_parser("test", help="print the exit IP of every task (and direct IP)")
    tp.add_argument("--skip-direct", action="store_true", help="do not check the direct server IP")
    tp.set_defaults(func=cmd_test)

    rp = sub.add_parser("run", help="run a command through proxychains4 for one task",
                        description="Equivalent to: proxychains4 -f runtime/proxychains/<task>.conf <command>")
    rp.add_argument("task", help="task name, mixed/socks port, or index (e.g. task1-eu, 1081, 1)")
    rp.add_argument("command", nargs=argparse.REMAINDER, help="command to execute (put -- before it)")
    rp.set_defaults(func=cmd_run)

    cfp = sub.add_parser(
        "configs",
        aliases=["conf", "show"],
        help="show every config with its current node and latency (ms)",
        description="One screen with every task: generated proxychains config path, "
                    "mixed/socks ports, strategy, the live selected node and its "
                    "latency in ms. Rows are sorted by latency (fastest first) and "
                    "the id column is the mixed port (usable with px/sx). Also "
                    "refreshes runtime/configs.tsv + runtime/configs.json, which "
                    "`px -l` and `sx -l` read.",
    )
    cfp.add_argument("--refresh", action="store_true",
                     help="ask mihomo to re-test every node now (freshest ms)")
    cfp.add_argument("--json", action="store_true", help="machine-readable output")
    cfp.set_defaults(func=cmd_configs)

    ugp = sub.add_parser(
        "upgrade",
        aliases=["self-update", "upgrade-self"],
        help="update ProxBox itself (git pull + reinstall), keeping settings",
        description="Fetches the git remote, fast-forwards the checkout and runs "
                    "install.sh --refresh. settings.yaml and runtime/providers "
                    "are preserved. Use --check to only report; exit code 2 means "
                    "an update is available.",
    )
    ugp.add_argument("--check", action="store_true",
                     help="only report (exit 2 when an update is available)")
    ugp.add_argument("--force", action="store_true",
                     help="reinstall even when already up to date")
    ugp.add_argument("--stash", action="store_true",
                     help="stash local changes, update, then restore them")
    ugp.add_argument("--ref", metavar="REF",
                     help="fast-forward to this branch/tag/SHA instead of upstream")
    ugp.add_argument("--no-install", action="store_true",
                     help="git update only; do not run install.sh --refresh")
    ugp.add_argument("--no-fetch", action="store_true",
                     help="do not contact the remote (offline check)")
    ugp.add_argument("--json", action="store_true", help="machine-readable output")
    ugp.set_defaults(func=cmd_upgrade)

    shp = sub.add_parser(
        "shims",
        aliases=["install-shims"],
        help="install/remove the global commands (proxychains4, px, sx, proxbox)",
        description="Creates /usr/local/bin (or ~/.local/bin) links for "
                    "proxychains4, px, sx, proxbox and proxbox-update, plus "
                    "~/proxbox + ~/proxybox compatibility symlinks. Makes "
                    "`proxychains4 -f runtime/proxychains/...` work from any "
                    "directory.",
    )
    shp.add_argument("--remove", action="store_true", help="remove the global commands")
    shp.set_defaults(func=cmd_shims)

    sub.add_parser("list-sources", help="preview the subscription content and node names").set_defaults(func=cmd_list_sources)

    lp2 = sub.add_parser(
        "layers",
        help="show/test Tor / DNS tunnel / V2Ray layers",
        description="Every external transport layer with its endpoint, standalone ports "
                    "and combined (chained) configs. Layers are optional: enable one in "
                    "settings.yaml (enabled: true or auto) and chain it with chain_layers.",
    )
    lp2.add_argument("--json", action="store_true", help="machine-readable output")
    lp2.add_argument("--test", action="store_true", help="measure the layer latency (ms)")
    lp2.add_argument("--start", metavar="NAME", help="start a configured layer process")
    lp2.add_argument("--stop", metavar="NAME", help="stop a configured layer process")
    lp2.set_defaults(func=cmd_layers)

    pp = sub.add_parser(
        "protocols",
        help="show per-protocol node counts and fastest latency (ms)",
        description="Every protocol provider (v2ray/vless/vmess/reality, socks/socks5, "
                    "mixed, trojan, ss, hysteria2, anytls, tuic, http, privoxy, burp, "
                    "quic, pac) with cached node count and the fastest measured node. "
                    "Standalone proto-* configs are listed by `configs`. --test "
                    "auto-prunes dead/timed-out nodes afterwards.",
    )
    pp.add_argument("--json", action="store_true", help="machine-readable output")
    pp.add_argument("--test", action="store_true", help="re-run health checks now")
    pp.set_defaults(func=cmd_protocols)

    st2 = sub.add_parser(
        "selftest",
        help="one-shot test of sources, protocols, layers and every config",
        description="Prints cached node counts, protocol providers, layer ports and "
                    "(unless --quick) the exit IP + round-trip time of every config.",
    )
    st2.add_argument("--quick", action="store_true", help="skip the exit-IP tests")
    st2.add_argument("--json", action="store_true", help="machine-readable summary")
    st2.add_argument("--limit", type=int, default=0, help="test only the first N configs")
    st2.set_defaults(func=cmd_selftest)

    sd = sub.add_parser(
        "seed",
        help="export/restore provider caches for offline installs",
        description="Copy the current runtime/providers/*.yaml into seeds/providers/ "
                    "(--export) or restore them into runtime/ (--restore). `install.sh "
                    "--offline` and `setup --offline` restore seeds automatically.",
    )
    sd.add_argument("--export", action="store_true", help="copy current providers into seeds/")
    sd.add_argument("--restore", action="store_true", help="copy seeds/ into runtime/providers/")
    sd.add_argument("--limit", type=int, default=0, help="max nodes per file when exporting")
    sd.set_defaults(func=cmd_seed)

    dcp = sub.add_parser("doctor", help="full environment/health check")
    dcp.add_argument("--offline", action="store_true", help="do not contact subscription URLs")
    dcp.set_defaults(func=cmd_doctor)
    sub.add_parser("where", help="print important project paths").set_defaults(func=cmd_where)
    return p



def main() -> None:
    args = build_parser().parse_args()
    try:
        args.func(args)
    except SettingsError as e:
        fail(f"settings: {e}")
        sys.exit(1)
    except KeyboardInterrupt:
        print()
        sys.exit(130)


if __name__ == "__main__":
    main()
