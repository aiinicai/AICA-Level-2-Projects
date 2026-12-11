"""Create or upgrade the ExpenseZest database.

Usage:  python scripts/init_app.py
Safe to run repeatedly. The organization and its first Admin are created in the browser on first run
(the setup screen appears automatically while no users exist).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402
from sqlalchemy import select  # noqa: E402

from expensezest.db import SessionLocal  # noqa: E402
from expensezest.models import User  # noqa: E402


def main() -> None:
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")
    db = SessionLocal()
    try:
        has_users = db.scalar(select(User.id).limit(1)) is not None
    finally:
        db.close()
    print("Database is ready.")
    if not has_users:
        print("No organization yet: open ExpenseZest in the browser to run first-time setup.")


if __name__ == "__main__":
    main()
