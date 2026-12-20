"""
pinmaster.py - look up a PIN code in the e-filing PIN list (post office, locality, district, state + codes).

The portal checks an Indian address against its own PIN list and wants the CODES (for example
Panaji H.O = 21658). The list ships inside the official Form 145/146 offline utility. Its tables were copied,
unchanged, into a small SQLite file 'pin_master.db' (tables pin, po, locality, district, state). The app looks
for that file next to Form146Desk.exe or in the data folder. Without it the codes are typed in Settings.
"""
import os
import sqlite3
import sys

FILE = "pin_master.db"


def find(extra_dirs=()):
    dirs = list(extra_dirs)
    dirs.append(os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__)))
    if not getattr(sys, "frozen", False):
        dirs.append(os.path.dirname(dirs[-1]))
    for d in dirs:
        p = os.path.join(d or "", FILE)
        if d and os.path.isfile(p):
            return p
    return None


def lookup(pin, path):
    """All entries for a PIN: [{post_office, post_office_cd, locality, locality_cd, district, district_cd,
    state, state_cd}]. Codes are returned as text, the way Settings stores them."""
    try:
        pin = int(str(pin).strip())
    except ValueError:
        return []
    con = sqlite3.connect(f"file:{path}?mode=ro", uri=True)
    try:
        rows = con.execute(
            """SELECT o.name, p.po, l.name, p.locality, d.name, p.district, s.name, p.state FROM pin p
               LEFT JOIN po o ON o.code = p.po LEFT JOIN locality l ON l.code = p.locality
               LEFT JOIN district d ON d.code = p.district LEFT JOIN state s ON s.code = p.state
               WHERE p.pin = ? ORDER BY o.name, l.name""", (pin,)).fetchall()
    finally:
        con.close()
    keys = ("post_office", "post_office_cd", "locality", "locality_cd", "district", "district_cd", "state", "state_cd")
    return [{k: ("" if v is None else str(v)) for k, v in zip(keys, r)} for r in rows]
