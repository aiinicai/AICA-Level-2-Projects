"""
Database Module for D I T & Company. (Chartered Accountants) Task Delegation App.
Handles SQLite schema creation, connection management, and seeding of standard CA firm tasks.
"""

import os
import sqlite3
from typing import Optional

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "dit_company.db")

FIRM_ROLES = [
    "Partner",
    "Manager",
    "Tax Consultant",
    "Audit Executive",
    "Accountant",
    "Paid Assistant",
    "Articles",
]

DEFAULT_ROLE_RATES = {
    "Partner": 5000.0,
    "Manager": 2500.0,
    "Tax Consultant": 2000.0,
    "Audit Executive": 1500.0,
    "Accountant": 1200.0,
    "Paid Assistant": 800.0,
    "Articles": 400.0,
}

DEFAULT_CA_TASK_TEMPLATES = [
    ("GSTR-1 Return Filing", "GST", "Prepare sales register, verify B2B/B2C invoices & HSN summary, and file GSTR-1.", "Monthly", 2.0, 1),
    ("GSTR-3B Return & ITC Reconciliation", "GST", "Reconcile purchase register with GSTR-2B, compute net GST liability & file GSTR-3B.", "Monthly", 3.0, 1),
    ("GSTR-9 & GSTR-9C Annual Return", "GST", "Annual GST turnover and ITC reconciliation with audited financials and file GSTR-9/9C.", "Annually", 10.0, 1),
    ("TDS Monthly Challan & Payment", "TDS", "Verify monthly TDS deductions (194C/194J/194I/192) and generate challan ITNS 281.", "Monthly", 1.5, 1),
    ("TDS Quarterly Return (24Q / 26Q / 27Q)", "TDS", "Prepare FVU file, validate PANs & challans, and submit quarterly TDS statement.", "Quarterly", 4.0, 1),
    ("Income Tax Return (ITR-1 / 2 / 3 / 4)", "Income Tax", "Compute total income, verify AIS/TIS/26AS, prepare computation & file ITR.", "Annually", 4.0, 1),
    ("Income Tax Return (ITR-5 / 6 / 7)", "Income Tax", "Corporate/LLP/Trust tax computation, MAT/AMT working, and ITR filing.", "Annually", 8.0, 1),
    ("Tax Audit u/s 44AB (Form 3CA/3CB-3CD)", "Tax Audit", "Verify books, clauses 1 to 44 of Form 3CD, tax disallowances & generate UDIN.", "Annually", 16.0, 1),
    ("Statutory Audit u/s 143", "Statutory Audit", "Audit of financial statements, CARO 2020, Schedule III disclosures & Audit Report.", "Annually", 24.0, 1),
    ("Internal Audit & Controls Review", "Internal Audit", "Execute internal audit program, test controls, and draft management observation report.", "Quarterly", 12.0, 1),
    ("Advance Tax Computation & Challan", "Income Tax", "Estimate quarterly taxable income and compute 15%/45%/75%/100% advance tax installment.", "Quarterly", 2.5, 1),
    ("MCA / ROC Annual Filing (AOC-4 & MGT-7)", "ROC / MCA", "Prepare XBRL/e-forms, verify AGM minutes & shareholding, and file AOC-4 / MGT-7.", "Annually", 5.0, 1),
    ("Monthly Bookkeeping & Bank Reconciliation", "Accounting", "Vouching, ledger scrutiny, BRS, and preparation of monthly trial balance.", "Monthly", 6.0, 1),
    ("Payroll, PF & ESIC Compliance", "Labour & Payroll", "Process monthly salary sheet, compute PF/ESIC deductions, and file ECR/challans.", "Monthly", 3.0, 1),
    ("Income Tax / GST Notice Reply Drafting", "Litigation & Notices", "Analyze scrutiny/show-cause notice, collate documentary evidence & draft reply.", "One-Time", 5.0, 1),
    ("Company / LLP Incorporation & Registrations", "Advisory & Setup", "Name reservation (RUN/SPICe+), MOA/AOA drafting, PAN/TAN & GST registration.", "One-Time", 8.0, 1),
]


def get_connection(db_path: Optional[str] = None) -> sqlite3.Connection:
    """Return a SQLite connection with Row factory enabled."""
    target_path = db_path or DB_PATH
    os.makedirs(os.path.dirname(target_path), exist_ok=True)
    conn = sqlite3.connect(target_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


def init_db(db_path: Optional[str] = None) -> None:
    """Initialize all tables and seed default CA task templates and billing config."""
    conn = get_connection(db_path)
    cur = conn.cursor()

    # 1. Pre-approved Employees added by Admin (plus Admin self-entry)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS employees (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL,
        hourly_rate REAL NOT NULL DEFAULT 1000.0,
        department TEXT DEFAULT 'General Practice',
        phone TEXT DEFAULT '',
        is_admin INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        is_signed_up INTEGER NOT NULL DEFAULT 0,
        added_by TEXT DEFAULT 'SYSTEM',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 2. Registered Users (Login credentials & account state)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL UNIQUE,
        password_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        full_name TEXT NOT NULL,
        role TEXT NOT NULL,
        hourly_rate REAL NOT NULL DEFAULT 1000.0,
        is_admin INTEGER NOT NULL DEFAULT 0,
        is_active INTEGER NOT NULL DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        last_login_at TIMESTAMP
    )
    """)

    # 3. Authentication & Audit Logs (Every sign-up and sign-in saved in DB)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS auth_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT NOT NULL,
        event_type TEXT NOT NULL, -- SIGNUP_ADMIN, SIGNUP_EMPLOYEE, SIGNUP_REJECTED, SIGNIN_SUCCESS, SIGNIN_FAILED
        role TEXT DEFAULT '',
        status TEXT NOT NULL,
        details TEXT DEFAULT '',
        timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 4. Standard CA Firm Task Library (Admin can add more)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS task_templates (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL UNIQUE,
        category TEXT NOT NULL,
        description TEXT DEFAULT '',
        default_frequency TEXT DEFAULT 'One-Time',
        default_hours REAL DEFAULT 2.0,
        is_billable INTEGER DEFAULT 1,
        created_by TEXT DEFAULT 'SYSTEM',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 5. Recurring Task Rules (Auto-creates tasks based on frequency)
    cur.execute("""
    CREATE TABLE IF NOT EXISTS recurring_rules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT DEFAULT '',
        client_name TEXT NOT NULL,
        assigned_to_email TEXT NOT NULL,
        assigned_by_email TEXT NOT NULL,
        priority TEXT DEFAULT 'Medium',
        frequency TEXT NOT NULL, -- Daily, Weekly, Monthly, Quarterly, Half-Yearly, Annually
        start_date DATE NOT NULL,
        next_run_date DATE NOT NULL,
        last_generated_date DATE,
        estimated_hours REAL DEFAULT 2.0,
        is_billable INTEGER DEFAULT 1,
        is_active INTEGER DEFAULT 1,
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 6. Delegated Tasks
    cur.execute("""
    CREATE TABLE IF NOT EXISTS tasks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        task_code TEXT NOT NULL UNIQUE,
        title TEXT NOT NULL,
        category TEXT NOT NULL,
        description TEXT DEFAULT '',
        client_name TEXT NOT NULL,
        assigned_to_email TEXT NOT NULL,
        assigned_by_email TEXT NOT NULL,
        priority TEXT NOT NULL DEFAULT 'Medium', -- Low, Medium, High, Urgent
        status TEXT NOT NULL DEFAULT 'Pending', -- Pending, In Progress, Under Review, Completed
        due_date DATE NOT NULL,
        is_repetitive INTEGER NOT NULL DEFAULT 0,
        frequency TEXT DEFAULT 'One-Time',
        recurring_rule_id INTEGER,
        is_billable INTEGER NOT NULL DEFAULT 1,
        estimated_hours REAL NOT NULL DEFAULT 2.0,
        actual_hours REAL NOT NULL DEFAULT 0.0,
        hourly_rate REAL NOT NULL DEFAULT 0.0,
        billable_amount REAL NOT NULL DEFAULT 0.0,
        billing_status TEXT NOT NULL DEFAULT 'Unbilled', -- Not Applicable, Unbilled, Ready to Bill, Sent to Billing App, Billed
        billing_ref_id TEXT DEFAULT '',
        source TEXT NOT NULL DEFAULT 'Manual', -- Manual, Recurring, Email
        source_email_from TEXT DEFAULT '',
        source_email_subject TEXT DEFAULT '',
        employee_remarks TEXT DEFAULT '',
        created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
        completed_at TIMESTAMP,
        FOREIGN KEY (recurring_rule_id) REFERENCES recurring_rules(id) ON DELETE SET NULL
    )
    """)

    # 7. Billing App Configuration
    cur.execute("""
    CREATE TABLE IF NOT EXISTS billing_config (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        app_name TEXT NOT NULL DEFAULT 'Custom Billing API',
        integration_mode TEXT NOT NULL DEFAULT 'REST Webhook / API',
        api_endpoint_url TEXT DEFAULT '',
        api_key TEXT DEFAULT '',
        firm_gstin TEXT DEFAULT '',
        default_sac_code TEXT DEFAULT '998221', -- Accounting, auditing and bookkeeping services
        gst_rate_pct REAL DEFAULT 18.0,
        updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 8. Billing Sync Logs
    cur.execute("""
    CREATE TABLE IF NOT EXISTS billing_sync_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        batch_ref TEXT NOT NULL,
        task_ids TEXT NOT NULL,
        task_count INTEGER NOT NULL,
        total_amount REAL NOT NULL,
        gst_amount REAL NOT NULL DEFAULT 0.0,
        grand_total REAL NOT NULL,
        destination TEXT NOT NULL,
        status TEXT NOT NULL,
        response_message TEXT DEFAULT '',
        synced_by TEXT NOT NULL,
        synced_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 9. Email Import Logs
    cur.execute("""
    CREATE TABLE IF NOT EXISTS email_import_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        sender_email TEXT NOT NULL,
        subject TEXT NOT NULL,
        received_date TEXT DEFAULT '',
        parsed_client TEXT DEFAULT '',
        created_task_code TEXT DEFAULT '',
        imported_by TEXT NOT NULL,
        import_mode TEXT NOT NULL, -- IMAP, EML_Upload, Text_Paste
        imported_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Seed standard CA task templates if table is empty
    existing_templates = cur.execute("SELECT COUNT(*) FROM task_templates").fetchone()[0]
    if existing_templates == 0:
        cur.executemany("""
        INSERT INTO task_templates (title, category, description, default_frequency, default_hours, is_billable)
        VALUES (?, ?, ?, ?, ?, ?)
        """, DEFAULT_CA_TASK_TEMPLATES)

    # Seed default billing config row if empty
    existing_billing = cur.execute("SELECT COUNT(*) FROM billing_config").fetchone()[0]
    if existing_billing == 0:
        cur.execute("""
        INSERT INTO billing_config (app_name, integration_mode, api_endpoint_url, api_key, default_sac_code, gst_rate_pct)
        VALUES ('D I T Billing Connector', 'REST Webhook / API', '', '', '998221', 18.0)
        """)

    conn.commit()
    conn.close()
