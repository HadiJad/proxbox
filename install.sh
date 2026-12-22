#!/usr/bin/env bash
# =============================================================================
#  ProxBox installer / refresher — Ubuntu Server / Debian (command-line only)
#
#  What it does:
#    1. verifies the bundled mihomo binary (sha256 + run test)
#       (downloads it automatically if missing / arch mismatch)
#    2. creates an ISOLATED python venv inside ./venv and installs
#       the project's python dependencies there (nothing system-wide)
#    3. generates runtime configs from settings.yaml
#       (runtime/config.yaml + runtime/proxychains/<task>.conf)
#    4. installs proxychains4 via apt if missing (system package)
#    5. installs GLOBAL commands: proxychains4, px, sx, proxbox, proxbox-update,
#       proxbox-web (Django dashboard with live protocols + discovery)
#       (into /usr/local/bin with sudo, else ~/.local/bin) and creates
#       ~/proxbox + ~/proxybox compatibility symlinks. This is what makes
#       `proxychains4 -f runtime/proxychains/task1-eu.conf ...` work from any
#       directory on the server.
#    6. if run as root/sudo: installs and starts the systemd unit
#       (skip with --no-systemd)
#    7. starts mihomo, runs a smoke test + doctor, and prints status,
#       free discovery and monitoring tips
#
#  Usage:
#      ./install.sh                 # full install (auto-start + systemd if root)
#      ./install.sh --update        # self-update: git pull + refresh + restart
#      ./install.sh --check-update  # only report if a newer commit exists
#      ./install.sh --refresh       # rebuild the current checkout (no git pull)
#      ./install.sh --no-systemd    # do not install the systemd unit
#      ./install.sh --no-start      # install everything but do not start
#      ./install.sh --no-autoupdate # do not install the refresh cron job
#      ./install.sh --no-global     # do not install global commands
#      ./install.sh --shims-only    # only (re)install the global commands
#      ./install.sh --offline       # no network: seeds/providers + cached venv
#      ./install.sh --force-download# re-download the mihomo binary
#
#  Updating later:  ./update.sh   |   ./install.sh --update   |   proxbox upgrade
#
#  Isolation promise: the project only touches its own folder, plus the
#  explicitly requested global commands/symlinks and, optionally, the apt
#  package `proxychains4` and /etc/systemd/system/proxbox.service. Uninstall
#  with ./uninstall.sh (it removes the global commands too).
# =============================================================================
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

# ---------------------------------------------------------------- script modes
# Fresh checkouts (e.g. from a Windows filesystem or an archive without modes)
# may lose the executable bit; keep the wrappers callable either way.
chmod +x "$ROOT/proxbox-cli" "$ROOT/update.sh" "$ROOT/web.sh" "$ROOT/opx.sh" \
  "$ROOT/start.sh" "$ROOT/status.sh" "$ROOT/stop.sh" "$ROOT/uninstall.sh" \
  "$ROOT/aliases.sh" 2>/dev/null || true

# ---------------------------------------------------------------- flags
NO_START=0
NO_SYSTEMD=0
FORCE_DOWNLOAD=0
NO_AUTOUPDATE=0
NO_GLOBAL=0
REFRESH=0
SHIMS_ONLY=0
CHECK_UPDATE=0
OFFLINE=0
UPDATE_REQUESTED=0
UPDATE_ARGS=()
RAW_ARGS=("$@")
for arg in "${RAW_ARGS[@]}"; do
  case "$arg" in
    --update|--upgrade) UPDATE_REQUESTED=1 ;;
    *) UPDATE_ARGS+=("$arg") ;;
  esac
done
if [ "$UPDATE_REQUESTED" -eq 1 ]; then
  printf '\033[2m[--]\033[0m delegating to the ProxBox self-updater ...\n'
  exec "$ROOT/update.sh" "${UPDATE_ARGS[@]}"
fi
for arg in "${RAW_ARGS[@]}"; do
  case "$arg" in
    --no-start) NO_START=1 ;;
    --no-systemd) NO_SYSTEMD=1 ;;
    --no-autoupdate) NO_AUTOUPDATE=1 ;;
    --no-global) NO_GLOBAL=1 ;;
    --refresh) REFRESH=1 ;;
    --shims-only) SHIMS_ONLY=1 ;;
    --offline) OFFLINE=1 ;;
    --check-update) CHECK_UPDATE=1 ;;
    --force-download) FORCE_DOWNLOAD=1 ;;
    -h|--help) sed -n '/^#  Usage:/,/^#  Isolation/p' "$0" | sed 's/^#//'; exit 0 ;;
    *) echo "unknown flag: $arg (see ./install.sh --help)" >&2; exit 2 ;;
  esac
done

ok()  { printf '\033[92m[OK]\033[0m %s\n' "$1"; }
inf() { printf '\033[2m[--]\033[0m %s\n' "$1"; }
warn(){ printf '\033[93m[!!]\033[0m %s\n' "$1"; }
die() { printf '\033[91m[XX]\033[0m %s\n' "$1" >&2; exit 1; }

# ---------------------------------------------------------------- sudo helper
SUDO=""
if [ "$(id -u)" -eq 0 ]; then
  SUDO=""
elif command -v sudo >/dev/null 2>&1; then
  SUDO="sudo"
else
  warn "no root/sudo available — apt steps and systemd unit will be skipped"
fi

apt_install() {
  # best-effort apt install (skipped gracefully when no sudo)
  if [ -z "$SUDO" ] && [ "$(id -u)" -ne 0 ]; then
    warn "cannot run apt without sudo — skipping: $*"
    return 1
  fi
  $SUDO apt-get update -qq >/dev/null 2>&1 || true
  $SUDO apt-get install -y -qq "$@" >/dev/null 2>&1 || { warn "apt install failed: $*"; return 1; }
  ok "apt installed: $*"
}

# ---------------------------------------------------------------- global shims
# Makes `proxychains4 -f runtime/proxychains/task1-eu.conf ...`, `px`, `sx`
# and `proxbox` work from ANY directory on this server.
ensure_path_block() {
  local file="$1"
  [ -f "$file" ] || touch "$file" 2>/dev/null || return 0
  if ! grep -q '# >>> proxbox shims >>>' "$file" 2>/dev/null; then
    {
      echo ''
      echo '# >>> proxbox shims >>>'
      echo 'case ":$PATH:" in'
      echo '  *":$HOME/.local/bin:"*) ;;'
      echo '  *) export PATH="$HOME/.local/bin:$PATH" ;;'
      echo 'esac'
      echo '# <<< proxbox shims <<<'
    } >> "$file"
    ok "added ~/.local/bin to PATH in $file"
  fi
}

install_global_shims() {
  if [ "${NO_GLOBAL:-0}" -eq 1 ]; then
    inf "--no-global given — skipping global commands (proxychains4/px/sx/proxbox)"
    return 0
  fi

  # When the installer runs via `sudo ./install.sh`, $HOME is root's home but
  # the compatibility symlinks belong to the invoking user.
  local home_dir="$HOME"
  if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
    home_dir="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
    [ -n "$home_dir" ] || home_dir="$HOME"
  fi

  local bindir
  if [ "$(id -u)" -eq 0 ]; then
    bindir="/usr/local/bin"
  elif [ -n "$SUDO" ] && { [ -t 0 ] || $SUDO -n true >/dev/null 2>&1; }; then
    # interactive sudo (password prompt) or passwordless sudo
    bindir="/usr/local/bin"
  else
    # no usable sudo (e.g. non-interactive run) -> per-user install
    bindir="$HOME/.local/bin"
  fi
  local bsudo=""
  [ "$bindir" = "/usr/local/bin" ] && bsudo="$SUDO"
  $bsudo mkdir -p "$bindir" 2>/dev/null || mkdir -p "$bindir" 2>/dev/null \
    || { warn "cannot create $bindir — global commands skipped"; return 0; }

  # name:source-file (source is relative to the project root)
  local pair name src target
  for pair in \
      "proxychains4:proxychains4" \
      "px:px" \
      "sx:sx" \
      "proxbox:proxbox-cli" \
      "proxbox-update:update.sh" \
      "proxbox-web:web.sh" \
      "opx:opx.sh"; do
    name="${pair%%:*}"
    src="${pair#*:}"
    [ -f "$ROOT/$src" ] || continue
    target="$bindir/$name"
    # never silently destroy a real binary that already lives here
    if [ -e "$target" ] && [ ! -L "$target" ]; then
      $bsudo mv -f "$target" "$target.proxbox-backup" 2>/dev/null \
        && warn "backed up existing $target to $target.proxbox-backup" \
        || { warn "cannot replace $target — global command '$name' skipped"; continue; }
    fi
    if $bsudo ln -sf "$ROOT/$src" "$target" 2>/dev/null; then
      :
    else
      warn "could not link $target (permission?)"
    fi
  done
  ok "global commands installed in $bindir: proxychains4 px sx proxbox proxbox-update proxbox-web opx"

  # Compatibility aliases requested by users: ~/proxbox and ~/proxybox.
  local link
  for name in proxbox proxybox; do
    link="$home_dir/$name"
    if [ "$(readlink -f "$ROOT" 2>/dev/null)" != "$(readlink -f "$link" 2>/dev/null || echo "$link")" ] \
       && [ ! -e "$link" ] && [ ! -L "$link" ]; then
      if ln -s "$ROOT" "$link" 2>/dev/null; then
        ok "created compatibility symlink: $link -> $ROOT"
      fi
    fi
  done

  # No system-wide PATH change was possible -> make ~/.local/bin visible to
  # new login/interactive shells. This is the only file outside the project
  # touched by the shims, and uninstall.sh removes the marked block again.
  if [ "$bindir" = "$HOME/.local/bin" ]; then
    ensure_path_block "$home_dir/.profile"
    ensure_path_block "$home_dir/.bashrc"
    [ -f "$home_dir/.zshrc" ] && ensure_path_block "$home_dir/.zshrc"
    case ":$PATH:" in
      *":$HOME/.local/bin:"*) ;;
      *) warn "open a new shell (or: export PATH=\"\$HOME/.local/bin:\$PATH\") so 'proxychains4' resolves to ProxBox" ;;
    esac
  fi
}

if [ "$SHIMS_ONLY" -eq 1 ]; then
  install_global_shims
  exit 0
fi
if [ "$CHECK_UPDATE" -eq 1 ]; then
  exec "$ROOT/update.sh" --check
fi

# ---------------------------------------------------------------- 0. checks
[ "$(uname -s)" = "Linux" ] || die "this installer targets Linux (Ubuntu/Debian)"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64|amd64)        MARCH="amd64" ;;
  aarch64|arm64)       MARCH="arm64" ;;
  armv8l|armv7l|armv7|armhf) MARCH="armv7" ;;
  armv6l|armv6)        MARCH="armv6" ;;
  armv5l|armv5)        MARCH="armv5" ;;
  i386|i486|i586|i686|x86) MARCH="386" ;;
  riscv64)             MARCH="riscv64" ;;
  ppc64le)             MARCH="ppc64le" ;;
  s390x)               MARCH="s390x" ;;
  loongarch64|loong64) MARCH="loong64-abi2" ;;
  mips64el|mips64le)   MARCH="mips64le" ;;
  mips64)              MARCH="mips64" ;;
  *) die "unsupported architecture: $ARCH" ;;
esac
command -v python3 >/dev/null 2>&1 || die "python3 not found — install it first: apt install python3"
command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || die "curl or wget required"
inf "host: $(uname -s) $ARCH | python3: $(python3 --version 2>&1 | awk '{print $2}')"
if [ "$OFFLINE" -eq 1 ]; then
  warn "offline mode: no downloads / apt / pip network; seeds/providers/ and ./venv are used"
fi

fetch() { # fetch <url> <outfile>
  local url="$1" out="$2" attempt
  for attempt in 1 2 3; do
    if command -v curl >/dev/null 2>&1; then
      curl -fsSL -m 300 -o "$out" "$url" && return 0
    fi
    if command -v wget >/dev/null 2>&1; then
      wget -q -T 60 -O "$out" "$url" && return 0
    fi
    rm -f "$out"
    sleep 2
  done
  return 1
}

# ---------------------------------------------------------------- 1. mihomo binary
BIN="$ROOT/bin/mihomo"
BIN_OK=0
if [ "$FORCE_DOWNLOAD" -eq 0 ] && [ -x "$BIN" ]; then
  if [ -f "$ROOT/bin/mihomo.sha256" ] && command -v sha256sum >/dev/null 2>&1; then
    EXPECTED="$(awk '{print $1}' "$ROOT/bin/mihomo.sha256" | tr -d '\r\n')"
    ACTUAL="$(sha256sum "$BIN" | awk '{print $1}')"
    if [ -n "$EXPECTED" ] && [ "$EXPECTED" = "$ACTUAL" ]; then
      ok "bundled mihomo binary sha256 verified"
    else
      warn "bundled binary sha256 mismatch — re-downloading"
      FORCE_DOWNLOAD=1
    fi
  fi
  if [ "$FORCE_DOWNLOAD" -eq 0 ]; then
    if "$BIN" -v >/dev/null 2>&1; then
      ok "mihomo binary runs: $("$BIN" -v 2>/dev/null | head -n1)"
      BIN_OK=1
    else
      warn "bundled binary cannot run on $ARCH — trying to download $MARCH build"
    fi
  fi
fi

if [ "$BIN_OK" -ne 1 ]; then
  if [ "$OFFLINE" -eq 1 ]; then
    die "bundled mihomo binary is missing/unusable and --offline forbids downloading it — copy bin/mihomo manually"
  fi
  mkdir -p "$ROOT/bin" || die "cannot create $ROOT/bin"
  inf "downloading latest mihomo for $MARCH ($ARCH) ..."
  VER="$(curl -fsSL -m 30 https://api.github.com/repos/MetaCubeX/mihomo/releases/latest 2>/dev/null \
        | sed -n 's/.*"tag_name"[[:space:]]*:[[:space:]]*"\([^"]*\)".*/\1/p' | head -n1 || true)"
  [ -n "$VER" ] || VER="$(curl -fsSI -m 30 https://github.com/MetaCubeX/mihomo/releases/latest 2>/dev/null \
        | awk -F/ 'tolower($1) ~ /^location:/ {gsub(/\r/, "", $NF); print $NF; exit}')"
  [ -n "$VER" ] || die "cannot detect latest mihomo version — download manually from https://github.com/MetaCubeX/mihomo/releases and put it in bin/mihomo"
  TMP="$ROOT/bin/.mihomo-download-$$.gz"
  fetch "https://github.com/MetaCubeX/mihomo/releases/download/${VER}/mihomo-linux-${MARCH}-${VER}.gz" "$TMP" \
    || { rm -f "$TMP"; die "download failed — get mihomo-linux-${MARCH}-${VER}.gz manually into bin/"; }
  if ! gunzip -cf "$TMP" > "$BIN.new" 2>/dev/null; then
    rm -f "$TMP" "$BIN.new"
    die "downloaded archive is invalid — get mihomo-linux-${MARCH}-${VER}.gz manually into bin/"
  fi
  rm -f "$TMP"
  chmod +x "$BIN.new"
  if ! "$BIN.new" -v >/dev/null 2>&1; then
    rm -f "$BIN.new"
    die "downloaded $MARCH binary does not run on this machine"
  fi
  mv -f "$BIN.new" "$BIN"
  if command -v sha256sum >/dev/null 2>&1; then
    sha256sum "$BIN" | awk '{print $1}' > "$ROOT/bin/mihomo.sha256"
  fi
  ok "mihomo $VER ($MARCH) installed to bin/mihomo"
fi

# ---------------------------------------------------------------- 2. isolated venv
if [ "$OFFLINE" -eq 1 ]; then
  if [ -x "$ROOT/venv/bin/python" ] && "$ROOT/venv/bin/python" -c 'import yaml' >/dev/null 2>&1; then
    ok "offline: using existing ./venv (python + PyYAML already installed)"
  else
    die "offline install needs a prepared ./venv with PyYAML — create it once online, or run without --offline"
  fi
else
  PYVER_PKG="$(python3 -c 'import sys; print("python%d.%d-venv" % sys.version_info[:2])' 2>/dev/null || true)"
  [ -n "$PYVER_PKG" ] || PYVER_PKG="python3-venv"
  if ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
    if [ -z "$SUDO" ] && [ "$(id -u)" -ne 0 ]; then
      die "$PYVER_PKG is required — run: sudo apt install $PYVER_PKG"
    fi
    inf "python3-venv/ensurepip missing — installing $PYVER_PKG via apt"
    apt_install "$PYVER_PKG" || apt_install python3-venv || true
    if ! python3 -c 'import venv, ensurepip' >/dev/null 2>&1; then
      die "venv creation failed — install it manually with: sudo apt install $PYVER_PKG"
    fi
  fi
  if [ ! -x "$ROOT/venv/bin/python" ] || [ ! -x "$ROOT/venv/bin/pip" ]; then
    if [ -e "$ROOT/venv" ]; then
      inf "removing incomplete ./venv"
      rm -rf "$ROOT/venv"
    fi
    inf "creating isolated virtual environment at ./venv"
    if ! python3 -m venv "$ROOT/venv"; then
      rm -rf "$ROOT/venv"
      die "venv creation failed — install it manually with: sudo apt install $PYVER_PKG"
    fi
  fi
  inf "installing python dependencies inside ./venv (isolated, no system site-packages)"
  "$ROOT/venv/bin/pip" install --upgrade pip -q >/dev/null 2>&1 || true
  "$ROOT/venv/bin/pip" install -q -r "$ROOT/requirements.txt" \
    || die "pip install failed — check internet access and requirements.txt"
  ok "venv ready: ./venv (python $($ROOT/venv/bin/python --version 2>&1 | awk '{print $2}'))"
fi

# ---------------------------------------------------------------- 3. proxychains4
if ! command -v proxychains4 >/dev/null 2>&1; then
  if [ "$OFFLINE" -eq 1 ]; then
    warn "proxychains4 missing and --offline forbids apt; install it once online (apt install proxychains4)"
  else
    inf "proxychains4 not found — installing via apt"
    apt_install proxychains4 || warn "proxychains4 missing; 'proxbox-cli run' needs it (apt install proxychains4)"
  fi
else
  ok "proxychains4 found: $(command -v proxychains4)"
fi

# ---------------------------------------------------------------- 4. generate configs
if [ "$OFFLINE" -eq 1 ]; then
  inf "offline: generating runtime configuration from cached/seed providers"
  "$ROOT/proxbox-cli" setup --offline || die "offline config generation failed (are seeds/providers/*.yaml present?)"
else
  inf "generating runtime configuration from settings.yaml"
  "$ROOT/proxbox-cli" setup || die "config generation failed"
fi
ok "runtime/config.yaml + runtime/proxychains/<task>.conf generated"

# ---------------------------------------------------------------- 4c. global commands
install_global_shims

# ---------------------------------------------------------------- 4b. auto-update
if [ "$OFFLINE" -eq 1 ]; then
  inf "--offline given — skipping the automatic refresh cron job"
elif [ "$NO_AUTOUPDATE" -eq 1 ]; then
  inf "--no-autoupdate given — skipping automatic refresh cron job"
elif command -v crontab >/dev/null 2>&1; then
  "$ROOT/proxbox-cli" autoupdate --install || warn "could not install autoupdate cron job"
else
  warn "crontab not found — automatic refresh disabled (use ./proxbox-cli update manually)"
fi

# ---------------------------------------------------------------- 5. systemd unit
if [ "$NO_SYSTEMD" -eq 1 ]; then
  inf "--no-systemd given — skipping systemd unit"
elif [ -n "$SUDO" ] || [ "$(id -u)" -eq 0 ]; then
  if command -v systemctl >/dev/null 2>&1; then
    SVC_USER="${SUDO_USER:-$(id -un)}"
    sed -e "s|\${SERVICE_USER}|$SVC_USER|g" \
        -e "s|\${PROJECT_DIR}|$ROOT|g" \
        -e "s|\${MIHOMO_BIN}|$ROOT/bin/mihomo|g" \
        -e "s|\${RUNTIME_DIR}|$ROOT/runtime|g" \
        "$ROOT/templates/proxbox.service.tmpl" > "$ROOT/runtime/proxbox.service"
    $SUDO cp "$ROOT/runtime/proxbox.service" /etc/systemd/system/proxbox.service
    $SUDO systemctl daemon-reload
    $SUDO systemctl enable proxbox.service >/dev/null 2>&1 || true
    ok "systemd unit installed and enabled: /etc/systemd/system/proxbox.service (User=$SVC_USER)"
  else
    inf "systemd not available — running in background mode only"
  fi
else
  inf "not root — skipping systemd unit (use ./start.sh or run 'sudo ./install.sh' to enable auto-start on boot)"
fi

# ---------------------------------------------------------------- 6. start + smoke test
if [ "$NO_START" -eq 0 ]; then
  inf "starting mihomo ..."
  if command -v systemctl >/dev/null 2>&1 && [ -f /etc/systemd/system/proxbox.service ]; then
    $SUDO systemctl restart proxbox || "$ROOT/proxbox-cli" start || die "failed to start service"
  else
    "$ROOT/proxbox-cli" start || die "failed to start mihomo (see logs/mihomo.log)"
  fi

  inf "waiting for subscription download and first health checks (up to ~25s) ..."
  sleep 25

  inf "smoke test — exit IPs per task:"
  "$ROOT/proxbox-cli" test || warn "smoke test incomplete — free nodes can be slow, try again in a minute"
  echo
  inf "status summary:"
  "$ROOT/proxbox-cli" status 2>/dev/null | head -n 10 || true
  echo
  "$ROOT/proxbox-cli" doctor || true
fi

# ---------------------------------------------------------------- summary
if [ "$REFRESH" -eq 1 ]; then
  TITLE="Update / refresh complete"
else
  TITLE="Installation complete"
fi
cat <<SUMMARY

======================================================================
  ${TITLE} (ProxBox v1.1.0)
======================================================================
  Use from ANY directory (global commands):

    proxychains4 -f runtime/proxychains/task1-eu.conf curl https://api.ipify.org
    proxychains4 -f task1-eu.conf curl https://api.ipify.org
    proxychains4 --task task1-eu curl https://api.ipify.org
    ~/proxybox/proxychains4 -f runtime/proxychains/task1-eu.conf curl ...
    proxychains4 --help-tasks

  Generated shortcuts (tasks 1081+, protocols 1101+):

    px 1 curl https://api.ipify.org         # proxychains4, task 1
    sx 2 curl https://api.ipify.org         # SOCKS5 env,     task 2
    px 13 ...                               # rotating IPs (load-balance)
    source ./aliases.sh && px1 curl ...     # shell functions
    px -l                                   # tasks + current node + ms
    ./proxbox-cli run task3-manual -- curl https://api.ipify.org

  Web dashboard (Django):
    ./proxbox-cli web                 # http://SERVER_IP:8009/
    ./web.sh                          # same (global: proxbox-web)
    # all protocols + ms (fastest first), dead servers hidden by default
    # opt-in "show dead servers" filter or ?include_dead=1 on /api/servers
    # refresh-all / refresh-protocol / discover-free controls
    # APIs: /api/servers, /api/refresh, /api/discovery, /healthz

  Free discovery:
    ./proxbox-cli discover --status   # configured Shadowsocks/V2Ray sources
    ./proxbox-cli discover --apply    # fetch free SS/V2Ray, probe <=650ms, save
    ./proxbox-cli status              # service, ports + discovery
    curl --socks5-hostname 127.0.0.1:2081 https://api.ipify.org

  Free protocols + layers:
    ./proxbox-cli protocols          # ss/vmess/vless/trojan/hysteria2/tuic/
                                     # anytls/privoxy/burp/quic/pac/http/... + ms
    ./proxbox-cli protocols --test   # refresh health + ranking with ms
    ./proxbox-cli layers             # Tor/DNS/V2Ray: port status + ms
    ./proxbox-cli selftest           # full selftest of sources/protocols/layers/configs
    ./proxbox-cli configs            # all configs + current node + ms
    # Tor: sudo apt install tor  |  V2Ray/DNS: local SOCKS on the configured port
    # chain all configs through a layer: chain_layers: [tor] in settings.yaml

  Offline install (no internet):
    ./install.sh --offline           # seeds/providers/ + ./venv
    ./proxbox-cli setup --offline    # rebuild configs only from cache/seed
    ./proxbox-cli seed --export --limit 80   # save the current cache into seeds/
    ./proxbox-cli seed --restore     # restore seed into runtime/providers/

  Configs + latency (ms):
    ./proxbox-cli configs            # all configs + current node + ms
    ./proxbox-cli configs --refresh  # retest and show fresh ms
    ./proxbox-cli status             # ports + node + ms
    ./proxbox-cli list               # groups + node + ms
    ./proxbox-cli sources            # sources + fastest node per source + ms
    ./proxbox-cli test               # exit IP + round-trip time (ms)
    ./proxbox-cli fastest            # full ranking, lowest ms first
    px -l   |   sx -l                # table from runtime/configs.tsv

  Management:
    ./proxbox-cli status | list | test | doctor | update | sources
    ./proxbox-cli list -v            # show all nodes
    ./proxbox-cli fastest --best-all # fastest node for every select config
    ./proxbox-cli maintain           # automatically replace dead/slow servers
    ./proxbox-cli pick               # auto-pick the fastest alive node
    ./proxbox-cli switch task3-manual "NODE-NAME"

  Update ProxBox later (settings.yaml preserved):
    ./update.sh                      # git pull + reinstall + restart
    ./update.sh --check              # report only (exit 2 = update available)
    ./install.sh --update            # same update from inside the installer
    ./install.sh --refresh           # rebuild this version (no git pull)
    ./proxbox-cli upgrade --check    # check the version
    proxbox upgrade                  # global shim

  Docs:
    README.fa.md   (Persian — complete)
    README.en.md   (English)
    docs/PROJECT.fa.md  /  docs/PROJECT.en.md      (full reference)
    docs/TUTORIAL.fa.md  /  docs/TUTORIAL.en.md    (step-by-step tutorial)
======================================================================
SUMMARY
