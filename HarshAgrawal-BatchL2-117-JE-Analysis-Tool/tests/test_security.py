"""Security regression tests:  python -m pytest tests -q"""
import io
import json
import sys
import threading
import urllib.error
import urllib.request
from pathlib import Path

import openpyxl
import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from jvtool import server  # noqa: E402
from jvtool.analysis import run_analysis  # noqa: E402
from jvtool.loader import load_gl, load_tb  # noqa: E402
from jvtool.report import build_workbook  # noqa: E402


@pytest.fixture(scope="module")
def srv():
    server.IDLE_EXIT = 0
    httpd = server.serve("127.0.0.1", 0)
    port = httpd.server_address[1]
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{port}", port
    httpd.shutdown()


def call(url, method="GET", headers=None, data=None):
    req = urllib.request.Request(url, method=method, headers=headers or {}, data=data)
    try:
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status, r.read(), dict(r.headers)
    except urllib.error.HTTPError as e:
        return e.code, e.read(), dict(e.headers)


GL = b"Journal_No,Posting_Date,Account_Code,Debit,Credit\nX1,01-04-2024,1,5,0\nX1,01-04-2024,2,0,5\n"


def test_api_requires_token(srv):
    url, _ = srv
    assert call(url + "/api/config")[0] == 403
    assert call(url + "/api/config", headers={"X-JE-Token": "wrong"})[0] == 403
    assert call(url + "/api/config", headers={"X-JE-Token": server.TOKEN})[0] == 200


def test_cross_site_post_blocked(srv):
    url, _ = srv
    # what a malicious web page can send: no custom header, text/plain body
    assert call(url + "/api/upload?kind=gl", "POST", {"Content-Type": "text/plain"}, GL)[0] == 403
    assert call(url + "/api/shutdown", "POST", {"Origin": "https://evil.example"})[0] == 403
    # even with a stolen token, a foreign Origin is refused
    assert call(url + "/api/upload?kind=gl", "POST",
                {"Origin": "https://evil.example", "X-JE-Token": server.TOKEN}, GL)[0] == 403


def test_dns_rebinding_blocked(srv):
    url, port = srv
    assert call(url + "/", headers={"Host": f"attacker.example:{port}"})[0] == 421
    assert call(url + "/api/rows?key=recon&t=" + server.TOKEN, headers={"Host": f"attacker.example:{port}"})[0] == 421


def test_bye_needs_token(srv):
    url, _ = srv
    assert call(url + "/api/bye", "POST", data=b"nope")[0] == 403


def test_page_has_token_and_security_headers(srv):
    url, _ = srv
    code, body, headers = call(url + "/")
    assert code == 200 and server.TOKEN.encode() in body
    assert headers.get("X-Frame-Options") == "DENY"
    assert "frame-ancestors 'none'" in headers.get("Content-Security-Policy", "")


def test_upload_size_limit(srv):
    url, _ = srv
    old = server.MAX_UPLOAD_MB
    server.MAX_UPLOAD_MB = 0
    try:
        code, body, _ = call(url + "/api/upload?kind=gl", "POST", {"X-JE-Token": server.TOKEN}, GL)
        assert code == 400 and b"too large" in body
    finally:
        server.MAX_UPLOAD_MB = old


def test_template_path_traversal(srv):
    url, _ = srv
    assert call(url + "/templates/..%2F..%2Fjvtool%2Fserver.py")[0] == 404


def test_excel_formula_injection_neutralised():
    tb = b"Account_Code,Debit,Credit\n1,0,0\n2,0,0\n"
    gl = (b'Journal_No,Posting_Date,Account_Code,Debit,Credit,Narration\n'
          b'J1,01-04-2024,1,5,0,"=HYPERLINK(""http://evil.example"",""x"")"\n'
          b'J1,01-04-2024,2,0,5,http://evil.example\n')
    o, _ = load_tb(tb, "o.csv", "O")
    c, _ = load_tb(tb, "c.csv", "C")
    g, gi, v = load_gl(gl, "g.csv")
    wb = openpyxl.load_workbook(io.BytesIO(build_workbook(run_analysis(o, c, g, gi, {}, {}, v))))
    for ws in wb:
        for row in ws.iter_rows():
            for cell in row:
                if isinstance(cell.value, str) and "evil" in cell.value:
                    assert cell.data_type == "s", (ws.title, cell.coordinate)
                    assert cell.hyperlink is None
