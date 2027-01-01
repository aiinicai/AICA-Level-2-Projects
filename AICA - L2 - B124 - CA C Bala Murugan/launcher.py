"""Starts the dashboard from the Windows app and opens it in the browser. See build_app.ps1."""
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path

HERE = Path(__file__).parent
PORT = 8599


def answers(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://localhost:{port}/_stcore/health", timeout=2) as r:
            return r.status == 200
    except OSError:
        return False


def free_port() -> int:
    for port in (PORT, 0):  # 0 lets Windows choose
        with socket.socket() as s:
            try:
                s.bind(("127.0.0.1", port))
                return s.getsockname()[1]
            except OSError:
                continue
    raise SystemExit("No free network port was found.")


def open_when_ready(port: int) -> None:
    for _ in range(240):
        if answers(port):
            print(f"\nOpen in your browser: http://localhost:{port}\n\nKeep this window open while you use the dashboard.\n"
                  "Close this window to stop it.", flush=True)
            if not os.environ.get("NSE_NO_BROWSER"):
                webbrowser.open(f"http://localhost:{port}")
            return
        time.sleep(0.5)
    print("The dashboard did not start. Close this window and try again.", flush=True)


def main() -> None:
    print("NSE Market Analysis\nStarting, please wait. The first start can take a minute.", flush=True)
    if answers(PORT):
        print("It is already running. Opening it in your browser.", flush=True)
        webbrowser.open(f"http://localhost:{PORT}")
        time.sleep(3)
        return
    os.chdir(HERE)  # the theme is read from .streamlit in this folder
    from streamlit.web import bootstrap
    port = free_port()
    options = {"global.developmentMode": False, "server.port": port, "server.headless": True, "server.fileWatcherType": "none",
               "server.address": "localhost", "browser.gatherUsageStats": False, "logger.level": "error"}
    bootstrap.load_config_options(flag_options=options)
    threading.Thread(target=open_when_ready, args=(port,), daemon=True).start()
    bootstrap.run(str(HERE / "app.py"), False, [], options)


if __name__ == "__main__":
    try:
        main()
    except Exception as e:
        print(f"\nThe dashboard could not start: {type(e).__name__}: {e}", flush=True)
        if sys.stdin and sys.stdin.isatty():
            input("Press Enter to close.")
        raise SystemExit(1)
