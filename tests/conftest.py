import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("AIDW_HOME", str(tmp_path / "home"))
    return tmp_path / "home"
