# ProxBox — isolated proxy client for a command-line Ubuntu server

A self-contained, isolated bundle of **mihomo** (the Clash.Meta kernel, free
and open source) wired to the **Shadowmere** auto-updating free Shadowsocks
subscription, plus ready-made **proxychains4** configs — one per task.

> Version: 1.1.0 — bundled binary: mihomo v1.19.34 (linux amd64; the arm64
> build is downloaded automatically at install time)
>
> **New in 1.1:** global `proxychains4`/`px`/`sx`/`proxbox` commands (run from
> any directory, including `~/proxybox/proxychains4`), latency in **ms** in
> every config view, a self-updater (`./update.sh`), free Shadowsocks / V2Ray
> discovery, automatic dead/`>650ms` pruning, and a dashboard that hides dead
> servers by default.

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

- mihomo listens on `0.0.0.0` by default: every proxy port is active on
  the server IP (`SERVER_IP:<port>`) as well as on `127.0.0.1`. Set
  `general.listen: "127.0.0.1"` in `settings.yaml` for loopback-only.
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
| proxychains configs | Generated per task under `runtime/proxychains/` and used with `-f`; the system `/etc/proxychains4.conf` is **never touched**. The project wrapper only resolves project-relative `-f` paths and then `exec`s the real `/usr/bin/proxychains4` |
| Global commands (explicitly requested) | `install.sh` links `proxychains4`, `px`, `sx`, `proxbox`, `proxbox-update`, `proxbox-web`, `opx` into `/usr/local/bin` (with sudo) or `~/.local/bin`, and creates `~/proxbox` + `~/proxybox` compatibility symlinks. `--no-global` skips this; `./uninstall.sh` removes it |
| System-level changes (only these) | 1) the apt package `proxychains4` is installed if missing, 2) when `install.sh` runs with root/sudo, one unit file `/etc/systemd/system/proxbox.service` is created (removed by `uninstall.sh`) |
| Firewall | Proxy ports listen on `0.0.0.0` (server IP + loopback); open/restrict them in your firewall, or set `general.listen: "127.0.0.1"` |

## 3) Requirements

- Ubuntu Server 20.04+ (or any Debian-like distro), command-line only
- `python3` (>= 3.8) and `python3-venv` (install.sh installs it via apt if missing)
- Internet access

## 4) Installation

```bash
tar xzf proxbox-1.1.0.tar.gz
cd proxbox
./install.sh
```

That's it. `install.sh` verifies the bundled binary (sha256), creates the
isolated venv, installs python deps into it, installs `proxychains4` via apt
if missing, generates runtime configs, installs the **global commands**
(`proxychains4`, `px`, `sx`, `proxbox`, …), installs the systemd unit (root
only), starts mihomo, runs a smoke test and the doctor.

**Optional flags:**

| Flag | Effect |
|---|---|
| `--no-systemd` | skip the systemd unit (run manually with `./start.sh`) |
| `--no-start` | install only; start later yourself |
| `--no-autoupdate` | do not install the refresh/watchdog cron jobs |
| `--no-global` | do not install global commands/symlinks |
| `--shims-only` | only (re)install the global commands |
| `--refresh` | rebuild the current checkout (no git pull) |
| `--update` | self-update: `git pull` + refresh + restart |
| `--offline` | no network: use `seeds/providers/` + the existing `./venv` |
| `--check-update` | report whether a newer commit exists (exit 2 = yes) |
| `--force-download` | re-download the mihomo binary |

Run without sudo: systemd is skipped and you are told how to use `./start.sh`.
Run with `sudo ./install.sh`: the service also auto-starts on boot.

**Offline install (no internet at all):**

```bash
./install.sh --offline          # restores seeds/providers/*.yaml, reuses ./venv
./proxbox-cli setup --offline   # rebuild every config from the local cache only
./proxbox-cli update --offline  # reload the cache into mihomo, no download
```

The repository does not publish fetched node data. `seeds/providers/` is a
local cache that you create with `./proxbox-cli seed --export --limit 80` after
a successful online run (it contains real node credentials, so it is
git-ignored); `seed --restore` copies it back into `runtime/providers/`.
A fully offline machine needs `bin/mihomo`, a prepared `./venv` and your own
seed files.

## 5) Quick start — the first commands

```bash
./proxbox-cli status        # ports + current node + latency (ms), fastest first
./proxbox-cli configs       # every config file + node + latency (ms)
./proxbox-cli protocols     # ss/vmess/vless/trojan/hysteria2/anytls/privoxy/burp/quic/pac/... + ms
./proxbox-cli web           # Django dashboard: every protocol + ms on http://SERVER_IP:8009/
./proxbox-cli layers        # Tor / DNS tunnel / V2Ray status (optional)
./proxbox-cli selftest      # one-shot test of sources/protocols/layers/configs
./proxbox-cli list          # groups + selected node + latency (ms)
./proxbox-cli test          # exit IP + round-trip time (ms) per port
./proxbox-cli doctor        # full health check
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
```

**Global use — from any directory on the server (no `cd` needed):**

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks          # task table
px 1 curl -s https://api.ipify.org # global shortcuts too
proxbox configs                    # management CLI, global
```

The wrapper finds the real `/usr/bin/proxychains4`, resolves the relative
`-f runtime/proxychains/...` path against the project root, then `exec`s the
real binary. `proxychains4 --task <name>` is a project-only convenience.

## 6) What every file does

```
proxbox/
├── install.sh                 ← full automatic installer / refresher (see section 4)
├── update.sh                  ← self-updater: git pull + install.sh --refresh
├── uninstall.sh               ← complete removal incl. global shims (--yes = no prompt)
├── proxychains4               ← global wrapper: project-relative -f paths, then real binary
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
│   ├── views.py               ← shared config view: current node + latency (ms) for every task
│   ├── updater.py             ← self-update engine used by ./update.sh and `proxbox-cli upgrade`
│   ├── tester.py              ← exit-IP test through each SOCKS port + direct-IP check + ms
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
│   ├── configs.tsv / .json    ← current node + latency (ms) per task (read by px -l/sx -l)
│   ├── fastest.txt / .yaml    ← fastest servers, lowest ms first
│   └── mihomo.pid / cache.db  ← mihomo runtime files
└── logs/
    └── mihomo.log             ← mihomo log (path shown by ./proxbox-cli status)
```

## 7) CLI reference

| Command | What it does |
|---|---|
| `./proxbox-cli setup` | regenerate all runtime files from settings.yaml (run after every settings change) |
| `./proxbox-cli setup --offline` | same, but only from cached/seed providers (no network) |
| `./proxbox-cli start` | start mihomo (uses the systemd unit when installed, otherwise a background process) |
| `./proxbox-cli stop` | stop |
| `./proxbox-cli restart` | restart |
| `./proxbox-cli status` | service/ports + current node + latency (ms), sorted by ms |
| `./proxbox-cli configs` | **all config files + current node + latency (ms)**, sorted fastest first; id = mixed port; writes `runtime/configs.tsv/.json` |
| `./proxbox-cli configs --refresh --json` | re-test now / machine-readable snapshot |
| `./proxbox-cli list` | groups + currently selected node + latency (ms) |
| `./proxbox-cli list -v` | list every node name per group (current node shows ms) |
| `./proxbox-cli switch task3-manual "NODE-NAME"` | manually pick a node in a select group |
| `./proxbox-cli fastest` | **rank servers by latency (lowest ms first)** and interactively pin one to a task |
| `./proxbox-cli fastest --pick task2-fastest --index 1` | non-interactive: pin the fastest server to a task |
| `./proxbox-cli fastest --best-all` | pin every select group to its own fastest alive server |
| `./proxbox-cli maintain` | apply the fastest policy now: replace dead/slow servers |
| `./proxbox-cli update` | force-download the subscription now + re-pick fastest nodes |
| `./proxbox-cli update --offline` | reload cached/seed providers without downloading |
| `./proxbox-cli protocols` | per-protocol node counts + fastest measured latency (ms) |
| `./proxbox-cli protocols --test` | re-run health checks, then show the fastest per protocol |
| `./proxbox-cli web` | Django dashboard on port 8009: every live protocol/server + ms (lowest first), dead servers hidden by default, refresh/prune/discover controls |
| `./web.sh` | same dashboard (global command after install: `proxbox-web`) |
| `./proxbox-cli layers` | Tor / DNS tunnel / V2Ray: endpoint, open port, ms |
| `./proxbox-cli layers --start tor` | run `layers.tor.start_command` |
| `./proxbox-cli prune` | remove confirmed dead/timed-out/`>650ms` servers from provider caches (`--dry-run`, `--json`) |
| `./proxbox-cli discover --status` | configured free Shadowsocks / V2Ray discovery sources and applied counts |
| `./proxbox-cli discover --apply` | fetch/probe free Shadowsocks / V2Ray sources (`<=650ms`), save the fastest results, rebuild configs |
| `./proxbox-cli discover --kind shadowsocks` | limit discovery to `shadowsocks` or `v2ray` (aliases: `ss`, `vless`, `vmess`, `all`) |
| `./proxbox-cli selftest` | sources + protocols + layers + exit IP/ms of every config |
| `./proxbox-cli seed --export --limit 80` | copy the current provider cache into `seeds/providers/` |
| `./proxbox-cli seed --restore` | copy `seeds/providers/` back into `runtime/providers/` |
| `./proxbox-cli upgrade` | **update ProxBox itself** (git pull + reinstall), settings preserved |
| `./proxbox-cli upgrade --check` | report only; exit 2 = update available |
| `./proxbox-cli shims` | (re)install global commands; `--remove` to undo |
| `./proxbox-cli autoupdate --install` | install both cron jobs: source refresh (30 min) + fastest watchdog (2 min) |
| `./proxbox-cli autoupdate` | show automatic refresh/watchdog status |
| `./proxbox-cli test` | exit IP + round-trip time (ms) per port vs. direct IP |
| `./proxbox-cli sources` | sources + fastest node of each source + ms |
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
| `user_agent` | browser-like User-Agent sent to free subscription endpoints (some return 403 without it) |
| `interval_seconds` | how often the subscription is refreshed (default 1800 = every 30 min) |
| `exclude_filter` | regex of node names to drop (default drops Iran nodes; set to "" to keep all) |
| `protocols` | link types to keep from this source (default: all of ss/vmess/vless/trojan/hysteria2/tuic/anytls/socks5/http/privoxy/burp/quic/pac) |
| `default_protocol` | protocol for plain `host:port` lines (default `http`; use `privoxy` for a Privoxy list) |
| `label` | force one protocol label for every node from this source (e.g. `burp`) |
| `ports` | only keep these destination ports (e.g. `[8118]` for Privoxy) |
| `max_nodes` | cap after balancing across protocols (0 = unlimited; default 200) |

### `subscriptions` — several free sources at once
Each entry becomes its own mihomo file-provider **and** feeds the per-protocol
providers. The default `settings.yaml` ships twenty-six free sources, including additional Shadowsocks and V2Ray pools.

| Field | Meaning |
|---|---|
| `name` | provider/file name (`runtime/providers/<name>.yaml`); must be unique |
| `url` / `mirror_url` | main URL + jsDelivr fallback (usually reachable when raw GitHub is blocked) |
| `interval_seconds` | refresh period for this source |
| `exclude_filter` | per-source regex of node names to drop |
| `protocols` | per-source link-type filter, e.g. `[vless, trojan]` |
| `default_protocol` | protocol for plain `host:port` lines in this source |
| `label` / `ports` | forced protocol label and port filter (Privoxy/Burp lists) |
| `max_nodes` | per-source node cap (keeps health checks practical) |
| `enabled` | set `false` to temporarily skip a source |

When `subscriptions:` is non-empty it replaces the single `subscription:` block.

### `protocols` — free protocol providers + standalone configs
| Field | Meaning |
|---|---|
| `enabled` | protocols to aggregate into `proto-<name>.yaml` (ss, vmess, vless, trojan, hysteria2, tuic, anytls, socks5, http, privoxy, burp, quic, pac) |
| `max_per_provider` | node cap for each `proto-*.yaml` (default 400) |
| `standalone` | list of `{name, protocol, port, socks_port, strategy}` — one local port per protocol |

`reality` is generated automatically as the subset of VLESS nodes carrying
XTLS-Reality parameters (`proto-reality`); `quic` is the Hysteria2/TUIC/VLESS
`type=quic` subset. `privoxy`/`burp` are HTTP proxies kept under their own label;
`pac` nodes are extracted from `FindProxyForURL` files. The default standalone
ports are 1101-1114 (mixed) and 2101-2114 (SOCKS5).

### `web` — Django dashboard
| Field | Meaning |
|---|---|
| `host` | bind address (default `0.0.0.0`; use `127.0.0.1` for local-only) |
| `port` | TCP port (default `8009`; valid range 1-65535 — `80009` is outside it, so use `8009`) |
| `secret` | reserved for deployment behind a TLS reverse proxy |

Run `./proxbox-cli web` or `./web.sh` → `http://SERVER_IP:8009/`.
The dashboard hides dead servers by default; tick **Show dead servers** (or
pass `?include_dead=1` to `/api/servers`) to include them. The buttons refresh
all sources (or one protocol), prune dead/`>650ms` nodes and discover free
Shadowsocks / V2Ray servers in the background; the ID column is the same ID
used by `./px ID` / `./sx ID`.

### `layers` and `chain_layers` — optional external transports
| Field | Meaning |
|---|---|
| `layers.<name>.enabled` | `true`, `false`, or `auto` (auto = enable when its local port is open) |
| `layers.<name>.kind` | `socks5`, `auto`, or `protocol` |
| `layers.<name>.server` / `port` | local SOCKS endpoint (Tor 9050, DNS 7300, V2Ray 10808 by default) |
| `layers.<name>.listen_port` / `socks_port` | standalone mixed/SOCKS ports for that layer (1151-1154 / 2151-2154) |
| `layers.<name>.port_offset` | combined configs use `task.port + port_offset` (100/200/300/400) |
| `layers.<name>.start_command` | optional command run by `layers --start <name>` |
| `chain_layers` | e.g. `[tor]` = every task also gets a `-via-tor` config on its own port |

Combine a layer with a single task instead via `chain: [tor]` on that task.
Layers are free but need their local service (Tor package, dnstt-client /
slipstream, or a local xray/v2ray SOCKS inbound).

### `general`
| Field | Meaning |
|---|---|
| `listen` | bind address for proxy ports; default `0.0.0.0` (server IP + loopback), use `127.0.0.1` for local-only |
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
| `max_delay_ms` | ignore servers slower than this; values above 650 are clamped to **650ms** |
| `replace_slower` | replace a live but much slower node in select groups |
| `slower_margin_ms` | minimum improvement (ms) before replacing a live node |
| `watchdog_minutes` | cron interval for dead/slow replacement (default 2) |

### `prune` and `discovery` — automatic cleanup and free-server discovery
| Field | Meaning |
|---|---|
| `prune.enabled` | remove confirmed dead/timeout/`>650ms` nodes (default `true`) |
| `prune.after_refresh` / `after_run` / `after_test` | run pruning automatically after refresh, command exit, or health test |
| `prune.min_failures` | confirmed timeout history entries required before deleting a node |
| `prune.max_remove_percent` | optional per-source safety cap (`0` = no cap) |
| `prune.max_delay_ms` | remove measured nodes slower than this (hard ceiling 650ms; lower allowed) |
| `discovery.enabled` | enable free discovery (default `true`) |
| `discovery.max_ms` | maximum accepted TCP latency (default/cap **650ms**, lower allowed) |
| `discovery.limit` | maximum accepted servers per family (default 12) |
| `discovery.timeout` / `workers` | TCP probe timeout in seconds and concurrent probe count |
| `discovery.shadowsocks_sources` | public subscription URLs or individual `ss://` share links |
| `discovery.v2ray_sources` | public subscription URLs or individual `vless://` / `vmess://` share links |
| `discovered.shadowsocks` / `discovered.v2ray` | managed block written by `discover --apply`; merged into `static_proxies` at load time |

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

### 9-8) Use `proxychains4` from any directory (global commands)
`install.sh` links a small wrapper and the shortcuts into `/usr/local/bin`
(sudo) or `~/.local/bin`. The wrapper resolves project-relative `-f` paths
before calling the real binary, so no `cd` is needed:

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
px 1 curl -s https://api.ipify.org
proxbox configs
```

`--no-global` skips the links; `./proxbox-cli shims` recreates them;
`./uninstall.sh --shims-only` removes them.

### 9-9) Update ProxBox itself (settings preserved)
```bash
./update.sh                 # git pull + reinstall + restart
./update.sh --check         # report only (exit 2 = update available)
./update.sh --stash         # stash local changes, update, restore
./install.sh --update       # same updater from the installer
./install.sh --refresh      # rebuild current checkout, no git pull
./proxbox-cli upgrade --check
```

The updater only fast-forwards. It refuses to touch a dirty working tree
unless `--stash` is given, and `settings.yaml` + `runtime/providers/` are
always preserved. The installer rebuilds venv deps, runtime configs, cron
jobs, systemd unit and global commands.

### 9-10) See the latency (ms) of every config
```bash
./proxbox-cli configs          # id (mixed port), socks, strategy, node, ms — fastest first
./proxbox-cli configs --refresh
./proxbox-cli status           # ports + node + ms (fastest first)
./proxbox-cli sources          # source + fastest node + ms
./proxbox-cli test             # exit IP + round-trip ms
px -l | sx -l                  # config snapshot with ms (sorted, with task id)
```

## 10) Using proxychains4 — real examples

```bash
# exit IP — works from ANY directory after install.sh
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...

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
its proxy ports directly. mihomo listens on `0.0.0.0` by default, so both
`127.0.0.1:<port>` and the WSL/server IP work; WSL2's *localhost forwarding*
(enabled by default) also makes `127.0.0.1:<port>` reachable from Windows.
Set `general.listen: "127.0.0.1"` if you do not want LAN exposure.

```
Windows app (FoxyProxy / browser / curl.exe)
        │  127.0.0.1:1081   (WSL2 localhost forwarding)
        ▼
WSL2 distro: mihomo listener 0.0.0.0:1081 ──► task group ──► public node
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
| Use the WSL IP instead of localhost | `wsl.exe hostname -I` → default `general.listen: "0.0.0.0"` already binds it; use that IP as the FoxyProxy host. Restrict it in the firewall or set `general.listen: "127.0.0.1"` for loopback-only |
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
| `proxychains4` reports "config not found" from another directory | run `./proxbox-cli shims` (or `./install.sh --shims-only`); `--no-global` intentionally skips global links |
| `proxychains4` is still the apt binary | `hash -r` or open a new shell; `command -v proxychains4` must point to `/usr/local/bin` or `~/.local/bin` |
| `upgrade` refuses to pull | commit local changes, or run `./update.sh --stash` |
| `configs` shows `ms n/a` | mihomo is stopped or the node has no health history yet; `./proxbox-cli start` then `./proxbox-cli configs --refresh` |

## 13) Security notes

- Shadowmere nodes are **public** proxies run by strangers: the operator can
  see and log your traffic. Fine for browsing/testing/crawling; **never send
  credentials, banking, or other sensitive logins through them.**
- Proxy ports bind `0.0.0.0` by default (server IP + loopback) and have no
  authentication: allow only trusted networks in your firewall, or set
  `general.listen: "127.0.0.1"` for local-only.
- Change `controller_secret` (the REST API stays loopback-only, but still).
- Free nodes die constantly — exactly what url-test + periodic refresh handles.

## 14) Uninstall

```bash
./uninstall.sh                # asks for confirmation
./uninstall.sh --yes          # no prompt
./uninstall.sh --shims-only   # only remove the global commands/symlinks
```
The uninstaller also removes `/usr/local/bin` or `~/.local/bin` shims,
`~/proxbox` + `~/proxybox` symlinks, and the marked PATH block it added.
The system apt package `proxychains4` is intentionally kept (harmless);
remove it with `sudo apt purge proxychains4`.

## 15) FAQ

**Why mihomo instead of sing-box/Xray?** mihomo natively supports
`proxy-providers` with periodic refresh and health checks — precisely the
"auto-updating subscription without editing JSON" goal of this project.
sing-box would need an external converter script for that.

**Can I have several subscriptions?** Yes — list them under `subscriptions:`
in `settings.yaml` (each becomes its own provider and also feeds the
per-protocol files). The shipped file uses twenty-six free sources, including
additional Shadowsocks and V2Ray pools; add or remove entries and run
`./proxbox-cli setup`. No code changes are needed.

**Resource usage?** Roughly 30–120 MB RAM for mihomo with a few hundred nodes
plus health checks; fine on any small VPS. Per-protocol caps
(`protocols.max_per_provider`, `subscriptions[].max_nodes`) keep it bounded.

## 16) Free protocols, layers, and fully offline operation

Everything is free; no account or paid server is required. Optional transport
layers (Tor, DNS tunnel, V2Ray) and per-protocol providers are generated
automatically from the free sources.

**Protocol providers and standalone configs**

Every source is parsed into `ss`, `vmess`, `vless`, `v2ray`, `trojan`,
`hysteria2`, `tuic`, `anytls`, `socks5`, `socks`, `mixed`, `http`, `privoxy`,
`burp`, `quic` and `pac` families, then aggregated into
`runtime/providers/proto-<name>.yaml`.
VLESS nodes carrying XTLS-Reality parameters are also copied into
`proto-reality.yaml` — a DPI-resistant protocol that works well on many
networks. Each protocol has a standalone config with its own port:

| Config | Mixed | SOCKS5 | Protocol |
|---|---|---|---|
| `proto-reality` | 1101 | 2101 | VLESS + XTLS-Reality (DPI-resistant) |
| `proto-vless` | 1102 | 2102 | VLESS |
| `proto-hysteria2` | 1103 | 2103 | Hysteria2 (QUIC/UDP) |
| `proto-vmess` | 1104 | 2104 | VMess |
| `proto-trojan` | 1105 | 2105 | Trojan |
| `proto-ss` | 1106 | 2106 | Shadowsocks |
| `proto-anytls` | 1107 | 2107 | AnyTLS |
| `proto-tuic` | 1108 | 2108 | TUIC |
| `proto-socks5` / `proto-socks` / `proto-mixed` | 1114 / 1116 / 1117 | 2114 / 2116 / 2117 | SOCKS5 / SOCKS / mixed pools |
| `proto-v2ray` | 1115 | 2115 | V2Ray family (VLESS + VMess) |

```bash
./proxbox-cli protocols          # node count + fastest measured node (ms)
./proxbox-cli protocols --test   # refresh health history, then rank
./proxbox-cli configs            # every config incl. proto-* + node + ms
```

**External transport layers**

| Layer | Default endpoint | Free requirement |
|---|---|---|
| `tor` | `127.0.0.1:9050` | `sudo apt install tor` |
| `dnstunnel` | `127.0.0.1:7300` | `dnstt-client` / `slipstream` SOCKS bridge |
| `v2ray` | `127.0.0.1:10808` | local `xray`/`v2ray` SOCKS inbound |

Each layer can be used **standalone** (`layer-tor` on port 1151/2151, etc.)
and **combined with every config**: with the default
`chain_layers: [tor, dnstunnel, v2ray]`, a layer is attached to all tasks as
soon as its local service is up, producing configs such as
`task1-eu-via-tor` and `proto-reality-via-v2ray`, each with its own
mixed/SOCKS ports and its own latency in `configs`.

```bash
./proxbox-cli layers                 # endpoint, open/closed, ms, chained count
./proxbox-cli layers --start tor     # run layers.tor.start_command
./proxbox-cli selftest               # sources + protocols + layers + exit IPs
```

How chaining works: mihomo cannot put `dialer-proxy` on a proxy **group**, so
ProxBox writes a companion provider (`<provider>__<layer>`) that points at the
same node file with `dialer-proxy: layer-<name>`. The `<task>-via-<layer>`
group uses only those companion providers. This is validated by
`mihomo -t` and by real exit-IP tests.

**Offline install / operation**

```bash
./install.sh --offline                 # seeds/providers + existing ./venv
./proxbox-cli setup --offline          # rebuild configs from local cache only
./proxbox-cli update --offline         # reload cache into mihomo
./proxbox-cli seed --export --limit 80 # save current cache into seeds/
./proxbox-cli seed --restore           # restore seeds into runtime/providers/
```

An offline machine needs `bin/mihomo`, `./venv` (python + PyYAML) and your own
`seeds/providers/*.yaml` (the repository does not publish fetched node data).
Everything else is generated locally by `setup --offline`. Free nodes expire,
so treat seeds as a starting cache and refresh them whenever the machine is
online.

## 17) Free discovery, automatic pruning, and dashboard dead-server filter

### Free Shadowsocks / V2Ray discovery

`discovery:` in `settings.yaml` lists public subscription URLs (or individual
share links) under `shadowsocks_sources` and `v2ray_sources`. Discovery fetches
them, parses Shadowsocks and V2Ray-family (`vless`/`vmess`) nodes, TCP-probes
each candidate, keeps reachable servers at or below `max_ms` (default and hard
cap **650ms**), and retains the fastest `limit` entries per family.

```bash
./proxbox-cli discover --status             # configured sources + applied counts
./proxbox-cli discover --apply              # probe and save accepted servers
./proxbox-cli discover --dry-run            # probe only (do not modify settings)
./proxbox-cli discover --kind v2ray --apply # only one family (ss/vless/vmess aliases)
./proxbox-cli discover --apply --json       # machine-readable result
```

With `--apply`, accepted full mihomo proxy dictionaries are written into the
managed `discovered:` block (`discovered.shadowsocks`, `discovered.v2ray`)
without touching comments elsewhere in `settings.yaml`. `load_settings` merges
them into `static_proxies`, strips discovery metadata (`latency_ms`, `source`,
`free`, ...), and deduplicates endpoints. A source that fails to download keeps
its previously applied entries; a partial run (for example only `v2ray`) keeps
the other section intact. Configs are regenerated and mihomo reloads when it is
running.

From the Django dashboard (`./proxbox-cli web`), the discovery panel shows the
configured source counts, applied counts, limits and the last run result, with
**Discover & apply** and **Probe only** buttons backed by
`POST /api/discovery`. Status is available from `GET /api/discovery/status` and
the `/api/servers` payload.

### Automatic dead / `>650ms` pruning

The hard latency policy is **650ms**: dead nodes and servers slower than 650ms
are never considered usable. `prune:` controls automatic cleanup after source
refresh, command runs, and health tests (`min_failures`, optional
`max_remove_percent`, and `max_delay_ms` clamped to 650ms). Untested nodes are
kept. Pruning rewrites source provider caches, rebuilds protocol providers,
`runtime/fastest.*`, mihomo configs and reloads mihomo automatically.

```bash
./proxbox-cli prune                 # remove dead/timed-out/>650ms nodes now
./proxbox-cli prune --dry-run       # preview only
./proxbox-cli prune --healthcheck   # run a fresh health test first
./proxbox-cli maintain              # repair fastest-node policy in select groups
```

The dashboard exposes `GET /api/prune` and `POST /api/prune`
(`{"dry_run": true}` or `{"healthcheck": true}`) with live status.

### Dashboard dead-server filter

`GET /api/servers` hides rows whose status is `dead` by default; alive and
unknown/untested servers remain visible. Pass `include_dead=1` (or
`show_dead=true`) to include dead servers. The response reports
`total_servers`, `all_servers`, `hidden_dead` and `include_dead`, and each
protocol card summary still carries node/alive counts. In the web UI use the
**Show dead servers** checkbox to toggle the API query.

### Tests

```bash
venv/bin/python -m unittest discover -s tests -v
```
