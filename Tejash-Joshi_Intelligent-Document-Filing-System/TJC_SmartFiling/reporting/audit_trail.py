"""History search and export."""
from __future__ import annotations

from pathlib import Path

from database.database_manager import Database
from utils.security_utils import excel_safe

HISTORY_COLUMNS = ["id", "batch_id", "processed_at", "original_name", "new_name", "client_name", "category", "doc_date",
                   "fy", "month", "reference_no", "counterparty", "status", "score", "method", "original_path",
                   "dest_path", "file_hash", "error_code", "error_desc", "remarks"]


def search_history(db: Database, client: str = "", filename: str = "", category: str = "", status: str = "",
                   batch_id: str = "", date_from: str = "", date_to: str = "", doc_date_from: str = "",
                   doc_date_to: str = "", limit: int = 2000) -> list:
    sql = f"SELECT {','.join(HISTORY_COLUMNS)} FROM file_records WHERE 1=1"
    p: list = []
    if client:
        sql += " AND client_name LIKE ?"
        p.append(f"%{client}%")
    if filename:
        sql += " AND (original_name LIKE ? OR new_name LIKE ?)"
        p += [f"%{filename}%"] * 2
    if category:
        sql += " AND category=?"
        p.append(category)
    if status:
        sql += " AND status=?"
        p.append(status)
    if batch_id:
        sql += " AND batch_id LIKE ?"
        p.append(f"%{batch_id}%")
    if date_from:
        sql += " AND substr(processed_at,1,10)>=?"
        p.append(date_from)
    if date_to:
        sql += " AND substr(processed_at,1,10)<=?"
        p.append(date_to)
    if doc_date_from:
        sql += " AND doc_date>=?"
        p.append(doc_date_from)
    if doc_date_to:
        sql += " AND doc_date<=?"
        p.append(doc_date_to)
    sql += " ORDER BY id DESC LIMIT ?"
    p.append(limit)
    return db.query(sql, p)


def export_history(rows, path: Path | str) -> Path:
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.title = "History"
    ws.append(HISTORY_COLUMNS)
    for r in rows:
        ws.append([excel_safe(r[c]) for c in HISTORY_COLUMNS])
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    wb.save(path)
    return Path(path)


def audit_entries(db: Database, limit: int = 1000) -> list:
    return db.query("SELECT * FROM audit_log ORDER BY id DESC LIMIT ?", (limit,))
