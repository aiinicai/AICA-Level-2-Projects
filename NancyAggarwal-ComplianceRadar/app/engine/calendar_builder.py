"""Build a structured Compliance Calendar from evaluation results."""

from __future__ import annotations

from typing import Dict, List

from app.models.rule import EvaluationResult

FREQUENCY_ORDER = {
    "Monthly": 1,
    "Quarterly": 2,
    "Half-Yearly": 3,
    "Annual": 4,
    "Event-based": 5,
    "One-time": 6,
}


def build_compliance_calendar(results: List[EvaluationResult]) -> List[Dict[str, str]]:
    """Extract recurring and actionable due-date entries for Mandatory and Review items."""
    items: List[Dict[str, str]] = []
    for r in results:
        if r.status not in ("Mandatory", "Review", "Voluntary"):
            continue
        if not r.due_dates:
            continue
        items.append(
            {
                "frequency": r.frequency,
                "act": r.act,
                "title": r.title,
                "provision": r.provision,
                "due_dates": r.due_dates,
                "status": r.status,
            }
        )

    items.sort(key=lambda x: (FREQUENCY_ORDER.get(x["frequency"], 99), x["act"], x["title"]))
    return items
