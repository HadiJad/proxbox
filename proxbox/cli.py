"""ProxBox management CLI.

Run via the `proxbox-cli` wrapper (uses the project's isolated venv).

Commands:
    setup            regenerate runtime configs from settings.yaml
    start            start mihomo (systemd unit if installed, else background)
    stop             stop mihomo
    restart          restart mihomo
    status           show service/port/exit summary
    list             show proxy groups, selected node and node counts
    switch G N       manually select NODE inside GROUP (select strategy)
    pick [TASK]      auto-select the fastest ALIVE node for select groups
    update           refresh every source + reload mihomo providers now
    autoupdate       install/remove the automatic refresh cron job
    sources          show sources, intervals and cached node counts
    test             show exit IP for every task port (plus direct IP)
    run TASK -- CMD  execute a command through proxychains4 for a task
    list-sources     preview what the subscription currently contains
    doctor           full health/environment check
    where            print important project paths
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
from .paths import (
    ALIASES_DIR,
    ALIASES_SH,
    CONFIG_FILE,
    FASTEST_TXT,
    FASTEST_YAML,
    LOGS_DIR,
    MIHOMO_BIN,
    MIHOMO_LOG,
    MIHOMO_PID,
    PROXYCHAINS_DIR,
    PROJECT_ROOT,
    RUNTIME_DIR,
    SERVICE_FILE,
    TASKS_FILE,
    ensure_dirs,
)
from .settings import SettingsError, load_settings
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
    from .fetcher import refresh_sources

    s = load_settings(getattr(args, "settings", None))
    for r in refresh_sources(s):
        if r["ok"]:
            ok(f"source '{r['name']}': {r['nodes']} nodes cached → {r['path']}")
        else:
            warn(f"source '{r['name']}': download failed ({r['error']}) — keeping old cache")
    written = generate_configs(getattr(args, "settings", None))
    ok("runtime configuration generated from settings.yaml")
    for p in written:
        info(f"  {p}")
    print()
    info("next: ./proxbox-cli start    (or ./install.sh --systemd as root for auto-start)")
    info("shortcuts: ./px -l   |   ./sx -l   |   source ./aliases.sh")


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


def cmd_status(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    mode = service_mode()
    print(f"{BOLD}ProxBox v{__version__}{END} — service mode: {mode}")
    info(f"binary : {mihomo_version() or 'NOT FOUND'}")
    if mode == "systemd":
        st = subprocess.run(["systemctl", "is-active", "proxbox"], capture_output=True, text=True)
        print(f"  systemd : {st.stdout.strip()}")
    else:
        print(f"  process : {'running (pid ' + MIHOMO_PID.read_text().strip() + ')' if pid_alive() else 'stopped'}")
    for t in s["tasks"]:
        state = f"{GREEN}listening{END}" if port_open(t["port"]) else f"{RED}closed{END}"
        line = f"  port {t['port']:<5} [{state}{END}]  {t['name']}  ({t['strategy']})"
        if t.get("socks_port"):
            sstate = f"{GREEN}listening{END}" if port_open(t["socks_port"]) else f"{RED}closed{END}"
            line += f"   socks {t['socks_port']} [{sstate}{END}]"
        print(line)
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
    for t in s["tasks"]:
        g = data.get(t["name"])
        if not g:
            warn(f"group '{t['name']}' not present in controller")
            continue
        now = g.get("now", "-")
        nodes = g.get("all", [])
        print(f"{BOLD}{t['name']}{END} ({t['strategy']}, port {t['port']}) "
              f"→ current: {GREEN}{now}{END}   [{len(nodes)} nodes]")
        if getattr(args, "verbose", False):
            for n in nodes:
                mark = "→" if n == now else " "
                print(f"   {mark} {n}")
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


def cmd_update(args) -> None:
    s = load_settings(getattr(args, "settings", None))
    quiet = getattr(args, "quiet", False)
    from .fetcher import refresh_sources

    results = refresh_sources(s)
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
        fail("no source could be refreshed — check network / settings.yaml")
        sys.exit(1)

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
    """Show every configured subscription with its auto-update state."""
    s = load_settings(getattr(args, "settings", None))
    from .settings import subscription_sources
    from .fetcher import provider_file
    import yaml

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
        info(f"  cache    : {p} ({count} nodes)")
    info("force a refresh now: ./proxbox-cli update")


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
            print(f"{BOLD}direct (no proxy){END} : {direct_ip()}")
        except Exception as e:  # noqa: BLE001
            warn(f"direct check failed: {e}")
    for t in s["tasks"]:
        try:
            ip = exit_ip(t["port"], s["general"]["listen"])
            print(f"{BOLD}{t['name']}{END} (:{t['port']}) : {GREEN}{ip}{END}")
        except Exception as e:  # noqa: BLE001
            print(f"{BOLD}{t['name']}{END} (:{t['port']}) : {RED}FAILED{END} — {e}")
    info("these IPs must differ from the direct IP above")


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
    os.execvp("proxychains4", ["proxychains4", "-f", str(conf), *cmd])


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
    info(f"ss:// lines: {st['total_lines']}   parsed nodes: {st['parsed_nodes']}")
    print("sample node names:")
    for name, count in st["sample_countries"].items():
        print(f"   {count:>4} x {name}")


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
        st = source_summary(s)
        return f"{st['parsed_nodes']} nodes via {st['source']}"
    check("subscription reachable", _sub, critical=False)

    check("proxychains4 installed", lambda: (
        "found" if shutil.which("proxychains4")
        else (_ for _ in ()).throw(RuntimeError("sudo apt install proxychains4"))
    ), critical=False)

    def _exit():
        t = s["tasks"][0]
        ip = exit_ip(t["port"], s["general"]["listen"])
        return f"exit IP via {t['name']}: {ip}"
    check("proxy path works", _exit, critical=False)

    critical_failed = [r for r in results if not r[1] and r[3]]
    print()
    if critical_failed:
        fail(f"{len(critical_failed)} critical check(s) failed — fix above, then re-run doctor")
        sys.exit(1)
    ok("all critical checks passed")


def cmd_where(args) -> None:
    for label, path in [
        ("project root", PROJECT_ROOT),
        ("settings (edit me)", PROJECT_ROOT / "settings.yaml"),
        ("mihomo binary", MIHOMO_BIN),
        ("generated mihomo config", CONFIG_FILE),
        ("proxychains configs", PROXYCHAINS_DIR),
        ("shell aliases (source me)", ALIASES_SH),
        ("executable aliases", ALIASES_DIR),
        ("task/port table", TASKS_FILE),
        ("fastest servers (txt)", FASTEST_TXT),
        ("fastest servers (yaml)", FASTEST_YAML),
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
  ./proxbox-cli start          # start mihomo (systemd if installed, else background)
  ./px 1 curl -s https://api.ipify.org
  ./sx 1 curl -s https://api.ipify.org
  ./proxbox-cli doctor         # full health check

FASTEST SERVERS  (always lowest ms first — the same policy as the auto part)
  ./proxbox-cli fastest                   # ranked servers + interactive pick
  ./proxbox-cli fastest -n 25 --refresh   # re-test now, show top 25 with ms
  ./proxbox-cli fastest --task task5-japan # only servers usable by that config
  ./proxbox-cli fastest --pick task2-fastest --index 1   # pin rank #1 (fastest)
  ./proxbox-cli fastest --best-all        # pin every select group to its fastest
  ./proxbox-cli maintain                  # replace dead/slow servers right now
  ./proxbox-cli maintain --all --dry-run  # preview the fastest-node switches
  ranking files: runtime/fastest.txt (human) | runtime/fastest.yaml (mihomo)
  auto: `autoupdate --install` refreshes sources + runs the watchdog every
  fastest.watchdog_minutes (default 2 min); url-test groups always re-pick the
  lowest-ms alive node, select groups are repaired when their server dies.

TASKS / PORTS  (generated from settings.yaml -> tasks:)
{tasks}

  mixed port  = SOCKS5 + HTTP on one port  -> proxychains4, curl -x http://..., etc.
  socks port  = SOCKS5-only port           -> ./sx, ALL_PROXY=socks5h://..., curl --socks5-hostname
  strategy    = url-test (fastest alive) | select (manual) | fallback | load-balance (rotating IPs)
  group `select` can be switched with:  ./proxbox-cli switch <group> "<node>"
                                        ./proxbox-cli pick [group]   (fastest alive, automatic)

SHORTCUTS INSIDE THE PROJECT  (no need to remember runtime paths)
  ./px -l                              list tasks/ports
  ./px  <task|port|index> <command>    run through proxychains4
  ./sx  <task|port|index> <command>    run through the task's SOCKS5 port
  ./px 4 curl ...         ./sx 4 curl ...         (index)
  ./px task4-us curl ...  ./sx 1084 curl ...      (name / mixed port / socks port)
  source ./aliases.sh     defines px1..pxN, sx1..sxN, pxip, pxlist in this shell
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
  Full guide: README.en.md section 11  |  README.fa.md بخش ۱۱

SETTINGS.YAML REFERENCE  (the only file you normally edit)
  subscription:            single source (backwards compatible)
    url                  base64 ss:// list or clash yaml URL
    mirror_url           fallback URL used by list-sources/doctor
    user_agent           browser-like UA (Cloudflare requires it)
    interval_seconds     auto-refresh period in seconds (default 1800 = 30 min)
    exclude_filter       regex of node names to drop (e.g. "(?i)iran|tehran")

  subscriptions: []        OPTIONAL multi-source mode (replaces `subscription:`)
    - name: source1
      url: https://...
      interval_seconds: 1800
      exclude_filter: ""

  general:
    listen               bind address (keep 127.0.0.1 for security)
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
    max_delay_ms         ignore servers slower than this (0 = no limit)
    replace_slower       replace a live but much slower select node
    slower_margin_ms     how many ms slower before replacing a live node
    watchdog_minutes     cron interval that replaces dead/slow nodes (default 2)

  tasks:                   each task = mixed port + optional socks port + proxy group
    - name               group + proxychains file name (runtime/proxychains/<name>.conf)
      port               mixed SOCKS5+HTTP port (1024-65535, unique)
      socks_port         OPTIONAL SOCKS5-only port (unique; used by ./sx)
      strategy           url-test | select | fallback | load-balance
      filter             regex on node names (country/city); "" = all nodes
      lb_strategy        only for load-balance: round-robin | consistent-hashing | sticky-sessions

  shadowsocks: []         OPTIONAL own Shadowsocks servers (shortcut)
    - name: my-ss
      server: 1.2.3.4
      port: 8388
      cipher: chacha20-ietf-poly1305
      password: "STRONG-PASSWORD"
      udp: true

  static_proxies: []      OPTIONAL full mihomo proxy dicts (ss, vmess, vless, trojan, hysteria2, ...)
                          Your own servers appear in EVERY task group and can be selected.

SOURCES / AUTO-UPDATE
  Sources are downloaded by Python (reliable behind Cloudflare), parsed into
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
  runtime/fastest.yaml                fastest alive servers (lowest ms first)
  runtime/fastest.txt                 human-readable rank / ms / provider / node
  runtime/proxychains/<task>.conf     proxychains4 config per task (absolute path)
  runtime/tasks.tsv                   index / name / mixed port / socks port
  runtime/aliases.sh                  source-able shell functions px1..pxN, sx1..sxN
  bin/aliases/px1 .. pxN, sx1 .. sxN  executable shortcuts
  logs/                               mihomo.log, autoupdate.log, watchdog.log

DOCUMENTATION
  docs/PROJECT.fa.md      complete Persian reference (architecture, settings, extension)
  docs/PROJECT.en.md      complete English reference (same content)
  README.fa.md / README.en.md                 overview
  docs/TUTORIAL.fa.md / docs/TUTORIAL.en.md   step-by-step tutorial
  Project root: {root}

MORE HELP
  ./proxbox-cli <command> -h        detailed options for one command
  ./proxbox-cli fastest -h          fastest-server list / interactive pick
  ./proxbox-cli maintain -h         dead/slow node replacement policy
  ./px -h   /   ./sx -h             shortcut usage and task table
"""


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="proxbox-cli",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        description=(
            f"ProxBox v{__version__} — self-contained mihomo proxy manager.\n"
            "Auto-updating subscription sources + proxychains4/SOCKS5 helpers.\n"
            "Run `./proxbox-cli -h` for the full guide (tasks, settings, px/sx, shadowsocks)."
        ),
        epilog=_help_epilog(),
        add_help=True,
    )
    p.add_argument("--version", action="version", version=f"ProxBox {__version__}")
    p.add_argument("--settings", help="alternative settings.yaml path", default=None)
    sub = p.add_subparsers(dest="command", required=True, title="commands", metavar="<command>")

    sub.add_parser(
        "setup",
        help="download sources + regenerate runtime/ from settings.yaml",
        description="Download every subscription (cached to runtime/providers/*.yaml) and "
                    "regenerate mihomo config, proxychains configs, tasks.tsv and aliases.",
    ).set_defaults(func=cmd_setup)

    sub.add_parser("start", help="start mihomo (systemd if installed, else background)",
                   description="Start the systemd unit when it exists, otherwise run mihomo "
                               "in the background. Select groups are auto-picked to a live node.").set_defaults(func=cmd_start)
    sub.add_parser("stop", help="stop mihomo").set_defaults(func=cmd_stop)
    sub.add_parser("restart", help="stop + start mihomo").set_defaults(func=cmd_restart)
    sub.add_parser("status", help="show service and mixed/socks port status").set_defaults(func=cmd_status)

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
        help="apply the fastest policy now (replace dead/slow servers)",
        description="Re-rank nodes by ms and repair every task: dead select nodes "
                    "are replaced with the fastest alive match, url-test/fallback "
                    "groups are re-tested, and runtime/fastest.* is refreshed. "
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

    up = sub.add_parser("update", help="download all sources now + reload mihomo providers",
                        description="Python downloads each source (Cloudflare-safe), rewrites "
                                    "runtime/providers/*.yaml, reloads mihomo providers, "
                                    "re-picks the fastest alive nodes (lowest ms) and "
                                    "replaces servers that died.")
    up.add_argument("--quiet", action="store_true",
                    help="no output (used by the automatic cron job)")
    up.set_defaults(func=cmd_update)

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

    sub.add_parser("list-sources", help="preview the subscription content and node names").set_defaults(func=cmd_list_sources)
    sub.add_parser("doctor", help="full environment/health check").set_defaults(func=cmd_doctor)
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
