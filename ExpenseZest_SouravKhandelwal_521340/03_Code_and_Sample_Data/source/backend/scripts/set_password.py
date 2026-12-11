"""Set a user's password from the server console (for example, to recover the Admin account).

Usage:  python scripts/set_password.py <username>
        python scripts/set_password.py --all-demo      (sets the same password on all demo accounts)

The password is typed at a hidden prompt and is never printed. The account is unlocked and
the change is recorded in the audit log.
"""
from __future__ import annotations

import getpass
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sqlalchemy import func, select  # noqa: E402

from expensezest import audit  # noqa: E402
from expensezest.db import SessionLocal  # noqa: E402
from expensezest.models import User  # noqa: E402
from expensezest.security import hash_password, password_problems  # noqa: E402

DEMO_USERS = ["demo.admin", "anil.verma", "meera.iyer", "rohan.kapoor", "kavya.nair", "sanjay.gupta"]


def main() -> None:
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(1)
    names = DEMO_USERS if sys.argv[1] == "--all-demo" else [sys.argv[1]]
    db = SessionLocal()
    try:
        users = [db.scalar(select(User).where(func.lower(User.username) == n.lower())) for n in names]
        missing = [n for n, u in zip(names, users) if u is None]
        if missing:
            print("Unknown username(s):", ", ".join(missing))
            sys.exit(1)
        while True:
            pw = getpass.getpass("New password (hidden): ")
            problems = password_problems(pw)
            if problems:
                print(" ".join(problems))
                continue
            if getpass.getpass("Repeat the password: ") != pw:
                print("Passwords do not match. Try again.")
                continue
            break
        for u in users:
            u.password_hash = hash_password(pw)
            u.must_change_password = False
            u.failed_logins = 0
            u.locked_until = None
            audit.log(db, "password_reset", detail=f"User {u.username}: password set from server console")
        db.commit()
        print("Password set for:", ", ".join(u.username for u in users))
    finally:
        db.close()


if __name__ == "__main__":
    main()
