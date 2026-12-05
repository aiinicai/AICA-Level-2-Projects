"""Which forms the app supports today, and which are on the roadmap."""
from __future__ import annotations

from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent

ACTIVE = {
    # form id : package folder
    "CHG-1": "chg1",
    "CHG-4": "chg4",
    "PAS-6": "pas6",
    "MSME-1": "msme1",
    "DPT-3": "dpt3",
}

UPCOMING = [
    {"form": "CHG-9", "what": "Creation / modification of charge for debentures",
     "checks": "Debenture trust deed vs form; trustee details; amount and security cover"},
    {"form": "DIR-12", "what": "Appointment / cessation of directors and KMP",
     "checks": "DIN, dates and designation vs board resolution, DIR-2 consent and DIR-8"},
    {"form": "MGT-14", "what": "Filing of resolutions with the Registrar",
     "checks": "Resolution text and date vs notice / minutes; 30-day timeline; Sec 117(3) applicability"},
    {"form": "PAS-3", "what": "Return of allotment",
     "checks": "Allotment list totals vs form; consideration received vs bank statement; 15-day timeline"},
    {"form": "AOC-4", "what": "Filing of financial statements",
     "checks": "Balance sheet and P&L figures vs XBRL / audited accounts; auditor details; AGM date"},
    {"form": "MGT-7 / 7A", "what": "Annual return",
     "checks": "Shareholding vs register of members; meetings; director details vs MCA master data"},
    {"form": "ADT-1", "what": "Appointment of auditor",
     "checks": "Auditor consent and eligibility certificate vs form; term; AGM resolution"},
    {"form": "INC-22 / INC-20A", "what": "Registered office / commencement of business",
     "checks": "Address proof and utility bill vs form; geo-tagging data"},
    {"form": "LLP Form 8 / 11", "what": "LLP statement of account & solvency / annual return",
     "checks": "Contribution and partner details vs LLP agreement and financials"},
]


def spec(form_id: str) -> dict:
    with open(HERE / ACTIVE[form_id] / "spec.yaml", encoding="utf-8") as f:
        return yaml.safe_load(f)


def is_built(form_id: str) -> bool:
    return (HERE / ACTIVE[form_id] / "checks.py").exists() and (HERE / ACTIVE[form_id] / "spec.yaml").exists()


def checker(form_id: str):
    import importlib
    return importlib.import_module(f"forms.{ACTIVE[form_id]}.checks")


def ai_checker(form_id: str):
    """forms/<x>/ai_checks.py if the form has AI checks, else None."""
    import importlib
    if not (HERE / ACTIVE[form_id] / "ai_checks.py").exists():
        return None
    return importlib.import_module(f"forms.{ACTIVE[form_id]}.ai_checks")


def field_labels(form_id: str) -> dict:
    import importlib
    try:
        return getattr(importlib.import_module(f"forms.{ACTIVE[form_id]}.parser"), "FIELD_LABELS", {})
    except Exception:
        return {}
