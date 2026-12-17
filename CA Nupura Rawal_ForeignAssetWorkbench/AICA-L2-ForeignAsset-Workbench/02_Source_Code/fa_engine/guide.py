"""Fixed, plain-language text shown on screen. No AI is involved."""

DOCUMENTS = [
    # key, document, attach when, goes to, period needed, formats
    ("bank", "Foreign BANK statement (savings, current, fixed deposit)", "Client has any foreign bank or deposit account",
     "Table A1, FSI (interest)", "1-4-2025 to 31-3-2026 and 1-1-2025 to 31-12-2025, i.e. Jan 2025 - Mar 2026, with opening balance", "CSV, XLSX, PDF"),
    ("broker", "BROKER / custodian statement, including RSU vest and ESPP purchase reports", "Shares, stock grants, ETF held through a broker",
     "Table A2 and A3, FSI (dividend)", "Jan 2025 - Mar 2026, plus every earlier lot still held", "CSV, XLSX, PDF"),
    ("fund", "MUTUAL FUND / ETF folio statement", "Units held directly with a fund house (no broker)",
     "Table A3", "Jan 2025 - Mar 2026, plus original purchase dates and cost", "CSV, XLSX, PDF"),
    ("property", "PROPERTY rent / expense statement (bank or letting agent)", "Client owns a house or land outside India",
     "Table C, house property, FSI, TR", "Jan 2025 - Mar 2026", "CSV, XLSX, PDF"),
    ("prior", "PREVIOUS YEARS' ITR JSON (Winman-generated or downloaded from the portal)", "Always, if a return was filed earlier",
     "Previous-year check", "AY 2025-26, and older years if available", "JSON"),
    ("manual", "Keep on file (the app does not read these): sale deed, loan certificate, foreign tax certificate or return, Form 16",
     "Property, foreign tax credit, salary", "Table C entries, Form 67, average rate", "FY 2025-26", "Your records"),
]

BMA_INTRO = """The **Black Money (Undisclosed Foreign Income and Assets) and Imposition of Tax Act, 2015** is a separate law from
the Income-tax Act. In simple words: **if you are resident and ordinarily resident in India, you must tell the Department about
everything you own outside India, every year, in Schedule FA, even if it earned nothing.**"""

BMA_TABLE = [
    ("Who is affected?", "Resident and ordinarily resident persons. A non-resident or RNOR does not fill Schedule FA."),
    ("What must be reported?", "Foreign bank and custodial accounts, shares, funds, insurance, property and other assets held at any time in the calendar year."),
    ("Penalty if not reported or wrongly reported (ss.42, 43)", "Rs 10,00,000 for each assessment year, even if the income was taxed in India."),
    ("The Rs 20 lakh relief (from 1-10-2024)", "No s.42/43 penalty if foreign assets OTHER THAN immovable property do not exceed Rs 20 lakh in total."),
    ("Is property covered by the relief?", "No. A foreign house or land gets no relief, however small its value."),
    ("Does the relief remove the reporting duty?", "No. You must still report, and foreign income is still taxable."),
    ("If income or an asset is never disclosed (ss.3, 41)", "Tax at 30% of the undisclosed amount, plus penalty of three times that tax."),
    ("Prosecution (ss.49, 50)", "Rigorous imprisonment of 6 months to 7 years and fine. The same Rs 20 lakh carve-out applies (Finance Act, 2026)."),
    ("What can be done if something was missed?", "Revised or belated return within time; for earlier years, check FAST-DS 2026 eligibility (closes 31-12-2026)."),
]
