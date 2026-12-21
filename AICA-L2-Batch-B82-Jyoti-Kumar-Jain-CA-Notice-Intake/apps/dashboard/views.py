import datetime as dt

from django.db.models import Count, Q
from django.shortcuts import render
from django.utils import timezone

from apps.accounts.models import User
from apps.masters.models import Group, ProceedingType
from apps.tasks.views import TILE_FILTERS, apply_tile, filter_tasks
from apps.tasks.visibility import visible_tasks

TILE_COLOURS = {"overdue": "danger", "today": "warning", "week": "info", "unassigned": "secondary",
                "senior_review": "primary", "partner_review": "primary", "client": "warning",
                "department": "warning", "limitation": "danger"}


def default_scope(user):
    return {"PARTNER": "office", "SENIOR": "mine", "JUNIOR": "mine"}.get(user.role, "mine")


def dashboard(request):
    user = request.user
    scope = request.GET.get("scope") or default_scope(user)
    f = request.GET.copy()
    f["scope"] = {"office": "", "partner": "partner", "mine": "mine"}.get(scope, "mine")
    f.pop("tile", None)
    base = filter_tasks(visible_tasks(user), f, user)  # open tasks only
    tiles = []
    tile_keys = list(TILE_FILTERS)
    if scope == "mine":
        tile_keys.remove("unassigned")
    if user.role != "PARTNER":
        tile_keys.remove("limitation")
    for key in tile_keys:
        tiles.append({"key": key, "label": TILE_FILTERS[key], "count": apply_tile(base, key).count(),
                      "colour": TILE_COLOURS[key]})
    by_status = list(base.values("state__label", "state__order").annotate(n=Count("id")).order_by("state__order"))
    by_partner = list(base.values("accountable_partner__first_name", "accountable_partner__username")
                      .annotate(n=Count("id")).order_by("-n"))
    trend = _overdue_trend(visible_tasks(user), f, user)
    chart = {
        "status": {"labels": [r["state__label"] for r in by_status], "data": [r["n"] for r in by_status]},
        "partner": {"labels": [r["accountable_partner__first_name"] or r["accountable_partner__username"] for r in by_partner],
                    "data": [r["n"] for r in by_partner]},
        "trend": trend,
    }
    params = f.copy()
    params["scope"] = f["scope"]
    upcoming = base.filter(working_deadline__isnull=False).select_related(
        "case__assessee", "state", "executor")[:15]
    return render(request, "dashboard/index.html", {
        "scope": scope, "tiles": tiles, "chart": chart, "upcoming": upcoming,
        "query": params.urlencode(),
        "groups": Group.objects.filter(is_active=True), "partners": User.objects.filter(role="PARTNER", is_active=True),
        "staff": User.objects.filter(is_active=True), "proceedings": ProceedingType.objects.filter(is_active=True),
    })


def _overdue_trend(qs, f, user, weeks=8):
    """Tasks that were overdue at the end of each of the last N weeks (open at that time)."""
    f = f.copy()
    f["closed"] = "1"
    qs = filter_tasks(qs, f, user)
    today = timezone.localdate()
    labels, data = [], []
    for i in range(weeks - 1, -1, -1):
        end = today - dt.timedelta(days=7 * i)
        end_dt = timezone.make_aware(dt.datetime.combine(end, dt.time.max))
        n = qs.filter(working_deadline__lt=end, created_at__lte=end_dt).filter(
            Q(closed_at__isnull=True) | Q(closed_at__gt=end_dt)).count()
        labels.append(end.strftime("%d-%m"))
        data.append(n)
    return {"labels": labels, "data": data}
