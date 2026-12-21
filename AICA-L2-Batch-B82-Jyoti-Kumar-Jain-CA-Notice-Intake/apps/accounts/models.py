from datetime import timedelta

from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.db import models
from django.db.models import Q
from django.utils import timezone


class User(AbstractUser):
    """Office user. Admin is a flag on a Partner account (decided 15-12-2026)."""

    PARTNER, SENIOR, JUNIOR = "PARTNER", "SENIOR", "JUNIOR"
    ROLE_CHOICES = [(PARTNER, "Partner"), (SENIOR, "Senior"), (JUNIOR, "Junior")]

    role = models.CharField(max_length=10, choices=ROLE_CHOICES, default=JUNIOR)
    is_admin = models.BooleanField("Technical admin", default=False)
    is_verifier = models.BooleanField("May verify notices (seniors)", default=False)
    all_groups_visibility = models.BooleanField(
        default=False, help_text="Sees every non-restricted case. Default on for partners."
    )
    designation = models.CharField(max_length=80, blank=True)
    mobile = models.CharField(max_length=20, blank=True)
    perm_overrides = models.JSONField(default=dict, blank=True)
    failed_logins = models.PositiveIntegerField(default=0)
    locked_until = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["first_name", "last_name", "username"]

    def __str__(self):
        return self.get_full_name() or self.username

    @property
    def is_partner(self):
        return self.role == self.PARTNER

    def is_locked(self):
        return bool(self.locked_until and self.locked_until > timezone.now())

    def register_failure(self):
        self.failed_logins += 1
        if self.failed_logins >= settings.CA_LOCKOUT_ATTEMPTS:
            self.locked_until = timezone.now() + timedelta(minutes=settings.CA_LOCKOUT_MINUTES)
            self.failed_logins = 0
        self.save(update_fields=["failed_logins", "locked_until"])

    def clear_failures(self):
        if self.failed_logins or self.locked_until:
            self.failed_logins = 0
            self.locked_until = None
            self.save(update_fields=["failed_logins", "locked_until"])

    def principals(self, on_date=None):
        """This user plus everyone they are an active substitute for."""
        on_date = on_date or timezone.localdate()
        ids = set(
            Substitute.objects.filter(substitute=self, from_date__lte=on_date, to_date__gte=on_date)
            .values_list("principal_id", flat=True)
        )
        ids.add(self.pk)
        return ids


class LoginHistory(models.Model):
    LOGIN, LOGOUT, FAILED, LOCKED, TIMEOUT = "LOGIN", "LOGOUT", "FAILED", "LOCKED", "TIMEOUT"
    EVENTS = [(e, e.title()) for e in (LOGIN, LOGOUT, FAILED, LOCKED, TIMEOUT)]

    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    username_tried = models.CharField(max_length=150, blank=True)
    at = models.DateTimeField(default=timezone.now, db_index=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    event = models.CharField(max_length=10, choices=EVENTS)
    success = models.BooleanField(default=False)

    class Meta:
        ordering = ["-at"]


class Substitute(models.Model):
    principal = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="substituted_by")
    substitute = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="substitutes_for")
    from_date = models.DateField()
    to_date = models.DateField()
    group = models.ForeignKey("masters.Group", null=True, blank=True, on_delete=models.PROTECT,
                              help_text="Leave blank for all groups")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["-from_date"]
        constraints = [
            models.CheckConstraint(condition=Q(to_date__gte=models.F("from_date")), name="substitute_dates_ordered"),
            models.CheckConstraint(condition=~Q(principal=models.F("substitute")), name="substitute_not_self"),
        ]

    def __str__(self):
        return f"{self.substitute} for {self.principal} ({self.from_date:%d-%m-%Y} to {self.to_date:%d-%m-%Y})"


class VisibilityGrant(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="visibility_grants")
    group = models.ForeignKey("masters.Group", null=True, blank=True, on_delete=models.CASCADE)
    assessee = models.ForeignKey("masters.Assessee", null=True, blank=True, on_delete=models.CASCADE)

    class Meta:
        constraints = [
            models.CheckConstraint(
                condition=(Q(group__isnull=False) & Q(assessee__isnull=True))
                | (Q(group__isnull=True) & Q(assessee__isnull=False)),
                name="grant_group_xor_assessee",
            ),
            models.UniqueConstraint(fields=["user", "group"], condition=Q(group__isnull=False), name="uniq_grant_group"),
            models.UniqueConstraint(fields=["user", "assessee"], condition=Q(assessee__isnull=False), name="uniq_grant_assessee"),
        ]

    def __str__(self):
        return f"{self.user}: {self.group or self.assessee}"
