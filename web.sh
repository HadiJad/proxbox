#!/usr/bin/env bash
# ProxBox web dashboard wrapper — runs the Django dashboard inside the
# project's isolated venv.  Default: http://0.0.0.0:8009/
#
#   ./web.sh                 start on web.host:web.port from settings.yaml
#   ./web.sh --port 9000     override the TCP port (1-65535)
#   ./web.sh --host 127.0.0.1
set -euo pipefail

SELF="$(readlink -f "${BASH_SOURCE[0]}" 2>/dev/null || echo "${BASH_SOURCE[0]}")"
ROOT="$(cd "$(dirname "$SELF")" && pwd)"
cd "$ROOT"
exec "$ROOT/proxbox-cli" web "$@"
