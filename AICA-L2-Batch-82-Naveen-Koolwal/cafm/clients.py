"""Client master: CRUD, bulk Excel import/export, folder skeletons."""
from __future__ import annotations
import re, json
from pathlib import Path
from .db import tx, jdump, jload, audit
from .patterns import PAN_RE, PAN_HOLDER, GSTIN_RE
from .defaults import CLIENT_CATEGORIES, recent_fys

COLUMNS = ["Client ID", "Client Name", "PAN", "GSTIN (comma separated)", "CIN", "Client Category",
           "Default Folder", "Applicable FYs (comma separated)", "Aliases (comma separated)",
           "Flags (tax_audit, gstr9c, books)"]


def _clean_pan(p):
    p = (p or "").strip().upper()
    return p if p and PAN_RE.fullmatch(p) and p[3] in PAN_HOLDER else ""


def _list(s):
    return [x.strip().upper() for x in re.split(r"[,;\n]", s or "") if x.strip()]


def next_code(conn) -> str:
    r = conn.execute("SELECT MAX(CAST(SUBSTR(client_code,2) AS INTEGER)) FROM clients WHERE client_code GLOB 'C[0-9]*'").fetchone()[0]
    return f"C{(r or 0) + 1:04d}"


def save_client(conn, data: dict, client_id: int | None = None) -> int:
    """data keys: name, pan, cin, category, folder, fys(list|str), gstins(list), aliases(list), flags(dict), notes, client_code."""
    name = (data.get("name") or "").strip()
    if not name:
        raise ValueError("Client name is required")
    pan = _clean_pan(data.get("pan"))
    if data.get("pan") and not pan:
        raise ValueError(f"Invalid PAN: {data.get('pan')}")
    gstins = []
    for g in (data.get("gstins") or []):
        g = g.strip().upper()
        if g and not GSTIN_RE.fullmatch(g):
            raise ValueError(f"Invalid GSTIN: {g}")
        if g:
            gstins.append(g)
    fys = data.get("fys") or ""
    if isinstance(fys, (list, tuple)):
        fys = ",".join(fys)
    flags = data.get("flags") or {}
    row = (name, pan or None, (data.get("cin") or "").strip().upper() or None,
           data.get("category") or "Individual", (data.get("folder") or "").strip() or None,
           fys, jdump(flags), data.get("notes"))
    with tx(conn):
        if client_id is None:
            code = (data.get("client_code") or "").strip() or next_code(conn)
            cur = conn.execute("INSERT INTO clients(client_code,name,pan,cin,category,folder,fys,flags,notes) "
                               "VALUES(?,?,?,?,?,?,?,?,?)", (code, *row))
            client_id = cur.lastrowid
        else:
            conn.execute("UPDATE clients SET name=?,pan=?,cin=?,category=?,folder=?,fys=?,flags=?,notes=? WHERE id=?",
                         (*row, client_id))
        conn.execute("DELETE FROM client_gstins WHERE client_id=?", (client_id,))
        for g in gstins:
            conn.execute("INSERT OR REPLACE INTO client_gstins(gstin,client_id,state) VALUES(?,?,?)", (g, client_id, g[:2]))
        conn.execute("DELETE FROM client_aliases WHERE client_id=?", (client_id,))
        for a in data.get("aliases") or []:
            if a.strip():
                conn.execute("INSERT OR IGNORE INTO client_aliases(client_id,alias) VALUES(?,?)", (client_id, a.strip()))
        audit(conn, "client_saved", f"{name} (id {client_id})")
    return client_id


def delete_client(conn, client_id: int):
    with tx(conn):
        conn.execute("UPDATE files SET client_id=NULL, status='new' WHERE client_id=? AND status<>'organised'", (client_id,))
        conn.execute("DELETE FROM clients WHERE id=?", (client_id,))
        audit(conn, "client_deleted", str(client_id))


def get_client(conn, client_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM clients WHERE id=?", (client_id,)).fetchone()
    if not r:
        return None
    d = dict(r)
    d["gstins"] = [x[0] for x in conn.execute("SELECT gstin FROM client_gstins WHERE client_id=? ORDER BY gstin", (client_id,))]
    d["aliases"] = [x[0] for x in conn.execute("SELECT alias FROM client_aliases WHERE client_id=? ORDER BY alias", (client_id,))]
    d["flags"] = jload(d["flags"])
    return d


def list_clients(conn, q: str = "") -> list[dict]:
    sql = ("SELECT c.*, (SELECT GROUP_CONCAT(gstin, ', ') FROM client_gstins g WHERE g.client_id=c.id) AS gstins, "
           "(SELECT COUNT(*) FROM files f WHERE f.client_id=c.id AND f.deleted=0) AS file_count FROM clients c")
    args = []
    if q:
        sql += " WHERE c.name LIKE ? OR c.pan LIKE ? OR c.client_code LIKE ? OR c.id IN (SELECT client_id FROM client_gstins WHERE gstin LIKE ?)"
        args = [f"%{q}%"] * 4
    return [dict(r) for r in conn.execute(sql + " ORDER BY c.name", args)]


def export_template(path: str | Path, with_examples: bool = True):
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(COLUMNS)
    if with_examples:
        fy = ",".join(recent_fys(3))
        ws.append(["C0001", "SAMPLE TRADERS (replace)", "AAAPD0004D", "27AAAPD0004D1Z5", "", "Proprietorship",
                   "", fy, "Sample Traders; M/s Sample Traders", "tax_audit"])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = PatternFill("solid", fgColor="1F4E79")
        c.alignment = Alignment(wrap_text=True, vertical="center")
    for i, w in enumerate([11, 34, 14, 30, 24, 24, 34, 28, 36, 28], 1):
        ws.column_dimensions[chr(64 + i)].width = w
    lst = wb.create_sheet("Lists")
    lst.append(["Client Categories"])
    for c in CLIENT_CATEGORIES:
        lst.append([c])
    wb.save(path)


def export_clients(conn, path: str | Path):
    import openpyxl
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Clients"
    ws.append(COLUMNS)
    for c in list_clients(conn):
        full = get_client(conn, c["id"])
        ws.append([full["client_code"], full["name"], full["pan"] or "", ", ".join(full["gstins"]), full["cin"] or "",
                   full["category"], full["folder"] or "", full["fys"], ", ".join(full["aliases"]),
                   ", ".join(k for k, v in full["flags"].items() if v)])
    wb.save(path)


def import_clients(conn, path: str | Path) -> dict:
    """Bulk import; matches existing by PAN, else by client code, else name. Returns summary with row errors."""
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Clients"] if "Clients" in wb.sheetnames else wb.worksheets[0]
    rows = list(ws.iter_rows(values_only=True))
    if not rows:
        return {"added": 0, "updated": 0, "errors": ["empty sheet"]}
    head = [str(h or "").strip().lower() for h in rows[0]]

    def col(*names):
        for n in names:
            for i, h in enumerate(head):
                if h.startswith(n):
                    return i
        return None
    idx = {k: col(*v) for k, v in {"code": ("client id",), "name": ("client name", "name"), "pan": ("pan",),
                                   "gst": ("gstin",), "cin": ("cin",), "cat": ("client category", "category"),
                                   "folder": ("default folder", "folder"), "fys": ("applicable fy", "fys"),
                                   "alias": ("aliases", "alias"), "flags": ("flags",)}.items()}
    if idx["name"] is None:
        return {"added": 0, "updated": 0, "errors": ["'Client Name' column not found"]}
    added = updated = 0
    errors = []
    for n, r in enumerate(rows[1:], start=2):
        def v(k):
            i = idx[k]
            return "" if i is None or i >= len(r) or r[i] is None else str(r[i]).strip()
        if not v("name"):
            continue
        try:
            pan = v("pan").upper()
            existing = None
            if pan:
                e = conn.execute("SELECT id FROM clients WHERE pan=?", (pan,)).fetchone()
                existing = e[0] if e else None
            if existing is None and v("code"):
                e = conn.execute("SELECT id FROM clients WHERE client_code=?", (v("code"),)).fetchone()
                existing = e[0] if e else None
            data = {"client_code": v("code"), "name": v("name"), "pan": pan, "cin": v("cin"),
                    "category": v("cat") or "Individual", "folder": v("folder"), "fys": ",".join(_list(v("fys"))),
                    "gstins": _list(v("gst")), "aliases": [a.strip() for a in re.split(r"[,;]", v("alias")) if a.strip()],
                    "flags": {k.strip().lower(): True for k in re.split(r"[,;]", v("flags")) if k.strip()}}
            save_client(conn, data, existing)
            if existing:
                updated += 1
            else:
                added += 1
        except Exception as e:  # noqa: BLE001
            errors.append(f"Row {n}: {e}")
    return {"added": added, "updated": updated, "errors": errors}


def create_skeleton(conn, cfg, client_id: int) -> list[str]:
    """Create the recommended folder structure for one client (idempotent, never overwrites)."""
    from .classifier import client_base_dir
    c = get_client(conn, client_id)
    base = client_base_dir(cfg, c)
    f = cfg["folders"]
    made = []
    pan_dir = base / f["pan_folder_name"]
    pan_dir.mkdir(parents=True, exist_ok=True)
    made.append(str(pan_dir))
    fys = [x.strip() for x in (c["fys"] or "").split(",") if x.strip()] or recent_fys(f["skeleton_fys"])
    cats = [x for x in f["categories"] if x != "PAN"]
    for fy in fys:
        for cat in cats:
            p = base / f["category_template"].format(fy_folder=f["fy_folder"].format(fy=fy), category=cat, fy=fy)
            p.mkdir(parents=True, exist_ok=True)
            made.append(str(p))
    return made
