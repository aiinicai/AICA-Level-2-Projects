"""Continuous monitoring with real Watchdog events, debouncing, stability, exclusions and reconciliation."""
import time
from pathlib import Path

import pytest

from docvault.core.monitor import MonitorService, register_folder


def wait_for(pred, timeout=20.0, step=0.2):
    end = time.time() + timeout
    while time.time() < end:
        if pred():
            return True
        time.sleep(step)
    return False


def events(ctx, kind=None):
    if kind:
        return ctx.db.query("SELECT * FROM monitoring_events WHERE event_type=? ORDER BY id", (kind,))
    return ctx.db.query("SELECT * FROM monitoring_events ORDER BY id")


@pytest.fixture
def mon(ctx, src):
    ctx.settings.set("debounce_seconds", 0.5, log=False)
    ctx.settings.set("stability_seconds", 0.3, log=False)
    ctx.settings.set("health_check_seconds", 1, log=False)
    fid = register_folder(ctx, str(src), "Test folder")
    m = MonitorService(ctx)
    ctx.monitor = m
    m.start()
    assert wait_for(lambda: events(ctx, "baseline_established")), "baseline not established"
    yield m, fid
    m.stop()


def test_baseline_and_new_file_detection(ctx, src, mon):
    """T-MON-01 Baseline is established at start; a new file is detected, hashed, classified and registered."""
    assert ctx.db.scalar("SELECT COUNT(*) FROM documents WHERE status='active'") == 4
    (src / "new_invoice.txt").write_text("TAX INVOICE Invoice No: X/1 Invoice Date: 01/05/2024 HSN 1234")
    assert wait_for(lambda: events(ctx, "new_file"))
    doc = ctx.db.one("SELECT * FROM documents WHERE filename='new_invoice.txt'")
    assert doc["sha256"] and doc["category"] == "Tax invoice"


def test_modification_detected_with_previous_hash(ctx, src, mon):
    """T-MON-02 Modification preserves the previous hash, adds a version and raises an alert."""
    old = ctx.db.scalar("SELECT sha256 FROM documents WHERE filename='a.txt'")
    (src / "a.txt").write_text("Statement of Account changed content", encoding="utf-8")
    assert wait_for(lambda: events(ctx, "modified"))
    ev = events(ctx, "modified")[0]
    assert ev["previous_sha256"] == old and ev["sha256"] != old and ev["is_alert"] == 1
    assert ctx.db.scalar("SELECT COUNT(*) FROM document_versions v JOIN documents d ON d.id=v.document_id "
                         "WHERE d.filename='a.txt' AND v.event='modified'") == 1


def test_event_deduplication(ctx, src, mon):
    """T-MON-03 Rapid consecutive writes to one file produce a single modification event (debounce/coalesce)."""
    p = src / "sub" / "b.txt"
    for i in range(8):
        p.write_text(f"Dear Sir revision {i}", encoding="utf-8")
        time.sleep(0.05)
    assert wait_for(lambda: events(ctx, "modified"))
    time.sleep(2.0)
    assert len(events(ctx, "modified")) == 1


def test_rename_and_delete(ctx, src, mon):
    """T-MON-04 Rename preserves document identity; deletion is recorded without being labelled unauthorised."""
    doc_id = ctx.db.scalar("SELECT id FROM documents WHERE filename='b.txt'")
    (src / "sub" / "b.txt").rename(src / "sub" / "b_renamed.txt")
    assert wait_for(lambda: events(ctx, "renamed") or events(ctx, "moved"))
    assert ctx.db.scalar("SELECT filename FROM documents WHERE id=?", (doc_id,)) == "b_renamed.txt"
    (src / "sub" / "deeper" / "c.csv").unlink()
    assert wait_for(lambda: events(ctx, "deleted"))
    ev = events(ctx, "deleted")[0]
    assert "Not classified as unauthorised" in ev["details"]
    assert ctx.db.scalar("SELECT status FROM documents WHERE filename='c.csv'") == "deleted"


def test_duplicate_addition_and_exclusions(ctx, src, mon, tmp_path):
    """T-MON-05 Duplicate additions are alerted; temp files and destination folders are excluded (no loops)."""
    (src / "copy_of_a.txt").write_bytes((src / "a.txt").read_bytes())
    assert wait_for(lambda: events(ctx, "duplicate_added"))
    (src / "~$lock.docx").write_text("temp")
    (src / "download.crdownload").write_text("partial")
    dest = src.parent / "dest_outside"
    ctx.db.execute("UPDATE registered_folders SET destination=?", (str(src / "Organised"),))
    (src / "Organised").mkdir()
    (src / "Organised" / "should_ignore.txt").write_text("Organised output")
    time.sleep(3)
    paths = [e["path"] or "" for e in events(ctx)]
    assert not any("~$lock" in p or "crdownload" in p or "should_ignore" in p for p in paths)


def test_reconciliation_detects_offline_changes(ctx, src):
    """T-MON-06 Changes made while monitoring was stopped are found by start-up reconciliation."""
    ctx.settings.set("debounce_seconds", 0.5, log=False)
    register_folder(ctx, str(src), "Offline test")
    m = MonitorService(ctx)
    m.start()
    assert wait_for(lambda: events(ctx, "baseline_established"))
    m.stop()
    (src / "a.txt").write_text("offline modification")
    (src / "sub" / "b.txt").unlink()
    (src / "offline_new.txt").write_text("Dear Sir, new letter. Yours faithfully")
    m2 = MonitorService(ctx)
    m2.start()
    try:
        assert wait_for(lambda: len(events(ctx, "reconciliation")) >= 2)
        kinds = {e["event_type"] for e in events(ctx)}
        assert {"modified", "deleted", "new_file"} <= kinds
    finally:
        m2.stop()


def test_pause_resume_and_unavailable_folder(ctx, tmp_path):
    """T-MON-07 Pause/resume works; an unavailable folder is recorded as disconnected and reconnects."""
    ctx.settings.set("health_check_seconds", 1, log=False)
    folder = tmp_path / "removable"
    folder.mkdir()
    (folder / "f.txt").write_text("Dear Sir letter")
    fid = register_folder(ctx, str(folder), "Removable")
    m = MonitorService(ctx)
    m.start()
    try:
        assert wait_for(lambda: events(ctx, "baseline_established"))
        m.pause()
        assert m.status()["state"] == "paused"
        m.resume()
        assert m.status()["state"] == "running"
        # Simulate a disconnected drive: the registered location stops resolving, then returns.
        ctx.db.execute("UPDATE registered_folders SET path=? WHERE id=?", (str(tmp_path / "X_drive_gone"), fid))
        assert wait_for(lambda: events(ctx, "folder_unavailable"))
        assert ctx.db.scalar("SELECT status FROM registered_folders WHERE id=?", (fid,)) == "disconnected"
        ctx.db.execute("UPDATE registered_folders SET path=? WHERE id=?", (str(folder), fid))
        assert wait_for(lambda: events(ctx, "folder_available"))
    finally:
        m.stop()
