from django.urls import reverse

from apps.core.middleware import acting_as
from apps.masters.models import Priority


def test_dashboard_shows_quick_controls_and_assigns(login, people, base, task_factory):
    t = task_factory(internal_deadline=None)
    with acting_as(people["p1"]):
        Priority.objects.create(name="High", rank=1)
    c = login(people["p1"])
    page = c.get(reverse("dashboard") + "?scope=office").content.decode()
    # task has a working deadline only if set; give it one so it shows in Next deadlines
    from apps.tasks.models import Task
    Task.objects.filter(pk=t.pk).update(working_deadline=t.case.created_at.date())
    page = c.get(reverse("dashboard") + "?scope=office").content.decode()
    assert "Unassigned – assign…" in page and "Set priority…" in page and 'name="field" value="internal_deadline"' in page
    assert "Move to" in page  # status drop-down
    r = c.post(reverse("task_quick_update", args=[t.pk]), {"field": "executor", "value": people["j1"].pk,
                                                            "next": "/?scope=office"})
    assert r.status_code == 302 and r.url == "/?scope=office"
    t.refresh_from_db()
    assert t.executor == people["j1"]
    c.post(reverse("task_quick_update", args=[t.pk]), {"field": "priority", "value": Priority.objects.get().pk})
    c.post(reverse("task_quick_update", args=[t.pk]), {"field": "internal_deadline", "value": "2027-01-15"})
    t.refresh_from_db()
    assert t.priority.name == "High" and t.internal_deadline.isoformat() == "2027-01-15"
    assert t.history.filter(note="Quick update").exists()


def test_status_change_from_table_returns_to_page(login, people, base, task_factory):
    from apps.tasks.services import available_transitions
    t = task_factory()
    tr = next(x for x in available_transitions(people["p1"], t) if not x.needs_reason)
    c = login(people["p1"])
    r = c.post(reverse("task_transition", args=[t.pk]), {"transition": tr.pk, "next": "/cases/"})
    assert r.url == "/cases/"
    t.refresh_from_db()
    assert t.state == tr.to_state
    r = c.post(reverse("task_transition", args=[t.pk]), {"transition": 0, "next": "https://evil.example/"})
    assert r.url == reverse("task_detail", args=[t.pk])


def test_junior_cannot_quick_assign(login, people, base, task_factory):
    t = task_factory()
    c = login(people["j1"])
    c.post(reverse("task_quick_update", args=[t.pk]), {"field": "executor", "value": people["j1"].pk})
    t.refresh_from_db()
    assert t.executor is None


def test_case_detail_highlights_missing(login, people, base, case_factory):
    case = case_factory()
    page = login(people["p1"]).get(reverse("case_detail", args=[case.pk])).content.decode()
    assert "+ Add authority" in page and "No notice recorded" in page and "No task for this case" in page
