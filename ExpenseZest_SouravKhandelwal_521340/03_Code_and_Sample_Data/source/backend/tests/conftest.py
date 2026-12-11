import os
import sys
import tempfile
from pathlib import Path

_TMP = tempfile.mkdtemp(prefix="ez_test_")
os.environ["EZ_DATA_DIR"] = _TMP
os.environ["EZ_DATABASE_URL"] = f"sqlite:///{Path(_TMP, 'test.db').as_posix()}"
os.environ["EZ_SECRET_KEY"] = "test-secret"
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pytest  # noqa: E402
from alembic import command  # noqa: E402
from alembic.config import Config  # noqa: E402

from expensezest.db import SessionLocal  # noqa: E402
from expensezest.models import Branch, User  # noqa: E402
from expensezest.reference_data import seed_reference  # noqa: E402
from expensezest.security import hash_password  # noqa: E402

PASSWORD = "Test-Password-1"


@pytest.fixture(scope="session", autouse=True)
def database():
    cfg = Config(str(ROOT / "alembic.ini"))
    cfg.set_main_option("script_location", str(ROOT / "migrations"))
    command.upgrade(cfg, "head")
    db = SessionLocal()
    seed_reference(db)
    # Two-branch organization used to test the inter-branch Tally vouchers
    gur = Branch(name="Gurgaon", tally_company="Test Org (Gurgaon)", voucher_type="Journal Gurgaon",
                 inter_branch_ledger="Gurgaon Branch", is_payment_branch=True)
    blr = Branch(name="Bangalore", tally_company="Test Org (Bangalore)", voucher_type="Journal Bangalore",
                 inter_branch_ledger="Bangalore Branch")
    db.add_all([gur, blr])
    db.flush()
    from expensezest.settings_store import set_setting
    set_setting(db, "org.name", "Test Org")
    set_setting(db, "setup.complete", "1")
    people = [
        ("t.director", "Test Director", gur, "employee", True, False, "Director Gurgaon"),
        ("t.manager", "Test Manager", blr, "employee", False, False, "Director Bangalore"),
        ("t.emp", "Test Employee", gur, "employee", False, False, "Team Gurgaon"),
        ("t.blr", "Test Bangalore", blr, "employee", False, True, "Team Bangalore"),
        ("t.ap", "Test AP", gur, "employee,ap", False, False, "Finance"),
        ("t.admin", "Test Admin", gur, "admin", False, False, ""),
    ]
    users = {}
    for u, n, b, roles, d, s, cc in people:
        users[u] = User(username=u, full_name=n, email=f"{u}@example.com", roles=roles, branch_id=b.id,
                        is_director=d, is_short_term=s, cost_centre=cc,
                        password_hash=hash_password(PASSWORD), must_change_password=False)
        db.add(users[u])
    db.flush()
    users["t.director"].manager_id = users["t.director"].id
    users["t.manager"].manager_id = users["t.director"].id
    users["t.emp"].manager_id = users["t.manager"].id
    users["t.blr"].manager_id = users["t.manager"].id
    users["t.ap"].manager_id = users["t.director"].id
    from expensezest.models import ExpenseType
    ledgers = {"Mobile data plan": ("Telecom Expenses- Reimbursement", "telecom"),
               "Telecom calls": ("Telecom Expenses- Reimbursement", "telecom"),
               "Broadband (Internet)": ("IT Reimbursements", "internet"),
               "Broadband installation": ("IT Reimbursements", "internet")}
    for et in db.query(ExpenseType).all():
        if et.name in ledgers:
            et.ledger_name, et.bill_suffix = ledgers[et.name]
        if not et.ledger_name:
            et.ledger_name = f"{et.name} Ledger"
    db.commit()
    db.close()
    yield


@pytest.fixture
def db():
    s = SessionLocal()
    yield s
    s.rollback()
    s.close()
