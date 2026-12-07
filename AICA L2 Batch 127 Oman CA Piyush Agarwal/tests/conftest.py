import os
import sys
from datetime import date, timedelta

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

import database  # noqa: E402
from app import create_app  # noqa: E402


@pytest.fixture
def app(tmp_path):
    """A fresh app on a temporary database and outbox, with mock data loaded."""
    application = create_app({
        "TESTING": True,
        "SECRET_KEY": "test",
        "DATABASE_PATH": str(tmp_path / "test.db"),
        "OUTBOX_PATH": str(tmp_path / "outbox"),
    })
    return application


@pytest.fixture
def conn(app):
    connection = database.get_connection(app.config["DATABASE_PATH"])
    yield connection
    connection.close()


@pytest.fixture
def outbox(app):
    return app.config["OUTBOX_PATH"]


@pytest.fixture
def client(app):
    test_client = app.test_client()
    test_client.post("/login")
    return test_client


@pytest.fixture
def transport():
    """A valid set of transport fields with an arrival date one week ahead."""
    return {
        "transporter_name": "Test Haulage",
        "truck_number": "ABC 1234",
        "trailer_number": "TR-55",
        "driver_name": "Test Driver",
        "driver_phone": "+96891234567",
        "driver_licence": "LIC-777",
        "expected_arrival": (date.today() + timedelta(days=7)).isoformat(),
    }
