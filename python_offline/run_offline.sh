#!/usr/bin/env bash
set -e
echo "Starting FinLedger MIS Offline (ICAI AICA Level-2 Capstone)..."
python3 -m pip install -r requirements.txt --quiet
python3 -m streamlit run app.py
