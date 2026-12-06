#!/usr/bin/env bash
# =============================================================================
#  ProxBox uninstaller
#
#  1. stops and disables the systemd unit (if installed)
#  2. stops any background mihomo process
#  3. deletes the whole project folder (venv, runtime, configs, binary)
#
#  apt package `proxychains4` is intentionally KEPT (harmless system tool).
#  Purge it yourself with:  sudo apt purge proxychains4
#
#  Usage: ./uninstall.sh [--yes]
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ASSUME_YES=0
[ "${1:-}" = "--yes" ] && ASSUME_YES=1

ok(){ printf '\033[92m[OK]\033[0m %s\n' "$1"; }
inf(){ printf '\033[2m[--]\033[0m %s\n' "$1"; }
warn(){ printf '\033[93m[!!]\033[0m %s\n' "$1"; }

SUDO=""
if [ "$(id -u)" -eq 0 ]; then SUDO=""
elif command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

# 1. systemd
if [ -f /etc/systemd/system/proxbox.service ]; then
  inf "stopping and removing systemd unit"
  $SUDO systemctl disable --now proxbox.service >/dev/null 2>&1 || true
  $SUDO rm -f /etc/systemd/system/proxbox.service
  $SUDO systemctl daemon-reload >/dev/null 2>&1 || true
  ok "systemd unit removed"
fi

# 2. background process (when unit file was already gone)
if [ -x "$ROOT/proxbox-cli" ] && [ -f "$ROOT/runtime/mihomo.pid" ]; then
  "$ROOT/proxbox-cli" stop >/dev/null 2>&1 || true
  ok "background mihomo stopped"
fi

# 2b. automatic refresh cron job (best effort, current user)
if [ -x "$ROOT/proxbox-cli" ]; then
  "$ROOT/proxbox-cli" autoupdate --remove >/dev/null 2>&1 || true
fi

# 3. remove project
echo
printf 'This deletes EVERYTHING under:\n  %s\n' "$ROOT"
if [ "$ASSUME_YES" -ne 1 ]; then
  read -r -p "Type 'yes' to confirm: " a
  [ "${a:-}" = "yes" ] || { warn "aborted — nothing deleted"; exit 1; }
fi
cd "$ROOT/.." && rm -rf "$ROOT"
ok "project folder deleted"
warn "apt package proxychains4 kept on the system (sudo apt purge proxychains4 to remove)"
