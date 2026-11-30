import json, os, sys, shutil, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["HOME"] = "/tmp/vs_test_home3"; shutil.rmtree("/tmp/vs_test_home3", ignore_errors=True)
from vsparser import config, llm as llmmod, cli
from vsparser.session import Session
S = os.path.join(os.path.dirname(__file__), "samples"); meta = json.load(open(S + "/meta.json"))
cs = config.load_client("T"); cs.update(gstin=meta["CLIENT"], fy_start="2025-04-01", fy_end="2026-03-31", create_missing_ledgers=True,
                                       default_bank_ledger="HDFC Current A/c"); config.save_client("T", cs)
ses = Session("T")
ids = ses.add_files([S + "/inv1_intra.pdf", S + "/bank_ruled.pdf"])
for i in ids: ses.process(i); ses.approve(i)
out = ses.build_tally(True)
print("new ledgers:", out["new_ledgers"], "| vouchers:", out["n_vouchers"], "| skipped:", out["skipped"])
import xml.etree.ElementTree as ET
ET.fromstring(out["masters_xml"]); ET.fromstring(out["vouchers_xml"])
m = out["masters_xml"]
print("masters well-formed;", "GST head set:", "<GSTDUTYHEAD>Central Tax</GSTDUTYHEAD>" in m, "| party GSTIN present:", meta["SUP_MH"] in m)
# --- cloud path with a faked HTTP layer: confirm preview gate + that only masked text leaves
sent = []
import requests
class R:
    status_code = 200
    def json(self): return {"content": [{"type": "text", "text": "{\"invoice_no\": \"X\"}"}]}
requests.post = lambda url, **k: (sent.append((url, k)), R())[1]
g = config.load_global(); g["llm_mode"] = "cloud"; config.save_global(g); config.set_api_key("sk-test")
ses2 = Session("T"); ses2.confirm_send = lambda masked, summ: (print("preview shown; masked items:", summ), False)[1]
r = ses2._llm_call("invoice", f"Invoice ABCDE1234F GSTIN {meta['CLIENT']} a/c 912010055667788", "t.pdf")
print("declined by user -> nothing sent:", r is None and not sent)
ses2.confirm_send = lambda masked, summ: True
ses2._llm_call("invoice", f"Invoice ABCDE1234F GSTIN {meta['CLIENT']} a/c 912010055667788", "t.pdf")
body = json.dumps(sent[0][1]["json"]); print("cloud request went to", sent[0][0], "| raw ids in payload:", any(x in body for x in ("ABCDE1234F", meta["CLIENT"], "912010055667788")))
cs = config.load_client("T"); cs["never_cloud"] = True; config.save_client("T", cs)
print("per-client cloud lock ->", Session("T").llm().mode)
# --- CLI
print("--- CLI"); cli.main(["--client", "T2", "--folder", S + "/inv2_inter.pdf", "--folder", S + "/bank.csv", "--excel", "/tmp/cli.xlsx", "--approve-clean"])
