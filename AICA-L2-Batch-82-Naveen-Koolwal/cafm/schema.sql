-- CAFM database schema (SQLite). Idempotent: safe to run repeatedly.
CREATE TABLE IF NOT EXISTS meta (key TEXT PRIMARY KEY, value TEXT);

CREATE TABLE IF NOT EXISTS clients (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  client_code TEXT UNIQUE,
  name TEXT NOT NULL,
  pan TEXT, cin TEXT,
  category TEXT DEFAULT 'Individual',
  folder TEXT,
  fys TEXT DEFAULT '',
  flags TEXT DEFAULT '{}',
  notes TEXT,
  active INTEGER DEFAULT 1,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_clients_pan ON clients(pan) WHERE pan IS NOT NULL AND pan <> '';
CREATE TABLE IF NOT EXISTS client_gstins (
  gstin TEXT PRIMARY KEY, client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, state TEXT);
CREATE TABLE IF NOT EXISTS client_aliases (
  client_id INTEGER NOT NULL REFERENCES clients(id) ON DELETE CASCADE, alias TEXT NOT NULL,
  UNIQUE(client_id, alias));

CREATE TABLE IF NOT EXISTS files (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  path TEXT NOT NULL UNIQUE,
  dir TEXT, name TEXT, ext TEXT,
  size INTEGER, mtime REAL, ctime REAL,
  partial_hash TEXT, sha256 TEXT, phash TEXT, simhash TEXT, text_hash TEXT, text_len INTEGER DEFAULT 0,
  stage INTEGER DEFAULT 0,            -- 0 discovered, 1 partial-hashed, 2 extracted+classified
  scanned_at TEXT,
  deleted INTEGER DEFAULT 0, in_quarantine INTEGER DEFAULT 0, cloud_only INTEGER DEFAULT 0,
  client_id INTEGER REFERENCES clients(id) ON DELETE SET NULL,
  fy TEXT, ay TEXT, doc_type TEXT,
  confidence REAL DEFAULT 0, conf_detail TEXT,
  pan TEXT, gstin TEXT, cin TEXT,
  ocr_conf REAL, is_scanned INTEGER DEFAULT 0,
  pwd INTEGER DEFAULT 0, sec_flags TEXT DEFAULT '',
  meta TEXT,
  status TEXT DEFAULT 'new',          -- new, unclassified, ready, review, organised, manual
  classified_by TEXT,
  dup_status TEXT DEFAULT '',         -- '', original, duplicate
  suggested_dest TEXT, reason TEXT, error TEXT
);
CREATE INDEX IF NOT EXISTS ix_files_size ON files(size);
CREATE INDEX IF NOT EXISTS ix_files_partial ON files(size, partial_hash);
CREATE INDEX IF NOT EXISTS ix_files_sha ON files(sha256);
CREATE INDEX IF NOT EXISTS ix_files_client ON files(client_id);
CREATE INDEX IF NOT EXISTS ix_files_fy ON files(fy);
CREATE INDEX IF NOT EXISTS ix_files_doc ON files(doc_type);
CREATE INDEX IF NOT EXISTS ix_files_ext ON files(ext);
CREATE INDEX IF NOT EXISTS ix_files_status ON files(status);
CREATE INDEX IF NOT EXISTS ix_files_texthash ON files(text_hash);
CREATE INDEX IF NOT EXISTS ix_files_dir ON files(dir);
CREATE INDEX IF NOT EXISTS ix_files_stage ON files(stage);
CREATE INDEX IF NOT EXISTS ix_files_pan ON files(pan);
CREATE INDEX IF NOT EXISTS ix_files_gstin ON files(gstin);

CREATE TABLE IF NOT EXISTS file_text (file_id INTEGER PRIMARY KEY REFERENCES files(id) ON DELETE CASCADE, text TEXT);

CREATE TABLE IF NOT EXISTS dup_groups (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, score REAL, keep_file_id INTEGER,
  note TEXT, created_at TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE TABLE IF NOT EXISTS dup_members (
  group_id INTEGER NOT NULL REFERENCES dup_groups(id) ON DELETE CASCADE,
  file_id INTEGER NOT NULL REFERENCES files(id) ON DELETE CASCADE,
  role TEXT, score REAL, PRIMARY KEY (group_id, file_id));
CREATE INDEX IF NOT EXISTS ix_dupm_file ON dup_members(file_id);

CREATE TABLE IF NOT EXISTS review_queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT, file_id INTEGER NOT NULL UNIQUE REFERENCES files(id) ON DELETE CASCADE,
  suggested_client_id INTEGER, fy TEXT, doc_type TEXT, confidence REAL, dest TEXT, reason TEXT,
  status TEXT DEFAULT 'pending', created_at TEXT DEFAULT CURRENT_TIMESTAMP, resolved_at TEXT);
CREATE INDEX IF NOT EXISTS ix_review_status ON review_queue(status);

CREATE TABLE IF NOT EXISTS learned_rules (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, pattern TEXT NOT NULL,
  client_id INTEGER, doc_type TEXT, fy TEXT, hits INTEGER DEFAULT 1,
  created_at TEXT DEFAULT CURRENT_TIMESTAMP, UNIQUE(kind, pattern));

CREATE TABLE IF NOT EXISTS ops_log (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP, batch_id TEXT,
  op_type TEXT, src TEXT, dst TEXT, status TEXT, error TEXT, file_id INTEGER,
  undone INTEGER DEFAULT 0, undo_of INTEGER, note TEXT);
CREATE INDEX IF NOT EXISTS ix_ops_batch ON ops_log(batch_id);
CREATE INDEX IF NOT EXISTS ix_ops_status ON ops_log(status);

CREATE TABLE IF NOT EXISTS quarantine (
  id INTEGER PRIMARY KEY AUTOINCREMENT, file_id INTEGER, orig_path TEXT, q_path TEXT, size INTEGER,
  sha256 TEXT, ts TEXT DEFAULT CURRENT_TIMESTAMP, expires TEXT, status TEXT DEFAULT 'held',
  reason TEXT, group_id INTEGER);
CREATE TABLE IF NOT EXISTS audit (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP, actor TEXT, action TEXT, detail TEXT);
CREATE TABLE IF NOT EXISTS retry_queue (
  id INTEGER PRIMARY KEY AUTOINCREMENT, op_type TEXT, src TEXT, dst TEXT, reason TEXT, file_id INTEGER,
  attempts INTEGER DEFAULT 0, created_at TEXT DEFAULT CURRENT_TIMESTAMP, next_try TEXT, status TEXT DEFAULT 'pending');
CREATE TABLE IF NOT EXISTS compliance_overrides (
  client_id INTEGER NOT NULL, fy TEXT NOT NULL, doc_type TEXT NOT NULL, status TEXT, remarks TEXT,
  ts TEXT DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY (client_id, fy, doc_type));
CREATE TABLE IF NOT EXISTS scans (
  id INTEGER PRIMARY KEY AUTOINCREMENT, root TEXT, started TEXT, finished TEXT, status TEXT,
  total INTEGER DEFAULT 0, processed INTEGER DEFAULT 0, new_count INTEGER DEFAULT 0,
  changed INTEGER DEFAULT 0, removed INTEGER DEFAULT 0, note TEXT);
CREATE TABLE IF NOT EXISTS reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT DEFAULT CURRENT_TIMESTAMP, period_start TEXT, period_end TEXT,
  path_xlsx TEXT, path_pdf TEXT);
