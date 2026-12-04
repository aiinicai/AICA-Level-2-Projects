from fastapi import APIRouter, Depends, HTTPException, Query

from app.core.security import CurrentUser, get_current_user, require_admin, require_menu_auth
from app.core.sheets_status import sheets_configured
from app.schemas.billing import MenuItemIn
from app.services import local_store
from app.sheets.repository import get_repo

router = APIRouter(prefix="/menu", tags=["menu"])


@router.get("")
def list_menu(
    active_only: bool = Query(True),
    user: CurrentUser = Depends(get_current_user),
):
    if not sheets_configured():
        return local_store.load_menu(active_only=active_only)
    try:
        return get_repo().get_menu(active_only=active_only)
    except Exception:
        return local_store.load_menu(active_only=active_only)


@router.post("")
def create_menu_item(body: MenuItemIn, user: CurrentUser = Depends(require_menu_auth)):
    item = {
        "Item Code": body.item_code,
        "Category": body.category,
        "Item Name": body.item_name,
        "Rate": body.rate or "",
        "Tax Type": body.tax_type,
        "Active": body.active,
    }
    if not sheets_configured():
        out = local_store.upsert_menu_item(item)
        try:
            from app.services.sheets_mirror import maybe_mirror_async

            maybe_mirror_async()
        except Exception:
            pass
        return out
    return get_repo().upsert_menu_item(item)


@router.patch("/{code}")
def patch_menu_item(code: str, body: dict, user: CurrentUser = Depends(require_menu_auth)):
    if sheets_configured():
        repo = get_repo()
        existing = next(
            (m for m in repo.get_menu(active_only=False, force=True) if m.get("Item Code") == code),
            None,
        )
    else:
        existing = next(
            (m for m in local_store.load_menu(active_only=False) if m.get("Item Code") == code),
            None,
        )
    if not existing:
        raise HTTPException(404, "Item not found")
    mapped = {
        "Item Code": code,
        "Category": body.get("category", body.get("Category", existing["Category"])),
        "Item Name": body.get("item_name", body.get("Item Name", existing["Item Name"])),
        "Rate": str(body.get("rate", body.get("Rate", existing.get("Rate", "")))),
        "Tax Type": body.get("tax_type", body.get("Tax Type", existing.get("Tax Type", "GST"))),
        "Active": body.get("active", body.get("Active", existing.get("Active", "Yes"))),
    }
    if not sheets_configured():
        out = local_store.upsert_menu_item(mapped)
        try:
            from app.services.sheets_mirror import maybe_mirror_async

            maybe_mirror_async()
        except Exception:
            pass
        return out
    return get_repo().upsert_menu_item(mapped)


@router.delete("/{code}")
def delete_menu_item(code: str, user: CurrentUser = Depends(require_menu_auth)):
    if sheets_configured():
        existing = next(
            (m for m in get_repo().get_menu(active_only=False, force=True) if m.get("Item Code") == code),
            None,
        )
        if not existing:
            raise HTTPException(404, "Item not found")
        get_repo().upsert_menu_item({
            **{k: existing.get(k, "") for k in ("Item Code", "Category", "Item Name", "Rate", "Tax Type")},
            "Item Code": code,
            "Active": "No",
        })
        return {"ok": True, "item_code": code}
    if not local_store.deactivate_menu_item(code):
        raise HTTPException(404, "Item not found")
    return {"ok": True, "item_code": code}


@router.post("/reload-seed")
def reload_seed(user: CurrentUser = Depends(require_admin)):
    """Reload all items from Menu.pdf / seed catalog into local store."""
    rows = local_store.reset_menu_from_seed()
    return {"count": len(rows), "message": f"Loaded {len(rows)} menu items"}
