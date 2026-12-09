"""
Leave set-up: leave types and their chat keywords, holidays, quotas,
intern monthly additions and the opening data as of 30 Nov 2026.
"""
from decimal import Decimal

from django.core.validators import MinValueValidator
from django.db import models

from masters.models import Company, Employee

DEC = {"max_digits": 6, "decimal_places": 2, "default": Decimal("0")}


class LeaveType(models.Model):
    """EL, CL, SL, M, CO, BL, PL, ML, UL — shared by all companies, editable by Admin."""
    code = models.CharField(max_length=4, unique=True)
    name = models.CharField(max_length=60)
    has_quota = models.BooleanField("Has quota / balance", default=False)
    is_paid = models.BooleanField("Paid", default=True)
    is_comp_off = models.BooleanField("Comp off", default=False, help_text="Balance comes from approved comp-off credits")
    carry_forward = models.BooleanField("Carried forward", default=False,
                                        help_text="Unused balance moves to the next financial year (EL). Otherwise it lapses on 31 March.")
    keywords = models.TextField(blank=True, help_text="Words and phrases that mean this leave in chat, one per line")
    color = models.CharField(max_length=7, default="#64748B")
    sort_order = models.PositiveSmallIntegerField(default=10)
    is_active = models.BooleanField("Active", default=True)

    class Meta:
        ordering = ["sort_order", "code"]

    def __str__(self):
        return f"{self.code} – {self.name}"

    def keyword_list(self):
        return [k.strip() for k in self.keywords.splitlines() if k.strip()]


class Holiday(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    date = models.DateField()
    name = models.CharField(max_length=120)

    class Meta:
        ordering = ["date"]
        unique_together = [("company", "date")]

    def __str__(self):
        return f"{self.date:%d-%m-%Y} {self.name}"


class QuotaDefault(models.Model):
    """Annual quota for a company, financial year and employee type, e.g. Employee EL = 18."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    fy = models.PositiveSmallIntegerField("FY start year", help_text="2026 means FY 2026-27")
    employee_type = models.CharField(max_length=12, choices=Employee.TYPES)
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    days = models.DecimalField(**DEC, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = [("company", "fy", "employee_type", "leave_type")]
        verbose_name = "quota default"

    def __str__(self):
        return f"{self.company} FY{self.fy} {self.employee_type} {self.leave_type.code} = {self.days}"


class QuotaOverride(models.Model):
    """A different annual quota for one employee."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="quota_overrides")
    fy = models.PositiveSmallIntegerField("FY start year")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    days = models.DecimalField(**DEC, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = [("employee", "fy", "leave_type")]
        verbose_name = "quota override"

    def __str__(self):
        return f"{self.employee.name} FY{self.fy} {self.leave_type.code} = {self.days}"


class InternAccrualRule(models.Model):
    """Leave added to every intern on the 1st of each month, e.g. EL 1.0 and SL 0.5."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    fy = models.PositiveSmallIntegerField("FY start year")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    monthly_days = models.DecimalField(**DEC, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = [("company", "fy", "leave_type")]
        verbose_name = "intern accrual rule"

    def __str__(self):
        return f"{self.company} FY{self.fy} interns +{self.monthly_days} {self.leave_type.code}/month"


class LeaveAccrual(models.Model):
    """One monthly addition credited to one intern. Created automatically; Admin may change the days."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="accruals")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    month = models.DateField(help_text="First day of the month")
    days = models.DecimalField(**DEC, validators=[MinValueValidator(0)])
    source = models.CharField(max_length=10, choices=[("auto", "Automatic"), ("manual", "Edited")], default="auto")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["month"]
        unique_together = [("employee", "leave_type", "month")]
        verbose_name = "intern leave addition"

    def __str__(self):
        return f"{self.employee.name} {self.month:%b-%Y} +{self.days} {self.leave_type.code}"


class OpeningBalance(models.Model):
    """
    Leave position on the opening date (30 Nov 2026), loaded from Excel.
    brought_forward: balance carried in from earlier years (the EL/CL/SL/M columns of the
                     employee master sheet; quota types only)
    opening_quota: FY quota including intern additions to date (quota types only)
    taken: leave taken from 1 Apr to the opening date (all types)
    """
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="opening_balances")
    fy = models.PositiveSmallIntegerField("FY start year")
    as_of = models.DateField("As of")
    leave_type = models.ForeignKey(LeaveType, on_delete=models.PROTECT)
    brought_forward = models.DecimalField("Brought forward", **DEC)
    opening_quota = models.DecimalField("Opening quota", **DEC, validators=[MinValueValidator(0)])
    taken = models.DecimalField("Taken to opening date", **DEC, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = [("employee", "fy", "leave_type")]
        verbose_name = "opening leave balance"

    def __str__(self):
        return f"{self.employee.name} FY{self.fy} {self.leave_type.code}: quota {self.opening_quota}, taken {self.taken}"


class OpeningCompOff(models.Model):
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="opening_comp_offs")
    fy = models.PositiveSmallIntegerField("FY start year")
    as_of = models.DateField("As of")
    earned = models.DecimalField("Comp off earned to date", **DEC, validators=[MinValueValidator(0)])
    used = models.DecimalField("Comp off used to date", **DEC, validators=[MinValueValidator(0)])

    class Meta:
        unique_together = [("employee", "fy")]
        verbose_name = "opening comp off"

    def __str__(self):
        return f"{self.employee.name} FY{self.fy} CO earned {self.earned}, used {self.used}"
