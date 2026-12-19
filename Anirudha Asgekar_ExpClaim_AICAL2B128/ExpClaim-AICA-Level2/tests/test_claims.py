from datetime import date

import pytest
from pypdf import PdfReader

from expclaim import claims, months, storage, tagging
from expclaim.importers import service
from expclaim.reports import service as reports


def _flag(con, payee):
    t = con.execute("SELECT * FROM transactions WHERE payee LIKE ? AND firm_personal='Firm'", (f"%{payee}%",)).fetchone()
    cat = con.execute("SELECT * FROM categories WHERE id=?", (t["category_id"],)).fetchone()
    return tagging.gst_flag(t, cat, "27AAPFU0939F1ZV")[0]


def test_gst_flags(demo):
    p, con = demo
    assert _flag(con, "HOTEL") == "ITC"
    assert _flag(con, "CAFE MOCHA") == "BLOCKED"           # firm GSTIN alone does not make food eligible
    assert _flag(con, "TOLL VASHI") == "NOGST"              # toll never highlighted
    assert _flag(con, "RAJ FUELS") == "NOGST"


def test_card_statement_check(demo):
    p, con = demo
    res = months.card_statement_check(con, 2026, 11, today=date(2026, 12, 25))
    assert [(r["statement_date"], r["status"]) for r in res] == [("2026-11-20", "received"), ("2026-12-20", "missing")]
    res = months.card_statement_check(con, 2026, 11, today=date(2026, 12, 15))
    assert res[1]["status"] == "not yet generated"


def test_statement_day_31_in_february(empty):
    p, con = empty
    con.execute("INSERT INTO cards (issuer, last4, statement_day) VALUES ('X','1111',31)")
    res = months.card_statement_check(con, 2027, 2, today=date(2027, 4, 1))
    assert [r["statement_date"] for r in res] == ["2027-02-28"]


def test_claim_addendum_and_no_double_claim(demo):
    p, con = demo
    assert months.month_status(con, 2026, 11) == "under review"
    r = reports.generate_claim(con, 2026, 11, 500000, p["files"], p["reports"])
    assert r["claim_no"] == "CLM-2026-11"
    c = con.execute("SELECT * FROM claims WHERE claim_no='CLM-2026-11'").fetchone()
    assert (c["total"], c["advance"], c["net"]) == (1668000, 500000, 1168000)
    assert c["client_recharge"] == 649000 + 300000 + 12500 * 2 + 4500
    assert months.month_status(con, 2026, 11) == "claimed"
    with pytest.raises(claims.ClaimError):
        claims.create_claim(con, 2026, 11)                  # nothing new
    # new lines arrive and are reviewed -> addendum A1, then A2
    for n, ref in enumerate(("631512340002", "631512340003"), 1):
        service.import_rows(con, "bank", 1, [{"date": "2026-11-29", "narration": f"UPI/{ref}/BLUE DART/b@ok/x",
                                              "reference": ref, "amount": 10000 * n, "direction": "debit"}])
        con.execute("UPDATE transactions SET firm_personal='Firm', category_id=(SELECT id FROM categories WHERE "
                    "name='Courier and Postage'), review_status='reviewed' WHERE upi_ref=?", (ref,))
        con.commit()
        assert months.month_status(con, 2026, 11) == "addendum pending"
        r = reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
        assert r["claim_no"] == f"CLM-2026-11-A{n}"
        d = claims.claim_data(con, r["claim_id"])
        assert len(d["lines"]) == 1 and d["parent"]["claim_no"] == "CLM-2026-11"
    with pytest.raises(Exception):                          # DB-level guard: a line can be in one claim only
        con.execute("INSERT INTO claim_lines (claim_id, txn_id, serial_no) VALUES (2, "
                    "(SELECT txn_id FROM claim_lines WHERE claim_id=1 LIMIT 1), 99)")


def test_claim_pack_contents(demo):
    p, con = demo
    r = reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
    pdf = PdfReader(str(r["pack"]))
    titles = [o.title for o in pdf.outline if not isinstance(o, list)]
    assert titles == ["1. Summary", "2. Detailed schedule", "3. Supporting annexure", "4. Exceptions list"]
    text = "\n".join(pg.extract_text() for pg in pdf.pages)
    assert "S.No. 1 | CLM-2026-11" in text and "S.No. 8 | CLM-2026-11" in text
    assert "Declaration" in text and "001234565678" in text   # full account no. only on claim form
    assert "Rupees Sixteen Thousand Six Hundred Eighty Only" in text
    d = claims.claim_data(con, r["claim_id"])
    types = {(e["serial"], e["type"]) for e in d["exceptions"]}
    assert (1, "Over limit") in types                         # hotel 6,490 > 5,000 limit
    assert (5, "No receipt") in types
    assert any(t == "Rule 33 decision pending" for _, t in types)
    log = con.execute("SELECT report_type, claim_no FROM report_log").fetchall()
    assert len(log) == 2 and all(row["claim_no"] == "CLM-2026-11" for row in log)
    assert r["xlsx"].exists()


def test_lock_blocks_claims_reports_and_lists_late_lines(demo):
    p, con = demo
    reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
    with pytest.raises(ValueError):
        months.lock_month(con, 2026, 11, "lock it")
    months.lock_month(con, 2026, 11, "LOCK 2026-11")
    assert months.month_status(con, 2026, 11) == "locked"
    service.import_rows(con, "bank", 1, [{"date": "2026-11-30", "narration": "UPI/631512340009/LATE/l@ok/x",
                                          "reference": "631512340009", "amount": 7000, "direction": "debit"}])
    con.execute("UPDATE transactions SET firm_personal='Firm', review_status='reviewed', category_id=1 "
                "WHERE upi_ref='631512340009'")
    con.commit()
    with pytest.raises(claims.ClaimError):
        reports.generate_claim(con, 2026, 11, 0, p["files"], p["reports"])
    # Decision 3 (revised): Report Engine reports (client-wise, firm expenses, personal) remain available for a locked month
    assert reports.generate_personal_report(con, 2026, 11, p["files"], p["reports"]).exists()
    assert reports.generate_client_report(con, 1, "2026-11-01", "2026-12-31", p["files"], p["reports"]).exists()
    assert reports.generate_firm_report(con, "2026-11-01", "2026-11-30", p["files"], p["reports"]).exists()
    late = [t["payee"] for t in months.late_unclaimed(con, 2026, 11)]
    assert "LATE" in late
    assert con.execute("SELECT COUNT(*) FROM claims").fetchone()[0] == 1   # not added automatically


def test_client_and_personal_reports(demo):
    p, con = demo
    out = reports.generate_client_report(con, 1, "2026-11-01", "2026-11-30", p["files"], p["reports"])
    lines = claims.client_lines(con, 1, "2026-11-01", "2026-11-30")
    assert sum(ln["amount"] for ln in lines) == 649000 + 300000 + 12500 * 2 + 4500
    assert "CAFE MOCHA PUNE" not in [ln["payee"] for ln in lines]          # client visit, but firm-borne
    assert out.exists() and out.with_suffix(".xlsx").exists()
    out2 = reports.generate_personal_report(con, 2026, 11, p["files"], p["reports"])
    assert "BIGBASKET" in PdfReader(str(out2)).pages[0].extract_text()


def test_backlog_and_next_month(demo):
    p, con = demo
    rows = months.backlog(con, today=date(2026, 12, 15))
    assert rows[0]["ym"] == "2026-04" and rows[-1]["ym"] == "2026-12"
    assert months.next_to_process(con, today=date(2026, 12, 15))["ym"] == "2026-04"   # no data yet = not started
    assert rows[7]["status"] == "under review"


def test_retention_flags_never_deletes(demo):
    p, con = demo
    con.execute("UPDATE transactions SET txn_date='2017-01-05' WHERE id=1")
    con.commit()
    r = storage.retention_review(con, today=date(2026, 12, 15))
    assert r["cutoff"] == "2018-12-15" and [t["id"] for t in r["transactions"]] == [1]
    assert con.execute("SELECT COUNT(*) FROM transactions WHERE id=1").fetchone()[0] == 1


def test_backup_copies_data(demo, tmp_path):
    p, con = demo
    dest_parent = tmp_path / "usb"
    dest_parent.mkdir()
    dest = storage.backup(p["db"], p["root"], dest_parent)
    assert (dest / "expclaim.sqlite3").exists() and (dest / "files").is_dir()
    assert not (dest / ".session_key").exists()
    with pytest.raises(ValueError):
        storage.backup(p["db"], p["root"], p["root"] / "files")
