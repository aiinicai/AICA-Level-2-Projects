"""Desktop launcher for Your Presence (this is the entry point of YourPresence.exe).

Starts the Waitress server, opens the browser, and keeps a small console window
open that shows the address to share. Close the window (or press Ctrl+C) to stop.
"""
import os
import socket
import sys
import threading
import webbrowser

PREFERRED_PORT = int(os.environ.get("PORT", 5050))


def free_port(preferred):
    for port in [preferred] + list(range(preferred + 1, preferred + 20)):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("0.0.0.0", port))
                return port
            except OSError:
                continue
    raise SystemExit("No free port found between %d and %d." % (preferred, preferred + 19))


def lan_ip():
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
            s.connect(("10.255.255.255", 1))  # no packet is sent; just picks the LAN interface
            return s.getsockname()[0]
    except OSError:
        return None


def main():
    try:
        sys.stdout.reconfigure(line_buffering=True)  # show messages immediately
    except AttributeError:
        pass
    if os.name == "nt":
        os.system("title Your Presence")
    print("=" * 62)
    print("  Your Presence - attendance tracker")
    print("=" * 62)
    print("  Starting... (first start creates the demo data, ~10 seconds)")
    from waitress import serve
    import db
    from app import app

    port = free_port(PREFERRED_PORT)
    url = f"http://localhost:{port}"
    ip = lan_ip()
    print()
    print(f"  Open on this computer : {url}")
    if ip:
        print(f"  Phones on same Wi-Fi  : http://{ip}:{port}")
    print(f"  Data folder           : {db.DATA_DIR}")
    print("  Demo logins           : admin ADMIN / admin@123, employees EMP001-EMP110 / welcome@123")
    print()
    print("  Keep this window open while using the app. Close it to stop.")
    print("=" * 62)
    if "--no-browser" not in sys.argv:
        threading.Timer(1.2, lambda: webbrowser.open(url)).start()
    serve(app, host="0.0.0.0", port=port, threads=8)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:  # keep the window open so the user can read the error
        import traceback
        traceback.print_exc()
        input(f"\nYour Presence could not start: {exc}\nPress Enter to close.")
