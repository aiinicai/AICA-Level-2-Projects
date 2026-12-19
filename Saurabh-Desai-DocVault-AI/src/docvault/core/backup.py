"""Backup and restore of application state (database, configuration, models).

Format (encrypted, *.dvbak):
    b"DVBAK1" | salt (16) | nonce (12) | AES-256-GCM ciphertext of a ZIP archive
Key derivation: scrypt (n=2**15, r=8, p=1) from the user's password via the `cryptography`
library. AES-GCM is authenticated: a wrong password or any tampering causes decryption to fail.
No custom cryptography is implemented. Passwords are never stored in plaintext; a lost
password means the backup cannot be recovered.

Unencrypted backups (*.zip) are possible only when explicitly chosen.
The SQLite database is captured with SQLite's online backup API (consistent snapshot).
Original source documents are NOT included.
"""
from __future__ import annotations

import hashlib
import io
import json
import os
import shutil
import sqlite3
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path

from .. import __version__
from ..util import now_iso
from .audit_log import activity_marker, log_event
from .classifier import validate_model_dict
from .db import SCHEMA_VERSION

MAGIC = b"DVBAK1"
SALT_LEN, NONCE_LEN = 16, 12
SCRYPT_N, SCRYPT_R, SCRYPT_P = 2 ** 15, 8, 1
MAX_MEMBER = 2 * 1024 ** 3
ALLOWED_PREFIXES = ("manifest.json", "database/docvault.db", "config/settings.json", "models/")


class BackupError(Exception):
    pass


def _derive_key(password: str, salt: bytes) -> bytes:
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    if not password:
        raise BackupError("A password is required for an encrypted backup.")
    return Scrypt(salt=salt, length=32, n=SCRYPT_N, r=SCRYPT_R, p=SCRYPT_P).derive(password.encode("utf-8"))


def encrypt_bytes(data: bytes, password: str) -> bytes:
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    salt, nonce = os.urandom(SALT_LEN), os.urandom(NONCE_LEN)
    ct = AESGCM(_derive_key(password, salt)).encrypt(nonce, data, MAGIC)
    return MAGIC + salt + nonce + ct


def decrypt_bytes(blob: bytes, password: str) -> bytes:
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    if not blob.startswith(MAGIC):
        raise BackupError("Not a DocVault encrypted backup file.")
    salt = blob[len(MAGIC):len(MAGIC) + SALT_LEN]
    nonce = blob[len(MAGIC) + SALT_LEN:len(MAGIC) + SALT_LEN + NONCE_LEN]
    try:
        return AESGCM(_derive_key(password, salt)).decrypt(nonce, blob[len(MAGIC) + SALT_LEN + NONCE_LEN:], MAGIC)
    except InvalidTag:
        raise BackupError("Incorrect password, or the backup file is damaged/tampered (authentication failed).") from None


def _snapshot_db(db, target: Path) -> None:
    src = sqlite3.connect(str(db.path))
    dst = sqlite3.connect(str(target))
    try:
        src.backup(dst)
    finally:
        dst.close()
        src.close()


def _unique(path: Path) -> Path:
    cand, i = path, 2
    while cand.exists():
        cand = path.with_name(f"{path.stem}_{i}{path.suffix}")
        i += 1
    return cand


def create_backup(ctx, destination: str | Path, password: str | None, encrypt: bool = True, kind: str = "manual") -> dict:
    db = ctx.db
    dest_dir = Path(destination)
    dest_dir.mkdir(parents=True, exist_ok=True)
    if encrypt and not password:
        raise BackupError("Enter a password for the encrypted backup (or explicitly choose an unencrypted backup).")
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    marker = activity_marker(db)
    with tempfile.TemporaryDirectory(dir=ctx.paths.temp) as td:
        snap = Path(td) / "docvault.db"
        _snapshot_db(db, snap)
        members: dict[str, bytes] = {"database/docvault.db": snap.read_bytes()}
        members["config/settings.json"] = json.dumps(ctx.settings.export_safe(), indent=2).encode("utf-8")
        for mf in sorted(ctx.paths.models.glob("model_*.json")):
            members[f"models/{mf.name}"] = mf.read_bytes()
        counts = {t: db.scalar(f"SELECT COUNT(*) FROM {t}", default=0) for t in
                  ("documents", "monitoring_events", "training_samples", "model_versions", "activity_log",
                   "organisation_operations", "clients")}
        manifest = {"application": "DocVault AI", "app_version": __version__, "schema_version": SCHEMA_VERSION,
                    "created_at": now_iso(), "kind": kind, "encrypted": bool(encrypt), "record_counts": counts,
                    "includes_source_documents": False,
                    "files": {k: {"sha256": hashlib.sha256(v).hexdigest(), "size": len(v)} for k, v in members.items()}}
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, indent=2))
            for k, v in members.items():
                z.writestr(k, v)
        payload = buf.getvalue()
    data = encrypt_bytes(payload, password) if encrypt else payload
    out = _unique(dest_dir / f"DocVault_Backup_{stamp}{'_' + kind if kind != 'manual' else ''}{'.dvbak' if encrypt else '.zip'}")
    with open(out, "xb") as f:  # never overwrite an existing backup
        f.write(data)
    sha = hashlib.sha256(data).hexdigest()
    db.execute("INSERT INTO backup_history(path, kind, encrypted, size, sha256, activity_marker, status, notes, created_at)"
               " VALUES (?,?,?,?,?,?,?,?,?)", (str(out), kind, int(encrypt), len(data), sha, marker, "created",
                                                "Source documents not included", now_iso()))
    log_event(db, "backup_created", str(out), None, {"encrypted": encrypt, "size": len(data), "kind": kind})
    return {"path": str(out), "size": len(data), "sha256": sha, "manifest": manifest}


def _open_archive(path: str | Path, password: str | None) -> tuple[zipfile.ZipFile, dict]:
    p = Path(path)
    if not p.is_file():
        raise BackupError(f"Backup file not found: {p}")
    blob = p.read_bytes()
    if blob.startswith(MAGIC):
        if not password:
            raise BackupError("This backup is encrypted. Enter its password.")
        blob = decrypt_bytes(blob, password)
    try:
        z = zipfile.ZipFile(io.BytesIO(blob))
    except zipfile.BadZipFile:
        raise BackupError("Backup archive structure is invalid (not a valid archive).") from None
    names = z.namelist()
    for n in names:
        if n.startswith(("/", "\\")) or ".." in Path(n).parts or not n.startswith(ALLOWED_PREFIXES):
            raise BackupError(f"Unexpected or unsafe entry in backup archive: {n}")
        if z.getinfo(n).file_size > MAX_MEMBER:
            raise BackupError(f"Archive entry too large: {n}")
    if "manifest.json" not in names:
        raise BackupError("Backup manifest missing.")
    manifest = json.loads(z.read("manifest.json"))
    return z, manifest


def verify_backup(path: str | Path, password: str | None, temp_dir: Path | None = None) -> dict:
    """Validate structure, per-file hashes, compatibility and database integrity. Raises BackupError."""
    z, manifest = _open_archive(path, password)
    checks = []
    if manifest.get("application") != "DocVault AI":
        raise BackupError("Archive is not a DocVault AI backup.")
    if int(manifest.get("schema_version", 0)) > SCHEMA_VERSION:
        raise BackupError(f"Backup schema {manifest.get('schema_version')} is newer than this application supports.")
    checks.append(f"Application compatibility: schema {manifest.get('schema_version')} ≤ supported {SCHEMA_VERSION}")
    for name, info in manifest.get("files", {}).items():
        if name not in z.namelist():
            raise BackupError(f"Missing file in archive: {name}")
        if hashlib.sha256(z.read(name)).hexdigest() != info["sha256"]:
            raise BackupError(f"Integrity check failed (hash mismatch): {name}")
    checks.append(f"{len(manifest.get('files', {}))} archive members match manifest SHA-256 hashes")
    with tempfile.TemporaryDirectory(dir=temp_dir) as td:
        dbp = Path(td) / "check.db"
        dbp.write_bytes(z.read("database/docvault.db"))
        c = sqlite3.connect(str(dbp))
        try:
            res = c.execute("PRAGMA integrity_check").fetchone()[0]
            if res != "ok":
                raise BackupError(f"Database integrity check failed: {res}")
        finally:
            c.close()
    checks.append("SQLite integrity_check: ok")
    for name in z.namelist():
        if name.startswith("models/"):
            try:
                validate_model_dict(json.loads(z.read(name)))
            except Exception as exc:
                raise BackupError(f"Model file failed validation ({name}): {exc}") from None
    checks.append("Model files validated as safe JSON weight files (no executable serialisation)")
    return {"ok": True, "manifest": manifest, "checks": checks}


def mark_verified(db, path: str) -> None:
    db.execute("UPDATE backup_history SET verified=1, verified_at=?, status='verified' WHERE path=?", (now_iso(), str(path)))
    log_event(db, "backup_verified", str(path))


def restore_backup(ctx, path: str | Path, password: str | None, pre_restore_password: str | None = None) -> dict:
    """Restore after full verification. A pre-restore recovery backup of the current state is created first."""
    report = verify_backup(path, password, ctx.paths.temp)
    z, manifest = _open_archive(path, password)
    pre = create_backup(ctx, ctx.paths.backups, pre_restore_password or password,
                        encrypt=bool(pre_restore_password or password), kind="pre_restore")
    if ctx.monitor is not None:
        ctx.monitor.stop()
    ctx.db.close_all()
    dbp = ctx.paths.database
    for suffix in ("-wal", "-shm"):
        side = Path(str(dbp) + suffix)
        if side.exists():
            side.unlink()
    tmp = dbp.with_suffix(".restoring")
    tmp.write_bytes(z.read("database/docvault.db"))
    os.replace(tmp, dbp)
    staging = ctx.paths.temp / "models_restore"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    for name in z.namelist():
        if name.startswith("models/") and name.endswith(".json"):
            (staging / Path(name).name).write_bytes(z.read(name))
    for old in ctx.paths.models.glob("model_*.json"):
        old.unlink()
    for new in staging.glob("*.json"):
        shutil.move(str(new), ctx.paths.models / new.name)
    shutil.rmtree(staging, ignore_errors=True)
    ctx.reopen()
    log_event(ctx.db, "restore_completed", str(path), None,
              {"backup_created_at": manifest.get("created_at"), "pre_restore_backup": pre["path"]})
    return {"restored_from": str(path), "pre_restore_backup": pre["path"], "manifest": manifest, "checks": report["checks"]}


def backup_due(ctx) -> dict:
    """Information used by the exit reminder and dashboard."""
    db = ctx.db
    last = db.one("SELECT * FROM backup_history WHERE status IN ('created','verified') AND kind<>'pre_restore' "
                  "ORDER BY id DESC LIMIT 1")
    marker = activity_marker(db)
    days = int(ctx.settings.get("backup_reminder_days") or 7)
    if last is None:
        return {"last": None, "changed": marker > 0, "overdue": marker > 0, "days": None}
    age = (datetime.now().astimezone() - datetime.fromisoformat(last["created_at"])).total_seconds() / 86400
    changed = marker > (last["activity_marker"] or 0) + 1  # the backup_created record itself is excluded
    return {"last": last["created_at"], "changed": changed, "overdue": changed and age >= days, "days": age,
            "path": last["path"]}
