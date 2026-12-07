"""Automatic and rule-based ledger mapping engine."""
from typing import Any
from app.models.enums import ICAI_CLASSIFICATIONS

# Exact/unambiguous keyword -> ICAI classification mapping rules
KEYWORD_RULES: list[tuple[tuple[str, ...], str]] = [
    (("proprietor capital", "owners capital", "owner capital", "capital account", "karta capital"), "Owners' Capital Account"),
    (("partner capital", "partners capital"), "Partners' Capital Account"),
    (("partner current", "partners current", "drawings"), "Partners' Current Account"),
    (("capital reserve",), "Capital Reserve"),
    (("revaluation reserve",), "Revaluation Reserve"),
    (("general reserve", "reserves and surplus", "surplus", "retained earnings", "profit and loss a/c"), "Undistributed Surplus"),
    (("term loan", "long term loan", "long-term borrowing", "vehicle loan", "machinery loan", "housing loan"), "Long-term Borrowings"),
    (("deferred tax liability", "dtl"), "Deferred Tax Liabilities (Net)"),
    (("deferred tax asset", "dta"), "Deferred Tax Assets (Net)"),
    (("cash credit", "overdraft", "od account", "cc account", "short term loan", "short-term borrowing"), "Short-term Borrowings"),
    (("sundry creditor", "trade payable", "creditors", "accounts payable"), "Trade Payables - Others"),
    (("msme creditor", "micro and small"), "Trade Payables - MSME"),
    (("gst payable", "cgst payable", "sgst payable", "igst payable", "tds payable", "outstanding expense", "salary payable", "electricity payable", "audit fee payable", "advance from customer", "income received in advance"), "Other Current Liabilities"),
    (("provision for tax", "provision for income tax", "short term provision"), "Short-term Provisions"),
    (("provision for gratuity", "gratuity provision", "leave encashment provision", "long term provision"), "Long-term Provisions"),
    (("freehold land", "land", "building", "plant and machinery", "plant & machinery", "machinery", "furniture", "fixture", "vehicle", "motor car", "office equipment", "computer", "laptop"), "Property, Plant and Equipment"),
    (("goodwill", "trademark", "patent", "copyright", "software", "intangible"), "Intangible Assets"),
    (("capital work in progress", "cwip"), "Capital Work-in-Progress"),
    (("fixed deposit", "mutual fund", "non-current investment", "shares"), "Non-current Investments"),
    (("closing stock", "inventory", "inventories", "raw material stock", "finished goods stock"), "Inventories"),
    (("sundry debtor", "trade receivable", "debtors", "accounts receivable"), "Trade Receivables"),
    (("cash in hand", "cash on hand", "petty cash", "hdfc bank", "icici bank", "sbi ", "state bank", "axis bank", "kotak", "bank account", "current account bank"), "Cash and Bank Balances"),
    (("tds receivable", "advance tax", "gst input", "input cgst", "input sgst", "input igst", "prepaid", "short term loan", "staff advance"), "Short-term Loans and Advances"),
    (("security deposit", "electricity deposit", "rent deposit", "long term advance"), "Long-term Loans and Advances"),
    (("interest accrued",), "Other Current Assets"),
    (("sales", "sale of goods", "sale of products", "export sales", "domestic sales"), "Sale of Products"),
    (("service income", "professional fees", "consultancy fees", "job work", "sale of services"), "Sale of Services"),
    (("interest income", "interest on fd", "interest received", "bank interest"), "Interest Income"),
    (("dividend income", "dividend received"), "Dividend Income"),
    (("discount received", "scrap sales", "misc income", "other income", "rent received"), "Other Income"),
    (("raw material purchase", "purchase of raw material", "purchases raw material"), "Purchases of Raw Material"),
    (("purchase", "purchases", "stock-in-trade purchase"), "Purchases of Stock-in-Trade"),
    (("salary", "salaries", "wages", "bonus", "staff welfare", "provident fund", "pf contribution", "esic", "gratuity expense"), "Employee Benefits Expense"),
    (("interest on loan", "bank interest paid", "interest on cc", "interest on od", "interest expense", "finance cost", "bank charges"), "Finance Costs"),
    (("depreciation", "amortisation", "amortization"), "Depreciation and Amortisation"),
    (("partners remuneration", "partner remuneration", "remuneration to partner"), "Partners' Remuneration"),
    (("rent", "electricity", "power and fuel", "repairs", "insurance", "printing", "stationery", "telephone", "internet", "travelling", "conveyance", "audit fee", "legal", "professional", "advertisement", "commission", "freight", "carriage outward", "office expense", "miscellaneous expense"), "Other Expenses"),
    (("income tax", "current tax"), "Current Tax"),
    (("deferred tax expense", "deferred tax charge"), "Deferred Tax"),
]

# Ambiguous names that must NEVER be silently classified
AMBIGUOUS_KEYWORDS = (
    "suspense",
    "miscellaneous",
    "sundry",
    "general",
    "other",
    "clearing",
    "temp",
    "round off",
    "adjustment",
)


def suggest_classification(
    ledger_name: str,
    imported_group: str = "",
    template_map: dict[str, str] | None = None,
) -> tuple[str, str]:
    """
    Return (suggested_classification, status) where status is 'Auto-Mapped' or 'Unmapped'.
    Never silently classifies ambiguous ledgers.
    """
    lname = ledger_name.strip().lower()
    igroup = imported_group.strip()

    # 1. Check saved template first
    if template_map and ledger_name in template_map:
        cls = template_map[ledger_name]
        if cls in ICAI_CLASSIFICATIONS and cls != "Unmapped":
            return cls, "Auto-Mapped"

    # 2. Check exact match against ICAI classification name in imported_group
    if igroup in ICAI_CLASSIFICATIONS and igroup != "Unmapped":
        return igroup, "Auto-Mapped"

    # 3. Check if ledger name is explicitly ambiguous without a clear group
    is_ambiguous_name = any(lname == kw or lname.startswith(kw + " ") for kw in AMBIGUOUS_KEYWORDS)
    if is_ambiguous_name and not igroup:
        return "Unmapped", "Unmapped"

    # 4. Keyword rules on ledger_name + imported_group
    combined = f"{lname} {igroup.lower()}".strip()
    for keywords, target_cls in KEYWORD_RULES:
        for kw in keywords:
            if kw in combined:
                # Guard: "interest" alone without paid/received is ambiguous
                if kw == "interest" and "received" not in combined and "paid" not in combined:
                    continue
                return target_cls, "Auto-Mapped"

    return "Unmapped", "Unmapped"


def auto_map_trial_balance(
    tb_rows: list[dict[str, Any]],
    template_map: dict[str, str] | None = None,
) -> list[dict[str, Any]]:
    """Generate mapping records for all Trial Balance lines."""
    result: list[dict[str, Any]] = []
    for row in tb_rows:
        suggested, status = suggest_classification(
            row["ledger_name"],
            row.get("imported_group", ""),
            template_map=template_map,
        )
        fs_section, fs_line, note_no, _ = ICAI_CLASSIFICATIONS.get(
            suggested, ("Unmapped", "Unmapped", "", "Dr")
        )
        result.append({
            "tb_line_id": row.get("id"),
            "ledger_code": row.get("ledger_code", ""),
            "ledger_name": row["ledger_name"],
            "existing_group": row.get("imported_group", ""),
            "suggested_group": suggested,
            "final_classification": suggested,
            "fs_section": fs_section,
            "fs_line_item": fs_line,
            "note_number": note_no,
            "detailed_note_classification": row.get("sub_group", ""),
            "business_segment": "General",
            "mapping_status": status,
            "is_manual_override": 0,
            "reclassification_remarks": "",
        })
    return result
