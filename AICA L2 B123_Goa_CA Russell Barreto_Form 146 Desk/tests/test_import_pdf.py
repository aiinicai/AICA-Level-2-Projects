"""Filed Form 146 PDF -> DB -> utility JSON, on real portal downloads kept OUTSIDE the project
(F146_SAMPLES, default /home/user/samples). Skipped when the samples are absent."""
import os, re, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from f146.db import DB
from f146 import importers, model, jsongen

SAMPLES = os.environ.get("F146_SAMPLES", "/home/user/samples")


def test():
    if not os.path.exists(f"{SAMPLES}/146_filed_a.pdf"):
        print("skip: no samples"); return
    d = DB(os.path.join(tempfile.mkdtemp(), "i.db")); d.add_user("CA", "ca", "1234"); d.login("CA", "1234")
    items = [(*importers.from_pdf(f"{SAMPLES}/146_filed_{n}.pdf"), "import:pdf") for n in "ab"]
    res = importers.import_records(d, items)
    assert res[0]["new_client"] and not res[1]["new_client"] and not res[1]["new_remittee"], res
    f = d.form(res[0]["form_id"])
    assert f["status"] == "Filed" and re.fullmatch(r"\d{15}", f["data"]["ack_no"] or "")
    rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"],
                         {"name": "X", "pan": "AAAPX1234X", "mrn": "123456", "firm": "F", "frn": "123456W",
                          "address": "A", "place": "P"})
    data, probs = jsongen.to_portal(rec)
    assert not probs, probs
    exp = {"form19bf8RemiteeCountry": 2, "form19bf8Currency": "USD", "form19bf8AmtPayableFore": 6919.5,
           "form19bf8AmtPayableInd": 649465, "form19bf8GrossedTax": "Y", "form19bf8RateTDS": "2",
           "form19bf8RateDTAA": 15}
    assert re.fullmatch(r"\d{8}[A-Z]{6}\d{4}", data.get("form19bf8BSCcodeTDS", "")), "UDIN shape"
    bad = {k: (v, data.get(k)) for k, v in exp.items() if data.get(k) != v}
    assert not bad, bad
    print("ok pdf roundtrip:", len(data), "fields")


if __name__ == "__main__":
    test()
