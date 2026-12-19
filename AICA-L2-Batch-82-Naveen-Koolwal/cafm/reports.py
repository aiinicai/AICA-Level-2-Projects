"""Weekly report: statistics, Excel (pandas/openpyxl) and PDF (reportlab) export."""
from __future__ import annotations
import datetime, os
from pathlib import Path
from .db import connect, now
from . import compliance
from .duplicates import summary as dup_summary


def fmt_bytes(n) -> str:
    n = float(n or 0)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or u == "TB":
            return f"{n:,.1f} {u}" if u != "B" else f"{int(n)} B"
        n /= 1024


def gather(conn, cfg, start: datetime.datetime, end: datetime.datetime) -> dict:
    s, e = start.strftime("%Y-%m-%d %H:%M:%S"), end.strftime("%Y-%m-%d %H:%M:%S")
    one = lambda q, a=(): conn.execute(q, a).fetchone()[0] or 0
    d = {
        "period": f"{start:%d %b %Y} - {end:%d %b %Y}",
        "generated": now(),
        "total_indexed": one("SELECT COUNT(*) FROM files WHERE deleted=0 AND in_quarantine=0"),
        "storage_bytes": one("SELECT SUM(size) FROM files WHERE deleted=0 AND in_quarantine=0"),
        "scanned_in_period": one("SELECT COUNT(*) FROM files WHERE scanned_at BETWEEN ? AND ?", (s, e)),
        "classified": one("SELECT COUNT(*) FROM files WHERE deleted=0 AND in_quarantine=0 AND client_id IS NOT NULL AND doc_type IS NOT NULL"),
        "classified_in_period": one("SELECT COUNT(*) FROM files WHERE client_id IS NOT NULL AND doc_type IS NOT NULL AND scanned_at BETWEEN ? AND ?", (s, e)),
        "organised_moves": one("SELECT COUNT(*) FROM ops_log WHERE status='done' AND op_type IN ('move','organise','watcher-move','review-move') AND ts BETWEEN ? AND ?", (s, e)),
        "unclassified": one("SELECT COUNT(*) FROM files WHERE deleted=0 AND in_quarantine=0 AND status='unclassified'"),
        "pending_review": one("SELECT COUNT(*) FROM review_queue WHERE status='pending'"),
        "quarantined_in_period": one("SELECT COUNT(*) FROM quarantine WHERE ts BETWEEN ? AND ?", (s, e)),
        "quarantined_bytes_in_period": one("SELECT SUM(size) FROM quarantine WHERE ts BETWEEN ? AND ?", (s, e)),
        "quarantine_held": one("SELECT COUNT(*) FROM quarantine WHERE status='held'"),
        "space_saved": one("SELECT SUM(size) FROM quarantine WHERE status IN ('held','purged')"),
    }
    d["duplicates"] = dup_summary(conn)
    rows = compliance.check(conn, cfg)
    d["missing_rows"] = [r for r in rows if r["status"] == "missing"]
    d["completion"] = list(compliance.completion(rows).values())
    d["security"] = [dict(r) for r in conn.execute(
        "SELECT name, path, sec_flags, pwd FROM files WHERE deleted=0 AND in_quarantine=0 AND (sec_flags<>'' OR pwd=1) ORDER BY name LIMIT 2000")]
    d["review"] = [dict(r) for r in conn.execute(
        "SELECT f.name, c.name AS client, r.fy, r.doc_type, r.confidence, r.reason FROM review_queue r JOIN files f ON f.id=r.file_id "
        "LEFT JOIN clients c ON c.id=r.suggested_client_id WHERE r.status='pending' LIMIT 2000")]
    return d


def kpis(d: dict) -> list[tuple[str, str]]:
    return [("Total files indexed", f"{d['total_indexed']:,}"), ("Storage indexed", fmt_bytes(d["storage_bytes"])),
            ("Files scanned this period", f"{d['scanned_in_period']:,}"),
            ("Files classified (total)", f"{d['classified']:,}"), ("Classified this period", f"{d['classified_in_period']:,}"),
            ("Files organised (moved)", f"{d['organised_moves']:,}"),
            ("Duplicate files identified", f"{d['duplicates']['duplicate_files']:,} in {d['duplicates']['groups']:,} groups"),
            ("Duplicates quarantined this period", f"{d['quarantined_in_period']:,}"),
            ("Storage space saved", fmt_bytes(d["space_saved"])), ("Recoverable duplicate space", fmt_bytes(d["duplicates"]["recoverable_bytes"])),
            ("Unclassified files", f"{d['unclassified']:,}"), ("Files pending review", f"{d['pending_review']:,}"),
            ("Missing documents", f"{len(d['missing_rows']):,}"), ("Security warnings", f"{len(d['security']):,}")]


def export_excel(d: dict, path: str | Path):
    import pandas as pd
    from openpyxl.styles import Font, PatternFill
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(kpis(d), columns=["Metric", "Value"]).to_excel(xw, sheet_name="Summary", index=False)
        pd.DataFrame([{"Client": r["client"], "PAN": r["pan"], "FY": r["fy"], "Missing document": r["doc_label"], "Remarks": r["remarks"]}
                      for r in d["missing_rows"]], columns=["Client", "PAN", "FY", "Missing document", "Remarks"]).to_excel(xw, sheet_name="Missing Documents", index=False)
        pd.DataFrame([{"Client": a["client"], "FY": a["fy"], "Required": a["required"], "Available": a["ok"], "Completion %": a["pct"],
                       "Missing": ", ".join(a["missing"])} for a in d["completion"]],
                     columns=["Client", "FY", "Required", "Available", "Completion %", "Missing"]).to_excel(xw, sheet_name="Completion", index=False)
        pd.DataFrame(d["security"], columns=["name", "path", "sec_flags", "pwd"]).rename(columns={"name": "File", "path": "Path", "sec_flags": "Flags", "pwd": "Password protected"}).to_excel(xw, sheet_name="Security", index=False)
        pd.DataFrame(d["review"], columns=["name", "client", "fy", "doc_type", "confidence", "reason"]).rename(columns=str.title).to_excel(xw, sheet_name="Pending Review", index=False)
        for ws in xw.book.worksheets:
            for c in ws[1]:
                c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="1F4E79")
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(60, max(12, max(len(str(c.value or "")) for c in col[:50]) + 2))


def export_pdf(d: dict, path: str | Path):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import mm
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Table, TableStyle, Spacer, PageBreak
    ss = getSampleStyleSheet()
    doc = SimpleDocTemplate(str(path), pagesize=A4, leftMargin=15 * mm, rightMargin=15 * mm, topMargin=15 * mm, bottomMargin=15 * mm,
                            title="CA File Manager - Weekly Report")
    navy = colors.HexColor("#1F4E79")

    def tbl(data, widths=None):
        t = Table(data, colWidths=widths, repeatRows=1)
        t.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), navy), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                               ("FONTSIZE", (0, 0), (-1, -1), 8), ("GRID", (0, 0), (-1, -1), .25, colors.lightgrey),
                               ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F3F6FA")]),
                               ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        return t
    el = [Paragraph("Weekly File Management Report", ss["Title"]), Paragraph(f"Period: {d['period']} &nbsp; | &nbsp; Generated: {d['generated']}", ss["Normal"]), Spacer(1, 8)]
    el.append(tbl([["Metric", "Value"]] + [list(k) for k in kpis(d)], [90 * mm, 85 * mm]))
    el += [Spacer(1, 10), Paragraph("Missing documents by client and FY", ss["Heading2"])]
    comp = [["Client", "FY", "Complete", "Missing"]] + [[a["client"][:34], a["fy"], f"{a['pct']}%", Paragraph(", ".join(a["missing"]) or "-", ss["BodyText"])]
                                                        for a in d["completion"] if a["missing"]][:150]
    el.append(tbl(comp, [55 * mm, 20 * mm, 22 * mm, 78 * mm]) if len(comp) > 1 else Paragraph("No missing documents.", ss["Normal"]))
    el += [Spacer(1, 10), Paragraph("Security warnings", ss["Heading2"])]
    sec = [["File", "Flags"]] + [[Paragraph(s["name"][:70], ss["BodyText"]), ("password-protected " if s["pwd"] else "") + (s["sec_flags"] or "")] for s in d["security"][:120]]
    el.append(tbl(sec, [100 * mm, 75 * mm]) if len(sec) > 1 else Paragraph("No security warnings.", ss["Normal"]))
    doc.build(el)


def generate(cfg, start=None, end=None) -> dict:
    conn = connect(cfg["database_path"])
    end = end or datetime.datetime.now()
    start = start or end - datetime.timedelta(days=7)
    d = gather(conn, cfg, start, end)
    out = Path(cfg["reports"]["output_dir"])
    out.mkdir(parents=True, exist_ok=True)
    stamp = end.strftime("%Y%m%d_%H%M")
    x, p = out / f"weekly_report_{stamp}.xlsx", out / f"weekly_report_{stamp}.pdf"
    export_excel(d, x)
    export_pdf(d, p)
    conn.execute("INSERT INTO reports(period_start,period_end,path_xlsx,path_pdf) VALUES(?,?,?,?)",
                 (start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"), str(x), str(p)))
    conn.close()
    return {"xlsx": str(x), "pdf": str(p), "data": d}


def weekly_due(conn, cfg) -> bool:
    r = cfg["reports"]
    if not r.get("auto"):
        return False
    t = datetime.datetime.now()
    days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
    if days[t.weekday()] != r["weekly_day"] or t.strftime("%H:%M") < r["weekly_time"]:
        return False
    last = conn.execute("SELECT MAX(ts) FROM reports").fetchone()[0]
    return not last or last[:10] != t.strftime("%Y-%m-%d")
