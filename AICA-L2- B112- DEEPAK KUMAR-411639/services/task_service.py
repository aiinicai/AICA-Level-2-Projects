"""
Task Management & Analytics Service for D I T & Company.
Handles:
- Pre-populated CA task templates + Admin custom template creation
- Task allocation with automatic billable rate lookup based on assignee
- Strict RBAC: Employees only view/edit pending tasks allocated to their email
- Visual Dashboard KPIs, Team Member Wise, Task Wise, and Analytics aggregations
"""

from datetime import date
from typing import Any, Dict, List, Optional, Tuple

from database.db import get_connection
from services.recurring_service import (
    _generate_task_code,
    compute_next_run_date,
    create_recurring_rule,
)

TASK_STATUSES = ["Pending", "In Progress", "Under Review", "Completed"]
TASK_PRIORITIES = ["Low", "Medium", "High", "Urgent"]
TASK_CATEGORIES = [
    "GST",
    "Income Tax",
    "TDS",
    "Tax Audit",
    "Statutory Audit",
    "Internal Audit",
    "ROC / MCA",
    "Accounting",
    "Labour & Payroll",
    "Litigation & Notices",
    "Advisory & Setup",
    "Other",
]


def get_task_templates(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetch standard CA firm tasks library."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM task_templates ORDER BY category ASC, title ASC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def add_task_template(
    title: str,
    category: str,
    description: str = "",
    default_frequency: str = "One-Time",
    default_hours: float = 2.0,
    is_billable: int = 1,
    created_by: str = "admin",
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Allow Admin to add new reusable CA office task templates."""
    clean_title = title.strip()
    if not clean_title:
        return False, "Task template title cannot be empty."

    conn = get_connection(db_path)
    try:
        exists = conn.execute(
            "SELECT id FROM task_templates WHERE LOWER(title) = LOWER(?)", (clean_title,)
        ).fetchone()
        if exists:
            return False, f"Task template '{clean_title}' already exists."

        conn.execute(
            """
            INSERT INTO task_templates (
                title, category, description, default_frequency, default_hours, is_billable, created_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (clean_title, category.strip(), description.strip(), default_frequency, float(default_hours), int(is_billable), created_by),
        )
        conn.commit()
        return True, f"Task template '{clean_title}' added to firm library."
    finally:
        conn.close()


def create_task(
    title: str,
    category: str,
    client_name: str,
    assigned_to_email: str,
    assigned_by_email: str,
    due_date: str,
    description: str = "",
    priority: str = "Medium",
    is_repetitive: bool = False,
    frequency: str = "One-Time",
    is_billable: bool = True,
    estimated_hours: float = 2.0,
    hourly_rate_override: Optional[float] = None,
    source: str = "Manual",
    source_email_from: str = "",
    source_email_subject: str = "",
    db_path: Optional[str] = None,
) -> Tuple[bool, str, Optional[str]]:
    """
    Create and allocate a task to a team member.
    Automatically pulls billable hourly rate from the assigned employee's profile.
    If is_repetitive=True, registers an automatic recurring rule for future cycles.
    """
    clean_title = title.strip()
    clean_client = client_name.strip()
    assignee_email = assigned_to_email.strip().lower()
    assigner_email = assigned_by_email.strip().lower()

    if not clean_title or not clean_client:
        return False, "Task title and client name are required.", None

    conn = get_connection(db_path)
    try:
        emp = conn.execute(
            "SELECT email, full_name, role, hourly_rate FROM employees WHERE email = ? AND is_active = 1",
            (assignee_email,),
        ).fetchone()
        if not emp:
            return False, f"Active employee '{assignee_email}' not found.", None

        rate = float(hourly_rate_override) if hourly_rate_override is not None else float(emp["hourly_rate"])
        est_hrs = max(0.0, float(estimated_hours))
        billable_flag = 1 if is_billable else 0
        bill_amt = round(est_hrs * rate, 2) if billable_flag else 0.0
        bill_status = "Unbilled" if billable_flag else "Not Applicable"
        rep_flag = 1 if is_repetitive else 0
        freq_val = frequency if is_repetitive else "One-Time"

        rule_id = None
        if is_repetitive and freq_val != "One-Time":
            next_run = compute_next_run_date(due_date, freq_val)
            rule_id = create_recurring_rule(
                title=clean_title,
                category=category,
                description=description,
                client_name=clean_client,
                assigned_to_email=assignee_email,
                assigned_by_email=assigner_email,
                priority=priority,
                frequency=freq_val,
                start_date=due_date,
                next_run_date=next_run,
                estimated_hours=est_hrs,
                is_billable=billable_flag,
                last_generated_date=due_date,
                db_path=db_path,
            )

        task_code = _generate_task_code(conn)
        conn.execute(
            """
            INSERT INTO tasks (
                task_code, title, category, description, client_name,
                assigned_to_email, assigned_by_email, priority, status, due_date,
                is_repetitive, frequency, recurring_rule_id,
                is_billable, estimated_hours, actual_hours, hourly_rate,
                billable_amount, billing_status, source, source_email_from, source_email_subject
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'Pending', ?, ?, ?, ?, ?, ?, 0.0, ?, ?, ?, ?, ?, ?)
            """,
            (
                task_code,
                clean_title,
                category.strip(),
                description.strip(),
                clean_client,
                assignee_email,
                assigner_email,
                priority,
                due_date,
                rep_flag,
                freq_val,
                rule_id,
                billable_flag,
                est_hrs,
                rate,
                bill_amt,
                bill_status,
                source,
                source_email_from.strip(),
                source_email_subject.strip(),
            ),
        )
        conn.commit()
        return True, f"Task {task_code} allocated to {emp['full_name']} ({emp['role']}).", task_code
    finally:
        conn.close()


def get_tasks_for_user(
    user_email: str,
    is_admin: bool,
    status_filter: Optional[str] = None,
    member_filter: Optional[str] = None,
    category_filter: Optional[str] = None,
    only_editable_pending: bool = False,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """
    Retrieve tasks with strict role-based isolation:
    - Admin can view all employees' tasks and apply any filters.
    - Non-admin Employee can ONLY view tasks assigned to their own email.
    """
    conn = get_connection(db_path)
    query = """
        SELECT t.*,
               COALESCE(e.full_name, t.assigned_to_email) AS assignee_name,
               COALESCE(e.role, 'Staff') AS assignee_role
        FROM tasks t
        LEFT JOIN employees e ON t.assigned_to_email = e.email
        WHERE 1=1
    """
    params: List[Any] = []

    if not is_admin:
        query += " AND t.assigned_to_email = ?"
        params.append(user_email.strip().lower())
    elif member_filter and member_filter != "All":
        query += " AND t.assigned_to_email = ?"
        params.append(member_filter.strip().lower())

    if only_editable_pending:
        query += " AND t.status != 'Completed'"
    elif status_filter and status_filter != "All":
        query += " AND t.status = ?"
        params.append(status_filter)

    if category_filter and category_filter != "All":
        query += " AND t.category = ?"
        params.append(category_filter)

    query += " ORDER BY CASE WHEN t.status = 'Completed' THEN 1 ELSE 0 END, t.due_date ASC, t.id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()

    today_str = date.today().isoformat()
    result = []
    for r in rows:
        item = dict(r)
        item["is_overdue"] = (item["status"] != "Completed") and (item["due_date"] < today_str)
        result.append(item)
    return result


def employee_update_task(
    task_code: str,
    employee_email: str,
    new_status: str,
    actual_hours: float,
    remarks: str = "",
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Allow an employee to update ONLY pending/active tasks assigned to themselves.
    Blocks editing tasks of other employees or already completed tasks.
    """
    clean_email = employee_email.strip().lower()
    if new_status not in TASK_STATUSES:
        return False, f"Invalid status '{new_status}'."

    conn = get_connection(db_path)
    try:
        task = conn.execute(
            "SELECT * FROM tasks WHERE task_code = ?", (task_code,)
        ).fetchone()
        if not task:
            return False, "Task not found."

        if task["assigned_to_email"] != clean_email:
            return False, "Access Denied: You can only edit tasks allocated to you."

        if task["status"] == "Completed":
            return False, "This task is already Completed. Contact Admin if it needs reopening."

        hrs = max(0.0, float(actual_hours))
        billable_hrs = hrs if hrs > 0 else float(task["estimated_hours"])
        new_bill_amt = round(billable_hrs * float(task["hourly_rate"]), 2) if task["is_billable"] else 0.0

        new_billing_status = task["billing_status"]
        completed_sql = "completed_at"
        if new_status == "Completed":
            completed_sql = "CURRENT_TIMESTAMP"
            if task["is_billable"] and task["billing_status"] == "Unbilled":
                new_billing_status = "Ready to Bill"

        conn.execute(
            f"""
            UPDATE tasks
            SET status = ?,
                actual_hours = ?,
                billable_amount = ?,
                billing_status = ?,
                employee_remarks = ?,
                updated_at = CURRENT_TIMESTAMP,
                completed_at = {completed_sql}
            WHERE task_code = ? AND assigned_to_email = ?
            """,
            (new_status, hrs, new_bill_amt, new_billing_status, remarks.strip(), task_code, clean_email),
        )
        conn.commit()
        return True, f"Task {task_code} updated to '{new_status}' ({hrs:.1f} hrs logged)."
    finally:
        conn.close()


def admin_update_task(
    task_code: str,
    assigned_to_email: Optional[str] = None,
    status: Optional[str] = None,
    priority: Optional[str] = None,
    due_date: Optional[str] = None,
    estimated_hours: Optional[float] = None,
    actual_hours: Optional[float] = None,
    is_billable: Optional[int] = None,
    remarks: Optional[str] = None,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Admin full update capability; automatically recalculates billable rate/amount if assignee changes."""
    conn = get_connection(db_path)
    try:
        task = conn.execute("SELECT * FROM tasks WHERE task_code = ?", (task_code,)).fetchone()
        if not task:
            return False, "Task not found."

        new_assignee = assigned_to_email.strip().lower() if assigned_to_email else task["assigned_to_email"]
        new_rate = float(task["hourly_rate"])

        if new_assignee != task["assigned_to_email"]:
            emp = conn.execute(
                "SELECT hourly_rate FROM employees WHERE email = ?", (new_assignee,)
            ).fetchone()
            if not emp:
                return False, f"Assignee '{new_assignee}' not found."
            new_rate = float(emp["hourly_rate"])

        new_status = status if status is not None else task["status"]
        new_priority = priority if priority is not None else task["priority"]
        new_due = due_date if due_date is not None else task["due_date"]
        new_est = float(estimated_hours) if estimated_hours is not None else float(task["estimated_hours"])
        new_act = float(actual_hours) if actual_hours is not None else float(task["actual_hours"])
        new_bill_flag = int(is_billable) if is_billable is not None else int(task["is_billable"])
        new_remarks = remarks if remarks is not None else task["employee_remarks"]

        eff_hours = new_act if new_act > 0 else new_est
        new_bill_amt = round(eff_hours * new_rate, 2) if new_bill_flag else 0.0

        new_bill_status = task["billing_status"]
        if not new_bill_flag:
            new_bill_status = "Not Applicable"
        elif new_bill_status == "Not Applicable":
            new_bill_status = "Ready to Bill" if new_status == "Completed" else "Unbilled"
        elif new_status == "Completed" and new_bill_status == "Unbilled":
            new_bill_status = "Ready to Bill"

        completed_sql = "CURRENT_TIMESTAMP" if (new_status == "Completed" and task["status"] != "Completed") else "completed_at"

        conn.execute(
            f"""
            UPDATE tasks
            SET assigned_to_email = ?, status = ?, priority = ?, due_date = ?,
                estimated_hours = ?, actual_hours = ?, hourly_rate = ?,
                is_billable = ?, billable_amount = ?, billing_status = ?,
                employee_remarks = ?, updated_at = CURRENT_TIMESTAMP,
                completed_at = {completed_sql}
            WHERE task_code = ?
            """,
            (
                new_assignee, new_status, new_priority, new_due,
                new_est, new_act, new_rate, new_bill_flag, new_bill_amt,
                new_bill_status, new_remarks, task_code,
            ),
        )
        conn.commit()
        return True, f"Task {task_code} updated successfully."
    finally:
        conn.close()


def delete_task(task_code: str, db_path: Optional[str] = None) -> Tuple[bool, str]:
    """Delete a task by code (Admin only)."""
    conn = get_connection(db_path)
    cur = conn.execute("DELETE FROM tasks WHERE task_code = ?", (task_code,))
    conn.commit()
    conn.close()
    if cur.rowcount == 0:
        return False, "Task not found."
    return True, f"Task {task_code} deleted."


def get_dashboard_metrics(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Aggregate high-level KPIs for Admin Visual Dashboard."""
    tasks = get_tasks_for_user(user_email="", is_admin=True, db_path=db_path)
    total = len(tasks)
    pending = sum(1 for t in tasks if t["status"] == "Pending")
    in_progress = sum(1 for t in tasks if t["status"] == "In Progress")
    under_review = sum(1 for t in tasks if t["status"] == "Under Review")
    completed = sum(1 for t in tasks if t["status"] == "Completed")
    overdue = sum(1 for t in tasks if t["is_overdue"])
    recurring = sum(1 for t in tasks if t["is_repetitive"] == 1)

    total_billable = sum(float(t["billable_amount"]) for t in tasks if t["is_billable"] == 1)
    ready_to_bill = sum(float(t["billable_amount"]) for t in tasks if t["billing_status"] == "Ready to Bill")
    billed_total = sum(float(t["billable_amount"]) for t in tasks if t["billing_status"] in ("Sent to Billing App", "Billed"))
    total_hours = sum((float(t["actual_hours"]) if float(t["actual_hours"]) > 0 else float(t["estimated_hours"])) for t in tasks)

    return {
        "total_tasks": total,
        "pending_tasks": pending,
        "in_progress_tasks": in_progress,
        "under_review_tasks": under_review,
        "completed_tasks": completed,
        "overdue_tasks": overdue,
        "recurring_tasks": recurring,
        "completion_rate_pct": round((completed / total) * 100, 1) if total > 0 else 0.0,
        "total_hours": round(total_hours, 1),
        "total_billable_value": round(total_billable, 2),
        "ready_to_bill_value": round(ready_to_bill, 2),
        "billed_value": round(billed_total, 2),
    }


def get_member_wise_summary(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Aggregate task & billable metrics grouped by each team member."""
    conn = get_connection(db_path)
    today_str = date.today().isoformat()
    rows = conn.execute(
        """
        SELECT e.email, e.full_name, e.role, e.hourly_rate, e.is_signed_up,
               COUNT(t.id) AS total_tasks,
               SUM(CASE WHEN t.status = 'Pending' THEN 1 ELSE 0 END) AS pending_count,
               SUM(CASE WHEN t.status = 'In Progress' THEN 1 ELSE 0 END) AS in_progress_count,
               SUM(CASE WHEN t.status = 'Under Review' THEN 1 ELSE 0 END) AS review_count,
               SUM(CASE WHEN t.status = 'Completed' THEN 1 ELSE 0 END) AS completed_count,
               SUM(CASE WHEN t.status != 'Completed' AND t.due_date < ? THEN 1 ELSE 0 END) AS overdue_count,
               COALESCE(SUM(CASE WHEN t.actual_hours > 0 THEN t.actual_hours ELSE t.estimated_hours END), 0.0) AS total_hours,
               COALESCE(SUM(t.billable_amount), 0.0) AS total_billable_inr
        FROM employees e
        LEFT JOIN tasks t ON e.email = t.assigned_to_email
        WHERE e.is_active = 1
        GROUP BY e.email, e.full_name, e.role, e.hourly_rate, e.is_signed_up
        ORDER BY total_billable_inr DESC, total_tasks DESC
        """,
        (today_str,),
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_task_wise_summary(db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Aggregate metrics grouped by Task Category and Task Title."""
    conn = get_connection(db_path)
    rows = conn.execute(
        """
        SELECT category, title,
               COUNT(*) AS task_count,
               SUM(CASE WHEN status != 'Completed' THEN 1 ELSE 0 END) AS open_count,
               SUM(CASE WHEN status = 'Completed' THEN 1 ELSE 0 END) AS completed_count,
               COALESCE(SUM(CASE WHEN actual_hours > 0 THEN actual_hours ELSE estimated_hours END), 0.0) AS total_hours,
               COALESCE(SUM(billable_amount), 0.0) AS total_billable_inr
        FROM tasks
        GROUP BY category, title
        ORDER BY total_billable_inr DESC, task_count DESC
        """
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_distinct_clients(db_path: Optional[str] = None) -> List[str]:
    """Return sorted list of previously used client names for quick selection."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT DISTINCT client_name FROM tasks WHERE TRIM(client_name) != '' ORDER BY client_name ASC"
    ).fetchall()
    conn.close()
    return [r["client_name"] for r in rows]
