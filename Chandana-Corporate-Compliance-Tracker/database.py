"""
database.py - SQLite storage for the Corporate Compliance Intelligence System.

All SQL lives in this file, so the rest of the application never writes SQL.
Tables (created automatically on first run):
  1. clients               - corporate clients of the CA firm
  2. documents             - uploaded documents (metadata only, not the text)
  3. company_profiles      - one row per approved profile version
     extracted_fields      - the fields of each profile (AI value + CA-final value)
  4. compliance_rules      - rules loaded from rules.json (used from Phase 5)
  5. client_compliances    - applicability results per client (Phase 5)
  6. compliance_tracking   - tracker records (Phase 6)
  7. approvals             - who approved what, and when
No API keys are ever stored here.
"""
import json
import os
import sqlite3
from contextlib import contextmanager
from pathlib import Path

DB_PATH = Path(os.getenv("COMPLIANCE_DB_PATH") or Path(__file__).parent / "compliance.db")

SCHEMA = """
CREATE TABLE IF NOT EXISTS clients (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    client_name     TEXT NOT NULL,
    cin             TEXT,
    pan             TEXT,
    contact_person  TEXT,
    email           TEXT,
    notes           TEXT,
    is_active       INTEGER NOT NULL DEFAULT 1,
    created_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_clients_cin ON clients(cin) WHERE cin IS NOT NULL;

CREATE TABLE IF NOT EXISTS documents (
    id               INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id        INTEGER REFERENCES clients(id),
    file_name        TEXT NOT NULL,
    stored_name      TEXT NOT NULL,
    file_type        TEXT NOT NULL,
    file_size_bytes  INTEGER,
    sha256           TEXT NOT NULL,
    page_count       INTEGER,
    uploaded_at      TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_documents_client ON documents(client_id);
CREATE INDEX IF NOT EXISTS ix_documents_sha ON documents(sha256);

CREATE TABLE IF NOT EXISTS company_profiles (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL REFERENCES clients(id),
    financial_year      TEXT,
    is_current          INTEGER NOT NULL DEFAULT 1,
    assumptions_json    TEXT,
    conflicts_json      TEXT,
    other_info_json     TEXT,
    source_files_json   TEXT,
    approved_by         TEXT NOT NULL,
    approved_at         TEXT NOT NULL,
    created_at          TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_profiles_client ON company_profiles(client_id);

CREATE TABLE IF NOT EXISTS extracted_fields (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    profile_id          INTEGER NOT NULL REFERENCES company_profiles(id),
    field_key           TEXT NOT NULL,
    ai_value            TEXT,
    final_value         TEXT,
    source_document     TEXT,
    source_location     TEXT,
    confidence          TEXT,
    extraction_type     TEXT,
    calculation         TEXT,
    verification_status TEXT NOT NULL,
    UNIQUE (profile_id, field_key)
);

CREATE TABLE IF NOT EXISTS compliance_rules (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    rule_id                 TEXT NOT NULL,
    name                    TEXT NOT NULL,
    legislation             TEXT NOT NULL,
    section                 TEXT,
    rule_version            TEXT NOT NULL,
    effective_from          TEXT,
    effective_to            TEXT,
    ca_verification_status  TEXT NOT NULL DEFAULT 'Pending',
    definition_json         TEXT NOT NULL,
    loaded_at               TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (rule_id, rule_version)
);

CREATE TABLE IF NOT EXISTS client_compliances (
    id                  INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id           INTEGER NOT NULL REFERENCES clients(id),
    profile_id          INTEGER NOT NULL REFERENCES company_profiles(id),
    rule_db_id          INTEGER NOT NULL REFERENCES compliance_rules(id),
    financial_year      TEXT,
    outcome             TEXT NOT NULL,
    reason              TEXT,
    info_used_json      TEXT,
    missing_info_json   TEXT,
    ca_status           TEXT NOT NULL DEFAULT 'Pending CA review',
    ca_remarks          TEXT,
    assessed_at         TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (profile_id, rule_db_id)
);

CREATE TABLE IF NOT EXISTS compliance_tracking (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id               INTEGER NOT NULL REFERENCES clients(id),
    client_compliance_id    INTEGER REFERENCES client_compliances(id),
    compliance_name         TEXT NOT NULL,
    applicable_act          TEXT,
    period                  TEXT,
    statutory_due_date      TEXT,
    internal_target_date    TEXT,
    assigned_to             TEXT,
    status                  TEXT NOT NULL DEFAULT 'Not started',
    remarks                 TEXT,
    completion_date         TEXT,
    document_reference      TEXT,
    created_at              TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    updated_at              TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_tracking_client ON compliance_tracking(client_id);

CREATE TABLE IF NOT EXISTS approvals (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id       INTEGER NOT NULL REFERENCES clients(id),
    approval_type   TEXT NOT NULL,
    reference_id    INTEGER,
    decision        TEXT NOT NULL,
    approved_by     TEXT NOT NULL,
    remarks         TEXT,
    approved_at     TEXT NOT NULL DEFAULT (datetime('now','localtime'))
);
CREATE INDEX IF NOT EXISTS ix_approvals_client ON approvals(client_id);
"""


@contextmanager
def connect():
    """Open a connection; commit on success, roll back on error, always close."""
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    """Create all tables if they do not exist yet."""
    with connect() as conn:
        conn.executescript(SCHEMA)


def _clean(text):
    """Strip text; empty becomes None."""
    if text is None:
        return None
    text = str(text).strip()
    return text or None


# ------------------------------------------------------------------ clients
def add_client(client_name, cin=None, pan=None, contact_person=None, email=None, notes=None) -> int:
    """Insert a client and return its id. Raises ValueError for duplicate CIN."""
    name = _clean(client_name)
    if not name:
        raise ValueError("Client name is required.")
    cin = _clean(cin).upper() if _clean(cin) else None
    pan = _clean(pan).upper() if _clean(pan) else None
    try:
        with connect() as conn:
            cursor = conn.execute(
                "INSERT INTO clients (client_name, cin, pan, contact_person, email, notes) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (name, cin, pan, _clean(contact_person), _clean(email), _clean(notes)),
            )
            return cursor.lastrowid
    except sqlite3.IntegrityError:
        raise ValueError("A client with this CIN is already registered.")


def list_clients() -> list:
    """All clients, with a flag showing whether an approved profile exists."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT c.*, "
            "(SELECT COUNT(*) FROM company_profiles p "
            " WHERE p.client_id = c.id AND p.is_current = 1) AS profiles "
            "FROM clients c ORDER BY c.client_name"
        ).fetchall()
    return [dict(r) for r in rows]


def get_client(client_id: int):
    with connect() as conn:
        row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
    return dict(row) if row else None


def find_client_by_cin(cin):
    cin = _clean(cin)
    if not cin:
        return None
    with connect() as conn:
        row = conn.execute("SELECT * FROM clients WHERE cin = ?", (cin.upper(),)).fetchone()
    return dict(row) if row else None


# ---------------------------------------------------------------- documents
def add_document(file_name, stored_name, file_type, file_size_bytes, sha256, page_count) -> int:
    """Record an uploaded file. If identical content was uploaded before, reuse that row."""
    with connect() as conn:
        existing = conn.execute("SELECT id FROM documents WHERE sha256 = ?", (sha256,)).fetchone()
        if existing:
            return existing["id"]
        cursor = conn.execute(
            "INSERT INTO documents (file_name, stored_name, file_type, file_size_bytes, "
            "sha256, page_count) VALUES (?, ?, ?, ?, ?, ?)",
            (file_name, stored_name, file_type, file_size_bytes, sha256, page_count),
        )
        return cursor.lastrowid


def list_documents(client_id: int) -> list:
    with connect() as conn:
        rows = conn.execute(
            "SELECT file_name, file_type, page_count, file_size_bytes, uploaded_at "
            "FROM documents WHERE client_id = ? ORDER BY uploaded_at DESC", (client_id,)
        ).fetchall()
    return [dict(r) for r in rows]


# ----------------------------------------------------------------- profiles
def save_approved_profile(client_id, profile, approved_by, remarks="", document_ids=None) -> int:
    """
    Save a CA-approved profile in ONE transaction:
    marks older profiles of the same client and financial year as not current,
    stores the profile and all its fields, links the documents and logs the approval.
    Returns the new profile id.
    """
    approved_by = _clean(approved_by)
    if not approved_by:
        raise ValueError("The name of the approving CA is required.")
    fields = profile["fields"]
    financial_year = (fields.get("financial_year") or {}).get("value")
    dump = lambda obj: json.dumps(obj, ensure_ascii=False)

    with connect() as conn:
        conn.execute(
            "UPDATE company_profiles SET is_current = 0 "
            "WHERE client_id = ? AND financial_year IS ?", (client_id, financial_year))
        cursor = conn.execute(
            "INSERT INTO company_profiles (client_id, financial_year, is_current, "
            "assumptions_json, conflicts_json, other_info_json, source_files_json, "
            "approved_by, approved_at) VALUES (?, ?, 1, ?, ?, ?, ?, ?, ?)",
            (client_id, financial_year, dump(profile.get("assumptions", [])),
             dump(profile.get("conflicts", [])), dump(profile.get("other_information", [])),
             dump(profile.get("source_files", [])), approved_by, profile["approved_at"]))
        profile_id = cursor.lastrowid

        conn.executemany(
            "INSERT INTO extracted_fields (profile_id, field_key, ai_value, final_value, "
            "source_document, source_location, confidence, extraction_type, calculation, "
            "verification_status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            [(profile_id, key, dump(f["ai_value"]), dump(f["value"]), f["source_document"],
              f["source_location"], f["confidence"], f["extraction_type"], f["calculation"],
              f["status"]) for key, f in fields.items()])

        for document_id in document_ids or []:
            conn.execute("UPDATE documents SET client_id = ? WHERE id = ?", (client_id, document_id))

        conn.execute(
            "INSERT INTO approvals (client_id, approval_type, reference_id, decision, "
            "approved_by, remarks, approved_at) VALUES (?, 'COMPANY_PROFILE', ?, 'Approved', ?, ?, ?)",
            (client_id, profile_id, approved_by, _clean(remarks), profile["approved_at"]))
        conn.execute("UPDATE clients SET updated_at = datetime('now','localtime') WHERE id = ?",
                     (client_id,))
    return profile_id


def get_profile(profile_id: int):
    """Load one profile in the same structure the application uses in memory."""
    with connect() as conn:
        head = conn.execute("SELECT * FROM company_profiles WHERE id = ?", (profile_id,)).fetchone()
        if not head:
            return None
        rows = conn.execute("SELECT * FROM extracted_fields WHERE profile_id = ? ORDER BY id",
                            (profile_id,)).fetchall()
    fields = {}
    for r in rows:
        fields[r["field_key"]] = {
            "value": json.loads(r["final_value"]) if r["final_value"] is not None else None,
            "ai_value": json.loads(r["ai_value"]) if r["ai_value"] is not None else None,
            "status": r["verification_status"],
            "source_document": r["source_document"],
            "source_location": r["source_location"],
            "confidence": r["confidence"],
            "extraction_type": r["extraction_type"],
            "calculation": r["calculation"],
        }
    return {
        "profile_id": head["id"],
        "client_id": head["client_id"],
        "financial_year": head["financial_year"],
        "approved_by": head["approved_by"],
        "approved_at": head["approved_at"],
        "is_current": bool(head["is_current"]),
        "fields": fields,
        "assumptions": json.loads(head["assumptions_json"] or "[]"),
        "conflicts": json.loads(head["conflicts_json"] or "[]"),
        "other_information": json.loads(head["other_info_json"] or "[]"),
        "source_files": json.loads(head["source_files_json"] or "[]"),
    }


def get_current_profile(client_id: int):
    """The most recently approved current profile of a client (or None)."""
    with connect() as conn:
        row = conn.execute(
            "SELECT id FROM company_profiles WHERE client_id = ? AND is_current = 1 "
            "ORDER BY approved_at DESC, id DESC LIMIT 1", (client_id,)).fetchone()
    return get_profile(row["id"]) if row else None


def list_profiles(client_id: int) -> list:
    """Version history of a client's profiles."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT id AS profile_id, financial_year, approved_by, approved_at, is_current "
            "FROM company_profiles WHERE client_id = ? ORDER BY id DESC", (client_id,)).fetchall()
    return [dict(r) for r in rows]


def list_approvals(client_id: int) -> list:
    with connect() as conn:
        rows = conn.execute(
            "SELECT approval_type, reference_id, decision, approved_by, remarks, approved_at "
            "FROM approvals WHERE client_id = ? ORDER BY id DESC", (client_id,)).fetchall()
    return [dict(r) for r in rows]