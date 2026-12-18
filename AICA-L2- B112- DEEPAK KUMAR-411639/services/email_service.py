"""
Email-to-Task Service for D I T & Company.
Supports:
1. Live IMAP Inbox Fetching (Gmail / Outlook / Custom Mail Server via SSL).
2. Uploaded .eml file parsing & Raw Email Text parsing.
3. Smart extraction of Client, CA Task Category, Priority, and Due Date to create tasks directly.
"""

import email
import imaplib
import re
from datetime import date, timedelta
from email.header import decode_header
from email.policy import default as email_policy
from typing import Any, Dict, List, Optional, Tuple

from database.db import get_connection
from services.task_service import create_task

CATEGORY_KEYWORDS = {
    "GST": ["gst", "gstr-1", "gstr-3b", "gstr-9", "gstr-2b", "itc", "eway", "e-way"],
    "TDS": ["tds", "26q", "24q", "27q", "traces", "form 16", "challan 281", "194"],
    "Tax Audit": ["44ab", "3cd", "3ca", "3cb", "tax audit"],
    "Statutory Audit": ["statutory audit", "143", "caro", "balance sheet", "schedule iii", "agm"],
    "Internal Audit": ["internal audit", "control", "ifc", "vouching"],
    "Income Tax": ["itr", "income tax", "advance tax", "26as", "ais", "tis", "assessment"],
    "ROC / MCA": ["roc", "mca", "aoc-4", "mgt-7", "dir-3", "din", "llp", "form 8", "form 11"],
    "Litigation & Notices": ["notice", "scrutiny", "143(2)", "148", "drc-01", "show cause", "appeal", "itat", "cit(a)"],
    "Accounting": ["bookkeeping", "tally", "bank reconciliation", "brs", "ledger", "trial balance", "zoho books"],
    "Labour & Payroll": ["payroll", "salary", "pf", "epf", "esic", "pt ", "professional tax"],
    "Advisory & Setup": ["incorporation", "spice", "pan", "tan", "registration", "msme", "udyam"],
}


def _decode_mime_header(value: Optional[str]) -> str:
    """Decode MIME-encoded email headers safely."""
    if not value:
        return ""
    parts = decode_header(value)
    decoded = []
    for chunk, charset in parts:
        if isinstance(chunk, bytes):
            decoded.append(chunk.decode(charset or "utf-8", errors="replace"))
        else:
            decoded.append(str(chunk))
    return "".join(decoded).strip()


def _infer_category(text: str) -> str:
    """Infer CA firm task category from email subject and body."""
    lower = text.lower()
    for category, keywords in CATEGORY_KEYWORDS.items():
        if any(kw in lower for kw in keywords):
            return category
    return "Other"


def _infer_priority(text: str) -> str:
    """Infer task priority from urgency keywords."""
    lower = text.lower()
    if any(w in lower for w in ["urgent", "immediate", "today", "penalty", "summon", "show cause", "notice"]):
        return "Urgent"
    if any(w in lower for w in ["asap", "deadline", "due date", "priority", "important", "tomorrow"]):
        return "High"
    return "Medium"


def _infer_client_name(sender: str, subject: str, body: str) -> str:
    """Extract client name from explicit 'Client:' tag, subject brackets, or sender name/domain."""
    for pattern in [r"(?i)client\s*[:\-]\s*([^\n\r]+)", r"\[([^\]]{3,50})\]"]:
        match = re.search(pattern, f"{subject}\n{body}")
        if match:
            return match.group(1).strip()

    # Try display name from "Name <email@domain.com>"
    name_match = re.match(r'^"?([^"<]+)"?\s*<([^>]+)>', sender.strip())
    if name_match and name_match.group(1).strip():
        return name_match.group(1).strip()

    # Fall back to domain name
    email_match = re.search(r"@([a-zA-Z0-9.-]+)", sender)
    if email_match:
        domain = email_match.group(1).split(".")[0]
        if domain.lower() not in ("gmail", "yahoo", "outlook", "hotmail", "icloud", "protonmail"):
            return domain.capitalize()
    return sender.strip() or "Email Client"


def _infer_due_date(text: str, priority: str) -> str:
    """Detect explicit YYYY-MM-DD / DD-MM-YYYY date or default based on priority."""
    iso_match = re.search(r"\b(202\d-\d{2}-\d{2})\b", text)
    if iso_match:
        return iso_match.group(1)

    dmy_match = re.search(r"\b(\d{2})[-/](\d{2})[-/](202\d)\b", text)
    if dmy_match:
        dd, mm, yyyy = dmy_match.groups()
        return f"{yyyy}-{mm}-{dd}"

    offset_days = 2 if priority == "Urgent" else (4 if priority == "High" else 7)
    return (date.today() + timedelta(days=offset_days)).isoformat()


def parse_email_bytes_or_text(raw_data: bytes | str) -> Dict[str, Any]:
    """Parse raw .eml bytes or plain email text into structured task fields."""
    if isinstance(raw_data, bytes):
        msg = email.message_from_bytes(raw_data, policy=email_policy)
    else:
        msg = email.message_from_string(raw_data, policy=email_policy)

    sender = _decode_mime_header(msg.get("From", ""))
    subject = _decode_mime_header(msg.get("Subject", ""))
    msg_date = _decode_mime_header(msg.get("Date", ""))

    body = ""
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                try:
                    body += part.get_content() + "\n"
                except Exception:
                    payload = part.get_payload(decode=True)
                    if payload:
                        body += payload.decode("utf-8", errors="replace") + "\n"
    else:
        try:
            body = msg.get_content()
        except Exception:
            payload = msg.get_payload(decode=True)
            body = payload.decode("utf-8", errors="replace") if payload else str(msg.get_payload())

    # If user pasted plain text without RFC headers, fallback gracefully
    if not subject and not sender and isinstance(raw_data, str):
        lines = [ln.strip() for ln in raw_data.strip().splitlines() if ln.strip()]
        subject = lines[0][:100] if lines else "Email Task Request"
        body = raw_data.strip()
        sender = "client@external.com"

    body_clean = (body or "").strip()
    combined = f"{subject}\n{body_clean}"
    category = _infer_category(combined)
    priority = _infer_priority(combined)
    client_name = _infer_client_name(sender, subject, body_clean)
    due_date = _infer_due_date(combined, priority)

    return {
        "sender": sender or "unknown@client.com",
        "subject": subject or "Task from Email",
        "received_date": msg_date or date.today().isoformat(),
        "body": body_clean,
        "suggested_title": (subject or "Task from Email")[:120],
        "suggested_category": category,
        "suggested_priority": priority,
        "suggested_client": client_name,
        "suggested_due_date": due_date,
    }


def fetch_emails_via_imap(
    imap_host: str,
    imap_port: int,
    email_user: str,
    email_password: str,
    folder: str = "INBOX",
    limit: int = 10,
    unread_only: bool = True,
) -> Tuple[bool, str, List[Dict[str, Any]]]:
    """Connect to an IMAP mailbox over SSL and fetch recent emails for task conversion."""
    try:
        mail = imaplib.IMAP4_SSL(imap_host.strip(), int(imap_port))
        mail.login(email_user.strip(), email_password)
        status, _ = mail.select(folder)
        if status != "OK":
            mail.logout()
            return False, f"Unable to open mailbox folder '{folder}'.", []

        criteria = "UNSEEN" if unread_only else "ALL"
        status, msg_nums = mail.search(None, criteria)
        if status != "OK":
            mail.logout()
            return False, "Failed to search mailbox.", []

        ids = msg_nums[0].split()
        recent_ids = ids[-int(limit):][::-1]  # newest first
        parsed_emails: List[Dict[str, Any]] = []

        for num in recent_ids:
            res, data = mail.fetch(num, "(RFC822)")
            if res == "OK" and data and isinstance(data[0], tuple):
                parsed = parse_email_bytes_or_text(data[0][1])
                parsed["imap_uid"] = num.decode("utf-8", errors="ignore")
                parsed_emails.append(parsed)

        mail.logout()
        return True, f"Fetched {len(parsed_emails)} email(s) from {imap_host}.", parsed_emails
    except Exception as exc:
        return False, f"IMAP Connection Error: {exc}", []


def create_task_from_email(
    parsed_email: Dict[str, Any],
    title: str,
    category: str,
    client_name: str,
    assigned_to_email: str,
    assigned_by_email: str,
    due_date: str,
    priority: str,
    estimated_hours: float = 2.0,
    is_billable: bool = True,
    is_repetitive: bool = False,
    frequency: str = "One-Time",
    import_mode: str = "Text_Paste",
    db_path: Optional[str] = None,
) -> Tuple[bool, str, Optional[str]]:
    """Convert a parsed email into a tracked task and log the email import event."""
    description = (
        f"Imported from Email\n"
        f"From: {parsed_email.get('sender', '')}\n"
        f"Received: {parsed_email.get('received_date', '')}\n\n"
        f"{parsed_email.get('body', '')}"
    )

    ok, msg, task_code = create_task(
        title=title,
        category=category,
        client_name=client_name,
        assigned_to_email=assigned_to_email,
        assigned_by_email=assigned_by_email,
        due_date=due_date,
        description=description,
        priority=priority,
        is_repetitive=is_repetitive,
        frequency=frequency,
        is_billable=is_billable,
        estimated_hours=estimated_hours,
        source="Email",
        source_email_from=parsed_email.get("sender", ""),
        source_email_subject=parsed_email.get("subject", ""),
        db_path=db_path,
    )

    if ok and task_code:
        conn = get_connection(db_path)
        conn.execute(
            """
            INSERT INTO email_import_logs (
                sender_email, subject, received_date, parsed_client,
                created_task_code, imported_by, import_mode
            ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                parsed_email.get("sender", ""),
                parsed_email.get("subject", ""),
                parsed_email.get("received_date", ""),
                client_name,
                task_code,
                assigned_by_email,
                import_mode,
            ),
        )
        conn.commit()
        conn.close()

    return ok, msg, task_code


def get_email_import_logs(limit: int = 50, db_path: Optional[str] = None) -> List[Dict[str, Any]]:
    """Fetch history of tasks created from emails."""
    conn = get_connection(db_path)
    rows = conn.execute(
        "SELECT * FROM email_import_logs ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]
