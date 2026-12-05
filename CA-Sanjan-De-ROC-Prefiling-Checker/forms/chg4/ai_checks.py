"""
CHG-4 checks that need language understanding: what the bank's NOC actually says.

Banks word closure letters very differently ("account closed", "dues fully repaid",
"no dues certificate", "subject to clearance of cheque ..."). The AI reads the
masked letter and extracts the facts; Python compares them with the form.
"""
from __future__ import annotations

import json

from core.ai_client import AIConfig, LeakBlocked, ask_json
from core.crosscheck import amounts_in_context
from core.findings import CheckResult
from core.normalise import fmt_date, fmt_inr, parse_date
from core.pseudonymise import CaseVault

TASK = "chg4_noc_analysis"
SYSTEM = (
    "You are assisting a Chartered Accountant checking an Indian Form CHG-4 (satisfaction of charge) before "
    "filing. Read the charge holder's letter below and extract facts only. Identifiers are replaced by tokens "
    "(COMPANY_1, LENDER_1, PERSON_1, AMT_1); use them exactly. Dates are real. If something is not stated, "
    "say 'not stated'. Do not guess.")
SCHEMA = json.dumps({
    "letter_date": "DD/MM/YYYY or 'not stated'",
    "repayment_or_closure_date": "DD/MM/YYYY on which the loan was fully repaid / account closed, or 'not stated'",
    "full_repayment_confirmed": "true | false",
    "no_objection_to_satisfaction": "true | false (does the letter permit filing satisfaction of the charge?)",
    "borrower": "token of the borrower",
    "lender": "token of the lender",
    "facilities": [{"name": "e.g. Term Loan", "amount_token": "AMT_n or null"}],
    "conditions_or_pending_items": "any condition, pending dues, or 'none'",
    "evidence": "short quotes (max 15 words each) for the date and the repayment confirmation",
}, indent=1)


def build_vault(f: dict, extra: list[str]) -> CaseVault:
    v = CaseVault()
    v.add_entity("COMPANY", f["company_name"])
    if f.get("holder_name"):
        v.add_entity("LENDER", f["holder_name"])
    if f.get("registered_office"):
        v.add_address(f["registered_office"])
    for n in extra or []:
        v.add_trusted("PERSON", n)
    return v


def run(r: CheckResult, docs: dict, cfg: AIConfig) -> CheckResult:
    f = r.fields
    if not cfg.enabled:
        r.add("NOC wording: closure date, full repayment, conditions (AI)", "Not checked", method="AI (masked)",
              remark="Switch AI on to read the bank's letter wording.")
        return r
    doc = docs.get("noc")
    if not doc or not doc.text.strip():
        r.add("NOC wording (AI)", "Not checked", remark="Upload the satisfaction letter.", method="AI (masked)")
        return r
    vault = build_vault(f, cfg.extra_names)
    masked = "=== SATISFACTION / NO-OBJECTION LETTER ===\n" + vault.mask(doc.text[:12000])
    r.vault = vault
    try:
        d = ask_json(cfg, TASK, SYSTEM, masked, SCHEMA,
                     protected_names=[f["company_name"], f.get("holder_name", "")] + list(cfg.extra_names or []))
    except Exception as e:
        r.add("NOC wording (AI)", "Not checked", remark=("Blocked before sending: " if isinstance(e, LeakBlocked) else "") + str(e),
              method="AI (masked)")
        r.ai_log = cfg.log
        return r
    r.ai_log = cfg.log
    r.ai_data = d
    M, src = "AI (masked)", doc.name
    closed = parse_date(str(d.get("repayment_or_closure_date", "")))
    sat = f.get("_satisfaction_date")
    if closed and sat:
        ok = closed == sat
        r.add("Date of satisfaction = repayment / closure date in NOC", "Pass" if ok else "Warning", f["satisfaction_date"],
              f"NOC: repaid / closed on {fmt_date(closed)}" + (f"; letter dated {d.get('letter_date')}" if d.get("letter_date") else ""),
              src, "Field 3", M,
              "" if ok else "Item 3 should be the date the charge was satisfied (full repayment), not the letter date. "
                            "The delay and fee are counted from this date.")
    elif sat:
        in_text = sat.strftime("%d/%m/%Y") in doc.text or sat.strftime("%d-%m-%Y") in doc.text or \
            sat.strftime("%d.%m.%Y") in doc.text
        r.add("Repayment / closure date stated in NOC", "Info" if in_text else "Warning", f["satisfaction_date"],
              "The date appears in the letter but not expressly as the repayment / closure date" if in_text
              else "Not stated in the letter", src, "Field 3", M,
              "Confirm from the letter or the loan statement that this is the date of full repayment." if in_text
              else "Obtain a letter that states the date of full repayment.")
    if str(d.get("full_repayment_confirmed")).lower() != "true":
        r.add("NOC confirms full repayment", "Error", "Charge shown as satisfied in full", "Letter does not confirm full repayment",
              src, "Sec 82", M, str(d.get("evidence", ""))[:200])
    else:
        r.add("NOC confirms full repayment", "Pass", "Satisfied in full", "Confirmed", src, "Sec 82", M)
    if str(d.get("no_objection_to_satisfaction")).lower() != "true":
        r.add("Charge holder's no-objection to satisfaction", "Warning", "", "Not expressly given", src, "Sec 82", M,
              "The charge holder also signs CHG-4; an express no-objection avoids disputes.")
    cond = str(d.get("conditions_or_pending_items", "none"))
    if cond.lower() not in ("none", "not stated", "", "null"):
        r.add("Conditions or pending items in NOC", "Warning", "", vault.unmask(cond), src, "", M,
              "Satisfaction should be filed only when nothing remains outstanding.")
    b = str(d.get("borrower", ""))
    if b and b not in ("not stated",) and not b.startswith("COMPANY_1"):
        r.add("Borrower in NOC is the filing company", "Warning", f["company_name"], vault.unmask(b), src, "Field 2", M)
    vals = [float(vault.reverse[t]) for t in (str(x.get("amount_token") or "") for x in d.get("facilities", []) or [])
            if t in vault.reverse]
    noc_amts = amounts_in_context(doc.text if doc else "")
    vals = [next((a for a in noc_amts if abs(a - v) <= 10), v) for v in vals]   # OCR noise, e.g. 000 read as 006
    if vals and f.get("_amount_secured"):
        tot = sum(vals)
        ok = abs(tot - f["_amount_secured"]) < 1
        r.add("Facility amount in NOC vs amount secured", "Pass" if ok else "Info", fmt_inr(f["_amount_secured"]),
              " + ".join(fmt_inr(x) for x in vals), src, "Field 6(b)(iii)", "AI (masked) + Calculation",
              "" if ok else "The NOC may name only the sanctioned facility; the charge amount should match the "
                            "registered (or last modified) amount.")
    return r
