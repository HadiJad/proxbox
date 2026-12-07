#!/usr/bin/env bash
# =============================================================================
#  ProxBox installer — Ubuntu Server / Debian (command-line only)
#
#  What it does:
#    1. verifies the bundled mihomo binary (sha256 + run test)
#       (downloads it automatically if missing / arch mismatch)
#    2. creates an ISOLATED python venv inside ./venv and installs
#       the project's python dependencies there (nothing system-wide)
#    3. generates runtime configs from settings.yaml
#       (runtime/config.yaml + runtime/proxychains/<task>.conf)
#    4. installs proxychains4 via apt if missing (system package)
#    5. if run as root/sudo: installs and starts the systemd unit
#       (skip with --no-systemd)
#    6. starts mihomo and runs a smoke test + doctor
#
#  Usage:
#      ./install.sh                 # full install (auto-start + systemd if root)
#      ./install.sh --no-systemd    # do not install the systemd unit
#      ./install.sh --no-start      # install everything but do not start
#      ./install.sh --no-autoupdate # do not install the refresh cron job
#      ./install.sh --force-download# re-download the mihomo binary
#
#  Isolation promise: the project only touches its own folder. The only
#  system-level changes are: apt package `proxychains4` (if missing) and,
#  optionally, /etc/systemd/system/proxbox.service.
# =============================================================================
set -euo pipefail

# ---------------------------------------------------------------- flags
NO_START=0
NO_SYSTEMD=0
FORCE_DOWNLOAD=0
NO_AUTOUPDATE=0
for arg in "$@"; do
  case "$arg" in
    --no-start) NO_START=1 ;;
    --no-systemd) NO_SYSTEMD=1 ;;
    --no-autoupdate) NO_AUTOUPDATE=1 ;;
    --force-download) FORCE_DOWNLOAD=1 ;;
    -h|--help) sed -n '/^#  Usage:/,/^#  Isolation/p' "$0" | sed 's/^#//'; exit 0 ;;
    *) echo "unknown flag: $arg (see ./install.sh --help)" >&2; exit 2 ;;
  esac
done

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$ROOT"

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

# ---------------------------------------------------------------- 0. checks
[ "$(uname -s)" = "Linux" ] || die "this installer targets Linux (Ubuntu/Debian)"
ARCH="$(uname -m)"
case "$ARCH" in
  x86_64)  MARCH="amd64" ;;
  aarch64) MARCH="arm64" ;;
  *) die "unsupported architecture: $ARCH (bundle supports amd64/arm64)" ;;
esac
command -v python3 >/dev/null 2>&1 || die "python3 not found — install it first: apt install python3"
command -v curl >/dev/null 2>&1 || command -v wget >/dev/null 2>&1 || die "curl or wget required"
inf "host: $(uname -s) $ARCH | python3: $(python3 --version 2>&1 | awk '{print $2}')"

fetch() { # fetch <url> <outfile>
  if command -v curl >/dev/null 2>&1; then curl -fsSL -m 180 -o "$2" "$1"; else wget -qO "$2" "$1"; fi
}

# ---------------------------------------------------------------- 1. mihomo binary
BIN="$ROOT/bin/mihomo"
BIN_OK=0
HASH_OK=1
if command -v sha256sum >/dev/null 2>&1 && [ -f "$ROOT/bin/mihomo.sha256" ]; then
  (cd "$ROOT/bin" && echo "$(cat mihomo.sha256)  mihomo" | sha256sum -c --status >/dev/null 2>&1) && HASH_OK=0 || HASH_OK=1
fi
if [ "$FORCE_DOWNLOAD" -eq 0 ] && [ "$HASH_OK" -ne 0 ]; then
  warn "bundled binary sha256 mismatch — re-downloading"
  FORCE_DOWNLOAD=1
elif [ "$HASH_OK" -eq 0 ]; then
  ok "bundled mihomo binary sha256 verified"
fi

if [ -x "$BIN" ] && [ "$FORCE_DOWNLOAD" -eq 0 ]; then
  if "$BIN" -v >/dev/null 2>&1; then
    ok "mihomo binary runs: $("$BIN" -v 2>/dev/null | head -n1)"
    BIN_OK=1
  else
    warn "bundled binary cannot run on $ARCH — trying to download $MARCH build"
  fi
fi

if [ "$BIN_OK" -ne 1 ]; then
  inf "downloading latest mihomo for $MARCH ..."
  VER="$(curl -fsSL -m 30 https://api.github.com/repos/MetaCubeX/mihomo/releases/latest 2>/dev/null \
        | grep -m1 -oP '"tag_name":\s*"\K[^"]+' || true)"
  [ -n "$VER" ] || VER="$(curl -fsSI -m 30 https://github.com/MetaCubeX/mihomo/releases/latest 2>/dev/null \
        | grep -i '^location' | sed 's|.*/tag/||' | tr -d '\r\n')"
  [ -n "$VER" ] || die "cannot detect latest mihomo version — download manually from https://github.com/MetaCubeX/mihomo/releases and put it in bin/mihomo"
  TMP="$ROOT/bin/mihomo.gz"
  fetch "https://github.com/MetaCubeX/mihomo/releases/download/${VER}/mihomo-linux-${MARCH}-${VER}.gz" "$TMP" \
    || die "download failed — get mihomo-linux-${MARCH}-${VER}.gz manually into bin/"
  gunzip -cf "$TMP" > "$BIN" && rm -f "$TMP"
  chmod +x "$BIN"
  "$BIN" -v >/dev/null 2>&1 || die "downloaded binary does not run on this machine"
  ok "mihomo $VER installed to bin/mihomo"
fi

# ---------------------------------------------------------------- 2. isolated venv
if ! python3 -m venv --help >/dev/null 2>&1; then
  inf "python3-venv missing — installing via apt"
  apt_install python3-venv python3-pip || die "python3-venv is required (sudo apt install python3-venv)"
fi
if [ ! -x "$ROOT/venv/bin/python" ]; then
  inf "creating isolated virtual environment at ./venv"
  python3 -m venv "$ROOT/venv" || die "venv creation failed (is python3-venv installed?)"
fi
inf "installing python dependencies inside ./venv (isolated, no system site-packages)"
"$ROOT/venv/bin/pip" install --upgrade pip -q >/dev/null 2>&1 || true
"$ROOT/venv/bin/pip" install -q -r "$ROOT/requirements.txt" \
  || die "pip install failed — check internet access and requirements.txt"
ok "venv ready: ./venv (python $($ROOT/venv/bin/python --version 2>&1 | awk '{print $2}'))"

# ---------------------------------------------------------------- 3. proxychains4
if ! command -v proxychains4 >/dev/null 2>&1; then
  inf "proxychains4 not found — installing via apt"
  apt_install proxychains4 || warn "proxychains4 missing; 'proxbox-cli run' needs it (apt install proxychains4)"
else
  ok "proxychains4 found: $(command -v proxychains4)"
fi

# ---------------------------------------------------------------- 4. generate configs
inf "generating runtime configuration from settings.yaml"
"$ROOT/proxbox-cli" setup || die "config generation failed"
ok "runtime/config.yaml + runtime/proxychains/<task>.conf generated"

# ---------------------------------------------------------------- 4b. auto-update
if [ "$NO_AUTOUPDATE" -eq 1 ]; then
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
    SVC_USER="${SUDO_USER:-root}"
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
  "$ROOT/proxbox-cli" doctor || true
fi

# ---------------------------------------------------------------- summary
cat <<'SUMMARY'

======================================================================
  نصب کامل شد — Installation complete (ProxBox v1.0.2)
======================================================================
  نمونه استفاده با proxychains4  |  proxychains4 usage examples:

    proxychains4 -f runtime/proxychains/task1-eu.conf curl https://api.ipify.org
    proxychains4 -f runtime/proxychains/task2-fastest.conf git clone https://github.com/x/y
    ./proxbox-cli run task3-manual -- curl https://api.ipify.org

  میان‌برهای آماده | generated shortcuts (15 tasks, ports 1081-1095 / socks 2081-2095):

    ./px 1 curl https://api.ipify.org       # proxychains4, task 1
    ./sx 2 curl https://api.ipify.org       # SOCKS5 env,     task 2
    ./px 13 ...                             # rotating IPs (load-balance)
    source ./aliases.sh && px1 curl ...     # shell functions + PATH
    ./px -l                                 # list tasks/ports

  مدیریت | management:
    ./proxbox-cli status | list | test | doctor | update | sources
    ./proxbox-cli list -v            # دیدن همه نودها
    ./proxbox-cli fastest            # سریع‌ترین سرورها + ms و انتخاب تعاملی
    ./proxbox-cli fastest --best-all # سریع‌ترین نود برای همه‌ی کانفیگ‌های select
    ./proxbox-cli maintain           # جایگزینی خودکار سرورهای مرده/کند
    ./proxbox-cli pick                # انتخاب خودکار سریع‌ترین نود زنده
    ./proxbox-cli switch task3-manual "NODE-NAME"

  مستندات | docs:
    README.fa.md   (فارسی — کامل)
    README.en.md   (English)
    docs/TUTORIAL.fa.md   (آموزش صفر تا صد)
    docs/TUTORIAL.en.md   (zero-to-hundred tutorial)
======================================================================
SUMMARY
