# ProxBox — isolated proxy client for a command-line Ubuntu server

A self-contained, isolated bundle of **mihomo** (the Clash.Meta kernel, free
and open source) wired to the **Shadowmere** auto-updating free Shadowsocks
subscription, plus ready-made **proxychains4** configs — one per task.

> Version: 1.0.1 — bundled binary: mihomo v1.19.34 (linux amd64; the arm64
> build is downloaded automatically at install time)

---

## 1) Architecture at a glance

```
              ┌── proxychains4 -f runtime/proxychains/task1-eu.conf      ──► :1081 ──► task1-eu group (fastest EU node)
your tools ───┼── proxychains4 -f runtime/proxychains/task2-fastest.conf ──► :1082 ──► task2-fastest group (fastest node overall)
              └── proxychains4 -f runtime/proxychains/task3-manual.conf  ──► :1083 ──► task3-manual group (manual selection)

                                                        mihomo (binary inside the project)
                                                              │
                                                              ▼
                          Shadowmere subscription (b64sub) — auto-refresh every 30 min + health-check every 5 min
```

- mihomo listens on `127.0.0.1` only (loopback — safe).
- Every port is bound straight to a group via the listener `proxy:` field
  (traffic bypasses the rules engine entirely).
- `url-test` groups always keep the **fastest alive node** (lowest ms,
  `tolerance: 0`); when a public node dies, the next one is picked
  automatically. A 2-minute watchdog replaces dead/slow servers between
  subscription refreshes. You never hand-edit JSON.
- `./proxbox-cli fastest` ranks every server by measured ms and lets you pin
  one of them to a config interactively.

## 2) The isolation promise

| Concern | How it is handled |
|---|---|
| Python environment | All tooling runs inside the project's own `venv/`; no packages are added to the system Python (no global pip, no `--break-system-packages`) |
| mihomo binary | Lives in `bin/` inside the project; nothing is copied to `/usr/bin` or `/usr/local/bin` |
| proxychains configs | Generated per task under `runtime/proxychains/` and used with `-f`; the system `/etc/proxychains4.conf` is **never touched** |
| System-level changes (only these) | 1) the apt package `proxychains4` is installed if missing, 2) when `install.sh` runs with root/sudo, one unit file `/etc/systemd/system/proxbox.service` is created (removed by `uninstall.sh`) |
| Firewall | Nothing to open; everything stays on loopback |

## 3) Requirements

- Ubuntu Server 20.04+ (or any Debian-like distro), command-line only
- `python3` (>= 3.8) and `python3-venv` (install.sh installs it via apt if missing)
- Internet access

## 4) Installation

```bash
tar xzf proxbox-1.0.0.tar.gz
cd proxbox
./install.sh
```

That's it. `install.sh` verifies the bundled binary (sha256), creates the
isolated venv, installs python deps into it, installs `proxychains4` via apt
if missing, generates runtime configs, installs the systemd unit (root only),
starts mihomo, runs a smoke test and the doctor.

**Optional flags:**

| Flag | Effect |
|---|---|
| `--no-systemd` | skip the systemd unit (run manually with `./start.sh`) |
| `--no-start` | install only; start later yourself |
| `--force-download` | re-download the mihomo binary |

Run without sudo: systemd is skipped and you are told how to use `./start.sh`.
Run with `sudo ./install.sh`: the service also auto-starts on boot.

## 5) Quick start — first five commands

```bash
./proxbox-cli status        # service + port status
./proxbox-cli list          # groups + currently selected node
./proxbox-cli test          # exit IP per port vs. the server's real IP
./proxbox-cli doctor        # full health check
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
```

## 6) What every file does

```
proxbox/
├── install.sh                 ← full automatic installer (see section 4)
├── uninstall.sh               ← complete removal: stops service, deletes the folder (--yes = no prompt)
├── proxbox-cli                ← bash wrapper that runs the management CLI inside the isolated venv
├── start.sh / stop.sh / status.sh ← thin aliases for the CLI (./start.sh == ./proxbox-cli start)
├── settings.yaml              ← ⭐ the ONLY file you normally edit (reference: section 8)
├── requirements.txt           ← python deps, installed only inside venv
├── LICENSE                    ← MIT license
├── README.fa.md / README.en.md ← this documentation (Persian / English)
├── docs/
│   ├── PROJECT.fa.md          ← complete project reference (Persian)
│   ├── PROJECT.en.md          ← complete project reference (English)
│   ├── TUTORIAL.fa.md         ← step-by-step tutorial (Persian)
│   └── TUTORIAL.en.md         ← step-by-step tutorial (English)
├── proxbox/                   ← the python management package (runs inside venv)
│   ├── __init__.py            ← project version and shared constants (provider/service names)
│   ├── paths.py               ← every project path is centralized here; change folder layout only here
│   ├── settings.py            ← loads + validates settings.yaml (defaults merge, duplicate port/strategy checks)
│   ├── configgen.py           ← config engine: settings.yaml → runtime/config.yaml (mihomo) + proxychains files
│   ├── fetcher.py             ← downloads the Shadowmere subscription (browser UA), decodes base64, parses ss:// URIs
│   ├── controller.py          ← REST client for mihomo's external-controller (list/switch/update)
│   ├── tester.py              ← exit-IP test through each SOCKS port + direct-IP check
│   └── cli.py                 ← CLI commands and start/stop logic + doctor
├── bin/
│   ├── mihomo                 ← bundled mihomo v1.19.34 binary (amd64)
│   └── mihomo.sha256          ← binary hash, verified by install.sh
├── templates/
│   ├── proxychains.conf.tmpl  ← proxychains template (${LISTEN}, ${PORT})
│   └── proxbox.service.tmpl   ← systemd unit template (${SERVICE_USER}, ${PROJECT_DIR}, ...)
├── runtime/                   ← ⚙️ generated — do not edit by hand
│   ├── config.yaml            ← final mihomo config (output of configgen)
│   ├── proxychains/*.conf     ← one ready config per task
│   └── mihomo.pid / cache.db  ← mihomo runtime files
└── logs/
    └── mihomo.log             ← mihomo log (path shown by ./proxbox-cli status)
```

## 7) CLI reference

| Command | What it does |
|---|---|
| `./proxbox-cli setup` | regenerate all runtime files from settings.yaml (run after every settings change) |
| `./proxbox-cli start` | start mihomo (uses the systemd unit when installed, otherwise a background process) |
| `./proxbox-cli stop` | stop |
| `./proxbox-cli restart` | restart |
| `./proxbox-cli status` | service/port status + log path |
| `./proxbox-cli list` | groups + currently selected node |
| `./proxbox-cli list -v` | list every node name per group |
| `./proxbox-cli switch task3-manual "NODE-NAME"` | manually pick a node in a select group |
| `./proxbox-cli fastest` | **rank servers by latency (lowest ms first)** and interactively pin one to a task |
| `./proxbox-cli fastest --pick task2-fastest --index 1` | non-interactive: pin the fastest server to a task |
| `./proxbox-cli fastest --best-all` | pin every select group to its own fastest alive server |
| `./proxbox-cli maintain` | apply the fastest policy now: replace dead/slow servers |
| `./proxbox-cli update` | force-download the subscription now + re-pick fastest nodes |
| `./proxbox-cli autoupdate --install` | install both cron jobs: source refresh (30 min) + fastest watchdog (2 min) |
| `./proxbox-cli autoupdate` | show automatic refresh/watchdog status |
| `./proxbox-cli test` | exit IP per port vs. direct IP |
| `./proxbox-cli run task1-eu -- curl https://...` | run any command through that task's proxychains config |
| `./proxbox-cli list-sources` | preview subscription contents (node count by country) |
| `./proxbox-cli doctor` | full health check (python, binary, ports, API, subscription, proxychains, proxy path) |
| `./proxbox-cli where` | print important project paths |

## 8) settings.yaml field reference

### `subscription`
| Field | Meaning |
|---|---|
| `url` | subscription URL. Default is Shadowmere's b64sub. Any clash-compatible / base64 subscription works |
| `mirror_url` | fallback mirror, tried by `doctor` / `list-sources` when the main URL fails |
| `user_agent` | ⚠️ critical: Shadowmere sits behind Cloudflare — a browser-like UA is required or you get 403 |
| `interval_seconds` | how often the subscription is refreshed (default 1800 = every 30 min) |
| `exclude_filter` | regex of node names to drop (default drops Iran nodes; set to "" to keep all) |

### `general`
| Field | Meaning |
|---|---|
| `listen` | bind address for the local ports; keep `127.0.0.1` unless you know why not |
| `log_level` | mihomo log level: `debug/info/warning/error/silent` |
| `controller_host` / `controller_port` | mihomo's internal REST API (used by list/switch/update) |
| `controller_secret` | API secret — change it |
| `health_check_url` | latency/health target (measured THROUGH each node, so blocking at the server's own location does not matter) |
| `health_check_interval` | seconds between node health checks |

### `fastest` — always the lowest-ms server
| Field | Meaning |
|---|---|
| `enabled` | enforce the fastest-server policy (default `true`) |
| `tolerance_ms` | `0` = switch as soon as a faster node exists (`url-test` tolerance) |
| `lazy` | `false` = re-test `url-test` groups every interval, not only on use |
| `stale_after_seconds` | age after which a node without fresh latency is re-tested |
| `top_n` | how many servers `runtime/fastest.txt` / `fastest.yaml` keep |
| `max_delay_ms` | ignore servers slower than this (0 = no limit) |
| `replace_slower` | replace a live but much slower node in select groups |
| `slower_margin_ms` | minimum improvement (ms) before replacing a live node |
| `watchdog_minutes` | cron interval for dead/slow replacement (default 2) |

### `tasks` — the heart of customization
Each task creates three things: a local port, a proxy group, and a proxychains config.

| Field | Meaning |
|---|---|
| `name` | group/config name; also becomes `runtime/proxychains/<name>.conf` |
| `port` | local SOCKS5+HTTP port (1024–65535, unique) |
| `strategy` | `url-test` = automatically the fastest alive node; `select` = manual via `switch` |
| `filter` | regex over node names (country/city); empty = all nodes |

### `static_proxies`
Your own dedicated servers (e.g. a Shadowsocks server you built). They appear
inside every `select` group so you can `switch` to them. A commented example
is in the file.

> ⚠️ After any change: `./proxbox-cli setup` then `./proxbox-cli restart`

## 9) Extending the project — common scenarios

### 9-1) Add a new task (e.g. a "Japan" task on port 1084)
Add under `tasks:` in settings.yaml:
```yaml
  - name: task4-japan
    port: 1084
    strategy: url-test
    filter: "(?i)japan|tokyo|osaka"
```
Then: `./proxbox-cli setup && ./proxbox-cli restart` — and use:
```bash
proxychains4 -f runtime/proxychains/task4-japan.conf curl -s https://api.ipify.org
```

### 9-2) Add your own dedicated server
Uncomment the example in `static_proxies:`, fill in your SS server details,
then `setup && restart`. The node shows up in select groups (e.g. task3-manual).

### 9-3) Change the subscription source
Point `subscription.url` to any clash-compatible/base64 subscription
(raw sing-box JSON lists are not supported — mihomo understands clash YAML or
base64 link lists). If you rename the provider, also update `PROVIDER_NAME`
in `proxbox/__init__.py`.

### 9-4) Change ports / remove a task
Edit settings.yaml and run `setup && restart`.

### 9-5) Change the API secret
Change `controller_secret`; nothing else is affected (the CLI reads the same
secret).

### 9-6) Update the mihomo binary
```bash
./proxbox-cli stop
curl -fsSL https://api.github.com/repos/MetaCubeX/mihomo/releases/latest \
  | grep -m1 -oP '"tag_name":\s*"\K[^"]+'   # e.g. v1.19.35
curl -Lo /tmp/mihomo.gz "https://github.com/MetaCubeX/mihomo/releases/download/<VER>/mihomo-linux-amd64-<VER>.gz"
gunzip -cf /tmp/mihomo.gz > bin/mihomo && chmod +x bin/mihomo
sha256sum bin/mihomo | awk '{print $1}' > bin/mihomo.sha256
./proxbox-cli start
```
(Or simply: `./install.sh --force-download`)

### 9-7) Running on an arm64 server
The bundled binary is amd64-only; install.sh automatically downloads the
`mihomo-linux-arm64` build during installation.

## 10) Using proxychains4 — real examples

```bash
# exit IP
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org

# git clone
proxychains4 -f runtime/proxychains/task2-fastest.conf git clone https://github.com/org/repo.git

# pip
proxychains4 -f runtime/proxychains/task1-eu.conf pip install -r requirements.txt

# ssh to a target host
proxychains4 -f runtime/proxychains/task3-manual.conf ssh user@target.example

# or the project shortcut:
./proxbox-cli run task1-eu -- curl -s https://api.ipify.org
```

proxychains4 limitations (independent of this project):
1. It only hooks **dynamically linked** binaries; static Go binaries are invisible to it.
2. No UDP; DNS is resolved inside the tunnel over TCP (`proxy_dns` is enabled).
3. Tools that speak SOCKS natively are often cleaner:
   `curl --socks5-hostname 127.0.0.1:1081 ...`, `git -c http.proxy=socks5://127.0.0.1:1081 ...`

## 11) Running on WSL2 — using ProxBox from Windows (FoxyProxy / Windows proxy)

**Yes.** ProxBox runs unchanged inside WSL2 and Windows applications can use
its proxy ports directly. mihomo keeps listening on `127.0.0.1` inside the
WSL distro; WSL2's *localhost forwarding* (enabled by default) makes the same
`127.0.0.1:<port>` reachable from Windows. Nothing is exposed to your LAN.

```
Windows app (FoxyProxy / browser / curl.exe)
        │  127.0.0.1:1081   (WSL2 localhost forwarding)
        ▼
WSL2 distro: mihomo listener 127.0.0.1:1081 ──► task group ──► public node
```

### 11-1) Install and start (inside WSL)

Open the WSL terminal (Ubuntu) and install exactly like a normal Linux box:

```bash
cd ~/proxbox
./install.sh            # or: ./install.sh --no-systemd
./proxbox-cli status
```

> Tip: keep the project on the WSL filesystem (`~/proxbox`). Running it from
> `/mnt/c/...` or `/mnt/d/...` works, but DrvFs is much slower and Unix
> permissions/executable bits are unreliable. To move it:
> `cp -r /mnt/d/Django/proxbox ~/proxbox && cd ~/proxbox && ./install.sh`.

The WSL distro must stay running while you use the proxy. `proxbox-cli start`
runs mihomo as a background process (or as the systemd unit when WSL systemd
is enabled), and that process keeps the distro alive. After a Windows reboot,
start it again:

```powershell
wsl.exe -d Ubuntu -- bash -lc "cd ~/proxbox && ./proxbox-cli start"
```

Optional auto-start at Windows login: Task Scheduler → Create Task → Trigger
"At log on" → Action "Start a program": program
`C:\Windows\System32\wsl.exe`, arguments
`-d Ubuntu -- bash -lc "cd ~/proxbox && ./proxbox-cli start"`
(use the name printed by `wsl.exe -l -v` instead of `Ubuntu`).

### 11-2) Test from Windows (before touching FoxyProxy)

```powershell
curl.exe -x http://127.0.0.1:1081 https://api.ipify.org
curl.exe --socks5-hostname 127.0.0.1:2081 https://api.ipify.org
```

The two IPs should match the task's exit node and differ from your real IP.
If these fail, fix WSL networking first (11-5), not FoxyProxy.

### 11-3) FoxyProxy (recommended)

Add one proxy per task you need. Use the mixed port (`1081`–`1095`) or the
dedicated SOCKS5 port (`2081`–`2095`):

| Field | Value |
|---|---|
| Title | `ProxBox task1-eu` |
| Proxy type | `HTTP` (recommended) or `SOCKS5` |
| Host / IP | `127.0.0.1` |
| Port | `1081` (mixed) — or `2081` for a pure SOCKS5 port |

- **HTTP type on the mixed port** is the simplest: the browser sends the full
  URL, so DNS is resolved by mihomo inside the tunnel (no DNS leak).
- With **SOCKS5**, enable the remote-DNS option if your FoxyProxy version has
  one (`Use SOCKS5 for DNS` / remote DNS); otherwise prefer HTTP.
- Set the URL pattern to `*` (all sites) or restrict it to specific domains.
- Repeat for other tasks/regions (e.g. `task4-us` → port `1084`).

### 11-4) Windows system proxy

Windows' built-in proxy only supports HTTP/HTTPS (no SOCKS):

- Settings → Network & Internet → Proxy → Manual proxy setup → On,
  address `127.0.0.1`, port `1081`.
- For services that use WinHTTP: `netsh winhttp set proxy 127.0.0.1:1081`
  (reset with `netsh winhttp reset proxy`).
- Apps that ignore the system proxy (Firefox with its own settings, many CLI
  tools) must be pointed at the port themselves, e.g.
  `$env:HTTPS_PROXY="http://127.0.0.1:1081"` in PowerShell.

### 11-5) Troubleshooting WSL networking

| Symptom | Fix |
|---|---|
| `curl.exe` cannot connect to `127.0.0.1:1081` | check `%UserProfile%\.wslconfig` has `[wsl2]` + `localhostForwarding=true`, then `wsl --shutdown` and restart the distro |
| Port looks free in WSL but Windows cannot use it | Windows may reserve that port (Hyper-V): `netsh interface ipv4 show excludedportrange protocol=tcp` — change the task `port` in settings.yaml, then `setup && restart` |
| Works right after start, dies later | the distro was shut down (last process exited / `wsl --shutdown`); start ProxBox again, or use the logon task above |
| Need the WSL IP instead of localhost | `wsl.exe hostname -I` → set `general.listen: "0.0.0.0"` in settings.yaml, `setup && restart`, use that IP as the FoxyProxy host. ⚠️ this exposes the ports to your LAN when WSL mirrored networking is on — prefer localhost forwarding |
| UDP / HTTP3 apps behave oddly | WSL2 localhost forwarding is **TCP only**; browsers via FoxyProxy/HTTP are fine, but raw UDP through `127.0.0.1` is not forwarded |

> `proxychains4`, `./px`, `./sx` and `proxbox-cli run` only work **inside WSL**
> (they rely on LD_PRELOAD / Unix environment variables). On Windows use
> FoxyProxy, the system proxy, or `curl.exe` / `*_PROXY` with the same port.

## 12) Troubleshooting

| Symptom | Cause / fix |
|---|---|
| log: `provider update failed` or `403` | keep the browser UA in `subscription.user_agent`; worst case swap `mirror_url` into `url` |
| a port is not listening | `./proxbox-cli status` and `tail -50 logs/mihomo.log` — usually invalid YAML or a duplicate port |
| `test` shows FAILED everywhere | your server IP may be blocked by the public nodes; try another country filter and restart |
| `switch` errors | only `select` groups can be switched; copy the exact node name from `./proxbox-cli list -v` |
| install.sh fails at venv | `sudo apt install python3-venv`, then rerun |
| systemd service won't start | `journalctl -u proxbox -e` — maybe you moved the project folder; rerun `sudo ./install.sh` |
| after moving the project folder | `sudo ./uninstall.sh --yes && sudo ./install.sh` (the unit stores absolute paths) |

## 13) Security notes

- Shadowmere nodes are **public** proxies run by strangers: the operator can
  see and log your traffic. Fine for browsing/testing/crawling; **never send
  credentials, banking, or other sensitive logins through them.**
- All ports bind to `127.0.0.1` only; do not open them in a firewall.
- Change `controller_secret` (the API is loopback-only, but still).
- Free nodes die constantly — exactly what url-test + periodic refresh handles.

## 14) Uninstall

```bash
./uninstall.sh          # asks for confirmation
./uninstall.sh --yes    # no prompt
```
The system apt package `proxychains4` is intentionally kept (harmless);
remove it with `sudo apt purge proxychains4`.

## 15) FAQ

**Why mihomo instead of sing-box/Xray?** mihomo natively supports
`proxy-providers` with periodic refresh and health checks — precisely the
"auto-updating subscription without editing JSON" goal of this project.
sing-box would need an external converter script for that.

**Can I have several subscriptions?** Yes — add more entries under
`proxy-providers` in `proxbox/configgen.py` (about ten lines of code) and run
`setup` again.

**Resource usage?** Roughly 30–80 MB RAM for mihomo with a few hundred nodes
plus health checks; fine on any small VPS.
