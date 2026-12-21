from django.db import models
from django.utils import timezone


class Job(models.Model):
    QUEUED, RUNNING, DONE, FAILED = "QUEUED", "RUNNING", "DONE", "FAILED"
    kind = models.CharField(max_length=40)
    payload = models.JSONField(default=dict)
    status = models.CharField(max_length=8, default=QUEUED, db_index=True)
    attempts = models.PositiveSmallIntegerField(default=0)
    next_run_at = models.DateTimeField(default=timezone.now, db_index=True)
    heartbeat_at = models.DateTimeField(null=True, blank=True)
    idempotency_key = models.CharField(max_length=200, unique=True)
    last_error = models.CharField(max_length=400, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-id"]


class WorkerHeartbeat(models.Model):
    name = models.CharField(max_length=40, primary_key=True)
    at = models.DateTimeField(default=timezone.now)
    note = models.CharField(max_length=200, blank=True)


class AppFolders(models.Model):
    """Initial setup: the three working folders, chosen on the Initial setup page (one row only).
    Blank = the default inside the app folder."""

    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    incoming_path = models.CharField("Incoming Notices folder", max_length=400, blank=True)
    vault_path = models.CharField("Filed notices (vault) folder", max_length=400, blank=True)
    staging_path = models.CharField("Working copies folder", max_length=400, blank=True)
    completed_at = models.DateTimeField(null=True, blank=True)

    @classmethod
    def get(cls):
        obj = cls.objects.filter(pk=1).first()
        return obj or cls(pk=1)
