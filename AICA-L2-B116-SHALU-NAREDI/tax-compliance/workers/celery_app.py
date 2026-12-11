import os
import sys

from celery import Celery

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
for p in (
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    if p not in sys.path:
        sys.path.insert(0, p)

from tax_core.config import get_settings

settings = get_settings()

celery_app = Celery("tax_compliance", broker=settings.redis_url, backend=settings.redis_url)
celery_app.conf.task_routes = {"workers.tasks.*": {"queue": "default"}}
celery_app.conf.task_always_eager = os.getenv("CELERY_ALWAYS_EAGER", "0") == "1"
celery_app.conf.task_eager_propagates = True
celery_app.autodiscover_tasks(["workers"])