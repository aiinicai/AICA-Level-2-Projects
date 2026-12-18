"""Headless check of every screen and role (run: python smoke_test.py)."""
import os, sys, tempfile
os.environ["QT_QPA_PLATFORM"] = "offscreen"
d = tempfile.mkdtemp()
os.environ["TDB_DB"] = os.path.join(d, "t.db")
from PyQt6.QtWidgets import QApplication, QLineEdit
from PyQt6.QtCore import Qt
qa = QApplication([])
import app as A, security as sec
from store import SUBMITTED, RETURNED, APPROVED

st = A.open_store(d, os.environ["TDB_DB"])
st.add_user("setup", "admin", "CA G. B. Rathi", "admin", "Chief key 2026", must_change=False)
st.add_user("admin", "staff1", "Article Assistant", "reviewer", "Review key 2026", must_change=False)
st.add_user("admin", "acme", "Acme Robotics Pvt Ltd", "client", "Firm key 2026", must_change=False)
acme, staff, admin = st.get_user("acme"), st.get_user("staff1"), st.get_user("admin")

# client prepares
w = A.MainWindow(st, acme); w.show(); qa.processEvents()
assert not w.tabs.isEnabled()
cid = st.create_case(acme, "Acme Robotics Pvt Ltd")
w.fill_list(select=cid); w.show_case(cid)
assert w.prep_editable and not w.review_editable
assert w.review.reviewer.isReadOnly() and not w.review.combos[0].isEnabled()
for cb in w.elig.boxes.values(): cb.setChecked(True)
w.fund.cost.setValue(1000); w.fund.years.setValue(2)
for r, row in enumerate([[60,20,25,0,-100,900,540,250],[80,20,25,0,150,1100,660,260],[100,20,25,55,180,1300,780,265],
                         [120,20,22,55,200,1450,870,265],[140,20,18,55,230,1550,930,262],[160,20,14,55,250,1650,990,258],
                         [180,20,9,55,260,1700,1020,255]]):
    for c, v in enumerate(row): w.proj.table.item(r, c).setText(str(v))
assert "Break-even" in w.proj.out.text() and "Y3: 51%" in w.proj.out.text(), w.proj.out.text()
w.goto(w.sens); qa.processEvents()
assert w.sens.table.rowCount() == 12 and w.sens.table.item(0, 7).text() == "Comfortable"
w.sens.custom["price"].setValue(-15); w.sens.custom["delay"].setValue(1); qa.processEvents()
assert w.sens.table.rowCount() == 13 and w.sens.table.item(1, 0).text() == "YOUR SCENARIO: price -15%, delay 1 year(s)"
w.grab().save("/tmp/c_sens.png")
w.proj.table.item(3, 0).setText("abc")
assert "Not a number" in w.proj.out.text()
w.proj.table.item(3, 0).setText("120")
for i in range(10): w.docs.table.item(i, 0).setCheckState(Qt.CheckState.Checked)

# Financials: import past figures, driver-based projection, push into Projections
from PyQt6.QtWidgets import QMessageBox, QPushButton
QMessageBox.question = staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes)
QMessageBox.information = staticmethod(lambda *a, **k: None)
import fincore as fc
last_pl = dict(sales=1000, materials=600, employee=100, other_exp=60, dep=20, fin=10, tax=50, repay=10, other_inc=0)
last_bs = dict(share_cap=200, reserves=150, term_debt=100, wc_debt=50, payables=80, other_cl=20, other_ncl=0, fixed=300,
               other_nca=30, inventory=100, receivables=150, cash=20, other_ca=0)
fdata = {"years": ["FY 2023-24", "FY 2024-25", "FY 2025-26"],
         "pl": {k: [v * 0.8, v * 0.9, v] for k, v in last_pl.items()}, "bs": {k: [v, v, v] for k, v in last_bs.items()}}
w.fin.apply_imported(fdata); w.fin.fill_suggested(); qa.processEvents()
m = w.fin.model()
assert m["proj"]["error"] is None and not [x for x in m["proj"]["warnings"] if "balance" in x], m["proj"]["warnings"]
w.fin.sub.setCurrentIndex(1); assert "Current ratio" in w.fin.analysis.toHtml()
w.fin.sub.setCurrentIndex(3); assert "Projected balance sheet" in w.fin.proj_view.toHtml()
w.goto(w.fin); qa.processEvents(); w.grab().save("/tmp/c_fin4.png")
w.fin.sub.setCurrentIndex(0); qa.processEvents(); w.grab().save("/tmp/c_fin1.png")
w.fin.sub.setCurrentIndex(2); qa.processEvents(); w.grab().save("/tmp/c_fin3.png")
w.fin.use_in_projections()
assert w.proj.table.item(0, 0).text() == "%.2f" % m["proj"]["rows"][0]["pat"] and w.proj.table.rowCount() == 8
assert w.sens.table.rowCount() >= 12
w.save_now()
assert w.b_submit.isVisible() and not w.b_approve.isVisible()
st.set_status(acme, cid, SUBMITTED); w.show_case(cid)
assert not w.prep_editable and w.client.name.isReadOnly() and not w.b_submit.isVisible()
assert w.fin.year_edits[0].isReadOnly() and not [b for b in w.fin.findChildren(QPushButton) if b.property("edits") and b.isEnabled()]
assert not (w.docs.table.item(0, 0).flags() & Qt.ItemFlag.ItemIsUserCheckable)
w.goto(w.fund); qa.processEvents(); w.grab().save("/tmp/c_client.png")
w.close()

# reviewer reviews
r = A.MainWindow(st, staff); r.show(); r.fill_list(select=cid); r.show_case(cid)
assert r.prep_editable and r.review_editable and r.b_return.isVisible() and r.b_approve.isVisible()
for cb in r.review.combos: cb.setCurrentText("Satisfactory")
r.review.combos[5].setCurrentText("Query to client")
r.review.reviewer.setText("CA G. B. Rathi")
r.save_now()
st.set_status(staff, cid, RETURNED, "Please give the sanction letter of the existing term loan."); r.show_case(cid)
r.goto(r.review); qa.processEvents(); r.grab().save("/tmp/c_review.png")
r.close()

# client sees the query, answers, resubmits
w = A.MainWindow(st, acme); w.show(); w.fill_list(select=cid); w.show_case(cid)
assert w.prep_editable and "sanction letter" in w.note_lbl.text()
qa.processEvents(); w.grab().save("/tmp/c_returned.png")
w.docs.table.item(11, 2).setText("Sanction letter attached"); w.save_now()
st.set_status(acme, cid, SUBMITTED); w.close()

r = A.MainWindow(st, staff); r.show(); r.fill_list(select=cid); r.show_case(cid)
r.review.combos[5].setCurrentText("Satisfactory"); r.save_now()
st.set_status(staff, cid, APPROVED); r.show_case(cid)
assert not r.prep_editable and not r.review_editable and r.b_reopen.isVisible()
rep = A.build_report(r.report_data()) if hasattr(A, "build_report") else __import__("tabs").build_report(r.report_data())
assert "Sensitivity analysis" in rep and "YOUR SCENARIO" in rep and "Approved for submission" in rep and "Review history" in rep and "sanction letter" in rep and "Financial statements, analysis and projections" in rep and "Projected balance sheet" in rep
out = os.path.join(d, "r.pdf"); __import__("tabs").write_pdf(rep, out); print("pdf bytes", os.path.getsize(out))
r.close()

# admin screens
a = A.MainWindow(st, admin); a.show(); a.fill_list(select=cid); a.show_case(cid)
u = A.UsersDialog(a, st, admin); u.show(); qa.processEvents(); u.grab().save("/tmp/c_users.png"); u.close()
ad = A.AuditDialog(a, st, admin); ad.resize(1100, 600); ad.show(); qa.processEvents(); ad.grab().save("/tmp/c_audit.png")
assert ad.table.rowCount() > 20; ad.close()
cd = A.ConsentDialog(st); cd.show(); qa.processEvents(); cd.grab().save("/tmp/c_consent.png"); cd.close()
sd = A.SettingsDialog(a, st, admin); v0 = A.notice_version(st); sd.contact.setText("Ms X, privacy@firm.in, 020-1234"); sd._ok()
assert A.notice_version(st) != v0
import sqlite3, json
v1 = os.path.join(d, "cases.db"); c = sqlite3.connect(v1)
c.execute("CREATE TABLE cases (id INTEGER PRIMARY KEY, name TEXT, data TEXT, updated REAL)")
c.execute("INSERT INTO cases (name, data, updated) VALUES (?,?,?)", ("Old Co", json.dumps({"client": {"name": "Old Co"}}), 0)); c.commit(); c.close()
assert a.import_v1_file(v1) == 1 and any(x["name"] == "Old Co" for x in st.list_cases(admin))
a.close()
ok, msg, n = st.verify_audit(); assert ok, msg
print(msg)
print("smoke ok")
