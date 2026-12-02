"""Maintenance commands (run in the app folder with the app stopped, except backup):
    python -m app.cli backup                 make a backup now
    python -m app.cli list                   show backups
    python -m app.cli restore <file-or-name> put a backup back
    python -m app.cli reset-pin <name|all>   remove a forgotten PIN (or all PINs)
"""
import sys

from . import backup, db


def main(argv):
    cmd = argv[0] if argv else ""
    db.init()
    if cmd == "backup":
        print("Backup made:", backup.make()["name"])
    elif cmd == "list":
        for b in backup.list_all():
            print(b["created"], b["name"], f"{b['size'] // 1024} KB")
    elif cmd == "restore" and len(argv) == 2:
        backup.restore(argv[1])
        print("Restored. The old database was kept as", db.DB_PATH + ".before-restore")
    elif cmd == "reset-pin" and len(argv) == 2:
        c = db.connect()
        if argv[1].lower() == "all":
            n = c.execute("DELETE FROM pins").rowcount
            c.execute("DELETE FROM sessions")
        else:
            row = c.execute("SELECT id FROM members WHERE lower(name)=lower(?)", (argv[1],)).fetchone()
            if not row:
                sys.exit("No member with that name")
            n = c.execute("DELETE FROM pins WHERE member_id=?", (row["id"],)).rowcount
            c.execute("DELETE FROM sessions WHERE member_id=?", (row["id"],))
        c.commit()
        print(f"PINs removed: {n}")
    else:
        print(__doc__)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
