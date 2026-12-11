"""CompliDesk AI - run the PWA on this laptop (no internet needed).

    python serve_pwa.py          (or double-click Run_CompliDesk_PWA.bat)

Serves this folder at http://localhost:8765 and opens the browser. In Chrome or Edge,
click the install icon in the address bar to install CompliDesk AI as a desktop app.
Only this computer can connect (bound to 127.0.0.1). Data stays in the browser on this computer.
"""
import functools, http.server, socketserver, threading, webbrowser
from pathlib import Path

PORT = 8765
ROOT = Path(__file__).resolve().parent

class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {**http.server.SimpleHTTPRequestHandler.extensions_map,
                      ".webmanifest": "application/manifest+json", ".js": "text/javascript"}
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache")
        super().end_headers()
    def log_message(self, *args):
        pass

def main():
    handler = functools.partial(Handler, directory=str(ROOT))
    socketserver.TCPServer.allow_reuse_address = True
    with socketserver.TCPServer(("127.0.0.1", PORT), handler) as httpd:
        url = f"http://localhost:{PORT}/index.html"
        print(f"CompliDesk AI is running at {url}\nKeep this window open. Press Ctrl+C to stop.")
        threading.Timer(1.0, lambda: webbrowser.open(url)).start()
        try:
            httpd.serve_forever()
        except KeyboardInterrupt:
            pass

if __name__ == "__main__":
    main()
