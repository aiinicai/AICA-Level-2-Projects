"""SMTP email sender (Phase 4)."""

import smtplib
from email.message import EmailMessage

from tax_core.config import get_settings


def send_email(to: str, subject: str, body: str) -> bool:
    settings = get_settings()
    if not settings.allow_external_email or not settings.smtp_host:
        return False
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = settings.smtp_from
    msg["To"] = to
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port) as smtp:
        smtp.starttls()
        if settings.smtp_user and settings.smtp_password:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)
    return True