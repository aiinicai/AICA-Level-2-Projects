"""SQLite database initialization and connection management."""
import sqlite3
from pathlib import Path
from typing import Iterator
from contextlib import contextmanager


SCHEMA_SQL = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    entity_type TEXT NOT NULL DEFAULT 'Proprietorship',
    pan TEXT DEFAULT '',
    gstin TEXT DEFAULT '',
    contact_email TEXT DEFAULT '',
    contact_phone TEXT DEFAULT '',
    folder_path TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS financial_years (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE,
    fy_label TEXT NOT NULL,
    start_date TEXT NOT NULL,
    end_date TEXT NOT NULL,
    previous_fy_label TEXT DEFAULT '',
    is_first_fs INTEGER DEFAULT 0,
    comparatives_applicable INTEGER DEFAULT 1,
    tb_status TEXT DEFAULT 'Pending',
    mapping_status TEXT DEFAULT 'Pending',
    fs_status TEXT DEFAULT 'Draft',
    is_finalised INTEGER DEFAULT 0,
    finalised_at TEXT DEFAULT '',
    finalised_by TEXT DEFAULT '',
    reopen_reason TEXT DEFAULT '',
    reporting_unit TEXT DEFAULT 'Rupees',
    report_format TEXT DEFAULT 'Detailed',
    folder_path TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(client_id, fy_label)
);

CREATE TABLE IF NOT EXISTS entity_info (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER UNIQUE NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    entity_name TEXT NOT NULL,
    trade_name TEXT DEFAULT '',
    entity_type TEXT NOT NULL DEFAULT 'Proprietorship',
    terminology TEXT NOT NULL DEFAULT 'Owners'' Funds',
    registration_no TEXT DEFAULT '',
    pan TEXT DEFAULT '',
    tan TEXT DEFAULT '',
    gstin TEXT DEFAULT '',
    address TEXT DEFAULT '',
    nature_of_business TEXT DEFAULT '',
    principal_activity TEXT DEFAULT '',
    email TEXT DEFAULT '',
    contact_number TEXT DEFAULT '',
    date_of_commencement TEXT DEFAULT '',
    date_of_fs TEXT DEFAULT '',
    currency TEXT DEFAULT 'INR',
    reporting_unit TEXT DEFAULT 'Rupees',
    previous_fy TEXT DEFAULT '',
    is_first_fs INTEGER DEFAULT 0,
    comparatives_applicable INTEGER DEFAULT 1,
    note1_narrative TEXT DEFAULT '',
    business_segments_json TEXT DEFAULT '[]',
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS owners_partners (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    serial_no INTEGER NOT NULL DEFAULT 1,
    name TEXT NOT NULL,
    designation TEXT DEFAULT 'Partner',
    pan TEXT DEFAULT '',
    address TEXT DEFAULT '',
    psr_percent TEXT DEFAULT '100.00',
    psr_period TEXT DEFAULT 'Full Year',
    capital_opening TEXT DEFAULT '0.00',
    current_opening TEXT DEFAULT '0.00',
    capital_introduced TEXT DEFAULT '0.00',
    withdrawals TEXT DEFAULT '0.00',
    remuneration TEXT DEFAULT '0.00',
    interest_on_capital TEXT DEFAULT '0.00',
    share_of_profit TEXT DEFAULT '0.00',
    capital_closing TEXT DEFAULT '0.00',
    current_closing TEXT DEFAULT '0.00',
    prev_capital_closing TEXT DEFAULT '0.00',
    prev_current_closing TEXT DEFAULT '0.00',
    manual_profit_override INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS auditor_profiles (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_name TEXT NOT NULL,
    ca_name TEXT DEFAULT '',
    designation TEXT DEFAULT 'Chartered Accountant',
    membership_no TEXT DEFAULT '',
    firm_name TEXT DEFAULT '',
    frn TEXT DEFAULT '',
    address TEXT DEFAULT '',
    email TEXT DEFAULT '',
    contact_number TEXT DEFAULT '',
    udin TEXT DEFAULT '',
    signing_partner TEXT DEFAULT '',
    place_of_signing TEXT DEFAULT '',
    date_of_signing TEXT DEFAULT '',
    is_default INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS fy_auditor_link (
    fy_id INTEGER PRIMARY KEY REFERENCES financial_years(id) ON DELETE CASCADE,
    auditor_profile_id INTEGER REFERENCES auditor_profiles(id) ON DELETE SET NULL,
    ca_name TEXT DEFAULT '',
    designation TEXT DEFAULT 'Chartered Accountant',
    membership_no TEXT DEFAULT '',
    firm_name TEXT DEFAULT '',
    frn TEXT DEFAULT '',
    address TEXT DEFAULT '',
    email TEXT DEFAULT '',
    contact_number TEXT DEFAULT '',
    udin TEXT DEFAULT '',
    signing_partner TEXT DEFAULT '',
    place_of_signing TEXT DEFAULT '',
    date_of_signing TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS trial_balance_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    row_no INTEGER NOT NULL DEFAULT 1,
    ledger_code TEXT DEFAULT '',
    ledger_name TEXT NOT NULL,
    imported_group TEXT DEFAULT '',
    sub_group TEXT DEFAULT '',
    cy_debit TEXT DEFAULT '0.00',
    cy_credit TEXT DEFAULT '0.00',
    py_debit TEXT DEFAULT '0.00',
    py_credit TEXT DEFAULT '0.00',
    opening_balance TEXT DEFAULT '0.00',
    closing_balance TEXT DEFAULT '0.00',
    current_non_current TEXT DEFAULT '',
    secured_unsecured TEXT DEFAULT '',
    related_party TEXT DEFAULT 'No',
    msme_classification TEXT DEFAULT 'Non-MSME',
    remarks TEXT DEFAULT '',
    source_file TEXT DEFAULT '',
    imported_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS ledger_mappings (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    tb_line_id INTEGER REFERENCES trial_balance_lines(id) ON DELETE CASCADE,
    ledger_code TEXT DEFAULT '',
    ledger_name TEXT NOT NULL,
    existing_group TEXT DEFAULT '',
    suggested_group TEXT DEFAULT 'Unmapped',
    final_classification TEXT DEFAULT 'Unmapped',
    fs_section TEXT DEFAULT 'Unmapped',
    fs_line_item TEXT DEFAULT 'Unmapped',
    note_number TEXT DEFAULT '',
    detailed_note_classification TEXT DEFAULT '',
    business_segment TEXT DEFAULT 'General',
    mapping_status TEXT DEFAULT 'Unmapped',
    is_manual_override INTEGER DEFAULT 0,
    reclassification_remarks TEXT DEFAULT '',
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS mapping_templates (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    template_name TEXT UNIQUE NOT NULL,
    mappings_json TEXT NOT NULL,
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS adjustments (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    voucher_no TEXT NOT NULL,
    adj_date TEXT NOT NULL,
    category TEXT NOT NULL,
    period TEXT DEFAULT 'Current Year',
    description TEXT DEFAULT '',
    supporting_ref TEXT DEFAULT '',
    approval_status TEXT DEFAULT 'Approved',
    is_reversed INTEGER DEFAULT 0,
    created_at TEXT DEFAULT (datetime('now','localtime')),
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS adjustment_lines (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    adjustment_id INTEGER NOT NULL REFERENCES adjustments(id) ON DELETE CASCADE,
    ledger_name TEXT NOT NULL,
    classification TEXT NOT NULL,
    debit_amount TEXT DEFAULT '0.00',
    credit_amount TEXT DEFAULT '0.00',
    line_narration TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS inventory_items (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    opening_value TEXT DEFAULT '0.00',
    purchases_value TEXT DEFAULT '0.00',
    closing_value TEXT DEFAULT '0.00',
    prev_closing_value TEXT DEFAULT '0.00',
    quantity TEXT DEFAULT '0.00',
    rate TEXT DEFAULT '0.00',
    valuation_method TEXT DEFAULT 'Lower of Cost and NRV',
    cost_value TEXT DEFAULT '0.00',
    nrv_value TEXT DEFAULT '0.00',
    goods_in_transit TEXT DEFAULT '0.00',
    obsolete_inventory TEXT DEFAULT '0.00',
    slow_moving_inventory TEXT DEFAULT '0.00',
    write_down_provision TEXT DEFAULT '0.00',
    overwrite_confirmed INTEGER DEFAULT 0,
    remarks TEXT DEFAULT '',
    UNIQUE(fy_id, category)
);

CREATE TABLE IF NOT EXISTS fixed_assets (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    asset_code TEXT NOT NULL,
    description TEXT NOT NULL,
    asset_class TEXT NOT NULL,
    asset_nature TEXT NOT NULL DEFAULT 'Tangible',
    purchase_date TEXT DEFAULT '',
    capitalisation_date TEXT DEFAULT '',
    opening_gross_block TEXT DEFAULT '0.00',
    additions TEXT DEFAULT '0.00',
    disposals TEXT DEFAULT '0.00',
    adjustments TEXT DEFAULT '0.00',
    dep_method TEXT DEFAULT 'WDV',
    useful_life TEXT DEFAULT '0',
    dep_rate TEXT DEFAULT '0.00',
    opening_acc_dep TEXT DEFAULT '0.00',
    current_year_dep TEXT DEFAULT '0.00',
    dep_on_disposals TEXT DEFAULT '0.00',
    closing_acc_dep TEXT DEFAULT '0.00',
    closing_net_block TEXT DEFAULT '0.00',
    prev_net_block TEXT DEFAULT '0.00',
    is_manual_override INTEGER DEFAULT 0,
    override_remarks TEXT DEFAULT '',
    is_cwip INTEGER DEFAULT 0,
    is_under_lease INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS accounting_policies (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    seq_no INTEGER NOT NULL DEFAULT 1,
    heading TEXT NOT NULL,
    policy_text TEXT NOT NULL,
    is_applicable INTEGER DEFAULT 1,
    is_as_compliant_declared INTEGER DEFAULT 0
);

CREATE TABLE IF NOT EXISTS notes_disclosures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    details TEXT DEFAULT '',
    cy_amount TEXT DEFAULT '0.00',
    py_amount TEXT DEFAULT '0.00',
    is_applicable INTEGER DEFAULT 1,
    is_custom_note INTEGER DEFAULT 0,
    note_ref TEXT DEFAULT '',
    extra_json TEXT DEFAULT '{}',
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS as_applicability (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER UNIQUE NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    is_listed INTEGER DEFAULT 0,
    is_bank_fi_insurance INTEGER DEFAULT 0,
    prev_year_turnover TEXT DEFAULT '0.00',
    max_prev_year_borrowings TEXT DEFAULT '0.00',
    is_holding_or_subsidiary_non_msme INTEGER DEFAULT 0,
    classification_result TEXT DEFAULT 'MSME (Level II / III)',
    lower_threshold_eligible INTEGER DEFAULT 1,
    checklist_json TEXT DEFAULT '{}',
    exemptions_availed_json TEXT DEFAULT '{}',
    msme_note_text TEXT DEFAULT '',
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS as_disclosures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    as_code TEXT NOT NULL,
    as_name TEXT NOT NULL,
    is_selected INTEGER DEFAULT 0,
    disclosure_text_cy TEXT DEFAULT '',
    disclosure_text_py TEXT DEFAULT '',
    cy_amount TEXT DEFAULT '0.00',
    py_amount TEXT DEFAULT '0.00',
    updated_at TEXT DEFAULT (datetime('now','localtime')),
    UNIQUE(fy_id, as_code)
);

CREATE TABLE IF NOT EXISTS note3_py_figures (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER UNIQUE NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    opening TEXT DEFAULT '0.00',
    capital_introduced TEXT DEFAULT '0.00',
    remuneration TEXT DEFAULT '0.00',
    interest TEXT DEFAULT '0.00',
    withdrawals TEXT DEFAULT '0.00',
    share_of_profit TEXT DEFAULT '0.00',
    closing TEXT DEFAULT '0.00',
    updated_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS cash_flow_inputs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER UNIQUE NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    is_applicable INTEGER DEFAULT 1,
    exemption_availed INTEGER DEFAULT 0,
    taxes_paid_cy TEXT DEFAULT '0.00',
    taxes_paid_py TEXT DEFAULT '0.00',
    non_cash_other_cy TEXT DEFAULT '0.00',
    non_cash_other_py TEXT DEFAULT '0.00',
    investing_other_cy TEXT DEFAULT '0.00',
    investing_other_py TEXT DEFAULT '0.00',
    financing_other_cy TEXT DEFAULT '0.00',
    financing_other_py TEXT DEFAULT '0.00',
    opening_cash_cy TEXT DEFAULT '0.00',
    opening_cash_py TEXT DEFAULT '0.00',
    checklist_json TEXT DEFAULT '{}'
);

CREATE TABLE IF NOT EXISTS financial_statement_versions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    version_label TEXT NOT NULL,
    snapshot_json TEXT NOT NULL,
    created_by TEXT DEFAULT 'User',
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS validation_results (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    check_code TEXT NOT NULL,
    category TEXT NOT NULL,
    title TEXT NOT NULL,
    status TEXT NOT NULL,
    message TEXT NOT NULL,
    overridden INTEGER DEFAULT 0,
    override_reason TEXT DEFAULT '',
    checked_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS export_history (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    export_type TEXT NOT NULL,
    file_path TEXT NOT NULL,
    unit TEXT DEFAULT 'Rupees',
    layout TEXT DEFAULT 'Detailed',
    exported_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS working_papers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    note_ref TEXT NOT NULL,
    title TEXT NOT NULL,
    file_path TEXT NOT NULL,
    uploaded_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS audit_logs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    user_name TEXT DEFAULT 'User',
    client_id INTEGER,
    fy_id INTEGER,
    activity TEXT NOT NULL,
    previous_value TEXT DEFAULT '',
    new_value TEXT DEFAULT '',
    description TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now','localtime'))
);

CREATE TABLE IF NOT EXISTS app_settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS cwip_schedule (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    fy_id INTEGER UNIQUE NOT NULL REFERENCES financial_years(id) ON DELETE CASCADE,
    opening_cy TEXT DEFAULT '0.00',
    additions_cy TEXT DEFAULT '0.00',
    capitalized_cy TEXT DEFAULT '0.00',
    closing_cy TEXT DEFAULT '0.00',
    opening_py TEXT DEFAULT '0.00',
    additions_py TEXT DEFAULT '0.00',
    capitalized_py TEXT DEFAULT '0.00',
    closing_py TEXT DEFAULT '0.00'
);
"""


class DatabaseManager:
    """Manages SQLite connections, schema initialization, and safe backups."""

    def __init__(self, db_path: Path):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize_schema()

    def get_connection(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path), timeout=30.0)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        conn = self.get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    def initialize_schema(self) -> None:
        with self.transaction() as conn:
            conn.executescript(SCHEMA_SQL)
            # Migration-safe columns for revised 11-column Trial Balance groupings
            tb_cols = {r[1] for r in conn.execute("PRAGMA table_info(trial_balance_lines)").fetchall()}
            for col in (
                "note_grouping_cy", "sub_note_grouping_cy", "annexure_grouping_cy",
                "face_grouping_py", "note_grouping_py", "sub_note_grouping_py", "annexure_grouping_py",
            ):
                if col not in tb_cols:
                    conn.execute(f"ALTER TABLE trial_balance_lines ADD COLUMN {col} TEXT DEFAULT ''")

            lm_cols = {r[1] for r in conn.execute("PRAGMA table_info(ledger_mappings)").fetchall()}
            for col in (
                "note_grouping_cy", "sub_note_grouping_cy", "annexure_grouping_cy",
                "face_grouping_py", "note_grouping_py", "sub_note_grouping_py", "annexure_grouping_py",
            ):
                if col not in lm_cols:
                    conn.execute(f"ALTER TABLE ledger_mappings ADD COLUMN {col} TEXT DEFAULT ''")

    def backup_to(self, dest_db_path: Path) -> None:
        """Transaction-safe online SQLite backup."""
        dest_db_path = Path(dest_db_path)
        dest_db_path.parent.mkdir(parents=True, exist_ok=True)
        src = self.get_connection()
        dst = sqlite3.connect(str(dest_db_path))
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()

    def restore_from(self, src_db_path: Path) -> None:
        """Transaction-safe restore from a backup SQLite file."""
        src_db_path = Path(src_db_path)
        if not src_db_path.exists():
            raise FileNotFoundError(f"Backup file not found: {src_db_path}")
        src = sqlite3.connect(str(src_db_path))
        dst = self.get_connection()
        try:
            src.backup(dst)
        finally:
            dst.close()
            src.close()
