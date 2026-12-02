"""
Mock Tally HTTP/XML server for testing and for the capstone demo.

It imitates the part of TallyPrime's XML-over-HTTP interface that the sync uses:
  * POST /  with an Export-Collection request  -> returns vouchers as XML
  * It reads SVCURRENTCOMPANY, SVFROMDATE and SVTODATE from the request.

Run on its own:   python mock_tally_server.py --port 9099
Or import start_mock_server() from another script (run_demo.py does this).

NOTE: this is a test double. The structure follows Tally's documented XML export, but
the real field names must be confirmed once on your own Tally release (see README).
"""
import argparse
import re
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from xml.sax.saxutils import escape

import mock_data


def _entry_xml(e):
    out = ["<ALLLEDGERENTRIES.LIST>",
           f"<LEDGERNAME>{escape(e['ledger'])}</LEDGERNAME>",
           f"<ISDEEMEDPOSITIVE>{'Yes' if e['debit'] else 'No'}</ISDEEMEDPOSITIVE>",
           f"<AMOUNT>{e['amount']:.3f}</AMOUNT>"]
    for b in e["bills"]:
        out.append("<BILLALLOCATIONS.LIST>"
                   f"<NAME>{escape(b['name'])}</NAME><BILLTYPE>{b['type']}</BILLTYPE>"
                   f"<AMOUNT>{b['amount']:.3f}</AMOUNT>"
                   + (f"<BILLCREDITPERIOD>{escape(b['credit'])}</BILLCREDITPERIOD>" if b["credit"] else "")
                   + "</BILLALLOCATIONS.LIST>")
    out.append("</ALLLEDGERENTRIES.LIST>")
    return "".join(out)


def voucher_xml(v):
    return ("<VOUCHER VCHTYPE=\"%s\" ACTION=\"Create\">" % escape(v["vtype"])
            + f"<DATE>{v['date']}</DATE><VOUCHERTYPENAME>{escape(v['vtype'])}</VOUCHERTYPENAME>"
            + f"<VOUCHERNUMBER>{escape(v['vno'])}</VOUCHERNUMBER>"
            + f"<PARTYLEDGERNAME>{escape(v['party'])}</PARTYLEDGERNAME>"
            + f"<NARRATION>{escape(v['narration'])}</NARRATION>"
            + f"<ISCANCELLED>{'Yes' if v['cancelled'] else 'No'}</ISCANCELLED><ISOPTIONAL>No</ISOPTIONAL>"
            + "".join(_entry_xml(e) for e in v["entries"])
            + "</VOUCHER>")


def build_import_response(request_xml: str) -> str:
    """Mimics Tally's reply to an import: counts the masters/vouchers it was sent (no data is stored)."""
    n = request_xml.count("<VOUCHER ") + request_xml.count("<LEDGER ")
    return f"<RESPONSE><CREATED>{n}</CREATED><ALTERED>0</ALTERED><ERRORS>0</ERRORS></RESPONSE>"


def build_response(request_xml: str) -> str:
    if "<TALLYREQUEST>Import Data</TALLYREQUEST>" in request_xml:
        return build_import_response(request_xml)
    def tag(name):
        m = re.search(rf"<{name}>(.*?)</{name}>", request_xml, re.S)
        return m.group(1).strip() if m else ""

    if "List of Companies" in request_xml:
        body = "".join(f"<COMPANY><NAME>{escape(c)}</NAME></COMPANY>" for c in mock_data.COMPANIES)
        return f"<ENVELOPE><BODY><DATA><COLLECTION>{body}</COLLECTION></DATA></BODY></ENVELOPE>"

    company = tag("SVCURRENTCOMPANY")
    d_from, d_to = tag("SVFROMDATE") or "00000000", tag("SVTODATE") or "99999999"
    if company not in mock_data.COMPANIES:
        return "<ENVELOPE><BODY><DATA><LINEERROR>Company not loaded in Tally</LINEERROR></DATA></BODY></ENVELOPE>"
    vouchers = [v for v in mock_data.VOUCHERS
                if v["company"] == company and d_from <= v["date"] <= d_to]
    body = "".join(voucher_xml(v) for v in vouchers)
    return f"<ENVELOPE><BODY><DATA><COLLECTION>{body}</COLLECTION></DATA></BODY></ENVELOPE>"


class _Handler(BaseHTTPRequestHandler):
    def do_POST(self):  # noqa: N802
        length = int(self.headers.get("Content-Length", 0))
        req = self.rfile.read(length).decode("utf-8", errors="replace")
        payload = build_response(req).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/xml; charset=utf-8")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def do_GET(self):  # noqa: N802  (Tally answers a plain GET with a status line)
        payload = b"<RESPONSE>TallyPrime Server is Running (mock)</RESPONSE>"
        self.send_response(200)
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    def log_message(self, *args):  # keep the console quiet
        pass


def start_mock_server(port=9099):
    server = ThreadingHTTPServer(("127.0.0.1", port), _Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return server


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=9099)
    ap.add_argument("--second-wave", action="store_true",
                    help="also serve the 3 vouchers 'posted during the week' (for the week-2 demo run)")
    args = ap.parse_args()
    if args.second_wave:
        mock_data.VOUCHERS.extend(mock_data.SECOND_WAVE)
    srv = start_mock_server(args.port)
    print(f"Mock Tally running on http://127.0.0.1:{args.port}  (Ctrl+C to stop)")
    try:
        threading.Event().wait()
    except KeyboardInterrupt:
        srv.shutdown()
