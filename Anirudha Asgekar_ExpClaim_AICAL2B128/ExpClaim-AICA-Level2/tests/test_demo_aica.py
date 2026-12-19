"""The AICA demo pack: documents, import through the real paths, and the resulting claim and reports."""
import pytest
from pypdf import PdfReader

from expclaim import claims, db, demo_aica, demo_invoices, months
from expclaim.config import paths
from expclaim.importers import parse, service
from expclaim.reports import service as reports
from expclaim.util import gstin_valid


@pytest.fixture(scope="module")
def pack(tmp_path_factory):
    root = tmp_path_factory.mktemp("aica")
    files = demo_aica.build_documents(root / "docs")
    demo_aica.load(root / "data", files, "reviewed")
    return root, files, paths(root / "data")


@pytest.fixture
def con(pack):
    c = db.connect(pack[2]["db"])
    yield c
    c.close()


def test_masters(con):
    firm = con.execute("SELECT * FROM firm").fetchone()
    assert firm["name"] == "ABC & Associates, Chartered Accountants" and gstin_valid(firm["gstin"])
    assert [r["name"] for r in con.execute("SELECT name FROM clients ORDER BY id")] == ["XYZ Pvt Ltd", "PQR Ltd"]


def test_documents_exist(pack):
    _, files, _ = pack
    assert len([k for k in files if k.startswith("upi_")]) == 5
    assert PdfReader(str(files["bank_pdf"])).is_encrypted


def test_bank_statement_split(con):
    rows = con.execute("SELECT firm_personal, COUNT(*) n, SUM(amount) s FROM transactions WHERE source_type='bank' "
                       "GROUP BY firm_personal").fetchall()
    assert {r["firm_personal"]: (r["n"], r["s"]) for r in rows} == {"Firm": (5, 721000), "Personal": (5, 898860)}


def test_upi_screenshots_all_attached(con):
    assert con.execute("SELECT COUNT(*) FROM upi_captures WHERE matched_txn_id IS NOT NULL").fetchone()[0] == 5


def test_fastag(con):
    kinds = con.execute("SELECT kind, COUNT(*), SUM(amount) FROM transactions WHERE source_type='fastag' "
                        "GROUP BY kind ORDER BY kind").fetchall()
    assert [tuple(k) for k in kinds] == [("expense", 4, 53500), ("transfer", 1, 100000)]


def test_wrong_pdf_password_and_cross_format_duplicates(pack, con):
    _, files, _ = pack
    with pytest.raises(ValueError, match="password"):
        parse.read_statement(files["bank_pdf"].read_bytes(), files["bank_pdf"].name, "wrong")
    rows = parse.read_statement(files["bank_xlsx"].read_bytes(), files["bank_xlsx"].name)
    r = service.import_rows(con, "bank", 1, rows)
    assert (r["added"], r["skipped"]) == (0, 10)             # Excel copy of the PDF statement adds nothing


def test_credit_card_imported_and_pending(con):
    rows = con.execute("SELECT kind, review_status, COUNT(*) n, SUM(amount) s FROM transactions "
                       "WHERE source_type='card' GROUP BY kind, review_status").fetchall()
    assert {(r["kind"], r["review_status"]): (r["n"], r["s"]) for r in rows} == {
        ("expense", "pending"): (6, 1577900), ("transfer", "pending"): (1, 625000)}
    assert con.execute("SELECT COUNT(*) FROM transactions WHERE source_type<>'card' AND review_status='pending'"
                       ).fetchone()[0] == 0
    cov = months.card_statement_check(con, 2026, 11)
    assert [(c["statement_date"], c["status"]) for c in cov] == [("2026-11-30", "received")]


def test_card_pdf_password(pack):
    _, files, _ = pack
    with pytest.raises(ValueError, match="password"):
        parse.read_statement(files["card_pdf"].read_bytes(), files["card_pdf"].name, "ABC2026")
    rows = parse.read_statement(files["card_pdf"].read_bytes(), files["card_pdf"].name, "DEMO4321")
    assert len(rows) == 7 and rows[0]["direction"] == "credit"


def test_invoices_reconcile_to_statement_lines():
    amounts = {k: demo_aica.to_paise(a) for k, _, _, _, a, *_ in demo_aica.BANK_LINES}
    amounts.update({k: demo_aica.to_paise(a) for k, _, _, _, a, _ in demo_aica.CARD_LINES})
    for key, (name, amount, kind, spec) in demo_invoices.DOCUMENTS.items():
        assert amount == amounts[key], name
        _, pdf, gst = demo_invoices.build(key)                     # build() refuses a mismatch
        if kind == "tax":
            c = demo_invoices.compute(spec)
            assert c["taxable"] + c["gst"] + c["round_off"] == amount and abs(c["round_off"]) < 50
            assert len(spec["no"]) <= 16                           # Rule 46(b): serial number up to 16 characters
            assert gstin_valid(spec["supplier"]["gstin"])
    assert demo_aica.doc_gst("food") == 6906 and demo_aica.doc_gst("cc_soft") == 90000


def test_backlog_hidden_in_demo(pack):
    import re
    from expclaim.web import create_app
    c = create_app(pack[2]["root"], testing=True).test_client()
    t = re.search(r'_csrf" value="(\w+)', c.get("/login").get_data(as_text=True)).group(1)
    c.post("/login", data={"password": "Demo@12345", "_csrf": t})
    h = c.get("/").get_data(as_text=True)
    assert "Backlog" not in h and "<h1>2026-11" in h
    t = re.search(r'_csrf" value="(\w+)', c.get("/settings").get_data(as_text=True)).group(1)
    c.post("/settings", data={"action": "display", "show_backlog": "1", "_csrf": t})
    assert "Backlog" in c.get("/").get_data(as_text=True)
    c.post("/settings", data={"action": "display", "_csrf": t})            # restore: hidden


def test_claim_and_reports(pack, con):
    _, _, p = pack
    assert months.month_status(con, 2026, 11) == "under review"
    r = reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
    assert r["claim_no"] == "CLM-2026-11"
    d = claims.claim_data(con, r["claim_id"])
    c = d["claim"]
    assert (c["total"], c["firm_cost"], c["client_recharge"]) == (774500, 322000, 452500)
    assert d["itc_total"] == 36000                            # stationery 270 + courier 90
    itc = {ln["payee"]: ln["itc"] for ln in d["lines"]}
    assert itc["HOTEL PANCHAVATI RESTAURANT"] == "BLOCKED" and itc["OM STATIONERY MART"] == "ITC"
    assert itc["SHREE BALAJI PETROLEUM"] == "NOGST" and itc["TOLL VASHI PLAZA SION-PANVEL"] == "NOGST"
    ex = {(e["type"]) for e in d["exceptions"]}
    assert {"Over limit", "Rule 33 decision pending", "No receipt"} <= ex
    assert "ABC & Associates" in PdfReader(str(r["pack"])).pages[0].extract_text()
    xyz = claims.client_lines(con, 1, "2026-11-01", "2026-11-30")
    pqr = claims.client_lines(con, 2, "2026-11-01", "2026-11-30")
    assert sum(l["amount"] for l in xyz) == 357000 and sum(l["amount"] for l in pqr) == 95500
    for cid in (1, 2):
        assert reports.generate_client_report(con, cid, "2026-11-01", "2026-11-30", p["files"], p["reports"]).exists()
    assert reports.generate_personal_report(con, 2026, 11, p["files"], p["reports"]).exists()
    fl = claims.firm_lines(con, "2026-11-01", "2026-11-30")
    assert (sum(l["amount"] for l in fl["recoverable"]), sum(l["amount"] for l in fl["admin"])) == (452500, 322000)

    # On camera: review the card lines as suggested in the README, then an addendum picks them up
    cat = {r["name"]: r["id"] for r in con.execute("SELECT id, name FROM categories")}
    firm_gstin = con.execute("SELECT gstin FROM firm").fetchone()[0]
    for key, _, det, *_ in demo_aica.CARD_LINES:
        if key not in demo_aica.CARD_SUGGESTED:
            continue
        fp, category, client, rech, purpose = demo_aica.CARD_SUGGESTED[key]
        gst = demo_aica.doc_gst(key)
        con.execute("UPDATE transactions SET firm_personal=?, category_id=?, client_id=?, rechargeable=?, purpose=?, "
                    "gst_amount=?, invoice_gstin=?, review_status='reviewed' WHERE narration=? AND source_type='card'",
                    (fp, cat[category], {"PQR": 2}.get(client), rech, purpose, gst,
                     firm_gstin if gst else None, det))
    con.commit()
    a1 = reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
    d1 = claims.claim_data(con, a1["claim_id"])
    assert a1["claim_no"] == "CLM-2026-11-A1"
    assert (d1["claim"]["total"], d1["claim"]["client_recharge"], d1["itc_total"]) == (944000, 118000, 126000)
    assert {ln["payee"]: ln["itc"] for ln in d1["lines"]}["METRO CABS MUMBAI"] == "BLOCKED"


def test_single_claim_after_card_review(tmp_path):
    """README 3.0.2, right-hand column: card lines reviewed first, then one claim."""
    files = demo_aica.build_documents(tmp_path / "docs")
    demo_aica.load(tmp_path / "data", files, "reviewed")
    p = paths(tmp_path / "data")
    con = db.connect(p["db"])
    cat = {r["name"]: r["id"] for r in con.execute("SELECT id, name FROM categories")}
    gstin = con.execute("SELECT gstin FROM firm").fetchone()[0]
    for key, _, det, *_ in demo_aica.CARD_LINES:
        if key in demo_aica.CARD_SUGGESTED:
            fp, category, client, rech, purpose = demo_aica.CARD_SUGGESTED[key]
            gst = demo_aica.doc_gst(key)
            con.execute("UPDATE transactions SET firm_personal=?, category_id=?, client_id=?, rechargeable=?, "
                        "gst_amount=?, invoice_gstin=?, review_status='reviewed' WHERE narration=?",
                        (fp, cat[category], 2 if client else None, rech, gst, gstin if gst else None, det))
    con.commit()
    d = claims.claim_data(con, reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])["claim_id"])
    c = d["claim"]
    assert (len(d["lines"]), c["total"], c["firm_cost"], c["client_recharge"], d["itc_total"]) == \
        (12, 1718500, 1148000, 570500, 162000)
    assert sum(l["amount"] for l in claims.client_lines(con, 2, "2026-11-01", "2026-11-30")) == 213500
    assert sum(l["amount"] for l in claims.personal_lines(con, 2026, 11)) == 1532760
    _firm_report_checks(con, p)
    con.close()


def _firm_report_checks(con, p):
    """Firm expenses report after card review: Recoverable from Client 5,705.00; Firm Admin Expenses 11,480.00."""
    from openpyxl import load_workbook
    fl = claims.firm_lines(con, "2026-11-01", "2026-11-30")
    rec, adm = fl["recoverable"], fl["admin"]
    assert sum(l["amount"] for l in rec) == 570500 and sum(l["amount"] for l in adm) == 1148000
    assert {l["client"] for l in rec} == {"XYZ Pvt Ltd", "PQR Ltd"} and not any(l["client"] and l["rechargeable"] for l in adm)
    assert [l["serial"] for l in rec] == [f"A-{i}" for i in range(1, len(rec) + 1)]
    assert [l["serial"] for l in adm] == [f"B-{i}" for i in range(1, len(adm) + 1)]
    assert {l["claim_no"] for l in rec + adm} == {"CLM-2026-11"}
    out = reports.generate_firm_report(con, "2026-11-01", "2026-11-30", p["files"], p["reports"])
    reader = PdfReader(str(out))
    text = " ".join(pg.extract_text() for pg in reader.pages)
    # Supporting documents: one bookmark per line under each section, each page stamped with its serial
    marks = {o.title if not isinstance(o, list) else "children": o for o in reader.outline}
    assert "A. Recoverable from Client - supporting documents" in marks and "B. Firm Admin Expenses - supporting documents" in marks
    kids = [o for o in reader.outline if isinstance(o, list)]
    assert [len(k) for k in kids] == [len(rec), len(adm)]
    for ln in rec + adm:
        assert f"{ln['serial']} | " in text, ln["serial"]
    upi = sum(1 for ln in rec + adm for a in ln["attachments"] if a["kind"] == "upi_screenshot")
    inv = sum(1 for ln in rec + adm for a in ln["attachments"] if a["kind"] == "receipt")
    assert (upi, inv) == (4, 5)          # card invoices 06-08 are attached on camera
    assert len(reader.pages) > 2 + len(rec) + len(adm) - 1
    for s in ("Firm expenses report", "A. Recoverable from Client", "B. Firm Admin Expenses", "11,480.00", "5,705.00", "17,185.00"):
        assert s in text, s
    wb = load_workbook(out.with_suffix(".xlsx"))
    assert wb.sheetnames == ["Summary", "Recoverable from Client", "Firm Admin Expenses"]
    assert [wb["Summary"].cell(r, 3).value for r in (5, 6, 7)] == [5705.0, 11480.0, 17185.0]
    assert wb["Firm Admin Expenses"].cell(1, 19).value == "Claim No."
    log = con.execute("SELECT * FROM report_log WHERE report_type LIKE 'Firm expenses%'").fetchone()
    assert log["total"] == 1718500 and "Recoverable from Client Rs 5,705.00" in log["note"]
