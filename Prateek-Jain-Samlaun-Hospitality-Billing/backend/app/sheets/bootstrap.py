import logging
from typing import Any

from tenacity import retry, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.core.security import hash_password
from app.sheets.client import get_drive_service, get_spreadsheet
from app.sheets.constants import (
    DEFAULT_SETTINGS,
    MENU_SEED,
    REPORT_TABS,
    SHEETS,
)

logger = logging.getLogger(__name__)


@retry(stop=stop_after_attempt(5), wait=wait_exponential(multiplier=1, min=1, max=20))
def _ensure_worksheet(ss: Any, title: str, headers: list[str]) -> Any:
    try:
        ws = ss.worksheet(title)
    except Exception:
        ws = ss.add_worksheet(title=title, rows=2000, cols=max(len(headers), 12))
        ws.append_row(headers, value_input_option="USER_ENTERED")
        logger.info("Created sheet tab: %s", title)
        return ws

    existing = ws.row_values(1)
    if not existing:
        ws.append_row(headers, value_input_option="USER_ENTERED")
    elif existing[: len(headers)] != headers:
        # Do not overwrite user data; only fill missing header cells if empty sheet-ish
        if all(not c for c in existing):
            ws.update("A1", [headers], value_input_option="USER_ENTERED")
    return ws


def _ensure_drive_folder(ss_title: str) -> str:
    settings = get_settings()
    if settings.drive_folder_id:
        return settings.drive_folder_id
    drive = get_drive_service()
    meta = {
        "name": f"{ss_title} – Invoice PDFs",
        "mimeType": "application/vnd.google-apps.folder",
    }
    folder = drive.files().create(body=meta, fields="id").execute()
    return folder["id"]


def _seed_settings(ws: Any, drive_folder_id: str) -> None:
    rows = ws.get_all_values()
    existing_keys = {r[0] for r in rows[1:] if r}
    to_add = []
    for key, value, note in DEFAULT_SETTINGS:
        if key == "Drive Folder ID" and drive_folder_id:
            value = drive_folder_id
        if key not in existing_keys:
            to_add.append([key, value, note])
    if to_add:
        ws.append_rows(to_add, value_input_option="USER_ENTERED")

    # Update Drive Folder ID if blank
    for i, r in enumerate(rows[1:], start=2):
        if r and r[0] == "Drive Folder ID" and (len(r) < 2 or not r[1]) and drive_folder_id:
            ws.update_cell(i, 2, drive_folder_id)


def _seed_menu(ws: Any) -> None:
    rows = ws.get_all_values()
    if len(rows) <= 1:
        ws.append_rows(MENU_SEED, value_input_option="USER_ENTERED")
        logger.info("Seeded %s menu items", len(MENU_SEED))


def _seed_admin(ws: Any) -> None:
    """Seed Users tab: Username, Password, Role, Active, Password Hash."""
    settings = get_settings()
    rows = ws.get_all_values()
    usernames = {r[0].lower() for r in rows[1:] if r}
    defaults = [
        ("Owner", "Owner@123", "admin"),
        ("Chartered Accountant", "CA@123", "admin"),
        ("Miraki", "Miraki@123", "kot"),
        ("Staff", "Staff@123", "staff"),
        (settings.admin_username, settings.admin_password, "admin"),
    ]
    for username, password, role in defaults:
        if not username or username.lower() in usernames:
            continue
        ws.append_row(
            [username, password, role, "Yes", hash_password(password)],
            value_input_option="USER_ENTERED",
        )
        usernames.add(username.lower())
        logger.info("Created sheet user: %s (%s)", username, role)


def _seed_report_tab(ss: Any, title: str) -> None:
    try:
        ws = ss.worksheet(title)
    except Exception:
        ws = ss.add_worksheet(title=title, rows=500, cols=20)

    formulas: dict[str, list[list[str]]] = {
        "Pending Invoices": [
            ["Pending Invoices (auto)"],
            ["Invoice No", "Date", "Guest Name", "Room No", "Grand Total", "Paid / Adjusted", "Balance", "Payment Status"],
            [
                '=IFERROR(QUERY(Invoices!A:W,'
                '"select A,B,E,F,P,U,V,W where T=\'Active\' and W<>\'Paid\' and W<>\'Cancelled\' order by B",1),"")'
            ],
        ],
        "Final Invoices": [
            ["Final (Paid) Invoices (auto)"],
            ["Invoice No", "Date", "Guest Name", "Grand Total", "Reference", "Payment Status"],
            [
                '=IFERROR(QUERY(Invoices!A:W,'
                '"select A,B,E,P,Q,W where W=\'Paid\' order by B",1),"")'
            ],
        ],
        "Unadjusted Receipts": [
            ["Unadjusted Receipts (auto)"],
            ["Receipt No", "Date", "Guest Name", "Type", "Total", "Adjusted", "Unadjusted"],
            [
                '=IFERROR(QUERY(Receipts!A:O,'
                '"select A,B,E,G,K,N,O where O>0 order by B",1),"")'
            ],
        ],
        "Payments Register": [
            ["Payments Register (auto)"],
            ["Receipt No", "Date", "Guest Name", "Type", "Cash", "Bank", "Bank Mode", "Total"],
            [
                '=IFERROR(QUERY(Receipts!A:O,'
                '"select A,B,E,G,H,I,J,K where G<>\'Refund\' order by B",1),"")'
            ],
        ],
        "Cash-Bank Summary": [
            ["Cash & Bank Summary – use app Reports for date filters"],
            ["Date", "Cash In", "Cash Out", "Bank In", "Bank Out"],
            ["(Maintained via app reports API – sheet shows raw receipts)"],
            ['=IFERROR(QUERY(Receipts!A:O,"select B,H,I,G,K order by B",1),"")'],
        ],
        "Sales Summary": [
            ["Sales / GST Summary (auto)"],
            ["Date", "Taxable", "CGST", "SGST", "Grand Total"],
            [
                '=IFERROR(QUERY(Invoices!A:W,'
                '"select B,L,M,N,P where T=\'Active\' order by B",1),"")'
            ],
        ],
        "Commission Report": [
            ["Commission Report (auto)"],
            ["Reference", "Invoice No", "Date", "Taxable", "Commission %", "Commission Amt"],
            [
                '=IFERROR(QUERY(Invoices!A:W,'
                '"select Q,A,B,L,R,S where T=\'Active\' and Q is not null order by Q,B",1),"")'
            ],
        ],
        "Item Sales": [
            ["Item-wise Sales (auto)"],
            ["Item Code", "Item Name", "Category", "Qty", "Amount", "Status"],
            [
                '=IFERROR(QUERY(InvoiceItems!A:K,'
                '"select D,E,F,G,I,K where K=\'Active\' order by D",1),"")'
            ],
        ],
        "Guest Ledger": [
            ["Guest Ledger – prefer app report for balances"],
            ["Guest ID", "Guest Name", "Status", "Room No"],
            ['=IFERROR(QUERY(Guests!A:H,"select A,B,G,C order by A",1),"")'],
        ],
    }

    block = formulas.get(title)
    if not block:
        return
    current = ws.acell("A1").value
    if not current:
        ws.update("A1", block, value_input_option="USER_ENTERED")


def bootstrap_sheets() -> dict[str, Any]:
    """Create missing tabs/headers, seed settings/menu/admin, report formulas."""
    ss = get_spreadsheet()
    created = []

    for title, headers in SHEETS.items():
        _ensure_worksheet(ss, title, headers)
        created.append(title)

    drive_id = _ensure_drive_folder(ss.title)
    settings = get_settings()
    if not settings.drive_folder_id:
        # persist into process settings via sheet; env may stay empty
        pass

    _seed_settings(ss.worksheet("Settings"), drive_id)
    _seed_menu(ss.worksheet("Menu"))
    _seed_admin(ss.worksheet("Users"))

    for tab in REPORT_TABS:
        _seed_report_tab(ss, tab)

    logger.info("Bootstrap complete for spreadsheet %s", ss.title)
    return {"spreadsheet": ss.title, "tabs": created, "drive_folder_id": drive_id}
