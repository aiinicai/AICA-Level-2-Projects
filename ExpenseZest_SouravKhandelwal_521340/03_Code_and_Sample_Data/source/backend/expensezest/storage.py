"""Attachment storage outside the web root, with type, size and hash checks."""
from __future__ import annotations

import hashlib
import uuid
from datetime import datetime
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy.orm import Session

from .config import ATTACH_DIR, MAX_UPLOAD_BYTES
from .models import Attachment

RECEIPT_TYPES = {".pdf": "application/pdf", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png"}
APPROVAL_TYPES = {**RECEIPT_TYPES, ".msg": "application/vnd.ms-outlook", ".eml": "message/rfc822"}


class UploadError(ValueError):
    pass


def _check_signature(ext: str, head: bytes) -> bool:
    if ext == ".pdf":
        return head.startswith(b"%PDF")
    if ext in (".jpg", ".jpeg"):
        return head.startswith(b"\xff\xd8\xff")
    if ext == ".png":
        return head.startswith(b"\x89PNG\r\n\x1a\n")
    if ext == ".msg":
        return head.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1")
    if ext == ".eml":
        try:
            head[:2048].decode("utf-8")
        except UnicodeDecodeError:
            try:
                head[:2048].decode("latin-1")
            except UnicodeDecodeError:
                return False
        return b"\x00" not in head[:2048]
    return False


def upload_present(upload: UploadFile | None) -> bool:
    return upload is not None and hasattr(upload, "filename") and bool(upload.filename)


async def save_upload(db: Session, upload: UploadFile, *, kind: str, user_id: int) -> Attachment:
    allowed = APPROVAL_TYPES if kind == "approval" else RECEIPT_TYPES
    name = Path(upload.filename or "file").name
    ext = Path(name).suffix.lower()
    if ext not in allowed:
        raise UploadError(f"File type {ext or '(none)'} is not allowed. Allowed: {', '.join(sorted(allowed))}.")
    data = await upload.read(MAX_UPLOAD_BYTES + 1)
    if len(data) > MAX_UPLOAD_BYTES:
        raise UploadError("File exceeds the 10 MB limit.")
    if not data:
        raise UploadError("File is empty.")
    if not _check_signature(ext, data[:4096]):
        raise UploadError("File content does not match its type.")
    digest = hashlib.sha256(data).hexdigest()
    sub = datetime.now().strftime("%Y/%m")
    stored = f"{sub}/{uuid.uuid4().hex}{ext}"
    path = ATTACH_DIR / stored
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    att = Attachment(stored_name=stored, original_name=name[:300], content_type=allowed[ext],
                     size=len(data), sha256=digest, kind=kind, uploaded_by_id=user_id)
    db.add(att)
    db.flush()
    return att


def attachment_path(att: Attachment) -> Path:
    path = (ATTACH_DIR / att.stored_name).resolve()
    if ATTACH_DIR.resolve() not in path.parents:
        raise UploadError("Invalid attachment path.")
    return path
