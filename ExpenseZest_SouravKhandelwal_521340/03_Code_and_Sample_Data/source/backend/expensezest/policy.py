"""Policy engine.

All limits live in the policy_rules table. Rules are effective-dated and typed:

monthly_cap      {"limit": 250}
per_claim_cap    {"limit": 2500}
frequency        {"months": 24}                 months 0 = one time only
conditional_cap  {"conditions": [...], "limit": 1000, "period": "month" | "claim"}
allowed_value    {"field": "travel_class", "allowed": ["Economy"], "conditions": [...]}
required_field   {"field": "invoice_in_own_name", "value": "Yes"}   value optional

A condition is {"field": <line field key or employee.is_short_term / employee.is_director / branch>,
                "op": "==" | "!=" | "<" | "<=" | ">" | ">=" | "in", "value": ...}.
All conditions in a rule must match (AND).
"""
from __future__ import annotations

import calendar
import json
from dataclasses import asdict, dataclass, field
from datetime import date
from decimal import Decimal, InvalidOperation

from sqlalchemy import and_, or_, select
from sqlalchemy.orm import Session

from .settings_store import base_currency
from .models import (
    ACTIVE_STATUSES, HistoricalClaim, LineItem, PolicyRule, Report,
)

RULE_TYPES = {
    "monthly_cap": "Monthly cap",
    "per_claim_cap": "Per-claim cap",
    "frequency": "Frequency limit",
    "conditional_cap": "Conditional cap",
    "allowed_value": "Allowed-value check",
    "required_field": "Required-field check",
}
OPERATORS = ["==", "!=", "<", "<=", ">", ">=", "in"]

COMPLIANT = "Compliant"
EXCEPTION = "Exception"
INCOMPLETE = "Incomplete"


# ------------------------------------------------------------------ helpers

def add_months(d: date, months: int) -> date:
    m = d.month - 1 + months
    y = d.year + m // 12
    m = m % 12 + 1
    return date(y, m, min(d.day, calendar.monthrange(y, m)[1]))


def to_decimal(value) -> Decimal | None:
    if value is None or value == "":
        return None
    try:
        return Decimal(str(value).replace(",", "").strip())
    except (InvalidOperation, ValueError):
        return None


def fmt_money(value: Decimal | None) -> str:
    if value is None:
        return "-"
    q = Decimal(value).quantize(Decimal("0.01"))
    sign = "-" if q < 0 else ""
    q = abs(q)
    whole, frac = f"{q:.2f}".split(".")
    # Indian digit grouping
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}{whole}.{frac}"


def _compare(left, op: str, right) -> bool:
    if op == "in":
        options = right if isinstance(right, list) else [x.strip() for x in str(right).split(",")]
        return str(left) in [str(o) for o in options]
    ld, rd = to_decimal(left), to_decimal(right)
    if ld is not None and rd is not None:
        a, b = ld, rd
    else:
        a, b = str(left if left is not None else "").strip().lower(), str(right).strip().lower()
        if op not in ("==", "!="):
            return False
    return {
        "==": a == b, "!=": a != b, "<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b,
    }.get(op, False)


def _field_value(ctx: dict, key: str):
    if key.startswith("employee."):
        return ctx["employee"].get(key.split(".", 1)[1])
    if key == "branch":
        return ctx.get("branch")
    return ctx["extra"].get(key)


def conditions_match(conditions: list[dict] | None, ctx: dict) -> bool:
    for c in conditions or []:
        val = _field_value(ctx, c.get("field", ""))
        if isinstance(val, bool):
            val = "Yes" if val else "No"
        if val is None or val == "":
            return False
        if not _compare(val, c.get("op", "=="), c.get("value")):
            return False
    return True


def describe_conditions(conditions: list[dict] | None) -> str:
    if not conditions:
        return ""
    return " and ".join(f"{c.get('field')} {c.get('op')} {c.get('value')}" for c in conditions)


def rules_for(db: Session, expense_type_id: int, on: date) -> list[PolicyRule]:
    stmt = select(PolicyRule).where(
        PolicyRule.expense_type_id == expense_type_id,
        PolicyRule.active.is_(True),
        PolicyRule.effective_from <= on,
        or_(PolicyRule.effective_to.is_(None), PolicyRule.effective_to >= on),
    ).order_by(PolicyRule.id)
    return list(db.scalars(stmt))


# ------------------------------------------------------------------ results

@dataclass
class Breach:
    rule_id: int
    rule_type: str
    message: str
    limit: str | None = None
    excess: str | None = None


@dataclass
class LineResult:
    status: str
    missing: list[str] = field(default_factory=list)
    breaches: list[Breach] = field(default_factory=list)
    excess: Decimal | None = None

    def to_json(self) -> str:
        return json.dumps({
            "status": self.status,
            "missing": self.missing,
            "breaches": [asdict(b) for b in self.breaches],
            "excess": str(self.excess) if self.excess is not None else None,
        })


# ------------------------------------------------------------------ completeness

def missing_fields(line: LineItem) -> list[str]:
    missing = []
    if not line.expense_type_id:
        missing.append("Expense type")
    if not line.expense_date:
        missing.append("Expense date")
    if not (line.invoice_number or "").strip():
        missing.append("Invoice number")
    if not line.invoice_date:
        missing.append("Invoice date")
    if line.amount is None or line.amount <= 0:
        missing.append("Amount")
    if line.currency == "USD" and (line.exchange_rate is None or line.exchange_rate <= 0):
        missing.append("Exchange rate")
    if not (line.purpose or "").strip():
        missing.append("Purpose or comment")
    if not line.attachment_id:
        missing.append("Receipt attachment")
    if line.expense_type is not None:
        extra = line.extra
        for f in line.expense_type.fields:
            if f.get("required") and str(extra.get(f["key"], "")).strip() == "":
                missing.append(f.get("label", f["key"]))
    return missing


# ------------------------------------------------------------------ prior claims

@dataclass
class PriorClaim:
    expense_date: date
    amount_base: Decimal
    source: str


def prior_claims(db: Session, employee_id: int, expense_type_id: int, exclude_report_id: int | None) -> list[PriorClaim]:
    """Non-declined submitted claims in other reports plus uploaded historical claims."""
    out: list[PriorClaim] = []
    stmt = (
        select(LineItem.expense_date, LineItem.amount_base, Report.id)
        .join(Report, LineItem.report_id == Report.id)
        .where(
            Report.employee_id == employee_id,
            LineItem.expense_type_id == expense_type_id,
            Report.status.in_(ACTIVE_STATUSES),
            LineItem.expense_date.is_not(None),
        )
    )
    if exclude_report_id is not None:
        stmt = stmt.where(Report.id != exclude_report_id)
    for d, amt, rid in db.execute(stmt):
        out.append(PriorClaim(d, amt or Decimal("0"), f"EXP-{rid:05d}"))
    hstmt = select(HistoricalClaim).where(and_(
        HistoricalClaim.employee_id == employee_id, HistoricalClaim.expense_type_id == expense_type_id))
    for h in db.scalars(hstmt):
        out.append(PriorClaim(h.expense_date, h.amount_base or Decimal("0"), "historical"))
    return out


# ------------------------------------------------------------------ evaluation

def _same_month(a: date, b: date) -> bool:
    return a.year == b.year and a.month == b.month


def evaluate_report(db: Session, report: Report) -> dict[int, LineResult]:
    """Evaluate every line in a report. Lines are processed in expense-date order so that
    monthly caps and frequency limits account for earlier lines in the same report."""
    employee = report.employee
    ctx_employee = {
        "is_short_term": employee.is_short_term,
        "is_director": employee.is_director,
    }
    branch = report.branch.name if report.branch else ""
    cur = base_currency(db)
    results: dict[int, LineResult] = {}
    prior_cache: dict[int, list[PriorClaim]] = {}
    processed: list[LineItem] = []

    ordered = sorted(report.lines, key=lambda li: (li.expense_date or date.max, li.id or 0))
    for line in ordered:
        missing = missing_fields(line)
        if not line.expense_type_id or not line.expense_date or line.amount_base is None:
            results[line.id] = LineResult(INCOMPLETE, missing)
            continue

        tid = line.expense_type_id
        if tid not in prior_cache:
            prior_cache[tid] = prior_claims(db, report.employee_id, tid, report.id)
        earlier_same_report = [
            PriorClaim(p.expense_date, p.amount_base or Decimal("0"), "this report")
            for p in processed if p.expense_type_id == tid and p.expense_date
        ]
        priors = prior_cache[tid] + earlier_same_report
        amount = Decimal(line.amount_base)
        d = line.expense_date
        ctx = {"extra": line.extra, "employee": ctx_employee, "branch": branch}
        breaches: list[Breach] = []
        excesses: list[Decimal] = []

        def month_used() -> Decimal:
            return sum((p.amount_base for p in priors if _same_month(p.expense_date, d)), Decimal("0"))

        for rule in rules_for(db, tid, d):
            p = rule.params
            rt = rule.rule_type
            if rt == "monthly_cap" or (rt == "conditional_cap" and p.get("period", "month") == "month"):
                if rt == "conditional_cap" and not conditions_match(p.get("conditions"), ctx):
                    continue
                limit = to_decimal(p.get("limit"))
                if limit is None:
                    continue
                used = month_used()
                available = max(limit - used, Decimal("0"))
                if amount > available:
                    excess = amount - available
                    cond = describe_conditions(p.get("conditions"))
                    head = rule.description or f"Monthly limit {cur} {fmt_money(limit)}{' when ' + cond if cond else ''}"
                    msg = f"{head}. Already claimed for {d.strftime('%b %Y')}: {cur} {fmt_money(used)}."
                    breaches.append(Breach(rule.id, rt, msg, str(limit), str(excess)))
                    excesses.append(excess)
            elif rt == "per_claim_cap" or rt == "conditional_cap":
                if rt == "conditional_cap" and not conditions_match(p.get("conditions"), ctx):
                    continue
                limit = to_decimal(p.get("limit"))
                if limit is None or amount <= limit:
                    continue
                excess = amount - limit
                cond = describe_conditions(p.get("conditions"))
                msg = (rule.description + "." if rule.description else
                       f"Per-claim limit {cur} {fmt_money(limit)}{' when ' + cond if cond else ''}.")
                breaches.append(Breach(rule.id, rt, msg, str(limit), str(excess)))
                excesses.append(excess)
            elif rt == "frequency":
                months = int(p.get("months") or 0)
                if months <= 0:
                    hits = priors
                    window_text = "one time only"
                else:
                    lo, hi = add_months(d, -months), add_months(d, months)
                    hits = [c for c in priors if lo < c.expense_date < hi]
                    window_text = f"once every {months} months"
                if hits:
                    last = max(hits, key=lambda c: c.expense_date)
                    msg = (f"Allowed {window_text}; previous claim dated "
                           f"{last.expense_date.strftime('%d %b %Y')} ({last.source}).")
                    breaches.append(Breach(rule.id, rt, msg, None, str(amount)))
                    excesses.append(amount)
            elif rt == "allowed_value":
                if not conditions_match(p.get("conditions"), ctx):
                    continue
                key = p.get("field", "")
                val = _field_value(ctx, key)
                allowed = [str(a) for a in p.get("allowed", [])]
                if val not in (None, "") and str(val) not in allowed:
                    cond = describe_conditions(p.get("conditions"))
                    msg = (f"{val} is not permitted. {rule.description}." if rule.description else
                           f"{val} is not permitted{' when ' + cond if cond else ''}; allowed: {', '.join(allowed)}.")
                    breaches.append(Breach(rule.id, rt, msg, ", ".join(allowed), None))
            elif rt == "required_field":
                key = p.get("field", "")
                val = _field_value(ctx, key)
                expected = p.get("value")
                ok = (str(val).strip() != "" and val is not None) if expected in (None, "") else (
                    str(val).strip().lower() == str(expected).strip().lower())
                if not ok:
                    msg = rule.description or (f"{key} must be {expected}." if expected else f"{key} is required.")
                    breaches.append(Breach(rule.id, rt, msg, None, None))

        processed.append(line)
        if missing:
            status = INCOMPLETE
        elif breaches:
            status = EXCEPTION
        else:
            status = COMPLIANT
        results[line.id] = LineResult(status, missing, breaches, max(excesses) if excesses else None)
    return results


def apply_results(report: Report, results: dict[int, LineResult]) -> None:
    for line in report.lines:
        res = results.get(line.id)
        if res is None:
            continue
        line.policy_status = res.status
        line.policy_detail_json = res.to_json()
        line.excess_base = res.excess
