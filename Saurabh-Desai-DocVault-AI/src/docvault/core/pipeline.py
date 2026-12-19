"""Per-document processing pipeline shared by the Audit and Continuous Monitoring modules.

hash → extract → metadata → classify → register (database only; the source file is never written).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import Path

from ..util import mask_text, new_id, now_iso
from .categories import UNCLASSIFIED
from .extract import ExtractionResult, extract_text
from .hashing import FileChangedDuringProcessing, OperationCancelled, sha256_checked
from .metadata import extract_metadata
from .scanner import ScannedFile

FINDING_LABELS = {
    "duplicate": ("Exact duplicate (same SHA-256)", "review"),
    "inconsistent_naming": ("Inconsistent file naming", "info"),
    "empty_file": ("Empty file (0 bytes)", "review"),
    "empty_folder": ("Empty folder", "info"),
    "unsupported_format": ("Unsupported format for content extraction", "info"),
    "password_protected": ("Password-protected document", "review"),
    "corrupt_file": ("Corrupt or unparseable file", "exception"),
    "unreadable_file": ("Unreadable / locked file", "exception"),
    "no_text": ("No extractable text", "info"),
    "ocr_unavailable": ("Image not OCR-processed (OCR unavailable)", "info"),
    "missing_metadata": ("Missing key metadata", "review"),
    "unclassified": ("Unclassified document", "review"),
    "low_confidence": ("Classification requires review", "review"),
    "conflicting_dates": ("Conflicting document dates", "review"),
    "ambiguous_period": ("Ambiguous financial period", "review"),
    "invalid_identifier": ("Identifier fails format validation", "review"),
    "missing_expected_document": ("Expected document not found (checklist)", "review"),
    "modified_since_baseline": ("Modified since previous integrity baseline", "review"),
    "missing_since_last_audit": ("Previously indexed file not found", "review"),
    "folder_inaccessible": ("Folder inaccessible", "exception"),
    "link_skipped": ("Link/junction/shortcut not followed", "info"),
    "oversize_skipped": ("Exceeds maximum file size (content not processed)", "info"),
    "changed_during_processing": ("File changed while being processed", "exception"),
}

GENERIC_NAME_RE = re.compile(
    r"(?:^|[\s_\-])(?:copy|final|new|latest|untitled|scan\d*|img|image|document|doc\d*|file\d*|misc)(?:$|[\s_\-.(])|\(\d+\)",
    re.I)


def naming_issues(name: str) -> list[str]:
    stem = Path(name).stem
    issues = []
    if " " in stem:
        issues.append("contains spaces")
    if re.search(r"[^A-Za-z0-9_\-.]", stem.replace(" ", "")):
        issues.append("contains special characters")
    if GENERIC_NAME_RE.search(stem):
        issues.append("generic/versioning words (copy, final, (1), scan…)")
    if Path(name).suffix != Path(name).suffix.lower():
        issues.append("upper-case extension")
    if len(stem) < 4:
        issues.append("very short name")
    return issues


@dataclass
class ProcessOptions:
    extract_content: bool = True
    ocr: bool = True
    classify: bool = True
    detect_fy: bool = True
    identify_client: bool = True
    index_text: bool = False
    check_naming: bool = True


@dataclass
class ProcessOutcome:
    document_id: str | None
    findings: list[tuple[str, str]] = field(default_factory=list)  # (finding_type, details)
    is_new: bool = False
    modified: bool = False
    previous_sha: str | None = None
    sha256: str | None = None
    category: str | None = None
    text: str = ""


def _history(db, doc_id, step, result, details=""):
    db.execute("INSERT INTO processing_history(document_id, step, result, details, at) VALUES (?,?,?,?,?)",
               (doc_id, step, result, mask_text(details)[:2000], now_iso()))


def process_file(ctx, sf: ScannedFile, opts: ProcessOptions, session_id: int | None = None, cancel=None,
                 matcher=None) -> ProcessOutcome:
    db = ctx.db
    findings: list[tuple[str, str]] = []
    sha = None
    if sf.oversize:
        findings.append(("oversize_skipped", f"{sf.size} bytes exceeds configured maximum"))
    else:
        try:
            sha = sha256_checked(sf.path, cancel)
        except OperationCancelled:
            raise
        except FileChangedDuringProcessing as exc:
            findings.append(("changed_during_processing", str(exc)))
        except PermissionError:
            findings.append(("unreadable_file", "Permission denied or file locked by another process"))
        except FileNotFoundError:
            findings.append(("unreadable_file", "File disappeared during processing"))
        except OSError as exc:
            findings.append(("unreadable_file", f"Read error: {exc}"))

    ext_res = ExtractionResult("skipped", message="content extraction disabled")
    if sf.size == 0:
        ext_res = ExtractionResult("empty", message="File is empty (0 bytes).")
    elif not sf.supported:
        ext_res = ExtractionResult("unsupported", message=f"No content extractor for '{sf.extension or 'no extension'}'")
    elif opts.extract_content and sha is not None:
        ext_res = extract_text(sf.path, sf.size, ctx.ocr if (opts.ocr and ctx.settings.get("ocr_enabled")) else None)
    status_finding = {"empty": "empty_file", "unsupported": "unsupported_format", "password_protected": "password_protected",
                      "corrupt": "corrupt_file", "unreadable": "unreadable_file", "no_text": "no_text",
                      "ocr_unavailable": "ocr_unavailable"}.get(ext_res.status)
    if status_finding:
        findings.append((status_finding, ext_res.message))
    text = ext_res.text if ext_res.status == "ok" else ""

    md = extract_metadata(text, sf.name, matcher if opts.identify_client else None) if text else None
    if md:
        if md.conflicting_dates:
            findings.append(("conflicting_dates", "; ".join(md.review_reasons)))
        if md.ambiguous_period:
            findings.append(("ambiguous_period", "; ".join(md.review_reasons)))
        if md.invalid_identifiers:
            findings.append(("invalid_identifier", ", ".join(md.invalid_identifiers)))
        missing = [n for n, v in (("document date", md.document_date), ("financial year", md.financial_year),
                                  ("client", md.client_name)) if not v]
        if missing:
            findings.append(("missing_metadata", "Not identified: " + ", ".join(missing)))

    cls = None
    if opts.classify and sf.supported and ext_res.status not in ("corrupt", "unreadable", "empty"):
        cls = ctx.classifier.classify(text, sf.name)
        if cls.category == UNCLASSIFIED:
            findings.append(("unclassified", cls.reason))
        elif cls.needs_review:
            findings.append(("low_confidence", cls.describe()))
    if opts.check_naming:
        issues = naming_issues(sf.name)
        if issues:
            findings.append(("inconsistent_naming", "; ".join(issues)))

    now = now_iso()
    out = ProcessOutcome(None, findings, sha256=sha, text=text)
    sev = {FINDING_LABELS[f][1] for f, _ in findings}
    exception_status = "exception" if "exception" in sev else ("review" if "review" in sev else "none")
    with db.transaction():
        existing = db.one("SELECT * FROM documents WHERE current_path=? AND status='active'", (str(sf.path),))
        if existing is None:  # a previously missing/deleted file has reappeared at the same path
            gone = db.one("SELECT * FROM documents WHERE current_path=? AND status IN ('missing','deleted') "
                          "ORDER BY last_seen DESC LIMIT 1", (str(sf.path),))
            if gone is not None:
                db.execute("UPDATE documents SET status='active' WHERE id=?", (gone["id"],))
                db.execute("INSERT INTO document_versions(document_id, sha256, size, fs_modified, path, event, detected_at)"
                           " VALUES (?,?,?,?,?,?,?)", (gone["id"], sha, sf.size, sf.modified, str(sf.path), "reappeared",
                                                       now))
                existing = db.one("SELECT * FROM documents WHERE id=?", (gone["id"],))
        keep_manual = existing is not None and existing["classification_method"] == "manual" and existing["sha256"] == sha
        category = existing["category"] if keep_manual else (cls.category if cls else UNCLASSIFIED)
        method = "manual" if keep_manual else (cls.method if cls else None)
        score = existing["confidence"] if keep_manual else (cls.score if cls else None)
        review = existing["review_status"] if keep_manual else (
            "pending" if (cls and cls.needs_review) else "not_required")
        review_reason = None if keep_manual else (cls.reason if cls and cls.needs_review else None)
        fields = dict(
            filename=sf.name, extension=sf.extension, size=sf.size, sha256=sha, fs_created=sf.created,
            fs_modified=sf.modified, mtime_ns=sf.mtime_ns, last_seen=now, root_folder=str(sf.root),
            relative_path=sf.relative_path, supported=int(sf.supported), category=category, confidence=score,
            classification_method=method, extraction_status=ext_res.status,
            password_protected=int(ext_res.status == "password_protected"),
            doc_date=md.document_date if md else None,
            financial_year=(md.financial_year if md and opts.detect_fy else None),
            assessment_year=(md.assessment_year if md and opts.detect_fy else None),
            client_id=md.client_id if md else None, client_name=md.client_name if md else None,
            processing_status="processed" if sha else "incomplete", exception_status=exception_status,
            review_status=review, review_reason=review_reason, last_audit_session=session_id)
        if existing:
            doc_id = existing["id"]
            if existing["sha256"] and sha and existing["sha256"] != sha:
                out.modified, out.previous_sha = True, existing["sha256"]
                findings.append(("modified_since_baseline",
                                 f"SHA-256 changed from {existing['sha256'][:16]}… to {sha[:16]}…"))
                db.execute("INSERT INTO document_versions(document_id, sha256, size, fs_modified, path, event, detected_at)"
                           " VALUES (?,?,?,?,?,?,?)", (doc_id, sha, sf.size, sf.modified, str(sf.path), "modified", now))
                fields["exception_status"] = "review" if exception_status == "none" else exception_status
            sets = ", ".join(f"{k}=?" for k in fields)
            db.execute(f"UPDATE documents SET {sets} WHERE id=?", (*fields.values(), doc_id))
        else:
            doc_id = new_id()
            out.is_new = True
            fields.update(id=doc_id, current_path=str(sf.path), first_seen=now, status="active")
            cols = ", ".join(fields)
            db.execute(f"INSERT INTO documents({cols}) VALUES ({', '.join('?' * len(fields))})", tuple(fields.values()))
            db.execute("INSERT INTO document_versions(document_id, sha256, size, fs_modified, path, event, detected_at)"
                       " VALUES (?,?,?,?,?,?,?)", (doc_id, sha, sf.size, sf.modified, str(sf.path), "baseline", now))
        db.execute("DELETE FROM document_metadata WHERE document_id=?", (doc_id,))
        if md:
            for name, value, source in md.as_fields():
                db.execute("INSERT INTO document_metadata(document_id, field, value, source, extracted_at) VALUES (?,?,?,?,?)",
                           (doc_id, name, value, source, now))
        _history(db, doc_id, "hash", "ok" if sha else "failed", sha or "")
        _history(db, doc_id, "extract", ext_res.status, f"{ext_res.method} {ext_res.message}".strip())
        if md:
            _history(db, doc_id, "metadata", "ok", json.dumps({k: v for k, v, _ in md.as_fields()}, ensure_ascii=False))
        if cls:
            _history(db, doc_id, "classify:" + cls.method, cls.category, cls.describe())
        if opts.index_text and text:
            db.execute("DELETE FROM doc_fts WHERE document_id=?", (doc_id,))
            db.execute("INSERT INTO doc_fts(document_id, filename, content) VALUES (?,?,?)", (doc_id, sf.name, text))
    out.document_id = doc_id
    out.category = category
    return out


def refresh_duplicate_groups(db, shas: set[str] | None = None) -> dict[str, list]:
    """Recompute duplicate groups (exact SHA-256 matches among active, non-empty documents)."""
    if shas is None:
        shas = {r[0] for r in db.query(
            "SELECT sha256 FROM documents WHERE status='active' AND sha256 IS NOT NULL AND size>0 "
            "GROUP BY sha256 HAVING COUNT(*)>1")}
    groups = {}
    now = now_iso()
    with db.transaction():
        for sha in shas:
            docs = db.query("SELECT id, current_path, size, first_seen FROM documents WHERE sha256=? AND status='active' "
                            "AND size>0 ORDER BY first_seen, length(current_path), current_path", (sha,))
            if len(docs) > 1:
                db.execute("INSERT INTO duplicate_groups(sha256, file_count, total_size, updated_at) VALUES (?,?,?,?) "
                           "ON CONFLICT(sha256) DO UPDATE SET file_count=excluded.file_count, "
                           "total_size=excluded.total_size, updated_at=excluded.updated_at",
                           (sha, len(docs), sum(d["size"] for d in docs), now))
                gid = db.scalar("SELECT id FROM duplicate_groups WHERE sha256=?", (sha,))
                db.execute("UPDATE documents SET duplicate_group_id=? WHERE sha256=? AND status='active'", (gid, sha))
                groups[sha] = docs
            else:
                db.execute("UPDATE documents SET duplicate_group_id=NULL WHERE sha256=?", (sha,))
                db.execute("DELETE FROM duplicate_groups WHERE sha256=?", (sha,))
    return groups
