from fastapi import APIRouter, Depends

from app.core.security import CurrentUser, get_current_user
from app.core.sheets_status import sheets_configured
from app.schemas.billing import ReferenceIn
from app.sheets.repository import get_repo

router = APIRouter(prefix="/references", tags=["references"])

_LOCAL_REFS: list[dict[str, str]] = []


@router.get("")
def list_references(user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        return [r for r in _LOCAL_REFS if (r.get("Active") or "Yes") == "Yes"]
    try:
        return get_repo().get_references(active_only=True)
    except Exception:
        return []


@router.post("")
def add_reference(body: ReferenceIn, user: CurrentUser = Depends(get_current_user)):
    if not sheets_configured():
        row = {
            "Reference Name": body.name,
            "Commission %": str(body.commission_pct),
            "Mobile": body.mobile,
            "Active": "Yes",
        }
        _LOCAL_REFS.append(row)
        return row
    return get_repo().add_reference(body.name, str(body.commission_pct), body.mobile)
