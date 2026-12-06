#!/usr/bin/env bash
# Convenience wrappers around ./proxbox-cli (kept for quick shell habits)
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
exec "$ROOT/proxbox-cli" "${0##*/}" "$@"
