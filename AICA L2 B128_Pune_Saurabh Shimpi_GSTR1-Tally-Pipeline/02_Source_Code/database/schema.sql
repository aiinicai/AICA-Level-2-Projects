-- ============================================================================
-- GSTR-1 & Tally Automated Pipeline - SQLite Database Schema
-- Separate Database Layer (Normalized Relational Structure)
-- ============================================================================

PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS clients (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    gstin                   TEXT NOT NULL UNIQUE,
    legal_name              TEXT NOT NULL,
    trade_name              TEXT,
    state_code              TEXT NOT NULL,
    tally_company_name      TEXT NOT NULL DEFAULT '',
    tally_url               TEXT NOT NULL DEFAULT 'http://localhost:9000',
    tally_last_synced_at    TEXT NOT NULL DEFAULT '',
    gross_turnover          REAL NOT NULL DEFAULT 0.0,
    created_at              TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS company_invoice_formats (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL,
    format_name         TEXT NOT NULL,
    description         TEXT NOT NULL DEFAULT '',
    extraction_mode     TEXT NOT NULL DEFAULT 'AUTO',
    is_default          INTEGER NOT NULL DEFAULT 0,
    field_rules_json    TEXT NOT NULL DEFAULT '{}',
    line_item_regex     TEXT NOT NULL DEFAULT '',
    llm_format_hint     TEXT NOT NULL DEFAULT '',
    sample_pdf_name     TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
    UNIQUE (client_id, format_name)
);

CREATE TABLE IF NOT EXISTS ledger_mappings (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL,
    rule_key            TEXT NOT NULL,
    party_gstin         TEXT,
    party_name_pattern  TEXT,
    hsn_prefix          TEXT,
    supply_type         TEXT NOT NULL CHECK (supply_type IN ('INTRA', 'INTER')),
    gst_rate            REAL NOT NULL DEFAULT 18.0,
    party_ledger        TEXT NOT NULL,
    sales_ledger        TEXT NOT NULL,
    cgst_ledger         TEXT,
    sgst_ledger         TEXT,
    igst_ledger         TEXT,
    round_off_ledger    TEXT NOT NULL DEFAULT 'Round Off',
    confidence          REAL NOT NULL DEFAULT 1.0,
    source              TEXT NOT NULL DEFAULT 'SEED',
    usage_count         INTEGER NOT NULL DEFAULT 0,
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
    UNIQUE (client_id, rule_key)
);

CREATE TABLE IF NOT EXISTS invoices (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id               INTEGER NOT NULL,
    source_file             TEXT NOT NULL,
    source_path             TEXT NOT NULL DEFAULT '',
    page_number             INTEGER NOT NULL DEFAULT 0,
    raw_text                TEXT NOT NULL DEFAULT '',
    format_name             TEXT NOT NULL DEFAULT '',
    supplier_name           TEXT NOT NULL DEFAULT '',
    supplier_gstin          TEXT,
    supplier_state_code     TEXT,
    recipient_name          TEXT NOT NULL DEFAULT '',
    recipient_gstin         TEXT,
    invoice_number          TEXT NOT NULL,
    invoice_date            TEXT NOT NULL,
    place_of_supply_code    TEXT NOT NULL,
    place_of_supply_name    TEXT NOT NULL DEFAULT '',
    supply_type             TEXT NOT NULL CHECK (supply_type IN ('INTRA', 'INTER')),
    reverse_charge          INTEGER NOT NULL DEFAULT 0,
    invoice_type            TEXT NOT NULL DEFAULT 'R',
    gstr1_table             TEXT NOT NULL DEFAULT 'REVIEW_REQUIRED',
    taxable_value           REAL NOT NULL DEFAULT 0.0,
    cgst_rate               REAL NOT NULL DEFAULT 0.0,
    cgst_amount             REAL NOT NULL DEFAULT 0.0,
    sgst_rate               REAL NOT NULL DEFAULT 0.0,
    sgst_amount             REAL NOT NULL DEFAULT 0.0,
    igst_rate               REAL NOT NULL DEFAULT 0.0,
    igst_amount             REAL NOT NULL DEFAULT 0.0,
    cess_amount             REAL NOT NULL DEFAULT 0.0,
    round_off               REAL NOT NULL DEFAULT 0.0,
    invoice_total           REAL NOT NULL DEFAULT 0.0,
    extraction_method       TEXT NOT NULL DEFAULT 'PYMUPDF_HEURISTIC',
    extraction_confidence   REAL NOT NULL DEFAULT 0.0,
    validation_status       TEXT NOT NULL CHECK (validation_status IN ('VALID', 'WARNING', 'ERROR')),
    validation_errors_json  TEXT NOT NULL DEFAULT '[]',
    party_ledger            TEXT NOT NULL DEFAULT '',
    sales_ledger            TEXT NOT NULL DEFAULT '',
    cgst_ledger             TEXT,
    sgst_ledger             TEXT,
    igst_ledger             TEXT,
    round_off_ledger        TEXT NOT NULL DEFAULT 'Round Off',
    approved_for_export     INTEGER NOT NULL DEFAULT 0,
    is_duplicate            INTEGER NOT NULL DEFAULT 0,
    duplicate_reason        TEXT NOT NULL DEFAULT '',
    duplicate_of_id         INTEGER,
    duplicate_decision      TEXT NOT NULL DEFAULT 'NONE'
                            CHECK (duplicate_decision IN ('NONE', 'PENDING_REVIEW', 'CONSIDER', 'DO_NOT_CONSIDER')),
    created_at              TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at              TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS invoice_line_items (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id      INTEGER NOT NULL,
    line_no         INTEGER NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    hsn_sac         TEXT NOT NULL DEFAULT '',
    uqc             TEXT NOT NULL DEFAULT 'NOS',
    quantity        REAL NOT NULL DEFAULT 1.0,
    unit_price      REAL NOT NULL DEFAULT 0.0,
    taxable_value   REAL NOT NULL DEFAULT 0.0,
    gst_rate        REAL NOT NULL DEFAULT 18.0,
    cgst_amount     REAL NOT NULL DEFAULT 0.0,
    sgst_amount     REAL NOT NULL DEFAULT 0.0,
    igst_amount     REAL NOT NULL DEFAULT 0.0,
    cess_amount     REAL NOT NULL DEFAULT 0.0,
    FOREIGN KEY (invoice_id) REFERENCES invoices(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS export_logs (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL,
    export_type         TEXT NOT NULL CHECK (export_type IN ('TALLY_XML_FILE', 'TALLY_HTTP_PUSH', 'GSTR1_JSON', 'EXCEL_REVIEW_EXPORT')),
    target_path_or_url  TEXT NOT NULL,
    invoice_count       INTEGER NOT NULL DEFAULT 0,
    status              TEXT NOT NULL,
    response_summary    TEXT NOT NULL DEFAULT '',
    created_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS tally_ledgers (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id       INTEGER NOT NULL,
    ledger_name     TEXT NOT NULL,
    parent_group    TEXT NOT NULL DEFAULT '',
    pulled_at       TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
    UNIQUE (client_id, ledger_name)
);

CREATE TABLE IF NOT EXISTS tally_column_mappings (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL,
    tally_field         TEXT NOT NULL,
    invoice_source_col  TEXT NOT NULL,
    default_tally_ledger TEXT NOT NULL DEFAULT '',
    notes               TEXT NOT NULL DEFAULT '',
    updated_at          TEXT NOT NULL DEFAULT (datetime('now')),
    FOREIGN KEY (client_id) REFERENCES clients(id) ON DELETE CASCADE,
    UNIQUE (client_id, tally_field)
);

CREATE INDEX IF NOT EXISTS idx_invoices_client_id ON invoices (client_id, id DESC);
CREATE INDEX IF NOT EXISTS idx_invoices_client_table ON invoices (client_id, gstr1_table);
CREATE INDEX IF NOT EXISTS idx_invoices_status ON invoices (validation_status);
CREATE INDEX IF NOT EXISTS idx_invoices_dup ON invoices (client_id, is_duplicate, duplicate_decision);
CREATE INDEX IF NOT EXISTS idx_line_items_invoice ON invoice_line_items (invoice_id, line_no);
CREATE INDEX IF NOT EXISTS idx_mappings_client ON ledger_mappings (client_id, supply_type, gst_rate);
CREATE INDEX IF NOT EXISTS idx_formats_client ON company_invoice_formats (client_id, is_default);
CREATE INDEX IF NOT EXISTS idx_tally_ledgers_client ON tally_ledgers (client_id, parent_group);

CREATE TABLE IF NOT EXISTS app_users (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    username        TEXT NOT NULL UNIQUE,
    display_name    TEXT NOT NULL DEFAULT '',
    role            TEXT NOT NULL DEFAULT 'CA_ADMIN' CHECK (role IN ('CA_ADMIN', 'STAFF')),
    password_hash   TEXT NOT NULL,
    is_active       INTEGER NOT NULL DEFAULT 1,
    last_login_at   TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS app_licenses (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    license_key     TEXT NOT NULL UNIQUE,
    plan_code       TEXT NOT NULL DEFAULT 'STANDARD',
    plan_name       TEXT NOT NULL DEFAULT '',
    licensed_to     TEXT NOT NULL DEFAULT '',
    issued_date     TEXT NOT NULL DEFAULT '',
    expiry_date     TEXT NOT NULL DEFAULT '',
    activated_at    TEXT NOT NULL DEFAULT (datetime('now')),
    is_active       INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS app_settings (
    setting_key     TEXT PRIMARY KEY,
    setting_value   TEXT NOT NULL DEFAULT '',
    updated_at      TEXT NOT NULL DEFAULT (datetime('now'))
);
