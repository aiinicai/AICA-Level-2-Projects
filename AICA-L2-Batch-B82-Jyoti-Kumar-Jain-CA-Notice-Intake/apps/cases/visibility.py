"""The single place that decides which cases a user can see (docs/PERMISSIONS.md section 3-5).

Every list, dashboard, search, report and download goes through these helpers.
"""
from django.db.models import Q
from django.utils import timezone

from apps.accounts.models import Substitute, User, VisibilityGrant

from .models import Case, Notice

PARTICIPANT_FIELDS = ("executor", "senior", "junior", "reviewer")


def _participant_q(prefix, ids):
    q = Q()
    for f in PARTICIPANT_FIELDS:
        q |= Q(**{f"{prefix}{f}__in": ids})
    return q


def _scope_q(user_ids, include_participation):
    """Visibility for a set of principals (without group-scoped substitutes)."""
    users = User.objects.filter(pk__in=user_ids, is_active=True)
    grants = VisibilityGrant.objects.filter(user_id__in=user_ids)
    g_ids = list(grants.exclude(group=None).values_list("group_id", flat=True))
    a_ids = list(grants.exclude(assessee=None).values_list("assessee_id", flat=True))

    if users.filter(all_groups_visibility=True).exists():
        open_q = Q(is_restricted=False)
    else:
        inner = (Q(group_id__in=g_ids) | Q(assessee__groups__in=g_ids) | Q(assessee_id__in=a_ids)
                 | Q(accountable_partner_id__in=user_ids) | Q(group__accountable_partner_id__in=user_ids))
        if include_participation:
            inner |= _participant_q("tasks__", user_ids)
        open_q = Q(is_restricted=False) & inner
    restricted_q = Q(is_restricted=True) & (Q(accountable_partner_id__in=user_ids) | Q(restricted_users__in=user_ids))
    return open_q | restricted_q


def _case_q(user, include_participation):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    today = timezone.localdate()
    active = Substitute.objects.filter(substitute=user, from_date__lte=today, to_date__gte=today)
    full_ids = {user.pk} | set(active.filter(group=None).values_list("principal_id", flat=True))
    q = _scope_q(full_ids, include_participation)
    for sub in active.exclude(group=None):
        q |= Q(group_id=sub.group_id) & _scope_q({sub.principal_id}, include_participation)
    return q


def visible_cases(user, include_participation=True):
    q = _case_q(user, include_participation)
    if q is None:
        return Case.objects.none()
    return Case.objects.filter(pk__in=Case.objects.filter(q).values("pk"))


def fully_visible_cases(user):
    """Cases where the user sees every task (not just the ones they work on)."""
    return visible_cases(user, include_participation=False)


def can_see_case(user, case):
    return visible_cases(user).filter(pk=case.pk).exists()


def visible_notices(user):
    from apps.tasks.visibility import visible_tasks

    return Notice.objects.filter(
        Q(case__in=fully_visible_cases(user)) | Q(tasks__in=visible_tasks(user))
    ).distinct()


def user_has_case_access(user, case):
    """Can this user be put on a task in this case? (Restricted cases need explicit access.)"""
    if not case.is_restricted:
        return True
    return user.pk == case.accountable_partner_id or case.restricted_users.filter(pk=user.pk).exists()
