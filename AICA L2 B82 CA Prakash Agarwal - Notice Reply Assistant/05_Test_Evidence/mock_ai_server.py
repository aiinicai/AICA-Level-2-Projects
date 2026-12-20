"""Local OpenAI-compatible mock server used only to test the AI pipeline end to end."""
import json, re, sys
from http.server import BaseHTTPRequestHandler, HTTPServer
LOG = sys.argv[1]
class H(BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        prompt = body["messages"][-1]["content"]; system = body["messages"][0]["content"]
        with open(LOG, "a") as f:
            f.write(json.dumps({"has_real_gstin": "19ABCPD1234E1Z5" in prompt, "has_name": "Sunrise Hardware" in prompt,
                                "tokens": sorted(set(re.findall(r"\[[A-Z]+_\d+\]", prompt))), "skill_in_system": "<skill>" in system}) + "\n")
        if "return ONLY a JSON" in prompt:
            out = json.dumps({"summary": "Scrutiny notice to [NAME_1] ([GSTIN_1]) for F.Y. 2023-24 raising four discrepancies.",
              "issues": [{"no": 1, "issue": "Outward supplies in GSTR-1 exceed GSTR-3B by Rs. 5,51,800.", "amount": "Rs. 99,324", "provision": "Section 61", "documents_needed": ["GSTR-1 vs GSTR-3B reconciliation"], "possible_lines_of_reply": ["Credit notes adjusted in a later return"]},
                         {"no": 2, "issue": "ITC in GSTR-3B exceeds GSTR-2B by Rs. 64,365.", "amount": "Rs. 64,365", "provision": "Section 16(2)(aa)", "documents_needed": ["Supplier-wise ITC reconciliation"], "possible_lines_of_reply": ["Supplier filed late"]},
                         {"no": 3, "issue": "ITC of Rs. 38,700 from supplier [GSTIN_2] cancelled retrospectively.", "amount": "Rs. 38,700", "provision": None, "documents_needed": ["Invoices, payment proof"], "possible_lines_of_reply": ["Supplier active on invoice date"]},
                         {"no": 4, "issue": "Interest under Section 50 not paid.", "amount": None, "provision": "Section 50", "documents_needed": [], "possible_lines_of_reply": []}],
              "missing_information": ["Date of service of the notice"], "red_flags": []})
        else:
            out = ("To,\nThe State Tax Officer\nExample Charge, Siliguri\n\nFrom,\n[NAME_1]\nGSTIN: [GSTIN_1]\n\n"
                   "**Subject:** Reply in Form GST ASMT-11 to the notice in Form GST ASMT-10 for F.Y. 2023-24\n\n"
                   "**Reference:** Notice No. ASMT10/EXM/2026-27/0457 dated 10.12.2026, DIN 20261210WB000000457A\n\nRespected Sir/Madam,\n\n"
                   "We refer to the above notice issued under Section 61 and submit our reply on behalf of [NAME_1].\n\n"
                   "## Preliminary submissions\n\n1. This reply is without prejudice, and the taxpayer reserves the right to make further submissions.\n\n"
                   "## Issue-wise reply\n\n### Issue 1: Outward supply mismatch\n\nThe difference of Rs. 5,51,800 arises from credit notes issued in March 2024, reported in Table 9B of GSTR-1 and adjusted in GSTR-3B for April 2024. No tax is short paid. The reconciliation is at Annexure A-1 and the credit notes at Annexure A-2.\n\n"
                   "### Issue 2: Excess input tax credit\n\n[CLIENT'S EXPLANATION AND SUPPORTING FIGURES - TO BE ADDED]\n\n"
                   "## Documents enclosed\n\n1. Reconciliation of GSTR-1 and GSTR-3B for F.Y. 2023-24\n2. Copies of credit notes\n\n"
                   "## Prayer\n\nWe request that the explanation be accepted and an order in Form GST ASMT-12 be issued, and that a personal hearing be granted before any adverse view.\n\n"
                   "Yours faithfully,\n\nFor [NAME_1]\n\nAuthorised Signatory\nDate: 05.01.2027\nPlace: Siliguri")
        data = json.dumps({"choices": [{"message": {"content": out}}]}).encode()
        self.send_response(200); self.send_header("content-type", "application/json"); self.end_headers(); self.wfile.write(data)
HTTPServer(("127.0.0.1", 8765), H).serve_forever()
