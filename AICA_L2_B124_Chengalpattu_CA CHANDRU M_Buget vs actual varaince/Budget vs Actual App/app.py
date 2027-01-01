"""Start the FinLens app.

    python app.py                 # opens http://localhost:8501 in your browser
    python app.py --port 8600     # another port
    python app.py --no-browser    # do not open a browser window
"""
from __future__ import annotations

import argparse
import importlib.util
import os
import subprocess
import sys
import threading
import webbrowser
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def _use_project_venv() -> None:
    """If this Python lacks the app's packages but the project's .venv has them, run again with the .venv Python."""
    if all(importlib.util.find_spec(m) for m in ("fastapi", "uvicorn", "pandas")):
        return
    exe = ROOT / ".venv" / ("Scripts/python.exe" if os.name == "nt" else "bin/python")
    if exe.exists() and Path(sys.executable).resolve() != exe.resolve():
        print(f"\n  Packages are missing in {sys.executable}\n  Switching to the project's .venv Python.\n")
        sys.exit(subprocess.call([str(exe), str(Path(__file__).resolve()), *sys.argv[1:]]))
    sys.exit("\n  Some packages are missing. In this folder run:\n"
             "      python setup.py\n"
             "  then start the app with start.bat (Windows) or .venv/bin/python app.py\n")


def main() -> None:
    _use_project_venv()
    ap = argparse.ArgumentParser(description="Budget vs Actual variance, re-forecast and FY+1 budget")
    ap.add_argument("--host", default="127.0.0.1", help="127.0.0.1 keeps the app private to this computer")
    ap.add_argument("--port", type=int, default=8501)
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--reset", action="store_true", help="forget the saved files, overrides and scenarios, then start")
    a = ap.parse_args()
    if a.reset:
        from src.store import default_path

        db = default_path(ROOT)
        if db is not None and db.exists():
            db.unlink()
            print("  Saved data removed.")
    import uvicorn

    url = f"http://{'localhost' if a.host in ('127.0.0.1', '0.0.0.0') else a.host}:{a.port}"
    if not a.no_browser:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    print(f"\n  FinLens is running at {url}\n  Press Ctrl+C to stop.\n")
    uvicorn.run("server:app", host=a.host, port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
