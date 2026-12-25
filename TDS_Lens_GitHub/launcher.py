"""
launcher.py - starting point of TDS_Lens.exe.
It picks a free port, starts the app on this computer only, and opens the browser.
"""
import os
import socket
import sys
import threading
import time
import urllib.request
import webbrowser
from pathlib import Path


def free_port(start=8501):
    for p in range(start, start + 60):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            if s.connect_ex(("127.0.0.1", p)) != 0:
                return p
    raise SystemExit("No free port was found. Close some programs and try again.")


def open_when_ready(url):
    for _ in range(240):
        try:
            if urllib.request.build_opener(urllib.request.ProxyHandler({})).open(url + "/_stcore/health", timeout=2).status == 200:
                print(f"\n  Ready. The app is open in your browser at {url}\n  Keep this window open. Close it to stop the app.\n", flush=True)
                if os.environ.get("TDSLENS_NO_BROWSER") != "1":
                    webbrowser.open(url)
                return
        except OSError:
            time.sleep(0.5)
    print("  The app did not start in time. Close this window and try once more.", flush=True)


def main():
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    port = int(os.environ.get("TDSLENS_PORT", 0)) or free_port()
    print("\n  TDS Lens\n  TDS health check under the Income-tax Act, 2025\n\n  Starting. This can take up to a minute the first time.", flush=True)
    threading.Thread(target=open_when_ready, args=(f"http://127.0.0.1:{port}",), daemon=True).start()
    import logging
    for name in ("asyncio", "tornado", "tornado.application", "tornado.general"):     # hide notices when a browser tab is closed
        logging.getLogger(name).setLevel(logging.CRITICAL)
    from streamlit.web import cli
    sys.argv = ["streamlit", "run", str(base / "app.py"), "--global.developmentMode=false", "--server.headless=true", "--server.address=127.0.0.1",
                f"--server.port={port}", "--server.fileWatcherType=none", "--browser.gatherUsageStats=false", "--server.maxUploadSize=50",
                "--client.toolbarMode=minimal", "--client.showErrorDetails=none", "--logger.level=error", "--theme.base=light",
                "--theme.primaryColor=#6a4ce2", "--theme.backgroundColor=#ffffff", "--theme.secondaryBackgroundColor=#f3f4fb", "--theme.textColor=#1b2559"]
    sys.exit(cli.main())


if __name__ == "__main__":
    import multiprocessing
    multiprocessing.freeze_support()
    main()
