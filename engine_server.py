#!/usr/bin/env python3
"""
engine_server.py - a tiny local "bridge" so an orchestrator such as n8n can start the weekly workflow over HTTP.

Why it exists: on some Windows PCs n8n's Execute Command node cannot launch or read output from external programs.
n8n's HTTP Request node always works on localhost, so n8n calls this bridge instead, and the bridge runs
weekly_workflow.py exactly as the command line does.

  python engine_server.py                 -> listens on http://127.0.0.1:9300  (this PC only)
  GET /health                             -> {"ok": true}
  GET /run?as_of=2026-11-30&tally_url=http://127.0.0.1:9201&fast=1
      -> {"exitCode": 0, "stdout": "...RESULT_CODE=0 ... REPORT_END...", "stderr": ""}

Safety: binds to 127.0.0.1 only; runs a fixed command (no shell); only a date and a local Tally URL are accepted.
"""
import argparse
import json
import re
import subprocess
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

HERE = Path(__file__).resolve().parent
DATE_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
URL_RE = re.compile(r"^http://(127\.0\.0\.1|localhost)(:\d{1,5})?/?$")


def run_workflow(as_of=None, tally_url=None, fast=False, timeout=900):
    """Runs weekly_workflow.py in --n8n mode and returns the same fields n8n's Execute Command node would."""
    cmd = [sys.executable, "-u", str(HERE / "weekly_workflow.py"), "--n8n"]
    if fast:
        cmd.append("--fast")
    if as_of:
        if not DATE_RE.match(as_of):
            raise ValueError("as_of must be YYYY-MM-DD")
        cmd += ["--as-of", as_of]
    if tally_url:
        if not URL_RE.match(tally_url):
            raise ValueError("tally_url must be http://127.0.0.1:PORT or http://localhost:PORT")
        cmd += ["--tally-url", tally_url]
    try:
        p = subprocess.run(cmd, cwd=str(HERE), capture_output=True, text=True, encoding="utf-8",
                           errors="replace", timeout=timeout)
        return {"exitCode": p.returncode, "stdout": p.stdout, "stderr": p.stderr}
    except subprocess.TimeoutExpired:
        return {"exitCode": 124, "stdout": "", "stderr": f"weekly_workflow.py did not finish within {timeout} seconds"}


class Handler(BaseHTTPRequestHandler):
    def _send(self, code, obj):
        body = json.dumps(obj).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):  # noqa: N802
        u = urlparse(self.path)
        q = {k: v[0] for k, v in parse_qs(u.query).items()}
        if u.path == "/health":
            return self._send(200, {"ok": True})
        if u.path == "/run":
            try:
                res = run_workflow(q.get("as_of"), q.get("tally_url"), q.get("fast") in ("1", "true", "yes"))
            except ValueError as ex:
                return self._send(400, {"exitCode": 2, "stdout": "", "stderr": str(ex)})
            return self._send(200, res)
        return self._send(404, {"error": "use /health or /run"})

    def log_message(self, fmt, *args):
        sys.stderr.write("[bridge] " + fmt % args + "\n")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Local HTTP bridge for the weekly Tally cashflow workflow")
    ap.add_argument("--port", type=int, default=9300)
    args = ap.parse_args(argv)
    srv = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    print(f"Engine bridge listening on http://127.0.0.1:{args.port}  (this PC only).  Ctrl+C to stop.", flush=True)
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
