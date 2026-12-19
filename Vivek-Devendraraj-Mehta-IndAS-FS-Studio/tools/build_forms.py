"""Builds config/note_forms.json (disclosure note forms + questionnaire). Edit here and re-run:  python tools/build_forms.py
Form: id, title, attach_to (note key; blank = separate note), question, text, columns, rows, ties.
Tie: the cell [row, col] must equal expr (expression over line codes / SUB(line,'row') in reporting units)."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CY, PY = "Current year", "Previous year"
P2 = ["Particulars", CY, PY]


def F(fid, title, q, text, cols, rows, attach="", ties=None):
    return {"id": fid, "title": title, "attach_to": attach, "question": q, "text": text, "columns": cols, "rows": [[r] + [""] * (len(cols) - 1) if isinstance(r, str) else r for r in rows],
            "ties": ties or []}


QUESTIONS = [
    ("Q01", "Operations", "Is the Company's income taxable (current and deferred tax recognised)?", "Enables tax reconciliation and deferred tax movement", "Yes"),
    ("Q02", "Assets", "Does the Company hold immovable property (land / buildings)?", "Enables title deeds disclosure (Schedule III)", "Yes"),
    ("Q03", "Assets", "Is there capital work-in-progress or intangible assets under development?", "Enables CWIP / IAUD ageing (Schedule III)", "No"),
    ("Q04", "Assets", "Does the Company have leases (Ind AS 116)?", "Enables ROU movement, lease liability maturity", "No"),
    ("Q05", "Assets", "Does the Company hold investments in subsidiaries, associates or joint ventures?", "Enables details of investments", "No"),
    ("Q06", "Assets", "Has the Company given loans or advances to promoters, directors, KMP or related parties?", "Schedule III disclosure", "No"),
    ("Q07", "Liabilities", "Does the Company have secured borrowings?", "Enables terms and security of borrowings", "Yes"),
    ("Q08", "Liabilities", "Are there provisions with movements (warranty, litigation, decommissioning)?", "Enables provision movement (Ind AS 37)", "No"),
    ("Q09", "Employees", "Does the Company have a defined benefit plan (gratuity)?", "Enables Ind AS 19 disclosures", "Yes"),
    ("Q10", "Employees", "Does the Company have an employee stock option scheme?", "Enables Ind AS 102 disclosures", "No"),
    ("Q11", "Revenue", "Should revenue be disaggregated (geography, timing, contract balances)?", "Enables Ind AS 115 disclosures", "Yes"),
    ("Q12", "Revenue", "Does the Company have more than one reportable segment?", "Enables Ind AS 108 segment information", "No"),
    ("Q13", "Related parties", "Are there related party transactions or balances?", "Enables Ind AS 24 disclosures", "Yes"),
    ("Q14", "Financial instruments", "Disclose financial instruments by category and fair value hierarchy?", "Ind AS 107 / 113", "Yes"),
    ("Q15", "Financial instruments", "Disclose financial risk management (credit, liquidity, market risk)?", "Ind AS 107", "Yes"),
    ("Q16", "Financial instruments", "Does the Company have unhedged foreign currency exposure?", "Foreign currency exposure", "No"),
    ("Q17", "Capital", "Disclose capital management (Ind AS 1)?", "Net debt to equity", "Yes"),
    ("Q18", "Capital", "Were dividends declared or proposed?", "Dividend disclosure", "No"),
    ("Q19", "Contingencies", "Are there contingent liabilities or capital commitments?", "Ind AS 37 / Schedule III", "Yes"),
    ("Q20", "Statutory", "Is the Company covered by CSR (Section 135)?", "CSR disclosure", "Yes"),
    ("Q21", "Statutory", "Are there dues to micro and small enterprises?", "MSMED Act disclosure", "Yes"),
    ("Q22", "Statutory", "Disclose payment to auditors?", "Schedule III", "Yes"),
    ("Q23", "Statutory", "Include Schedule III additional regulatory information?", "Benami, wilful defaulter, struck-off companies, crypto and more", "Yes"),
    ("Q24", "Other", "Has the Company received government grants?", "Ind AS 20", "No"),
    ("Q25", "Other", "Are there assets held for sale or discontinued operations?", "Ind AS 105", "No"),
    ("Q26", "Other", "Are there exceptional items in the profit and loss?", "Nature of exceptional items", "No"),
    ("Q27", "Other", "Are there significant events after the reporting period?", "Ind AS 10", "No"),
    ("Q28", "Other", "Include approval of financial statements note?", "Date and approving body", "Yes"),
]

FORMS = [
    F("F_TAX_RECON", "Reconciliation of effective tax rate", "Q01", "The reconciliation of estimated income tax expense at the statutory rate to the tax expense reported:",
      P2, ["Profit before tax", ["Enacted income tax rate in India", "25.17%", "25.17%"], "Expected income tax expense", "Tax effect of non-deductible expenses",
           "Tax effect of income exempt / taxed at lower rate", "Others", "Income tax expense recognised in profit or loss"], "TAX",
      [{"row": "Income tax expense recognised in profit or loss", "col": CY, "expr": "PL_TAX", "label": "Tax reconciliation = tax expense"},
       {"row": "Profit before tax", "col": CY, "expr": "PL_PBT", "label": "Tax reconciliation PBT = P&L"}]),
    F("F_DT_MOVE", "Movement in deferred tax balances", "Q01", "", ["Particulars", "Opening", "Recognised in P&L", "Recognised in OCI", "Closing"],
      ["Property, plant and equipment", "Employee benefits", "Expected credit loss", "Others", "Net deferred tax liability / (asset)"], "",
      [{"row": "Net deferred tax liability / (asset)", "col": "Closing", "expr": "BS_DTL - BS_DTA", "label": "Deferred tax movement closing = Balance Sheet"}]),
    F("F_TITLE_DEEDS", "Title deeds of immovable property not held in the name of the Company", "Q02",
      "All title deeds of immovable properties are held in the name of the Company, except as below:",
      ["Description of property", "Gross carrying value", "Held in name of", "Whether promoter / director / relative", "Period held", "Reason"],
      [["None", "-", "-", "-", "-", "-"]], "PPE"),
    F("F_CWIP_AGEING", "Capital work-in-progress ageing", "Q03", "", ["Particulars", "< 1 year", "1-2 years", "2-3 years", "> 3 years", "Total"],
      ["Projects in progress", "Projects temporarily suspended", "Total"], "BS_CWIP",
      [{"row": "Total", "col": "Total", "expr": "BS_CWIP", "label": "CWIP ageing total = Balance Sheet"}]),
    F("F_ROU", "Movement in right-of-use assets", "Q04", "The Company has taken premises and equipment on lease.", P2,
      ["Opening balance", "Additions", "Depreciation", "Deletions", "Closing balance"], "BS_ROU",
      [{"row": "Closing balance", "col": CY, "expr": "BS_ROU", "label": "ROU movement closing = Balance Sheet"}]),
    F("F_LEASE_MAT", "Maturity of lease liabilities (undiscounted)", "Q04", "", P2,
      ["Less than one year", "One to five years", "More than five years", "Total undiscounted lease liabilities"], "LEASE"),
    F("F_INV_SUBS", "Details of investments in subsidiaries, associates and joint ventures", "Q05", "",
      ["Name of entity", "Relationship", "Country", "% holding", CY, PY], [["", "Subsidiary", "India", "", "", ""]], "BS_NC_INV"),
    F("F_LOANS_RP", "Loans or advances to promoters, directors, KMP and related parties", "Q06", "",
      ["Type of borrower", "Amount outstanding", "% of total loans"], ["Promoters", "Directors", "KMPs", "Related parties"]),
    F("F_BORR_TERMS", "Terms and security of borrowings", "Q07", "", ["Facility", "Rate of interest", "Repayment terms", "Security", CY, PY],
      [["Term loan", "", "", "", "", ""]], "BS_NC_BORR"),
    F("F_PROV_MOVE", "Movement in provisions", "Q08", "", ["Particulars", "Warranty", "Litigation", "Total"],
      ["Opening balance", "Provision made during the year", "Utilised during the year", "Reversed during the year", "Closing balance"]),
    F("F_GRATUITY", "Employee benefits - defined benefit plan (gratuity)", "Q09",
      "The Company provides gratuity as per the Payment of Gratuity Act, 1972. The obligation is valued by an independent actuary using the projected unit credit method.", P2,
      ["Obligation at the beginning of the year", "Current service cost", "Interest cost", "Remeasurement (gains)/losses", "Benefits paid", "Obligation at the end of the year",
       "Discount rate", "Salary escalation rate", "Attrition rate"], "",
      [{"row": "Obligation at the end of the year", "col": CY, "expr": "SUB(BS_NC_PROV, 'Provision for gratuity') + SUB(BS_C_PROV, 'Provision for gratuity (current)')",
        "label": "Gratuity obligation = provisions"}]),
    F("F_SBP", "Share-based payments", "Q10", "Details of the employee stock option scheme:", ["Particulars", "Number of options CY", "Number of options PY"],
      ["Outstanding at the beginning", "Granted", "Exercised", "Lapsed / forfeited", "Outstanding at the end", "Exercisable at the end"]),
    F("F_REV_DISAGG", "Disaggregation of revenue", "Q11", "Revenue from contracts with customers disaggregated by geography and timing of recognition:", P2,
      ["Revenue - India", "Revenue - outside India", "Total revenue from operations", "Goods transferred at a point in time", "Services transferred over time"], "PL_REV",
      [{"row": "Total revenue from operations", "col": CY, "expr": "PL_REV", "label": "Revenue disaggregation = P&L"}]),
    F("F_CONTRACT_BAL", "Contract balances", "Q11", "", P2, ["Trade receivables", "Contract assets", "Contract liabilities"], "PL_REV",
      [{"row": "Trade receivables", "col": CY, "expr": "BS_TR + BS_NC_TR", "label": "Contract balances - receivables = Balance Sheet"}]),
    F("F_SEGMENT", "Segment information", "Q12", "The Chief Operating Decision Maker reviews the following reportable segments (Ind AS 108):",
      ["Particulars", "Segment A", "Segment B", "Total"], ["Segment revenue", "Segment result", "Segment assets", "Segment liabilities"], "",
      [{"row": "Segment revenue", "col": "Total", "expr": "PL_REV", "label": "Segment revenue = P&L"}]),
    F("F_RPT_PARTIES", "Related parties - names and relationships", "Q13", "", ["Name of related party", "Relationship"],
      [["", "Holding company"], ["", "Subsidiary"], ["", "Key managerial personnel"]]),
    F("F_RPT_TXN", "Related party transactions and balances", "Q13", "All transactions were at arm's length and in the ordinary course of business.",
      ["Nature of transaction", "Related party", CY, PY], [["Sale of goods", "", "", ""], ["Remuneration", "", "", ""], ["Balance receivable / (payable)", "", "", ""]]),
    F("F_FI_CAT", "Financial instruments by category and fair value hierarchy", "Q14",
      "Carrying amounts of trade receivables, cash, other bank balances, trade payables and other financial assets / liabilities approximate their fair values.",
      ["Financial instrument", "Category", "Level", CY, PY], [["Investments in mutual funds", "FVTPL", "Level 1", "", ""], ["Equity instruments", "FVOCI", "Level 1", "", ""],
                                                             ["Trade receivables", "Amortised cost", "-", "", ""], ["Borrowings", "Amortised cost", "-", "", ""]]),
    F("F_RISK_CREDIT", "Financial risk management - credit risk (expected credit loss)", "Q15",
      "Credit risk is managed through credit approvals, limits and monitoring. Movement in loss allowance:", P2,
      ["Opening allowance", "Provided during the year", "Amounts written off", "Closing allowance"]),
    F("F_RISK_LIQ", "Financial risk management - liquidity risk", "Q15", "Contractual maturities of financial liabilities (undiscounted):",
      ["Particulars", "Less than 1 year", "1-5 years", "More than 5 years", "Total"], ["Borrowings", "Lease liabilities", "Trade payables", "Other financial liabilities"]),
    F("F_RISK_MKT", "Financial risk management - market risk sensitivity", "Q15", "Impact on profit before tax:", P2,
      ["Interest rate +50 bps", "Interest rate -50 bps", "INR / USD +5%", "INR / USD -5%"]),
    F("F_FX_EXPOSURE", "Unhedged foreign currency exposure", "Q16", "", ["Currency", "Receivables (FC)", "Payables (FC)", f"{CY} (INR)", f"{PY} (INR)"], [["USD", "", "", "", ""]]),
    F("F_CAPITAL", "Capital management", "Q17", "The Company's objective is to safeguard its ability to continue as a going concern and maintain an optimal capital structure.", P2,
      ["Total borrowings (including lease liabilities)", "Less: cash and cash equivalents", "Net debt", "Total equity", "Net debt to equity ratio"], "",
      [{"row": "Total equity", "col": CY, "expr": "BS_EQ_TOTAL", "label": "Capital management equity = Balance Sheet"}]),
    F("F_DIVIDEND", "Dividends", "Q18", "", P2, ["Final dividend paid for previous year", "Interim dividend paid", "Dividend per share (Rs.)", "Proposed final dividend (not recognised)"], "OE"),
    F("F_CONTINGENT", "Contingent liabilities", "Q19", "Claims against the Company not acknowledged as debts:", P2,
      ["Income tax demands under appeal", "Indirect tax demands under appeal", "Bank guarantees issued", "Other claims"]),
    F("F_COMMIT", "Commitments", "Q19", "", P2, ["Estimated amount of capital contracts not provided for (net of advances)", "Other commitments"]),
    F("F_CSR", "Corporate social responsibility (CSR)", "Q20", "A CSR committee has been formed as per Section 135 of the Companies Act, 2013.", P2,
      ["Amount required to be spent during the year", "Amount spent during the year", "Shortfall at the end of the year", "Nature of CSR activities"], "",
      [{"row": "Amount spent during the year", "col": CY, "expr": "SUB(PL_OTH, 'Corporate social responsibility expenditure')", "label": "CSR spent = P&L"}]),
    F("F_MSME", "Dues to micro and small enterprises", "Q21", "Disclosure under the MSMED Act, 2006 based on information available with the Company:", P2,
      ["Principal amount remaining unpaid", "Interest due thereon", "Interest paid under Section 16", "Interest accrued and remaining unpaid"], "TP",
      [{"row": "Principal amount remaining unpaid", "col": CY, "expr": "BS_TP_MSME + BS_NC_TP_MSME", "label": "MSME principal = trade payables"}]),
    F("F_AUDITORS", "Payment to auditors", "Q22", "Excluding goods and services tax:", P2, ["Statutory audit", "Tax audit", "Other services", "Reimbursement of expenses", "Total"], "PL_OTH",
      [{"row": "Total", "col": CY, "expr": "SUB(PL_OTH, 'Payment to auditors')", "label": "Payment to auditors = other expenses"}]),
    F("F_ARI", "Additional regulatory information (Schedule III)", "Q23",
      "(i) No proceedings have been initiated or are pending against the Company for holding any benami property.\n(ii) The Company has not been declared a wilful defaulter by any bank or financial institution.\n"
      "(iii) The Company has no transactions with companies struck off under Section 248 of the Act.\n(iv) The Company has not traded or invested in crypto currency or virtual currency.\n"
      "(v) Quarterly returns or statements filed with banks are in agreement with the books of account.\n(vi) No funds have been advanced or loaned to intermediaries with the understanding that they shall lend or invest in other entities on behalf of the Company.\n"
      "(vii) The Company has complied with the number of layers prescribed under Section 2(87) of the Act.\n(viii) There is no income surrendered or disclosed in tax assessments that is not recorded in the books.", [], []),
    F("F_GRANTS", "Government grants", "Q24", "Grants related to assets are recognised as deferred income and released over the useful life of the asset.", P2,
      ["Opening balance", "Received during the year", "Released to profit and loss", "Closing balance"]),
    F("F_HFS", "Assets held for sale and discontinued operations", "Q25", "", P2, ["Assets classified as held for sale", "Liabilities directly associated", "Profit / (loss) from discontinued operations"]),
    F("F_EXCEPTIONAL", "Nature of exceptional items", "Q26", "", P2, ["Voluntary retirement scheme compensation", "Total"], "",
      [{"row": "Total", "col": CY, "expr": "PL_EXC", "label": "Exceptional items = P&L"}]),
    F("F_EVENTS", "Events after the reporting period", "Q27", "There are no significant events after the reporting period which require adjustment or disclosure.", [], []),
    F("F_APPROVAL", "Approval of financial statements", "Q28", "The financial statements were approved for issue by the Board of Directors on {date_of_signing}.", [], []),
]


def main():
    data = {"questions": [{"id": q, "section": s, "question": t, "help": h, "default": d} for q, s, t, h, d in QUESTIONS], "forms": FORMS}
    qids = {q[0] for q in QUESTIONS}
    assert all(f["question"] in qids for f in FORMS)
    json.dump(data, open(ROOT / "config/note_forms.json", "w"), indent=1, ensure_ascii=False)
    print(f"{len(QUESTIONS)} questions, {len(FORMS)} forms")


if __name__ == "__main__":
    main()
