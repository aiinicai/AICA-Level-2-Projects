"""v5.1 tests (Russ's 15 fixes of 20 Dec 2026), dummy data only. Run: python tests/test_v51.py (offscreen).
Uses the capstone demo set, so the sample files tested are the ones dropped in the demo."""
import io
import json
import os
import re
import sys
import tempfile
import zipfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QSettings, QTimer  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())   # never touch the real settings
app = QApplication.instance() or QApplication([])

import capstone_demo  # noqa: E402
from capstone_demo import SAMPLE  # noqa: E402
from f146 import jsongen, model, pipeline, sorter, theme, ui, upload_ui  # noqa: E402

OPENED, EDITORS = [], []
ui.open_path = OPENED.append           # tests never open a folder or a PDF on the desktop


class Answers:
    """Close every message box (offscreen nobody can click) and answer input boxes."""

    def __init__(self, button=QMessageBox.Yes, text="test reason"):
        self.button, self.seen = button, []
        self.t = QTimer()
        self.t.timeout.connect(self.tick)
        self.t.start(40)
        self._keep = ui.QInputDialog.getText
        ui.QInputDialog.getText = staticmethod(lambda *a, **k: (text, True))

    def tick(self):
        for w in app.topLevelWidgets():
            if isinstance(w, QMessageBox) and w.isVisible():
                self.seen.append(w.text())
                b = w.button(self.button) or w.button(QMessageBox.Ok) or w.defaultButton()
                (b.click() if b else w.done(0))

    def stop(self):
        self.t.stop()
        ui.QInputDialog.getText = self._keep


def setup():
    ready = tempfile.mkdtemp()
    d, ids = capstone_demo.build(ready)
    S = os.path.join(ready, "Demo data", "Sample files to drop")
    root = d.ca_profile()["download_root"]
    return d, ids, S, root


def rec_of(d, fid):
    f = d.form(fid)
    return model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())


def test_model():
    d, ids, S, root = setup()
    # 4. checks ordered errors > warnings > notes, with a count line
    iss = model.all_issues(rec_of(d, ids[0]))
    lv = [i["level"] for i in iss]
    assert lv == sorted(lv, key=lambda x: {"error": 0, "warn": 1, "info": 2}[x]) and "error" in lv, lv
    line = model.issue_count_line(iss)
    assert re.fullmatch(r"\d+ errors? · \d+ warnings? · \d+ notes?", line), line
    assert model.issue_count_line([{"level": "error"}, {"level": "warn"}, {"level": "info"}]) == \
        "1 error · 1 warning · 1 note"
    # 5. realistic 28e natures in the demo, never "Dummy nature"
    natures = {d.form(i)["data"]["dtaa_relief"]["nature"] for i in ids}
    assert natures == set(capstone_demo.NATURES), natures
    # 6. 28 = No: a warning, and the JSON keeps what it had (nothing is cleared)
    r = rec_of(d, ids[1])
    r["dtaa_relief"]["claimed"] = "No"
    w = model.check_relief(r)
    assert w and w[0]["level"] == "warn" and "28a–28g are filled" in w[0]["msg"], w
    assert any(i["field"] == "28" for i in model.all_issues(r))
    assert r["dtaa_relief"]["trc_number"] and r["dtaa_relief"]["nature"]          # nothing cleared
    # 3. TDS not entered vs nil
    r = rec_of(d, ids[1])
    r["tds"]["amount"] = ""
    assert model.udin_amounts(r)[0] == "" and model.udin_particulars(r, {})["1. Tax deducted at source (INR)"] \
        == model.TDS_NOT_ENTERED
    r["tds"]["amount"] = "0"
    assert model.udin_amounts(r)[0] == "0"
    # 1. last form for the remittee: never itself, only completed or filed
    f3, f8 = d.form(ids[2]), d.form(ids[7])               # both Specimen GmbH; #3 Ready for review, #8 Filed
    assert f3["remittee_id"] == f8["remittee_id"]
    assert d.last_form_for_remittee(f3["remittee_id"], exclude=ids[2], completed=True)["id"] == ids[7]
    assert d.last_form_for_remittee(f8["remittee_id"], exclude=ids[7], completed=True) is None
    assert d.last_form_for_remittee(d.form(ids[0])["remittee_id"], exclude=ids[0], completed=True) is None
    # 12. New 146 from this: what repeats is copied, the per-remittance entries are blank, linked, Draft
    new = d.redo_form(ids[7], "funds not sent in time")
    n, o = d.form(new), d.form(ids[7])
    nd = n["data"]
    assert n["status"] == "Draft" and n["redo_of"] == ids[7] and not n["ack_no"] and not n.get("udin"), n
    for path in ("udin", "cert_date", "remittance.proposed_date", "remittance.amount_foreign", "remittance.amount_inr",
                 "taxability_act.taxable_income", "taxability_act.tax_liability", "dtaa_relief.taxable_income",
                 "dtaa_relief.tax_liability", "dtaa.A.amount", "tds.amount", "tds.net_foreign", "tds.net_inr",
                 "tds.date"):
        assert ui.get(nd, path) == "", (path, ui.get(nd, path))
    assert not nd["against"]["invoices"] and not nd.get("ack_no") and model.against_of(nd)[1] == []
    for path in ("remittance.nature", "remittance.purpose_code", "remittance.sub_code", "taxability_act.section",
                 "taxability_act.rate", "dtaa_relief.nature", "dtaa_relief.article", "tds.rate"):
        assert ui.get(nd, path) == ui.get(o["data"], path) != "", path
    # 11 / 13. close: CA only, reason needed, logged; a closed form cannot be edited
    try:
        d.close_form(ids[6], "not completed", " ")
        assert False
    except ValueError:
        pass
    d.close_form(ids[6], "not completed", "client did not remit")
    f7 = d.form(ids[6])
    assert f7["closed_kind"] == "not completed" and f7["closed_at"] and not d.can_edit(ids[6])
    assert any(h["action"] == "closed: not completed" for h in d.history(ids[6]))
    assert ui.status_label(f7) == "Closed – not completed"
    d.reopen_form(ids[6])
    assert not d.form(ids[6])["closed_at"] and d.can_edit(ids[6])
    d.login("Demo Staff", "5678")
    try:
        d.close_form(ids[6], "rejected", "x")
        assert False, "staff must not close a form"
    except Exception as e:   # noqa: BLE001
        assert "CA" in str(e) or e.__class__.__name__ == "PermissionDenied", e
    d.login("Demo CA", "1234")
    print("ok v5.1 model: checks order, 28e, 28 = No, TDS not entered, last filing, New 146, close")


def test_batch_zip():
    d, ids, S, root = setup()
    forms = [d.form(ids[3]), d.form(ids[4])]       # #4 and #5: completed, UDIN checked
    for f in forms:
        f.update(next(x for x in d.forms() if x["id"] == f["id"]))
    res = upload_ui.write_batch_zips(d, forms, root)
    assert len(res) == 1
    z = res[0]
    name = os.path.basename(z["path"])
    assert re.fullmatch(r"[A-Za-z0-9_-]+\.zip", name) and name.endswith(f"_batch{z['batch']}.zip"), name
    with zipfile.ZipFile(z["path"]) as zf:
        names = zf.namelist()
        assert len(names) == 2 == len(set(names)) and all("/" not in n for n in names), names
        assert [n.rsplit("_", 1)[1] for n in names] == [f"{ids[3]}.json", f"{ids[4]}.json"], names
        for (fid, jname) in z["members"]:
            f = d.form(fid)
            inzip = zf.read(jname)
            with open(os.path.join(root, f["folder"], jname), "rb") as fh:
                assert fh.read() == inzip                       # the same bytes as the form's own JSON
            single = os.path.join(tempfile.mkdtemp(), "single.json")
            jsongen.write(rec_of(d, fid), single)
            with open(single, "rb") as fh:
                assert json.loads(fh.read()) == json.loads(inzip)   # same as Write JSON only (bar the time stamp)
            assert d.form(fid)["batch_id"] == z["batch"]
    # above 40 forms the ZIP is split
    keep = upload_ui.ZIP_MAX
    upload_ui.ZIP_MAX = 1
    try:
        res = upload_ui.write_batch_zips(d, forms, root)
    finally:
        upload_ui.ZIP_MAX = keep
    assert len(res) == 2 and all("_part" in os.path.basename(r["path"]) for r in res), res
    assert upload_ui.ZIP_MAX == 40
    print("ok v5.1 batch ZIP: one ZIP, JSONs at the top, same bytes, unique names, split above 40")


def test_screens():
    d, ids, S, root = setup()
    A = Answers()
    w = ui.MainWindow(d)
    ft, tr = w.filing, w.forms
    names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
    assert "Tracker" not in names and names[0] == "Forms", names

    # ---- 14. merged Forms tab: groups, folding, double-click opens the form, folder, filters, menu, billing
    opened = []
    keep_open = ui.open_editor
    ui.open_editor = lambda db, parent, fid=None, template=None: opened.append((fid, template)) or fid
    tr.reload()
    rows = {g: [tr.ids[i] for i in range(len(tr.ids)) if tr.ids[i] and tr.row_group[i] == g] for g in tr.GROUPS}
    assert set(rows["To do"]) == set(ids[:5]) | {ids[8]} and rows["At the portal"] == [ids[5], ids[6]], rows
    assert rows["Done"] == [ids[7]] and not rows["Closed – not completed"] and not rows["Closed – rejected"], rows
    hidden = {g: all(tr.table.isRowHidden(i) for i in range(len(tr.ids)) if tr.ids[i] and tr.row_group[i] == g)
              for g in ("Done",)}
    assert hidden["Done"] and not tr.table.isRowHidden(tr.ids.index(ids[0]))
    r = tr.ids.index(ids[5])
    tr._double(tr.table.model().index(r, 1))              # double-click a form ALWAYS opens the form
    assert opened[-1] == (ids[5], None), opened
    r = tr.ids.index(ids[7])                               # in folded Done: show it, then double-click
    tr._double(tr.table.model().index(tr.group_row["Done"], 0))
    assert not tr.table.isRowHidden(tr.ids.index(ids[7]))
    tr._double(tr.table.model().index(tr.ids.index(ids[7]), 3))
    assert opened[-1] == (ids[7], None), opened
    tr.table.selectRow(tr.ids.index(ids[7]))
    n = len(OPENED)
    tr.open_folder()
    assert len(OPENED) == n + 1 and OPENED[-1].endswith(d.form(ids[7])["folder"]), OPENED[-1:]
    tr.table.selectRow(tr.ids.index(ids[0]))               # a Draft: its folder is made now
    tr.open_folder()
    assert os.path.isdir(OPENED[-1])
    m = tr._fill_menu(ui.QMenu(tr), ids[7])
    acts = {a.text(): a.isEnabled() for a in m.actions() if a.text()}
    assert acts["Open form"] and acts["Open folder"] and acts["Duplicate"] and acts["Copy billing particulars"]
    assert not acts["Reopen (undo close)..."] and acts["Delete form..."], acts
    # billing on Done
    tr.table.selectRow(tr.ids.index(ids[7]))
    tr.mark_billed(True)
    assert d.form(ids[7])["billed_at"]
    tr.bill_filter.setCurrentText("Unbilled")
    assert ids[7] not in tr.ids
    tr.bill_filter.setCurrentText("All")
    tr.table.selectRow(tr.ids.index(ids[0]))               # not done: no billing
    tr.mark_billed(True)
    assert not d.form(ids[0])["billed_at"]
    # status filter
    tr.filter.setCurrentText("Draft")
    assert {x for x in tr.ids if x} == {f["id"] for f in d.forms() if f["status"] == "Draft"}
    tr.filter.setCurrentText("All")
    # dark and light mode redraw
    for mode in ("dark", "light"):
        theme.apply(app, mode)
        tr.reload()
        ft.reload()
        assert tr.table.rowCount() == len(tr.ids)
    ui.open_editor = keep_open

    # ---- 2 / 7. editor: live checks, count line, staff review blocked
    e = ui.FormEditor(d, ids[0], w)
    head = e.issues.item(0).text()
    assert re.fullmatch(r"\d+ errors? · \d+ warnings? · \d+ notes?", head), head
    levels = [e.issues.item(i).text().split()[0] for i in range(1, e.issues.count())]
    assert levels == sorted(levels, key=lambda x: {"ERROR": 0, "WARN": 1, "INFO": 2}[x]), levels
    e.fields["remittance.sub_code"].set(capstone_demo.rbi.subcodes("Other Business Services")[0])
    e.fields["taxability_act.tax_liability"].w.setText("")
    assert e._check_timer.isActive()
    QTest.qWait(700)
    assert e.issues.item(0).text() != head, (head, e.issues.item(0).text())     # checks followed the typing
    # 28e hint, 28 = No greys out 28a-28g and keeps their values
    assert e.fields["dtaa_relief.nature"].w.lineEdit().maxLength() == 100
    e.fields["dtaa_relief.claimed"].set("No")
    assert not e.fields["dtaa_relief.trc_number"].w.isEnabled() and not e.relief_note.isHidden()
    assert e.data()["dtaa_relief"]["trc_number"]
    QTest.qWait(700)
    assert any("28a–28g are filled" in e.issues.item(i).text() for i in range(e.issues.count()))
    e.fields["dtaa_relief.claimed"].set("Yes")
    assert e.fields["dtaa_relief.trc_number"].w.isEnabled()
    # 3. UDIN panel: TDS not entered
    e.fields["tds.amount"].w.setText("")
    e.refresh_checks()
    assert model.TDS_NOT_ENTERED in e.udin.text()
    e.close()
    # 1. Fill from last filing: removed in v5.3 (Russ: one Duplicate button instead); it is in no form
    d.login("Demo CA", "1234")
    for i in (ids[0], ids[2], ids[7]):
        e = ui.FormEditor(d, i, w)
        assert e.btn_last.isHidden() and e.btn_redo.text() == "Duplicate" and not e.btn_redo.isHidden()
        e.close()
    # 7. staff: Save and send for CA review is blocked while errors remain; the form stays Draft
    d.login("Demo Staff", "5678")
    ws = ui.MainWindow(d)
    es = ui.FormEditor(d, ids[0], ws)
    assert not es.btn_review.isHidden()
    es._send_review()
    QTest.qWait(100)
    assert d.form(ids[0])["status"] == "Draft" and any("must be cleared before it goes for CA review" in s
                                                       for s in A.seen), A.seen[-3:]
    es.close()
    m = ws.forms._fill_menu(ui.QMenu(ws.forms), ids[5])     # staff: no CA actions
    acts = {a.text(): a.isEnabled() for a in m.actions() if a.text()}
    assert not acts["Rejected on portal..."] and not acts["Close without completion..."] and not acts["Delete form..."]
    assert ws.forms.b_billed.isHidden() and not ws.forms.b_copy_bill.isHidden()
    ws.close()
    d.login("Demo CA", "1234")

    # ---- 9. box 2: one row per uploaded form, no batch to pick
    ft.reload()
    waiting = [f["id"] for f, _ in ft.waiting]
    assert waiting == [ids[5]], waiting               # #6 waits; #7 and #8 have their 146 and ARN
    ft.out.clear()
    ft.batch_files([os.path.join(S, SAMPLE["f145_6"]), os.path.join(S, SAMPLE["arn_refused"])])
    log = ft.out.toPlainText()
    assert log.count("REFUSED") == 2 and "box 3" in log and "no uploaded form" in log, log
    ft.out.clear()
    ft.batch_files([os.path.join(S, SAMPLE["a146_6"]), os.path.join(S, SAMPLE["f146_6"])])    # any order
    log = ft.out.toPlainText()
    assert "REFUSED" not in log and log.count(f"filed for #{ids[5]}") == 2, log
    c = pipeline.checks(root, d.form(ids[5]))
    assert c["f146"] and c["a146"]
    ft.out.clear()
    ft.batch_files([os.path.join(S, SAMPLE["f146_6"])])                       # already filed
    assert "already filed" in ft.out.toPlainText(), ft.out.toPlainText()
    assert ids[5] not in [f["id"] for f, _ in ft.waiting]
    # a filed 146 whose ack is not known yet: matched by PAN + remittee + amount, ack read from the PDF;
    # two such forms with the same PAN, remittee and amount: refused as ambiguous
    f4 = next(x for x in d.forms() if x["id"] == ids[3])
    upload_ui.write_batch_zips(d, [f4], root)
    a4 = capstone_demo.ack(44)
    p4 = os.path.join(tempfile.mkdtemp(), "filed 146.pdf")
    capstone_demo.P.filed_146(p4, rec_of(d, ids[3]), a4, "2026-12-20")
    twin = d.save_form(f4["client_id"], f4["remittee_id"], d.form(ids[3])["data"])
    d.set_status(twin, "Approved")
    upload_ui.write_batch_zips(d, [next(x for x in d.forms() if x["id"] == twin)], root)
    ft.out.clear()
    ft.batch_files([p4])
    assert "ambiguous" in ft.out.toPlainText() and not d.form(ids[3])["ack_no"], ft.out.toPlainText()
    d.delete_form(twin, "test twin")
    ft.out.clear()
    ft.batch_files([p4])
    assert d.form(ids[3])["ack_no"] == a4 and d.form(ids[3])["status"] == "Uploaded", ft.out.toPlainText()

    # ---- 10. box 3: the 145 checked against its 146; the ARN closes the filing
    ft.out.clear()
    ft.client_files([os.path.join(S, SAMPLE["f146_6"])])
    assert "REFUSED" in ft.out.toPlainText() and "box 2" in ft.out.toPlainText()
    ft.out.clear()
    ft.client_files([os.path.join(S, SAMPLE["f145_6"]), os.path.join(S, SAMPLE["a145_6"])])
    log = ft.out.toPlainText()
    assert "REFUSED" not in log and "does not match" not in log and "filing closed" in log, log
    g = d.form(ids[5])
    assert g["form145_ack"] == capstone_demo.ack(6, 145) and g["done_at"], g
    tr.reload()
    assert tr.row_group[tr.ids.index(ids[5])] == "Done"
    # a 145 that does not match its 146 (form 7 with a changed amount): refused, or taken on a logged override
    r7 = rec_of(d, ids[6])
    bad = dict(r7, remittance=dict(r7["remittance"], amount_foreign="9999"))
    p7 = os.path.join(tempfile.mkdtemp(), "145.pdf")
    capstone_demo.P.filed_145(p7, bad, capstone_demo.ack(7, 145), capstone_demo.ack(7), "2026-12-20",
                              capstone_demo.SIGNATORY, capstone_demo.SIG_PAN)
    diffs = upload_ui.compare_145(d, d.form(ids[6]), sorter.pdf_text(p7))
    assert len(diffs) == 1 and diffs[0].startswith("Amount in foreign currency"), diffs
    ft.override_145 = lambda f, dd: None
    ft.out.clear()
    ft.client_files([p7])
    assert "not overridden" in ft.out.toPlainText() and not pipeline.checks(root, d.form(ids[6]))["f145pdf"]
    ft.override_145 = lambda f, dd: "client keyed the amount wrongly; revised 145 to follow"
    ft.client_files([p7])
    assert pipeline.checks(root, d.form(ids[6]))["f145pdf"]
    assert any(h["action"] == "145 mismatch overridden" for h in d.history(ids[6]))

    # ---- 13. rejected on the portal: a batch ZIP, the CA ticks the rejected forms; New 146 for each
    f5, f9 = (next(x for x in d.forms() if x["id"] == i) for i in (ids[4], ids[8]))
    d.record_filing(ids[8], udin="26123456DEMOAA0009", udin_checked="2026-12-20 10:00:00")
    z = upload_ui.write_batch_zips(d, [f5, next(x for x in d.forms() if x["id"] == ids[8])], root)[0]

    class FakeTick:
        def __init__(self, parent, title, text, items, ticked=()):
            FakeTick.items = [k for k, _ in items]

        def exec(self):
            return QDialog.Accepted

        def ticked(self):
            return set(FakeTick.items)

    keep_tick, ui.TickDialog = ui.TickDialog, FakeTick
    nforms = len(d.forms())
    new = ui.close_forms(d, w, [ids[4]], "rejected")
    ui.TickDialog = keep_tick
    assert set(FakeTick.items) == {ids[4], ids[8]} and new is None
    for i in (ids[4], ids[8]):
        assert d.form(i)["closed_kind"] == "rejected" and d.form(i)["closed_reason"] == "test reason"
    assert len(d.forms()) == nforms + 2 and {d.form(i)["redo_of"] for i in (nforms + 1, max(f["id"] for f in d.forms()))}
    news = [f for f in d.forms() if f.get("redo_of") in (ids[4], ids[8])]
    assert len(news) == 2 and all(f["status"] == "Draft" and not f["data"]["udin"] for f in news), news
    tr.reload()
    assert {tr.row_group[tr.ids.index(i)] for i in (ids[4], ids[8])} == {"Closed – rejected"}
    assert tr.table.isRowHidden(tr.ids.index(ids[4]))       # Closed groups start folded
    ft.reload()
    assert ids[4] not in [f["id"] for f, _ in ft.waiting] and ids[4] not in [f["id"] for _, f in ft.ticks]
    # a closed form opens read-only, offers New 146 from this
    e = ui.FormEditor(d, ids[4], w)
    assert not e.btn_save.isEnabled() and not e.btn_redo.isHidden() and "Closed – rejected" in e.lock_note.text()
    assert e.btn_redo.text() == "Duplicate"
    e.close()
    # 11. close without completion from the Forms tab (CA, reason), shown in its own group
    keep_open = ui.open_editor
    ui.open_editor = lambda *a, **k: None
    A.button = QMessageBox.Yes
    tr.toggle_group("At the portal", show=True)
    tr.table.selectRow(tr.ids.index(ids[3]))
    nforms = len(d.forms())
    tr.close_selected("not completed")
    ui.open_editor = keep_open
    assert d.form(ids[3])["closed_kind"] == "not completed" and len(d.forms()) == nforms + 1
    assert tr.row_group[tr.ids.index(ids[3])] == "Closed – not completed"

    # ---- 15. delete client / remittee: CA only, confirm with name and PAN, refused while forms exist
    ct = w.clients
    ct.reload()
    c0 = d.form(ids[0])["client_id"]
    for i in range(ct.list.count()):
        if ct.list.item(i).data(ui.Qt.UserRole) == c0:
            ct.list.setCurrentRow(i)
    A.seen.clear()
    ct.delete_client()
    QTest.qWait(100)
    assert d.client(c0) and any("cannot be deleted" in s for s in A.seen), A.seen
    cid = d.save_client({"name": "DELETE ME DEMO PVT LTD", "pan": "AAACZ9999Z", "status": "Company",
                         "residential_status": "Resident"})
    rid = d.save_remittee(cid, {"name": "Throwaway Ltd", "country": "Germany"})
    ct.reload()
    for i in range(ct.list.count()):
        if ct.list.item(i).data(ui.Qt.UserRole) == cid:
            ct.list.setCurrentRow(i)
    ct.show_client()
    ct.rem.selectRow(0)
    ct.rem.setCurrentCell(0, 0)
    A.seen.clear()
    ct.delete_remittee()
    QTest.qWait(100)
    assert d.remittee(rid) is None and any("Throwaway Ltd" in s for s in A.seen), A.seen
    ct.delete_client()
    QTest.qWait(100)
    assert d.client(cid) is None and any("AAACZ9999Z" in s for s in A.seen), A.seen
    log = [r[0] for r in d.con.execute("SELECT detail FROM audit_log WHERE action LIKE '%deleted (details)'")]
    assert any("Throwaway Ltd" in x for x in log) and any("AAACZ9999Z" in x for x in log), log
    d.login("Demo Staff", "5678")
    ws = ui.MainWindow(d)
    assert ws.clients.b_cdel.isHidden() and ws.clients.b_rdel.isHidden()
    ws.close()
    d.login("Demo CA", "1234")
    A.stop()
    w.close()
    print("ok v5.1 screens: merged Forms tab, live checks, review block, fill from last, box 2, box 3, reject, "
          f"close, delete ({len(A.seen)} message boxes answered)")


if __name__ == "__main__":
    test_model()
    test_batch_zip()
    test_screens()
