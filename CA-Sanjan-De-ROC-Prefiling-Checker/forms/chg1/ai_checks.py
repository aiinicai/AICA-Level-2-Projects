"""
CHG-1 checks that need language understanding.

Flow:  real text -> CaseVault.mask() -> leak guard -> AI extracts facts as JSON
       -> Python compares those facts with the form (on real values, locally)
The AI never sees the client's identity and never makes the pass/fail decision.
"""
from __future__ import annotations

import json

from core.ai_client import AIConfig, LeakBlocked, ask_json
from core.findings import CheckResult
from core.normalise import fmt_inr
from core.pseudonymise import CaseVault

TASK = "chg1_charge_analysis"
MAX_CHARS = 14000           # per document, keeps prompts inside free-tier limits

CATEGORIES = ["Immovable - Residential", "Immovable - Commercial", "Plant and machinery / equipment",
              "Inventory / stock", "Book debts / receivables", "Motor vehicles", "Intangibles",
              "Cash margin / deposits", "Shares / securities", "Other"]

SYSTEM = (
    "You are assisting a Chartered Accountant who is checking an Indian Form CHG-1 (registration of "
    "charge under the Companies Act, 2013) before filing. Read the charge documents below and extract "
    "facts only - do not judge compliance. Identifiers have been replaced by tokens such as COMPANY_1, "
    "LENDER_1, PERSON_1, ADDRESS_1 and AMT_1; use the tokens exactly as written. If something is not "
    "stated, say 'not stated'. Do not guess.")

SCHEMA = json.dumps({
    "instrument_type": "hypothecation | equitable mortgage | registered mortgage | pledge | assignment | "
                       "lien | guarantee | loan agreement only | other",
    "borrower": "token of the borrower, e.g. COMPANY_1",
    "security_provider": "token of the entity whose assets are charged",
    "charge_holder": "token of the lender / charge holder",
    "charge_ranking": "first | second | pari passu | exclusive | subservient | not stated",
    "asset_categories": f"list chosen only from {CATEGORIES}",
    "assets_description": "one sentence describing the assets charged",
    "facilities": [{"name": "e.g. Cash Credit", "amount_token": "AMT_n or null"}],
    "total_amount_token": "AMT_n of the aggregate limit if stated, else null",
    "guarantors_present": "true | false",
    "evidence": "short quotes (max 15 words each) supporting the type and ranking",
}, indent=1)

# form 7(a) tick labels -> categories above
FORM_TO_CAT = [
    ("Residential", "Immovable - Residential"), ("Commercial", "Immovable - Commercial"),
    ("Equipment and Machinery", "Plant and machinery / equipment"), ("Inventory", "Inventory / stock"),
    ("Receivables", "Book debts / receivables"), ("Book debts", "Book debts / receivables"),
    ("Motor Vehicle", "Motor vehicles"), ("Intangible", "Intangibles"),
    ("Movable property - Others", "Other"), ("Others", "Other"),
]


def build_vault(f: dict) -> CaseVault:
    v = CaseVault()
    v.add_entity("COMPANY", f["company_name"])
    if f.get("holder_name"):
        v.add_entity("LENDER", f["holder_name"])
    if f.get("lead_banker"):
        v.add_entity("LENDER", f["lead_banker"])
    if f.get("registered_office"):
        v.add_address(f["registered_office"])
    if f.get("holder_address"):
        v.add_address(" ".join(x for x in [f["holder_address"], f.get("holder_city", "")] if x))
    return v


def run(r: CheckResult, docs: dict, cfg: AIConfig) -> CheckResult:
    f = r.fields
    texts = {k: docs[k].text for k in ("instrument", "sanction") if k in docs and docs[k].text.strip()}
    if not cfg.enabled:
        r.add("Type of charge, assets and ranking vs documents (AI)", "Not checked",
              remark="Switch AI on in the sidebar to compare the wording of the deed with the form.",
              method="AI (masked)")
        return r
    if not texts:
        r.add("Type of charge, assets and ranking vs documents (AI)", "Not checked",
              remark="Upload the charge instrument or sanction letter.", method="AI (masked)")
        return r

    vault = build_vault(f)
    for n in cfg.extra_names or []:
        vault.add_trusted("PERSON", n)
    parts = []
    for k, t in texts.items():
        label = "CHARGE INSTRUMENT" if k == "instrument" else "SANCTION LETTER"
        parts.append(f"=== {label} ===\n{vault.mask(t[:MAX_CHARS])}")
    masked = "\n\n".join(parts)
    r.vault = vault                                      # kept locally for the transparency view
    try:
        data = ask_json(cfg, TASK, SYSTEM, masked, SCHEMA,
                        protected_names=[f["company_name"], f.get("holder_name", "")])
    except LeakBlocked as e:
        r.add("AI checks", "Not checked", remark=f"Blocked before sending: {e}", method="AI (masked)")
        r.ai_log = cfg.log
        return r
    except Exception as e:
        r.add("AI checks", "Not checked", remark=str(e), method="AI (masked)")
        r.ai_log = cfg.log
        return r
    r.ai_log = cfg.log
    r.ai_data = {k: vault.unmask(v) if isinstance(v, str) else v for k, v in data.items()}
    _compare(r, f, data, vault)
    return r


def _compare(r: CheckResult, f: dict, d: dict, vault: CaseVault):
    M = "AI (masked)"
    src = "Charge documents"
    itype = str(d.get("instrument_type", "")).lower()
    ticked = f["property_types"]
    immovable_ticked = any("Immovable" in t for t in ticked)

    # 1. instrument type vs property types
    if "mortgage" in itype and not immovable_ticked:
        r.add("Type of instrument vs property charged", "Warning", ", ".join(ticked), f"Documents describe a {itype}",
              src, "Field 7(a)", M, "A mortgage implies immovable property; check 7(a) and items 13(b)/14.")
    elif itype.startswith("hypothecation") and immovable_ticked:
        r.add("Type of instrument vs property charged", "Warning", ", ".join(ticked), "Documents describe a hypothecation",
              src, "Field 7(a)", M, "Hypothecation covers movables; is there a separate mortgage instrument?")
    elif itype:
        r.add("Type of instrument identified", "Pass", f["instrument_description"], itype, src, "Field 5(b)", M)

    # 2. asset categories: documents vs ticks
    form_cats = {cat for t in ticked for key, cat in FORM_TO_CAT if key.lower() in t.lower()}
    doc_cats = {c for c in d.get("asset_categories", []) if c in CATEGORIES}
    missing = sorted(doc_cats - form_cats - {"Other"})
    extra = sorted(form_cats - doc_cats - {"Other"})
    if missing:
        r.add("Assets charged in documents are ticked in 7(a)", "Warning", ", ".join(sorted(form_cats)) or "(none)",
              "Documents also charge: " + ", ".join(missing), src, "Field 7(a)", M,
              vault.unmask(str(d.get("assets_description", ""))))
    else:
        r.add("Assets charged in documents are ticked in 7(a)", "Pass", ", ".join(sorted(form_cats)),
              ", ".join(sorted(doc_cats)), src, "Field 7(a)", M)
    if extra:
        r.add("Ticked in 7(a) but not found in documents", "Info", ", ".join(extra), "Not mentioned", src,
              "Field 7(a)", M, "Confirm these assets are covered by another clause or document.")

    # 3. ranking vs 13(a) wording and pari passu answer
    rank = str(d.get("charge_ranking", "")).lower()
    p13 = (f.get("property_particulars") or "").lower()
    if rank and rank != "not stated":
        conflict = (("second" in rank and "first" in p13 and "second" not in p13) or
                    ("first" in rank and "second" in p13) or
                    ("pari passu" in rank and f.get("pari_passu") == "No"))
        r.add("Ranking of charge (first / second / pari passu)", "Warning" if conflict else "Pass",
              f.get("property_particulars", "")[:120], rank, src, "Field 8(d) / 13(a)", M,
              "Ranking in the form differs from the documents." if conflict else "")

    # 4. borrower / security provider vs company
    for key, label in (("borrower", "Borrower"), ("security_provider", "Security provider")):
        tok = str(d.get(key, ""))
        if tok and tok != "not stated" and not tok.startswith("COMPANY_1"):
            r.add(f"{label} is the filing company", "Warning", f["company_name"], vault.unmask(tok), src,
                  "Field 1 / 12", M,
                  "Charge may be third-party security; check who should file CHG-1 and item 12 of the form.")

    # 5. facility amounts (summed locally on real values)
    vals = []
    for fac in d.get("facilities", []) or []:
        tok = str(fac.get("amount_token") or "")
        if tok in vault.reverse:
            vals.append(float(vault.reverse[tok]))
    total_tok = str(d.get("total_amount_token") or "")
    total = float(vault.reverse[total_tok]) if total_tok in vault.reverse else (sum(vals) if vals else None)
    amt = f.get("_amount_secured")
    if total and amt:
        ok = abs(total - amt) < 1
        detail = " + ".join(fmt_inr(v) for v in vals) if vals else ""
        r.add("Amount secured vs total of facilities", "Pass" if ok else "Warning", fmt_inr(amt),
              f"{fmt_inr(total)}" + (f" ({detail})" if detail else ""), src, "Field 10(a)", "AI (masked) + Calculation",
              "" if ok else "Amount secured differs from the total of facilities in the documents.")
