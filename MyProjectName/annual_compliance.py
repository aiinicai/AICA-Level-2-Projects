#!/usr/bin/env python3
"""ANNUAL COMPLIANCE DOCUMENT GENERATOR - Companies Act, 2013 (single file)

One-time setup:   python -m pip install openpyxl python-docx
Run:              python annual_compliance.py                 (opens the upload window)
Or:               python annual_compliance.py my_data.xlsx

Upload the filled data file; the program prepares the meeting documents, Board's Report,
checklist and compliance tracker in an "output" folder next to that file.
Output is a DRAFT for professional review. Law considered as on 08-12-2026.
"""
import calendar
import os
import re
import subprocess
import sys
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

try:
    from docx import Document
    from docx.enum.section import WD_ORIENT
    from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn
    from docx.shared import Mm, Pt, RGBColor
    from openpyxl import Workbook, load_workbook
    from openpyxl.formatting.rule import CellIsRule
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.worksheet.datavalidation import DataValidation
except ImportError as exc:
    sys.exit(f"Missing library ({exc.name}). Run:  python -m pip install openpyxl python-docx")



# ============================================================================
# 1. STATUTORY LIMITS (Rs. crore) - edit here when the law changes
# ============================================================================

class R:
    LAW_AS_ON = date(2026, 12, 8)

    # s.2(85) r/w Companies (Specification of Definition Details) Rules, 2014
    SMALL_NEW_FROM = date(2025, 12, 1)          # G.S.R. 880(E)
    SMALL_NEW = {"capital": 10.0, "turnover": 100.0}
    SMALL_OLD = {"capital": 4.0, "turnover": 40.0}   # 15-09-2022 to 30-11-2025

    CSR = {"net_worth": 500.0, "turnover": 1000.0, "net_profit": 5.0,
           "rate": 0.02, "committee_above": 0.50}                       # s.135
    SECRETARIAL_AUDIT = {"capital": 50.0, "turnover": 250.0, "borrowings": 100.0}  # s.204, Rule 9
    INTERNAL_AUDIT = {"public_capital": 50.0, "turnover": 200.0,
                      "borrowings": 100.0, "public_deposits": 25.0}     # s.138, Rule 13
    AUDIT_COMMITTEE = {"capital": 10.0, "turnover": 100.0, "debt": 50.0}  # s.177/178, IDs s.149(4)
    WOMAN_DIRECTOR = {"capital": 100.0, "turnover": 300.0}              # s.149(1)
    KMP_CAPITAL = 10.0                                                   # s.203
    VIGIL_BORROWINGS = 50.0                                              # s.177(9)
    BOARD_EVALUATION_CAPITAL = 25.0                                      # Rule 8(4)
    MGT8 = {"capital": 10.0, "turnover": 50.0}                           # s.92(2)
    XBRL = {"capital": 5.0, "turnover": 100.0}
    ROTATION = {"public_capital": 10.0, "private_capital": 50.0, "borrowings": 50.0}  # s.139(2)
    CARO_EXEMPT_PRIVATE = {"capital_reserves": 1.0, "borrowings": 1.0, "revenue": 10.0}

    # Temporary relaxations of filing due dates (without additional fee)
    EXTENSIONS = {
        date(2026, 3, 31): {"AOC-4": date(2026, 12, 31), "ANNUAL_RETURN": date(2027, 1, 31),
                            "ref": "MCA General Circular No. 05/2026 dated 24-10-2026"},
    }


# ============================================================================
# 2. SAMPLE DATA (fictitious companies)
# ============================================================================
_MEETINGS = [
    ("BM1", date(2025, 5, 20), "11:00 AM", "Registered Office", "Physical", "00000001", date(2025, 5, 10)),
    ("BM2", date(2025, 8, 12), "11:00 AM", "Registered Office", "Physical", "00000001", date(2025, 8, 2)),
    ("BM3", date(2025, 11, 11), "11:00 AM", "Registered Office", "Video Conference", "00000001", date(2025, 11, 1)),
    ("BM4", date(2026, 2, 10), "11:00 AM", "Registered Office", "Physical", "00000001", date(2026, 1, 31)),
    ("BM-APPROVAL", date(2026, 5, 26), "11:00 AM", "Registered Office", "Physical", "00000001", date(2026, 5, 16)),
    ("AGM", date(2026, 9, 25), "04:00 PM", "Registered Office", "Physical", "00000001", date(2026, 8, 28)),
]
_P = ("P", "P", "P", "P", "P", "P")

_BASE_DISC = dict(
    state_of_affairs="The Company continued to focus on its principal business and improved operating performance during the year.",
    future_outlook="The Board expects steady growth in the coming year, subject to market conditions.",
    dividend_per_share=0,
    energy_conservation="LED lighting and energy-efficient equipment were installed at the premises.",
    technology_absorption="No technology was imported during the last three years.",
    rd_expenditure="Nil", forex_earnings=0, forex_outgo=0,
    risk_management="Key risks relate to demand, credit and input prices. The Board reviews them periodically.",
    internal_controls="Adequate internal financial controls commensurate with the size of the business are in place.",
    posh_ic_constituted="Yes", posh_received=0, posh_disposed=0, posh_pending90=0,
    maternity_compliance="Yes", employees_male=42, employees_female=18, employees_transgender=0,
    cost_records_required="No", security_holders=7,
    industry_overview="The industry continued to grow steadily, supported by domestic demand and a stable policy environment.",
    opportunities_threats="Opportunities: new customer segments and capacity expansion. Threats: input price volatility, competition and regulatory changes.",
    segment_performance="The Company operates in a single segment; all products contributed in line with the overall growth.",
    human_resources="Industrial relations remained cordial throughout the year. The Company invested in training and skill development.",
    ehs="The Company complied with applicable environmental and safety laws; no major incident occurred.",
    insurance="All insurable assets, including buildings, plant and stocks, are adequately insured.",
    nrc_policy_summary="It provides criteria for qualifications, positive attributes and independence, and links remuneration to performance.",
    nrc_policy_link="www.sample.example/policies/nrc", evaluation_manner="Directors completed structured questionnaires; the Chairperson consolidated the results and the Board discussed them. No concern was noted.",
    id_meeting_date="12 January 2026", familiarisation="Independent directors were briefed on the business, industry, risks and their duties at induction and during the year.",
    vigil_link="www.sample.example/policies/whistle-blower", rpt_policy_link="www.sample.example/policies/rpt",
    ss_compliance="Yes",
)

SMALL = dict(
    unit="Lakhs",
    company=dict(
        name="Sample Agro Foods Private Limited", cin="U00000TS2018PTC000000",
        reg_office="Plot 1, Sample Industrial Area, Hyderabad, Telangana - 500000",
        email="info@sample-agro.example", website=None, incorporation_date=date(2018, 6, 12),
        company_type="Private", listing_status="Unlisted", is_holding="No", is_subsidiary="No",
        parent_is_public="No", is_section8="No", is_special_act="No", is_startup="No",
        accounting_standards="AS", fy_start=date(2025, 4, 1), fy_end=date(2026, 3, 31),
        prev_fy_last_bm=date(2025, 2, 14), prev_agm_date=date(2025, 9, 26),
        business="Processing and sale of food products", authorised_capital=500, face_value=10,
        members=3, auditor_name="Demo & Associates, Chartered Accountants", auditor_frn="000000S",
        auditor_partner="CA Demo Partner, M.No. 000000", auditor_appointment="None",
        auditor_term=5, auditor_fee=150000, signatory1_din="00000001",
        signatory2_din="00000002", place="Hyderabad", report_format="Auto"),
    financials=dict(
        paid_up_capital=(200, 200), reserves=(640, 510), net_worth=(840, 710),
        turnover=(3200, 2750), other_income=(25, 18), total_expenses=(3045, 2640),
        depreciation=(60, 52), finance_cost=(35, 31), tax_expense=(50, 36),
        net_profit=(130, 92), transfer_reserves=(0, 0), borrowings_bank=(320, 300),
        total_debt=(380, 360), public_deposits=(0, 0)),
    disclosures=dict(_BASE_DISC, security_holders=3),
    tables=dict(
        Directors=[
            ("Ramesh Sample", "00000001", "Managing Director", "Executive", "Male", date(2018, 6, 12), None, "No", "No", *_P),
            ("Sita Sample", "00000002", "Director", "Non-Executive", "Female", date(2018, 6, 12), None, "No", "No", "P", "P", "VC", "P", "P", "P"),
        ],
        KMP=[], Meetings=_MEETINGS,
        Shareholders=[("Ramesh Sample", "1", 1200000), ("Sita Sample", "2", 700000), ("Kiran Sample", "3", 100000)],
        Committees=[],
        RelatedParty=[("Sample Traders", "Firm in which director is partner", "Sale of goods",
                       "FY 2025-26", 45, "Ordinary commercial terms", "Yes", "No", date(2025, 5, 20), "Ordinary course of business")],
        ExtraAgenda=[]),
)

PUBLIC = deepcopy(SMALL)
PUBLIC["unit"] = "Crores"
PUBLIC["company"].update(
    name="Sample Infra Projects Limited", cin="U00000MH2010PLC000000",
    reg_office="1 Sample Towers, Mumbai, Maharashtra - 400000", email="cs@sample-infra.example",
    website="www.sample-infra.example", company_type="Public", business="Infrastructure projects",
    authorised_capital=100, members=250, auditor_appointment="Re-appoint",
    secretarial_auditor="Demo CS & Co., Company Secretaries",
    internal_auditor="Demo Advisory LLP", place="Mumbai", prev_agm_date=date(2025, 9, 20))
PUBLIC["financials"] = dict(
    paid_up_capital=(60, 60), reserves=(540, 470), net_worth=(600, 530), turnover=(1150, 1020),
    other_income=(12, 9), total_expenses=(1050, 940), depreciation=(30, 27), finance_cost=(18, 20),
    tax_expense=(28, 22), net_profit=(84, 67), transfer_reserves=(10, 8),
    borrowings_bank=(140, 150), total_debt=(180, 185), public_deposits=(0, 0))
PUBLIC["disclosures"] = dict(
    _BASE_DISC, dividend_per_share=2, security_holders=250, csr_profit_y1=105, csr_profit_y2=90,
    csr_profit_y3=75, csr_spent=1.80, csr_activities="School infrastructure and rural drinking water projects.",
    csr_policy_summary="The CSR Policy focuses on education and rural drinking water, to be implemented directly or through registered implementing agencies.",
    csr_policy_link="www.sample-infra.example/csr", dividend_record_date="12 September 2026",
    credit_rating="CRISIL AA-/Stable (long term) and CRISIL A1+ (short term), reaffirmed in March 2026.",
    employees_male=610, employees_female=190, annual_return_link="https://www.sample-infra.example/annual-return",
    forex_earnings=12, forex_outgo=7)
_DIRS = [
    ("Arjun Sample", "00000001", "Chairman & Managing Director", "Executive", "Male", date(2010, 4, 1), None, "No", "No", *_P),
    ("Meera Sample", "00000002", "Whole-time Director", "Executive", "Female", date(2019, 4, 1), None, "Yes", "No", *_P),
    ("Vikram Sample", "00000003", "Director", "Non-Executive", "Male", date(2015, 4, 1), None, "No", "No", "P", "A", "P", "P", "P", "P"),
    ("Nisha Sample", "00000004", "Independent Director", "Independent", "Female", date(2022, 4, 1), None, "No", "No", *_P),
    ("Farhan Sample", "00000005", "Independent Director", "Independent", "Male", date(2023, 4, 1), None, "No", "No", "P", "P", "VC", "P", "P", "P"),
]
PUBLIC["tables"].update(
    Directors=_DIRS,
    KMP=[("Priya Sample", "Company Secretary", "A00000", date(2020, 7, 1), None),
         ("Rohit Sample", "Chief Financial Officer", "AAAAA0000A", date(2021, 1, 1), None)],
    Meetings=[m + ((40,) if m[0] == "AGM" else ()) for m in _MEETINGS],
    Shareholders=[("Arjun Sample", "1", 30000000), ("Sample Holdings Trust", "2", 20000000), ("Others", "3", 10000000)],
    Committees=[(c, n, r, 4) for c in ("Audit Committee", "Nomination and Remuneration Committee",
                                       "Corporate Social Responsibility Committee")
                for n, r in (("Nisha Sample", "Chairperson"), ("Farhan Sample", "Member"), ("Arjun Sample", "Member"))],
    RelatedParty=[("Sample Cement Limited", "Associate of a director", "Purchase of materials", "FY 2025-26", 22,
                   "Market price, 60 days credit", "Yes", "No", date(2025, 5, 20), "Competitive quotation obtained")],
    ExtraAgenda=[
        ("BM-APPROVAL", "Proposal to increase borrowing powers", "Additional working capital is needed for new projects.",
         "RESOLVED THAT, subject to approval of members by special resolution, the proposal to increase the borrowing limit under section 180(1)(c) to Rs. 500 crore be and is hereby approved.", "Board"),
        ("AGM", "Increase in borrowing powers under section 180(1)(c)", "Additional working capital is needed for new projects. The Board recommends a limit of Rs. 500 crore.",
         "RESOLVED THAT pursuant to section 180(1)(c), consent of the members be and is hereby accorded to the Board to borrow monies not exceeding Rs. 500 crore outstanding at any time.", "Special")])

LISTED = deepcopy(PUBLIC)
LISTED["company"].update(
    name="Sample Technologies Limited", cin="L00000KA2008PLC000000", listing_status="Equity Listed",
    email="investors@sample-tech.example", website="www.sample-tech.example",
    business="Information technology services", accounting_standards="Ind AS", members=6200,
    reg_office="2 Sample Park, Bengaluru, Karnataka - 560000", place="Bengaluru")
LISTED["disclosures"].update(
    security_holders=6200, annual_return_link="https://www.sample-tech.example/annual-return",
    csr_policy_link="www.sample-tech.example/csr", credit_rating="ICRA AA/Stable, reaffirmed in March 2026.",
    listing_details="The equity shares are listed on BSE Limited (Scrip Code 500000) and the National Stock Exchange of India Limited (Symbol SAMPLETECH), ISIN INE000A01010. Annual listing fees for the year have been paid to both exchanges and annual custody fees to NSDL and CDSL.",
    rule5_note="Median remuneration of employees: Rs. [AMOUNT]; increase in median remuneration: [PERCENT]; permanent employees on rolls: 800.")
LISTED["tables"]["Meetings"] = [m + ((120,) if m[0] == "AGM" else ()) for m in _MEETINGS]

SAMPLES = {"small": SMALL, "public": PUBLIC, "listed": LISTED}


# ============================================================================
# 3. EXCEL TRACKER
# ============================================================================
MEETING_IDS = ["BM1", "BM2", "BM3", "BM4", "BM-APPROVAL", "AGM"]
UNIT_TO_CRORE = {"rupees": 1e-7, "thousands": 1e-4, "lakhs": 0.01, "millions": 0.1, "crores": 1.0}

# key, label shown in Excel, help text, drop-down choices
COMPANY_FIELDS = [
    ("name", "Company Name", "", None),
    ("cin", "CIN", "21 characters", None),
    ("reg_office", "Registered Office Address", "", None),
    ("email", "Email ID", "", None),
    ("website", "Website", "Leave blank if none", None),
    ("incorporation_date", "Date of Incorporation", "DD-MM-YYYY", None),
    ("company_type", "Company Type", "", ["Private", "Public", "OPC"]),
    ("listing_status", "Listing Status", "Rule 2A excludes debt-only private placement",
     ["Unlisted", "Equity Listed", "Only Privately Placed Debt Listed"]),
    ("is_holding", "Is a Holding Company?", "", ["No", "Yes"]),
    ("is_subsidiary", "Is a Subsidiary Company?", "", ["No", "Yes"]),
    ("parent_is_public", "Is the Holding Company a Public Company?", "", ["No", "Yes"]),
    ("is_section8", "Is a Section 8 Company?", "", ["No", "Yes"]),
    ("is_special_act", "Governed by a Special Act?", "", ["No", "Yes"]),
    ("is_startup", "Is a recognised Start-up?", "", ["No", "Yes"]),
    ("accounting_standards", "Accounting Framework", "", ["AS", "Ind AS"]),
    ("fy_start", "Financial Year Start", "DD-MM-YYYY", None),
    ("fy_end", "Financial Year End", "DD-MM-YYYY", None),
    ("prev_fy_last_bm", "Last Board Meeting of Previous FY", "For the 120-day gap test", None),
    ("prev_agm_date", "Previous AGM Date", "For the 15-month gap test", None),
    ("business", "Principal Business Activity", "", None),
    ("authorised_capital", "Authorised Share Capital", "In the unit chosen on Financials", None),
    ("face_value", "Face Value per Share (Rs.)", "", None),
    ("members", "Number of Members at FY End", "", None),
    ("auditor_name", "Statutory Auditor (Firm)", "", None),
    ("auditor_frn", "Firm Registration No.", "", None),
    ("auditor_partner", "Signing Partner & Membership No.", "", None),
    ("auditor_appointment", "Auditor Action at this AGM", "", ["None", "Appoint", "Re-appoint"]),
    ("auditor_term", "Auditor Term (years)", "", None),
    ("auditor_fee", "Audit Fee (Rs.)", "", None),
    ("secretarial_auditor", "Secretarial Auditor", "If applicable", None),
    ("internal_auditor", "Internal Auditor", "If applicable", None),
    ("cost_auditor", "Cost Auditor", "If applicable", None),
    ("signatory1_din", "Board's Report Signatory 1 (DIN)", "Chairperson / MD", None),
    ("signatory2_din", "Board's Report Signatory 2 (DIN)", "Second director", None),
    ("place", "Place of Signing", "", None),
    ("report_format", "Board's Report Format", "Auto = abridged (Rule 8A) for Small/OPC",
     ["Auto", "Full"]),
]

# key, label  (two columns: current FY and previous FY)
FINANCIAL_FIELDS = [
    ("paid_up_capital", "Paid-up Share Capital"),
    ("reserves", "Reserves and Surplus"),
    ("net_worth", "Net Worth"),
    ("turnover", "Turnover (Revenue from Operations)"),
    ("other_income", "Other Income"),
    ("total_expenses", "Total Expenses (incl. depreciation and finance cost)"),
    ("depreciation", "Depreciation (included above)"),
    ("finance_cost", "Finance Cost (included above)"),
    ("tax_expense", "Tax Expense"),
    ("net_profit", "Net Profit after Tax"),
    ("transfer_reserves", "Amount Transferred to Reserves"),
    ("borrowings_bank", "Borrowings from Banks / PFIs"),
    ("total_debt", "Total Loans, Debentures and Deposits"),
    ("public_deposits", "Public Deposits Outstanding"),
]

DISCLOSURE_FIELDS = [
    ("state_of_affairs", "State of Company's Affairs", ""),
    ("future_outlook", "Future Outlook", ""),
    ("change_in_business", "Change in Nature of Business", "Blank = No change"),
    ("material_changes", "Material Changes after FY End", "Blank = None"),
    ("dividend_per_share", "Final Dividend per Share (Rs.)", "0 = none"),
    ("auditor_qualifications", "Auditor Qualifications / Adverse Remarks", "Blank = None"),
    ("board_explanation", "Board's Explanation on Qualifications", ""),
    ("secretarial_qualifications", "Secretarial Auditor Remarks", "Blank = None"),
    ("frauds_reported", "Frauds Reported by Auditors u/s 143(12)", "Blank = None"),
    ("significant_orders", "Significant Orders of Regulators / Courts", "Blank = None"),
    ("loans_guarantees", "Loans, Guarantees, Investments u/s 186", "Blank = None"),
    ("deposits_accepted", "Deposits Accepted during the Year", "Blank = None"),
    ("subsidiaries", "Subsidiaries / Associates / JVs (names and performance)", "Blank = None"),
    ("subsidiary_changes", "Companies that became / ceased to be Subsidiary, JV, Associate", "Blank = None"),
    ("annual_return_link", "Web Link of Annual Return", ""),
    ("energy_conservation", "Conservation of Energy", ""),
    ("technology_absorption", "Technology Absorption", ""),
    ("rd_expenditure", "R&D Expenditure", ""),
    ("forex_earnings", "Foreign Exchange Inflow", "In tracker unit"),
    ("forex_outgo", "Foreign Exchange Outgo", "In tracker unit"),
    ("risk_management", "Risk Management Policy and Key Risks", ""),
    ("internal_controls", "Internal Financial Controls", ""),
    ("posh_ic_constituted", "POSH Internal Committee Constituted?", "Yes/No/Not required (below 10 employees)"),
    ("posh_received", "Sexual Harassment Complaints Received", "Number"),
    ("posh_disposed", "Sexual Harassment Complaints Disposed", "Number"),
    ("posh_pending90", "Complaints Pending beyond 90 Days", "Number"),
    ("maternity_compliance", "Maternity Benefit Act Complied?", "Yes/No/Not applicable"),
    ("employees_male", "Employees at FY End - Male", ""),
    ("employees_female", "Employees at FY End - Female", ""),
    ("employees_transgender", "Employees at FY End - Transgender", ""),
    ("cost_records_required", "Cost Records Required u/s 148(1)?", "Yes/No"),
    ("ibc_proceedings", "IBC Applications / Proceedings", "Blank = None"),
    ("ots_valuation", "One-time Settlement Valuation Difference", "Blank = None"),
    ("csr_profit_y1", "CSR: Net Profit u/s 198 - Preceding Year 1", "In tracker unit"),
    ("csr_profit_y2", "CSR: Net Profit u/s 198 - Preceding Year 2", ""),
    ("csr_profit_y3", "CSR: Net Profit u/s 198 - Preceding Year 3", ""),
    ("csr_spent", "CSR Amount Spent during the Year", "In tracker unit"),
    ("csr_activities", "CSR Activities Undertaken", ""),
    ("csr_unspent_reason", "Reason for Unspent CSR and Treatment", ""),
    ("share_capital_changes", "Changes in Share Capital (issue, buy-back, ESOP, sweat equity)", "Blank = None"),
    ("remuneration_details", "Listed: Remuneration Details u/s 197(12), Rule 5", ""),
    ("security_holders", "Number of Security Holders", "For Stakeholders Committee"),
    ("industry_overview", "MD&A: Industry Structure and Developments", ""),
    ("opportunities_threats", "MD&A: Opportunities and Threats", ""),
    ("segment_performance", "MD&A: Segment / Product-wise Performance", ""),
    ("human_resources", "Human Resources and Industrial Relations", ""),
    ("ehs", "Environment, Health and Safety", ""),
    ("insurance", "Insurance of Assets", ""),
    ("it_cyber", "Information Technology and Cyber Security", "Blank = omitted"),
    ("credit_rating", "Credit Rating (agency, rating, date)", "Blank = omitted"),
    ("listing_details", "Listed: Stock Exchanges, Scrip Code, ISIN, Listing Fee Paid", ""),
    ("iepf_details", "Unclaimed Dividend / IEPF Transfers", "Blank = None"),
    ("dividend_record_date", "Dividend: Record Date", "Text, e.g. 12 September 2026"),
    ("nrc_policy_summary", "NRC Policy: Salient Features", ""),
    ("nrc_policy_link", "NRC Policy: Web Link", ""),
    ("evaluation_manner", "Board Evaluation: Manner and Outcome", ""),
    ("id_meeting_date", "Separate Meeting of Independent Directors: Date", ""),
    ("familiarisation", "Familiarisation Programme for Independent Directors", "Listed companies"),
    ("vigil_link", "Vigil Mechanism: Web Link or Description", ""),
    ("rpt_policy_link", "Related Party Transactions Policy: Web Link", ""),
    ("remuneration_from_holding", "Remuneration from Holding / Subsidiary u/s 197(14)", "Blank = none received"),
    ("ac_not_accepted", "Audit Committee Recommendations Not Accepted by Board", "Blank = all accepted"),
    ("ss_compliance", "Compliance with Secretarial Standards (SS-1, SS-2)", "Yes/No"),
    ("csr_policy_summary", "CSR: Outline of CSR Policy", ""),
    ("csr_policy_link", "CSR: Web Link of Policy and Projects", ""),
    ("csr_impact_assessment", "CSR: Impact Assessment Summary", "Blank = not applicable"),
    ("csr_set_off", "CSR: Surplus Available for Set-off", "In tracker unit; blank = nil"),
    ("csr_capital_assets", "CSR: Capital Assets Created", "Blank = none"),
    ("rule5_note", "Rule 5: Median Remuneration, Increase, Employee Count", "Listed companies"),
]

TABLES = {
    "Directors": ["Name", "DIN", "Designation", "Category", "Gender", "Appointment Date",
                  "Cessation Date", "Retires by Rotation at AGM", "Regularise at AGM",
                  *MEETING_IDS],
    "KMP": ["Name", "Role", "PAN or Membership No", "Appointment Date", "Cessation Date"],
    "Meetings": ["Meeting ID", "Date", "Time", "Venue", "Mode", "Chairperson DIN",
                 "Notice Date", "Members Present"],
    "Shareholders": ["Name", "Folio", "Shares Held"],
    "Committees": ["Committee", "Member Name", "Role", "Meetings Held"],
    "RelatedParty": ["Party", "Relationship", "Nature", "Duration", "Value", "Terms",
                     "Arms Length", "Material", "Approval Date", "Justification"],
    "ExtraAgenda": ["Meeting ID", "Item Title", "Background / Explanatory Statement",
                    "Resolution Text", "Resolution Type"],
}
DATE_COLUMNS = {"Appointment Date", "Cessation Date", "Date", "Notice Date", "Approval Date"}
DATE_KEYS = {"incorporation_date", "fy_start", "fy_end", "prev_fy_last_bm", "prev_agm_date"}


class TrackerError(Exception):
    """Raised with a readable message when the tracker cannot be used."""


@dataclass
class Data:
    company: dict
    current: dict
    previous: dict
    unit: str
    disclosures: dict
    tables: dict = field(default_factory=dict)

    def crore(self, which: str, key: str) -> float:
        src = self.current if which == "current" else self.previous
        return src.get(key, 0.0) * UNIT_TO_CRORE[self.unit]


# ---------------------------------------------------------------- writing
def _style_header(ws, widths):
    thin = Side(style="thin", color="BFBFBF")
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for i, w in enumerate(widths):
        ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = w
    for row in ws.iter_rows(min_row=2):
        for cell in row:
            cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
            cell.alignment = Alignment(wrap_text=True, vertical="top")
            if isinstance(cell.value, date):
                cell.number_format = "DD-MM-YYYY"
    ws.freeze_panes = "B2"


def _dropdown(ws, ref, choices):
    dv = DataValidation(type="list", formula1='"%s"' % ",".join(choices), allow_blank=True)
    ws.add_data_validation(dv)
    dv.add(ref)


def create_template(path: str, sample: str | None = None) -> None:
    """Write a tracker. sample=None gives a blank one."""
    s = SAMPLES[sample] if sample else {}
    wb = Workbook()
    ws = wb.active
    ws.title = "Instructions"
    for line in [
        "ANNUAL COMPLIANCE TRACKER", "",
        "1. Fill the Company, Financials and Disclosures sheets (column B / C).",
        "2. Choose the amount unit in Financials cell B2. All amounts follow that unit.",
        "3. Enter one row per director / meeting / shareholder in the table sheets.",
        "4. Meetings: BM1-BM4 are the four meetings held DURING the financial year.",
        "   BM-APPROVAL is the meeting held AFTER year end that approves accounts and Board's Report.",
        "5. Attendance columns on Directors: P = present, A = absent (leave), VC = video conference.",
        "6. Dates as DD-MM-YYYY. Blank text fields show as highlighted [TO BE FILLED] in documents.",
        "7. Run:  python annual_compliance.py <this file>",
    ]:
        ws.append([line])
    ws.column_dimensions["A"].width = 100
    ws["A1"].font = Font(bold=True, size=14)

    ws = wb.create_sheet("Company")
    ws.append(["Field", "Value", "Help"])
    for key, label, hint, choices in COMPANY_FIELDS:
        ws.append([label, s.get("company", {}).get(key), hint])
        if choices:
            _dropdown(ws, f"B{ws.max_row}", choices)
    _style_header(ws, [42, 55, 45])

    ws = wb.create_sheet("Financials")
    ws.append(["Particulars", "Current FY", "Previous FY"])
    ws.append(["Amount Unit", s.get("unit", "Lakhs")])
    _dropdown(ws, "B2", ["Rupees", "Thousands", "Lakhs", "Millions", "Crores"])
    for key, label in FINANCIAL_FIELDS:
        cur, prev = s.get("financials", {}).get(key, (None, None))
        ws.append([label, cur, prev])
    _style_header(ws, [52, 20, 20])

    ws = wb.create_sheet("Disclosures")
    ws.append(["Disclosure", "Value", "Help"])
    for key, label, hint in DISCLOSURE_FIELDS:
        ws.append([label, s.get("disclosures", {}).get(key), hint])
    _style_header(ws, [60, 70, 35])

    for sheet, cols in TABLES.items():
        ws = wb.create_sheet(sheet)
        ws.append(cols)
        for row in s.get("tables", {}).get(sheet, []):
            ws.append(list(row) + [None] * (len(cols) - len(row)))
        _style_header(ws, [22] * len(cols))
    wb.save(path)


# ---------------------------------------------------------------- reading
def _to_date(value, where):
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    for fmt in ("%d-%m-%Y", "%d/%m/%Y", "%Y-%m-%d", "%d.%m.%Y"):
        try:
            return datetime.strptime(str(value).strip(), fmt).date()
        except ValueError:
            pass
    raise TrackerError(f"{where}: '{value}' is not a valid date (use DD-MM-YYYY)")


def _to_number(value, where):
    if value in (None, ""):
        return 0.0
    try:
        return float(str(value).replace(",", ""))
    except ValueError:
        raise TrackerError(f"{where}: '{value}' is not a number") from None


def _clean(value):
    return value.strip() if isinstance(value, str) else value


def _key_values(ws, label_to_key):
    out = {}
    for row in ws.iter_rows(min_row=2, values_only=True):
        if row and row[0] in label_to_key:
            out[label_to_key[row[0]]] = _clean(row[1])
    return out


def read_tracker(path: str) -> Data:
    wb = load_workbook(path, data_only=True)
    needed = ["Company", "Financials", "Disclosures", *TABLES]
    missing = [n for n in needed if n not in wb.sheetnames]
    if missing:
        raise TrackerError(f"Tracker is missing sheet(s): {', '.join(missing)}")

    company = _key_values(wb["Company"], {l: k for k, l, *_ in COMPANY_FIELDS})
    for key, *_ in COMPANY_FIELDS:
        company.setdefault(key, None)
    for key in DATE_KEYS:
        company[key] = _to_date(company[key], f"Company/{key}")
    for key in ("name", "company_type", "fy_start", "fy_end"):
        if not company[key]:
            raise TrackerError(f"Company sheet: '{key}' is compulsory")
    if company["company_type"] not in ("Private", "Public", "OPC"):
        raise TrackerError("Company Type must be Private, Public or OPC")
    for key, *_ in COMPANY_FIELDS:
        if key.startswith("is_") or key == "parent_is_public":
            company[key] = str(company[key] or "No").lower() == "yes"
    company["listing_status"] = company["listing_status"] or "Unlisted"
    company["members"] = int(_to_number(company["members"], "Company/members"))

    ws = wb["Financials"]
    unit = str(ws["B2"].value or "Lakhs").strip().lower()
    if unit not in UNIT_TO_CRORE:
        raise TrackerError(f"Unknown amount unit '{unit}'")
    labels = {l: k for k, l in FINANCIAL_FIELDS}
    current, previous = {}, {}
    for row in ws.iter_rows(min_row=3, values_only=True):
        if row and row[0] in labels:
            k = labels[row[0]]
            current[k] = _to_number(row[1], f"Financials/{row[0]}")
            previous[k] = _to_number(row[2], f"Financials/{row[0]} (previous)")
    if not current.get("paid_up_capital"):
        raise TrackerError("Paid-up Share Capital (current FY) is compulsory")

    disclosures = _key_values(wb["Disclosures"], {l: k for k, l, _ in DISCLOSURE_FIELDS})
    for key, *_ in DISCLOSURE_FIELDS:
        disclosures.setdefault(key, None)

    tables = {}
    for sheet, cols in TABLES.items():
        ws = wb[sheet]
        header = [_clean(c.value) for c in ws[1]]
        absent = [c for c in cols if c not in header]
        if absent:
            raise TrackerError(f"{sheet} sheet is missing column(s): {', '.join(absent)}")
        rows = []
        for n, values in enumerate(ws.iter_rows(min_row=2, values_only=True), start=2):
            if not any(v not in (None, "") for v in values):
                continue
            rec = {h: _clean(v) for h, v in zip(header, values)}
            for c in DATE_COLUMNS & set(cols):
                rec[c] = _to_date(rec.get(c), f"{sheet} row {n} / {c}")
            rows.append(rec)
        tables[sheet] = rows
    if not tables["Directors"]:
        raise TrackerError("Enter at least one director")
    seen = set()
    for m in tables["Meetings"]:
        mid = str(m["Meeting ID"] or "").upper()
        if mid not in MEETING_IDS:
            raise TrackerError(f"Meetings sheet: unknown Meeting ID '{mid}'. Use {MEETING_IDS}")
        if mid in seen:
            raise TrackerError(f"Meetings sheet: '{mid}' appears twice")
        if not m["Date"]:
            raise TrackerError(f"Meetings sheet: date missing for {mid}")
        m["Meeting ID"] = mid
        seen.add(mid)
    return Data(company, current, previous, unit, disclosures, tables)


# ============================================================================
# 4. CLASSIFICATION AND COMPLIANCE CHECKS
# ============================================================================
@dataclass
class Rule:
    name: str
    reference: str
    applies: bool
    reason: str


@dataclass
class Issue:
    severity: str   # "NON-COMPLIANCE" or "REVIEW"
    area: str
    message: str


@dataclass
class Profile:
    categories: list
    listed: bool
    public: bool
    opc: bool
    small: bool
    abridged_report: bool
    min_meetings: int
    half_yearly_regime: bool
    annual_return_form: str
    csr_obligation: float          # Rs. crore
    rules: dict

    def applies(self, key: str) -> bool:
        return self.rules[key].applies


def _any(tests):
    """tests = [(condition, description)] -> (bool, reason)"""
    hits = [text for cond, text in tests if cond]
    return bool(hits), "; ".join(hits) if hits else "No threshold met"


def classify(data: Data) -> Profile:
    c = data.company
    cur = lambda k: data.crore("current", k)
    # if the previous-year column is wholly empty (first year), test current-year figures
    has_previous = any(data.previous.values())
    prev = lambda k: data.crore("previous" if has_previous else "current", k)

    opc = c["company_type"] == "OPC"
    deemed_public = c["company_type"] == "Private" and c["is_subsidiary"] and c["parent_is_public"]
    public = c["company_type"] == "Public" or deemed_public
    private = not public
    # Rule 2A: privately placed debt alone does not make a company "listed"
    listed = c["listing_status"] == "Equity Listed"

    limit = R.SMALL_NEW if c["fy_end"] >= R.SMALL_NEW_FROM else R.SMALL_OLD
    capital, turnover = cur("paid_up_capital"), prev("turnover")
    exclusions = [t for cond, t in [
        (public, "public company"), (c["is_holding"], "holding company"),
        (c["is_subsidiary"], "subsidiary company"), (c["is_section8"], "Section 8 company"),
        (c["is_special_act"], "governed by a special Act")] if cond]
    within = capital <= limit["capital"] and turnover <= limit["turnover"]
    small = within and not exclusions
    if small:
        why = (f"Paid-up capital Rs. {capital:.2f} cr <= {limit['capital']:g} cr and preceding-year "
               f"turnover Rs. {turnover:.2f} cr <= {limit['turnover']:g} cr")
    elif exclusions:
        why = "Excluded: " + ", ".join(exclusions)
    else:
        why = (f"Limit exceeded (capital Rs. {capital:.2f} cr, turnover Rs. {turnover:.2f} cr; "
               f"limits {limit['capital']:g} / {limit['turnover']:g} cr)")

    categories = ["Listed Company" if listed else "Unlisted Company",
                  "One Person Company" if opc else ("Public Company" if public else "Private Company")]
    if deemed_public:
        categories.append("Deemed Public Company (subsidiary of a public company)")
    categories.append("Small Company" if small else "Not a Small Company")
    for flag, label in [("is_holding", "Holding Company"), ("is_subsidiary", "Subsidiary Company"),
                        ("is_section8", "Section 8 Company"), ("is_startup", "Start-up")]:
        if c[flag]:
            categories.append(label)

    rules = {}

    def add(key, name, ref, applies, reason):
        rules[key] = Rule(name, ref, applies, reason)

    add("small", "Small company status", "s.2(85)", small, why)

    # CSR: tested on the preceding financial year; "net profit" is the s.198 figure
    try:
        csr_profit = float(data.disclosures["csr_profit_y1"]) * UNIT_TO_CRORE[data.unit]
    except (TypeError, ValueError):
        csr_profit = prev("net_profit")
    ok, why = _any([
        (prev("net_worth") >= R.CSR["net_worth"], "net worth >= Rs. 500 cr"),
        (prev("turnover") >= R.CSR["turnover"], "turnover >= Rs. 1000 cr"),
        (csr_profit >= R.CSR["net_profit"], "net profit >= Rs. 5 cr")])
    add("csr", "Corporate Social Responsibility", "s.135", ok, why)
    factor = UNIT_TO_CRORE[data.unit]
    profits = []
    for k in ("csr_profit_y1", "csr_profit_y2", "csr_profit_y3"):
        try:
            profits.append(float(data.disclosures[k]) * factor)
        except (TypeError, ValueError):
            pass
    obligation = max(0.0, sum(profits) / len(profits)) * R.CSR["rate"] if ok and profits else 0.0
    add("csr_committee", "CSR Committee", "s.135(9)", ok and obligation > R.CSR["committee_above"],
        f"CSR obligation Rs. {obligation:.2f} cr; committee needed above Rs. 0.50 cr" if ok else "CSR not applicable")

    L = [(listed, "listed company")]
    add("secretarial_audit", "Secretarial Audit (MR-3)", "s.204, Rule 9", *_any(L + [
        (public and prev("paid_up_capital") >= R.SECRETARIAL_AUDIT["capital"], "public co. capital >= Rs. 50 cr"),
        (public and prev("turnover") >= R.SECRETARIAL_AUDIT["turnover"], "public co. turnover >= Rs. 250 cr"),
        (prev("borrowings_bank") >= R.SECRETARIAL_AUDIT["borrowings"], "bank/PFI borrowings >= Rs. 100 cr")]))

    add("internal_audit", "Internal Audit", "s.138, Rule 13", *_any(L + [
        (public and prev("paid_up_capital") >= R.INTERNAL_AUDIT["public_capital"], "public co. capital >= Rs. 50 cr"),
        (prev("turnover") >= R.INTERNAL_AUDIT["turnover"], "turnover >= Rs. 200 cr"),
        (prev("borrowings_bank") > R.INTERNAL_AUDIT["borrowings"], "bank/PFI borrowings > Rs. 100 cr"),
        (public and prev("public_deposits") >= R.INTERNAL_AUDIT["public_deposits"], "deposits >= Rs. 25 cr")]))

    A = R.AUDIT_COMMITTEE
    committee = _any(L + [
        (public and prev("paid_up_capital") >= A["capital"], "public co. capital >= Rs. 10 cr"),
        (public and prev("turnover") >= A["turnover"], "public co. turnover >= Rs. 100 cr"),
        (public and prev("total_debt") > A["debt"], "public co. loans/debentures/deposits > Rs. 50 cr")])
    add("audit_committee", "Audit Committee", "s.177, Rule 6", *committee)
    add("nrc", "Nomination and Remuneration Committee", "s.178(1)", *committee)
    add("independent_directors", "Independent Directors", "s.149(4), Rule 4", *committee)

    holders = _num(data.disclosures["security_holders"])
    add("src", "Stakeholders Relationship Committee", "s.178(5)", holders > 1000,
        f"{int(holders)} security holders (needed above 1000)")
    add("woman_director", "Woman Director", "s.149(1)", *_any(L + [
        (public and prev("paid_up_capital") >= R.WOMAN_DIRECTOR["capital"], "public co. capital >= Rs. 100 cr"),
        (public and prev("turnover") >= R.WOMAN_DIRECTOR["turnover"], "public co. turnover >= Rs. 300 cr")]))
    add("kmp", "Whole-time KMP (MD/CEO, CS, CFO)", "s.203, Rule 8", *_any(L + [
        (public and capital >= R.KMP_CAPITAL, "public co. capital >= Rs. 10 cr")]))
    add("company_secretary", "Whole-time Company Secretary", "s.203, Rules 8 and 8A", *_any(L + [
        (capital >= R.KMP_CAPITAL, "capital >= Rs. 10 cr")]))
    add("vigil", "Vigil Mechanism", "s.177(9)", *_any(L + [
        (cur("public_deposits") > 0, "accepts public deposits"),
        (cur("borrowings_bank") > R.VIGIL_BORROWINGS, "bank/PFI borrowings > Rs. 50 cr")]))
    add("board_evaluation", "Statement on Board Evaluation", "s.134(3)(p), Rule 8(4)", *_any(L + [
        (public and capital >= R.BOARD_EVALUATION_CAPITAL, "public co. capital >= Rs. 25 cr")]))
    add("mgt8", "Certification of Annual Return (MGT-8)", "s.92(2)", *_any(L + [
        (capital >= R.MGT8["capital"], "capital >= Rs. 10 cr"),
        (cur("turnover") >= R.MGT8["turnover"], "turnover >= Rs. 50 cr")]))
    add("xbrl", "XBRL filing of financial statements", "XBRL Rules, 2015", *_any(L + [
        (capital >= R.XBRL["capital"], "capital >= Rs. 5 cr"),
        (cur("turnover") >= R.XBRL["turnover"], "turnover >= Rs. 100 cr"),
        (c["accounting_standards"] == "Ind AS", "Ind AS financial statements")]))
    exempt_cf = opc or small or (private and c["is_startup"])
    add("cash_flow", "Cash Flow Statement", "s.2(40)", not exempt_cf,
        "Exempt (OPC / small / private start-up)" if exempt_cf else "Part of financial statements")
    rotation, why = _any(L + [
        (public and capital >= R.ROTATION["public_capital"], "unlisted public capital >= Rs. 10 cr"),
        (private and capital >= R.ROTATION["private_capital"], "private capital >= Rs. 50 cr"),
        (cur("borrowings_bank") + cur("public_deposits") >= R.ROTATION["borrowings"], "borrowings/deposits >= Rs. 50 cr")])
    add("rotation", "Auditor Rotation", "s.139(2), Rule 5", rotation and not (small or opc),
        "Exempt: OPC / small company" if (small or opc) else why)
    caro_x = R.CARO_EXEMPT_PRIVATE
    caro_exempt = small or opc or c["is_section8"] or (
        private and not c["is_holding"] and not c["is_subsidiary"]
        and cur("paid_up_capital") + cur("reserves") <= caro_x["capital_reserves"]
        and cur("borrowings_bank") <= caro_x["borrowings"]
        and cur("turnover") + cur("other_income") <= caro_x["revenue"])
    add("caro", "CARO, 2020 reporting", "s.143(11)", not caro_exempt,
        "Exempt class" if caro_exempt else "No exemption available (confirm banking/insurance status)")
    add("evoting", "Remote e-voting", "s.108, Rule 20", *_any(L + [(c["members"] >= 1000, "1000 or more members")]))
    add("pas6", "Reconciliation of share capital (PAS-6)", "Rule 9A / 9B (Prospectus)",
        public and not listed or (private and not small and not opc),
        "Unlisted public or non-small private company (verify exemptions)"
        if (public and not listed) or (private and not small and not opc) else "Not applicable to this class")

    half = opc or small or c["is_section8"] or (private and c["is_startup"])
    minimum = 2 if half else 4
    return Profile(categories, listed, public, opc, small,
                   abridged_report=(small or opc) and c["report_format"] != "Full",
                   min_meetings=minimum, half_yearly_regime=half,
                   annual_return_form="MGT-7A" if (small or opc) else "MGT-7",
                   csr_obligation=obligation, rules=rules)


def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


# ---------------------------------------------------------------- dates
def add_months(d: date, months: int) -> date:
    """Add months; month-end stays month-end (31-03 + 6 months = 30-09)."""
    y, m = divmod(d.month - 1 + months, 12)
    year, month = d.year + y, m + 1
    last = calendar.monthrange(year, month)[1]
    was_last = d.day == calendar.monthrange(d.year, d.month)[1]
    return date(year, month, last if was_last else min(d.day, last))


def meeting(data, mid):
    return next((m for m in data.tables["Meetings"] if m["Meeting ID"] == mid), None)


def directors_on(data, on: date):
    return [x for x in data.tables["Directors"]
            if (not x["Appointment Date"] or x["Appointment Date"] <= on)
            and (not x["Cessation Date"] or x["Cessation Date"] >= on)]


def is_present(director, mid):
    return str(director.get(mid) or "").upper() in ("P", "VC")


def board_quorum(strength: int) -> int:
    """s.174(1): one-third (rounded up) or two, whichever is higher."""
    return max(2, -(-strength // 3))


def agm_quorum(data, profile) -> int:
    if not profile.public:
        return 2
    m = data.company["members"]
    return 5 if m <= 1000 else 15 if m <= 5000 else 30


def agm_deadline(data) -> date:
    c = data.company
    first = not c["prev_agm_date"] and c["incorporation_date"] and \
        (c["fy_end"] - c["incorporation_date"]).days <= 460
    deadline = add_months(c["fy_end"], 9 if first else 6)
    if c["prev_agm_date"]:
        deadline = min(deadline, add_months(c["prev_agm_date"], 15))
    return deadline


def validate(data: Data, p: Profile) -> list:
    c, issues = data.company, []
    bad = lambda area, msg: issues.append(Issue("NON-COMPLIANCE", area, msg))
    review = lambda area, msg: issues.append(Issue("REVIEW", area, msg))

    in_year = sorted((m for m in data.tables["Meetings"] if m["Meeting ID"].startswith("BM")
                      and c["fy_start"] <= m["Date"] <= c["fy_end"]), key=lambda m: m["Date"])
    if len(in_year) < p.min_meetings:
        bad("Board Meetings", f"Only {len(in_year)} meeting(s) in the financial year; minimum is {p.min_meetings} (s.173).")
    for mid in ("BM1", "BM2", "BM3", "BM4"):
        m = meeting(data, mid)
        if m and not c["fy_start"] <= m["Date"] <= c["fy_end"]:
            review("Board Meetings", f"{mid} dated {m['Date']:%d-%m-%Y} falls outside the financial year.")
    dates = [m["Date"] for m in in_year]
    if p.half_yearly_regime:
        mid_year = add_months(c["fy_start"], 6)
        if not any(x < mid_year for x in dates) or not any(x >= mid_year for x in dates):
            bad("Board Meetings", "At least one meeting is needed in each half of the year (s.173(5)). "
                "Check calendar-year position also.")
        if len(dates) == 2 and (dates[1] - dates[0]).days < 90:
            bad("Board Meetings", "The two meetings must be at least 90 days apart (s.173(5)).")
        if len(dates) > 2:
            review("Board Meetings", f"This company may follow the 2-meeting regime; {len(dates)} meetings are recorded, which is permitted.")
    else:
        chain = ([c["prev_fy_last_bm"]] if c["prev_fy_last_bm"] else []) + dates
        approval = meeting(data, "BM-APPROVAL")
        if approval:
            chain.append(approval["Date"])
        for a, b in zip(chain, chain[1:]):
            if (b - a).days > 120:
                bad("Board Meetings", f"Gap of {(b - a).days} days between {a:%d-%m-%Y} and {b:%d-%m-%Y} exceeds 120 days (s.173(1)).")

    for m in data.tables["Meetings"]:
        mid, on = m["Meeting ID"], m["Date"]
        sitting = directors_on(data, on)
        if m["Notice Date"]:
            clear = (on - m["Notice Date"]).days - 1
            if mid == "AGM" and clear < 21:
                bad("AGM", f"Notice gives {max(clear,0)} clear days; 21 are required unless shorter-notice consent is obtained (s.101).")
            if mid != "AGM" and (on - m["Notice Date"]).days < 7:
                bad(mid, "Board meeting notice is shorter than 7 days (s.173(3)).")
        else:
            review(mid, "Notice date not entered.")
        if mid != "AGM":
            present = sum(is_present(d, mid) for d in sitting)
            need = board_quorum(len(sitting))
            if present < need:
                bad(mid, f"Quorum not met: {present} present, {need} required (s.174).")
        else:
            attended = _num(m.get("Members Present"))
            need = agm_quorum(data, p)
            if not attended:
                review("AGM", f"Enter 'Members Present' to test quorum (minimum {need}, s.103).")
            elif attended < need:
                bad("AGM", f"Quorum not met: {int(attended)} members present, {need} required (s.103).")

    approval, agm = meeting(data, "BM-APPROVAL"), meeting(data, "AGM")
    if not approval:
        bad("Accounts", "BM-APPROVAL (meeting approving accounts and Board's Report) is not entered.")
    elif approval["Date"] <= c["fy_end"]:
        bad("Accounts", "Accounts approval meeting must be after the financial year end.")
    if p.opc:
        review("AGM", "OPC need not hold an AGM (s.96(1)); AGM documents are not generated.")
    elif not agm:
        bad("AGM", "AGM details are not entered.")
    else:
        if agm["Date"] > agm_deadline(data):
            bad("AGM", f"AGM on {agm['Date']:%d-%m-%Y} is after the last date {agm_deadline(data):%d-%m-%Y} (s.96).")
        if approval and agm["Notice Date"] and agm["Notice Date"] < approval["Date"]:
            bad("AGM", "AGM notice is dated before the Board meeting that approves it.")

    last_day = approval["Date"] if approval else c["fy_end"]
    sitting = directors_on(data, last_day)
    minimum = 1 if p.opc else 3 if p.public else 2
    if len(sitting) < minimum:
        bad("Board", f"Minimum {minimum} directors required (s.149(1)); {len(sitting)} found.")
    for d in sitting:
        if not d["DIN"]:
            bad("Board", f"DIN missing for {d['Name']}.")
        columns = [m["Meeting ID"] for m in data.tables["Meetings"] if m["Meeting ID"] != "AGM"]
        if columns and not any(is_present(d, mid) for mid in columns):
            bad("Board", f"{d['Name']} attended no Board meeting; examine vacation of office (s.167(1)(b)).")
    if p.applies("woman_director") and not any(str(d["Gender"]).lower() == "female" for d in sitting):
        bad("Board", "Woman director is required but not appointed.")
    independent = [d for d in sitting if str(d["Category"]).lower() == "independent"]
    if p.applies("independent_directors"):
        need = max(2, -(-len(sitting) // 3)) if p.listed else 2
        if len(independent) < need:
            bad("Board", f"At least {need} independent directors required; {len(independent)} found "
                "(listed entities: also test SEBI LODR Reg. 17).")
    roles = " ".join(str(k["Role"]).lower() for k in data.tables["KMP"] if not k["Cessation Date"])
    if p.applies("company_secretary") and "company secretary" not in roles:
        bad("KMP", "Whole-time Company Secretary is required but not entered.")
    if p.applies("kmp") and "financial officer" not in roles and "cfo" not in roles:
        bad("KMP", "Chief Financial Officer is required but not entered.")
    present_committees = {str(x["Committee"]).strip().lower() for x in data.tables["Committees"]}
    for key in ("audit_committee", "nrc", "csr_committee", "src"):
        name = {"audit_committee": "audit committee", "nrc": "nomination and remuneration committee",
                "csr_committee": "corporate social responsibility committee",
                "src": "stakeholders relationship committee"}[key]
        if p.applies(key) and name not in present_committees:
            bad("Committees", f"{p.rules[key].name} is required but not entered in the Committees sheet.")
    for key, field_, label in [("secretarial_audit", "secretarial_auditor", "Secretarial Auditor"),
                               ("internal_audit", "internal_auditor", "Internal Auditor")]:
        if p.applies(key) and not c[field_]:
            bad("Auditors", f"{label} is required but not entered.")
    if p.applies("csr"):
        spent = _num(data.disclosures["csr_spent"]) * UNIT_TO_CRORE[data.unit]
        if not p.csr_obligation:
            review("CSR", "Enter the three preceding years' s.198 profits to compute the CSR obligation.")
        elif spent + 1e-9 < p.csr_obligation:
            bad("CSR", f"CSR spent Rs. {spent:.2f} cr against obligation Rs. {p.csr_obligation:.2f} cr; "
                "transfer the unspent amount as per s.135(5)/(6).")
    if c["listing_status"] == "Only Privately Placed Debt Listed":
        review("Classification", "Treated as unlisted under Rule 2A; confirm the debt was privately placed. SEBI LODR may still apply.")
    cur = data.current
    computed = cur["turnover"] + cur["other_income"] - cur["total_expenses"] - cur["tax_expense"]
    if abs(computed - cur["net_profit"]) > max(0.01, abs(cur["net_profit"]) * 0.005):
        review("Financials", f"Income less expenses and tax is {computed:,.2f} but net profit entered is "
               f"{cur['net_profit']:,.2f}. Check for exceptional items or a typing error.")
    return issues


def due_dates(data: Data, p: Profile) -> dict:
    c = data.company
    approval, agm = meeting(data, "BM-APPROVAL"), meeting(data, "AGM")
    out = {}
    held = agm["Date"] if agm and not p.opc else None
    out["agm_last_date"] = None if p.opc else agm_deadline(data)
    basis = held or out["agm_last_date"]
    out["aoc4"] = c["fy_end"] + timedelta(180) if p.opc else basis + timedelta(30)
    # OPC annual return: 60 days from the date the AGM would have been due
    out["annual_return"] = (add_months(c["fy_end"], 6) if p.opc else basis) + timedelta(60)
    out["adt1"] = basis + timedelta(15) if basis else None
    out["mgt15"] = basis + timedelta(30) if basis and p.listed else None
    out["mgt14_approval"] = approval["Date"] + timedelta(30) if approval else None
    out["agm_notice_latest"] = held - timedelta(22) if held else None
    out["dpt3"] = date(c["fy_end"].year, 6, 30)
    out["extension"] = R.EXTENSIONS.get(c["fy_end"])
    return out


# ============================================================================
# 5. WORD FORMATTING
# ============================================================================
BLANK = "[TO BE FILLED]"
_PLACEHOLDER = re.compile(r"(\[[A-Z]{2}[^\]]*\])")


def val(x, default=BLANK):
    """Value from tracker, or a highlighted placeholder."""
    if x is None or x == "":
        return default
    if isinstance(x, date):
        return fdate(x)
    if isinstance(x, float) and x.is_integer():
        return str(int(x))
    return str(x)


def fdate(d):
    return f"{d.day} {d:%B %Y}" if d else BLANK


def inr(x, places=2):
    """Indian digit grouping: 1,23,45,678.00"""
    sign = "-" if x < 0 else ""
    whole, _, frac = f"{abs(x):.{places}f}".partition(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        head = re.sub(r"(?<=\d)(?=(\d\d)+$)", ",", head)
        whole = f"{head},{tail}"
    return sign + whole + ("." + frac if frac else "")


def ordinal(n):
    return f"{n}{'th' if 10 <= n % 100 <= 20 else {1: 'st', 2: 'nd', 3: 'rd'}.get(n % 10, 'th')}"


class Doc:
    def __init__(self, company, landscape=False):
        self.company = company
        self.d = Document()
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Mm(210), Mm(297)
        if landscape:
            sec.orientation = WD_ORIENT.LANDSCAPE
            sec.page_width, sec.page_height = Mm(297), Mm(210)
        sec.left_margin = sec.right_margin = Mm(22)
        sec.top_margin = sec.bottom_margin = Mm(20)
        normal = self.d.styles["Normal"]
        normal.font.name, normal.font.size = "Calibri", Pt(11)
        normal.paragraph_format.space_after = Pt(6)
        for name, size in (("Heading 1", 14), ("Heading 2", 12), ("Heading 3", 11)):
            st = self.d.styles[name]
            st.font.name, st.font.size = "Calibri", Pt(size)
            st.font.color.rgb = RGBColor(0x1F, 0x3A, 0x5F)
        head = sec.header.paragraphs[0]
        head.text = "DRAFT - for review by the Board / a qualified professional"
        head.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        head.runs[0].font.size = Pt(8)
        head.runs[0].font.color.rgb = RGBColor(0x80, 0x80, 0x80)
        self._page_number(sec.footer.paragraphs[0])

    @staticmethod
    def _page_number(p):
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        fld = OxmlElement("w:fldSimple")
        fld.set(qn("w:instr"), "PAGE")
        p._p.append(fld)

    def _runs(self, p, text, bold=False, italic=False, size=None):
        for part in _PLACEHOLDER.split(str(text)):
            if not part:
                continue
            r = p.add_run(part)
            r.bold, r.italic = bold, italic
            if size:
                r.font.size = Pt(size)
            if _PLACEHOLDER.fullmatch(part):
                r.font.highlight_color = WD_COLOR_INDEX.YELLOW
        return p

    def p(self, text="", bold=False, italic=False, align=None, size=None):
        para = self.d.add_paragraph()
        para.alignment = {"c": WD_ALIGN_PARAGRAPH.CENTER, "r": WD_ALIGN_PARAGRAPH.RIGHT,
                          "j": WD_ALIGN_PARAGRAPH.JUSTIFY, None: None}[align]
        return self._runs(para, text, bold, italic, size)

    def block(self, text, align="j", bold=False):
        """Text with blank lines between paragraphs; each becomes its own paragraph."""
        for part in str(text).split("\n\n"):
            self.p(part, bold=bold, align=align)

    def h(self, text, level=1):
        return self.d.add_heading(text, level)

    def bullets(self, items, numbered=False):
        for item in items:
            self._runs(self.d.add_paragraph(style="List Number" if numbered else "List Bullet"), item)

    def numbered(self, items):
        """Manual numbering, so each list restarts at 1."""
        for i, item in enumerate(items, 1):
            para = self.d.add_paragraph()
            para.paragraph_format.left_indent = Mm(10)
            para.paragraph_format.first_line_indent = Mm(-8)
            para.paragraph_format.tab_stops.add_tab_stop(Mm(10))
            self._runs(para, f"{i}.\t{item}")

    def table(self, rows, header=True, widths=None, size=9.5):
        t = self.d.add_table(rows=len(rows), cols=len(rows[0]))
        t.style = "Table Grid"
        for i, row in enumerate(rows):
            for j, value in enumerate(row):
                cell = t.cell(i, j)
                cell.text = ""
                para = cell.paragraphs[0]
                para.paragraph_format.space_after = Pt(0)
                self._runs(para, value, bold=header and i == 0, size=size)
                if widths:
                    cell.width = Mm(widths[j])
                if header and i == 0:
                    shade = OxmlElement("w:shd")
                    shade.set(qn("w:val"), "clear")
                    shade.set(qn("w:fill"), "D9E2F3")
                    cell._tc.get_or_add_tcPr().append(shade)
        if widths:   # Word reads cell widths; LibreOffice and Google Docs read the grid
            t.autofit = False
            for column, width in zip(t.columns, widths):
                column.width = Mm(width)
        if header:
            flag = OxmlElement("w:tblHeader")
            t.rows[0]._tr.get_or_add_trPr().append(flag)
        self.d.add_paragraph()
        return t

    def letterhead(self):
        c = self.company
        self.p(val(c["name"]).upper(), bold=True, align="c", size=14)
        self.p(f"CIN: {val(c['cin'])}\nRegistered Office: {val(c['reg_office'])}\n"
               f"Email: {val(c['email'])}" + (f" | Website: {c['website']}" if c["website"] else ""),
               align="c", size=9)

    def title(self, text):
        self.p(text, bold=True, align="c", size=12)

    def sign(self, lines, align=None):
        self.p("\n\n" + "\n".join(lines), align=align)

    def page_break(self):
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def save(self, path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.d.save(path)
        return path


# ============================================================================
# 6. BOARD MEETINGS
# ============================================================================
FOLDERS = {"BM1": "01_Board_Meeting_1", "BM2": "02_Board_Meeting_2", "BM3": "03_Board_Meeting_3",
           "BM4": "04_Board_Meeting_4", "BM-APPROVAL": "05_Board_Meeting_Accounts_Approval"}


AUTH = ("RESOLVED FURTHER THAT any Director or the Company Secretary of the Company be and is hereby severally "
        "authorised to do all such acts, deeds, matters and things, to sign and file all necessary documents and "
        "forms with the Registrar of Companies or any other authority, and to take all such steps as may be "
        "necessary, proper or expedient to give effect to this resolution.")
CERTIFY = ("RESOLVED FURTHER THAT a copy of this resolution, certified to be true by any Director or the "
           "Company Secretary, may be furnished to any person or authority as may be required.")


def res(*clauses, authorise=True, certify=False):
    """Build a resolution: RESOLVED THAT ..., RESOLVED FURTHER THAT ..., authority and certified-copy clauses."""
    parts = [("RESOLVED THAT " if n == 0 else "RESOLVED FURTHER THAT ") + text for n, text in enumerate(clauses)]
    if authorise:
        parts.append(AUTH)
    if certify:
        parts.append(CERTIFY)
    return "\n\n".join(parts)


def item(title, note, resolution=None, discussion=None):
    if discussion is None:
        if resolution:
            discussion = (f"{note} The Chairperson placed the matter before the Board along with the relevant papers, "
                          "and the statutory position was explained. The directors discussed the proposal, sought "
                          "clarifications, which were provided, and, no director expressing dissent, the Board "
                          "approved the proposal.")
        else:
            discussion = note + " The Board discussed the matter, noted the position and gave its directions, where required."
    return {"title": title, "note": note, "resolution": resolution, "discussion": discussion}


def fy_label(c):
    return f"{c['fy_start'].year}-{str(c['fy_end'].year)[2:]}"


def secretary(data):
    for k in data.tables["KMP"]:
        if "secretary" in str(k["Role"]).lower() and not k["Cessation Date"]:
            return k["Name"]
    return None


def director_by_din(data, din):
    return next((d for d in data.tables["Directors"] if str(d["DIN"]) == str(din)), None)


def previous_meeting_date(data, mid):
    on = meeting(data, mid)["Date"]
    earlier = [m["Date"] for m in data.tables["Meetings"] if m["Meeting ID"] != "AGM" and m["Date"] < on]
    return max(earlier) if earlier else data.company["prev_fy_last_bm"]


def committee_map(data):
    out = {}
    for r in data.tables["Committees"]:
        out.setdefault(str(r["Committee"]).strip(), []).append(r)
    return out


def kmp_signers(data):
    keys = ("chief executive", "chief financial", "company secretary", "ceo", "cfo")
    return [f"{k['Name']}, {k['Role']}" for k in data.tables["KMP"]
            if not k["Cessation Date"] and any(w in str(k["Role"]).lower() for w in keys)]


def rpt_lines(data):
    return [f"{val(x['Party'])} ({val(x['Relationship'])}) - {val(x['Nature'])}, value Rs. {val(x['Value'])} "
            f"{data.unit}, for {val(x['Duration'])}, on terms: {val(x['Terms'])}" for x in data.tables["RelatedParty"]]


def listed_results_item(data, p, mid):
    c = data.company
    fs = c["fy_start"]
    one = timedelta(1)
    if mid == "BM1":
        end = fs - one
        title, kind = f"Audited financial results for the quarter and year ended {fdate(end)}", "audited"
        period, limit = f"quarter and year ended {fdate(end)}", "60 days from the end of the financial year"
    else:
        months = {"BM2": 3, "BM3": 6, "BM4": 9}[mid]
        end = add_months(fs, months) - one
        tail = {"BM2": "", "BM3": " and half year", "BM4": " and nine months"}[mid]
        title, kind = f"Unaudited financial results for the quarter{tail} ended {fdate(end)}", "unaudited"
        period, limit = f"quarter{tail} ended {fdate(end)}", "45 days from the end of the quarter"
    if kind == "audited":
        clauses = [f"the audited financial results of the Company for the {period}, together with the Auditors' Report "
                   "thereon, as placed before the meeting, be and are hereby approved",
                   "the declaration that the Auditors' Report is with unmodified opinion (or the statement on impact of "
                   "audit qualifications, if any) under Regulation 33(3)(d) of the SEBI (Listing Obligations and "
                   "Disclosure Requirements) Regulations, 2015 be and is hereby taken on record",
                   f"the results be submitted to the stock exchange(s) within {limit} and published in newspapers "
                   "as required by Regulation 47"]
    else:
        clauses = [f"the unaudited financial results of the Company for the {period}, together with the Limited Review "
                   "Report of the Statutory Auditors, as placed before the meeting, be and are hereby approved",
                   f"the results be submitted to the stock exchange(s) within {limit} and published in newspapers as "
                   "required by Regulation 47 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015"]
    return item(title, f"Financial results under Regulation 33 of SEBI LODR for the {period}. The Audit Committee has "
                       "reviewed the results and recommended them to the Board.", res(*clauses))


def agenda_for(data, p, mid):
    """Detailed agenda for the meeting plus any rows from the ExtraAgenda sheet."""
    c, d, m = data.company, data.disclosures, meeting(data, mid)
    fy, on = fy_label(c), m["Date"]
    sitting = directors_on(data, on)
    absent = [x["Name"] for x in sitting if not is_present(x, mid)]
    present = len(sitting) - len(absent)
    prev = previous_meeting_date(data, mid)
    chair = director_by_din(data, m["Chairperson DIN"])
    cm = committee_map(data)

    items = [
        item("Election of Chairperson and confirmation of quorum",
             "To appoint the Chairperson of the meeting and to confirm that the quorum required under section 174 is "
             "present throughout the meeting.",
             discussion=f"{val(chair and chair['Name'])} took the Chair with the consent of the directors present. "
                        f"The Chairperson noted that {present} of {len(sitting)} directors were present, against a "
                        f"quorum of {board_quorum(len(sitting))}, and declared the meeting duly constituted. The "
                        "Company Secretary confirmed that notice and agenda were sent in accordance with section 173(3) "
                        "and Secretarial Standard-1."),
        item("Leave of absence", "To consider and grant leave of absence to directors who could not attend.",
             discussion=("Leave of absence was granted to " + ", ".join(absent) + ", who had communicated their inability to attend.")
             if absent else "All directors were present, and no leave of absence was required."),
        item("Confirmation of minutes of the previous meeting",
             f"To confirm the minutes of the Board meeting held on {fdate(prev)}, as circulated to all directors "
             "within fifteen days of that meeting.",
             res(f"the minutes of the meeting of the Board of Directors held on {fdate(prev)}, as circulated to the "
                 "directors and signed by the Chairperson of that meeting, be and are hereby confirmed", authorise=False)),
        item("Action taken report", "To note the action taken on the decisions of earlier meetings and the status of pending items.",
             discussion="The Board noted the action taken report and the status of pending items and directed that the "
                        "balance items be completed before the next meeting."),
    ]

    if mid == "BM1":
        names = ", ".join(x["Name"] for x in sitting)
        items += [
            item("Disclosure of interest by directors",
                 "Under section 184(1) read with Rule 9 of the Companies (Meetings of Board and its Powers) Rules, 2014, "
                 "every director must disclose his or her concern or interest in other bodies corporate, firms or "
                 "associations at the first Board meeting of each financial year, and whenever the disclosure changes. "
                 "Notices in Form MBP-1 have been received from the directors and are placed before the Board.",
                 res(f"the notices of disclosure of interest in Form MBP-1 received from {names} under section 184(1) be "
                     "and are hereby noted and taken on record",
                     "the Company Secretary be and is hereby directed to enter the particulars in the Register of "
                     "Contracts or Arrangements in which Directors are interested under section 189, and to keep the "
                     "notices available at every Board meeting, and to place any change in disclosure before the Board "
                     "at its next meeting", authorise=False, certify=True)),
            item("Declaration of non-disqualification of directors",
                 "Under section 164(2) and Rule 14 of the Companies (Appointment and Qualification of Directors) Rules, "
                 "2014, every director is required to file Form DIR-8 stating that he or she is not disqualified from "
                 "being appointed as a director. The declarations are placed before the Board.",
                 res("the declarations in Form DIR-8 received from all the directors of the Company, confirming that "
                     "none of them is disqualified under section 164(1) or (2) of the Companies Act, 2013, be and are "
                     "hereby noted and taken on record", authorise=False, certify=True)),
        ]
        if p.applies("independent_directors"):
            ids = ", ".join(x["Name"] for x in sitting if str(x["Category"]).lower() == "independent")
            items.append(item(
                "Declarations of independence by independent directors",
                "Under section 149(7), every independent director must give a declaration that he or she meets the "
                "criteria of independence in section 149(6) at the first Board meeting of the year and whenever "
                "circumstances change." + (" For a listed entity, Regulation 25(8) of SEBI LODR also requires a "
                                           "confirmation that the director is not aware of any circumstance that could "
                                           "impair his or her ability to discharge duties." if p.listed else ""),
                res(f"the declarations of independence given by {val(ids)} under section 149(7) be and are hereby "
                    "taken on record",
                    "the Board, having assessed the declarations, is of the opinion that the said directors fulfil the "
                    "conditions of independence in section 149(6) and the rules made thereunder, and are independent of "
                    "the management", authorise=False, certify=True)))
        if cm:
            lines = [f"{name}: " + ", ".join(f"{r['Member Name']} ({val(r['Role'])})" for r in rows)
                     for name, rows in cm.items()]
            items.append(item(
                "Constitution / reconstitution of Committees of the Board",
                "The composition of the statutory committees must satisfy sections 177(2), 178(1), 178(5) and 135(1), "
                "as applicable, including the required number of independent directors. The proposed composition is "
                "placed before the Board.",
                res("the following Committees of the Board be and are hereby constituted / reconstituted, with the "
                    "terms of reference required under the Companies Act, 2013 and the rules made thereunder: "
                    + "; ".join(lines) + "",
                    "the Chairperson and members of each Committee shall hold office until reconstituted by the Board",
                    authorise=False)))
        if p.applies("csr"):
            items.append(item(
                "Approval of the CSR Annual Action Plan",
                "Rule 4(5) of the Companies (Corporate Social Responsibility Policy) Rules, 2014 requires the CSR "
                "Committee to recommend, and the Board to approve, an annual action plan listing the projects, "
                "manner of execution, modalities of utilisation of funds, monitoring and reporting mechanism, and "
                f"details of any impact assessment. The plan for FY {fy}, recommended by the CSR Committee, is placed before the Board.",
                res(f"on the recommendation of the CSR Committee, the Annual Action Plan for FY {fy} under the CSR Policy "
                    "of the Company, as placed before the meeting, be and is hereby approved",
                    "the Company shall spend, in every financial year, at least two per cent of the average net profits "
                    "of the three immediately preceding financial years, as required by section 135(5)",
                    "the CSR Committee be authorised to monitor implementation and to make changes to the plan, if any, "
                    "and report them to the Board", certify=True)))
        rpt = rpt_lines(data)
        items.append(item(
            "Related party transactions proposed for the year",
            "Section 188 requires the consent of the Board for specified related party transactions, and Rule 15 of the "
            "Companies (Meetings of Board and its Powers) Rules, 2014 sets the limits above which members' approval is "
            "also required. Directors interested in a transaction must not participate in the discussion or vote "
            "(section 184(2)). The proposed transactions, which are in the ordinary course of business and at arm's "
            "length, are: " + ("; ".join(rpt) + "." if rpt else "None proposed; this item is for information."),
            res("pursuant to section 188 of the Companies Act, 2013 and the rules made thereunder, the Board hereby "
                "approves the related party transactions placed before it, on the terms and conditions given in the "
                "notes to the agenda, being in the ordinary course of business and on an arm's length basis",
                "the interested directors, who disclosed their interest, did not participate in the discussion or voting",
                "the Company Secretary be directed to maintain particulars in the Register under section 189 and to "
                "include the relevant particulars in Form AOC-2 for the Board's Report", certify=True),
            discussion="The Chairperson informed the Board of the proposed transactions, the basis of arm's length "
                       "pricing and the approvals required. Directors interested in the transactions disclosed their "
                       "interest and did not take part in the discussion or voting. Interested directors: "
                       "[NAMES OF INTERESTED DIRECTORS, IF ANY]. The Board approved the transactions."))
        if p.applies("internal_audit"):
            items.append(item(
                "Appointment of Internal Auditor",
                "Section 138 read with Rule 13 of the Companies (Accounts) Rules, 2014 requires the Board to appoint an "
                "internal auditor, who may or may not be an employee, and the Audit Committee or the Board must, in "
                "consultation with the Internal Auditor, formulate the scope, functioning, periodicity and methodology.",
                res(f"pursuant to section 138, {val(c['internal_auditor'])} be and is hereby appointed as Internal "
                    f"Auditor of the Company for FY {fy}, on the terms placed before the meeting",
                    "the scope, periodicity and methodology of the internal audit shall be as agreed with the Audit "
                    "Committee, and the Internal Auditor shall report to the Audit Committee", certify=True)))
        if p.applies("secretarial_audit"):
            items.append(item(
                "Appointment of Secretarial Auditor",
                "Section 204 read with Rule 9 of the Companies (Appointment and Remuneration of Managerial Personnel) "
                "Rules, 2014 requires a Secretarial Audit Report in Form MR-3 from a practising Company Secretary."
                + (" For a listed entity, Regulation 24A of SEBI LODR also requires appointment of the Secretarial "
                   "Auditor by the members at the Annual General Meeting." if p.listed else ""),
                res(f"pursuant to section 204, {val(c['secretarial_auditor'])}, Practising Company Secretaries, be and "
                    f"are hereby appointed as Secretarial Auditor of the Company for FY {fy}, to conduct the secretarial audit and "
                    "furnish the report in Form MR-3, at a remuneration to be mutually agreed"
                    + ("; subject to approval of members at the Annual General Meeting, as required by Regulation 24A "
                       "of SEBI LODR" if p.listed else ""), certify=True)))
        if str(d["cost_records_required"]).lower() == "yes" and c["cost_auditor"]:
            items.append(item(
                "Appointment of Cost Auditor",
                "Section 148(3) requires the Board to appoint a cost auditor on the recommendation of the Audit "
                "Committee, and the remuneration must be ratified by the members.",
                res(f"on the recommendation of the Audit Committee, {val(c['cost_auditor'])}, Cost Accountants, be and "
                    f"are hereby appointed as Cost Auditor for FY {fy} to conduct the audit of cost records, at a "
                    "remuneration of Rs. [AMOUNT] plus taxes and out-of-pocket expenses",
                    "the remuneration shall be placed before the members for ratification under section 148(3) read "
                    "with Rule 14 of the Companies (Audit and Auditors) Rules, 2014", certify=True)))
        pol = ["Code of Conduct for Directors and Senior Management"]
        if p.applies("vigil"):
            pol.append("Vigil Mechanism / Whistle Blower Policy")
        if p.applies("nrc"):
            pol.append("Nomination and Remuneration Policy")
        if p.applies("csr"):
            pol.append("CSR Policy")
        if p.listed:
            pol += ["Policy on Related Party Transactions", "Risk Management Policy", "Policy on Materiality of Events"]
        items.append(item(
            "Review of policies",
            "The Board reviews policies at least annually to ensure they remain current with law. Policies placed for "
            "review: " + "; ".join(pol) + ".",
            res("the following policies, as placed before the meeting and with changes suggested, if any, be and are "
                "hereby reviewed and adopted / re-affirmed: " + "; ".join(pol),
                "the policies be placed on the website of the Company, wherever required by law", certify=True)))
        items.append(item(
            "Banking arrangements and authorised signatories",
            "To authorise persons to operate the bank accounts of the Company and to deal with banks.",
            res("the bank accounts of the Company be operated by the following authorised signatories, jointly / "
                "severally, within the limits determined by the Board: [NAMES OF AUTHORISED SIGNATORIES AND LIMITS]",
                "the banks be informed of the above and that any change in signatories shall be made only by "
                "resolution of the Board", certify=True)))
        items.append(item("Statutory returns and compliance calendar",
                          "To note the calendar of statutory compliances for the year, including Form DPT-3 by 30 June, "
                          "Form MSME-1 for each half-year, Form PAS-6 where applicable, and the annual filings.",
                          discussion="The Board noted the compliance calendar for the year and directed the Company "
                                     "Secretary to ensure that the returns are filed within the prescribed time."))
    elif mid == "BM2":
        items += [
            item("Review of operations and financial performance",
                 "To review operating and financial performance for the first quarter against the budget, together with "
                 "key operating indicators, working capital position and compliance with bank covenants."),
            item("Review of statutory compliances",
                 "A compliance certificate covering the Companies Act, 2013, taxation, labour and other applicable laws "
                 "is placed before the Board, along with the status of non-compliances, if any, and corrective action.",
                 discussion="The Board reviewed the compliance certificate placed before it, noted that no material "
                            "non-compliance was reported, and directed that any deviations noted be rectified."),
            item("Internal financial controls and risk management",
                 "To review the adequacy of internal financial controls, the risk register and mitigation measures."),
            item("Report of the Internal Auditor",
                 "To consider the internal audit report for the first quarter and management's action on the observations."),
        ]
        if p.applies("audit_committee"):
            items.append(item("Minutes and recommendations of the Audit Committee",
                              "To take note of the minutes of Audit Committee meetings and to consider its recommendations."))
    elif mid == "BM3":
        items += [
            item("Half-yearly performance review", "To review performance for the half year against the budget and the outlook for the second half."),
            item("Dues to micro and small enterprises",
                 "Under section 405 and the MSME Order, specified payments to micro and small enterprises outstanding for "
                 "more than 45 days must be reported in Form MSME-1 for the half year ended 30 September.",
                 discussion="The Board noted the position of dues to micro and small enterprises and directed the "
                            "Company Secretary to file Form MSME-1 within the prescribed period, where applicable."),
            item("Loans, guarantees, investments and security",
                 "To review compliance with sections 185 and 186, including the limits and rate of interest, for loans, "
                 "guarantees, security and investments made till date."),
            item("Review of whistle blower reports and complaints", "To review complaints, if any, received under the vigil mechanism and action taken."),
            item("Commencement of annual performance evaluation",
                 "To approve the criteria and process for the annual evaluation of the Board, committees and individual directors."),
        ]
        if p.applies("csr"):
            items.append(item("CSR progress review", "To review progress of CSR projects, amount spent against the Annual Action Plan under section 135, and monitoring reports."))
    elif mid == "BM4":
        items += [
            item("Annual business plan and budget",
                 "To consider and approve the budget, including the capital expenditure and cash flow plan, for the next financial year.",
                 res("the annual business plan and budget, including capital expenditure and the borrowing and cash flow "
                     "plan, for the ensuing financial year, as placed before the meeting, be and is hereby approved",
                     "the management be authorised to operate within the approved budget and to report variations "
                     "above the limits set by the Board", certify=True)),
            item("Review of related party transactions", "To review transactions entered into during the year against the approvals given, and their pricing."),
            item("Year-end closing and audit plan",
                 "To consider the timetable for closing the accounts, the statutory audit and the Annual General Meeting.",
                 discussion="The Board approved the timetable for closing of accounts, the audit and the schedule for "
                            "the Board meeting approving the accounts and the Annual General Meeting."),
            item("Statutory compliance status for the year", "To review compliance status for the year and gaps to be closed before year end."),
        ]
        if p.applies("independent_directors"):
            items.append(item("Report on the separate meeting of Independent Directors",
                              "Paragraph 7 of Schedule IV requires independent directors to meet at least once a year, without "
                              "non-independent directors and management, to review the performance of non-independent "
                              "directors, the Board as a whole and the Chairperson, and to assess the flow of information.",
                              discussion="The Board noted the outcome of the separate meeting of independent directors held on "
                                         f"{val(d['id_meeting_date'])}, and the views expressed on the flow of information to the Board."))
        if p.applies("board_evaluation"):
            items.append(item("Performance evaluation", "To consider the evaluation of the Board, its committees and individual directors under section 134(3)(p) and Schedule IV."))
    else:
        items += approval_items(data, p)

    if p.listed and mid != "BM-APPROVAL":
        items.append(listed_results_item(data, p, mid))
        items.append(item("Investor grievances and shareholding pattern",
                          "To note the statement of investor complaints, shareholding pattern and other filings under SEBI LODR for the quarter."))
    for x in data.tables["ExtraAgenda"]:
        if str(x["Meeting ID"]).upper() == mid:
            items.append(item(val(x["Item Title"]), val(x["Background / Explanatory Statement"]),
                              x["Resolution Text"] or None))
    items.append(item("Any other business and vote of thanks",
                      "Any other matter with the permission of the Chairperson.",
                      discussion="There being no other business, the Chairperson thanked the directors and the meeting concluded with a vote of thanks to the Chair."))
    return items


def approval_items(data, p):
    c, d = data.company, data.disclosures
    fy, end = fy_label(c), fdate(c["fy_end"])
    agm = meeting(data, "AGM")
    s1 = director_by_din(data, c["signatory1_din"])
    s2 = director_by_din(data, c["signatory2_din"])
    kmp = kmp_signers(data)
    signers = f"{val(s1 and s1['Name'])} and {val(s2 and s2['Name'])}, Directors" + (", and " + "; ".join(kmp) if kmp else "")
    statements = "Balance Sheet, Statement of Profit and Loss" + \
        (", Cash Flow Statement" if p.applies("cash_flow") else "") + ", Statement of Changes in Equity (where applicable) and Notes"
    qual = d["auditor_qualifications"]
    items = [
        item("Approval of audited financial statements",
             f"Under section 134(1), the financial statements for the year ended {end} must be approved by the Board and "
             "signed on its behalf by the Chairperson (if authorised) or by two directors, one of whom is the Managing "
             "Director, and by the CEO, CFO and Company Secretary, wherever appointed. The statements must comply with "
             "Schedule III and the applicable accounting standards. The audited statements and Auditor's Report are placed "
             "before the Board.",
             res(f"the audited financial statements of the Company for the financial year ended {end}, comprising the "
                 f"{statements}, together with the Auditor's Report, as placed before the meeting, be and are hereby "
                 "approved, after being satisfied that they comply with Schedule III and the applicable accounting standards",
                 f"{signers}, be and are hereby authorised to sign the financial statements on behalf of the Board "
                 "under section 134(1), and to submit them to the members",
                 "the Board, having assessed the position, is satisfied that the Company is a going concern and that the "
                 "financial statements have been prepared on that basis", certify=True)),
    ]
    if d["subsidiaries"]:
        items.append(item("Approval of consolidated financial statements",
                          "Under section 129(3), where a company has subsidiaries, associates or joint ventures, it must also prepare "
                          "consolidated financial statements and a statement in Form AOC-1 on the salient features of their financial statements.",
                          res(f"the audited consolidated financial statements of the Company and its subsidiaries, associates and joint "
                              f"ventures for the year ended {end}, together with Form AOC-1, be and are hereby approved", certify=True)))
    items += [
        item("Auditor's Report and management response",
             "To receive the report of the Statutory Auditors under section 143 including the report under the Companies "
             "(Auditor's Report) Order, 2020 where applicable, and on internal financial controls under section 143(3)(i).",
             discussion="The Board received the Auditor's Report. The report was " + (f"qualified as follows: {qual}. The Board's explanation, "
                         f"to be included in the Board's Report under section 134(3)(f), is: {val(d['board_explanation'])}." if qual else
                         "without any qualification, reservation, adverse remark or disclaimer.")
                         + " The Auditors confirmed that no fraud was reported by them under section 143(12)"
                         + (f", except: {d['frauds_reported']}." if d["frauds_reported"] else ".")),
        item("Approval of the Board's Report",
             "The Board's Report under section 134(3) read with Rule 8 (or Rule 8A for a small company or One Person "
             "Company) of the Companies (Accounts) Rules, 2014 must be approved and signed by the Chairperson if "
             "authorised by the Board, or by the Managing Director and one director (section 134(6)). It must include the "
             "Directors' Responsibility Statement under section 134(5) and its annexures.",
             res(f"the Board's Report for FY {fy}, together with its annexures including the Directors' Responsibility "
                 "Statement, the particulars of related party transactions in Form AOC-2, the Annual Report on CSR "
                 "activities and the Secretarial Audit Report (where applicable), as placed before the meeting, be and "
                 "is hereby approved",
                 f"{val(s1 and s1['Name'])} and {val(s2 and s2['Name'])} be and are hereby authorised to sign the "
                 "Board's Report on behalf of the Board under section 134(6), and any Director or the Company "
                 "Secretary be authorised to make editorial changes that do not alter its substance", certify=True)),
        item("Approval of the draft annual return",
             f"Section 92 requires every company to prepare an annual return in Form {p.annual_return_form}, and section "
             "92(3) requires that its web link be given in the Board's Report where the company has a website.",
             res(f"the draft annual return in Form {p.annual_return_form} for FY {fy} be and is hereby approved, and that it "
                 "be placed on the website of the Company, if any, and be filed with the Registrar within sixty days of the "
                 "Annual General Meeting", certify=True)),
    ]
    if p.applies("csr"):
        items.append(item("Annual Report on CSR activities",
                          "Under section 135 and Rule 8 of the Companies (CSR Policy) Rules, 2014, the Board must disclose the "
                          "contents of the CSR policy and the annual report on CSR in the Board's Report. Unspent amounts "
                          "must be transferred to a special account (ongoing projects) or to a Schedule VII fund as required by section 135(5) and (6).",
                          res(f"the Annual Report on CSR activities for FY {fy}, as recommended by the CSR Committee and "
                              "placed before the meeting, be and is hereby approved for inclusion in the Board's Report",
                              "the unspent CSR amount, if any, be transferred within the time prescribed to the Unspent "
                              "CSR Account or to the fund specified in Schedule VII, as the case may be", certify=True)))
    dividend = float(d["dividend_per_share"] or 0)
    if dividend:
        items.append(item("Recommendation of dividend",
                          "Under section 123, dividend may be declared only out of profits, after transfer to reserves as "
                          "may be considered appropriate. The dividend must be paid within 30 days of declaration, and "
                          "deposited in a separate bank account within five days of declaration (section 123(4)).",
                          res(f"a final dividend of Rs. {inr(dividend)} per equity share of face value Rs. {val(c['face_value'])} "
                              f"for FY {fy}, out of the profits of the Company, be and is hereby recommended for declaration "
                              "by the members at the Annual General Meeting",
                              "the dividend shall be paid to members whose names appear in the Register of Members as on the "
                              f"record date, {val(d['dividend_record_date'])}, subject to deduction of tax at source as applicable",
                              "the dividend amount be deposited in a separate bank account within five days of declaration, "
                              "and unclaimed amounts be transferred to the Investor Education and Protection Fund as required", certify=True)))
    if p.applies("secretarial_audit"):
        items.append(item("Secretarial Audit Report",
                          "Under section 204(1), the Secretarial Audit Report in Form MR-3 is annexed to the Board's Report, "
                          "and the Board must explain any qualification under section 204(3).",
                          res("the Secretarial Audit Report in Form MR-3 for the financial year ended " + end + ", as "
                              "placed before the meeting, be taken on record, and be annexed to the Board's Report", authorise=False)))
    # recommendation of retiring / appointed directors to the AGM
    for x in data.tables["Directors"]:
        if str(x["Retires by Rotation at AGM"]).lower() == "yes":
            items.append(item(f"Re-appointment of {x['Name']} retiring by rotation",
                              "Under section 152(6), one-third of the non-independent directors liable to retire by rotation "
                              "must retire at every Annual General Meeting and, being eligible, may offer themselves for re-appointment. "
                              "The Nomination and Remuneration Committee, where constituted, has evaluated the performance of the director.",
                              res(f"subject to the approval of the members, the re-appointment of {x['Name']} (DIN {val(x['DIN'])}), "
                                  "who retires by rotation at the ensuing Annual General Meeting and offers himself/herself for "
                                  "re-appointment, be and is hereby recommended to the members", certify=True)))
        if str(x["Regularise at AGM"]).lower() == "yes":
            items.append(item(f"Regularisation of {x['Name']} as Director",
                              "Under section 161(1), an additional director holds office only until the next Annual General "
                              "Meeting, and can be appointed as a director only with the approval of the members.",
                              res(f"subject to the approval of the members, the appointment of {x['Name']} (DIN {val(x['DIN'])}), "
                                  "who was appointed as an Additional Director and holds office until the ensuing Annual General "
                                  "Meeting, as a Director of the Company be and is hereby recommended to the members", certify=True)))
    if c["auditor_appointment"] in ("Appoint", "Re-appoint"):
        word = c["auditor_appointment"].lower()
        items.append(item("Recommendation on appointment of Statutory Auditors",
                          "Under section 139(1), a company must appoint an auditor for a term of five consecutive years, "
                          "ratified, if applicable, as the rules prescribe. The Board must obtain the written consent of the "
                          "auditor and a certificate under section 141(1) that the appointment satisfies the conditions "
                          "and that the auditor is not disqualified under section 141(3).",
                          res(f"subject to the approval of the members, the {word}ment of {val(c['auditor_name'])} (Firm Registration No. "
                              f"{val(c['auditor_frn'])}), Chartered Accountants, as the Statutory Auditors of the Company for a term of "
                              f"{val(c['auditor_term'])} years, at a remuneration of Rs. "
                              f"{inr(float(c['auditor_fee'])) if c['auditor_fee'] else BLANK} plus taxes and expenses, be and is hereby recommended",
                              "the written consent and the eligibility certificate under section 141 received from the firm "
                              "be and are hereby taken on record", certify=True)))
    if p.applies("board_evaluation"):
        items.append(item("Outcome of the annual performance evaluation",
                          "Under section 134(3)(p), the Board must state in its report the manner in which the evaluation of its "
                          "performance, of its committees and of individual directors was made.",
                          discussion="The Board noted the results of the annual evaluation of the Board, its committees and individual "
                                     "directors. The performance of independent directors was evaluated by the entire Board, excluding "
                                     "the director being evaluated, and no concern was noted."))
    items.append(item("Related party transactions during the year",
                      "To take note of the transactions entered into during the year in Form AOC-2 and to recommend those "
                      "requiring members' approval.",
                      discussion="The Board reviewed the related party transactions entered into during the year and noted that they "
                                 "were in the ordinary course of business and at arm's length. Particulars are included in Form AOC-2."))
    if p.listed:
        items.append(item(f"Audited financial results for the quarter and year ended {end}",
                          "Regulation 33 of SEBI LODR requires audited annual results to be approved by the Board and submitted to the stock exchange(s) within sixty days from the end of the year.",
                          res("the audited financial results (standalone" + (" and consolidated" if d["subsidiaries"] else "") +
                              f") for the quarter and year ended {end}, along with the Auditor's Report with unmodified opinion "
                              "and the declaration under Regulation 33(3)(d), be and are hereby approved and be submitted to the stock exchange(s)", certify=True)))
        items.append(item("Management Discussion and Analysis and Corporate Governance Report",
                          "Regulation 34 and Schedule V of SEBI LODR require the Annual Report to include the Management Discussion and "
                          "Analysis, the Corporate Governance Report with the auditor's certificate, and, where applicable, the Business "
                          "Responsibility and Sustainability Report.",
                          res("the Management Discussion and Analysis, the Report on Corporate Governance and, where applicable, the "
                              "Business Responsibility and Sustainability Report, as placed before the meeting, be and are hereby approved "
                              "for inclusion in the Annual Report", certify=True)))
    if not p.opc:
        when = fdate(agm["Date"]) if agm else fdate(agm_deadline(data))
        items.append(item("Convening the Annual General Meeting",
                          "Sections 96 and 101 require the Annual General Meeting to be held within six months from the close of "
                          "the financial year (nine months for the first meeting), with at least 21 clear days' notice. A listed "
                          "entity and a company with 1,000 or more members must also provide remote e-voting under section 108.",
                          res(f"the Annual General Meeting of the Company be held on {when} at {val(agm and agm['Time'])} at "
                              f"{val(agm and agm['Venue'])} (mode: {val(agm and agm['Mode'])}) to transact the business set out in the notice placed before the meeting",
                              "the draft notice, with the explanatory statement under section 102, be and is hereby approved and be "
                              "sent to all members, directors, auditors and others entitled, in the manner prescribed, at least 21 clear days before the meeting",
                              "[NAME OF SCRUTINISER], be appointed Scrutiniser for the remote e-voting and the voting at the meeting, with a cut-off "
                              "date of [CUT-OFF DATE] for determining the members entitled to vote",
                              "the Company Secretary or any Director be authorised to arrange for e-voting facility, to fix its period, and to "
                              "make the arrangements for the meeting", certify=True)))
    items.append(item("Authority for filing with the Registrar of Companies",
                      "After the Annual General Meeting, the financial statements must be filed in Form AOC-4 within 30 days "
                      f"(section 137) and the annual return in Form {p.annual_return_form} within 60 days (section 92(4)), along with "
                      "the extracts of the Board's Report and Auditors' Reports, CSR-2 where applicable, and other forms.",
                      res(f"any Director or the Company Secretary be authorised to sign, certify and file Form AOC-4, Form {p.annual_return_form}"
                          ", Form ADT-1, Form CSR-2 (if applicable), Form MGT-14 (where applicable) and all other forms and documents with "
                          "the Registrar of Companies within the time prescribed, and to pay the fees and additional fees, if any", certify=True)))
    return items


def generate_board(data, p, root):
    files = []
    c = data.company
    numbers = {m["Meeting ID"]: i for i, m in enumerate(sorted(
        (m for m in data.tables["Meetings"] if m["Meeting ID"] != "AGM"), key=lambda m: m["Date"]), 1)}
    for mid, folder in FOLDERS.items():
        m = meeting(data, mid)
        if not m:
            continue
        out = root / folder
        on = m["Date"]
        ref = f"{numbers[mid]}/{on.year}"
        label = "Meeting of the Board of Directors"
        items = agenda_for(data, p, mid)
        sitting = directors_on(data, on)
        chair = director_by_din(data, m["Chairperson DIN"])
        signer = secretary(data) or (chair["Name"] if chair else BLANK)
        signer_role = "Company Secretary" if secretary(data) else "Director"
        where = f"{val(m['Venue'])} (mode: {val(m['Mode'])})"

        doc = Doc(c)
        doc.letterhead()
        doc.title("NOTICE OF BOARD MEETING")
        doc.p(f"Date of notice: {fdate(m['Notice Date'])}\nMeeting No.: {ref}")
        doc.p("To: " + "; ".join(f"{d['Name']} (DIN {val(d['DIN'])})" for d in sitting))
        doc.p(f"Notice is hereby given under section 173(3) of the Companies Act, 2013 and Secretarial Standard-1 that a "
              f"{label} will be held on {on:%A}, {fdate(on)} at {val(m['Time'])} at {where}. The agenda is given below. "
              "Notes on agenda are enclosed separately.", align="j")
        doc.numbered([i["title"] for i in items])
        doc.p("Directors may participate through video conferencing or other audio-visual means as permitted by "
              "section 173(2). Please intimate your participation in advance.")
        doc.sign(["By order of the Board", f"For {c['name']}", "", f"{signer}", signer_role])
        files.append(doc.save(out / "1_Notice.docx"))

        doc = Doc(c)
        doc.letterhead()
        doc.title(f"AGENDA AND NOTES ON AGENDA - Meeting No. {ref} on {fdate(on)}")
        for n, i in enumerate(items, 1):
            doc.h(f"Item {n}: {i['title']}", 2)
            doc.block(i["note"])
            if i["resolution"]:
                doc.p("Proposed resolution:", bold=True)
                doc.block(i["resolution"])
        files.append(doc.save(out / "2_Agenda_with_Notes.docx"))

        doc = Doc(c, landscape=True)
        doc.letterhead()
        doc.title(f"ATTENDANCE REGISTER - Meeting No. {ref}")
        doc.p(f"Date: {fdate(on)}    Time: {val(m['Time'])}    Place: {where}")
        rows = [["S. No.", "Name of Director", "DIN", "Designation", "Status as per tracker", "Signature"]]
        status = {"P": "Present", "VC": "Present (VC)", "A": "Leave of absence"}
        rows += [[str(n), d["Name"], val(d["DIN"]), val(d["Designation"]),
                  status.get(str(d.get(mid) or "").upper(), BLANK), ""] for n, d in enumerate(sitting, 1)]
        doc.table(rows, widths=[15, 55, 28, 55, 40, 55])
        if secretary(data):
            doc.p(f"In attendance: {secretary(data)}, Company Secretary    Signature: ______________")
        files.append(doc.save(out / "3_Attendance_Register.docx"))

        doc = Doc(c)
        doc.letterhead()
        doc.title(f"DRAFT MINUTES OF THE {label.upper()}")
        doc.p(f"Meeting No. {ref}, held on {on:%A}, {fdate(on)} at {val(m['Time'])} at {where}. "
              "Time of conclusion: [TO BE FILLED]")
        doc.h("Present", 2)
        doc.bullets([f"{d['Name']} (DIN {val(d['DIN'])}) - {val(d['Designation'])}"
                     + (" - through video conference" if str(d.get(mid)).upper() == "VC" else "")
                     + (" - Chairperson" if chair and d is chair else "")
                     for d in sitting if is_present(d, mid)])
        if secretary(data):
            doc.p(f"In attendance: {secretary(data)}, Company Secretary")
        for n, i in enumerate(items, 1):
            doc.h(f"{n}. {i['title']}", 2)
            doc.block(i["discussion"])
            if i["resolution"]:
                doc.p("After discussion, the following resolution was passed unanimously:")
                doc.block(i["resolution"].replace("\n\n" + CERTIFY, ""))
        doc.p("Date of entry in minutes book: [TO BE FILLED]\nDate of signing: [TO BE FILLED]\nPlace: [TO BE FILLED]")
        doc.sign(["______________________", "Chairperson"], align="r")
        doc.p("Draft minutes to be circulated within 15 days of the meeting and entered in the minutes book within "
              "30 days (Secretarial Standard-1; section 118).", italic=True, size=9)
        files.append(doc.save(out / "4_Draft_Minutes.docx"))

        doc = Doc(c)
        first = True
        for n, i in enumerate(items, 1):
            if not i["resolution"] or i["title"].startswith("Confirmation of minutes"):
                continue
            if not first:
                doc.page_break()
            first = False
            doc.letterhead()
            doc.title("CERTIFIED TRUE COPY OF RESOLUTION")
            doc.p(f"Passed at the meeting of the Board of Directors of {c['name']} held on {fdate(on)} at {where}.")
            doc.p(i["title"], bold=True)
            doc.block(i["resolution"])
            doc.sign(["Certified to be true", f"For {c['name']}", "", "______________________",
                      "Name: [TO BE FILLED]", "Designation / DIN: [TO BE FILLED]"])
        if not first:
            files.append(doc.save(out / "5_Certified_Resolutions.docx"))
    return files


# ============================================================================
# 7. ANNUAL GENERAL MEETING
# ============================================================================
def term_end_label(c, term):
    """FY label of the AGM at whose conclusion an auditor appointed now for `term` years retires."""
    try:
        n = int(float(term))
    except (TypeError, ValueError):
        return BLANK
    y = c["fy_end"].year + n
    return f"{y - 1}-{str(y)[2:]}"


def director_profile(data, x, on):
    """Row of facts about a director taken from the tracker."""
    held = [m for m in data.tables["Meetings"] if m["Meeting ID"] not in ("AGM", "BM-APPROVAL")
            and data.company["fy_start"] <= m["Date"] <= data.company["fy_end"] and x in directors_on(data, m["Date"])]
    attended = sum(is_present(x, m["Meeting ID"]) for m in held)
    committees = [f"{name} ({val(r['Role'])})" for name, rows in committee_map(data).items()
                  for r in rows if str(r["Member Name"]).strip() == str(x["Name"]).strip()]
    return [x["Name"], val(x["DIN"]), val(x["Designation"]), val(x["Appointment Date"]),
            f"{attended} of {len(held)}", "; ".join(committees) or "None", "[QUALIFICATIONS AND EXPERIENCE]",
            "[OTHER DIRECTORSHIPS]"]


def resolutions(data, p):
    """Return (ordinary business, special business)."""
    c, d = data.company, data.disclosures
    on = meeting(data, "AGM")["Date"]
    end, fy = fdate(c["fy_end"]), fy_label(c)
    ordinary, special = [], []
    standalone = "standalone " if d["subsidiaries"] else ""

    def add(bucket, title, text, kind="Ordinary", statement=None, profile=None):
        bucket.append({"title": title, "text": text, "kind": kind, "statement": statement, "profile": profile})

    add(ordinary, "Adoption of financial statements",
        res(f"the audited {standalone}financial statements of the Company for the financial year ended {end}, comprising the Balance "
            "Sheet as at that date, the Statement of Profit and Loss and the Cash Flow Statement (where applicable) for the year "
            "ended on that date, and the Notes, together with the reports of the Board of Directors and the Auditors thereon, as "
            "circulated to the members, be and are hereby received, considered and adopted", authorise=False))
    if d["subsidiaries"]:
        add(ordinary, "Adoption of consolidated financial statements",
            res(f"the audited consolidated financial statements of the Company and its subsidiaries, associates and joint ventures "
                f"for the financial year ended {end}, together with the report of the Auditors thereon, as circulated to the members, "
                "be and are hereby received, considered and adopted", authorise=False))
    dividend = float(d["dividend_per_share"] or 0)
    if dividend:
        add(ordinary, "Declaration of dividend",
            res(f"a final dividend of Rs. {inr(dividend)} per equity share of the face value of Rs. {val(c['face_value'])} each, fully paid, "
                f"for the financial year ended {end}, as recommended by the Board of Directors, be and is hereby declared out of the "
                f"profits of the Company for FY {fy}",
                f"the dividend be paid to those members whose names appear in the Register of Members, or as beneficial owners in the "
                f"records of the depositories, as on the record date, {val(d['dividend_record_date'])}, subject to deduction of tax at source "
                "as applicable", authorise=True),
            statement=f"The Board has recommended a final dividend of Rs. {inr(dividend)} per equity share. The dividend, if declared, will "
                      "be paid within thirty days of the date of declaration, as required by section 127.")
    for x in directors_on(data, on):
        if str(x["Retires by Rotation at AGM"]).lower() == "yes":
            add(ordinary, f"Re-appointment of {x['Name']} (DIN {val(x['DIN'])}), who retires by rotation",
                res(f"in accordance with section 152(6) of the Companies Act, 2013 and the Articles of Association, {x['Name']} (DIN "
                    f"{val(x['DIN'])}), who retires by rotation at this meeting and, being eligible, has offered himself/herself for "
                    "re-appointment, be and is hereby re-appointed as a Director of the Company, liable to retire by rotation",
                    authorise=False),
                statement=f"{x['Name']} was first appointed on {val(x['Appointment Date'])} and is a {val(x['Category'])} "
                          f"{val(x['Designation'])}. The Board recommends the re-appointment. Except the director and relatives, no director or "
                          "Key Managerial Personnel is concerned or interested in this item.",
                profile=director_profile(data, x, on))
    if c["auditor_appointment"] in ("Appoint", "Re-appoint"):
        word = {"Appoint": "appointed", "Re-appoint": "re-appointed"}[c["auditor_appointment"]]
        add(ordinary, f"{'Appointment' if c['auditor_appointment'] == 'Appoint' else 'Re-appointment'} of Statutory Auditors",
            res(f"pursuant to sections 139, 141 and 142 of the Companies Act, 2013 and the Companies (Audit and Auditors) Rules, 2014, "
                f"{val(c['auditor_name'])} (Firm Registration No. {val(c['auditor_frn'])}), Chartered Accountants, who have given their "
                "written consent and a certificate that they satisfy the criteria in section 141, be and are hereby " + word +
                f" as Statutory Auditors of the Company for a term of {val(c['auditor_term'])} consecutive years, to hold office from the conclusion of this "
                f"Annual General Meeting till the conclusion of the Annual General Meeting to be held for FY {term_end_label(c, c['auditor_term'])}",
                "the Statutory Auditors be paid remuneration of Rs. " + (inr(float(c['auditor_fee'])) if c['auditor_fee'] else BLANK) +
                " per annum plus applicable taxes and out-of-pocket expenses for the first year, and such remuneration as the Board may fix, "
                "in consultation with the auditors, for the subsequent years", authorise=False),
            statement=f"{val(c['auditor_name'])} (signing partner: {val(c['auditor_partner'])}) is the proposed auditor. The Board, on the "
                      "recommendation of the Audit Committee (where constituted), considered the firm's eligibility, experience and fees "
                      "and recommends the appointment. No director or Key Managerial Personnel is concerned or interested in this item.")
    if str(d["cost_records_required"]).lower() == "yes" and c["cost_auditor"]:
        add(special, "Ratification of remuneration of the Cost Auditor",
            res(f"pursuant to section 148(3) and Rule 14 of the Companies (Audit and Auditors) Rules, 2014, the remuneration of Rs. [AMOUNT] "
                f"plus taxes and out-of-pocket expenses payable to {val(c['cost_auditor'])}, Cost Accountants, appointed by the Board as Cost "
                f"Auditor for FY {fy}, be and is hereby ratified"),
            statement=f"The Board, on the recommendation of the Audit Committee, appointed {val(c['cost_auditor'])} as Cost Auditor and "
                      "fixed the remuneration subject to ratification by the members. No director or Key Managerial Personnel is concerned or interested.")
    if p.applies("secretarial_audit") and p.listed and c["secretarial_auditor"]:
        add(special, "Appointment of Secretarial Auditor",
            res(f"pursuant to section 204 of the Companies Act, 2013 and Regulation 24A of the SEBI (Listing Obligations and Disclosure "
                f"Requirements) Regulations, 2015, {val(c['secretarial_auditor'])}, Practising Company Secretaries, be and are hereby appointed "
                "as Secretarial Auditor for a term of [TERM, UP TO FIVE] consecutive financial years, at the remuneration decided by the Board"),
            statement="The Board, on the recommendation of the Audit Committee, recommends the appointment. No director or Key Managerial "
                      "Personnel is concerned or interested in this item.")
    for x in directors_on(data, on):
        if str(x["Regularise at AGM"]).lower() == "yes":
            add(special, f"Appointment of {x['Name']} (DIN {val(x['DIN'])}) as a Director",
                res(f"pursuant to sections 152 and 161 and other applicable provisions of the Companies Act, 2013, {x['Name']} (DIN {val(x['DIN'])}), "
                    "who was appointed as an Additional Director and holds office up to the date of this meeting, and in respect of whom the "
                    "Company has received a notice under section 160, be and is hereby appointed as a Director of the Company, liable to retire "
                    "by rotation", authorise=False),
                statement=f"{x['Name']} was appointed as an Additional Director on {val(x['Appointment Date'])}, holds office up to this meeting under "
                          "section 161(1), and has consented to act as a director and declared that he or she is not disqualified. The Board "
                          "recommends the appointment. Except the appointee and relatives, no director or Key Managerial Personnel is concerned or interested.",
                profile=director_profile(data, x, on))
    material = [x for x in data.tables["RelatedParty"] if str(x["Material"]).lower() == "yes"]
    if material:
        details = "; ".join(f"{val(x['Party'])} ({val(x['Relationship'])}): {val(x['Nature'])}, Rs. {val(x['Value'])} {data.unit}" for x in material)
        add(special, "Approval of material related party transactions",
            res("pursuant to section 188 of the Companies Act, 2013, Rule 15 of the Companies (Meetings of Board and its Powers) Rules, 2014 and "
                "other applicable provisions, approval of the members be and is hereby accorded to the Company to enter into the contracts or "
                "arrangements with the related parties described in the explanatory statement, on the terms and conditions in that statement"),
            statement=("The following transactions exceed the thresholds in Rule 15(3) and need approval of members by ordinary resolution: "
                       + details + ". The transactions are in the ordinary course of business and at arm's length, as approved by the Board "
                       "and the Audit Committee. Related parties shall not vote on this resolution. Interest of directors, KMP and their relatives: "
                       "[TO BE FILLED]."))
    for x in data.tables["ExtraAgenda"]:
        if str(x["Meeting ID"]).upper() == "AGM":
            add(special, val(x["Item Title"]), val(x["Resolution Text"]), val(x["Resolution Type"], "Ordinary"),
                val(x["Background / Explanatory Statement"]) +
                " Interest of directors, KMP and their relatives: [TO BE FILLED].")
    return ordinary, special


def generate_agm(data, p, root):
    c, m = data.company, meeting(data, "AGM")
    if p.opc or not m:
        return []
    out, files = root / "06_Annual_General_Meeting", []
    on, venue = m["Date"], val(m["Venue"])
    ordinary, special = resolutions(data, p)
    chair = director_by_din(data, m["Chairperson DIN"])
    signer = secretary(data) or (chair["Name"] if chair else BLANK)
    role = "Company Secretary" if secretary(data) else "Director"
    when = f"{on:%A}, {fdate(on)} at {val(m['Time'])}"

    doc = Doc(c)
    doc.letterhead()
    doc.title("NOTICE OF ANNUAL GENERAL MEETING")
    doc.p(f"NOTICE is hereby given that the Annual General Meeting of the members of {c['name']} will be held on {when} "
          f"at {venue} (mode: {val(m['Mode'])}) to transact the following business:", align="j")
    number = 0
    for heading, bucket in (("ORDINARY BUSINESS", ordinary), ("SPECIAL BUSINESS", special)):
        if not bucket:
            continue
        doc.h(heading, 2)
        for r in bucket:
            number += 1
            doc.p(f"{number}. {r['title']}", bold=True)
            doc.p(f"To consider and, if thought fit, to pass the following as {'a Special' if r['kind'].lower() == 'special' else 'an Ordinary'} Resolution:")
            doc.block(r["text"])
    everything = ordinary + special
    profiles = [r["profile"] for r in everything if r["profile"]]
    if profiles:
        doc.h("DETAILS OF DIRECTORS SEEKING APPOINTMENT / RE-APPOINTMENT", 2)
        doc.p("[Regulation 36(3) of SEBI LODR (for listed entities) and Secretarial Standard-2]", italic=True, size=9)
        doc.table([["Name", "DIN", "Designation", "First appointed", "Board meetings attended", "Committee positions",
                    "Qualifications and experience", "Other directorships"]] + profiles,
                  widths=[22, 17, 20, 20, 17, 26, 22, 22], size=8)
    explained = [(n, r) for n, r in enumerate(everything, 1) if r["statement"]]
    if explained:
        doc.h("EXPLANATORY STATEMENT UNDER SECTION 102 AND INFORMATION ON ORDINARY BUSINESS", 2)
        for n, r in explained:
            doc.p(f"Item No. {n}: {r['title']}", bold=True)
            doc.block(r["statement"])
    doc.h("NOTES", 2)
    notes = [
        "A member entitled to attend and vote is entitled to appoint a proxy to attend and vote instead of himself/herself. "
        "The proxy need not be a member. The proxy form, duly completed and signed, must be deposited at the registered office at least 48 hours before the meeting (section 105).",
        "A person may act as proxy for not more than 50 members holding in aggregate not more than 10% of the total voting share capital. A member holding more than 10% may appoint a single person as proxy, who shall not act for any other member.",
        "Corporate members intending to send their authorised representatives are requested to send a certified copy of the Board resolution authorising them to attend and vote (section 113).",
        "In case of joint holders attending the meeting, only the joint holder whose name appears first in the order of names will be entitled to vote.",
        "The Register of Directors and Key Managerial Personnel and their shareholding (section 170) and the Register of Contracts or Arrangements (section 189), and all documents referred to in the notice and the explanatory statement, will be available for inspection at the registered office on all working days up to the date of the meeting, and at the meeting.",
        "The notice and the Annual Report are being sent electronically to the members whose e-mail addresses are registered with the Company or the depository, and physical copies will be sent on request (section 136, Rule 18). Members are requested to register or update their e-mail address, bank details and nomination.",
        "Members seeking information on the accounts or operations are requested to write to the Company at least seven days before the meeting so that the information may be made available.",
        "The route map and landmark of the venue are annexed to this notice (Secretarial Standard-2). [ATTACH ROUTE MAP]",
    ]
    if p.applies("evoting"):
        notes.append("Remote e-voting: the Company is providing remote e-voting under section 108 and Rule 20 of the Companies (Management and Administration) Rules, 2014. "
                     "The cut-off date is [CUT-OFF DATE]; the e-voting period is from [START DATE AND TIME] to [END DATE AND TIME]; the Scrutiniser is [NAME OF SCRUTINISER]. "
                     "Members who have not voted through remote e-voting may vote by ballot or poll at the meeting. The results will be declared and placed on the website as required by law.")
    else:
        notes.append("Voting at the meeting will be by show of hands unless a poll is demanded under section 109. A poll, if demanded, will be conducted as required by section 109 and Rule 21.")
    if p.listed:
        notes.append("The Company will comply with SEBI LODR in respect of record date or book closure intimation (Regulation 42), details of directors under Regulation 36(3), electronic dispatch under Regulation 36, and voting results within two working days (Regulation 44(3)).")
    if float(data.disclosures["dividend_per_share"] or 0):
        notes.append(f"Dividend, if declared, will be paid within 30 days of declaration to members whose names appear in the Register of Members, or as beneficial owners with the depositories, as on the record date, {val(data.disclosures['dividend_record_date'])}. Tax will be deducted at source as applicable. Dividends unclaimed for seven consecutive years, and the underlying shares, are transferred to the Investor Education and Protection Fund under section 124.")
    doc.numbered(notes)
    doc.sign([f"Place: {val(c['place'])}", f"Date: {fdate(m['Notice Date'])}", "", "By order of the Board",
              f"For {c['name']}", "", signer, role])
    files.append(doc.save(out / "1_AGM_Notice_with_Explanatory_Statement.docx"))

    doc = Doc(c)
    doc.letterhead()
    doc.title("PROXY FORM (Form No. MGT-11)")
    doc.p("[Pursuant to section 105(6) and Rule 19(3) of the Companies (Management and Administration) Rules, 2014]", align="c")
    doc.table([[k, ""] for k in ["Name of the member(s)", "Registered address", "E-mail ID",
                                 "Folio No. / Client ID", "DP ID"]], header=False, widths=[60, 105])
    doc.p("I/We, being the member(s) holding ______ shares of the above company, hereby appoint:")
    doc.numbered(["Name: ____________  E-mail: ____________  Signature: ________, or failing him/her",
                  "Name: ____________  E-mail: ____________  Signature: ________, or failing him/her",
                  "Name: ____________  E-mail: ____________  Signature: ________"])
    doc.p(f"as my/our proxy to attend and vote at the AGM to be held on {when} at {venue}, and at any adjournment thereof, in respect of:")
    doc.table([["Item", "Resolution", "For", "Against"]] +
              [[str(n), r["title"], "", ""] for n, r in enumerate(ordinary + special, 1)], widths=[15, 110, 20, 20])
    doc.p("Signed this ______ day of ______.   Signature of member: ____________   Affix revenue stamp")
    files.append(doc.save(out / "2_Proxy_Form_MGT-11.docx"))

    doc = Doc(c)
    doc.letterhead()
    doc.title(f"ATTENDANCE REGISTER AND SLIP - AGM on {fdate(on)}")
    rows = [["Folio", "Name of Member", "Shares", "Proxy / Representative", "Signature"]]
    rows += [[val(s["Folio"]), val(s["Name"]), inr(float(s["Shares Held"] or 0), 0), "", ""]
             for s in data.tables["Shareholders"]] or [["", "", "", "", ""]]
    doc.table(rows, widths=[18, 55, 28, 35, 30])
    doc.p("Directors present:")
    doc.table([["Name", "DIN", "Signature"]] + [[x["Name"], val(x["DIN"]), ""] for x in directors_on(data, on)])
    files.append(doc.save(out / "3_Attendance_Register.docx"))

    doc = Doc(c)
    doc.letterhead()
    doc.title("DRAFT MINUTES OF THE ANNUAL GENERAL MEETING")
    doc.p(f"Held on {when} at {venue}. Time of conclusion: [TO BE FILLED]")
    doc.p("Directors present:", bold=True)
    attendees = [x for x in directors_on(data, on) if str(x.get("AGM") or "").upper() in ("P", "VC")]
    doc.bullets([f"{x['Name']} (DIN {val(x['DIN'])}) - {val(x['Designation'])}" for x in attendees] or [BLANK])
    present = val(m.get("Members Present"))
    doc.p(f"Members present: {present}. Proxies: [TO BE FILLED]. Quorum required: {agm_quorum(data, p)}.")
    doc.block(f"{val(chair and chair['Name'])} took the Chair, welcomed the members and, the requisite quorum being present, called the meeting to order at the scheduled time.\n\n"
              "The Chairperson informed the members that the notice convening the meeting, along with the Annual Report, had been sent to all members, directors and auditors within the time required by section 101, and with the consent of the members the notice was taken as read.\n\n"
              "The Statutory Auditors' representative was present. The Auditor's Report on the financial statements was read, or taken as read, as required by section 145, and it did not contain any qualification, reservation or adverse remark. [CONFIRM]\n\n"
              "The Register of Directors and Key Managerial Personnel and their shareholding, and the Register of Contracts or Arrangements, were kept open for inspection throughout the meeting.\n\n"
              "The Chairperson informed the members that the Company had provided remote e-voting (where applicable) from [START DATE] to [END DATE], that [NAME OF SCRUTINISER] had been appointed as Scrutiniser, and that members who had not voted could vote at the meeting.\n\n"
              "Queries raised by members and replies given: [TO BE FILLED]")
    for n, r in enumerate(ordinary + special, 1):
        doc.h(f"{n}. {r['title']} ({r['kind']} Resolution)", 2)
        doc.p("The Chairperson placed the resolution before the members. Proposed by: [TO BE FILLED]    Seconded by: [TO BE FILLED]")
        doc.p("The following resolution was put to vote:")
        doc.block(r["text"])
        doc.table([["Votes in favour", "Votes against", "Invalid / abstained", "Result"],
                   ["[NUMBER AND PERCENT]", "[NUMBER AND PERCENT]", "[NUMBER]", "[CARRIED / NOT CARRIED]"]], size=9)
    doc.p("The meeting concluded with a vote of thanks to the Chair.")
    doc.p("Date of entry: [TO BE FILLED]   Date of signing: [TO BE FILLED]")
    doc.sign(["______________________", "Chairperson"], align="r")
    files.append(doc.save(out / "4_Draft_AGM_Minutes.docx"))

    doc = Doc(c)
    doc.letterhead()
    doc.title("CONSENT FOR SHORTER NOTICE (use only if 21 clear days are not given)")
    doc.p("To: The Board of Directors")
    doc.p(f"I/We, holding ______ equity shares, hereby give consent under the proviso to section 101(1) to hold the Annual "
          f"General Meeting on {fdate(on)} at shorter notice. (For an AGM, consent of not less than 95% of members entitled "
          "to vote is required.)", align="j")
    doc.sign(["Name of member:", "Folio No.:", "Signature:", "Date:"])
    files.append(doc.save(out / "5_Shorter_Notice_Consent.docx"))
    return files


# ============================================================================
# 8. BOARD'S REPORT
# ============================================================================
def pct(a, b):
    return f"{(a - b) / abs(b) * 100:+.2f}%" if b else "-"


def committee_terms(name):
    n = name.lower()
    if "audit" in n:
        return ("section 177(4): recommending appointment, remuneration and terms of the auditors; reviewing the financial statements "
                "and auditor's independence and performance; approving related party transactions and any subsequent modification; "
                "scrutiny of inter-corporate loans and investments; valuation of undertakings or assets; evaluating internal financial "
                "controls and risk management systems; and overseeing the vigil mechanism")
    if "nomination" in n:
        return ("section 178(2) to (4): identifying persons qualified to be directors or in senior management; recommending their "
                "appointment and removal; carrying out evaluation of directors; and recommending a policy on remuneration of "
                "directors, key managerial personnel and other employees")
    if "stakeholder" in n:
        return "section 178(5): considering and resolving the grievances of security holders, including complaints on transfer, non-receipt of annual report and non-receipt of declared dividends"
    if "social" in n or "csr" in n:
        return ("section 135(3): formulating and recommending the CSR Policy and the annual action plan; recommending the amount of "
                "expenditure; and monitoring the CSR Policy from time to time")
    return "such matters as delegated by the Board from time to time"


def generate_report(data, p, root):
    c, d = data.company, data.disclosures
    fy, end = fy_label(c), fdate(c["fy_end"])
    unit = {"rupees": "Rs.", "thousands": "Rs. in thousands", "lakhs": "Rs. in lakhs",
            "millions": "Rs. in millions", "crores": "Rs. in crores"}[data.unit]
    conv = UNIT_TO_CRORE[data.unit] * 1e7            # tracker unit -> rupees
    word = {"rupees": "", "thousands": " thousand", "lakhs": " lakh", "millions": " million", "crores": " crore"}[data.unit]
    money = lambda x: f"Rs. {inr(x)}{word}"
    approval = meeting(data, "BM-APPROVAL")
    asof = approval["Date"] if approval else c["fy_end"]
    sitting = directors_on(data, asof)
    abridged = p.abridged_report
    cur, prev = data.current, data.previous
    cm = committee_map(data)
    doc = Doc(c)
    counter = [0]

    def sec(title):
        counter[0] += 1
        doc.h(f"{counter[0]}. {title}", 2)

    def sub(title):
        doc.p(title, bold=True)

    def para(text):
        doc.block(text)

    def either(key, none_text, prefix=""):
        para(prefix + str(d[key]) if d[key] not in (None, "") else none_text)

    def yes(key):
        return str(d[key] or "").strip().lower() == "yes"

    doc.letterhead()
    doc.title("BOARD'S REPORT" + (" (Abridged - Rule 8A)" if abridged else ""))
    para("To the Members,")
    para(f"Your Directors have pleasure in presenting the Annual Report of {c['name']} (\"the Company\") together with the audited "
         f"financial statements for the financial year ended {end}. This Report is prepared on the basis of the standalone financial "
         "statements under section 134 of the Companies Act, 2013 (\"the Act\") read with "
         + ("Rule 8A" if abridged else "Rule 8") + " of the Companies (Accounts) Rules, 2014, and, where applicable, the SEBI (Listing "
         "Obligations and Disclosure Requirements) Regulations, 2015 (\"SEBI LODR\").")
    para("Category of the Company: " + ", ".join(p.categories) + ".")

    # ------------------------------------------------------------------ results
    sec("Financial Results and Highlights")

    def figures(x):
        total = x["turnover"] + x["other_income"]
        pbt = total - x["total_expenses"]
        return [x["turnover"], x["other_income"], total, x["total_expenses"], x["finance_cost"], x["depreciation"],
                pbt, x["tax_expense"], x["net_profit"], x["transfer_reserves"], x["paid_up_capital"], x["reserves"], x["net_worth"]]

    labels = ["Revenue from operations", "Other income", "Total income", "Total expenses",
              "  of which finance cost", "  of which depreciation", "Profit / (loss) before tax", "Tax expense",
              "Net profit / (loss) after tax", "Transferred to reserves", "Paid-up share capital", "Reserves and surplus", "Net worth"]
    a, b = figures(cur), figures(prev)
    doc.table([[f"Particulars ({unit})", f"FY {fy}", "Previous year", "Change"]] +
              [[l, inr(x), inr(y), pct(x, y)] for l, x, y in zip(labels, a, b)], widths=[75, 33, 33, 25])
    para(f"The Company earned total income of {money(a[2])} against {money(b[2])} in the previous year, and net profit after tax of "
         f"{money(a[8])} against {money(b[8])}.")

    if not abridged:
        def ratios(x, f):
            ebitda = f[6] + x["finance_cost"] + x["depreciation"]
            fv = float(c["face_value"] or 0)
            shares = x["paid_up_capital"] * conv / fv if fv else 0
            return [f"{x['net_profit'] / x['turnover'] * 100:.2f}%" if x["turnover"] else "-",
                    f"{ebitda / x['turnover'] * 100:.2f}%" if x["turnover"] else "-",
                    f"{x['net_profit'] / x['net_worth'] * 100:.2f}%" if x["net_worth"] else "-",
                    f"{x['total_debt'] / x['net_worth']:.2f}" if x["net_worth"] else "-",
                    f"{(f[6] + x['finance_cost']) / x['finance_cost']:.2f}" if x["finance_cost"] else "-",
                    f"{x['net_profit'] * conv / shares:.2f}" if shares else "-"]
        names = ["Net profit margin", "Operating (EBITDA) margin", "Return on net worth", "Debt-equity ratio (times)",
                 "Interest coverage ratio (times)", "Earnings per share (Rs.)"]
        sub("Key financial ratios (computed from the figures above)")
        doc.table([["Ratio", f"FY {fy}", "Previous year"]] +
                  [[n, x, y] for n, x, y in zip(names, ratios(cur, a), ratios(prev, b))], widths=[85, 40, 40])
        para("Details of significant changes (change of 25% or more) in key ratios, with explanations, are given in the notes to the financial statements as required by Schedule III. [CONFIRM]")

    # ------------------------------------------------------------------ operations
    sec("State of the Company's Affairs, Operations and Outlook")
    para(f"The principal business of the Company is: {val(c['business'])}.")
    para(val(d["state_of_affairs"]))
    if prev["turnover"]:
        change = (cur["turnover"] - prev["turnover"]) / prev["turnover"] * 100
        para(f"Revenue from operations {'increased' if change >= 0 else 'decreased'} by {abs(change):.2f}% over the previous year.")
    if d["future_outlook"]:
        sub("Outlook")
        para(d["future_outlook"])
    if not abridged:
        sec("Management Discussion and Analysis")
        if p.listed:
            para("The Management Discussion and Analysis Report, as required by Regulation 34(2)(e) and Schedule V of SEBI LODR, forms part of the Annual Report. A summary is given below.")
        for title, key in [("Industry structure and developments", "industry_overview"),
                           ("Opportunities and threats", "opportunities_threats"),
                           ("Segment-wise and product-wise performance", "segment_performance"),
                           ("Risks and concerns", "risk_management"),
                           ("Internal control systems and their adequacy", "internal_controls"),
                           ("Human resources and industrial relations", "human_resources")]:
            sub(title)
            para(val(d[key]))
        sub("Cautionary statement")
        para("Statements in this Report describing the Company's objectives, projections and estimates are forward-looking statements within the meaning of applicable laws. Actual results may differ materially from those expressed or implied, owing to factors such as changes in market conditions, government policies, taxation and economic developments.")

        sec("Change in the Nature of Business")
        either("change_in_business", "There was no change in the nature of the business of the Company during the year.")

        sec("Dividend")
        div = float(d["dividend_per_share"] or 0)
        if div:
            total_div = div * (cur["paid_up_capital"] * conv / float(c["face_value"])) if c["face_value"] else 0
            para(f"The Board recommends a final dividend of Rs. {inr(div)} per equity share of the face value of Rs. {val(c['face_value'])} "
                 f"for FY {fy}, subject to the approval of the members at the Annual General Meeting." +
                 (f" The total outgo on this account will be Rs. {inr(total_div)}." if total_div else "") +
                 f" Record date: {val(d['dividend_record_date'])}. Dividend is subject to deduction of tax at source under the Income-tax Act, 1961.")
        else:
            para("The Board does not recommend any dividend for the year, in order to conserve resources for the business.")
        if p.listed:
            para("The Company's Dividend Distribution Policy, as required by Regulation 43A of SEBI LODR (where applicable), is available on the website of the Company. [CONFIRM APPLICABILITY AND WEB LINK]")
        sub("Unclaimed dividend and the Investor Education and Protection Fund")
        either("iepf_details", "There was no dividend or share required to be transferred to the Investor Education and Protection Fund under sections 124 and 125 during the year.")

        sec("Transfer to Reserves")
        para(f"{money(cur['transfer_reserves'])} has been transferred to reserves out of the profits for the year." if cur["transfer_reserves"]
             else "No amount has been transferred to reserves during the year. The profit has been retained in the Statement of Profit and Loss.")

        sec("Share Capital")
        fv = float(c["face_value"] or 0)
        shares = cur["paid_up_capital"] * conv / fv if fv else 0
        doc.table([["Particulars", "Amount"],
                   [f"Authorised share capital ({unit})", inr(float(c["authorised_capital"])) if c["authorised_capital"] else BLANK],
                   [f"Issued, subscribed and paid-up share capital ({unit})", inr(cur["paid_up_capital"])],
                   ["Face value per share (Rs.)", val(c["face_value"])],
                   ["Number of shares (computed)", inr(shares, 0) if shares else BLANK]], widths=[100, 55])
        either("share_capital_changes", "During the year, the Company did not issue any equity shares or securities.")
        para("The Company has not issued shares with differential voting rights or sweat equity shares, has not granted stock options, "
             "has not bought back any shares, and has not provided money to employees or trustees for the purchase of its own shares "
             "(sections 43, 54, 62(1)(b), 67 and the Companies (Share Capital and Debentures) Rules, 2014), except as stated above.")
        if d["credit_rating"]:
            sec("Credit Rating")
            para(d["credit_rating"])
        if p.listed:
            sec("Listing of Securities")
            para(val(d["listing_details"], "[STOCK EXCHANGES, SCRIP CODES, ISIN] The annual listing fees for the year have been paid to the stock exchange(s) and the annual custody fees to the depositories. [CONFIRM]"))

    sec("Material Changes and Commitments after the Year End")
    either("material_changes", f"No material change or commitment affecting the financial position of the Company has occurred between the end of the financial year, {end}, and the date of this Report.")

    sec("Annual Return")
    if c["website"]:
        para(f"As required by section 92(3) and section 134(3)(a), the annual return of the Company is available on the website at: {val(d['annual_return_link'])}")
    else:
        either("annual_return_link", "The Company does not have a website; hence no web link of the annual return is furnished.", "The annual return is available at: ")

    # ------------------------------------------------------------------ board
    sec("Meetings of the Board of Directors")
    held = sorted((m for m in data.tables["Meetings"] if m["Meeting ID"] != "AGM"
                   and c["fy_start"] <= m["Date"] <= c["fy_end"]), key=lambda m: m["Date"])
    para(f"The Board met {len(held)} time(s) during the financial year, as shown below.")
    doc.table([["Meeting", "Date", "Directors on Board", "Directors present"]] +
              [[str(i), fdate(m["Date"]), str(len(directors_on(data, m["Date"]))),
                str(sum(is_present(x, m["Meeting ID"]) for x in directors_on(data, m["Date"])))] for i, m in enumerate(held, 1)],
              widths=[20, 55, 45, 45])
    chain = ([c["prev_fy_last_bm"]] if c["prev_fy_last_bm"] else []) + [m["Date"] for m in held]
    gaps = [(y - x).days for x, y in zip(chain, chain[1:])]
    if gaps and not p.half_yearly_regime:
        para(f"The maximum interval between two consecutive meetings was {max(gaps)} days, within the limit of 120 days under section 173(1) and Secretarial Standard-1.")
    elif p.half_yearly_regime:
        para("The Company, being eligible, is required to hold at least one meeting in each half of the calendar year, with a gap of not less than ninety days (section 173(5)).")
    if not abridged:
        rows = [["Director", "Meetings entitled", "Attended", "Present at last AGM"]]
        for x in data.tables["Directors"]:
            ent = [m for m in held if x in directors_on(data, m["Date"])]
            last_agm = "-" if not x.get("AGM") else ("Yes" if is_present(x, "AGM") else "No")
            rows.append([x["Name"], str(len(ent)), str(sum(is_present(x, m["Meeting ID"]) for m in ent)), last_agm])
        doc.table(rows, widths=[65, 35, 30, 40])

    sec("Directors and Key Managerial Personnel")
    doc.table([["Name", "DIN", "Designation", "Category"]] +
              [[x["Name"], val(x["DIN"]), val(x["Designation"]), val(x["Category"])] for x in sitting])
    execs = [x for x in sitting if str(x["Category"]).lower() == "executive"]
    inds = [x for x in sitting if str(x["Category"]).lower() == "independent"]
    women = [x for x in sitting if str(x["Gender"]).lower() == "female"]
    para(f"As on the date of this Report, the Board comprises {len(sitting)} directors: {len(execs)} executive, {len(sitting) - len(execs) - len(inds)} "
         f"non-executive non-independent and {len(inds)} independent. There {'is' if len(women) == 1 else 'are'} {len(women)} woman director(s) on the Board.")
    inside = lambda x: x and c["fy_start"] <= x <= c["fy_end"]
    people = data.tables["Directors"] + ([] if abridged else data.tables["KMP"])
    changes = []
    for x in people:
        role = x.get("Designation") or x.get("Role")
        if inside(x["Appointment Date"]):
            changes.append(f"{x['Name']} ({role}) was appointed on {fdate(x['Appointment Date'])}.")
        if inside(x["Cessation Date"]):
            changes.append(f"{x['Name']} ({role}) ceased to hold office on {fdate(x['Cessation Date'])}.")
    para("Changes in directors and key managerial personnel during the year:" if changes else
         "There was no appointment, resignation or cessation of any director or key managerial personnel during the year.")
    doc.bullets(changes)
    if not abridged:
        if data.tables["KMP"]:
            sub("Key Managerial Personnel as on the date of this Report")
            doc.table([["Name", "Role"]] + [[k["Name"], val(k["Role"])] for k in data.tables["KMP"] if not k["Cessation Date"]])
        for x in sitting:
            if str(x["Retires by Rotation at AGM"]).lower() == "yes":
                para(f"In accordance with section 152(6) and the Articles of Association, {x['Name']} (DIN {val(x['DIN'])}) retires by rotation at the ensuing Annual General Meeting and, being eligible, offers himself/herself for re-appointment. The Board recommends the re-appointment.")
            if str(x["Regularise at AGM"]).lower() == "yes":
                para(f"{x['Name']} (DIN {val(x['DIN'])}), appointed as an Additional Director, holds office up to the ensuing Annual General Meeting, and a resolution for appointment is proposed for the approval of members.")
        if p.applies("independent_directors"):
            sub("Declaration by Independent Directors")
            para("The Company has received declarations from all the independent directors under section 149(7) that they meet the criteria of independence in section 149(6), and, for a listed entity, under Regulation 25(8) of SEBI LODR. In the opinion of the Board, the independent directors possess integrity, expertise, experience and proficiency (including those registered in the data bank under section 150 and Rule 6 of the Companies (Appointment and Qualification of Directors) Rules, 2014). They have complied with the Code for Independent Directors in Schedule IV.")
            para(f"A separate meeting of the independent directors was held on {val(d['id_meeting_date'])}, as required by Schedule IV and Regulation 25(3), to review the performance of non-independent directors, the Board as a whole and the Chairperson, and the flow of information.")
            if p.listed:
                sub("Familiarisation programme")
                para(val(d["familiarisation"]))
        sub("Policy on appointment and remuneration of directors")
        if p.applies("nrc"):
            para("The Board, on the recommendation of the Nomination and Remuneration Committee, has framed a policy on the appointment and remuneration of directors, key managerial personnel and senior management under section 178(3), including criteria for determining qualifications, positive attributes and independence. " + val(d["nrc_policy_summary"]) + f" The policy is available at: {val(d['nrc_policy_link'])}.")
        else:
            para("Section 178(1) relating to constitution of the Nomination and Remuneration Committee is not applicable to the Company.")
        if d["remuneration_from_holding"]:
            para("Disclosure under section 197(14): " + str(d["remuneration_from_holding"]))
        else:
            para("The Managing Director and the Whole-time Directors of the Company did not receive any remuneration or commission from the holding or subsidiary company (section 197(14)).")

    sec("Directors' Responsibility Statement")
    para("Pursuant to sections 134(3)(c) and 134(5) of the Act, the Directors, to the best of their knowledge and ability, confirm that:")
    statements = [
        "in the preparation of the annual accounts for the year ended " + end + ", the applicable accounting standards have been followed along with proper explanation relating to material departures;",
        "they have selected such accounting policies and applied them consistently and made judgments and estimates that are reasonable and prudent so as to give a true and fair view of the state of affairs of the Company at the end of the financial year and of the profit or loss of the Company for that period;",
        "they have taken proper and sufficient care for the maintenance of adequate accounting records in accordance with the provisions of the Act for safeguarding the assets of the Company and for preventing and detecting fraud and other irregularities;",
        "they have prepared the annual accounts on a going concern basis;",
    ]
    if p.listed:
        statements.append("they have laid down internal financial controls to be followed by the Company and such internal financial controls are adequate and are operating effectively; and")
    statements.append("they have devised proper systems to ensure compliance with the provisions of all applicable laws and such systems are adequate and operating effectively.")
    doc.numbered(statements)

    # ------------------------------------------------------------------ committees
    if not abridged:
        sec("Committees of the Board")
        if cm:
            for name, rows in cm.items():
                sub(name)
                para(f"Terms of reference are in line with {committee_terms(name)}. The Committee met {val(rows[0]['Meetings Held'])} time(s) during the year.")
                doc.table([["Member", "Role"]] + [[val(r["Member Name"]), val(r["Role"])] for r in rows], widths=[85, 55])
            if p.applies("audit_committee"):
                para("All the recommendations of the Audit Committee were accepted by the Board during the year." if not d["ac_not_accepted"]
                     else "Recommendations of the Audit Committee not accepted by the Board, with reasons: " + str(d["ac_not_accepted"]))
        else:
            para("The Company is not required to constitute any Committee under sections 135, 177 and 178." if not any(
                p.applies(k) for k in ("audit_committee", "nrc", "csr_committee", "src")) else BLANK)
        if p.applies("board_evaluation"):
            sec("Annual Evaluation of the Board, its Committees and Directors")
            para("As required by section 134(3)(p), Rule 8(4) and Schedule IV of the Act (and Regulation 17(10) and 19 of SEBI LODR for a listed entity), the Board carried out an annual evaluation of its own performance, the performance of its committees and that of individual directors, including the Chairperson and the independent directors.")
            para(val(d["evaluation_manner"], "[MANNER OF EVALUATION: criteria, questionnaire, who evaluated whom and the outcome]"))

    # ------------------------------------------------------------------ auditors
    sec("Statutory Auditors and Auditor's Report")
    para(f"{val(c['auditor_name'])} (Firm Registration No. {val(c['auditor_frn'])}) are the Statutory Auditors of the Company."
         + (f" The Board, on the recommendation of the Audit Committee, recommends their {c['auditor_appointment'].lower()}ment for a term of {val(c['auditor_term'])} years, from the conclusion of the ensuing Annual General Meeting. The Company has received their consent and a certificate under sections 139(1) and 141 confirming eligibility."
            if c["auditor_appointment"] in ("Appoint", "Re-appoint") else ""))
    if d["auditor_qualifications"]:
        para(f"Qualification, reservation or adverse remark in the Auditor's Report: {d['auditor_qualifications']}")
        para(f"Board's explanation under section 134(3)(f): {val(d['board_explanation'])}")
    else:
        para("The Auditor's Report on the financial statements does not contain any qualification, reservation, adverse remark or disclaimer, and the notes referred to in the report are self-explanatory.")
    sub("Reporting of frauds by auditors")
    either("frauds_reported", "During the year, the Statutory Auditors have not reported to the Audit Committee or the Board any instance of fraud under section 143(12), committed against the Company by its officers or employees.")

    if not abridged or p.applies("secretarial_audit"):
        sec("Secretarial Audit")
        if p.applies("secretarial_audit"):
            para(f"Pursuant to section 204, the Board appointed {val(c['secretarial_auditor'])}, Practising Company Secretaries, to conduct the secretarial audit for FY {fy}. The Secretarial Audit Report in Form MR-3 is annexed as Annexure C.")
            either("secretarial_qualifications", "The Secretarial Audit Report does not contain any qualification, reservation or adverse remark.", "Remarks in the report and the Board's response: ")
            if p.listed:
                para("The Company has also obtained the Annual Secretarial Compliance Report under Regulation 24A(2) of SEBI LODR, which has been filed with the stock exchange(s).")
        else:
            para("Secretarial audit under section 204 is not applicable to the Company.")
    if not abridged:
        sec("Internal Audit and Cost Records")
        para(f"{val(c['internal_auditor'])} is the Internal Auditor under section 138. The Audit Committee reviews their reports and the action taken." if p.applies("internal_audit")
             else "Internal audit under section 138 is not applicable to the Company.")
        if yes("cost_records_required"):
            para("Maintenance of cost records, as specified by the Central Government under section 148(1), is required and the Company has made and maintained such accounts and records." + (f" {c['cost_auditor']} has been appointed as Cost Auditor under section 148(3); the remuneration is placed before the members for ratification." if c["cost_auditor"] else ""))
        else:
            para("Maintenance of cost records under section 148(1) is not required to be made by the Company, and the cost audit is not applicable.")

        # ---------------------------------------------------------------- controls and risk
        sec("Internal Financial Controls")
        para(val(d["internal_controls"]))
        para("The Statutory Auditors have reported on the adequacy and operating effectiveness of the internal financial controls over financial reporting under section 143(3)(i).")
        sec("Risk Management")
        para(val(d["risk_management"]))
        if d["it_cyber"]:
            sub("Information technology and cyber security")
            para(d["it_cyber"])
        sec("Vigil Mechanism")
        para("The Company has established a vigil mechanism under section 177(9) and Rule 7 of the Companies (Meetings of Board and its Powers) Rules, 2014 for directors and employees to report genuine concerns, with adequate safeguards against victimisation and direct access to the Chairperson of the Audit Committee in appropriate cases. " + val(d["vigil_link"], "[WEB LINK OR DESCRIPTION]")
             if p.applies("vigil") else "Section 177(9) relating to the vigil mechanism is not applicable to the Company.")

    sec("Related Party Transactions")
    rpt = data.tables["RelatedParty"]
    para("All contracts or arrangements with related parties under section 188(1) during the year were in the ordinary course of business and at arm's length. Particulars of such contracts or arrangements are given in Form AOC-2 as Annexure A."
         if rpt else "The Company has not entered into any contract or arrangement with related parties referred to in section 188(1) during the year. A nil Form AOC-2 is annexed as Annexure A.")
    if p.listed or p.applies("audit_committee"):
        para("Related party transactions are placed before the Audit Committee, which grants omnibus approval, where applicable, and the Board. The Policy on Related Party Transactions is available at: " + val(d["rpt_policy_link"]) + ".")

    if not abridged:
        sec("Loans, Guarantees, Investments and Security (section 186)")
        either("loans_guarantees", "During the year, the Company has not given any loan or guarantee, or provided any security, or made any investment covered by section 186 and section 185, other than as disclosed in the financial statements.")
        sec("Deposits")
        either("deposits_accepted", "The Company has not accepted any deposit within the meaning of Chapter V of the Act and the Companies (Acceptance of Deposits) Rules, 2014. No amount of principal or interest was unpaid or unclaimed, there was no default in repayment, and there was no deposit that does not comply with Chapter V.")
        sec("Subsidiaries, Associates and Joint Ventures")
        either("subsidiaries", "The Company does not have any subsidiary, associate or joint venture company.")
        either("subsidiary_changes", "No company became or ceased to be a subsidiary, joint venture or associate during the year.")
        if d["subsidiaries"]:
            para("A statement containing the salient features of the financial statements of the subsidiaries, associates and joint ventures in Form AOC-1 is given as Annexure D, and the report on their performance and financial position and their contribution to the overall performance of the Company is given above.")

        sec("Conservation of Energy, Technology Absorption and Foreign Exchange")
        para("The particulars required by section 134(3)(m) read with Rule 8(3) of the Companies (Accounts) Rules, 2014 are as follows.")
        sub("(A) Conservation of energy")
        para("(i) Steps taken or impact on conservation of energy: " + val(d["energy_conservation"]))
        para("(ii) Steps taken by the Company for utilising alternate sources of energy: [TO BE FILLED, OR NIL]")
        para("(iii) Capital investment on energy conservation equipment: [TO BE FILLED, OR NIL]")
        sub("(B) Technology absorption")
        para("(i) Efforts made towards technology absorption: " + val(d["technology_absorption"]))
        para("(ii) Benefits derived, such as product improvement, cost reduction, product development or import substitution: [TO BE FILLED, OR NIL]")
        para("(iii) Details of technology imported during the last three years (technology imported, year of import, whether fully absorbed, areas where not absorbed): [TO BE FILLED, OR NIL]")
        para("(iv) Expenditure incurred on research and development: " + val(d["rd_expenditure"]))
        sub("(C) Foreign exchange earnings and outgo")
        doc.table([[f"Particulars ({unit})", "Amount"],
                   ["Foreign exchange earned (actual inflows)", inr(float(d["forex_earnings"] or 0))],
                   ["Foreign exchange used (actual outflows)", inr(float(d["forex_outgo"] or 0))]], widths=[100, 50])

    if not abridged or p.applies("csr"):
        sec("Corporate Social Responsibility")
        if p.applies("csr"):
            para(f"The Company meets the criteria in section 135(1) and has constituted a CSR Committee. The CSR Policy has been framed on its recommendation and is available at: {val(d['csr_policy_link'])}. The Annual Report on CSR activities, in the format prescribed by Rule 8 of the Companies (Corporate Social Responsibility Policy) Rules, 2014, is annexed as Annexure B.")
            para(f"The CSR obligation for the year is {money(p.csr_obligation / UNIT_TO_CRORE[data.unit])} against the amount spent of {money(float(d['csr_spent'] or 0))}.")
        else:
            para("The provisions of section 135 are not applicable to the Company for the year, as it does not meet any of the thresholds of net worth of Rs. 500 crore, turnover of Rs. 1,000 crore or net profit of Rs. 5 crore in the immediately preceding financial year.")

    sec("Significant and Material Orders")
    either("significant_orders", "No significant or material order was passed by any regulator, court or tribunal impacting the going concern status and the Company's operations in the future.")

    sec("Prevention of Sexual Harassment of Women at Workplace")
    para(f"The Company has complied with the provisions relating to the constitution of the Internal Committee under the Sexual Harassment of Women at Workplace (Prevention, Prohibition and Redressal) Act, 2013. Internal Committee constituted: {val(d['posh_ic_constituted'])}. The particulars required by Rule 8(5)(x) are:")
    doc.table([["Particulars", "Number"],
               ["Complaints of sexual harassment received during the year", val(d["posh_received"])],
               ["Complaints disposed of during the year", val(d["posh_disposed"])],
               ["Complaints pending for more than ninety days at the end of the year", val(d["posh_pending90"])]], widths=[115, 40])
    if not abridged:
        sec("Compliance with the Maternity Benefit Act, 1961")
        answer = str(d["maternity_compliance"] or "").lower()
        para("The Company has complied with all the provisions of the Maternity Benefit Act, 1961, including the grant of maternity benefit and, where applicable, creche facility." if answer == "yes"
             else "The provisions of the Maternity Benefit Act, 1961 are not applicable to the Company." if answer == "not applicable"
             else "[STATE THE POSITION ON COMPLIANCE WITH THE MATERNITY BENEFIT ACT, 1961]")
        sec("Employees and Gender Composition")
        tot = sum(float(d[k] or 0) for k in ("employees_male", "employees_female", "employees_transgender"))
        doc.table([["Category", "Number of employees at year end"], ["Male", val(d["employees_male"])],
                   ["Female", val(d["employees_female"])], ["Transgender", val(d["employees_transgender"])],
                   ["Total", inr(tot, 0)]], widths=[70, 70])
        sec("Environment, Health and Safety; Insurance")
        para(val(d["ehs"]))
        para(val(d["insurance"]))
        if p.listed:
            sec("Particulars of Employees and Remuneration")
            para("The information required under section 197(12) read with Rule 5(1) of the Companies (Appointment and Remuneration of Managerial Personnel) Rules, 2014 is given in Annexure E. The statement under Rule 5(2) and (3), forming part of this Report, is available for inspection at the registered office during working hours and will be furnished on request to any member.")

        sec("Other Statutory Disclosures")
        para("On the basis of the information furnished by the management, the Directors state that:")
        doc.bullets([
            "(i) There was no application made, and no proceeding pending, under the Insolvency and Bankruptcy Code, 2016 during the year (Rule 8(5)(xi)): " + (str(d["ibc_proceedings"]) if d["ibc_proceedings"] else "None."),
            "(ii) The difference between the valuation at the time of one-time settlement and the valuation at the time of taking a loan from banks or financial institutions (Rule 8(5)(xii)): " + (str(d["ots_valuation"]) if d["ots_valuation"] else "Not applicable, as there was no one-time settlement."),
            "(iii) The financial statements and the Board's Report were not revised under section 131 in the last three years.",
            "(iv) There was no change in the Company's accounting policies other than as disclosed in the notes to the financial statements.",
            "(v) The Company has complied with the applicable Secretarial Standards, SS-1 on Meetings of the Board and SS-2 on General Meetings, issued by the Institute of Company Secretaries of India"
                + ("." if yes("ss_compliance") else ". [CONFIRM]"),
        ])
        if p.listed:
            sec("Corporate Governance")
            para("The Company is committed to good corporate governance. The Report on Corporate Governance, with the certificate of a practising Company Secretary on compliance with the conditions of corporate governance, as required by Regulation 34(3) and Schedule V of SEBI LODR, forms part of this Annual Report. The Business Responsibility and Sustainability Report, where applicable, is also provided.")

    sec("Acknowledgement")
    para("The Directors place on record their sincere appreciation of the continued support and co-operation received from the members, customers, suppliers, bankers, financial institutions, regulators, government authorities and the employees of the Company, whose commitment contributed to the results of the year.")

    signers = [director_by_din(data, c[k]) for k in ("signatory1_din", "signatory2_din")]
    doc.p(f"\nFor and on behalf of the Board of Directors of {c['name']}")
    doc.table([[f"\n\n{val(s and s['Name'])}\n{val(s and s['Designation'])}\nDIN: {val(s and s['DIN'])}" for s in signers]],
              header=False, widths=[82, 82])
    doc.p(f"Place: {val(c['place'])}\nDate: {fdate(approval['Date']) if approval else BLANK}")

    # ------------------------------------------------------------------ annexures
    doc.page_break()
    doc.title("ANNEXURE A - FORM AOC-2")
    doc.p("[Pursuant to clause (h) of sub-section (3) of section 134 of the Act and Rule 8(2) of the Companies (Accounts) Rules, 2014]", align="c")
    doc.p("Form for disclosure of particulars of contracts or arrangements entered into by the Company with related parties referred to in sub-section (1) of section 188, including certain arm's length transactions under the third proviso.", align="j")
    head = ["Related party and relationship", "Nature and duration", f"Value ({unit})", "Salient terms", "Date of approval", "Justification"]

    def rows_for(items):
        return [[f"{val(x['Party'])} - {val(x['Relationship'])}", f"{val(x['Nature'])}; {val(x['Duration'])}",
                 val(x["Value"]), val(x["Terms"]), val(x["Approval Date"]), val(x["Justification"])] for x in items] \
            or [["Nil", "-", "-", "-", "-", "-"]]

    doc.p("1. Details of contracts or arrangements or transactions not at arm's length basis", bold=True)
    doc.table([head] + rows_for([x for x in rpt if str(x["Arms Length"]).lower() == "no"]), size=8.5)
    doc.p("2. Details of material contracts or arrangements or transactions at arm's length basis", bold=True)
    doc.table([head] + rows_for([x for x in rpt if str(x["Arms Length"]).lower() == "yes"
                                 and str(x["Material"]).lower() == "yes"]), size=8.5)
    others = [x for x in rpt if str(x["Arms Length"]).lower() == "yes" and str(x["Material"]).lower() != "yes"]
    if others:
        doc.p("Other arm's length transactions in the ordinary course of business (for information)", bold=True)
        doc.table([head] + rows_for(others), size=8.5)
    doc.sign(["For and on behalf of the Board of Directors", "", "______________________", "Director"], align="r")

    if p.applies("csr"):
        doc.page_break()
        doc.title("ANNEXURE B - ANNUAL REPORT ON CSR ACTIVITIES")
        doc.p("[Pursuant to section 135 of the Act and Rule 8 of the Companies (Corporate Social Responsibility Policy) Rules, 2014]", align="c")
        spent = float(d["csr_spent"] or 0)
        due = p.csr_obligation / UNIT_TO_CRORE[data.unit]
        avg = due / 0.02 if due else 0
        setoff = float(d["csr_set_off"] or 0)
        required = max(due - setoff, 0)
        doc.p("1. Brief outline of the CSR Policy of the Company, including overview of projects or programmes proposed to be undertaken:", bold=True)
        doc.block(val(d["csr_policy_summary"]))
        doc.p("2. Composition of the CSR Committee:", bold=True)
        csr_rows = next((r for n, r in cm.items() if "social" in n.lower() or "csr" in n.lower()), [])
        doc.table([["Name of Director", "Designation / nature of directorship", "Meetings held", "Meetings attended"]] +
                  [[val(r["Member Name"]), val(r["Role"]), val(r["Meetings Held"]), "[TO BE FILLED]"] for r in csr_rows]
                  or [["[TO BE FILLED]", "", "", ""]], widths=[50, 55, 30, 30])
        doc.p("3. Web link where the composition of the CSR Committee, CSR Policy and CSR projects approved by the Board are disclosed on the website:", bold=True)
        doc.block(val(d["csr_policy_link"], "[WEB LINK]"))
        doc.p("4. Executive summary of impact assessment of CSR projects carried out in pursuance of Rule 8(3), if applicable:", bold=True)
        doc.block(val(d["csr_impact_assessment"], "Not applicable. Impact assessment is required only for companies with average CSR obligation of Rs. 10 crore or more in the three preceding years, for projects of Rs. 1 crore or more."))
        doc.p(f"5. Computation of the CSR obligation ({unit})", bold=True)
        doc.table([["Particulars", "Amount"],
                   ["(a) Average net profit of the Company as per section 135(5)", inr(avg) if avg else BLANK],
                   ["(b) Two per cent of average net profit", inr(due) if due else BLANK],
                   ["(c) Surplus arising out of CSR projects or programmes of previous financial years", inr(setoff)],
                   ["(d) Amount required to be set off for the financial year, if any", inr(min(setoff, due))],
                   ["(e) Total CSR obligation for the financial year (b + c - d)", inr(required) if due else BLANK]], widths=[115, 45])
        doc.p(f"6. Amount spent on CSR ({unit})", bold=True)
        doc.table([["Particulars", "Amount"],
                   ["(a) Amount spent on CSR projects (ongoing and other than ongoing)", inr(spent)],
                   ["(b) Amount spent on administrative overheads (not above 5%)", "[TO BE FILLED]"],
                   ["(c) Amount spent on impact assessment, if applicable", "[TO BE FILLED]"],
                   ["(d) Total amount spent for the financial year", inr(spent)],
                   ["(e) Amount unspent: transferred to Unspent CSR Account / Schedule VII fund", inr(max(required - spent, 0)) if due else BLANK],
                   ["(f) Excess amount spent, available for set-off in succeeding years", inr(max(spent - required, 0)) if due else BLANK]], widths=[115, 45])
        doc.p("7. CSR activities undertaken during the year:", bold=True)
        doc.block(val(d["csr_activities"]))
        doc.p("8. Details of unspent CSR amount for the preceding three financial years:", bold=True)
        doc.table([["Financial year", "Amount transferred to Unspent CSR Account", "Amount spent in the reporting year", "Amount remaining to be spent"],
                   ["[TO BE FILLED]", "", "", ""]], widths=[40, 45, 45, 40])
        doc.p("9. Details of capital assets created or acquired through CSR spent in the financial year:", bold=True)
        doc.block(val(d["csr_capital_assets"], "Not applicable. No capital asset was created or acquired through CSR spend."))
        if due and spent < required:
            doc.p("10. Reason for not spending the two per cent, and the treatment of the unspent amount, as required by section 135(5) and (6):", bold=True)
            doc.block(val(d["csr_unspent_reason"]))
        doc.p("The CSR Committee confirms that the implementation and monitoring of CSR activities are in compliance with the CSR objectives and the Policy of the Company.")
        doc.sign(["Chief Executive Officer / Managing Director / Director: ______________", "Chairperson, CSR Committee: ______________"])

    if p.applies("secretarial_audit"):
        doc.page_break()
        doc.title("ANNEXURE C - SECRETARIAL AUDIT REPORT (Form MR-3)")
        doc.p("[ATTACH the signed report received from the Secretarial Auditor. This program does not draft an auditor's report.]")

    if not abridged and d["subsidiaries"]:
        doc.page_break()
        doc.title("ANNEXURE D - FORM AOC-1 (SUBSIDIARIES, ASSOCIATES AND JOINT VENTURES)")
        doc.p(str(d["subsidiaries"]), align="j")
        doc.p("[ATTACH Form AOC-1 with the salient features of the financial statements: share capital, reserves, total assets and liabilities, investments, turnover, profit before and after taxation, proposed dividend and percentage of shareholding.]")

    if not abridged and p.listed:
        doc.page_break()
        doc.title("ANNEXURE E - PARTICULARS OF EMPLOYEES (Section 197(12) and Rule 5(1))")
        doc.p("(i) Ratio of the remuneration of each director to the median remuneration of employees, and percentage increase in remuneration of each director, CFO, CEO, Company Secretary or Manager, in the financial year:", align="j")
        people = [(x["Name"], x["Designation"]) for x in data.tables["Directors"] if str(x["Category"]).lower() != "independent"] + \
                 [(k["Name"], k["Role"]) for k in data.tables["KMP"] if not k["Cessation Date"]]
        doc.table([["Name", "Designation", "Ratio to median remuneration", "% increase in remuneration"]] +
                  [[n, val(r), "[TO BE FILLED]", "[TO BE FILLED]"] for n, r in people], widths=[50, 55, 40, 40])
        doc.p("Independent directors receive only sitting fees, which are not treated as remuneration for this purpose. [CONFIRM]", italic=True, size=9)
        doc.p("(ii) to (xii) Percentage increase in the median remuneration of employees, number of permanent employees, average percentage increase in salaries of employees other than managerial personnel, and the affirmation that the remuneration is as per the remuneration policy:", align="j")
        doc.block(val(d["rule5_note"], "[TO BE FILLED]") + "\n\n" + val(d["remuneration_details"], "[TO BE FILLED]"))
        doc.p("It is hereby affirmed that the remuneration paid is as per the Nomination and Remuneration Policy of the Company. [CONFIRM]")

    return [doc.save(root / "07_Boards_Report" / f"Boards_Report_FY_{fy}.docx")]



# ============================================================================
# 9. CHECKLIST
# ============================================================================
def build_items(data, p, issues):
    """Each item: area, requirement, reference, due date, document/evidence."""
    c, dd = data.company, due_dates(data, p)
    items = []

    def add(area, requirement, ref, due=None, evidence="", applies=True):
        if applies:
            items.append([area, requirement, ref, due, evidence])

    for mid, folder in FOLDERS.items():
        m = meeting(data, mid)
        if not m:
            continue
        for what, ref, file in [("Notice and agenda issued (7 days)", "s.173(3), SS-1", "1_Notice.docx"),
                                ("Attendance register signed", "SS-1", "3_Attendance_Register.docx"),
                                ("Draft minutes circulated (15 days) and entered (30 days)", "s.118, SS-1", "4_Draft_Minutes.docx")]:
            add(f"Board Meeting {mid}", f"{what} - meeting on {fdate(m['Date'])}", ref, None, f"{folder}/{file}")
    add("Board Meeting BM1", "MBP-1 and DIR-8 obtained from every director", "s.184(1), s.164(2)", None, "Signed forms")
    add("Accounts", "Financial statements approved by Board and signed", "s.134(1)", None, FOLDERS["BM-APPROVAL"])
    add("Accounts", "Statutory Auditor's Report received", "s.143", None, "Signed report")
    add("Accounts", "Cash Flow Statement prepared", "s.2(40)", None, "Financial statements", p.applies("cash_flow"))
    add("Accounts", "CARO, 2020 annexure obtained", "s.143(11)", None, "Auditor's Report", p.applies("caro"))
    add("Accounts", "Board's Report approved and signed", "s.134(3), (6)", None, "07_Boards_Report")
    add("Accounts", "AOC-1 for subsidiaries / associates / JVs", "s.129(3)", None, "Form AOC-1",
        bool(data.disclosures["subsidiaries"]))
    add("Board's Report", "Secretarial Audit Report (MR-3) annexed", "s.204", None, "Form MR-3", p.applies("secretarial_audit"))
    add("Board's Report", "CSR annual report annexed", "s.135, CSR Rules", None, "Annexure B", p.applies("csr"))
    add("Board's Report", "Form AOC-2 annexed", "s.134(3)(h)", None, "Annexure A")
    add("Board's Report", "MGT-14 for approval of accounts and Board's Report (private companies exempt)",
        "s.117(3), s.179(3)(g)", dd["mgt14_approval"], "Form MGT-14", p.public)
    add("Board Meeting BM1", "MGT-14 for appointment of internal / secretarial auditor", "s.179(3), Rule 8",
        (meeting(data, "BM1")["Date"] + timedelta(30)) if meeting(data, "BM1") else None, "Form MGT-14",
        p.public and (p.applies("internal_audit") or p.applies("secretarial_audit")))
    if not p.opc:
        add("AGM", "Notice sent with 21 clear days to members, directors, auditors", "s.101", dd["agm_notice_latest"], "06_Annual_General_Meeting")
        add("AGM", "AGM held within statutory time", "s.96", dd["agm_last_date"], "Draft AGM minutes")
        add("AGM", "Proxy forms received 48 hours before meeting", "s.105", None, "MGT-11")
        add("AGM", "Minutes entered and signed within 30 days", "s.118, SS-2", None, "4_Draft_AGM_Minutes.docx")
        add("AGM", "Remote e-voting and scrutinizer's report", "s.108", None, "Scrutinizer report", p.applies("evoting"))
        add("AGM", "Report on AGM in Form MGT-15", "s.121", dd["mgt15"], "Form MGT-15", p.listed)
        add("AGM", "Voting results to stock exchange within 2 working days", "LODR Reg. 44(3)", None, "Exchange filing", p.listed)
    add("ROC Filing", "Financial statements in AOC-4" + (" XBRL" if p.applies("xbrl") else ""), "s.137", dd["aoc4"], "AOC-4 with extracts of Board's and Auditor's reports")
    add("ROC Filing", "CSR-2 (confirm current MCA due date)", "Rule 12(1B)", None, "Form CSR-2", p.applies("csr"))
    add("ROC Filing", f"Annual return in {p.annual_return_form}", "s.92(4)", dd["annual_return"], p.annual_return_form)
    add("ROC Filing", "MGT-8 certificate from a practising Company Secretary", "s.92(2)", dd["annual_return"], "Form MGT-8", p.applies("mgt8"))
    add("ROC Filing", "ADT-1 for auditor appointment", "s.139(1)", dd["adt1"], "Form ADT-1",
        c["auditor_appointment"] in ("Appoint", "Re-appoint"))
    add("Other Returns", "DPT-3 return of deposits / outstanding loans", "Rule 16", dd["dpt3"], "Form DPT-3")
    add("Other Returns", "MSME-1 half-yearly (30 April and 31 October), where dues exceed 45 days", "s.405", None, "Form MSME-1")
    add("Other Returns", "DIR-3 KYC: once every three financial years, by 30 June", "Rule 12A", None, "Each director's KYC cycle")
    add("Other Returns", "PAS-6 half-yearly reconciliation of share capital", "Rule 9A/9B", None, "Form PAS-6", p.applies("pas6"))
    add("Registers", "Statutory registers updated (members, directors, charges, contracts)", "s.88, 170, 85, 189", None, "Registers")
    for key in ("secretarial_audit", "internal_audit", "audit_committee", "nrc", "csr_committee", "src",
                "independent_directors", "woman_director", "kmp", "company_secretary", "vigil", "rotation"):
        r = p.rules[key]
        add("Governance", f"{r.name} in place", r.reference, None, r.reason, r.applies)
    if p.listed:
        for text, ref in [("Annual report to stock exchange and on website", "LODR Reg. 34"),
                          ("Secretarial Compliance Report", "LODR Reg. 24A"),
                          ("Corporate Governance Report and MD&A", "LODR Reg. 34, Sch. V"),
                          ("Record date / book closure intimation", "LODR Reg. 42")]:
            add("SEBI LODR", text, ref, None, "Exchange filing")
    return items, dd


def generate_checklist(data, p, issues, root, today=None):
    today = today or date.today()
    out = root / "08_Checklist"
    out.mkdir(parents=True, exist_ok=True)
    c = data.company
    items, dd = build_items(data, p, issues)
    ext = dd["extension"]
    note = ""
    if ext:
        note = (f"Relaxation: AOC-4 up to {fdate(ext['AOC-4'])} and annual return up to {fdate(ext['ANNUAL_RETURN'])} "
                f"without additional fee ({ext['ref']}). The AGM date is not extended.")

    wb = Workbook()
    thin = Side(style="thin", color="BFBFBF")

    def sheet(ws, header, rows, widths):
        ws.append(header)
        for r in rows:
            ws.append(r)
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
                if isinstance(cell.value, date):
                    cell.number_format = "DD-MM-YYYY"
                # text typed in the tracker must never run as an Excel formula
                if cell.data_type == "f" and not str(cell.value).startswith("=COUNTIF"):
                    cell.data_type = "s"
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        for i, w in enumerate(widths):
            ws.column_dimensions[ws.cell(1, i + 1).column_letter].width = w
        ws.freeze_panes = "A2"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True
        ws.print_title_rows = "1:1"

    summary = wb.active
    summary.title = "Summary"
    n = len(items) + 1
    rows = [["Company", c["name"]], ["CIN", c["cin"]], ["Financial year", fy_label(c)],
            ["Categories", ", ".join(p.categories)], ["Annual return form", p.annual_return_form],
            ["Board's Report format", "Abridged (Rule 8A)" if p.abridged_report else "Full (Rule 8)"],
            ["Minimum Board meetings", p.min_meetings],
            ["Non-compliances found", sum(i.severity == "NON-COMPLIANCE" for i in issues)],
            ["Points for review", sum(i.severity == "REVIEW" for i in issues)],
            ["Checklist items", len(items)],
            ["Items completed", f'=COUNTIF(Checklist!G2:G{n},"Done")'],
            ["Items pending", f'=COUNTIF(Checklist!G2:G{n},"Pending")'],
            ["Law considered as on", R.LAW_AS_ON], ["Note", note or "No filing relaxation recorded for this year."]]
    sheet(summary, ["Particulars", "Details"], rows, [28, 90])

    ws = wb.create_sheet("Checklist")
    sheet(ws, ["No.", "Area", "Requirement", "Reference", "Statutory Due Date", "Document / Evidence",
               "Status", "Responsible", "Date Completed", "Remarks"],
          [[i, *row, "Pending", "", "", ""] for i, row in enumerate(items, 1)],
          [6, 22, 60, 22, 16, 42, 12, 16, 16, 24])
    dv = DataValidation(type="list", formula1='"Pending,Done,Not Applicable"')
    ws.add_data_validation(dv)
    dv.add(f"G2:G{n}")
    for value, colour in (("Done", "C6EFCE"), ("Pending", "FFEB9C")):
        ws.conditional_formatting.add(f"G2:G{n}", CellIsRule(operator="equal", formula=[f'"{value}"'],
                                                             fill=PatternFill("solid", bgColor=colour)))
    ws.auto_filter.ref = f"A1:J{n}"

    sheet(wb.create_sheet("Applicability"), ["Provision", "Reference", "Applicable?", "Reason"],
          [[r.name, r.reference, "Yes" if r.applies else "No", r.reason] for r in p.rules.values()], [42, 28, 12, 80])
    sheet(wb.create_sheet("Exceptions"), ["Severity", "Area", "Observation"],
          [[i.severity, i.area, i.message] for i in issues] or [["-", "-", "No exception found by the program"]],
          [20, 20, 110])
    xlsx = out / "Compliance_Checklist.xlsx"
    wb.save(xlsx)

    doc = Doc(c, landscape=True)
    doc.letterhead()
    doc.title(f"COMPLIANCE CHECKLIST AND APPLICABILITY REPORT - FY {fy_label(c)}")
    doc.p(f"Generated on {fdate(today)}. Law considered as on {fdate(R.LAW_AS_ON)}.")
    doc.p("Classification: " + ", ".join(p.categories))
    if note:
        doc.p(note, bold=True)
    doc.h("A. Exceptions", 2)
    doc.table([["Severity", "Area", "Observation"]] +
              ([[i.severity, i.area, i.message] for i in issues] or [["-", "-", "None found"]]), widths=[35, 35, 180])
    doc.h("B. Applicability Matrix", 2)
    doc.table([["Provision", "Reference", "Applicable", "Reason"]] +
              [[r.name, r.reference, "Yes" if r.applies else "No", r.reason] for r in p.rules.values()],
              widths=[65, 45, 20, 120])
    doc.h("C. Checklist", 2)
    doc.table([["No.", "Area", "Requirement", "Reference", "Due date", "Done"]] +
              [[str(i), a, r, ref, fdate(due) if due else "-", "\u2610"]
               for i, (a, r, ref, due, _) in enumerate(items, 1)], widths=[12, 38, 110, 42, 32, 14], size=8.5)
    doc.sign(["Prepared by: ______________      Reviewed by: ______________      Date: ______________"])
    return [xlsx, doc.save(out / "Compliance_Checklist.docx")]


# ============================================================================
# 10. COMPLIANCE TRACKER (generated from the uploaded data)
# ============================================================================
def filing_rows(data, p):
    """(form, purpose, statutory due date, relaxed due date) for this company."""
    c, dd = data.company, due_dates(data, p)
    ext = dd["extension"] or {}
    approval, bm1 = meeting(data, "BM-APPROVAL"), meeting(data, "BM1")
    rows = [("DPT-3", "Return of deposits / outstanding loans", dd["dpt3"], None)]
    if p.public and bm1 and (p.applies("internal_audit") or p.applies("secretarial_audit")):
        rows.append(("MGT-14", "Appointment of internal / secretarial auditor", bm1["Date"] + timedelta(30), None))
    if p.public and approval:
        rows.append(("MGT-14", "Approval of accounts and Board's Report", dd["mgt14_approval"], None))
    if c["auditor_appointment"] in ("Appoint", "Re-appoint") and dd["adt1"]:
        rows.append(("ADT-1", "Appointment of statutory auditor", dd["adt1"], None))
    if dd["mgt15"]:
        rows.append(("MGT-15", "Report on Annual General Meeting", dd["mgt15"], None))
    rows.append(("AOC-4" + (" XBRL" if p.applies("xbrl") else ""), "Financial statements", dd["aoc4"], ext.get("AOC-4")))
    rows.append((p.annual_return_form, "Annual return", dd["annual_return"], ext.get("ANNUAL_RETURN")))
    return sorted(rows, key=lambda r: r[2])


def generate_tracker(data, p, root, files):
    wb = Workbook()
    thin = Side(style="thin", color="BFBFBF")

    def sheet(ws, header, rows, widths, formula_columns=()):
        ws.append(header)
        for row in rows:
            ws.append(row)
        for row in ws.iter_rows():
            for cell in row:
                cell.alignment = Alignment(wrap_text=True, vertical="top")
                cell.border = Border(left=thin, right=thin, top=thin, bottom=thin)
                if isinstance(cell.value, date):
                    cell.number_format = "DD-MM-YYYY"
                # text typed in the data file must never run as an Excel formula
                if cell.data_type == "f" and cell.column_letter not in formula_columns:
                    cell.data_type = "s"
        for cell in ws[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="1F4E78")
        for i, width in enumerate(widths, 1):
            ws.column_dimensions[ws.cell(1, i).column_letter].width = width
        ws.freeze_panes = "B2"
        ws.page_setup.orientation = "landscape"
        ws.page_setup.fitToHeight = 0
        ws.sheet_properties.pageSetUpPr.fitToPage = True

    def colour(ws, ref):
        for word, shade in (("Overdue", "FFC7CE"), ("Filed late", "FCE4D6"), ("Due soon", "FFEB9C"),
                            ("Filed", "C6EFCE")):
            ws.conditional_formatting.add(ref, CellIsRule(operator="equal", formula=[f'"{word}"'],
                                                          fill=PatternFill("solid", bgColor=shade)))

    # ---- ROC filings: user enters filing date and SRN; the rest updates itself
    ws = wb.active
    ws.title = "Filing Tracker"
    rows = []
    for n, (form, purpose, due, relaxed) in enumerate(filing_rows(data, p), 2):
        last = f'IF(D{n}="",C{n},D{n})'
        rows.append([form, purpose, due, relaxed, None, None,
                     f'=IF(E{n}<>"","-",{last}-TODAY())',
                     f'=IF(E{n}<>"",IF(E{n}>{last},"Filed late","Filed"),IF(TODAY()>{last},"Overdue",'
                     f'IF({last}-TODAY()<=15,"Due soon","Upcoming")))', None])
    sheet(ws, ["Form", "Purpose", "Statutory Due Date", "Relaxed Date (no extra fee)", "Date Filed",
               "SRN", "Days Left", "Status", "Remarks"], rows,
          [16, 46, 18, 22, 14, 16, 11, 13, 30], formula_columns=("G", "H"))
    for n in range(2, len(rows) + 2):
        ws[f"E{n}"].number_format = "DD-MM-YYYY"
        ws[f"G{n}"].number_format = "0"
    colour(ws, f"H2:H{len(rows) + 1}")

    # ---- meetings
    ws = wb.create_sheet("Meeting Tracker")
    held = sorted(data.tables["Meetings"], key=lambda m: m["Date"])
    rows, last_board = [], data.company["prev_fy_last_bm"]
    for m in held:
        mid, on = m["Meeting ID"], m["Date"]
        board_meeting = mid != "AGM"
        sitting = directors_on(data, on)
        present = sum(is_present(d, mid) for d in sitting) if board_meeting else m.get("Members Present")
        rows.append([mid, on, m["Notice Date"], (on - last_board).days if board_meeting and last_board else None,
                     present, board_quorum(len(sitting)) if board_meeting else agm_quorum(data, p),
                     on + timedelta(15) if board_meeting else None, on + timedelta(30), None, None])
        if board_meeting:
            last_board = on
    sheet(ws, ["Meeting", "Meeting Date", "Notice Date", "Days since last Board Meeting", "Present",
               "Quorum Needed", "Draft Minutes Circulate By", "Minutes Enter By", "Minutes Signed On",
               "Remarks"], rows, [16, 15, 15, 18, 10, 12, 18, 16, 18, 28])
    for n in range(2, len(rows) + 2):
        ws[f"I{n}"].number_format = "DD-MM-YYYY"

    # ---- attendance
    ids = [m["Meeting ID"] for m in held]
    sheet(wb.create_sheet("Director Attendance"), ["Director", "DIN", *ids],
          [[d["Name"], str(d["DIN"] or ""), *[d.get(i) if d in directors_on(data, m["Date"]) else "-"
                                             for i, m in zip(ids, held)]] for d in data.tables["Directors"]],
          [30, 14, *[14] * len(ids)])

    # ---- every document produced, with a link and a review status
    ws = wb.create_sheet("Document Register")
    names = [f.relative_to(root) for f in files]
    sheet(ws, ["No.", "Folder", "Document", "Status", "Reviewed By", "Signed On"],
          [[i, str(f.parent), f.name, "Draft", None, None] for i, f in enumerate(names, 1)],
          [6, 38, 52, 12, 20, 14])
    for n, f in enumerate(names, 2):
        ws[f"C{n}"].hyperlink = "../" + f.as_posix()
        ws[f"C{n}"].font = Font(color="0563C1", underline="single")
    dv = DataValidation(type="list", formula1='"Draft,Reviewed,Signed,Not Required"')
    ws.add_data_validation(dv)
    dv.add(f"D2:D{len(names) + 1}")

    out = root / "09_Compliance_Tracker"
    out.mkdir(parents=True, exist_ok=True)
    wb.save(out / "Compliance_Tracker.xlsx")
    return [out / "Compliance_Tracker.xlsx"]


# ============================================================================
# 11. MAIN PROGRAM
# ============================================================================

def run(tracker_path, out_dir="output"):
    data = read_tracker(tracker_path)
    profile = classify(data)
    issues = validate(data, profile)
    safe = re.sub(r"[^A-Za-z0-9]+", "_", data.company["name"]).strip("_")
    base = Path(out_dir) / f"{safe}_FY_{fy_label(data.company)}"
    root, n = base, 1
    while root.exists():          # never overwrite documents you may have edited
        n += 1
        root = base.with_name(f"{base.name}_v{n}")
    files = []
    files += generate_board(data, profile, root)
    files += generate_agm(data, profile, root)
    files += generate_report(data, profile, root)
    files += generate_checklist(data, profile, issues, root)
    files += generate_tracker(data, profile, root, files)
    return data, profile, issues, root, files


def process(path):
    """Generate everything for one data file. Returns (message, output folder, profile)."""
    try:
        path = Path(path)
        _, profile, issues, root, files = run(str(path), path.resolve().parent / "output")
    except TrackerError as exc:
        return f"Please correct the data file: {exc}", None, None
    except PermissionError:
        return "A file is locked. Close it in Excel / Word (or wait for OneDrive to sync) and try again.", None, None
    except Exception as exc:                      # keep the message readable
        return f"Could not finish: {type(exc).__name__}: {exc}", None, None
    lines = ["Classification : " + ", ".join(profile.categories),
             "Annual return  : " + profile.annual_return_form,
             "Board's Report : " + ("Abridged (Rule 8A)" if profile.abridged_report else "Full (Rule 8)"),
             f"Documents      : {len(files)} files",
             f"Saved in       : {root}",
             f"Exceptions     : {len(issues)}"]
    lines += [f"  [{i.severity}] {i.area}: {i.message}" for i in issues]
    return "\n".join(lines), root, profile


def company_status(p):
    """[(question, answer, reason)] shown on screen after upload."""
    kind = "One Person Company" if p.opc else "Public Company" if p.public else "Private Company"
    deemed = any(c.startswith("Deemed Public") for c in p.categories)
    return [
        ("Small company?", "YES" if p.small else "NO", p.rules["small"].reason),
        ("Public or private?", kind,
         "Private subsidiary of a public company, so treated as public" if deemed
         else "As per Company Type in the data"),
        ("Listed?", "LISTED" if p.listed else "UNLISTED",
         "Equity shares are listed" if p.listed else "No listed equity shares in the data (Rule 2A)"),
    ]


def open_folder(folder):
    if sys.platform.startswith("win"):
        os.startfile(folder)
    else:
        subprocess.run(["open" if sys.platform == "darwin" else "xdg-open", str(folder)], check=False)


def build_window():
    import tkinter as tk
    from tkinter import filedialog, messagebox, scrolledtext

    win = tk.Tk()
    win.title("Annual Compliance Document Generator - Companies Act, 2013")
    win.geometry("860x600")
    state = {"folder": None}

    def say(text):
        box.configure(state="normal")
        box.delete("1.0", "end")
        box.insert("end", text)
        box.configure(state="disabled")

    def save_format():
        target = filedialog.asksaveasfilename(initialfile="company_data.xlsx", defaultextension=".xlsx",
                                              filetypes=[("Excel", "*.xlsx")])
        if not target:
            return
        try:
            create_template(target)
        except PermissionError:
            messagebox.showerror("File locked", "Close the file in Excel and try again.")
            return
        say(f"Saved: {target}\n\nFill it in, save, close Excel, then click Upload.")

    def show_status(profile):
        for widget in panel.winfo_children():
            widget.destroy()
        if not profile:
            panel.pack_forget()
            return
        for r, (question, answer, reason) in enumerate(company_status(profile)):
            tk.Label(panel, text=question, anchor="w").grid(row=r, column=0, sticky="nw", padx=6, pady=3)
            tk.Label(panel, text=answer, anchor="w", fg="#1F4E78",
                     font=("Segoe UI", 11, "bold")).grid(row=r, column=1, sticky="nw", padx=6, pady=3)
            tk.Label(panel, text=reason, anchor="w", justify="left",
                     wraplength=420).grid(row=r, column=2, sticky="nw", padx=6, pady=3)
        panel.pack(fill="x", padx=14, pady=(0, 8), before=box)

    def upload():
        chosen = filedialog.askopenfilename(title="Select your data file",
                                            filetypes=[("Excel", "*.xlsx *.xlsm")])
        if not chosen:
            return
        show_status(None)               # clear the previous company's result
        say("Preparing documents, please wait...")
        win.update()
        message, folder, profile = process(chosen)
        show_status(profile)
        say(message)
        state["folder"] = folder
        open_button.configure(state="normal" if folder else "disabled")

    tk.Label(win, text="Annual Return Documentation", font=("Segoe UI", 16, "bold")).pack(pady=(14, 4))
    tk.Label(win, text="Step 1: get the data format and fill it.   Step 2: upload it.").pack()

    tk.Button(win, text="Blank data format", command=save_format).pack(pady=8)

    tk.Button(win, text="Upload data and prepare documents", command=upload, bg="#1F4E78", fg="white",
              font=("Segoe UI", 12, "bold"), padx=16, pady=6).pack(pady=8)
    panel = tk.LabelFrame(win, text="Company classification")
    box = scrolledtext.ScrolledText(win, height=10, wrap="word", font=("Consolas", 10))
    box.pack(fill="both", expand=True, padx=14)
    open_button = tk.Button(win, text="Open output folder", state="disabled",
                            command=lambda: open_folder(state["folder"]))
    open_button.pack(pady=8)
    say("Waiting for your data file.")
    return win


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args:                                   # python annual_compliance.py data.xlsx
        print(process(args[0])[0])
        return
    try:
        build_window().mainloop()
    except Exception as exc:                   # no display or Tk not installed
        print(f"Cannot open the window ({exc}).")
        print("Run instead:  python annual_compliance.py your_data.xlsx")


if __name__ == "__main__":
    main()
