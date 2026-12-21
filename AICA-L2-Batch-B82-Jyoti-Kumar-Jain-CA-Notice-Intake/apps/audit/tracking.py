"""Automatic audit of creates, edits and deletes for registered models (field-level diff)."""
from django.apps import apps
from django.db.models.signals import m2m_changed, post_delete, post_save, pre_save

from .services import audit_event

# model label -> fields to exclude from diffs
TRACKED = {
    "accounts.user": {"password", "last_login", "failed_logins", "locked_until"},
    "accounts.substitute": set(),
    "accounts.visibilitygrant": set(),
    "masters.group": set(), "masters.assessee": set(), "masters.assesseegroup": set(),
    "masters.assesseealias": set(), "masters.assesseeemail": set(), "masters.proceedingtype": set(),
    "masters.section": set(), "masters.authority": set(), "masters.tasktype": set(),
    "masters.priority": set(), "masters.documenttype": set(), "masters.holiday": set(),
    "masters.workflow": set(), "masters.workflowstate": set(), "masters.workflowtransition": set(),
    "masters.tasktemplate": set(), "masters.bulkupload": {"rows"},
    "cases.case": set(), "cases.notice": set(), "cases.noticelink": set(),
    "tasks.task": set(), "tasks.taskevidence": set(),
}


def _snapshot(instance, exclude):
    data = {}
    for f in instance._meta.concrete_fields:
        if f.name in exclude:
            continue
        val = getattr(instance, f.attname)
        data[f.name] = None if val is None else str(val)
    return data


def _pre_save(sender, instance, **kwargs):
    label = sender._meta.label_lower
    if instance.pk:
        old = sender._default_manager.filter(pk=instance.pk).first()
        instance._audit_old = _snapshot(old, TRACKED[label]) if old else None
    else:
        instance._audit_old = None


def _post_save(sender, instance, created, **kwargs):
    label = sender._meta.label_lower
    new = _snapshot(instance, TRACKED[label])
    old = getattr(instance, "_audit_old", None)
    if created or old is None:
        audit_event("CREATE", instance, diff={k: [None, v] for k, v in new.items() if v is not None})
        return
    diff = {k: [old.get(k), v] for k, v in new.items() if old.get(k) != v}
    if diff:
        audit_event("UPDATE", instance, diff=diff)


def _post_delete(sender, instance, **kwargs):
    audit_event("DELETE", instance, diff={k: [v, None] for k, v in _snapshot(instance, TRACKED[sender._meta.label_lower]).items()})


def _m2m(sender, instance, action, pk_set, **kwargs):
    if action in ("post_add", "post_remove"):
        audit_event("M2M_" + action[5:].upper(), instance, diff={"related": sorted(pk_set or [])})


def connect_all():
    for label in TRACKED:
        try:
            model = apps.get_model(label)
        except LookupError:
            continue
        uid = f"audit_{label}"
        pre_save.connect(_pre_save, sender=model, dispatch_uid=uid + "_pre")
        post_save.connect(_post_save, sender=model, dispatch_uid=uid + "_post")
        post_delete.connect(_post_delete, sender=model, dispatch_uid=uid + "_del")
        for m2m in model._meta.many_to_many:
            if m2m.remote_field.through._meta.auto_created:
                m2m_changed.connect(_m2m, sender=m2m.remote_field.through, dispatch_uid=f"{uid}_{m2m.name}")
