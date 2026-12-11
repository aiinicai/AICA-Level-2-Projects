import os
import sys

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "../.."))
for p in (
    ROOT,
    os.path.join(ROOT, "apps"),
    os.path.join(ROOT, "packages/core/src"),
    os.path.join(ROOT, "packages/msme/src"),
    os.path.join(ROOT, "packages/tds_recon/src"),
    os.path.join(ROOT, "packages/gst_rag/src"),
):
    if p not in sys.path:
        sys.path.insert(0, p)

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from tax_core.config import get_settings

from apps.api.routers import (
    audit,
    auth,
    clients,
    dashboard,
    gst,
    health,
    jobs,
    msme,
    tds,
)

settings = get_settings()

app = FastAPI(title=settings.app_name, version="0.1.0")
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

prefix = settings.api_prefix
app.include_router(health.router, prefix=prefix)
app.include_router(auth.router, prefix=prefix)
app.include_router(clients.router, prefix=prefix)
app.include_router(jobs.router, prefix=prefix)
app.include_router(msme.router, prefix=prefix)
app.include_router(gst.router, prefix=prefix)
app.include_router(tds.router, prefix=prefix)
app.include_router(audit.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)

DISCLAIMER = (
    "All outputs are drafts for professional review only—not legal or tax advice."
)


@app.get("/")
def root() -> dict:
    return {"name": settings.app_name, "disclaimer": DISCLAIMER}