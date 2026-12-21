import hashlib
import json

from django.conf import settings
from django.db import connection, models, transaction
from django.utils import timezone


class AuditLog(models.Model):
    """Append-only audit trail. UPDATE/DELETE/TRUNCATE are blocked by a DB trigger
    (migration 0002) and by this model; rows are hash-chained so tampering is detectable."""

    at = models.DateTimeField(default=timezone.now, db_index=True)
    user = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT,
                             db_constraint=False)
    on_behalf_of = models.CharField(max_length=150, blank=True)
    ip = models.GenericIPAddressField(null=True, blank=True)
    action = models.CharField(max_length=40, db_index=True)
    object_type = models.CharField(max_length=80, db_index=True)
    object_id = models.CharField(max_length=64, blank=True, db_index=True)
    object_repr = models.CharField(max_length=200, blank=True)
    diff = models.JSONField(default=dict, blank=True)
    reason = models.TextField(blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    row_hash = models.CharField(max_length=64, blank=True)

    class Meta:
        ordering = ["-id"]

    def payload(self):
        return json.dumps(
            {
                "at": self.at.isoformat(), "user": self.user_id, "obo": self.on_behalf_of, "ip": self.ip,
                "action": self.action, "type": self.object_type, "id": self.object_id,
                "repr": self.object_repr, "diff": self.diff, "reason": self.reason, "prev": self.prev_hash,
            },
            sort_keys=True, default=str,
        )

    def compute_hash(self):
        return hashlib.sha256(self.payload().encode()).hexdigest()

    def save(self, *args, **kwargs):
        if self.pk:
            raise PermissionError("Audit log rows cannot be changed.")
        with transaction.atomic():
            if connection.vendor == "postgresql":
                with connection.cursor() as c:
                    c.execute("SELECT pg_advisory_xact_lock(724001)")
            last = AuditLog.objects.order_by("-id").values_list("row_hash", flat=True).first()
            self.prev_hash = last or ""
            self.row_hash = self.compute_hash()
            super().save(*args, **kwargs)

    def delete(self, *args, **kwargs):
        raise PermissionError("Audit log rows cannot be deleted.")


def verify_chain():
    """Return (ok, first_bad_id)."""
    prev = ""
    for row in AuditLog.objects.order_by("id").iterator():
        if row.prev_hash != prev or row.compute_hash() != row.row_hash:
            return False, row.id
        prev = row.row_hash
    return True, None
