import pytest
from django.template import Context, Template
from django.urls import reverse

from apps.core.templatetags.ca_format import inr

from .conftest import d

pytestmark = pytest.mark.django_db


def test_inr_grouping():
    assert inr("12345678.5") == "1,23,45,678.50"
    assert inr(999) == "999.00"
    assert inr(-100000) == "-1,00,000.00"
    assert inr(None) == ""


def test_date_format_is_dd_mm_yyyy():
    import datetime as dt
    out = Template("{{ x|date }}").render(Context({"x": dt.date(2026, 12, 5)}))
    assert out == "05-12-2026"


def test_tiles_count_correctly(login, task_factory, people):
    task_factory(statutory_deadline=d(-2), title="late")
    task_factory(statutory_deadline=d(0), title="today", executor=people["j1"])
    task_factory(statutory_deadline=d(4), title="soon", state_code="PARTNER_REVIEW")
    r = login(people["p1"]).get(reverse("dashboard") + "?scope=office")
    tiles = {t["key"]: t["count"] for t in r.context["tiles"]}
    assert tiles["overdue"] == 1 and tiles["today"] == 1 and tiles["week"] == 1
    assert tiles["unassigned"] == 2 and tiles["partner_review"] == 1 and tiles["limitation"] == 3
    r = login(people["j1"]).get(reverse("dashboard"))
    tiles = {t["key"]: t["count"] for t in r.context["tiles"]}
    assert tiles["today"] == 1 and tiles["overdue"] == 0 and "limitation" not in tiles


def test_tile_drilldown_lists_same_tasks(login, task_factory, people):
    task_factory(statutory_deadline=d(-2), title="late one")
    r = login(people["p1"]).get(reverse("task_list") + "?tile=overdue")
    assert [t.title for t in r.context["page"]] == ["late one"]


@pytest.mark.parametrize("name", ["dashboard", "case_list", "task_list", "master_index", "audit_list", "user_list",
                                  "login_history", "substitute_list", "case_new", "change_password"])
def test_pages_render_for_admin_partner(login, people, base, name):
    assert login(people["p1"]).get(reverse(name)).status_code == 200


@pytest.mark.parametrize("key", ["group", "assessee", "section", "holiday", "workflow_transition", "task_template"])
def test_master_pages_render(login, people, base, key):
    c = login(people["p1"])
    assert c.get(reverse("master_list", args=[key])).status_code == 200
    assert c.get(reverse("master_new", args=[key])).status_code == 200


def test_no_cdn_in_pages(login, people):
    html = login(people["p1"]).get(reverse("dashboard")).content.decode()
    assert "cdn" not in html.lower() and "https://" not in html
