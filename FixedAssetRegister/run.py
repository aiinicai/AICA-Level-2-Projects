"""Starts the server without a console window and opens the register in Chrome.

  run.py               start (if not running) and open Chrome
  run.py --no-browser  start only (used at Windows start-up)
  run.py --stop        stop the running server
"""
import json, os, subprocess, sys, threading, time, urllib.request, webbrowser
from pathlib import Path

BASE = Path(__file__).resolve().parent
os.chdir(BASE)
DATA = Path(os.environ.get("FAR_DATA") or BASE / "data")
DATA.mkdir(parents=True, exist_ok=True)

# pythonw has no console: send all messages to a log file
if sys.stdout is None or sys.stderr is None:
    log = DATA / "server.log"
    if log.exists() and log.stat().st_size > 2_000_000:
        log.unlink()
    sys.stdout = sys.stderr = open(log, "a", encoding="utf-8", buffering=1)

try:
    PORT = int(json.loads((BASE / "config.json").read_text(encoding="utf-8-sig"))["port"])
except Exception:
    PORT = 8765
URL = f"http://localhost:{PORT}"
OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def message(text):
    print(text, flush=True)
    if os.name == "nt":
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "Fixed Asset Register", 0x30)


def running():
    try:
        with OPENER.open(f"http://127.0.0.1:{PORT}/api/ping", timeout=2) as r:
            return json.load(r).get("app") == "FAR"
    except Exception:
        return False


def find_chrome():
    if os.name != "nt":
        return None
    import winreg
    for root in (winreg.HKEY_CURRENT_USER, winreg.HKEY_LOCAL_MACHINE):
        try:
            key = r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\chrome.exe"
            path = winreg.QueryValue(root, key)
            if path and Path(path).exists():
                return path
        except OSError:
            pass
    return None


def open_browser():
    chrome = find_chrome()
    if chrome:
        subprocess.Popen([chrome, URL])
    else:
        webbrowser.open(URL)


def stop():
    if not running():
        message("Fixed Asset Register is not running.")
        return
    token = (DATA / "control.key").read_text().strip()
    req = urllib.request.Request(f"http://127.0.0.1:{PORT}/api/shutdown", data=b"", method="POST",
                                 headers={"X-Control": token})
    OPENER.open(req, timeout=5).read()
    message("Fixed Asset Register has been stopped.")


def main():
    if "--stop" in sys.argv:
        return stop()
    show = "--no-browser" not in sys.argv
    if running():
        if show:
            open_browser()
        return
    try:
        import server
        from waitress import create_server
        server.app.config["PORT"] = PORT
        web = create_server(server.app, host="0.0.0.0", port=PORT, threads=8, ident="FAR")
    except OSError as e:
        return message(f"Could not start on port {PORT}. Another program may be using it.\n"
                       f"Change the port in config.json.\n\n{e}")
    except Exception as e:
        return message(f"Could not start. Run INSTALL.bat again.\n\n{e}")
    threading.Thread(target=server.backup_loop, daemon=True).start()
    if show:
        threading.Thread(target=lambda: (time.sleep(1), open_browser()), daemon=True).start()
    print(time.strftime("%Y-%m-%d %H:%M:%S"), "started on port", PORT, flush=True)
    web.run()


if __name__ == "__main__":
    main()
