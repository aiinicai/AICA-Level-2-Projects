from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.cases.models import Case, Notice
from apps.masters.models import Priority, TaskType, Workflow, WorkflowState

U = settings.AUTH_USER_MODEL

HISTORY_FIELDS = [
    "title", "description", "task_type_id", "priority_id", "state_id", "accountable_partner_id", "executor_id",
    "senior_id", "junior_id", "reviewer_id", "statutory_deadline", "statutory_confirmed_by_id",
    "internal_deadline", "adjournment_requested_to", "adjournment_approved_to", "estimated_hours",
    "actual_hours", "pending_info", "blocked_by_id", "closure_kind", "closure_reason",
]


class Task(models.Model):
    ACK, PARTNER_AUTH = "ACK", "PARTNER_AUTH"
    CLOSURE_KINDS = [(ACK, "Acknowledgement uploaded"), (PARTNER_AUTH, "Partner-authorised closure")]

    case = models.ForeignKey(Case, on_delete=models.PROTECT, related_name="tasks")
    notice = models.ForeignKey(Notice, null=True, blank=True, on_delete=models.PROTECT, related_name="tasks")
    task_type = models.ForeignKey(TaskType, on_delete=models.PROTECT)
    parent = models.ForeignKey("self", null=True, blank=True, on_delete=models.PROTECT, related_name="subtasks")
    blocked_by = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL, related_name="blocks",
                                   help_text="This task waits for that task to close")
    title = models.CharField(max_length=200)
    description = models.TextField(blank=True)
    priority = models.ForeignKey(Priority, null=True, blank=True, on_delete=models.PROTECT)

    # Accountable partner and current executor are separate (rule 10)
    accountable_partner = models.ForeignKey(U, on_delete=models.PROTECT, related_name="accountable_tasks",
                                            limit_choices_to={"role": "PARTNER"})
    executor = models.ForeignKey(U, null=True, blank=True, on_delete=models.PROTECT, related_name="executing_tasks",
                                 verbose_name="Owner (current executor)")
    senior = models.ForeignKey(U, null=True, blank=True, on_delete=models.PROTECT, related_name="senior_tasks")
    junior = models.ForeignKey(U, null=True, blank=True, on_delete=models.PROTECT, related_name="junior_tasks")
    reviewer = models.ForeignKey(U, null=True, blank=True, on_delete=models.PROTECT, related_name="review_tasks")

    workflow = models.ForeignKey(Workflow, on_delete=models.PROTECT)
    state = models.ForeignKey(WorkflowState, on_delete=models.PROTECT)

    # Deadlines (rule 7): statutory is typed or partner-confirmed; internal is our own target.
    statutory_deadline = models.DateField(null=True, blank=True)
    statutory_confirmed_by = models.ForeignKey(U, null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    statutory_confirmed_at = models.DateTimeField(null=True, blank=True)
    internal_deadline = models.DateField(null=True, blank=True)
    adjournment_requested_to = models.DateField(null=True, blank=True,
                                                help_text="Requested only. Does not change the deadline.")
    adjournment_approved_to = models.DateField(null=True, blank=True,
                                               help_text="Approved by the department. This becomes the working deadline.")
    working_deadline = models.DateField(null=True, blank=True, editable=False, db_index=True)

    estimated_hours = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    actual_hours = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    pending_info = models.TextField("Pending information", blank=True)

    is_closed = models.BooleanField(default=False, editable=False)
    closed_at = models.DateTimeField(null=True, blank=True, editable=False)
    closure_kind = models.CharField(max_length=12, choices=CLOSURE_KINDS, blank=True, editable=False)
    closure_reason = models.TextField(blank=True, editable=False)

    created_at = models.DateTimeField(default=timezone.now, editable=False)
    created_by = models.ForeignKey(U, null=True, on_delete=models.PROTECT, related_name="+", editable=False)

    class Meta:
        ordering = ["working_deadline", "id"]
        constraints = [
            # Repeated intake of the same notice can never create a second open task of the same type (rule 6)
            models.UniqueConstraint(fields=["notice", "task_type"],
                                    condition=Q(is_closed=False, notice__isnull=False, parent__isnull=True),
                                    name="one_open_task_per_notice_type"),
        ]

    def __str__(self):
        return f"{self.title} ({self.case.case_code})"

    def compute_working_deadline(self):
        if self.adjournment_approved_to:
            return self.adjournment_approved_to
        if self.statutory_deadline:
            return self.statutory_deadline
        if self.notice_id and self.notice.stated_deadline:
            return self.notice.stated_deadline
        return self.internal_deadline

    @property
    def limitation_confirmed(self):
        return bool(self.statutory_confirmed_by_id)

    def participants(self):
        return {self.executor_id, self.senior_id, self.junior_id, self.reviewer_id} - {None}

    def has_ack(self):
        return self.evidence.filter(kind=TaskEvidence.ACK).exists()

    def save(self, *args, **kwargs):
        self.working_deadline = self.compute_working_deadline()
        old = None
        if self.pk:
            old = Task.objects.filter(pk=self.pk).values(*HISTORY_FIELDS).first()
        super().save(*args, **kwargs)
        from apps.core.middleware import get_current_user

        user = get_current_user()
        note = getattr(self, "_history_note", "")
        if old is None:
            TaskHistory.objects.create(task=self, field="created", new_value=self.state.label, user=user, note=note)
            return
        for f in HISTORY_FIELDS:
            before, after = old[f], getattr(self, f)
            if before != after:
                TaskHistory.objects.create(task=self, field=f.removesuffix("_id"),
                                           old_value="" if before is None else str(before),
                                           new_value="" if after is None else str(after), user=user, note=note)


class TaskHistory(models.Model):
    task = models.ForeignKey(Task, on_delete=models.CASCADE, related_name="history")
    field = models.CharField(max_length=60)
    old_value = models.TextField(blank=True)
    new_value = models.TextField(blank=True)
    note = models.TextField(blank=True)
    user = models.ForeignKey(U, null=True, on_delete=models.PROTECT)
    at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-at", "-id"]


class TaskEvidence(models.Model):
    ACK, DRAFT, OTHER = "ACK", "DRAFT", "OTHER"
    KINDS = [(ACK, "Submission acknowledgement"), (DRAFT, "Draft"), (OTHER, "Other")]
    task = models.ForeignKey(Task, on_delete=models.PROTECT, related_name="evidence")
    kind = models.CharField(max_length=6, choices=KINDS)
    original_name = models.CharField(max_length=255)
    stored_path = models.CharField(max_length=400, editable=False)
    sha256 = models.CharField(max_length=64)
    size_bytes = models.BigIntegerField()
    note = models.CharField(max_length=200, blank=True)
    uploaded_by = models.ForeignKey(U, on_delete=models.PROTECT)
    uploaded_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return f"{self.get_kind_display()}: {self.original_name}"
