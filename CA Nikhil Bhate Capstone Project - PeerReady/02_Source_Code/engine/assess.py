"""
Rules engine – pure Python, no AI. Takes the (user-confirmed) manual mapping and
document classification and produces findings, sample, scores and remediation.
Every test reads its limit from config/rules.yaml.
"""
from __future__ import annotations

import datetime as dt
from dataclasses import dataclass

import pandas as pd

from .ai import DOC_TYPE_LABELS

STATUS_SCORE = {"Pass": 1.0, "Partial": 0.5, "Gap": 0.0}

REMEDIATION = {
    "B1.01": "Prepare/approve a QC manual aligned to SQC 1 and record partner approval.",
    "B1.02": "Designate the QC partner in writing and record it in the manual.",
    "B1.03": "Add a policy that fee/deadline pressure cannot override quality; record annual partner confirmation.",
    "B1.04": "Hold and minute an annual QC refresher; keep attendance records.",
    "B1.05": "Add a policy linking partner/staff evaluation and compensation to quality; evidence it in appraisals.",
    "B2.01": "Designate an independence & ethics partner in the manual.",
    "B2.02": "Update the restricted-entity list now and set a quarterly review reminder.",
    "B2.03": "Obtain the missing annual independence declarations (with a note on the delay) and automate yearly collection.",
    "B2.04": "Document threats to independence and the safeguards applied.",
    "B2.05": "Review assignments above the ceiling, document how the ceiling is counted and reallocate future assignments.",
    "B2.06": "Introduce a non-audit-services screening checklist for audit clients.",
    "B2.07": "Disclose regulator reviews and keep the action-taken report on file.",
    "B3.01": "Document an acceptance & continuance policy covering integrity, competence, independence and prior-auditor communication.",
    "B3.02": "Complete and approve acceptance/continuance forms for the listed engagements (file a note of the lapse).",
    "B3.03": "Make a signed engagement letter mandatory before work starts.",
    "B4.01": "Document recruitment and team-assignment criteria.",
    "B4.02": "Track CPE hours per member; plan catch-up hours for the shortfall.",
    "B4.03": "Complete overdue performance appraisals and calendar annual reviews.",
    "B5.01": "Adopt standard audit programmes, planning memo and risk-assessment templates.",
    "B5.02": "Require evidenced review sign-offs by manager and partner before report signing.",
    "B5.03": "Add a consultation policy (when to consult, with whom, how conclusions are documented).",
    "B5.04": "Document the procedure for resolving differences of opinion before report release.",
    "B5.05": "Define EQCR criteria (all listed entities + firm-set criteria) and reviewer eligibility.",
    "B5.06": "Document file assembly, custody, retention and retrieval policy.",
    "B6.01": "Add a monitoring policy including annual inspection of a sample of completed engagements.",
    "B6.02": "Carry out and document an internal inspection before the peer review starts.",
    "B6.03": "Review and re-approve the QC manual; record the revision date.",
    "E.01": "Obtain/record the engagement letter before fieldwork; for this file, document the lapse.",
    "E.02": "Collect engagement-level independence declarations from every team member before fieldwork.",
    "E.03": "Prepare a planning memorandum for every audit.",
    "E.04": "Document risk assessment (understanding of the entity and risks of material misstatement).",
    "E.05": "Document materiality (overall and performance materiality) with basis.",
    "E.06": "Obtain the representation letter dated on/near and not after the report date.",
    "E.07": "Ensure partner review is completed and evidenced before signing the report.",
    "E.08": "Complete EQCR before the report date for every engagement requiring it.",
    "E.09": "Assemble and lock the final file within the assembly period.",
    "E.10": "Generate UDIN within the permitted period; for missing UDINs follow ICAI's procedure.",
    "E.11": "Keep a copy of the signed report on file.",
}

# Which engagement checks apply to which engagement type
CERT_CHECKS = {"E.01", "E.02", "E.07", "E.10", "E.11"}


@dataclass
class Finding:
    scope: str          # "FIRM" or engagement id
    check_id: str
    element: str
    ref: str
    question: str
    status: str         # Pass / Partial / Gap / N/A
    severity: str
    evidence: str
    recommendation: str = ""

    def as_dict(self):
        return self.__dict__.copy()


def _null(x):
    return x is None or (not isinstance(x, (dt.date, str)) and pd.isna(x))


def _days(a, b):
    return None if _null(a) or _null(b) else (a - b).days


# ==========================================================================
# Firm-level register tests (return status, evidence)
# ==========================================================================
def restricted_list_current(ds, rules, as_of):
    last = pd.to_datetime(ds.profile.get("restricted_list_last_updated")).date()
    lim = rules["restricted_list_max_age_days"]["value"]
    age = _days(as_of, last)
    return ("Pass" if age <= lim else "Gap",
            f"Last updated {last:%d-%b-%Y} ({age} days before {as_of:%d-%b-%Y}; limit {lim}).")


def _fys(rules):
    s = pd.to_datetime(rules["review_period"]["start"]).date()
    e = pd.to_datetime(rules["review_period"]["end"]).date()
    return [f"{y}-{str(y + 1)[2:]}" for y in range(s.year, e.year)], s, e


def annual_independence_declarations(ds, rules, as_of):
    fys, *_ = _fys(rules)
    missing = []
    for _, r in ds.staff.iterrows():
        for fy in fys:
            col = f"independence_decl_{fy}"
            if col in r and pd.isna(r[col]):
                missing.append(f"{r['name']} – FY {fy}")
    return ("Pass" if not missing else "Gap",
            "All declarations on file." if not missing else "Missing: " + "; ".join(missing))


def audit_ceilings(ds, rules, as_of):
    tl = rules["audit_ceilings"]["tax_audits_per_partner"]["value"]
    cl = rules["audit_ceilings"]["company_audits_per_partner"]["value"]
    issues = []
    for p, years in (ds.profile.get("audit_counts") or {}).items():
        for fy, c in years.items():
            if c.get("tax_audits", 0) > tl:
                issues.append(f"{p} FY {fy}: {c['tax_audits']} tax audits (ceiling {tl})")
            if c.get("company_audits", 0) > cl:
                issues.append(f"{p} FY {fy}: {c['company_audits']} company audits (ceiling {cl})")
    return ("Pass" if not issues else "Gap",
            "Within ceilings for all partners." if not issues else "; ".join(issues))


def acceptance_forms(ds, rules, as_of):
    reg = ds.register.set_index("eng_id")
    bad = []
    for _, r in ds.acceptance.iterrows():
        fw = reg.loc[r["eng_id"], "fieldwork_start"] if r["eng_id"] in reg.index else None
        d = r["acceptance_form_date"]
        if _null(d) or (not _null(fw) and d > fw):
            bad.append(r["eng_id"])
    missing_rows = sorted(set(ds.register.eng_id) - set(ds.acceptance.eng_id))
    bad += missing_rows
    return ("Pass" if not bad else "Gap",
            "Approved form on file for every engagement." if not bad
            else "Missing/late acceptance form: " + ", ".join(sorted(bad)))


def cpe_compliance(ds, rules, as_of):
    fys, *_ = _fys(rules)
    mn = rules["cpe_hours_min_per_year"]["value"]
    short = []
    for _, r in ds.staff[ds.staff.qualified == "Y"].iterrows():
        for fy in fys:
            h = r.get(f"cpe_hours_{fy}")
            if h is not None and not pd.isna(h) and h < mn:
                short.append(f"{r['name']} FY {fy}: {h:.0f} hrs (min {mn})")
    return ("Pass" if not short else "Gap",
            "All qualified members met the CPE target." if not short else "; ".join(short))


def performance_evaluations(ds, rules, as_of):
    lim = rules["performance_evaluation_max_age_days"]["value"]
    late = []
    for _, r in ds.staff.iterrows():
        d = pd.to_datetime(r["last_performance_review"]).date() if not pd.isna(r["last_performance_review"]) else None
        if d is None or _days(as_of, d) > lim:
            late.append(f"{r['name']} (last {d:%d-%b-%Y})" if d else f"{r['name']} (none)")
    return ("Pass" if not late else "Gap",
            "Appraisals current for all staff." if not late else "Overdue: " + "; ".join(late))


def manual_revision_recent(ds, rules, as_of):
    d = pd.to_datetime(ds.profile.get("qc_manual_last_revised")).date()
    lim = rules["manual_revision_max_age_days"]["value"]
    age = _days(as_of, d)
    return ("Pass" if age <= lim else "Gap", f"Last revised {d:%d-%b-%Y} ({age} days; limit {lim}).")


REGISTER_TESTS = {f.__name__: f for f in (restricted_list_current, annual_independence_declarations,
                                          audit_ceilings, acceptance_forms, cpe_compliance,
                                          performance_evaluations, manual_revision_recent)}


# ==========================================================================
# Sampling
# ==========================================================================
def select_sample(register: pd.DataFrame, rules, size=None, mode="sample"):
    """Risk-based selection: mandatory categories first, then one per partner, then by fee."""
    if mode == "all":
        return register.eng_id.tolist(), {e: "Full-file scan" for e in register.eng_id}
    cfg = rules["sampling"]
    size = size or cfg["sample_size"]
    reasons = {}
    flags = {"listed": "Listed entity", "bank_audit": "Bank audit", "eqcr_required": "EQCR required"}
    for col in cfg["always_include"]:
        for e in register.loc[register[col] == "Y", "eng_id"]:
            reasons.setdefault(e, flags.get(col, col))
    rest = register[~register.eng_id.isin(reasons)].sort_values("fee_inr", ascending=False)
    covered = set(register.loc[register.eng_id.isin(reasons), "partner"])
    for _, r in rest.iterrows():
        if len(reasons) >= size:
            break
        if r["partner"] not in covered:
            reasons[r["eng_id"]] = f"Partner coverage ({r['partner']}), highest fee"
            covered.add(r["partner"])
    for _, r in rest.iterrows():
        if len(reasons) >= size:
            break
        reasons.setdefault(r["eng_id"], f"High fee (₹{r['fee_inr']:,.0f})")
    order = [e for e in register.eng_id if e in reasons]
    return order, reasons


# ==========================================================================
# Engagement-file tests
# ==========================================================================
def _docs(idx: pd.DataFrame, types: dict, kind: str):
    return idx[idx.document.map(types).eq(kind)]


def _initials(name):
    return "".join(w[0] for w in str(name).replace("CA ", "").replace("(SAMPLE)", "").split()).upper()


def engagement_findings(eng: pd.Series, idx: pd.DataFrame, types: dict, rules, items) -> list[Finding]:
    fw, rpt = eng["fieldwork_start"], eng["report_date"]
    cert = "certif" in eng["engagement_type"].lower()
    out = []
    for it in items:
        cid = it["id"]
        applies = (not cert or cid in CERT_CHECKS) and not (cid == "E.08" and eng["eqcr_required"] != "Y")
        if not applies:
            continue
        status, ev = "Gap", ""
        if cid == "E.01":
            d = _docs(idx, types, "engagement_letter")
            if d.empty:
                ev = "No engagement letter in the file index."
            else:
                dd = d.date.min()
                status = "Pass" if dd <= fw else "Gap"
                ev = f"Engagement letter dated {dd:%d-%b-%Y}; fieldwork started {fw:%d-%b-%Y}."
        elif cid == "E.02":
            team = [t.strip() for t in str(eng["team"]).split(";") if t.strip()]
            d = _docs(idx, types, "independence_decl")
            # declarations are named with the member's initials, e.g. "Indep_decl_SR.pdf"
            have = set(d.document.str.extract(r"[_\-\s]([A-Za-z]{2,3})\.\w+$", expand=False).dropna().str.upper())
            missing = [m for m in team if _initials(m) not in have]
            late = d[d.date > fw]
            status = "Pass" if not missing and late.empty else "Gap"
            ev = (f"{len(d)} declaration(s) for team of {len(team)}."
                  + (f" Missing: {', '.join(missing)}." if missing else "")
                  + (f" {len(late)} dated after fieldwork start." if len(late) else ""))
        elif cid in ("E.03", "E.04", "E.05", "E.11"):
            kind = {"E.03": "planning_memo", "E.04": "risk_assessment", "E.05": "materiality", "E.11": "signed_report"}[cid]
            d = _docs(idx, types, kind)
            status = "Pass" if not d.empty else "Gap"
            ev = f"{DOC_TYPE_LABELS[kind]}: " + (", ".join(d.document) if not d.empty else "not found in file index.")
        elif cid == "E.06":
            d = _docs(idx, types, "representation_letter")
            gap = rules["representation_letter_max_gap_days"]["value"]
            if d.empty:
                ev = "No representation letter on file."
            else:
                dd = d.date.max()
                diff = _days(rpt, dd)
                status = "Pass" if 0 <= diff <= gap else "Gap"
                ev = f"Representation letter dated {dd:%d-%b-%Y}; report dated {rpt:%d-%b-%Y} ({'after' if diff < 0 else str(diff) + ' days before'} report)."
        elif cid in ("E.07", "E.08"):
            kind = "partner_review" if cid == "E.07" else "eqcr"
            d = _docs(idx, types, kind)
            if d.empty:
                ev = f"{DOC_TYPE_LABELS[kind]} not found."
            else:
                dd = max((r.review_date or r.date) for r in d.itertuples())
                status = "Pass" if dd <= rpt else "Gap"
                ev = f"{DOC_TYPE_LABELS[kind]} dated {dd:%d-%b-%Y}; report dated {rpt:%d-%b-%Y}."
        elif cid == "E.09":
            d = _docs(idx, types, "file_assembly")
            lim = rules["file_assembly_max_days"]["value"]
            if d.empty:
                ev = "No file-assembly / archival record."
            else:
                diff = _days(d.date.max(), rpt)
                status = "Pass" if diff <= lim else "Gap"
                ev = f"File assembled {diff} days after report (limit {lim})."
        elif cid == "E.10":
            lim = rules["udin_max_days_from_signing"]["value"]
            if not eng["udin"] or _null(eng["udin_date"]):
                ev = "No UDIN recorded in the engagement register."
            else:
                diff = _days(eng["udin_date"], rpt)
                status = "Pass" if diff <= lim else "Gap"
                ev = f"UDIN {eng['udin']} generated {diff} days after signing (limit {lim})."
        out.append(Finding(eng["eng_id"], cid, "E", it["ref"], it["question"], status, it["severity"], ev,
                           REMEDIATION.get(cid, "") if status != "Pass" else ""))
    return out


# ==========================================================================
# Orchestration
# ==========================================================================
def run_assessment(ds, checklist, rules, manual_map: list[dict], doc_types: dict,
                   as_of: dt.date, declarations: dict | None = None, mode="sample", sample_size=None):
    declarations = declarations or {k: v.get("answer") for k, v in (ds.profile.get("declarations") or {}).items()}
    mm = {m["id"]: m for m in manual_map}
    findings: list[Finding] = []

    for it in checklist["firm_items"]:
        rec = ""
        if it["test"] == "manual":
            m = mm.get(it["id"], {"status": "Missing", "evidence": "", "section": ""})
            status = {"Present": "Pass", "Partial": "Partial", "Missing": "Gap"}[m["status"]]
            ev = (f"[{m.get('section','')}] \"{m.get('evidence','')}\" – {m.get('method','')}"
                  if m["status"] != "Missing" else f"No matching policy found in the QC manual ({m.get('method','')}).")
        elif it["test"] == "register":
            status, ev = REGISTER_TESTS[it["function"]](ds, rules, as_of)
        else:  # declaration
            ans = (declarations.get(it["id"]) or "Not answered")
            status = "Pass" if ans == "Yes" else "Gap"
            note = ((ds.profile.get("declarations") or {}).get(it["id"]) or {}).get("note", "")
            ev = f"Practice unit declaration: {ans}. {note}".strip()
        if status != "Pass":
            rec = REMEDIATION.get(it["id"], "")
        findings.append(Finding("FIRM", it["id"], it["element"], it["ref"], it["question"], status,
                                it["severity"], ev, rec))

    sample, reasons = select_sample(ds.register, rules, sample_size, mode)
    reg = ds.register.set_index("eng_id", drop=False)
    for eid in sample:
        idx = ds.file_indexes.get(eid, pd.DataFrame(columns=["document", "date", "review_date"]))
        findings += engagement_findings(reg.loc[eid], idx, doc_types, rules, checklist["engagement_items"])

    scores = score(findings, checklist, rules)
    return dict(findings=findings, sample=sample, sample_reasons=reasons, scores=scores, as_of=as_of)


def score(findings, checklist, rules):
    w = rules["scoring"]["severity_weights"]
    el = {}
    for f in findings:
        if f.status not in STATUS_SCORE:
            continue
        a = el.setdefault(f.element, [0.0, 0.0])
        a[0] += w[f.severity] * STATUS_SCORE[f.status]
        a[1] += w[f.severity]
    el_scores = {k: round(100 * v[0] / v[1], 1) for k, v in el.items() if v[1]}
    overall = round(sum(el_scores.values()) / len(el_scores), 1) if el_scores else 0.0
    band = next(b for b in rules["scoring"]["bands"] if overall >= b["min"])
    return dict(elements=el_scores, overall=overall, band=band["label"], colour=band["colour"],
                names=checklist["elements"])


def findings_frame(findings) -> pd.DataFrame:
    return pd.DataFrame([f.as_dict() for f in findings])


def remediation_plan(findings, as_of, owner="QC partner"):
    days = {"high": 30, "medium": 60, "low": 90}
    rows = []
    for f in findings:
        if f.status in ("Gap", "Partial"):
            rows.append(dict(priority=f.severity.title(), scope=f.scope, check_id=f.check_id, gap=f.evidence,
                             action=f.recommendation, owner=owner,
                             target_date=as_of + dt.timedelta(days=days[f.severity]), status="Open"))
    order = {"High": 0, "Medium": 1, "Low": 2}
    return pd.DataFrame(rows).sort_values(["priority", "scope"], key=lambda s: s.map(order) if s.name == "priority" else s) if rows else pd.DataFrame(rows)
