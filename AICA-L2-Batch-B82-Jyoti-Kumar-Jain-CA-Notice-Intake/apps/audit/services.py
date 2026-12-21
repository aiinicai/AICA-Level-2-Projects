from apps.core.middleware import get_client_ip, get_current_user

from .models import AuditLog


def _type(obj):
    return f"{obj._meta.app_label}.{obj._meta.model_name}" if obj is not None else ""


def audit_event(action, obj=None, diff=None, reason="", object_type=None, object_id=None, user=None):
    user = user or get_current_user()
    return AuditLog.objects.create(
        user=user,
        ip=get_client_ip(),
        action=action,
        object_type=object_type or _type(obj),
        object_id=str(object_id if object_id is not None else getattr(obj, "pk", "") or ""),
        object_repr=str(obj)[:200] if obj is not None else "",
        diff=diff or {},
        reason=reason or "",
    )
