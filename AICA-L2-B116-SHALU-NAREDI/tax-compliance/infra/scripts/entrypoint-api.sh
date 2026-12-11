#!/bin/sh
set -e
cd /app
python scripts/wait_for_services.py
python scripts/init_db.py
python scripts/seed.py
exec "$@"