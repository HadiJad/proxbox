#!/usr/bin/env bash
# =============================================================================
#  ProxBox uninstaller
#
#  1. removes the global commands / compatibility symlinks and the PATH block
#     (proxychains4, px, sx, proxbox, proxbox-update, proxbox-web, opx, ~/proxbox, ~/proxybox)
#  2. stops and disables the systemd unit (if installed)
#  3. stops any background mihomo process
#  4. deletes the whole project folder (venv, runtime, configs, binary)
#
#  apt package `proxychains4` is intentionally KEPT (harmless system tool).
#  Purge it yourself with:  sudo apt purge proxychains4
#
#  Usage: ./uninstall.sh [--yes]
#         ./uninstall.sh --shims-only   (only remove global commands)
# =============================================================================
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ASSUME_YES=0
SHIMS_ONLY=0
for arg in "$@"; do
  case "$arg" in
    --yes|-y) ASSUME_YES=1 ;;
    --shims-only) SHIMS_ONLY=1 ;;
    *) echo "unknown flag: $arg (usage: ./uninstall.sh [--yes] [--shims-only])" >&2; exit 2 ;;
  esac
done

ok(){ printf '\033[92m[OK]\033[0m %s\n' "$1"; }
inf(){ printf '\033[2m[--]\033[0m %s\n' "$1"; }
warn(){ printf '\033[93m[!!]\033[0m %s\n' "$1"; }

SUDO=""
if [ "$(id -u)" -eq 0 ]; then SUDO=""
elif command -v sudo >/dev/null 2>&1; then SUDO="sudo"; fi

remove_shims() {
  local bindir name link target backup
  local home_dir="$HOME"
  if [ "$(id -u)" -eq 0 ] && [ -n "${SUDO_USER:-}" ]; then
    home_dir="$(getent passwd "$SUDO_USER" 2>/dev/null | cut -d: -f6)"
    [ -n "$home_dir" ] || home_dir="$HOME"
  fi
  for bindir in "/usr/local/bin" "$home_dir/.local/bin"; do
    for name in proxychains4 px sx proxbox proxbox-update proxbox-web opx; do
      link="$bindir/$name"
      [ -L "$link" ] || continue
      target="$(readlink -f "$link" 2>/dev/null || true)"
      case "$target" in
        "$ROOT"/*)
          rm -f "$link" 2>/dev/null || $SUDO rm -f "$link" 2>/dev/null || true
          ok "removed global command: $link"
          backup="$link.proxbox-backup"
          if [ -e "$backup" ]; then
            mv -f "$backup" "$link" 2>/dev/null || $SUDO mv -f "$backup" "$link" 2>/dev/null || true
            warn "restored previous $link from backup"
          fi
          ;;
      esac
    done
  done

  for name in proxbox proxybox; do
    link="$home_dir/$name"
    if [ -L "$link" ] && [ "$(readlink -f "$link" 2>/dev/null || true)" = "$(readlink -f "$ROOT" 2>/dev/null || echo "$ROOT")" ]; then
      rm -f "$link" 2>/dev/null || true
      ok "removed compatibility symlink: $link"
    fi
  done

  local file tmp
  for file in "$home_dir/.profile" "$home_dir/.bashrc" "$home_dir/.zshrc"; do
    [ -f "$file" ] || continue
    if grep -q '# >>> proxbox shims >>>' "$file" 2>/dev/null; then
      tmp="$(mktemp)"
      awk '
        /# >>> proxbox shims >>>/ { skip=1; next }
        /# <<< proxbox shims <<</ { skip=0; next }
        !skip
      ' "$file" > "$tmp" && mv "$tmp" "$file"
      ok "removed ~/.local/bin PATH block from $file"
    fi
  done
}

remove_shims
if [ "$SHIMS_ONLY" -eq 1 ]; then
  ok "global ProxBox commands removed (project files untouched)"
  exit 0
fi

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
