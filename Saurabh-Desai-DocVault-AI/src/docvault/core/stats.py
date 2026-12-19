"""Dashboard statistics derived exclusively from stored database records."""
from __future__ import annotations

from pathlib import Path


def dashboard_stats(db) -> dict:
    q = db.scalar
    s = {
        "documents": q("SELECT COUNT(*) FROM documents WHERE status='active'", default=0),
        "storage": q("SELECT SUM(size) FROM documents WHERE status='active'", default=0),
        "folders_registered": q("SELECT COUNT(*) FROM registered_folders", default=0),
        "folders_monitored": q("SELECT COUNT(*) FROM registered_folders WHERE status='monitoring'", default=0),
        "duplicates": q("SELECT SUM(file_count-1) FROM duplicate_groups", default=0),
        "duplicate_groups": q("SELECT COUNT(*) FROM duplicate_groups", default=0),
        "classified": q("SELECT COUNT(*) FROM documents WHERE status='active' AND category<>'Unclassified'", default=0),
        "unclassified": q("SELECT COUNT(*) FROM documents WHERE status='active' AND category='Unclassified'", default=0),
        "pending_review": q("SELECT COUNT(*) FROM documents WHERE status='active' AND review_status='pending'", default=0)
        + q("SELECT COUNT(*) FROM audit_findings WHERE status='open' AND severity IN ('review','exception')", default=0),
        "organised": q("SELECT COUNT(DISTINCT document_id) FROM organisation_operations WHERE status='completed'", default=0),
        "integrity_alerts": q("SELECT COUNT(*) FROM monitoring_events WHERE is_alert=1 AND acknowledged=0", default=0),
        "open_exceptions": q("SELECT COUNT(*) FROM exceptions WHERE status='open'", default=0),
        "last_backup": q("SELECT MAX(created_at) FROM backup_history WHERE status IN ('created','verified') "
                         "AND kind<>'pre_restore'", default=None),
    }
    return s


def category_counts(db) -> list[tuple[str, int]]:
    return [(r[0], r[1]) for r in db.query(
        "SELECT category, COUNT(*) FROM documents WHERE status='active' GROUP BY category ORDER BY COUNT(*) DESC")]


def folder_storage(db, limit: int = 8) -> list[tuple[str, int]]:
    agg: dict[str, int] = {}
    for r in db.query("SELECT root_folder, relative_path, size FROM documents WHERE status='active'"):
        rel = Path(r["relative_path"] or "")
        top = rel.parts[0] if len(rel.parts) > 1 else "(root)"
        key = f"{Path(r['root_folder'] or '').name}/{top}"
        agg[key] = agg.get(key, 0) + (r["size"] or 0)
    return sorted(agg.items(), key=lambda kv: kv[1], reverse=True)[:limit]


def exception_status(db) -> list[tuple[str, int]]:
    rows = db.query("SELECT severity, status, COUNT(*) n FROM audit_findings GROUP BY severity, status")
    out: dict[str, int] = {}
    for r in rows:
        if r["status"] != "open":
            out["Resolved / acknowledged"] = out.get("Resolved / acknowledged", 0) + r["n"]
        else:
            label = {"exception": "Open exceptions", "review": "Open review items", "info": "Informational"}[r["severity"]]
            out[label] = out.get(label, 0) + r["n"]
    alerts = db.scalar("SELECT COUNT(*) FROM monitoring_events WHERE is_alert=1 AND acknowledged=0", default=0)
    if alerts:
        out["Unacknowledged alerts"] = alerts
    return list(out.items())
