#!/usr/bin/env bash
# Utility Hub - run on macOS / Linux desktop (needs Python 3.10+)
cd "$(dirname "$0")"
python3 -m pip install --upgrade -r requirements.txt
python3 src/main.py
