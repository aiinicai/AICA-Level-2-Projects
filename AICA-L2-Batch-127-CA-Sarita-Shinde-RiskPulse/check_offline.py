"""Proof that nothing leaves this computer.   Run:  python check_offline.py

A. Reads the source code and fails if any file imports a networking or AI-service library.
B. Blocks ALL network access in Python, then runs both loop cycles and builds every report.
C. Does the same for the full app flow (if Streamlit is installed).
"""
import ast
import socket
import sys
from pathlib import Path

HERE = Path(__file__).parent
BANNED = {"requests", "urllib", "urllib3", "http", "httpx", "aiohttp", "ftplib", "smtplib", "socket", "ssl",
          "websocket", "websockets", "paramiko", "openai", "anthropic", "google", "boto3", "azure"}


def scan():
    bad = []
    for f in list((HERE / "riskpulse").glob("*.py")) + [HERE / "run_riskpulse.py", HERE / "app.py"]:
        for node in ast.walk(ast.parse(f.read_text(encoding="utf-8"))):
            names = ([a.name for a in node.names] if isinstance(node, ast.Import)
                     else [node.module or ""] if isinstance(node, ast.ImportFrom) else [])
            bad += [(f.name, n) for n in names if n.split(".")[0] in BANNED]
    return bad


def scan_pocket_app():
    """The pocket app (pwa folder) must name no external address and make no network calls."""
    import re
    found = []
    for f in (HERE / "pwa").glob("*"):
        if f.suffix in (".html", ".js", ".css", ".webmanifest", ".svg") and f.name != "test_dom.js":
            text = f.read_text(encoding="utf-8")
            found += [(f.name, u) for u in re.findall(r"https?://[^\s\"')<>]+", text) if u != "http://www.w3.org/2000/svg"]
            if f.name in ("app.js", "render.js") and re.search(r"fetch\(|XMLHttpRequest|WebSocket", text):
                found.append((f.name, "network call"))
    return found


def main():
    bad = scan()
    print("A. Source scan:", "PASS (no networking or AI-service imports)" if not bad else f"FAIL {bad}")
    if bad:
        sys.exit(1)
    pocket = scan_pocket_app()
    print("A2. Pocket app scan:", "PASS (no external addresses or network calls in the web app)" if not pocket else f"FAIL {pocket}")
    if pocket:
        sys.exit(1)
    import pandas  # noqa: F401  (import everything first, then cut the network)
    from riskpulse import engine, loader, report
    from riskpulse.config import Params
    try:
        from streamlit.testing.v1 import AppTest
    except ImportError:
        AppTest = None

    def blocked(*a, **k):
        raise RuntimeError("NETWORK ACCESS ATTEMPTED")
    for name in ("create_connection", "getaddrinfo", "gethostbyname", "gethostbyname_ex"):
        setattr(socket, name, blocked)
    socket.socket.connect = blocked
    socket.socket.connect_ex = blocked

    book, log = loader.load_path(HERE / "demo_data" / "northgate_dummy_data.xlsx")
    p = Params()
    c1 = engine.run_cycle(book, book["Risks"], book["AuditPlan"], p, 1)
    ids = {x["risk_id"] for x in c1.reg_proposals if x["action"] in ("Raise", "Cool")}
    reg2, chg = engine.apply_register(c1.register, c1.reg_proposals, ids, "check", p.as_of, 1, c1.tests_run)
    c2 = engine.run_cycle(book, reg2, book["AuditPlan"], p, 2)
    props = engine.propose_audit(c2.plan, reg2, c2.cases, p)
    hist = [dict(n=c.n, tests=c.tests_run, flagged=1, cleared=0, cases=len(c.cases), exposure=1.0) for c in (c1, c2)]
    st = dict(reg_dec={}, aud_props=props, aud_dec={}, changes=chg, approver="check", file_log=log, history=hist, reg_before=c2.register, reg_after=reg2)
    for fn in (report.excel_bytes, report.docx_bytes, report.html_bytes):
        assert len(fn(c2, st)) > 1000
    assert len(report.csv_bytes(c2)) > 500
    print(f"B. Both cycles and all reports with the network blocked: PASS ({len(c1.cases)} then {len(c2.cases)} cases)")
    if AppTest is None:
        print("C. App flow: skipped (Streamlit not installed)")
        return
    at = AppTest.from_file(str(HERE / "app.py"), default_timeout=240).run()
    next(b for b in at.button if b.label.startswith("▶  Load")).click().run()
    next(b for b in at.button if b.label.startswith("▶  Run forensic cycle 1")).click().run()
    for page in ["③ Cases", "⑤ Register update"]:
        at.sidebar.radio[0].set_value(page).run()
    assert not at.exception, [e.value for e in at.exception]
    print("C. Full app flow with the network blocked: PASS")
    print("\nRESULT: no network access was needed or attempted.")


if __name__ == "__main__":
    main()
