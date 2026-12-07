"""Domain enumerations and ICAI Guidance Note classifications."""
from enum import Enum


class EntityType(str, Enum):
    PROPRIETORSHIP = "Proprietorship"
    PARTNERSHIP_REG = "Partnership Firm – Registered"
    PARTNERSHIP_UNREG = "Partnership Firm – Unregistered"
    HUF = "Hindu Undivided Family"
    AOP = "Association of Persons"
    BOI = "Body of Individuals"
    TRUST = "Trust"
    SOCIETY = "Society"
    STATUTORY_CORP = "Statutory Corporation"
    AUTONOMOUS_BODY = "Autonomous Body"
    AUTHORITY = "Authority"
    OTHER = "Other Non-Corporate Entity"
    LLP = "LLP (Warning: Separate LLP financial reporting framework required)"


ENTITY_TERMINOLOGY_DEFAULTS: dict[str, str] = {
    EntityType.PROPRIETORSHIP.value: "Owners' Funds",
    EntityType.PARTNERSHIP_REG.value: "Partners' Funds",
    EntityType.PARTNERSHIP_UNREG.value: "Partners' Funds",
    EntityType.HUF.value: "Members' Funds",
    EntityType.AOP.value: "Members' Funds",
    EntityType.BOI.value: "Members' Funds",
    EntityType.TRUST.value: "Trustees' Funds",
    EntityType.SOCIETY.value: "Members' Funds",
    EntityType.STATUTORY_CORP.value: "Owners' Funds",
    EntityType.AUTONOMOUS_BODY.value: "Owners' Funds",
    EntityType.AUTHORITY.value: "Owners' Funds",
    EntityType.OTHER.value: "Owners' Funds",
    EntityType.LLP.value: "Partners' Funds",
}

TERMINOLOGY_OPTIONS = [
    "Owners' Funds",
    "Partners' Funds",
    "Members' Funds",
    "Trustees' Funds",
]

REPORTING_UNITS = ["Rupees", "Thousands", "Lakhs", "Crores"]

# ICAI Guidance Note Ledger Groups & Note Mapping
# Format: (fs_section, fs_line_item, note_number, normal_balance)
ICAI_CLASSIFICATIONS: dict[str, tuple[str, str, str, str]] = {
    # Owners' Funds
    "Owners' Capital Account": ("Owners' Funds", "Owners'/Partners' Capital Account", "3(a)", "Cr"),
    "Partners' Capital Account": ("Owners' Funds", "Owners'/Partners' Capital Account", "3(a)", "Cr"),
    "Partners' Current Account": ("Owners' Funds", "Owners'/Partners' Current Account", "3(b)", "Cr"),
    "Capital Reserve": ("Owners' Funds", "Reserves and Surplus", "4", "Cr"),
    "Revaluation Reserve": ("Owners' Funds", "Reserves and Surplus", "4", "Cr"),
    "Other Reserves": ("Owners' Funds", "Reserves and Surplus", "4", "Cr"),
    "Undistributed Surplus": ("Owners' Funds", "Reserves and Surplus", "4", "Cr"),
    "Reserves and Surplus": ("Owners' Funds", "Reserves and Surplus", "4", "Cr"),

    # Non-current Liabilities
    "Long-term Borrowings": ("Non-current Liabilities", "Long-term Borrowings", "5", "Cr"),
    "Deferred Tax Liabilities (Net)": ("Non-current Liabilities", "Deferred Tax Liabilities (Net)", "6", "Cr"),
    "Deferred Tax Liabilities": ("Non-current Liabilities", "Deferred Tax Liabilities (Net)", "6", "Cr"),
    "Other Long-term Liabilities": ("Non-current Liabilities", "Other Long-term Liabilities", "7", "Cr"),
    "Long-term Provisions": ("Non-current Liabilities", "Long-term Provisions", "8", "Cr"),

    # Current Liabilities
    "Short-term Borrowings": ("Current Liabilities", "Short-term Borrowings", "5", "Cr"),
    "Trade Payables - MSME": ("Current Liabilities", "Trade Payables", "9", "Cr"),
    "Trade Payables - Others": ("Current Liabilities", "Trade Payables", "9", "Cr"),
    "Trade Payables": ("Current Liabilities", "Trade Payables", "9", "Cr"),
    "Other Current Liabilities": ("Current Liabilities", "Other Current Liabilities", "10", "Cr"),
    "Short-term Provisions": ("Current Liabilities", "Short-term Provisions", "8", "Cr"),

    # Non-current Assets
    "Property, Plant and Equipment": ("Non-current Assets", "Property, Plant and Equipment", "11", "Dr"),
    "Intangible Assets": ("Non-current Assets", "Intangible Assets", "11", "Dr"),
    "Capital Work-in-Progress": ("Non-current Assets", "Capital Work-in-Progress", "11", "Dr"),
    "Intangible Assets Under Development": ("Non-current Assets", "Intangible Assets Under Development", "11", "Dr"),
    "Non-current Investments": ("Non-current Assets", "Non-current Investments", "12", "Dr"),
    "Deferred Tax Assets (Net)": ("Non-current Assets", "Deferred Tax Assets (Net)", "6", "Dr"),
    "Deferred Tax Assets": ("Non-current Assets", "Deferred Tax Assets (Net)", "6", "Dr"),
    "Long-term Loans and Advances": ("Non-current Assets", "Long-term Loans and Advances", "13", "Dr"),
    "Other Non-current Assets": ("Non-current Assets", "Other Non-current Assets", "14", "Dr"),

    # Current Assets
    "Current Investments": ("Current Assets", "Current Investments", "12", "Dr"),
    "Inventories": ("Current Assets", "Inventories", "15", "Dr"),
    "Trade Receivables": ("Current Assets", "Trade Receivables", "16", "Dr"),
    "Cash and Bank Balances": ("Current Assets", "Cash and Bank Balances", "17", "Dr"),
    "Short-term Loans and Advances": ("Current Assets", "Short-term Loans and Advances", "13", "Dr"),
    "Other Current Assets": ("Current Assets", "Other Current Assets", "18", "Dr"),

    # Income
    "Sale of Products": ("Income", "Revenue from Operations", "19", "Cr"),
    "Sale of Services": ("Income", "Revenue from Operations", "19", "Cr"),
    "Other Operating Revenue": ("Income", "Revenue from Operations", "19", "Cr"),
    "Revenue from Operations": ("Income", "Revenue from Operations", "19", "Cr"),
    "Interest Income": ("Income", "Other Income", "20", "Cr"),
    "Dividend Income": ("Income", "Other Income", "20", "Cr"),
    "Net Gain on Sale of Investments": ("Income", "Other Income", "20", "Cr"),
    "Other Income": ("Income", "Other Income", "20", "Cr"),

    # Expenses
    "Cost of Material Consumed": ("Expenses", "Cost of Material Consumed", "21", "Dr"),
    "Purchases of Raw Material": ("Expenses", "Cost of Material Consumed", "21", "Dr"),
    "Purchases of Stock-in-Trade": ("Expenses", "Purchases of Stock-in-Trade", "21A", "Dr"),
    "Changes in Inventories": ("Expenses", "Changes in Inventories of FG, WIP and Stock-in-Trade", "22", "Dr"),
    "Employee Benefits Expense": ("Expenses", "Employee Benefits Expense", "23", "Dr"),
    "Finance Costs": ("Expenses", "Finance Costs", "24", "Dr"),
    "Depreciation and Amortisation": ("Expenses", "Depreciation and Amortisation Expense", "25", "Dr"),
    "Depreciation": ("Expenses", "Depreciation and Amortisation Expense", "25", "Dr"),
    "Other Expenses": ("Expenses", "Other Expenses", "26", "Dr"),
    "Exceptional Items": ("Special Items", "Exceptional Items", "P&L", "Dr"),
    "Extraordinary Items": ("Special Items", "Extraordinary Items", "P&L", "Dr"),
    "Partners' Remuneration": ("Special Items", "Partners' Remuneration", "3(b)", "Dr"),
    "Current Tax": ("Tax Expense", "Current Tax", "P&L", "Dr"),
    "Earlier Year Tax": ("Tax Expense", "Excess / Short Provision of Tax Relating to Earlier Years", "P&L", "Dr"),
    "Deferred Tax": ("Tax Expense", "Deferred Tax Charge / (Benefit)", "6", "Dr"),
    "Discontinuing Operations Profit/Loss": ("Discontinuing", "Profit/(Loss) from Discontinuing Operations", "P&L", "Cr"),
    "Discontinuing Operations Tax": ("Discontinuing", "Tax Expense of Discontinuing Operations", "P&L", "Dr"),

    # Special unmapped marker
    "Unmapped": ("Unmapped", "Unmapped", "", "Dr"),
}

LEDGER_GROUPS = [k for k in ICAI_CLASSIFICATIONS.keys() if k != "Unmapped"] + ["Unmapped"]

ADJUSTMENT_CATEGORIES = [
    "Outstanding Expenses",
    "Prepaid Expenses",
    "Accrued Income",
    "Income Received in Advance",
    "Depreciation",
    "Amortisation",
    "Provision for Doubtful Debts",
    "Provision for Gratuity",
    "Provision for Leave Encashment",
    "Current Tax",
    "Deferred Tax",
    "Interest on Partners' Capital",
    "Partners' Remuneration",
    "Interest on Borrowings",
    "Bad Debts",
    "Inventory Adjustments",
    "Prior Period Items",
    "Exceptional Items",
    "Extraordinary Items",
    "Other Adjustments",
]

ASSET_CLASSES = [
    ("Freehold Land", "Tangible"),
    ("Buildings", "Tangible"),
    ("Plant and Equipment", "Tangible"),
    ("Office Equipment", "Tangible"),
    ("Furniture and Fixtures", "Tangible"),
    ("Vehicles", "Tangible"),
    ("Other Tangible Assets", "Tangible"),
    ("Goodwill", "Intangible"),
    ("Brands and Trademarks", "Intangible"),
    ("Computer Software", "Intangible"),
    ("Mining Rights", "Intangible"),
    ("Copyrights and Patents", "Intangible"),
    ("Other Intangible Assets", "Intangible"),
]

ACCOUNTING_STANDARDS = [
    ("AS 1", "Disclosure of Accounting Policies"),
    ("AS 2", "Valuation of Inventories"),
    ("AS 3", "Cash Flow Statements"),
    ("AS 4", "Contingencies and Events Occurring After the Balance Sheet Date"),
    ("AS 5", "Net Profit or Loss for the Period, Prior Period Items and Changes in Accounting Policies"),
    ("AS 7", "Construction Contracts"),
    ("AS 9", "Revenue Recognition"),
    ("AS 10", "Property, Plant and Equipment"),
    ("AS 11", "The Effects of Changes in Foreign Exchange Rates"),
    ("AS 12", "Accounting for Government Grants"),
    ("AS 13", "Accounting for Investments"),
    ("AS 14", "Accounting for Amalgamations"),
    ("AS 15", "Employee Benefits"),
    ("AS 16", "Borrowing Costs"),
    ("AS 17", "Segment Reporting"),
    ("AS 18", "Related Party Disclosures"),
    ("AS 19", "Leases"),
    ("AS 20", "Earnings Per Share"),
    ("AS 21", "Consolidated Financial Statements"),
    ("AS 22", "Accounting for Taxes on Income"),
    ("AS 23", "Accounting for Investments in Associates in Consolidated Financial Statements"),
    ("AS 24", "Discontinuing Operations"),
    ("AS 25", "Interim Financial Reporting"),
    ("AS 26", "Intangible Assets"),
    ("AS 27", "Financial Reporting of Interests in Joint Ventures"),
    ("AS 28", "Impairment of Assets"),
    ("AS 29", "Provisions, Contingent Liabilities and Contingent Assets"),
]

DEFAULT_ACCOUNTING_POLICIES = [
    ("Basis of Preparation", "The financial statements have been prepared on accrual basis under the historical cost convention in accordance with the Generally Accepted Accounting Principles in India and the Guidance Note on Financial Statements of Non-Corporate Entities issued by ICAI."),
    ("Use of Estimates", "The preparation of financial statements requires management to make estimates and assumptions that affect the reported amounts of assets, liabilities, revenues and expenses and disclosure of contingent liabilities. Actual results could differ from those estimates."),
    ("Property, Plant and Equipment", "Property, Plant and Equipment are stated at cost of acquisition or construction less accumulated depreciation and impairment losses, if any."),
    ("Depreciation", "Depreciation on Property, Plant and Equipment is provided on the basis of estimated useful lives / rates as determined by management."),
    ("Intangible Assets", "Intangible assets are stated at cost less accumulated amortisation and impairment losses."),
    ("Investments", "Non-current investments are stated at cost. Provision for diminution in value is made if the decline is other than temporary. Current investments are carried at lower of cost and fair value."),
    ("Inventories", "Inventories are valued at lower of cost and net realisable value."),
    ("Revenue Recognition", "Revenue is recognised to the extent it is probable that economic benefits will flow to the entity and the revenue can be reliably measured."),
    ("Employee Benefits", "Short-term employee benefits are recognised as an expense in the Statement of Profit and Loss for the year in which the related service is rendered."),
    ("Foreign Currency Transactions", "Foreign currency transactions are recorded at the exchange rate prevailing on the date of transaction. Monetary items are restated at year-end exchange rates."),
    ("Borrowing Costs", "Borrowing costs directly attributable to acquisition or construction of qualifying assets are capitalised. Other borrowing costs are recognised as expense in the period incurred."),
    ("Taxes on Income", "Current tax is determined as the amount of tax payable in respect of taxable income for the year. Deferred tax is recognised on timing differences subject to prudence."),
    ("Provisions and Contingent Liabilities", "A provision is recognised when there is a present obligation as a result of past event and it is probable that an outflow of resources will be required. Contingent liabilities are disclosed by way of note."),
    ("Cash and Cash Equivalents", "Cash and cash equivalents comprise cash on hand and balances with banks including short-term deposits with original maturity of three months or less."),
    ("Other Significant Accounting Policies", "Additional entity-specific policies, if any, are disclosed below."),
]

DISCLOSURE_CATEGORIES = [
    "Contingent Liabilities",
    "Claims against the Entity Not Acknowledged as Debt",
    "Guarantees",
    "Capital Commitments",
    "Related Party Transactions",
    "Prior Period Items",
    "Exceptional Items",
    "Extraordinary Items",
    "Foreign Exchange Differences",
    "Significant Subsequent Events",
    "Disputed Statutory Dues",
    "Other Material Disclosures",
]
