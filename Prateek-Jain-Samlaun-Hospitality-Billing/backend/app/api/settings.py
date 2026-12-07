from fastapi import APIRouter, Depends

from app.core.cache import cache
from app.core.security import CurrentUser, get_current_user, require_admin
from app.core.sheets_status import sheets_configured
from app.services import local_store
from app.sheets.repository import get_repo

router = APIRouter(prefix="/settings", tags=["settings"])


@router.get("")
def get_settings(user: CurrentUser = Depends(get_current_user)):
    from app.core.config import get_settings as app_settings
    from app.services.numbering import normalize_station_id

    if not sheets_configured():
        data = local_store.load_settings()
    else:
        try:
            data = get_repo().get_settings()
        except Exception:
            data = local_store.load_settings()
    # Per-PC only — never overwritten by Google Sheet sync
    data = dict(data)
    data["Station ID"] = normalize_station_id(app_settings().station_id)
    return data


@router.put("")
def put_settings(body: dict[str, str], user: CurrentUser = Depends(require_admin)):
    if not sheets_configured():
        out = local_store.save_settings(body)
        try:
            from app.services.sheets_mirror import maybe_mirror_async

            maybe_mirror_async()
        except Exception:
            pass
        return out
    updated = get_repo().update_settings(body)
    cache.invalidate("settings")
    return updated
