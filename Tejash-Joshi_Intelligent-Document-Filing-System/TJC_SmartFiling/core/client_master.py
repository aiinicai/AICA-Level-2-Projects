"""Client Master: CRUD, identifiers, verification, Excel import/export, suggestions."""
from __future__ import annotations

from pathlib import Path

from database.database_manager import Database, now_iso
from utils.validation_utils import canonical_name, digits_only, is_gstin, is_pan, is_tan

KINDS = ("PAN", "GSTIN", "TAN", "BANK_ACCOUNT", "ALIAS", "ADDRESS")
STATUS_ACTIVE, STATUS_INACTIVE = "Active", "Inactive"
VERIFIED, UNVERIFIED = "Verified", "Unverified"


def normalise_identifier(kind: str, value: str) -> str:
    v = (value or "").strip()
    if kind in ("PAN", "GSTIN", "TAN"):
        return v.upper().replace(" ", "")
    if kind == "BANK_ACCOUNT":
        return digits_only(v)
    return " ".join(v.split())


def validate_identifier(kind: str, value: str) -> bool:
    if kind == "GSTIN":
        return is_gstin(value)
    if kind == "PAN":
        return is_pan(value)
    if kind == "TAN":
        return is_tan(value)
    if kind == "BANK_ACCOUNT":
        return 6 <= len(digits_only(value)) <= 20
    return bool(value.strip())


class ClientMaster:
    def __init__(self, db: Database):
        self.db = db

    # ---- CRUD -------------------------------------------------------
    def _next_code(self) -> str:
        r = self.db.one("SELECT COALESCE(MAX(id),0)+1 n FROM clients")
        return f"C{int(r['n']):04d}"

    def add_client(self, folder_name: str, folder_path: str = "", legal_name: str = "", trade_name: str = "",
                   verified: bool = False, notes: str = "") -> int:
        cid = self.db.insert(
            "clients", client_code=self._next_code(), folder_name=folder_name, folder_path=folder_path,
            legal_name=legal_name or folder_name, trade_name=trade_name, status=STATUS_ACTIVE,
            verification_status=VERIFIED if verified else UNVERIFIED, created_at=now_iso(), notes=notes)
        self.db.audit("client_add", "client", cid, new={"folder": folder_name, "path": folder_path})
        return cid

    def get(self, cid: int):
        return self.db.one("SELECT * FROM clients WHERE id=?", (cid,))

    def update(self, cid: int, **fields) -> None:
        allowed = {"folder_name", "folder_path", "legal_name", "trade_name", "status", "verification_status",
                   "path_status", "last_reconciled", "notes"}
        bad = set(fields) - allowed
        if bad:
            raise ValueError(f"Unknown client fields: {bad}")
        old = dict(self.get(cid))
        self.db.update("clients", cid, **fields)
        self.db.audit("client_edit", "client", cid, old={k: old[k] for k in fields}, new=fields)

    def deactivate(self, cid: int) -> None:
        self.update(cid, status=STATUS_INACTIVE)

    def activate(self, cid: int) -> None:
        self.update(cid, status=STATUS_ACTIVE)

    def verify(self, cid: int, verified: bool = True) -> None:
        self.update(cid, verification_status=VERIFIED if verified else UNVERIFIED)

    def list_clients(self, search: str = "", status: str | None = None) -> list:
        sql = "SELECT * FROM clients WHERE 1=1"
        params: list = []
        if status:
            sql += " AND status=?"
            params.append(status)
        if search:
            like = f"%{search}%"
            sql += (" AND (folder_name LIKE ? OR legal_name LIKE ? OR trade_name LIKE ? OR client_code LIKE ? OR id IN "
                    "(SELECT client_id FROM client_identifiers WHERE value LIKE ? AND removed_at IS NULL))")
            params += [like] * 5
        return self.db.query(sql + " ORDER BY folder_name COLLATE NOCASE", params)

    def count(self) -> int:
        return int(self.db.one("SELECT COUNT(*) c FROM clients WHERE status='Active'")["c"])

    # ---- identifiers --------------------------------------------------
    def add_identifier(self, cid: int, kind: str, value: str, label: str = "", verified: bool = True,
                       source: str = "manual", check: bool = True) -> bool:
        kind = kind.upper()
        if kind not in KINDS:
            raise ValueError(f"Unknown identifier kind {kind}")
        value = normalise_identifier(kind, value)
        if not value:
            return False
        if check and not validate_identifier(kind, value):
            raise ValueError(f"'{value}' is not a valid {kind}")
        revived = self.db.execute(
            "UPDATE client_identifiers SET removed_at=NULL, verified=?, label=?, source=? "
            "WHERE client_id=? AND kind=? AND value=? AND removed_at IS NOT NULL",
            (1 if verified else 0, label, source, cid, kind, value))
        if revived.rowcount:
            self.db.audit("identifier_add", "client", cid, new={"kind": kind, "value_tail": value[-4:]}, detail=source)
            return True
        cur = self.db.execute(
            "INSERT OR IGNORE INTO client_identifiers(client_id,kind,value,label,verified,source,created_at) VALUES(?,?,?,?,?,?,?)",
            (cid, kind, value, label, 1 if verified else 0, source, now_iso()))
        if cur.rowcount:
            self.db.audit("identifier_add", "client", cid, new={"kind": kind, "value_tail": value[-4:]}, detail=source)
        return bool(cur.rowcount)

    def identifiers(self, cid: int, kind: str | None = None) -> list:
        if kind:
            return self.db.query("SELECT * FROM client_identifiers WHERE client_id=? AND kind=? AND removed_at IS NULL "
                                 "ORDER BY id", (cid, kind))
        return self.db.query("SELECT * FROM client_identifiers WHERE client_id=? AND removed_at IS NULL ORDER BY kind,id",
                             (cid,))

    def remove_identifier(self, ident_id: int) -> None:
        # never deleted: marked as removed (and no longer used for recognition)
        self.db.execute("UPDATE client_identifiers SET verified=0, removed_at=? WHERE id=?", (now_iso(), ident_id))
        self.db.audit("identifier_remove", "identifier", ident_id)

    def set_identifier_verified(self, ident_id: int, verified: bool) -> None:
        self.db.execute("UPDATE client_identifiers SET verified=? WHERE id=?", (1 if verified else 0, ident_id))

    # ---- suggestions (auto-extracted; need human acceptance) -------------
    def suggest_identifier(self, cid: int, kind: str, value: str, label: str = "", source_file: str = "",
                           doc_category: str = "", evidence: str = "") -> None:
        value = normalise_identifier(kind, value)
        if not value:
            return
        exists = self.db.one("SELECT 1 FROM client_identifiers WHERE client_id=? AND kind=? AND value=?", (cid, kind, value))
        if exists:
            return
        self.db.execute(
            "INSERT OR IGNORE INTO identifier_suggestions(client_id,kind,value,label,source_file,doc_category,evidence,created_at) "
            "VALUES(?,?,?,?,?,?,?,?)", (cid, kind, value, label, source_file, doc_category, evidence, now_iso()))

    def pending_suggestions(self, cid: int | None = None) -> list:
        if cid:
            return self.db.query("SELECT * FROM identifier_suggestions WHERE status='Pending' AND client_id=?", (cid,))
        return self.db.query("SELECT * FROM identifier_suggestions WHERE status='Pending' ORDER BY client_id,kind")

    def accept_suggestion(self, sid: int) -> None:
        s = self.db.one("SELECT * FROM identifier_suggestions WHERE id=?", (sid,))
        if not s:
            return
        self.add_identifier(s["client_id"], s["kind"], s["value"], s["label"] or "", verified=True,
                            source="accepted suggestion", check=False)
        self.db.execute("UPDATE identifier_suggestions SET status='Accepted' WHERE id=?", (sid,))
        self.db.audit("suggestion_accept", "client", s["client_id"], new={"kind": s["kind"], "tail": s["value"][-4:]})

    def reject_suggestion(self, sid: int) -> None:
        self.db.execute("UPDATE identifier_suggestions SET status='Rejected' WHERE id=?", (sid,))

    # ---- duplicates ---------------------------------------------------
    def find_duplicates(self) -> list[tuple[int, int, str]]:
        """Pairs of active clients that look like the same client (same name or same verified PAN/GSTIN)."""
        out: list[tuple[int, int, str]] = []
        rows = self.db.query("SELECT id, folder_name, legal_name FROM clients WHERE status='Active'")
        seen: dict[str, int] = {}
        for r in rows:
            key = canonical_name(r["legal_name"] or r["folder_name"])
            if key in seen:
                out.append((seen[key], r["id"], "Same name"))
            else:
                seen[key] = r["id"]
        dup = self.db.query(
            "SELECT a.client_id a, b.client_id b, a.kind k, a.value v FROM client_identifiers a "
            "JOIN client_identifiers b ON a.kind=b.kind AND a.value=b.value AND a.client_id<b.client_id "
            "JOIN clients ca ON ca.id=a.client_id JOIN clients cb ON cb.id=b.client_id "
            "WHERE a.kind IN ('PAN','GSTIN','TAN','BANK_ACCOUNT') AND ca.status='Active' AND cb.status='Active' "
            "AND a.removed_at IS NULL AND b.removed_at IS NULL")
        for r in dup:
            out.append((r["a"], r["b"], f"Same {r['k']}"))
        return out

    # ---- Excel import / export ------------------------------------------
    EXPORT_COLUMNS = ["Client ID", "Folder name", "Folder path", "Legal name", "Trade name", "Alternative names",
                      "PAN", "GSTINs", "TAN", "Addresses", "Bank accounts", "Status", "Verification", "Last reconciled"]

    def export_excel(self, path: Path | str) -> Path:
        from openpyxl import Workbook
        from utils.security_utils import excel_safe
        wb = Workbook()
        ws = wb.active
        ws.title = "Client Master"
        ws.append(self.EXPORT_COLUMNS)
        for c in self.list_clients():
            ids = self.identifiers(c["id"])

            def j(kind):
                return "; ".join(i["value"] for i in ids if i["kind"] == kind)
            banks = "; ".join(f"{i['label'] or ''} {i['value']}".strip() for i in ids if i["kind"] == "BANK_ACCOUNT")
            ws.append([excel_safe(x) for x in [c["client_code"], c["folder_name"], c["folder_path"], c["legal_name"],
                                               c["trade_name"], j("ALIAS"), j("PAN"), j("GSTIN"), j("TAN"), j("ADDRESS"),
                                               banks, c["status"], c["verification_status"], c["last_reconciled"]]])
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = ws.dimensions
        for col in ws.columns:
            ws.column_dimensions[col[0].column_letter].width = min(50, max(12, max(len(str(c.value or "")) for c in col) + 2))
        wb.save(path)
        return Path(path)

    def import_excel(self, path: Path | str) -> dict:
        """Import or merge clients. Header names are matched case-insensitively.
        Recognised: Folder name, Folder path, Legal name, Trade name, Alternative names, PAN, GSTIN(s), TAN,
        Address(es), Bank name, Bank account(s), Verified (Yes/No)."""
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True)
        ws = wb.active
        rows = list(ws.iter_rows(values_only=True))
        wb.close()
        if not rows:
            return {"added": 0, "updated": 0, "errors": ["Empty workbook"]}
        head = [str(h or "").strip().lower() for h in rows[0]]

        def col(*names):
            for n in names:
                if n in head:
                    return head.index(n)
            return None
        ix = {k: col(*v) for k, v in {
            "folder": ("folder name", "client", "client name", "name"), "path": ("folder path", "path"),
            "legal": ("legal name",), "trade": ("trade name",), "alias": ("alternative names", "aliases", "alias"),
            "pan": ("pan",), "gstin": ("gstins", "gstin"), "tan": ("tan",), "addr": ("addresses", "address"),
            "bank": ("bank name",), "acct": ("bank accounts", "bank account", "account number", "account no"),
            "ver": ("verified", "verification")}.items()}
        added = updated = 0
        errors: list[str] = []

        def cell(r, k):
            i = ix[k]
            return "" if i is None or i >= len(r) or r[i] is None else str(r[i]).strip()
        for n, r in enumerate(rows[1:], start=2):
            name = cell(r, "folder") or cell(r, "legal")
            if not name:
                continue
            existing = None
            if cell(r, "path"):
                existing = self.db.one("SELECT * FROM clients WHERE folder_path=?", (cell(r, "path"),))
            if existing is None:
                existing = self.db.one("SELECT * FROM clients WHERE lower(folder_name)=lower(?)", (name,))
            verified = cell(r, "ver").lower() in ("yes", "y", "true", "1", "verified")
            if existing is None:
                cid = self.add_client(name, cell(r, "path"), cell(r, "legal"), cell(r, "trade"), verified=verified)
                added += 1
            else:
                cid = existing["id"]
                fields = {k: v for k, v in (("legal_name", cell(r, "legal")), ("trade_name", cell(r, "trade"))) if v}
                if fields:
                    self.update(cid, **fields)
                updated += 1
            for kind, key in (("PAN", "pan"), ("GSTIN", "gstin"), ("TAN", "tan"), ("ALIAS", "alias"), ("ADDRESS", "addr")):
                for v in [x.strip() for x in cell(r, key).replace("\n", ";").split(";") if x.strip()]:
                    try:
                        self.add_identifier(cid, kind, v, verified=True, source="excel import")
                    except ValueError as e:
                        errors.append(f"Row {n}: {e}")
            for v in [x.strip() for x in cell(r, "acct").replace("\n", ";").split(";") if x.strip()]:
                try:
                    self.add_identifier(cid, "BANK_ACCOUNT", v, label=cell(r, "bank"), verified=True, source="excel import")
                except ValueError as e:
                    errors.append(f"Row {n}: {e}")
        self.db.audit("client_import", "client", "", detail=f"added={added} updated={updated}")
        return {"added": added, "updated": updated, "errors": errors}
