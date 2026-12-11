"""Advisory claim-risk scores for Managers and AP.

The scores never approve, decline or block anything; they help reviewers decide where to look.
Employees do not see them. Only claim behaviour is used, never personal characteristics.

Employee claim-risk (0 to 100) combines transparent signals from the last 12 months:
    declines, policy exceptions, claimed amount higher than the receipt shows, AI type overridden,
    possible duplicates, amounts just under a limit, round amounts, and late submission.

Report decline likelihood is learned: once enough reports have been decided, a logistic regression
model is trained on report features and real Manager/AP outcomes, and predicts the probability that
a new report will be declined. Until then a weighted heuristic is used.
"""
from __future__ import annotations

import json
import logging
import math
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..config import MODEL_DIR
from ..duplicates import check_line
from ..models import (
    ACTIVE_STATUSES, DECLINED_STATUSES, LineItem, ModelRun, Report, ReportComment, User,
)
from ..policy import rules_for, to_decimal

log = logging.getLogger("expensezest.ai")
RISK_MODEL_PATH = MODEL_DIR / "risk_model.joblib"
MIN_DECIDED = 20

FEATURES = [
    ("exception_rate", 30, "lines above policy limits"),
    ("amount_mismatch_rate", 35, "claimed amounts higher than the receipt shows"),
    ("type_override_rate", 15, "expense types changed from the receipt's evident type"),
    ("duplicate_rate", 25, "possible duplicate lines"),
    ("near_limit_rate", 15, "amounts just under a policy limit"),
    ("round_amount_rate", 8, "round-number amounts"),
    ("late_rate", 7, "expenses claimed more than 60 days after the expense date"),
    ("prior_decline_rate", 30, "reports previously declined"),
]


@dataclass
class RiskResult:
    score: int
    band: str
    reasons: list[str] = field(default_factory=list)
    features: dict = field(default_factory=dict)
    basis: str = "heuristic"

    def as_dict(self) -> dict:
        return {"score": self.score, "band": self.band, "reasons": self.reasons, "basis": self.basis,
                "features": {k: round(v, 3) for k, v in self.features.items()}}


def _band(score: int) -> str:
    return "High" if score >= 60 else "Medium" if score >= 30 else "Low"


def _line_flags(db: Session, report: Report, li: LineItem) -> dict:
    amount = Decimal(li.amount_base or 0)
    # An exception backed by the Manager's approval email is legitimate; it counts for less
    exception = 0.0
    if li.policy_status == "Exception":
        exception = 0.25 if li.exception_attachment_id else 1.0
    flags = {"exception": exception, "mismatch": False, "override": False,
             "duplicate": False, "near_limit": False, "round": False, "late": False}
    pred = json.loads(li.predicted_fields_json or "{}") or {}
    receipt_amount = to_decimal(pred.get("amount"))
    if receipt_amount and li.amount and li.currency == pred.get("currency", li.currency):
        flags["mismatch"] = Decimal(li.amount) > receipt_amount * Decimal("1.01")
    if li.predicted_type_id and (li.predicted_confidence or 0) >= 0.7 and li.predicted_type_id != li.expense_type_id:
        flags["override"] = True
    dup = check_line(db, report, li)
    flags["duplicate"] = bool(dup.warnings or dup.blocks)
    if li.expense_type_id and li.expense_date and amount > 0 and not exception:
        for rule in rules_for(db, li.expense_type_id, li.expense_date):
            limit = to_decimal(rule.params.get("limit"))
            if rule.rule_type in ("per_claim_cap", "monthly_cap", "conditional_cap") and limit \
                    and rule.rule_type != "conditional_cap":
                if limit * Decimal("0.9") <= amount < limit:
                    flags["near_limit"] = True
    # A round amount is only a signal when the receipt does not show the same figure
    matches_receipt = receipt_amount is not None and li.amount is not None and Decimal(li.amount) == receipt_amount
    flags["round"] = amount >= 500 and amount % 100 == 0 and not matches_receipt
    if li.expense_date and report.submitted_at:
        flags["late"] = (report.submitted_at.date() - li.expense_date).days > 60
    return flags


def _rates(flag_rows: list[dict]) -> dict:
    n = len(flag_rows) or 1
    key = {"exception": "exception_rate", "mismatch": "amount_mismatch_rate", "override": "type_override_rate",
           "duplicate": "duplicate_rate", "near_limit": "near_limit_rate", "round": "round_amount_rate",
           "late": "late_rate"}
    return {key[k]: sum(float(r[k]) for r in flag_rows) / n for k in key}


def _prior_decline_rate(db: Session, employee_id: int, before: datetime | None = None) -> float:
    stmt = (select(ReportComment).join(Report, ReportComment.report_id == Report.id)
            .where(Report.employee_id == employee_id, ReportComment.decision.in_(["Approved", "Declined"])))
    if before:
        stmt = stmt.where(ReportComment.at < before)
    decisions = list(db.scalars(stmt).unique())
    if not decisions:
        return 0.0
    return sum(1 for d in decisions if d.decision == "Declined") / len(decisions)


def _heuristic(features: dict) -> tuple[int, list[str]]:
    raw = sum(features.get(k, 0) * w for k, w, _ in FEATURES)
    score = int(round(100 * (1 - math.exp(-raw / 25))))
    contrib = sorted(((features.get(k, 0) * w, k, label) for k, w, label in FEATURES), reverse=True)
    reasons = [f"{round(features[k] * 100)}% {label}" for c, k, label in contrib if c >= 2 and features.get(k)]
    return score, reasons[:4]


# ------------------------------------------------------------------ employee risk

def employee_risk(db: Session, user: User) -> RiskResult:
    since = datetime.now() - timedelta(days=365)
    reports = [r for r in db.scalars(select(Report).where(Report.employee_id == user.id,
                                                          Report.submission_count > 0)).unique()
               if (r.submitted_at or r.created_at) >= since]
    rows = [_line_flags(db, r, li) for r in reports for li in r.lines]
    features = _rates(rows)
    features["prior_decline_rate"] = _prior_decline_rate(db, user.id)
    score, reasons = _heuristic(features)
    if len(rows) < 3:
        reasons = ["Too little claim history for a reliable score"] + reasons
        score = min(score, 40)
    return RiskResult(score, _band(score), reasons or ["No risk signals found"], features)


# ------------------------------------------------------------------ report decline likelihood (learned)

def report_features(db: Session, report: Report) -> dict:
    rows = [_line_flags(db, report, li) for li in report.lines]
    f = _rates(rows)
    f["prior_decline_rate"] = _prior_decline_rate(db, report.employee_id, report.submitted_at)
    f["line_count"] = min(len(report.lines), 20) / 20
    total = float(report.total_base if hasattr(report, "total_base") else 0)
    f["log_total"] = min(math.log10(total + 1) / 6, 1.0)
    return f


def _feature_vector(f: dict) -> list[float]:
    keys = [k for k, _, _ in FEATURES] + ["line_count", "log_total"]
    return [float(f.get(k, 0)) for k in keys]


def train_risk_model(db: Session) -> ModelRun:
    decided = []
    for c in db.scalars(select(ReportComment).where(ReportComment.decision.in_(["Approved", "Declined"]))
                        .order_by(ReportComment.at)).unique():
        decided.append((c.report_id, c.decision == "Declined", c.at))
    # one label per report: declined if any decline, otherwise approved
    labels: dict[int, bool] = {}
    for rid, declined, _ in decided:
        labels[rid] = labels.get(rid, False) or declined
    run = ModelRun(kind="risk_model", trained_at=datetime.now(), samples=len(labels))
    positives = sum(labels.values())
    if len(labels) < MIN_DECIDED or positives < 3 or positives == len(labels):
        run.status = "insufficient_data"
        run.notes = (f"Needs at least {MIN_DECIDED} decided reports including 3 or more declines "
                     f"(has {len(labels)}, {positives} declined). Using the weighted heuristic meanwhile.")
        db.add(run)
        return run
    try:
        import joblib
        from sklearn.linear_model import LogisticRegression
        from sklearn.model_selection import cross_val_score

        X, y = [], []
        for rid, declined in labels.items():
            rep = db.get(Report, rid)
            if rep is None:
                continue
            X.append(_feature_vector(report_features(db, rep)))
            y.append(int(declined))
        model = LogisticRegression(max_iter=1000, class_weight="balanced")
        folds = min(5, positives, len(y) - positives)
        if folds >= 2:
            run.accuracy = float(cross_val_score(model, X, y, cv=folds, scoring="roc_auc").mean())
        model.fit(X, y)
        joblib.dump({"model": model, "samples": len(y)}, RISK_MODEL_PATH)
        run.status = "ok"
        run.notes = "Accuracy is cross-validated ROC AUC (0.5 = chance, 1.0 = perfect)."
    except Exception as exc:  # noqa: BLE001
        log.exception("Risk model training failed")
        run.status = "failed"
        run.notes = str(exc)[:500]
    db.add(run)
    return run


def report_risk(db: Session, report: Report) -> RiskResult:
    f = report_features(db, report)
    score, reasons = _heuristic(f)
    basis = "heuristic"
    if RISK_MODEL_PATH.exists():
        try:
            import joblib
            bundle = joblib.load(RISK_MODEL_PATH)
            prob = float(bundle["model"].predict_proba([_feature_vector(f)])[0][1])
            score = int(round(prob * 100))
            basis = f"learned from {bundle['samples']} past decisions"
        except Exception as exc:  # noqa: BLE001
            log.warning("Risk model unavailable: %s", exc)
    return RiskResult(score, _band(score), reasons or ["No risk signals in this report"], f, basis)


def is_reviewable(report: Report) -> bool:
    return report.status in ACTIVE_STATUSES or report.status in DECLINED_STATUSES
