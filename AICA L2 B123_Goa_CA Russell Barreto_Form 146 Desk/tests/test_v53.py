"""v5.3 tests (Russ, 20 Dec 2026), dummy data only. Run: python tests/test_v53.py (offscreen).
Duplicate (one button, any group, inside the form), the delete rules, no portal upload/download buttons, and the
status always matching its group (Filed when the 145 ARN closes the filing; "Approved – JSON written")."""
import copy
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QSettings  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication, QMessageBox  # noqa: E402

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())
app = QApplication.instance() or QApplication([])

import capstone_demo  # noqa: E402
from capstone_demo import SAMPLE  # noqa: E402
from f146 import jsongen, model, theme, ui, upload_ui  # noqa: E402
from f146.db import DB, PermissionDenied  # noqa: E402
from test_v51 import Answers, rec_of, setup  # noqa: E402

ui.open_path = lambda p: None
EXPECT = {"Draft": "To do", "Ready for review": "To do", ui.NEEDS_UDIN: "To do", "Approved": "To do",
          "Uploaded": "At the portal", "Filed": "Done", "Closed – not completed": "Closed – not completed",
          "Closed – rejected": "Closed – rejected"}


def get(d, path):
    cur = d
    for p in path:
        cur = cur[p]
    return cur


def check_groups(tr, step):
    """Every form's status label belongs to the group it is shown in, and the header counts add up."""
    tr.reload()
    seen = 0
    for i, fid in enumerate(tr.ids):
        if not fid:
            continue
        lab = ui.status_label(tr.db.form(fid))
        want = "At the portal" if lab.startswith(ui.JSON_WRITTEN) else EXPECT[lab]
        assert tr.row_group[i] == want, (step, fid, lab, tr.row_group[i])
        assert tr.table.item(i, 5).text() == lab, (step, fid)
        seen += 1
    assert seen == len(tr.db.forms()), step
    assert sum(len(v) for v in tr.groups.values()) == seen, step


def test_duplicate():
    d, ids, S, root = setup()
    A = Answers()
    w = ui.MainWindow(d)
    tr = w.forms
    check_groups(tr, "start")
    # close form 7 (not completed) so every group has a form to duplicate from
    d.close_form(ids[6], "not completed", "client did not remit")
    before = {i: (d.con.execute("SELECT * FROM forms WHERE id=?", (i,)).fetchone()) for i in ids}
    before = {i: tuple(r) for i, r in before.items()}
    for g in tr.GROUPS:
        tr.toggle_group(g, show=True)
    sources = [ids[0], ids[2], ids[5], ids[7], ids[6]]        # To do x2, At the portal, Done, Closed
    made = []
    for src in sources:
        tr.table.clearSelection()
        tr.table.selectRow(tr.ids.index(src))
        top = max(f["id"] for f in d.forms())
        news = tr.duplicate()
        assert news == [top + 1], (src, news)                   # the next serial number
        made.append(news[0])
        n, o = d.form(news[0]), d.form(src)
        assert n["status"] == "Draft" and n["redo_of"] == src and not n["ack_no"] and not n.get("batch_id")
        assert not n.get("folder") and not n.get("closed_at") and not n.get("udin_checked")
        assert tr.row_group[tr.ids.index(news[0])] == "To do" and tr.selected_ids() == news
        assert n["client_id"] == o["client_id"] and n["remittee_id"] == o["remittee_id"]
        od = model.merge_defaults(o["data"])
        for path in model.PER_REMITTANCE:
            assert get(n["data"], path) == "", (src, path)
        for path in (("remittance", "nature"), ("remittance", "purpose_code"), ("remittance", "sub_code"),
                     ("taxability_act", "section"), ("taxability_act", "rate"), ("dtaa_relief", "nature"),
                     ("dtaa_relief", "trc_number"), ("tds", "rate"), ("remittance", "bank", "ifsc")):
            assert get(n["data"], path) == get(od, path), (src, path)
    # the forms duplicated from are untouched
    for i in ids:
        assert tuple(d.con.execute("SELECT * FROM forms WHERE id=?", (i,)).fetchone()) == before[i], i
    # pressing it three times gives three rows
    tr.table.clearSelection()
    tr.table.selectRow(tr.ids.index(ids[7]))
    three = [tr.duplicate()[0] for _ in range(3)]
    assert three == [three[0], three[0] + 1, three[0] + 2] and all(x in tr.ids for x in three)
    # several selected: one confirmation, one copy each
    tr.table.clearSelection()
    for i in (ids[0], ids[1]):
        tr.table.selectRow(tr.ids.index(i))
    tr.table.clearSelection()
    sm = tr.table.selectionModel()
    for i in (ids[0], ids[1]):
        sm.select(tr.table.model().index(tr.ids.index(i), 0), ui.QItemSelectionModel.Select
                  | ui.QItemSelectionModel.Rows)
    A.seen.clear()
    two = tr.duplicate()
    QTest.qWait(50)
    assert len(two) == 2 and any("Make a copy of each of these 2 forms" in s for s in A.seen), A.seen
    # a duplicate of a closed form is a re-issue for the close reason; of an open one, a plain duplicate
    e = ui.FormEditor(d, made[4], w)
    assert "Re-issue of form #%d: client did not remit" % ids[6] in e.lock_note.text(), e.lock_note.text()
    e.close()
    e = ui.FormEditor(d, made[0], w)
    assert f"Duplicate of form #{ids[0]}." in e.lock_note.text(), e.lock_note.text()
    e.close()
    # Duplicate inside an open form: the copy opens next; no question asked
    e = ui.FormEditor(d, ids[7], w)
    assert not e.btn_redo.isHidden() and e.btn_last.isHidden()
    top = max(f["id"] for f in d.forms())
    e._redo()
    assert e.open_next == top + 1 and d.form(top + 1)["redo_of"] == ids[7]
    # the menu has one Duplicate and no template / New 146 entries
    m = tr._fill_menu(ui.QMenu(tr), ids[5])
    names = [a.text() for a in m.actions() if a.text()]
    assert "Duplicate" in names and not any("template" in x or "New 146" in x for x in names), names
    # the JSON is untouched: a duplicate of #8 given #8's per-remittance entries writes #8's JSON
    o = d.form(ids[7])
    nd = copy.deepcopy(d.form(made[3])["data"])
    od = model.merge_defaults(o["data"])
    for path in model.PER_REMITTANCE:
        cur = nd
        for p in path[:-1]:
            cur = cur[p]
        cur[path[-1]] = get(od, path)
    r_old = rec_of(d, ids[7])
    r_new = model.assemble(d.client(o["client_id"]), d.remittee(o["remittee_id"]), nd, d.ca_profile())
    assert jsongen.to_portal(r_new) == jsongen.to_portal(r_old)
    check_groups(tr, "after duplicates")
    A.stop()
    w.close()
    print(f"ok v5.3 Duplicate: from every group, next number in To do, sources unchanged, inside the form, "
          f"JSON unchanged ({len(made) + 3 + 2 + 1} copies)")


def test_delete():
    d, ids, S, root = setup()
    A = Answers()
    asked = []
    ui.QInputDialog.getText = staticmethod(lambda *a, **k: asked.append(a) or ("filed in error", True))
    w = ui.MainWindow(d)
    tr = w.forms
    # CA: Draft, Ready for review and Approved (needs UDIN / UDIN checked) with one confirmation and no reason
    for i in (ids[0], ids[2], ids[8], ids[3]):
        A.seen.clear()
        assert ui.delete_forms(w, d, [i]) and d.form(i) is None, i
        QTest.qWait(30)
        assert len(A.seen) == 1 and "Not yet uploaded" in A.seen[0], A.seen
    assert not asked
    assert any(h["action"] == "form deleted" and "not yet uploaded" in (h["detail"] or "")
               for h in d.history(ids[0]))
    # CA: a form with JSON written (batch) or filed still asks a reason and warns a second time
    f5 = next(x for x in d.forms() if x["id"] == ids[4])
    upload_ui.write_batch_zips(d, [f5], root)
    A.seen.clear()
    assert ui.delete_forms(w, d, [ids[4]]) and d.form(ids[4]) is None
    QTest.qWait(30)
    assert len(asked) == 1 and len(A.seen) == 1, A.seen          # (a single JSON-written form: not filed, no 2nd)
    A.seen.clear()
    assert ui.delete_forms(w, d, [ids[7]]) and d.form(ids[7]) is None
    QTest.qWait(30)
    assert len(asked) == 2 and len(A.seen) == 2 and "uploaded or filed" in A.seen[1], A.seen
    # Delete inside the form
    e = ui.FormEditor(d, ids[1], w)
    assert not e.btn_delete.isHidden()
    e._delete()
    assert d.form(ids[1]) is None and getattr(e, "deleted", False)
    # staff: only a form they made that was never approved
    d.login("Demo Staff", "5678")
    mine = d.save_form(d.form(ids[5])["client_id"], d.form(ids[5])["remittee_id"],
                       model.new_from_last(d.form(ids[5])["data"]))
    ws = ui.MainWindow(d)
    for i, ok in ((mine, True), (ids[5], False), (ids[6], False)):
        assert d.can_delete(i) == ok, i
        e = ui.FormEditor(d, i, ws)
        assert e.btn_delete.isHidden() != ok, i
        e.close()
        m = ws.forms._fill_menu(ui.QMenu(ws.forms), i)
        assert {a.text(): a.isEnabled() for a in m.actions() if a.text()}["Delete form..."] == ok, i
    try:
        d.delete_form(ids[5])
        assert False
    except PermissionDenied:
        pass
    A.seen.clear()
    assert ui.delete_forms(ws, d, [mine]) and d.form(mine) is None
    d.login("Demo CA", "1234")
    cid = d.save_form(d.form(ids[5])["client_id"], d.form(ids[5])["remittee_id"],
                      model.new_from_last(d.form(ids[5])["data"]))
    d.login("Demo Staff", "5678")
    assert not d.can_delete(cid)                     # the CA's draft
    d.login("Demo CA", "1234")
    A.stop()
    ws.close()
    w.close()
    print("ok v5.3 delete: CA one confirmation before upload, reason and warning after; inside the form; staff own")


def test_status_groups():
    d, ids, S, root = setup()
    A = Answers()
    w = ui.MainWindow(d)
    ft, tr = w.filing, w.forms
    # no portal run from the app
    assert ft.b_up.isHidden() and ft.b_dl.isHidden() and not ft.b_zip.isHidden() and not ft.b_json.isHidden()
    assert not ft.b_reject.isHidden() and "upload the file on the portal yourself" in ft.up_hint.text()
    check_groups(tr, "start")
    # batch ZIP: forms 4 and 5 read "Approved – JSON written (batch N)", At the portal
    z = upload_ui.write_batch_zips(d, [next(x for x in d.forms() if x["id"] == i) for i in (ids[3], ids[4])], root)
    for i in (ids[3], ids[4]):
        assert ui.status_label(d.form(i)) == f"Approved – JSON written (batch {z[0]['batch']})", ui.status_label(d.form(i))
    check_groups(tr, "batch ZIP")
    tr.filter.setCurrentText("JSON written")
    assert {x for x in tr.ids if x} == {ids[3], ids[4]}
    tr.filter.setCurrentText("All")
    # Write JSON only (one form): the same
    ft.reload()
    for cb, f in ft.ticks:
        cb.setChecked(f["id"] == ids[8])
    d.record_filing(ids[8], udin="26123456DEMOAA0009", udin_checked="2026-12-20 10:00:00")
    ft.reload()
    for cb, f in ft.ticks:
        cb.setChecked(f["id"] == ids[8])
    ft.upload(portal=False)
    QTest.qWait(50)
    assert ui.status_label(d.form(ids[8])).startswith(ui.JSON_WRITTEN)
    check_groups(tr, "JSON only")
    # box 2: 07 + 08 for form 6 -> Uploaded; box 3: 09 + 10 -> Filed, Done
    ft.batch_files([os.path.join(S, SAMPLE["f146_6"]), os.path.join(S, SAMPLE["a146_6"])])
    assert d.form(ids[5])["status"] == "Uploaded"
    check_groups(tr, "box 2")
    ft.client_files([os.path.join(S, SAMPLE["f145_6"]), os.path.join(S, SAMPLE["a145_6"])])
    g = d.form(ids[5])
    assert g["status"] == "Filed" and g["done_at"] and ui.status_label(g) == "Filed", g["status"]
    assert any(h["action"] == "status: Filed" for h in d.history(ids[5]))
    check_groups(tr, "box 3")
    assert tr.row_group[tr.ids.index(ids[5])] == "Done"
    tr.filter.setCurrentText("Filed")
    assert {x for x in tr.ids if x} == {ids[5], ids[7]}
    tr.filter.setCurrentText("All")
    # close and reject keep the rule
    d.close_form(ids[6], "not completed", "no 145 came")
    check_groups(tr, "closed")
    tr.filter.setCurrentText("Closed")
    assert {x for x in tr.ids if x} == {ids[6]}
    tr.filter.setCurrentText("All")
    # billing still on Done only
    tr.toggle_group("Done", show=True)
    tr.table.clearSelection()
    tr.table.selectRow(tr.ids.index(ids[5]))
    tr.mark_billed(True)
    assert d.form(ids[5])["billed_at"]
    # dark and light
    for mode in ("dark", "light"):
        theme.apply(app, mode)
        check_groups(tr, mode)
        ft.reload()
    # a filing that v5.1 closed (done_at set, status Uploaded) is corrected once when the database opens
    path = d.path
    d.con.execute("UPDATE forms SET status='Uploaded' WHERE id=?", (ids[5],))
    d.con.commit()
    A.stop()
    w.close()
    d.con.close()
    d2 = DB(path)
    assert d2.form(ids[5])["status"] == "Filed"
    assert any("corrected by v5.3" in (h["detail"] or "") for h in d2.history(ids[5]))
    n = len(d2.history(ids[5]))
    d2.con.close()
    d3 = DB(path)
    assert len(d3.history(ids[5])) == n                 # once only
    # all files in the folder but status still Uploaded (any older path): the Forms tab makes it Filed
    d3.login("Demo CA", "1234")
    d3.con.execute("UPDATE forms SET status='Uploaded', done_at=NULL WHERE id=?", (ids[7],))
    d3.con.commit()
    w3 = ui.MainWindow(d3)
    check_groups(w3.forms, "healed")
    assert d3.form(ids[7])["status"] == "Filed"
    w3.close()
    print("ok v5.3 status = group: JSON written, Uploaded, Filed on the 145 ARN, closed, filters, billing, "
          "dark/light, one-time fix; no portal upload/download buttons")


if __name__ == "__main__":
    test_duplicate()
    test_delete()
    test_status_groups()
