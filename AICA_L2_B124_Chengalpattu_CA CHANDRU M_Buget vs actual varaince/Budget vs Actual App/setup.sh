#!/usr/bin/env bash
# One-command setup for Linux/macOS: finds Python 3.11+, then runs setup.py (creates .venv, installs pinned requirements).
set -euo pipefail
cd "$(dirname "$0")"
for c in python3.13 python3.12 python3.11 python3 python; do
  if command -v "$c" >/dev/null 2>&1 && "$c" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)'; then
    exec "$c" setup.py "$@"
  fi
done
echo "ERROR: Python 3.11 or newer was not found. Install it (e.g. from python.org or your package manager) and re-run." >&2
exit 1
