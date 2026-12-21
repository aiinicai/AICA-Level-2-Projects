"""Capability-based permissions (docs/PERMISSIONS.md).

Each role has a default set of capabilities. Admin is a flag on a Partner
account and adds the admin capabilities. The Admin can switch any capability
on or off for an individual user (User.perm_overrides).
"""
from django.core.exceptions import PermissionDenied

CAPABILITIES = {
    "manage_users": "Manage users, roles, unlock accounts",
    "manage_settings": "Configure sources, No-Read Zones, sender list, AI",
    "view_all_audit": "View the full audit log and login history",
    "edit_masters": "Edit all masters (manual and bulk upload)",
    "edit_masters_basic": "Edit Assessee and Authority masters",
    "edit_sections": "Edit Section master contents",
    "edit_workflow": "Edit workflow states and transitions",
    "manage_task_templates": "Edit task templates and internal buffers",
    "verify_notices": "Approve notices in the Verification Inbox",
    "manage_cases": "Create and edit cases and notices",
    "set_restricted": "Set or clear the restricted-case flag",
    "allot_tasks": "Allot owner, senior, junior, reviewer",
    "create_tasks": "Create tasks",
    "create_subtasks": "Create subtasks on own tasks",
    "change_status": "Move tasks through the workflow",
    "approve_tasks": "Move Partner Review to Approved",
    "confirm_limitation": "Confirm statutory limitation dates",
    "authorise_closure": "Partner-authorised closure with a reason",
    "reopen_tasks": "Reopen closed tasks",
    "record_adjournment_request": "Record an adjournment request",
    "record_adjournment_approval": "Record an approved adjournment",
    "upload_documents": "Upload documents and evidence",
    "download_documents": "View and download documents",
    "view_case_audit": "View the audit trail of visible cases",
}

ROLE_DEFAULTS = {
    "PARTNER": {
        "edit_masters", "edit_masters_basic", "edit_sections", "manage_task_templates",
        "verify_notices", "manage_cases", "set_restricted", "allot_tasks", "create_tasks",
        "create_subtasks", "change_status", "approve_tasks", "confirm_limitation",
        "authorise_closure", "reopen_tasks", "record_adjournment_request",
        "record_adjournment_approval", "upload_documents", "download_documents",
        "view_case_audit",
    },
    "SENIOR": {
        "edit_masters_basic", "manage_cases", "create_tasks", "create_subtasks", "change_status",
        "record_adjournment_request", "record_adjournment_approval", "upload_documents",
        "download_documents",
    },
    "JUNIOR": {
        "create_subtasks", "change_status", "record_adjournment_request", "upload_documents",
        "download_documents",
    },
}

ADMIN_EXTRA = {"manage_users", "manage_settings", "view_all_audit", "edit_workflow"}


def default_capabilities(user):
    caps = set(ROLE_DEFAULTS.get(user.role, set()))
    if user.is_admin:
        caps |= ADMIN_EXTRA
    if user.role == "SENIOR" and user.is_verifier:
        caps.add("verify_notices")
    return caps


def capabilities(user):
    if not user or not user.is_authenticated or not user.is_active:
        return set()
    caps = default_capabilities(user)
    for code, on in (user.perm_overrides or {}).items():
        if code not in CAPABILITIES:
            continue
        if on:
            caps.add(code)
        else:
            caps.discard(code)
    return caps


def has_cap(user, code):
    return code in capabilities(user)


def require_cap(user, code):
    if not has_cap(user, code):
        raise PermissionDenied(f"Not permitted: {CAPABILITIES.get(code, code)}")


class CapRequiredMixin:
    required_cap = None

    def dispatch(self, request, *args, **kwargs):
        if self.required_cap:
            require_cap(request.user, self.required_cap)
        return super().dispatch(request, *args, **kwargs)
