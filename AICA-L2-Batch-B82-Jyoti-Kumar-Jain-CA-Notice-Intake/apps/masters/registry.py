"""One place that describes each master: list columns, form fields, rights and bulk-upload columns.

Partner and Staff masters are the user screens (Admin > Users), since every
partner and staff member is a login user.
"""
from dataclasses import dataclass, field

from . import models as m


@dataclass
class Column:
    header: str
    field: str
    kind: str = "str"  # str, date, bool, int, choice, user, group, email
    required: bool = False
    optional: bool = False  # column may be absent from the file
    soft: bool = False  # bad value -> dropped with a note, row still imported
    extra: str = ""  # "email" or "alias": stored in a related table, not on the model


@dataclass
class MasterSpec:
    key: str
    model: type
    title: str
    list_fields: list
    form_fields: list
    cap: str = "edit_masters"
    bulk: list = field(default_factory=list)
    dup_key: tuple = ()
    search: tuple = ("name",)


MASTERS = {s.key: s for s in [
    MasterSpec("group", m.Group, "Groups", ["code", "name", "accountable_partner", "is_active"],
               ["code", "name", "accountable_partner", "is_active"],
               bulk=[Column("Code", "code", required=True), Column("Name", "name", required=True),
                     Column("Accountable Partner (username)", "accountable_partner", "user")],
               dup_key=("code",), search=("code", "name")),
    MasterSpec("assessee", m.Assessee, "Assessees",
               ["pan", "name", "father_name", "status", "primary_group", "computax_code", "is_active"],
               ["pan", "name", "father_name", "status", "primary_group", "computax_code", "ao_code", "mobile",
                "residential_status", "tan", "gstin", "cin", "firm_names", "partner_director_names", "is_active"],
               cap="edit_masters_basic",
               # First five columns as decided on 15-12-2026; the rest added 16-12-2026 (optional in the file)
               bulk=[Column("Group", "primary_group", "group"), Column("Name", "name", required=True),
                     Column("Father Name", "father_name"), Column("PAN", "pan", required=True),
                     Column("Status", "status", "choice", required=True),
                     Column("Computax Code", "computax_code", optional=True),
                     Column("Business Name", "business_name", optional=True, extra="alias"),
                     Column("Email", "email1", "email", optional=True, extra="email"),
                     Column("Email 2", "email2", "email", optional=True, extra="email"),
                     Column("Mobile", "mobile", optional=True),
                     Column("AO Code", "ao_code", optional=True),
                     Column("Residential Status", "residential_status", "choice", optional=True, soft=True),
                     Column("TAN", "tan", optional=True, soft=True),
                     Column("GSTIN", "gstin", optional=True, soft=True),
                     Column("CIN", "cin", optional=True, soft=True),
                     Column("Partnership Firm(s)", "firm_names", optional=True),
                     Column("Partners / Directors", "partner_director_names", optional=True)],
               dup_key=("pan",), search=("pan", "name", "father_name", "computax_code")),
    MasterSpec("proceeding_type", m.ProceedingType, "Proceeding types",
               ["code", "name", "case_prefix", "period_kind", "section_hints", "workflow", "is_active"],
               ["code", "name", "case_prefix", "period_kind", "section_hints", "workflow", "is_active"],
               bulk=[Column("Code", "code", required=True), Column("Name", "name", required=True),
                     Column("Case Prefix", "case_prefix", required=True), Column("Period Kind", "period_kind", "choice", required=True),
                     Column("Section Hints", "section_hints", optional=True)],
               dup_key=("code",), search=("code", "name")),
    MasterSpec("section", m.Section, "Sections", ["act", "number", "title", "effective_from", "effective_to", "is_active"],
               ["act", "number", "title", "effective_from", "effective_to", "is_active"], cap="edit_sections",
               bulk=[Column("Act", "act", "choice", required=True), Column("Section", "number", required=True),
                     Column("Title", "title"), Column("Effective From", "effective_from", "date"),
                     Column("Effective To", "effective_to", "date")],
               dup_key=("act", "number", "effective_from"), search=("number", "title")),
    MasterSpec("authority", m.Authority, "Authorities", ["name", "designation", "ward_circle", "city", "email", "is_active"],
               ["name", "designation", "ward_circle", "city", "email", "is_active"], cap="edit_masters_basic",
               bulk=[Column("Name", "name", required=True), Column("Designation", "designation"),
                     Column("Ward / Circle", "ward_circle"), Column("City", "city"), Column("Email", "email")],
               dup_key=("name", "ward_circle"), search=("name", "ward_circle", "city")),
    MasterSpec("task_type", m.TaskType, "Task types", ["name", "is_compliance", "default_buffer_days", "is_active"],
               ["name", "is_compliance", "default_buffer_days", "is_active"],
               bulk=[Column("Name", "name", required=True), Column("Compliance (Y/N)", "is_compliance", "bool"),
                     Column("Buffer Days (3-7)", "default_buffer_days", "int")],
               dup_key=("name",)),
    MasterSpec("priority", m.Priority, "Priorities", ["name", "rank", "colour", "is_active"], ["name", "rank", "colour", "is_active"],
               bulk=[Column("Name", "name", required=True), Column("Rank", "rank", "int", required=True)], dup_key=("name",)),
    MasterSpec("document_type", m.DocumentType, "Document types", ["name", "vault_category", "is_active"],
               ["name", "vault_category", "is_active"],
               bulk=[Column("Name", "name", required=True), Column("Vault Category", "vault_category")], dup_key=("name",)),
    MasterSpec("holiday", m.Holiday, "Holidays", ["date", "name"], ["date", "name"],
               bulk=[Column("Date", "date", "date", required=True), Column("Name", "name", required=True)],
               dup_key=("date",), search=("name",)),
    MasterSpec("task_template", m.TaskTemplate, "Task templates",
               ["proceeding_type", "applies_to_sections", "title", "task_type", "buffer_days", "order", "is_active"],
               ["proceeding_type", "applies_to_sections", "task_type", "title", "buffer_days", "order", "is_active"],
               bulk=[Column("Proceeding Code", "proceeding_type", "proceeding", required=True),
                     Column("Applies to Sections", "applies_to_sections", optional=True),
                     Column("Task Title", "title", required=True),
                     Column("Task Type", "task_type", "tasktype", required=True),
                     Column("Buffer Days (3-7)", "buffer_days", "int", optional=True),
                     Column("Order", "order", "int", optional=True)],
               dup_key=("proceeding_type", "title"), cap="manage_task_templates", search=("title",)),
    MasterSpec("workflow", m.Workflow, "Workflows", ["name", "is_default", "is_active"], ["name", "is_default", "is_active"],
               cap="edit_workflow"),
    MasterSpec("workflow_state", m.WorkflowState, "Workflow states",
               ["workflow", "order", "code", "label", "colour", "is_terminal", "is_side"],
               ["workflow", "code", "label", "order", "colour", "is_terminal", "is_side"], cap="edit_workflow",
               search=("code", "label")),
    MasterSpec("workflow_transition", m.WorkflowTransition, "Workflow transitions",
               ["workflow", "from_state", "to_state", "label", "allowed_roles", "required_cap", "needs_reason"],
               ["workflow", "from_state", "to_state", "label", "allowed_roles", "required_cap", "needs_reason"],
               cap="edit_workflow", search=("label",)),
]}
