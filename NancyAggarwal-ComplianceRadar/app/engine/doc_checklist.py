"""Document checklist loader and gap-filtering helper."""

from __future__ import annotations

import json
import logging
from typing import Dict, List

from app.config import RULES_DIR
from app.models.rule import DocumentChecklist

logger = logging.getLogger(__name__)


def load_document_checklists() -> Dict[str, DocumentChecklist]:
    """Load registration document checklists from rules/documents.json."""
    path = RULES_DIR / "documents.json"
    if not path.exists():
        logger.warning("documents.json not found at %s", path)
        return {}
    raw = json.loads(path.read_text(encoding="utf-8"))
    result: Dict[str, DocumentChecklist] = {}
    for item in raw:
        dc = DocumentChecklist.model_validate(item)
        result[dc.registration_ref] = dc
    return result


def get_gap_checklists(registration_gaps: List[str]) -> List[DocumentChecklist]:
    """Return DocumentChecklist objects for each missing registration in order."""
    all_checklists = load_document_checklists()
    return [all_checklists[ref] for ref in registration_gaps if ref in all_checklists]
