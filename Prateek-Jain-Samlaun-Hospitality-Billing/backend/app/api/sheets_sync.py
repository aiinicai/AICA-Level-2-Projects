from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, Field

from app.core.config import get_settings
from app.core.security import CurrentUser, get_current_user, require_admin
from app.services.sheets_mirror import pull_via_gas, push_local_to_sheets, sheets_status

router = APIRouter(prefix="/sheets", tags=["sheets"])


class UnlockIn(BaseModel):
    password: str = Field(min_length=1)


@router.get("/status")
def get_sheets_status(user: CurrentUser = Depends(get_current_user)):
    return sheets_status()


@router.post("/unlock")
def unlock_sheets_panel(body: UnlockIn, user: CurrentUser = Depends(get_current_user)):
    want = (get_settings().sheets_panel_password or "").strip()
    if not want or body.password.strip() != want:
        raise HTTPException(403, "Wrong password")
    return {"ok": True}


@router.post("/sync")
def sync_to_sheets(user: CurrentUser = Depends(require_admin)):
    """Push this PC's local data → Google Sheet."""
    try:
        return push_local_to_sheets()
    except FileNotFoundError as e:
        raise HTTPException(400, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Google Sheets sync failed: {e}")


@router.post("/pull")
def pull_from_sheets(user: CurrentUser = Depends(get_current_user)):
    """Pull shared Google Sheet → this PC's local database."""
    try:
        return pull_via_gas()
    except FileNotFoundError as e:
        raise HTTPException(400, str(e))
    except ValueError as e:
        raise HTTPException(400, str(e))
    except Exception as e:
        raise HTTPException(502, f"Google Sheets pull failed: {e}")
