"""Paths and constants. Everything lives under one local data folder."""
import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("EXPCLAIM_DATA", Path.home() / "ExpClaimData")).expanduser()
BACKLOG_START = (2026, 4)          # backlog mode starts April 2026
RETENTION_YEARS = 8                # flag (never delete) items older than this
PBKDF2_ITERATIONS = 600_000


def paths(data_dir: Path | None = None) -> dict:
    root = Path(data_dir or DATA_DIR)
    return {
        "root": root,
        "db": root / "expclaim.sqlite3",
        "files": root / "files",       # receipts, screenshots, statements: <yyyy>/<mm>/<sha256>.<ext>
        "reports": root / "reports",   # generated packs: <yyyy>-<mm>/...
        "secret": root / ".session_key",
    }
