"""
Billing Integration Service for D I T & Company.
Features:
- Billable calculations based on who handles the work (Partner / Manager / Accountant / Paid Assistant / Articles)
- Configurable Billing App Connector (REST Webhook / API URL, API Key, SAC Code 998221, GST %)
- Live HTTP POST sync to external billing software OR export to Tally / Zoho / CSV / Excel / JSON
- Audit trail of all billing sync batches in billing_sync_logs
"""

import json
import uuid
from datetime import date, datetime
from typing import Any, Dict, List, Optional, Tuple
import requests

from database.db import get_connection

INTEGRATION_MODES = [
    "REST Webhook / API",
    "Tally / Zoho / Excel Export",
]


def get_billing_config(db_path: Optional[str] = None) -> Dict[str, Any]:
    """Fetch current billing app connection settings."""
    conn = get_connection(db_path)
    row = conn.execute("SELECT * FROM billing_config ORDER BY id DESC LIMIT 1").fetchone()
    conn.close()
    return dict(row) if row else {}


def update_billing_config(
    app_name: str,
    integration_mode: str,
    api_endpoint_url: str,
    api_key: str,
    firm_gstin: str,
    default_sac_code: str,
    gst_rate_pct: float,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Save billing integration configuration."""
    conn = get_connection(db_path)
    conn.execute(
        """
        UPDATE billing_config
        SET app_name = ?,
            integration_mode = ?,
            api_endpoint_url = ?,
            api_key = ?,
            firm_gstin = ?,
            default_sac_code = ?,
            gst_rate_pct = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE id = (SELECT id FROM billing_config ORDER BY id DESC LIMIT 1)
        """,
        (
            app_name.strip(),
            integration_mode,
            api_endpoint_url.strip(),
            api_key.strip(),
            firm_gstin.strip().upper(),
            default_sac_code.strip(),
            float(gst_rate_pct),
        ),
    )
    conn.commit()
    conn.close()
    return True, "Billing app settings saved successfully."


def get_billable_tasks(
    billing_status: Optional[str] = None,
    db_path: Optional[str] = None,
) -> List[Dict[str, Any]]:
    """Fetch all billable tasks with handler details and computed hours/amounts."""
    conn = get_connection(db_path)
    query = """
        SELECT t.*,
               COALESCE(e.full_name, t.assigned_to_email) AS handler_name,
               COALESCE(e.role, 'Staff') AS handler_role
        FROM tasks t
        LEFT JOIN employees e ON t.assigned_to_email = e.email
        WHERE t.is_billable = 1
    """
    params: List[Any] = []
    if billing_status and billing_status != "All":
        query += " AND t.billing_status = ?"
        params.append(billing_status)

    query += " ORDER BY t.due_date ASC, t.id DESC"
    rows = conn.execute(query, params).fetchall()
    conn.close()

    cfg = get_billing_config(db_path)
    gst_pct = float(cfg.get("gst_rate_pct", 18.0))

    items = []
    for r in rows:
        item = dict(r)
        hrs = float(item["actual_hours"]) if float(item["actual_hours"]) > 0 else float(item["estimated_hours"])
        base_amt = round(hrs * float(item["hourly_rate"]), 2)
        gst_amt = round(base_amt * (gst_pct / 100.0), 2)
        item["billed_hours"] = hrs
        item["base_amount_inr"] = base_amt
        item["gst_amount_inr"] = gst_amt
        item["grand_total_inr"] = round(base_amt + gst_amt, 2)
        items.append(item)
    return items


def build_billing_payload(
    task_codes: List[str],
    db_path: Optional[str] = None,
) -> Dict[str, Any]:
    """Construct a structured JSON payload for external billing applications."""
    cfg = get_billing_config(db_path)
    all_billable = get_billable_tasks(db_path=db_path)
    selected = [t for t in all_billable if t["task_code"] in set(task_codes)]

    batch_ref = f"DIT-BILL-{date.today().strftime('%Y%m%d')}-{uuid.uuid4().hex[:6].upper()}"
    gst_pct = float(cfg.get("gst_rate_pct", 18.0))
    sac = cfg.get("default_sac_code", "998221")

    line_items = []
    subtotal = 0.0
    total_gst = 0.0

    for t in selected:
        base = t["base_amount_inr"]
        gst = t["gst_amount_inr"]
        subtotal += base
        total_gst += gst
        line_items.append(
            {
                "task_code": t["task_code"],
                "client_name": t["client_name"],
                "service_title": t["title"],
                "category": t["category"],
                "sac_code": sac,
                "handled_by": t["handler_name"],
                "handler_role": t["handler_role"],
                "hours": t["billed_hours"],
                "hourly_rate_inr": t["hourly_rate"],
                "base_amount_inr": base,
                "gst_rate_pct": gst_pct,
                "gst_amount_inr": gst,
                "line_total_inr": t["grand_total_inr"],
            }
        )

    return {
        "batch_ref": batch_ref,
        "firm_name": "D I T & Company.",
        "firm_gstin": cfg.get("firm_gstin", ""),
        "currency": "INR",
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "task_count": len(line_items),
        "subtotal_inr": round(subtotal, 2),
        "gst_total_inr": round(total_gst, 2),
        "grand_total_inr": round(subtotal + total_gst, 2),
        "line_items": line_items,
    }


def push_tasks_to_billing_app(
    task_codes: List[str],
    synced_by: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, str, Dict[str, Any]]:
    """
    Sync selected tasks to the configured Billing App.
    - In REST Webhook / API mode with a configured URL: executes HTTP POST JSON call.
    - In Export / Local Sync mode (or if URL is empty and user exports): records batch sync cleanly.
    """
    if not task_codes:
        return False, "Please select at least one billable task to sync.", {}

    cfg = get_billing_config(db_path)
    payload = build_billing_payload(task_codes, db_path=db_path)
    if payload["task_count"] == 0:
        return False, "No valid billable tasks found for the selected codes.", {}

    mode = cfg.get("integration_mode", "REST Webhook / API")
    endpoint = cfg.get("api_endpoint_url", "").strip()
    api_key = cfg.get("api_key", "").strip()
    destination = cfg.get("app_name", "Billing App")

    status = "Synced"
    resp_msg = ""

    if mode == "REST Webhook / API" and endpoint:
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        try:
            response = requests.post(endpoint, json=payload, headers=headers, timeout=10)
            if 200 <= response.status_code < 300:
                resp_msg = f"HTTP {response.status_code}: Delivered to {endpoint}"
            else:
                status = "Failed"
                resp_msg = f"HTTP {response.status_code}: {response.text[:200]}"
                _record_billing_log(
                    payload, destination, status, resp_msg, synced_by, db_path
                )
                return False, f"Billing API Error ({resp_msg})", payload
        except Exception as exc:
            status = "Failed"
            resp_msg = str(exc)
            _record_billing_log(
                payload, destination, status, resp_msg, synced_by, db_path
            )
            return False, f"Could not reach Billing App at '{endpoint}': {exc}", payload
    else:
        resp_msg = "Prepared & marked ready for billing export (JSON / CSV / Excel)."

    conn = get_connection(db_path)
    placeholders = ",".join("?" for _ in task_codes)
    conn.execute(
        f"""
        UPDATE tasks
        SET billing_status = 'Sent to Billing App',
            billing_ref_id = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE task_code IN ({placeholders})
        """,
        [payload["batch_ref"]] + list(task_codes),
    )
    conn.commit()
    conn.close()

    _record_billing_log(payload, destination, status, resp_msg, synced_by, db_path)
    return True, f"Batch {payload['batch_ref']} ({payload['task_count']} tasks, ₹{payload['grand_total_inr']:,.2f}) synced successfully.", payload


def mark_tasks_as_billed(
    task_codes: List[str],
    invoice_number: str,
    db_path: Optional[str] = None,
) -> Tuple[bool, str]:
    """Mark tasks as finally Billed with invoice number."""
    if not task_codes or not invoice_number.strip():
        return False, "Select tasks and enter an invoice number."
    conn = get_connection(db_path)
    placeholders = ",".join("?" for _ in task_codes)
    conn.execute(
        f"""
        UPDATE tasks
        SET billing_status = 'Billed',
            billing_ref_id = ?,
            updated_at = CURRENT_TIMESTAMP
        WHERE task_code IN ({placeholders})
        """,
        [invoice_number.strip()] + list(task_codes),
    )
    conn.commit()
    conn.close()
    return True, f"Marked {len(task_codes)} task(s) as Billed (Invoice: {invoice_number.strip()})."


def _record_billing_log(
    payload: Dict[str, Any],
    destination: str,
    status: str,
    response_message: str,
    synced_by: str,
    db_path: Optional[str] = None,
) -> None:
    """Save billing sync history in billing_sync_logs."""
    conn = get_connection(db_path)
    task_codes = ", ".join(item["task_code"] for item in payload.get("line_items", []))
    conn.execute(
        """
        INSERT INTO billing_sync_logs (
            batch_ref, task_ids, task_count, total_amount, gst_amount,
            grand_total, destination, status, response_message, synced_by
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """,
        (
            payload["batch_ref"],
            task_codes,
            payload["task_count"],
            payload["subtotal_inr"],
            payload["gst_total_inr"],
            payload["grand_total_inr"],
            destination,
            status,
            response_message,
            synced_by,
        ),
    )
    conn.commit()
    conn.close()


def get_billing_sync_logs(limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Retrieve billing integration history."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM billing_sync_logs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
