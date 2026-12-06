"""Launches the offline JE Analysis Tool in your default browser.

    python run_app.py            (default port 8765)
    python run_app.py --port 9000 --no-browser
"""

import argparse
import sys
import threading

from jvtool.config import HOST, PORT
from jvtool.launcher import open_app_window
from jvtool.server import serve


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=PORT)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    url = f"http://{HOST}:{a.port}"
    try:
        httpd = serve(HOST, a.port)
    except OSError:
        # Most likely the tool is already running: bring its window up again.
        print(f"Port {a.port} is busy - opening the copy that is already running.")
        if not a.no_browser:
            open_app_window(url)
        return 0
    print("=" * 72)
    print(" JE Analysis Tool - Journal Entry Testing & TB Reconciliation (offline)")
    print(f" Open {url} in your browser.  Press Ctrl+C here to stop.")
    print(" Data is processed in memory on this computer only.")
    print("=" * 72)
    if not a.no_browser:
        threading.Timer(1.0, lambda: open_app_window(url)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
