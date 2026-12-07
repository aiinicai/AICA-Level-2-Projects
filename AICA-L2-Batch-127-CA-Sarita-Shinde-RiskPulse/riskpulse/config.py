"""Settings and rules. Everything the engine decides on is visible here."""
from dataclasses import dataclass
from datetime import date

COMPANY = "Northgate Manufacturing & Trading Ltd (fictional)"

# Currency is only a DISPLAY LABEL. The demo amounts are dummy and are not converted.
CURRENCIES = ["USD", "OMR", "AED", "SAR", "INR", "GBP", "EUR"]
CUR = {"code": "USD"}


def cur() -> str:
    return CUR["code"]

SHEETS = {
    "Risks": ["risk_id", "risk", "area", "owner", "likelihood", "impact", "key_controls", "last_tested"],
    "AuditPlan": ["audit_id", "title", "risk_id", "planned_quarter", "priority", "hours"],
    "Employees": ["emp_id", "name", "dept", "job", "status", "bank_account", "exit_date"],
    "Leave": ["leave_id", "emp_id", "start", "end", "type", "approved_by"],
    "Delegations": ["deleg_id", "primary_emp", "delegate_emp", "scope", "valid_from", "valid_to"],
    "Payroll": ["pay_id", "emp_id", "month", "net_pay", "bank_account"],
    "Badge": ["emp_id", "month", "days_present"],
    "Users": ["user_id", "emp_id", "rights", "primary_for", "compensating_control"],
    "Vendors": ["vendor_id", "name", "bank_account"],
    "VendorChanges": ["change_id", "vendor_id", "date", "field", "old_value", "new_value", "changed_by",
                      "approved_by", "callback_verified"],
    "POs": ["po_no", "date", "vendor_id", "buyer", "amount", "approved_by"],
    "Payments": ["pay_id", "date", "vendor_id", "amount", "bank_account", "approved_by", "po_no"],
    "InvAdjustments": ["adj_id", "timestamp", "item", "qty", "value", "posted_by", "reason"],
    "StockCounts": ["count_id", "date", "location"],
    "SalesOrders": ["so_no", "date", "customer", "amount", "credit_limit_override", "approved_by"],
    "CreditNotes": ["cn_no", "date", "customer", "so_ref", "amount"],
    "Expenses": ["claim_id", "emp_id", "date", "amount", "merchant", "category", "approved_by"],
    "Licences": ["licence_id", "name", "authority", "expiry_date"],
    "Accounts": ["account_id", "emp_id", "type", "privileged", "mfa_enabled", "mfa_exception", "status", "created_date"],
    "AccessLog": ["event_id", "timestamp", "account_id", "system", "location", "result"],
    "DataAccess": ["access_id", "timestamp", "account_id", "system", "dataset", "action", "records", "ticket"],
    "Incidents": ["incident_id", "detected_at", "type", "personal_data", "records_affected", "regulator_notified_at",
                  "customers_notified_at", "linked_account"],
    "DSR": ["request_id", "received_date", "request_type", "due_date", "closed_date", "extension_note"],
    "Retention": ["dataset", "owner", "retention_years", "oldest_record_date", "records_over_retention", "hold_note"],
}
DATE_COLS = {"Risks": ["last_tested"], "Leave": ["start", "end"], "Delegations": ["valid_from", "valid_to"],
             "VendorChanges": ["date"], "POs": ["date"], "Payments": ["date"], "InvAdjustments": ["timestamp"],
             "StockCounts": ["date"], "SalesOrders": ["date"], "CreditNotes": ["date"], "Expenses": ["date"],
             "Licences": ["expiry_date"], "Employees": ["exit_date"], "Accounts": ["created_date"], "AccessLog": ["timestamp"],
             "DataAccess": ["timestamp"], "Incidents": ["detected_at", "regulator_notified_at", "customers_notified_at"],
             "DSR": ["received_date", "due_date", "closed_date"], "Retention": ["oldest_record_date"]}

# Which departments are the business owners of each system's personal data
SYSTEM_OWNERS = {"CRM": {"Sales"}, "HRIS": {"HR"}, "Payroll": {"HR", "Finance"}}

# Pairs of rights that should not sit with one person
CONFLICTS = [({"receive_goods", "issue_goods"}, {"post_inventory_adjust"}),
             ({"vendor_maintain"}, {"approve_payment"}), ({"vendor_maintain"}, {"system_admin"}),
             ({"create_po"}, {"vendor_maintain"}), ({"payroll_maintain"}, {"approve_payment"})]

RATINGS = [("Low", 1, 7), ("Medium", 8, 14), ("High", 15, 19), ("Critical", 20, 25)]
DEPTH_NAMES = {1: "Baseline", 2: "Standard", 3: "Deep"}
FREQUENCY_DAYS = {1: 365, 2: 90, 3: 30}
FREQUENCY_NAMES = {1: "Annual", 2: "Quarterly", 3: "Monthly"}


def rating_of(score: int) -> str:
    for name, lo, hi in RATINGS:
        if lo <= score <= hi:
            return name
    return "Critical"


def depth_of(score: int) -> int:
    """Low = baseline, Medium = standard, High/Critical = deep."""
    return 1 if score <= 7 else 2 if score <= 14 else 3


@dataclass
class Params:
    as_of: date = date(2025, 12, 31)
    po_limit: float = 10000.0           # POs at or above this need the procurement manager
    near_band: float = 0.90             # 'just below the limit' = 90% to 100%
    burst_min: int = 3                  # near-limit documents that make a burst
    burst_window_days: int = 14
    dup_window_days: int = 14
    writeoff_threshold: float = 5000.0
    night_start: int = 22               # night = 22:00 to 04:59
    night_end: int = 5
    precount_days: int = 5
    bank_change_pay_days: int = 7
    ghost_months: int = 3
    ghost_leave_cover: float = 0.8
    reversal_share: float = 0.8
    reversal_days: int = 45
    override_repeat: int = 3
    licence_warning_days: int = 60
    materiality: float = 25000.0        # exposure that counts as material
    records_material: int = 1000        # personal records involved that count as material
    currency: str = "USD"               # display label only
    failed_burst_count: int = 8         # failed logins ...
    failed_burst_minutes: int = 15      # ... within this many minutes
    new_location_min_logins: int = 10   # an account needs this many past logins before a place can count as 'new'
    sensitive_systems: tuple = ("ERP", "CRM", "HRIS", "Payroll")
    bulk_export_records: int = 1000     # a bulk export of personal data
    export_window_hours: int = 6        # export this soon after a login = linked
    notify_hours: int = 72              # regulator notification window (set to your regulator's rule)
    detect_days: int = 7                # detection later than this after the event is a lag
