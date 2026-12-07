import json, os, sys, threading, http.server, shutil
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["HOME"] = "/tmp/vs_test_home2"; shutil.rmtree("/tmp/vs_test_home2", ignore_errors=True)
from vsparser import config
from vsparser.session import Session
S = os.path.join(os.path.dirname(__file__), "samples"); meta = json.load(open(S + "/meta.json"))
LEDGER_XML = f"""<ENVELOPE><BODY><DATA><COLLECTION>
<LEDGER NAME="Pioneer Packaging Pvt. Ltd."><PARENT TYPE="String">Sundry Creditors</PARENT><PARTYGSTIN>{meta['SUP_MH']}</PARTYGSTIN></LEDGER>
<LEDGER NAME="Bengal Bolts and Company"><PARENT>Sundry Creditors</PARENT></LEDGER>
<LEDGER NAME="Sharma Retail Private Limited"><PARENT>Sundry Debtors</PARENT></LEDGER>
<LEDGER NAME="Swiggy"><PARENT>Indirect Expenses</PARENT></LEDGER>
<LEDGER NAME="HDFC Bank A/c"><PARENT>Bank Accounts</PARENT></LEDGER>
<LEDGER NAME="Purchases"><PARENT>Purchase Accounts</PARENT></LEDGER>
<LEDGER NAME="Input CGST"><PARENT>Duties &amp; Taxes</PARENT></LEDGER><LEDGER NAME="Input SGST"><PARENT>Duties &amp; Taxes</PARENT></LEDGER>
<LEDGER NAME="Input IGST"><PARENT>Duties &amp; Taxes</PARENT></LEDGER><LEDGER NAME="Round Off"><PARENT>Indirect Expenses</PARENT></LEDGER>
<LEDGER NAME="Cash"><PARENT>Cash-in-Hand</PARENT></LEDGER><LEDGER NAME="Bank Charges"><PARENT>Indirect Expenses</PARENT></LEDGER>
<LEDGER NAME="Interest Received"><PARENT>Indirect Incomes</PARENT></LEDGER><LEDGER NAME="Suspense"><PARENT>Suspense A/c</PARENT></LEDGER>
</COLLECTION></DATA></BODY></ENVELOPE>"""
GOT = {"tally": [], "llm": []}
class H(http.server.BaseHTTPRequestHandler):
    def log_message(self, *a): pass
    def do_POST(self):
        body = self.rfile.read(int(self.headers["Content-Length"])).decode()
        if self.path == "/api/generate":
            GOT["llm"].append(body)
            if "KF/2526/77" in body:
                import re as _re
                toks = _re.findall(r"\[GSTIN_\d+\]", body)   # the model only ever sees tokens; it echoes them back
                resp = json.dumps({"response": json.dumps({"supplier_name": "Kaveri Fabricators LLP", "supplier_gstin": toks[0] if toks else None,
                  "buyer_gstin": toks[1] if len(toks) > 1 else None, "invoice_no": "KF/2526/77", "invoice_date": "2025-12-09",
                  "place_of_supply": "27", "taxable_value": 40000, "cgst": 3600, "sgst": 3600, "igst": 0, "total": 47200, "lines": []})})
            else:
                resp = json.dumps({"response": "{}"})
        elif "VSLedgers" in body: resp = LEDGER_XML
        elif "VSCompanies" in body: resp = "<ENVELOPE><COLLECTION><COMPANY NAME='Sharma Retail 25-26'/></COLLECTION></ENVELOPE>"
        else:
            GOT["tally"].append(body); n = body.count("<VOUCHER ") + body.count("<LEDGER NAME")
            resp = f"<RESPONSE><CREATED>{n}</CREATED><ALTERED>0</ALTERED><ERRORS>0</ERRORS></RESPONSE>"
        b = resp.encode(); self.send_response(200); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
srv = http.server.HTTPServer(("127.0.0.1", 9911), H); threading.Thread(target=srv.serve_forever, daemon=True).start()

cs = config.load_client("Sharma"); cs.update(gstin=meta["CLIENT"], name="Sharma Retail Private Limited", fy_start="2025-04-01", fy_end="2026-03-31",
     tally_port=9911, default_bank_ledger="HDFC Bank A/c", tally_company="Sharma Retail 25-26")
config.save_client("Sharma", cs)
g = config.load_global(); g.update(llm_mode="local", local_url="http://127.0.0.1:9911"); config.save_global(g)
ses = Session("Sharma")
print("companies:", __import__("vsparser.tally", fromlist=["x"]).fetch_companies("127.0.0.1", 9911))
print("synced ledgers:", ses.sync_tally())
names = ["inv1_intra.pdf", "inv2_inter.pdf", "inv3_wrong.pdf", "inv_odd.pdf", "bank_ruled.pdf"]
ids = ses.add_files([f"{S}/{n}" for n in names])
for i in ids:
    d = ses.process(i); x = d["data"]
    print(f"\n{d['name']}: {d['status']} via {d['method']}  party_ledger={x.get('party_ledger')!r} ({x.get('party_how')}) purchase={x.get('purchase_ledger')}")
    for it in d["issues"]:
        if it["level"] != "info": print("   ", it["level"], it["code"], it["msg"][:110])
odd = [b for b in GOT["llm"] if "KF/2526/77" in b][0]
print("\nLLM calls:", len(GOT["llm"]), "| odd-invoice prompt leaked any raw identifier?", any(x in odd for x in ("9822012345", "912010055667788", "AAGFK7788L", "UTIB0001234", meta["CLIENT"])))
print("masked text the model saw:", odd[odd.find("INVOICE TEXT"):][:520].replace(chr(10), " | "))
print("audit:", [a["detail"][:90] for a in ses.db.audit() if a["action"] == "llm_send"][:2])
bank = [d for d in ses.db.list_docs("bank")][0]
print("\nbank ledgers auto:", [(t["narration"][:22], t["ledger"], t["ledger_how"]) for t in bank["data"]["txns"]])
# user fixes remaining bank ledgers, learn mapping
for idx, t in enumerate(bank["data"]["txns"]):
    if not t["ledger"]: ses.set_txn_ledger(bank["id"], [idx], "Suspense", learn=False)
for d in ses.db.list_docs():
    ses.approve(d["id"]) if d["status"] != "error" or d["kind"] == "bank" else None
print("approved:", [(d["name"], d["approved"]) for d in ses.db.list_docs()])
out = ses.build_tally(True)
print("\nvouchers:", out["n_vouchers"], "new ledgers:", out["new_ledgers"]); print("skipped:", out["skipped"])
open("/tmp/vouchers.xml", "w").write(out["vouchers_xml"]); 
import xml.etree.ElementTree as ET; ET.fromstring(out["vouchers_xml"]); print("voucher XML well-formed; bytes", len(out["vouchers_xml"]))
# balance check on each voucher: AMOUNT sums to zero
for v in ET.fromstring(out["vouchers_xml"]).iter("VOUCHER"):
    tot = sum(float(a.text) for a in v.iter("AMOUNT") if a.getparent is None) if False else sum(float(e.find("AMOUNT").text) for e in v.findall("ALLLEDGERENTRIES.LIST"))
    assert abs(tot) < 0.005, ("unbalanced", v.attrib, tot)
print("all vouchers balanced")
res = ses.post_to_tally(out); print("post:", {k: (v["created"], v["errors"]) for k, v in res.items()})
ses.load_2b(S + "/gstr2b.json")
for r in ses.reconcile(): print("  recon:", r["supplier"], r["inv_no"] or r["b2b_inv_no"], "->", r["status"], "|", r["action"])
p = ses.export_excel("/tmp/out.xlsx"); print("excel:", p, os.path.getsize(p))
import openpyxl; wb = openpyxl.load_workbook(p); print(wb.sheetnames)
