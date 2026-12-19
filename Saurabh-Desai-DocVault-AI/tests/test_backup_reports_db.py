"""Backup/restore, report exports, formula-injection protection, database controls, offline operation, demo."""
import csv
import io
import socket
import sqlite3
import zipfile
from pathlib import Path

import pytest

from docvault.core import backup, demo, reports
from docvault.core.audit import run_audit
from docvault.core.audit_log import log_event, verify_chain
from docvault.core.db import SCHEMA_VERSION, Database
from docvault.core.stats import dashboard_stats
from docvault.util import safe_cell

PWD = "Correct-Horse-42"


def test_backup_create_and_verify(ctx, src):
    """T-BAK-01 Encrypted backup is created (never overwriting) and verifies structure, hashes and DB integrity."""
    run_audit(ctx, src)
    b1 = backup.create_backup(ctx, ctx.paths.backups, PWD)
    b2 = backup.create_backup(ctx, ctx.paths.backups, PWD)
    assert b1["path"] != b2["path"]
    raw = Path(b1["path"]).read_bytes()
    assert raw.startswith(b"DVBAK1") and b"SQLite format" not in raw
    rep = backup.verify_backup(b1["path"], PWD)
    assert rep["ok"] and any("integrity_check: ok" in c for c in rep["checks"])
    assert rep["manifest"]["includes_source_documents"] is False


def test_invalid_backup_password_and_tampering(ctx):
    """T-BAK-02 Wrong password and tampered archives are rejected (authenticated encryption)."""
    b = backup.create_backup(ctx, ctx.paths.backups, PWD)
    with pytest.raises(backup.BackupError, match="Incorrect password"):
        backup.verify_backup(b["path"], "wrong-password")
    data = bytearray(Path(b["path"]).read_bytes())
    data[-40] ^= 0xFF
    tampered = Path(b["path"]).with_name("tampered.dvbak")
    tampered.write_bytes(bytes(data))
    with pytest.raises(backup.BackupError):
        backup.verify_backup(tampered, PWD)
    with pytest.raises(backup.BackupError):
        backup.create_backup(ctx, ctx.paths.backups, "", encrypt=True)


def test_unsafe_archive_rejected(ctx, tmp_path):
    """T-BAK-03 Archives containing unexpected/unsafe paths are refused before restore."""
    p = tmp_path / "evil.zip"
    with zipfile.ZipFile(p, "w") as z:
        z.writestr("manifest.json", "{}")
        z.writestr("../../evil.txt", "x")
    with pytest.raises(backup.BackupError, match="unsafe"):
        backup.verify_backup(p, None)


def test_restore_behaviour(ctx, src):
    """T-BAK-04 Restore returns the database to the backup state, after creating a pre-restore recovery backup."""
    run_audit(ctx, src)
    n_before = ctx.db.scalar("SELECT COUNT(*) FROM documents")
    b = backup.create_backup(ctx, ctx.paths.backups, PWD)
    (src / "extra.txt").write_text("a new file after the backup")
    run_audit(ctx, src)
    assert ctx.db.scalar("SELECT COUNT(*) FROM documents") == n_before + 1
    res = backup.restore_backup(ctx, b["path"], PWD)
    assert Path(res["pre_restore_backup"]).exists()
    assert ctx.db.scalar("SELECT COUNT(*) FROM documents") == n_before
    assert ctx.classifier.available
    assert ctx.db.scalar("SELECT COUNT(*) FROM activity_log WHERE event_type='restore_completed'") == 1
    assert verify_chain(ctx.db)["ok"]


def test_backup_reminder_logic(ctx):
    """T-BAK-05 Backup reminder: overdue when never backed up and data changed; not overdue right after backup."""
    log_event(ctx.db, "test_change", "x")
    assert backup.backup_due(ctx)["overdue"] is True
    backup.create_backup(ctx, ctx.paths.backups, PWD)
    info = backup.backup_due(ctx)
    assert info["overdue"] is False and info["changed"] is False


def test_all_reports_export(ctx, src):
    """T-REP-01 Every report exports to PDF, Excel and CSV; PDF has page numbering and limitations."""
    run_audit(ctx, src)
    from pypdf import PdfReader
    for key in reports.REPORT_TYPES:
        for fmt in ("pdf", "xlsx", "csv"):
            out = reports.export_report(ctx, key, fmt, ctx.paths.reports)
            assert out.exists() and out.stat().st_size > 0
    pdf = sorted(ctx.paths.reports.glob("DocVault_audit_summary_*.pdf"))[0]
    text = "".join(p.extract_text() for p in PdfReader(str(pdf)).pages)
    assert "Page 1 of" in text and "Limitations" in text and "Prepared using DocVault AI" in text


def test_formula_injection_protection(ctx, tmp_path):
    """T-REP-02 Untrusted file names starting with = + - @ are neutralised in CSV and Excel exports."""
    s = tmp_path / "inj"
    s.mkdir()
    for n in ("=HYPERLINK(1).txt", "+cmd.txt", "-2+3.txt", "@SUM(A1).txt"):
        (s / n).write_text("Dear Sir test content letter")
    run_audit(ctx, s)
    assert safe_cell("=1+1") == "'=1+1" and safe_cell("normal") == "normal" and safe_cell(-5) == -5
    c = reports.export_report(ctx, "document_register", "csv", tmp_path)
    rows = list(csv.reader(io.StringIO(c.read_text(encoding="utf-8-sig"))))
    names = [r[1] for r in rows[1:]]
    assert all(n.startswith("'") for n in names)
    import openpyxl
    x = reports.export_report(ctx, "document_register", "xlsx", tmp_path)
    ws = openpyxl.load_workbook(x)["Details"]
    vals = [ws.cell(row=i, column=2).value for i in range(2, ws.max_row + 1)]
    assert all(v.startswith("'") for v in vals)
    assert ws.auto_filter.ref


def test_database_persistence_and_migrations(ctx):
    """T-DB-01 Schema is versioned, migration is idempotent, foreign keys are enforced and data persists."""
    assert ctx.db.schema_version() == SCHEMA_VERSION
    ctx.settings.set("max_file_size_mb", 55)
    path = ctx.db.path
    ctx.db.close_all()
    db2 = Database(path)
    assert db2.schema_version() == SCHEMA_VERSION
    assert db2.scalar("SELECT value FROM app_settings WHERE key='max_file_size_mb'") == "55"
    assert db2.scalar("PRAGMA foreign_keys") == 1
    with pytest.raises(sqlite3.IntegrityError):
        db2.execute("INSERT INTO document_versions(document_id, event, detected_at) VALUES ('missing-doc','x','now')")
    db2.close_all()


def test_activity_log_append_only_and_tamper_evident(ctx):
    """T-DB-02 Activity log rejects UPDATE/DELETE; direct tampering is detected by hash-chain verification."""
    log_event(ctx.db, "test_event", "ref", "old", "new")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        ctx.db.execute("UPDATE activity_log SET result='x'")
    with pytest.raises(sqlite3.DatabaseError, match="append-only"):
        ctx.db.execute("DELETE FROM activity_log")
    assert verify_chain(ctx.db)["ok"]
    ctx.db.execute("DROP TRIGGER trg_activity_no_update")
    ctx.db.execute("UPDATE activity_log SET new_value='forged' WHERE event_type='test_event'")
    assert verify_chain(ctx.db)["ok"] is False


def test_identifiers_masked_in_logs(ctx):
    """T-SEC-01 PAN/GSTIN values are masked in activity log details."""
    log_event(ctx.db, "x", "ref", None, None, details="PAN ZZZPK0002R GSTIN 27ZZZCA0001Q1ZE")
    d = ctx.db.scalar("SELECT details FROM activity_log WHERE event_type='x'")
    assert "ZZZPK0002R" not in d and "ZZ******2R" in d


def test_no_network_required(ctx, monkeypatch):
    """T-SEC-02 Demo generation, audit, classification, organisation, reports and backup work with networking disabled."""
    def blocked(*a, **k):
        raise AssertionError("Network access attempted")
    monkeypatch.setattr(socket.socket, "connect", blocked)
    monkeypatch.setattr(socket, "create_connection", blocked)
    from docvault.core.organiser import approve_plan, build_plan, execute_plan
    demo.seed_demo_master(ctx.db)
    root = demo.generate_demo(ctx.paths)["root"]
    run_audit(ctx, root)
    pid = build_plan(ctx, ctx.paths.samples / "Out", source=root)
    approve_plan(ctx, pid)
    execute_plan(ctx, pid)
    reports.export_report(ctx, "audit_summary", "pdf")
    backup.create_backup(ctx, ctx.paths.backups, PWD)
    ctx.classifier.train_candidate()


def test_source_has_no_network_or_cloud_ai_clients():
    """T-SEC-03 Application source imports no HTTP client or cloud AI SDK."""
    src = Path(__file__).resolve().parents[1] / "src"
    banned = ("import requests", "import urllib.request", "http.client", "openai", "anthropic", "google.generativeai",
              "firebase", "supabase", "httpx", "aiohttp")
    for py in src.rglob("*.py"):
        text = py.read_text(encoding="utf-8")
        for b in banned:
            assert b not in text, f"{b} found in {py}"


def test_dashboard_reflects_stored_records(ctx, src):
    """T-DASH-01 Dashboard statistics equal direct database counts."""
    run_audit(ctx, src)
    s = dashboard_stats(ctx.db)
    assert s["documents"] == 4
    assert s["duplicates"] == 1
    assert s["storage"] == sum(p.stat().st_size for p in src.rglob("*") if p.is_file())
    assert s["classified"] + s["unclassified"] == 4


def test_demo_generation_and_sandbox(ctx, tmp_path):
    """T-DEMO-01 Demo data is watermarked, sandboxed, and reset/simulation refuse non-sample folders."""
    res = demo.generate_demo(ctx.paths)
    root = Path(res["root"])
    assert res["files"] == 35
    from docvault.core.extract import extract_text
    assert "SAMPLE" in extract_text(root / "Aarav" / "GST" / "GSTR3B_Mar2024.pdf").text
    actions = demo.simulate_changes(ctx.paths)
    assert len(actions) == 3
    outsider = tmp_path / "real_folder"
    outsider.mkdir()
    (outsider / "keep.txt").write_text("real data")
    with pytest.raises(RuntimeError):
        demo.simulate_changes(ctx.paths, outsider)
    with pytest.raises(RuntimeError):
        demo.generate_demo(ctx.paths, outsider)
    demo.reset_demo(ctx.paths)
    assert (outsider / "keep.txt").exists()
    assert not list(root.rglob("New_TaxInvoice_*"))
