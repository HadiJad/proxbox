#!/usr/bin/env bash
# =============================================================================
#  ProxBox self-updater
#  Automatic ProxBox project updater
#
#  What it does:
#    1. `git fetch` and reports how many commits you are behind
#    2. fast-forwards the checkout (refuses to touch local changes unless
#       --stash is given)
#    3. re-runs the installer in refresh mode: venv deps, runtime configs
#       (providers, protocols, tasks and newly added sources), cron jobs,
#       systemd unit, global commands, restart + doctor
#
#  settings.yaml and runtime/providers/ are preserved. Only generated files
#  are rebuilt. local uncommitted changes block the git pull unless --stash
#  is given — for a local checkout use ./install.sh --refresh instead.
#
#  Usage:
#      ./update.sh                 # update now + reinstall
#      ./update.sh --check         # only report (exit 2 = update available)
#      ./update.sh --stash         # stash local changes, update, restore
#      ./update.sh --no-install    # git pull only, do not reinstall
#      ./update.sh --ref v1.2.0    # fast-forward to a tag/branch/SHA
#      ./update.sh --json          # machine-readable check report
#
#  Equivalent entry points:
#      ./install.sh --update
#      ./install.sh --refresh       (rebuild THIS checkout, no git pull)
#      ./proxbox-cli upgrade
#      proxbox update              (global shim installed by install.sh)
# =============================================================================
set -euo pipefail

SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"

ok()  { printf '\033[92m[OK]\033[0m %s\n' "$1"; }
inf() { printf '\033[2m[--]\033[0m %s\n' "$1"; }
warn(){ printf '\033[93m[!!]\033[0m %s\n' "$1"; }
die() { printf '\033[91m[XX]\033[0m %s\n' "$1" >&2; exit 1; }

if [ ! -d "$ROOT/proxbox" ]; then
  die "ProxBox not found at $ROOT (run this file from inside the project)"
fi

case "${1:-}" in
  -h|--help)
    sed -n '/^#  Usage:/,/^#  Equivalent/p' "$0" | sed 's/^#//'
    exit 0
    ;;
esac

# The Python updater is the source of truth. If the venv is missing (a broken
# or first-time checkout), fall back to a minimal bash git check for --check.
if [ -x "$ROOT/venv/bin/python" ] && [ -x "$ROOT/proxbox-cli" ]; then
  exec "$ROOT/proxbox-cli" upgrade "$@"
fi

CHECK_ONLY=0
for arg in "$@"; do
  [ "$arg" = "--check" ] && CHECK_ONLY=1
done

command -v git >/dev/null 2>&1 || die "git not found — install it: sudo apt install git"
git -C "$ROOT" rev-parse --is-inside-work-tree >/dev/null 2>&1 \
  || die "not a git checkout — download the new release and run ./install.sh there"

if [ "$CHECK_ONLY" -eq 0 ]; then
  die "venv missing — run ./install.sh first (then ./update.sh will work)"
fi

inf "fetching origin ..."
git -C "$ROOT" fetch --all --prune >/dev/null 2>&1 || die "git fetch failed — check internet access"
BRANCH="$(git -C "$ROOT" rev-parse --abbrev-ref HEAD)"
UPSTREAM="$(git -C "$ROOT" rev-parse --abbrev-ref --symbolic-full-name '@{u}' 2>/dev/null || true)"
[ -n "$UPSTREAM" ] || UPSTREAM="origin/$BRANCH"
BEHIND="$(git -C "$ROOT" rev-list --count "HEAD..$UPSTREAM" 2>/dev/null || echo 0)"
CURRENT="$(git -C "$ROOT" rev-parse --short HEAD)"
echo "ProxBox update check"
echo "  root    : $ROOT"
echo "  branch  : $BRANCH -> $UPSTREAM"
echo "  commit  : $CURRENT"
echo "  behind  : $BEHIND commit(s)"
if [ "$BEHIND" -eq 0 ]; then
  ok "already up to date"
  exit 0
fi
warn "update available — run: ./update.sh"
exit 2
