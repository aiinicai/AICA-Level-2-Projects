"""Shared test fixtures: users with different rights, a company, sample file paths."""
from pathlib import Path

import pytest
from django.contrib.auth.models import Permission, User

from core.models import Right, UserCompanyAccess
from masters.models import Company

SAMPLES = Path(__file__).resolve().parent.parent / "sample_data"


@pytest.fixture(autouse=True)
def isolated_folders(settings, tmp_path):
    """Keep uploads, archives and backups of tests out of the real data folder."""
    settings.MEDIA_ROOT = tmp_path / "media"
    settings.ARCHIVE_ROOT = tmp_path / "archive"
    settings.IMPORT_TMP = tmp_path / "tmp_imports"
    settings.DATA_DIR = tmp_path
    return tmp_path


def make_user(username, rights=(), admin=False, companies=()):
    u = User.objects.create_user(username, password="Strong-pass-123", is_superuser=admin, is_staff=admin)
    if rights:
        u.user_permissions.set(Permission.objects.filter(content_type__app_label="core", codename__in=rights))
    for c in companies:
        UserCompanyAccess.objects.create(user=u, company=c)
    return User.objects.get(pk=u.pk)      # fresh copy: permission cache empty


@pytest.fixture
def company(db):
    return Company.objects.create(code="DEMOTECH", name="DEMOTECH DATA SOLUTIONS PRIVATE LIMITED", short_name="DEMOTECH",
                                  pan="AABCD1234E", gstin="06AABCD1234E1ZC")


@pytest.fixture
def other_company(db):
    return Company.objects.create(code="ACME", name="ACME PRIVATE LIMITED")


@pytest.fixture
def admin_user(db):
    return make_user("admin", admin=True)


@pytest.fixture
def operator(db, company):
    return make_user("operator", Right.preset("operator"), companies=[company])


@pytest.fixture
def viewer(db, company):
    return make_user("viewer", Right.preset("viewer"), companies=[company])


@pytest.fixture
def master_editor(db, company):
    return make_user("editor", Right.preset("operator") + ["edit_masters"], companies=[company])


@pytest.fixture
def login(client):
    def _login(user):
        client.force_login(user)
        return client
    return _login


# The sample files hold personal data and are not shipped in the zip. Tests that read a sample
# which is not in sample_data/ are skipped (put the files back to run them).
SAMPLE_FILES = ["Standup_Pointers.docx", "Daily_Update_export_from_chat.docx", "Attendance_format.xlsx",
                "Client_Master.xlsx", "Employees_master_format.xlsx"]


def pytest_collection_modifyitems(config, items):
    missing = [n for n in SAMPLE_FILES if not (SAMPLES / n).exists()]
    if not missing:
        return
    cache = {}
    for item in items:
        path = Path(str(item.fspath))
        src = cache.setdefault(path, path.read_text(encoding="utf-8"))
        if any(n in src for n in missing) or ("Standup_Pointers.docx" in missing and "import SAMPLE" in src):
            item.add_marker(pytest.mark.skip(reason="sample file not in sample_data/"))
