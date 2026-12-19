"""Scanning, exclusions, links/junctions, hashing and stability checks."""
import hashlib
import os
import subprocess
import threading
import time
from pathlib import Path

import pytest

from docvault.core.hashing import FileChangedDuringProcessing, is_file_stable, sha256_checked, sha256_file
from docvault.core.pathsafe import PathValidationError, validate_destination, validate_source_folder
from docvault.core.scanner import ScanOptions, scan_folder


def names(res):
    return sorted(f.name for f in res.files)


def test_recursive_scanning(src):
    """T-SCAN-01 Recursive scan finds files in all sub-folders."""
    assert names(scan_folder(src)) == ["a.txt", "b.txt", "c.csv", "dup_of_a.txt"]


def test_non_recursive_scanning(src):
    """T-SCAN-02 Include-subfolders off scans only the top level."""
    assert names(scan_folder(src, ScanOptions(recursive=False))) == ["a.txt"]


def test_hidden_and_temp_files_excluded(src):
    """T-SCAN-03 Hidden, dot and temporary/incomplete-download files are excluded by default."""
    (src / ".hidden.txt").write_text("x")
    hid = src / "attr_hidden.txt"
    hid.write_text("x")
    if os.name == "nt":
        import ctypes
        ctypes.windll.kernel32.SetFileAttributesW(str(hid), 0x2)
    for t in ("~$report.docx", "file.tmp", "movie.crdownload", "data.part"):
        (src / t).write_text("x")
    res = scan_folder(src)
    assert names(res) == ["a.txt", "b.txt", "c.csv", "dup_of_a.txt"]
    reasons = {Path(p).name: r for p, r in res.skipped}
    assert reasons["~$report.docx"] == "temporary_file"
    assert reasons[".hidden.txt"] == "hidden"
    with_hidden = scan_folder(src, ScanOptions(include_hidden=True))
    assert "attr_hidden.txt" in names(with_hidden)


def test_excluded_extensions_folders_paths(src):
    """T-SCAN-04 Excluded extensions, folder names and paths are honoured; extension filter works."""
    (src / "node_modules").mkdir()
    (src / "node_modules" / "x.txt").write_text("x")
    (src / "prog.exe").write_bytes(b"MZ")
    opts = ScanOptions(excluded_extensions={".exe"}, excluded_folder_names={"node_modules"},
                       excluded_paths=[src / "sub" / "deeper"])
    assert names(scan_folder(src, opts)) == ["a.txt", "b.txt", "dup_of_a.txt"]
    assert names(scan_folder(src, ScanOptions(include_extensions={".csv"}))) == ["c.csv"]


def test_junction_not_followed(src, tmp_path):
    """T-SCAN-05 Windows junctions are reported and never followed."""
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "secret.txt").write_text("outside root")
    j = src / "junction_to_outside"
    r = subprocess.run(["cmd", "/c", "mklink", "/J", str(j), str(outside)], capture_output=True, text=True)
    if r.returncode != 0:
        pytest.skip("Junction creation not permitted in this environment")
    res = scan_folder(src)
    assert "secret.txt" not in names(res)
    assert str(j) in res.links_skipped


def test_symlink_not_followed(src, tmp_path):
    """T-SCAN-06 Symbolic links are reported and never followed (skipped if OS denies symlink creation)."""
    target = tmp_path / "target_dir"
    target.mkdir()
    (target / "linked.txt").write_text("x")
    try:
        os.symlink(target, src / "symlink_dir", target_is_directory=True)
    except OSError:
        pytest.skip("Symbolic link creation requires Developer Mode or administrator rights")
    res = scan_folder(src)
    assert "linked.txt" not in names(res)
    assert any("symlink_dir" in p for p in res.links_skipped)


def test_empty_folder_detection(src):
    """T-SCAN-07 Empty folders are identified."""
    (src / "empty_one").mkdir()
    res = scan_folder(src)
    assert str(src / "empty_one") in res.empty_folders


def test_permission_denied_folder(monkeypatch, src):
    """T-NEG-01 A folder that raises PermissionError is recorded as an error and scanning continues."""
    real = os.scandir

    def fake(path):
        if str(path).endswith("deeper"):
            raise PermissionError(13, "Access is denied")
        return real(path)
    monkeypatch.setattr(os, "scandir", fake)
    res = scan_folder(src)
    assert any("deeper" in p and "Permission denied" in m for p, m in res.errors)
    assert "a.txt" in names(res)


def test_missing_folder_validation(tmp_path):
    """T-NEG-02 Missing folders and system folders are rejected with clear messages."""
    with pytest.raises(PathValidationError, match="does not exist"):
        validate_source_folder(tmp_path / "nope")
    with pytest.raises(PathValidationError, match="System"):
        validate_source_folder(os.environ.get("WINDIR", r"C:\Windows"))
    with pytest.raises(PathValidationError):
        validate_source_folder("relative\\path")


def test_destination_inside_source_rejected(src):
    """T-NEG-03 Destination inside source (recursive copy into itself) is rejected."""
    with pytest.raises(PathValidationError, match="inside the source"):
        validate_destination(src / "organised", [src])


def test_sha256(tmp_path):
    """T-HASH-01 SHA-256 matches hashlib for a known payload."""
    p = tmp_path / "x.bin"
    data = os.urandom(3 * 1024 * 1024 + 17)
    p.write_bytes(data)
    assert sha256_file(p) == hashlib.sha256(data).hexdigest()
    assert sha256_file(tmp_path.joinpath("x.bin")) == sha256_checked(p)


def test_modified_during_processing(monkeypatch, tmp_path):
    """T-NEG-04 A file changing while being hashed is detected."""
    p = tmp_path / "y.txt"
    p.write_text("abc")
    calls = iter([(3, 1), (4, 2)])
    monkeypatch.setattr("docvault.core.hashing.signature", lambda _p: next(calls))
    with pytest.raises(FileChangedDuringProcessing):
        sha256_checked(p)


def test_file_stability_check(tmp_path):
    """T-HASH-02 Stability check fails while a file is being written and passes once it is static."""
    p = tmp_path / "growing.txt"
    p.write_text("start")

    def writer():
        for _ in range(6):
            time.sleep(0.1)
            with open(p, "a") as f:
                f.write("more")
    t = threading.Thread(target=writer)
    t.start()
    assert is_file_stable(p, 0.4) is False
    t.join()
    assert is_file_stable(p, 0.2) is True
