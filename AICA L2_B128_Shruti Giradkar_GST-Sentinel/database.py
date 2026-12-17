"""
database.py
SQLite persistence layer for GST Sentinel risk observations,
upload audit history, and reviewer workflow status updates.
"""

import sqlite3
from datetime import datetime
import pandas as pd

DEFAULT_DB_PATH = "gst_sentinel.db"
RULE_VERSION = "1.0.0"


def get_connection(db_path: str = DEFAULT_DB_PATH) -> sqlite3.Connection:
    return sqlite3.connect(db_path)


def create_database(db_path: str = DEFAULT_DB_PATH) -> None:
    """Initialize SQLite tables for risk observations and upload audit trails."""
    conn = get_connection(db_path)
    cursor = conn.cursor()

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS gst_risks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            run_id INTEGER,
            period TEXT,
            invoice_no TEXT,
            party_gstin TEXT,
            party_name TEXT,
            risk_type TEXT,
            risk_amount REAL,
            review_score INTEGER,
            risk_level TEXT,
            explanation TEXT,
            verification_steps TEXT,
            source_file TEXT,
            rule_version TEXT,
            status TEXT DEFAULT 'Pending',
            reviewer_notes TEXT DEFAULT '',
            created_at TEXT
        )
    """)

    cursor.execute("""
        CREATE TABLE IF NOT EXISTS upload_history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            source_file TEXT,
            uploaded_at TEXT,
            rule_version TEXT,
            sales_count INTEGER,
            purchase_count INTEGER,
            findings_count INTEGER
        )
    """)

    conn.commit()
    conn.close()


def log_upload(
    source_file: str,
    sales_count: int,
    purchase_count: int,
    findings_count: int,
    db_path: str = DEFAULT_DB_PATH,
) -> int:
    """Record an upload/analysis run in the audit trail and return its run_id."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    now_iso = datetime.now().isoformat(timespec="seconds")
    cursor.execute(
        """
        INSERT INTO upload_history
            (source_file, uploaded_at, rule_version, sales_count, purchase_count, findings_count)
        VALUES (?, ?, ?, ?, ?, ?)
        """,
        (source_file, now_iso, RULE_VERSION, sales_count, purchase_count, findings_count),
    )
    run_id = cursor.lastrowid
    conn.commit()
    conn.close()
    return run_id


def save_risks(
    risks_df: pd.DataFrame,
    run_id: int,
    source_file: str,
    replace_existing: bool = True,
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Persist risk findings to SQLite."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    if replace_existing:
        cursor.execute("DELETE FROM gst_risks")

    now_iso = datetime.now().isoformat(timespec="seconds")
    for _, row in risks_df.iterrows():
        cursor.execute(
            """
            INSERT INTO gst_risks (
                run_id, period, invoice_no, party_gstin, party_name,
                risk_type, risk_amount, review_score, risk_level,
                explanation, verification_steps, source_file,
                rule_version, status, reviewer_notes, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                run_id,
                str(row.get("period", "")),
                str(row.get("invoice_no", "")),
                str(row.get("party_gstin", "")),
                str(row.get("party_name", "")),
                str(row.get("risk_type", "")),
                float(row.get("risk_amount", 0.0)),
                int(row.get("review_score", 0)),
                str(row.get("risk_level", "Low")),
                str(row.get("explanation", "")),
                str(row.get("verification_steps", "")),
                source_file,
                RULE_VERSION,
                str(row.get("status", "Pending")),
                str(row.get("reviewer_notes", "")),
                now_iso,
            ),
        )
    conn.commit()
    conn.close()


def get_risks(db_path: str = DEFAULT_DB_PATH) -> pd.DataFrame:
    """Retrieve all stored risk findings."""
    conn = get_connection(db_path)
    df = pd.read_sql_query("SELECT * FROM gst_risks ORDER BY review_score DESC, risk_amount DESC", conn)
    conn.close()
    return df


def update_risk_status(
    risk_id: int,
    status: str,
    reviewer_notes: str = "",
    db_path: str = DEFAULT_DB_PATH,
) -> None:
    """Update review workflow status and notes for a specific finding."""
    conn = get_connection(db_path)
    cursor = conn.cursor()
    cursor.execute(
        "UPDATE gst_risks SET status = ?, reviewer_notes = ? WHERE id = ?",
        (status, reviewer_notes, int(risk_id)),
    )
    conn.commit()
    conn.close()


def get_upload_history(db_path: str = DEFAULT_DB_PATH) -> pd.DataFrame:
    """Retrieve upload audit trail."""
    conn = get_connection(db_path)
    df = pd.read_sql_query("SELECT * FROM upload_history ORDER BY id DESC", conn)
    conn.close()
    return df
