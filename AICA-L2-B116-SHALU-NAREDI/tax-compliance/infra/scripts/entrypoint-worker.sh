#!/bin/sh
set -e
cd /app
python scripts/wait_for_services.py
exec "$@"