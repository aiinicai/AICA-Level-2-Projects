"""
Employee Management Service for D I T & Company.
Admin adds team members (Partner, Manager, Accountant, Paid Assistant, Articles, etc.)
with their Email IDs and billable hourly rates before they can sign up.
"""

import re
from typing import Any, Dict, List, Optional, Tuple

from database.db import DEFAULT_ROLE_RATES, FIRM_ROLES, get_connection

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def get_default_rate_for_role(role: str) -> float:
    """Return standard hourly billing rate for a CA firm role."""
    return float(DEFAULT_ROLE_RATES.get(role, 1000.0))


def add_employee(
    email: str,
    full_name: str,
    role: str,
    hourly_rate: Optional[float] = None,
    department: str = "General Practice",
    phone: str = "",
    is_admin: int = 0,
    added_by: str = "admin",
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Pre-register an employee so they are authorized to sign up with their email ID."""
    clean_email = email.strip().lower()
    clean_name = full_name.strip()

    if not EMAIL_REGEX.match(clean_email):
        return False, "Invalid email address format."
    if not clean_name:
        return False, "Employee full name is required."
    if role not in FIRM_ROLES:
        return False, f"Invalid role '{role}'. Choose from: {', '.join(FIRM_ROLES)}"

    rate = float(hourly_rate) if hourly_rate is not None else get_default_rate_for_role(role)

    conn = get_connection(db_path)
    try:
        exists = conn.execute(
            "SELECT id FROM employees WHERE email = ?", (clean_email,)
        ).fetchone()
        if exists:
            return False, f"Employee with email '{clean_email}' already exists."

        conn.execute(
            """
            INSERT INTO employees (
                email, full_name, role, hourly_rate, department, phone,
                is_admin, is_active, is_signed_up, added_by
            ) VALUES (?, ?, ?, ?, ?, ?, ?, 1, 0, ?)
            """,
            (clean_email, clean_name, role, rate, department.strip(), phone.strip(), int(is_admin), added_by),
        )
        conn.commit()
        return True, f"Employee '{clean_name}' ({clean_email}) added as {role} @ ₹{rate:,.0f}/hr."
    finally:
        conn.close()


def list_employees(active_only: bool = False, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Return all employees ordered by admin flag and role."""
    conn = get_connection(db_path)
    query = "SELECT * FROM employees"
    if active_only:
        query += " WHERE is_active = 1"
    query += " ORDER BY is_admin DESC, hourly_rate DESC, full_name ASC"
    rows = conn.execute(query).fetchall()
    conn.close()
    return [dict(r) for r in rows]


def get_employee_by_email(email: str, db_path: Optional[str] = None) -> Optional[Dict[str, Any]]:
    """Fetch a single employee record by email."""
    conn = get_connection(db_path)
    row = conn.execute(
        "SELECT * FROM employees WHERE email = ?", (email.strip().lower(),)
    ).fetchone()
    conn.close()
    return dict(row) if row else None


def update_employee(
    email: str,
    role: Optional[str] = None,
    hourly_rate: Optional[float] = None,
    department: Optional[str] = None,
    phone: Optional[str] = None,
    is_active: Optional[int] = None,
    is_admin: Optional[int] = None,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Update employee details and keep the users table synchronized if already signed up."""
    clean_email = email.strip().lower()
    conn = get_connection(db_path)
    try:
        emp = conn.execute(
            "SELECT * FROM employees WHERE email = ?", (clean_email,)
        ).fetchone()
        if not emp:
            return False, "Employee not found."

        new_role = role if role is not None else emp["role"]
        new_rate = float(hourly_rate) if hourly_rate is not None else emp["hourly_rate"]
        new_dept = department if department is not None else emp["department"]
        new_phone = phone if phone is not None else emp["phone"]
        new_active = int(is_active) if is_active is not None else emp["is_active"]
        new_admin = int(is_admin) if is_admin is not None else emp["is_admin"]

        conn.execute(
            """
            UPDATE employees
            SET role = ?, hourly_rate = ?, department = ?, phone = ?, is_active = ?, is_admin = ?
            WHERE email = ?
            """,
            (new_role, new_rate, new_dept, new_phone, new_active, new_admin, clean_email),
        )
        # Sync changes to users table if user has signed up
        conn.execute(
            """
            UPDATE users
            SET role = ?, hourly_rate = ?, is_active = ?, is_admin = ?
            WHERE email = ?
            """,
            (new_role, new_rate, new_active, new_admin, clean_email),
        )
        conn.commit()
        return True, f"Updated employee '{clean_email}' successfully."
    finally:
        conn.close()
