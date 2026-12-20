import os, sys, tempfile
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from f146.db import DB, PermissionDenied
from f146 import model

def test_flow():
    d = DB(os.path.join(tempfile.mkdtemp(), "t.db"))
    d.add_user("CA Demo", "ca", "1234")
    d.login("CA Demo", "1234")
    d.add_user("Staff One", "staff", "5678")
    d.save_ca_profile({"name": "DEMO CA", "pan": "AAAPA1111A", "mrn": "123456", "firm": "Demo & Co",
                       "frn": "123456W", "address": "Panaji", "place": "Panaji", "portal_login": "ARCA123456"})
    d.login("Staff One", "5678")
    cid = d.save_client({"code": "DEMO1", "name": "DEMO HOTELS PRIVATE LIMITED", "pan": "aaacd1234e",
                         "address": "Panaji, Goa", "status": "Company", "residential_status": "Resident",
                         "email": "a@demo.example", "phone": "9000000000", "bank_ifsc": "HDFC0000001",
                         "bank_name": "Demo Bank", "bank_branch": "Panaji", "bank_bsr": "6360001", "ad_same": "Yes"})
    assert d.client(cid)["portal_login"] == "AAACD1234E"
    rid = d.save_remittee(cid, {"name": "Example Systems Ltd", "tin": "GB123", "country": "United Kingdom",
                                "address": "London", "principal_place_of_business": "United Kingdom", "trc_no": "TRC1",
                                "dtaa": "India - UK DTAA"})
    data = model.defaults_for(d.client(cid), d.remittee(rid))
    assert data["remittance"]["bank"]["bsr"] == "6360001" and data["dtaa_relief"]["trc_number"] == "TRC1"
    data["remittance"].update(currency="GBP", amount_foreign="1200", amount_inr="135000", proposed_date="2026-12-30",
                              nature="FTS", purpose_code="Other Business Services", sub_code="S1006", grossed_up="No")
    fid = d.save_form(cid, rid, data)
    try:
        d.set_status(fid, "Approved"); assert False
    except PermissionDenied:
        pass
    d.set_status(fid, "Ready for review")
    d.login("CA Demo", "1234")
    d.set_status(fid, "Approved")
    # edit after approval -> back to Draft
    d.save_form(cid, rid, data, fid=fid)
    assert d.form(fid)["status"] == "Draft"
    rec = model.assemble(d.client(cid), d.remittee(rid), d.form(fid)["data"], d.ca_profile())
    issues = model.all_issues(rec)
    assert any(i["field"] == "27(a)" for i in issues)
    name = model.folder_name(rec)
    assert name == "2026-12-30 DEMO HOTELS PRIVATE LIMITED - Example Systems Ltd - GBP 1,200.00", name
    nxt = model.new_from_last(d.form(fid)["data"])
    assert nxt["remittance"]["amount_foreign"] == "" and nxt["remittance"]["nature"] == "FTS"
    assert len(d.history(fid)) >= 4
    print("ok", len(issues), "issues;", name)

if __name__ == "__main__":
    test_flow()

def test_permissions():
    d = DB(os.path.join(tempfile.mkdtemp(), "p.db"))
    d.add_user("CA", "ca", "1234"); d.login("CA", "1234"); d.add_user("S", "staff", "1111")
    cid = d.save_client({"name": "X", "pan": "AAAAA1111A"}); rid = d.save_remittee(cid, {"name": "V"})
    fid = d.save_form(cid, rid, model.defaults_for(d.client(cid), d.remittee(rid)))
    d.set_status(fid, "Uploaded")
    d.login("S", "1111")
    for fn in (lambda: d.save_form(cid, rid, {}, fid=fid), lambda: d.delete_form(fid), lambda: d.delete_client(cid)):
        try: fn(); assert False
        except PermissionDenied: pass
    assert not d.can_edit(fid)
    new = d.save_form(cid, rid, model.new_from_last(d.form(fid)["data"]))   # template use allowed
    d.delete_form(new)                       # v5.3 (Russ): staff may delete a form they made, never approved
    assert d.form(new) is None
    d.login("CA", "1234"); other = d.save_form(cid, rid, model.new_from_last(d.form(fid)["data"])); d.login("S", "1111")
    try: d.delete_form(other); assert False                                  # ... but not the CA's form
    except PermissionDenied: pass
    d.login("CA", "1234")
    d.save_form(cid, rid, d.form(fid)["data"], fid=fid)
    assert d.form(fid)["status"] == "Uploaded" and "AFTER FILING" in d.history(fid)[-1]["detail"]
    print("permissions ok")

if __name__ == "__main__":
    test_permissions()
