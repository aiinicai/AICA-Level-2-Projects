from fastapi import APIRouter, Depends, HTTPException

from app.core.security import CurrentUser, get_current_user
from app.core.sheets_status import sheets_configured
from app.schemas.billing import AutoAdjustmentIn, ManualAdjustmentIn
from app.services import local_store, ops
from app.sheets.repository import get_repo

router = APIRouter(prefix="/adjustments", tags=["adjustments"])


def _repo_or_none():
    return get_repo() if sheets_configured() else None


@router.get("")
def list_adjustments(user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        return local_store.list_adjustments()
    return [{k: v for k, v in a.items() if k != "_row"} for a in get_repo().get_adjustments()]


@router.post("/auto")
async def auto_adjust(body: AutoAdjustmentIn, user: CurrentUser = Depends(get_current_user)):
    try:
        return await ops.auto_adjust(_repo_or_none(), body.guest_id, user.username)
    except ValueError as e:
        raise HTTPException(400, str(e))


@router.post("/manual")
async def manual_adjust(body: ManualAdjustmentIn, user: CurrentUser = Depends(get_current_user)):
    try:
        return await ops.manual_adjust(_repo_or_none(), body.pairs, user.username, body.method)
    except ValueError as e:
        raise HTTPException(400, str(e))
