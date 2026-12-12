"""Shared fixtures: generated dummy files and (optional) reference files."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

# Keep the tests away from the real user folder (%LOCALAPPDATA%\PayrollStudio):
# every run writes its database, logs and settings to a fresh temporary folder.
if "STUDIO_HOME" not in os.environ:
    import tempfile
    os.environ["STUDIO_HOME"] = tempfile.mkdtemp(prefix="studio_test_")

from core.config import load_profile  # noqa: E402
from core.ingest import build_table, load_workbook_bytes  # noqa: E402
from core.mapping import SourceInfo  # noqa: E402
from sample_data.generate import build_months, write_files  # noqa: E402


@pytest.fixture(scope="session")
def profile():
    return load_profile("payroll", synonyms={})


@pytest.fixture(scope="session")
def sample_files(tmp_path_factory) -> list[Path]:
    return write_files(tmp_path_factory.mktemp("sample"))


@pytest.fixture(scope="session")
def sample_months():
    return build_months()


def load_table(path: Path, profile, sheet: str | None = None, header_row: int | None = None):
    wb = load_workbook_bytes(path.name, path.read_bytes())
    sizes = wb.sheet_sizes()
    sh = sheet or max(sizes, key=sizes.get)
    return build_table(wb, sh, header_row, profile.period_synonyms, profile.sensitive_header_patterns)


def as_source(i: int, table) -> SourceInfo:
    return SourceInfo(f"s{i}", f"{table.file_name}", table.period_guess.period, table.columns)


@pytest.fixture(scope="session")
def sample_tables(sample_files, profile):
    return [load_table(p, profile) for p in sample_files]


def _ref_dir() -> Path | None:
    candidates = [os.environ.get("STUDIO_REF_DIR"), str(ROOT / "tests" / "reference")]
    for c in candidates:
        if c and (Path(c) / "Apr26.xlsx").exists() and (Path(c) / "May26.xlsx").exists():
            return Path(c)
    return None


@pytest.fixture(scope="session")
def ref_tables(profile):
    d = _ref_dir()
    if d is None:
        pytest.skip("Reference files not found: set STUDIO_REF_DIR to the folder with Apr26.xlsx and May26.xlsx")
    return load_table(d / "Apr26.xlsx", profile), load_table(d / "May26.xlsx", profile)
