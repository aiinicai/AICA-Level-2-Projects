"""Helpers for the quick-update controls in task tables."""
from django import template

register = template.Library()


@register.simple_tag(takes_context=True)
def quick_choices(context):
    """Active users and priorities for the inline drop-downs, loaded once per request."""
    request = context.get("request")
    cache = getattr(request, "_quick_choices", None) if request else None
    if cache is None:
        from apps.accounts.models import User
        from apps.masters.models import Priority
        cache = {"users": list(User.objects.filter(is_active=True).order_by("first_name", "username")),
                 "priorities": list(Priority.objects.filter(is_active=True).order_by("rank"))}
        if request:
            request._quick_choices = cache
    return cache


@register.simple_tag(takes_context=True)
def task_transitions(context, task):
    from apps.tasks.services import available_transitions
    request = context.get("request")
    if not request or not request.user.is_authenticated:
        return []
    return available_transitions(request.user, task)
