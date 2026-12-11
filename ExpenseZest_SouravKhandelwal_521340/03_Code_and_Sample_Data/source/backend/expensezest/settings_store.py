"""Admin-editable settings stored in the database, with defaults.

Each ExpenseZest installation serves one organization; its name, currency, colours and logo live here.
"""
from __future__ import annotations

from sqlalchemy.orm import Session

from .models import Setting

# The default theme uses the palette of the organization deploying this installation; each
# installation can change it in Admin > Organization.
DEFAULT_THEME = {
    "primary": "#002868", "accent": "#4670C0", "soft": "#9CC3E5", "neutral": "#A7A79C",
    "success": "#46C070", "danger": "#FF9797", "warning": "#FFE699",
}

DEFAULTS: dict[str, tuple[str, str, str]] = {
    # key: (default, label, group)
    "org.name": ("My Organization", "Organization name", "organization"),
    "org.short_name": ("", "Short name shown in the header (optional)", "organization"),
    "org.base_currency": ("INR", "Base currency (all limits and exports)", "organization"),
    "org.currencies": ("INR,USD", "Currencies employees may claim in (comma-separated)", "organization"),
    "org.locale": ("en-IN", "Number and date format (for example en-IN, en-US, en-GB)", "organization"),
    "theme.primary": (DEFAULT_THEME["primary"], "Primary colour", "theme"),
    "theme.accent": (DEFAULT_THEME["accent"], "Accent colour", "theme"),
    "theme.soft": (DEFAULT_THEME["soft"], "Soft background colour", "theme"),
    "theme.neutral": (DEFAULT_THEME["neutral"], "Neutral colour", "theme"),
    "theme.success": (DEFAULT_THEME["success"], "Approved colour", "theme"),
    "theme.danger": (DEFAULT_THEME["danger"], "Rejected colour", "theme"),
    "theme.warning": (DEFAULT_THEME["warning"], "Exception colour", "theme"),
    "export.tally_enabled": ("1", "Generate Tally Prime XML on AP approval (1 = yes, 0 = Excel only)", "export"),
    "tally.payable_ledger": ("Payable to Employee", "Default employee payable ledger", "export"),
    "tally.payable_bill_type": ("New Ref", "Bill type for the employee payable reference", "export"),
    "tally.payable_bill_format": ("{name} Claim", "Employee payable bill reference format", "export"),
    "tally.expense_bill_type": ("Agst Ref", "Bill type for expense-line references (types with a suffix)", "export"),
    "tally.cost_category": ("Primary Cost Category", "Tally cost category", "export"),
    "tally.narration_template": (
        "Reimbursement claim for {employee} towards {types} {period}, report {report}.",
        "Narration template ({employee}, {types}, {period}, {from_month}, {to_month}, {report}, {title})",
        "export",
    ),
    "tally.transfer_narration_suffix": (
        " Transferred from {branch} branch.", "Suffix added to the payment-branch transfer voucher narration",
        "export"),
    "workflow.ap_self_approval": ("0", "Allow an AP user to approve their own report (1 = yes)", "workflow"),
    "retention.years": ("8", "Retention period for claims and attachments, in years", "workflow"),
    "ai.enabled": ("1", "Read receipts and suggest the expense type (1 = on)", "ai"),
    "ai.autofill_confidence": ("0.55", "Minimum confidence to pre-select a predicted expense type (0 to 1)", "ai"),
    "ai.retrain_every": ("20", "Retrain the models automatically after this many new confirmed lines", "ai"),
    "setup.complete": ("0", "First-run setup completed", "system"),
}


def get_setting(db: Session, key: str) -> str:
    row = db.get(Setting, key)
    if row is not None:
        return row.value
    return DEFAULTS.get(key, ("", "", ""))[0]


def set_setting(db: Session, key: str, value: str) -> None:
    row = db.get(Setting, key)
    if row is None:
        db.add(Setting(key=key, value=value))
    else:
        row.value = value


def base_currency(db: Session) -> str:
    return (get_setting(db, "org.base_currency") or "INR").upper()


def org_profile(db: Session) -> dict:
    return {
        "name": get_setting(db, "org.name"),
        "short_name": get_setting(db, "org.short_name"),
        "base_currency": base_currency(db),
        "currencies": [c.strip().upper() for c in get_setting(db, "org.currencies").split(",") if c.strip()],
        "locale": get_setting(db, "org.locale"),
        "theme": {k.split(".", 1)[1]: get_setting(db, k) for k in DEFAULTS if k.startswith("theme.")},
        "tally_enabled": get_setting(db, "export.tally_enabled") == "1",
        "ai_enabled": get_setting(db, "ai.enabled") == "1",
    }
