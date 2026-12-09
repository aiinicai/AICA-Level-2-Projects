"""Backup, pruning and restore round-trip (SQLite; PostgreSQL uses pg_dump/pg_restore)."""
import datetime
import zipfile

import pytest
from django.utils import timezone

from core import backup as bk
from core.models import AppSetting, BackupRecord
from masters.models import Company


@pytest.fixture
def backup_dir(tmp_path, db):
    s = AppSetting.get()
    s.backup_folder = str(tmp_path / "backups")
    s.backup_keep = 3
    s.save()
    return tmp_path / "backups"


@pytest.mark.django_db(transaction=True)
def test_backup_and_restore_round_trip(backup_dir, admin_user):
    Company.objects.create(code="KEEP", name="Kept Company")
    rec = bk.make_backup("manual", admin_user)
    assert rec.ok, rec.message
    with zipfile.ZipFile(rec.file) as z:
        names = set(z.namelist())
        assert "manifest.json" in names and ({"database.sqlite3", "database.dump"} & names)

    Company.objects.create(code="LATER", name="Added after the backup")
    Company.objects.filter(code="KEEP").delete()

    pre = bk.restore(rec.file, admin_user)
    assert pre.ok
    assert set(Company.objects.values_list("code", flat=True)) == {"KEEP"}
    assert BackupRecord.objects.filter(kind="restore").exists()
    # The safety backup still holds the data from just before the restore.
    with zipfile.ZipFile(pre.file) as z:
        assert {"database.sqlite3", "database.dump"} & set(z.namelist())


@pytest.mark.django_db(transaction=True)
def test_only_newest_backups_are_kept(backup_dir):
    for i in range(5):
        (backup_dir).mkdir(exist_ok=True)
        (backup_dir / f"{bk.PREFIX}2026-01-0{i + 1}_000000.zip").write_bytes(b"old")
    bk.make_backup("manual")
    files = sorted(p.name for p in backup_dir.glob("*.zip"))
    assert len(files) == 3
    assert files[0] == f"{bk.PREFIX}2026-01-04_000000.zip"


@pytest.mark.django_db
def test_restore_rejects_other_files(backup_dir, tmp_path):
    bad = tmp_path / "x.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("hello.txt", "hi")
    with pytest.raises(bk.BackupError, match="not an Upasthiti backup"):
        bk.restore(bad)


@pytest.mark.django_db
def test_backup_due_logic(backup_dir):
    assert bk.backup_due()                               # never backed up
    BackupRecord.objects.create(kind="auto", ok=True)
    noon = timezone.localtime().replace(hour=12)
    s = AppSetting.get()
    s.backup_hour = 19
    s.save()
    assert not bk.backup_due(noon)                       # recent backup, before backup hour
    old = BackupRecord.objects.get()
    BackupRecord.objects.filter(pk=old.pk).update(at=timezone.now() - datetime.timedelta(hours=48))
    assert bk.backup_due(noon)                           # more than 24 hours old


@pytest.mark.django_db
def test_bad_backup_folder_is_reported(db, tmp_path):
    s = AppSetting.get()
    blocker = tmp_path / "file"
    blocker.write_text("x")
    s.backup_folder = str(blocker / "sub")               # can't create a folder inside a file
    s.save()
    rec = bk.make_backup("manual")
    assert not rec.ok and rec.message
