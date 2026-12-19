import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from expclaim import db, sample  # noqa: E402
from expclaim.config import paths  # noqa: E402


@pytest.fixture
def demo(tmp_path):
    """A seeded data folder (November 2026 sample) and an open connection."""
    sample.seed(tmp_path / "data")
    p = paths(tmp_path / "data")
    con = db.connect(p["db"])
    yield p, con
    con.close()


@pytest.fixture
def empty(tmp_path):
    p = paths(tmp_path / "data")
    con = db.init_db(p["db"])
    yield p, con
    con.close()
