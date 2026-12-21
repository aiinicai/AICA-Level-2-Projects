"""A small job queue in PostgreSQL (no Redis/Celery): SELECT ... FOR UPDATE SKIP LOCKED.

Payloads carry ids only, never document text. Handlers are idempotent so a job can
safely run again after a crash.
"""
import datetime as dt
import logging
import traceback

from django.db import IntegrityError, transaction
from django.utils import timezone

from .models import Job

log = logging.getLogger("ca.jobs")
HANDLERS = {}
MAX_ATTEMPTS = 5
STALE_MINUTES = 15


def handler(kind):
    def deco(fn):
        HANDLERS[kind] = fn
        return fn
    return deco


def enqueue(kind, payload, key=None, delay_seconds=0):
    key = key or f"{kind}:{sorted(payload.items())}"
    try:
        with transaction.atomic():
            return Job.objects.create(kind=kind, payload=payload, idempotency_key=key,
                                      next_run_at=timezone.now() + dt.timedelta(seconds=delay_seconds))
    except IntegrityError:
        job = Job.objects.get(idempotency_key=key)
        if job.status == Job.FAILED:  # allow an explicit re-queue
            job.status, job.attempts, job.next_run_at = Job.QUEUED, 0, timezone.now()
            job.save(update_fields=["status", "attempts", "next_run_at"])
        return job


def claim():
    with transaction.atomic():
        job = (Job.objects.select_for_update(skip_locked=True)
               .filter(status=Job.QUEUED, next_run_at__lte=timezone.now()).order_by("next_run_at", "id").first())
        if not job:
            return None
        job.status, job.heartbeat_at = Job.RUNNING, timezone.now()
        job.attempts += 1
        job.save(update_fields=["status", "heartbeat_at", "attempts"])
        return job


def run(job):
    fn = HANDLERS.get(job.kind)
    try:
        if fn is None:
            raise RuntimeError(f"No handler for {job.kind}")
        fn(**job.payload)
    except Exception as e:  # noqa: BLE001 - every failure is recorded and retried
        job.last_error = f"{type(e).__name__}: {str(e)[:300]}"
        log.warning("job %s %s failed: %s", job.pk, job.kind, job.last_error)
        log.debug(traceback.format_exc())
        if job.attempts >= MAX_ATTEMPTS:
            job.status = Job.FAILED
        else:
            job.status = Job.QUEUED
            job.next_run_at = timezone.now() + dt.timedelta(seconds=min(60 * 2 ** job.attempts, 3600))
        job.save(update_fields=["status", "last_error", "next_run_at"])
        return False
    job.status, job.last_error = Job.DONE, ""
    job.save(update_fields=["status", "last_error"])
    return True


def run_pending(limit=100):
    done = 0
    while done < limit:
        job = claim()
        if not job:
            break
        run(job)
        done += 1
    return done


def requeue_stale():
    cutoff = timezone.now() - dt.timedelta(minutes=STALE_MINUTES)
    return Job.objects.filter(status=Job.RUNNING, heartbeat_at__lt=cutoff).update(status=Job.QUEUED)
