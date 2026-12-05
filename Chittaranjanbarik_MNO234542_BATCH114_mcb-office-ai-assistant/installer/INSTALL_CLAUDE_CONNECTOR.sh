#!/bin/bash
# MCB Office - Claude connector 1.3 + daily backup fix.   Usage: bash INSTALL_CLAUDE_CONNECTOR.sh [/opt/mcb_office]
set -e
ROOT="${1:-/opt/mcb_office}"
HERE="$(cd "$(dirname "$0")" && pwd)"
PY="$ROOT/venv/bin/python"; [ -x "$PY" ] || PY=python3
echo "Installing PDF text reader (pypdf) ..."
"$ROOT/venv/bin/pip" install -q "pypdf>=4" || echo "pypdf could not be installed - documents will still open with the download link"
"$PY" "$HERE/install_claude_connector.py" "$ROOT"
systemctl restart mcb-office
sleep 4
systemctl is-active --quiet mcb-office && echo "mcb-office restarted OK" || { echo "mcb-office did NOT start - see: journalctl -u mcb-office -n 50"; exit 1; }
CODE=$(curl -s -o /dev/null -w "%{http_code}" -X POST -H "Content-Type: application/json" -d '{"jsonrpc":"2.0","id":1,"method":"ping"}' http://127.0.0.1:8890/mcp)
echo "Connector check (401 = working, key needed): $CODE"
systemctl reset-failed mcb-office-backup 2>/dev/null || true
echo "Testing the daily backup once ..."
systemctl start mcb-office-backup && echo "Daily backup OK" || echo "Backup still failing - see: journalctl -u mcb-office-backup -n 20"
echo "===== DONE ====="
