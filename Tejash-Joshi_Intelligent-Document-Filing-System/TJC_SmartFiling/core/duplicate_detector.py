"""Exact (SHA-256) and business-level duplicate detection. Never deletes anything."""
from __future__ import annotations

from dataclasses import dataclass

from database.database_manager import Database
from core.errors import ST_MOVED


@dataclass
class DuplicateInfo:
    kind: str          # "exact" | "possible" | ""
    detail: str = ""
    other_path: str = ""


class DuplicateDetector:
    def __init__(self, db: Database):
        self.db = db
        self._batch_hashes: dict[str, str] = {}
        self._batch_keys: dict[tuple, str] = {}

    def reset_batch(self) -> None:
        self._batch_hashes.clear()
        self._batch_keys.clear()

    def check_exact(self, file_hash: str, path: str) -> DuplicateInfo:
        if file_hash in self._batch_hashes and self._batch_hashes[file_hash] != path:
            return DuplicateInfo("exact", "Identical to another file in this batch", self._batch_hashes[file_hash])
        r = self.db.one("SELECT dest_path, original_name FROM file_records WHERE file_hash=? AND status=? ORDER BY id DESC LIMIT 1",
                        (file_hash, ST_MOVED))
        self._batch_hashes.setdefault(file_hash, path)
        if r:
            return DuplicateInfo("exact", "Identical file was filed earlier", r["dest_path"] or "")
        return DuplicateInfo("")

    def check_business(self, client_id, category, counterparty_gstin, invoice_no, doc_date, amount, period, path) -> DuplicateInfo:
        if not client_id or not category:
            return DuplicateInfo("")
        if invoice_no:
            key = ("inv", client_id, category, counterparty_gstin or "", invoice_no.upper(), doc_date or "")
            sql = ("SELECT dest_path FROM file_records WHERE status=? AND client_id=? AND category=? AND "
                   "upper(reference_no)=? AND COALESCE(counterparty_gstin,'')=? AND COALESCE(doc_date,'')=? LIMIT 1")
            params = (ST_MOVED, client_id, category, invoice_no.upper(), counterparty_gstin or "", doc_date or "")
            detail = f"Same client, type, party and invoice number {invoice_no}"
        elif category == "bank_statement" and period:
            key = ("bank", client_id, period)
            sql = "SELECT dest_path FROM file_records WHERE status=? AND client_id=? AND category=? AND json_extract(extra_json,'$.period_key')=? LIMIT 1"
            params = (ST_MOVED, client_id, category, period)
            detail = f"Bank statement for the same account and period {period}"
        else:
            return DuplicateInfo("")
        if key in self._batch_keys and self._batch_keys[key] != path:
            return DuplicateInfo("possible", detail + " (in this batch)", self._batch_keys[key])
        self._batch_keys.setdefault(key, path)
        r = self.db.one(sql, params)
        if r:
            return DuplicateInfo("possible", detail, r["dest_path"] or "")
        return DuplicateInfo("")
