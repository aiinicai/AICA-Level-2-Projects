"""Rule, evaluation result, and document checklist Pydantic models."""

from __future__ import annotations

from datetime import date
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field


ResultType = Literal["Mandatory", "Voluntary", "Not Applicable", "Review"]
FrequencyType = Literal[
    "One-time", "Monthly", "Quarterly", "Half-Yearly", "Annual", "Event-based"
]


class ThresholdCheck(BaseModel):
    """Defines a numeric threshold used for 10% borderline detection and explanation."""

    field: str
    operator: Literal[">=", ">", "<=", "<"] = ">="
    threshold: float
    unit: str = "INR"
    label: str = ""


class ComplianceRule(BaseModel):
    """Schema for a single compliance rule stored in JSON."""

    id: str
    act: str
    provision: str
    provision_old: Optional[str] = None
    provision_new: Optional[str] = None
    applicable_for_FY: List[str] = Field(default_factory=lambda: ["2024-25", "2025-26", "2026-27"])
    title: str
    condition: str
    threshold_checks: List[ThresholdCheck] = Field(default_factory=list)
    result_type: ResultType = "Mandatory"
    explanation: str
    action_required: str
    registration_required: bool = False
    registration_ref: str = ""
    due_dates: str = ""
    frequency: FrequencyType = "Annual"
    penalty_note: str = ""
    effective_from: str = "2024-04-01"
    effective_to: Optional[str] = None
    source_notification: str = ""
    last_reviewed_date: str = "2026-04-01"
    verify_before_use: bool = True
    enabled: bool = True
    optional_module: bool = False

    def is_stale(self, reference_date: Optional[date] = None, max_days: int = 180) -> bool:
        """Return True if last_reviewed_date is older than max_days."""
        ref = reference_date or date.today()
        try:
            reviewed = date.fromisoformat(self.last_reviewed_date)
            return (ref - reviewed).days > max_days
        except ValueError:
            return True


class EvaluationResult(BaseModel):
    """Result of evaluating a single ComplianceRule against a client profile."""

    rule_id: str
    act: str
    provision: str
    provision_old: Optional[str] = None
    provision_new: Optional[str] = None
    title: str
    status: ResultType
    explanation: str
    action_required: str
    registration_required: bool
    registration_ref: str
    registration_gap: bool = False
    due_dates: str
    frequency: str
    penalty_note: str
    triggered_inputs: Dict[str, Any] = Field(default_factory=dict)
    borderline_reason: Optional[str] = None
    verify_before_use: bool = True
    last_reviewed_date: str = ""
    source_notification: str = ""


class DocumentChecklist(BaseModel):
    """Registration document checklist loaded from documents.json."""

    registration_ref: str
    registration_name: str
    portal_name: str
    form_number: str
    timeline: str
    govt_fee_note: str
    documents_by_constitution: Dict[str, List[str]] = Field(default_factory=dict)
    common_documents: List[str] = Field(default_factory=list)

    def get_documents(self, constitution: str) -> List[str]:
        specific = self.documents_by_constitution.get(
            constitution, self.documents_by_constitution.get("default", [])
        )
        # Deduplicate while preserving order
        seen = set()
        combined: List[str] = []
        for doc in [*specific, *self.common_documents]:
            if doc not in seen:
                seen.add(doc)
                combined.append(doc)
        return combined


class AssessmentSummary(BaseModel):
    """Aggregated evaluation output for a client."""

    client_name: str
    financial_year: str
    assessed_on: str
    counts: Dict[str, int]
    results: List[EvaluationResult]
    registration_gaps: List[str]
    calendar_items: List[Dict[str, str]]
    stale_rules_count: int = 0
