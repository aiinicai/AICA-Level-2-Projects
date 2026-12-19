"""OneDrive / Google Drive detection and 'is this file safe to touch now?' checks."""
from __future__ import annotations
import os, time
from pathlib import Path

# Windows file attributes used by cloud placeholders (reading them would trigger a download)
FILE_ATTRIBUTE_OFFLINE = 0x1000
FILE_ATTRIBUTE_RECALL_ON_OPEN = 0x40000
FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x400000
CLOUD_ONLY_MASK = FILE_ATTRIBUTE_OFFLINE | FILE_ATTRIBUTE_RECALL_ON_OPEN | FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS


def detect_sync_roots(extra: list[str] | None = None) -> list[str]:
    roots: list[str] = []
    for var in ("OneDrive", "OneDriveCommercial", "OneDriveConsumer"):
        v = os.environ.get(var)
        if v and Path(v).exists():
            roots.append(os.path.normcase(os.path.abspath(v)))
    home = Path.home()
    for p in home.glob("OneDrive*"):
        roots.append(os.path.normcase(str(p)))
    for p in (home / "Google Drive", home / "My Drive", Path("G:/My Drive"), Path("G:/Shared drives")):
        if p.exists():
            roots.append(os.path.normcase(str(p)))
    for p in home.glob("Google Drive*"):
        roots.append(os.path.normcase(str(p)))
    for e in extra or []:
        roots.append(os.path.normcase(os.path.abspath(e)))
    return sorted(set(roots))


def in_sync_root(path: str, roots: list[str]) -> str | None:
    p = os.path.normcase(os.path.abspath(path))
    for r in roots:
        if p == r or p.startswith(r + os.sep):
            return r
    return None


def is_cloud_placeholder(attrs: int) -> bool:
    return bool(attrs & CLOUD_ONLY_MASK)


def is_locked(path: str) -> bool:
    """On Windows, renaming a file onto itself fails if another process holds it open."""
    try:
        os.rename(path, path)
        return False
    except FileNotFoundError:
        return False
    except OSError:
        return True


def busy_reason(path: str, cfg: dict, roots: list[str] | None = None) -> str | None:
    """Return a human-readable reason if the file must be skipped now, else None."""
    try:
        st = os.stat(path)
    except OSError as e:
        return f"cannot stat: {e}"
    attrs = getattr(st, "st_file_attributes", 0)
    if is_cloud_placeholder(attrs):
        return "cloud-only placeholder (not downloaded)"
    roots = roots if roots is not None else detect_sync_roots(cfg["cloud"].get("extra_sync_roots"))
    if in_sync_root(path, roots) and (time.time() - st.st_mtime) < cfg["cloud"]["skip_recent_seconds"]:
        return "recently modified inside a cloud-synced folder (sync may be in progress)"
    if is_locked(path):
        return "file is locked by another process"
    return None
