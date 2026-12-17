"""Send the reviewed result to the client through an n8n webhook. The mail itself is sent by n8n."""
import re
from urllib.parse import urlparse

XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class MailError(Exception):
    pass


def valid_email(address):
    return bool(re.fullmatch(r"[^@\s,;]+@[^@\s,;]+\.[A-Za-z]{2,}", address or ""))


def send(url, secret, to, subject, body, excel, memo, stem, timeout=60):
    import requests

    parsed = urlparse(url or "")
    local = parsed.hostname in ("localhost", "127.0.0.1")
    if parsed.scheme != "https" and not (parsed.scheme == "http" and local):
        raise MailError("The webhook address must start with https:// (http:// is allowed only for localhost).")
    if not secret:
        raise MailError("Enter the shared secret set in n8n.")
    if not valid_email(to):
        raise MailError("Enter one valid client email address.")
    try:
        response = requests.post(
            url, headers={"X-Workbench-Secret": secret},
            data={"to": to, "subject": subject, "body": body, "ca_confirmed": "yes"},
            files={"excel": (f"ScheduleFA_{stem}.xlsx", excel, XLSX), "memo": (f"Memo_{stem}.docx", memo, DOCX)},
            timeout=timeout, allow_redirects=False)
    except requests.RequestException as exc:
        raise MailError(f"Could not reach n8n: {exc.__class__.__name__}. Is the workflow active?") from exc
    try:
        ok = response.status_code == 200 and response.json().get("status") == "sent"
    except ValueError:
        ok = False
    if not ok:
        raise MailError(f"n8n did not confirm the send (HTTP {response.status_code}). Check the n8n execution log "
                        "before trying again, so that the client does not receive it twice.")
    return True
