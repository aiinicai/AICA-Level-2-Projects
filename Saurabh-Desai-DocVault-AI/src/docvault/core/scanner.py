"""Read-only recursive folder scanner.

Never follows symbolic links, junctions or shortcuts. Never modifies anything.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

from ..util import ts_to_iso
from .pathsafe import is_hidden, is_link_or_junction, is_temp_name, is_within, norm

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".xlsx", ".csv", ".txt", ".jpg", ".jpeg", ".png", ".tif", ".tiff"}


@dataclass
class ScanOptions:
    recursive: bool = True
    include_hidden: bool = False
    skip_temp: bool = True
    max_file_size_mb: float = 100
    include_extensions: set[str] | None = None  # None/empty = inventory every extension
    excluded_extensions: set[str] = field(default_factory=set)
    excluded_folder_names: set[str] = field(default_factory=set)
    excluded_paths: list[Path] = field(default_factory=list)


@dataclass
class ScannedFile:
    path: Path
    root: Path
    relative_path: str
    name: str
    extension: str
    size: int
    created: str | None
    modified: str | None
    mtime_ns: int
    readonly: bool
    supported: bool
    oversize: bool = False


@dataclass
class ScanResult:
    root: Path
    files: list[ScannedFile] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    empty_folders: list[str] = field(default_factory=list)
    errors: list[tuple[str, str]] = field(default_factory=list)
    links_skipped: list[str] = field(default_factory=list)
    folders_scanned: int = 0
    cancelled: bool = False

    @property
    def total_size(self) -> int:
        return sum(f.size for f in self.files)


def options_from_settings(settings, recursive: bool = True, extra_excluded: list[Path] | None = None) -> ScanOptions:
    inc = settings.parse_ext_list(settings.get("include_extensions") or "")
    excluded = [Path(p) for p in (settings.get("excluded_paths") or [])]
    excluded += list(extra_excluded or [])
    return ScanOptions(
        recursive=recursive,
        include_hidden=bool(settings.get("include_hidden")),
        skip_temp=bool(settings.get("skip_temp_files")),
        max_file_size_mb=float(settings.get("max_file_size_mb") or 0),
        include_extensions=inc or None,
        excluded_extensions=settings.parse_ext_list(settings.get("excluded_extensions") or ""),
        excluded_folder_names=settings.parse_name_list(settings.get("excluded_folder_names") or ""),
        excluded_paths=excluded,
    )


def scan_folder(root: Path | str, options: ScanOptions | None = None, cancel=None, progress=None) -> ScanResult:
    options = options or ScanOptions()
    root = Path(root)
    result = ScanResult(root=root)
    excluded = [norm(p) for p in options.excluded_paths]
    max_bytes = int(options.max_file_size_mb * 1024 * 1024) if options.max_file_size_mb else 0
    stack = [root]
    while stack:
        if cancel is not None and cancel.is_set():
            result.cancelled = True
            break
        current = stack.pop()
        result.folders_scanned += 1
        try:
            with os.scandir(current) as it:
                entries = list(it)
        except PermissionError as exc:
            result.errors.append((str(current), f"Permission denied: {exc.strerror or exc}"))
            continue
        except FileNotFoundError:
            result.errors.append((str(current), "Folder no longer exists or became unavailable"))
            continue
        except OSError as exc:
            result.errors.append((str(current), f"Folder could not be read: {exc}"))
            continue
        if not entries and current != root:
            result.empty_folders.append(str(current))
        for entry in entries:
            p = Path(entry.path)
            if any(is_within(p, ex) for ex in excluded):
                result.skipped.append((entry.path, "excluded_path"))
                continue
            try:
                st = entry.stat(follow_symlinks=False)
            except OSError as exc:
                result.errors.append((entry.path, f"Cannot read file attributes: {exc}"))
                continue
            if is_link_or_junction(entry, st):
                result.links_skipped.append(entry.path)
                continue
            if not options.include_hidden and is_hidden(entry.name, st):
                result.skipped.append((entry.path, "hidden"))
                continue
            if entry.is_dir(follow_symlinks=False):
                if entry.name.lower() in options.excluded_folder_names:
                    result.skipped.append((entry.path, "excluded_folder"))
                    continue
                if options.recursive:
                    stack.append(p)
                continue
            if not entry.is_file(follow_symlinks=False):
                continue
            ext = p.suffix.lower()
            if options.skip_temp and is_temp_name(entry.name):
                result.skipped.append((entry.path, "temporary_file"))
                continue
            if ext == ".lnk":
                result.links_skipped.append(entry.path)
                continue
            if ext in options.excluded_extensions:
                result.skipped.append((entry.path, "excluded_extension"))
                continue
            if options.include_extensions and ext not in options.include_extensions:
                result.skipped.append((entry.path, "extension_filter"))
                continue
            created = getattr(st, "st_birthtime", None) or st.st_ctime
            sf = ScannedFile(
                path=p, root=root, relative_path=os.path.relpath(p, root), name=entry.name, extension=ext,
                size=st.st_size, created=ts_to_iso(created), modified=ts_to_iso(st.st_mtime),
                mtime_ns=st.st_mtime_ns, readonly=not os.access(p, os.W_OK),
                supported=ext in SUPPORTED_EXTENSIONS, oversize=bool(max_bytes and st.st_size > max_bytes))
            result.files.append(sf)
            if progress and len(result.files) % 50 == 0:
                progress(len(result.files), 0, f"Discovered {len(result.files)} files…")
    result.files.sort(key=lambda f: str(f.path).lower())
    return result
