"""Builds the demonstration data set:

    demo_data/1_Before/               files with every exception the tool can detect
    demo_data/2_After_Remediated/     the same files after remediation (tool shows no exceptions)
    demo_data/Demo_Issues_and_Remediation.xlsx   issues highlighted (before) and fixes highlighted (after)

    python tools/generate_demo_data.py
"""

from pathlib import Path

import pandas as pd
from openpyxl import Workbook
from openpyxl.comments import Comment
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "demo_data"
BEFORE, AFTER = OUT / "1_Before", OUT / "2_After_Remediated"

NAMES = {
    "1002": "HDFC Bank Current A/c", "1101": "Trade Receivables", "1501": "Plant & Machinery",
    "2001": "Trade Payables", "2301": "Provision for Expenses", "3001": "Share Capital",
    "3101": "Retained Earnings", "4001": "Sales - Domestic", "4101": "Other Income",
    "5001": "Purchases - Raw Material", "5201": "Rent", "5203": "Repairs & Maintenance",
    "5501": "Miscellaneous Expenses", "9999": "Suspense Account",
}
OPENING = {"1002": 1285640.75, "1101": 342815.60, "1501": 2450000.00, "2001": -296417.30,
           "3001": -2500000.00}
OPENING["3101"] = -round(sum(OPENING.values()), 2)

# Journal: no, date, time, source, user, narration, [(acct, dr, cr)]
# Combinations used: A Purchases/Payables, B Debtors/Sales, C Bank/Debtors, D Payables/Bank,
#                    E Rent/Bank, F Repairs/Bank  (each used >= 3 times, so none is "rare")
CLEAN = {
    1: ("03-04-2024", "10:15", "Purchase", "accts_neha", "Purchase bill PB-2217 - Surat Fabrics", [("5001", 37615.25, 0), ("2001", 0, 37615.25)]),
    2: ("05-04-2024", "11:20", "Sales", "accts_priya", "Sales invoice SI-1041 - Mehta Traders", [("1101", 58327.40, 0), ("4001", 0, 58327.40)]),
    3: ("10-04-2024", "14:05", "Bank Receipt", "accts_rahul", "Receipt from Mehta Traders against SI-1041", [("1002", 58327.40, 0), ("1101", 0, 58327.40)]),
    4: ("15-04-2024", "12:30", "Bank Payment", "accts_rahul", "Payment to Surat Fabrics against PB-2217", [("2001", 37615.25, 0), ("1002", 0, 37615.25)]),
    5: ("06-05-2024", "16:20", "Bank Payment", "accts_neha", "Office rent May 2024", [("5201", 42350.60, 0), ("1002", 0, 42350.60)]),
    6: ("14-05-2024", "11:42", "Purchase", "accts_neha", "Purchase bill PB-2231 - Shree Yarn", [("5001", 41280.60, 0), ("2001", 0, 41280.60)]),
    7: ("21-05-2024", "15:10", "Sales", "accts_priya", "Sales invoice SI-1042 - Kapoor Retail", [("1101", 91624.42, 0), ("4001", 0, 91624.42)]),
    8: ("12-06-2024", "17:05", "Bank Receipt", "accts_rahul", "Part receipt from Kapoor Retail against SI-1042", [("1002", 61250.35, 0), ("1101", 0, 61250.35)]),
    9: ("18-06-2024", "12:15", "Bank Payment", "accts_rahul", "Payment to Shree Yarn against PB-2231", [("2001", 41280.60, 0), ("1002", 0, 41280.60)]),
    10: ("05-07-2024", "10:35", "Bank Payment", "accts_neha", "Office rent July 2024", [("5201", 43120.75, 0), ("1002", 0, 43120.75)]),
    11: ("16-07-2024", "15:40", "Bank Payment", "accts_rahul", "Boiler repair - invoice R-512", [("5203", 18745.30, 0), ("1002", 0, 18745.30)]),
    12: ("05-08-2024", "11:00", "Bank Payment", "accts_neha", "Office rent August 2024", [("5201", 43560.40, 0), ("1002", 0, 43560.40)]),
    13: ("20-08-2024", "14:30", "Sales", "accts_priya", "Sales invoice SI-1063 - Mehta Traders", [("1101", 248315.40, 0), ("4001", 0, 248315.40)]),
    14: ("06-09-2024", "11:10", "Purchase", "accts_neha", "Purchase bill PB-2245 - Surat Fabrics", [("5001", 29874.35, 0), ("2001", 0, 29874.35)]),
    15: ("16-08-2024", "12:20", "Sales", "accts_priya", "Sales invoice SI-1060 - Kapoor Retail", [("1101", 64230.75, 0), ("4001", 0, 64230.75)]),
    16: ("08-10-2024", "13:50", "Bank Payment", "accts_rahul", "Payment to Surat Fabrics on account", [("2001", 31174.07, 0), ("1002", 0, 31174.07)]),
    17: ("14-10-2024", "15:20", "Bank Receipt", "accts_rahul", "Receipt from Kapoor Retail against SI-1060", [("1002", 64230.75, 0), ("1101", 0, 64230.75)]),
    18: ("11-11-2024", "16:10", "Bank Payment", "accts_rahul", "Repair of loom motor - invoice R-540", [("5203", 12650.40, 0), ("1002", 0, 12650.40)]),
    19: ("19-11-2024", "13:30", "Purchase", "accts_neha", "Purchase bill PB-2290 - Shree Yarn", [("5001", 14700.00, 0), ("2001", 0, 14700.00)]),
    20: ("10-12-2024", "11:45", "Bank Payment", "accts_neha", "Payment to Shree Yarn against PB-2290", [("2001", 49876.45, 0), ("1002", 0, 49876.45)]),
    21: ("16-12-2024", "12:40", "Sales", "accts_priya", "Sales invoice SI-1077 - Mehta Traders", [("1101", 75310.20, 0), ("4001", 0, 75310.20)]),
    22: ("13-01-2025", "10:50", "Bank Payment", "accts_rahul", "Repair of boiler pump - invoice R-561", [("5203", 22415.85, 0), ("1002", 0, 22415.85)]),
    23: ("21-01-2025", "14:25", "Bank Payment", "accts_rahul", "Repair of compressor - invoice R-566", [("5203", 35120.30, 0), ("1002", 0, 35120.30)]),
    24: ("18-02-2025", "10:20", "Purchase", "accts_neha", "Purchase bill PB-2271 - Surat Fabrics", [("5001", 27450.90, 0), ("2001", 0, 27450.90)]),
}

# ---------------------------------------------------------------------------
# Planted issues: how each journal looks BEFORE remediation
# (id, criterion, journal, issue, remediation, change-function on the BEFORE journal dict)
# ---------------------------------------------------------------------------
ISSUES = []


def issue(ref, crit, jno, problem, fix):
    ISSUES.append({"Ref": ref, "Criterion": crit, "Journal": jno, "Issue found by the tool": problem,
                   "Remediation (After file)": fix})


def before_journals():
    j = {k: [v[0], v[1], v[2], v[3], v[4], [list(x) for x in v[5]]] for k, v in CLEAN.items()}
    j[10][5].append(["5501", 0.0, 0.0])
    issue("DV1", "Data validation", 10, "Zero-value line (account 5501, Dr 0 / Cr 0)", "Zero line deleted")
    j[11][1] = "23:40"
    issue("E01", "C01 Specific times", 11, "Posted at 23:40, outside business hours 09:00-19:00",
          "Re-posted after approval during business hours (15:40)")
    j[12][5] = [["5201", 50000.0, 0], ["1002", 0, 50000.0]]
    issue("E02", "C02 Rounded amounts", 12, "Rent booked at round 50,000 (estimate)",
          "Corrected to rent invoice amount 43,560.40")
    j[13][5] = [["1101", 2483154.0, 0], ["4001", 0, 2483154.0]]
    issue("E03", "C03 Large amounts", 13, "Sale of 24,83,154.00 - above 10,00,000 threshold",
          "Keying error (decimal point): corrected to invoice value 2,48,315.40")
    j[14][0] = "07-09-2024"
    issue("E04", "C04 Weekends", 14, "Posted on Saturday 07-09-2024", "Posting date corrected to document date Friday 06-09-2024")
    j[15][0] = "15-08-2024"
    issue("E05", "C05 Specific dates", 15, "Posted on 15-Aug-2024 (Independence Day)", "Posting date corrected to 16-08-2024")
    issue("E06", "C06 Missing JEs", 16, "Journal JV/24-25/0016 missing from the GL dump (number gap)",
          "GL re-extracted: JV/24-25/0016 included (also clears recon difference R2)")
    j[17][4] = "Adjusted per CFO instruction"
    issue("E07", "C07 Specific comments", 17, "Narration 'Adjusted per CFO instruction'",
          "Proper narration with supporting reference entered")
    j[18][4] = ""
    issue("E08", "C07 Specific comments", 18, "Blank narration", "Narration completed: 'Repair of loom motor - invoice R-540'")
    j[19][5] = [["5001", 15200.0, 0], ["2001", 0, 14700.0]]
    issue("E09", "C09 Out of balance", 19, "Dr 15,200 vs Cr 14,700 - out of balance by 500",
          "Debit corrected to 14,700 per bill PB-2290 (also clears recon difference R1)")
    j[20][5] = [["2001", 49999.0, 0], ["1002", 0, 49999.0]]
    issue("E10", "C10 Ends in 999", 20, "Payment of 49,999 - just below 50,000 approval limit",
          "Corrected to actual bill amount 49,876.45; approval documented")
    j[21] = ["16-12-2024", "12:40", "Journal", "temp_user01", "Transfer from reserves",
             [["3101", 75310.20, 0], ["4101", 0, 75310.20]]]
    issue("E11", "C13 Rare combination / C17 User", 21,
          "Retained Earnings Dr / Other Income Cr - unusual combination, posted by temp_user01",
          "Misclassified sale: accounts corrected to Trade Receivables / Sales; user corrected")
    j[23][4] = "Misc transfer"
    j[23][5] = [["9999", 35120.30, 0], ["1002", 0, 35120.30]]
    issue("E12", "C07 Keyword / C13 / Recon", 23,
          "Posted to Suspense 9999 (not in TB) with narration 'Misc transfer'",
          "Reclassified to Repairs 5203 with invoice narration (also clears recon difference R3)")
    j[25] = ["18-02-2025", "15:55", "Purchase", "accts_neha", "Purchase bill PB-2271 - Surat Fabrics",
             [["5001", 27450.90, 0], ["2001", 0, 27450.90]]]
    issue("E13", "C12 Duplicates", "24 & 25", "JV 0025 duplicates JV 0024 (same bill, amount and date)",
          "Duplicate JV/24-25/0025 reversed / removed")
    j[26] = ["03-04-2025", "11:10", "Sales", "accts_priya", "Sales invoice SI-1203", [["1101", 58740.30, 0], ["4001", 0, 58740.30]]]
    issue("E14", "X01 Outside period", 26, "Dated 03-04-2025 - belongs to next financial year (cut-off)",
          "Removed from FY 2024-25 GL extract (also clears recon difference R4)")
    del j[16]
    return j


def to_frame(journals):
    rows = []
    for no in sorted(journals):
        d, t, src, user, narr, legs = journals[no]
        for a, dr, cr in legs:
            rows.append({"Journal_No": f"JV/24-25/{no:04d}", "Posting_Date": d, "Entry_Time": t,
                         "Account_Code": a, "Account_Name": NAMES[a], "Debit": round(dr, 2),
                         "Credit": round(cr, 2), "Narration": narr, "Source": src, "User": user})
    return pd.DataFrame(rows)


def tb_frame(balances):
    accts = [a for a in NAMES if a != "9999"]
    b = pd.Series({a: balances.get(a, 0.0) for a in accts}).round(2)
    return pd.DataFrame({"Account_Code": accts, "Account_Name": [NAMES[a] for a in accts],
                         "Debit": b.clip(lower=0).values + 0.0, "Credit": (-b).clip(lower=0).values + 0.0})


def movement(gl):
    return (gl["Debit"] - gl["Credit"]).groupby(gl["Account_Code"]).sum()


def main():
    BEFORE.mkdir(parents=True, exist_ok=True)
    AFTER.mkdir(parents=True, exist_ok=True)
    jb = before_journals()
    gl_before = to_frame(jb)
    gl_after = to_frame(CLEAN)

    close_after = dict(OPENING)
    for a, v in movement(gl_after).items():
        close_after[a] = close_after.get(a, 0) + v

    # Closing TB as the ERP printed it BEFORE remediation
    erp = {k: v for k, v in jb.items() if k != 26}          # next-year entry not in FY TB
    erp[16] = list(CLEAN[16])                               # JV 0016 is in the ERP, missing from GL extract
    erp[19] = list(CLEAN[19])                               # ERP holds the balanced 14,700 entry
    gl_erp = to_frame(erp)
    gl_erp = gl_erp[gl_erp["Account_Code"] != "9999"]       # TB export dropped the Suspense account
    close_before = dict(OPENING)
    for a, v in movement(gl_erp).items():
        close_before[a] = close_before.get(a, 0) + v
    close_before["5201"] = close_before.get("5201", 0) + 9000.0      # top-side adjustment in TB only
    close_before["2301"] = close_before.get("2301", 0) - 9000.0
    ISSUES.extend([
        {"Ref": "R1", "Criterion": "TB reconciliation", "Journal": 19, "Issue found by the tool": "5001 Purchases differs by 500 (out-of-balance JV 0019)", "Remediation (After file)": "Fixed by E09"},
        {"Ref": "R2", "Criterion": "TB reconciliation", "Journal": 16, "Issue found by the tool": "2001 and 1002 differ by 31,174.07 - in TB but JV 0016 missing from GL", "Remediation (After file)": "Fixed by E06"},
        {"Ref": "R3", "Criterion": "TB reconciliation", "Journal": 23, "Issue found by the tool": "9999 Suspense in GL but not in TB; closing TB does not balance (35,120.30)", "Remediation (After file)": "Fixed by E12"},
        {"Ref": "R4", "Criterion": "TB reconciliation", "Journal": 26, "Issue found by the tool": "1101 and 4001 differ by 58,740.30 - next-year entry in GL, not in TB", "Remediation (After file)": "Fixed by E14"},
        {"Ref": "R5", "Criterion": "TB reconciliation", "Journal": "-", "Issue found by the tool": "5201 Rent +9,000 and 2301 Provision 9,000: top-side adjustment in TB with no GL journal", "Remediation (After file)": "Top-side adjustment removed from closing TB (or post a proper JV)"},
    ])

    tbo = tb_frame(OPENING)
    tbc_b, tbc_a = tb_frame(close_before), tb_frame(close_after)
    tbo.to_csv(BEFORE / "TB_Opening_Demo.csv", index=False, float_format="%.2f")
    tbc_b.to_csv(BEFORE / "TB_Closing_Demo.csv", index=False, float_format="%.2f")
    gl_before.to_csv(BEFORE / "GL_Dump_Demo.csv", index=False, float_format="%.2f")
    tbo.to_csv(AFTER / "TB_Opening_Demo_Remediated.csv", index=False, float_format="%.2f")
    tbc_a.to_csv(AFTER / "TB_Closing_Demo_Remediated.csv", index=False, float_format="%.2f")
    gl_after.to_csv(AFTER / "GL_Dump_Demo_Remediated.csv", index=False, float_format="%.2f")
    build_workbook(tbo, gl_before, tbc_b, gl_after, tbc_a)
    print(f"Before: {len(gl_before)} GL lines | After: {len(gl_after)} GL lines | issues: {len(ISSUES)}")


# ---------------------------------------------------------------------------
# Highlighted workbook
# ---------------------------------------------------------------------------
RED = PatternFill("solid", fgColor="FFC7CE")
YEL = PatternFill("solid", fgColor="FFFF00")
GRN = PatternFill("solid", fgColor="C6EFCE")
HDR = PatternFill("solid", fgColor="1F3864")
HF = Font(bold=True, color="FFFFFF")
THIN = Side(style="thin", color="BFBFBF")


def _write(ws, df, money=("Debit", "Credit")):
    ws.append(list(df.columns))
    for c in ws[1]:
        c.fill, c.font = HDR, HF
    for r in df.itertuples(index=False):
        ws.append(list(r))
    for j, col in enumerate(df.columns, 1):
        L = ws.cell(1, j).column_letter
        ws.column_dimensions[L].width = max(11, min(48, int(df[col].astype(str).str.len().max()) + 2))
        if col in money:
            for i in range(2, len(df) + 2):
                ws.cell(i, j).number_format = "#,##0.00"
    ws.freeze_panes = "A2"
    if "Debit" in df:
        r = len(df) + 2
        ws.cell(r, 1, "TOTAL").font = Font(bold=True)
        for col in money:
            j = list(df.columns).index(col) + 1
            L = ws.cell(1, j).column_letter
            c = ws.cell(r, j, f"=SUM({L}2:{L}{r - 1})")
            c.font, c.number_format, c.border = Font(bold=True), "#,##0.00", Border(top=THIN)


def _key(df):
    """identify rows by journal + account so before/after rows can be compared"""
    return (df["Journal_No"] + "|" + df["Account_Code"]) if "Journal_No" in df else df["Account_Code"]


def build_workbook(tbo, gl_b, tbc_b, gl_a, tbc_a):
    wb = Workbook()
    g = wb.active
    g.title = "Demo_Guide"
    lines = [
        ("JE Analysis Tool - demonstration script", "title"),
        ("", None),
        ("Setting for both runs: Parameters > Large amount threshold = 1000000 (materiality). Leave all other settings as default.", "bold"),
        ("", None),
        ("STEP 1 - Show the problems", "h"),
        ("1. Click 'Select my files' and choose the 3 files in folder 1_Before (TB_Opening_Demo, TB_Closing_Demo, GL_Dump_Demo).", None),
        ("2. Set Large amount threshold = 1000000 and click Run analysis.", None),
        ("3. Expected: TB reconciliation = NOT RECONCILED, 8 accounts with difference; control checks 2, 3 and 4 FAIL.", None),
        ("4. Overview tab: every exception criterion shows a red count (C01-C05, C07, C09, C10, C12, C13, X01) and C06 shows 1 gap.", None),
        ("5. Data validation tab: 1 zero-value line.  Exceptions Master: flagged journals ranked by risk.", None),
        ("6. Walk through the 'Issue_Register' sheet: each issue is highlighted RED in 'Before_GL' / 'Before_TB_Closing'.", None),
        ("", None),
        ("STEP 2 - Show the remediation", "h"),
        ("7. Click the X on each file box, then 'Select my files' and choose the 3 files in folder 2_After_Remediated.", None),
        ("8. Keep Large amount threshold = 1000000 and click Run analysis.", None),
        ("9. Expected: TB reconciliation = RECONCILED (0 differences, all 4 checks OK); every exception criterion = 0;", None),
        ("   C06 no gaps; Data validation 0 issues; Exceptions Master 0 journals.", None),
        ("10. Show the 'After_GL' / 'After_TB_Closing' sheets: every change is highlighted YELLOW (new rows GREEN); hover a cell to see the old value.", None),
        ("11. Download the Excel workpaper in each run to show the audit trail.", None),
        ("", None),
        ("Colour key:  RED = issue (before)   YELLOW = changed value (after)   GREEN = row added (after)", "bold"),
    ]
    for text, style in lines:
        g.append([text])
        c = g.cell(g.max_row, 1)
        if style == "title":
            c.font = Font(bold=True, size=15, color="1F3864")
        elif style == "h":
            c.font = Font(bold=True, size=12, color="1F3864")
        elif style == "bold":
            c.font = Font(bold=True)
    g.column_dimensions["A"].width = 140

    reg = wb.create_sheet("Issue_Register")
    reg_df = pd.DataFrame(ISSUES)
    reg_df["Journal"] = reg_df["Journal"].map(lambda x: f"JV/24-25/{int(x):04d}" if isinstance(x, int) else x)
    reg_df.insert(5, "Before: tool shows", "Flagged")
    reg_df.insert(6, "After: tool shows", "Cleared")
    _write(reg, reg_df, money=())
    reg.column_dimensions["D"].width = 70
    reg.column_dimensions["E"].width = 70
    for row in reg.iter_rows(min_row=2):
        for c in row:
            c.alignment = Alignment(wrap_text=True, vertical="top")
        row[5].fill, row[6].fill = RED, GRN

    # ---- Before sheets: issues in red ----
    issue_journals = {}
    for it in ISSUES:
        for part in str(it["Journal"]).replace("&", ",").split(","):
            part = part.strip()
            if part.isdigit():
                issue_journals.setdefault(f"JV/24-25/{int(part):04d}", []).append(f"{it['Ref']}: {it['Issue found by the tool']}")
    wsb = wb.create_sheet("Before_GL")
    _write(wsb, gl_b)
    for i, jn in enumerate(gl_b["Journal_No"], start=2):
        if jn in issue_journals:
            for c in wsb[i][:len(gl_b.columns)]:
                c.fill = RED
            wsb.cell(i, 1).comment = Comment("\n".join(issue_journals[jn]), "JE Analysis Tool")
    # where the missing journal would be
    ws_tbo = wb.create_sheet("TB_Opening")
    _write(ws_tbo, tbo)

    wcb = wb.create_sheet("Before_TB_Closing")
    _write(wcb, tbc_b)
    tb_issue = {"5001": "R1", "2001": "R2", "1002": "R2", "1101": "R4", "4001": "R4", "5201": "R5", "2301": "R5"}
    for i, a in enumerate(tbc_b["Account_Code"], start=2):
        if a in tb_issue:
            for c in wcb[i][:4]:
                c.fill = RED
            txt = next(x["Issue found by the tool"] for x in ISSUES if x["Ref"] == tb_issue[a])
            wcb.cell(i, 1).comment = Comment(f"{tb_issue[a]}: {txt}", "JE Analysis Tool")
    r = len(tbc_b) + 3
    wcb.cell(r, 1, "Note R3: account 9999 Suspense Account is missing from this TB, so the TB does not balance.").font = Font(bold=True, color="9C0006")

    # ---- After sheets: changes in yellow, new rows green ----
    def after_sheet(name, after, before, cols):
        ws = wb.create_sheet(name)
        _write(ws, after)
        bk = before.assign(_k=_key(before)).drop_duplicates("_k").set_index("_k")
        for i, (k, row) in enumerate(zip(_key(after), after.itertuples(index=False)), start=2):
            if k not in bk.index:
                for c in ws[i][:len(after.columns)]:
                    c.fill = GRN
                ws.cell(i, 1).comment = Comment("Row added in remediation (not in the Before file)", "JE Analysis Tool")
                continue
            for j, col in enumerate(after.columns):
                if col not in cols:
                    continue
                old, new = bk.at[k, col], getattr(row, col)
                if str(old) != str(new) and not (isinstance(new, float) and abs(float(old or 0) - new) < 0.005):
                    c = ws.cell(i, j + 1)
                    c.fill = YEL
                    c.comment = Comment(f"Was: {old}", "JE Analysis Tool")
        removed = sorted(set(_key(before)) - set(_key(after)))
        if removed:
            r = len(after) + 3
            ws.cell(r, 1, "Rows removed in remediation:").font = Font(bold=True, color="9C0006")
            for n, k in enumerate(removed, 1):
                ws.cell(r + n, 1, k.replace("|", "  account "))
        return ws

    after_sheet("After_GL", gl_a, gl_b, ["Posting_Date", "Entry_Time", "Account_Code", "Account_Name", "Debit", "Credit", "Narration", "User"])
    after_sheet("After_TB_Closing", tbc_a, tbc_b, ["Debit", "Credit"])

    # ---- Recon proof (live formulas) on the After files ----
    s = wb.create_sheet("Recon_Proof_After")
    s.append(["After remediation: Opening (Dr-Cr) + GL (Dr-Cr) - Closing (Dr-Cr) = 0  (live Excel formulas)"])
    s["A1"].font = Font(bold=True, size=12, color="1F3864")
    s.append(["Account_Code", "Account_Name", "Opening", "GL Debit", "GL Credit", "Derived Closing", "Closing TB", "Difference", "Status"])
    for c in s[2]:
        c.fill, c.font = HDR, HF
    no, ng, nc = len(tbo) + 1, len(gl_a) + 1, len(tbc_a) + 1
    for k, (a, nm) in enumerate(zip(tbo["Account_Code"], tbo["Account_Name"]), start=3):
        s.append([a, nm,
                  f"=SUMIF(TB_Opening!$A$2:$A${no},A{k},TB_Opening!$C$2:$C${no})-SUMIF(TB_Opening!$A$2:$A${no},A{k},TB_Opening!$D$2:$D${no})",
                  f"=SUMIF(After_GL!$D$2:$D${ng},A{k},After_GL!$F$2:$F${ng})",
                  f"=SUMIF(After_GL!$D$2:$D${ng},A{k},After_GL!$G$2:$G${ng})",
                  f"=C{k}+D{k}-E{k}",
                  f"=SUMIF(After_TB_Closing!$A$2:$A${nc},A{k},After_TB_Closing!$C$2:$C${nc})-SUMIF(After_TB_Closing!$A$2:$A${nc},A{k},After_TB_Closing!$D$2:$D${nc})",
                  f"=ROUND(F{k}-G{k},2)", f'=IF(ABS(H{k})<=1,"Matched","DIFFERENCE")'])
    last = s.max_row
    s.cell(last + 1, 2, "TOTAL").font = Font(bold=True)
    for j in range(3, 9):
        L = s.cell(2, j).column_letter
        s.cell(last + 1, j, f"=SUM({L}3:{L}{last})").font = Font(bold=True)
    s.cell(last + 1, 9, f'=IF(COUNTIF(I3:I{last},"DIFFERENCE")=0,"RECONCILED","NOT RECONCILED")').font = Font(bold=True, color="006100")
    for row in s.iter_rows(min_row=3, min_col=3, max_col=8):
        for c in row:
            c.number_format = "#,##0.00"
    for col, w in zip("ABCDEFGHI", (13, 26, 15, 14, 14, 16, 15, 12, 14)):
        s.column_dimensions[col].width = w
    wb.save(OUT / "Demo_Issues_and_Remediation.xlsx")


if __name__ == "__main__":
    main()
