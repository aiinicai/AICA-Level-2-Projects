import json, os, sys, glob
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["HOME"] = "/tmp/vs_test_home"
import shutil; shutil.rmtree("/tmp/vs_test_home", ignore_errors=True)
from vsparser import config
from vsparser.session import Session
S = os.path.join(os.path.dirname(__file__), "samples")
meta = json.load(open(S + "/meta.json"))
cs = config.load_client("Sharma Retail"); cs["gstin"] = meta["CLIENT"]; cs["name"] = "Sharma Retail Pvt Ltd"
cs["fy_start"], cs["fy_end"] = "2025-04-01", "2026-03-31"
config.save_client("Sharma Retail", cs)
ses = Session("Sharma Retail")
files = ["inv1_intra.pdf", "inv2_inter.pdf", "inv3_wrong.pdf", "inv1_dup.pdf", "inv5_einvoice.pdf", "scan_inv2.png",
         "bank_ruled.pdf", "bank_text.pdf", "bank_missing_row.pdf", "bank.csv"]
ids = ses.add_files([f"{S}/{f}" for f in files])
print("added", ids)
for i in ids:
    d = ses.process(i)
    x = d["data"]
    if d["kind"] == "invoice":
        print(f"\n[{d['name']}] {d['kind']} {d['status']} via {d['method']}")
        print("  ", {k: x.get(k) for k in ("supplier_name","supplier_gstin","invoice_no","invoice_date","place_of_supply","taxable_value","cgst","sgst","igst","total")}, "lines", len(x.get("lines", [])))
    else:
        print(f"\n[{d['name']}] {d['kind']} {d['status']} via {d['method']} acct={x.get('account_no')} bank={x.get('bank')} open={x.get('opening')} close={x.get('closing')} n={len(x['txns'])}")
        for t in x["txns"][:8]: print("   ", t["date"], t["debit"], t["credit"], t["balance"], t["kind"], t["party"], "|", t["narration"][:45], "->", t["ledger"])
    for it in d["issues"]: print("   ", it["level"].upper(), it["code"], it["msg"][:130])
