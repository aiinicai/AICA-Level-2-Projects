"""Module B – Intelligent Document Organisation.

Safety rules implemented here:
* Copy Mode is the default; originals are never deleted automatically.
* Move Mode deletes a source only after explicit plan approval AND successful destination
  hash verification.
* Existing files are never overwritten (unique names are generated, and the final rename
  fails rather than replacing an existing file).
* Missing metadata is never invented: explicit placeholders such as UNKNOWN_CLIENT /
  REVIEW_REQUIRED are used instead.
* Undo verifies that destination files are unchanged; conflicts stop the undo for human review.
"""
from __future__ import annotations

import errno
import hashlib
import json
import os
import re
import shutil
from pathlib import Path

from ..util import current_user, now_iso
from .audit_log import log_event, record_exception
from .categories import SHORT_CODES, UNCLASSIFIED
from .hashing import OperationCancelled, sha256_checked, sha256_file
from .pathsafe import PathValidationError, fs_path, is_within, validate_destination

HIERARCHY_PRESETS = {
    "A": ["client", "financial_year", "category"],
    "B": ["financial_year", "client", "category"],
    "C": ["category", "client", "financial_year"],
}
HIERARCHY_LABELS = {
    "A": "Option A – Client / Financial Year / Document Type",
    "B": "Option B – Financial Year / Client / Document Type",
    "C": "Option C – Document Type / Client / Financial Year",
    "D": "Option D – Custom hierarchy",
}
ALLOWED_FIELDS = {"client", "financial_year", "assessment_year", "category", "year", "month", "extension"}
FOLDER_PLACEHOLDERS = {"client": "UNKNOWN_CLIENT", "financial_year": "REVIEW_REQUIRED",
                       "assessment_year": "REVIEW_REQUIRED", "category": "UNCLASSIFIED", "year": "UNKNOWN_YEAR",
                       "month": "UNKNOWN_MONTH", "extension": "NO_EXTENSION"}
NAME_TOKENS = {"client", "category", "fy", "ay", "date", "ref", "original", "year", "month"}
DEFAULT_TEMPLATE = "{client}_{category}_{fy}_{date}_{ref}"
DUPLICATE_POLICIES = {"leave": "Leave in original location (not copied)",
                      "review_folder": "Copy to duplicate review folder",
                      "exclude": "Exclude from organisation",
                      "manual": "Mark for manual decision"}
RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
MAX_PATH = 250
MAX_COMPONENT = 120
DUP_FOLDER = "_Duplicate_Review"


class OrganisationError(Exception):
    pass


# --------------------------------------------------------------------------------------
# Naming helpers
# --------------------------------------------------------------------------------------

def sanitize_component(name: str, max_len: int = MAX_COMPONENT) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", str(name or ""))
    s = re.sub(r"\s+", " ", s).strip().rstrip(". ")
    if not s:
        s = "_"
    base = s.split(".")[0].upper()
    if base in RESERVED:
        s = "_" + s
    if len(s) > max_len:
        s = s[:max_len].rstrip(". ")
    return s


def sanitize_filename(stem: str, ext: str) -> str:
    stem = sanitize_component(stem.replace(" ", "-"), MAX_COMPONENT - len(ext))
    stem = re.sub(r"_+", "_", stem).strip("_-") or "document"
    if stem.split(".")[0].upper() in RESERVED:
        stem = "_" + stem
    return stem + ext


def parse_hierarchy(code: str, custom: str = "") -> list[str]:
    if code in HIERARCHY_PRESETS:
        return list(HIERARCHY_PRESETS[code])
    fields = [f.strip().lower() for f in re.split(r"[/\\>,]", custom or "") if f.strip()]
    if not fields:
        raise OrganisationError("Custom hierarchy is empty. Use fields such as client/financial_year/category.")
    bad = [f for f in fields if f not in ALLOWED_FIELDS]
    if bad:
        raise OrganisationError(f"Unsupported hierarchy field(s): {', '.join(bad)}. Allowed: {', '.join(sorted(ALLOWED_FIELDS))}")
    return fields


def validate_template(template: str) -> None:
    tokens = set(re.findall(r"\{(\w+)\}", template or ""))
    bad = tokens - NAME_TOKENS
    if bad:
        raise OrganisationError(f"Unknown naming token(s): {', '.join(sorted(bad))}. Allowed: {', '.join(sorted(NAME_TOKENS))}")
    if not tokens:
        raise OrganisationError("Naming template must contain at least one {token}.")


def _doc_values(doc, meta: dict) -> dict:
    date = doc["doc_date"]
    return {
        "client": doc["client_name"], "financial_year": f"FY {doc['financial_year']}" if doc["financial_year"] else None,
        "assessment_year": f"AY {doc['assessment_year']}" if doc["assessment_year"] else None,
        "category": doc["category"] if doc["category"] and doc["category"] != UNCLASSIFIED else None,
        "year": date[:4] if date else None, "month": date[:7] if date else None,
        "extension": (doc["extension"] or "").lstrip(".").upper() or None,
        "ref": meta.get("Invoice number") or meta.get("Reference number"),
        "date": date,
    }


def folder_parts(doc, meta: dict, fields: list[str]) -> list[str]:
    v = _doc_values(doc, meta)
    return [sanitize_component(v.get(f) or FOLDER_PLACEHOLDERS[f]) for f in fields]


def render_filename(doc, meta: dict, template: str) -> str:
    v = _doc_values(doc, meta)
    values = {
        "client": v["client"] or "UNKNOWN_CLIENT",
        "category": SHORT_CODES.get(doc["category"] or UNCLASSIFIED, "UNCLASSIFIED"),
        "fy": f"FY{doc['financial_year']}" if doc["financial_year"] else "REVIEW_REQUIRED",
        "ay": f"AY{doc['assessment_year']}" if doc["assessment_year"] else "",
        "date": v["date"] or "", "ref": re.sub(r"[/\\]+", "-", v["ref"] or ""),
        "original": Path(doc["filename"]).stem, "year": v["year"] or "", "month": v["month"] or "",
    }
    stem = re.sub(r"\{(\w+)\}", lambda m: values.get(m.group(1), ""), template)
    stem = re.sub(r"[_\-]{2,}", "_", stem).strip("_- ")
    return sanitize_filename(stem or Path(doc["filename"]).stem, (doc["extension"] or "").lower())


def unique_path(target: Path, taken: set[str]) -> Path:
    cand, i = target, 2
    while os.path.exists(fs_path(cand)) or os.path.normcase(str(cand)) in taken:
        cand = target.with_name(f"{target.stem}_{i}{target.suffix}")
        i += 1
    return cand


def _fit_path(folder: Path, filename: str) -> Path | None:
    p = folder / filename
    if len(str(p)) <= MAX_PATH:
        return p
    stem, ext = Path(filename).stem, Path(filename).suffix
    room = MAX_PATH - len(str(folder)) - 1 - len(ext)
    if room < 12:
        return None
    return folder / (stem[:room].rstrip("_-. ") + ext)


def _meta_map(db, doc_id) -> dict:
    return {r["field"]: r["value"] for r in db.query("SELECT field, value FROM document_metadata WHERE document_id=?", (doc_id,))}


# --------------------------------------------------------------------------------------
# Plan generation
# --------------------------------------------------------------------------------------

def build_plan(ctx, destination, source=None, document_ids=None, hierarchy="A", custom_hierarchy="",
               naming_template=DEFAULT_TEMPLATE, mode="copy", duplicate_policy="leave", origin="manual") -> int:
    db = ctx.db
    if mode not in ("copy", "move"):
        raise OrganisationError("Mode must be copy or move")
    if duplicate_policy not in DUPLICATE_POLICIES:
        raise OrganisationError("Unknown duplicate policy")
    fields = parse_hierarchy(hierarchy, custom_hierarchy)
    validate_template(naming_template)
    if document_ids:
        docs = [db.one("SELECT * FROM documents WHERE id=?", (d,)) for d in document_ids]
        docs = [d for d in docs if d is not None and d["status"] == "active"]
    elif source:
        src = str(Path(source).resolve())
        docs = [d for d in db.query("SELECT * FROM documents WHERE status='active' ORDER BY current_path")
                if is_within(d["current_path"], src)]
    else:
        raise OrganisationError("Select a source folder or documents to organise.")
    if not docs:
        raise OrganisationError("No indexed documents found for this source. Run an audit of the source folder first.")
    sources = [Path(source)] if source else sorted({Path(d["root_folder"]) for d in docs if d["root_folder"]})
    dest = validate_destination(destination, sources, ctx.paths.root, sandbox=ctx.paths.samples)
    cur = db.execute(
        "INSERT INTO organisation_plans(source, destination, hierarchy, naming_template, mode, duplicate_policy, status,"
        " origin, created_at) VALUES (?,?,?,?,?,?,?,?,?)",
        (str(source) if source else None, str(dest), "/".join(fields), naming_template, mode, duplicate_policy,
         "draft", origin, now_iso()))
    plan_id = cur.lastrowid
    taken: set[str] = set()
    canonical: dict[int, str] = {}
    for d in docs:  # first document of each duplicate group (in plan order) is organised normally
        if d["duplicate_group_id"] and d["duplicate_group_id"] not in canonical:
            canonical[d["duplicate_group_id"]] = d["id"]
    counts = {"proposed": 0, "skipped": 0, "manual_review": 0, "excluded": 0, "conflict_renamed": 0}
    with db.transaction():
        for d in docs:
            meta = _meta_map(db, d["id"])
            action, status, note = mode, "proposed", []
            if not os.path.exists(fs_path(d["current_path"])):
                action, status, note = "skip", "skipped", ["source file not found"]
                proposed = None
            else:
                folder = dest.joinpath(*folder_parts(d, meta, fields))
                fname = render_filename(d, meta, naming_template)
                is_dup = d["duplicate_group_id"] and canonical.get(d["duplicate_group_id"]) != d["id"]
                if is_dup:
                    if duplicate_policy == "leave":
                        action, status, note = "skip", "skipped", ["duplicate – left in original location"]
                    elif duplicate_policy == "exclude":
                        action, status, note = "skip", "excluded", ["duplicate – excluded from organisation"]
                    elif duplicate_policy == "manual":
                        action, status, note = "manual", "manual_review", ["duplicate – awaiting manual decision"]
                    else:
                        action, note = "duplicate_review", ["duplicate – copied to review folder"]
                        folder = dest / DUP_FOLDER / f"group_{d['duplicate_group_id']}"
                        fname = sanitize_filename(Path(d["filename"]).stem, (d["extension"] or "").lower())
                proposed = _fit_path(folder, fname)
                if proposed is None:
                    action, status, note = "manual", "manual_review", note + ["path too long – shorten manually"]
                    proposed = folder / fname
                elif status == "proposed":
                    if os.path.exists(fs_path(proposed)):
                        try:
                            same = sha256_file(proposed) == d["sha256"]
                        except OSError:
                            same = False
                        if same:
                            action, status = "skip", "skipped"
                            note.append("identical file already present at destination")
                        else:
                            proposed = unique_path(proposed, taken)
                            note.append("renamed to avoid overwriting an existing file")
                            counts["conflict_renamed"] += 1
                    elif os.path.normcase(str(proposed)) in taken:
                        proposed = unique_path(proposed, taken)
                        note.append("renamed – another document in this plan has the same name")
                        counts["conflict_renamed"] += 1
                if d["review_status"] == "pending":
                    note.append("classification pending review")
                if not d["client_name"]:
                    note.append("client not identified")
                if not d["financial_year"]:
                    note.append("financial year not identified")
                if proposed is not None and status == "proposed":
                    taken.add(os.path.normcase(str(proposed)))
            counts[status] = counts.get(status, 0) + 1
            db.execute(
                "INSERT INTO organisation_operations(plan_id, document_id, source_path, proposed_path, action, status, note,"
                " source_hash) VALUES (?,?,?,?,?,?,?,?)",
                (plan_id, d["id"], d["current_path"], str(proposed) if proposed else None, action, status,
                 "; ".join(note), d["sha256"]))
        db.execute("UPDATE organisation_plans SET summary=? WHERE id=?", (json.dumps({"preview": counts}), plan_id))
    log_event(db, "organisation_plan_created", f"plan {plan_id}", None,
              {"destination": str(dest), "mode": mode, "documents": len(docs), **counts})
    return plan_id


def update_operation(ctx, op_id: int, proposed_path: str | None = None, include: bool | None = None) -> None:
    db = ctx.db
    op = db.one("SELECT o.*, p.destination, p.status AS plan_status FROM organisation_operations o "
                "JOIN organisation_plans p ON p.id=o.plan_id WHERE o.id=?", (op_id,))
    if not op:
        raise OrganisationError("Operation not found")
    if op["plan_status"] not in ("draft",):
        raise OrganisationError("Only draft plans can be edited. Generate a new plan to make further changes.")
    if include is not None:
        db.execute("UPDATE organisation_operations SET include=?, user_edited=1 WHERE id=?", (int(include), op_id))
    if proposed_path is not None:
        dest = Path(op["destination"])
        p = Path(proposed_path)
        if not p.is_absolute():
            p = dest / p
        rel = os.path.relpath(p, dest) if is_within(p, dest) else None
        if rel is None or rel.startswith(".."):
            raise PathValidationError("The corrected path must stay inside the destination folder.")
        parts = Path(rel).parts
        clean = dest.joinpath(*[sanitize_component(x) for x in parts[:-1]],
                              sanitize_filename(Path(parts[-1]).stem, Path(parts[-1]).suffix.lower()))
        if len(str(clean)) > MAX_PATH:
            raise PathValidationError(f"Path exceeds {MAX_PATH} characters.")
        others = {os.path.normcase(r[0]) for r in db.query(
            "SELECT proposed_path FROM organisation_operations WHERE plan_id=? AND id<>? AND proposed_path IS NOT NULL "
            "AND include=1 AND action IN ('copy','move','duplicate_review')", (op["plan_id"], op_id))}
        if os.path.normcase(str(clean)) in others or os.path.exists(fs_path(clean)):
            raise PathValidationError("Another file already uses this destination name. Choose a different name.")
        new_action = op["action"]
        new_status = op["status"]
        if op["status"] == "manual_review":
            new_action, new_status = ("copy" if op["action"] == "manual" else op["action"]), "proposed"
        db.execute("UPDATE organisation_operations SET proposed_path=?, user_edited=1, action=?, status=? WHERE id=?",
                   (str(clean), new_action, new_status, op_id))
        log_event(db, "organisation_plan_corrected", f"operation {op_id}", op["proposed_path"], str(clean))


def approve_plan(ctx, plan_id: int, mode_confirmed: str | None = None) -> None:
    db = ctx.db
    plan = db.one("SELECT * FROM organisation_plans WHERE id=?", (plan_id,))
    if not plan or plan["status"] != "draft":
        raise OrganisationError("Only a draft plan can be approved.")
    if plan["mode"] == "move" and mode_confirmed != "move":
        raise OrganisationError("Move Mode requires explicit confirmation.")
    db.execute("UPDATE organisation_plans SET status='approved', approved_at=?, approved_by=? WHERE id=?",
               (now_iso(), current_user(), plan_id))
    n = db.scalar("SELECT COUNT(*) FROM organisation_operations WHERE plan_id=? AND include=1 AND status='proposed'",
                  (plan_id,), 0)
    log_event(db, "organisation_plan_approved", f"plan {plan_id}", None, {"operations": n, "mode": plan["mode"]})


# --------------------------------------------------------------------------------------
# Execution
# --------------------------------------------------------------------------------------

def _copy_verified(src: Path, final: Path, expected_sha: str, cancel=None) -> str:
    """Copy src to a temporary file next to final, verify hash, then rename without overwriting."""
    tmp = final.with_name(f".{final.name}.dvtmp-{os.getpid()}-{os.urandom(4).hex()}")
    h = hashlib.sha256()
    try:
        with open(fs_path(src), "rb") as fi, open(fs_path(tmp), "xb") as fo:
            while True:
                if cancel is not None and cancel.is_set():
                    raise OperationCancelled()
                b = fi.read(1024 * 1024)
                if not b:
                    break
                h.update(b)
                fo.write(b)
            fo.flush()
            os.fsync(fo.fileno())
        if h.hexdigest() != expected_sha:
            raise OrganisationError("Source content changed during copy (hash mismatch).")
        shutil.copystat(fs_path(src), fs_path(tmp))
        if sha256_file(tmp) != expected_sha:
            raise OrganisationError("Destination verification failed: copied file hash does not match the source.")
        os.rename(fs_path(tmp), fs_path(final))  # raises if final exists – never overwrites
        return expected_sha
    finally:
        if os.path.exists(fs_path(tmp)):
            try:
                os.remove(fs_path(tmp))
            except OSError:
                pass


def _ensure_dirs(folder: Path, created: list[str]) -> None:
    missing = []
    p = folder
    while not p.exists():
        missing.append(p)
        p = p.parent
    for m in reversed(missing):
        os.makedirs(fs_path(m), exist_ok=True)
        created.append(str(m))


def recover_interrupted(ctx) -> int:
    rows = ctx.db.query("SELECT id, proposed_path FROM organisation_operations WHERE status='in_progress'")
    for r in rows:
        ctx.db.execute("UPDATE organisation_operations SET status='interrupted', error='Application closed or crashed "
                       "during this operation; source unchanged. Re-run execution to retry.' WHERE id=?", (r["id"],))
        if r["proposed_path"]:
            folder = Path(r["proposed_path"]).parent
            if folder.exists():
                for f in folder.glob(f".{Path(r['proposed_path']).name}.dvtmp-*"):
                    try:
                        f.unlink()
                    except OSError:
                        pass
    return len(rows)


def execute_plan(ctx, plan_id: int, cancel=None, progress=None) -> dict:
    db = ctx.db
    plan = db.one("SELECT * FROM organisation_plans WHERE id=?", (plan_id,))
    if not plan or plan["status"] not in ("approved", "partially_executed"):
        raise OrganisationError("The plan must be approved before execution.")
    dest_root = Path(plan["destination"])
    ops = db.query("SELECT * FROM organisation_operations WHERE plan_id=? AND include=1 AND "
                   "action IN ('copy','move','duplicate_review') AND status IN ('proposed','failed','interrupted') "
                   "ORDER BY id", (plan_id,))
    summary = json.loads(plan["summary"] or "{}")
    created = summary.get("created_dirs", [])
    res = {"completed": 0, "failed": 0, "cancelled": False, "total": len(ops)}
    log_event(db, "organisation_execution_started", f"plan {plan_id}", None, {"operations": len(ops)})
    for i, op in enumerate(ops, 1):
        if cancel is not None and cancel.is_set():
            res["cancelled"] = True
            break
        if progress:
            progress(i - 1, len(ops), f"{op['action'].title()} {Path(op['source_path']).name}")
        src, target = Path(op["source_path"]), Path(op["proposed_path"])
        db.execute("UPDATE organisation_operations SET status='in_progress', error=NULL WHERE id=?", (op["id"],))
        try:
            if not is_within(target, dest_root):
                raise OrganisationError("Target outside the approved destination root")
            if not os.path.exists(fs_path(src)):
                raise OrganisationError("Source file no longer exists")
            current = sha256_checked(src, cancel)
            if op["source_hash"] and current != op["source_hash"]:
                raise OrganisationError("Source file changed since the plan was created – re-audit and regenerate the plan")
            size = os.path.getsize(fs_path(src))
            probe = target.parent
            while not probe.exists():
                probe = probe.parent
            if shutil.disk_usage(probe).free < size + 10 * 1024 * 1024:
                raise OrganisationError("Insufficient disk space at destination")
            _ensure_dirs(target.parent, created)
            final = target if not os.path.exists(fs_path(target)) else unique_path(target, set())
            try:
                _copy_verified(src, final, current, cancel)
            except FileExistsError:
                final = unique_path(target, set())
                _copy_verified(src, final, current, cancel)
            note = op["note"] or ""
            if final != target:
                note = (note + "; " if note else "") + "destination name changed at execution to avoid overwrite"
            if op["action"] == "move":
                if sha256_file(final) != current or sha256_checked(src) != current:
                    raise OrganisationError("Verification before removing source failed; source retained")
                os.remove(fs_path(src))
                db.execute("UPDATE documents SET current_path=?, filename=?, root_folder=?, relative_path=? WHERE id=?",
                           (str(final), final.name, str(dest_root), os.path.relpath(final, dest_root), op["document_id"]))
                db.execute("INSERT INTO document_versions(document_id, sha256, size, path, event, detected_at) "
                           "VALUES (?,?,?,?,?,?)", (op["document_id"], current, size, str(final), "moved_by_organiser",
                                                    now_iso()))
            db.execute("UPDATE organisation_operations SET status='completed', final_path=?, dest_hash=?, executed_at=?, "
                       "note=? WHERE id=?", (str(final), current, now_iso(), note, op["id"]))
            db.execute("UPDATE documents SET organised=1 WHERE id=?", (op["document_id"],))
            log_event(db, "file_moved" if op["action"] == "move" else "file_copied", op["document_id"],
                      str(src), str(final), details="destination SHA-256 verified")
            res["completed"] += 1
        except OperationCancelled:
            db.execute("UPDATE organisation_operations SET status='proposed' WHERE id=?", (op["id"],))
            res["cancelled"] = True
            break
        except Exception as exc:
            msg = str(exc)
            if isinstance(exc, PermissionError):
                msg = "File is locked by another program or access is denied"
            elif isinstance(exc, OSError) and exc.errno == errno.ENOSPC:
                msg = "Insufficient disk space"
            db.execute("UPDATE organisation_operations SET status='failed', error=? WHERE id=?", (msg, op["id"]))
            record_exception(db, "organise", f"Operation failed: {Path(op['source_path']).name}: {msg}",
                             f"plan {plan_id} op {op['id']}", repr(exc))
            log_event(db, "file_operation_failed", op["document_id"], str(src), str(target), result="failed", details=msg)
            res["failed"] += 1
    remaining = db.scalar("SELECT COUNT(*) FROM organisation_operations WHERE plan_id=? AND include=1 AND "
                          "action IN ('copy','move','duplicate_review') AND status IN ('proposed','failed','interrupted')",
                          (plan_id,), 0)
    status = "executed" if remaining == 0 else "partially_executed"
    summary["created_dirs"] = created
    summary["execution"] = res
    db.execute("UPDATE organisation_plans SET status=?, executed_at=?, summary=? WHERE id=?",
               (status, now_iso(), json.dumps(summary), plan_id))
    log_event(db, "organisation_execution_" + ("cancelled" if res["cancelled"] else "completed"), f"plan {plan_id}",
              None, res)
    res["status"] = status
    if progress:
        progress(len(ops), len(ops), "Done")
    return res


# --------------------------------------------------------------------------------------
# Undo
# --------------------------------------------------------------------------------------

def undo_plan(ctx, plan_id: int, progress=None) -> dict:
    db = ctx.db
    plan = db.one("SELECT * FROM organisation_plans WHERE id=?", (plan_id,))
    if not plan or plan["status"] not in ("executed", "partially_executed", "undo_conflict"):
        raise OrganisationError("Only executed plans can be undone.")
    ops = db.query("SELECT * FROM organisation_operations WHERE plan_id=? AND status IN ('completed','undo_conflict') "
                   "ORDER BY id DESC", (plan_id,))
    res = {"undone": 0, "conflict": None, "already_absent": 0}
    for i, op in enumerate(ops, 1):
        if progress:
            progress(i - 1, len(ops), f"Undo {Path(op['final_path']).name}")
        final, src = Path(op["final_path"]), Path(op["source_path"])
        if not os.path.exists(fs_path(final)):
            if op["action"] == "move" and not os.path.exists(fs_path(src)):
                res["conflict"] = f"Moved file is missing from both destination and source: {final}"
                db.execute("UPDATE organisation_operations SET status='undo_conflict', error=? WHERE id=?",
                           (res["conflict"], op["id"]))
                break
            db.execute("UPDATE organisation_operations SET status='undone', undone_at=?, error='destination already absent'"
                       " WHERE id=?", (now_iso(), op["id"]))
            res["already_absent"] += 1
            continue
        try:
            current = sha256_file(final)
        except OSError as exc:
            res["conflict"] = f"Destination file cannot be read ({exc}); human review required: {final}"
            db.execute("UPDATE organisation_operations SET status='undo_conflict', error=? WHERE id=?",
                       (res["conflict"], op["id"]))
            break
        if current != op["dest_hash"]:
            res["conflict"] = f"Destination file was modified after organisation; not removed: {final}"
            db.execute("UPDATE organisation_operations SET status='undo_conflict', error=? WHERE id=?",
                       (res["conflict"], op["id"]))
            break
        if op["action"] == "move":
            if os.path.exists(fs_path(src)):
                res["conflict"] = f"Original location is occupied by another file; cannot restore: {src}"
                db.execute("UPDATE organisation_operations SET status='undo_conflict', error=? WHERE id=?",
                           (res["conflict"], op["id"]))
                break
            os.makedirs(fs_path(src.parent), exist_ok=True)
            _copy_verified(final, src, current)
            db.execute("UPDATE documents SET current_path=?, filename=?, root_folder=?, relative_path=? WHERE id=?",
                       (str(src), src.name, plan["source"] or str(src.parent), src.name, op["document_id"]))
        os.remove(fs_path(final))
        db.execute("UPDATE organisation_operations SET status='undone', undone_at=? WHERE id=?", (now_iso(), op["id"]))
        db.execute("UPDATE documents SET organised=0 WHERE id=? AND NOT EXISTS (SELECT 1 FROM organisation_operations "
                   "WHERE document_id=? AND status='completed')", (op["document_id"], op["document_id"]))
        log_event(db, "organisation_undone", op["document_id"], str(final), str(src) if op["action"] == "move" else None)
        res["undone"] += 1
    summary = json.loads(plan["summary"] or "{}")
    if not res["conflict"]:
        dest_root = Path(plan["destination"])
        for d in sorted(summary.get("created_dirs", []), key=len, reverse=True):
            p = Path(d)
            try:
                if is_within(p, dest_root) and p != dest_root and p.exists() and not any(p.iterdir()):
                    p.rmdir()
            except OSError:
                pass
    status = "undo_conflict" if res["conflict"] else "undone"
    summary["undo"] = res
    db.execute("UPDATE organisation_plans SET status=?, summary=? WHERE id=?", (status, json.dumps(summary), plan_id))
    if res["conflict"]:
        record_exception(db, "organise", "Undo stopped – human review required", f"plan {plan_id}", res["conflict"],
                         severity="review")
    log_event(db, "organisation_undo_" + ("conflict" if res["conflict"] else "completed"), f"plan {plan_id}", None, res)
    return res
