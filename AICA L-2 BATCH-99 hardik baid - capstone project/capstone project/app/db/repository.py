"""Repository layer for all SQLite operations and audit trail logging."""
import json
from typing import Any
from app.db.database import DatabaseManager
from app.models.enums import DEFAULT_ACCOUNTING_POLICIES, ENTITY_TERMINOLOGY_DEFAULTS, ICAI_CLASSIFICATIONS, ACCOUNTING_STANDARDS
from app.engine.mapping_engine import suggest_classification
from app.utils.decimal_utils import to_decimal
from app.utils.workspace_fs import ensure_client_fy_folders


class Repository:
    def __init__(self, db: DatabaseManager):
        self.db = db

    # ------------------------------------------------------------------
    # Audit Trail
    # ------------------------------------------------------------------
    def log_audit(
        self,
        activity: str,
        description: str = "",
        client_id: int | None = None,
        fy_id: int | None = None,
        previous_value: str = "",
        new_value: str = "",
        user_name: str = "User",
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO audit_logs (user_name, client_id, fy_id, activity, previous_value, new_value, description)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (user_name, client_id, fy_id, activity, str(previous_value), str(new_value), description),
            )

    def get_audit_logs(self, client_id: int | None = None, fy_id: int | None = None, limit: int = 500) -> list[dict]:
        with self.db.transaction() as conn:
            q = """
                SELECT a.*, c.name AS client_name, f.fy_label
                FROM audit_logs a
                LEFT JOIN clients c ON c.id = a.client_id
                LEFT JOIN financial_years f ON f.id = a.fy_id
                WHERE 1=1
            """
            params: list[Any] = []
            if client_id is not None:
                q += " AND a.client_id = ?"
                params.append(client_id)
            if fy_id is not None:
                q += " AND a.fy_id = ?"
                params.append(fy_id)
            q += " ORDER BY a.id DESC LIMIT ?"
            params.append(limit)
            return [dict(r) for r in conn.execute(q, params).fetchall()]

    # ------------------------------------------------------------------
    # Dashboard KPIs & Recent Projects
    # ------------------------------------------------------------------
    def get_dashboard_stats(self) -> dict[str, Any]:
        with self.db.transaction() as conn:
            total_clients = conn.execute("SELECT COUNT(*) FROM clients").fetchone()[0]
            active_projects = conn.execute("SELECT COUNT(*) FROM financial_years WHERE is_finalised = 0").fetchone()[0]
            completed_projects = conn.execute("SELECT COUNT(*) FROM financial_years WHERE is_finalised = 1").fetchone()[0]
            pending_reviews = conn.execute(
                "SELECT COUNT(*) FROM financial_years WHERE is_finalised = 0 AND tb_status = 'Imported'"
            ).fetchone()[0]
            recent = [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT f.id AS fy_id, f.client_id, c.name AS client_name, c.client_code,
                           c.entity_type, f.fy_label, f.tb_status, f.mapping_status,
                           f.fs_status, f.is_finalised, f.updated_at
                    FROM financial_years f
                    JOIN clients c ON c.id = f.client_id
                    ORDER BY f.updated_at DESC, f.id DESC
                    LIMIT 25
                    """
                ).fetchall()
            ]
            return {
                "total_clients": total_clients,
                "active_projects": active_projects,
                "completed_projects": completed_projects,
                "pending_reviews": pending_reviews,
                "last_working": recent[0]["client_name"] + " (" + recent[0]["fy_label"] + ")" if recent else "None",
                "recent_projects": recent,
            }

    # ------------------------------------------------------------------
    # Clients & Financial Years
    # ------------------------------------------------------------------
    def create_client(
        self,
        name: str,
        entity_type: str = "Proprietorship",
        pan: str = "",
        gstin: str = "",
        contact_email: str = "",
        contact_phone: str = "",
        clients_root=None,
    ) -> int:
        with self.db.transaction() as conn:
            cnt = conn.execute("SELECT COALESCE(MAX(id), 0) + 1 FROM clients").fetchone()[0]
            client_code = f"Client_{cnt:03d}"
            folder_path = str(clients_root / client_code) if clients_root else ""
            if clients_root:
                (clients_root / client_code).mkdir(parents=True, exist_ok=True)
            cur = conn.execute(
                """
                INSERT INTO clients (client_code, name, entity_type, pan, gstin, contact_email, contact_phone, folder_path)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (client_code, name.strip(), entity_type, pan.strip(), gstin.strip(), contact_email.strip(), contact_phone.strip(), folder_path),
            )
            client_id = cur.lastrowid
        self.log_audit("Client Created", f"Created client {name} ({client_code})", client_id=client_id)
        return client_id

    def list_clients(self) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM clients ORDER BY id DESC").fetchall()]

    def get_client(self, client_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM clients WHERE id = ?", (client_id,)).fetchone()
            return dict(row) if row else None

    def update_client(
        self,
        client_id: int,
        name: str,
        entity_type: str,
        pan: str = "",
        gstin: str = "",
        contact_email: str = "",
        contact_phone: str = "",
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE clients
                SET name = ?, entity_type = ?, pan = ?, gstin = ?,
                    contact_email = ?, contact_phone = ?, updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (name.strip(), entity_type, pan.strip(), gstin.strip(), contact_email.strip(), contact_phone.strip(), client_id),
            )
            # Keep entity_info basic name/type/PAN/GSTIN synced for open projects
            conn.execute(
                """
                UPDATE entity_info
                SET entity_name = ?, entity_type = ?, pan = ?, gstin = ?, email = ?, contact_number = ?
                WHERE fy_id IN (SELECT id FROM financial_years WHERE client_id = ?)
                """,
                (name.strip(), entity_type, pan.strip(), gstin.strip(), contact_email.strip(), contact_phone.strip(), client_id),
            )
        self.log_audit("Client Updated", f"Updated client {name}", client_id=client_id)

    def delete_client(self, client_id: int) -> None:
        client = self.get_client(client_id)
        cname = client["name"] if client else str(client_id)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM clients WHERE id = ?", (client_id,))
        self.log_audit("Client Deleted", f"Deleted client {cname} and its FY projects")

    def update_financial_year(
        self,
        fy_id: int,
        fy_label: str,
        start_date: str,
        end_date: str,
        previous_fy_label: str,
        is_first_fs: bool,
    ) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE financial_years
                SET fy_label = ?, start_date = ?, end_date = ?, previous_fy_label = ?,
                    is_first_fs = ?, comparatives_applicable = ?, updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (
                    fy_label.strip(),
                    start_date.strip(),
                    end_date.strip(),
                    previous_fy_label.strip(),
                    1 if is_first_fs else 0,
                    0 if is_first_fs else 1,
                    fy_id,
                ),
            )
            conn.execute(
                """
                UPDATE entity_info
                SET previous_fy = ?, is_first_fs = ?, comparatives_applicable = ?
                WHERE fy_id = ?
                """,
                (previous_fy_label.strip(), 1 if is_first_fs else 0, 0 if is_first_fs else 1, fy_id),
            )
        self.log_audit("FY Project Updated", f"Updated FY project {fy_label}", fy_id=fy_id)

    def delete_financial_year(self, fy_id: int) -> None:
        fy = self.get_fy(fy_id)
        lbl = f"{fy['client_name']} ({fy['fy_label']})" if fy else str(fy_id)
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM financial_years WHERE id = ?", (fy_id,))
        self.log_audit("FY Project Deleted", f"Deleted FY project {lbl}")

    def create_financial_year(
        self,
        client_id: int,
        fy_label: str,
        start_date: str = "01-04-2025",
        end_date: str = "31-03-2026",
        previous_fy_label: str = "2024-25",
        is_first_fs: bool = False,
        comparatives_applicable: bool = True,
        clients_root=None,
    ) -> int:
        client = self.get_client(client_id)
        if not client:
            raise ValueError(f"Client {client_id} not found")
        folder_path = ""
        if clients_root:
            folders = ensure_client_fy_folders(clients_root, client["client_code"], fy_label)
            folder_path = str(folders["base"])

        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO financial_years (
                    client_id, fy_label, start_date, end_date, previous_fy_label,
                    is_first_fs, comparatives_applicable, folder_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    client_id,
                    fy_label.strip(),
                    start_date,
                    end_date,
                    previous_fy_label,
                    1 if is_first_fs else 0,
                    1 if comparatives_applicable else 0,
                    folder_path,
                ),
            )
            fy_id = cur.lastrowid

            # Initialize default entity_info
            terminology = ENTITY_TERMINOLOGY_DEFAULTS.get(client["entity_type"], "Owners' Funds")
            conn.execute(
                """
                INSERT INTO entity_info (
                    fy_id, entity_name, entity_type, terminology, pan, gstin,
                    email, contact_number, previous_fy, is_first_fs, comparatives_applicable
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fy_id,
                    client["name"],
                    client["entity_type"],
                    terminology,
                    client["pan"],
                    client["gstin"],
                    client["contact_email"],
                    client["contact_phone"],
                    previous_fy_label,
                    1 if is_first_fs else 0,
                    1 if comparatives_applicable else 0,
                ),
            )

            # Initialize default accounting policies
            for idx, (heading, text) in enumerate(DEFAULT_ACCOUNTING_POLICIES, start=1):
                conn.execute(
                    "INSERT INTO accounting_policies (fy_id, seq_no, heading, policy_text) VALUES (?, ?, ?, ?)",
                    (fy_id, idx, heading, text),
                )

            # Initialize AS applicability & cash flow defaults
            conn.execute("INSERT INTO as_applicability (fy_id) VALUES (?)", (fy_id,))
            conn.execute("INSERT INTO cash_flow_inputs (fy_id) VALUES (?)", (fy_id,))

        self.log_audit("Project Created", f"Created FY {fy_label} for {client['name']}", client_id=client_id, fy_id=fy_id)
        return fy_id

    def list_financial_years(self, client_id: int | None = None) -> list[dict]:
        with self.db.transaction() as conn:
            if client_id is not None:
                rows = conn.execute(
                    """
                    SELECT f.*, c.name AS client_name, c.client_code, c.entity_type
                    FROM financial_years f
                    JOIN clients c ON c.id = f.client_id
                    WHERE f.client_id = ?
                    ORDER BY f.id DESC
                    """,
                    (client_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """
                    SELECT f.*, c.name AS client_name, c.client_code, c.entity_type
                    FROM financial_years f
                    JOIN clients c ON c.id = f.client_id
                    ORDER BY f.updated_at DESC, f.id DESC
                    """
                ).fetchall()
            return [dict(r) for r in rows]

    def get_fy(self, fy_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute(
                """
                SELECT f.*, c.name AS client_name, c.client_code
                FROM financial_years f
                JOIN clients c ON c.id = f.client_id
                WHERE f.id = ?
                """,
                (fy_id,),
            ).fetchone()
            return dict(row) if row else None

    def update_fy_status(
        self,
        fy_id: int,
        tb_status: str | None = None,
        mapping_status: str | None = None,
        fs_status: str | None = None,
    ) -> None:
        with self.db.transaction() as conn:
            updates = ["updated_at = datetime('now','localtime')"]
            params: list[Any] = []
            if tb_status is not None:
                updates.append("tb_status = ?")
                params.append(tb_status)
            if mapping_status is not None:
                updates.append("mapping_status = ?")
                params.append(mapping_status)
            if fs_status is not None:
                updates.append("fs_status = ?")
                params.append(fs_status)
            params.append(fy_id)
            conn.execute(f"UPDATE financial_years SET {', '.join(updates)} WHERE id = ?", params)

    def finalise_fy(self, fy_id: int, user_name: str = "User") -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE financial_years
                SET is_finalised = 1, fs_status = 'Finalised', finalised_at = datetime('now','localtime'),
                    finalised_by = ?, updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (user_name, fy_id),
            )
        self.log_audit("Finalisation", "Financial statements finalised", fy_id=fy_id, user_name=user_name)

    def reopen_fy(self, fy_id: int, reason: str, user_name: str = "User") -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE financial_years
                SET is_finalised = 0, fs_status = 'Reopened', reopen_reason = ?,
                    updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (reason, fy_id),
            )
        self.log_audit("Project Reopened", f"Reopened finalised project: {reason}", fy_id=fy_id, user_name=user_name)

    # ------------------------------------------------------------------
    # Entity Info, Owners/Partners, Auditor
    # ------------------------------------------------------------------
    def get_entity_info(self, fy_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM entity_info WHERE fy_id = ?", (fy_id,)).fetchone()
            return dict(row) if row else None

    def save_entity_info(self, fy_id: int, data: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                UPDATE entity_info SET
                    entity_name = ?, trade_name = ?, entity_type = ?, terminology = ?,
                    registration_no = ?, pan = ?, tan = ?, gstin = ?, address = ?,
                    nature_of_business = ?, principal_activity = ?, email = ?, contact_number = ?,
                    date_of_commencement = ?, date_of_fs = ?, currency = ?, reporting_unit = ?,
                    previous_fy = ?, is_first_fs = ?, comparatives_applicable = ?,
                    note1_narrative = ?, business_segments_json = ?,
                    updated_at = datetime('now','localtime')
                WHERE fy_id = ?
                """,
                (
                    data.get("entity_name", ""),
                    data.get("trade_name", ""),
                    data.get("entity_type", "Proprietorship"),
                    data.get("terminology", "Owners' Funds"),
                    data.get("registration_no", ""),
                    data.get("pan", ""),
                    data.get("tan", ""),
                    data.get("gstin", ""),
                    data.get("address", ""),
                    data.get("nature_of_business", ""),
                    data.get("principal_activity", ""),
                    data.get("email", ""),
                    data.get("contact_number", ""),
                    data.get("date_of_commencement", ""),
                    data.get("date_of_fs", ""),
                    data.get("currency", "INR"),
                    data.get("reporting_unit", "Rupees"),
                    data.get("previous_fy", ""),
                    1 if data.get("is_first_fs") else 0,
                    1 if data.get("comparatives_applicable", True) else 0,
                    data.get("note1_narrative", ""),
                    data.get("business_segments_json", "[]"),
                    fy_id,
                ),
            )
            conn.execute(
                """
                UPDATE financial_years SET
                    previous_fy_label = ?, is_first_fs = ?, comparatives_applicable = ?,
                    reporting_unit = ?, updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (
                    data.get("previous_fy", ""),
                    1 if data.get("is_first_fs") else 0,
                    1 if data.get("comparatives_applicable", True) else 0,
                    data.get("reporting_unit", "Rupees"),
                    fy_id,
                ),
            )
        self.log_audit("Entity Info Updated", f"Updated entity information for FY {fy_id}", fy_id=fy_id)

    def get_owners_partners(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM owners_partners WHERE fy_id = ? ORDER BY serial_no, id", (fy_id,)
                ).fetchall()
            ]

    def replace_owners_partners(self, fy_id: int, rows: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM owners_partners WHERE fy_id = ?", (fy_id,))
            for idx, r in enumerate(rows, start=1):
                conn.execute(
                    """
                    INSERT INTO owners_partners (
                        fy_id, serial_no, name, designation, pan, address, psr_percent, psr_period,
                        capital_opening, current_opening, capital_introduced, withdrawals,
                        remuneration, interest_on_capital, share_of_profit,
                        capital_closing, current_closing, prev_capital_closing, prev_current_closing,
                        manual_profit_override
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        int(r.get("serial_no", idx)),
                        r.get("name", ""),
                        r.get("designation", "Partner"),
                        r.get("pan", ""),
                        r.get("address", ""),
                        str(r.get("psr_percent", "100.00")),
                        r.get("psr_period", "Full Year"),
                        str(r.get("capital_opening", "0.00")),
                        str(r.get("current_opening", "0.00")),
                        str(r.get("capital_introduced", "0.00")),
                        str(r.get("withdrawals", "0.00")),
                        str(r.get("remuneration", "0.00")),
                        str(r.get("interest_on_capital", "0.00")),
                        str(r.get("share_of_profit", "0.00")),
                        str(r.get("capital_closing", "0.00")),
                        str(r.get("current_closing", "0.00")),
                        str(r.get("prev_capital_closing", "0.00")),
                        str(r.get("prev_current_closing", "0.00")),
                        1 if r.get("manual_profit_override") else 0,
                    ),
                )
        self.log_audit("Owners/Partners Updated", f"Saved {len(rows)} owner/partner records", fy_id=fy_id)

    def save_auditor_profile(self, data: dict[str, Any], set_default: bool = True) -> int:
        with self.db.transaction() as conn:
            if set_default:
                conn.execute("UPDATE auditor_profiles SET is_default = 0")
            cur = conn.execute(
                """
                INSERT INTO auditor_profiles (
                    profile_name, ca_name, designation, membership_no, firm_name, frn,
                    address, email, contact_number, udin, signing_partner,
                    place_of_signing, date_of_signing, is_default
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    data.get("profile_name") or data.get("firm_name") or data.get("ca_name") or "Default Profile",
                    data.get("ca_name", ""),
                    data.get("designation", "Chartered Accountant"),
                    data.get("membership_no", ""),
                    data.get("firm_name", ""),
                    data.get("frn", ""),
                    data.get("address", ""),
                    data.get("email", ""),
                    data.get("contact_number", ""),
                    data.get("udin", ""),
                    data.get("signing_partner", ""),
                    data.get("place_of_signing", ""),
                    data.get("date_of_signing", ""),
                    1 if set_default else 0,
                ),
            )
            return cur.lastrowid

    def list_auditor_profiles(self) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM auditor_profiles ORDER BY is_default DESC, id DESC").fetchall()]

    def save_fy_auditor(self, fy_id: int, data: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO fy_auditor_link (
                    fy_id, auditor_profile_id, ca_name, designation, membership_no, firm_name, frn,
                    address, email, contact_number, udin, signing_partner, place_of_signing, date_of_signing
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fy_id) DO UPDATE SET
                    auditor_profile_id=excluded.auditor_profile_id,
                    ca_name=excluded.ca_name, designation=excluded.designation,
                    membership_no=excluded.membership_no, firm_name=excluded.firm_name,
                    frn=excluded.frn, address=excluded.address, email=excluded.email,
                    contact_number=excluded.contact_number, udin=excluded.udin,
                    signing_partner=excluded.signing_partner, place_of_signing=excluded.place_of_signing,
                    date_of_signing=excluded.date_of_signing
                """,
                (
                    fy_id,
                    data.get("auditor_profile_id"),
                    data.get("ca_name", ""),
                    data.get("designation", "Chartered Accountant"),
                    data.get("membership_no", ""),
                    data.get("firm_name", ""),
                    data.get("frn", ""),
                    data.get("address", ""),
                    data.get("email", ""),
                    data.get("contact_number", ""),
                    data.get("udin", ""),
                    data.get("signing_partner", ""),
                    data.get("place_of_signing", ""),
                    data.get("date_of_signing", ""),
                ),
            )

    def get_fy_auditor(self, fy_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM fy_auditor_link WHERE fy_id = ?", (fy_id,)).fetchone()
            return dict(row) if row else None

    # ------------------------------------------------------------------
    # Trial Balance & Ledger Mapping
    # ------------------------------------------------------------------
    def replace_trial_balance(self, fy_id: int, rows: list[dict[str, Any]], source_file: str = "") -> list[int]:
        inserted_ids: list[int] = []
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM ledger_mappings WHERE fy_id = ?", (fy_id,))
            conn.execute("DELETE FROM trial_balance_lines WHERE fy_id = ?", (fy_id,))
            for idx, r in enumerate(rows, start=1):
                cur = conn.execute(
                    """
                    INSERT INTO trial_balance_lines (
                        fy_id, row_no, ledger_code, ledger_name, imported_group, sub_group,
                        cy_debit, cy_credit, py_debit, py_credit, opening_balance, closing_balance,
                        current_non_current, secured_unsecured, related_party, msme_classification,
                        remarks, source_file,
                        note_grouping_cy, sub_note_grouping_cy, annexure_grouping_cy,
                        face_grouping_py, note_grouping_py, sub_note_grouping_py, annexure_grouping_py
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        idx,
                        r.get("ledger_code", ""),
                        r["ledger_name"],
                        r.get("imported_group", ""),
                        r.get("sub_group", ""),
                        str(r.get("cy_debit", "0.00")),
                        str(r.get("cy_credit", "0.00")),
                        str(r.get("py_debit", "0.00")),
                        str(r.get("py_credit", "0.00")),
                        str(r.get("opening_balance", "0.00")),
                        str(r.get("closing_balance", "0.00")),
                        r.get("current_non_current", ""),
                        r.get("secured_unsecured", ""),
                        r.get("related_party", "No"),
                        r.get("msme_classification", "Non-MSME"),
                        r.get("remarks", ""),
                        source_file,
                        r.get("note_grouping_cy", ""),
                        r.get("sub_note_grouping_cy", ""),
                        r.get("annexure_grouping_cy", ""),
                        r.get("face_grouping_py", ""),
                        r.get("note_grouping_py", ""),
                        r.get("sub_note_grouping_py", ""),
                        r.get("annexure_grouping_py", ""),
                    ),
                )
                inserted_ids.append(cur.lastrowid)
        self.update_fy_status(fy_id, tb_status="Imported")
        self.log_audit("Trial Balance Import", f"Imported {len(rows)} ledgers from {source_file}", fy_id=fy_id)
        return inserted_ids

    def get_trial_balance(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM trial_balance_lines WHERE fy_id = ? ORDER BY row_no, id", (fy_id,)
                ).fetchall()
            ]

    def delete_trial_balance(self, fy_id: int) -> int:
        """Delete existing Trial Balance and its ledger mappings for an FY project."""
        with self.db.transaction() as conn:
            cnt = conn.execute("SELECT COUNT(*) FROM trial_balance_lines WHERE fy_id = ?", (fy_id,)).fetchone()[0]
            conn.execute("DELETE FROM ledger_mappings WHERE fy_id = ?", (fy_id,))
            conn.execute("DELETE FROM trial_balance_lines WHERE fy_id = ?", (fy_id,))
        self.update_fy_status(fy_id, tb_status="Pending", mapping_status="Pending")
        self.log_audit("Trial Balance Deleted", f"Deleted {cnt} trial balance ledgers for re-import", fy_id=fy_id)
        return cnt

    def _recompute_fy_mapping_status(self, conn, fy_id: int) -> str:
        total = conn.execute("SELECT COUNT(*) FROM ledger_mappings WHERE fy_id = ?", (fy_id,)).fetchone()[0]
        unmapped = conn.execute(
            "SELECT COUNT(*) FROM ledger_mappings WHERE fy_id = ? AND mapping_status = 'Unmapped'",
            (fy_id,),
        ).fetchone()[0]
        if total == 0:
            return "Pending"
        return "Completed" if unmapped == 0 else "Partial"

    def add_trial_balance_ledger(self, fy_id: int, data: dict[str, Any]) -> int:
        """Add a single ledger to Trial Balance and create its Ledger Mapping atomically."""
        ledger_name = str(data.get("ledger_name", "")).strip()
        if not ledger_name:
            raise ValueError("Ledger Name is required.")

        ledger_code = str(data.get("ledger_code", "")).strip()
        imported_group = str(data.get("imported_group", "")).strip()
        cy_debit = str(to_decimal(data.get("cy_debit", "0.00")))
        cy_credit = str(to_decimal(data.get("cy_credit", "0.00")))
        py_debit = str(to_decimal(data.get("py_debit", "0.00")))
        py_credit = str(to_decimal(data.get("py_credit", "0.00")))
        msme = str(data.get("msme_classification", "Non-MSME")).strip() or "Non-MSME"
        note_grp = str(data.get("note_grouping_cy", "")).strip()
        sub_note_grp = str(data.get("sub_note_grouping_cy", "")).strip()
        annex_grp = str(data.get("annexure_grouping_cy", "")).strip()
        remarks = str(data.get("remarks", "")).strip()

        final_cls = str(data.get("final_classification") or "").strip()
        if final_cls and final_cls in ICAI_CLASSIFICATIONS:
            mapping_status = "Unmapped" if final_cls == "Unmapped" else "Mapped"
            is_manual = 1
        else:
            final_cls, mapping_status = suggest_classification(ledger_name, imported_group)
            is_manual = 0

        fs_section, fs_line_item, note_number, _ = ICAI_CLASSIFICATIONS.get(
            final_cls, ("Unmapped", "Unmapped", "", "Dr")
        )
        if not imported_group and final_cls != "Unmapped":
            imported_group = final_cls

        with self.db.transaction() as conn:
            next_row = conn.execute(
                "SELECT COALESCE(MAX(row_no), 0) + 1 FROM trial_balance_lines WHERE fy_id = ?",
                (fy_id,),
            ).fetchone()[0]
            cur = conn.execute(
                """
                INSERT INTO trial_balance_lines (
                    fy_id, row_no, ledger_code, ledger_name, imported_group, sub_group,
                    cy_debit, cy_credit, py_debit, py_credit, opening_balance, closing_balance,
                    current_non_current, secured_unsecured, related_party, msme_classification,
                    remarks, source_file,
                    note_grouping_cy, sub_note_grouping_cy, annexure_grouping_cy
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fy_id, next_row, ledger_code, ledger_name, imported_group, "",
                    cy_debit, cy_credit, py_debit, py_credit, "0.00", "0.00",
                    "", "", "No", msme,
                    remarks, "Manual Entry",
                    note_grp, sub_note_grp, annex_grp,
                ),
            )
            tb_line_id = cur.lastrowid
            conn.execute(
                """
                INSERT INTO ledger_mappings (
                    fy_id, tb_line_id, ledger_code, ledger_name, existing_group,
                    suggested_group, final_classification, fs_section, fs_line_item,
                    note_number, detailed_note_classification, business_segment,
                    mapping_status, is_manual_override, reclassification_remarks,
                    note_grouping_cy, sub_note_grouping_cy, annexure_grouping_cy
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    fy_id, tb_line_id, ledger_code, ledger_name, imported_group,
                    final_cls, final_cls, fs_section, fs_line_item,
                    note_number, "", "General",
                    mapping_status, is_manual, remarks,
                    note_grp, sub_note_grp, annex_grp,
                ),
            )
            map_status = self._recompute_fy_mapping_status(conn, fy_id)

        self.update_fy_status(fy_id, tb_status="Imported", mapping_status=map_status)
        self.log_audit(
            "Ledger Added",
            f"Added ledger '{ledger_name}' -> {final_cls}",
            fy_id=fy_id,
            new_value=f"{ledger_name} ({final_cls})",
        )
        return tb_line_id

    def update_trial_balance_ledger(self, tb_line_id: int, fy_id: int, data: dict[str, Any]) -> None:
        """Update a single Trial Balance ledger's details, amounts, and grouping."""
        ledger_name = str(data.get("ledger_name", "")).strip()
        if not ledger_name:
            raise ValueError("Ledger Name is required.")

        ledger_code = str(data.get("ledger_code", "")).strip()
        imported_group = str(data.get("imported_group", "")).strip()
        cy_debit = str(to_decimal(data.get("cy_debit", "0.00")))
        cy_credit = str(to_decimal(data.get("cy_credit", "0.00")))
        py_debit = str(to_decimal(data.get("py_debit", "0.00")))
        py_credit = str(to_decimal(data.get("py_credit", "0.00")))
        msme = str(data.get("msme_classification", "Non-MSME")).strip() or "Non-MSME"
        note_grp = str(data.get("note_grouping_cy", "")).strip()
        sub_note_grp = str(data.get("sub_note_grouping_cy", "")).strip()
        annex_grp = str(data.get("annexure_grouping_cy", "")).strip()
        remarks = str(data.get("remarks", "")).strip()

        final_cls = str(data.get("final_classification") or "Unmapped").strip()
        if final_cls not in ICAI_CLASSIFICATIONS:
            final_cls = "Unmapped"
        mapping_status = "Unmapped" if final_cls == "Unmapped" else "Mapped"
        fs_section, fs_line_item, note_number, _ = ICAI_CLASSIFICATIONS.get(
            final_cls, ("Unmapped", "Unmapped", "", "Dr")
        )
        if not imported_group and final_cls != "Unmapped":
            imported_group = final_cls

        with self.db.transaction() as conn:
            old = conn.execute(
                "SELECT ledger_name FROM trial_balance_lines WHERE id = ? AND fy_id = ?",
                (tb_line_id, fy_id),
            ).fetchone()
            conn.execute(
                """
                UPDATE trial_balance_lines SET
                    ledger_code = ?, ledger_name = ?, imported_group = ?,
                    cy_debit = ?, cy_credit = ?, py_debit = ?, py_credit = ?,
                    msme_classification = ?, remarks = ?,
                    note_grouping_cy = ?, sub_note_grouping_cy = ?, annexure_grouping_cy = ?
                WHERE id = ? AND fy_id = ?
                """,
                (
                    ledger_code, ledger_name, imported_group,
                    cy_debit, cy_credit, py_debit, py_credit,
                    msme, remarks,
                    note_grp, sub_note_grp, annex_grp,
                    tb_line_id, fy_id,
                ),
            )
            conn.execute(
                """
                UPDATE ledger_mappings SET
                    ledger_code = ?, ledger_name = ?, existing_group = ?,
                    final_classification = ?, fs_section = ?, fs_line_item = ?,
                    note_number = ?, mapping_status = ?, is_manual_override = 1,
                    reclassification_remarks = ?,
                    note_grouping_cy = ?, sub_note_grouping_cy = ?, annexure_grouping_cy = ?,
                    updated_at = datetime('now','localtime')
                WHERE tb_line_id = ? AND fy_id = ?
                """,
                (
                    ledger_code, ledger_name, imported_group,
                    final_cls, fs_section, fs_line_item,
                    note_number, mapping_status, remarks,
                    note_grp, sub_note_grp, annex_grp,
                    tb_line_id, fy_id,
                ),
            )
            map_status = self._recompute_fy_mapping_status(conn, fy_id)

        self.update_fy_status(fy_id, mapping_status=map_status)
        old_name = old["ledger_name"] if old else str(tb_line_id)
        self.log_audit(
            "Ledger Updated",
            f"Updated ledger '{old_name}' -> '{ledger_name}' ({final_cls})",
            fy_id=fy_id,
            previous_value=old_name,
            new_value=f"{ledger_name} ({final_cls})",
        )

    def delete_trial_balance_ledger(self, tb_line_id: int, fy_id: int) -> None:
        """Delete a single ledger from Trial Balance and Ledger Mappings."""
        with self.db.transaction() as conn:
            old = conn.execute(
                "SELECT ledger_name FROM trial_balance_lines WHERE id = ? AND fy_id = ?",
                (tb_line_id, fy_id),
            ).fetchone()
            conn.execute("DELETE FROM ledger_mappings WHERE tb_line_id = ? AND fy_id = ?", (tb_line_id, fy_id))
            conn.execute("DELETE FROM trial_balance_lines WHERE id = ? AND fy_id = ?", (tb_line_id, fy_id))
            tb_cnt = conn.execute(
                "SELECT COUNT(*) FROM trial_balance_lines WHERE fy_id = ?",
                (fy_id,),
            ).fetchone()[0]
            map_status = self._recompute_fy_mapping_status(conn, fy_id)

        tb_status = "Imported" if tb_cnt > 0 else "Pending"
        self.update_fy_status(fy_id, tb_status=tb_status, mapping_status=map_status)
        if old:
            self.log_audit(
                "Ledger Deleted",
                f"Deleted ledger '{old['ledger_name']}'",
                fy_id=fy_id,
                previous_value=old["ledger_name"],
            )

    def save_ledger_mappings(self, fy_id: int, mappings: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM ledger_mappings WHERE fy_id = ?", (fy_id,))
            for m in mappings:
                conn.execute(
                    """
                    INSERT INTO ledger_mappings (
                        fy_id, tb_line_id, ledger_code, ledger_name, existing_group,
                        suggested_group, final_classification, fs_section, fs_line_item,
                        note_number, detailed_note_classification, business_segment,
                        mapping_status, is_manual_override, reclassification_remarks
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        m.get("tb_line_id"),
                        m.get("ledger_code", ""),
                        m["ledger_name"],
                        m.get("existing_group", ""),
                        m.get("suggested_group", "Unmapped"),
                        m.get("final_classification", "Unmapped"),
                        m.get("fs_section", "Unmapped"),
                        m.get("fs_line_item", "Unmapped"),
                        m.get("note_number", ""),
                        m.get("detailed_note_classification", ""),
                        m.get("business_segment", "General"),
                        m.get("mapping_status", "Unmapped"),
                        1 if m.get("is_manual_override") else 0,
                        m.get("reclassification_remarks", ""),
                    ),
                )
            unmapped_cnt = sum(1 for m in mappings if m.get("mapping_status") == "Unmapped")
            status = "Completed" if mappings and unmapped_cnt == 0 else ("Partial" if mappings else "Pending")
        self.update_fy_status(fy_id, mapping_status=status)

    def get_ledger_mappings(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    """
                    SELECT lm.*, tb.cy_debit, tb.cy_credit, tb.py_debit, tb.py_credit,
                           tb.related_party, tb.msme_classification, tb.secured_unsecured,
                           tb.current_non_current,
                           COALESCE(NULLIF(lm.note_grouping_cy, ''), tb.note_grouping_cy, '') AS eff_note_grouping_cy,
                           COALESCE(NULLIF(lm.sub_note_grouping_cy, ''), tb.sub_note_grouping_cy, '') AS eff_sub_note_grouping_cy,
                           COALESCE(NULLIF(lm.annexure_grouping_cy, ''), tb.annexure_grouping_cy, '') AS eff_annexure_grouping_cy,
                           COALESCE(NULLIF(lm.face_grouping_py, ''), tb.face_grouping_py, '') AS eff_face_grouping_py,
                           COALESCE(NULLIF(lm.note_grouping_py, ''), tb.note_grouping_py, '') AS eff_note_grouping_py,
                           COALESCE(NULLIF(lm.sub_note_grouping_py, ''), tb.sub_note_grouping_py, '') AS eff_sub_note_grouping_py,
                           COALESCE(NULLIF(lm.annexure_grouping_py, ''), tb.annexure_grouping_py, '') AS eff_annexure_grouping_py
                    FROM ledger_mappings lm
                    LEFT JOIN trial_balance_lines tb ON tb.id = lm.tb_line_id
                    WHERE lm.fy_id = ?
                    ORDER BY lm.id
                    """,
                    (fy_id,),
                ).fetchall()
            ]

    def update_single_mapping(
        self,
        mapping_id: int,
        final_classification: str,
        fs_section: str,
        fs_line_item: str,
        note_number: str,
        detailed_note_classification: str = "",
        business_segment: str = "General",
        remarks: str = "",
        fy_id: int | None = None,
    ) -> None:
        status = "Unmapped" if final_classification == "Unmapped" else "Mapped"
        with self.db.transaction() as conn:
            old = conn.execute("SELECT ledger_name, final_classification FROM ledger_mappings WHERE id = ?", (mapping_id,)).fetchone()
            conn.execute(
                """
                UPDATE ledger_mappings SET
                    final_classification = ?, fs_section = ?, fs_line_item = ?, note_number = ?,
                    detailed_note_classification = ?, business_segment = ?,
                    mapping_status = ?, is_manual_override = 1,
                    reclassification_remarks = ?, updated_at = datetime('now','localtime')
                WHERE id = ?
                """,
                (
                    final_classification,
                    fs_section,
                    fs_line_item,
                    note_number,
                    detailed_note_classification,
                    business_segment,
                    status,
                    remarks,
                    mapping_id,
                ),
            )
        if old:
            self.log_audit(
                "Ledger Mapping",
                f"Mapped '{old['ledger_name']}' -> {final_classification} ({remarks})",
                fy_id=fy_id,
                previous_value=old["final_classification"],
                new_value=final_classification,
            )

    def save_mapping_template(self, template_name: str, mappings: dict[str, str]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO mapping_templates (template_name, mappings_json)
                VALUES (?, ?)
                ON CONFLICT(template_name) DO UPDATE SET mappings_json=excluded.mappings_json
                """,
                (template_name, json.dumps(mappings)),
            )

    def list_mapping_templates(self) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM mapping_templates ORDER BY template_name").fetchall()]

    # ------------------------------------------------------------------
    # Adjustments
    # ------------------------------------------------------------------
    def create_adjustment(
        self,
        fy_id: int,
        voucher_no: str,
        adj_date: str,
        category: str,
        period: str,
        description: str,
        supporting_ref: str,
        approval_status: str,
        lines: list[dict[str, Any]],
    ) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute(
                """
                INSERT INTO adjustments (fy_id, voucher_no, adj_date, category, period, description, supporting_ref, approval_status)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (fy_id, voucher_no, adj_date, category, period, description, supporting_ref, approval_status),
            )
            adj_id = cur.lastrowid
            for ln in lines:
                conn.execute(
                    """
                    INSERT INTO adjustment_lines (adjustment_id, ledger_name, classification, debit_amount, credit_amount, line_narration)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        adj_id,
                        ln["ledger_name"],
                        ln["classification"],
                        str(ln.get("debit_amount", "0.00")),
                        str(ln.get("credit_amount", "0.00")),
                        ln.get("line_narration", ""),
                    ),
                )
        self.log_audit("Adjustment Entry", f"Created voucher {voucher_no} ({category}): {description}", fy_id=fy_id)
        return adj_id

    def list_adjustments(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            adjs = [
                dict(r)
                for r in conn.execute("SELECT * FROM adjustments WHERE fy_id = ? ORDER BY id DESC", (fy_id,)).fetchall()
            ]
            for a in adjs:
                a["lines"] = [
                    dict(l)
                    for l in conn.execute("SELECT * FROM adjustment_lines WHERE adjustment_id = ?", (a["id"],)).fetchall()
                ]
            return adjs

    def reverse_or_delete_adjustment(self, adj_id: int, fy_id: int, reverse_only: bool = True) -> None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT voucher_no FROM adjustments WHERE id = ?", (adj_id,)).fetchone()
            if reverse_only:
                conn.execute("UPDATE adjustments SET is_reversed = 1, approval_status = 'Reversed' WHERE id = ?", (adj_id,))
            else:
                conn.execute("DELETE FROM adjustments WHERE id = ?", (adj_id,))
        vno = row["voucher_no"] if row else str(adj_id)
        act = "Adjustment Reversed" if reverse_only else "Deletion"
        self.log_audit(act, f"{act} for voucher {vno}", fy_id=fy_id)

    # ------------------------------------------------------------------
    # Inventory
    # ------------------------------------------------------------------
    def get_inventory_items(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM inventory_items WHERE fy_id = ? ORDER BY id", (fy_id,)).fetchall()]

    def upsert_inventory_items(self, fy_id: int, items: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            for it in items:
                conn.execute(
                    """
                    INSERT INTO inventory_items (
                        fy_id, category, opening_value, purchases_value, closing_value, prev_closing_value,
                        quantity, rate, valuation_method, cost_value, nrv_value, goods_in_transit,
                        obsolete_inventory, slow_moving_inventory, write_down_provision, overwrite_confirmed, remarks
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    ON CONFLICT(fy_id, category) DO UPDATE SET
                        opening_value=excluded.opening_value,
                        purchases_value=excluded.purchases_value,
                        closing_value=excluded.closing_value,
                        prev_closing_value=excluded.prev_closing_value,
                        quantity=excluded.quantity,
                        rate=excluded.rate,
                        valuation_method=excluded.valuation_method,
                        cost_value=excluded.cost_value,
                        nrv_value=excluded.nrv_value,
                        goods_in_transit=excluded.goods_in_transit,
                        obsolete_inventory=excluded.obsolete_inventory,
                        slow_moving_inventory=excluded.slow_moving_inventory,
                        write_down_provision=excluded.write_down_provision,
                        overwrite_confirmed=excluded.overwrite_confirmed,
                        remarks=excluded.remarks
                    """,
                    (
                        fy_id,
                        it["category"],
                        str(it.get("opening_value", "0.00")),
                        str(it.get("purchases_value", "0.00")),
                        str(it.get("closing_value", "0.00")),
                        str(it.get("prev_closing_value", "0.00")),
                        str(it.get("quantity", "0.00")),
                        str(it.get("rate", "0.00")),
                        it.get("valuation_method", "Lower of Cost and NRV"),
                        str(it.get("cost_value", "0.00")),
                        str(it.get("nrv_value", "0.00")),
                        str(it.get("goods_in_transit", "0.00")),
                        str(it.get("obsolete_inventory", "0.00")),
                        str(it.get("slow_moving_inventory", "0.00")),
                        str(it.get("write_down_provision", "0.00")),
                        1 if it.get("overwrite_confirmed") else 0,
                        it.get("remarks", ""),
                    ),
                )
        self.log_audit("Inventory Updated", f"Updated {len(items)} inventory categories", fy_id=fy_id)

    # ------------------------------------------------------------------
    # Fixed Assets
    # ------------------------------------------------------------------
    def get_fixed_assets(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM fixed_assets WHERE fy_id = ? ORDER BY id", (fy_id,)).fetchall()]

    def get_cwip_schedule(self, fy_id: int) -> dict:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM cwip_schedule WHERE fy_id = ?", (fy_id,)).fetchone()
            if row:
                return dict(row)
        return {
            "opening_cy": "0.00", "additions_cy": "0.00", "capitalized_cy": "0.00", "closing_cy": "0.00",
            "opening_py": "0.00", "additions_py": "0.00", "capitalized_py": "0.00", "closing_py": "0.00",
        }

    def save_cwip_schedule(self, fy_id: int, data: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO cwip_schedule (
                    fy_id, opening_cy, additions_cy, capitalized_cy, closing_cy,
                    opening_py, additions_py, capitalized_py, closing_py
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fy_id) DO UPDATE SET
                    opening_cy=excluded.opening_cy, additions_cy=excluded.additions_cy,
                    capitalized_cy=excluded.capitalized_cy, closing_cy=excluded.closing_cy,
                    opening_py=excluded.opening_py, additions_py=excluded.additions_py,
                    capitalized_py=excluded.capitalized_py, closing_py=excluded.closing_py
                """,
                (
                    fy_id,
                    str(data.get("opening_cy", "0.00")),
                    str(data.get("additions_cy", "0.00")),
                    str(data.get("capitalized_cy", "0.00")),
                    str(data.get("closing_cy", "0.00")),
                    str(data.get("opening_py", "0.00")),
                    str(data.get("additions_py", "0.00")),
                    str(data.get("capitalized_py", "0.00")),
                    str(data.get("closing_py", "0.00")),
                ),
            )

    def replace_fixed_assets(self, fy_id: int, assets: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM fixed_assets WHERE fy_id = ?", (fy_id,))
            for a in assets:
                conn.execute(
                    """
                    INSERT INTO fixed_assets (
                        fy_id, asset_code, description, asset_class, asset_nature,
                        purchase_date, capitalisation_date, opening_gross_block, additions, disposals,
                        adjustments, dep_method, useful_life, dep_rate, opening_acc_dep,
                        current_year_dep, dep_on_disposals, closing_acc_dep, closing_net_block,
                        prev_net_block, is_manual_override, override_remarks, is_cwip, is_under_lease
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        a["asset_code"],
                        a["description"],
                        a["asset_class"],
                        a.get("asset_nature", "Tangible"),
                        a.get("purchase_date", ""),
                        a.get("capitalisation_date", ""),
                        str(a.get("opening_gross_block", "0.00")),
                        str(a.get("additions", "0.00")),
                        str(a.get("disposals", "0.00")),
                        str(a.get("adjustments", "0.00")),
                        a.get("dep_method", "WDV"),
                        str(a.get("useful_life", "0")),
                        str(a.get("dep_rate", "0.00")),
                        str(a.get("opening_acc_dep", "0.00")),
                        str(a.get("current_year_dep", "0.00")),
                        str(a.get("dep_on_disposals", "0.00")),
                        str(a.get("closing_acc_dep", "0.00")),
                        str(a.get("closing_net_block", "0.00")),
                        str(a.get("prev_net_block", "0.00")),
                        1 if a.get("is_manual_override") else 0,
                        a.get("override_remarks", ""),
                        1 if a.get("is_cwip") else 0,
                        1 if a.get("is_under_lease") else 0,
                    ),
                )
        self.log_audit("Property, Plant and Equipments Updated", f"Saved {len(assets)} Property, Plant and Equipments records", fy_id=fy_id)

    # ------------------------------------------------------------------
    # Policies, Disclosures, AS Applicability, Cash Flow
    # ------------------------------------------------------------------
    def get_accounting_policies(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [
                dict(r)
                for r in conn.execute("SELECT * FROM accounting_policies WHERE fy_id = ? ORDER BY seq_no, id", (fy_id,)).fetchall()
            ]

    def replace_accounting_policies(self, fy_id: int, policies: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM accounting_policies WHERE fy_id = ?", (fy_id,))
            for idx, p in enumerate(policies, start=1):
                conn.execute(
                    """
                    INSERT INTO accounting_policies (fy_id, seq_no, heading, policy_text, is_applicable, is_as_compliant_declared)
                    VALUES (?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        idx,
                        p["heading"],
                        p["policy_text"],
                        1 if p.get("is_applicable", True) else 0,
                        1 if p.get("is_as_compliant_declared") else 0,
                    ),
                )

    def get_disclosures(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM notes_disclosures WHERE fy_id = ? ORDER BY id", (fy_id,)).fetchall()]

    def replace_disclosures(self, fy_id: int, items: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM notes_disclosures WHERE fy_id = ?", (fy_id,))
            for d in items:
                conn.execute(
                    """
                    INSERT INTO notes_disclosures (
                        fy_id, category, title, details, cy_amount, py_amount,
                        is_applicable, is_custom_note, note_ref, extra_json
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        d["category"],
                        d["title"],
                        d.get("details", ""),
                        str(d.get("cy_amount", "0.00")),
                        str(d.get("py_amount", "0.00")),
                        1 if d.get("is_applicable", True) else 0,
                        1 if d.get("is_custom_note") else 0,
                        d.get("note_ref", ""),
                        d.get("extra_json", "{}"),
                    ),
                )

    def get_as_disclosures(self, fy_id: int) -> list[dict]:
        """Return all AS 1 to AS 29 disclosure rows for an FY project."""
        with self.db.transaction() as conn:
            saved = {
                r["as_code"]: dict(r)
                for r in conn.execute(
                    "SELECT * FROM as_disclosures WHERE fy_id = ? ORDER BY id",
                    (fy_id,),
                ).fetchall()
            }
        result: list[dict] = []
        for code, name in ACCOUNTING_STANDARDS:
            if code in saved:
                row = saved[code]
                row["as_name"] = name
                result.append(row)
            else:
                result.append({
                    "fy_id": fy_id,
                    "as_code": code,
                    "as_name": name,
                    "is_selected": 0,
                    "disclosure_text_cy": "",
                    "disclosure_text_py": "",
                    "cy_amount": "0.00",
                    "py_amount": "0.00",
                })
        return result

    def save_as_disclosures(self, fy_id: int, items: list[dict[str, Any]]) -> None:
        """Save AS 1 to AS 29 disclosure selections and details for both years."""
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM as_disclosures WHERE fy_id = ?", (fy_id,))
            for d in items:
                conn.execute(
                    """
                    INSERT INTO as_disclosures (
                        fy_id, as_code, as_name, is_selected,
                        disclosure_text_cy, disclosure_text_py, cy_amount, py_amount
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        str(d["as_code"]).strip(),
                        str(d["as_name"]).strip(),
                        1 if d.get("is_selected") else 0,
                        str(d.get("disclosure_text_cy", "")).strip(),
                        str(d.get("disclosure_text_py", "")).strip(),
                        str(to_decimal(d.get("cy_amount", "0.00"))),
                        str(to_decimal(d.get("py_amount", "0.00"))),
                    ),
                )
        active_cnt = len(self.get_active_as_disclosures(fy_id))
        self.log_audit("AS Disclosures Saved", f"Saved AS 1–29 disclosures ({active_cnt} active)", fy_id=fy_id)

    def get_active_as_disclosures(self, fy_id: int) -> list[dict]:
        """Return only AS disclosures that are selected AND have information filled up."""
        active: list[dict] = []
        for r in self.get_as_disclosures(fy_id):
            if not r.get("is_selected"):
                continue
            has_text = bool(str(r.get("disclosure_text_cy", "")).strip() or str(r.get("disclosure_text_py", "")).strip())
            has_amt = to_decimal(r.get("cy_amount", "0.00")) != 0 or to_decimal(r.get("py_amount", "0.00")) != 0
            if has_text or has_amt:
                active.append(r)
        return active

    def get_note3_py_figures(self, fy_id: int) -> dict | None:
        """Return saved Note 3 Previous Year (PY) breakdown figures for an FY project."""
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM note3_py_figures WHERE fy_id = ?", (fy_id,)).fetchone()
            return dict(row) if row else None

    def save_note3_py_figures(self, fy_id: int, data: dict[str, Any]) -> None:
        """Save Note 3 Previous Year (PY) breakdown figures and log audit."""
        opening = str(to_decimal(data.get("opening", "0.00")))
        intro = str(to_decimal(data.get("capital_introduced", "0.00")))
        remun = str(to_decimal(data.get("remuneration", "0.00")))
        interest = str(to_decimal(data.get("interest", "0.00")))
        withdrawals = str(to_decimal(data.get("withdrawals", "0.00")))
        share_of_profit = str(to_decimal(data.get("share_of_profit", "0.00")))
        closing = str(to_decimal(data.get("closing", "0.00")))
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO note3_py_figures (
                    fy_id, opening, capital_introduced, remuneration, interest,
                    withdrawals, share_of_profit, closing, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime'))
                ON CONFLICT(fy_id) DO UPDATE SET
                    opening=excluded.opening,
                    capital_introduced=excluded.capital_introduced,
                    remuneration=excluded.remuneration,
                    interest=excluded.interest,
                    withdrawals=excluded.withdrawals,
                    share_of_profit=excluded.share_of_profit,
                    closing=excluded.closing,
                    updated_at=datetime('now','localtime')
                """,
                (fy_id, opening, intro, remun, interest, withdrawals, share_of_profit, closing),
            )
        self.log_audit("Note 3 PY Updated", f"Updated Note 3 Previous Year figures (Closing: {closing})", fy_id=fy_id)

    def get_as_applicability(self, fy_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM as_applicability WHERE fy_id = ?", (fy_id,)).fetchone()
            return dict(row) if row else None

    def save_as_applicability(self, fy_id: int, data: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO as_applicability (
                    fy_id, is_listed, is_bank_fi_insurance, prev_year_turnover,
                    max_prev_year_borrowings, is_holding_or_subsidiary_non_msme,
                    classification_result, lower_threshold_eligible, checklist_json,
                    exemptions_availed_json, msme_note_text, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, datetime('now','localtime'))
                ON CONFLICT(fy_id) DO UPDATE SET
                    is_listed=excluded.is_listed,
                    is_bank_fi_insurance=excluded.is_bank_fi_insurance,
                    prev_year_turnover=excluded.prev_year_turnover,
                    max_prev_year_borrowings=excluded.max_prev_year_borrowings,
                    is_holding_or_subsidiary_non_msme=excluded.is_holding_or_subsidiary_non_msme,
                    classification_result=excluded.classification_result,
                    lower_threshold_eligible=excluded.lower_threshold_eligible,
                    checklist_json=excluded.checklist_json,
                    exemptions_availed_json=excluded.exemptions_availed_json,
                    msme_note_text=excluded.msme_note_text,
                    updated_at=datetime('now','localtime')
                """,
                (
                    fy_id,
                    1 if data.get("is_listed") else 0,
                    1 if data.get("is_bank_fi_insurance") else 0,
                    str(data.get("prev_year_turnover", "0.00")),
                    str(data.get("max_prev_year_borrowings", "0.00")),
                    1 if data.get("is_holding_or_subsidiary_non_msme") else 0,
                    data.get("classification_result", "MSME (Level II / III)"),
                    1 if data.get("lower_threshold_eligible") else 0,
                    data.get("checklist_json", "{}"),
                    data.get("exemptions_availed_json", "{}"),
                    data.get("msme_note_text", ""),
                ),
            )

    def get_cash_flow_inputs(self, fy_id: int) -> dict | None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT * FROM cash_flow_inputs WHERE fy_id = ?", (fy_id,)).fetchone()
            return dict(row) if row else None

    def save_cash_flow_inputs(self, fy_id: int, data: dict[str, Any]) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                """
                INSERT INTO cash_flow_inputs (
                    fy_id, is_applicable, exemption_availed, taxes_paid_cy, taxes_paid_py,
                    non_cash_other_cy, non_cash_other_py, investing_other_cy, investing_other_py,
                    financing_other_cy, financing_other_py, opening_cash_cy, opening_cash_py, checklist_json
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(fy_id) DO UPDATE SET
                    is_applicable=excluded.is_applicable,
                    exemption_availed=excluded.exemption_availed,
                    taxes_paid_cy=excluded.taxes_paid_cy,
                    taxes_paid_py=excluded.taxes_paid_py,
                    non_cash_other_cy=excluded.non_cash_other_cy,
                    non_cash_other_py=excluded.non_cash_other_py,
                    investing_other_cy=excluded.investing_other_cy,
                    investing_other_py=excluded.investing_other_py,
                    financing_other_cy=excluded.financing_other_cy,
                    financing_other_py=excluded.financing_other_py,
                    opening_cash_cy=excluded.opening_cash_cy,
                    opening_cash_py=excluded.opening_cash_py,
                    checklist_json=excluded.checklist_json
                """,
                (
                    fy_id,
                    1 if data.get("is_applicable", True) else 0,
                    1 if data.get("exemption_availed") else 0,
                    str(data.get("taxes_paid_cy", "0.00")),
                    str(data.get("taxes_paid_py", "0.00")),
                    str(data.get("non_cash_other_cy", "0.00")),
                    str(data.get("non_cash_other_py", "0.00")),
                    str(data.get("investing_other_cy", "0.00")),
                    str(data.get("investing_other_py", "0.00")),
                    str(data.get("financing_other_cy", "0.00")),
                    str(data.get("financing_other_py", "0.00")),
                    str(data.get("opening_cash_cy", "0.00")),
                    str(data.get("opening_cash_py", "0.00")),
                    data.get("checklist_json", "{}"),
                ),
            )

    # ------------------------------------------------------------------
    # Versions, Validations, Exports, Working Papers, Settings
    # ------------------------------------------------------------------
    def save_fs_version(self, fy_id: int, version_label: str, snapshot: dict[str, Any]) -> int:
        with self.db.transaction() as conn:
            cur = conn.execute(
                "INSERT INTO financial_statement_versions (fy_id, version_label, snapshot_json) VALUES (?, ?, ?)",
                (fy_id, version_label, json.dumps(snapshot, default=str)),
            )
            return cur.lastrowid

    def list_fs_versions(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [
                dict(r)
                for r in conn.execute(
                    "SELECT * FROM financial_statement_versions WHERE fy_id = ? ORDER BY id DESC", (fy_id,)
                ).fetchall()
            ]

    def save_validation_results(self, fy_id: int, issues: list[dict[str, Any]]) -> None:
        with self.db.transaction() as conn:
            conn.execute("DELETE FROM validation_results WHERE fy_id = ?", (fy_id,))
            for it in issues:
                conn.execute(
                    """
                    INSERT INTO validation_results (fy_id, check_code, category, title, status, message, overridden, override_reason)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        fy_id,
                        it["code"],
                        it["category"],
                        it["title"],
                        it["status"],
                        it["message"],
                        1 if it.get("overridden") else 0,
                        it.get("override_reason", ""),
                    ),
                )

    def get_validation_results(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM validation_results WHERE fy_id = ? ORDER BY id", (fy_id,)).fetchall()]

    def override_validation_issue(self, issue_id: int, reason: str, fy_id: int | None = None) -> None:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT check_code, title FROM validation_results WHERE id = ?", (issue_id,)).fetchone()
            conn.execute(
                "UPDATE validation_results SET overridden = 1, override_reason = ? WHERE id = ?",
                (reason, issue_id),
            )
        if row:
            self.log_audit("Manual Override", f"Overrode {row['check_code']} ({row['title']}): {reason}", fy_id=fy_id)

    def log_export(self, fy_id: int, export_type: str, file_path: str, unit: str = "Rupees", layout: str = "Detailed") -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO export_history (fy_id, export_type, file_path, unit, layout) VALUES (?, ?, ?, ?, ?)",
                (fy_id, export_type, file_path, unit, layout),
            )
        self.log_audit(f"{export_type} Export", f"Exported {export_type} to {file_path}", fy_id=fy_id)

    def get_export_history(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM export_history WHERE fy_id = ? ORDER BY id DESC", (fy_id,)).fetchall()]

    def add_working_paper(self, fy_id: int, note_ref: str, title: str, file_path: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO working_papers (fy_id, note_ref, title, file_path) VALUES (?, ?, ?, ?)",
                (fy_id, note_ref, title, file_path),
            )

    def get_working_papers(self, fy_id: int) -> list[dict]:
        with self.db.transaction() as conn:
            return [dict(r) for r in conn.execute("SELECT * FROM working_papers WHERE fy_id = ? ORDER BY id DESC", (fy_id,)).fetchall()]

    def get_setting(self, key: str, default: str = "") -> str:
        with self.db.transaction() as conn:
            row = conn.execute("SELECT value FROM app_settings WHERE key = ?", (key,)).fetchone()
            return row["value"] if row else default

    def set_setting(self, key: str, value: str) -> None:
        with self.db.transaction() as conn:
            conn.execute(
                "INSERT INTO app_settings (key, value) VALUES (?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                (key, value),
            )

    # ------------------------------------------------------------------
    # Carry Forward from Previous FY
    # ------------------------------------------------------------------
    def carry_forward_from_fy(self, source_fy_id: int, target_fy_id: int) -> None:
        """Carry forward partners, policies, fixed assets (closing -> opening), and mapping templates."""
        partners = self.get_owners_partners(source_fy_id)
        if partners:
            new_partners = []
            for p in partners:
                new_partners.append({
                    "serial_no": p["serial_no"],
                    "name": p["name"],
                    "designation": p["designation"],
                    "pan": p["pan"],
                    "address": p["address"],
                    "psr_percent": p["psr_percent"],
                    "psr_period": p["psr_period"],
                    "capital_opening": p["capital_closing"],
                    "current_opening": p["current_closing"],
                    "prev_capital_closing": p["capital_closing"],
                    "prev_current_closing": p["current_closing"],
                })
            self.replace_owners_partners(target_fy_id, new_partners)

        policies = self.get_accounting_policies(source_fy_id)
        if policies:
            self.replace_accounting_policies(target_fy_id, policies)

        assets = self.get_fixed_assets(source_fy_id)
        if assets:
            from app.utils.decimal_utils import to_decimal
            new_assets = []
            for a in assets:
                closing_gb = to_decimal(a["opening_gross_block"]) + to_decimal(a["additions"]) - to_decimal(a["disposals"]) + to_decimal(a["adjustments"])
                new_assets.append({
                    "asset_code": a["asset_code"],
                    "description": a["description"],
                    "asset_class": a["asset_class"],
                    "asset_nature": a["asset_nature"],
                    "purchase_date": a["purchase_date"],
                    "capitalisation_date": a["capitalisation_date"],
                    "opening_gross_block": str(closing_gb),
                    "additions": "0.00",
                    "disposals": "0.00",
                    "adjustments": "0.00",
                    "dep_method": a["dep_method"],
                    "useful_life": a["useful_life"],
                    "dep_rate": a["dep_rate"],
                    "opening_acc_dep": a["closing_acc_dep"],
                    "current_year_dep": "0.00",
                    "dep_on_disposals": "0.00",
                    "closing_acc_dep": a["closing_acc_dep"],
                    "closing_net_block": a["closing_net_block"],
                    "prev_net_block": a["closing_net_block"],
                    "is_cwip": a["is_cwip"],
                    "is_under_lease": a["is_under_lease"],
                })
            self.replace_fixed_assets(target_fy_id, new_assets)

        self.log_audit("Carry Forward", f"Carried forward data from FY {source_fy_id} to FY {target_fy_id}", fy_id=target_fy_id)
