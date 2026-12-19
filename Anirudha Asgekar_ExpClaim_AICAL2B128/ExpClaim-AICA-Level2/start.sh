#!/usr/bin/env bash
# macOS / Linux launcher. Runs from this file's own folder, wherever it is started from.
set -e
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
  echo "First run: creating the Python environment and installing libraries."
  python3 -m venv .venv
  .venv/bin/python -m pip install -r requirements.txt
fi
MODE="${1:-ready}"          # ready | start | own
case "$MODE" in
  ready|start)
    WORK="demo-aica/work-$MODE"
    [ -f "$WORK/expclaim.sqlite3" ] || cp -R "demo-aica/data-$MODE" "$WORK"
    echo "Using a working copy: $WORK  (delete that folder to start the demo afresh)"
    exec .venv/bin/python -m expclaim --data "$PWD/$WORK" ;;
  own) exec .venv/bin/python -m expclaim ;;
  *) echo "Usage: ./start.sh [ready|start|own]"; exit 1 ;;
esac
