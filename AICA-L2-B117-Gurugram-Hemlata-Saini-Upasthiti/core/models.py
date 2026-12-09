"""
Core tables: user rights, which companies a user may open, the audit log,
app settings and the backup history.
"""
from django.conf import settings
from django.db import models


# code, label, group shown on screen, given to which preset roles
RIGHTS = [
    ("view_data", "View data and reports", "Everyday", ["viewer", "operator"]),
    ("import_feeds", "Import stand-up, daily update and timesheet files, and confirm them", "Everyday", ["operator"]),
    ("mark_attendance", "Mark or edit attendance for unlocked dates", "Everyday", ["operator"]),
    ("add_employees", "Add new employees (on screen or by Excel import)", "Everyday", []),
    ("edit_masters", "Edit employee and company master data, lookup lists and aliases", "Admin-level", []),
    ("edit_personal_data", "Edit personal data (PAN, DOB, address, mobile, father's name)", "Admin-level", []),
    ("edit_opening_leave", "Edit opening leave data, leave quotas and intern accruals", "Admin-level", []),
    ("edit_imported_data", "Edit already-imported stand-up, daily update and timesheet records", "Admin-level", []),
    ("edit_locked", "Edit locked months or past data", "Admin-level", []),
    ("approve_comp_off", "Approve or reject comp offs", "Admin-level", []),
    ("manage_leave_types", "Manage leave types and keywords", "Admin-level", []),
    ("manage_holidays", "Manage holidays and weekly offs", "Admin-level", []),
    ("manage_users", "Manage users and their rights", "Admin-level", []),
    ("manage_backups", "Run, configure and restore backups", "Admin-level", []),
    ("view_audit", "View the audit log", "Admin-level", []),
]


class Right(models.Model):
    """
    Holds no data. It only exists to own the list of rights (Django permissions)
    that Admin ticks per user on the Permissions screen.

    To add a new right: add a line to RIGHTS above, then run
    `python manage.py makemigrations core && python manage.py migrate`.
    """
    RIGHTS = RIGHTS

    class Meta:
        managed = False            # no database table
        default_permissions = ()
        permissions = [(code, label) for code, label, _g, _r in RIGHTS]

    @classmethod
    def codes(cls):
        return [r[0] for r in cls.RIGHTS]

    @classmethod
    def preset(cls, role):
        return [code for code, _l, _g, roles in cls.RIGHTS if role in roles]


class UserCompanyAccess(models.Model):
    """Which client companies a (non-admin) user may open."""
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="company_access")
    company = models.ForeignKey("masters.Company", on_delete=models.CASCADE, related_name="user_access")

    class Meta:
        unique_together = [("user", "company")]


class AuditLog(models.Model):
    """One row for every create, edit or delete of tracked data."""
    CREATE, UPDATE, DELETE = "create", "update", "delete"
    ACTIONS = [(CREATE, "Created"), (UPDATE, "Edited"), (DELETE, "Deleted"), ("import", "Imported"),
               ("rights", "Rights changed"), ("backup", "Backup"), ("restore", "Restored"),
               ("login", "Logged in"), ("login_failed", "Log-in failed"),
               ("report", "Report generated")]

    at = models.DateTimeField(auto_now_add=True, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, on_delete=models.SET_NULL)
    company = models.ForeignKey("masters.Company", null=True, blank=True, on_delete=models.SET_NULL)
    action = models.CharField(max_length=15, choices=ACTIONS)
    model = models.CharField("Record type", max_length=60, db_index=True)
    object_id = models.CharField(max_length=40)
    object_repr = models.CharField("Record", max_length=250)
    # {"field label": [old value, new value], ...}
    changes = models.JSONField(default=dict)
    reason = models.TextField(blank=True)
    ip = models.CharField(max_length=45, blank=True)

    class Meta:
        ordering = ["-at", "-id"]

    def __str__(self):
        return f"{self.at:%d-%m-%Y %H:%M} {self.user} {self.action} {self.object_repr}"


class AppSetting(models.Model):
    """Single row of app-wide settings, edited on the Settings screen."""
    backup_folder = models.CharField(max_length=400, blank=True,
                                     help_text=r"Local folder for automatic backups, e.g. D:\Upasthiti Backups")
    backup_keep = models.PositiveIntegerField("Backups to keep", default=30)
    backup_hour = models.PositiveSmallIntegerField("Daily backup hour (0–23)", default=19)
    last_backup_at = models.DateTimeField(null=True, blank=True)

    def __str__(self):
        return "Settings"

    @classmethod
    def get(cls):
        obj, _ = cls.objects.get_or_create(pk=1)
        return obj


class BackupRecord(models.Model):
    KINDS = [("auto", "Automatic"), ("manual", "Backup now"), ("pre-restore", "Before restore"), ("restore", "Restore")]
    at = models.DateTimeField(auto_now_add=True)
    kind = models.CharField(max_length=12, choices=KINDS)
    file = models.CharField(max_length=500, blank=True)
    size = models.BigIntegerField(default=0)
    ok = models.BooleanField(default=True)
    message = models.TextField(blank=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL)

    class Meta:
        ordering = ["-at"]


class LoginFailure(models.Model):
    """Failed log-in attempts, used to pause an account after repeated failures."""
    username = models.CharField(max_length=150, db_index=True)
    at = models.DateTimeField(auto_now_add=True)
    ip = models.CharField(max_length=45, blank=True)
