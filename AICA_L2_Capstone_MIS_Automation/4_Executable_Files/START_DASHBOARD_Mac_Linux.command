#!/usr/bin/env bash
# MIS Automation Dashboard - macOS (double-click) / Linux (bash)
cd "$(dirname "$0")" || exit 1
PY=$(command -v python3.13 || command -v python3.12 || command -v python3.11 || command -v python3 || command -v python || true)
if [ -z "$PY" ] || ! "$PY" -c 'import sys; sys.exit(0 if sys.version_info>=(3,9) else 1)'; then
  echo "Python 3.9+ not found. Install it from https://www.python.org/downloads/ and run this again."
  read -r -p "Press Enter to close..." _; exit 1
fi
VDIR="${XDG_DATA_HOME:-$HOME/.local/share}/mis_automation_dashboard/venv"
VPY="$VDIR/bin/python"
if [ -x "$VPY" ] && ! "$VPY" -m pip install --no-index --no-deps pip >/dev/null 2>&1; then rm -rf "$VDIR"; fi
if [ ! -x "$VPY" ]; then
  echo "Creating private environment in $VDIR (first run only)..."
  "$PY" -m venv "$VDIR" >/dev/null 2>&1 || true
fi
if [ ! -x "$VPY" ] || ! "$VPY" -m pip install --no-index --no-deps pip >/dev/null 2>&1; then
  echo "[note] Private environment not usable - using your main Python."; VPY="$PY"
fi
"$VPY" app.py "$@"
rc=$?
if [ $rc -ne 0 ]; then echo; echo "Stopped with code $rc - read the message above."; read -r -p "Press Enter to close..." _; fi
exit $rc
