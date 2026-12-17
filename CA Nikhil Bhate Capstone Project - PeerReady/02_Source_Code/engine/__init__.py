"""PeerReady – Peer Review Readiness Assessor (ICAI AICA Level 2 capstone)."""
from .loader import load_config, load_dataset
from .ai import map_manual, classify_documents, template_summary, ai_summary, describe, DOC_TYPE_LABELS
from .assess import run_assessment, findings_frame, remediation_plan, select_sample

__version__ = "1.1.0"
