"""v2 tests: logic and screens, dummy data only. Run: python tests/test_v2.py (offscreen)."""
import json
import os
import sys
import tempfile

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PySide6.QtCore import QSettings, QTimer  # noqa: E402
from PySide6.QtWidgets import QApplication, QDialog, QMessageBox  # noqa: E402

import demo_data  # noqa: E402
from f146 import importers, jsongen, model, pipeline, rbi, udin  # noqa: E402

QSettings.setDefaultFormat(QSettings.IniFormat)
QSettings.setPath(QSettings.IniFormat, QSettings.UserScope, tempfile.mkdtemp())   # never touch the real settings
app = QApplication.instance() or QApplication([])


def demo():
    root, samples = tempfile.mkdtemp(), tempfile.mkdtemp()
    d, ids = demo_data.build(os.path.join(tempfile.mkdtemp(), "v2.db"), root)
    d.add_user("Demo Staff", "staff", "5678")
    bid = demo_data.add_v2(d, ids, root, samples)
    return d, ids, root, samples, bid


def auto_answer(button=QMessageBox.Yes):
    """Close every message box that pops up (offscreen there is nobody to click)."""
    seen = []

    def tick():
        for w in app.topLevelWidgets():
            if isinstance(w, QMessageBox) and w.isVisible():
                seen.append(w.text())
                b = w.button(button) or w.button(QMessageBox.Ok) or w.defaultButton()
                (b.click() if b else w.done(0))
    t = QTimer()
    t.timeout.connect(tick)
    t.start(50)
    return t, seen


# ---------------------------------------------------------------- logic
def test_logic():
    d, ids, root, samples, bid = demo()
    # TRC warnings, never errors
    f = d.form(ids[0])
    rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())
    rec["dtaa_relief"]["claimed"] = "Yes"
    w = model.check_documents(rec)
    assert any("expired" in x["msg"] for x in w) and all(x["level"] == "warn" for x in w), w
    # valid-from defaults to the TRC date
    r = d.remittee(f["remittee_id"])
    assert r["trc_from"] == "2025-04-01", r
    # implied rate
    assert model.implied_rate({"remittance": {"amount_foreign": "1,200", "amount_inr": "114000"}}) == 95.0
    assert model.implied_rate({"remittance": {"amount_foreign": "", "amount_inr": "1"}}) is None
    # format checks
    rec["remitter"]["email"] = "no-at-sign"
    assert any(x["field"] == "7" for x in model.check_format(rec))
    # RBI lists
    g = rbi.groups()
    assert len(g) == 24 and "Other Business Services" in g
    assert all(s.startswith("S") for s in rbi.subcodes("Other Business Services"))
    assert rbi.group_of(rbi.subcodes(g[0])[0]) == g[0]
    # redo (v5.3 Duplicate) keeps the old form, drops UDIN / acks; no reason needed
    dup = d.redo_form(ids[2])
    assert d.form(dup)["redo_of"] == ids[2] and not d.form(dup)["redo_reason"]
    d.delete_form(dup)
    new = d.redo_form(ids[2], "funds not sent in time")
    nf, of = d.form(new), d.form(ids[2])
    assert nf["redo_of"] == ids[2] and nf["status"] == "Draft" and not nf["ack_no"] and of["ack_no"], (nf, of)
    # batches
    assert d.batch_form_ids(bid) == ids[2:]
    # staff cannot edit a filed form, the CA can
    d.login("Demo Staff", "5678")
    assert not d.can_edit(ids[2])
    d.login("Demo CA", "1234")
    assert d.can_edit(ids[2])
    # tracker: the complete demo form is done
    assert pipeline.is_done(root, d.form(ids[4])) and not pipeline.is_done(root, d.form(ids[1]))
    print("ok logic")


def test_jsongen_try_b_fixes():
    rec = demo_data.sample_record()
    rec["accountant"]["portal_login"] = "arca123456"
    data, probs = jsongen.to_portal(rec)
    keys = list(data)
    assert keys[:2] == ["formVersion", "schemaVersion"] or "formVersion" not in data, keys[:4]
    assert data["userId"] == "ARCA123456" and data["userRoleCd"] == "CA" and data["userPan"] == "AAAPA1111A"
    assert data["entityNumber"] == "AAACD1234E" and data["form19bf8Subcode1"] == data["form19bf8NameBank"]
    assert data["form19bf8CertIPAddress"].count(".") == 3
    assert all(data[f"panel{n}Save"] is True and data[f"panel{n}flag"] is False for n in range(1, 8))
    print("ok jsongen TRY-B fields")


def test_jsongen_filed_shape():
    """The shape the portal accepted on 19-12-2026 (TRY-I): both address blocks with numeric codes, the CA's
    full address in RemittanceAddr, and the RBI sub-code as the bare code."""
    rec = demo_data.sample_record()
    rec["accountant"]["portal_login"] = "ARCA123456"
    rec["remittance"]["sub_code"] = "S0803 - Data base, data processing charges"
    data, probs = jsongen.to_portal(rec)
    assert not probs, probs
    assert data["form19bf8Subcode"] == "S0803"
    full = "2 Demo Lane, Demo Street, Tiswadi, Panaji H.O, NORTH GOA, Goa, India - 403001"
    assert data["form19bf8RemittanceAddr"] == full == data["form19bf8CertAddress"] == data["loginUserAddress"]
    p3 = data["tyForm19BF8AddressP3"]
    assert p3 == {"country": 91, "addrLine1": "2 Demo Lane", "addrLine2": "Demo Street", "pincode": 403001,
                  "postOffice": 21658, "locality": 96584, "district": 125, "state": 10}, p3
    p2 = data["tyForm19BF8AddressP2"]
    assert p2 == {"country": data["form19bf8RemiteeCountry"], "addrLine1": "1", "addrLine2": "Sample Street",
                  "zipcode": "SW1A1AA", "foreignPostOffice": "London", "foreignLocality": "Westminster",
                  "foreignDistrict": "Greater London", "foreignState": "Foreign"}, p2
    assert isinstance(p2["country"], int)
    # an address not in the portal's order, or missing CA codes, is reported, not guessed
    rec["remittee"]["address"] = "1 Sample Street, London"
    rec["accountant"]["post_office_cd"] = ""
    data, probs = jsongen.to_portal(rec)
    assert "tyForm19BF8AddressP2" not in data and any("Remittee address" in p for p in probs)
    assert any("CA address boxes" in p for p in probs)
    print("ok jsongen filed shape")


GOLDEN = os.path.join(os.path.dirname(os.path.abspath(__file__)), "golden", "form146_json_dummy.json")


def golden_json(out):
    """The portal JSON for demo form 6 (dummy data), with the date and IP pinned. The golden file was made by the
    v0.5.0 code that produced the accepted TRY-I filing on 19 Dec 2026 (the same output as v4)."""
    import capstone_demo
    from f146 import jsongen
    d, ids = capstone_demo.build(tempfile.mkdtemp())
    f = d.form(ids[5])
    rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())
    rec["accountant"]["date"] = "2026-12-19"
    rec["dtaa_relief"]["nature"] = "Dummy nature"     # v5.1 demo data has realistic natures; the golden input is pinned
    keep, jsongen.local_ip = jsongen.local_ip, lambda: "10.0.0.1"
    try:
        _, probs = jsongen.write(rec, out)
    finally:
        jsongen.local_ip = keep
    return probs


def test_json_unchanged():
    """Regression guard (Russ, 20 Dec 2026): JSON generation must not change. Byte-compare with the golden file.
    If this fails, the portal JSON changed: do not ship until Russ has approved the change."""
    out = os.path.join(tempfile.mkdtemp(), "now.json")
    probs = golden_json(out)
    assert not probs, probs
    with open(out, "rb") as a, open(GOLDEN, "rb") as b:
        assert a.read() == b.read(), "portal JSON differs from tests/golden/form146_json_dummy.json"
    print("ok JSON byte-identical to golden")


def test_capstone_samples():
    """Portal-like dummy PDFs: recognised, parsed back, and filed forms import with zero errors."""
    import capstone_demo
    from f146 import importers, sorter
    ready = tempfile.mkdtemp()
    d, ids = capstone_demo.build(ready)
    S = os.path.join(ready, "Demo data", "Sample files to drop")
    kinds = {n: importers.detect(os.path.join(S, n)) for n in os.listdir(S)}
    SA = capstone_demo.SAMPLE
    assert sorted(kinds) == sorted(SA.values()), sorted(kinds)          # v5.1: numbered 01-10 in demo order
    assert kinds[SA["f146_6"]] == "146" and kinds[SA["a146_6"]] == "146 ARN" and kinds[SA["f145_6"]] == "145", kinds
    assert kinds[SA["a145_6"]] == "145 ARN" and kinds[SA["udin9"]] == "UDIN", kinds
    before = len(d.clients(""))
    new = sorted(n for n in os.listdir(S) if "New client" in n)
    assert len(new) == 3, new
    olds = {r["name"] for c in d.clients("") for r in d.remittees(c["id"])} | {c["name"] for c in d.clients("")}
    nforms = len(d.forms())
    for i, n in enumerate(new):
        _, res = importers.seed_from_file(d, os.path.join(S, n))
        assert res[0]["new_client"] == (i == 0) and res[0]["new_remittee"], (n, res)
        assert res[0]["remittee"] not in olds and res[0]["client"] not in olds, res
        assert res[0]["form_id"] is None and len(d.forms()) == nforms, "import seeds masters only"
        rec = model.assemble(d.client(res[0]["client_id"]), d.remittee(res[0]["remittee_id"]), res[0]["data"],
                             d.ca_profile())
        errs = [x for x in model.all_issues(rec, filed=True) if x["level"] in ("error", "warn")]
        assert not errs, (n, errs)
    assert len(d.clients("")) == before + 1
    assert len(d.remittees(res[0]["client_id"])) == 3
    c6, r6, d6 = importers.from_pdf(os.path.join(S, SA["f146_6"]))
    f6 = d.form(ids[5])
    for k in ("amount_foreign", "amount_inr", "currency", "sub_code", "proposed_date", "grossed_up"):
        assert str(d6["remittance"][k]) == str(f6["data"]["remittance"][k]), k
    assert d6["tds"] == f6["data"]["tds"] and d6["ack_no"] == f6["ack_no"]
    assert "Preview" not in sorter.pdf_text(os.path.join(S, new[1]))
    # the same filing dropped again is not imported twice
    n, nc = len(d.forms()), len(d.clients(""))
    _, res = importers.seed_from_file(d, os.path.join(S, new[0]))
    assert res[0].get("existing") and len(d.forms()) == n and len(d.clients("")) == nc, res
    # a filed 145 for a form filed in the app adds its 145 ack there, and stores nothing new
    _, res = importers.seed_from_file(d, os.path.join(S, SA["f145_6"]))
    assert res[0]["form_id"] == ids[5] and res[0]["existing"] and len(d.forms()) == n, res
    # a file with the right title but no data (the old placeholder dummy) makes no blank form
    from reportlab.pdfgen import canvas as _cv
    blank = os.path.join(tempfile.mkdtemp(), "blank 145.pdf")
    cv = _cv.Canvas(blank)
    cv.drawString(50, 800, "FORM NO. 145 PART C")
    cv.drawString(50, 780, "Acknowledgement Number 914500000000777")
    cv.save()
    try:
        importers.seed_from_file(d, blank)
        assert False, "a blank filed form must not be imported"
    except ValueError as e:
        assert "Nothing was imported" in str(e), e
    assert len(d.forms()) == n
    # delete: CA only, reason in the log
    fid = ids[0]
    d.delete_form(fid, "imported twice in testing")
    assert d.form(fid) is None
    assert any("imported twice in testing" in (h.get("detail") or "") for h in d.history(fid))
    print("ok capstone samples")


def test_datalock():
    from f146 import datalock
    folder = tempfile.mkdtemp()
    assert datalock.problems(folder) == []
    datalock.acquire(folder)
    assert datalock.problems(folder) == []                   # our own lock, same process
    lk = datalock.read(folder)
    lk["host"] = "OTHER-PC"
    with open(os.path.join(folder, datalock.LOCK), "w", encoding="utf-8") as fh:
        json.dump(lk, fh)
    assert any("OTHER-PC" in p for p in datalock.problems(folder))
    datalock.release(folder)                                 # not ours any more: left alone
    assert os.path.exists(os.path.join(folder, datalock.LOCK))
    os.remove(os.path.join(folder, datalock.LOCK))
    open(os.path.join(folder, "form146 (1).db"), "wb").close()
    assert any("conflict" in p for p in datalock.problems(folder))
    print("ok data lock")


def test_detect_and_refuse():
    d, ids, root, samples, bid = demo()
    arn = os.path.join(samples, "Dummy Form 146 ARN (drop in Import to see it refused).pdf")
    assert importers.detect(arn) == "146 ARN"
    try:
        importers.seed_from_file(d, arn)
        assert False, "an ARN must not seed the masters"
    except ValueError as e:
        assert "not a filed Form 145 or 146" in str(e), e
    js = os.path.join(samples, "Dummy Form 146 JSON (drop in Import).json")
    assert importers.detect(js) == "146 JSON"
    n = len(d.forms())
    kind, res = importers.seed_from_file(d, js)
    assert kind == "146 JSON" and res[0]["new_client"] and res[0]["form_id"] is None and len(d.forms()) == n
    with open(os.path.join(samples, "x.json"), "w") as fh:
        json.dump({"form15caPartC": 1}, fh)
    assert importers.detect(os.path.join(samples, "x.json")) == "145 JSON"
    print("ok detect / refuse wrong kind")


def test_udin_check():
    d, ids, root, samples, bid = demo()
    f = d.form(ids[1])
    rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())
    good = udin.read_page(os.path.join(samples, "Dummy UDIN page for form 2.pdf"))
    assert good["udin"] == demo_data.DUMMY_UDIN, good
    errs = [x for x in udin.check(good, rec, f["data"]) if x["level"] == "error"]
    assert not errs, errs
    bad = udin.read_page(os.path.join(samples, "Dummy UDIN page - wrong amount.pdf"))
    assert any(x["field"] == "Amount remitted after TDS (INR)" and x["level"] == "error"
               for x in udin.check(bad, rec, f["data"]))
    # a v1-v4 page (net in foreign currency) is still read and checked
    old = udin.read_page_text("UDIN : " + demo_data.DUMMY_UDIN + "\nTax deducted at source in INR 11400\n"
                              "Remittance after Tax deduction at source :- In foreign currency 5280")
    assert not [x for x in udin.check(old, rec, f["data"]) if x["field"].startswith(("TDS", "Remittance", "Amount"))
                and x["level"] == "error"], udin.check(old, rec, f["data"])
    print("ok UDIN check")


def test_preview_pdf():
    from f146 import preview
    rec = demo_data.sample_record()
    path = preview.write_pdf(rec, {"remittance": rec["remittance"], "tds": rec["tds"]},
                             os.path.join(tempfile.mkdtemp(), preview.file_name(rec)))
    assert os.path.getsize(path) > 1000
    from pypdf import PdfReader     # (offscreen Qt has no fonts, so the text itself is checked by eye on Windows)
    assert len(PdfReader(path).pages) >= 2
    print("ok preview PDF")


# ---------------------------------------------------------------- screens
def test_screens():
    from f146 import ui
    from f146.upload_ui import FilingTab
    opened = []
    ui.open_path = opened.append       # tests must never open PDFs or folders on the user's desktop
    d, ids, root, samples, bid = demo()
    t, seen = auto_answer()
    w = ui.MainWindow(d)
    names = [w.tabs.tabText(i) for i in range(w.tabs.count())]
    # v5.1: one Forms tab (the Tracker is merged into it)
    assert names[:3] == ["Forms", "Filing", "Filing progress"] and "Tracker" not in names \
        and "Import earlier filings" in names, names

    # forms tab groups: pending first, done after, done date set once; Done and Closed start folded
    tr = w.forms
    assert w.tracker is tr
    tr.reload()
    assert tr.ids.count(None) == 5, tr.ids
    heads = [tr.table.item(i, 0).text() for i, x in enumerate(tr.ids) if x is None]
    assert [h.split(" (")[0][3:] for h in heads] == ["To do", "At the portal", "Done", "Closed – not completed",
                                                     "Closed – rejected"], heads
    r4 = tr.ids.index(ids[4])
    assert tr.row_group[r4] == "Done" and tr.table.isRowHidden(r4) and d.form(ids[4])["done_at"]
    tr._double(tr.table.model().index(tr.group_row["Done"], 0))       # double-click the heading: Done opens
    r4 = tr.ids.index(ids[4])
    assert not tr.table.isRowHidden(r4)
    # v5: billing on done forms, with the billing particulars (146 ARN, UDIN, invoices)
    tr.table.selectRow(r4)
    assert tr.table.item(r4, len(tr.COLS) - 1).text() == "Unbilled"
    tr.mark_billed(True)
    assert d.form(ids[4])["billed_at"]
    tr.table.selectRow(tr.ids.index(ids[4]))
    tr.copy_billing()
    clip = ui.QApplication.clipboard().text()
    assert clip.startswith("Form 146 ARN: ") and " / UDIN: " in clip and " / Invoice: " in clip and "\n" not in clip, clip
    tr.bill_filter.setCurrentText("Unbilled")
    assert ids[4] not in tr.ids
    tr.bill_filter.setCurrentText("All")

    # filing: a form without a checked UDIN cannot be ticked
    ft = w.filing
    ft.reload()
    row = [f["id"] for _, f in ft.ticks]
    assert ids[1] in row and not ft.ticks[row.index(ids[1])][0].isEnabled()

    # editor: implied rate, RBI sub-codes follow the group, CA saves as completed
    e = ui.FormEditor(d, ids[0], w)
    e.fields["remittance.amount_foreign"].w.setText("1000")
    e.fields["remittance.amount_inr"].w.setText("95000")
    assert "95.0000" in e.rate.text(), e.rate.text()
    e.fields["remittance.purpose_code"].w.setCurrentText("Other Business Services")
    subs = [e.fields["remittance.sub_code"].w.itemText(i) for i in range(e.fields["remittance.sub_code"].w.count())]
    assert subs[1:] == rbi.subcodes("Other Business Services"), subs[:3]
    assert e.btn_approve.text() == "Save as completed" and e.btn_review.isHidden()
    e.close()

    # v5: "needs UDIN" status; UDIN fields in the UDIN page's order, INR digits only; client name only in Remarks
    e = ui.FormEditor(d, ids[1], w)
    assert "needs UDIN" in e.status.text(), e.status.text()
    rec = e.record()
    rows = model.udin_fields(rec, e.data(), "CLIENT NAME")
    assert [r[0] for r in rows] == ["Tax Year", "PAN/TAN of the Assessee", "Date of Signing of Document (DD-MM-YYYY)",
                                    "Figures/Values to be entered in", "1. Tax deducted at source (INR)",
                                    "2. Amount remitted after TDS (INR)", "Document Description", "Remarks"], rows
    assert rows[4][2].isdigit() and rows[5][2].isdigit() and "," not in rows[5][2]
    assert "CLIENT NAME" not in rows[6][1] and rows[7][1] == "CLIENT NAME"
    # nil TDS (keyed as 0): 0, and the whole 146 amount is remitted
    r0 = dict(rec, tds=dict(rec["tds"], amount="0", net_inr=""))
    assert model.udin_amounts(r0) == ("0", str(int(float(rec["remittance"]["amount_inr"]))))
    # v5.1: TDS not entered is not nil: shown as not entered, nothing to copy
    re_ = dict(rec, tds=dict(rec["tds"], amount="", net_inr=""))
    assert model.udin_amounts(re_)[0] == ""
    rows_e = model.udin_fields(re_, e.data(), "CLIENT NAME")
    assert rows_e[4][1] == model.TDS_NOT_ENTERED and rows_e[4][2] == "" and rows_e[5][2] == "", rows_e
    de = ui.UdinDialog(e, rows_e)
    assert not de.buttons[4][1].isEnabled() and not de.buttons[5][1].isEnabled()
    de.close()
    # Remittance against: invoices, saved and shown in the description
    e.fields["against"].set({"kind": "Invoices", "invoices": [{"number": "INV-7", "date": "2026-12-02"},
                                                              {"number": "INV-8", "date": ""}], "other": ""})
    v = e.fields["against"].value()
    assert [i["number"] for i in v["invoices"]] == ["INV-7", "INV-8"] and v["invoices"][0]["date"] == "2026-12-02", v
    assert model.against_text(e.data()) == "INV-7 dt 02-12-2026, INV-8"
    e.fields["against"].set({"kind": "Other", "invoices": [], "other": "Transfer from NRO to NRE"})
    assert model.against_text(e.data()) == "Transfer from NRO to NRE"
    dlg = ui.UdinDialog(e, rows)
    assert len(dlg.buttons) == 8
    dlg.buttons[5][1].click()
    assert ui.QApplication.clipboard().text() == rows[5][2]
    dlg.close()
    e.close()
    # v5: proposed date changed at UDIN time keeps the form Approved and is logged
    st = d.form(ids[1])["status"]
    d.set_proposed_date(ids[1], "2027-01-05")
    f = d.form(ids[1])
    assert f["status"] == st == "Approved" and f["data"]["remittance"]["proposed_date"] == "2027-01-05"
    assert any("proposed date of remittance changed" in h["action"] for h in d.history(ids[1]))
    pd = ui.ProposedDateDialog(w, "2026-01-01", True, can_change=True)
    assert not pd.b_change.isHidden()
    pd._change()
    pd.edit.setDate(ui.QDate.currentDate().addDays(3))
    pd._go()
    assert pd.new_date == ui.QDate.currentDate().addDays(3).toString("yyyy-MM-dd")

    # UDIN PDF: wrong figures are refused; the matching page is filed and unlocks the upload tick
    e = ui.FormEditor(d, ids[1], w)
    e._udin_pdf([os.path.join(samples, "Dummy UDIN page - wrong amount.pdf")])
    assert not d.form(ids[1]).get("udin_checked")
    e._udin_pdf([os.path.join(samples, "Dummy UDIN page for form 2.pdf")])
    f = d.form(ids[1])
    assert f["udin_checked"] and f["udin"] == demo_data.DUMMY_UDIN and f["status"] == "Approved", f
    assert os.path.exists(os.path.join(root, f["folder"], f"UDIN - {demo_data.DUMMY_UDIN}.pdf"))
    # Export JSON and preview into the form's folder
    e._export_json()
    e._preview()
    folder = os.path.join(root, d.form(ids[1])["folder"])
    assert [n for n in os.listdir(folder) if n.endswith(".json")] and \
        [n for n in os.listdir(folder) if n.startswith("Form 146 preview")], os.listdir(folder)
    e.close()
    ft.reload()
    row = [f["id"] for _, f in ft.ticks]
    assert ft.ticks[row.index(ids[1])][0].isEnabled()

    # JSON-only upload makes a batch
    ft.ticks[row.index(ids[1])][0].setChecked(True)
    n = len(d.batches())
    ft.upload(portal=False)
    assert len(d.batches()) == n + 1 and d.batches()[0]["note"].startswith("single upload")

    # client 145 box: a 146 ARN is refused, the client's 145 is filed and its ack learned
    ft._say("")
    ft.client_files([os.path.join(samples, "Dummy Form 146 ARN (drop in Import to see it refused).pdf")])
    assert "REFUSED" in ft.out.toPlainText()
    # v5.1: this bare test 145 does not match its 146, so it is refused unless the CA overrides with a reason
    p145 = os.path.join(samples, "Dummy Form 145 for form 3 (Filing tab, box 3).pdf")
    ft.override_145 = lambda f, diffs: None
    ft.client_files([p145])
    assert not d.form(ids[2])["form145_ack"] and "not overridden" in ft.out.toPlainText()
    ft.override_145 = lambda f, diffs: "bare test 145"
    ft.client_files([p145])
    assert d.form(ids[2])["form145_ack"] == "517000000021222", d.form(ids[2])
    assert any(h["action"] == "145 mismatch overridden" and "bare test 145" in h["detail"] for h in d.history(ids[2]))

    # staff: filed form is read-only, no Filing tab
    d.login("Demo Staff", "5678")
    ws = ui.MainWindow(d)
    assert "Filing" not in [ws.tabs.tabText(i) for i in range(ws.tabs.count())]
    es = ui.FormEditor(d, ids[2], ws)
    assert not es.btn_save.isEnabled() and not es.btn_redo.isHidden() and "only the CA" in es.lock_note.text()
    es.close()
    ws.close()
    d.login("Demo CA", "1234")

    # remittee dialog: dates dd/mm/yyyy in, ISO out; valid-from follows the TRC date
    rd = ui.RemitteeDialog("Remittee", {"name": "X Ltd", "trc_to": "2026-03-31"}, w)
    assert rd.widgets["trc_to"].text() == "31/03/2026" and "expired" in rd.trc_state.text()
    rd.widgets["trc_date"].setText("01/04/2026")
    rd._trc_date()
    v = rd.values()
    assert v["trc_date"] == "2026-04-01" and v["trc_from"] == "2026-04-01" and v["trc_to"] == "2026-03-31", v
    rd.close()

    # import tab: one drop zone, refuses an ARN, takes a 146 JSON
    imp = next(w.tabs.widget(i) for i in range(w.tabs.count()) if w.tabs.tabText(i) == "Import earlier filings")
    imp.take([os.path.join(samples, "Dummy Form 146 ARN (drop in Import to see it refused).pdf")])
    assert "REFUSED" in imp.log.toPlainText()
    t.stop()
    t2, _ = auto_answer(QMessageBox.No)      # do not open the editor in the test
    imp.take([os.path.join(samples, "Dummy Form 146 JSON (drop in Import).json")])
    assert not imp.result.isHidden() and "Next:" in imp.result.text()
    t2.stop()

    # first-run data folder dialog
    dd = ui.DataFolderDialog(tempfile.mkdtemp())
    assert "new database" in dd.found.text()
    dd.close()
    w.close()
    print("ok screens", len(seen), "message boxes answered")


if __name__ == "__main__":
    test_logic()
    test_jsongen_try_b_fixes()
    test_jsongen_filed_shape()
    test_datalock()
    test_capstone_samples()
    test_json_unchanged()
    test_detect_and_refuse()
    test_udin_check()
    test_preview_pdf()
    test_screens()
