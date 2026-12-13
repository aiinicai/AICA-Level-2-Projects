"""
tracker_store.py - Database functions for Module 3 (compliance tracker and dashboard).

A tracker record is created ONLY from a compliance that the CA has approved as applicable
(CA decision 'Approved' on an 'Applicable' result, or 'Overridden: Applicable').
The statutory due date comes from the engine and is never edited here; the internal CA
target date is a separate field. 'Overdue' is calculated when displayed, never stored.
"""
import json
from datetime import date, datetime

from database import connect

STATUSES = ["Not started", "In progress", "Under review", "Completed"]
OVERDUE = "Overdue"

EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS tracking_history (
    id           INTEGER PRIMARY KEY AUTOINCREMENT,
    tracking_id  INTEGER NOT NULL REFERENCES compliance_tracking(id),
    changed_by   TEXT NOT NULL,
    change_text  TEXT NOT NULL,
    changed_at   TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
"""


def init_tracker() -> None:
    """Create the history table and the extra tracker columns (safe to run every time)."""
    with connect() as conn:
        conn.executescript(EXTRA_SCHEMA)
        columns = {r["name"] for r in conn.execute("PRAGMA table_info(compliance_tracking)")}
        if "is_active" not in columns:
            conn.execute("ALTER TABLE compliance_tracking ADD COLUMN is_active INTEGER NOT NULL DEFAULT 1")
        if "due_date_note" not in columns:
            conn.execute("ALTER TABLE compliance_tracking ADD COLUMN due_date_note TEXT")
        conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS ux_tracking_assessment "
                     "ON compliance_tracking(client_compliance_id)")


def _is_tracked(assessment: dict) -> bool:
    """True if the CA has accepted this compliance as applicable."""
    return ((assessment["ca_status"] == "Approved" and assessment["outcome"] == "Applicable")
            or assessment["ca_status"] == "Overridden: Applicable")


def sync_from_assessments(client_id: int, assessments: list, financial_year: str, changed_by: str) -> dict:
    """
    Create/refresh tracker records from the saved assessments of the client's current profile.
    `assessments` is the output of compliance_store.list_assessments().
    Returns counts {"created", "updated", "deactivated"}.
    """
    if not (changed_by or "").strip():
        raise ValueError("The name of the CA is required.")
    counts = {"created": 0, "updated": 0, "deactivated": 0}
    with connect() as conn:
        for a in assessments:
            existing = conn.execute("SELECT id, status, is_active, statutory_due_date FROM compliance_tracking "
                                    "WHERE client_compliance_id = ?", (a["id"],)).fetchone()
            tracked = _is_tracked(a)
            due = a["details"].get("statutory_due_date")
            note = a["details"].get("due_date_note")
            if tracked and not existing:
                cur = conn.execute(
                    "INSERT INTO compliance_tracking (client_id, client_compliance_id, compliance_name, "
                    "applicable_act, period, statutory_due_date, due_date_note) VALUES (?, ?, ?, ?, ?, ?, ?)",
                    (client_id, a["id"], a["name"], f"{a['legislation']}, {a['section']}",
                     financial_year, due, note))
                conn.execute("INSERT INTO tracking_history (tracking_id, changed_by, change_text) VALUES (?, ?, ?)",
                             (cur.lastrowid, changed_by.strip(),
                              f"Tracker record created (CA decision: {a['ca_status']})"))
                counts["created"] += 1
            elif existing and tracked:
                changed = []
                if existing["is_active"] == 0:
                    changed.append("reactivated")
                if existing["statutory_due_date"] != due:
                    changed.append(f"statutory due date {existing['statutory_due_date'] or '-'} -> {due or '-'}")
                if changed:
                    conn.execute("UPDATE compliance_tracking SET is_active = 1, statutory_due_date = ?, "
                                 "due_date_note = ?, updated_at = datetime('now','localtime') WHERE id = ?",
                                 (due, note, existing["id"]))
                    conn.execute("INSERT INTO tracking_history (tracking_id, changed_by, change_text) "
                                 "VALUES (?, ?, ?)", (existing["id"], changed_by.strip(),
                                                      "Synced from assessment: " + "; ".join(changed)))
                    counts["updated"] += 1
            elif existing and not tracked and existing["is_active"] == 1:
                conn.execute("UPDATE compliance_tracking SET is_active = 0, "
                             "updated_at = datetime('now','localtime') WHERE id = ?", (existing["id"],))
                conn.execute("INSERT INTO tracking_history (tracking_id, changed_by, change_text) VALUES (?, ?, ?)",
                             (existing["id"], changed_by.strip(),
                              "Removed from tracking: assessment is no longer CA-approved as applicable"))
                counts["deactivated"] += 1
    return counts


def display_status(row: dict, today: date = None) -> str:
    """Status shown to the user: 'Overdue' is derived from the statutory due date."""
    today = today or date.today()
    if row["status"] != "Completed" and row["statutory_due_date"]:
        try:
            if datetime.strptime(row["statutory_due_date"], "%Y-%m-%d").date() < today:
                return OVERDUE
        except ValueError:
            pass
    return row["status"]


def list_tracking(client_id=None, today: date = None) -> list:
    """Active tracker records (one client, or all), with client name and derived status."""
    sql = ("SELECT t.*, c.client_name FROM compliance_tracking t JOIN clients c ON c.id = t.client_id "
           "WHERE t.is_active = 1")
    params = []
    if client_id:
        sql += " AND t.client_id = ?"
        params.append(client_id)
    sql += " ORDER BY (t.statutory_due_date IS NULL), t.statutory_due_date, t.id"
    with connect() as conn:
        rows = [dict(r) for r in conn.execute(sql, params).fetchall()]
    for r in rows:
        r["display_status"] = display_status(r, today)
    return rows


def update_tracking(tracking_id: int, changed_by: str, status: str, assigned_to: str = "",
                    internal_target_date: str = "", completion_date: str = "",
                    document_reference: str = "", remarks: str = "") -> None:
    """Update the CA-editable fields. Dates are ISO text (YYYY-MM-DD) or blank."""
    if not (changed_by or "").strip():
        raise ValueError("The name of the person making the change is required.")
    if status not in STATUSES:
        raise ValueError("Invalid status.")
    for label, value in (("Internal target date", internal_target_date), ("Completion date", completion_date)):
        if value:
            try:
                datetime.strptime(value, "%Y-%m-%d")
            except ValueError:
                raise ValueError(f"{label} is not a valid date.")
    if status == "Completed" and not completion_date:
        raise ValueError("A completion (filing) date is required when the status is Completed.")
    if status != "Completed":
        completion_date = ""
    new = {"status": status, "assigned_to": (assigned_to or "").strip() or None,
           "internal_target_date": internal_target_date or None,
           "completion_date": completion_date or None,
           "document_reference": (document_reference or "").strip() or None,
           "remarks": (remarks or "").strip() or None}
    with connect() as conn:
        old = conn.execute("SELECT * FROM compliance_tracking WHERE id = ?", (tracking_id,)).fetchone()
        if not old:
            raise ValueError("Tracker record not found.")
        diffs = [f"{k}: {old[k] if old[k] else '-'} -> {v if v else '-'}"
                 for k, v in new.items() if (old[k] or None) != v]
        if not diffs:
            return
        conn.execute("UPDATE compliance_tracking SET status = ?, assigned_to = ?, internal_target_date = ?, "
                     "completion_date = ?, document_reference = ?, remarks = ?, "
                     "updated_at = datetime('now','localtime') WHERE id = ?",
                     (new["status"], new["assigned_to"], new["internal_target_date"], new["completion_date"],
                      new["document_reference"], new["remarks"], tracking_id))
        conn.execute("INSERT INTO tracking_history (tracking_id, changed_by, change_text) VALUES (?, ?, ?)",
                     (tracking_id, changed_by.strip(), "; ".join(diffs)))


def list_history(tracking_id: int) -> list:
    with connect() as conn:
        rows = conn.execute("SELECT changed_at, changed_by, change_text FROM tracking_history "
                            "WHERE tracking_id = ? ORDER BY id DESC", (tracking_id,)).fetchall()
    return [dict(r) for r in rows]


def verification_counts(client_id=None) -> dict:
    """
    Results awaiting attention on current profiles: 'Requires further verification' and
    'Insufficient information'. Computed from saved assessments.
    """
    sql = ("SELECT cc.outcome, COUNT(*) AS n FROM client_compliances cc "
           "JOIN company_profiles p ON p.id = cc.profile_id AND p.is_current = 1 "
           "WHERE cc.outcome IN ('Requires further verification', 'Insufficient information')")
    params = []
    if client_id:
        sql += " AND cc.client_id = ?"
        params.append(client_id)
    sql += " GROUP BY cc.outcome"
    with connect() as conn:
        return {r["outcome"]: r["n"] for r in conn.execute(sql, params).fetchall()}


def dashboard_metrics(rows: list) -> dict:
    """Headline counts from tracker rows (each already has display_status)."""
    total = len(rows)
    completed = sum(1 for r in rows if r["display_status"] == "Completed")
    overdue = sum(1 for r in rows if r["display_status"] == OVERDUE)
    return {"applicable": total, "completed": completed, "overdue": overdue,
            "pending": total - completed - overdue}
