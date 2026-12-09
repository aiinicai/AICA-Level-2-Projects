"""
Automatic audit log.

Any model registered with `track(Model)` gets an AuditLog row on every
create, edit and delete: who did it, when, old value, new value and reason.

Who / IP come from the current web request (AuditUserMiddleware).
The reason is supplied by a screen like this:

    with audit_reason("Correcting DOJ as per offer letter"):
        employee.save()

Note: QuerySet.update() and bulk_create() skip this log, so code must not use
them on tracked models. Always save records one by one.
"""
import contextvars
import datetime
from contextlib import contextmanager
from decimal import Decimal

from django.db.models.signals import post_delete, post_save, pre_save

_user = contextvars.ContextVar("audit_user", default=None)
_ip = contextvars.ContextVar("audit_ip", default="")
_reason = contextvars.ContextVar("audit_reason", default="")

SKIP_FIELDS = {"id", "alias_key"}


class AuditUserMiddleware:
    """Remembers the logged-in user and IP address for the length of a request."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        t1 = _user.set(request.user if request.user.is_authenticated else None)
        t2 = _ip.set(request.META.get("REMOTE_ADDR", ""))
        try:
            return self.get_response(request)
        finally:
            _user.reset(t1)
            _ip.reset(t2)


@contextmanager
def audit_reason(reason: str):
    token = _reason.set(reason or "")
    try:
        yield
    finally:
        _reason.reset(token)


@contextmanager
def audit_user(user):
    """Used by background jobs and tests to say who is acting."""
    token = _user.set(user)
    try:
        yield
    finally:
        _user.reset(token)


def _display(value):
    if value is None or value == "":
        return ""
    if isinstance(value, datetime.datetime):
        return value.strftime("%d-%m-%Y %H:%M")
    if isinstance(value, datetime.date):
        return value.strftime("%d-%m-%Y")
    if isinstance(value, Decimal):
        return format(value.normalize(), "f")
    if hasattr(value, "name") and hasattr(value, "url"):      # file / image
        return value.name or ""
    return str(value) if not isinstance(value, (int, float, bool)) else value


def _snapshot(instance) -> dict:
    data = {}
    for f in instance._meta.concrete_fields:
        if f.name in SKIP_FIELDS:
            continue
        data[f.name] = getattr(instance, f.attname)
    return data


def _label(model, field_name):
    try:
        return str(model._meta.get_field(field_name).verbose_name).capitalize()
    except Exception:
        return field_name


def _resolve(model, field_name, raw):
    """Turn a stored value (e.g. a foreign-key id) into readable text."""
    f = model._meta.get_field(field_name)
    if f.is_relation and raw is not None:
        obj = f.related_model._default_manager.filter(pk=raw).first()
        return str(obj) if obj else f"#{raw}"
    if f.choices:
        return dict(f.flatchoices).get(raw, raw)
    return _display(raw)


def _company_id(instance):
    if instance._meta.label == "masters.Company":
        return instance.pk
    if hasattr(instance, "company_id"):
        return instance.company_id
    return None


def _write(instance, action, changes):
    from core.models import AuditLog
    user = _user.get()
    AuditLog.objects.create(
        user=user if (user and user.pk) else None,
        # A deleted company can't be linked to its own log row.
        company_id=None if (action == "delete" and instance._meta.label == "masters.Company") else _company_id(instance),
        action=action,
        model=str(instance._meta.verbose_name).capitalize(),
        object_id=str(instance.pk),
        object_repr=str(instance)[:250],
        changes=changes,
        reason=_reason.get(),
        ip=_ip.get(),
    )


def _pre_save(sender, instance, **kwargs):
    instance._audit_old = None
    if instance.pk:
        old = sender._default_manager.filter(pk=instance.pk).first()
        if old is not None:
            instance._audit_old = _snapshot(old)


def _post_save(sender, instance, created, **kwargs):
    if kwargs.get("raw"):
        return
    new = _snapshot(instance)
    old = getattr(instance, "_audit_old", None)
    if created or old is None:
        changes = {_label(sender, k): ["", _resolve(sender, k, v)] for k, v in new.items() if v not in (None, "")}
        _write(instance, "create", changes)
        return
    changes = {}
    for k, v in new.items():
        if old.get(k) != v:
            changes[_label(sender, k)] = [_resolve(sender, k, old.get(k)), _resolve(sender, k, v)]
    if changes:
        _write(instance, "update", changes)


def _post_delete(sender, instance, **kwargs):
    snap = _snapshot(instance)
    changes = {_label(sender, k): [_resolve(sender, k, v) if not sender._meta.get_field(k).is_relation else _display(v), ""]
               for k, v in snap.items() if v not in (None, "")}
    try:
        _write(instance, "delete", changes)
    except Exception:
        # The company itself may be gone (cascade); log without it.
        from core.models import AuditLog
        AuditLog.objects.create(action="delete", model=str(sender._meta.verbose_name).capitalize(),
                                object_id=str(instance.pk), object_repr=str(instance)[:250],
                                changes=changes, reason=_reason.get(), ip=_ip.get())


def track(model):
    uid = f"audit-{model._meta.label}"
    pre_save.connect(_pre_save, sender=model, dispatch_uid=uid + "-pre")
    post_save.connect(_post_save, sender=model, dispatch_uid=uid + "-post")
    post_delete.connect(_post_delete, sender=model, dispatch_uid=uid + "-del")


def log_event(action, model_label, object_repr, changes=None, company=None, object_id="", reason=None):
    """Log something that is not a plain model save (e.g. a user's rights changed, a restore)."""
    from core.models import AuditLog
    user = _user.get()
    AuditLog.objects.create(
        user=user if (user and user.pk) else None, company=company, action=action, model=model_label,
        object_id=str(object_id), object_repr=str(object_repr)[:250], changes=changes or {},
        reason=reason if reason is not None else _reason.get(), ip=_ip.get(),
    )
