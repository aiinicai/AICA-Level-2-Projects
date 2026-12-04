from fastapi import APIRouter

from app.api import (
    adjustments,
    admin,
    auth,
    dashboard,
    guests,
    invoices,
    kots,
    menu,
    public_bills,
    receipts,
    references,
    reports,
    settings,
    sheets_sync,
)


def build_api_router() -> APIRouter:
    api = APIRouter(prefix="/api")
    api.include_router(auth.router)
    api.include_router(settings.router)
    api.include_router(menu.router)
    api.include_router(admin.router)
    api.include_router(guests.router)
    api.include_router(references.router)
    api.include_router(invoices.router)
    api.include_router(kots.router)
    api.include_router(receipts.router)
    api.include_router(adjustments.router)
    api.include_router(reports.router)
    api.include_router(dashboard.router)
    api.include_router(sheets_sync.router)
    api.include_router(public_bills.router)
    return api
