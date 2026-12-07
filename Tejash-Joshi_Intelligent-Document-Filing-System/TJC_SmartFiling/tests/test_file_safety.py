"""File movement, crash recovery at every stage, and undo."""
import pytest

from core.file_mover import FileMover, SimulatedCrash
from core.recovery_engine import RecoveryEngine
from utils.security_utils import sha256_file


def _setup(env, name="src.pdf", data=b"%PDF-1.4 test document body"):
    src = env["dl"] / name
    src.write_bytes(data)
    dest = env["clients"] / "ABC" / "2026-27"
    dest.mkdir(parents=True)
    return src, dest


@pytest.mark.parametrize("force_copy", [False, True])
def test_move_and_integrity(env, force_copy):
    src, dest = _setup(env)
    h = sha256_file(src)
    r = FileMover(env["db"]).move(src, dest, "new.pdf", env["clients"], "B1", force_copy=force_copy)
    assert r.ok and not src.exists() and sha256_file(r.dest) == h
    assert env["db"].one("SELECT state FROM journal WHERE id=?", (r.journal_id,))["state"] == "COMPLETED"
    assert not list(dest.glob(".tjc_partial_*"))


def test_refuses_outside_root(env):
    src, dest = _setup(env)
    r = FileMover(env["db"]).move(src, env["tmp"], "x.pdf", env["clients"])
    assert not r.ok and r.error_code == "E013" and src.exists()


def test_traversal_in_name_is_blocked(env):
    src, dest = _setup(env)
    r = FileMover(env["db"]).move(src, dest / ".." / ".." / "..", "x.pdf", env["clients"])
    assert not r.ok and src.exists()


@pytest.mark.parametrize("force_copy", [False, True])
@pytest.mark.parametrize("stage", ["planned", "copied", "claimed", "completed"])
def test_crash_recovery_each_stage(env, stage, force_copy):
    if stage == "copied" and not force_copy:
        pytest.skip("same-volume moves have no copy stage")
    src, dest = _setup(env)
    h = sha256_file(src)

    def fault(s):
        if s == stage:
            raise SimulatedCrash(s)
    with pytest.raises(SimulatedCrash):
        FileMover(env["db"], fault).move(src, dest, "new.pdf", env["clients"], "B1", force_copy=force_copy)
    rep = RecoveryEngine(env["db"]).recover()
    files = [p for p in list(env["dl"].iterdir()) + list(dest.iterdir()) if p.is_file()]
    real = [p for p in files if not p.name.startswith(".tjc_")]
    # exactly one intact copy is in use, no temp files lying around, journal resolved
    assert len(real) == 1 and sha256_file(real[0]) == h, files
    assert not [p for p in files if p.name.startswith(".tjc_")]
    assert not RecoveryEngine(env["db"]).pending()
    # nothing was deleted: anything set aside is in a TJC KEPT FILES folder
    for kept in list(env["dl"].glob("TJC KEPT FILES/*")) + list(dest.glob("TJC KEPT FILES/*")):
        assert kept.is_file()


def test_nothing_is_deleted_on_a_copy_move(env):
    src, dest = _setup(env)
    h = sha256_file(src)
    r = FileMover(env["db"]).move(src, dest, "new.pdf", env["clients"], "B1", force_copy=True)
    assert r.ok and not src.exists()
    kept = src.parent / "TJC KEPT FILES" / src.name
    assert kept.exists() and sha256_file(kept) == h      # the original is kept aside, not deleted


def test_undo_restores_original(env):
    src, dest = _setup(env, "123.pdf")
    r = FileMover(env["db"]).move(src, dest, "Purchase.pdf", env["clients"], "B1")
    u = RecoveryEngine(env["db"]).undo(r.journal_id)
    assert u.ok and src.exists() and not r.dest.exists()
    assert not RecoveryEngine(env["db"]).undo(r.journal_id).ok  # cannot undo twice


def test_undo_refused_when_modified(env):
    src, dest = _setup(env)
    r = FileMover(env["db"]).move(src, dest, "a.pdf", env["clients"], "B1")
    r.dest.write_bytes(b"changed by someone")
    u = RecoveryEngine(env["db"]).undo(r.journal_id)
    assert not u.ok and "modified" in u.reason and r.dest.exists()


def test_undo_never_overwrites_original_location(env):
    src, dest = _setup(env, "123.pdf")
    r = FileMover(env["db"]).move(src, dest, "a.pdf", env["clients"], "B1")
    src.write_bytes(b"a new file with the same old name")
    u = RecoveryEngine(env["db"]).undo(r.journal_id)
    assert u.ok and src.read_bytes() == b"a new file with the same old name"
    assert u.restored_to.endswith("123_restored.pdf")


def test_undo_when_destination_deleted(env):
    src, dest = _setup(env)
    r = FileMover(env["db"]).move(src, dest, "a.pdf", env["clients"], "B1")
    r.dest.unlink()
    assert not RecoveryEngine(env["db"]).undo(r.journal_id).ok


def test_locked_source(env):
    import os
    src, dest = _setup(env)
    os.chmod(src, 0o444)
    try:
        r = FileMover(env["db"]).move(src, dest, "a.pdf", env["clients"])
        assert not r.ok and r.error_code == "E010" and src.exists()
    finally:
        os.chmod(src, 0o666)


def test_backup_and_restore(env, tmp_path):
    db = env["db"]
    db.set_setting("x", 1)
    b = db.backup(tmp_path / "bk")
    db.set_setting("x", 2)
    db.restore(b)
    assert db.get_setting("x") == 1
