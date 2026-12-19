#!/usr/bin/env bash
# Starts IndAS FS Studio (own window on macOS; browser elsewhere or with --browser)
cd "$(dirname "$0")"
source .venv/bin/activate
python ui/main.py "$@"
