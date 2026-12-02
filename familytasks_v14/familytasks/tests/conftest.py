import importlib
import os
import sys
import tempfile

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture()
def client():
    """A fresh app + empty database per test (background scheduler off; tests call tick/process directly)."""
    tmp = tempfile.mkdtemp()
    os.environ["FAMILYTASKS_DB"] = os.path.join(tmp, "t.db")
    os.environ["FAMILYTASKS_NO_SCHEDULER"] = "1"
    from app import db, main
    importlib.reload(db)
    importlib.reload(main)
    from fastapi.testclient import TestClient
    with TestClient(main.app) as c:
        yield c
