"""
Stand-up import: each uploaded file is an ImportBatch; each person line in it is a
StandupRow. Rows are kept after the import, so any attendance entry can be traced
back to the chat text, poster, project line and file it came from.
"""
from django.conf import settings
from django.db import models

from masters.models import Company, Employee


class ImportBatch(models.Model):
    """One uploaded chat / timesheet file. Phase 4 reuses this for the daily update and timesheet."""
    DRAFT, CONFIRMED, CANCELLED = "draft", "confirmed", "cancelled"
    STATES = [(DRAFT, "Waiting for review"), (CONFIRMED, "Confirmed"), (CANCELLED, "Cancelled")]
    KINDS = [("standup", "Stand-up"), ("daily", "Daily update"), ("timesheet", "Timesheet")]

    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    kind = models.CharField(max_length=12, choices=KINDS, default="standup")
    file_name = models.CharField(max_length=255)
    file_hash = models.CharField(max_length=64, db_index=True)
    stored_path = models.CharField(max_length=500, blank=True, help_text="Copy kept while the import is reviewed")
    archived_path = models.CharField(max_length=500, blank=True)
    file_date = models.DateField("File date", help_text="Used for posts without a date and to spot wrong dates")
    state = models.CharField(max_length=10, choices=STATES, default=DRAFT)
    counts = models.JSONField(default=dict, blank=True)
    reason = models.CharField(max_length=300, blank=True, help_text="Reason given for replacing or locked-month changes")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)
    confirmed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    confirmed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "import"

    def __str__(self):
        return f"{self.get_kind_display()} {self.file_name} ({self.file_date:%d-%m-%Y})"


class StandupPost(models.Model):
    """One post (one poster's message) inside a stand-up file."""
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="posts")
    number = models.PositiveIntegerField()
    poster = models.CharField(max_length=150)
    poster_employee = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    paragraph = models.PositiveIntegerField(default=0)
    date_in_file = models.DateField(null=True, blank=True)
    date_text = models.CharField(max_length=300, blank=True)
    date = models.DateField(null=True, blank=True, help_text="The date used (the operator may correct it)")
    date_confirmed = models.BooleanField(default=False)
    project = models.CharField(max_length=300, blank=True)
    unused_lines = models.JSONField(default=list, blank=True)
    flags = models.JSONField(default=list, blank=True)

    class Meta:
        ordering = ["number"]
        unique_together = [("batch", "number")]

    def __str__(self):
        return f"{self.poster} {self.date}"


class StandupRow(models.Model):
    """One person line: what the chat said, who it is, and what will be (or was) saved."""
    SAVE, SKIP, NOT_PERSON = "save", "skip", "not_person"
    ACTIONS = [(SAVE, "Save"), (SKIP, "Skip"), (NOT_PERSON, "Not a person")]
    AUTO, CHOOSE, UNMATCHED, PICKED = "auto", "choose", "unmatched", "picked"
    MATCH_STATES = [(AUTO, "Matched"), (CHOOSE, "Needs choice"), (UNMATCHED, "Unmatched"), (PICKED, "Chosen by operator")]

    post = models.ForeignKey(StandupPost, on_delete=models.CASCADE, related_name="rows")
    number = models.PositiveIntegerField()
    name_written = models.CharField(max_length=150)
    is_self = models.BooleanField(default=False)
    chat_text = models.TextField(blank=True)
    today_text = models.TextField(blank=True)
    yesterday_text = models.TextField(blank=True)
    yesterday_ref = models.CharField(max_length=20, blank=True)
    yesterday_date = models.DateField(null=True, blank=True)
    yesterday_first = models.CharField(max_length=4, blank=True)
    yesterday_second = models.CharField(max_length=4, blank=True)

    employee = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="standup_rows")
    match_state = models.CharField(max_length=10, choices=MATCH_STATES, default=UNMATCHED)
    confidence = models.PositiveSmallIntegerField(default=0)
    match_why = models.CharField(max_length=300, blank=True)
    candidates = models.JSONField(default=list, blank=True)   # [{id, name, employee_id, score, why}]

    first_half = models.CharField(max_length=4, blank=True)
    second_half = models.CharField(max_length=4, blank=True)
    status_reason = models.CharField(max_length=200, blank=True)
    action = models.CharField(max_length=12, choices=ACTIONS, default=SAVE)
    replace_existing = models.BooleanField(default=False)
    flags = models.JSONField(default=list, blank=True)
    result = models.CharField(max_length=300, blank=True, help_text="What happened on Confirm")

    class Meta:
        ordering = ["post__number", "number"]

    def __str__(self):
        return f"{self.name_written} ({self.post.poster})"

    @property
    def label(self):
        if not self.first_half:
            return ""
        return self.first_half if self.first_half == self.second_half else f"{self.first_half}/{self.second_half}"

    @property
    def yesterday_label(self):
        if not self.yesterday_first:
            return ""
        return self.yesterday_first if self.yesterday_first == self.yesterday_second else f"{self.yesterday_first}/{self.yesterday_second}"


class PosterAlias(models.Model):
    """
    A name learnt for one poster (and project line): "Deepak" in Gunashree BV's posts is
    Z00123, while "Deepak" in another team lead's posts may be someone else.
    """
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    poster_key = models.CharField(max_length=150)
    project_key = models.CharField(max_length=300, blank=True)
    alias_key = models.CharField(max_length=150)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="poster_aliases")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("company", "poster_key", "project_key", "alias_key")]
        verbose_name = "learnt name (per poster)"

    def __str__(self):
        return f"'{self.alias_key}' by {self.poster_key} → {self.employee.name}"


class Discrepancy(models.Model):
    """The chat's 'yesterday' disagrees with what is stored for that day."""
    PENDING, APPLIED, DISMISSED = "pending", "applied", "dismissed"
    STATES = [(PENDING, "Pending"), (APPLIED, "Applied"), (DISMISSED, "Dismissed")]

    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="discrepancies")
    date = models.DateField()
    stored_label = models.CharField(max_length=10, blank=True)
    chat_first = models.CharField(max_length=4)
    chat_second = models.CharField(max_length=4)
    chat_text = models.TextField(blank=True)
    row = models.ForeignKey(StandupRow, null=True, blank=True, on_delete=models.SET_NULL, related_name="discrepancies")
    state = models.CharField(max_length=10, choices=STATES, default=PENDING)
    note = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-date", "employee__name"]
        verbose_name = "yesterday discrepancy"
        verbose_name_plural = "yesterday discrepancies"

    def __str__(self):
        return f"{self.employee.name} {self.date:%d-%m-%Y}: stored {self.stored_label or 'blank'}, chat {self.chat_label}"

    @property
    def chat_label(self):
        return self.chat_first if self.chat_first == self.chat_second else f"{self.chat_first}/{self.chat_second}"


class ExceptionCase(models.Model):
    """An EX (exceptional) entry waiting for the operator to set the final status."""
    OPEN, RESOLVED = "open", "resolved"
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="exceptions")
    date = models.DateField()
    chat_text = models.TextField(blank=True)
    why = models.CharField(max_length=200, blank=True)
    row = models.ForeignKey(StandupRow, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    state = models.CharField(max_length=10, choices=[(OPEN, "Pending"), (RESOLVED, "Resolved")], default=OPEN)
    final_label = models.CharField(max_length=10, blank=True)
    remark = models.CharField(max_length=300, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    resolved_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    resolved_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["state", "-date", "employee__name"]
        unique_together = [("employee", "date")]
        verbose_name = "exception"

    def __str__(self):
        return f"EX {self.employee.name} {self.date:%d-%m-%Y}"


class StandupMark(models.Model):
    """
    Stand-up attendance marked by hand on the Stand-up grid — for people whose chat could not be
    imported. 'attended' True = was in the stand-up, False = was NOT (this overrides the chat).
    A day with no mark and no imported chat line counts as a missed stand-up in the reports.
    """
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="standup_marks")
    date = models.DateField()
    attended = models.BooleanField(default=True)
    note = models.CharField(max_length=300, blank=True)
    marked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    marked_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("employee", "date")]
        ordering = ["date", "employee__name"]
        verbose_name = "stand-up mark"

    def __str__(self):
        return f"Stand-up {self.employee.name} {self.date:%d-%m-%Y}: {'attended' if self.attended else 'not attended'}"


def standup_done(company, employee_ids, start, end):
    """
    The set of (employee id, date) that count as 'attended the stand-up':
    imported chat lines that were saved, plus manual 'attended' marks, minus manual 'not attended' marks.
    """
    done = set(StandupRow.objects.filter(
        post__batch__company=company, post__batch__state=ImportBatch.CONFIRMED, employee_id__in=employee_ids,
        post__date__range=(start, end), action=StandupRow.SAVE)
        .exclude(result__startswith="Held back").values_list("employee_id", "post__date"))
    for m in StandupMark.objects.filter(company=company, employee_id__in=employee_ids, date__range=(start, end)):
        if m.attended:
            done.add((m.employee_id, m.date))
        else:
            done.discard((m.employee_id, m.date))
    return done
