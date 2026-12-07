"""
Public alias used by APIs when Supabase is the web primary store.

After `install_supabase_backend()`, local_store reads/writes Postgres via the bridge.
This module re-exports local_store so callers can `from app.services import supabase_store`.
"""
from app.services import local_store as _ls

# Re-export common surface
seed_menu_rows = _ls.seed_menu_rows
load_menu = _ls.load_menu
save_menu = _ls.save_menu
upsert_menu_item = _ls.upsert_menu_item
deactivate_menu_item = _ls.deactivate_menu_item
load_settings = _ls.load_settings
save_settings = _ls.save_settings
reset_menu_from_seed = _ls.reset_menu_from_seed
list_guests = _ls.list_guests
get_guest = _ls.get_guest
normalize_mobile = _ls.normalize_mobile
create_guest = _ls.create_guest
find_or_create_guest = _ls.find_or_create_guest
find_guest_by_mobile = _ls.find_guest_by_mobile
upsert_guest = _ls.upsert_guest
update_guest = _ls.update_guest
latest_invoice_date = _ls.latest_invoice_date
resolve_invoice_date = _ls.resolve_invoice_date
list_invoices = _ls.list_invoices
get_invoice = _ls.get_invoice
update_invoice_guest = _ls.update_invoice_guest
get_invoice_items = _ls.get_invoice_items
list_all_invoice_items = _ls.list_all_invoice_items
replace_invoice = _ls.replace_invoice
append_invoice = _ls.append_invoice
cancel_invoice = _ls.cancel_invoice
list_receipts = _ls.list_receipts
get_receipt = _ls.get_receipt
append_receipt = _ls.append_receipt
list_adjustments = _ls.list_adjustments
append_adjustments = _ls.append_adjustments
delete_adjustments_for_invoice = _ls.delete_adjustments_for_invoice
list_kots = _ls.list_kots
get_kot = _ls.get_kot
get_kot_items = _ls.get_kot_items
list_all_kot_items = _ls.list_all_kot_items
append_kot = _ls.append_kot
update_kot_status = _ls.update_kot_status
update_kot = _ls.update_kot
mark_kots_invoiced = _ls.mark_kots_invoiced
list_users = _ls.list_users
get_user = _ls.get_user
upsert_user = _ls.upsert_user
ensure_default_users = _ls.ensure_default_users
