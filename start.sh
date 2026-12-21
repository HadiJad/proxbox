#!/usr/bin/env bash
# Convenience wrapper: ./start.sh == ./proxbox-cli start
# Starts mihomo (systemd when installed, otherwise background).
set -euo pipefail
SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"
exec "$ROOT/proxbox-cli" start "$@"
