#!/usr/bin/env bash
# Convenience wrapper: ./status.sh == ./proxbox-cli status
# Shows service/port status, auto-prune + free discovery summary, and task latency (ms).
set -euo pipefail
SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"
exec "$ROOT/proxbox-cli" status "$@"
