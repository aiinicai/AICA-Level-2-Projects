"""
utils.py - Small helper functions shared by the whole application.
"""
import hashlib
import re
import time
from pathlib import Path

UPLOAD_DIR = Path(__file__).parent / "uploads"
ALLOWED_EXTENSIONS = {".pdf", ".docx"}

CIN_PATTERN = re.compile(r"[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}")
PAN_PATTERN = re.compile(r"[A-Z]{5}\d{4}[A-Z]")


def validate_upload(file_name: str, size_bytes: int, max_mb: int = 15):
    """Check file type and size. Returns (is_valid, message)."""
    ext = Path(file_name).suffix.lower()
    if ext not in ALLOWED_EXTENSIONS:
        return False, f"Unsupported file type '{ext}'. Only PDF and DOCX are allowed."
    if size_bytes == 0:
        return False, "The file is empty."
    if size_bytes > max_mb * 1024 * 1024:
        return False, f"File is larger than the {max_mb} MB limit."
    return True, "File accepted."


def save_upload(file_name: str, file_bytes: bytes) -> Path:
    """Save an uploaded file in the uploads folder under a safe, unique name."""
    UPLOAD_DIR.mkdir(exist_ok=True)
    stem = re.sub(r"[^A-Za-z0-9_-]", "_", Path(file_name).stem)
    ext = Path(file_name).suffix.lower()
    target = UPLOAD_DIR / f"{int(time.time())}_{stem}{ext}"
    target.write_bytes(file_bytes)
    return target


def file_sha256(file_bytes: bytes) -> str:
    """Fingerprint of a file, used to recognise a document uploaded twice."""
    return hashlib.sha256(file_bytes).hexdigest()


def is_valid_cin(cin: str) -> bool:
    return bool(CIN_PATTERN.fullmatch((cin or "").strip().upper()))


def is_valid_pan(pan: str) -> bool:
    return bool(PAN_PATTERN.fullmatch((pan or "").strip().upper()))