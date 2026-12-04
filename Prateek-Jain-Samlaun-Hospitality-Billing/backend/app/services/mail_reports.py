"""Build period Excel (invoices + receipts) and email per settings frequency."""
from __future__ import annotations

import json
import logging
import smtplib
import threading
import time
from datetime import date, datetime, timedelta
from email.message import EmailMessage
from io import BytesIO
from typing import Any, Optional
from zoneinfo import ZoneInfo

from openpyxl import Workbook

from app.core.config import get_settings
from app.core.datetime_utils import parse_date, today_kolkata
from app.core.money import D, money_str, round2
from app.paths import data_dir

logger = logging.getLogger("samlaun.mail")

_STATE_FILE = data_dir() / "mail_report_state.json"
_LOCK = threading.Lock()
_started = False


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(get_settings().tz or "Asia/Kolkata")
    except Exception:
        return ZoneInfo("Asia/Kolkata")


def _load_state() -> dict[str, Any]:
    if not _STATE_FILE.is_file():
        return {}
    try:
        return json.loads(_STATE_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def _save_state(data: dict[str, Any]) -> None:
    data_dir().mkdir(parents=True, exist_ok=True)
    _STATE_FILE.write_text(json.dumps(data, indent=2), encoding="utf-8")


def _settings() -> dict[str, str]:
    from app.services import local_store

    return local_store.load_settings()


def _period_for_frequency(freq: str, today: date) -> tuple[date, date, str]:
    f = (freq or "Daily").strip().lower()
    if f == "weekly":
        end = today - timedelta(days=1)
        start = end - timedelta(days=6)
        label = f"Weekly {start.isoformat()} to {end.isoformat()}"
        return start, end, label
    if f == "monthly":
        first_this = today.replace(day=1)
        end = first_this - timedelta(days=1)
        start = end.replace(day=1)
        label = f"Monthly {start.strftime('%B %Y')}"
        return start, end, label
    # Daily (default)
    d = today - timedelta(days=1)
    return d, d, f"Daily {d.isoformat()}"


def _should_send_now(freq: str, today: date, last_key: str) -> tuple[bool, str]:
    f = (freq or "").strip().lower()
    if f in ("", "off", "none", "0", "disabled"):
        return False, ""
    if f == "daily":
        key = f"daily:{(today - timedelta(days=1)).isoformat()}"
        return last_key != key, key
    if f == "weekly":
        # Send on Monday (weekday 0) for previous week
        if today.weekday() != 0:
            return False, ""
        end = today - timedelta(days=1)
        start = end - timedelta(days=6)
        key = f"weekly:{start.isoformat()}_{end.isoformat()}"
        return last_key != key, key
    if f == "monthly":
        if today.day != 1:
            return False, ""
        end = today - timedelta(days=1)
        start = end.replace(day=1)
        key = f"monthly:{start.isoformat()}_{end.isoformat()}"
        return last_key != key, key
    return False, ""


def _in_range(d: Optional[date], start: date, end: date) -> bool:
    if not d:
        return False
    return start <= d <= end


def build_period_workbook(start: date, end: date) -> bytes:
    from app.services import local_store

    settings = local_store.load_settings()
    cgst_pct = D(settings.get("CGST %") or "2.5")
    sgst_pct = D(settings.get("SGST %") or "2.5")
    gst_rate = round2(cgst_pct + sgst_pct)
    hsn = (settings.get("SAC Code") or "").strip() or "996331"
    biz = (settings.get("Business Name") or "Samlaun").strip()

    wb = Workbook()
    ws_inv = wb.active
    ws_inv.title = "Invoices"
    ws_inv.append(
        [
            "Date",
            "Invoice Number",
            "Party Name",
            "Items",
            "Qty",
            "Unit",
            "Price",
            "Amount",
            "HSN",
            "GST Rate",
            "GST Amount",
        ]
    )
    ws_inv.append([f"{biz} — Invoices raised (Net of Discount)", "", "", "", "", "", "", "", "", "", ""])
    ws_inv.append([f"Period: {start.isoformat()} to {end.isoformat()}", "", "", "", "", "", "", "", "", "", ""])

    for inv in local_store.list_invoices():
        if (inv.get("Status") or "") == "Cancelled":
            continue
        d = parse_date(inv.get("Date") or "")
        if not _in_range(d, start, end):
            continue
        inv_no = inv.get("Invoice No") or ""
        party = inv.get("Guest Name") or ""
        food = D(inv.get("Sub Total (GST Items)") or inv.get("Food Sub") or 0)
        disc = D(inv.get("Discount Amt") or 0)
        # Net-of-discount factor on line amounts
        factor = D(1)
        if food > 0 and disc > 0:
            factor = round2((food - disc) / food)
            if factor < 0:
                factor = D(0)

        items = local_store.get_invoice_items(inv_no)
        for it in items:
            name = (it.get("Item Name") or "").strip()
            if not name:
                continue
            qty = D(it.get("Qty") or 0)
            rate = D(it.get("Rate") or 0)
            amt = round2(D(it.get("Amount") or 0) * factor)
            tax_type = (it.get("Tax Type") or "GST").upper()
            line_gst = round2(amt * gst_rate / D(100)) if tax_type != "MRP" else D(0)
            ws_inv.append(
                [
                    inv.get("Date") or "",
                    inv_no,
                    party,
                    name,
                    money_str(qty),
                    "Nos",
                    money_str(rate),
                    money_str(amt),
                    hsn,
                    money_str(gst_rate),
                    money_str(line_gst),
                ]
            )

    ws_rc = wb.create_sheet("Receipts")
    ws_rc.append(["Date", "Dr Ledger", "Cr Ledger", "Amount"])
    ws_rc.append(
        [f"{biz} — Receipts (Advance / Settle)", "", "", ""]
    )
    ws_rc.append([f"Period: {start.isoformat()} to {end.isoformat()}", "", "", ""])

    for rc in local_store.list_receipts():
        if (rc.get("Type") or "") == "Refund":
            continue
        d = parse_date(rc.get("Date") or "")
        if not _in_range(d, start, end):
            continue
        rtype = (rc.get("Type") or "Advance").strip()
        guest = (rc.get("Guest Name") or "Guest").strip()
        cr = "Guest Advance" if rtype.lower() == "advance" else "Sales / Settlement"
        cash = D(rc.get("Cash") or 0)
        bank = D(rc.get("Bank") or 0)
        if cash > 0:
            ws_rc.append([rc.get("Date") or "", "Cash", cr, money_str(cash)])
        if bank > 0:
            mode = (rc.get("Bank Mode") or "Bank").strip() or "Bank"
            ws_rc.append([rc.get("Date") or "", f"Bank ({mode})", cr, money_str(bank)])
        if cash <= 0 and bank <= 0:
            total = D(rc.get("Total") or 0)
            if total > 0:
                ws_rc.append([rc.get("Date") or "", "Cash/Bank", cr, money_str(total)])

    buf = BytesIO()
    wb.save(buf)
    return buf.getvalue()


def _smtp_ready() -> bool:
    s = get_settings()
    return bool((s.smtp_host or "").strip() and (s.smtp_user or "").strip() and (s.smtp_password or "").strip())


def send_report_email(
    to_addr: str,
    subject: str,
    xlsx_bytes: bytes,
    filename: str,
    body: str = "",
) -> None:
    s = get_settings()
    if not _smtp_ready():
        raise RuntimeError("SMTP is not configured in .env (SMTP_HOST / SMTP_USER / SMTP_PASSWORD)")
    to_addr = (to_addr or "").strip()
    if not to_addr or "@" not in to_addr:
        raise RuntimeError("No valid report email address in settings")

    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = (s.smtp_from or s.smtp_user).strip()
    msg["To"] = to_addr
    msg.set_content(body or "Please find the attached Samlaun period report.")
    msg.add_attachment(
        xlsx_bytes,
        maintype="application",
        subtype="vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        filename=filename,
    )

    if s.smtp_use_tls:
        with smtplib.SMTP(s.smtp_host, int(s.smtp_port or 587), timeout=45) as smtp:
            smtp.starttls()
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)
    else:
        with smtplib.SMTP_SSL(s.smtp_host, int(s.smtp_port or 465), timeout=45) as smtp:
            smtp.login(s.smtp_user, s.smtp_password)
            smtp.send_message(msg)


def run_scheduled_report_once(*, force: bool = False) -> dict[str, Any]:
    """Send report if frequency says so (or force). Returns status dict."""
    with _LOCK:
        sett = _settings()
        freq = (sett.get("Report Frequency") or "Daily").strip()
        to_addr = (sett.get("Report Email") or sett.get("Email") or "").strip()
        today = today_kolkata()
        state = _load_state()
        last_key = str(state.get("last_key") or "")

        if not force:
            ok, key = _should_send_now(freq, today, last_key)
            if not ok:
                return {"sent": False, "reason": "not_due", "frequency": freq}
        else:
            start, end, label = _period_for_frequency(freq if freq.lower() not in ("off", "") else "Daily", today)
            key = f"force:{label}"

        if not force:
            start, end, label = _period_for_frequency(freq, today)

        if not to_addr:
            return {"sent": False, "reason": "no_email", "frequency": freq}
        if not _smtp_ready():
            return {"sent": False, "reason": "smtp_not_configured", "frequency": freq}

        xlsx = build_period_workbook(start, end)
        fname = f"Samlaun_Report_{start.isoformat()}_{end.isoformat()}.xlsx"
        subject = f"Samlaun report — {label}"
        body = (
            f"Samlaun Hospitality period report\n"
            f"Frequency: {freq}\n"
            f"Period: {start.isoformat()} to {end.isoformat()}\n\n"
            f"Sheets: Invoices (Net of Discount), Receipts (Advance/Settle)."
        )
        send_report_email(to_addr, subject, xlsx, fname, body)
        state["last_key"] = key
        state["last_sent_at"] = datetime.now(_tz()).isoformat()
        state["last_to"] = to_addr
        _save_state(state)
        logger.info("Mailed report %s to %s", label, to_addr)
        return {"sent": True, "to": to_addr, "label": label, "key": key}


def start_mail_scheduler(interval_sec: int = 300) -> None:
    """Background loop — checks settings frequency every few minutes."""
    global _started
    if _started:
        return
    _started = True

    def _loop() -> None:
        time.sleep(20)
        while True:
            try:
                run_scheduled_report_once(force=False)
            except Exception as exc:
                logger.warning("Mail scheduler tick failed: %s", exc)
            time.sleep(max(60, interval_sec))

    threading.Thread(target=_loop, daemon=True, name="mail-report").start()
    logger.info("Mail report scheduler started (every %ss)", interval_sec)
