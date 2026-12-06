"""Local, offline web server (Python standard library only).

Binds to 127.0.0.1 - nothing leaves the machine. All data is held in memory
for the session and discarded when the window/server is closed."""

import json
import os
import math
import threading
import traceback
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlparse

import pandas as pd

from .analysis import run_analysis
from .config import APP_TITLE, DEFAULT_PARAMS, GL_OPTIONAL, GL_REQUIRED, TB_OPTIONAL, TB_REQUIRED
from .loader import InputError, load_gl, load_tb, map_columns, read_table
from .report import build_workbook

import sys

# No-console .exe (built with --windowed): Windows gives the program no
# stdout/stderr, so any print or error trace would crash it. Send them to a log file.
if sys.stdout is None or sys.stderr is None:
    import tempfile
    _log_dir = Path(os.environ.get("LOCALAPPDATA") or tempfile.gettempdir()) / "JE_Analysis_Tool"
    _log_dir.mkdir(parents=True, exist_ok=True)
    _log = open(_log_dir / "je_analysis_tool.log", "w", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or _log
    sys.stderr = sys.stderr or _log

if getattr(sys, "frozen", False):          # running as a PyInstaller .exe
    BASE = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    ROOT = BASE / "jvtool"
else:
    ROOT = Path(__file__).resolve().parent
    BASE = ROOT.parent
STATIC = ROOT / "static"
LOCK = threading.Lock()
STATE = {"tb_open": None, "tb_close": None, "gl": None, "result": None, "report": None}
import os
import time as _time

# Auto-exit when no browser tab has been seen for IDLE_EXIT seconds (no console window to close).
IDLE_EXIT = int(os.environ.get("JV_IDLE_EXIT", "300"))
BYE_GRACE = 20            # seconds after the tab is closed (survives a page refresh)
ALIVE = {"last": _time.time(), "deadline": None, "httpd": None}


def _stop():
    h = ALIVE["httpd"]
    if h:
        threading.Thread(target=h.shutdown, daemon=True).start()


def _watchdog():
    while True:
        _time.sleep(5)
        now = _time.time()
        if ALIVE["deadline"] and now > ALIVE["deadline"]:
            return _stop()
        if IDLE_EXIT > 0 and now - ALIVE["last"] > IDLE_EXIT:
            return _stop()


def _clean(v):
    if v is None:
        return None
    if isinstance(v, float):
        return None if math.isnan(v) or math.isinf(v) else round(v, 2) + 0.0
    if isinstance(v, pd.Timestamp):
        if pd.isna(v):
            return None
        return v.strftime("%d-%m-%Y %H:%M") if (v.hour or v.minute) else v.strftime("%d-%m-%Y")
    if hasattr(v, "item"):
        return _clean(v.item())
    if v is pd.NaT:
        return None
    return v


def df_page(df, offset=0, limit=200, q=""):
    if q:
        mask = df.astype(str).apply(lambda c: c.str.contains(q, case=False, regex=False)).any(axis=1)
        df = df[mask]
    page = df.iloc[offset:offset + limit]
    rows = [[_clean(v) for v in r] for r in page.itertuples(index=False, name=None)]
    return {"columns": [str(c) for c in df.columns], "rows": rows, "total": int(len(df)),
            "offset": offset, "limit": limit}


def _datasets(res):
    d = {"recon": res["recon"], "master": res["master"], "validation": res["validation"]}
    for r in res["results"]:
        d[r.id] = r.df
    for t, info in res["benford"]["tests"].items():
        d["benford_" + t] = info["table"]
    return d


def summary_payload(res):
    gl = res["gl"]
    return {
        "run_at": res["run_at"], "seconds": res["seconds"],
        "params": {k: v for k, v in res["params"].items() if not k.startswith("_")},
        "large_threshold_used": res["params"].get("_large_threshold_used"),
        "gl_info": res["gl_info"],
        "inputs": res["inputs"],
        "recon_summary": res["recon_summary"],
        "criteria": [r.stats(gl) for r in res["results"]],
        "master_count": int(len(res["master"])),
        "master_bands": res["master"]["Risk_Band"].value_counts().to_dict() if len(res["master"]) else {},
        "benford": {"n": res["benford"]["n"],
                    "tests": {t: {"mad": i["mad"], "conformity": i["conformity"],
                                  "table": df_page(i["table"], 0, 1000)}
                              for t, i in res["benford"]["tests"].items()}},
        "validation_count": int(len(res["validation"])),
    }


def detect_kind(content, name):
    """Work out whether a file is the GL dump, opening TB or closing TB."""
    cols = set(map_columns(read_table(content, name).columns).values())
    low = name.lower()
    if {"Journal_No", "Posting_Date"} <= cols:
        return "gl"
    if {"Opening_Debit", "Closing_Debit"} <= cols:
        return "tb_open"                       # combined TB
    if "Account_Code" in cols:
        is_close = any(k in low for k in ("clos", "yearend", "year_end", "year end"))
        is_open = any(k in low for k in ("open", "start", "begin"))
        if is_close != is_open:
            return "tb_close" if is_close else "tb_open"
        raise InputError(f"{name}: this looks like a trial balance, but the file name does not say "
                         "whether it is the OPENING or CLOSING TB. Put 'opening' or 'closing' in the "
                         "file name, or use the Opening / Closing box below.")
    raise InputError(f"{name}: could not recognise this file. A GL dump needs Journal_No and "
                     "Posting_Date columns; a TB needs Account_Code, Debit and Credit.")


# ---------------------------------------------------------------------------
# Security
# ---------------------------------------------------------------------------
import secrets

TOKEN = secrets.token_urlsafe(32)           # new random secret every time the tool starts
MAX_UPLOAD_MB = int(os.environ.get("JE_MAX_UPLOAD_MB", "750"))
SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
    "Cross-Origin-Opener-Policy": "same-origin",
    "Cross-Origin-Resource-Policy": "same-origin",
    "Content-Security-Policy": ("default-src 'self'; script-src 'self' 'unsafe-inline'; "
                                "style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                                "connect-src 'self'; form-action 'none'; frame-ancestors 'none'; "
                                "base-uri 'none'"),
}


class Handler(BaseHTTPRequestHandler):
    server_version = "JEAnalysisTool/1.0"

    def log_message(self, fmt, *args):  # quieter console; never log query strings (may hold data)
        if sys.stderr and args and "/api/" in str(args[0]):
            args = (str(args[0]).split("?")[0],) + tuple(args[1:])
            super().log_message(fmt, *args)

    # ------------------------------------------------------------- security checks
    def _allowed_hosts(self):
        port = self.server.server_address[1]
        return {f"127.0.0.1:{port}", f"localhost:{port}"}

    def _host_ok(self):
        """Blocks DNS-rebinding: only requests addressed to this machine's loopback name are served."""
        return self.headers.get("Host", "") in self._allowed_hosts()

    def _origin_ok(self):
        origin = self.headers.get("Origin")
        return origin is None or origin in {"http://" + h for h in self._allowed_hosts()}

    def _token_ok(self, qs=None, body=None):
        given = self.headers.get("X-JE-Token") or (qs or {}).get("t") or (body.decode("ascii", "ignore") if body else "")
        return secrets.compare_digest(str(given), TOKEN)

    def _deny(self, code=403, msg="Forbidden"):
        self.close_connection = True
        return self._err(code, msg)

    # ------------------------------------------------------------- helpers
    def _send(self, code, body, ctype="application/json", headers=None):
        if not isinstance(body, (bytes, bytearray)):
            body = json.dumps(body, default=str).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for k, v in SECURITY_HEADERS.items():
            self.send_header(k, v)
        for k, v in (headers or {}).items():
            self.send_header(k, v)
        self.end_headers()
        self.wfile.write(body)

    def _err(self, code, msg):
        self._send(code, {"ok": False, "error": msg})

    def _body(self):
        n = self._content_length()
        return self.rfile.read(n) if n else b""

    def _content_length(self):
        try:
            n = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            raise InputError("Invalid Content-Length")
        if n < 0 or n > MAX_UPLOAD_MB * 1024 * 1024:
            raise InputError(f"File too large: the limit is {MAX_UPLOAD_MB} MB per file.")
        return n

    # ------------------------------------------------------------- GET
    def do_GET(self):
        u = urlparse(self.path)
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self._host_ok():
            return self._deny(421, "Misdirected request")
        if u.path.startswith("/api/") and not self._token_ok(qs):
            return self._deny()
        ALIVE["last"] = _time.time()
        try:
            if u.path in ("/", "/index.html"):
                page = (STATIC / "index.html").read_bytes().replace(b"__JE_TOKEN__", TOKEN.encode())
                return self._send(200, page, "text/html; charset=utf-8")
            if u.path == "/api/config":
                return self._send(200, {"title": APP_TITLE, "defaults": DEFAULT_PARAMS,
                                        "format": {"tb_required": TB_REQUIRED, "tb_optional": TB_OPTIONAL,
                                                   "gl_required": GL_REQUIRED, "gl_optional": GL_OPTIONAL},
                                        "loaded": {k: (STATE[k][1] if STATE[k] else None)
                                                   for k in ("tb_open", "tb_close")} |
                                                  {"gl": STATE["gl"][1] if STATE["gl"] else None}})
            if u.path == "/api/rows":
                res = STATE["result"]
                if not res:
                    return self._err(400, "Run the analysis first.")
                ds = _datasets(res).get(qs.get("key", ""))
                if ds is None:
                    return self._err(404, "Unknown data set")
                return self._send(200, df_page(ds, int(qs.get("offset", 0)), min(int(qs.get("limit", 200)), 2000),
                                               qs.get("q", "")))
            if u.path == "/api/report.xlsx":
                res = STATE["result"]
                if not res:
                    return self._err(400, "Run the analysis first.")
                with LOCK:
                    if STATE["report"] is None:
                        STATE["report"] = build_workbook(res)
                    data = STATE["report"]
                name = f"JE_Analysis_Report_{res['run_at'][:10]}.xlsx"
                return self._send(200, data, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                                  {"Content-Disposition": f'attachment; filename="{name}"'})
            if u.path == "/favicon.ico":
                ico = BASE / "assets" / "app.ico"
                if ico.is_file():
                    return self._send(200, ico.read_bytes(), "image/x-icon")
            if u.path.startswith("/templates/"):
                f = (BASE / "templates" / Path(unquote(u.path)).name)
                if f.is_file():
                    ctype = "text/csv" if f.suffix == ".csv" else "application/octet-stream"
                    return self._send(200, f.read_bytes(), ctype,
                                      {"Content-Disposition": f'attachment; filename="{f.name}"'})
            return self._err(404, "Not found")
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self._err(500, str(e))

    # ------------------------------------------------------------- POST
    def do_POST(self):
        u = urlparse(self.path)
        qs = {k: v[0] for k, v in parse_qs(u.query).items()}
        if not self._host_ok():
            return self._deny(421, "Misdirected request")
        if not self._origin_ok():
            return self._deny()
        if u.path == "/api/bye":                      # sendBeacon cannot set headers: token in body
            try:
                body = self.rfile.read(min(self._content_length(), 256))
            except InputError:
                return self._deny(400, "Bad request")
            if not self._token_ok(body=body):
                return self._deny()
        elif not self._token_ok():
            return self._deny()
        if u.path != "/api/bye":
            ALIVE["last"], ALIVE["deadline"] = _time.time(), None
        try:
            if u.path == "/api/upload":
                kind = qs.get("kind")
                name = unquote(self.headers.get("X-Filename", "upload.csv"))
                return self._send(200, self._load(kind, self._body(), name))
            if u.path == "/api/upload_auto":   # file type detected from its columns / name
                name = unquote(self.headers.get("X-Filename", "upload.csv"))
                content = self._body()
                return self._send(200, self._load(detect_kind(content, name), content, name))
            if u.path == "/api/load_sample":
                sets = {
                    "full": ("sample_data", ("TB_Opening.csv", "TB_Closing.csv", "GL_Dump.csv")),
                    "small": ("sample_data_30", ("TB_Opening_30.csv", "TB_Closing_30.csv", "GL_Dump_30.csv")),
                }
                folder, files = sets.get(qs.get("set", "full"), sets["full"])
                out = {}
                for kind, fn in zip(("tb_open", "tb_close", "gl"), files):
                    out[kind] = self._load(kind, (BASE / folder / fn).read_bytes(), fn)
                return self._send(200, {"ok": True, "loaded": out})
            if u.path == "/api/ping":
                ALIVE["last"], ALIVE["deadline"] = _time.time(), None
                return self._send(200, {"ok": True})
            if u.path == "/api/bye":           # tab closed or refreshed
                ALIVE["deadline"] = _time.time() + BYE_GRACE
                return self._send(200, {"ok": True})
            if u.path == "/api/shutdown":      # Exit button
                self._send(200, {"ok": True})
                _stop()
                return None
            if u.path == "/api/clear":
                kind = qs.get("kind")
                if kind in STATE:
                    STATE[kind] = None
                return self._send(200, {"ok": True})
            if u.path == "/api/run":
                if not STATE["gl"]:
                    return self._err(400, "Upload the GL entry dump first.")
                if not STATE["tb_open"]:
                    return self._err(400, "Upload the opening trial balance (or a combined TB).")
                params = json.loads(self._body() or b"{}")
                tb_o, i_o = STATE["tb_open"]
                tb_c, i_c = STATE["tb_close"] if STATE["tb_close"] else (None, None)
                gl, gi, val = STATE["gl"]
                inputs = {("Combined TB" if i_o.get("combined") else "Opening TB"): i_o, "GL Dump": gi}
                if i_c:
                    inputs["Closing TB"] = i_c
                with LOCK:
                    res = run_analysis(tb_o, tb_c, gl, gi, params, inputs, val)
                    STATE["result"], STATE["report"] = res, None
                return self._send(200, {"ok": True, "summary": summary_payload(res)})
            return self._err(404, "Not found")
        except InputError as e:
            return self._err(400, str(e))
        except Exception as e:  # noqa: BLE001
            traceback.print_exc()
            return self._err(500, f"{type(e).__name__}: {e}")

    def _load(self, kind, content, name):
        if kind in ("tb_open", "tb_close"):
            label = "Opening TB" if kind == "tb_open" else "Closing TB"
            df, info = load_tb(content, name, label)
            if kind == "tb_close" and info["combined"]:
                raise InputError("This file has Opening and Closing columns - upload it as the Opening / "
                                 "Combined TB instead.")
            STATE[kind] = (df, info)
        elif kind == "gl":
            df, info, val = load_gl(content, name)
            STATE["gl"] = (df, info, val)
        else:
            raise InputError("Unknown upload type")
        STATE["result"], STATE["report"] = None, None
        return {"ok": True, "kind": kind, "info": info}


def serve(host="127.0.0.1", port=8765):
    httpd = ThreadingHTTPServer((host, port), Handler)
    ALIVE["httpd"], ALIVE["last"] = httpd, _time.time()
    threading.Thread(target=_watchdog, daemon=True).start()
    return httpd
