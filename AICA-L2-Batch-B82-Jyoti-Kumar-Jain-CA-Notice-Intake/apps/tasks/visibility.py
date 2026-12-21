from django.db.models import Q

from apps.cases.visibility import PARTICIPANT_FIELDS, fully_visible_cases, user_has_case_access  # noqa: F401

from .models import Task


def visible_tasks(user):
    if not user or not user.is_authenticated:
        return Task.objects.none()
    principals = user.principals()
    part = Q()
    for f in PARTICIPANT_FIELDS:
        part |= Q(**{f"{f}_id__in": principals})
    part = part & (Q(case__is_restricted=False) | Q(case__restricted_users__in=principals)
                   | Q(case__accountable_partner_id__in=principals))
    return Task.objects.filter(pk__in=Task.objects.filter(Q(case__in=fully_visible_cases(user)) | part).values("pk"))


def can_see_task(user, task):
    return visible_tasks(user).filter(pk=task.pk).exists()
