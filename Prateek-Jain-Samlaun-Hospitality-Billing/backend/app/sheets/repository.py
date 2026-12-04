from __future__ import annotations

import logging
from typing import Any, Optional

from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.cache import cache
from app.core.datetime_utils import format_date, format_time, now_kolkata
from app.core.money import D, money_str
from app.sheets.client import get_drive_service, get_spreadsheet
from app.sheets.constants import INV_FORMULAS, RC_FORMULAS

logger = logging.getLogger(__name__)


_HEADER_ALIASES = {
    "Paid / Adjusted": "Paid/Adjusted",
    "Paid/Adjusted": "Paid/Adjusted",
}


def _rows_as_dicts(values: list[list[str]]) -> list[dict[str, str]]:
    if not values:
        return []
    headers = values[0]
    out = []
    for i, row in enumerate(values[1:], start=2):
        padded = row + [""] * (len(headers) - len(row))
        d = {headers[j]: padded[j] for j in range(len(headers))}
        # Normalize Telegram-bot header spelling for the web app
        if "Paid / Adjusted" in d and "Paid/Adjusted" not in d:
            d["Paid/Adjusted"] = d["Paid / Adjusted"]
        d["_row"] = str(i)
        out.append(d)
    return out


class SheetsApiError(Exception):
    pass


class SheetsRepository:
    """Only module that talks to gspread / Drive."""

    def __init__(self) -> None:
        self._ss = None

    @property
    def ss(self):
        if self._ss is None:
            self._ss = get_spreadsheet()
        return self._ss

    def refresh_handle(self) -> None:
        self._ss = get_spreadsheet()

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        reraise=True,
    )
    def _ws(self, title: str):
        return self.ss.worksheet(title)

    @retry(
        stop=stop_after_attempt(5),
        wait=wait_exponential(multiplier=1, min=1, max=30),
        reraise=True,
    )
    def _get_all(self, title: str) -> list[dict[str, str]]:
        ws = self._ws(title)
        return _rows_as_dicts(ws.get_all_values())

    # ---------- Settings / Menu / References (cached) ----------

    def get_settings(self, force: bool = False) -> dict[str, str]:
        if not force:
            cached = cache.get("settings")
            if cached is not None:
                return cached
        rows = self._get_all("Settings")
        data = {r["Key"]: r.get("Value", "") for r in rows if r.get("Key")}
        cache.set("settings", data)
        return data

    def update_settings(self, updates: dict[str, str]) -> dict[str, str]:
        ws = self._ws("Settings")
        values = ws.get_all_values()
        key_to_row = {r[0]: i for i, r in enumerate(values[1:], start=2) if r}
        cells = []
        for key, value in updates.items():
            if key in key_to_row:
                cells.append(gspread_cell(key_to_row[key], 2, value))
            else:
                ws.append_row([key, value, ""], value_input_option="USER_ENTERED")
        if cells:
            ws.update_cells(cells, value_input_option="USER_ENTERED")
        cache.invalidate("settings")
        return self.get_settings(force=True)

    def get_menu(self, active_only: bool = True, force: bool = False) -> list[dict[str, str]]:
        key = f"menu:{active_only}"
        if not force:
            cached = cache.get(key)
            if cached is not None:
                return cached
        rows = self._get_all("Menu")
        if active_only:
            rows = [r for r in rows if (r.get("Active") or "Yes").strip().lower() in ("yes", "y", "1", "true")]
        cache.set(key, rows)
        cache.set("menu:False", self._get_all("Menu") if active_only else rows)
        return rows

    def upsert_menu_item(self, item: dict[str, str]) -> dict[str, str]:
        ws = self._ws("Menu")
        rows = self._get_all("Menu")
        code = item["Item Code"]
        for r in rows:
            if r.get("Item Code") == code:
                row_num = int(r["_row"])
                values = [
                    item.get("Item Code", r["Item Code"]),
                    item.get("Category", r["Category"]),
                    item.get("Item Name", r["Item Name"]),
                    item.get("Rate", r.get("Rate", "")),
                    item.get("Tax Type", r.get("Tax Type", "GST")),
                    item.get("Active", r.get("Active", "Yes")),
                ]
                ws.update(f"A{row_num}:F{row_num}", [values], value_input_option="USER_ENTERED")
                cache.invalidate()
                return {**item, "_row": str(row_num)}
        values = [
            item["Item Code"],
            item.get("Category", ""),
            item.get("Item Name", ""),
            item.get("Rate", ""),
            item.get("Tax Type", "GST"),
            item.get("Active", "Yes"),
        ]
        ws.append_row(values, value_input_option="USER_ENTERED")
        cache.invalidate()
        return item

    def get_references(self, active_only: bool = True, force: bool = False) -> list[dict[str, str]]:
        key = f"refs:{active_only}"
        if not force:
            cached = cache.get(key)
            if cached is not None:
                return cached
        rows = self._get_all("References")
        if active_only:
            rows = [r for r in rows if (r.get("Active") or "Yes").strip().lower() in ("yes", "y", "1", "true")]
        cache.set(key, rows)
        return rows

    def add_reference(self, name: str, commission_pct: str, mobile: str = "") -> dict[str, str]:
        ws = self._ws("References")
        row = [name, commission_pct, mobile, "Yes"]
        ws.append_row(row, value_input_option="USER_ENTERED")
        cache.invalidate("refs:True", "refs:False")
        return {
            "Reference Name": name,
            "Commission %": commission_pct,
            "Mobile": mobile,
            "Active": "Yes",
        }

    # ---------- Users ----------

    def get_users(self) -> list[dict[str, str]]:
        return self._get_all("Users")

    def get_user(self, username: str) -> Optional[dict[str, str]]:
        for u in self.get_users():
            if u.get("Username", "").lower() == username.lower():
                return u
        return None

    def upsert_user(
        self,
        username: str,
        password_hash: str,
        role: str,
        active: str = "Yes",
        password: str = "",
    ) -> None:
        """Users columns: Username, Password, Role, Active, Password Hash."""
        ws = self._ws("Users")
        rows = self.get_users()
        plain = password or ""
        for r in rows:
            if r.get("Username", "").lower() == username.lower():
                row_num = int(r["_row"])
                ws.update(
                    f"A{row_num}:E{row_num}",
                    [[
                        username,
                        plain or r.get("Password", ""),
                        role,
                        active,
                        password_hash or r.get("Password Hash", ""),
                    ]],
                    value_input_option="USER_ENTERED",
                )
                return
        ws.append_row(
            [username, plain, role, active, password_hash],
            value_input_option="USER_ENTERED",
        )

    # ---------- Guests ----------

    def get_guests(self, status: Optional[str] = None) -> list[dict[str, str]]:
        rows = self._get_all("Guests")
        if status:
            rows = [r for r in rows if r.get("Status", "").lower() == status.lower()]
        return rows

    def get_guest(self, guest_id: str) -> Optional[dict[str, str]]:
        for g in self.get_guests():
            if g.get("Guest ID") == guest_id:
                return g
        return None

    def next_guest_id(self) -> str:
        rows = self.get_guests()
        max_n = 0
        for r in rows:
            gid = r.get("Guest ID", "")
            if gid.upper().startswith("G"):
                try:
                    max_n = max(max_n, int(gid[1:]))
                except ValueError:
                    pass
        return f"G{max_n + 1:04d}"

    def create_guest(self, data: dict[str, str]) -> dict[str, str]:
        ws = self._ws("Guests")
        guest_id = data.get("Guest ID") or self.next_guest_id()
        now = format_date(now_kolkata())
        row = [
            guest_id,
            data.get("Guest Name", ""),
            data.get("Room No", ""),
            data.get("Mobile", ""),
            data.get("Check-in", now),
            data.get("Check-out", ""),
            data.get("Status", "In-House"),
            data.get("Remarks", ""),
        ]
        ws.append_row(row, value_input_option="USER_ENTERED")
        return {
            "Guest ID": guest_id,
            "Guest Name": row[1],
            "Room No": row[2],
            "Mobile": row[3],
            "Check-in": row[4],
            "Check-out": row[5],
            "Status": row[6],
            "Remarks": row[7],
        }

    def update_guest(self, guest_id: str, updates: dict[str, str]) -> dict[str, str]:
        guest = self.get_guest(guest_id)
        if not guest:
            raise ValueError(f"Guest {guest_id} not found")
        row_num = int(guest["_row"])
        merged = {**guest, **updates}
        values = [
            merged["Guest ID"],
            merged.get("Guest Name", ""),
            merged.get("Room No", ""),
            merged.get("Mobile", ""),
            merged.get("Check-in", ""),
            merged.get("Check-out", ""),
            merged.get("Status", ""),
            merged.get("Remarks", ""),
        ]
        self._ws("Guests").update(f"A{row_num}:H{row_num}", [values], value_input_option="USER_ENTERED")
        return {k: values[i] for i, k in enumerate(
            ["Guest ID", "Guest Name", "Room No", "Mobile", "Check-in", "Check-out", "Status", "Remarks"]
        )}

    # ---------- Invoices / Items ----------

    def get_invoices(self) -> list[dict[str, str]]:
        return self._get_all("Invoices")

    def get_invoice(self, invoice_no: str) -> Optional[dict[str, str]]:
        for inv in self.get_invoices():
            if inv.get("Invoice No") == invoice_no:
                return inv
        return None

    def get_invoice_items(self, invoice_no: Optional[str] = None) -> list[dict[str, str]]:
        rows = self._get_all("InvoiceItems")
        if invoice_no:
            rows = [r for r in rows if r.get("Invoice No") == invoice_no]
        return rows

    def append_invoice_with_items(
        self,
        invoice_row: list[Any],
        item_rows: list[list[Any]],
    ) -> int:
        """Append invoice + items; write live formulas for Paid/Balance/Payment Status. Returns sheet row."""
        inv_ws = self._ws("Invoices")
        items_ws = self._ws("InvoiceItems")
        inv_ws.append_row(invoice_row, value_input_option="USER_ENTERED")
        row_num = len(inv_ws.get_all_values())
        # Columns U V W = 21 22 23
        formula_cells = []
        for col_name, template in INV_FORMULAS.items():
            col_idx = {
                "Paid/Adjusted": 21,
                "Paid / Adjusted": 21,
                "Balance": 22,
                "Payment Status": 23,
            }[col_name]
            formula_cells.append(gspread_cell(row_num, col_idx, template.format(r=row_num)))
        inv_ws.update_cells(formula_cells, value_input_option="USER_ENTERED")
        if item_rows:
            items_ws.append_rows(item_rows, value_input_option="USER_ENTERED")
        return row_num

    def cancel_invoice_rows(self, invoice_no: str) -> None:
        inv = self.get_invoice(invoice_no)
        if not inv:
            raise ValueError("Invoice not found")
        row_num = int(inv["_row"])
        inv_ws = self._ws("Invoices")
        inv_ws.update_cell(row_num, 20, "Cancelled")  # Status
        # Mark items cancelled
        items_ws = self._ws("InvoiceItems")
        items = self.get_invoice_items(invoice_no)
        for it in items:
            items_ws.update_cell(int(it["_row"]), 11, "Cancelled")

    # ---------- Receipts / Adjustments ----------

    def get_receipts(self) -> list[dict[str, str]]:
        return self._get_all("Receipts")

    def get_receipt(self, receipt_no: str) -> Optional[dict[str, str]]:
        for r in self.get_receipts():
            if r.get("Receipt No") == receipt_no:
                return r
        return None

    def append_receipt(self, receipt_row: list[Any]) -> int:
        ws = self._ws("Receipts")
        ws.append_row(receipt_row, value_input_option="USER_ENTERED")
        row_num = len(ws.get_all_values())
        cells = [
            gspread_cell(row_num, 14, RC_FORMULAS["Adjusted"].format(r=row_num)),
            gspread_cell(row_num, 15, RC_FORMULAS["Unadjusted"].format(r=row_num)),
        ]
        ws.update_cells(cells, value_input_option="USER_ENTERED")
        return row_num

    def get_adjustments(self, receipt_no: Optional[str] = None, invoice_no: Optional[str] = None) -> list[dict[str, str]]:
        rows = self._get_all("Adjustments")
        if receipt_no:
            rows = [r for r in rows if r.get("Receipt No") == receipt_no]
        if invoice_no:
            rows = [r for r in rows if r.get("Invoice No") == invoice_no]
        return rows

    def append_adjustments(self, rows: list[list[Any]]) -> None:
        if not rows:
            return
        self._ws("Adjustments").append_rows(rows, value_input_option="USER_ENTERED")

    def delete_adjustments_for_invoice(self, invoice_no: str) -> int:
        """Delete adjustment rows for an invoice (cancel flow). Returns count deleted."""
        ws = self._ws("Adjustments")
        all_rows = self.get_adjustments()
        to_delete = sorted(
            [int(r["_row"]) for r in all_rows if r.get("Invoice No") == invoice_no],
            reverse=True,
        )
        for row_num in to_delete:
            ws.delete_rows(row_num)
        return len(to_delete)

    def next_adj_id(self) -> str:
        rows = self.get_adjustments()
        max_n = 0
        for r in rows:
            aid = r.get("Adj ID", "")
            if aid.upper().startswith("A"):
                try:
                    max_n = max(max_n, int(aid[1:]))
                except ValueError:
                    pass
        return f"A{max_n + 1:05d}"

    # ---------- Audit ----------

    def audit(self, user: str, action: str, record: str, old: str = "", new: str = "") -> None:
        ts = now_kolkata().strftime("%d-%m-%Y %H:%M:%S")
        self._ws("AuditLog").append_row(
            [ts, user, action, record, old, new],
            value_input_option="USER_ENTERED",
        )

    # ---------- Drive PDF ----------

    def upload_pdf(self, filename: str, content: bytes, folder_id: Optional[str] = None) -> str:
        from googleapiclient.http import MediaInMemoryUpload

        settings_map = self.get_settings()
        folder_id = folder_id or settings_map.get("Drive Folder ID") or ""
        drive = get_drive_service()
        meta: dict[str, Any] = {"name": filename, "mimeType": "application/pdf"}
        if folder_id:
            meta["parents"] = [folder_id]
        media = MediaInMemoryUpload(content, mimetype="application/pdf", resumable=False)
        f = drive.files().create(body=meta, media_body=media, fields="id,webViewLink").execute()
        # Anyone with link can view (for WhatsApp share)
        drive.permissions().create(
            fileId=f["id"],
            body={"type": "anyone", "role": "reader"},
        ).execute()
        return f.get("webViewLink") or f"https://drive.google.com/file/d/{f['id']}/view"

    def update_invoice_pdf_link(self, invoice_no: str, link: str) -> None:
        inv = self.get_invoice(invoice_no)
        if not inv:
            return
        self._ws("Invoices").update_cell(int(inv["_row"]), 25, link)

    def update_invoice_guest(self, invoice_no: str, guest_id: str, guest_name: str) -> dict[str, str]:
        inv = self.get_invoice(invoice_no)
        if not inv:
            raise ValueError("Invoice not found")
        row = int(inv["_row"])
        ws = self._ws("Invoices")
        ws.update_cell(row, 4, guest_id)  # Guest ID
        ws.update_cell(row, 5, guest_name)  # Guest Name
        items_ws = self._ws("InvoiceItems")
        for it in self.get_invoice_items(invoice_no):
            items_ws.update_cell(int(it["_row"]), 3, guest_name)
        updated = self.get_invoice(invoice_no) or inv
        return {k: v for k, v in updated.items() if k != "_row"} | {
            "Guest ID": guest_id,
            "Guest Name": guest_name,
        }


def gspread_cell(row: int, col: int, value: str):
    import gspread

    return gspread.Cell(row=row, col=col, value=value)


# singleton-ish factory for DI
_repo: Optional[SheetsRepository] = None


def get_repo() -> SheetsRepository:
    global _repo
    if _repo is None:
        _repo = SheetsRepository()
    return _repo
