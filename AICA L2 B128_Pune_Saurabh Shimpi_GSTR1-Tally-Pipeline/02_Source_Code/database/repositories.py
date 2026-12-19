"""Repository layer encapsulating all SQLite CRUD operations."""

from __future__ import annotations

import json
import sqlite3
from typing import Any

from .connection import DatabaseManager


def _row_to_dict(row: sqlite3.Row | None) -> dict[str, Any] | None:
    return dict(row) if row is not None else None


class ClientRepository:
    """CRUD operations for multi-company CA client GSTIN profiles."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_clients(self) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM clients ORDER BY id ASC").fetchall()
            return [dict(r) for r in rows]

    def get_by_id(self, client_id: int) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
            return _row_to_dict(row)

    def get_by_gstin(self, gstin: str) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM clients WHERE gstin = ?", (gstin.upper().strip(),)
            ).fetchone()
            return _row_to_dict(row)

    def upsert_client(
        self,
        gstin: str,
        legal_name: str,
        state_code: str,
        tally_company_name: str = "",
        trade_name: str = "",
        tally_url: str = "http://localhost:9000",
        tally_last_synced_at: str = "",
        gross_turnover: float = 0.0,
    ) -> int:
        gstin_clean = gstin.upper().strip()
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO clients (
                    gstin, legal_name, trade_name, state_code,
                    tally_company_name, tally_url, tally_last_synced_at, gross_turnover
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(gstin) DO UPDATE SET
                    legal_name = excluded.legal_name,
                    trade_name = excluded.trade_name,
                    state_code = excluded.state_code,
                    tally_company_name = CASE
                        WHEN excluded.tally_company_name <> '' THEN excluded.tally_company_name
                        ELSE clients.tally_company_name
                    END,
                    tally_url = excluded.tally_url,
                    tally_last_synced_at = CASE
                        WHEN excluded.tally_last_synced_at <> '' THEN excluded.tally_last_synced_at
                        ELSE clients.tally_last_synced_at
                    END,
                    gross_turnover = excluded.gross_turnover
                """,
                (
                    gstin_clean,
                    legal_name,
                    trade_name,
                    state_code,
                    tally_company_name,
                    tally_url,
                    tally_last_synced_at,
                    float(gross_turnover or 0.0),
                ),
            )
            row = conn.execute(
                "SELECT id FROM clients WHERE gstin = ?", (gstin_clean,)
            ).fetchone()
            return int(row["id"])

    def update_tally_company(
        self,
        client_id: int,
        tally_company_name: str,
        tally_url: str | None = None,
    ) -> None:
        """Persist a Tally company name pulled directly from a live Tally instance."""
        with self.db.transaction() as conn:
            if tally_url:
                conn.execute(
                    """
                    UPDATE clients
                    SET tally_company_name = ?, tally_url = ?, tally_last_synced_at = datetime('now')
                    WHERE id = ?
                    """,
                    (tally_company_name.strip(), tally_url.strip(), client_id),
                )
            else:
                conn.execute(
                    """
                    UPDATE clients
                    SET tally_company_name = ?, tally_last_synced_at = datetime('now')
                    WHERE id = ?
                    """,
                    (tally_company_name.strip(), client_id),
                )

    def delete_client(self, client_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))


class CompanyFormatRepository:
    """CRUD operations for company-specific invoice extraction format templates."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def _hydrate(self, row: sqlite3.Row) -> dict[str, Any]:
        d = dict(row)
        d["is_default"] = bool(d["is_default"])
        try:
            d["field_rules"] = json.loads(d.pop("field_rules_json", "{}") or "{}")
        except json.JSONDecodeError:
            d["field_rules"] = {}
        return d

    def list_for_client(self, client_id: int) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM company_invoice_formats
                WHERE client_id = ?
                ORDER BY is_default DESC, id ASC
                """,
                (client_id,),
            ).fetchall()
            return [self._hydrate(r) for r in rows]

    def get_by_id(self, format_id: int) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM company_invoice_formats WHERE id = ?", (format_id,)
            ).fetchone()
            return self._hydrate(row) if row is not None else None

    def get_default_for_client(self, client_id: int) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT * FROM company_invoice_formats
                WHERE client_id = ?
                ORDER BY is_default DESC, id ASC
                LIMIT 1
                """,
                (client_id,),
            ).fetchone()
            return self._hydrate(row) if row is not None else None

    def upsert_format(
        self,
        client_id: int,
        format_name: str,
        description: str = "",
        extraction_mode: str = "AUTO",
        is_default: bool = False,
        field_rules: dict[str, Any] | None = None,
        line_item_regex: str = "",
        llm_format_hint: str = "",
        sample_pdf_name: str = "",
        format_id: int | None = None,
    ) -> int:
        rules_json = json.dumps(field_rules or {}, ensure_ascii=False)
        name_clean = format_name.strip()
        with self.db.transaction() as conn:
            if is_default:
                conn.execute(
                    "UPDATE company_invoice_formats SET is_default = 0 WHERE client_id = ?",
                    (client_id,),
                )
            if format_id:
                conn.execute(
                    """
                    UPDATE company_invoice_formats SET
                        format_name = ?, description = ?, extraction_mode = ?,
                        is_default = ?, field_rules_json = ?, line_item_regex = ?,
                        llm_format_hint = ?, sample_pdf_name = ?, updated_at = datetime('now')
                    WHERE id = ? AND client_id = ?
                    """,
                    (
                        name_clean,
                        description.strip(),
                        extraction_mode.strip() or "AUTO",
                        int(bool(is_default)),
                        rules_json,
                        line_item_regex.strip(),
                        llm_format_hint.strip(),
                        sample_pdf_name.strip(),
                        format_id,
                        client_id,
                    ),
                )
                return int(format_id)

            conn.execute(
                """
                INSERT INTO company_invoice_formats (
                    client_id, format_name, description, extraction_mode,
                    is_default, field_rules_json, line_item_regex,
                    llm_format_hint, sample_pdf_name, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(client_id, format_name) DO UPDATE SET
                    description = excluded.description,
                    extraction_mode = excluded.extraction_mode,
                    is_default = excluded.is_default,
                    field_rules_json = excluded.field_rules_json,
                    line_item_regex = excluded.line_item_regex,
                    llm_format_hint = excluded.llm_format_hint,
                    sample_pdf_name = excluded.sample_pdf_name,
                    updated_at = datetime('now')
                """,
                (
                    client_id,
                    name_clean,
                    description.strip(),
                    extraction_mode.strip() or "AUTO",
                    int(bool(is_default)),
                    rules_json,
                    line_item_regex.strip(),
                    llm_format_hint.strip(),
                    sample_pdf_name.strip(),
                ),
            )
            row = conn.execute(
                "SELECT id FROM company_invoice_formats WHERE client_id = ? AND format_name = ?",
                (client_id, name_clean),
            ).fetchone()
            return int(row["id"])

    def delete_format(self, format_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM company_invoice_formats WHERE id = ?", (format_id,))

    def upsert_general_format(
        self,
        format_name: str,
        description: str = "",
        extraction_mode: str = "AUTO",
        is_default: bool = False,
        field_rules: dict[str, Any] | None = None,
        line_item_regex: str = "",
        llm_format_hint: str = "",
        sample_pdf_name: str = "",
    ) -> list[int]:
        """Save or update a general parsing format across ALL companies in SQLite."""
        with self.db.transaction() as conn:
            client_rows = conn.execute("SELECT id FROM clients ORDER BY id ASC").fetchall()
        ids: list[int] = []
        for row in client_rows:
            fid = self.upsert_format(
                client_id=int(row["id"]),
                format_name=format_name,
                description=description,
                extraction_mode=extraction_mode,
                is_default=is_default,
                field_rules=field_rules,
                line_item_regex=line_item_regex,
                llm_format_hint=llm_format_hint,
                sample_pdf_name=sample_pdf_name,
            )
            ids.append(fid)
        return ids


class LedgerMappingRepository:
    """Persistence for Smart Ledger & GSTIN Auto-Mapper rules."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_for_client(self, client_id: int) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM ledger_mappings
                WHERE client_id = ?
                ORDER BY usage_count DESC, gst_rate ASC, id ASC
                """,
                (client_id,),
            ).fetchall()
            return [dict(r) for r in rows]

    def upsert_rule(
        self,
        client_id: int,
        rule_key: str,
        supply_type: str,
        gst_rate: float,
        party_ledger: str,
        sales_ledger: str,
        cgst_ledger: str | None = None,
        sgst_ledger: str | None = None,
        igst_ledger: str | None = None,
        round_off_ledger: str = "Round Off",
        party_gstin: str | None = None,
        party_name_pattern: str | None = None,
        hsn_prefix: str | None = None,
        confidence: float = 1.0,
        source: str = "USER_CONFIRMED",
    ) -> int:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO ledger_mappings (
                    client_id, rule_key, party_gstin, party_name_pattern, hsn_prefix,
                    supply_type, gst_rate, party_ledger, sales_ledger,
                    cgst_ledger, sgst_ledger, igst_ledger, round_off_ledger,
                    confidence, source, usage_count, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, datetime('now'))
                ON CONFLICT(client_id, rule_key) DO UPDATE SET
                    party_gstin = excluded.party_gstin,
                    party_name_pattern = excluded.party_name_pattern,
                    hsn_prefix = excluded.hsn_prefix,
                    supply_type = excluded.supply_type,
                    gst_rate = excluded.gst_rate,
                    party_ledger = excluded.party_ledger,
                    sales_ledger = excluded.sales_ledger,
                    cgst_ledger = excluded.cgst_ledger,
                    sgst_ledger = excluded.sgst_ledger,
                    igst_ledger = excluded.igst_ledger,
                    round_off_ledger = excluded.round_off_ledger,
                    confidence = excluded.confidence,
                    source = excluded.source,
                    usage_count = ledger_mappings.usage_count + 1,
                    updated_at = datetime('now')
                """,
                (
                    client_id,
                    rule_key,
                    party_gstin,
                    party_name_pattern,
                    hsn_prefix,
                    supply_type,
                    gst_rate,
                    party_ledger,
                    sales_ledger,
                    cgst_ledger,
                    sgst_ledger,
                    igst_ledger,
                    round_off_ledger,
                    confidence,
                    source,
                ),
            )
            row = conn.execute(
                "SELECT id FROM ledger_mappings WHERE client_id = ? AND rule_key = ?",
                (client_id, rule_key),
            ).fetchone()
            return int(row["id"])

    def increment_usage(self, rule_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE ledger_mappings SET usage_count = usage_count + 1, updated_at = datetime('now') WHERE id = ?",
                (rule_id,),
            )

    def update_rule_by_id(
        self,
        rule_id: int,
        supply_type: str,
        gst_rate: float,
        party_ledger: str,
        sales_ledger: str,
        cgst_ledger: str | None = None,
        sgst_ledger: str | None = None,
        igst_ledger: str | None = None,
        party_gstin: str | None = None,
        party_name_pattern: str | None = None,
        source: str = "USER_EDITED",
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE ledger_mappings SET
                    party_gstin = ?, party_name_pattern = ?, supply_type = ?, gst_rate = ?,
                    party_ledger = ?, sales_ledger = ?, cgst_ledger = ?, sgst_ledger = ?,
                    igst_ledger = ?, source = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (
                    party_gstin,
                    party_name_pattern,
                    supply_type,
                    gst_rate,
                    party_ledger,
                    sales_ledger,
                    cgst_ledger,
                    sgst_ledger,
                    igst_ledger,
                    source,
                    rule_id,
                ),
            )

    def delete_rule(self, rule_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM ledger_mappings WHERE id = ?", (rule_id,))


class InvoiceRepository:
    """CRUD and query operations for extracted invoices and line items."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def save_invoice(self, client_id: int, data: dict[str, Any]) -> int:
        """Insert or replace an invoice record along with its normalized line items."""
        errors_json = json.dumps(data.get("validation_errors", []), ensure_ascii=False)
        line_items = data.get("line_items", [])
        invoice_id = data.get("id")

        with self.db.transaction() as conn:
            if invoice_id:
                conn.execute(
                    """
                    UPDATE invoices SET
                        source_file = ?, source_path = ?, page_number = ?, raw_text = ?,
                        format_name = ?, supplier_name = ?, supplier_gstin = ?, supplier_state_code = ?,
                        recipient_name = ?, recipient_gstin = ?, invoice_number = ?, invoice_date = ?,
                        place_of_supply_code = ?, place_of_supply_name = ?, supply_type = ?,
                        reverse_charge = ?, invoice_type = ?, gstr1_table = ?,
                        taxable_value = ?, cgst_rate = ?, cgst_amount = ?,
                        sgst_rate = ?, sgst_amount = ?, igst_rate = ?, igst_amount = ?,
                        cess_amount = ?, round_off = ?, invoice_total = ?,
                        extraction_method = ?, extraction_confidence = ?,
                        validation_status = ?, validation_errors_json = ?,
                        party_ledger = ?, sales_ledger = ?, cgst_ledger = ?,
                        sgst_ledger = ?, igst_ledger = ?, round_off_ledger = ?,
                        approved_for_export = ?, is_duplicate = ?, duplicate_reason = ?,
                        duplicate_of_id = ?, duplicate_decision = ?, updated_at = datetime('now')
                    WHERE id = ?
                    """,
                    (
                        data["source_file"],
                        data.get("source_path", ""),
                        int(data.get("page_number", 0) or 0),
                        data.get("raw_text", ""),
                        data.get("format_name", ""),
                        data.get("supplier_name", ""),
                        data.get("supplier_gstin"),
                        data.get("supplier_state_code"),
                        data.get("recipient_name", ""),
                        data.get("recipient_gstin"),
                        data["invoice_number"],
                        data["invoice_date"],
                        data["place_of_supply_code"],
                        data.get("place_of_supply_name", ""),
                        data["supply_type"],
                        int(bool(data.get("reverse_charge", False))),
                        data.get("invoice_type", "R"),
                        data.get("gstr1_table", "REVIEW_REQUIRED"),
                        float(data.get("taxable_value", 0.0)),
                        float(data.get("cgst_rate", 0.0)),
                        float(data.get("cgst_amount", 0.0)),
                        float(data.get("sgst_rate", 0.0)),
                        float(data.get("sgst_amount", 0.0)),
                        float(data.get("igst_rate", 0.0)),
                        float(data.get("igst_amount", 0.0)),
                        float(data.get("cess_amount", 0.0)),
                        float(data.get("round_off", 0.0)),
                        float(data.get("invoice_total", 0.0)),
                        data.get("extraction_method", "PYMUPDF_HEURISTIC"),
                        float(data.get("extraction_confidence", 0.0)),
                        data["validation_status"],
                        errors_json,
                        data.get("party_ledger", ""),
                        data.get("sales_ledger", ""),
                        data.get("cgst_ledger"),
                        data.get("sgst_ledger"),
                        data.get("igst_ledger"),
                        data.get("round_off_ledger", "Round Off"),
                        int(bool(data.get("approved_for_export", False))),
                        int(bool(data.get("is_duplicate", False))),
                        data.get("duplicate_reason", ""),
                        data.get("duplicate_of_id"),
                        data.get("duplicate_decision", "NONE"),
                        invoice_id,
                    ),
                )
                conn.execute("DELETE FROM invoice_line_items WHERE invoice_id = ?", (invoice_id,))
            else:
                cur = conn.execute(
                    """
                    INSERT INTO invoices (
                        client_id, source_file, source_path, page_number, raw_text,
                        format_name, supplier_name, supplier_gstin, supplier_state_code,
                        recipient_name, recipient_gstin, invoice_number, invoice_date,
                        place_of_supply_code, place_of_supply_name, supply_type,
                        reverse_charge, invoice_type, gstr1_table,
                        taxable_value, cgst_rate, cgst_amount,
                        sgst_rate, sgst_amount, igst_rate, igst_amount,
                        cess_amount, round_off, invoice_total,
                        extraction_method, extraction_confidence,
                        validation_status, validation_errors_json,
                        party_ledger, sales_ledger, cgst_ledger,
                        sgst_ledger, igst_ledger, round_off_ledger,
                        approved_for_export, is_duplicate, duplicate_reason,
                        duplicate_of_id, duplicate_decision
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        client_id,
                        data["source_file"],
                        data.get("source_path", ""),
                        int(data.get("page_number", 0) or 0),
                        data.get("raw_text", ""),
                        data.get("format_name", ""),
                        data.get("supplier_name", ""),
                        data.get("supplier_gstin"),
                        data.get("supplier_state_code"),
                        data.get("recipient_name", ""),
                        data.get("recipient_gstin"),
                        data["invoice_number"],
                        data["invoice_date"],
                        data["place_of_supply_code"],
                        data.get("place_of_supply_name", ""),
                        data["supply_type"],
                        int(bool(data.get("reverse_charge", False))),
                        data.get("invoice_type", "R"),
                        data.get("gstr1_table", "REVIEW_REQUIRED"),
                        float(data.get("taxable_value", 0.0)),
                        float(data.get("cgst_rate", 0.0)),
                        float(data.get("cgst_amount", 0.0)),
                        float(data.get("sgst_rate", 0.0)),
                        float(data.get("sgst_amount", 0.0)),
                        float(data.get("igst_rate", 0.0)),
                        float(data.get("igst_amount", 0.0)),
                        float(data.get("cess_amount", 0.0)),
                        float(data.get("round_off", 0.0)),
                        float(data.get("invoice_total", 0.0)),
                        data.get("extraction_method", "PYMUPDF_HEURISTIC"),
                        float(data.get("extraction_confidence", 0.0)),
                        data["validation_status"],
                        errors_json,
                        data.get("party_ledger", ""),
                        data.get("sales_ledger", ""),
                        data.get("cgst_ledger"),
                        data.get("sgst_ledger"),
                        data.get("igst_ledger"),
                        data.get("round_off_ledger", "Round Off"),
                        int(bool(data.get("approved_for_export", False))),
                        int(bool(data.get("is_duplicate", False))),
                        data.get("duplicate_reason", ""),
                        data.get("duplicate_of_id"),
                        data.get("duplicate_decision", "NONE"),
                    ),
                )
                invoice_id = int(cur.lastrowid)

            if line_items:
                conn.executemany(
                    """
                    INSERT INTO invoice_line_items (
                        invoice_id, line_no, description, hsn_sac, uqc,
                        quantity, unit_price, taxable_value, gst_rate,
                        cgst_amount, sgst_amount, igst_amount, cess_amount
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    [
                        (
                            invoice_id,
                            idx,
                            item.get("description", ""),
                            item.get("hsn_sac", ""),
                            item.get("uqc", "NOS"),
                            float(item.get("quantity", 1.0)),
                            float(item.get("unit_price", 0.0)),
                            float(item.get("taxable_value", 0.0)),
                            float(item.get("gst_rate", 18.0)),
                            float(item.get("cgst_amount", 0.0)),
                            float(item.get("sgst_amount", 0.0)),
                            float(item.get("igst_amount", 0.0)),
                            float(item.get("cess_amount", 0.0)),
                        )
                        for idx, item in enumerate(line_items, start=1)
                    ],
                )
        return int(invoice_id)

    def set_approved_for_export(self, invoice_id: int, approved: bool) -> None:
        """Lightweight single-column toggle for UI checkbox clicks."""
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE invoices SET approved_for_export = ?, updated_at = datetime('now') WHERE id = ?",
                (int(bool(approved)), invoice_id),
            )

    def list_by_client(self, client_id: int) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM invoices WHERE client_id = ? ORDER BY id DESC",
                (client_id,),
            ).fetchall()
            if not rows:
                return []
            all_items = conn.execute(
                """
                SELECT ili.*
                FROM invoice_line_items ili
                JOIN invoices inv ON inv.id = ili.invoice_id
                WHERE inv.client_id = ?
                ORDER BY ili.invoice_id ASC, ili.line_no ASC
                """,
                (client_id,),
            ).fetchall()
            items_by_invoice: dict[int, list[dict[str, Any]]] = {}
            for item_row in all_items:
                d = dict(item_row)
                items_by_invoice.setdefault(int(d["invoice_id"]), []).append(d)

            result: list[dict[str, Any]] = []
            for row in rows:
                inv = dict(row)
                inv["validation_errors"] = json.loads(inv.pop("validation_errors_json", "[]"))
                inv["reverse_charge"] = bool(inv["reverse_charge"])
                inv["approved_for_export"] = bool(inv["approved_for_export"])
                inv["is_duplicate"] = bool(inv.get("is_duplicate", 0))
                inv["line_items"] = items_by_invoice.get(int(inv["id"]), [])
                result.append(inv)
            return result

    def get_by_id(self, invoice_id: int) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM invoices WHERE id = ?", (invoice_id,)).fetchone()
            if row is None:
                return None
            inv = dict(row)
            inv["validation_errors"] = json.loads(inv.pop("validation_errors_json", "[]"))
            inv["reverse_charge"] = bool(inv["reverse_charge"])
            inv["approved_for_export"] = bool(inv["approved_for_export"])
            inv["is_duplicate"] = bool(inv.get("is_duplicate", 0))
            items = conn.execute(
                "SELECT * FROM invoice_line_items WHERE invoice_id = ? ORDER BY line_no ASC",
                (invoice_id,),
            ).fetchall()
            inv["line_items"] = [dict(i) for i in items]
            return inv

    def delete_invoice(self, invoice_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM invoices WHERE id = ?", (invoice_id,))

    def clear_for_client(self, client_id: int) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM invoices WHERE client_id = ?", (client_id,))

    def update_duplicate_decision(
        self,
        invoice_id: int,
        decision: str,
        approved_for_export: bool,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE invoices
                SET duplicate_decision = ?, approved_for_export = ?, updated_at = datetime('now')
                WHERE id = ?
                """,
                (decision, int(bool(approved_for_export)), invoice_id),
            )


class ExportLogRepository:
    """Audit trail repository for Tally XML and GSTR-1 JSON exports."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def add_log(
        self,
        client_id: int,
        export_type: str,
        target_path_or_url: str,
        invoice_count: int,
        status: str,
        response_summary: str = "",
    ) -> int:
        with self.db.transaction() as conn:
            try:
                cur = conn.execute(
                    """
                    INSERT INTO export_logs (
                        client_id, export_type, target_path_or_url, invoice_count, status, response_summary
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (client_id, export_type, target_path_or_url, invoice_count, status, response_summary),
                )
                return int(cur.lastrowid)
            except Exception as exc:
                if "CHECK constraint" not in str(exc):
                    raise
                # Upgrade legacy export_logs schema to include EXCEL_REVIEW_EXPORT without data loss
                conn.executescript(
                    """
                    CREATE TABLE IF NOT EXISTS export_logs_v2 (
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
                    INSERT INTO export_logs_v2 (id, client_id, export_type, target_path_or_url, invoice_count, status, response_summary, created_at)
                    SELECT id, client_id, export_type, target_path_or_url, invoice_count, status, response_summary, created_at FROM export_logs;
                    DROP TABLE export_logs;
                    ALTER TABLE export_logs_v2 RENAME TO export_logs;
                    """
                )
                cur = conn.execute(
                    """
                    INSERT INTO export_logs (
                        client_id, export_type, target_path_or_url, invoice_count, status, response_summary
                    )
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (client_id, export_type, target_path_or_url, invoice_count, status, response_summary),
                )
                return int(cur.lastrowid)

    def list_recent(self, client_id: int, limit: int = 25) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                """
                SELECT * FROM export_logs
                WHERE client_id = ?
                ORDER BY id DESC
                LIMIT ?
                """,
                (client_id, limit),
            ).fetchall()
            return [dict(r) for r in rows]


class TallyLedgerRepository:
    """Stores Tally ledger names & parent groups (no balances or transactions)."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def replace_for_client(self, client_id: int, ledgers: list[dict[str, str]]) -> int:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM tally_ledgers WHERE client_id = ?", (client_id,))
            for entry in ledgers:
                name = (entry.get("ledger_name") or "").strip()
                if not name:
                    continue
                parent = (entry.get("parent_group") or "").strip()
                conn.execute(
                    """
                    INSERT INTO tally_ledgers (client_id, ledger_name, parent_group, pulled_at)
                    VALUES (?, ?, ?, datetime('now'))
                    ON CONFLICT(client_id, ledger_name) DO UPDATE SET
                        parent_group = excluded.parent_group,
                        pulled_at = datetime('now')
                    """,
                    (client_id, name, parent),
                )
            row = conn.execute(
                "SELECT COUNT(*) AS cnt FROM tally_ledgers WHERE client_id = ?", (client_id,)
            ).fetchone()
            return int(row["cnt"])

    def list_for_client(self, client_id: int) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM tally_ledgers WHERE client_id = ? ORDER BY parent_group ASC, ledger_name ASC",
                (client_id,),
            ).fetchall()
            return [dict(r) for r in rows]


class TallyColumnMappingRepository:
    """Stores mappings between imported invoice columns/text and Tally voucher columns."""

    DEFAULT_MAPPINGS: tuple[tuple[str, str, str, str], ...] = (
        ("PARTYLEDGERNAME", "recipient_name", "", "Party / Customer Debit Ledger"),
        ("PARTYGSTIN", "recipient_gstin", "", "Recipient 15-digit GSTIN"),
        ("VOUCHERNUMBER", "invoice_number", "", "Invoice Serial / Voucher Number"),
        ("DATE", "invoice_date", "", "Invoice Date (DD-MM-YYYY -> YYYYMMDD)"),
        ("PLACEOFSUPPLY", "place_of_supply_name", "", "Place of Supply State"),
        ("REFERENCE", "invoice_number", "", "Voucher Reference Number"),
        ("NARRATION", "line_items.description", "", "Voucher Narration from PDF text"),
        ("SALES_LEDGER", "taxable_value", "", "Sales Credit Ledger for Taxable Value"),
        ("CGST_LEDGER", "cgst_amount", "", "Output CGST Credit Ledger"),
        ("SGST_LEDGER", "sgst_amount", "", "Output SGST Credit Ledger"),
        ("IGST_LEDGER", "igst_amount", "", "Output IGST Credit Ledger"),
        ("ROUNDOFF_LEDGER", "round_off", "Round Off", "Rounding Residual Ledger"),
    )

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def list_for_client(self, client_id: int) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT * FROM tally_column_mappings WHERE client_id = ? ORDER BY id ASC",
                (client_id,),
            ).fetchall()
            if not rows:
                for t_field, src_col, def_ldg, notes in self.DEFAULT_MAPPINGS:
                    conn.execute(
                        """
                        INSERT OR IGNORE INTO tally_column_mappings
                        (client_id, tally_field, invoice_source_col, default_tally_ledger, notes)
                        VALUES (?, ?, ?, ?, ?)
                        """,
                        (client_id, t_field, src_col, def_ldg, notes),
                    )
                rows = conn.execute(
                    "SELECT * FROM tally_column_mappings WHERE client_id = ? ORDER BY id ASC",
                    (client_id,),
                ).fetchall()
            return [dict(r) for r in rows]

    def upsert_mapping(
        self,
        client_id: int,
        tally_field: str,
        invoice_source_col: str,
        default_tally_ledger: str = "",
        notes: str = "",
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO tally_column_mappings (
                    client_id, tally_field, invoice_source_col, default_tally_ledger, notes, updated_at
                )
                VALUES (?, ?, ?, ?, ?, datetime('now'))
                ON CONFLICT(client_id, tally_field) DO UPDATE SET
                    invoice_source_col = excluded.invoice_source_col,
                    default_tally_ledger = excluded.default_tally_ledger,
                    notes = excluded.notes,
                    updated_at = datetime('now')
                """,
                (
                    client_id,
                    tally_field.strip(),
                    invoice_source_col.strip(),
                    default_tally_ledger.strip(),
                    notes.strip(),
                ),
            )


def _compute_gstin_checksum(prefix14: str) -> str:
    """Compute official GSTIN 15th check character (base-36 Luhn mod 36)."""
    charset = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    factor = 1
    total = 0
    for ch in prefix14:
        code_point = charset.index(ch)
        digit = factor * code_point
        factor = 2 if factor == 1 else 1
        digit = (digit // 36) + (digit % 36)
        total += digit
    check_code = (36 - (total % 36)) % 36
    return charset[check_code]


def _seed_ledger_rules(mapping_repo: LedgerMappingRepository, client_id: int) -> None:
    default_rules = [
        ("DEFAULT_INTRA_5", "INTRA", 5.0, "Sundry Debtors - Local", "Local GST Sales @ 5%", "Output CGST @ 2.5%", "Output SGST @ 2.5%", None),
        ("DEFAULT_INTRA_12", "INTRA", 12.0, "Sundry Debtors - Local", "Local GST Sales @ 12%", "Output CGST @ 6%", "Output SGST @ 6%", None),
        ("DEFAULT_INTRA_18", "INTRA", 18.0, "Sundry Debtors - Local", "Local GST Sales @ 18%", "Output CGST @ 9%", "Output SGST @ 9%", None),
        ("DEFAULT_INTRA_28", "INTRA", 28.0, "Sundry Debtors - Local", "Local GST Sales @ 28%", "Output CGST @ 14%", "Output SGST @ 14%", None),
        ("DEFAULT_INTER_5", "INTER", 5.0, "Sundry Debtors - Interstate", "Interstate GST Sales @ 5%", None, None, "Output IGST @ 5%"),
        ("DEFAULT_INTER_12", "INTER", 12.0, "Sundry Debtors - Interstate", "Interstate GST Sales @ 12%", None, None, "Output IGST @ 12%"),
        ("DEFAULT_INTER_18", "INTER", 18.0, "Sundry Debtors - Interstate", "Interstate GST Sales @ 18%", None, None, "Output IGST @ 18%"),
        ("DEFAULT_INTER_28", "INTER", 28.0, "Sundry Debtors - Interstate", "Interstate GST Sales @ 28%", None, None, "Output IGST @ 28%"),
    ]
    for rule_key, supply_type, rate, party, sales, cgst, sgst, igst in default_rules:
        mapping_repo.upsert_rule(
            client_id=client_id,
            rule_key=rule_key,
            supply_type=supply_type,
            gst_rate=rate,
            party_ledger=party,
            sales_ledger=sales,
            cgst_ledger=cgst,
            sgst_ledger=sgst,
            igst_ledger=igst,
            confidence=0.95,
            source="SEED",
        )


STANDARD_FORMAT_NAME = "Standard GST Invoice Format"
STANDARD_FIELD_RULES: dict[str, Any] = {
    "split_pages_as_invoices": "AUTO",
    "default_hsn": "9983",
    "default_uqc": "SER",
    "default_gst_rate": "18",
}
_LEGACY_CONSOLIDATED_FORMATS: frozenset[str] = frozenset(
    {
        "General - All GST Invoices (Auto)",
        "General - KFinTech / RTA Tax Invoice (SAC 9971)",
        "General - MBKv11.70.4 Multi-Page Brokerage Bundle",
        "General - TallyPrime Standard Tax Invoice",
        "Aksha RTA Tax Invoice (CRTI/ASTI/AXTI)",
        "Aksha MBKv11.70.4 Multi-Page Brokerage Bundle",
        "Apex Standard Tax Invoice",
        "Apex Job-Work / Service Bill",
        "Deccan GTA / Freight Bill",
    }
)


def seed_general_formats_for_client(format_repo: CompanyFormatRepository, client_id: int) -> None:
    """Consolidate seeded templates into one unified standard invoice format per company."""
    existing = format_repo.list_for_client(client_id)
    for fmt in existing:
        if fmt["format_name"] in _LEGACY_CONSOLIDATED_FORMATS:
            format_repo.delete_format(int(fmt["id"]))

    remaining = format_repo.list_for_client(client_id)
    existing_names = {f["format_name"] for f in remaining}
    has_default = any(f.get("is_default") for f in remaining)

    if STANDARD_FORMAT_NAME not in existing_names:
        format_repo.upsert_format(
            client_id=client_id,
            format_name=STANDARD_FORMAT_NAME,
            description="Unified GST invoice format",
            extraction_mode="AUTO",
            is_default=not has_default,
            field_rules=dict(STANDARD_FIELD_RULES),
            llm_format_hint="GST Tax Invoice (Standard, RTA, MBK, TallyPrime).",
        )


def _ensure_aksha_company_and_formats(
    client_repo: ClientRepository,
    format_repo: CompanyFormatRepository,
    mapping_repo: LedgerMappingRepository,
) -> int:
    """Ensure Aksha profile & MF commission rule exist with the unified format."""
    existing = client_repo.get_by_gstin("27AAZCA8320M1ZX")
    if existing:
        aksha_id = int(existing["id"])
    else:
        aksha_id = client_repo.upsert_client(
            gstin="27AAZCA8320M1ZX",
            legal_name="AKSHA MONEYWORKS4U PRIVATE LIMITED",
            trade_name="Aksha Moneyworks4u (ARN-287729)",
            state_code="27",
            tally_company_name="",
            tally_url="http://localhost:9000",
        )
        _seed_ledger_rules(mapping_repo, aksha_id)
        mapping_repo.upsert_rule(
            client_id=aksha_id,
            rule_key="AKSHA_MF_INTRA_18",
            supply_type="INTRA",
            gst_rate=18.0,
            party_ledger="Sundry Debtors - Mutual Funds",
            sales_ledger="Mutual Fund Distribution Commission @ 18%",
            cgst_ledger="Output CGST @ 9%",
            sgst_ledger="Output SGST @ 9%",
            igst_ledger=None,
            hsn_prefix="997152",
            confidence=0.98,
            source="SEED",
        )
    seed_general_formats_for_client(format_repo, aksha_id)
    return aksha_id


class AuthLicenseRepository:
    """CRUD operations for application user logins, preferences, and activated license keys."""

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    def count_users(self) -> int:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM app_users").fetchone()
            return int(row["cnt"]) if row else 0

    def list_users(self) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute(
                "SELECT id, username, display_name, role, is_active, last_login_at, created_at FROM app_users ORDER BY id ASC"
            ).fetchall()
            return [dict(r) for r in rows]

    def get_user_by_username(self, username: str) -> dict[str, Any] | None:
        uname = (username or "").strip().lower()
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM app_users WHERE LOWER(username) = ?", (uname,)
            ).fetchone()
            return _row_to_dict(row)

    def create_user(
        self,
        username: str,
        password_hash: str,
        display_name: str = "",
        role: str = "STAFF",
    ) -> int:
        uname = (username or "").strip().lower()
        if not uname:
            raise ValueError("Username cannot be empty.")
        clean_role = role.upper().strip() if role.upper().strip() in ("CA_ADMIN", "STAFF") else "STAFF"
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO app_users (username, display_name, role, password_hash, is_active)
                VALUES (?, ?, ?, ?, 1)
                """,
                (uname, display_name.strip() or uname, clean_role, password_hash),
            )
            row = conn.execute("SELECT id FROM app_users WHERE LOWER(username) = ?", (uname,)).fetchone()
            return int(row["id"])

    def update_password(self, username: str, password_hash: str) -> None:
        uname = (username or "").strip().lower()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE app_users SET password_hash = ? WHERE LOWER(username) = ?",
                (password_hash, uname),
            )

    def record_login(self, username: str) -> None:
        uname = (username or "").strip().lower()
        with self.db.transaction() as conn:
            conn.execute(
                "UPDATE app_users SET last_login_at = datetime('now') WHERE LOWER(username) = ?",
                (uname,),
            )

    def save_license(
        self,
        license_key: str,
        plan_code: str,
        plan_name: str,
        issued_date: str,
        expiry_date: str,
        licensed_to: str = "",
    ) -> int:
        with self.db.transaction() as conn:
            conn.execute("UPDATE app_licenses SET is_active = 0 WHERE is_active = 1")
            conn.execute(
                """
                INSERT INTO app_licenses (
                    license_key, plan_code, plan_name, licensed_to, issued_date, expiry_date, is_active
                )
                VALUES (?, ?, ?, ?, ?, ?, 1)
                ON CONFLICT(license_key) DO UPDATE SET
                    plan_code = excluded.plan_code,
                    plan_name = excluded.plan_name,
                    licensed_to = CASE
                        WHEN excluded.licensed_to <> '' THEN excluded.licensed_to
                        ELSE app_licenses.licensed_to
                    END,
                    issued_date = excluded.issued_date,
                    expiry_date = excluded.expiry_date,
                    activated_at = datetime('now'),
                    is_active = 1
                """,
                (license_key, plan_code, plan_name, licensed_to.strip(), issued_date, expiry_date),
            )
            row = conn.execute(
                "SELECT id FROM app_licenses WHERE license_key = ?", (license_key,)
            ).fetchone()
            return int(row["id"])

    def get_active_license(self) -> dict[str, Any] | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT * FROM app_licenses WHERE is_active = 1 ORDER BY id DESC LIMIT 1"
            ).fetchone()
            return _row_to_dict(row)

    def list_licenses(self) -> list[dict[str, Any]]:
        with self.db.transaction() as conn:
            rows = conn.execute("SELECT * FROM app_licenses ORDER BY id DESC").fetchall()
            return [dict(r) for r in rows]

    def get_setting(self, key: str, default: str = "") -> str:
        with self.db.transaction() as conn:
            row = conn.execute(
                "SELECT setting_value FROM app_settings WHERE setting_key = ?", (key,)
            ).fetchone()
            return str(row["setting_value"]) if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO app_settings (setting_key, setting_value, updated_at)
                VALUES (?, ?, datetime('now'))
                ON CONFLICT(setting_key) DO UPDATE SET
                    setting_value = excluded.setting_value,
                    updated_at = datetime('now')
                """,
                (key, value),
            )


def _seed_default_admin_user(db: DatabaseManager) -> None:
    """Seed initial default CA Admin account if no users exist yet."""
    from logic.licensing import hash_password

    auth_repo = AuthLicenseRepository(db)
    if auth_repo.count_users() == 0:
        auth_repo.create_user(
            username="admin",
            password_hash=hash_password("admin123"),
            display_name="CA Administrator",
            role="CA_ADMIN",
        )


def seed_default_data(db: DatabaseManager) -> int:
    """Seed CA client profiles, unified format, default ledger rules, and admin login."""
    _seed_default_admin_user(db)
    client_repo = ClientRepository(db)
    format_repo = CompanyFormatRepository(db)
    mapping_repo = LedgerMappingRepository(db)

    existing = client_repo.list_clients()
    if existing:
        for c in existing:
            seed_general_formats_for_client(format_repo, int(c["id"]))
        _ensure_aksha_company_and_formats(client_repo, format_repo, mapping_repo)
        return int(existing[0]["id"])

    gstin_1 = "27AABCU9603R1Z" + _compute_gstin_checksum("27AABCU9603R1Z")
    client_1_id = client_repo.upsert_client(
        gstin=gstin_1,
        legal_name="Apex Precision Engineering Pvt Ltd",
        trade_name="Apex Precision",
        state_code="27",
        tally_company_name="",
        tally_url="http://localhost:9000",
    )
    _seed_ledger_rules(mapping_repo, client_1_id)

    gstin_2 = "29AABCD4412K1Z" + _compute_gstin_checksum("29AABCD4412K1Z")
    client_2_id = client_repo.upsert_client(
        gstin=gstin_2,
        legal_name="Deccan Logistics & Freight Pvt Ltd",
        trade_name="Deccan Logistics",
        state_code="29",
        tally_company_name="",
        tally_url="http://localhost:9000",
    )
    _seed_ledger_rules(mapping_repo, client_2_id)

    _ensure_aksha_company_and_formats(client_repo, format_repo, mapping_repo)
    for c in client_repo.list_clients():
        seed_general_formats_for_client(format_repo, int(c["id"]))
    return client_1_id
