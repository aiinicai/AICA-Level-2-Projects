"""
DPT-3 checks that need language understanding: classifying the company's own
borrowings schedule into the categories of Rule 2(1)(c).

Schedules describe loans in free text ("ICD from group co", "Loan from MD",
"Customer advances"). The AI assigns each line to a category; Python adds up the
categories on real figures and compares them with the rows of item 15.
"""
from __future__ import annotations

import json
import re

from core.ai_client import AIConfig, LeakBlocked, ask_json
from core.findings import CheckResult
from core.normalise import fmt_inr
from core.pseudonymise import CaseVault

BANK_RX = re.compile(r"\b(?:[A-Z][A-Za-z&.']*\s+){1,5}Bank(?:\s+(?:Limited|Ltd\.?))?")

TASK = "dpt3_schedule_classification"
CATEGORIES = {
    "bank": ["banking company", "scheduled banks", "state bank of india", "cooperative bank", "corresponding new bank"],
    "financial institution": ["public financial institutions", "regional financial institutions", "insurance companies"],
    "other company": ["from any other company"],
    "director": ["was a director of the company"],
    "employee": ["from an employee"],
    "advance for goods or services": ["advance for supply of goods"],
    "advance for immovable property": ["consideration for immovable property"],
    "security deposit": ["security deposit for performance"],
    "debentures or bonds": ["bonds or debentures", "non- convertible debentures", "non-convertible debentures"],
    "promoter loan under lender stipulation": ["brought in by promoters"],
    "share application money": ["towards subscription"],
    "loan from government or statutory authority": ["central government", "state government", "local authority",
                                                    "statutory authority"],
    "foreign source": ["foreign", "outside india"],
    "not a borrowing (trade payable, provision, etc.)": [],
    "other": [],
}
SYSTEM = (
    "You are assisting a Chartered Accountant preparing Indian Form DPT-3. Classify every line of the company's "
    "borrowings schedule below into exactly one category from this list: " + json.dumps(list(CATEGORIES)) +
    ". Use 'director' only for loans from a person who is a director (or a relative of a director of a private "
    "company). Identifiers are tokens (COMPANY_1, ORG_1, PERSON_1, AMT_1); amounts may be tokens or plain numbers. "
    "Statutory dues PAYABLE (GST, TDS, PF, ESI, income tax), provisions, expenses payable, trade payables and "
    "equity are 'not a borrowing'. Use 'loan from government or statutory authority' only for money lent by them. "
    "People appear as PERSON_n tokens; if the schedule does not say a person is a director or employee, put the line "
    "under 'other'. If the schedule has several amount columns (opening, additions, repayments, closing), use only the CLOSING "
    "balance as at the return date. Ignore total / sub-total lines. Do not invent lines.")
SCHEMA = json.dumps({
    "unit": "rupees | thousands | lakhs | crores (the unit the schedule's amounts are in)",
    "lines": [{"particulars": "line text as written (with tokens)", "amount": "AMT_n or the number as written",
               "category": "one category from the list"}],
}, indent=1)
UNIT = {"rupees": 1, "thousands": 1e3, "lakhs": 1e5, "lakh": 1e5, "crores": 1e7, "crore": 1e7}


def run(r: CheckResult, docs: dict, cfg: AIConfig) -> CheckResult:
    f = r.fields
    if not cfg.enabled:
        r.add("Borrowings schedule classified into Rule 2(1)(c) categories (AI)", "Not checked", method="AI (masked)",
              remark="Switch AI on to classify each schedule line and compare category totals with item 15.")
        return r
    doc = docs.get("schedule")
    if not doc or not doc.text.strip():
        r.add("Schedule classification (AI)", "Not checked", remark="Upload the borrowings schedule.", method="AI (masked)")
        return r
    vault = CaseVault()
    vault.add_entity("COMPANY", f["company_name"])
    for n in cfg.extra_names or []:
        vault.add_trusted("PERSON", n)
    text, sheet_note = _schedule_text(doc, f.get("_period"))
    for m in BANK_RX.finditer(text):                    # lender names: the category is kept, the name is masked
        vault.add_entity("LENDER", m.group(0))
    masked = f"=== BORROWINGS SCHEDULE (return as on {f.get('period') or 'year end'}){sheet_note} ===\n" + \
        vault.mask(text[:15000])
    r.vault = vault
    try:
        d = ask_json(cfg, TASK, SYSTEM, masked, SCHEMA,
                     protected_names=[f["company_name"]] + list(cfg.extra_names or []))
    except Exception as e:
        r.add("Schedule classification (AI)", "Not checked", method="AI (masked)",
              remark=("Blocked before sending: " if isinstance(e, LeakBlocked) else "") + str(e))
        r.ai_log = cfg.log
        return r
    r.ai_log = cfg.log
    r.ai_data = d
    mult = UNIT.get(str(d.get("unit", "rupees")).lower().strip(), 1)
    totals: dict[str, float] = {}
    other_lines: list[tuple[str, float]] = []           # (particulars, value) the AI could not place
    keymap = {c.lower(): c for c in CATEGORIES}
    for ln in d.get("lines", []) or []:
        cat = str(ln.get("category", "other")).strip().lower()
        ln["category"] = keymap.get(cat) or next((c for c in CATEGORIES if c.split()[0] in cat), "other")
        a = str(ln.get("amount", ""))
        if a in vault.reverse:
            val = float(vault.reverse[a])               # masked amounts are stored in rupees already
        else:
            try:
                val = float(a.replace(",", "")) * mult
            except ValueError:
                continue
        totals[ln.get("category", "other")] = totals.get(ln.get("category", "other"), 0) + val
        if ln["category"] == "other":
            other_lines.append((str(ln.get("particulars", "")), val))
    if not any(totals.values()):
        r.add("Schedule classification (AI)", "Not checked", method="AI (masked)",
              remark="The AI did not return readable amounts for this schedule; compare item 15 manually.")
        return r
    rows = f["item15_rows"]
    M, src = "AI (masked) + Calculation", doc.name
    used = set()
    for cat, keys in CATEGORIES.items():
        if not keys:
            continue
        form_total = sum(x["closing"] for x in rows if any(k in x["label"].lower() for k in keys))
        sched = totals.get(cat, 0)
        if not form_total and not sched:
            continue
        tol = max(2, 0.005 * max(form_total, sched))
        ok = abs(form_total - sched) <= tol
        if not ok and form_total:
            # masked names hide roles (a director appears as PERSON_1): try the unplaced lines
            combo = _subset_matching([(i, v) for i, (_, v) in enumerate(other_lines) if i not in used],
                                     form_total - sched, tol)
            if combo:
                used.update(combo)
                names = " + ".join(vault.unmask(other_lines[i][0]) for i in combo)
                r.add(f"Item 15 vs schedule: {cat}", "Pass", fmt_inr(form_total),
                      f"{fmt_inr(form_total)} incl. {names}", src, "Item 15", M,
                      f"Matched using lines the AI could not classify (names are masked). Confirm that {names} "
                      f"fall under '{cat}'.")
                continue
        r.add(f"Item 15 vs schedule: {cat}", "Pass" if ok else "Warning", fmt_inr(form_total), fmt_inr(sched), src,
              "Item 15", M, "" if ok else "Category total in the schedule differs from the form. Check the "
                                          "classification or the closing balance.")
    # every form category reconciled -> the rule-based "figure not found as a single amount" warning is
    # only a grouping difference (e.g. two directors shown separately in the trial balance)
    cat_rows = [f_ for f_ in r.findings if f_.check.startswith("Item 15 vs schedule:")]
    if cat_rows and all(f_.severity == "Pass" for f_ in cat_rows):
        for f_ in r.findings:
            if f_.check.startswith("Closing balances found") and f_.severity == "Warning":
                f_.severity = "Info"
                f_.remark = ("Not shown as single figures in the schedule, but every item 15 category reconciles "
                             "with the schedule (see 'Item 15 vs schedule' rows).")
    left = [(p, v) for i, (p, v) in enumerate(other_lines) if i not in used]
    if left:
        r.add("Schedule lines the AI could not place in a DPT-3 category", "Info", "",
              "; ".join(f"{vault.unmask(p)[:40]} {fmt_inr(v)}" for p, v in left[:5]), src, "Item 15", "AI (masked)",
              "Review these lines manually.")
    return r


def _subset_matching(items, target, tol, max_items=14):
    """Indices of a combination of (index, value) items summing to target (small exhaustive search)."""
    from itertools import combinations
    items = [(i, v) for i, v in items if v > 0][:max_items]
    for n in range(1, len(items) + 1):
        for combo in combinations(items, n):
            if abs(sum(v for _, v in combo) - target) <= tol:
                return [i for i, _ in combo]
    return None


def _schedule_text(doc, period):
    """For a multi-sheet workbook send only the sheet for the return year (or the last sheet)."""
    sheets = getattr(doc, "sheets", None)
    if not sheets:
        return doc.text, ""
    from core.tabular import compact_text
    if len(sheets) == 1:
        return compact_text(next(iter(sheets.values())), only_with_amounts=True), " - rows with amounts only"
    names = list(sheets)
    pick = None
    if period:
        yrs = (str(period.year), str(period.year)[-2:], f"{period.year - 1}-{str(period.year)[-2:]}")
        pick = next((n for n in names if any(y in str(n) for y in yrs[:1])), None) or \
            next((n for n in names if any(y in str(n) for y in yrs[2:])), None)
    pick = pick or names[-1]
    return compact_text(sheets[pick], only_with_amounts=True), f" - sheet '{pick}' of {len(names)}, rows with amounts only"
