"""Reporting engine: report datasets + PDF (ReportLab), Excel (OpenPyXL) and CSV writers.

All exports neutralise spreadsheet formula injection for untrusted values (file names,
extracted text) by prefixing an apostrophe to values starting with = + - @ or control chars.
"""
from __future__ import annotations

import csv
import html
import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from .. import APP_NAME, __version__
from ..util import current_user, human_size, mask_text, now_iso, safe_cell
from .audit_log import log_event, verify_chain
from .monitor import EVENT_LABELS
from .pipeline import FINDING_LABELS

GENERAL_LIMITATIONS = [
    "Prepared using DocVault AI, an educational capstone application; it is not a certified document management, "
    "audit or security system.",
    "SHA-256 hashes show whether content changed relative to a recorded baseline; they do not identify who made a change.",
    "User names shown are the Windows account under which DocVault AI ran, not proof of who physically modified a file.",
    "File-system timestamps are not proof of authorship or of the actual document date.",
    "Classifications are produced by deterministic rules and a local machine-learning model; model scores are "
    "uncalibrated and items routed for review require human judgement.",
    "Identifiers (PAN/GSTIN/TAN) are format-validated only; they are not verified with any government portal.",
    "Checklist gaps indicate documents not found in the scanned folders, not statutory non-compliance.",
]


@dataclass
class ReportData:
    key: str
    title: str
    columns: list[str]
    rows: list[list]
    summary: list[tuple[str, str]] = field(default_factory=list)
    period: str = "All records"
    source: str = "All registered sources"
    observations: list[str] = field(default_factory=list)
    limitations: list[str] = field(default_factory=lambda: list(GENERAL_LIMITATIONS))
    generated_at: str = field(default_factory=now_iso)


REPORT_TYPES = {
    "audit_summary": "Document Audit Summary",
    "document_register": "Detailed Document Register (Inventory)",
    "duplicates": "Duplicate File Report",
    "file_integrity": "File Integrity Report (SHA-256 baseline)",
    "classification": "AI Classification and Correction Report",
    "integrity_exceptions": "Integrity Exception Report",
    "unresolved_exceptions": "Unresolved Exceptions Report",
    "missing_expected": "Missing Expected Document Report",
    "folder_storage": "Folder-wise Storage Analysis",
    "suggested_plan": "Suggested Organisation Plan",
    "organisation_summary": "Organisation Summary",
    "monitoring_activity": "Continuous Monitoring Activity Report",
    "backup_history": "Backup History Report",
}


def _period_sql(col: str, date_from: str | None, date_to: str | None) -> tuple[str, list]:
    sql, params = "", []
    if date_from:
        sql += f" AND substr({col},1,10) >= ?"
        params.append(date_from)
    if date_to:
        sql += f" AND substr({col},1,10) <= ?"
        params.append(date_to)
    return sql, params


def _session_filter(db, session_id):
    if session_id:
        s = db.one("SELECT * FROM audit_sessions WHERE id=?", (session_id,))
    else:
        s = db.one("SELECT * FROM audit_sessions WHERE status='completed' ORDER BY id DESC LIMIT 1")
    return s


def build_report(ctx, key: str, date_from: str | None = None, date_to: str | None = None,
                 session_id: int | None = None, mask: bool | None = None) -> ReportData:
    db = ctx.db
    mask = ctx.settings.get("mask_identifiers") if mask is None else mask
    mk = (lambda s: mask_text(s)) if mask else (lambda s: s)
    title = REPORT_TYPES[key]
    period = f"{date_from or 'beginning'} to {date_to or 'date of report'}" if (date_from or date_to) else "All records"
    r = ReportData(key, title, [], [], period=period)
    if key in ("audit_summary", "missing_expected", "duplicates", "file_integrity", "document_register",
               "folder_storage", "suggested_plan", "classification"):
        s = _session_filter(db, session_id)
        if s is not None and key in ("audit_summary", "missing_expected"):
            r.source = s["source_folder"]
    if key == "audit_summary":
        s = _session_filter(db, session_id)
        if s is None:
            r.observations.append("No completed audit session exists yet.")
            r.columns, r.rows = ["Finding type", "Severity", "Count"], []
            return r
        sid = s["id"]
        r.period = f"Audit session #{sid}: {s['started_at']} – {s['completed_at'] or 'in progress'}"
        docs = db.query("SELECT * FROM documents WHERE last_audit_session=?", (sid,))
        r.summary = [("Source folder", s["source_folder"]), ("Session status", s["status"]),
                     ("Performed by (Windows account)", s["user"] or "-"),
                     ("Files inventoried", str(s["files_scanned"])), ("Total size", human_size(s["total_size"])),
                     ("Duplicate files (beyond first copy)", str(s["duplicates"])),
                     ("Classified", str(sum(1 for d in docs if d["category"] != "Unclassified"))),
                     ("Unclassified", str(sum(1 for d in docs if d["category"] == "Unclassified"))),
                     ("Pending classification review", str(sum(1 for d in docs if d["review_status"] == "pending"))),
                     ("Total findings", str(s["findings"])),
                     ("Audit mode", "Read-only – no source file was modified")]
        r.columns = ["Finding type", "Severity", "Count", "Example path"]
        for row in db.query("SELECT finding_type, severity, COUNT(*) n, MIN(path) ex FROM audit_findings WHERE session_id=? "
                            "GROUP BY finding_type, severity ORDER BY CASE severity WHEN 'exception' THEN 0 "
                            "WHEN 'review' THEN 1 ELSE 2 END, n DESC", (sid,)):
            r.rows.append([FINDING_LABELS.get(row["finding_type"], (row["finding_type"],))[0], row["severity"],
                           row["n"], row["ex"] or ""])
        cats = db.query("SELECT category, COUNT(*) n FROM documents WHERE last_audit_session=? GROUP BY category "
                        "ORDER BY n DESC", (sid,))
        r.observations.append("Category distribution: " + ", ".join(f"{c['category']} ({c['n']})" for c in cats))
        opts = json.loads(s["options"] or "{}")
        r.observations.append("Options: " + ", ".join(k for k, v in opts.items() if v))
    elif key == "document_register":
        where, params = _period_sql("d.first_seen", date_from, date_to)
        r.columns = ["Document ID", "File name", "Path", "Ext", "Size", "Category", "Method", "Score", "Review",
                     "Client", "FY", "AY", "Doc date", "Extraction", "Status", "Duplicate group", "First observed",
                     "Last observed", "SHA-256"]
        for d in db.query("SELECT * FROM documents d WHERE 1=1" + where + " ORDER BY d.current_path", params):
            r.rows.append([d["id"][:12], d["filename"], d["current_path"], d["extension"], d["size"], d["category"],
                           d["classification_method"] or "", round(d["confidence"], 2) if d["confidence"] is not None else "",
                           d["review_status"], d["client_name"] or "", d["financial_year"] or "", d["assessment_year"] or "",
                           d["doc_date"] or "", d["extraction_status"] or "", d["status"], d["duplicate_group_id"] or "",
                           d["first_seen"], d["last_seen"], d["sha256"] or ""])
        r.summary = [("Documents listed", str(len(r.rows))),
                     ("Total size", human_size(sum(x[4] or 0 for x in r.rows)))]
    elif key == "duplicates":
        r.columns = ["Group", "SHA-256 (prefix)", "Copies", "Wasted space", "File path", "Status"]
        total_waste = 0
        for g in db.query("SELECT * FROM duplicate_groups ORDER BY total_size DESC"):
            docs = db.query("SELECT current_path, size, status FROM documents WHERE duplicate_group_id=? "
                            "ORDER BY first_seen, length(current_path), current_path", (g["id"],))
            waste = g["total_size"] - (docs[0]["size"] if docs else 0)
            total_waste += waste
            for i, d in enumerate(docs):
                r.rows.append([g["id"], g["sha256"][:16], g["file_count"], human_size(waste) if i == 0 else "",
                               d["current_path"], "first copy" if i == 0 else "duplicate"])
        r.summary = [("Duplicate groups", str(db.scalar("SELECT COUNT(*) FROM duplicate_groups", default=0))),
                     ("Redundant storage", human_size(total_waste))]
        r.observations.append("Duplicates are exact SHA-256 content matches. Identical file names alone are never "
                              "treated as duplicates. No duplicate is deleted automatically.")
    elif key == "file_integrity":
        r.columns = ["File name", "Path", "Size", "SHA-256", "Baseline recorded", "Versions", "Last change event"]
        for d in db.query("SELECT d.*, (SELECT COUNT(*) FROM document_versions v WHERE v.document_id=d.id) nv, "
                          "(SELECT event||' @ '||detected_at FROM document_versions v WHERE v.document_id=d.id "
                          "ORDER BY v.id DESC LIMIT 1) lastev FROM documents d WHERE d.status='active' ORDER BY current_path"):
            r.rows.append([d["filename"], d["current_path"], d["size"], d["sha256"] or "not hashed", d["first_seen"],
                           d["nv"], d["lastev"] or ""])
        r.summary = [("Active documents with baseline hash", str(sum(1 for x in r.rows if x[3] != "not hashed")))]
        chain = verify_chain(db)
        r.observations.append("Activity-log chain verification: " + chain["message"])
    elif key == "classification":
        where, params = _period_sql("corrected_at", date_from, date_to)
        r.columns = ["Category", "Documents", "Rule", "Model", "Rule+Model", "Manual", "Pending review"]
        for c in db.query("SELECT category, COUNT(*) n, SUM(classification_method='rule') r, SUM(classification_method='ml') m,"
                          " SUM(classification_method='rule+ml') rm, SUM(classification_method='manual') mn, "
                          "SUM(review_status='pending') p FROM documents WHERE status='active' GROUP BY category ORDER BY n DESC"):
            r.rows.append([c["category"], c["n"], c["r"] or 0, c["m"] or 0, c["rm"] or 0, c["mn"] or 0, c["p"] or 0])
        corr = db.query("SELECT c.*, d.filename FROM classification_corrections c LEFT JOIN documents d ON d.id=c.document_id "
                        "WHERE 1=1" + where + " ORDER BY c.id DESC", params)
        active = db.one("SELECT * FROM model_versions WHERE status='active' ORDER BY id DESC LIMIT 1")
        r.summary = [("Active model", f"{active['version_label']} ({active['algorithm']})" if active else "none"),
                     ("Corrections / approvals recorded", str(len(corr))),
                     ("Training samples", str(db.scalar("SELECT COUNT(*) FROM training_samples", default=0))),
                     ("User-labelled samples", str(db.scalar("SELECT COUNT(*) FROM training_samples WHERE source<>'synthetic'",
                                                             default=0)))]
        if active:
            m = json.loads(active["metrics"] or "{}")
            r.observations.append(f"Model {active['version_label']} evaluation: " + (
                f"accuracy {m.get('accuracy')} / macro-F1 {m.get('macro_f1')} on {m.get('n_test')} held-out samples. "
                if m.get("evaluated") else "not evaluated. ") + (m.get("note") or ""))
        for c in corr[:200]:
            r.observations.append(f"{c['corrected_at']}: {c['filename'] or c['document_id']} – {c['previous_category']} → "
                                  f"{c['new_category']} ({c['action']} by {c['user']})")
    elif key == "integrity_exceptions":
        where, params = _period_sql("detected_at", date_from, date_to)
        r.columns = ["Detected", "Source", "Type", "Path", "Previous SHA-256", "Current SHA-256", "Details"]
        for e in db.query("SELECT * FROM monitoring_events WHERE event_type IN ('modified','deleted','moved','renamed',"
                          "'reappeared','duplicate_added','folder_unavailable')" + where + " ORDER BY id DESC", params):
            r.rows.append([e["detected_at"], "monitor", EVENT_LABELS.get(e["event_type"], e["event_type"]), e["path"],
                           (e["previous_sha256"] or "")[:16], (e["sha256"] or "")[:16], e["details"] or ""])
        w2, p2 = _period_sql("created_at", date_from, date_to)
        for f in db.query("SELECT * FROM audit_findings WHERE finding_type IN ('modified_since_baseline',"
                          "'changed_during_processing','corrupt_file','missing_since_last_audit')" + w2 +
                          " ORDER BY id DESC", p2):
            r.rows.append([f["created_at"], f"audit #{f['session_id']}", FINDING_LABELS[f["finding_type"]][0], f["path"],
                           "", "", f["details"] or ""])
        r.summary = [("Integrity observations", str(len(r.rows)))]
        r.observations.append("These are observations of content or location changes. They are not conclusions that a "
                              "change was unauthorised.")
    elif key == "unresolved_exceptions":
        r.columns = ["Raised", "Source", "Severity", "Type / message", "Reference / path", "Details"]
        w, p = _period_sql("created_at", date_from, date_to)
        for f in db.query("SELECT * FROM audit_findings WHERE status='open' AND severity IN ('review','exception')" + w +
                          " ORDER BY CASE severity WHEN 'exception' THEN 0 ELSE 1 END, id DESC", p):
            r.rows.append([f["created_at"], f"audit #{f['session_id']}", f["severity"],
                           FINDING_LABELS.get(f["finding_type"], (f["finding_type"],))[0], f["path"] or "", f["details"] or ""])
        for e in db.query("SELECT * FROM exceptions WHERE status='open'" + w + " ORDER BY id DESC", p):
            r.rows.append([e["created_at"], e["source"], e["severity"], e["message"], e["reference"] or "", e["details"] or ""])
        w3, p3 = _period_sql("detected_at", date_from, date_to)
        for e in db.query("SELECT * FROM monitoring_events WHERE is_alert=1 AND acknowledged=0" + w3 + " ORDER BY id DESC", p3):
            r.rows.append([e["detected_at"], "monitor alert", "review", EVENT_LABELS.get(e["event_type"], e["event_type"]),
                           e["path"] or "", e["details"] or ""])
        r.summary = [("Unresolved items", str(len(r.rows)))]
    elif key == "missing_expected":
        s = _session_filter(db, session_id)
        r.columns = ["Session", "Details", "Status"]
        if s:
            for f in db.query("SELECT * FROM audit_findings WHERE session_id=? AND finding_type='missing_expected_document'",
                              (s["id"],)):
                r.rows.append([s["id"], f["details"], f["status"]])
        r.summary = [("Checklist items configured", str(db.scalar("SELECT COUNT(*) FROM checklist_items WHERE active=1",
                                                                  default=0))), ("Expected documents not found", str(len(r.rows)))]
        r.observations.append("Based on the user-configured checklist only; a missing item is not a conclusion of "
                              "statutory non-compliance.")
    elif key == "folder_storage":
        r.columns = ["Folder", "Files", "Total size", "Duplicates", "Unclassified", "Largest file"]
        agg: dict[str, dict] = {}
        for d in db.query("SELECT current_path, size, duplicate_group_id, category FROM documents WHERE status='active'"):
            folder = str(Path(d["current_path"]).parent)
            a = agg.setdefault(folder, {"n": 0, "size": 0, "dup": 0, "unc": 0, "max": 0})
            a["n"] += 1
            a["size"] += d["size"] or 0
            a["dup"] += 1 if d["duplicate_group_id"] else 0
            a["unc"] += 1 if d["category"] == "Unclassified" else 0
            a["max"] = max(a["max"], d["size"] or 0)
        for folder, a in sorted(agg.items(), key=lambda kv: kv[1]["size"], reverse=True):
            r.rows.append([folder, a["n"], human_size(a["size"]), a["dup"], a["unc"], human_size(a["max"])])
        r.summary = [("Folders with documents", str(len(agg))),
                     ("Total indexed size", human_size(sum(a["size"] for a in agg.values())))]
    elif key == "suggested_plan":
        from .organiser import folder_parts, parse_hierarchy, render_filename, _meta_map
        s = ctx.settings
        fields = parse_hierarchy(s.get("hierarchy"), s.get("custom_hierarchy"))
        r.columns = ["Current path", "Suggested folder", "Suggested file name", "Notes"]
        for d in db.query("SELECT * FROM documents WHERE status='active' ORDER BY current_path"):
            meta = _meta_map(db, d["id"])
            notes = []
            if d["duplicate_group_id"]:
                notes.append("duplicate")
            if d["review_status"] == "pending":
                notes.append("classification review")
            r.rows.append([d["current_path"], "/".join(folder_parts(d, meta, fields)),
                           render_filename(d, meta, s.get("naming_template")), ", ".join(notes)])
        r.summary = [("Hierarchy", " / ".join(fields)), ("Naming template", s.get("naming_template"))]
        r.observations.append("Suggestion only – no file has been copied or moved. Execute through the Organise module "
                              "after reviewing and approving the preview.")
    elif key == "organisation_summary":
        w, p = _period_sql("p.created_at", date_from, date_to)
        r.columns = ["Plan", "Created", "Mode", "Status", "Approved by", "Source", "Destination", "Completed", "Failed",
                     "Skipped", "Undone"]
        for pl in db.query("SELECT p.*, SUM(o.status='completed') c, SUM(o.status='failed') f, "
                           "SUM(o.status IN ('skipped','excluded')) s, SUM(o.status='undone') u FROM organisation_plans p "
                           "LEFT JOIN organisation_operations o ON o.plan_id=p.id WHERE 1=1" + w +
                           " GROUP BY p.id ORDER BY p.id DESC", p):
            r.rows.append([pl["id"], pl["created_at"], pl["mode"], pl["status"], pl["approved_by"] or "", pl["source"] or "",
                           pl["destination"], pl["c"] or 0, pl["f"] or 0, pl["s"] or 0, pl["u"] or 0])
        r.summary = [("Plans", str(len(r.rows))), ("Files organised (completed operations)",
                                                    str(sum(x[7] for x in r.rows)))]
        r.observations.append("Copy Mode preserves every original. Each completed copy was verified by comparing the "
                              "destination SHA-256 with the source SHA-256.")
    elif key == "monitoring_activity":
        w, p = _period_sql("e.detected_at", date_from, date_to)
        r.columns = ["Detected", "Folder", "Event", "Path", "Previous path", "Alert", "Acknowledged by", "Details"]
        for e in db.query("SELECT e.*, f.name fname FROM monitoring_events e LEFT JOIN registered_folders f ON f.id=e.folder_id "
                          "WHERE 1=1" + w + " ORDER BY e.id DESC", p):
            r.rows.append([e["detected_at"], e["fname"] or "", EVENT_LABELS.get(e["event_type"], e["event_type"]),
                           e["path"] or "", e["old_path"] or "", "yes" if e["is_alert"] else "",
                           e["acknowledged_by"] or ("" if not e["is_alert"] else "unacknowledged"), e["details"] or ""])
        r.summary = [("Events", str(len(r.rows))), ("Alerts", str(sum(1 for x in r.rows if x[5])))]
        r.observations.append("Monitoring operates only while DocVault AI is running; changes made while it was closed are "
                              "identified by reconciliation at the next start, without real-time timestamps.")
    elif key == "backup_history":
        w, p = _period_sql("created_at", date_from, date_to)
        r.columns = ["Created", "Kind", "Encrypted", "Size", "Verified", "Status", "Path"]
        for b in db.query("SELECT * FROM backup_history WHERE 1=1" + w + " ORDER BY id DESC", p):
            r.rows.append([b["created_at"], b["kind"], "yes" if b["encrypted"] else "NO", human_size(b["size"]),
                           b["verified_at"] or "not verified", b["status"], b["path"]])
        r.summary = [("Backups", str(len(r.rows)))]
        r.observations.append("Backups contain application metadata, settings and models – not source documents. "
                              "A lost backup password makes an encrypted backup unrecoverable.")
    else:
        raise ValueError(f"Unknown report: {key}")
    if mask:
        r.rows = [[mk(c) if isinstance(c, str) else c for c in row] for row in r.rows]
        r.observations = [mk(o) for o in r.observations]
    return r


# --------------------------------------------------------------------------------------
# Writers
# --------------------------------------------------------------------------------------

def _unique(path: Path) -> Path:
    cand, i = path, 2
    while cand.exists():
        cand = path.with_name(f"{path.stem}_{i}{path.suffix}")
        i += 1
    return cand


def default_filename(report: ReportData, ext: str) -> str:
    return f"DocVault_{report.key}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.{ext}"


def write_csv(report: ReportData, path: Path) -> Path:
    path = _unique(Path(path))
    with open(path, "x", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f)
        w.writerow([safe_cell(c) for c in report.columns])
        for row in report.rows:
            w.writerow([safe_cell(c) for c in row])
    return path


def write_xlsx(report: ReportData, path: Path) -> Path:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter
    path = _unique(Path(path))
    wb = Workbook()
    ws = wb.active
    ws.title = "Summary"
    ws["A1"] = safe_cell(report.title)
    ws["A1"].font = Font(size=14, bold=True)
    meta = [("Reporting period", report.period), ("Source", report.source), ("Generated", report.generated_at),
            ("Generated by (Windows account)", current_user()), ("Application", f"{APP_NAME} {__version__}")]
    row = 3
    for k, v in meta + [("", "")] + report.summary:
        ws.cell(row=row, column=1, value=safe_cell(k)).font = Font(bold=True)
        ws.cell(row=row, column=2, value=safe_cell(v))
        row += 1
    row += 1
    for o in report.observations:
        ws.cell(row=row, column=1, value=safe_cell(o))
        row += 1
    ws.column_dimensions["A"].width = 38
    ws.column_dimensions["B"].width = 70
    det = wb.create_sheet("Details")
    det.append([safe_cell(c) for c in report.columns])
    fill = PatternFill("solid", fgColor="1F3A5F")
    for c in det[1]:
        c.font = Font(bold=True, color="FFFFFF")
        c.fill = fill
        c.alignment = Alignment(wrap_text=True, vertical="top")
    for r in report.rows:
        det.append([safe_cell(c) for c in r])
    det.freeze_panes = "A2"
    if report.rows:
        det.auto_filter.ref = f"A1:{get_column_letter(len(report.columns))}{len(report.rows) + 1}"
    for i, col in enumerate(report.columns, 1):
        width = max([len(str(col))] + [len(str(r[i - 1])) for r in report.rows[:500] if i - 1 < len(r)])
        det.column_dimensions[get_column_letter(i)].width = min(max(10, width + 2), 70)
    lim = wb.create_sheet("Limitations")
    for i, l in enumerate(report.limitations, 1):
        lim.cell(row=i, column=1, value=safe_cell(l))
    lim.column_dimensions["A"].width = 140
    wb.save(path)
    return path


def _font_names():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    windir = os.environ.get("WINDIR", r"C:\Windows")
    reg, bold = Path(windir, "Fonts", "arial.ttf"), Path(windir, "Fonts", "arialbd.ttf")
    try:
        if "DV-Regular" not in pdfmetrics.getRegisteredFontNames():
            pdfmetrics.registerFont(TTFont("DV-Regular", str(reg)))
            pdfmetrics.registerFont(TTFont("DV-Bold", str(bold)))
        return "DV-Regular", "DV-Bold"
    except Exception:
        return "Helvetica", "Helvetica-Bold"


def write_pdf(report: ReportData, path: Path) -> Path:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.lib.units import mm
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import LongTable, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    path = _unique(Path(path))
    regular, bold = _font_names()
    base = ParagraphStyle("b", fontName=regular, fontSize=8.5, leading=11)
    small = ParagraphStyle("s", parent=base, fontSize=7, leading=8.5)
    h1 = ParagraphStyle("h1", parent=base, fontName=bold, fontSize=17, leading=21, textColor=colors.HexColor("#1F3A5F"))
    h2 = ParagraphStyle("h2", parent=base, fontName=bold, fontSize=11.5, leading=15, spaceBefore=8, spaceAfter=4,
                        textColor=colors.HexColor("#1F3A5F"))
    cellb = ParagraphStyle("cb", parent=small, fontName=bold, textColor=colors.white)
    esc = lambda v: html.escape("" if v is None else str(v))

    class NumberedCanvas(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k)
            self._saved = []

        def showPage(self):
            self._saved.append(dict(self.__dict__))
            self._startPage()

        def save(self):
            total = len(self._saved)
            for state in self._saved:
                self.__dict__.update(state)
                self.setFont(regular, 7.5)
                self.setFillColor(colors.HexColor("#555555"))
                w, _h = self._pagesize
                self.drawString(15 * mm, 8 * mm, f"Prepared using {APP_NAME} {__version__} – {report.title}")
                self.drawRightString(w - 15 * mm, 8 * mm, f"Page {self._pageNumber} of {total}")
                super().showPage()
            super().save()

    doc = SimpleDocTemplate(str(path), pagesize=landscape(A4), leftMargin=15 * mm, rightMargin=15 * mm,
                            topMargin=14 * mm, bottomMargin=16 * mm, title=report.title, author=f"{APP_NAME}")
    story = [Paragraph(esc(report.title), h1), Spacer(1, 4)]
    meta = [("Reporting period", report.period), ("Source folder reference", report.source),
            ("Generated", report.generated_at), ("Generated by (Windows account)", current_user()),
            ("Application", f"{APP_NAME} {__version__} (local, offline processing)")]
    t = Table([[Paragraph(esc(k), ParagraphStyle("k", parent=base, fontName=bold)), Paragraph(esc(v), base)] for k, v in meta],
              colWidths=[60 * mm, 200 * mm])
    t.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("BOTTOMPADDING", (0, 0), (-1, -1), 1)]))
    story.append(t)
    if report.summary:
        story.append(Paragraph("Summary statistics", h2))
        st = Table([[Paragraph(esc(k), base), Paragraph(esc(v), ParagraphStyle("v", parent=base, fontName=bold))]
                    for k, v in report.summary], colWidths=[80 * mm, 180 * mm])
        st.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")),
                                ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EEF2F7"))]))
        story.append(st)
    if report.observations:
        story.append(Paragraph("Observations", h2))
        for o in report.observations[:300]:
            story.append(Paragraph("• " + esc(o), base))
    story.append(Paragraph("Detailed records", h2))
    max_rows = 3000
    rows = report.rows[:max_rows]
    if rows:
        avail = 267 * mm
        weights = []
        for i, c in enumerate(report.columns):
            sample = [len(str(r[i])) for r in rows[:200] if i < len(r)]
            weights.append(min(max([len(c)] + sample), 60) + 4)
        tot = sum(weights)
        widths = [avail * w / tot for w in weights]
        data = [[Paragraph(esc(c), cellb) for c in report.columns]]
        for r in rows:
            data.append([Paragraph(esc(v)[:600], small) for v in r])
        lt = LongTable(data, colWidths=widths, repeatRows=1)
        lt.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1F3A5F")),
                                ("GRID", (0, 0), (-1, -1), 0.25, colors.HexColor("#BBBBBB")),
                                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F4F6F9")]),
                                ("VALIGN", (0, 0), (-1, -1), "TOP")]))
        story.append(lt)
        if len(report.rows) > max_rows:
            story.append(Paragraph(f"Only the first {max_rows} of {len(report.rows)} rows are shown; use the Excel/CSV "
                                   "export for the complete list.", base))
    else:
        story.append(Paragraph("No records for the selected criteria.", base))
    story.append(Paragraph("Limitations", h2))
    for l in report.limitations:
        story.append(Paragraph("• " + esc(l), base))
    doc.build(story, canvasmaker=NumberedCanvas)
    return path


def to_html(report: ReportData, max_rows: int = 1500) -> str:
    e = lambda v: html.escape("" if v is None else str(v))
    out = [f"<h2 style='color:#1F3A5F'>{e(report.title)}</h2>",
           f"<p><b>Reporting period:</b> {e(report.period)}<br><b>Source:</b> {e(report.source)}<br>"
           f"<b>Generated:</b> {e(report.generated_at)} by {e(current_user())}<br>Prepared using {APP_NAME} {__version__}</p>"]
    if report.summary:
        out.append("<table border='1' cellspacing='0' cellpadding='3'>" + "".join(
            f"<tr><td>{e(k)}</td><td><b>{e(v)}</b></td></tr>" for k, v in report.summary) + "</table>")
    for o in report.observations[:100]:
        out.append(f"<p style='margin:0'>• {e(o)}</p>")
    out.append("<br><table border='1' cellspacing='0' cellpadding='2' style='font-size:7pt'><tr>" +
               "".join(f"<th bgcolor='#1F3A5F'><font color='white'>{e(c)}</font></th>" for c in report.columns) + "</tr>")
    for r in report.rows[:max_rows]:
        out.append("<tr>" + "".join(f"<td>{e(v)[:200]}</td>" for v in r) + "</tr>")
    out.append("</table><h3>Limitations</h3>" + "".join(f"<p style='margin:0'>• {e(l)}</p>" for l in report.limitations))
    return "".join(out)


def export_report(ctx, key: str, fmt: str, out_dir: str | Path | None = None, **filters) -> Path:
    report = build_report(ctx, key, **filters)
    out_dir = Path(out_dir or ctx.paths.reports)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / default_filename(report, fmt)
    writer = {"pdf": write_pdf, "xlsx": write_xlsx, "csv": write_csv}[fmt]
    out = writer(report, target)
    log_event(ctx.db, "report_exported", key, None, str(out), details=f"{fmt.upper()}, {len(report.rows)} rows")
    return out
