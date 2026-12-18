"""
Authentication & Authorization Service for D I T & Company.
Rules:
1. The first user to sign up becomes the default Admin user.
2. Admin adds employees with their email IDs and roles.
3. Subsequent sign-ups are strictly restricted to email IDs pre-added by the Admin.
4. All sign-up and sign-in events (including failed/rejected attempts) are persisted in auth_logs.
"""

import hashlib
import hmac
import re
import secrets
from typing import Any, Dict, List, Optional, Tuple

from database.db import DEFAULT_ROLE_RATES, get_connection

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _hash_password(password: str, salt: Optional[str] = None) -> Tuple[str, str]:
    """Hash a plaintext password using PBKDF2-HMAC-SHA256."""
    if salt is None:
        salt = secrets.token_hex(16)
    pwd_hash = hashlib.pbkdf2_hmac(
        "sha256",
        password.encode("utf-8"),
        salt.encode("utf-8"),
        120_000,
    ).hex()
    return pwd_hash, salt


def _verify_password(password: str, stored_hash: str, salt: str) -> bool:
    """Verify a password against stored PBKDF2 hash."""
    computed_hash, _ = _hash_password(password, salt)
    return hmac.compare_digest(computed_hash, stored_hash)


def _log_auth_event(
    conn,
    email: str,
    event_type: str,
    role: str,
    status: str,
    details: str = "",
) -> None:
    """Persist sign-in / sign-up activity in auth_logs."""
    conn.execute(
        """
        INSERT INTO auth_logs (email, event_type, role, status, details)
        VALUES (?, ?, ?, ?, ?)
        """,
        (email, event_type, role, status, details),
    )


def has_any_users(db_path: Optional[str] = None) -> bool:
    """Return True if at least one user exists in the database."""
    conn = get_connection(db_path)
    count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
    conn.close()
    return count > 0


def register_user(
    email: str,
    password: str,
    full_name: str,
    role: str = "Partner",
    db_path: Optional[str] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """
    Register a new user account.
    - If no users exist yet, the first user becomes Admin by default.
    - Otherwise, email must already exist in the admin-managed employees table.
    """
    clean_email = email.strip().lower()
    clean_name = full_name.strip()

    if not EMAIL_REGEX.match(clean_email):
        return False, "Please enter a valid email address.", None
    if len(password) < 6:
        return False, "Password must be at least 6 characters long.", None
    if not clean_name:
        return False, "Please enter your full name.", None

    conn = get_connection(db_path)
    try:
        existing_user = conn.execute(
            "SELECT id FROM users WHERE email = ?", (clean_email,)
        ).fetchone()
        if existing_user:
            _log_auth_event(
                conn, clean_email, "SIGNUP_REJECTED", "", "Failed",
                "Email already registered in users table.",
            )
            conn.commit()
            return False, "An account with this email already exists. Please log in.", None

        user_count = conn.execute("SELECT COUNT(*) FROM users").fetchone()[0]
        pwd_hash, salt = _hash_password(password)

        if user_count == 0:
            # First user becomes Admin by default
            assigned_role = role or "Partner"
            hourly_rate = DEFAULT_ROLE_RATES.get(assigned_role, 5000.0)
            conn.execute(
                """
                INSERT INTO users (email, password_hash, salt, full_name, role, hourly_rate, is_admin, is_active)
                VALUES (?, ?, ?, ?, ?, ?, 1, 1)
                """,
                (clean_email, pwd_hash, salt, clean_name, assigned_role, hourly_rate),
            )
            # Also ensure Admin exists in employees directory so tasks can be allocated
            emp_exists = conn.execute(
                "SELECT id FROM employees WHERE email = ?", (clean_email,)
            ).fetchone()
            if emp_exists:
                conn.execute(
                    """
                    UPDATE employees
                    SET full_name = ?, role = ?, hourly_rate = ?, is_admin = 1, is_active = 1, is_signed_up = 1
                    WHERE email = ?
                    """,
                    (clean_name, assigned_role, hourly_rate, clean_email),
                )
            else:
                conn.execute(
                    """
                    INSERT INTO employees (email, full_name, role, hourly_rate, department, is_admin, is_active, is_signed_up, added_by)
                    VALUES (?, ?, ?, ?, 'Management', 1, 1, 1, 'DEFAULT_FIRST_ADMIN')
                    """,
                    (clean_email, clean_name, assigned_role, hourly_rate),
                )

            _log_auth_event(
                conn, clean_email, "SIGNUP_ADMIN", assigned_role, "Success",
                "First user registered and promoted to Admin by default.",
            )
            conn.commit()
            user_row = conn.execute(
                "SELECT id, email, full_name, role, hourly_rate, is_admin, is_active, created_at FROM users WHERE email = ?",
                (clean_email,),
            ).fetchone()
            return True, "Admin account created! You are the first user and have been granted Admin access.", dict(user_row)

        # Subsequent users MUST be pre-added by Admin in employees table
        emp_row = conn.execute(
            "SELECT * FROM employees WHERE email = ? AND is_active = 1",
            (clean_email,),
        ).fetchone()

        if not emp_row:
            _log_auth_event(
                conn, clean_email, "SIGNUP_REJECTED", "", "Denied",
                "Unauthorized sign-up attempt: email not added by Admin.",
            )
            conn.commit()
            return (
                False,
                "Sign-Up Denied: This email ID has not been added by the Admin of D I T & Company. Only pre-approved employee emails may sign up.",
                None,
            )

        emp_role = emp_row["role"]
        emp_rate = emp_row["hourly_rate"]
        emp_is_admin = emp_row["is_admin"]
        final_name = clean_name or emp_row["full_name"]

        conn.execute(
            """
            INSERT INTO users (email, password_hash, salt, full_name, role, hourly_rate, is_admin, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """,
            (clean_email, pwd_hash, salt, final_name, emp_role, emp_rate, emp_is_admin),
        )
        conn.execute(
            "UPDATE employees SET is_signed_up = 1, full_name = ? WHERE email = ?",
            (final_name, clean_email),
        )
        _log_auth_event(
            conn, clean_email, "SIGNUP_EMPLOYEE", emp_role, "Success",
            f"Pre-approved employee completed sign-up (is_admin={emp_is_admin}).",
        )
        conn.commit()

        user_row = conn.execute(
            "SELECT id, email, full_name, role, hourly_rate, is_admin, is_active, created_at FROM users WHERE email = ?",
            (clean_email,),
        ).fetchone()
        return True, f"Account created successfully as {emp_role}! You can now access your workspace.", dict(user_row)
    finally:
        conn.close()


def login_user(
    email: str,
    password: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
    """Authenticate an existing user with email and password."""
    clean_email = email.strip().lower()
    if not clean_email or not password:
        return False, "Please enter both email ID and password.", None

    conn = get_connection(db_path)
    try:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (clean_email,)
        ).fetchone()

        if not user_row:
            _log_auth_event(
                conn, clean_email, "SIGNIN_FAILED", "", "Failed",
                "User account does not exist.",
            )
            conn.commit()
            return False, "Invalid email ID or password (or account not signed up yet).", None

        if user_row["is_active"] != 1:
            _log_auth_event(
                conn, clean_email, "SIGNIN_FAILED", user_row["role"], "Blocked",
                "Attempted login to deactivated account.",
            )
            conn.commit()
            return False, "Your account is currently deactivated. Contact Admin.", None

        if not _verify_password(password, user_row["password_hash"], user_row["salt"]):
            _log_auth_event(
                conn, clean_email, "SIGNIN_FAILED", user_row["role"], "Failed",
                "Incorrect password.",
            )
            conn.commit()
            return False, "Invalid email ID or password. Use the 'Reset Password' tab if you forgot your password.", None

        conn.execute(
            "UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE id = ?",
            (user_row["id"],),
        )
        _log_auth_event(
            conn, clean_email, "SIGNIN_SUCCESS", user_row["role"], "Success",
            f"Logged in (is_admin={user_row['is_admin']}).",
        )
        conn.commit()

        user_dict = {
            "id": user_row["id"],
            "email": user_row["email"],
            "full_name": user_row["full_name"],
            "role": user_row["role"],
            "hourly_rate": user_row["hourly_rate"],
            "is_admin": user_row["is_admin"],
            "is_active": user_row["is_active"],
            "created_at": user_row["created_at"],
        }
        return True, f"Welcome back, {user_row['full_name']}!", user_dict
    finally:
        conn.close()


def reset_user_password(
    email: str,
    full_name: str,
    role: str,
    new_password: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """
    Allow a registered user to reset their forgotten password after verifying
    Email ID, registered Full Name, and Role against the database.
    """
    clean_email = email.strip().lower()
    clean_name = full_name.strip().lower()

    if not EMAIL_REGEX.match(clean_email):
        return False, "Please enter a valid email address."
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters long."

    conn = get_connection(db_path)
    try:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (clean_email,)
        ).fetchone()
        if not user_row:
            _log_auth_event(
                conn, clean_email, "PASSWORD_RESET_FAILED", role, "Failed",
                "Password reset attempted for non-existent email.",
            )
            conn.commit()
            return False, "No registered account found for this email ID."

        if user_row["is_active"] != 1:
            return False, "Account is deactivated. Contact your Administrator."

        if user_row["full_name"].strip().lower() != clean_name or user_row["role"] != role:
            _log_auth_event(
                conn, clean_email, "PASSWORD_RESET_FAILED", role, "Denied",
                "Registered Full Name or Role did not match.",
            )
            conn.commit()
            return False, "Verification failed: Full Name or Role does not match our records."

        pwd_hash, salt = _hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
            (pwd_hash, salt, user_row["id"]),
        )
        _log_auth_event(
            conn, clean_email, "PASSWORD_RESET", user_row["role"], "Success",
            "User reset password via self-service verification.",
        )
        conn.commit()
        return True, "Password reset successful! You can now sign in with your new password."
    finally:
        conn.close()


def admin_reset_user_password(
    target_email: str,
    new_password: str,
    admin_email: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Allow Admin to reset password for any signed-up employee."""
    clean_target = target_email.strip().lower()
    if len(new_password) < 6:
        return False, "New password must be at least 6 characters long."

    conn = get_connection(db_path)
    try:
        user_row = conn.execute(
            "SELECT * FROM users WHERE email = ?", (clean_target,)
        ).fetchone()
        if not user_row:
            return False, f"User '{clean_target}' has not signed up yet."

        pwd_hash, salt = _hash_password(new_password)
        conn.execute(
            "UPDATE users SET password_hash = ?, salt = ? WHERE id = ?",
            (pwd_hash, salt, user_row["id"]),
        )
        _log_auth_event(
            conn, clean_target, "ADMIN_PASSWORD_RESET", user_row["role"], "Success",
            f"Password reset by Admin ({admin_email.strip().lower()}).",
        )
        conn.commit()
        return True, f"Password updated for {user_row['full_name']} ({clean_target})."
    finally:
        conn.close()


def get_auth_logs(limit: int = 100, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve sign-in and sign-up audit logs for Admin."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM auth_logs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
