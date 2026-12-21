# ProxBox — Complete Project Reference (English)

> Standalone document. Everything needed to understand, operate, extend and
> modify the project is here. The Persian twin is `docs/PROJECT.fa.md`.
>
> Version in this snapshot: **v1.1.0** · Project root: wherever you extract it (e.g. `~/proxbox`)
> (all paths below are relative to the project root unless absolute).

---

## 1. What ProxBox is

ProxBox is a **self-contained proxy client** for a Linux server. It combines:

- **mihomo** (Clash.Meta core, bundled binary) as the proxy engine;
- one or more **subscription sources** (base64 `ss://` lists or Clash YAML),
  downloaded by Python and cached locally;
- **17 ready-made country/job tasks + 17 protocol configs + optional layers**:
  each task = one mixed listener (SOCKS5 + HTTP) + one SOCKS5-only listener +
  one mihomo proxy group; `proto-*` configs per protocol (DPI-resistant Reality
  included) also have their own port and ms;
- **proxychains4** wrappers (`./px`, `./proxbox-cli run`, generated aliases);
- **SOCKS5 environment wrappers** (`./sx`, generated aliases);
- **global commands** (`proxychains4`, `px`, `sx`, `proxbox`, …) so everything
  works from any directory, including `~/proxybox/proxychains4`;
- **latency in ms** in every config view (`configs`, `status`, `list`,
  `sources`, `px -l`, `sx -l`);
- a **self-updater** (`./update.sh`, `./install.sh --update`,
  `proxbox-cli upgrade`) that preserves `settings.yaml`;
- **free Shadowsocks / V2Ray discovery** (`proxbox-cli discover`, dashboard
  panel) that probes public sources and keeps the fastest servers at or below
  **650ms**;
- **automatic dead / `>650ms` pruning** (`proxbox-cli prune`, also triggered
  after refresh/run/health tests);
- a **dashboard dead-server filter** (rows with status `dead` are hidden by
  default, with an explicit opt-in toggle);
- optional **Shadowsocks / any-protocol dedicated servers** owned by you;
- **automatic source refresh** through a user cron job;
- an isolated Python venv and zero global Python packages.

The project is designed to be **relocatable** (anchored to its own folder) and
**safe to remove** (see `uninstall.sh`).

### Design goals

1. Every task exposes a stable local port that never needs manual YAML edits.
2. Dead public nodes are replaced automatically (`url-test` / `pick`).
3. The user only edits `settings.yaml`; everything under `runtime/` is generated.
4. The system `/etc/proxychains4.conf` is never touched (always `-f <project conf>`).
5. Sources are refreshed automatically even when mihomo's Go TLS client cannot
   reach the upstream subscription hosts.

### Non-goals

- Authentication on the public proxy listeners (they bind `0.0.0.0` by
  default; restrict access with a firewall).
- A GUI.
- Guaranteeing that free public nodes are fast/stable — they are not.
- Replacing proxychains4 limitations (static binaries / UDP).

---

## 2. Current deployment snapshot

| Item | Value |
|---|---|
| Version | `1.1.0` (`proxbox/__init__.py`) |
| Service mode | systemd unit `/etc/systemd/system/proxbox.service` (active) |
| Unit user | the user that installed with sudo (currently `root`) |
| mihomo binary | `bin/mihomo` — Mihomo Meta v1.19.34 linux amd64 |
| Controller | `127.0.0.1:9090`, secret `proxbox-change-me` |
| Subscription | twenty-six free sources in `subscriptions:` (Shadowmere, aiboboxx, ripaojiedian, peasoft, anaer, chengaopan, aliilapro, ermaozi, freefq, pawdroid, mahdibland-v2ray, mahdibland-ss, auto-proxy + free HTTP/SOCKS/mixed/privoxy/burp/PAC pools) |
| Provider cache | `runtime/providers/<source>.yaml` + `proto-*.yaml` (~1400 nodes across protocols) |
| Tasks | 17 country/job tasks (`1081–1097` / `2081–2097`) + 17 protocol configs (`1101–1117` / `2101–2117`) |
| Layers | Tor / DNS tunnel / V2Ray (`auto`; standalone `1151, 1153, 1154` / `2151, 2153, 2154`, chained `+100/+300/+400`) |
| Auto-prune | dead/timed-out/`>650ms` nodes removed after refresh/run/health test (`prune.enabled: true`) |
| Free discovery | Shadowsocks / V2Ray public sources probed over TCP, max **650ms**, default limit 12 per family |
| Offline seeds | `seeds/providers/*.yaml` (local, git-ignored; created by `seed --export`) for `install.sh --offline` / `setup --offline` |
| Auto-update | user cron, every 30 minutes, log `logs/autoupdate.log` |
| Python | project-local `venv/` (Python 3.14 in this snapshot) |

Current tasks (also printed by `./proxbox-cli -h` and `./px -l`):

| # | name | mixed | socks | strategy | filter (short) |
|---|---|---|---|---|---|
| 1 | `task1-eu` | 1081 | 2081 | url-test | EU countries |
| 2 | `task2-fastest` | 1082 | 2082 | url-test | all nodes |
| 3 | `task3-manual` | 1083 | 2083 | select | all nodes |
| 4 | `task4-us` | 1084 | 2084 | url-test | United States |
| 5 | `task5-japan` | 1085 | 2085 | url-test | Japan |
| 6 | `task6-singapore` | 1086 | 2086 | url-test | Singapore |
| 7 | `task7-uk` | 1087 | 2087 | url-test | United Kingdom |
| 8 | `task8-germany` | 1088 | 2088 | url-test | Germany |
| 9 | `task9-netherlands` | 1089 | 2089 | url-test | Netherlands |
| 10 | `task10-canada` | 1090 | 2090 | url-test | Canada |
| 11 | `task11-turkey` | 1091 | 2091 | url-test | Türkiye |
| 12 | `task12-asia` | 1092 | 2092 | url-test | Asia |
| 13 | `task13-rotate` | 1093 | 2093 | load-balance | all nodes |
| 14 | `task14-eu-manual` | 1094 | 2094 | select | EU countries |
| 15 | `task15-us-manual` | 1095 | 2095 | select | United States |
| 16 | `task16-reality` | 1096 | 2096 | url-test | `proto-reality` (VLESS + XTLS-Reality) |
| 17 | `task17-hysteria2` | 1097 | 2097 | url-test | `proto-hysteria2` (QUIC/UDP) |

Protocol configs (standalone, all `url-test`): `proto-reality` 1101/2101,
`proto-vless` 1102/2102, `proto-hysteria2` 1103/2103, `proto-vmess` 1104/2104,
`proto-trojan` 1105/2105, `proto-ss` 1106/2106, `proto-anytls` 1107/2107,
`proto-tuic` 1108/2108, `proto-privoxy` 1109/2109, `proto-burp` 1110/2110,
`proto-quic` 1111/2111, `proto-pac` 1112/2112, `proto-http` 1113/2113,
`proto-socks5` 1114/2114, `proto-v2ray` 1115/2115, `proto-socks` 1116/2116,
`proto-mixed` 1117/2117. With a layer available, every task and protocol config
also gets a `<name>-via-<layer>` twin (see §6.5d).

---

## 3. Architecture and data flow

```
settings.yaml
    │  load_settings()  (merge defaults + validate)
    ▼
./proxbox-cli setup
    ├── refresh_sources()        Python downloads each source (browser UA)
    │      └── runtime/providers/<source>.yaml     (mihomo `proxies:` YAML)
    └── generate_configs()
           ├── runtime/config.yaml                 (mihomo config)
           ├── runtime/proxychains/<task>.conf     (one per task)
           ├── runtime/tasks.tsv                   (index/name/ports)
           ├── runtime/aliases.sh                  (px1..pxN, sx1..sxN)
           └── bin/aliases/pxN, bin/aliases/sxN    (executable wrappers)

mihomo (systemd or background)
    ├── proxy-providers: type=file -> runtime/providers/*.yaml
    ├── proxy-groups: one per task (url-test/select/fallback/load-balance)
    └── listeners:
           mixed 0.0.0.0:<port>       -> group   (server IP + 127.0.0.1)
           socks 0.0.0.0:<socks_port> -> group

user command
    ├── ./px <task> <cmd>  -> proxychains4 -f runtime/proxychains/<task>.conf
    └── ./sx <task> <cmd>  -> ALL_PROXY/HTTP(S)_PROXY = socks5h://127.0.0.1:<socks>
                                  │
                                  ▼
                            mihomo group -> selected Shadowsocks node -> internet

cron (every N minutes)
    └── ./proxbox-cli update
           ├── refresh_sources() (rewrite provider YAML)
           ├── PUT /providers/proxies/<name>   (reload file provider)
           └── pick() for select groups        (fastest alive node)

discovery / pruning (optional)
    ├── ./proxbox-cli discover --apply -> probe <=650ms SS/V2Ray -> discovered: block
    └── ./proxbox-cli prune            -> remove dead/>650ms -> rebuild proto-* + reload
```

Key property: **listeners are bound directly to a proxy group** via
`listeners[].proxy`, so list traffic never goes through `rules`. `MATCH,DIRECT`
exists only as a harmless fallback.

---

## 4. File map

```
proxbox/
├── settings.yaml              ← the only normal edit point
├── proxbox-cli                ← bash wrapper: runs the venv Python CLI
├── px                         ← generic proxychains4 runner
├── sx                         ← generic SOCKS5 env runner
├── aliases.sh                 ← source it: px1..pxN / sx1..sxN in the shell
├── start.sh / stop.sh / status.sh   ← shorthand for proxbox-cli start/stop/status
├── install.sh                 ← full installer / refresher
├── update.sh                  ← self-updater: git pull + install.sh --refresh
├── web.sh                     ← Django dashboard wrapper (:8009)
├── proxychains4               ← global wrapper: resolves project-relative -f paths
├── uninstall.sh               ← remove global shims + stop + remove unit/cron + delete folder
├── requirements.txt           ← requests, PyYAML, PySocks, Django (venv only)
├── LICENSE                    ← MIT
├── README.fa.md / README.en.md
├── docs/
│   ├── PROJECT.fa.md          ← this document (Persian twin)
│   ├── PROJECT.en.md          ← this document
│   ├── TUTORIAL.fa.md         ← step-by-step tutorial
│   └── TUTORIAL.en.md
├── proxbox/                   ← Python package (executed inside venv)
│   ├── __init__.py            ← __version__, PROVIDER_NAME, SERVICE_NAME
│   ├── paths.py               ← every absolute path used by the project
│   ├── settings.py            ← defaults, merge, validation, source normalization
│   ├── configgen.py           ← settings -> mihomo config, proxychains, aliases, tsv
│   ├── fetcher.py             ← download/parse/cache sources + proto-* providers
│   ├── protocols.py           ← share-link parsers (ss/vmess/vless/reality/…)
│   ├── fastest.py             ← fastest-server policy, 650ms hard cap, ranking
│   ├── discovery.py           ← free Shadowsocks/V2Ray discovery + managed discovered: writer
│   ├── prune.py               ← automatic dead/timed-out/>650ms pruning
│   ├── controller.py          ← mihomo REST API client
│   ├── views.py               ← shared config view: current node + latency (ms)
│   ├── updater.py             ← self-update engine (git pull + reinstall)
│   ├── tester.py              ← exit-IP / direct-IP checks + round-trip ms
│   └── cli.py                 ← argparse commands and command implementations
├── templates/
│   ├── proxychains.conf.tmpl  ← variables: ${CONF_PATH}, ${LISTEN}, ${PORT}
│   └── proxbox.service.tmpl   ← variables: ${SERVICE_USER}, ${PROJECT_DIR}, ...
├── web/                       ← Django dashboard (stateless, no database)
│   ├── manage.py
│   ├── proxbox_web/           ← Django settings/urls/wsgi/asgi
│   └── dashboard/             ← views, API and the Persian RTL template
├── bin/
│   ├── mihomo                 ← bundled core (amd64; arm64 downloaded on install)
│   ├── mihomo.sha256          ← sha256 used by install.sh
│   └── aliases/               ← generated px1..pxN and sx1..sxN
├── seeds/providers/           ← local offline cache (git-ignored; created by seed --export)
├── runtime/                   ← generated, do not edit
│   ├── config.yaml
│   ├── providers/<name>.yaml  ← per-source caches
│   ├── providers/proto-*.yaml ← per-protocol aggregates (reality included)
│   ├── proxychains/<task>.conf
│   ├── configs.tsv / configs.json  ← current node + latency (ms) per task
│   ├── fastest.txt / fastest.yaml  ← fastest servers, lowest ms first
│   ├── tasks.tsv
│   ├── aliases.sh
│   ├── discovered/             ← discovery state/results
│   ├── layers/                 ← layer process logs + pid files
│   ├── proxbox.service        ← generated unit copy (if installed as root)
│   ├── mihomo.pid             ← background mode only
│   └── cache.db               ← mihomo cache
├── logs/
│   ├── mihomo.log             ← background mode only (systemd -> journalctl)
│   └── autoupdate.log         ← cron output
└── venv/                      ← isolated Python environment
```

System-level artifacts created by the project:

| Artifact | Created by | Removed by |
|---|---|---|
| apt package `proxychains4` | `install.sh` if missing | intentionally kept; `sudo apt purge proxychains4` |
| `/etc/systemd/system/proxbox.service` | `install.sh` (root) | `uninstall.sh` |
| user crontab entries `# proxbox-autoupdate` / `# proxbox-watchdog` | `install.sh` / `proxbox-cli autoupdate --install` | `uninstall.sh` / `--remove` |
| global commands in `/usr/local/bin` or `~/.local/bin` | `install.sh` | `uninstall.sh` / `--shims-only` |
| `~/proxbox` + `~/proxybox` compatibility symlinks | `install.sh` | `uninstall.sh` |
| marked `~/.local/bin` PATH block (only when sudo is unavailable) | `install.sh` | `uninstall.sh` |

The global commands are `proxychains4`, `px`, `sx`, `proxbox`,
`proxbox-update`, `proxbox-web` and `opx`. Use `--no-global` to skip them entirely.

---

## 5. Install, start, stop, uninstall

### Install

```bash
cd ~/proxbox
./install.sh                    # full install (systemd if root, starts, tests, doctor)
sudo ./install.sh               # also installs/enables the systemd unit
```

Flags:

| Flag | Effect |
|---|---|
| `--no-systemd` | do not install the systemd unit |
| `--no-start` | install only; do not start mihomo |
| `--no-autoupdate` | do not install the refresh/watchdog cron jobs |
| `--no-global` | do not install global commands/symlinks |
| `--shims-only` | only (re)install the global commands |
| `--refresh` | rebuild the current checkout (no git pull) |
| `--update` | delegate to `update.sh` (git pull + refresh) |
| `--check-update` | report only (exit 2 = update available) |
| `--force-download` | re-download the mihomo binary |

The installer performs, in order:

1. architecture check and sha256 verification of `bin/mihomo` (downloads
   `mihomo-linux-<arch>-<ver>.gz` if needed);
2. creation of the isolated `venv/` and `pip install -r requirements.txt` there;
3. `apt install proxychains4` if missing;
4. `./proxbox-cli setup` (downloads sources + generates `runtime/` + the
   `configs.tsv/json` latency snapshot);
5. global command links + `~/proxbox` / `~/proxybox` compatibility symlinks;
6. `./proxbox-cli autoupdate --install` (user cron jobs);
7. systemd unit generation/installation (root only);
8. start + smoke test + `doctor`.

### Update / refresh

```bash
./update.sh                 # git pull + install.sh --refresh + restart
./update.sh --check         # report only (exit 2 = update available)
./update.sh --stash         # stash local changes, update, restore
./install.sh --update       # same updater from the installer
./install.sh --refresh      # rebuild current checkout (no git pull)
./proxbox-cli upgrade --check
```

`settings.yaml` and `runtime/providers/` are preserved. The update engine only
fast-forwards and refuses a dirty tree unless `--stash` is used.

### Use from any directory (global commands)

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks
px 1 curl -s https://api.ipify.org
proxbox configs
```

The wrapper resolves the relative `-f` path against the project root and then
`exec`s the real binary (`/usr/bin/proxychains4` by default). Override with
`PROXYBOX_PROXYCHAINS_BIN` / `PROXYBOX_ROOT`.

### Service management

```bash
./proxbox-cli start | stop | restart | status
# systemd mode:
sudo systemctl status proxbox
sudo systemctl restart proxbox
journalctl -u proxbox -e
```

`proxbox-cli start` detects the unit: if `/etc/systemd/system/proxbox.service`
exists it uses `systemctl`, otherwise it starts `bin/mihomo -d runtime` in the
background and writes `runtime/mihomo.pid`.

After start it waits up to 30 s for **every mixed and socks port**, then runs
the select-group auto-pick.

### Uninstall

```bash
./uninstall.sh          # asks for confirmation
./uninstall.sh --yes
```

It removes the global commands/symlinks and the marked PATH block, disables and
removes the unit, stops background mihomo, removes the current user's cron
entries, then deletes the whole project folder. `--shims-only` removes only the
global commands and leaves the project untouched.

---

## 6. `settings.yaml` — complete reference

`settings.yaml` is the single source of truth. After any change:

```bash
./proxbox-cli setup && ./proxbox-cli restart
```

`settings.py` merges user values with `DEFAULTS` (shallow merge for dicts), then
validates. Missing optional keys fall back to defaults.

### 6.1 `subscription:` (single-source mode)

| Field | Type | Default | Meaning |
|---|---|---|---|
| `url` | str | `https://shadowmere.xyz/api/b64sub/` | source URL; base64 `ss://` list **or** Clash YAML |
| `mirror_url` | str | `https://old.shadowmere.akiel.dev/api/b64sub` | fallback tried by `fetch_source` / `list-sources` / `doctor` |
| `user_agent` | str | Chrome 126 UA | sent as UA; some public endpoints return 403 without a browser-like UA |
| `interval_seconds` | int | `1800` | refresh period; used by the cron step (see §9) |
| `exclude_filter` | str | `""` (settings file uses `(?i)iran\|tehran`) | regex; matching node names are dropped |

Important: the trailing slash in the current URL avoids an upstream 301
redirect and makes downloads more reliable.

### 6.2 `subscriptions:` (many-source mode, optional)

When non-empty, **this list replaces `subscription:` as the source list**.
`subscription:` is still used to supply default `mirror_url`, `user_agent`,
`interval_seconds` and `exclude_filter` for entries that omit them.

```yaml
subscriptions:
  - name: shadowmere
    url: "https://shadowmere.xyz/api/b64sub/"
    interval_seconds: 1800
    exclude_filter: "(?i)iran|tehran"
  - name: second-source
    url: "https://example.com/api/b64sub"
    user_agent: "Mozilla/5.0 ..."      # optional
    mirror_url: ""                     # optional
    interval_seconds: 3600             # optional
    exclude_filter: ""                 # optional
```

- `name` is sanitized (`[^A-Za-z0-9_.-]` → `_`) and must be unique; it becomes
  the mihomo provider id and the cache file name `runtime/providers/<name>.yaml`.
- Every task group lists its providers explicitly in `use:` (no
  `include-all-providers`), so unused providers and duplicates cannot leak in.
- The cron step uses the **smallest** `interval_seconds` among all sources.
- Optional per-entry fields: `mirror_url`, `user_agent`, `protocols` (link-type
  filter, e.g. `[vless, trojan]`), `max_nodes` (cap after balancing across
  protocols) and `enabled: false` to skip the source temporarily.

### 6.3 `general:`

| Field | Type | Default | Meaning |
|---|---|---|---|
| `listen` | str | `0.0.0.0` | bind address for every proxy listener (server IP + loopback); set `127.0.0.1` for loopback-only |
| `log_level` | str | `info` | `debug`, `info`, `warning`, `error`, `silent` |
| `controller_host` | str | `127.0.0.1` | mihomo REST API host |
| `controller_port` | int | `9090` | mihomo REST API port |
| `controller_secret` | str | `proxbox-change-me` | Bearer token for the REST API; change it |
| `health_check_url` | str | `https://www.gstatic.com/generate_204` | URL tested through each node |
| `health_check_interval` | int | `300` | seconds between node health checks |

### 6.4 `fastest:` — fastest-server policy

Every generated `url-test` group uses `tolerance: 0`, `lazy: false` and
`expected-status: 204`, so it always converges on the alive node with the
lowest measured delay. `./proxbox-cli fastest` reads the same health history
and ranks servers by ms; `./proxbox-cli maintain` (also installed in cron)
repairs dead or much slower nodes.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `enabled` | bool | `true` | enforce the fastest-server policy |
| `tolerance_ms` | int | `0` | `url-test` tolerance; 0 = switch as soon as a faster node exists |
| `lazy` | bool | `false` | `false` = re-test every interval, not only on first use |
| `stale_after_seconds` | int | `600` | a latency older than this is treated as unknown and re-tested |
| `top_n` | int | `15` | servers kept in `runtime/fastest.txt` and `runtime/fastest.yaml` |
| `max_delay_ms` | int | `650` | ignore servers slower than this; values above 650 are clamped to the hard **650ms** ceiling |
| `replace_slower` | bool | `true` | replace a live but much slower node in `select` groups |
| `slower_margin_ms` | int | `50` | minimum improvement before replacing a live node |
| `watchdog_minutes` | int | `2` | cron interval for dead/slow replacement |

### 6.4b `prune:` and `discovery:` — automatic cleanup and free discovery

| Field | Type | Default | Meaning |
|---|---|---|---|
| `prune.enabled` | bool | `true` | remove confirmed dead/timed-out/`>650ms` nodes from provider caches |
| `prune.after_refresh` / `after_run` / `after_test` | bool | `true` | run pruning automatically after source refresh, command runs, or health tests |
| `prune.min_failures` | int | `1` | timeout history entries required before deleting a node |
| `prune.max_remove_percent` | int | `0` | optional per-source safety cap (`0` = no cap) |
| `prune.max_delay_ms` | int | `650` | remove measured nodes slower than this; hard-capped at **650ms** |
| `discovery.enabled` | bool | `true` | enable free Shadowsocks / V2Ray discovery |
| `discovery.max_ms` | int | `650` | maximum accepted TCP latency; hard ceiling **650ms** (lower allowed) |
| `discovery.limit` | int | `12` | maximum accepted servers per family |
| `discovery.timeout` / `workers` | float/int | `2.0` / `16` | TCP probe timeout (seconds) and concurrent probes |
| `discovery.shadowsocks_sources` | list | public URLs / `ss://` links | Sources scanned for Shadowsocks servers |
| `discovery.v2ray_sources` | list | public URLs / V2Ray share links | Sources scanned for V2Ray-family (`vless`/`vmess`) servers |
| `discovered.shadowsocks` / `discovered.v2ray` | list | `[]` | Managed block written by `discover --apply`; merged into `static_proxies` at load time |

Discovery fetches the configured URLs or share links, parses candidates,
TCP-probes each endpoint, keeps reachable servers at or below `max_ms`, and
retains the fastest `limit` entries per family. `--apply` writes full mihomo
proxy dictionaries into the managed `discovered:` block without touching other
comments in `settings.yaml`; `load_settings` merges them into `static_proxies`,
strips discovery metadata (`latency_ms`, `source`, `free`, ...) and deduplicates
endpoints. Failed downloads retain previously applied entries, and a partial
run (for example only `--kind v2ray`) keeps the other section intact.

### 6.5 `tasks:` — the core

Each task produces:

1. a `mixed` listener on `port` (SOCKS5 + HTTP);
2. optionally a `socks` listener on `socks_port` (SOCKS5 only);
3. a mihomo proxy group named after the task;
4. `runtime/proxychains/<name>.conf`;
5. aliases `pxN`/`sxN` and entries in `runtime/tasks.tsv`.

| Field | Required | Type | Meaning |
|---|---|---|---|
| `name` | yes | str | unique; group + proxychains file + alias label |
| `port` | yes | int 1024–65535 | mixed listener; unique across mixed+socks ports |
| `socks_port` | no | int 1024–65535 | SOCKS5-only listener; unique across mixed+socks ports |
| `strategy` | yes | enum | `url-test`, `select`, `fallback`, `load-balance` |
| `filter` | no | str/regex | node-name filter, case-insensitive by convention; `""` = all |
| `lb_strategy` | no | str | load-balance only: `round-robin` (default), `consistent-hashing`, `sticky-sessions` |
| `protocol` | no | str | use only one protocol provider (`reality`, `vless`, `hysteria2`, …) |
| `providers` | no | list | explicit provider list (source and/or `proto-*` names); default = all sources |
| `chain` | no | list | layers for this task only (`[tor]`); overrides `chain_layers` |
| `managed` | no | bool | `false` = fastest watchdog leaves the group alone (used by layer groups) |

Validation rules (`settings.py`):

- at least one task is required;
- `name`, `port`, `strategy` must exist;
- port/socks_port must be integers in `1024–65535`;
- all mixed and socks ports must be unique;
- task names must be unique;
- `strategy` must be one of the four values;
- each `subscriptions` entry must have `url` and a unique `name`;
- each `shadowsocks` entry must have `server`, `port`, `password`;
- duplicate names across `static_proxies` + `shadowsocks` abort config generation.

Example: add a Japan task on 1096/2096:

```yaml
  - name: task16-japan2
    port: 1096
    socks_port: 2096
    strategy: url-test
    filter: "(?i)japan|tokyo|osaka"
```

Then:

```bash
./proxbox-cli setup && ./proxbox-cli restart
./px 16 curl -s https://api.ipify.org
```

### 6.5b `protocols:` — per-protocol providers and standalone configs

Every downloaded source is parsed into `ss`, `vmess`, `vless`, `v2ray`,
`trojan`, `hysteria2`, `tuic`, `anytls`, `socks5`, `socks`, `mixed`, `http`,
`privoxy`, `burp`, `quic` and `pac`, then aggregated per protocol into
`runtime/providers/proto-<name>.yaml`. VLESS nodes with `reality-opts`
(public key) are also copied into `proto-reality.yaml`. `quic` is derived from
Hysteria2/TUIC and VLESS/VMess `type=quic`; `privoxy`/`burp` are HTTP-wire
proxies kept under their own source label; `pac` nodes come from
`FindProxyForURL` files. Plain `host:port` lists use each source's
`default_protocol`, optional `label` and `ports` filter.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `enabled` | list | all supported | protocols aggregated into `proto-*.yaml` |
| `max_per_provider` | int | `400` | node cap per protocol provider |
| `standalone` | list | reality/vless/hysteria2/vmess/trojan/ss/anytls/tuic/privoxy/burp/quic/pac/http/socks5/v2ray/socks/mixed | one local config per protocol |

Each `standalone` entry is `{name, protocol, port, socks_port, strategy}`.
Default ports are 1101–1117 (mixed) and 2101–2117 (SOCKS5). `reality` is never
requested from a source; it is derived from VLESS nodes. `v2ray` covers the
VLESS/VMess family; `socks`/`mixed` label SOCKS5 and mixed HTTP+SOCKS pools.

Tasks can consume a protocol directly:

```yaml
  - name: task16-reality
    port: 1096
    socks_port: 2096
    strategy: url-test
    protocol: reality          # provider becomes proto-reality
```

`./proxbox-cli protocols` prints node count and the fastest measured node per
protocol; `--test` refreshes health history first. All protocols remain first
class in `fastest`, `configs`, `px`/`sx` and the wrappers.

### 6.5c Web dashboard (`web:`) — Django, port 8009

`./proxbox-cli web` (or `./web.sh`, global `proxbox-web`) starts a stateless
Django dashboard:

- every protocol/provider with node count, alive count and fastest ms;
- every live server sorted by latency, lowest ms first; rows with status
  `dead` are hidden by default (opt in with the **Show dead servers** checkbox,
  `include_dead=1` or `show_dead=true`; unknown/untested servers stay visible);
- the task **ID**, protocol and exact `./px ID`, `./sx ID` and
  `proxychains4 -f runtime/proxychains/<name>.conf` commands;
- a refresh button that targets **all protocols** or **one protocol**; it
  downloads only the relevant sources, rebuilds `proto-*.yaml`, regenerates the
  runtime config, reloads mihomo, health-checks the chosen providers and
  refreshes the fastest ranking. The job runs in a background thread and the
  browser polls `/api/refresh/status`;
- prune and free-discovery panels with status, **Prune now / Dry run / Health
  check** and **Discover & apply / Probe only** buttons backed by
  `/api/prune`, `/api/discovery` and `/api/discovery/status`.

| Field | Default | Meaning |
|---|---|---|
| `web.host` | `0.0.0.0` | bind address (`127.0.0.1` for local-only) |
| `web.port` | `8009` | TCP port; valid range is 1–65535 (80009 is not a valid port) |
| `web.secret` | dev value | reserved for a TLS reverse proxy |

API: `GET /api/servers[?protocol=x&include_dead=1]`, `POST /api/refresh`
(JSON `{"protocol":"all"}`), `GET /api/refresh/status?job=ID`,
`GET|POST /api/prune`, `GET|POST /api/discovery`,
`GET /api/discovery/status`, `GET /healthz`. The `/api/servers` response
includes `total_servers`, `all_servers`, `hidden_dead`, `include_dead`,
`prune` and `discovery` status.

### 6.5d `layers:` and `chain_layers:` — free external transports

Three optional local transports: Tor, a DNS tunnel and a local V2Ray/Xray
SOCKS inbound. Each can be used standalone and chained to every config.

| Field | Type | Default | Meaning |
|---|---|---|---|
| `layers.<name>.enabled` | bool/str | `auto` | `true`, `false` or `auto` (auto = port open now) |
| `layers.<name>.kind` | str | `socks5` | `socks5`, `auto`, `protocol` |
| `layers.<name>.server` / `port` | str/int | 127.0.0.1:9050/7300/10808 | local SOCKS endpoint |
| `layers.<name>.listen_port` | int | 1151, 1153, 1154 | standalone mixed listener for the layer |
| `layers.<name>.socks_port` | int | 2151, 2153, 2154 | standalone SOCKS5 listener |
| `layers.<name>.port_offset` | int | 100/300/400 | combined config port = task.port + offset |
| `layers.<name>.chain` | list | `[]` | `all` or task names that should be chained through it |
| `layers.<name>.start_command` / `stop_command` | str | `""` | optional process managed by `layers --start/--stop` |
| `chain_layers` | list | `[tor, dnstunnel, v2ray]` | layers attached to every task when available |

Semantics:

- `enabled: auto` resolves at `load_settings` time via a port probe. A layer
  that is unavailable is skipped, not fatal, so the shipped defaults work on a
  machine with no Tor/DNS-tunnel/V2Ray service installed.
- Combined configs are named `<task>-via-<layer>` and get their own ports.
- mihomo forbids `dialer-proxy` on a **group**, so ProxBox generates a
  companion provider `<provider>__<layer>` pointing at the same node file with
  `dialer-proxy: layer-<name>`. The combined group uses only those providers.
  This is validated with `mihomo -t` and real exit-IP tests.

```bash
./proxbox-cli layers                 # endpoints, open/closed, ms, chained count
./proxbox-cli layers --start tor     # run layers.tor.start_command
./proxbox-cli selftest               # test sources, protocols, layers, exit IPs
```

### 6.5e Offline operation

```bash
./install.sh --offline                 # seeds/providers + existing ./venv
./proxbox-cli setup --offline          # rebuild every runtime file, no network
./proxbox-cli update --offline         # reload cached providers into mihomo
./proxbox-cli seed --export --limit 80 # copy runtime caches into seeds/providers/
./proxbox-cli seed --restore           # copy seeds back into runtime/providers/
```

`refresh_sources(offline=True)` never touches the network: it keeps the cache
and restores `seeds/providers/*.yaml` for any missing provider, then
`rebuild_protocol_providers()` regenerates the `proto-*` files locally. An
offline machine needs `bin/mihomo`, `./venv` and your own seed files (the
repository does not publish fetched node data).

### 6.6 `shadowsocks:` (optional shortcut for own servers)

```yaml
shadowsocks:
  - name: my-ss-server
    server: 1.2.3.4
    port: 8388
    cipher: chacha20-ietf-poly1305   # or aes-256-gcm
    password: "STRONG-PASSWORD"
    udp: true                         # default true
```

These become mihomo `type: ss` proxies named `my-ss-server`, are added to
**every direct task group** (`proxies:` list), and can be selected manually:

```bash
./proxbox-cli list -v
./proxbox-cli switch task3-manual my-ss-server
```

> The free subscription nodes are already Shadowsocks. mihomo is their local
> `ss-client`; you do **not** need `shadowsocks-libev` on the server.

### 6.7 `static_proxies:` (optional full mihomo dicts)

Any protocol mihomo supports (`ss`, `vmess`, `vless`, `trojan`, `hysteria2`, …).
Example:

```yaml
static_proxies:
  - name: my-vless
    type: vless
    server: 5.6.7.8
    port: 443
    uuid: "00000000-0000-0000-0000-000000000000"
    tls: true
    servername: example.com
```

They are added to every direct task group just like `shadowsocks` entries.
Protocol (`proto-*`), layer (`layer-*`) and combined (`*-via-*`) groups keep
their own provider lists so a filter/protocol choice is never bypassed.

---

## 7. Ports, listeners and strategies

### Mixed vs socks

| Listener | Ports in this snapshot | Protocols | Best for |
|---|---|---|---|
| `mixed` | 1081–1095 | SOCKS5 + HTTP CONNECT | proxychains4 (`px`), `curl -x`, browsers |
| `socks` | 2081–2095 | SOCKS5 (UDP enabled) | `sx`, `ALL_PROXY`, `curl --socks5-hostname` |

Both bind `general.listen` (default `0.0.0.0`, so `SERVER_IP:<port>` works
from other machines; local proxychains still connects to `127.0.0.1`).
mihomo listeners are configured with `proxy: <group>` so they are pinned to
one group.

### Strategies

| strategy | Behavior | Manual switch? | Use case |
|---|---|---|---|
| `url-test` | picks the fastest **alive** node matching the filter; re-tests every `health_check_interval` | no | normal regional tasks |
| `select` | keeps one chosen node until changed | yes (`switch`, `pick`) | you need a specific exit |
| `fallback` | uses the first alive node in order | no | ordered preference lists |
| `load-balance` | distributes new connections across nodes (`lb_strategy`) | no | many rotating exit IPs |

`url-test` groups follow the fastest policy: `tolerance: 0`, `lazy: false` and
`expected-status: 204`, so they switch to the lowest-ms alive node on every
health interval. `fallback` and `load-balance` use the same URL/interval.

### Filters

Filters are regexes applied to node names from the subscription. Examples in the
current config:

```yaml
filter: "(?i)japan|tokyo|osaka|inzai"
filter: "(?i)united states|usa|atlanta|reston|miami|chicago|los angeles|new york"
filter: ""          # all nodes
```

A filter that matches nothing produces an empty group; mihomo then has no usable
node for that task.

---

## 8. Sources, Shadowsocks and caching

### Download path (why not mihomo HTTP?)

mihomo's Go TLS client intermittently failed behind the upstream CDN on this host
(`TLS handshake timeout`), while Python/curl worked. Therefore:

- `fetcher.refresh_sources()` downloads each source using `urllib` with the
  configured browser UA (and mirror fallback);
- the body is parsed into mihomo proxy dicts;
- the result is written atomically to `runtime/providers/<name>.yaml` as a
  Clash-style `proxies:` list;
- `runtime/config.yaml` points every provider at that file with
  `type: file`.

This also keeps a **last-known-good cache**: if a refresh fails, the old file is
kept.

### Parsing

`fetcher.body_to_proxies()` delegates to `proxbox/protocols.py` and supports:

1. **Clash YAML**: if the body parses as a dict with a `proxies` list, it is
   sanitized directly (any protocol mihomo understands).
2. **share-link lists** (base64 or plain): `ss://`, `vmess://`, `vless://`,
   `trojan://`, `hysteria2://`/`hy2://`, `tuic://`, `anytls://`, `socks5://`
   and `http://`, including XTLS-Reality parameters (`pbk`, `sid`, `fp`).

Each source is filtered by its `exclude_filter` and `protocols`, balanced and
capped by `max_nodes`, then deduplicated. The same proxies are aggregated into
`runtime/providers/proto-<protocol>.yaml`; VLESS nodes with Reality keys are
also written to `proto-reality.yaml`. Duplicate names inside one provider are
renamed with `-dupN` because mihomo dislikes duplicates.

### Refresh behavior

| Command | What it does |
|---|---|
| `./proxbox-cli setup` | refresh all sources (keeps old cache on failure) + regenerate everything |
| `./proxbox-cli setup --offline` | keep cache/seeds, rebuild everything locally, no network |
| `./proxbox-cli update` | refresh all sources + reload providers + auto-pick select groups |
| `./proxbox-cli update --offline` | reload cached/seeded providers without downloading |
| `./proxbox-cli sources` | list source URL, interval, cache path, cached node count |
| `./proxbox-cli protocols` | per-protocol counts + fastest measured node/ms |
| `./proxbox-cli list-sources` | fetch the first reachable source and print a node preview |
| `./proxbox-cli seed --export --limit N` | copy providers into `seeds/` for offline installs |

`update` first tries `PUT /providers/proxies/<name>` (mihomo re-reads the local
file; selections are preserved). If that fails it falls back to a full
`PUT /configs?force=true&path=...` reload, which resets select groups; the
following auto-pick repairs them.

---

## 9. Automatic refresh (cron)

`./proxbox-cli autoupdate --install` adds **two** user crontab lines:

```
*/30 * * * * cd ~/proxbox && flock -n .../runtime/autoupdate.lock \
  ./proxbox-cli update --quiet >>logs/autoupdate.log 2>&1 # proxbox-autoupdate
*/2  * * * * cd ~/proxbox && flock -n .../runtime/watchdog.lock \
  ./proxbox-cli maintain --quiet >>logs/watchdog.log 2>&1 # proxbox-watchdog
```

- The `*/N` refresh value is `min(interval_seconds of all sources) // 60`, capped at 59.
- The `*/M` watchdog value is `fastest.watchdog_minutes` (default 2) and
  replaces dead/slow nodes between subscription refreshes.
- `flock -n` prevents overlapping runs.
- The entry is installed for the user running the command (root if `sudo`).
- Logs: `logs/autoupdate.log` and `logs/watchdog.log`.
- Remove: `./proxbox-cli autoupdate --remove`.
- Status: `./proxbox-cli autoupdate`.
- Skip at install time: `./install.sh --no-autoupdate`.

The cron jobs do not need root: they write provider YAML (owned by the project
user) and call the loopback REST API.

---

## 10. User-facing shortcuts

### `./px` — proxychains4

Resolution order for the first argument:

1. exact file `runtime/proxychains/<key>.conf`;
2. match in `runtime/tasks.tsv` by name, mixed port or socks port;
3. numeric index (1-based) into the task table.

Then it runs:

```bash
exec proxychains4 -f runtime/proxychains/<task>.conf <command...>
```

Examples:

```bash
./px -l
./px 1 curl -s https://api.ipify.org
./px 4 git clone https://github.com/org/repo.git
./px task13-rotate wget https://example.com/file.zip
./px 1085 ssh user@host
```

proxychains limitations (independent of ProxBox):

1. only **dynamically linked** programs are intercepted; static Go binaries are not;
2. no UDP; DNS is resolved through the proxy over TCP (`proxy_dns`);
3. prefer a program's native proxy option when available.

### `./sx` — SOCKS5 environment

Same argument resolution. It reads the mixed and socks columns from
`runtime/tasks.tsv`, uses the socks port when it is reachable (otherwise falls
back to the mixed port), then exports:

```bash
ALL_PROXY=socks5h://127.0.0.1:<port>
HTTP_PROXY=socks5h://127.0.0.1:<port>
HTTPS_PROXY=socks5h://127.0.0.1:<port>
SOCKS_PROXY=socks5h://127.0.0.1:<port>
NO_PROXY=localhost,127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16
```

and `exec`s the command. Use it for static binaries and `*_PROXY`-aware tools.

### `aliases.sh` and generated wrappers

```bash
source ./aliases.sh
```

defines `px1..pxN`, `sx1..sxN`, `px`, `sx`, `pxip`, `pxlist`, `pxconfigs`,
`pxprotocols`, `pxlayers`, `pxselftest`, `pxupdate`, and prepends
`bin/aliases` and the project root to `PATH`. Generated functions:

```bash
px5()  { "$PROXBOX_ROOT/px" 'task5-japan' "$@"; }
sx5()  { "$PROXBOX_ROOT/sx" 'task5-japan' "$@"; }
```

`bin/aliases/pxN` and `bin/aliases/sxN` are standalone executable wrappers that
compute the project root from their own location, so they work from any cwd.

### Direct SOCKS / HTTP examples

```bash
curl --socks5-hostname 127.0.0.1:2081 https://api.ipify.org
curl -x socks5h://127.0.0.1:2081 https://api.ipify.org
curl -x http://127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5h://127.0.0.1:2081 clone https://github.com/org/repo.git
```

---

## 11. CLI command reference

Run `./proxbox-cli -h` for the full built-in guide (it includes the dynamic task
table and the complete settings reference). Per-command details:
`./proxbox-cli <command> -h`.

| Command | Arguments | Behavior |
|---|---|---|
| `setup` | `[--offline]` | refresh sources + regenerate runtime files; `--offline` uses cached/seed files only |
| `start` | — | start mihomo, wait for ports, auto-pick select groups |
| `stop` | — | stop mihomo |
| `restart` | — | stop + start |
| `status` | — | service mode, binary, ports, current node + latency (ms) |
| `configs` (`conf`, `show`) | `[--refresh] [--json]` | every config path + current node + latency (ms); writes `configs.tsv/json` |
| `list` | `-v` | groups, current node + ms, node count; `-v` lists every node |
| `switch` | `<group> <node>` | manual switch in a `select` group |
| `pick` | `[task] [--regex R]` | fastest alive node; triggers a group delay test if history is empty |
| `fastest` (`top`) | `[-n N] [--regex R] [--refresh] [--task T] [--pick T] [--index K] [--best-all]` | rank servers by ms (lowest first), show them, and optionally pin one to a config; writes `runtime/fastest.txt/yaml` |
| `maintain` (`watchdog`) | `[--refresh] [--all] [--dry-run] [--quiet] [--json]` | enforce the fastest policy now: replace dead select nodes, re-test dead url-test/fallback groups |
| `update` | `[--quiet] [--offline]` | refresh sources, reload providers, re-pick fastest alive nodes; `--offline` reloads cache only |
| `protocols` | `[--test] [--json]` | per-protocol node count + fastest measured node/ms |
| `web` | `[--host H] [--port N]` | Django dashboard: live protocols/servers + ms (lowest first), dead servers hidden by default, refresh/prune/discover controls, task IDs |
| `prune` | `[--dry-run] [--healthcheck] [--no-reload] [--no-artifacts] [--timeout S] [--json]` | remove confirmed dead/timed-out/`>650ms` nodes from provider caches and rebuild artifacts |
| `discover` (`discovery`) | `[--apply] [--dry-run] [--status] [--kind KIND] [--max-ms N] [--limit N] [--timeout S] [--workers N] [--json]` | probe free Shadowsocks/V2Ray sources (`<=650ms`) and optionally save them to `discovered:` |
| `layers` | `[--json] [--test] [--start NAME] [--stop NAME]` | Tor/DNS tunnel/V2Ray endpoints, open ports, ms, chained configs |
| `selftest` | `[--quick] [--json] [--limit N]` | sources + protocols + layers + exit IP/ms of every config |
| `seed` | `[--export] [--restore] [--limit N]` | export/restore `seeds/providers/*.yaml` for offline installs |
| `upgrade` (`self-update`) | `[--check] [--force] [--stash] [--ref R] [--no-install] [--no-fetch] [--json]` | update ProxBox itself (git pull + reinstall), preserving settings |
| `shims` | `[--remove]` | install/remove global commands |
| `autoupdate` | `--install` / `--remove` | manage both cron jobs (source refresh + fastest watchdog; no flag = status) |
| `sources` | — | sources, intervals, cache files, node counts + fastest node/ms |
| `test` | `--skip-direct` | exit IP + round-trip ms per task + direct IP (2 attempts per URL) |
| `run` | `<task> -- <cmd...>` | proxychains4 for one task (name/port/index) |
| `list-sources` | — | fetch first source and preview node names |
| `doctor` | — | full health check; exit 1 on critical failures |
| `where` | — | print important paths |

Global options: `-h/--help`, `--version`, `--settings <path>`.

Exit behavior: `doctor`, `test`-independent checks, `switch`, `pick`, `update`
print `[OK]/[!!]/[XX]` and exit non-zero on failure. `run` `exec`s the target, so
its exit code is the target's.

---

## 12. Generated runtime formats

### `runtime/config.yaml`

Top-level keys produced by `configgen.build_mihomo_config()`:

```yaml
mode: rule
log-level: info
allow-lan: true
bind-address: '*'
external-controller: 127.0.0.1:9090
secret: proxbox-change-me
proxy-providers:
  shadowmere:
    type: file
    path: /abs/path/runtime/providers/shadowmere.yaml
    health-check: {enable: true, url: ..., interval: 300, lazy: true, expected-status: 204}
proxy-groups:
  - name: task1-eu
    include-all-providers: true
    filter: "(?i)..."
    type: url-test
    url: https://www.gstatic.com/generate_204
    interval: 300
    tolerance: 0
    lazy: false
  # select / fallback / load-balance variants
listeners:
  - {name: in-task1-eu,   type: mixed, listen: 0.0.0.0, port: 1081, proxy: task1-eu}
  - {name: socks-task1-eu, type: socks, listen: 0.0.0.0, port: 2081, proxy: task1-eu, udp: true}
rules: [MATCH,DIRECT]
# proxies: [...]  (only if static_proxies/shadowsocks are configured)
```

If `static_proxies`/`shadowsocks` exist, their names are added to every group's
`proxies:` list; `include-all-providers: true` adds subscription nodes.

### `runtime/providers/<name>.yaml`

```yaml
proxies:
- name: 🇩🇪 Frankfurt am Main, HE, Germany
  type: ss
  server: 1.2.3.4
  port: 8388
  cipher: aes-256-gcm
  password: "..."
  udp: true
```

### `runtime/proxychains/<task>.conf`

Generated from `templates/proxychains.conf.tmpl`:

```
strict_chain
proxy_dns
quiet_mode
remote_dns_subnet 224
tcp_read_time_out 15000
tcp_connect_time_out 8000
localnet 127.0.0.0/255.0.0.0
localnet 10.0.0.0/255.0.0.0
localnet 172.16.0.0/255.240.0.0
localnet 192.168.0.0/255.255.0.0
[ProxyList]
socks5 127.0.0.1 <mixed port>
```

`localnet` lines are important: they keep loopback/LAN traffic (e.g. the CLI
talking to the local mihomo API) out of the tunnel.

### `runtime/configs.tsv` and `runtime/configs.json`

Live snapshot written by `configs`, `status`, `list`, `maintain`, `update` and
`start` (best effort; mihomo may be stopped):

```
# index / name / mixed / socks / strategy / delay_ms / status / node / config
1	task1-eu	1081	2081	url-test	305	alive	🇩🇪 Nuremberg, BY, Germany	/abs/runtime/proxychains/task1-eu.conf
...
```

`px -l` and `sx -l` read this file, so the shortcut tables show the current
node and its latency in ms without contacting the controller.

### `runtime/tasks.tsv`

```
name	port	socks_port
task1-eu	1081	2081
...
```

Used by `px`/`sx` as the fallback task table.

### `runtime/aliases.sh` and `bin/aliases/*`

Regenerated on every `setup`. Old generated wrappers are deleted first; other
files in `bin/` are untouched.

---

## 13. Python module reference (for development)

### `paths.py`

Absolute anchors derived from `__file__`:

`PROJECT_ROOT`, `SETTINGS_FILE`, `TEMPLATES_DIR`, `PROXYCHAINS_TMPL`,
`SERVICE_TMPL`, `BIN_DIR`, `MIHOMO_BIN`, `MIHOMO_SHA256`, `RUNTIME_DIR`,
`CONFIG_FILE`, `PROXYCHAINS_DIR`, `PROVIDERS_DIR`, `MIHOMO_PID`, `LOGS_DIR`,
`MIHOMO_LOG`, `ALIASES_DIR`, `TASKS_FILE`, `ALIASES_SH`, `CONFIGS_TSV`,
`CONFIGS_JSON`, `FASTEST_TXT`, `FASTEST_YAML`, `SERVICE_NAME`,
`SERVICE_FILE`, `ensure_dirs()`.

Add a new generated file here first, then use it in `configgen.py`.

### `discovery.py` / `prune.py` / `fastest.py`

- `discovery.status(settings)`, `run_discovery(settings, ...)`,
  `discover_section(...)`, `apply_discovery(result, settings_path=None)` —
  free Shadowsocks/V2Ray discovery, TCP probing, 650ms cap, and comment-safe
  managed `discovered:` block updates.
- `prune.run_prune(settings, controller, ...)`, `summary_text(stats)` —
  remove confirmed dead/timed-out/`>650ms` nodes, rebuild protocol providers,
  runtime configs and fastest artifacts, reload mihomo.
- `fastest` — hard 650ms latency ceiling, fastest-node ranking and repair
  policy shared by `fastest`, `maintain`, `prune` and config generation.

### `settings.py`

- `DEFAULTS` — complete defaults.
- `load_settings(path=None)` — YAML read, shallow merge, validation.
- `subscription_sources(s)` — normalized list of source dicts; old
  `subscription:` is turned into a one-element list named `shadowmere`.
- `SettingsError` — user-facing validation errors.

### `configgen.py`

- `build_static_proxies(s)` — merges `static_proxies` + `shadowsocks` +
  merged `discovered.shadowsocks`/`discovered.v2ray` entries (metadata stripped,
  endpoints deduplicated).
- `build_mihomo_config(s)` — produces the mihomo dict.
- `_write_aliases(s)` — `runtime/aliases.sh` + `bin/aliases/pxN,sxN`.
- `_write_tasks_tsv(s)` — task table.
- `generate_configs(settings_path=None)` — writes config, proxychains files,
  task table, aliases; creates empty provider files when missing. Proxychains
  templates receive `TASK_NAME` / `TASK_INDEX`, and a live
  `configs.tsv`/`configs.json` snapshot is attempted (best effort).

### `fetcher.py`

- `fetch_text(url, user_agent)` — browser-UA GET.
- `fetch_source(src)` — main URL then mirror.
- `fetch_subscription(settings)` — first reachable source.
- `decode_subscription(body)` — base64/plain → `ss://` lines.
- `parse_ss_uri(uri)` — SIP002 parser.
- `body_to_proxies(body, exclude_filter)` — Clash YAML or SS list → proxy dicts.
- `write_provider_file(name, proxies)` — atomic YAML write.
- `refresh_sources(settings)` — download all, keep old cache on failure.
- `source_summary(settings)` — stats for `list-sources`/`doctor`.

### `controller.py`

Thin `urllib` client. Methods:

| Method | Endpoint |
|---|---|
| `proxies()` | `GET /proxies` |
| `group(name)` | from `/proxies` |
| `switch(group, node)` | `PUT /proxies/<group>` body `{"name": node}` |
| `providers()` | `GET /providers/proxies` |
| `provider_info(name)` | `GET /providers/proxies/<name>` |
| `update_provider(name)` | `PUT /providers/proxies/<name>` (60 s timeout) |
| `update_all_providers()` | updates all except built-in `default` |
| `reload_config(path)` | `PUT /configs?force=true&path=...` body `{"path": path}` |
| `group_delay(group, url, timeout)` | `GET /group/<group>/delay?url=...&timeout=...` |

Errors (HTTP error, unreachable, timeout) become `ControllerError`.

### `views.py`

Shared "current node + latency (ms)" view used by every UI surface.

- `latest_delay(proxy)` — newest positive delay in ms from history.
- `snapshot(settings, controller=None)` — one row per task: ports, strategy,
  config path, selected node, `delay`, `status`, `node_count`.
- `provider_fastest(settings, source, controller=None)` — fastest measured
  node of one provider (used by `sources`).
- `write_configs(rows)` / `write_snapshot(settings, controller=None)` — persist
  `runtime/configs.tsv` + `runtime/configs.json`; never raises when mihomo is
  down (`ms n/a` instead).

### `updater.py`

Self-update engine behind `./update.sh` and `proxbox-cli upgrade`.

- `check(fetch=True)` — JSON-friendly report (version, commit, behind/ahead,
  dirty, `update_available`).
- `pull(ref=None, stash=False)` — fast-forward only; refuses a dirty tree
  unless `--stash`, then restores the stash and reports conflicts.
- `reinstall()` — runs `install.sh --refresh` with `PROXBOX_UPGRADE=1`.
- `current_version()` — reads `__version__` from disk after the pull.

### `tester.py`

- `exit_ip(port, listen, timeout=20)` — `requests` through
  `socks5h://listen:port`, tries `https://api.ipify.org` then
  `https://checkip.amazonaws.com`, two attempts each.
- `direct_ip()` — direct `checkip.amazonaws.com`.

### `cli.py`

- `build_parser()` builds argparse; `_help_epilog()` embeds the dynamic task
  table and the full settings reference into `-h`.
- Each command is a `cmd_*` function; parser wiring is at the bottom.
- `main()` catches `SettingsError` and `KeyboardInterrupt`.

To add a command:

1. implement `cmd_foo(args)`;
2. register it in `build_parser()` with `help`, `description`, args and
   `set_defaults(func=cmd_foo)`;
3. document it in `-h`, both `PROJECT.*.md` files and the tutorial docs.

---

## 14. mihomo REST API details used by ProxBox

All requests send `Authorization: Bearer <controller_secret>`.

- List groups/proxies: `GET /proxies`
- Switch selector: `PUT /proxies/{group}` with JSON `{"name": "<node>"}`
- List providers: `GET /providers/proxies`
- Provider details (nodes, `alive`, `history`): `GET /providers/proxies/{name}`
- Reload a provider (file provider re-reads disk):
  `PUT /providers/proxies/{name}`
- Test every node in a group:
  `GET /group/{group}/delay?url=<urlencoded>&timeout=5000`
- Reload config from disk:
  `PUT /configs?force=true&path=<absolute path>` with `{"path": "<absolute path>"}`

The controller listens only on loopback by default.

---

## 15. Extension recipes

### 15.1 Add a task / region

1. Edit `settings.yaml` under `tasks:`;
2. pick unique `port` and `socks_port`;
3. choose `strategy` and `filter`;
4. run `./proxbox-cli setup && ./proxbox-cli restart`;
5. verify: `./px <index> curl -s https://api.ipify.org`.

### 15.2 Add a SOCKS-only listener to an existing task

Add `socks_port: <free port>` and re-run setup/restart. `sx` will
automatically use it; `px` continues to use the mixed port.

### 15.3 Add your own Shadowsocks server

Fill `shadowsocks:` (see §6.6), then:

```bash
./proxbox-cli setup && ./proxbox-cli restart
./proxbox-cli list -v
./proxbox-cli switch task3-manual my-ss-server
```

### 15.4 Add another protocol (VMess/VLESS/Trojan/Hysteria2)

Use `static_proxies:` with the full mihomo proxy dict. It appears in every group.

### 15.5 Add a second subscription source

Uncomment/complete `subscriptions:` (see §6.2), then:

```bash
./proxbox-cli setup
./proxbox-cli update
./proxbox-cli sources
```

Each source gets its own cache file. The cron interval becomes the smallest
configured interval.

### 15.6 Change ports / remove a task

Change/remove the block in `settings.yaml`, then `setup && restart`. Regenerate
aliases automatically; old `runtime/proxychains/*.conf` files are not deleted by
`setup` (harmless), but `runtime/tasks.tsv` and aliases reflect the new set.

### 15.7 Change the API secret

Edit `general.controller_secret`, then `setup && restart`. No other file needs
changes; the CLI reads the same settings file.

### 15.8 Update the mihomo binary

```bash
./proxbox-cli stop
# download mihomo-linux-amd64-<ver>.gz from GitHub releases
gunzip -cf mihomo.gz > bin/mihomo && chmod +x bin/mihomo
sha256sum bin/mihomo | awk '{print $1}' > bin/mihomo.sha256
./proxbox-cli start
```

or `./install.sh --force-download`.

### 15.9 Add a new generated artifact

Add the path in `paths.py`; write it from `generate_configs()` in
`configgen.py`; mention it in `-h`, docs and uninstall expectations (the folder
is deleted wholesale).

### 15.10 Change health-check behavior

Adjust `general.health_check_url` / `health_check_interval`. For `url-test`
groups, `fastest.tolerance_ms` (0) and `fastest.lazy` (false) are set in `configgen.py`; modify
that function if you need different tuning.

---

## 16. Testing and troubleshooting runbook

### Normal verification

```bash
./proxbox-cli status
./proxbox-cli list
./proxbox-cli test
./proxbox-cli doctor
./proxbox-cli sources
./proxbox-cli autoupdate
./proxbox-cli layers
./proxbox-cli prune --dry-run
./proxbox-cli discover --status
./px 1 curl -s https://api.ipify.org
./sx 1 curl -s https://api.ipify.org
```

### Common problems

| Symptom | Cause / fix |
|---|---|
| `error: no valid proxy found in config` from proxychains | you ran `proxychains4` without `-f`; use `./px` or pass the project config |
| ports not listening | `./proxbox-cli status`; `journalctl -u proxbox -e` or `logs/mihomo.log`; check YAML/ports |
| all tests FAILED | the server may be blocked for public nodes; change filters, or use `static_proxies` |
| a `select` task fails with TLS EOF / timeout | its chosen node died: `./proxbox-cli pick <task>` |
| `test` shows a few FAILED | normal for free nodes; retry; url-test rotates after health checks |
| provider has 0 nodes | `./proxbox-cli update`; if download fails, old cache is kept; check network/upstream host |
| `doctor`: subscription unreachable | check `subscription.url`/`user_agent`; try `list-sources` |
| provider reload fails (`503`, timeout) | `update` falls back to a full config reload; check `journalctl` |
| `sx`: unknown task | `./px -l` / `./sx -l`; run `setup` after editing tasks |
| `sx` uses mixed instead of socks | the socks port is not listening yet; restart or wait for start |
| systemd service fails | `journalctl -u proxbox -e`; moving the folder requires reinstall |
| autoupdate not running | `./proxbox-cli autoupdate`; `logs/autoupdate.log`; cron active? |
| static Go tool ignores proxy | use `sx` or the tool's native `--proxy` |
| UDP-based app fails | proxychains has no UDP; use native SOCKS5 via `sx` |
| dead servers hidden in dashboard | intended default; tick **Show dead servers** or request `/api/servers?include_dead=1` |
| discovery source fails | previous applied entries are kept; inspect `./proxbox-cli discover --status` or `--json` source errors |
| latency never exceeds 650ms | hard policy; `fastest.max_delay_ms`, `prune.max_delay_ms` and `discovery.max_ms` are clamped to 650ms |

### Logs

- systemd: `journalctl -u proxbox -e` / `journalctl -u proxbox -f`
- background mode: `logs/mihomo.log`
- auto-refresh: `logs/autoupdate.log`

---

## 17. Security and limitations

- Subscription nodes are **public**: the node operator can see/log traffic.
  Never send passwords, banking or sensitive logins through them. Use
  `shadowsocks:`/`static_proxies:` with your own server for sensitive work.
- Proxy listeners bind `0.0.0.0` by default, so every port works on the
  server IP as well as `127.0.0.1`. They have no authentication: restrict
  them with a firewall (or set `general.listen: "127.0.0.1"` for local-only).
- Change `controller_secret`.
- The REST API (`external-controller`) stays loopback-only and authenticated.
- proxychains4 cannot proxy static binaries and has no UDP.
- Free nodes die constantly; `url-test` + `pick` + periodic refresh mitigate it.
- The mirror URL in this snapshot is unreliable; the main URL works.
- The cron interval is capped at 59 minutes even if you configure longer
  intervals (a cron `*/N` limitation); run `update` manually for longer periods
  or change the cron expression.

---

## 18. Backup, upgrade and rollback

- Backup: copy `settings.yaml` + `docs/` + `bin/mihomo.sha256` (or the whole
  folder). `runtime/` is regenerable; `venv/` is disposable.
- Upgrade code: run `./update.sh` (or `./install.sh --update`). It fast-forwards
  the git checkout, then rebuilds venv deps, `runtime/`, cron, systemd and the
  global commands. Keep `settings.yaml`; it is never overwritten.
- Check before updating: `./update.sh --check` / `./proxbox-cli upgrade --check`
  (exit 2 = update available). Machine-readable: `--json`.
- Dirty working tree: commit first, or `./update.sh --stash` (stash → pull →
  restore; a conflicting restore is reported, not silently discarded).
- Rebuild without git: `./install.sh --refresh`.
- Rollback: restore the previous folder (or `git reset --hard <commit>`) and run
  `./install.sh --refresh`.
- Moving the folder: the systemd unit contains absolute paths. Run
  `sudo ./uninstall.sh --yes` in the old location (or remove the unit manually)
  and `sudo ./install.sh` in the new one.

---

## 19. Quick command cheat-sheet

```bash
# lifecycle
./proxbox-cli setup && ./proxbox-cli restart
./proxbox-cli status / list / test / doctor
./proxbox-cli sources / update / autoupdate

# configs + latency (ms)
./proxbox-cli configs
./proxbox-cli configs --refresh --json
px -l | sx -l

# update ProxBox itself
./update.sh --check
./update.sh
./install.sh --refresh

# pick live nodes
./proxbox-cli pick
./proxbox-cli pick task15-us-manual

# use (from any directory)
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
px 1 curl -s https://api.ipify.org
sx 1 curl -s https://api.ipify.org
px 13 curl -s https://api.ipify.org     # rotating exit IPs
source ./aliases.sh && px5 curl -s https://api.ipify.org

# direct SOCKS / HTTP
curl --socks5-hostname 127.0.0.1:2085 https://api.ipify.org
curl -x http://127.0.0.1:1085 https://api.ipify.org

# free discovery + pruning + dead filter
./proxbox-cli discover --status
./proxbox-cli discover --apply          # probe free SS/V2Ray <=650ms and save
./proxbox-cli discover --kind v2ray --apply
./proxbox-cli prune --dry-run
./proxbox-cli prune
./proxbox-cli web                       # dead rows hidden; toggle Show dead servers

# extend
#   edit settings.yaml -> tasks / subscriptions / shadowsocks / static_proxies / discovery
#   ./proxbox-cli setup && ./proxbox-cli restart
```

---

*End of `docs/PROJECT.en.md`. See `docs/PROJECT.fa.md` for the Persian version.*
