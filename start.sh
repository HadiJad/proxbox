#!/usr/bin/env bash
# Convenience wrappers around ./proxbox-cli (kept for quick shell habits)
set -euo pipefail
SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"
exec "$ROOT/proxbox-cli" "${0##*/}" "$@"
