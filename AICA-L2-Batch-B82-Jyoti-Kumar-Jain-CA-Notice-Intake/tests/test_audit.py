import pytest
from django.db import connection, transaction
from django.db.utils import DatabaseError

from apps.audit.models import AuditLog, verify_chain
from apps.core.middleware import acting_as
from apps.masters.models import Group

pytestmark = pytest.mark.django_db


def test_create_and_update_are_audited_with_diff(people):
    with acting_as(people["p1"]):
        g = Group.objects.create(code="AUD", name="Audit Group")
        g.name = "Renamed"
        g.save()
    rows = AuditLog.objects.filter(object_type="masters.group", object_id=str(g.pk)).order_by("id")
    assert [r.action for r in rows] == ["CREATE", "UPDATE"]
    assert rows[1].diff["name"] == ["Audit Group", "Renamed"]
    assert rows[1].user == people["p1"]


def test_audit_rows_cannot_be_changed_in_app(people):
    with acting_as(people["p1"]):
        Group.objects.create(code="AUD2", name="x")
    row = AuditLog.objects.latest("id")
    with pytest.raises(PermissionError):
        row.save()
    with pytest.raises(PermissionError):
        row.delete()


@pytest.mark.parametrize("sql", ["UPDATE audit_auditlog SET action='X'", "DELETE FROM audit_auditlog",
                                 "TRUNCATE audit_auditlog"])
def test_database_blocks_update_delete_truncate(people, sql):
    if sql.startswith("TRUNCATE") and connection.vendor != "postgresql":
        pytest.skip("SQLite has no TRUNCATE statement")
    with acting_as(people["p1"]):
        Group.objects.create(code="AUD3", name="x")
    with pytest.raises(DatabaseError, match="append-only"):
        with transaction.atomic(), connection.cursor() as c:
            c.execute(sql)


def test_hash_chain_detects_tampering(people):
    with acting_as(people["p1"]):
        for i in range(3):
            Group.objects.create(code=f"H{i}", name="x")
    assert verify_chain() == (True, None)
    target = AuditLog.objects.order_by("id")[1]
    with connection.cursor() as c:
        if connection.vendor == "postgresql":
            c.execute("ALTER TABLE audit_auditlog DISABLE TRIGGER audit_log_no_update")
            c.execute("UPDATE audit_auditlog SET reason='forged' WHERE id=%s", [target.id])
            c.execute("ALTER TABLE audit_auditlog ENABLE TRIGGER audit_log_no_update")
        else:  # SQLite: drop and re-create the trigger around the forged edit
            c.execute("DROP TRIGGER audit_log_no_update")
            c.execute("UPDATE audit_auditlog SET reason='forged' WHERE id=%s", [target.id])
            c.execute("CREATE TRIGGER audit_log_no_update BEFORE UPDATE ON audit_auditlog "
                      "BEGIN SELECT RAISE(ABORT, 'audit_auditlog is append-only'); END;")
    ok, bad = verify_chain()
    assert not ok and bad == target.id


def test_password_never_in_audit(people):
    u = people["j1"]
    u.set_password("Another-Synthetic-Pass-7")
    u.save()
    for row in AuditLog.objects.filter(object_type="accounts.user"):
        assert "password" not in row.diff
