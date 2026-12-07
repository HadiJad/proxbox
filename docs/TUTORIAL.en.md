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
5. If you ran it with sudo: installed and enabled the systemd unit (auto-start on boot).
6. Started mihomo, downloaded the Shadowmere subscription and ran a smoke test.

If you have not installed yet: `./install.sh` (or `sudo ./install.sh`).

## Step 1 — verify everything is healthy

```bash
./proxbox-cli status
./proxbox-cli doctor
./proxbox-cli test
```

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

> Note: `-f` means "use THIS config". Your system-wide
> `/etc/proxychains4.conf` is never modified.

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
| Replace dead/slow nodes now | `./proxbox-cli maintain` |
| Refresh subscription now | `./proxbox-cli update` |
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
| systemd service issues | `journalctl -u proxbox -e` |

## Step 9 — complete removal (if ever needed)

```bash
./uninstall.sh          # stops the service + deletes the whole folder (asks first)
```

---

## Cheat sheet

```
./install.sh --no-start | --no-systemd | --force-download   ← install
./proxbox-cli  setup|start|stop|restart|status|list|switch|update|test|run|list-sources|doctor|where
proxychains4 -f runtime/proxychains/<task>.conf <command>   ← final usage
```

**Security reminder:** Shadowmere nodes are public — never send sensitive
credentials, banking or private logins through them. For that, add your own
dedicated server under `static_proxies`.
