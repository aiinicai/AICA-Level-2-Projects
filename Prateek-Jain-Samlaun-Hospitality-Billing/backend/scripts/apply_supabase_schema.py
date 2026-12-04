"""
Apply supabase/migrations/20260326120000_samlaun_billing.sql using DATABASE_URL
or print instructions when only the REST keys are set.

Usage (from backend/):
  .venv\\Scripts\\python.exe scripts\\apply_supabase_schema.py
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SQL_FILE = ROOT / "supabase" / "migrations" / "20260326120000_samlaun_billing.sql"


def main() -> int:
    sql = SQL_FILE.read_text(encoding="utf-8")
    db_url = (os.environ.get("DATABASE_URL") or os.environ.get("SUPABASE_DB_URL") or "").strip()
    if not db_url:
        print("Set DATABASE_URL (Postgres connection string from Supabase → Settings → Database)")
        print(f"Or paste this file in the Supabase SQL Editor:\n  {SQL_FILE}")
        return 1
    try:
        import psycopg2  # type: ignore
    except ImportError:
        print("Install psycopg2-binary to apply via DATABASE_URL, or run the SQL in Supabase dashboard.")
        print(f"SQL file: {SQL_FILE}")
        return 1
    conn = psycopg2.connect(db_url)
    try:
        with conn.cursor() as cur:
            cur.execute(sql)
        conn.commit()
        print("Samlaun schema applied.")
        return 0
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
