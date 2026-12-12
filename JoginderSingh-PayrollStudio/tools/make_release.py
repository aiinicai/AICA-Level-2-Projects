"""Build the release zip: dist/PayrollStudio-<version>.zip

Only source code, shipped configuration, the dummy-data generators, tests and
launchers go in. Everything a user creates at run time - uploaded data, the
local database, logs, the app password, saved mapping templates, generated
sample files and the reference workbooks - is left out.

Usage:
    python tools/make_release.py                    # without wheelhouse
    python tools/make_release.py --with-wheelhouse  # include .\\wheelhouse for offline installs
"""

from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path, PurePosixPath

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from core import __version__  # noqa: E402

# Folder names skipped wherever they appear.
SKIP_DIRS = {"__pycache__", ".pytest_cache", ".git", ".venv", "venv", ".claude", ".idea", ".vscode"}
# Paths (relative, POSIX style) skipped with everything below them.
SKIP_PATHS = {"data", "logs", "dist", "build", "wheelhouse", "tests/reference", "config/templates",
              "config/app_settings.json"}
# Path prefixes skipped (generated sample files: sample_data/files, sample_data/files_sales, ...).
SKIP_PREFIXES = ("sample_data/files",)
SKIP_FILES = {"config/app_settings.json"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".log", ".duckdb", ".wal", ".tmp", ".bak"}
# Spreadsheets are only allowed in the wheelhouse-free source tree if a test fixture needs them;
# none does, so any workbook found is treated as data and left out.
DATA_SUFFIXES = {".xlsx", ".xls", ".xlsm", ".csv", ".pptx", ".pdf", ".html"}


def included(rel: PurePosixPath, with_wheelhouse: bool = False) -> bool:
    """Whether a file (path relative to the project root) belongs in the release."""
    s = rel.as_posix()
    if any(part in SKIP_DIRS for part in rel.parts):
        return False
    if s in SKIP_FILES or rel.suffix.lower() in SKIP_SUFFIXES:
        return False
    if with_wheelhouse and rel.parts[0] == "wheelhouse":
        return True
    if any(s == p or s.startswith(p + "/") for p in SKIP_PATHS):
        return False
    if s.startswith(SKIP_PREFIXES):
        return False
    if rel.suffix.lower() in DATA_SUFFIXES:
        return False
    return True


def release_files(root: Path = ROOT, with_wheelhouse: bool = False) -> list[PurePosixPath]:
    out = []
    for p in sorted(root.rglob("*")):
        if p.is_file():
            rel = PurePosixPath(p.relative_to(root).as_posix())
            if included(rel, with_wheelhouse):
                out.append(rel)
    return out


def build(dest_dir: Path | None = None, with_wheelhouse: bool = False, root: Path = ROOT) -> Path:
    """Write the zip and return its path."""
    dest_dir = dest_dir or (root / "dist")
    dest_dir.mkdir(parents=True, exist_ok=True)
    name = f"PayrollStudio-{__version__}"
    target = dest_dir / f"{name}.zip"
    files = release_files(root, with_wheelhouse)
    with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for rel in files:
            z.write(root / Path(*rel.parts), f"{name}/{rel.as_posix()}")
    return target


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--with-wheelhouse", action="store_true",
                    help="include the wheelhouse folder (built by make_wheelhouse.bat)")
    ap.add_argument("--out", type=Path, default=None, help="output folder (default: dist)")
    args = ap.parse_args()
    if args.with_wheelhouse and not (ROOT / "wheelhouse").is_dir():
        ap.error("no wheelhouse folder - run make_wheelhouse.bat first")
    path = build(args.out, args.with_wheelhouse)
    with zipfile.ZipFile(path) as z:
        n = len(z.namelist())
    print(f"Wrote {path} ({n} files, {path.stat().st_size / 1024:,.0f} KB)")


if __name__ == "__main__":
    main()
