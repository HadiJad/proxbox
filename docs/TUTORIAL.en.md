# ProxBox — zero-to-hundred tutorial (extract to real proxying)

This document is the hands-on walkthrough. Technical details of every file
live in `README.en.md`; here we only follow the practical path.

> Assumptions: Ubuntu Server (terminal only), a normal user, sudo access
> (optional but recommended — needed for the `proxychains4` apt package and
> the systemd unit).

---

## Step 0 — what install.sh already did

`./install.sh` performed, in order:

1. Verified the bundled mihomo binary (sha256) inside `bin/`.
2. Created the isolated Python environment in `venv/` and installed deps there only.
3. Generated configs from `settings.yaml`: `runtime/config.yaml` + proxychains files.
4. Installed `proxychains4` via apt if it was missing.
5. Installed the global commands (`proxychains4`, `px`, `sx`, `proxbox`, …) and
   the `~/proxbox` + `~/proxybox` compatibility symlinks, so you can run them
   from **any** directory.
6. If you ran it with sudo: installed and enabled the systemd unit (auto-start on boot).
7. Started mihomo, downloaded every free source in `settings.yaml` (twenty-six
   by default, including extra Shadowsocks/V2Ray pools), aggregated the
   per-protocol providers, ran automatic dead/`>650ms` pruning and a smoke test.

If you have not installed yet: `./install.sh` (or `sudo ./install.sh`).

## Step 1 — verify everything is healthy

```bash
./proxbox-cli status        # ports + current node + latency (ms), fastest first
./proxbox-cli configs       # every config + node + latency (ms)
./proxbox-cli doctor
./proxbox-cli test          # exit IP + round-trip time (ms)
```

`configs` writes `runtime/configs.tsv` + `runtime/configs.json`; `px -l` and
`sx -l` read that snapshot, so the shortcut tables also show the current node
and its latency in ms, sorted fastest first, with the task id for `px`/`sx`
(`configs --refresh` re-tests the latency now).

Expected: all ports `listening`; in `test`, each task's exit IP must differ
from the server's direct IP. Real output captured while testing this bundle:

```
direct (no proxy) : 8.212.10.159     ← server's real IP
task1-eu  (:1081) : 167.17.64.22     ← France node
task2-fastest (:1082) : 172.237.13.73
task3-manual (:1083) : 151.241.19.29 ← UAE node
```

## Step 2 — first proxychains4 use

```bash
proxychains4 -f runtime/proxychains/task1-eu.conf curl -s https://api.ipify.org
```

You should see the same IP `./proxbox-cli test` reported for task1.

The command above works from **any** directory after `install.sh` (the wrapper
resolves the relative `-f` path against the project root). You can also use:

```bash
proxychains4 -f task1-eu.conf curl -s https://api.ipify.org
proxychains4 --task task1-eu curl -s https://api.ipify.org
~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl -s ...
proxychains4 --help-tasks          # task table
```

> Note: `-f` means "use THIS config". Your system-wide
> `/etc/proxychains4.conf` is never modified — the wrapper only resolves the
> project-relative path and then `exec`s the real `/usr/bin/proxychains4`.

## Step 3 — the "one task, one server" pattern

For each task, just pass that task's config file:

```bash
# git clone through the EU route
proxychains4 -f runtime/proxychains/task1-eu.conf git clone https://github.com/org/repo.git

# pip through the fastest node
proxychains4 -f runtime/proxychains/task2-fastest.conf pip install -r requirements.txt

# ssh through the manual route
proxychains4 -f runtime/proxychains/task3-manual.conf ssh user@target.example

# or the project shortcut (no paths to remember):
./proxbox-cli run task2-fastest -- curl -s https://api.ipify.org
```

If a tool speaks SOCKS natively, point it straight at the port:

```bash
curl --socks5-hostname 127.0.0.1:1081 https://api.ipify.org
git -c http.proxy=socks5://127.0.0.1:1081 clone ...
```

## Step 3b — free protocols and transport layers

Protocol configs are generated automatically for `ss`, `vmess`, `vless`,
`v2ray`, `trojan`, `hysteria2`, `tuic`, `anytls`, `socks5`, `socks`, `mixed`,
`http`, `privoxy`, `burp`, `quic`, `pac` and the `reality` subset:

```bash
./proxbox-cli protocols          # counts + fastest node/ms per protocol
./proxbox-cli configs            # proto-reality (:1101), proto-vless (:1102), ...
curl -x http://127.0.0.1:1101 https://api.ipify.org   # Reality (DPI-resistant)
```

The three optional layers are Tor, a DNS tunnel and a local V2Ray/Xray SOCKS
inbound. They work standalone and combined with every task:

```bash
./proxbox-cli layers                 # endpoints, open/closed, ms, chained count
./proxbox-cli layers --start tor     # if you configured a start_command
./proxbox-cli selftest               # sources + protocols + layers + exit IPs
```

With `layers.tor.enabled: auto` (the default) and Tor running on `:9050`,
`setup` creates `task1-eu-via-tor`, `proto-reality-via-tor`, … each on its own
port and with its own ms in `configs`. Layers that are not installed are skipped
safely. See README section 16 for the port table and layer setup.

### Step 3c — free discovery, automatic pruning, and dashboard filter

Discover free Shadowsocks / V2Ray servers from the configured public sources,
or prune dead/`>650ms` nodes manually:

```bash
./proxbox-cli discover --status      # configured sources and applied counts
./proxbox-cli discover --apply       # fetch/probe <=650ms servers and save them
./proxbox-cli discover --dry-run     # probe only, do not modify settings
./proxbox-cli prune --dry-run        # preview dead/timeout/>650ms cleanup
./proxbox-cli prune                  # clean provider caches now
```

Accepted discovery results are stored in the managed `discovered:` block of
`settings.yaml`, merged into `static_proxies` at load time, and loaded on the
next config regeneration. The Django dashboard (`./proxbox-cli web`) exposes
discover/prune buttons and hides dead servers by default; tick **Show dead
servers** or request `/api/servers?include_dead=1` to include them.

## Step 4 — manual node selection (select group)

```bash
./proxbox-cli list -v                        # see every node
./proxbox-cli switch task3-manual "🇯🇵 Tokyo, 13, Japan-46"
./proxbox-cli test                           # did the IP change?
```

(Copy node names exactly from `list -v`. Only `select` groups can be
switched; `url-test` groups pick the best node themselves.)

## Step 5 — maintenance

| Action | Command |
|---|---|
| See fastest servers with ms | `./proxbox-cli fastest` |
| Re-test and show the top 25 | `./proxbox-cli fastest -n 25 --refresh` |
| Apply the fastest server to a task | `./proxbox-cli fastest --pick task2-fastest --index 1` |
| See every config + node + ms | `./proxbox-cli configs` |
| Per-protocol counts + fastest ms | `./proxbox-cli protocols` |
| Layer status (Tor/DNS tunnel/V2Ray) | `./proxbox-cli layers` |
| End-to-end self test | `./proxbox-cli selftest --quick` |
| Run without internet | `./proxbox-cli setup --offline` |
| Save the offline seed cache | `./proxbox-cli seed --export --limit 80` |
| Re-test latency now | `./proxbox-cli configs --refresh` |
| Replace dead/slow nodes now | `./proxbox-cli maintain` |
| Prune dead/timeout/>650ms nodes | `./proxbox-cli prune` (automatic after refresh/run/test) |
| Discover free Shadowsocks/V2Ray | `./proxbox-cli discover --apply` |
| Show discovery source status | `./proxbox-cli discover --status` |
| Refresh subscription now | `./proxbox-cli update` |
| Update ProxBox itself | `./update.sh` / `./install.sh --update` |
| Rebuild without git pull | `./install.sh --refresh` |
| Check for an update only | `./update.sh --check` (exit 2 = update available) |
| Restart | `./proxbox-cli restart` |
| Live log | `tail -f logs/mihomo.log` |
| Full health check | `./proxbox-cli doctor` |
| Preview subscription nodes | `./proxbox-cli list-sources` |

Automatic subscription refresh runs hourly (`interval_seconds`) and health
checks every 10 minutes (`health_check_interval`) — both configurable in
settings.yaml.

## Step 6 — customization: add a new task (Japan example)

1. Open `settings.yaml`; append under `tasks:`:
   ```yaml
   - name: task4-japan
     port: 1084
     strategy: url-test
     filter: "(?i)japan|tokyo|osaka"
   ```
2. `./proxbox-cli setup && ./proxbox-cli restart`
3. Use it: `proxychains4 -f runtime/proxychains/task4-japan.conf curl -s https://api.ipify.org`

Repeat the pattern for any country/region/job.

## Step 7 — add your own dedicated server

In settings.yaml uncomment the example in `static_proxies:`:

```yaml
static_proxies:
  - name: my-server-a
    type: ss
    server: 1.2.3.4
    port: 8388
    cipher: chacha20-ietf-poly1305
    password: "STRONG-PASSWORD"
```

Then `setup && restart`. Your server appears inside select groups
(e.g. task3-manual): `./proxbox-cli switch task3-manual my-server-a`

> Building your own server? On the destination box: `sudo apt install
> shadowsocks-libev` with `/etc/shadowsocks-libev/config.json` using a secure
> method such as `chacha20-ietf-poly1305`.

## Step 8 — troubleshooting

| Problem | Fix |
|---|---|
| 403 downloading the subscription | do not remove the browser `user_agent`; or put `mirror_url` in place of `url` |
| every node times out | your server IP is likely blocked by public nodes; change the `filter` |
| a port is not listening | `tail -50 logs/mihomo.log` + check YAML and duplicate ports |
| proxychains prints nothing | temporarily remove `quiet_mode` in `templates/proxychains.conf.tmpl`, then `setup && restart` |
| `proxychains4` says "config not found" in another directory | `./proxbox-cli shims` (or `./install.sh --shims-only`) |
| `proxychains4` still runs the apt binary | `hash -r` or open a new shell; `command -v proxychains4` must be `/usr/local/bin` or `~/.local/bin` |
| `ms n/a` in `configs` | mihomo is stopped or the node has no health history: `./proxbox-cli start` then `./proxbox-cli configs --refresh` |
| `update.sh` refuses to pull | commit local changes, or run `./update.sh --stash` |
| a layer stays closed in `layers` | start its local service (`apt install tor`, dnstt-client/slipstream, xray/v2ray) or set `enabled: false` |
| install/run without internet | `./install.sh --offline` and `./proxbox-cli setup --offline`; needs `bin/mihomo`, `./venv`, `seeds/providers/` |
| systemd service issues | `journalctl -u proxbox -e` |
| dead servers hidden in the dashboard | intended default; tick **Show dead servers** or use `/api/servers?include_dead=1` |
| discovery source fails | previous applied entries are kept; run `./proxbox-cli discover --status` or `--json` to inspect source errors |

## Step 9 — complete removal (if ever needed)

```bash
./uninstall.sh                # stops the service + deletes the whole folder (asks first)
./uninstall.sh --yes          # no prompt
./uninstall.sh --shims-only   # only remove the global commands/symlinks
```

The uninstaller also removes the global shims, `~/proxbox` + `~/proxybox`
symlinks and the PATH block it added.

---

## Cheat sheet

```
./install.sh --no-start | --no-systemd | --no-global | --force-download   ← install
./install.sh --update | --refresh | --check-update | --shims-only          ← update
./update.sh [--check|--stash]                                              ← self-update
./proxbox-cli  setup|start|stop|restart|status|configs|list|switch|pick|update|upgrade|shims|test|run|sources|doctor|where
./proxbox-cli  prune|discover|protocols|layers|selftest|web
proxychains4 -f runtime/proxychains/<task>.conf <command>   ← final usage (any directory)
px <task|port|index> <command>   |   sx <task|port|index> <command>
```

**Security reminder:** Shadowmere nodes are public — never send sensitive
credentials, banking or private logins through them. For that, add your own
dedicated server under `static_proxies`.
