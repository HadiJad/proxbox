#!/usr/bin/env bash
# Convenience wrapper: ./stop.sh == ./proxbox-cli stop
# Stops mihomo.
set -euo pipefail
SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"
exec "$ROOT/proxbox-cli" stop "$@"
