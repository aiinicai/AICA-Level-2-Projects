"""Default task workflow (SRS TASK-3). Loaded by a data migration; editable later by the admin."""

P, S, J = "PARTNER", "SENIOR", "JUNIOR"
PSJ, PS = f"{P},{S},{J}", f"{P},{S}"

STATES = [
    # code, label, order, colour, terminal, side
    ("NOTICE_RECEIVED", "Notice Received", 1, "secondary", False, False),
    ("VERIFICATION", "Verification", 2, "secondary", False, False),
    ("ALLOCATION", "Allocation", 3, "info", False, False),
    ("CLIENT_INFO_PENDING", "Client Information Pending", 4, "warning", False, False),
    ("UNDER_PREPARATION", "Under Preparation", 5, "primary", False, False),
    ("DRAFT_PREPARED", "Draft Prepared", 6, "primary", False, False),
    ("SENIOR_REVIEW", "Senior Review", 7, "info", False, False),
    ("PARTNER_REVIEW", "Partner Review", 8, "info", False, False),
    ("APPROVED", "Approved", 9, "success", False, False),
    ("SUBMITTED", "Submitted", 10, "success", False, False),
    ("ACK_UPLOADED", "Acknowledgement Uploaded", 11, "success", False, False),
    ("CLOSED", "Closed", 12, "dark", True, False),
    ("ADJ_REQUESTED", "Adjournment Requested", 20, "warning", False, True),
    ("ADJ_GRANTED", "Adjournment Granted", 21, "info", False, True),
    ("PARTIAL_COMPLIANCE", "Partial Compliance", 22, "warning", False, True),
    ("REVISED_SUBMISSION", "Revised Submission", 23, "primary", False, True),
    ("ESCALATED", "Escalated", 24, "danger", False, True),
    ("PENDING_DEPARTMENT", "Pending Department Action", 25, "warning", False, True),
    ("PENDING_CLIENT", "Pending Client Action", 26, "warning", False, True),
]

TRANSITIONS = [
    # from, to, label, roles, required_cap, needs_reason
    ("NOTICE_RECEIVED", "VERIFICATION", "Start verification", PS, "", False),
    ("VERIFICATION", "ALLOCATION", "Verified, ready to allot", PS, "", False),
    ("ALLOCATION", "UNDER_PREPARATION", "Start preparation", PSJ, "", False),
    ("ALLOCATION", "CLIENT_INFO_PENDING", "Ask client for information", PS, "", False),
    ("CLIENT_INFO_PENDING", "UNDER_PREPARATION", "Information received", PSJ, "", False),
    ("UNDER_PREPARATION", "CLIENT_INFO_PENDING", "Ask client for information", PSJ, "", False),
    ("UNDER_PREPARATION", "DRAFT_PREPARED", "Draft prepared", PSJ, "", False),
    ("DRAFT_PREPARED", "SENIOR_REVIEW", "Send for senior review", PSJ, "", False),
    ("DRAFT_PREPARED", "PARTNER_REVIEW", "Send to partner", PS, "", False),
    ("SENIOR_REVIEW", "PARTNER_REVIEW", "Senior cleared, send to partner", PS, "", False),
    ("SENIOR_REVIEW", "UNDER_PREPARATION", "Reject (senior)", PS, "", True),
    ("PARTNER_REVIEW", "APPROVED", "Approve", P, "approve_tasks", False),
    ("PARTNER_REVIEW", "UNDER_PREPARATION", "Reject (partner)", P, "", True),
    ("APPROVED", "SUBMITTED", "Mark submitted", PS, "", False),
    ("SUBMITTED", "ACK_UPLOADED", "Acknowledgement uploaded", PS, "", False),
    ("ACK_UPLOADED", "CLOSED", "Close", PS, "", False),
    ("SUBMITTED", "PARTIAL_COMPLIANCE", "Partial compliance", PS, "", True),
    ("PARTIAL_COMPLIANCE", "UNDER_PREPARATION", "Continue preparation", PSJ, "", False),
    ("SUBMITTED", "REVISED_SUBMISSION", "Revised submission needed", PS, "", True),
    ("REVISED_SUBMISSION", "UNDER_PREPARATION", "Prepare revision", PSJ, "", False),
    ("UNDER_PREPARATION", "ADJ_REQUESTED", "Adjournment requested", PSJ, "record_adjournment_request", False),
    ("CLIENT_INFO_PENDING", "ADJ_REQUESTED", "Adjournment requested", PSJ, "record_adjournment_request", False),
    ("DRAFT_PREPARED", "ADJ_REQUESTED", "Adjournment requested", PSJ, "record_adjournment_request", False),
    ("ADJ_REQUESTED", "ADJ_GRANTED", "Adjournment granted", PS, "record_adjournment_approval", False),
    ("ADJ_REQUESTED", "UNDER_PREPARATION", "Adjournment refused", PS, "", True),
    ("ADJ_GRANTED", "UNDER_PREPARATION", "Resume preparation", PSJ, "", False),
    ("UNDER_PREPARATION", "PENDING_CLIENT", "Waiting on client", PSJ, "", False),
    ("DRAFT_PREPARED", "PENDING_CLIENT", "Waiting on client", PSJ, "", False),
    ("PENDING_CLIENT", "UNDER_PREPARATION", "Client responded", PSJ, "", False),
    ("SUBMITTED", "PENDING_DEPARTMENT", "Waiting on department", PS, "", False),
    ("ACK_UPLOADED", "PENDING_DEPARTMENT", "Waiting on department", PS, "", False),
    ("PENDING_DEPARTMENT", "UNDER_PREPARATION", "Department asked for more", PS, "", False),
    ("PENDING_DEPARTMENT", "CLOSED", "Close", PS, "", False),
    ("ALLOCATION", "ESCALATED", "Escalate", PS, "", True),
    ("UNDER_PREPARATION", "ESCALATED", "Escalate", PS, "", True),
    ("CLIENT_INFO_PENDING", "ESCALATED", "Escalate", PS, "", True),
    ("DRAFT_PREPARED", "ESCALATED", "Escalate", PS, "", True),
    ("SENIOR_REVIEW", "ESCALATED", "Escalate", PS, "", True),
    ("ESCALATED", "UNDER_PREPARATION", "De-escalate", P, "", True),
    ("CLOSED", "UNDER_PREPARATION", "Reopen", P, "reopen_tasks", True),
]


def install(Workflow, WorkflowState, WorkflowTransition, name="Default"):
    wf, _ = Workflow.objects.get_or_create(name=name, defaults={"is_default": True})
    states = {}
    for code, label, order, colour, terminal, side in STATES:
        states[code], _ = WorkflowState.objects.get_or_create(
            workflow=wf, code=code,
            defaults=dict(label=label, order=order, colour=colour, is_terminal=terminal, is_side=side),
        )
    for frm, to, label, roles, cap, reason in TRANSITIONS:
        WorkflowTransition.objects.get_or_create(
            workflow=wf, from_state=states[frm], to_state=states[to],
            defaults=dict(label=label, allowed_roles=roles, required_cap=cap, needs_reason=reason),
        )
    return wf
