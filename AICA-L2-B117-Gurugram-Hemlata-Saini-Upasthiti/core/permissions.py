"""
Rights checks used by every screen.

    @right_required("edit_masters")
    def my_view(request): ...

Admin (a Django superuser) always has every right.
"""
from functools import wraps

from django.contrib import messages
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from .models import Right


def is_admin(user) -> bool:
    return bool(user and user.is_authenticated and user.is_active and user.is_superuser)


def has_right(user, code: str) -> bool:
    if not (user and user.is_authenticated and user.is_active):
        return False
    return user.is_superuser or user.has_perm(f"core.{code}")


def user_rights(user) -> set:
    return {c for c in Right.codes() if has_right(user, c)}


def right_required(*codes, need_company=True):
    """View needs ALL the listed rights (and, by default, a selected company)."""
    def deco(view):
        @wraps(view)
        def wrapper(request, *args, **kwargs):
            for code in codes:
                if not has_right(request.user, code):
                    labels = {c: label for c, label, *_ in Right.RIGHTS}
                    raise PermissionDenied(f"You do not have the right: {labels.get(code, code)}.")
            if need_company and request.company is None:
                messages.warning(request, "Please choose a company first.")
                return redirect("dashboard")
            return view(request, *args, **kwargs)
        return wrapper
    return deco


def admin_required(view):
    @wraps(view)
    def wrapper(request, *args, **kwargs):
        if not is_admin(request.user):
            raise PermissionDenied("Only Admin can do this.")
        return view(request, *args, **kwargs)
    return wrapper
