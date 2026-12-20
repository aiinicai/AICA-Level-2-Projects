"""
IntimationCheck - core logic.

Compares the figures of an income-tax return as filed with the figures in the
intimation issued after processing (section 143(1)), flags each difference,
suggests a likely reason and a next step, and gives every case one status.

This module has no user-interface code, so it can be tested on its own.
"""
from __future__ import annotations

from dataclasses import dataclass, field, asdict
from datetime import date
from typing import Dict, List, Optional

# Differences of Rs 10 or less are ignored: returns and intimations round
# income and tax to the nearest ten rupees (sections 288A and 288B).
TOLERANCE = 10

# ---------------------------------------------------------------------------
# Heads compared. Each head: key, label, group, and which direction of change
# hurts the taxpayer ("up" = a higher processed figure is adverse,
# "down" = a lower processed figure is adverse).
# ---------------------------------------------------------------------------
HEADS = [
    ("gross_total_income", "Gross total income", "Income", "up"),
    ("deductions_via", "Deductions under Chapter VI-A", "Income", "down"),
    ("total_income", "Total income", "Income", "up"),
    ("tax_on_total_income", "Tax on total income", "Tax", "up"),
    ("rebate", "Rebate (section 87A)", "Tax", "down"),
    ("cess", "Health and education cess", "Tax", "up"),
    ("total_tax", "Total tax", "Tax", "up"),
    ("tds", "TDS credit", "Credits", "down"),
    ("tcs", "TCS credit", "Credits", "down"),
    ("advance_tax", "Advance tax", "Credits", "down"),
    ("self_assessment_tax", "Self-assessment tax", "Credits", "down"),
    ("interest_234a", "Interest for late filing (234A)", "Interest and fee", "up"),
    ("interest_234b", "Interest for short advance tax (234B)", "Interest and fee", "up"),
    ("interest_234c", "Interest for deferment of advance tax (234C)", "Interest and fee", "up"),
    ("fee_234f", "Late filing fee (234F)", "Interest and fee", "up"),
    ("refund", "Refund (+) / tax payable (-)", "Result", "down"),
    ("interest_on_refund", "Interest on refund (244A)", "Result", "down"),
    ("demand_set_off", "Refund set off against old demand", "Result", "up"),
]
HEAD_KEYS = [h[0] for h in HEADS]
HEAD_LABELS = {h[0]: h[1] for h in HEADS}
HEAD_GROUPS = {h[0]: h[2] for h in HEADS}
HEAD_ADVERSE = {h[0]: h[3] for h in HEADS}

# ---------------------------------------------------------------------------
# Action rules (of the author's own design). Each adverse difference on a head
# maps to a likely reason, a suggested action and the source the CA should
# check. These rules must be reviewed against the current Act and portal
# instructions before use.
# ---------------------------------------------------------------------------
ACCEPT = "Accept"
RECTIFY = "Request rectification under section 154"
RESPOND = "Respond to the adjustment / demand on the e-filing portal"
REVISE = "Consider a revised return under section 139(5)"

RULES: Dict[str, Dict[str, str]] = {
    "gross_total_income": {
        "reason": "Income added in processing, often a mismatch with Form 26AS, AIS or Form 16",
        "action": f"{RECTIFY} if the income was correctly reported; {REVISE} if income was missed",
        "source": "Sec. 143(1)(a)(vi); compare AIS / TIS and Form 26AS",
    },
    "deductions_via": {
        "reason": "Deduction under Chapter VI-A disallowed or reduced",
        "action": f"{RECTIFY} with proof if the claim is valid; otherwise {ACCEPT}",
        "source": "Sec. 143(1)(a)(ii)/(iv); Form 16 Part B, investment proofs",
    },
    "total_income": {
        "reason": "Total income recomputed (follows from income or deduction changes)",
        "action": "Resolve the underlying income / deduction flag first",
        "source": "Computation in the intimation",
    },
    "tax_on_total_income": {
        "reason": "Tax recomputed - check the tax regime and slab rates applied",
        "action": f"{RECTIFY} if a wrong regime or rate was applied",
        "source": "Sec. 115BAC option shown in the return; rate chart for the AY",
    },
    "rebate": {
        "reason": "Rebate under section 87A reduced or withdrawn",
        "action": f"{RECTIFY} if total income is within the rebate limit",
        "source": "Sec. 87A limits for the AY",
    },
    "cess": {
        "reason": "Cess recomputed (follows from tax change)",
        "action": "Resolve the tax flag first",
        "source": "Finance Act for the year",
    },
    "total_tax": {
        "reason": "Total tax recomputed (follows from income, tax or rebate change)",
        "action": "Resolve the underlying flag first",
        "source": "Computation in the intimation",
    },
    "tds": {
        "reason": "TDS credit not matched with Form 26AS",
        "action": f"Ask the deductor to file a correction TDS statement, then {RECTIFY}",
        "source": "Form 26AS / AIS; Form 16 / 16A",
    },
    "tcs": {
        "reason": "TCS credit not matched with Form 26AS",
        "action": f"Ask the collector to file a correction TCS statement, then {RECTIFY}",
        "source": "Form 26AS / AIS; Form 27D",
    },
    "advance_tax": {
        "reason": "Advance tax challan not matched (BSR code, date or serial number error)",
        "action": f"Check the challan details, then {RECTIFY}",
        "source": "Challan (CIN) and Form 26AS Part C",
    },
    "self_assessment_tax": {
        "reason": "Self-assessment tax challan not matched",
        "action": f"Check the challan details, then {RECTIFY}",
        "source": "Challan (CIN) and Form 26AS Part C",
    },
    "interest_234a": {
        "reason": "Interest for late filing added or recomputed",
        "action": f"Check the due date and filing date; {RECTIFY} if computed wrongly, else {ACCEPT}",
        "source": "Sec. 234A",
    },
    "interest_234b": {
        "reason": "Interest for short payment of advance tax added or recomputed",
        "action": f"Recompute; {RECTIFY} if the credit dates were missed, else {ACCEPT}",
        "source": "Sec. 234B",
    },
    "interest_234c": {
        "reason": "Interest for deferment of advance tax added or recomputed",
        "action": f"Recompute instalment-wise; {RECTIFY} if wrong, else {ACCEPT}",
        "source": "Sec. 234C",
    },
    "fee_234f": {
        "reason": "Late filing fee levied",
        "action": f"Check the filing date and income limit; {RECTIFY} if wrong, else {ACCEPT}",
        "source": "Sec. 234F",
    },
    "refund": {
        "reason": "Refund reduced / demand raised as a result of the other differences",
        "action": "Resolve the other flags; pay or dispute any demand on the portal",
        "source": "Intimation summary; portal 'Response to outstanding demand'",
    },
    "interest_on_refund": {
        "reason": "Interest on refund lower than expected",
        "action": f"Recompute from 1 April of the AY to the date of grant; {RECTIFY} if short",
        "source": "Sec. 244A",
    },
    "demand_set_off": {
        "reason": "Refund set off against an old outstanding demand",
        "action": f"{RESPOND}: agree, disagree or partly agree with the old demand",
        "source": "Sec. 245 notice; portal 'Response to outstanding demand'",
    },
}

FAVOURABLE_REASON = "Difference is in the taxpayer's favour"
FAVOURABLE_ACTION = f"Verify the reason; {ACCEPT} if correct (an error in your favour can be rectified later by the department)"

# ---------------------------------------------------------------------------
# Statuses
# ---------------------------------------------------------------------------
MATCHED = "Matched"
ADJUSTED = "Adjusted, action needed"
REFUND_PENDING = "Refund pending"
REFUND_RECEIVED = "Refund received"
SHORT_CREDIT = "Short credit"
CLOSED = "Closed"
STATUSES = [ADJUSTED, SHORT_CREDIT, REFUND_PENDING, REFUND_RECEIVED, MATCHED, CLOSED]


def _blank() -> Dict[str, float]:
    return {k: 0.0 for k in HEAD_KEYS}


@dataclass
class Case:
    """One client return. Uses a short reference instead of a PAN."""
    ref: str
    assessment_year: str
    itr_form: str = "ITR-1"
    date_filed: str = ""
    filed: Dict[str, float] = field(default_factory=_blank)
    processed: Dict[str, float] = field(default_factory=_blank)
    refund_credited: Optional[float] = None
    credit_date: str = ""
    refund_interest_received: float = 0.0
    closed: bool = False
    close_note: str = ""

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Case":
        d = dict(d)
        filed = _blank()
        filed.update({k: float(v or 0) for k, v in (d.pop("filed", {}) or {}).items() if k in filed})
        processed = _blank()
        processed.update({k: float(v or 0) for k, v in (d.pop("processed", {}) or {}).items() if k in processed})
        rc = d.pop("refund_credited", None)
        rc = None if rc in (None, "") else float(rc)
        known = {f for f in cls.__dataclass_fields__}
        d = {k: v for k, v in d.items() if k in known}
        return cls(filed=filed, processed=processed, refund_credited=rc, **d)


@dataclass
class Difference:
    head: str
    label: str
    group: str
    filed: float
    processed: float
    difference: float
    flagged: bool
    adverse: bool
    reason: str
    action: str
    source: str


def compare(case: Case) -> List[Difference]:
    """Return one Difference row per head."""
    rows = []
    for key in HEAD_KEYS:
        f = float(case.filed.get(key, 0) or 0)
        p = float(case.processed.get(key, 0) or 0)
        diff = round(p - f, 2)
        flagged = abs(diff) > TOLERANCE
        adverse = flagged and ((diff > 0) if HEAD_ADVERSE[key] == "up" else (diff < 0))
        if not flagged:
            reason, action, source = "", "", ""
        elif adverse:
            r = RULES[key]
            reason, action, source = r["reason"], r["action"], r["source"]
        else:
            reason, action, source = FAVOURABLE_REASON, FAVOURABLE_ACTION, RULES[key]["source"]
        rows.append(Difference(key, HEAD_LABELS[key], HEAD_GROUPS[key], f, p, diff,
                               flagged, adverse, reason, action, source))
    return rows


def flags(case: Case) -> List[Difference]:
    return [d for d in compare(case) if d.flagged]


def refund_shortfall(case: Case) -> float:
    """Intimation refund minus amount credited (0 if nothing due or not yet credited)."""
    due = max(case.processed.get("refund", 0) or 0, 0)
    if case.refund_credited is None:
        return 0.0
    return round(due - case.refund_credited, 2)


def status(case: Case) -> str:
    """One status per case. Order of precedence:
    Closed > Adjusted, action needed > Short credit > Refund pending > Refund received > Matched.
    """
    if case.closed:
        return CLOSED
    if flags(case):
        return ADJUSTED
    due = case.processed.get("refund", 0) or 0
    if due > TOLERANCE:
        if case.refund_credited is None or case.refund_credited <= 0:
            return REFUND_PENDING
        if due - case.refund_credited > TOLERANCE:
            return SHORT_CREDIT
        return REFUND_RECEIVED
    return MATCHED


def suggested_actions(case: Case) -> List[str]:
    """Distinct actions for the case, adverse flags first."""
    out: List[str] = []
    for d in sorted(flags(case), key=lambda x: not x.adverse):
        if d.action and d.action not in out:
            out.append(d.action)
    if status(case) == SHORT_CREDIT:
        out.append("Check the bank account and the refund status on the portal; raise a refund "
                   "re-issue request or grievance for the short credit")
    if status(case) == REFUND_PENDING:
        out.append("Watch the refund status on the portal; confirm the bank account is pre-validated")
    return out


def action_note(case: Case, ca_name: str = "[CA name]") -> str:
    """Draft text for a rectification request / response. The CA must review and edit it."""
    fl = [d for d in flags(case) if d.adverse]
    lines = [
        "DRAFT - FOR REVIEW BY THE CA BEFORE USE",
        "",
        "To: Centralised Processing Centre, Income Tax Department",
        f"Subject: Request for rectification under section 154 - Assessment Year {case.assessment_year}"
        f" - {case.itr_form} filed on {case.date_filed or '[date]'} (client ref {case.ref})",
        "",
        "Sir/Madam,",
        "",
        "The intimation under section 143(1) for the above return differs from the return as filed "
        "on the following heads:",
        "",
    ]
    if not fl:
        lines.append("  (No adverse differences found - no rectification appears to be needed.)")
    for i, d in enumerate(fl, 1):
        lines.append(f"  {i}. {d.label}: as filed Rs {d.filed:,.0f}; as processed Rs {d.processed:,.0f};"
                     f" difference Rs {d.difference:,.0f}.")
        lines.append(f"     Likely reason: {d.reason}.")
        lines.append(f"     Evidence to attach: {d.source}.")
    lines += [
        "",
        "We request that the intimation be rectified to allow the figures as filed, "
        "and that the consequential refund / demand be revised.",
        "",
        "Yours faithfully,",
        ca_name,
        "",
        "Note: section numbers refer to the Income-tax Act, 1961, which governs returns for "
        "AY 2026-27 and earlier. Check the corresponding provision of the Income-tax Act, 2025 "
        "for later tax years.",
    ]
    return "\n".join(lines)


def client_note(case: Case) -> str:
    """One-page plain-language note for the client."""
    st = status(case)
    fl = flags(case)
    due = case.processed.get("refund", 0) or 0
    lines = [
        f"Income-tax intimation summary - {case.ref} - AY {case.assessment_year}",
        "=" * 60,
        f"Return: {case.itr_form}, filed on {case.date_filed or '-'}",
        f"Status: {st}",
        "",
    ]
    if due > 0:
        lines.append(f"Refund as per the department: Rs {due:,.0f}")
    elif due < 0:
        lines.append(f"Tax payable as per the department: Rs {abs(due):,.0f}")
    else:
        lines.append("No refund and no tax payable as per the department.")
    if case.refund_credited is not None:
        lines.append(f"Refund received in bank: Rs {case.refund_credited:,.0f} on {case.credit_date or '-'}")
    lines.append("")
    if fl:
        lines.append("Differences from your return:")
        for d in fl:
            lines.append(f"  - {d.label}: Rs {d.filed:,.0f} filed, Rs {d.processed:,.0f} processed")
        lines.append("")
        lines.append("What we will do:")
        for a in suggested_actions(case):
            lines.append(f"  - {a}")
    else:
        lines.append("The department accepted your return as filed.")
        extra = suggested_actions(case)
        if extra:
            lines.append("")
            lines.append("What we will do:")
            lines += [f"  - {a}" for a in extra]
        else:
            lines.append("No action is needed from you.")
    lines += ["", "This note is for your information. Please contact us with any questions."]
    return "\n".join(lines)


def dashboard_counts(cases: List[Case]) -> Dict[str, int]:
    counts = {s: 0 for s in STATUSES}
    for c in cases:
        counts[status(c)] += 1
    return counts


# ---------------------------------------------------------------------------
# CSV import: one row per case. Columns: ref, assessment_year, itr_form,
# date_filed, refund_credited, credit_date, refund_interest_received,
# filed_<head>, processed_<head> for every head.
# ---------------------------------------------------------------------------
def csv_columns() -> List[str]:
    base = ["ref", "assessment_year", "itr_form", "date_filed",
            "refund_credited", "credit_date", "refund_interest_received"]
    return base + [f"filed_{k}" for k in HEAD_KEYS] + [f"processed_{k}" for k in HEAD_KEYS]


def case_from_row(row: Dict[str, object]) -> Case:
    def num(v):
        try:
            if v is None or (isinstance(v, float) and v != v) or str(v).strip() == "":
                return 0.0
            return float(v)
        except (TypeError, ValueError):
            return 0.0

    rc = row.get("refund_credited")
    rc = None if rc is None or str(rc).strip() in ("", "nan") else num(rc)
    return Case(
        ref=str(row.get("ref", "")).strip(),
        assessment_year=str(row.get("assessment_year", "")).strip(),
        itr_form=str(row.get("itr_form", "ITR-1")).strip(),
        date_filed=str(row.get("date_filed", "") or "").strip().replace("nan", ""),
        filed={k: num(row.get(f"filed_{k}")) for k in HEAD_KEYS},
        processed={k: num(row.get(f"processed_{k}")) for k in HEAD_KEYS},
        refund_credited=rc,
        credit_date=str(row.get("credit_date", "") or "").strip().replace("nan", ""),
        refund_interest_received=num(row.get("refund_interest_received")),
    )


def today() -> str:
    return date.today().isoformat()
