"""
Daily attendance and month locks.

Each AttendanceDay holds a status for the first half and the second half of the
day. A full day has the same code in both halves; a half day differs, e.g.
CL + P. Counts and balances use 0.5 per half.

Holidays and weekly offs are NOT stored here: they come from the holiday list
and the company's weekly offs, so changing the holiday list updates every
screen. A stored entry on such a day (e.g. P for someone who worked on a
Sunday) overrides it.
"""
from django.conf import settings
from django.db import models

from masters.models import Company, Employee

PRESENT, HOLIDAY, WEEKLY_OFF, EXCEPTIONAL = "P", "H", "WO", "EX"
FIXED_STATUSES = {
    PRESENT: "Present",
    HOLIDAY: "Holiday",
    WEEKLY_OFF: "Weekly off",
    EXCEPTIONAL: "Exceptional (needs review)",
}


class AttendanceDay(models.Model):
    SOURCES = [("manual", "Marked by hand"), ("bulk", "Bulk marking"), ("standup", "Stand-up import"),
               ("import", "Excel import"), ("review", "Exception review")]

    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="attendance")
    date = models.DateField()
    first_half = models.CharField(max_length=4)
    second_half = models.CharField(max_length=4)
    source = models.CharField(max_length=10, choices=SOURCES, default="manual")
    remark = models.CharField(max_length=300, blank=True)
    chat_text = models.TextField(blank=True, help_text="Original text from the chat file, if imported")
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = [("employee", "date")]
        indexes = [models.Index(fields=["company", "date"])]
        ordering = ["date"]
        verbose_name = "attendance"
        verbose_name_plural = "attendance"

    def __str__(self):
        return f"{self.employee.name} {self.date:%d-%m-%Y} {self.label}"

    @property
    def is_half(self):
        return self.first_half != self.second_half

    @property
    def label(self):
        """'CL' for a full day, 'CL/P' for a half day."""
        return self.first_half if not self.is_half else f"{self.first_half}/{self.second_half}"

    def units(self) -> dict:
        """{'CL': 0.5, 'P': 0.5} or {'P': 1.0}."""
        if not self.is_half:
            return {self.first_half: 1.0}
        return {self.first_half: 0.5, self.second_half: 0.5}


class MonthLock(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    year = models.PositiveSmallIntegerField()
    month = models.PositiveSmallIntegerField()
    locked_at = models.DateTimeField(auto_now_add=True)
    locked_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)

    class Meta:
        unique_together = [("company", "year", "month")]
        ordering = ["-year", "-month"]
        verbose_name = "month lock"

    def __str__(self):
        return f"{self.company} {self.month:02d}-{self.year} locked"
