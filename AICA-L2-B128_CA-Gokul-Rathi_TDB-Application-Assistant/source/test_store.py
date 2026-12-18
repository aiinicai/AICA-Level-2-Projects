import os
import sqlite3
import tempfile

import security as sec
import tdb_core as core
from store import APPROVED, DRAFT, RETURNED, SUBMITTED, AuthError, Store


def expect(exc, fn, *a, **k):
    try:
        fn(*a, **k)
    except exc:
        return
    raise AssertionError("expected %s" % exc.__name__)


d = tempfile.mkdtemp()
key = sec.load_or_create_key(d)
assert sec.load_or_create_key(d) == key
db = os.path.join(d, "t.db")
st = Store(db, key)

# passwords and users
assert sec.password_problem("short1") and sec.password_problem("onlyletterslong") and not sec.password_problem("Good pass 2026")
st.add_user("setup", "admin", "CA Admin", "admin", "Chief key 2026", must_change=False)
st.add_user("admin", "staff1", "Reviewer", "reviewer", "Review key 2026")
st.add_user("admin", "acme", "Acme Ltd", "client", "Firm key 2026")
st.add_user("admin", "other", "Other Ltd", "client", "Second key 2026")
expect(ValueError, st.add_user, "admin", "acme", "x", "client", "Firm key 2026")
expect(ValueError, st.add_user, "admin", "bad name!", "x", "client", "Firm key 2026")
admin = st.authenticate("ADMIN ", "Chief key 2026")
assert st.authenticate("staff1", "Review key 2026")["must_change"] == 1
expect(AuthError, st.authenticate, "nobody", "x")
for i in range(5):
    expect(AuthError, st.authenticate, "other", "wrong")
expect(AuthError, st.authenticate, "other", "Second key 2026")       # locked now
st.update_user("admin", "other", unlock=True)
other = st.authenticate("other", "Second key 2026")
expect(ValueError, st.update_user, "admin", "admin", active=False)    # last admin
st.change_own_password("acme", "Firm key 2026", "Firm key 2027")
expect(AuthError, st.authenticate, "acme", "Firm key 2026")
acme = st.authenticate("acme", "Firm key 2027")
staff = st.get_user("staff1")

# cases, permissions, encryption
cid = st.create_case(acme, "Acme Robotics Pvt Ltd")
assert [c["name"] for c in st.list_cases(acme)] == ["Acme Robotics Pvt Ltd"]
assert st.list_cases(other) == [] and len(st.list_cases(staff)) == 1
expect(PermissionError, st.load_case, other, cid)
raw = sqlite3.connect(db).execute("SELECT name_enc, data_enc FROM cases").fetchone()
assert "Acme" not in raw[0] and "Acme" not in raw[1]
data, meta = st.load_case(acme, cid)
data["fund"] = {"cost": 1000}
data["review"] = {"findings": ["Satisfactory"] * 10, "reviewer": "forged"}
data["workflow"] = [{"forged": True}]
assert st.save_case(acme, cid, data)
data, _ = st.load_case(staff, cid)
assert data["fund"]["cost"] == 1000 and "review" not in data and "workflow" not in data
assert st.save_case(acme, cid, data) == []                           # no change, no log

# workflow
expect(ValueError, st.set_status, acme, cid, APPROVED)
st.set_status(acme, cid, SUBMITTED)
data["fund"]["cost"] = 5
expect(PermissionError, st.save_case, acme, cid, data)               # locked while with CA
data, meta = st.load_case(staff, cid)
expect(ValueError, st.set_status, staff, cid, APPROVED)              # review incomplete
data["review"] = {"findings": ["Satisfactory"] * 9 + ["Query to client"], "reviewer": "CA X"}
st.save_case(staff, cid, data)
expect(ValueError, st.set_status, staff, cid, APPROVED)
st.set_status(staff, cid, RETURNED, "Give loan sanction letters")
data, meta = st.load_case(acme, cid)
assert meta["status"] == RETURNED and data["workflow"][-1]["note"] == "Give loan sanction letters"
st.set_status(acme, cid, SUBMITTED)
data, _ = st.load_case(staff, cid)
data["review"]["findings"] = ["Satisfactory"] * len(core.REVIEW_CHECKS)
st.save_case(staff, cid, data)
st.set_status(staff, cid, APPROVED)
data["fund"]["cost"] = 7
expect(PermissionError, st.save_case, staff, cid, data)              # locked after approval

# packages: client -> CA office on another computer cannot self-approve
pkg = os.path.join(d, "case.tdbcase")
cid2 = st.create_case(acme, "Second Co")
d2, _ = st.load_case(acme, cid2)
st.export_package(acme, cid2, "pkg pass 1", pkg)
expect(ValueError, st.import_package, staff, pkg, "wrong pass")
d3 = tempfile.mkdtemp()
office = Store(os.path.join(d3, "o.db"), sec.load_or_create_key(d3))
office.add_user("setup", "office", "CA", "admin", "Desk key 2026", must_change=False)
ca = office.get_user("office")
ocid = office.import_package(ca, pkg, "pkg pass 1")
od, om = office.load_case(ca, ocid)
assert om["status"] == SUBMITTED and od["client"]["name"] == "Second Co"
# forged package claiming approval and a review
import base64, json
from cryptography.fernet import Fernet
forged = {"uid": "forged-1", "name": "Forged", "status": APPROVED, "data": {"review": {"findings": ["Satisfactory"] * 10}}}
salt = os.urandom(16)
tok = Fernet(sec.derive_key("pkg pass 1", salt)).encrypt(json.dumps(forged).encode())
fp = os.path.join(d, "forged.tdbcase")
json.dump({"format": "tdbcase-1", "salt": base64.b64encode(salt).decode(), "token": tok.decode()}, open(fp, "w"))
fcid = office.import_package(ca, fp, "pkg pass 1")
fd, fm = office.load_case(ca, fcid)
assert fm["status"] == SUBMITTED and "review" not in fd

# deletion, erasure, consent
expect(PermissionError, st.delete_case, staff, cid2)
st.delete_case(admin, cid2)
assert all(c["id"] != cid2 for c in st.list_cases(admin))
st.record_consent("acme", "2026-12")
st.withdraw_consent("acme")
assert {c["id"] for c in st.erasure_candidates()} == {cid, cid2}
st.purge_case(admin, cid2)
assert st.export_user_data(acme)["cases"][0]["name"] == "Acme Robotics Pvt Ltd"

# backup and wrong key
bk = os.path.join(d, "bk.db")
st.backup(admin, bk)
assert len(Store(bk, key).list_cases(admin)) == 1
expect(RuntimeError, Store, bk, Fernet.generate_key())

# audit chain
ok, msg, n = st.verify_audit()
assert ok and n > 30, msg
assert not any("Acme" in (r["detail"] or "") for r in st.audit_rows())
c = sqlite3.connect(db)
c.execute("UPDATE audit SET detail='tampered' WHERE id=5"); c.commit()
assert not st.verify_audit()[0]
c.execute("DELETE FROM audit WHERE id=6"); c.commit()
print("store tests passed (%d audit entries)" % n)
