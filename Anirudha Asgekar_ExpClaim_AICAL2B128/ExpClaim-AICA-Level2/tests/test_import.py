import csv
import io

from expclaim import sample, storage
from expclaim.importers import parse, service, upi


def _csv(rows, head=("Date", "Narration", "Chq/Ref No", "Withdrawal Amt", "Deposit Amt")):
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Some bank", "preamble"])
    w.writerow(head)
    w.writerows(rows)
    return buf.getvalue().encode()


def test_header_detection_with_preamble():
    rows = parse.read_csv(sample.bank_csv())
    assert len(rows) == 10
    assert rows[0] == {"date": "2026-11-01", "narration": "UPI/631512345671/RAJ FUELS/rajfuels@okaxis/Fuel",
                       "reference": "631512345671", "amount": 250000, "direction": "debit"}
    assert rows[2]["direction"] == "credit"


def test_drcr_column_and_signed_amount():
    rows = parse.read_excel(sample.card_xlsx())
    assert [r["direction"] for r in rows] == ["debit", "debit", "credit", "debit", "debit"]
    signed = parse.read_csv(_csv([("01/11/2026", "REFUND", "", "-100.00")], ("Date", "Description", "Ref No", "Amount")))
    assert signed[0]["direction"] == "credit" and signed[0]["amount"] == 10000


def test_reimport_and_overlap_are_skipped(demo):
    p, con = demo
    rows = parse.read_csv(sample.bank_csv())
    again = service.import_rows(con, "bank", 1, rows)
    assert again["added"] == 0 and again["skipped"] == 10
    overlap = rows[-2:] + [{"date": "2026-11-30", "narration": "UPI/631512349999/NEW SHOP/x@ybl/x",
                            "reference": "631512349999", "amount": 10000, "direction": "debit"}]
    r = service.import_rows(con, "bank", 1, overlap)
    assert (r["added"], r["skipped"]) == (1, 2)


def test_identical_rows_within_one_file_are_both_kept(demo):
    p, con = demo
    tolls = con.execute("SELECT COUNT(*) FROM transactions WHERE narration='TOLL KHED SHIVAPUR PLAZA'").fetchone()[0]
    assert tolls == 2
    rows = [{"date": "2026-11-25", "narration": "TOLL X", "reference": "", "amount": 5000, "direction": "debit"}] * 2
    assert service.import_rows(con, "fastag", 1, rows)["added"] == 2
    assert service.import_rows(con, "fastag", 1, rows)["added"] == 0


def test_transfers_and_tolls_classified(demo):
    p, con = demo
    kind = dict(con.execute("SELECT narration, kind FROM transactions").fetchall())
    assert kind["CREDIT CARD PAYMENT HDFC XX4321"] == "transfer"
    assert kind["PAYMENT RECEIVED - THANK YOU"] == "transfer"
    assert kind["FASTAG RECHARGE ICICI MH12AB1234"] == "transfer"
    assert kind["RECHARGE"] == "transfer"                      # FASTag statement credit
    assert kind["TOLL VASHI PLAZA"] == "expense"
    assert kind["NEFT CR SALARY ABC & CO"] == "income"


def test_parse_upi_narration_formats():
    assert service.parse_upi("UPI/631512345671/RAJ FUELS/rajfuels@okaxis/Fuel") == ("631512345671", "RAJ FUELS")
    assert service.parse_upi("UPI-RAJ FUELS-rajfuels@okaxis-HDFC0000001-412345678901-NOTE") == ("412345678901", "RAJ FUELS")
    assert service.parse_upi("NEFT CR SALARY") == (None, None)


def test_upi_screenshot_attaches_not_duplicates(demo):
    p, con = demo
    t = con.execute("SELECT id FROM transactions WHERE upi_ref='631512345672'").fetchone()
    files = con.execute("SELECT a.kind FROM txn_attachments ta JOIN attachments a ON a.id=ta.attachment_id "
                        "WHERE ta.txn_id=?", (t["id"],)).fetchall()
    assert [f["kind"] for f in files] == ["upi_screenshot"]
    assert con.execute("SELECT COUNT(*) FROM transactions WHERE upi_ref='631512345672'").fetchone()[0] == 1


def test_screenshot_before_statement_matches_later(empty):
    p, con = empty
    con.execute("INSERT INTO bank_accounts (bank, holder, account_no) VALUES ('B','H','1234567890')")
    att, _ = storage.store_file(con, p["files"], b"img", "s.png", "upi_screenshot")
    con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, created_at) VALUES (?,?,?,'x')",
                (att, "777777777777", 12300))
    con.commit()
    r = service.import_rows(con, "bank", 1, [{"date": "2026-05-02", "narration": "UPI/777777777777/SHOP/s@ybl/x",
                                              "reference": "", "amount": 12300, "direction": "debit"}])
    assert r["upi_matched"] == 1


def test_wrong_amount_does_not_match(empty):
    p, con = empty
    con.execute("INSERT INTO bank_accounts (bank, holder, account_no) VALUES ('B','H','1234567890')")
    service.import_rows(con, "bank", 1, [{"date": "2026-05-02", "narration": "UPI/888888888888/S/s@ybl", "reference": "",
                                          "amount": 100, "direction": "debit"}])
    att, _ = storage.store_file(con, p["files"], b"img2", "s.png", "upi_screenshot")
    cid = con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, created_at) VALUES (?,?,?,'x')",
                      (att, "888888888888", 999)).lastrowid
    assert service.match_capture(con, cid) is None


def test_ocr_text_parser():
    text = "Payment successful\n₹840.00\nPaid to CAFE MOCHA PUNE\n03 Nov 2026, 1:15 pm\nUPI transaction ID: 631512345672"
    out = upi.parse_upi_text(text)
    assert out == {"upi_ref": "631512345672", "amount": 84000, "txn_date": "2026-11-03", "payee": "CAFE MOCHA PUNE"}


def test_ocr_text_without_rupee_sign():
    assert upi.parse_upi_text("Payment successful\n840.00\nUPI transaction ID: 631512345672")["amount"] == 84000
    assert upi.parse_upi_text("% 1,250.50\nUTR: 631512345672")["amount"] == 125050


def test_learned_suggestion_applied_on_import(demo):
    p, con = demo
    r = service.import_rows(con, "bank", 1, [{"date": "2026-12-02", "narration": "UPI/631512340001/SHREE STATIONERS/s@ok/x",
                                              "reference": "631512340001", "amount": 5000, "direction": "debit"}])
    t = con.execute("SELECT t.*, c.name FROM transactions t JOIN categories c ON c.id=t.category_id "
                    "WHERE upi_ref='631512340001'").fetchone()
    assert t["name"] == "Stationery and Printing" and t["review_status"] == "pending"


def test_file_store_dedupes_by_hash(empty):
    p, con = empty
    a1, d1 = storage.store_file(con, p["files"], b"same", "a.pdf", "receipt", "2026-11-03")
    a2, d2 = storage.store_file(con, p["files"], b"same", "b.pdf", "receipt", "2026-11-09")
    assert a1 == a2 and not d1 and d2
    stored = con.execute("SELECT stored_path FROM attachments WHERE id=?", (a1,)).fetchone()[0]
    assert stored.startswith("2026/11/") and (p["files"] / stored).read_bytes() == b"same"


def test_rupee_sign_read_as_digit_is_corrected_only_with_exact_reference(empty):
    p, con = empty
    con.execute("INSERT INTO bank_accounts (bank, holder, account_no) VALUES ('B','H','1234567890')")
    service.import_rows(con, "bank", 1, [{"date": "2026-11-22", "narration": "UPI/631512345676/BLUE DART/b@ok",
                                          "reference": "", "amount": 29500, "direction": "debit"}])
    def capture(ref, amount, blob):
        att, _ = storage.store_file(con, p["files"], blob, "s.png", "upi_screenshot")
        return con.execute("INSERT INTO upi_captures (attachment_id, upi_ref, amount, ocr_text, created_at) "
                           "VALUES (?,?,?,'ocr','x')", (att, ref, amount)).lastrowid
    assert service.match_capture(con, capture("631512345699", 429500, b"a")) is None   # wrong reference
    assert service.match_capture(con, capture("631512345676", 529600, b"b")) is None   # other digits differ
    cid = capture("631512345676", 429500, b"c")                                        # Rs read as '4'
    assert service.match_capture(con, cid) is not None
    row = con.execute("SELECT amount, ocr_note FROM upi_captures WHERE id=?", (cid,)).fetchone()
    assert row["amount"] == 29500 and "misread" in row["ocr_note"]


def test_rupee_misread_helper():
    assert service.rupee_misread_amount(429500) == 29500
    assert service.rupee_misread_amount(4050) is None          # single rupee digit
    assert service.rupee_misread_amount(2050000) is None       # 20500 -> 0500 is not a plausible amount


def test_split_pdf_headers_are_recognised():
    table = [["Date", "Narration", "Chq/Ref No", "Withdrawal Am", "tDeposit Am", "t Balance"],
             ["02/11/2026", "UPI/633012345605/FRESH MART\nSUPERMARKET/x@ok/G", "633012345605", "2345.60", "", "47,654.40"]]
    r = parse.rows_from_table(table)
    assert r == [{"date": "2026-11-02", "narration": "UPI/633012345605/FRESH MART SUPERMARKET/x@ok/G",
                  "reference": "633012345605", "amount": 234560, "direction": "debit"}]


def test_tolerant_match_never_maps_short_synonyms_or_value_date():
    m = parse._match_header(["Value Date", "Txn Date", "Description", "Debit", "Credit"])
    assert m["date"] == 1 and m["narration"] == 2 and "drcr" not in m


def test_text_fallback_never_takes_balance_as_amount():
    lines = ["Opening balance 50,000.00",
             "02/11/2026 UPI/633012345605/FRESH MART 2,345.60 47,654.40",
             "05/11/2026 NEFT CR SALARY 10,000.00 57,654.40",
             "06/11/2026 ATM WDL 500.00 57,154.40"]
    r = parse._rows_from_text_lines(lines)
    assert [(x["amount"], x["direction"]) for x in r] == [(234560, "debit"), (1000000, "credit"), (50000, "debit")]
