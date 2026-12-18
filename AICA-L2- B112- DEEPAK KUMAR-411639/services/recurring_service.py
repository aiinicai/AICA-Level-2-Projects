"""
Recurring Task Engine for D I T & Company.
Automatically generates repetitive CA firm tasks (Daily, Weekly, Monthly,
Quarterly, Half-Yearly, Annually) whenever their scheduled date arrives.
"""

from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
from dateutil.relativedelta import relativedelta

from database.db import get_connection

RECURRING_FREQUENCIES = [
    "Daily",
    "Weekly",
    "Monthly",
    "Quarterly",
    "Half-Yearly",
    "Annually",
]


def compute_next_run_date(current_date_str: str, frequency: str) -> str:
    """Compute the next execution date string (YYYY-MM-DD) from current date and frequency."""
    dt = datetime.strptime(current_date_str, "%Y-%m-%d").date()
    freq = frequency.strip()

    if freq == "Daily":
        nxt = dt + relativedelta(days=1)
    elif freq == "Weekly":
        nxt = dt + relativedelta(weeks=1)
    elif freq == "Monthly":
        nxt = dt + relativedelta(months=1)
    elif freq == "Quarterly":
        nxt = dt + relativedelta(months=3)
    elif freq == "Half-Yearly":
        nxt = dt + relativedelta(months=6)
    elif freq == "Annually":
        nxt = dt + relativedelta(years=1)
    else:
        nxt = dt + relativedelta(months=1)

    return nxt.isoformat()


def _generate_task_code(conn) -> str:
    """Generate a sequential unique task code like DIT-2026-0001."""
    year = date.today().year
    max_id = conn.execute("SELECT COALESCE(MAX(id), 0) FROM tasks").fetchone()[0] + 1
    while True:
        code = f"DIT-{year}-{max_id:04d}"
        exists = conn.execute("SELECT 1 FROM tasks WHERE task_code = ?", (code,)).fetchone()
        if not exists:
            return code
        max_id += 1


def create_recurring_rule(
    title: str,
    category: str,
    description: str,
    client_name: str,
    assigned_to_email: str,
    assigned_by_email: str,
    priority: str,
    frequency: str,
    start_date: str,
    next_run_date: str,
    estimated_hours: float = 2.0,
    is_billable: int = 1,
    last_generated_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> int:
    """Persist a recurring task rule in the database."""
    conn = get_connection(db_path)
    try:
        cur = conn.execute(
            """
            INSERT INTO recurring_rules (
                title, category, description, client_name, assigned_to_email,
                assigned_by_email, priority, frequency, start_date, next_run_date,
                last_generated_date, estimated_hours, is_billable, is_active
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (
                title.strip(),
                category.strip(),
                description.strip(),
                client_name.strip(),
                assigned_to_email.strip().lower(),
                assigned_by_email.strip().lower(),
                priority,
                frequency,
                start_date,
                next_run_date,
                last_generated_date,
                float(estimated_hours),
                int(is_billable),
            ),
        )
        conn.commit()
        return cur.lastrowid
    finally:
        conn.close()


def process_due_recurring_tasks(
    as_of_date: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Scan all active recurring rules where next_run_date <= as_of_date.
    Automatically creates task instances and advances next_run_date so each cycle
    is generated accurately without duplicates.
    """
    target_date_str = as_of_date or date.today().isoformat()
    target_date = datetime.strptime(target_date_str, "%Y-%m-%d").date()

    conn = get_connection(db_path)
    generated_tasks: List[Dict[str, Any]] = []
    try:
        rules = conn.execute(
            "SELECT * FROM recurring_rules WHERE is_active = 1 AND next_run_date <= ?",
            (target_date_str,),
        ).fetchall()

        for rule in rules:
            next_due = rule["next_run_date"]
            # Generate catch-up occurrences up to target_date (capped at 12 per pass for safety)
            loops = 0
            while datetime.strptime(next_due, "%Y-%m-%d").date() <= target_date and loops < 12:
                # Duplicate guard: check if task for this rule & due_date already exists
                dup = conn.execute(
                    "SELECT id FROM tasks WHERE recurring_rule_id = ? AND due_date = ?",
                    (rule["id"], next_due),
                ).fetchone()

                if not dup:
                    emp = conn.execute(
                        "SELECT hourly_rate FROM employees WHERE email = ?",
                        (rule["assigned_to_email"],),
                    ).fetchone()
                    hourly_rate = float(emp["hourly_rate"]) if emp else 1000.0
                    est_hours = float(rule["estimated_hours"])
                    is_bill = int(rule["is_billable"])
                    bill_amt = round(est_hours * hourly_rate, 2) if is_bill else 0.0
                    bill_status = "Unbilled" if is_bill else "Not Applicable"
                    task_code = _generate_task_code(conn)

                    conn.execute(
                        """
                        INSERT INTO tasks (
                            task_code, title, category, description, client_name,
                            assigned_to_email, assigned_by_email, priority, status, due_date,
                            is_repetitive, frequency, recurring_rule_id,
                            is_billable, estimated_hours, actual_hours, hourly_rate,
                            billable_amount, billing_status, source
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, 1, ?, ?, ?, ?, 0.0, ?, ?, ?, 'Recurring')
                        """,
                        (
                            task_code,
                            rule["title"],
                            rule["category"],
                            rule["description"],
                            rule["client_name"],
                            rule["assigned_to_email"],
                            rule["assigned_by_email"],
                            rule["priority"],
                            next_due,
                            rule["frequency"],
                            rule["id"],
                            is_bill,
                            est_hours,
                            hourly_rate,
                            bill_amt,
                            bill_status,
                        ),
                    )
                    generated_tasks.append(
                        {
                            "task_code": task_code,
                            "title": rule["title"],
                            "client_name": rule["client_name"],
                            "assigned_to_email": rule["assigned_to_email"],
                            "due_date": next_due,
                            "frequency": rule["frequency"],
                        }
                    )

                last_gen = next_due
                next_due = compute_next_run_date(next_due, rule["frequency"])
                conn.execute(
                    """
                    UPDATE recurring_rules
                    SET next_run_date = ?, last_generated_date = ?
                    WHERE id = ?
                    """,
                    (next_due, last_gen, rule["id"]),
                )
                loops += 1

        conn.commit()
        return generated_tasks
    finally:
        conn.close()


def get_recurring_rules(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """List all recurring rules with assignee names."""
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT r.*, COALESCE(e.full_name, r.assigned_to_email) AS assignee_name,
               COALESCE(e.role, '') AS assignee_role
        FROM recurring_rules r
        LEFT JOIN employees e ON r.assigned_to_email = e.email
        ORDER BY r.is_active DESC, r.next_run_date ASC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def toggle_recurring_rule(rule_id: int, is_active: int, db_path: Optional[str] = None) -> Tuple[bool, str]:
    """Pause or resume an automatic recurring rule."""
    conn = get_connection(db_path)
    conn.execute("UPDATE recurring_rules SET is_active = ? WHERE id = ?", (int(is_active), rule_id))
    conn.commit()
    conn.close()
    state = "Resumed" if is_active else "Paused"
    return True, f"Recurring schedule #{rule_id} {state}."
