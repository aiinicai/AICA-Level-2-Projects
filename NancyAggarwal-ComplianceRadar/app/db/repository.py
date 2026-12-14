"""SQLite3 repository for storing client assessments, document progress, and CA firm settings."""

from __future__ import annotations

import json
import sqlite3
from dataclasses import asdict, dataclass
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Tuple

from app.config import DB_PATH
from app.models.client import ClientAssessmentInput
from app.models.rule import AssessmentSummary


@dataclass
class FirmSettings:
    """CA firm branding & signatory settings for PDF reports."""

    firm_name: str = "M/s. Chartered Accountants & Associates"
    membership_no: str = "FRN: 000000N / M.No.: 000000"
    contact_info: str = "Email: compliance@cafirm.in | Phone: +91-98000-00000"
    logo_path: str = ""


@dataclass
class SavedAssessmentMeta:
    """Lightweight metadata row for listing saved assessments."""

    id: int
    client_name: str
    pan: str
    constitution: str
    financial_year: str
    updated_at: str


class ComplianceRepository:
    """SQLite3 data access layer."""

    def __init__(self, db_path: Path = DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS assessments (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    client_name TEXT NOT NULL,
                    pan TEXT DEFAULT '',
                    constitution TEXT NOT NULL,
                    financial_year TEXT NOT NULL,
                    input_json TEXT NOT NULL,
                    summary_json TEXT NOT NULL,
                    doc_progress_json TEXT NOT NULL DEFAULT '{}',
                    updated_at TEXT NOT NULL
                )
                """
            )
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS settings (
                    key TEXT PRIMARY KEY,
                    value TEXT NOT NULL
                )
                """
            )
            conn.commit()

    def save_assessment(
        self,
        client_input: ClientAssessmentInput,
        summary: AssessmentSummary,
        doc_progress: Optional[Dict[str, List[str]]] = None,
        assessment_id: Optional[int] = None,
    ) -> int:
        """Insert or update a client assessment. Returns the row ID."""
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        input_json = client_input.model_dump_json()
        summary_json = summary.model_dump_json()
        progress_json = json.dumps(doc_progress or {}, ensure_ascii=False)

        with self._connect() as conn:
            if assessment_id is not None:
                cur = conn.execute(
                    """
                    UPDATE assessments
                    SET client_name = ?, pan = ?, constitution = ?, financial_year = ?,
                        input_json = ?, summary_json = ?, doc_progress_json = ?, updated_at = ?
                    WHERE id = ?
                    """,
                    (
                        client_input.entity.client_name,
                        client_input.entity.pan,
                        client_input.entity.constitution,
                        client_input.entity.financial_year,
                        input_json,
                        summary_json,
                        progress_json,
                        now,
                        assessment_id,
                    ),
                )
                if cur.rowcount > 0:
                    conn.commit()
                    return assessment_id

            cur = conn.execute(
                """
                INSERT INTO assessments
                (client_name, pan, constitution, financial_year, input_json, summary_json, doc_progress_json, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    client_input.entity.client_name,
                    client_input.entity.pan,
                    client_input.entity.constitution,
                    client_input.entity.financial_year,
                    input_json,
                    summary_json,
                    progress_json,
                    now,
                ),
            )
            conn.commit()
            return int(cur.lastrowid)

    def list_assessments(self) -> List[SavedAssessmentMeta]:
        """List all saved assessments ordered by most recently updated."""
        with self._connect() as conn:
            rows = conn.execute(
                """
                SELECT id, client_name, pan, constitution, financial_year, updated_at
                FROM assessments
                ORDER BY updated_at DESC, id DESC
                """
            ).fetchall()
        return [
            SavedAssessmentMeta(
                id=row["id"],
                client_name=row["client_name"],
                pan=row["pan"],
                constitution=row["constitution"],
                financial_year=row["financial_year"],
                updated_at=row["updated_at"],
            )
            for row in rows
        ]

    def load_assessment(
        self, assessment_id: int
    ) -> Optional[Tuple[ClientAssessmentInput, AssessmentSummary, Dict[str, List[str]]]]:
        """Load a saved assessment by ID."""
        with self._connect() as conn:
            row = conn.execute(
                "SELECT input_json, summary_json, doc_progress_json FROM assessments WHERE id = ?",
                (assessment_id,),
            ).fetchone()
        if row is None:
            return None
        client_input = ClientAssessmentInput.model_validate_json(row["input_json"])
        summary = AssessmentSummary.model_validate_json(row["summary_json"])
        doc_progress = json.loads(row["doc_progress_json"] or "{}")
        return client_input, summary, doc_progress

    def delete_assessment(self, assessment_id: int) -> None:
        with self._connect() as conn:
            conn.execute("DELETE FROM assessments WHERE id = ?", (assessment_id,))
            conn.commit()

    def get_firm_settings(self) -> FirmSettings:
        with self._connect() as conn:
            rows = conn.execute("SELECT key, value FROM settings").fetchall()
        data = {r["key"]: r["value"] for r in rows}
        defaults = asdict(FirmSettings())
        for k in defaults:
            if k in data:
                defaults[k] = data[k]
        return FirmSettings(**defaults)

    def save_firm_settings(self, settings: FirmSettings) -> None:
        with self._connect() as conn:
            for k, v in asdict(settings).items():
                conn.execute(
                    "INSERT INTO settings(key, value) VALUES (?, ?) "
                    "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                    (k, str(v)),
                )
            conn.commit()
