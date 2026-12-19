#!/usr/bin/env bash
# One-time setup for macOS / Linux - installs into a private .venv folder only
set -e
cd "$(dirname "$0")"
python3 -m venv .venv
source .venv/bin/activate
if [ -d wheelhouse ]; then
  python -m pip install --no-index --find-links wheelhouse -r requirements.txt
else
  python -m pip install -r requirements.txt
fi
echo "Setup complete. Run ./start_mac_linux.sh"
