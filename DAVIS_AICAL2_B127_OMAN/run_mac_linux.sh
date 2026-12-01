#!/usr/bin/env sh
set -e
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || python3 -m venv .venv
if [ ! -f .venv/installed.ok ]; then
  .venv/bin/python -m pip install -r requirements.txt
  touch .venv/installed.ok
fi
exec .venv/bin/python -m streamlit run app.py
