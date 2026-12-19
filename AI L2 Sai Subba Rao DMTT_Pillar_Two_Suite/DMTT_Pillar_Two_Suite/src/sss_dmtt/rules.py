"""All Kuwait DMTT / Pillar Two rates and positions live in this one file.

Kuwait-specific positions are marked VERIFY: confirm against Decree-Law No. 157
of 2024 and its Executive Regulations before relying on them.
"""
FIRM_NAME = "Tax Tek Pvt Limited"
APP_NAME = "DMTT Pillar Two Suite"
LAW_REF = "Decree-Law No. 157 of 2024 (Kuwait DMTT)"
DISCLAIMER = ("Indicative analysis only. This is not a tax return, tax advice or a legal opinion. "
              "Kuwait-specific positions must be verified against the Decree-Law and Executive "
              "Regulations before any filing or decision.")

MIN_RATE = 0.15
DEFAULT_FX_EUR_PER_KWD = 2.90
SCOPE_THRESHOLD_EUR = 750_000_000          # consolidated revenue, 2 of 4 preceding years
DE_MINIMIS_REVENUE_EUR = 10_000_000
DE_MINIMIS_INCOME_EUR = 1_000_000
PENALTY_THRESHOLD_EUR = 50_000             # fines & penalties added back only if >= this
JV_MIN_OWNERSHIP = 50.0                    # Art. 6.4 (JV: at least 50%)  VERIFY
MOCE_MAX_OWNERSHIP = 30.0                  # Art. 5.6 (minority-owned: at most 30%)  VERIFY

# SBIE transition rates (Art. 9.2): year -> (payroll rate, tangible asset rate)
SBIE_RATES = {
    2023: (0.100, 0.080), 2024: (0.098, 0.078), 2025: (0.096, 0.076),
    2026: (0.094, 0.074), 2027: (0.092, 0.072), 2028: (0.090, 0.070),
    2029: (0.082, 0.066), 2030: (0.074, 0.062), 2031: (0.066, 0.058),
    2032: (0.058, 0.054),
}
SBIE_AFTER = (0.050, 0.050)

# Transitional CbCR safe harbour simplified ETR test
SAFE_HARBOUR_ETR = {2023: 0.15, 2024: 0.15, 2025: 0.16, 2026: 0.17}


def sbie_rates(year: int):
    if year > 2032:
        return SBIE_AFTER
    return SBIE_RATES.get(year, SBIE_RATES[2023])


def safe_harbour_etr(year: int):
    return SAFE_HARBOUR_ETR.get(year, 0.17)


# Kuwait positions (VERIFY against the Decree-Law and Executive Regulations)
KUWAIT_NO_COVERED_TAXES = True
ZAKAT_RATE = 0.01
NLST_RATE = 0.025
# Covered Tax codes -> covered by default?  KFAS never covered.
COVERED_TAX_CODES = {"CURRENT": True, "DEFERRED": True, "WHT": True,
                     "ZAKAT": False, "NLST": False, "KFAS": False}
SENSITIVITY_CODES = ("ZAKAT", "NLST")      # follow the sensitivity setting (off by default)

ADJ_CODES = {
    "NTE": ("Net Taxes Expense", "Art. 3.2.1(a)"),
    "EXD": ("Excluded Dividends", "Art. 3.2.1(b)"),
    "EEG": ("Excluded Equity Gain or Loss", "Art. 3.2.1(c)"),
    "REV": ("Included Revaluation Method Gain or Loss", "Art. 3.2.1(d)"),
    "PDE": ("Policy Disallowed Expenses (fines & penalties)", "Art. 3.2.1(e)"),
    "AFX": ("Asymmetric Foreign Currency Gains or Losses", "Art. 3.2.1(f)"),
    "PPE": ("Prior Period Errors & Changes in Accounting Principles", "Art. 3.2.1(g)"),
    "APE": ("Accrued Pension Expense", "Art. 3.2.1(h)"),
    "SBC": ("Stock-based Compensation (election)", "Art. 3.2.2"),
    "IFA": ("Intragroup Financing Arrangement", "Art. 3.2.7"),
}

FS_CATEGORIES = ["Revenue", "Other Income", "Finance Income", "Cost of Sales", "Operating Expense",
                 "Finance Cost", "Tax Expense", "Asset", "Liability", "Equity"]
PL_CATEGORIES = FS_CATEGORIES[:7]
REVENUE_CATEGORIES = ["Revenue", "Other Income", "Finance Income"]
CLASSIFICATIONS = ["Ultimate Parent Entity", "Constituent Entity", "Joint Venture",
                   "Minority-Owned Constituent Entity"]
# the loader also accepts the shorter label used in the prompt
CLASS_ALIASES = {"minority-owned ce": "Minority-Owned Constituent Entity",
                 "minority-owned constituent entity": "Minority-Owned Constituent Entity",
                 "ultimate parent entity": "Ultimate Parent Entity", "upe": "Ultimate Parent Entity",
                 "constituent entity": "Constituent Entity", "ce": "Constituent Entity",
                 "joint venture": "Joint Venture", "jv": "Joint Venture"}

PROFILE_FIELDS = ["Entity Name", "Legal Form", "Commercial Registration No.", "Tax Identification No.",
                  "Entity Classification", "Immediate Parent", "UPE Ownership %", "Jurisdiction",
                  "Registered Address", "Functional Currency", "Accounting Framework",
                  "Fiscal Year Start", "Fiscal Year End", "Principal Activity", "Number of Employees",
                  "Listed", "Zakat / NLST Status"]
MANDATORY_FIELDS = ["Entity Name", "Legal Form", "Commercial Registration No.", "Tax Identification No.",
                    "Entity Classification", "Immediate Parent", "UPE Ownership %", "Jurisdiction",
                    "Functional Currency", "Accounting Framework", "Fiscal Year Start", "Fiscal Year End"]
TB_COLUMNS = ["Account Code", "Account Name", "FS Category", "IFRS Reference", "Debit (KWD)",
              "Credit (KWD)", "GloBE Adj Code", "GloBE Adj %", "Covered Tax", "Counterparty", "Notes"]

COMPLIANCE_CALENDAR = [
    ("2025-01-01", "DMTT effective", "Kuwait DMTT applies to fiscal years starting on or after this date.", "Law"),
    ("2025-06-30", "Impact assessment", "Recommended date to complete the DMTT impact assessment.", "Recommended"),
    ("2025-09-30", "Registration", "Indicative registration date. Confirm with the Executive Regulations.", "Indicative - confirm"),
    ("2025-12-31", "Year-end provision and IAS 12 disclosures", "Book the DMTT provision and prepare IAS 12 disclosures.", "Accounting"),
    ("2026-03-31", "Audited IFRS statements and data pack", "Audited IFRS financial statements and GloBE data pack ready.", "Internal"),
    ("2026-04-30", "Final computation and safe harbour elections", "Finalise the computation and decide safe harbour elections.", "Internal"),
    ("2026-12-31", "Designated filing entity notification", "Notify the designated filing entity. Confirm the date.", "Indicative - confirm"),
    ("2027-06-30", "FY2025 DMTT return, payment and GIR", "FY2025 return, payment and GloBE Information Return. Confirm the date.", "Indicative - confirm"),
    ("2028-03-31", "FY2026 return and payment", "FY2026 return and payment. Confirm the date.", "Indicative - confirm"),
]

PRESET_SCENARIOS = {
    "Base case": dict(income_pct=100, payroll_pct=100, assets_pct=100, extra_tax=0.0, zakat_nlst_covered=False, apply_sbie=True),
    "Zakat and NLST as covered": dict(income_pct=100, payroll_pct=100, assets_pct=100, extra_tax=0.0, zakat_nlst_covered=True, apply_sbie=True),
    "Income +15%": dict(income_pct=115, payroll_pct=100, assets_pct=100, extra_tax=0.0, zakat_nlst_covered=False, apply_sbie=True),
    "Income -15%": dict(income_pct=85, payroll_pct=100, assets_pct=100, extra_tax=0.0, zakat_nlst_covered=False, apply_sbie=True),
    "Substance +25%": dict(income_pct=100, payroll_pct=125, assets_pct=125, extra_tax=0.0, zakat_nlst_covered=False, apply_sbie=True),
    "No SBIE": dict(income_pct=100, payroll_pct=100, assets_pct=100, extra_tax=0.0, zakat_nlst_covered=False, apply_sbie=False),
}
