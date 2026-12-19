"""SHA-256 hashing and file-stability checks (read-only)."""
from __future__ import annotations

import hashlib
import os
import time
from pathlib import Path

from .pathsafe import fs_path

CHUNK = 1024 * 1024


class OperationCancelled(Exception):
    pass


class FileChangedDuringProcessing(Exception):
    pass


def sha256_file(path: Path | str, cancel=None) -> str:
    h = hashlib.sha256()
    with open(fs_path(path), "rb") as f:
        while True:
            if cancel is not None and cancel.is_set():
                raise OperationCancelled()
            chunk = f.read(CHUNK)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def signature(path: Path | str) -> tuple[int, int]:
    st = os.stat(fs_path(path))
    return st.st_size, st.st_mtime_ns


def sha256_checked(path: Path | str, cancel=None) -> str:
    """Hash a file and confirm it did not change while being read."""
    before = signature(path)
    digest = sha256_file(path, cancel)
    after = signature(path)
    if before != after:
        raise FileChangedDuringProcessing(f"File changed while being processed: {path}")
    return digest


def is_file_stable(path: Path | str, wait_seconds: float = 1.0) -> bool:
    """True if size and modification time are unchanged across ``wait_seconds`` and the file can be opened."""
    try:
        first = signature(path)
        if wait_seconds > 0:
            time.sleep(wait_seconds)
        second = signature(path)
        if first != second:
            return False
        with open(fs_path(path), "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False
