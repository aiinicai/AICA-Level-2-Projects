"""
Master data: client companies, employees, the small lookup lists and name aliases.

Every table that belongs to one client company has a `company` field, so all
screens and reports can work on the currently selected company only.
"""
import datetime

from django.db import models

from . import validators as v


class Company(models.Model):
    WEEKDAYS = [(0, "Monday"), (1, "Tuesday"), (2, "Wednesday"), (3, "Thursday"),
                (4, "Friday"), (5, "Saturday"), (6, "Sunday")]

    sr_no = models.PositiveIntegerField("Sr No", null=True, blank=True)
    code = models.CharField("Company Code", max_length=20, unique=True,
                            help_text="Short code, e.g. DEMOTECH")
    name = models.CharField("Company Name", max_length=200, unique=True)
    short_name = models.CharField("Short Name", max_length=40, blank=True,
                                  help_text="Used in report titles, e.g. DEMOTECH")
    pan = models.CharField("PAN", max_length=10, blank=True, validators=[v.validate_pan])
    gstin = models.CharField("GSTIN", max_length=15, blank=True, validators=[v.validate_gstin])
    tan = models.CharField("TAN", max_length=10, blank=True, validators=[v.validate_tan])
    cin = models.CharField("CIN", max_length=21, blank=True, validators=[v.validate_cin])
    address = models.TextField(blank=True)
    state = models.CharField(max_length=60, blank=True)
    director = models.CharField(max_length=200, blank=True)
    authorised_signatory = models.CharField("Authorised Signatory", max_length=200, blank=True)
    contact_person = models.CharField("Contact Person", max_length=120, blank=True)
    esi_no = models.CharField("ESI No", max_length=30, blank=True)
    pf_no = models.CharField("PF No", max_length=30, blank=True)
    email = models.CharField("Email ID", max_length=200, blank=True, validators=[v.validate_email_list])
    phone = models.CharField(max_length=60, blank=True)
    logo = models.ImageField(upload_to="logos/", blank=True, help_text="Used in the PowerPoint report")
    # Weekly offs stored as weekday numbers, e.g. "5,6" = Saturday and Sunday.
    weekly_offs = models.CharField("Weekly offs", max_length=20, default="5,6")
    fy_start_month = models.PositiveSmallIntegerField("FY start month", default=4)
    comp_off_expiry_days = models.PositiveIntegerField("Comp-off expiry (days)", default=90)
    tracking_start = models.DateField(
        "Daily tracking starts", default=datetime.date(2026, 12, 1),
        help_text="First day processed in Upasthiti. Opening leave data is as of the day before.")
    is_active = models.BooleanField("Active", default=True)

    class Meta:
        ordering = ["name"]
        verbose_name_plural = "companies"

    def __str__(self):
        return self.short_name or self.code

    @property
    def weekly_off_days(self) -> set[int]:
        return {int(x) for x in self.weekly_offs.split(",") if x.strip().isdigit()}

    @property
    def weekly_off_names(self) -> str:
        names = dict(self.WEEKDAYS)
        return ", ".join(names[d] for d in sorted(self.weekly_off_days))

    @property
    def opening_date(self):
        return self.tracking_start - datetime.timedelta(days=1)

    def clean(self):
        v.check_pan_matches_gstin(self.pan, self.gstin)


class LookupBase(models.Model):
    """Shared shape of the small lists (department, project, team, designation)."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    name = models.CharField(max_length=150)
    is_active = models.BooleanField("Active", default=True)

    class Meta:
        abstract = True
        ordering = ["name"]

    def __str__(self):
        return self.name


class Department(LookupBase):
    class Meta(LookupBase.Meta):
        unique_together = [("company", "name")]


class Project(LookupBase):
    full_name = models.CharField("Project Name", max_length=200, blank=True,
                                 help_text="Longer name, if different from the short project name")

    class Meta(LookupBase.Meta):
        unique_together = [("company", "name")]


class Team(LookupBase):
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta(LookupBase.Meta):
        unique_together = [("company", "name")]


class Designation(LookupBase):
    class Meta(LookupBase.Meta):
        unique_together = [("company", "name")]


class Employee(models.Model):
    SALUTATIONS = [("Mr.", "Mr."), ("Ms.", "Ms."), ("Mrs.", "Mrs."), ("Dr.", "Dr.")]
    GENDERS = [("M", "Male"), ("F", "Female"), ("O", "Other")]
    TYPE_EMPLOYEE, TYPE_INTERN, TYPE_CONSULTANT = "Employee", "Intern", "Consultant"
    TYPES = [(TYPE_EMPLOYEE, "Employee"), (TYPE_INTERN, "Intern"), (TYPE_CONSULTANT, "Consultant")]
    ACTIVE, INACTIVE = "Active", "Inactive"
    STATUSES = [(ACTIVE, "Active"), (INACTIVE, "Inactive")]

    # Fields shown to everyone but editable only with the "edit personal data" right.
    PERSONAL_FIELDS = ["date_of_birth", "father_name", "pan", "address", "mobile"]

    company = models.ForeignKey(Company, on_delete=models.PROTECT, related_name="employees")
    employee_id = models.CharField("Employee ID", max_length=20)
    salutation = models.CharField(max_length=5, choices=SALUTATIONS, blank=True)
    name = models.CharField("Employee Name", max_length=150)
    gender = models.CharField(max_length=1, choices=GENDERS, blank=True)
    employee_type = models.CharField("Employee Type", max_length=12, choices=TYPES, default=TYPE_EMPLOYEE)
    department = models.ForeignKey(Department, null=True, blank=True, on_delete=models.PROTECT)
    sub_department = models.CharField("Sub-Department", max_length=150, blank=True)
    project = models.ForeignKey(Project, null=True, blank=True, on_delete=models.PROTECT,
                                help_text="Main project (used to group people in reports)")
    other_projects = models.ManyToManyField(Project, blank=True, related_name="other_members",
                                            verbose_name="Other projects")
    team = models.ForeignKey(Team, null=True, blank=True, on_delete=models.PROTECT)
    designation = models.ForeignKey(Designation, null=True, blank=True, on_delete=models.PROTECT)
    team_leader = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                    related_name="team_members", verbose_name="Team Leader")
    reporting_manager = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL,
                                          related_name="reportees", verbose_name="Reporting Manager")
    email = models.CharField("Mail ID", max_length=200, blank=True, validators=[v.validate_email_list])
    date_of_joining = models.DateField("Date of Joining", null=True, blank=True)
    last_working_day = models.DateField("Last Working Day", null=True, blank=True)
    status = models.CharField(max_length=10, choices=STATUSES, default=ACTIVE)
    # --- personal data
    date_of_birth = models.DateField("Date of Birth", null=True, blank=True)
    father_name = models.CharField("Father's Name", max_length=150, blank=True)
    pan = models.CharField("PAN Number", max_length=10, blank=True, validators=[v.validate_pan])
    address = models.TextField(blank=True)
    mobile = models.CharField("Mobile Number", max_length=20, blank=True, validators=[v.validate_mobile])
    remarks = models.TextField(blank=True)

    class Meta:
        ordering = ["name"]
        unique_together = [("company", "employee_id")]
        indexes = [models.Index(fields=["company", "status"])]

    def __str__(self):
        return f"{self.name} ({self.employee_id})"

    @property
    def is_intern(self):
        return self.employee_type == self.TYPE_INTERN

    def is_active_on(self, day) -> bool:
        """True if the person was on the rolls on this date (used by unmarked reports)."""
        if self.date_of_joining and day < self.date_of_joining:
            return False
        if self.last_working_day and day > self.last_working_day:
            return False
        return True


class EmployeeAlias(models.Model):
    """Another way an employee's name is written in the chat files, e.g. 'Md Mohinia'."""
    company = models.ForeignKey(Company, on_delete=models.CASCADE)
    employee = models.ForeignKey(Employee, on_delete=models.CASCADE, related_name="aliases")
    alias = models.CharField(max_length=150)
    # Lower-case, single-spaced copy used for matching.
    alias_key = models.CharField(max_length=150, editable=False)
    created_at = models.DateTimeField(auto_now_add=True)
    source = models.CharField(max_length=40, blank=True, help_text="manual, import, or the file it was learnt from")

    class Meta:
        ordering = ["alias"]
        unique_together = [("company", "alias_key")]
        verbose_name_plural = "employee aliases"

    def __str__(self):
        return f"{self.alias} → {self.employee.name}"

    def save(self, *args, **kwargs):
        self.alias_key = v.name_key(self.alias)
        super().save(*args, **kwargs)
