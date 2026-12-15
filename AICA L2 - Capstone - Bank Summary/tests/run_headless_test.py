"""Headless end-to-end test of bank_statement_categoriser.py (no GUI).

    python run_headless_test.py

Checks: every file parses, balance check passes on correct data, password
handling, merging + duplicate removal, zero uncategorised rows,
Credits = Receipt categories, Debits = Payment categories, expected
categories for known narrations, and writes the output workbooks.
"""
import os
import sys
import collections

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import bank_statement_categoriser as app  # noqa: E402

OUT_DIR = os.path.join(HERE, "output")
os.makedirs(OUT_DIR, exist_ok=True)
failures = []


def check(cond, msg):
    print(("  PASS  " if cond else "  FAIL  ") + msg)
    if not cond:
        failures.append(msg)


def profile(auto=False):
    p = app.ClientProfile()
    if not auto:
        p.use_example_template()        # sections 4-9 check the fixed list
    p.client_name = "Rohan Mehta"
    p.fy = "FY 25-26"
    p.own_accounts = ["30012349723", "50100123456789", "XXXXXXXX4455"]
    p.name_variations = ["ROHAN MEHTA", "R A MEHTA"]
    return p


F_SBI = os.path.join(HERE, "SBI_9723_FY25-26.xlsx")
F_HDFC = os.path.join(HERE, "HDFC_6789_FY25-26.csv")
F_PDF = os.path.join(HERE, "ICICI_4455_FY25-26.pdf")
F_LOCK = os.path.join(HERE, "ICICI_4455_FY25-26_locked.pdf")

print("1. Parsing each file")
expected_rows = {F_SBI: 108, F_HDFC: 108, F_PDF: 120}
parsed = {}
for f, n in expected_rows.items():
    st = app.load_statement_file(f)
    parsed[f] = st
    mism = sum(1 for r in st.rows if r["bal_ok"] is False)
    check(len(st.rows) == n, f"{os.path.basename(f)}: {len(st.rows)} rows (expected {n}) via {st.method}")
    check(mism == 0, f"{os.path.basename(f)}: balance check mismatches = {mism}")
    check(all(r["debit"] > 0 or r["credit"] > 0 for r in st.rows), f"{os.path.basename(f)}: every row has an amount")

pdf_rows = parsed[F_PDF].rows
long_rows = [r for r in pdf_rows if "TILES AND CEMENT" in r["narration"] or "CONSULTANCY SERVICES RENDERED" in r["narration"]]
check(long_rows and all(r["narration"].endswith(("WORK", "RENDERED")) for r in long_rows),
      f"PDF multi-line narrations joined ({len(long_rows)} found)")
check(not any("Page" in r["narration"] or "computer generated" in r["narration"].lower() for r in pdf_rows),
      "PDF page headers/footers not inside narrations")
sbi_wrapped = [r for r in parsed[F_SBI].rows if r["narration"].count("-") >= 3 and "  " not in r["narration"]]
check(len(parsed[F_SBI].rows) == 108, "SBI wrapped description rows merged into previous transaction")

print("2. Password-protected PDF")
try:
    app.load_statement_file(F_LOCK)
    check(False, "locked PDF without password should ask for password")
except app.PasswordRequired:
    check(True, "locked PDF without password -> PasswordRequired")
try:
    app.load_statement_file(F_LOCK, "wrong")
    check(False, "wrong password should be rejected")
except app.PasswordRequired as e:
    check(e.wrong, "wrong password -> PasswordRequired(wrong=True)")
st_lock = app.load_statement_file(F_LOCK, "ROHA1985")
check(len(st_lock.rows) == 120, f"locked PDF with password: {len(st_lock.rows)} rows")

print("3. Merge (same label) + duplicate removal")
merged = app.group_and_merge([("ICICI - 4455", app.load_statement_file(F_PDF)),
                              ("ICICI - 4455", app.load_statement_file(F_LOCK, "ROHA1985"))], True)
check(len(merged) == 1 and len(merged[0].rows) == 120 and merged[0].dupes_removed == 120,
      f"merged rows {len(merged[0].rows)}, duplicates removed {merged[0].dupes_removed}")

print("4. Full pipeline (3 banks -> MultiBank workbook)")
prof = profile()
specs = [(F_SBI, "SBI - 9723", None), (F_HDFC, "HDFC - 6789", None), (F_PDF, "ICICI - 4455", None)]
out = os.path.join(OUT_DIR, app.default_output_name(prof, [1, 2]) if False else "RohanMehta_MultiBank_FY25-26_Categorised.xlsx")
out, sts = app.run_pipeline(specs, prof, out)
check(os.path.basename(out) == "RohanMehta_MultiBank_FY25-26_Categorised.xlsx", f"file name {os.path.basename(out)}")
for st in sts:
    unc = sum(1 for r in st.rows if not r.get("category"))
    check(unc == 0, f"{st.label}: uncategorised rows = {unc}")
    for ch in app.verify_statement(st, prof):
        if not ch.get("info"):
            check(ch["ok"], f"{st.label}: {ch['name']} — {ch['detail']}")

print("5. Expected categories for known narrations")
expect = {
    "INT.PD:30-09-2025 SB A/C 30012349723 CREDIT INTEREST": "SB Interest",
    "CASH DEP-CDM-BRANCH PUNE CAMP-RS 50000-15APR25": "Cash Deposit",
    "UPI-RAHUL DESHMUKH-RAHUL@PAYTM-YESB0000001-784521369852-PAYMENT": "Friends & Family",
    "IMPS-OWN A/C TRANSFER-HDFC TO SBI-RS 25000": "Self Trf",
    "NEFT-NAVKIRAN LLP-INVOICE INV-2025-042 PAYMENT": "Navkiran",
    "UPI-LOTUS JEWELLERS-LOTUS.JEWELLERS@OKSBI-PAYMENT": "Lotus Jewellers",
    "UPI-SUNIL KAMAT-DEPOSIT-RENT FOR MAR 2025": "Rent",
    "NEFT-ZERODHA BROKING LTD-PAYOUT FUNDS": "Zerodha",
    "OKICICI-ICIC0000002-555126592369": "Suspense",
    "NEFT-ROHAN MEHTA-HDFC BANK-50100123456789": "Self Trf",
    "UPI-BUNDL TECHNOLOGIES-SWIGGY ORDER 784521369": "Online Delivery",
    "UPI-ZOMATO LTD-ORDER 456789123-FOOD DELIVERY": "Online Delivery",
    "UPI-BLINKIT-GROCERY ORDER 88812": "Online Delivery",
    "BIL-TATA POWER-CONSUMER NO 100456789-APR 2025": "Tata Power",
    "NACH-LIC OF INDIA-PREMIUM POLICY NO 12345678": "Insurance",
    "NACH-STAR HEALTH INS-PREMIUM POLICY SH784521": "Insurance",
    "UPI/CRED/cred.utility@axisb/payment on/AXIS BANK/412398765432": "Cred Club",
    "UPI-ZERODHA BROKING-FUND TRANSFER TO TRADING": "Zerodha",
    "NEFT-NAVKIRAN LLP-PROFESSIONAL CHARGES Q1": "Navkiran LLP",
    "NEFT-SELF-TO HDFC A/C 50100123456789-RS 100000": "Contra",
    "UPI-PRIYA SHARMA-PRIYA.SHARMA@OKAXIS-BIRTHDAY GIFT": "Friends/ Family",
    "UPI-AMIT JOSHI-AMIT@YBL-SBIN0001234-412345678901": "Friends/ Family",
    "UPI-RAMESH JADHAV-RAMESH@YBLSBI-452178963": "Friends/ Family",
    "ATM-NFS-CASH WDL-SBI ATM HINJEWADI PUNE-15APR25": "Misc",
    "SMS ALERT CHARGES APR-JUN 2025": "Misc",
}
seen = {}
for st in sts:
    for r in st.rows:
        seen.setdefault(r["narration"], (r["category"], r["rule"], r["confidence"], r["dir"]))
for narr, cat in expect.items():
    got = seen.get(narr)
    if got is None:
        print(f"  (not present in data) {narr}")
        continue
    check(got[0] == cat, f"{narr[:55]:<55} -> {got[0]}  [{got[1]}]" + ("" if got[0] == cat else f"  EXPECTED {cat}"))

print("6. Category distribution")
dist = collections.Counter((r["dir"], r["category"]) for st in sts for r in st.rows)
for (d, c), n in sorted(dist.items()):
    print(f"     {'Receipt' if d == 'C' else 'Payment'}  {c:<20} {n}")
print("\n   All distinct narrations -> category / rule / confidence:")
for narr, (cat, rule, conf, d) in sorted(seen.items()):
    print(f"     {d} {narr[:70]:<70} | {cat:<16} | {conf:<8} | {rule}")

print("7. Single-bank workbook + PDF-to-Excel conversion")
prof1 = profile()
out1, sts1 = app.run_pipeline([(F_HDFC, "HDFC - 6789", None)], prof1,
                              os.path.join(OUT_DIR, "RohanMehta_HDFC-6789_FY25-26_Categorised.xlsx"))
check(app.default_output_name(prof1, sts1) == "RohanMehta_HDFC-6789_FY25-26_Categorised.xlsx",
      f"default name {app.default_output_name(prof1, sts1)}")
app.export_raw_conversion(app.load_statement_file(F_PDF), os.path.join(OUT_DIR, "ICICI_4455_converted.xlsx"))
check(os.path.exists(os.path.join(OUT_DIR, "ICICI_4455_converted.xlsx")), "raw PDF conversion written")

print("8. Input files untouched")
check(all(os.path.getsize(f) > 0 for f in (F_SBI, F_HDFC, F_PDF, F_LOCK)), "inputs still present")

print("9. One Excel workbook with several worksheets (one bank account per sheet)")
import openpyxl  # noqa: E402
F_MULTI = os.path.join(HERE, "MultiSheet_FY25-26.xlsx")
mwb = openpyxl.Workbook()
mwb.remove(mwb.active)
sbi_grid = [list(r) for r in app.read_excel_grid(F_SBI)]
# HDFC-style "STATEMENT SUMMARY" footer whose count (30564) looks like an
# Excel date serial: must NOT become a transaction.
sbi_cm = parsed[F_SBI].colmap
footer = [None] * len(sbi_grid[0])
footer[sbi_cm["date"]] = 30564
footer[sbi_cm["debit"]] = 785312.18
footer[sbi_cm["credit"]] = 883492.62
sbi_grid.append(footer)
for title, grid in (("SBI 9723", sbi_grid), ("Blank sheet", []), ("HDFC 6789", app.read_csv_grid(F_HDFC))):
    ws = mwb.create_sheet(title)
    for row in grid:
        ws.append([v for v in row])
mwb.save(F_MULTI)
check(app.excel_sheet_names(F_MULTI) == ["SBI 9723", "Blank sheet", "HDFC 6789"], "all 3 worksheet names found")
out_m = os.path.join(OUT_DIR, "RohanMehta_MultiSheet_FY25-26_Categorised.xlsx")
out_m, sts_m = app.run_pipeline([(F_MULTI, "ignored", None)], profile(), out_m)
check([s.label for s in sts_m] == ["SBI 9723", "HDFC 6789"], f"one account per worksheet: {[s.label for s in sts_m]}")
check([len(s.rows) for s in sts_m] == [108, 108], f"rows per sheet {[len(s.rows) for s in sts_m]} (footer row ignored)")
for st in sts_m:
    for ch in app.verify_statement(st, prof):
        if not ch.get("info"):
            check(ch["ok"], f"{st.label}: {ch['name']} — {ch['detail']}")
owb = openpyxl.load_workbook(out_m)
check(owb.sheetnames[:3] == ["Summary", "SBI 9723", "HDFC 6789"], f"output sheets {owb.sheetnames}")
sm = owb["Summary"]
check(str(sm["A1"].value).endswith("- Bank Statement Summary"), f"A1 = {sm['A1'].value!r}")
check(sm["A2"].value == "FY 25-26  (01-Apr-2025 to 31-Mar-2026)", f"A2 = {sm['A2'].value!r}")
check(sm["A4"].value == "CONSOLIDATED RECEIPTS TOTAL" and sm["E4"].value == "CONSOLIDATED PAYMENTS TOTAL",
      "consolidated titles in A4 / E4")
check(sm["I4"].value == "VERIFICATION" and sm["I5"].value == "Bank sheet" and sm["I6"].value == "SBI 9723",
      "VERIFICATION table in I4:P")
titles = [c.value for c in sm["A"] if isinstance(c.value, str) and c.value.endswith(" - Receipts")]
check(titles == ["SBI 9723 - Receipts", "HDFC 6789 - Receipts"], f"per-bank blocks {titles}")
notes = " ".join(str(c.value) for c in sm["I"] if c.value)
check("Blank sheet" in notes and "blank" in notes, "blank worksheet mentioned in Summary notes")
bank = owb["SBI 9723"]
cat_formulas = [c.value for row in bank.iter_rows() for c in row
                if isinstance(c.value, str) and c.value.startswith("=") and not c.value.startswith("=SUM")]
check(len(cat_formulas) == 108, f"category cells are live links to the amount cell ({len(cat_formulas)} formulas)")

print("10. Auto categories (built from the client's own transactions)")
pa = profile(auto=True)
out_a, sts_a = app.run_pipeline(specs, pa, os.path.join(OUT_DIR, "RohanMehta_Auto_FY25-26_Categorised.xlsx"))
check(pa.category_mode == "auto", "new profile defaults to Auto categories")
rc, pc = pa.category_names("C"), pa.category_names("D")
print("     receipts:", rc)
print("     payments:", pc)
check(rc[-1] == "Suspense" and pc[-1] == "Suspense", "Suspense present and last")
check(len(rc) >= 5 and len(pc) >= 5, f"heads built from data ({len(rc)} receipt / {len(pc)} payment)")
for st in sts_a:
    unc = sum(1 for r in st.rows if not r.get("category"))
    check(unc == 0, f"auto {st.label}: uncategorised rows = {unc}")
    for ch in app.verify_statement(st, pa):
        if not ch.get("info"):
            check(ch["ok"], f"auto {st.label}: {ch['name']} — {ch['detail']}")
    used = {r["category"] for r in st.rows}
    check(used <= set(rc) | set(pc), f"auto {st.label}: every row's category is in the client's list")
# each bank sheet shows only the heads that statement uses
awb = openpyxl.load_workbook(out_a)
for st in sts_a:
    ws_b = awb[st.label[:31]]
    cells = {str(c.value) for row in ws_b.iter_rows(max_row=12) for c in row if c.value}
    want_r, want_p = app.statement_categories(st, pa)
    used = {r["category"] for r in st.rows}
    check(all(c in cells for c in want_r + want_p) and set(want_r + want_p) <= used | {"Suspense"},
          f"{st.label}: sheet columns = its own categories ({len(want_r)}+{len(want_p)})")
# a second run keeps a category the staff added (custom) in Auto mode
pa.receipt_categories.insert(0, {"name": "Consultancy Fees", "nature": "Staff-added", "custom": True})
app.categorise_all(sts_a, pa)
check("Consultancy Fees" in pa.category_names("C"), "staff-added category survives an Auto rebuild")

print("11. PDF with several statements -> one part per statement")
st_main = app.load_statement_file(F_PDF)
check(not getattr(st_main, "extra_parts", []), "single-statement PDF gives one part")
grids = app.PdfConverter(F_PDF).to_grids()
check(len(grids) == 1 and grids[0]["rows"] == 120, f"to_grids(): {[(g['label'], g['rows']) for g in grids]}")
check(app.parse_amount("1,13,382.70CR") == (113382.70, "C") and app.parse_amount("15,457.70 (Cr)") == (15457.70, "C"),
      "CR / (Cr) suffix balances parse")
check(app._fix_ocr_number("1,13t382.70CR") == "1,13,382.70CR", "OCR digit repair")

print("12. One sheet per account, interest split, ACH, reversals")
HDR = ["Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Closing Balance"]
PRE = [["HDFC BANK LTD"], ["MR RAJESH TEST KUMAR"], ["Account No : 50100999988887"], []]
TX = [  # date, narration, debit, credit
    ("01/04/2025", "UPI-ABC TRADERS PVT LTD-ABCTRADERS@HDFCBANK-HDFC0001-512345678901-PAYMENT", 5000, 0),
    ("02/04/2025", "REV-UPI-512345678901-ABC TRADERS PVT LTD", 0, 5000),
    ("05/04/2025", "UPI-RAMESH KUMAR-9876543210@YBL-SBIN0001-511111111111-LOAN", 2000, 0),
    ("09/04/2025", "UPI-RAMESH KUMAR-9876543210@YBL-SBIN0001-522222222222-RETURN", 0, 2000),
    ("10/04/2025", "ACH D- GREENFIELDSCHOOL-PUN-N-1001", 28550, 0),
    ("10/04/2025", "ACH D- GREENFIELDSCHOOL-PUN-N-1001", 0, 28550),
    ("15/04/2025", "ACH/TATAPOWERDIV07072025/1000001", 0, 112.5),
    ("15/04/2025", "ACH/SOMECO HOLDINGS/100002", 0, 45),
    ("30/06/2025", "INTEREST PAID TILL 30-JUN-2025", 0, 4259),
    ("30/06/2025", "IB FD PREMAT INT PAID-50300000012345", 0, 3046),
    ("30/06/2025", "012345020000123 INT:30000.00 AND TAX:3000.00.", 0, 27000),
]


def grid_of(rows):
    bal, out = 100000.0, [list(r) for r in PRE] + [HDR]
    for d, n, dr, cr in rows:
        bal += cr - dr
        out.append([d, n, dr or "", cr or "", round(bal, 2)])
    return out


st_full = app.parse_grid(grid_of(TX), "test.xlsx [Income]")
st_full.account_no = app.statement_identity(st_full).get("account")
ident = app.statement_identity(st_full)
check(ident.get("account") == "50100999988887" and ident.get("bank") == "HDFC",
      f"identity read from the statement header: {ident}")
# an 'Expense' worksheet that repeats only the debits of the same account
st_exp = app.parse_grid(grid_of([t for t in TX if t[2]]), "test.xlsx [Expense]")
st_exp.account_no = app.statement_identity(st_exp).get("account")
merged = app.group_and_merge([("Income", st_full), ("Expense", st_exp)])
check(len(merged) == 1 and len(merged[0].rows) == len(TX),
      f"'Income' + 'Expense' sheets of one account -> one sheet, {len(merged[0].rows) if merged else 0} rows "
      f"(expected {len(TX)})")
check(not app.GENERIC_LABEL_RE.search(merged[0].label), f"vague sheet name replaced: '{merged[0].label}'")
st_m = merged[0]
pt = profile(auto=True)
app.categorise_all([st_m], pt)
by_n = {(r["narration"], r["dir"]): r["category"] for r in st_m.rows}
check(by_n[(TX[0][1], "D")] == app.REVERSALS and by_n[(TX[1][1], "C")] == app.REVERSALS,
      "failed UPI payment + REV-UPI credit -> both in Reversals")
check(by_n[(TX[2][1], "D")] != app.REVERSALS and by_n[(TX[3][1], "C")] != app.REVERSALS,
      "a person paying back the same amount is NOT a reversal")
check(by_n[(TX[5][1], "C")] == app.REVERSALS, "'ACH D-' credit (returned auto-debit) -> Reversals")
check(by_n[(TX[6][1], "C")] != "Suspense" and "div" in by_n[(TX[6][1], "C")].lower(),
      f"ACH with DIV in it -> dividend ({by_n[(TX[6][1], 'C')]})")
check(by_n[(TX[7][1], "C")] == "Suspense", "ACH credit with no dividend wording -> Suspense, not Dividend")
check(app.interest_kind(TX[8][1]) == app.INT_SB, "'INTEREST PAID TILL' -> Savings Bank Interest")
check(app.interest_kind(TX[9][1].upper()) == app.INT_FD, "'FD PREMAT INT' -> FD / TD Interest")
check(app.interest_kind(TX[10][1]) == app.INT_FD, "'Int:… and TAX:…' (deposit interest after TDS) -> FD / TD Interest")
check(app.interest_kind("01234SCSS01234 I-11100 T-0") == app.INT_OTHER, "SCSS interest -> Other Interest")
check(app.interest_kind("SBINT:85.00 AND TAX:27.00") == app.INT_SB, "'SBInt … and TAX' stays Savings Bank Interest")
check(not any(r["category"] in ("", None) for r in st_m.rows), "no row left without a category")

print("13. Contra only when the money comes from / goes to the client's OWN account")
CT = [
    ("01/05/2025", "NEFT CR-UTIB0000104-ACME DESIGNS PRIVATE LIMI-ROHAN MEHTA-UTIBN0000001", 0, 350000),
    ("02/05/2025", "NEFT CR-ICIC0000001-ROHAN MEHTA-ROHAN MEHTA-ICICN00000000001", 0, 50000),
    ("03/05/2025", "SELF 10000001", 15000, 0),
    ("04/05/2025", "XYZ TRUST DONATION FRM ROHAN MEHTA 10000002", 5000, 0),
    ("05/05/2025", "IMPS-500000000021-ORBIT WEB SERVICES LLP-IDFB-XXXXXXX1234-SELF TRANSFER", 5000, 0),
    ("06/05/2025", "UPI/100000000049/From:rohan-1@okhdfcbank/To:paytmqr12ab3c@ptys/UPI", 150, 0),
    ("07/05/2025", "IMPS-500000000089-NEHA VERMA-UTIB-XXXXXXXXXXX2468-PERSONAL", 20000, 0),
]
st_a = app.parse_grid(grid_of(CT), "contra_a.xlsx")
st_a.label, st_a.account_no = "HDFC - 8887", "50100999988887"
# a second uploaded account receives the 20,000 with the same IMPS reference
st_b = app.parse_grid([["Date", "Narration", "Withdrawal Amt", "Deposit Amt", "Closing Balance"],
                       ["07/05/2025", "IMPS/P2A/500000000089/Rohan/X988887/HDFCBANKLTD/Personal", "", 20000, 70000]],
                      "contra_b.xlsx")
st_b.label, st_b.account_no = "AXIS - 2468", "900010012342468"
pc = profile(auto=True)
app.categorise_all([st_a, st_b], pc)
cat_of = {r["narration"]: r["category"] for r in st_a.rows + st_b.rows}
role = lambda n: app.category_role({"name": cat_of[n]})
check(role(CT[0][1]) != "self", f"salary/fees FROM a company, client only the beneficiary -> not Contra ({cat_of[CT[0][1]]})")
check(role(CT[1][1]) == "self", "money from the client's own other account (sender = client) -> Contra")
check(cat_of[CT[2][1]] == "Cash Withdrawal", f"cheque to SELF -> Cash Withdrawal ({cat_of[CT[2][1]]})")
check(role(CT[3][1]) != "self", f"'DONATION FRM <client>' on a debit -> not Contra ({cat_of[CT[3][1]]})")
check(role(CT[4][1]) != "self", f"remark SELF TRANSFER but payee is a business -> not Contra ({cat_of[CT[4][1]]})")
check(role(CT[5][1]) != "self" and cat_of[CT[5][1]] != "Friends & Family",
      f"QR payment 'From:<client>/To:paytmqr…' -> a shop, not Contra / Friends & Family ({cat_of[CT[5][1]]})")
check(role(CT[6][1]) == "self" and app.category_role({"name": st_b.rows[0]["category"]}) == "self",
      "same IMPS reference debited in one uploaded account and credited in another -> both Contra")

print("\nRESULT:", "ALL PASSED" if not failures else f"{len(failures)} FAILURE(S)")
for f in failures:
    print("   -", f)
