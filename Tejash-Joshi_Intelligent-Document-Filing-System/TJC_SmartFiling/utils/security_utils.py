"""Path safety, filename safety and spreadsheet-injection protection."""
from __future__ import annotations

import hashlib
import os
import re
import stat
from pathlib import Path

WINDOWS_RESERVED = {"CON", "PRN", "AUX", "NUL", *(f"COM{i}" for i in range(1, 10)), *(f"LPT{i}" for i in range(1, 10))}
_INVALID = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def sanitize_component(name: str, max_len: int = 80) -> str:
    """Make a single path component / filename piece safe for Windows."""
    s = _INVALID.sub("_", name or "")
    s = re.sub(r"\s+", " ", s).strip(" .")
    s = re.sub(r"_{2,}", "_", s)
    if s.upper().split(".")[0] in WINDOWS_RESERVED:
        s = "_" + s
    return s[:max_len].rstrip(" .")


def is_reparse_point(path: Path) -> bool:
    """True for symlinks and Windows directory junctions."""
    try:
        if path.is_symlink():
            return True
        st = os.lstat(path)
        attrs = getattr(st, "st_file_attributes", 0)
        return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0x400))
    except OSError:
        return False


def has_reparse_in_chain(path: Path, stop_at: Path) -> bool:
    """Check path and every parent up to (and including) stop_at for symlinks/junctions."""
    p = Path(path)
    stop = Path(os.path.abspath(stop_at))
    cur = Path(os.path.abspath(p))
    while True:
        if cur.exists() and is_reparse_point(cur):
            return True
        if cur == stop or cur.parent == cur:
            return False
        cur = cur.parent


def is_within(path: Path, root: Path) -> bool:
    """True if resolved path is inside resolved root (prevents ../ traversal)."""
    try:
        p = Path(os.path.realpath(path))
        r = Path(os.path.realpath(root))
        p.relative_to(r)
        return True
    except (ValueError, OSError):
        return False


def sha256_file(path: Path, chunk: int = 1024 * 1024) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            b = f.read(chunk)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def same_volume(a: Path, b: Path) -> bool:
    if os.name == "nt":
        return os.path.splitdrive(os.path.abspath(a))[0].upper() == os.path.splitdrive(os.path.abspath(b))[0].upper() \
            and not os.path.abspath(a).startswith("\\\\")
    try:
        return os.stat(a).st_dev == os.stat(b).st_dev
    except OSError:
        return False


def excel_safe(value):
    """Neutralise spreadsheet formula injection for text taken from documents."""
    if isinstance(value, str):
        v = value.replace("\x00", "")
        if v and v[0] in ("=", "+", "-", "@", "\t", "\r"):
            return "'" + v
        return v
    return value


_SECRET_PATTERNS = [
    (re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"), "<GSTIN>"),
    (re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b"), "<PAN>"),
    (re.compile(r"\b\d{9,18}\b"), "<NUM>"),
]


def redact(text: str) -> str:
    for rx, rep in _SECRET_PATTERNS:
        text = rx.sub(rep, text)
    return text
