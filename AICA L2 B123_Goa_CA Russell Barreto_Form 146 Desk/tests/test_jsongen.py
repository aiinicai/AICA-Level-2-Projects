import json, os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from f146 import jsongen
import demo_data

def test():
    rec = demo_data.sample_record()
    rec["remittance"].update(nature="FTS", purpose_code="Other Business Services", country="United Kingdom", currency="GBP")
    rec["remittee"]["country"] = "United Kingdom"
    data, probs = jsongen.to_portal(rec)
    assert data["form19bf8Purposecode"] == 10 and isinstance(data["form19bf8RemittaceCntry"], int), data
    assert data["form19bf8Currency"] == "GBP" and data["form19bf8ProposedDate"] == "2026-11-20"
    assert data["form19bf8RemitanceAcc"] == "Y" and data["form19bf8RateDTAA"] == 10
    assert data["form19bf8RateTDS"] == "1" and data["form19bf8AmtPayableFore1"] == 13500
    assert all(v not in ("", None) for v in data.values())
    print(len(data), "fields; problems:", probs)
    print(json.dumps({k: data[k] for k in list(data)[:12]}, indent=0)[:600])
    print(jsongen.file_name("ARCA123456"))   # dummy login only

if __name__ == "__main__":
    test()

def test_roundtrip():
    from f146.db import DB
    from f146 import importers, model
    rec = demo_data.sample_record()
    rec["remittance"].update(nature="FTS", purpose_code="Other Business Services", country="UK", currency="GBP")
    rec["remittee"]["country"] = "UK"
    data, _ = jsongen.to_portal(rec)
    d = DB(os.path.join(tempfile.mkdtemp(), "i.db")); d.add_user("CA", "ca", "1234"); d.login("CA", "1234")
    res = importers.import_records(d, [(*importers.from_portal_json(data), "import:json")])
    f = d.form(res[0]["form_id"])
    assert f["status"] == "Filed" and f["data"]["remittance"]["purpose_code"] == "Other Business Services"
    c, r = d.client(f["client_id"]), d.remittee(f["remittee_id"])
    again, _ = jsongen.to_portal(model.assemble(c, r, f["data"], dict(rec["accountant"])))
    diff = {k: (data.get(k), again.get(k)) for k in set(data) | set(again) if data.get(k) != again.get(k) and k != "form19bf8CertDate"}
    assert not diff, diff
    print("roundtrip ok")

if __name__ == "__main__":
    test_roundtrip()
