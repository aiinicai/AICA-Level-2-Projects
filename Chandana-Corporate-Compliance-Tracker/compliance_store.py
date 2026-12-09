"""
compliance_store.py - Database functions for Module 2 (compliance applicability).

Uses the same SQLite database and connection helper as database.py.
Stores: rules (copied from rules.json), facts entered by the CA for a
client + financial year, applicability assessments, and CA decisions.
"""
import json
from datetime import datetime

from database import connect

EXTRA_SCHEMA = """
CREATE TABLE IF NOT EXISTS client_facts (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    client_id       INTEGER NOT NULL REFERENCES clients(id),
    financial_year  TEXT NOT NULL,
    fact_key        TEXT NOT NULL,
    fact_value      TEXT,
    entered_by      TEXT,
    updated_at      TEXT NOT NULL DEFAULT (datetime('now','localtime')),
    UNIQUE (client_id, financial_year, fact_key)
);
"""


def _now() -> str:
    return datetime.now().strftime("%d-%m-%Y %H:%M")


def init_store() -> None:
    """Create the extra table and the verification columns (safe to run every time)."""
    with connect() as conn:
        conn.executescript(EXTRA_SCHEMA)
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(compliance_rules)")}
        if "verified_by" not in columns:
            conn.execute("ALTER TABLE compliance_rules ADD COLUMN verified_by TEXT")
        if "verified_at" not in columns:
            conn.execute("ALTER TABLE compliance_rules ADD COLUMN verified_at TEXT")


# -------------------------------------------------------------------- rules
def sync_rules(rules_doc: dict) -> dict:
    """
    Copy rules.json into the compliance_rules table (insert or refresh the definition).
    The CA verification status already stored in the database is never overwritten.
    Returns {rule_id: {"db_id": int, "status": str, "verified_by": str, "verified_at": str}}.
    """
    with connect() as conn:
        for rule in rules_doc["rules"]:
            conn.execute(
                "INSERT INTO compliance_rules (rule_id, name, legislation, section, rule_version, "
                "effective_from, effective_to, ca_verification_status, definition_json) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) "
                "ON CONFLICT(rule_id, rule_version) DO UPDATE SET name = excluded.name, "
                "legislation = excluded.legislation, section = excluded.section, "
                "effective_from = excluded.effective_from, effective_to = excluded.effective_to, "
                "definition_json = excluded.definition_json",
                (rule["rule_id"], rule["name"], rule["legislation"], rule["section"],
                 rule["rule_version"], rule.get("effective_from"), rule.get("effective_to"),
                 rule["ca_verification_status"], json.dumps(rule, ensure_ascii=False)))
        mapping = {}
        for rule in rules_doc["rules"]:
            row = conn.execute(
                "SELECT id, ca_verification_status, verified_by, verified_at FROM compliance_rules "
                "WHERE rule_id = ? AND rule_version = ?",
                (rule["rule_id"], rule["rule_version"])).fetchone()
            mapping[rule["rule_id"]] = {"db_id": row["id"], "status": row["ca_verification_status"],
                                        "verified_by": row["verified_by"],
                                        "verified_at": row["verified_at"]}
    return mapping


def set_rule_verification(rule_db_id: int, status: str, verified_by: str) -> None:
    if status not in ("Pending", "CA verified"):
        raise ValueError("Invalid rule verification status.")
    if status == "CA verified" and not (verified_by or "").strip():
        raise ValueError("The name of the verifying CA is required.")
    with connect() as conn:
        conn.execute(
            "UPDATE compliance_rules SET ca_verification_status = ?, verified_by = ?, verified_at = ? "
            "WHERE id = ?",
            (status, verified_by.strip() if status == "CA verified" else None,
             _now() if status == "CA verified" else None, rule_db_id))


# -------------------------------------------------------------------- facts
def get_facts(client_id: int, financial_year: str) -> dict:
    with connect() as conn:
        rows = conn.execute(
            "SELECT fact_key, fact_value FROM client_facts WHERE client_id = ? AND financial_year = ?",
            (client_id, financial_year)).fetchall()
    return {r["fact_key"]: r["fact_value"] for r in rows}


def save_facts(client_id: int, financial_year: str, facts: dict, entered_by: str) -> None:
    """Save the facts (None or empty means 'unknown' and removes the stored value)."""
    if not (entered_by or "").strip():
        raise ValueError("The name of the CA entering the facts is required.")
    with connect() as conn:
        for key, value in facts.items():
            if value in (None, ""):
                conn.execute("DELETE FROM client_facts WHERE client_id = ? AND financial_year = ? "
                             "AND fact_key = ?", (client_id, financial_year, key))
            else:
                conn.execute(
                    "INSERT INTO client_facts (client_id, financial_year, fact_key, fact_value, "
                    "entered_by, updated_at) VALUES (?, ?, ?, ?, ?, datetime('now','localtime')) "
                    "ON CONFLICT(client_id, financial_year, fact_key) DO UPDATE SET "
                    "fact_value = excluded.fact_value, entered_by = excluded.entered_by, "
                    "updated_at = excluded.updated_at",
                    (client_id, financial_year, key, str(value), entered_by.strip()))


# ------------------------------------------------------------- assessments
def save_assessment(client_id: int, profile_id: int, evaluation: dict, rule_map: dict) -> int:
    """
    Save engine results. If a rule was assessed before for this profile, the result is
    refreshed; the CA decision is kept only if the engine outcome did not change.
    Returns the number of rows saved.
    """
    financial_year = evaluation["meta"]["financial_year"]
    with connect() as conn:
        for r in evaluation["results"]:
            details = {
                "inputs": r["inputs_used"], "reason_lines": r["reason_lines"],
                "statutory_due_date": r["statutory_due_date"], "due_date_note": r["due_date_note"],
                "flags": r["flags"], "annotations": r["annotations"],
                "rule_set_version": evaluation["meta"]["rule_set_version"],
                "evaluated_at": evaluation["meta"]["evaluated_at"],
            }
            conn.execute(
                "INSERT INTO client_compliances (client_id, profile_id, rule_db_id, financial_year, "
                "outcome, reason, info_used_json, missing_info_json, assessed_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime')) "
                "ON CONFLICT(profile_id, rule_db_id) DO UPDATE SET "
                "ca_status = CASE WHEN client_compliances.outcome = excluded.outcome "
                "                 THEN client_compliances.ca_status ELSE 'Pending CA review' END, "
                "ca_remarks = CASE WHEN client_compliances.outcome = excluded.outcome "
                "                  THEN client_compliances.ca_remarks ELSE NULL END, "
                "outcome = excluded.outcome, reason = excluded.reason, "
                "info_used_json = excluded.info_used_json, "
                "missing_info_json = excluded.missing_info_json, "
                "financial_year = excluded.financial_year, assessed_at = excluded.assessed_at",
                (client_id, profile_id, rule_map[r["rule_id"]]["db_id"], financial_year,
                 r["outcome"], "\n".join(r["reason_lines"]),
                 json.dumps(details, ensure_ascii=False),
                 json.dumps(r["missing_info"], ensure_ascii=False)))
    return len(evaluation["results"])


def list_assessments(profile_id: int) -> list:
    """Saved assessments of a profile, joined with rule details."""
    with connect() as conn:
        rows = conn.execute(
            "SELECT cc.id, cc.outcome, cc.reason, cc.info_used_json, cc.missing_info_json, "
            "cc.ca_status, cc.ca_remarks, cc.assessed_at, cc.financial_year, "
            "cr.id AS rule_db_id, cr.rule_id, cr.name, cr.legislation, cr.section, cr.rule_version, "
            "cr.ca_verification_status AS rule_status, cr.definition_json "
            "FROM client_compliances cc JOIN compliance_rules cr ON cr.id = cc.rule_db_id "
            "WHERE cc.profile_id = ? ORDER BY cr.id", (profile_id,)).fetchall()
    result = []
    for row in rows:
        item = dict(row)
        item["details"] = json.loads(item.pop("info_used_json") or "{}")
        item["missing"] = json.loads(item.pop("missing_info_json") or "[]")
        item["rule"] = json.loads(item.pop("definition_json"))
        result.append(item)
    return result


def record_decision(assessment_id: int, client_id: int, decision: str,
                    approved_by: str, remarks: str = "") -> None:
    """
    Save the CA decision on one assessment and log it in the approvals table.
    decision: 'Approved' | 'Overridden: Applicable' | 'Overridden: Not applicable'
    An override requires remarks.
    """
    if decision not in ("Approved", "Overridden: Applicable", "Overridden: Not applicable"):
        raise ValueError("Invalid decision.")
    if not (approved_by or "").strip():
        raise ValueError("The name of the reviewing CA is required.")
    if decision.startswith("Overridden") and not (remarks or "").strip():
        raise ValueError("Remarks are required when you override the engine result.")
    with connect() as conn:
        conn.execute("UPDATE client_compliances SET ca_status = ?, ca_remarks = ? WHERE id = ?",
                     (decision, (remarks or "").strip() or None, assessment_id))
        conn.execute(
            "INSERT INTO approvals (client_id, approval_type, reference_id, decision, approved_by, "
            "remarks, approved_at) VALUES (?, 'COMPLIANCE_APPLICABILITY', ?, ?, ?, ?, datetime('now','localtime'))",
            (client_id, assessment_id, decision, approved_by.strip(), (remarks or "").strip() or None))
