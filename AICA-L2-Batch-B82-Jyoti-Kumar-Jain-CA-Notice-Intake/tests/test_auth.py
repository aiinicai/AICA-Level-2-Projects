import time

import pytest
from django.urls import reverse

from apps.accounts.models import LoginHistory, User
from apps.audit.models import AuditLog
from apps.core.permissions import has_cap

from .conftest import PW, make_user

pytestmark = pytest.mark.django_db


def test_login_required_redirect(client):
    r = client.get("/cases/")
    assert r.status_code == 302 and r.url.startswith(reverse("login"))


def test_successful_login_records_history(client, people):
    r = client.post(reverse("login"), {"username": "j1", "password": PW})
    assert r.status_code == 302
    assert LoginHistory.objects.filter(user=people["j1"], event="LOGIN", success=True).exists()
    assert AuditLog.objects.filter(action="LOGIN", object_id=str(people["j1"].pk)).exists()


def test_lockout_after_five_failures(client, people, settings):
    for _ in range(settings.CA_LOCKOUT_ATTEMPTS):
        client.post(reverse("login"), {"username": "j1", "password": "wrong-password-x"})
    u = User.objects.get(username="j1")
    assert u.is_locked()
    r = client.post(reverse("login"), {"username": "j1", "password": PW})
    assert r.status_code == 200 and b"locked until" in r.content
    assert LoginHistory.objects.filter(username_tried="j1", success=False).count() >= 5
    u.clear_failures()
    r = client.post(reverse("login"), {"username": "j1", "password": PW})
    assert r.status_code == 302


def test_idle_timeout_logs_out(login, people, settings):
    c = login(people["j1"])
    s = c.session
    s["ca_last_activity"] = time.time() - settings.CA_IDLE_TIMEOUT_MINUTES * 60 - 5
    s.save()
    r = c.get("/")
    assert r.status_code == 302 and reverse("login") in r.url
    assert LoginHistory.objects.filter(user=people["j1"], event="TIMEOUT").exists()


def test_absolute_timeout(login, people, settings):
    c = login(people["j1"])
    s = c.session
    s["ca_login_at"] = time.time() - settings.CA_ABSOLUTE_TIMEOUT_HOURS * 3600 - 5
    s.save()
    assert c.get("/").status_code == 302


def test_role_defaults_and_overrides(people):
    j = people["j1"]
    assert has_cap(j, "download_documents")  # answer 18: all can download
    assert not has_cap(j, "allot_tasks")
    j.perm_overrides = {"allot_tasks": True, "download_documents": False}
    j.save()
    assert has_cap(j, "allot_tasks") and not has_cap(j, "download_documents")
    assert has_cap(people["p1"], "manage_users")  # admin flag on a partner
    assert not has_cap(people["p2"], "manage_users")


def test_admin_user_form_rules(login, people):
    c = login(people["p1"])
    r = c.post(reverse("user_new"), {"username": "x1", "role": "JUNIOR", "is_admin": "on", "password": "short",
                                     "is_active": "on"})
    assert r.status_code == 200
    assert not User.objects.filter(username="x1").exists()
    r = c.post(reverse("user_new"), {"username": "newpartner", "role": "PARTNER", "is_active": "on",
                                     "password": "A-Long-Synthetic-Pass-1"})
    assert r.status_code == 302
    assert User.objects.get(username="newpartner").all_groups_visibility is True


def test_non_admin_cannot_manage_users(login, people):
    assert login(people["p2"]).get(reverse("user_list")).status_code == 403


def test_password_min_length(people):
    from django.contrib.auth.password_validation import validate_password
    from django.core.exceptions import ValidationError
    with pytest.raises(ValidationError):
        validate_password("Short1!", people["j1"])
    make_user("ok", "JUNIOR")
