#!/usr/bin/env bash
# =============================================================================
#  ProxBox shell helpers — source this file once per shell:
#
#      source ./aliases.sh
#
#  It defines:
#      px1 .. pxN   → run a command through proxychains4 (task N)
#      sx1 .. sxN   → run a command through the task's SOCKS5 port
#      px <task>    → generic proxychains runner
#      sx <task>    → generic SOCKS runner
#      pxip [N]     → print the exit IP of task N
#  and puts ./bin/aliases and the project root on PATH.
#
#  Nothing is written to ~/.bashrc; it is local to the current shell.
# =============================================================================

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
if [ ! -f "$ROOT/runtime/aliases.sh" ]; then
  echo "[XX] runtime/aliases.sh missing — run: ./proxbox-cli setup" >&2
  return 1 2>/dev/null || exit 1
fi
# shellcheck source=/dev/null
source "$ROOT/runtime/aliases.sh"

echo "[OK] ProxBox helpers loaded — px1..px15 / sx1..sx15 / px / sx"
