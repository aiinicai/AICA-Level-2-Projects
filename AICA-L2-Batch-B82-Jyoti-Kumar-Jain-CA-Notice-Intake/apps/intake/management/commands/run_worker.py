"""Background worker: checks the Incoming folders and reads new files.

Run it in its own window next to the web server:  python manage.py run_worker
"""
import logging
import time

from django.conf import settings
from django.core.management.base import BaseCommand
from django.db import close_old_connections
from django.utils import timezone

from apps.core import jobs
from apps.core.models import WorkerHeartbeat
from apps.intake import pipeline

log = logging.getLogger("ca.worker")


def beat(note=""):
    WorkerHeartbeat.objects.update_or_create(name="worker", defaults={"at": timezone.now(), "note": note[:200]})


class Command(BaseCommand):
    help = "Check Incoming folders and process queued files. --once runs a single round."

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true")

    def handle(self, *args, once=False, **kw):
        n = jobs.requeue_stale()
        if n:
            log.info("re-queued %s interrupted job(s)", n)
        last_poll = last_clean = 0.0
        while True:
            if not once:
                close_old_connections()
            try:
                now = time.monotonic()
                if once or now - last_poll >= settings.CA_WORKER_POLL_SECONDS:
                    found = pipeline.poll_all()
                    last_poll = now
                    if found:
                        log.info("%s new file(s) found", found)
                if once or now - last_clean >= 24 * 3600:
                    pipeline.clean_staging()
                    last_clean = now
                from apps.intake import mail
                got = mail.poll_all()
                if got:
                    log.info("%s attachment(s) from Gmail", got)
                done = jobs.run_pending(limit=20)
                beat(f"{done} job(s) in last round")
            except Exception as e:  # noqa: BLE001 - keep the worker alive; the error is visible on the status page
                log.warning("worker round failed: %s", type(e).__name__)
                try:
                    beat(f"error: {type(e).__name__}")
                except Exception:  # noqa: BLE001
                    pass
            if once:
                # a second pass so a file seen for the first time can settle and be picked up
                return
            time.sleep(5)
