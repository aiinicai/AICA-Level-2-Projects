"""Path validation and filesystem safety helpers (pathlib based, Windows aware)."""
from __future__ import annotations

import os
import stat
from pathlib import Path

FILE_ATTRIBUTE_HIDDEN = 0x2
FILE_ATTRIBUTE_SYSTEM = 0x4
FILE_ATTRIBUTE_REPARSE_POINT = 0x400
IO_REPARSE_TAG_MOUNT_POINT = 0xA0000003  # junctions / mounted folders
IO_REPARSE_TAG_SYMLINK = 0xA000000C

TEMP_PREFIXES = ("~$", ".~lock", "~wrl")
TEMP_SUFFIXES = (".tmp", ".temp", ".crdownload", ".part", ".partial", ".download", ".opdownload",
                 ".dvtmp", ".swp", ".bak~")
TEMP_NAMES = {"thumbs.db", "desktop.ini", ".ds_store"}


class PathValidationError(ValueError):
    """Raised with a user-friendly message when a path is not acceptable."""


def norm(p: Path | str) -> str:
    return os.path.normcase(os.path.abspath(str(p))).rstrip("\\/")


def is_within(child: Path | str, parent: Path | str) -> bool:
    c, p = norm(child), norm(parent)
    if c == p:
        return True
    try:
        return os.path.commonpath([c, p]) == p
    except ValueError:  # different drives
        return False


def system_paths() -> list[Path]:
    env = os.environ
    candidates = [env.get("SystemRoot") or env.get("WINDIR"), env.get("ProgramFiles"),
                  env.get("ProgramFiles(x86)"), env.get("ProgramData"), env.get("ProgramW6432")]
    out = []
    for c in candidates:
        if c:
            out.append(Path(c))
    return out


def is_temp_name(name: str) -> bool:
    low = name.lower()
    return low in TEMP_NAMES or low.startswith(TEMP_PREFIXES) or low.endswith(TEMP_SUFFIXES) \
        or ".dvtmp-" in low


def entry_attributes(st: os.stat_result) -> int:
    return getattr(st, "st_file_attributes", 0) or 0


def is_hidden(name: str, st: os.stat_result) -> bool:
    attrs = entry_attributes(st)
    return name.startswith(".") or bool(attrs & (FILE_ATTRIBUTE_HIDDEN | FILE_ATTRIBUTE_SYSTEM))


def is_link_or_junction(path_or_entry, st: os.stat_result | None = None) -> bool:
    """True for symbolic links, Windows junctions and shortcuts (.lnk files are reported separately)."""
    try:
        if hasattr(path_or_entry, "is_symlink") and path_or_entry.is_symlink():
            return True
        p = path_or_entry.path if hasattr(path_or_entry, "path") else str(path_or_entry)
        if hasattr(os.path, "isjunction") and os.path.isjunction(p):
            return True
        st = st or os.stat(p, follow_symlinks=False)
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    if entry_attributes(st) & FILE_ATTRIBUTE_REPARSE_POINT:
        tag = getattr(st, "st_reparse_tag", 0)
        return tag in (IO_REPARSE_TAG_MOUNT_POINT, IO_REPARSE_TAG_SYMLINK)
    return False


def fs_path(p: Path | str) -> str:
    """Return a path string usable for long (>260 char) Windows paths."""
    s = os.path.abspath(str(p))
    if os.name == "nt" and len(s) >= 240 and not s.startswith("\\\\?\\"):
        if s.startswith("\\\\"):
            return "\\\\?\\UNC\\" + s[2:]
        return "\\\\?\\" + s
    return s


def validate_source_folder(path: str | Path, app_root: Path | None = None,
                           protected: list[Path] | None = None,
                           sandbox: Path | None = None) -> Path:
    """Validate a folder for read-only scanning.

    ``sandbox`` is the designated demonstration sample directory inside the application
    data folder; it is the only application-managed location that may be scanned.
    """
    if path is None or not str(path).strip():
        raise PathValidationError("Please select a source folder.")
    p = Path(str(path).strip().strip('"')).expanduser()
    if not p.is_absolute():
        raise PathValidationError(f"Please enter a full folder path (for example D:\\Clients). Got: {p}")
    try:
        p = p.resolve(strict=False)
    except OSError as exc:
        raise PathValidationError(f"The folder path could not be resolved: {exc}") from exc
    if not p.exists():
        raise PathValidationError(f"The folder does not exist or is not currently accessible: {p}")
    if not p.is_dir():
        raise PathValidationError(f"The selected path is a file, not a folder: {p}")
    if not os.access(p, os.R_OK):
        raise PathValidationError(f"Permission denied: DocVault AI cannot read {p}")
    in_sandbox = bool(sandbox) and is_within(p, sandbox) and norm(p) != norm(sandbox.parent)
    if app_root and not in_sandbox and (is_within(p, app_root) or is_within(app_root, p)):
        raise PathValidationError(
            "The application data folder (database, logs, backups) cannot be scanned and must not be "
            "inside the selected folder. Choose a different folder.")
    for sp in system_paths():
        if is_within(p, sp):
            raise PathValidationError(f"System or application folders cannot be scanned: {sp}")
    for prot in protected or []:
        if prot and is_within(p, prot):
            raise PathValidationError(f"This folder is a protected location (for example a backup destination): {prot}")
    return p


def validate_destination(dest: str | Path, sources: list[Path], app_root: Path | None = None,
                         sandbox: Path | None = None) -> Path:
    if dest is None or not str(dest).strip():
        raise PathValidationError("Please select a destination folder.")
    d = Path(str(dest).strip().strip('"')).expanduser()
    if not d.is_absolute():
        raise PathValidationError("Please enter a full destination folder path.")
    d = d.resolve(strict=False)
    for s in sources:
        if is_within(d, s):
            raise PathValidationError(
                "The destination folder cannot be inside the source folder (this would copy the folder "
                f"into itself and cause re-processing loops).\nSource: {s}\nDestination: {d}")
        if is_within(s, d):
            raise PathValidationError(
                f"The source folder cannot be inside the destination folder.\nSource: {s}\nDestination: {d}")
    in_sandbox = bool(sandbox) and is_within(d, sandbox) and norm(d) != norm(sandbox)
    if app_root and not in_sandbox and is_within(d, app_root):
        raise PathValidationError("The destination cannot be inside the application data folder.")
    for sp in system_paths():
        if is_within(d, sp):
            raise PathValidationError(f"System folders cannot be used as a destination: {sp}")
    if d.exists() and not d.is_dir():
        raise PathValidationError(f"The destination path is a file, not a folder: {d}")
    probe_dir = d if d.exists() else next((a for a in d.parents if a.exists()), None)
    if probe_dir is None or not os.access(probe_dir, os.W_OK):
        raise PathValidationError(f"The destination is not writable: {d}")
    return d
