"""Safe rule expression evaluator using simpleeval (no eval/exec)."""

from __future__ import annotations

import ast
import logging
from datetime import date
from typing import Any, Dict, List, Set

from simpleeval import DEFAULT_FUNCTIONS, InvalidExpression, SimpleEval

from app.config import BORDERLINE_RATIO, STALE_RULE_DAYS
from app.models.client import ClientAssessmentInput
from app.models.rule import AssessmentSummary, ComplianceRule, EvaluationResult

logger = logging.getLogger(__name__)

SAFE_FUNCTIONS = {
    "min": min,
    "max": max,
    "abs": abs,
    "round": round,
    "len": len,
    "any": any,
    "all": all,
    "int": int,
    "float": float,
    "bool": bool,
}


def _extract_identifiers(expr: str) -> Set[str]:
    """Parse expression AST solely to list referenced variable names for auditability."""
    try:
        tree = ast.parse(expr, mode="eval")
    except SyntaxError:
        return set()
    return {
        node.id
        for node in ast.walk(tree)
        if isinstance(node, ast.Name) and node.id not in SAFE_FUNCTIONS and node.id not in {"True", "False", "None"}
    }


def _safe_eval_bool(expr: str, ctx: Dict[str, Any]) -> bool:
    """Evaluate a boolean rule expression safely via simpleeval."""
    evaluator = SimpleEval(functions={**DEFAULT_FUNCTIONS, **SAFE_FUNCTIONS}, names=ctx)
    try:
        result = evaluator.eval(expr)
        return bool(result)
    except (InvalidExpression, KeyError, TypeError, ValueError, ZeroDivisionError) as exc:
        logger.warning("Rule expression evaluation error for %r: %s", expr, exc)
        return False


def _format_value(val: Any) -> str:
    if isinstance(val, bool):
        return "Yes" if val else "No"
    if isinstance(val, float):
        if val >= 100_000:
            return f"INR {val:,.0f}"
        return f"{val:,.2f}"
    if isinstance(val, int):
        return f"{val:,}"
    if isinstance(val, list):
        return ", ".join(str(x) for x in val) if val else "None"
    if val is None:
        return "Missing"
    return str(val)


def evaluate_rule(rule: ComplianceRule, client: ClientAssessmentInput) -> EvaluationResult:
    """Evaluate a single ComplianceRule against a ClientAssessmentInput."""
    raw_ctx = client.to_eval_context()
    # Coalesce None numeric fields to 0 for safe comparison evaluation
    eval_ctx = {k: (0 if v is None else v) for k, v in raw_ctx.items()}

    referenced_vars = _extract_identifiers(rule.condition)
    triggered_inputs = {
        var: _format_value(raw_ctx[var])
        for var in sorted(referenced_vars)
        if var in raw_ctx
    }

    matched = _safe_eval_bool(rule.condition, eval_ctx)
    status = rule.result_type if matched else "Not Applicable"
    borderline_reasons: List[str] = []

    # Check threshold_checks for missing inputs or 10% borderline proximity
    for tc in rule.threshold_checks:
        actual = raw_ctx.get(tc.field)
        label = tc.label or tc.field

        if actual is None:
            # Determine whether this missing field could flip the rule outcome
            probe_val = tc.threshold + 1 if tc.operator in (">", ">=") else max(0.0, tc.threshold - 1)
            probe_ctx = {**eval_ctx, tc.field: probe_val}
            if _safe_eval_bool(rule.condition, probe_ctx) and not matched:
                status = "Review"
                borderline_reasons.append(
                    f"'{label}' is missing; cannot confirm applicability against threshold of "
                    f"{tc.threshold:,.0f} {tc.unit}."
                )
            continue

        if isinstance(actual, (int, float)) and tc.threshold > 1:
            lower = tc.threshold * (1.0 - BORDERLINE_RATIO)
            upper = tc.threshold * (1.0 + BORDERLINE_RATIO)
            if lower <= float(actual) <= upper:
                # Verify that the non-threshold part of the rule actually applies
                probe_val = tc.threshold + 1 if tc.operator in (">", ">=") else max(0.0, tc.threshold - 1)
                probe_ctx = {**eval_ctx, tc.field: probe_val}
                if matched or _safe_eval_bool(rule.condition, probe_ctx):
                    status = "Review"
                    direction = "above" if float(actual) >= tc.threshold else "below"
                    borderline_reasons.append(
                        f"{label} ({actual:,.0f} {tc.unit}) is within 10% {direction} the "
                        f"{tc.threshold:,.0f} {tc.unit} threshold."
                    )

    reg_gap = False
    if rule.registration_required and status in ("Mandatory", "Review"):
        reg_gap = not client.registrations.has_registration(rule.registration_ref)

    borderline_reason = " ".join(borderline_reasons) if borderline_reasons else None

    return EvaluationResult(
        rule_id=rule.id,
        act=rule.act,
        provision=rule.provision,
        provision_old=rule.provision_old,
        provision_new=rule.provision_new,
        title=rule.title,
        status=status,
        explanation=rule.explanation,
        action_required=rule.action_required,
        registration_required=rule.registration_required,
        registration_ref=rule.registration_ref,
        registration_gap=reg_gap,
        due_dates=rule.due_dates,
        frequency=rule.frequency,
        penalty_note=rule.penalty_note,
        triggered_inputs=triggered_inputs,
        borderline_reason=borderline_reason,
        verify_before_use=rule.verify_before_use,
        last_reviewed_date=rule.last_reviewed_date,
        source_notification=rule.source_notification,
    )


def evaluate_assessment(
    rules: List[ComplianceRule],
    client: ClientAssessmentInput,
) -> AssessmentSummary:
    """Evaluate all enabled rules for the client's FY and return an AssessmentSummary."""
    from .calendar_builder import build_compliance_calendar

    fy = client.entity.financial_year
    results: List[EvaluationResult] = []
    stale_count = 0

    for rule in rules:
        if not rule.enabled:
            continue
        if rule.optional_module and not client.include_optional_labour:
            continue
        if rule.applicable_for_FY and fy not in rule.applicable_for_FY:
            continue
        if rule.is_stale(max_days=STALE_RULE_DAYS):
            stale_count += 1
        results.append(evaluate_rule(rule, client))

    counts = {
        "Mandatory": sum(1 for r in results if r.status == "Mandatory"),
        "Voluntary": sum(1 for r in results if r.status == "Voluntary"),
        "Review": sum(1 for r in results if r.status == "Review"),
        "Not Applicable": sum(1 for r in results if r.status == "Not Applicable"),
    }

    # Unique registration gaps in order of appearance
    gaps: List[str] = []
    for r in results:
        if r.registration_gap and r.registration_ref and r.registration_ref not in gaps:
            gaps.append(r.registration_ref)

    calendar_items = build_compliance_calendar(results)

    return AssessmentSummary(
        client_name=client.entity.client_name,
        financial_year=fy,
        assessed_on=date.today().isoformat(),
        counts=counts,
        results=results,
        registration_gaps=gaps,
        calendar_items=calendar_items,
        stale_rules_count=stale_count,
    )
