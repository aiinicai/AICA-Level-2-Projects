from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# Private app-data folder for the whole test session: tests never touch the real %APPDATA%.
_HOME = tempfile.mkdtemp(prefix="medcompare_test_home_")
os.environ["MEDCOMPARE_HOME"] = _HOME
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
os.environ.setdefault("MPLBACKEND", "Agg")


@pytest.fixture(scope="session", autouse=True)
def _offline_guard():
    from core import netguard

    netguard.install()
    yield


@pytest.fixture(scope="session")
def fixtures_dir(tmp_path_factory) -> Path:
    from tests.make_fixtures import generate_dataset

    out = tmp_path_factory.mktemp("fixtures")
    generate_dataset(out, n_scans=int(os.environ.get("MEDCOMPARE_TEST_SCANS", "6")))
    return out


@pytest.fixture(scope="session")
def settings():
    from core.settings import Settings

    return Settings()


@pytest.fixture(scope="session")
def processed(fixtures_dir, settings):
    """Pipeline results for every non-locked fixture, computed once per session."""
    from core.pipeline import process_file
    from tests.evaluate import load_truth

    results = {}
    for pdf in sorted(fixtures_dir.glob("*.pdf")):
        t = load_truth(pdf)
        if t["kind"] == "locked":
            continue
        results[pdf.name] = (process_file(str(pdf), None, settings), t)
    return results
