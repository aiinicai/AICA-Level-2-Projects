"""Missing-document checker driven by a configurable requirement matrix."""
from __future__ import annotations
from .db import jload, tx, audit
from .defaults import recent_fys


def _rule_applies(rule: str, client: dict, has_gst: bool) -> bool:
    rule = (rule or "no").strip().lower()
    if rule in ("yes", "always", "required", "y", "true"):
        return True
    if rule in ("no", "n", "never", "false", ""):
        return False
    if rule in ("has_gst", "gst", "gst applicable", "gst_applicable"):
        return has_gst
    if rule.startswith("flag:"):
        return bool(client["flags"].get(rule[5:].strip()))
    if rule.startswith("category:"):
        return client["category"].lower() in [x.strip().lower() for x in rule[9:].split("|")]
    return False


def requirements_for(cfg, client: dict, fy: str, has_gst: bool) -> list[str]:
    req = cfg["requirements"]
    merged = dict(req.get("default", {}))
    merged.update(req.get("by_category", {}).get(client["category"], {}))
    merged.update(req.get("by_fy", {}).get(fy, {}))
    return [dt for dt, rule in merged.items() if dt in cfg["doc_types"] and _rule_applies(rule, client, has_gst)]


def client_fys(cfg, client: dict) -> list[str]:
    fys = [x.strip() for x in (client["fys"] or "").split(",") if x.strip()]
    return fys or recent_fys(3)


def check(conn, cfg, client_id: int | None = None) -> list[dict]:
    """One row per (client, FY, required doc): status in present / missing / waived."""
    out = []
    sat = cfg.get("satisfies", {})
    q = "SELECT * FROM clients WHERE active=1" + (" AND id=?" if client_id else "")
    for c in conn.execute(q, (client_id,) if client_id else ()).fetchall():
        c = dict(c)
        c["flags"] = jload(c["flags"])
        has_gst = bool(conn.execute("SELECT 1 FROM client_gstins WHERE client_id=?", (c["id"],)).fetchone())
        have = {}
        for r in conn.execute("SELECT fy, doc_type, COUNT(*) n FROM files WHERE client_id=? AND deleted=0 AND in_quarantine=0 "
                              "AND doc_type IS NOT NULL GROUP BY fy, doc_type", (c["id"],)):
            have[(r["fy"], r["doc_type"])] = r["n"]
        ov = {(r["fy"], r["doc_type"]): dict(r) for r in conn.execute("SELECT * FROM compliance_overrides WHERE client_id=?", (c["id"],))}
        for fy in client_fys(cfg, c):
            for dt in requirements_for(cfg, c, fy, has_gst):
                alts = [dt] + sat.get(dt, [])
                n = sum(have.get((fy, a), 0) for a in alts)
                o = ov.get((fy, dt))
                if n:
                    status = "present"
                elif o and o["status"] == "waived":
                    status = "waived"
                else:
                    status = "missing"
                out.append({"client_id": c["id"], "client": c["name"], "client_code": c["client_code"], "pan": c["pan"] or "",
                            "category": c["category"], "fy": fy, "doc_type": dt,
                            "doc_label": cfg["doc_types"][dt]["label"], "status": status, "count": n,
                            "remarks": (o or {}).get("remarks", "")})
    return out


def completion(rows: list[dict]) -> dict:
    """Per client+FY completion % (waived counts as satisfied)."""
    agg: dict = {}
    for r in rows:
        k = (r["client_id"], r["client"], r["fy"])
        a = agg.setdefault(k, {"client_id": r["client_id"], "client": r["client"], "fy": r["fy"], "required": 0, "ok": 0, "missing": []})
        a["required"] += 1
        if r["status"] in ("present", "waived"):
            a["ok"] += 1
        else:
            a["missing"].append(r["doc_label"])
    for a in agg.values():
        a["pct"] = round(100 * a["ok"] / a["required"], 1) if a["required"] else 100.0
    return agg


def set_override(conn, client_id, fy, doc_type, status, remarks):
    with tx(conn):
        if status in (None, "", "clear"):
            conn.execute("DELETE FROM compliance_overrides WHERE client_id=? AND fy=? AND doc_type=?", (client_id, fy, doc_type))
        else:
            conn.execute("INSERT OR REPLACE INTO compliance_overrides(client_id,fy,doc_type,status,remarks) VALUES(?,?,?,?,?)",
                         (client_id, fy, doc_type, status, remarks))
        audit(conn, "compliance_override", f"client={client_id} fy={fy} doc={doc_type} {status}: {remarks}")


def export_pending(rows: list[dict], path):
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Pending"
    ws.append(["Client ID", "Client", "PAN", "FY", "Missing Document", "Remarks"])
    for r in rows:
        if r["status"] == "missing":
            ws.append([r["client_code"], r["client"], r["pan"], r["fy"], r["doc_label"], r["remarks"]])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79")
    for col, w in zip("ABCDEF", (11, 36, 14, 10, 32, 40)):
        ws.column_dimensions[col].width = w
    wb.save(path)


def export_matrix(cfg, path):
    """Requirement matrix as an editable Excel sheet (Scope, Key, Document code, Rule)."""
    import openpyxl
    from openpyxl.styles import Font, PatternFill
    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Requirements"
    ws.append(["Scope", "Key", "Document Code", "Document", "Rule"])
    req = cfg["requirements"]
    for dt, rule in req.get("default", {}).items():
        ws.append(["default", "", dt, cfg["doc_types"].get(dt, {}).get("label", dt), rule])
    for cat, d in req.get("by_category", {}).items():
        for dt, rule in d.items():
            ws.append(["category", cat, dt, cfg["doc_types"].get(dt, {}).get("label", dt), rule])
    for fy, d in req.get("by_fy", {}).items():
        for dt, rule in d.items():
            ws.append(["fy", fy, dt, cfg["doc_types"].get(dt, {}).get("label", dt), rule])
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79")
    for col, w in zip("ABCDE", (11, 26, 20, 32, 20)):
        ws.column_dimensions[col].width = w
    h = wb.create_sheet("Rule help")
    for line in ["Rule values:", "yes            - always required", "no             - not required",
                 "has_gst        - required only if the client has a GSTIN", "flag:<name>     - required if the client flag is ticked (tax_audit, gstr9c, books ...)",
                 "category:A|B   - required only for those client categories",
                 "Scope: default | category (Key = client category) | fy (Key = e.g. 2024-25). Later scopes override earlier ones."]:
        h.append([line])
    wb.save(path)


def import_matrix(cfg, path) -> dict:
    import openpyxl
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb["Requirements"] if "Requirements" in wb.sheetnames else wb.worksheets[0]
    req = {"default": {}, "by_category": {}, "by_fy": {}}
    n = 0
    for row in list(ws.iter_rows(values_only=True))[1:]:
        if not row or not row[0] or not row[2]:
            continue
        scope, key, dt, _, rule = (list(row) + [None] * 5)[:5]
        scope, dt, rule = str(scope).strip().lower(), str(dt).strip(), str(rule or "no").strip()
        if scope == "default":
            req["default"][dt] = rule
        elif scope == "category":
            req["by_category"].setdefault(str(key).strip(), {})[dt] = rule
        elif scope == "fy":
            req["by_fy"].setdefault(str(key).strip(), {})[dt] = rule
        else:
            continue
        n += 1
    cfg["requirements"] = req
    return {"rules": n}
