#!/usr/bin/env bash
# Starts the MCP server from any working directory. Used by .mcp.json (Claude Code).
set -euo pipefail
root="$(cd "$(dirname "$0")/.." && pwd)"
py="$root/.venv/bin/python"
[ -x "$py" ] || py=python3
export PYTHONPATH="$root${PYTHONPATH:+:$PYTHONPATH}"
exec "$py" -m gym.server
