#!/usr/bin/env bash
# ============================================================================
#  opx — run OpenCode through a ProxBox task's proxy port (one-shot, not permanent)
#  اجرای OpenCode از طریق پورت پروکسیِ یک تسک در ProxBox (فقط برای همین یک اجرا)
#
#  Nothing is written to ~/.bashrc or anywhere else. Only THIS single run of
#  opencode is routed through the proxy. Plain "opencode" still uses the
#  server's real IP.  /  هیچ چیز دائمی نمی‌شود؛ فقط همین اجرا از پروکسی می‌رود.
#
#  Usage / نحوه استفاده:
#      opx task1-eu                    # TUI through task1-eu port (:1081)
#      opx task2-fastest               # TUI through task2-fastest port (:1082)
#      opx task3-manual                # TUI through task3-manual port (:1083)
#      opx task2-fastest run "task"    # non-interactive agent task
#
#  The port is read from the SAME proxychains config file that
#      proxychains4 -f runtime/proxychains/<task>.conf <cmd>
#  would use — so opencode always exits from the proxy IP of that task.
#
#  Why env vars instead of LD_PRELOAD? Both work (the opencode binary is
#  dynamically linked, verified), but opencode officially documents
#  HTTP_PROXY/HTTPS_PROXY support, so this method survives any opencode
#  update. See: https://opencode.ai/docs/network
# ============================================================================
set -euo pipefail

TASK="${1:-}"
if [ -z "$TASK" ]; then
    echo "usage: opx <task-name> [opencode args...]"
    echo "tasks: task1-eu | task2-fastest | task3-manual (see: ./proxbox-cli status)"
    exit 1
fi
shift

# ---- locate the ProxBox project / پیدا کردن مسیر پروژه ----
SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
SCRIPT_DIR="$(cd "$(dirname "$SELF")" && pwd)"
PROXBOX_DIR_CANDIDATES=(
    "${PROXBOX_DIR:-}"      # explicit override:  PROXBOX_DIR=/path opx ...
    "$SCRIPT_DIR"           # script placed inside the ProxBox folder
    "$HOME/proxbox"         # common default install location
)
PB_DIR=""
for d in "${PROXBOX_DIR_CANDIDATES[@]}"; do
    if [ -n "$d" ] && [ -d "$d/runtime/proxychains" ]; then
        PB_DIR="$d"
        break
    fi
done
if [ -z "$PB_DIR" ]; then
    echo "[opx] ProxBox project not found. Searched:" >&2
    printf '      - %s\n' "${PROXBOX_DIR_CANDIDATES[@]}" >&2
    echo "[opx] fix: run from inside the ProxBox folder, or set the path:" >&2
    echo "[opx]      PROXBOX_DIR=/path/to/proxbox opx $TASK" >&2
    exit 1
fi

# ---- read the SOCKS port from the task's proxychains config ----
CONF="$PB_DIR/runtime/proxychains/$TASK.conf"
if [ ! -f "$CONF" ]; then
    echo "[opx] config not found: $CONF" >&2
    echo "[opx] available tasks:" >&2
    ls "$PB_DIR/runtime/proxychains/" 2>/dev/null | sed 's/^/      - /; s/\.conf$//' >&2
    echo "[opx] (regenerate with: ./proxbox-cli setup)" >&2
    exit 1
fi
PORT="$(awk '/^socks5[[:space:]]/{print $3; exit}' "$CONF")"
if [ -z "$PORT" ]; then
    echo "[opx] could not parse the socks5 port from: $CONF" >&2
    exit 1
fi

command -v opencode >/dev/null 2>&1 || {
    echo "[opx] opencode binary not found in PATH" >&2
    exit 1
}

# ---- warn if an opencode process is already running ----
# (the TUI may attach to an old, non-proxied server process -> real IP leak)
if pgrep -f "/opencode|opencode tui" >/dev/null 2>&1; then
    echo "[opx] WARNING: an opencode process is already running." >&2
    echo "[opx] Stop it first so this proxied run starts fresh:" >&2
    echo "[opx]   pkill -f opencode   (or exit the old session cleanly)" >&2
fi

echo "[opx] task   : $TASK"
echo "[opx] proxy  : 127.0.0.1:$PORT  (same proxy as: proxychains4 -f $CONF)"
# show the current node + latency (ms) from the shared config snapshot, if present
CONF_SNAPSHOT="$PB_DIR/runtime/configs.tsv"
if [ -f "$CONF_SNAPSHOT" ]; then
    NODE_MS="$(awk -F'\t' -v t="$TASK" '
        !/^#/ && $2==t {
            ms = ($6=="" || $6=="0") ? "-" : $6 "ms"
            printf "%s (%s)", $8, ms
            exit
        }' "$CONF_SNAPSHOT" 2>/dev/null || true)"
    [ -n "$NODE_MS" ] && echo "[opx] current: $NODE_MS"
fi
echo "[opx] check  : curl -s --proxy socks5h://127.0.0.1:$PORT https://api.ipify.org"
echo "[opx] this run only — plain 'opencode' still uses the server IP"

# ---- launch opencode fully through the task's proxy port ----
# HTTP(S)_PROXY cover opencode's own API/model traffic (Bun fetch honours them);
# NO_PROXY keeps opencode's internal localhost connections direct;
# the exported vars are inherited by agent child processes (curl, git, npm...).
exec env \
    HTTP_PROXY="http://127.0.0.1:$PORT" \
    HTTPS_PROXY="http://127.0.0.1:$PORT" \
    http_proxy="http://127.0.0.1:$PORT" \
    https_proxy="http://127.0.0.1:$PORT" \
    ALL_PROXY="socks5h://127.0.0.1:$PORT" \
    all_proxy="socks5h://127.0.0.1:$PORT" \
    NO_PROXY="localhost,127.0.0.1,::1" \
    no_proxy="localhost,127.0.0.1,::1" \
    opencode "$@"
