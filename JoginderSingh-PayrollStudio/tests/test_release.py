"""Release packaging: the zip holds the program and never any user or runtime data."""

from __future__ import annotations

import zipfile
from pathlib import PurePosixPath

import pytest

from core import __version__
from tools.make_release import build, included

P = PurePosixPath


@pytest.mark.parametrize("path", [
    "data/studio.duckdb", "data/upload/Apr26.xlsx", "logs/studio.log", "logs/studio.log.1",
    "config/app_settings.json", "config/templates/My template.json",
    "tests/reference/Apr26.xlsx", "tests/reference/May26.xlsx",
    "sample_data/files/Apr25.xlsx", "sample_data/files/Salary_2025_06.csv",
    "sample_data/files_sales/Sales_Apr25.xlsx", "dist/PayrollStudio-0.9.zip",
    "wheelhouse/pandas-3.1.2-cp313-cp313-win_amd64.whl", ".claude/launch.json",
    "core/__pycache__/report.cpython-315.pyc", ".pytest_cache/v/cache/nodeids",
    "May26.xlsx", "exports/Payroll report.pptx", "Payroll comparison.pdf", "report.html",
])
def test_runtime_and_personal_data_excluded(path):
    assert not included(P(path))


@pytest.mark.parametrize("path", [
    "app.py", "run.bat", "run_tests.bat", "make_wheelhouse.bat", "README.md",
    "requirements.txt", "requirements.lock.txt", ".streamlit/config.toml", ".gitignore",
    "config/profiles/payroll.json", "config/profiles/generic.json", "config/synonyms.json",
    "config/rules/payroll.json", "core/report.py", "exports/pptx_report.py", "ui/pages/reports.py",
    "sample_data/generate.py", "sample_data/generate_sales.py", "tests/test_release.py",
    "tools/make_release.py",
])
def test_program_files_included(path):
    assert included(P(path))


def test_wheelhouse_only_when_asked():
    whl = P("wheelhouse/numpy-2.5.5-cp313-cp313-win_amd64.whl")
    assert not included(whl) and included(whl, with_wheelhouse=True)


def test_release_zip_contents(tmp_path):
    path = build(tmp_path)
    assert path.name == f"PayrollStudio-{__version__}.zip"
    with zipfile.ZipFile(path) as z:
        assert z.testzip() is None
        names = z.namelist()
    top = f"PayrollStudio-{__version__}/"
    assert all(n.startswith(top) for n in names)
    rel = {n[len(top):] for n in names}
    for must in ("app.py", "run.bat", "requirements.lock.txt", "README.md", ".streamlit/config.toml",
                 "core/__init__.py", "tools/make_release.py", "sample_data/generate.py"):
        assert must in rel, must
    banned = ("data/", "logs/", "dist/", "wheelhouse/", "tests/reference/", "config/templates/",
              "sample_data/files", ".claude/")
    assert not [r for r in rel if r.startswith(banned)]
    assert "config/app_settings.json" not in rel
    assert not [r for r in rel if r.lower().endswith((".xlsx", ".xls", ".csv", ".duckdb", ".log", ".pyc"))]
