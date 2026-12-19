"""Run the app locally:  python -m expclaim [--data PATH] [--new] [--port 8765]"""
import argparse
import sqlite3
import sys
import threading
import webbrowser
from pathlib import Path

from .config import DATA_DIR, paths
from .web import create_app


def describe(db_path: Path) -> str:
    """One line on what the data folder holds, so the user can see which data is loaded."""
    con = sqlite3.connect(db_path)
    try:
        firm = con.execute("SELECT name FROM firm WHERE id=1").fetchone()
        n, lo, hi = con.execute("SELECT COUNT(*), MIN(txn_date), MAX(txn_date) FROM transactions").fetchone()
        clients = con.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
    finally:
        con.close()
    span = f"{lo} to {hi}" if n else "no lines yet"
    return f"Firm: {(firm[0] if firm and firm[0] else 'not set')} | clients: {clients} | lines: {n} ({span})"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--data", default=None, help=f"data folder (default {DATA_DIR} or $EXPCLAIM_DATA)")
    ap.add_argument("--new", action="store_true", help="allow --data to name a folder that has no database yet")
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    if a.data:
        db = paths(Path(a.data).expanduser().resolve())["db"]
        if not db.exists() and not a.new:
            sys.exit(f"No ExpClaim database in {db.parent}\n"
                     f"Check the folder name and the folder you are running from (now: {Path.cwd()}).\n"
                     "To start a NEW, empty data folder there, add --new.")
    app = create_app(a.data)
    root = app.config["PATHS"]["root"]
    url = f"http://127.0.0.1:{a.port}/"
    print(f"ExpClaim running at {url}  Ctrl+C to stop.\nData folder: {root}\n{describe(app.config['PATHS']['db'])}")
    if not a.no_browser:
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
    app.run(host="127.0.0.1", port=a.port, debug=False)   # localhost only, never 0.0.0.0


if __name__ == "__main__":
    main()
