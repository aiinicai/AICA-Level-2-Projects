CREATE TABLE settings (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL
);

CREATE TABLE clients (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_code TEXT UNIQUE,
    folder_name TEXT,
    folder_path TEXT,
    legal_name TEXT,
    trade_name TEXT,
    status TEXT NOT NULL DEFAULT 'Active',
    verification_status TEXT NOT NULL DEFAULT 'Unverified',
    path_status TEXT NOT NULL DEFAULT 'OK',
    last_reconciled TEXT,
    created_at TEXT NOT NULL,
    notes TEXT
);
CREATE INDEX idx_clients_path ON clients(folder_path);

-- kind: PAN GSTIN TAN BANK_ACCOUNT ALIAS ADDRESS
CREATE TABLE client_identifiers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    label TEXT,
    verified INTEGER NOT NULL DEFAULT 0,
    source TEXT,
    created_at TEXT NOT NULL,
    UNIQUE (client_id, kind, value)
);
CREATE INDEX idx_ident_value ON client_identifiers(kind, value);

CREATE TABLE identifier_suggestions (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    kind TEXT NOT NULL,
    value TEXT NOT NULL,
    label TEXT,
    source_file TEXT,
    doc_category TEXT,
    evidence TEXT,
    status TEXT NOT NULL DEFAULT 'Pending',
    created_at TEXT NOT NULL,
    UNIQUE (client_id, kind, value)
);

CREATE TABLE reconciliation_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    run_id TEXT NOT NULL,
    client_id INTEGER,
    client_name TEXT,
    previous_path TEXT,
    current_path TEXT,
    status TEXT,
    discrepancy TEXT,
    action_taken TEXT,
    pending_action TEXT,
    created_at TEXT NOT NULL
);

CREATE TABLE batches (
    batch_id TEXT PRIMARY KEY,
    mode TEXT,
    started_at TEXT,
    finished_at TEXT,
    source_dir TEXT,
    status TEXT,
    summary_json TEXT,
    report_path TEXT
);

CREATE TABLE file_records (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT NOT NULL,
    serial INTEGER,
    original_name TEXT,
    original_path TEXT,
    client_id INTEGER,
    client_name TEXT,
    category TEXT,
    doc_date TEXT,
    fy TEXT,
    month TEXT,
    reference_no TEXT,
    counterparty TEXT,
    counterparty_gstin TEXT,
    amount TEXT,
    new_name TEXT,
    dest_path TEXT,
    status TEXT,
    score REAL,
    method TEXT,
    evidence TEXT,
    processed_at TEXT,
    file_hash TEXT,
    remarks TEXT,
    error_code TEXT,
    error_desc TEXT,
    retry_status TEXT,
    extra_json TEXT
);
CREATE INDEX idx_fr_batch ON file_records(batch_id);
CREATE INDEX idx_fr_hash ON file_records(file_hash);
CREATE INDEX idx_fr_client ON file_records(client_id, category);

-- state: PLANNED COPIED CLAIMED COMPLETED FAILED RECOVERED UNDONE
CREATE TABLE journal (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    batch_id TEXT,
    file_record_id INTEGER,
    src_path TEXT NOT NULL,
    tmp_path TEXT,
    dest_path TEXT NOT NULL,
    sha256 TEXT,
    state TEXT NOT NULL,
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL,
    detail TEXT
);
CREATE INDEX idx_journal_state ON journal(state);
CREATE INDEX idx_journal_batch ON journal(batch_id);

CREATE TABLE audit_log (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ts TEXT NOT NULL,
    action TEXT NOT NULL,
    entity TEXT,
    entity_id TEXT,
    old_value TEXT,
    new_value TEXT,
    detail TEXT
);

CREATE TABLE learned_rules (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    kind TEXT NOT NULL,
    pattern TEXT NOT NULL,
    value TEXT NOT NULL,
    created_from TEXT,
    active INTEGER NOT NULL DEFAULT 1,
    created_at TEXT NOT NULL
);

CREATE TABLE folder_overrides (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id INTEGER NOT NULL REFERENCES clients(id),
    category TEXT NOT NULL,
    template TEXT NOT NULL,
    UNIQUE (client_id, category)
);
