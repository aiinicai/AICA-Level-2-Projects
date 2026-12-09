"""
The evening daily update, the timesheet and comp-off credits.

Stored records (what reports read):
  DailyUpdate    one per employee per day: "gave an update" plus project, team and text
  TimesheetDay   one per employee per day: total submitted hours (re-import replaces it)
  CompOffCredit  one per employee per weekend / holiday date worked: pending → approved / rejected

Draft rows (what the review screens show before Confirm):
  DailyRow       one per person block found in the daily-update Word file
  TimesheetRow   one per employee code and date found in the timesheet Excel file

Both kinds of draft hang off standup.ImportBatch (kind "daily" or "timesheet"), so the
import history, file archive and duplicate-file check work the same as for the stand-up.
"""
import datetime
from decimal import Decimal

from django.conf import settings
from django.db import models

from masters.models import Company, Employee
from standup.models import ImportBatch


class DailyUpdate(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="daily_updates")
    date = models.DateField()
    project = models.CharField(max_length=200, blank=True)
    team = models.CharField(max_length=200, blank=True)
    text = models.TextField(blank=True)
    batch = models.ForeignKey(ImportBatch, null=True, blank=True, on_delete=models.SET_NULL)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("employee", "date")]
        indexes = [models.Index(fields=["company", "date"])]
        ordering = ["date"]
        verbose_name = "daily update"

    def __str__(self):
        return f"{self.employee.name} {self.date:%d-%m-%Y} daily update"


class TimesheetDay(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="timesheet_days")
    date = models.DateField()
    hours = models.DecimalField(max_digits=6, decimal_places=2)
    lines = models.PositiveIntegerField("Timesheet lines", default=1)
    jobs = models.TextField(blank=True)
    batch = models.ForeignKey(ImportBatch, null=True, blank=True, on_delete=models.SET_NULL)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("employee", "date")]
        indexes = [models.Index(fields=["company", "date"])]
        ordering = ["date"]
        verbose_name = "timesheet day"

    def __str__(self):
        return f"{self.employee.name} {self.date:%d-%m-%Y} {self.hours} h"


class CompOffCredit(models.Model):
    PENDING, APPROVED, REJECTED = "pending", "approved", "rejected"
    STATES = [(PENDING, "Pending"), (APPROVED, "Approved"), (REJECTED, "Rejected")]

    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="comp_off_credits")
    date = models.DateField("Date worked")
    day_kind = models.CharField(max_length=20, blank=True, help_text="Holiday name or weekly off")
    days = models.DecimalField(max_digits=3, decimal_places=1, default=Decimal("1"))
    sources = models.CharField(max_length=60, blank=True, help_text="stand-up, daily update, timesheet")
    evidence = models.TextField(blank=True)
    state = models.CharField(max_length=10, choices=STATES, default=PENDING)
    expires_on = models.DateField(null=True, blank=True)
    note = models.CharField(max_length=300, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        unique_together = [("employee", "date")]
        ordering = ["-date", "employee__name"]
        verbose_name = "comp-off credit"

    def __str__(self):
        return f"{self.employee.name} CO {self.days} for {self.date:%d-%m-%Y} ({self.state})"

    def expiry_for(self, company=None):
        c = company or self.company
        return self.date + datetime.timedelta(days=c.comp_off_expiry_days)


# ------------------------------------------------------------------ drafts
class DraftBase(models.Model):
    SAVE, SKIP, NOT_PERSON = "save", "skip", "not_person"
    ACTIONS = [(SAVE, "Save"), (SKIP, "Skip"), (NOT_PERSON, "Not a person")]
    AUTO, CHOOSE, UNMATCHED, PICKED = "auto", "choose", "unmatched", "picked"

    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE)
    number = models.PositiveIntegerField(default=0)
    name_written = models.CharField(max_length=200, blank=True)
    date = models.DateField(null=True, blank=True)
    employee = models.ForeignKey(Employee, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    match_state = models.CharField(max_length=10, default=UNMATCHED)
    confidence = models.PositiveSmallIntegerField(default=0)
    match_why = models.CharField(max_length=300, blank=True)
    candidates = models.JSONField(default=list, blank=True)
    action = models.CharField(max_length=12, choices=ACTIONS, default=SAVE)
    flags = models.JSONField(default=list, blank=True)
    result = models.CharField(max_length=300, blank=True)

    class Meta:
        abstract = True
        ordering = ["number"]


class DailyRow(DraftBase):
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="daily_rows")
    date_text = models.CharField(max_length=200, blank=True)
    date_in_file = models.DateField(null=True, blank=True)
    project = models.CharField(max_length=200, blank=True)
    team = models.CharField(max_length=200, blank=True)
    text = models.TextField(blank=True)
    paragraph = models.PositiveIntegerField(default=0)

    class Meta(DraftBase.Meta):
        verbose_name = "daily update draft row"


class TimesheetRow(DraftBase):
    batch = models.ForeignKey(ImportBatch, on_delete=models.CASCADE, related_name="timesheet_rows")
    code = models.CharField("Employee Code", max_length=40, blank=True)
    hours = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0"))
    lines = models.PositiveIntegerField(default=0)
    jobs = models.TextField(blank=True)
    excel_rows = models.CharField(max_length=300, blank=True)

    class Meta(DraftBase.Meta):
        verbose_name = "timesheet draft row"
