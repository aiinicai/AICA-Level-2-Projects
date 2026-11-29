"""Central configuration: statement structure and account-mapping rules."""
from __future__ import annotations

# --------------------------------------------------------------------------
# Standard financial-statement lines
# (line, statement, section, nature, cash-flow class)
#   nature   : asset | liability | equity | income | expense
#   cf class : cash | wc (operating working capital) | invest | finance |
#              dep (accumulated depreciation) | pl (profit & loss account)
# --------------------------------------------------------------------------
FS_LINES = [
    # ---- Balance sheet : assets
    ("Property, plant & equipment", "BS", "Non-current assets", "asset", "invest"),
    ("Accumulated depreciation", "BS", "Non-current assets", "asset", "dep"),
    ("Cash & bank", "BS", "Current assets", "asset", "cash"),
    ("Trade receivables", "BS", "Current assets", "asset", "wc"),
    ("ECL allowance", "BS", "Current assets", "asset", "wc"),
    ("Other receivables", "BS", "Current assets", "asset", "wc"),
    ("Prepayments", "BS", "Current assets", "asset", "wc"),
    ("Inventory", "BS", "Current assets", "asset", "wc"),
    ("Inventory provision", "BS", "Current assets", "asset", "wc"),
    # ---- Balance sheet : liabilities
    ("Trade payables", "BS", "Current liabilities", "liability", "wc"),
    ("Accrued expenses", "BS", "Current liabilities", "liability", "wc"),
    ("Other payables", "BS", "Current liabilities", "liability", "wc"),
    ("Income tax payable", "BS", "Current liabilities", "liability", "wc"),
    ("Short-term borrowings", "BS", "Current liabilities", "liability", "finance"),
    ("Current portion of term loan", "BS", "Current liabilities", "liability", "finance"),
    ("Term loan - non-current", "BS", "Non-current liabilities", "liability", "finance"),
    ("Employee end-of-service benefits", "BS", "Non-current liabilities", "liability", "wc"),
    # ---- Balance sheet : equity
    ("Share capital", "BS", "Equity", "equity", "finance"),
    ("Reserves", "BS", "Equity", "equity", "finance"),
    ("Retained earnings", "BS", "Equity", "equity", "finance"),
    # ---- Profit & loss
    ("Revenue", "PL", "Revenue", "income", "pl"),
    ("Cost of sales", "PL", "Cost of sales", "expense", "pl"),
    ("Staff costs", "PL", "Operating expenses", "expense", "pl"),
    ("Occupancy costs", "PL", "Operating expenses", "expense", "pl"),
    ("Selling, marketing & travel", "PL", "Operating expenses", "expense", "pl"),
    ("Administrative expenses", "PL", "Operating expenses", "expense", "pl"),
    ("Depreciation & amortisation", "PL", "Depreciation", "expense", "pl"),
    ("Other income", "PL", "Other income", "income", "pl"),
    ("Finance costs", "PL", "Finance costs", "expense", "pl"),
    ("Income tax", "PL", "Income tax", "expense", "pl"),
]

FS_LINE_NAMES = [l[0] for l in FS_LINES]
FS_META = {l[0]: dict(statement=l[1], section=l[2], nature=l[3], cf=l[4]) for l in FS_LINES}
BS_LINES = [l[0] for l in FS_LINES if l[1] == "BS"]
PL_LINES = [l[0] for l in FS_LINES if l[1] == "PL"]
OPEX_LINES = ["Staff costs", "Occupancy costs", "Selling, marketing & travel", "Administrative expenses"]

BS_SECTIONS = ["Non-current assets", "Current assets", "Equity",
               "Non-current liabilities", "Current liabilities"]

# --------------------------------------------------------------------------
# Default account-code ranges -> statement line  (inclusive ranges)
# Adjust here (or in the in-app mapping editor) to suit another chart of accounts.
# --------------------------------------------------------------------------
CODE_RANGES = [
    (1000, 1099, "Cash & bank"),
    (1100, 1109, "Trade receivables"),
    (1110, 1119, "ECL allowance"),
    (1120, 1129, "Other receivables"),
    (1130, 1199, "Prepayments"),
    (1200, 1219, "Inventory"),
    (1220, 1299, "Inventory provision"),
    (1500, 1589, "Property, plant & equipment"),
    (1590, 1599, "Accumulated depreciation"),
    (2000, 2009, "Trade payables"),
    (2010, 2019, "Accrued expenses"),
    (2020, 2039, "Other payables"),
    (2040, 2099, "Income tax payable"),
    (2100, 2109, "Short-term borrowings"),
    (2110, 2199, "Current portion of term loan"),
    (2200, 2299, "Term loan - non-current"),
    (2300, 2399, "Employee end-of-service benefits"),
    (3000, 3009, "Share capital"),
    (3010, 3099, "Reserves"),
    (3100, 3999, "Retained earnings"),
    (4000, 4999, "Revenue"),
    (5000, 5999, "Cost of sales"),
    (6000, 6009, "Staff costs"),
    (6010, 6029, "Occupancy costs"),
    (6030, 6049, "Selling, marketing & travel"),
    (6050, 6099, "Administrative expenses"),
    (6100, 6199, "Depreciation & amortisation"),
    (6200, 6999, "Administrative expenses"),
    (7000, 7099, "Other income"),
    (7100, 7999, "Finance costs"),
    (8000, 8999, "Income tax"),
]

# Keyword fall-back (used when the account code is not numeric / not in a range)
KEYWORDS = [
    ("accumulated dep", "Accumulated depreciation"),
    ("depreciation", "Depreciation & amortisation"),
    ("amortis", "Depreciation & amortisation"),
    ("expected credit", "ECL allowance"),
    ("allowance for", "ECL allowance"),
    ("inventory provision", "Inventory provision"),
    ("provision for inventory", "Inventory provision"),
    ("inventory", "Inventory"),
    ("stock", "Inventory"),
    ("other receivable", "Other receivables"),
    ("deposit", "Other receivables"),
    ("prepaid", "Prepayments"),
    ("prepayment", "Prepayments"),
    ("receivable", "Trade receivables"),
    ("debtor", "Trade receivables"),
    ("bank", "Cash & bank"),
    ("cash", "Cash & bank"),
    ("plant", "Property, plant & equipment"),
    ("building", "Property, plant & equipment"),
    ("vehicle", "Property, plant & equipment"),
    ("furniture", "Property, plant & equipment"),
    ("equipment cost", "Property, plant & equipment"),
    ("trade payable", "Trade payables"),
    ("creditor", "Trade payables"),
    ("accrued", "Accrued expenses"),
    ("income tax payable", "Income tax payable"),
    ("tax payable", "Income tax payable"),
    ("overdraft", "Short-term borrowings"),
    ("short-term", "Short-term borrowings"),
    ("short term", "Short-term borrowings"),
    ("current portion", "Current portion of term loan"),
    ("term loan", "Term loan - non-current"),
    ("end of service", "Employee end-of-service benefits"),
    ("end-of-service", "Employee end-of-service benefits"),
    ("gratuity", "Employee end-of-service benefits"),
    ("payable", "Other payables"),
    ("share capital", "Share capital"),
    ("reserve", "Reserves"),
    ("retained", "Retained earnings"),
    ("sales", "Revenue"),
    ("revenue", "Revenue"),
    ("service income", "Revenue"),
    ("cost of", "Cost of sales"),
    ("cogs", "Cost of sales"),
    ("freight", "Cost of sales"),
    ("salar", "Staff costs"),
    ("wages", "Staff costs"),
    ("staff", "Staff costs"),
    ("rent", "Occupancy costs"),
    ("utilit", "Occupancy costs"),
    ("marketing", "Selling, marketing & travel"),
    ("advertis", "Selling, marketing & travel"),
    ("travel", "Selling, marketing & travel"),
    ("interest", "Finance costs"),
    ("finance", "Finance costs"),
    ("bank charge", "Finance costs"),
    ("other income", "Other income"),
    ("income tax", "Income tax"),
    ("tax expense", "Income tax"),
]

DEFAULT_FALLBACK_EXPENSE = "Administrative expenses"

# --------------------------------------------------------------------------
# Aging buckets (days)
# --------------------------------------------------------------------------
AGING_BUCKETS = [("Not due", None), ("1-30", 30), ("31-60", 60), ("61-90", 90),
                 ("91-180", 180), (">180", None)]
INVENTORY_BUCKETS = [("0-90", 90), ("91-180", 180), ("181-365", 365), (">365", None)]

# Palette (consistent across charts / PPT)
COLORS = {
    "primary": "#0B5394", "accent": "#E69F00", "good": "#2E8B57",
    "bad": "#C0392B", "neutral": "#7F8C8D", "light": "#9DC3E6",
    "series": ["#0B5394", "#E69F00", "#2E8B57", "#8E44AD", "#C0392B", "#16A085", "#7F8C8D"],
}
CURRENCY_DEFAULT = "OMR"
