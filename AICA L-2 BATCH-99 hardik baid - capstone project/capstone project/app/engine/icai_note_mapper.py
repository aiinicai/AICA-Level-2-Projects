"""Maps raw Trial Balance/Adjustment ledgers into exact ICAI Illustrative Note particulars and separate Annexures."""
from decimal import Decimal
from typing import Any
from app.utils.decimal_utils import ZERO, to_decimal


def strip_note_prefix(text: str) -> str:
    """Remove leading '(a) ', '(i) ', '(A)(i) ', 'A. ', '1. ' prefixes from Note particulars."""
    import re
    s = str(text or "").strip()
    s = re.sub(r"^(?:\([A-Za-z0-9]+\.?\)\s*)+", "", s)
    s = re.sub(r"^[A-Za-z0-9]+\.\s+", "", s)
    s = re.sub(r"\s*-\s*(?:\([A-Za-z0-9]+\.?\)\s*)+", " - ", s)
    return " ".join(s.split()).strip()


def _match_subhead(ledger_name: str, classification: str, rules: list[tuple[tuple[str, ...], str]], default_label: str) -> str:
    txt = f"{ledger_name} {classification}".lower()
    for keywords, target in rules:
        if any(kw in txt for kw in keywords):
            return target
    return default_label


def _aggregate_by_particulars(
    lines: list[dict[str, Any]],
    rules: list[tuple[tuple[str, ...], str]],
    ordered_particulars: list[str],
    default_label: str,
) -> list[dict[str, Any]]:
    totals: dict[str, dict[str, Decimal]] = {p: {"cy": ZERO, "py": ZERO} for p in ordered_particulars}
    grouped_ledgers: dict[str, list[dict[str, Any]]] = {p: [] for p in ordered_particulars}
    if default_label not in totals:
        totals[default_label] = {"cy": ZERO, "py": ZERO}
        grouped_ledgers[default_label] = []

    import re
    def _strip_pfx(s: str) -> str:
        s = re.sub(r"^[A-Za-z0-9]+\.\s+", "", s.strip())
        s = re.sub(r"^\([A-Za-z0-9]+\.?\)\s*", "", s)
        s = re.sub(r"\s*-\s*\([A-Za-z0-9]+\.?\)\s*", " - ", s)
        return " ".join(s.split()).strip().lower()

    clean_lookup = {_strip_pfx(op): op for op in ordered_particulars}

    for ln in lines:
        explicit = (ln.get("note_grouping") or "").strip()
        if explicit:
            p = clean_lookup.get(_strip_pfx(explicit), explicit)
        else:
            p = _match_subhead(ln["ledger_name"], ln.get("classification", ""), rules, default_label)
        if p not in totals:
            totals[p] = {"cy": ZERO, "py": ZERO}
            grouped_ledgers[p] = []
        totals[p]["cy"] += to_decimal(ln.get("cy"))
        totals[p]["py"] += to_decimal(ln.get("py"))
        grouped_ledgers[p].append(ln)

    seen: set[str] = set()
    rows = []
    for p in ordered_particulars:
        seen.add(p)
        cy, py = totals[p]["cy"], totals[p]["py"]
        if cy != ZERO or py != ZERO:
            rows.append({"label": strip_note_prefix(p), "cy": cy, "py": py, "ledgers": grouped_ledgers[p]})
    for p, vals in totals.items():
        if p not in seen and (vals["cy"] != ZERO or vals["py"] != ZERO):
            rows.append({"label": strip_note_prefix(p), "cy": vals["cy"], "py": vals["py"], "ledgers": grouped_ledgers[p]})
    return rows


# ICAI Illustrative Format Rules per Note
NOTE_5_PARTICULARS = [
    "(a) Term loans - from banks",
    "(a) Term loans - from other parties",
    "(b) Loans repayable on demand - from banks",
    "(b) Loans repayable on demand - from other parties",
    "(c) Deferred payment liabilities",
    "(d) Loans and advances from related parties",
    "(e) Long term/current maturities of finance lease obligation",
    "(f) Other loans and advances (specify nature)",
]
NOTE_5_RULES = [
    (("cash credit", "overdraft", "od ", "cc ", "repayable on demand"), "(b) Loans repayable on demand - from banks"),
    (("related party", "director", "partner loan", "relative"), "(d) Loans and advances from related parties"),
    (("finance lease", "lease obligation"), "(e) Long term/current maturities of finance lease obligation"),
    (("deferred payment",), "(c) Deferred payment liabilities"),
    (("bank", "sbi", "hdfc", "icici", "axis", "kotak", "term loan"), "(a) Term loans - from banks"),
    (("nbfc", "bajaj", "tata capital", "other part"), "(a) Term loans - from other parties"),
]

NOTE_7_PARTICULARS = ["Advance from customers", "Others (please specify)"]
NOTE_7_RULES = [(("advance from customer", "customer advance"), "Advance from customers")]

NOTE_8_PARTICULARS = [
    "(a) Provision for employee benefits - Provision for gratuity",
    "(a) Provision for employee benefits - Provision for leave Encashment",
    "(b) Other provisions - Provision for Income tax",
    "(b) Other provisions - Other (specify nature)",
]
NOTE_8_RULES = [
    (("gratuity",), "(a) Provision for employee benefits - Provision for gratuity"),
    (("leave", "encashment"), "(a) Provision for employee benefits - Provision for leave Encashment"),
    (("income tax", "tax provision", "provision for tax"), "(b) Other provisions - Provision for Income tax"),
]

NOTE_10_PARTICULARS = [
    "(a) Current maturities of finance lease obligations",
    "(b) Interest accrued but not due on borrowings",
    "(c) Interest accrued and due on borrowings",
    "(d) Income received in advance",
    "(e) Unearned revenue",
    "(f) Goods and Service tax payable",
    "(g) TDS payable",
    "(h) Other payables (specify nature)",
]
NOTE_10_RULES = [
    (("finance lease",), "(a) Current maturities of finance lease obligations"),
    (("interest accrued but not due",), "(b) Interest accrued but not due on borrowings"),
    (("interest accrued and due",), "(c) Interest accrued and due on borrowings"),
    (("income received in advance", "advance from customer"), "(d) Income received in advance"),
    (("unearned",), "(e) Unearned revenue"),
    (("gst", "cgst", "sgst", "igst"), "(f) Goods and Service tax payable"),
    (("tds", "tax deducted"), "(g) TDS payable"),
]

NOTE_12_PARTICULARS = [
    "(a) Investments in Other Entities",
    "(b) Investments in partnership firm",
    "(c) Investments in preference shares",
    "(d) Investments in equity instruments",
    "(e) Investments in government or trust securities",
    "(f) Investments in debentures or bonds",
    "(g) Investments in mutual funds",
    "(h) Investments property",
    "(i) Other investments (specify nature)",
]
NOTE_12_RULES = [
    (("partnership",), "(b) Investments in partnership firm"),
    (("preference",), "(c) Investments in preference shares"),
    (("equity", "shares"), "(d) Investments in equity instruments"),
    (("government", "trust", "nsc", "bond"), "(e) Investments in government or trust securities"),
    (("debenture",), "(f) Investments in debentures or bonds"),
    (("mutual fund", "mf"), "(g) Investments in mutual funds"),
    (("property",), "(h) Investments property"),
]

NOTE_13_PARTICULARS = [
    "(a) Capital advances",
    "(b) Loans and advances to partners or relative of partners",
    "(c) Prepaid expenses",
    "(c) Advance tax and tax deducted at source",
    "(c) GST input credit receivable",
    "(c) Security Deposits",
    "(c) Balance with government authorities",
    "(c) Other loans and advances (specify nature)",
]
NOTE_13_RULES = [
    (("capital advance",), "(a) Capital advances"),
    (("partner", "related", "relative"), "(b) Loans and advances to partners or relative of partners"),
    (("prepaid",), "(c) Prepaid expenses"),
    (("advance tax", "tds", "tax deducted"), "(c) Advance tax and tax deducted at source"),
    (("gst", "cgst", "sgst", "igst", "input credit"), "(c) GST input credit receivable"),
    (("security deposit", "deposit"), "(c) Security Deposits"),
    (("government", "vat", "cenvat", "service tax"), "(c) Balance with government authorities"),
]

NOTE_14_PARTICULARS = ["(a) Security Deposits", "(b) Prepaid expenses", "(c) Others (Specify nature)"]
NOTE_14_RULES = [
    (("security", "deposit"), "(a) Security Deposits"),
    (("prepaid",), "(b) Prepaid expenses"),
]

NOTE_16_PARTICULARS = [
    "Outstanding < 6 months - (a) Secured, Considered good",
    "Outstanding < 6 months - (b) Unsecured, Considered good",
    "Outstanding > 6 months - (b) Unsecured, Considered good",
    "Less: Provision for doubtful receivables",
    "Unbilled receivables",
]
NOTE_16_RULES = [
    (("provision for doubtful", "doubtful"), "Less: Provision for doubtful receivables"),
    (("unbilled",), "Unbilled receivables"),
    (("exceeding 6", "> 6", "above 6"), "Outstanding > 6 months - (b) Unsecured, Considered good"),
    (("secured",), "Outstanding < 6 months - (a) Secured, Considered good"),
]

NOTE_17_PARTICULARS = [
    "A. Cash and cash equivalents - (a) On current accounts",
    "A. Cash and cash equivalents - (b) Cash credit account (Debit balance)",
    "A. Cash and cash equivalents - (c) Fixed Deposits (< 3 months)",
    "A. Cash and cash equivalents - (d) Cheques, drafts on hand",
    "A. Cash and cash equivalents - (e) Cash on hand",
    "B. Other bank balances - (a) Bank Deposits / Margin money",
]
NOTE_17_RULES = [
    (("cash on hand", "cash in hand", "petty cash"), "A. Cash and cash equivalents - (e) Cash on hand"),
    (("cheque", "draft"), "A. Cash and cash equivalents - (d) Cheques, drafts on hand"),
    (("cash credit", "cc "), "A. Cash and cash equivalents - (b) Cash credit account (Debit balance)"),
    (("margin", "lien", "earmarked", "more than 3"), "B. Other bank balances - (a) Bank Deposits / Margin money"),
    (("fixed deposit", "fd "), "A. Cash and cash equivalents - (c) Fixed Deposits (< 3 months)"),
]

NOTE_18_PARTICULARS = [
    "(a) Interest accrued but not due on deposits",
    "(b) Interest accrued and due on deposits",
    "(c) Other current assets (Specify nature)",
]
NOTE_18_RULES = [
    (("accrued but not due",), "(a) Interest accrued but not due on deposits"),
    (("accrued and due", "interest accrued"), "(b) Interest accrued and due on deposits"),
]

NOTE_19_PARTICULARS = [
    "(a) Sale of products",
    "(b) Sale of services",
    "(c) Grants or donations received",
    "(d) Other operating revenue",
]
NOTE_19_RULES = [
    (("service", "consultancy", "professional fee", "job work"), "(b) Sale of services"),
    (("grant", "donation"), "(c) Grants or donations received"),
    (("other operating", "scrap", "export incentive"), "(d) Other operating revenue"),
]

NOTE_20_PARTICULARS = [
    "(a) Interest income",
    "(b) Dividend income",
    "(c) Net gain on sale of investments",
    "(d) Other non-operating income (Please specify)",
]
NOTE_20_RULES = [
    (("interest",), "(a) Interest income"),
    (("dividend",), "(b) Dividend income"),
    (("gain on sale", "profit on sale"), "(c) Net gain on sale of investments"),
]

NOTE_23_PARTICULARS = [
    "(a) Salaries, wages, bonus and other allowances",
    "(b) Contribution to provident and other funds",
    "(c) Gratuity expenses",
    "(d) Staff welfare expenses",
]
NOTE_23_RULES = [
    (("provident", "pf", "esic", "esi", "epf"), "(b) Contribution to provident and other funds"),
    (("gratuity",), "(c) Gratuity expenses"),
    (("welfare", "medical", "canteen"), "(d) Staff welfare expenses"),
]

NOTE_24_PARTICULARS = [
    "(a) Interest expense - (i) On bank loan",
    "(a) Interest expense - (ii) On assets on finance lease",
    "(b) Interest on partners' capital/member' capital",
    "(c) Other borrowing costs",
    "(d) Loss on foreign exchange transactions and translations considered as finance cost (net)",
]
NOTE_24_RULES = [
    (("partner", "member"), "(b) Interest on partners' capital/member' capital"),
    (("finance lease",), "(a) Interest expense - (ii) On assets on finance lease"),
    (("foreign exchange", "forex"), "(d) Loss on foreign exchange transactions and translations considered as finance cost (net)"),
    (("bank charge", "processing", "borrowing cost"), "(c) Other borrowing costs"),
]

NOTE_26_PARTICULARS = [
    "(a) Consumption of stores and spare parts",
    "(b) Power and fuel",
    "(c) Rent",
    "(d) Repairs and maintenance - Buildings",
    "(e) Repairs and maintenance - Machinery",
    "(f) Insurance",
    "(g) Rent, Rates and taxes, excluding, taxes on income",
    "(h) Labour charges",
    "(i) Travelling expenses",
    "(j) Auditor's remuneration",
    "(k) Printing and stationery",
    "(l) Communication expenses",
    "(m) Legal and professional charges",
    "(n) Advertisement and publicity",
    "(o) Business promotion expenses",
    "(p) Commission",
    "(q) Clearing and forwarding charges",
    "(r) Loss on sale of Property, Plant and Equipment",
    "(s) Loss on foreign exchange transactions (net)",
    "(t) Loss on cancellation of forward contracts",
    "(u) Loss on sale of investments (net)",
    "(v) Provision for diminution in value of investments",
    "(w) Provision for doubtful debts",
    "(x) Miscellaneous expenses",
]
NOTE_26_RULES = [
    (("stores", "spare"), "(a) Consumption of stores and spare parts"),
    (("power", "fuel", "electricity", "diesel"), "(b) Power and fuel"),
    (("rates", "taxes", "municipal", "property tax"), "(g) Rent, Rates and taxes, excluding, taxes on income"),
    (("rent",), "(c) Rent"),
    (("repair", "building"), "(d) Repairs and maintenance - Buildings"),
    (("machinery repair", "repairs and maintenance - mach"), "(e) Repairs and maintenance - Machinery"),
    (("insurance",), "(f) Insurance"),
    (("labour", "job work"), "(h) Labour charges"),
    (("travelling", "travel", "conveyance"), "(i) Travelling expenses"),
    (("audit",), "(j) Auditor's remuneration"),
    (("printing", "stationery"), "(k) Printing and stationery"),
    (("telephone", "internet", "communication", "postage"), "(l) Communication expenses"),
    (("legal", "professional", "consultancy"), "(m) Legal and professional charges"),
    (("advertisement", "publicity"), "(n) Advertisement and publicity"),
    (("business promotion", "entertainment"), "(o) Business promotion expenses"),
    (("commission", "brokerage"), "(p) Commission"),
    (("clearing", "forwarding", "freight", "carriage"), "(q) Clearing and forwarding charges"),
    (("loss on sale of", "ppe"), "(r) Loss on sale of Property, Plant and Equipment"),
    (("foreign exchange", "forex"), "(s) Loss on foreign exchange transactions (net)"),
    (("forward contract",), "(t) Loss on cancellation of forward contracts"),
    (("loss on sale of inv",), "(u) Loss on sale of investments (net)"),
    (("diminution",), "(v) Provision for diminution in value of investments"),
    (("doubtful", "bad debt"), "(w) Provision for doubtful debts"),
]


NOTE_SPECS: dict[str, tuple[list[str], list[tuple[tuple[str, ...], str]], str]] = {
    "5": (NOTE_5_PARTICULARS, NOTE_5_RULES, "(f) Other loans and advances (specify nature)"),
    "7": (NOTE_7_PARTICULARS, NOTE_7_RULES, "Others (please specify)"),
    "8": (NOTE_8_PARTICULARS, NOTE_8_RULES, "(b) Other provisions - Other (specify nature)"),
    "10": (NOTE_10_PARTICULARS, NOTE_10_RULES, "(h) Other payables (specify nature)"),
    "12": (NOTE_12_PARTICULARS, NOTE_12_RULES, "(i) Other investments (specify nature)"),
    "13": (NOTE_13_PARTICULARS, NOTE_13_RULES, "(c) Other loans and advances (specify nature)"),
    "14": (NOTE_14_PARTICULARS, NOTE_14_RULES, "(c) Others (Specify nature)"),
    "16": (NOTE_16_PARTICULARS, NOTE_16_RULES, "Outstanding < 6 months - (b) Unsecured, Considered good"),
    "17": (NOTE_17_PARTICULARS, NOTE_17_RULES, "A. Cash and cash equivalents - (a) On current accounts"),
    "18": (NOTE_18_PARTICULARS, NOTE_18_RULES, "(c) Other current assets (Specify nature)"),
    "19": (NOTE_19_PARTICULARS, NOTE_19_RULES, "(a) Sale of products"),
    "20": (NOTE_20_PARTICULARS, NOTE_20_RULES, "(d) Other non-operating income (Please specify)"),
    "23": (NOTE_23_PARTICULARS, NOTE_23_RULES, "(a) Salaries, wages, bonus and other allowances"),
    "24": (NOTE_24_PARTICULARS, NOTE_24_RULES, "(a) Interest expense - (i) On bank loan"),
    "26": (NOTE_26_PARTICULARS, NOTE_26_RULES, "(x) Miscellaneous expenses"),
}


def map_note_to_icai_particulars(orig_note_no: str, lines: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Aggregate raw ledger lines into exact ICAI Illustrative Format particulars."""
    spec = NOTE_SPECS.get(orig_note_no)
    if not spec:
        return [{"label": ln["ledger_name"], "cy": ln["cy"], "py": ln["py"]} for ln in lines]
    ordered, rules, default_lbl = spec
    return _aggregate_by_particulars(lines, rules, ordered, default_lbl)
