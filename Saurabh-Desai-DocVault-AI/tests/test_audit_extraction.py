"""Audit module, text extraction and metadata extraction."""
import json
import os

import pytest

from conftest import snapshot
from docvault.core import demo
from docvault.core.audit import AuditOptions, run_audit
from docvault.core.extract import OLE_MAGIC, extract_text
from docvault.core.metadata import (ClientMatcher, extract_metadata, fy_of_date, gstin_check_char, valid_gstin,
                                    valid_pan, valid_tan)


@pytest.fixture
def demo_repo(ctx):
    demo.seed_demo_master(ctx.db)
    return demo.generate_demo(ctx.paths, db=ctx.db)["root"]


def findings(ctx, sid):
    return {r[0]: r[1] for r in ctx.db.query(
        "SELECT finding_type, COUNT(*) FROM audit_findings WHERE session_id=? GROUP BY finding_type", (sid,))}


def test_audit_is_read_only(ctx, demo_repo):
    """T-AUD-01 Audit Mode does not create, modify, rename or delete any source file or folder."""
    from pathlib import Path
    before = snapshot(Path(demo_repo))
    run_audit(ctx, demo_repo, AuditOptions(full_text_index=True))
    assert snapshot(Path(demo_repo)) == before


def test_audit_findings_on_demo(ctx, demo_repo):
    """T-AUD-02 Audit identifies duplicates, empty/corrupt/protected/unsupported files, naming and period issues."""
    s = run_audit(ctx, demo_repo)
    assert s["status"] == "completed" and s["files"] == 35
    f = findings(ctx, s["session_id"])
    assert f["duplicate"] == 3
    for key in ("empty_file", "corrupt_file", "password_protected", "unsupported_format", "empty_folder",
                "inconsistent_naming", "conflicting_dates", "ambiguous_period", "missing_expected_document"):
        assert f.get(key, 0) >= 1, key
    stored = ctx.db.scalar("SELECT COUNT(*) FROM documents WHERE status='active'")
    assert stored == 35


def test_duplicate_detection_uses_content_not_names(ctx, tmp_path):
    """T-AUD-03 Same filename with different content is NOT a duplicate; different names with same content are."""
    s = tmp_path / "repo"
    (s / "x").mkdir(parents=True)
    (s / "y").mkdir()
    (s / "x" / "report.txt").write_text("content one for testing duplicates")
    (s / "y" / "report.txt").write_text("content two is different")
    (s / "y" / "other_name.txt").write_text("content one for testing duplicates")
    res = run_audit(ctx, s)
    dups = ctx.db.query("SELECT path FROM audit_findings WHERE session_id=? AND finding_type='duplicate'",
                        (res["session_id"],))
    assert len(dups) == 1
    assert ctx.db.scalar("SELECT COUNT(*) FROM duplicate_groups") == 1


def test_reaudit_detects_modification_and_missing(ctx, src):
    """T-AUD-04 Re-audit flags files modified since the baseline and files no longer present."""
    run_audit(ctx, src)
    (src / "a.txt").write_text("changed content", encoding="utf-8")
    (src / "sub" / "b.txt").unlink()
    s2 = run_audit(ctx, src)
    f = findings(ctx, s2["session_id"])
    assert f["modified_since_baseline"] == 1
    assert f["missing_since_last_audit"] == 1
    doc = ctx.db.one("SELECT id FROM documents WHERE filename='a.txt'")
    events = [r[0] for r in ctx.db.query("SELECT event FROM document_versions WHERE document_id=? ORDER BY id", (doc[0],))]
    assert events == ["baseline", "modified"]


def test_audit_cancellation(ctx, src):
    """T-AUD-05 An audit can be cancelled and is recorded as cancelled."""
    import threading
    ev = threading.Event()
    ev.set()
    res = run_audit(ctx, src, cancel=ev)
    assert res["status"] == "cancelled"


def test_text_extraction_formats(tmp_path):
    """T-EXT-01 Text is extracted from PDF, DOCX, XLSX, CSV and TXT."""
    paths = {
        "a.pdf": demo._pdf(["Statement of Account", "Closing balance 500"], "Bank"),
        "a.docx": demo._docx(["This Agreement is made and entered into"], "Agreement"),
        "a.xlsx": demo._xlsx([["Balance Sheet as at 31st March 2024"]], "FS"),
        "a.csv": b"Date,Narration\n01/04/2024,Opening balance",
        "a.txt": "Dear Sir — Unicode ✓ text".encode("utf-8"),
    }
    for name, data in paths.items():
        (tmp_path / name).write_bytes(data)
        r = extract_text(tmp_path / name)
        assert r.status == "ok", (name, r.message)
        assert len(r.text) > 5
    assert "Closing balance" in extract_text(tmp_path / "a.pdf").text
    assert "✓" in extract_text(tmp_path / "a.txt").text


def test_invalid_corrupt_and_protected_documents(tmp_path):
    """T-NEG-05 Corrupt, empty, unsupported and password-protected documents are reported, not crashed on."""
    (tmp_path / "bad.docx").write_bytes(b"not a zip")
    (tmp_path / "bad.pdf").write_bytes(b"%PDF-1.4 garbage")
    (tmp_path / "empty.pdf").write_bytes(b"")
    (tmp_path / "enc.xlsx").write_bytes(OLE_MAGIC + b"\x00" * 100)
    (tmp_path / "x.xyz").write_bytes(b"abc")
    (tmp_path / "p.pdf").write_bytes(demo._protected_pdf(["x"], "t"))
    assert extract_text(tmp_path / "bad.docx").status == "corrupt"
    assert extract_text(tmp_path / "bad.pdf").status in ("corrupt", "no_text")
    assert extract_text(tmp_path / "empty.pdf").status == "empty"
    assert extract_text(tmp_path / "enc.xlsx").status == "password_protected"
    assert extract_text(tmp_path / "x.xyz").status == "unsupported"
    assert extract_text(tmp_path / "p.pdf").status == "password_protected"


def test_locked_file_is_reported(ctx, src, monkeypatch):
    """T-NEG-06 A locked/permission-denied file is recorded as an exception and the audit continues."""
    import docvault.core.pipeline as pl
    real = pl.sha256_checked

    def fake(path, cancel=None):
        if os.path.basename(str(path)) == "a.txt":
            raise PermissionError(13, "locked")
        return real(path, cancel)
    monkeypatch.setattr(pl, "sha256_checked", fake)
    res = run_audit(ctx, src)
    f = findings(ctx, res["session_id"])
    assert f["unreadable_file"] == 1
    assert res["files"] == 4 and res["status"] == "completed"


def test_identifier_validation():
    """T-META-01 PAN/TAN/GSTIN format validation including the GSTIN check character."""
    assert valid_pan("ZZZCA0001Q") and not valid_pan("ZZZXA0001Q")
    assert valid_tan("ZZZP01234Z") and not valid_tan("ZZZP1234Z")
    g = "27ZZZCA0001Q1Z"
    assert valid_gstin(g + gstin_check_char(g))
    assert not valid_gstin(g + ("A" if gstin_check_char(g) != "A" else "B"))
    assert valid_gstin("27AAPFU0939F1ZV")  # widely published example GSTIN


def test_financial_year_rules():
    """T-META-02 FY derived from explicit text, AY, return period or date (Apr–Mar); ambiguity flagged."""
    import datetime as dt
    assert fy_of_date(dt.date(2024, 3, 31)) == "2023-24"
    assert fy_of_date(dt.date(2024, 4, 1)) == "2024-25"
    m = extract_metadata("Assessment Year 2024-25 Acknowledgement")
    assert m.assessment_year == "2024-25" and m.financial_year == "2023-24" and "AY" in m.fy_source
    m = extract_metadata("Form GSTR-3B Return Period: March 2024")
    assert m.financial_year == "2023-24"
    m = extract_metadata("Summary for Financial Year 2022-23 and Financial Year 2023-24")
    assert m.ambiguous_period and m.financial_year is None
    m = extract_metadata("Invoice No: A/1 Financial Year 2023-24 Invoice Date: 15/05/2024")
    assert m.conflicting_dates
    m = extract_metadata("Tax audit report. Financial Year 2023-24. Report dated 25/09/2024")
    assert not m.conflicting_dates


def test_client_matching_and_reference():
    """T-META-03 Client master matching by identifier and alias; references and notice sections extracted."""
    matcher = ClientMatcher([{"id": 1, "name": "Aarav Textiles Private Limited", "aliases": json.dumps(["Aarav Textiles"]),
                              "pan": "ZZZCA0001Q", "gstin": None, "tan": None},
                             {"id": 2, "name": "Meera Kulkarni", "aliases": "[]", "pan": "ZZZPK0002R"}])
    m = extract_metadata("Intimation u/s 143(1) PAN: ZZZPK0002R DIN: ITBA/AST/2024/100", matcher=matcher)
    assert m.client_id == 2 and m.notice_section == "143(1)" and m.reference_number
    m = extract_metadata("Supplier: aarav textiles. Invoice No: AT/2023-24/0147", matcher=matcher)
    assert m.client_id == 1 and m.invoice_number == "AT/2023-24/0147"
    m = extract_metadata("Unrelated text", matcher=matcher)
    assert m.client_id is None
