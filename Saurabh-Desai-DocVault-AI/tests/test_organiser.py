"""Organisation: naming, hierarchy, preview, safe copy, verification, conflicts, move mode and undo."""
import hashlib
import os
from pathlib import Path

import pytest

from conftest import snapshot
from docvault.core import demo
from docvault.core.audit import run_audit
from docvault.core.organiser import (OrganisationError, approve_plan, build_plan, execute_plan, parse_hierarchy,
                                     sanitize_component, sanitize_filename, undo_plan, update_operation)
from docvault.core.pathsafe import PathValidationError


@pytest.fixture
def audited(ctx):
    demo.seed_demo_master(ctx.db)
    root = Path(demo.generate_demo(ctx.paths, db=ctx.db)["root"])
    run_audit(ctx, root)
    return root


def ops(ctx, pid, **where):
    sql = "SELECT * FROM organisation_operations WHERE plan_id=?"
    return ctx.db.query(sql, (pid,))


def test_filename_sanitisation():
    """T-ORG-01 Windows reserved characters, reserved device names and length limits are handled."""
    assert sanitize_component('A<B>:C"D/E\\F|G?H*') == "A_B__C_D_E_F_G_H_"
    assert sanitize_component("CON") == "_CON"
    assert sanitize_component("lpt1.txt") == "_lpt1.txt"
    assert sanitize_component("name. ") == "name"
    assert len(sanitize_component("x" * 500)) == 120
    assert sanitize_filename("NUL", ".pdf") == "_NUL.pdf"
    assert sanitize_filename("Sharma Traders__Invoice", ".pdf") == "Sharma-Traders_Invoice.pdf"


def test_folder_hierarchy_generation():
    """T-ORG-02 Hierarchy options Aâ€“C and custom D; unsupported custom fields rejected."""
    assert parse_hierarchy("A") == ["client", "financial_year", "category"]
    assert parse_hierarchy("B") == ["financial_year", "client", "category"]
    assert parse_hierarchy("C") == ["category", "client", "financial_year"]
    assert parse_hierarchy("D", "year / category") == ["year", "category"]
    with pytest.raises(OrganisationError):
        parse_hierarchy("D", "client/password")


def test_preview_changes_nothing_and_uses_placeholders(ctx, audited):
    """T-ORG-03 Preview writes no files; unknown metadata uses explicit placeholders (never invented)."""
    dest = ctx.paths.samples / "Out"
    before = snapshot(audited)
    pid = build_plan(ctx, dest, source=audited)
    assert not dest.exists()
    assert snapshot(audited) == before
    rows = ops(ctx, pid)
    misc = [r for r in rows if "misc document" in r["source_path"]][0]
    assert "UNKNOWN_CLIENT" in misc["proposed_path"] and "REVIEW_REQUIRED" in misc["proposed_path"]
    with pytest.raises(OrganisationError):
        execute_plan(ctx, pid)  # not approved


def test_safe_copy_with_hash_verification(ctx, audited):
    """T-ORG-04 Copy Mode preserves originals and verifies every destination hash."""
    dest = ctx.paths.samples / "Out"
    before = snapshot(audited)
    pid = build_plan(ctx, dest, source=audited)
    approve_plan(ctx, pid)
    res = execute_plan(ctx, pid)
    assert res["failed"] == 0 and res["completed"] > 25
    assert snapshot(audited) == before  # originals untouched
    for op in ctx.db.query("SELECT * FROM organisation_operations WHERE plan_id=? AND status='completed'", (pid,)):
        data = Path(op["final_path"]).read_bytes()
        assert hashlib.sha256(data).hexdigest() == op["dest_hash"] == op["source_hash"]
    assert not list(dest.rglob("*.dvtmp-*"))


def test_duplicate_policies(ctx, audited):
    """T-ORG-05 Duplicates are left/excluded/sent to review folder â€“ never deleted."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited, duplicate_policy="review_folder")
    approve_plan(ctx, pid)
    execute_plan(ctx, pid)
    assert len(list((dest / "_Duplicate_Review").rglob("*.*"))) == 3
    assert (audited / "Downloads" / "ITR copy.pdf").exists()


def test_conflict_handling_never_overwrites(ctx, audited):
    """T-ORG-06 An existing different file at the destination is never overwritten; identical file is skipped."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited)
    first = [r for r in ops(ctx, pid) if r["status"] == "proposed"][:2]
    p0, p1 = Path(first[0]["proposed_path"]), Path(first[1]["proposed_path"])
    p0.parent.mkdir(parents=True, exist_ok=True)
    p0.write_bytes(b"pre-existing unrelated file")
    p1.parent.mkdir(parents=True, exist_ok=True)
    p1.write_bytes(Path(first[1]["source_path"]).read_bytes())
    pid2 = build_plan(ctx, dest, source=audited)
    rows = {r["source_path"]: r for r in ops(ctx, pid2)}
    r0, r1 = rows[first[0]["source_path"]], rows[first[1]["source_path"]]
    assert r0["proposed_path"] != str(p0) and "avoid overwriting" in r0["note"]
    assert r1["status"] == "skipped" and "identical" in r1["note"]
    approve_plan(ctx, pid2)
    execute_plan(ctx, pid2)
    assert p0.read_bytes() == b"pre-existing unrelated file"


def test_manual_correction_of_preview(ctx, audited):
    """T-ORG-07 Manual corrections are sanitised, kept inside the destination and checked for conflicts."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited)
    rows = [r for r in ops(ctx, pid) if r["status"] == "proposed"]
    update_operation(ctx, rows[0]["id"], "Manual/Corrected:Name?.pdf")
    got = ctx.db.scalar("SELECT proposed_path FROM organisation_operations WHERE id=?", (rows[0]["id"],))
    assert got == str(dest / "Manual" / "Corrected_Name.pdf")
    with pytest.raises(PathValidationError):
        update_operation(ctx, rows[1]["id"], str(Path(audited) / "escape.pdf"))
    with pytest.raises(PathValidationError):
        update_operation(ctx, rows[1]["id"], "Manual/Corrected:Name?.pdf")
    update_operation(ctx, rows[1]["id"], include=False)
    approve_plan(ctx, pid)
    execute_plan(ctx, pid)
    assert ctx.db.scalar("SELECT status FROM organisation_operations WHERE id=?", (rows[1]["id"],)) == "proposed"
    assert (dest / "Manual" / "Corrected_Name.pdf").exists()


def test_undo_and_undo_conflict(ctx, audited):
    """T-ORG-08 Undo removes only verified, unmodified copies; a modified copy stops undo for human review."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited)
    approve_plan(ctx, pid)
    execute_plan(ctx, pid)
    done = ctx.db.query("SELECT * FROM organisation_operations WHERE plan_id=? AND status='completed' ORDER BY id", (pid,))
    victim = Path(done[0]["final_path"])
    unrelated = dest / "unrelated_user_file.txt"
    unrelated.write_text("keep me")
    victim.write_bytes(victim.read_bytes() + b"edited")
    res = undo_plan(ctx, pid)
    assert res["conflict"] and victim.exists()
    assert ctx.db.scalar("SELECT status FROM organisation_plans WHERE id=?", (pid,)) == "undo_conflict"
    victim.unlink()  # reviewer resolves the conflict manually
    res = undo_plan(ctx, pid)
    assert res["conflict"] is None
    assert unrelated.exists()
    assert [p for p in dest.rglob("*") if p.is_file()] == [unrelated]
    assert (audited / "Aarav" / "GST" / "GSTR3B_Mar2024.pdf").exists()


def test_move_mode_requires_confirmation_and_verification(ctx, tmp_path):
    """T-ORG-09 Move Mode needs explicit confirmation, removes the source only after verification, and undo restores it."""
    s = tmp_path / "msrc"
    s.mkdir()
    (s / "Form GSTR-3B.txt").write_text("Form GSTR-3B Return Period: March 2024 outward taxable supplies")
    run_audit(ctx, s)
    dest = tmp_path / "mdest"
    pid = build_plan(ctx, dest, source=s, mode="move")
    with pytest.raises(OrganisationError):
        approve_plan(ctx, pid)
    approve_plan(ctx, pid, mode_confirmed="move")
    res = execute_plan(ctx, pid)
    assert res["completed"] == 1 and not (s / "Form GSTR-3B.txt").exists()
    final = Path(ctx.db.scalar("SELECT final_path FROM organisation_operations WHERE plan_id=?", (pid,)))
    assert final.exists()
    undo_plan(ctx, pid)
    assert (s / "Form GSTR-3B.txt").exists() and not final.exists()


def test_locked_source_and_changed_source(ctx, audited, monkeypatch):
    """T-NEG-07 Locked files fail gracefully; a source changed after planning is not copied."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited)
    approve_plan(ctx, pid)
    target = audited / "Aarav" / "GST" / "GSTR3B_Mar2024.pdf"
    target.write_bytes(target.read_bytes() + b"%changed")
    import docvault.core.organiser as org
    real = org._copy_verified

    def locked(src, final, sha, cancel=None):
        if "Form16_FY" in str(src):
            raise PermissionError(13, "locked")
        return real(src, final, sha, cancel)
    monkeypatch.setattr(org, "_copy_verified", locked)
    res = execute_plan(ctx, pid)
    errs = {Path(r["source_path"]).name: r["error"] for r in ctx.db.query(
        "SELECT source_path, error FROM organisation_operations WHERE plan_id=? AND status='failed'", (pid,))}
    assert "changed since the plan" in errs["GSTR3B_Mar2024.pdf"]
    assert "locked" in errs["Form16_FY2023-24.pdf"]
    assert res["failed"] == 2
    assert ctx.db.scalar("SELECT status FROM organisation_plans WHERE id=?", (pid,)) == "partially_executed"


def test_destination_conflict_at_execution(ctx, audited):
    """T-NEG-08 A destination file appearing after preview is not overwritten (unique name used at execution)."""
    dest = ctx.paths.samples / "Out"
    pid = build_plan(ctx, dest, source=audited)
    approve_plan(ctx, pid)
    op = [r for r in ops(ctx, pid) if r["status"] == "proposed"][0]
    p = Path(op["proposed_path"])
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(b"appeared later")
    execute_plan(ctx, pid)
    row = ctx.db.one("SELECT * FROM organisation_operations WHERE id=?", (op["id"],))
    assert row["status"] == "completed" and row["final_path"] != str(p)
    assert p.read_bytes() == b"appeared later"
