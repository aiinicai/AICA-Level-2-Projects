#!/usr/bin/env bash
set -euo pipefail

echo "============================================"
echo " ComplianceRadar - Setup (Linux / macOS)"
echo "============================================"

PYTHON_BIN="${PYTHON_BIN:-python3}"
if ! command -v "$PYTHON_BIN" >/dev/null 2>&1; then
    echo "[ERROR] python3 not found. Please install Python 3.11+."
    exit 1
fi

if [ ! -d ".venv" ]; then
    echo "Creating virtual environment in .venv ..."
    "$PYTHON_BIN" -m venv .venv
fi

# shellcheck disable=SC1091
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt

echo ""
echo "Setup complete! Run the app with:"
echo "  .venv/bin/python main.py"
