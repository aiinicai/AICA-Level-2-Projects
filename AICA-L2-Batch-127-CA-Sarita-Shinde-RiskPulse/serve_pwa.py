"""Local hosting for the pocket app (Day 4: local hosting of apps).

    python export_pwa_data.py        # refresh the data from the engine (optional)
    python serve_pwa.py              # then open http://localhost:8000

Serves the pwa folder on THIS computer only (127.0.0.1). The page can also be opened by double-clicking pwa/index.html, but
offline install (the service worker) needs http://localhost or https.
"""
import argparse
import functools
import http.server
import socketserver
import webbrowser
from pathlib import Path


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--no-browser", action="store_true")
    a = ap.parse_args()
    folder = Path(__file__).parent / "pwa"
    handler = functools.partial(http.server.SimpleHTTPRequestHandler, directory=str(folder))
    handler.extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map, ".webmanifest": "application/manifest+json", ".js": "text/javascript"}
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", a.port), handler) as srv:
        url = f"http://localhost:{a.port}/"
        print(f"RiskPulse pocket app: {url}   (this computer only; press Ctrl+C to stop)")
        if not a.no_browser:
            webbrowser.open(url)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            print("\nStopped.")


if __name__ == "__main__":
    main()
