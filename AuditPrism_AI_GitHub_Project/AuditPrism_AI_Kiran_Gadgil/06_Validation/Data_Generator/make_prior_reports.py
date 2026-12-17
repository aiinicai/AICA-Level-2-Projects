"""Creates fictitious earlier audit reports of Shreeyash Engineering Pvt. Ltd. for testing AuditPrism AI's
prior-report follow-up, and adds the expected results to the answer key (sheet "Prior report follow-up").

Files (in <output>/Prior_Audit_Reports/):
  Internal_Audit_Report_FY2024-25.pdf            7 observations (5 repeat this year's planted anomalies, 2 do not)
  Internal_Audit_Report_FY2023-24.docx           3 observations (all repeat)
  Statutory_Auditors_Report_FY2024-25_CARO.pdf   auditor's report with CARO annexure: 2 adverse clauses among clean ones
  Cost_Audit_Report_FY2024-25.pdf                2 observations (no matching test)
  Action_Taken_Report_FY2022-23.xlsx             register of 3 earlier points (2 repeat)
Usage:  python make_prior_reports.py [output folder ...]
"""
import os, sys
import openpyxl
from docx import Document
from docx.shared import Pt
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

FIRM = ["KGG & ASSOCIATES", "Chartered Accountants", "Office 304, Shivaji Nagar, Pune 411005 (fictitious firm)"]
FOOT = "(Fictitious report created for testing AuditPrism AI. Synthetic data.)"

IA25 = [  # (id, observation, priority, response, owner, target, status, expected tests)
    ("P01", "Material purchase invoices were processed and paid without a goods receipt note (GRN) in 9 cases, mainly for consumables and packing material.", "High",
     "The three-way match (PO, GRN, invoice) will be enforced in SAP for all material invoices.", "Head - Purchase", "30-Sep-2025", "Open", "A-GRN"),
    ("P02", "Changes to the vendor master, including the bank account of vendors, were made by the purchase team without a second approval, and no log of changes was reviewed.", "High",
     "Vendor master changes will need approval by Accounts; a monthly change report will be reviewed.", "Head - Accounts", "31-Aug-2025", "Partly implemented", "A-VEN"),
    ("P03", "Bank reconciliation statements were not reviewed by a senior officer; stale cheques older than three months remained in the BRS without follow-up.", "Medium",
     "BRS will be reviewed monthly by the Finance Controller; stale cheques will be reversed.", "Head - Treasury", "30-Jun-2025", "Partly implemented", "B-BRS"),
    ("P04", "Surprise counts of petty cash were not carried out during the year at the plant office.", "Low",
     "Quarterly surprise counts will be done by Internal Audit.", "Head - Accounts", "30-Jun-2025", "Closed", ""),
    ("P05", "Physical verification of components showed shortages that were not investigated before the book stock was adjusted.", "High",
     "Shortages above 2% will be investigated and approved by the Plant Head before adjustment.", "Head - Stores", "31-Mar-2025", "Closed", "C-PV"),
    ("P06", "Debit balances in the creditors' ledger, some older than one year, were not reviewed for recovery or adjustment.", "Medium",
     "Debit balances will be reviewed quarterly and recovered or written off with approval.", "Head - Accounts", "30-Sep-2025", "Open", "B-SGN"),
    ("P07", "Training records of stores staff on safety procedures were not maintained.", "Low",
     "Training register to be maintained by HR.", "Head - HR", "30-Jun-2025", "Closed", ""),
]
IA24 = [
    ("P08", "Duplicate vendor invoices were booked in two cases (same vendor, invoice number and amount); one was paid before detection.", "High",
     "Duplicate invoice check to be activated in SAP.", "Head - Accounts", "30-Jun-2024", "Closed", "A-DUP"),
    ("P09", "Year-end cut-off: sales invoices of the last week of March were reversed in April through credit notes without documented reasons.", "High",
     "Credit notes in April will need approval by the CFO with reasons.", "Head - Sales", "31-Mar-2024", "Closed", "B-CUT"),
    ("P10", "Payments to MSME suppliers were delayed beyond 45 days in several cases, attracting disallowance under section 43B(h) of the Income-tax Act.", "Medium",
     "MSME invoices will be flagged in the payment run.", "Head - Accounts", "30-Jun-2024", "Closed", "B-MSM"),
]
CARO = [("P11", "(ii)(a) The physical verification of inventory has been conducted at reasonable intervals by the management. Discrepancies of 10% or more in the aggregate for the class Components were noticed and have been properly dealt with in the books of account.", "C-PV"),
        ("P12", "(vii)(a) The Company has generally been regular in depositing undisputed statutory dues; however, there have been delays in depositing tax deducted at source in a few months.", "")]
CARO_CLEAN = ["(i)(a) The Company has maintained proper records showing full particulars of property, plant and equipment.",
              "(iii) The Company has not made investments in, provided guarantees to, or granted loans to companies, firms or other parties during the year.",
              "(xi)(a) To the best of our knowledge, no fraud by the Company or on the Company has been noticed or reported during the year."]
COST = [("P13", "Reconciliation between the cost records and the financial records was prepared only at the year end and not every month.", "Medium", ""),
        ("P14", "Abnormal wastage of raw material in the moulding section was not analysed by cause.", "Medium", "")]
ATR = [("P15", "Round-sum manual journals passed by one user were not reviewed by a second person.", "Medium", "Journal approval workflow in SAP", "Head - Accounts", "31-Dec-2023", "Partly implemented", "A-RND"),
       ("P16", "A balance remained in the suspense account at the year end without explanation.", "Medium", "Suspense to be cleared monthly", "Head - Accounts", "31-Mar-2023", "Closed", "B-SUS"),
       ("P17", "Tagging of fixed assets was incomplete at the Bhosari plant.", "Low", "Tagging to be completed", "Head - Admin", "31-Mar-2023", "Open", "")]


def pdf(path, blocks):
    n = ParagraphStyle("n", fontName="Helvetica", fontSize=10.5, leading=14)
    b = ParagraphStyle("b", parent=n, fontName="Helvetica-Bold")
    h = ParagraphStyle("h", parent=n, fontName="Helvetica-Bold", fontSize=13, leading=17)
    st = {"n": n, "b": b, "h": h}
    flow = []
    for kind, text in blocks:
        flow.append(Spacer(1, 8) if kind == "sp" else Paragraph(text.replace("&", "&amp;"), st[kind]))
    SimpleDocTemplate(path, pagesize=A4, leftMargin=55, rightMargin=55, topMargin=50, bottomMargin=50).build(flow)


def ia_blocks(year, items, ref, date):
    B = [("b", FIRM[0])] + [("n", x) for x in FIRM[1:]] + [("sp", ""), ("h", f"Internal Audit Report - FY {year}"), ("n", f"Shreeyash Engineering Pvt. Ltd. Ref: {ref}. Date: {date}"), ("sp", ""),
         ("b", "1. Scope of the audit"), ("n", "The internal audit covered Procure-to-Pay, Order-to-Cash, Treasury, Inventory and the closing process for the year."), ("sp", ""),
         ("b", "2. Executive summary"), ("n", "The key observations are set out below with management's responses and the agreed timelines."), ("sp", ""),
         ("b", "Detailed observations")]
    for i, (pid, obs, pri, resp, owner, target, status, _) in enumerate(items, 1):
        B += [("sp", ""), ("n", f"Observation {i}: {obs}"), ("n", f"Risk rating: {pri}"), ("n", f"Management response: {resp}"), ("n", f"Responsibility: {owner}"), ("n", f"Target date: {target}"), ("n", f"Status: {status}")]
    return B + [("sp", ""), ("n", "For KGG & Associates, Chartered Accountants"), ("n", FOOT)]


def main(outs):
    for out in outs:
        d = os.path.join(out, "Prior_Audit_Reports"); os.makedirs(d, exist_ok=True)
        pdf(os.path.join(d, "Internal_Audit_Report_FY2024-25.pdf"), ia_blocks("2024-25", IA25, "IA/2024-25/07", "20-May-2025"))
        doc = Document(); doc.styles["Normal"].font.name = "Arial"; doc.styles["Normal"].font.size = Pt(10.5)
        for t in FIRM: doc.add_paragraph(t)
        doc.add_paragraph("Internal Audit Report - FY 2023-24").runs[0].bold = True
        doc.add_paragraph("Shreeyash Engineering Pvt. Ltd. Ref: IA/2023-24/07. Date: 22-May-2024")
        doc.add_paragraph("1. Scope of the audit"); doc.add_paragraph("The internal audit covered the purchase, sales, treasury and closing processes.")
        doc.add_paragraph("Detailed observations")
        for i, (pid, obs, pri, resp, owner, target, status, _) in enumerate(IA24, 1):
            for t in (f"Observation {i}: {obs}", f"Risk rating: {pri}", f"Management response: {resp}", f"Responsibility: {owner}", f"Target date: {target}", f"Status: {status}"): doc.add_paragraph(t)
        doc.add_paragraph(FOOT); doc.save(os.path.join(d, "Internal_Audit_Report_FY2023-24.docx"))
        B = [("b", "DESHPANDE JOSHI & CO."), ("n", "Chartered Accountants (fictitious firm)"), ("sp", ""), ("h", "Independent Auditor's Report"), ("n", "To the Members of Shreeyash Engineering Pvt. Ltd."), ("sp", ""),
             ("b", "Report on the Audit of the Financial Statements for the year ended 31 March 2025 (FY 2024-25)"), ("b", "Opinion"),
             ("n", "We have audited the financial statements of the Company. In our opinion, the financial statements give a true and fair view in conformity with the accounting principles generally accepted in India."),
             ("b", "Responsibilities of Management for the Financial Statements"), ("n", "Management is responsible for the preparation of these financial statements and for such internal control as management determines is necessary."),
             ("sp", ""), ("h", "Annexure A to the Independent Auditor's Report"), ("n", "Statement on the matters specified in paragraphs 3 and 4 of the Companies (Auditor's Report) Order, 2020 (CARO)")]
        for t in CARO_CLEAN[:2]: B += [("sp", ""), ("n", t)]
        for pid, t, _ in CARO: B += [("sp", ""), ("n", t)]
        B += [("sp", ""), ("n", CARO_CLEAN[2]), ("sp", ""), ("n", "For Deshpande Joshi & Co., Chartered Accountants. Pune, 25 August 2025."), ("n", FOOT)]
        pdf(os.path.join(d, "Statutory_Auditors_Report_FY2024-25_CARO.pdf"), B)
        B = [("b", "PATWARDHAN & ASSOCIATES"), ("n", "Cost Accountants (fictitious firm)"), ("sp", ""), ("h", "Cost Audit Report - FY 2024-25"), ("n", "Shreeyash Engineering Pvt. Ltd. (Companies (Cost Records and Audit) Rules, 2014)"), ("sp", ""),
             ("b", "Observations and suggestions")]
        for i, (pid, t, pri, _) in enumerate(COST, 1): B += [("sp", ""), ("n", f"{i}. {t}")]
        B += [("sp", ""), ("n", "For Patwardhan & Associates, Cost Accountants. 30 September 2025."), ("n", FOOT)]
        pdf(os.path.join(d, "Cost_Audit_Report_FY2024-25.pdf"), B)
        wb = openpyxl.Workbook(); ws = wb.active; ws.title = "Action Taken Report"
        ws.append(["Action Taken Report on internal audit observations - FY 2022-23 (fictitious)"]); ws.append([])
        ws.append(["Report type", "Year", "Ref", "Observation", "Area", "Department", "Priority", "Agreed action", "Owner", "Target date", "Status"])
        for i, (pid, obs, pri, act, owner, target, status, _) in enumerate(ATR, 1): ws.append(["Internal audit", "2022-23", str(i), obs, "", "", pri, act, owner, target, status])
        wb.save(os.path.join(d, "Action_Taken_Report_FY2022-23.xlsx"))
        # answer key sheet
        ak = os.path.join(out, "AuditPrism_Stage0_Answer_Key.xlsx")
        if os.path.exists(ak):
            wb = openpyxl.load_workbook(ak)
            if "Prior report follow-up" in wb.sheetnames: del wb["Prior report follow-up"]
            ws = wb.create_sheet("Prior report follow-up")
            ws.append(["Expected results of the prior-report follow-up (tester only)"]); ws.append([])
            ws.append(["ID", "Source file", "Earlier observation (start)", "Should be suggested / imported", "Test that looks for the same issue", "Repeat this year?", "Planted anomaly it repeats"])
            rep = {"A-GRN": "A09", "A-VEN": "A05, A06", "B-BRS": "B09, B10", "C-PV": "C02", "B-SGN": "B06, B07", "A-DUP": "A02", "B-CUT": "B02", "B-MSM": "B15", "A-RND": "A03", "B-SUS": "B05"}
            for src, items in (("Internal_Audit_Report_FY2024-25.pdf", IA25), ("Internal_Audit_Report_FY2023-24.docx", IA24)):
                for it in items: ws.append([it[0], src, it[1][:70], "Yes", it[7] or "-", "Yes" if it[7] else "No", rep.get(it[7], "-")])
            for pid, t, tst in CARO: ws.append([pid, "Statutory_Auditors_Report_FY2024-25_CARO.pdf", t[:70], "Yes", tst or "-", "Yes" if tst else "No", rep.get(tst, "-")])
            for t in CARO_CLEAN: ws.append(["-", "Statutory_Auditors_Report_FY2024-25_CARO.pdf", t[:70], "No (clean clause)", "-", "-", "-"])
            for pid, t, pri, tst in COST: ws.append([pid, "Cost_Audit_Report_FY2024-25.pdf", t[:70], "Yes", "-", "No", "-"])
            for it in ATR: ws.append([it[0], "Action_Taken_Report_FY2022-23.xlsx", it[1][:70], "Yes (imported)", it[7] or "-", "Yes" if it[7] else "No", rep.get(it[7], "-")])
            ws.column_dimensions["C"].width = 70; ws.column_dimensions["B"].width = 42
            wb.save(ak)
        print("prior reports written:", d)


if __name__ == "__main__":
    here = os.path.dirname(os.path.abspath(__file__))
    main(sys.argv[1:] or [os.path.join(here, "output"), os.path.join(here, "output_small")])
