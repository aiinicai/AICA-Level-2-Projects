"""Gmail intake over IMAP, strictly read-only (docs/SECURITY.md section 4).

* The mailbox is opened with EXAMINE (select readonly) and every fetch uses BODY.PEEK,
  so nothing is marked read. The reader below has no command that changes mail
  (no STORE, COPY, MOVE, EXPUNGE, APPEND, DELETE); a test checks this file for them.
* Gate first, from headers only: a message with a No-Read label, or from a sender that is
  not allowed, is recorded by its headers and its body/attachments are never downloaded.
* UID checkpoints: each message is handled once; a UIDVALIDITY change rescans by date and
  the unique (account, uidvalidity, uid) row plus file hashes prevent duplicates.
"""
import datetime as dt
import email
import email.policy
import email.utils
import hashlib
import imaplib
import logging
import os
import re

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core import secrets
from apps.core.files import safe_name

from . import pipeline
from .models import MailAccount, MailMessage, MailSettings, NoReadZone, Receipt, SenderRule

log = logging.getLogger("ca.mail")
HEADER_FIELDS = "FROM TO CC SUBJECT DATE MESSAGE-ID AUTHENTICATION-RESULTS"
BATCH = 50


class MailError(Exception):
    pass


# ------------------------------------------------------------------ the read-only reader

class GmailReader:
    """Thin read-only IMAP client. Only LOGIN, EXAMINE, UID SEARCH, UID FETCH (PEEK) and LOGOUT."""

    def __init__(self, address, password, mailbox="INBOX", host=None):
        self.address, self.password, self.mailbox = address, password, mailbox
        self.host = host or settings.CA_IMAP_HOST
        self.imap = None
        self.uid_validity = None

    def __enter__(self):
        try:
            self.imap = imaplib.IMAP4_SSL(self.host, 993, timeout=60)
            self.imap.login(self.address, self.password)
        except imaplib.IMAP4.error as e:
            raise MailError("Gmail refused the login. Check the address and App Password "
                            "(2-Step Verification must be on).") from e
        except OSError as e:
            raise MailError(f"Cannot reach Gmail ({type(e).__name__}). Check the internet connection.") from e
        typ, _ = self.imap.select(_quote(self.mailbox), readonly=True)   # EXAMINE
        if typ != "OK":
            raise MailError(f"Mail folder '{self.mailbox}' not found.")
        uv = self.imap.untagged_responses.get("UIDVALIDITY", [b"0"])
        self.uid_validity = int(uv[-1])
        return self

    def __exit__(self, *exc):
        try:
            self.imap.logout()
        except Exception:  # noqa: BLE001
            pass

    def search(self, after_uid, since=None):
        crit = [f"UID {after_uid + 1}:*"]
        if since:
            crit.append("SINCE " + since.strftime("%d-%b-%Y"))
        typ, data = self.imap.uid("SEARCH", None, *crit)
        if typ != "OK":
            raise MailError("Mail search failed.")
        uids = [int(x) for x in (data[0] or b"").split()]
        return sorted(u for u in uids if u > after_uid)

    def headers(self, uids):
        if not uids:
            return []
        typ, data = self.imap.uid("FETCH", ",".join(str(u) for u in uids),
                                  f"(UID X-GM-LABELS X-GM-THRID RFC822.SIZE BODY.PEEK[HEADER.FIELDS ({HEADER_FIELDS})])")
        if typ != "OK":
            raise MailError("Fetching mail headers failed.")
        return parse_header_fetch(data)

    def raw(self, uid):
        typ, data = self.imap.uid("FETCH", str(uid), "(BODY.PEEK[])")
        if typ != "OK":
            raise MailError("Fetching the mail failed.")
        for item in data:
            if isinstance(item, tuple) and len(item) == 2:
                return item[1]
        raise MailError("Mail body missing in the response.")


def _quote(name):
    return '"' + name.replace("\\", "\\\\").replace('"', '\\"') + '"'


_UID = re.compile(rb"\bUID (\d+)")
_THR = re.compile(rb"X-GM-THRID (\d+)")
_SIZE = re.compile(rb"RFC822\.SIZE (\d+)")
_LABELS = re.compile(rb"X-GM-LABELS \(((?:[^()\"]|\"(?:[^\"\\]|\\.)*\")*)\)")
_TOKEN = re.compile(rb'"((?:[^"\\]|\\.)*)"|([^\s"]+)')


def parse_header_fetch(data):
    """Turn imaplib's FETCH response into dicts: uid, thread_id, size, labels, header bytes."""
    out = []
    for item in data:
        if not isinstance(item, tuple):
            continue
        meta, hdr = item[0], item[1]
        m = _UID.search(meta)
        if not m:
            continue
        labels = []
        lm = _LABELS.search(meta)
        if lm:
            for q, a in _TOKEN.findall(lm.group(1)):
                labels.append((q or a).decode("utf-8", "replace").replace('\\"', '"'))
        out.append({"uid": int(m.group(1)),
                    "thread_id": (_THR.search(meta).group(1).decode() if _THR.search(meta) else ""),
                    "size": int(_SIZE.search(meta).group(1)) if _SIZE.search(meta) else 0,
                    "labels": labels, "header": hdr})
    return out


# ------------------------------------------------------------------ gate

def _addr(value):
    return (email.utils.parseaddr(value or "")[1] or "").lower()


def sender_allowed(address, cfg=None):
    """Returns (allowed, why)."""
    from apps.masters.models import AssesseeEmail

    cfg = cfg or MailSettings.get()
    for rule in SenderRule.objects.all():
        if rule.matches(address):
            return True, "allow-list"
    if cfg.allow_client_emails and address and AssesseeEmail.objects.filter(email__iexact=address).exists():
        return True, "client email"
    return False, ""


def no_read_label(account, labels):
    zone = {z.value.strip().lower() for z in NoReadZone.objects.filter(kind=NoReadZone.GMAIL_LABEL)}
    zone |= set(account.label_list())
    for lab in labels:
        if lab.lstrip("\\").lower() in zone or lab.lower() in zone:
            return lab
    return None


def _verified(auth_results, sender):
    if not auth_results:
        return None
    dom = sender.rsplit("@", 1)[-1]
    low = auth_results.lower()
    if re.search(r"dkim=pass[^;]*header\.(?:i|d)=@?[\w.-]*" + re.escape(dom), low) or \
            (dom and f"dkim=pass" in low and dom in low):
        return True
    return False if "dkim=fail" in low or "dmarc=fail" in low else None


# ------------------------------------------------------------------ polling

def reader_for(account):
    return GmailReader(account.address, secrets.decrypt(account.secret), account.mailbox)


def test_connection(account, password=None):
    """Returns a short message. Read-only: logs in and opens the folder, nothing else."""
    pw = password if password is not None else secrets.decrypt(account.secret)
    with GmailReader(account.address, pw, account.mailbox) as r:
        n = len(r.search(0, since=timezone.localdate() - dt.timedelta(days=7)))
    return f"Connected. {n} message(s) in '{account.mailbox}' in the last 7 days."


def due_accounts(now=None):
    now = now or timezone.now()
    for a in MailAccount.objects.filter(enabled=True).exclude(secret=""):
        if not a.last_sync_at or (now - a.last_sync_at).total_seconds() >= a.interval_minutes * 60:
            yield a


def poll_all(reader_factory=reader_for):
    total = 0
    for a in due_accounts():
        total += poll_account(a, reader_factory)
    return total


def poll_account(account, reader_factory=reader_for):
    """Fetch new mail for one account. Returns the number of attachments queued."""
    account.last_sync_at = timezone.now()
    queued = 0
    try:
        with reader_factory(account) as r:
            if account.uid_validity != r.uid_validity:
                account.uid_validity, account.last_uid = r.uid_validity, 0
            since = account.since_date or (timezone.localdate() - dt.timedelta(days=30) if not account.last_uid
                                           else None)
            uids = r.search(account.last_uid, since=since)
            cfg = MailSettings.get()
            for i in range(0, len(uids), BATCH):
                for h in r.headers(uids[i:i + BATCH]):
                    queued += _handle(account, r, h, cfg)
                    account.last_uid = max(account.last_uid, h["uid"])
                    MailAccount.objects.filter(pk=account.pk).update(last_uid=account.last_uid,
                                                                     uid_validity=account.uid_validity)
        account.last_ok_at, account.last_error, account.consecutive_failures = timezone.now(), "", 0
    except Exception as e:  # noqa: BLE001 - one bad account never stops the others
        account.last_error = str(e)[:300] if isinstance(e, MailError) else f"{type(e).__name__}: {str(e)[:200]}"
        account.consecutive_failures += 1
        log.warning("mail account %s failed: %s", account.pk, type(e).__name__)
    MailAccount.objects.filter(pk=account.pk).update(
        last_sync_at=account.last_sync_at, last_ok_at=account.last_ok_at, last_error=account.last_error,
        consecutive_failures=account.consecutive_failures, uid_validity=account.uid_validity,
        last_uid=account.last_uid)
    return queued


def _handle(account, reader, h, cfg):
    if MailMessage.objects.filter(account=account, uid_validity=account.uid_validity, uid=h["uid"]).exists():
        return 0
    msg = email.message_from_bytes(h["header"] or b"", policy=email.policy.default)
    sender = _addr(str(msg.get("From", "")))
    labels = h["labels"]
    if account.label_filter and account.label_filter.lower() not in [x.lower() for x in labels]:
        return 0
    try:
        sent = email.utils.parsedate_to_datetime(str(msg.get("Date"))) if msg.get("Date") else None
    except (TypeError, ValueError):
        sent = None
    row = dict(account=account, uid_validity=account.uid_validity, uid=h["uid"],
               message_id=str(msg.get("Message-ID", "")).strip()[:300], thread_id=h["thread_id"], sender=sender[:300],
               recipients=", ".join(filter(None, [str(msg.get("To", "")), str(msg.get("Cc", ""))]))[:2000],
               subject=str(msg.get("Subject", ""))[:500], sent_at=sent, labels=", ".join(labels)[:500])
    lab = no_read_label(account, labels)
    if lab:
        return _record(row, gate_result=Receipt.NO_READ_ZONE, note=f"Label '{lab}' is a No-Read label; not opened.")
    ok, why = sender_allowed(sender, cfg)
    if not ok:
        return _record(row, gate_result=Receipt.NOT_NOTICE_SOURCE, note="Sender not in the allow-list; not opened.")
    words = [w.strip().lower() for w in cfg.subject_keywords.split(",") if w.strip()]
    if words and not any(w in row["subject"].lower() for w in words):
        return _record(row, gate_result=Receipt.NOT_NOTICE_SOURCE, note="Subject has none of the keywords; not opened.")
    if h["size"] > settings.CA_MAIL_MAX_MESSAGE_MB * 1024 * 1024:
        return _record(row, gate_result=Receipt.PASSED, note="Mail too large to download; open it in Gmail.")
    row["sender_verified"] = _verified(str(msg.get("Authentication-Results", "")), sender) if why == "allow-list" \
        else None
    raw = reader.raw(h["uid"])
    return _save_attachments(row, raw, why)


def _record(row, **extra):
    try:
        with transaction.atomic():
            MailMessage.objects.create(**row, **extra)
    except IntegrityError:
        pass
    return 0


def _save_attachments(row, raw, why):
    full = email.message_from_bytes(raw, policy=email.policy.default)
    files = []
    for part in full.walk():
        if part.is_multipart():
            continue
        name = part.get_filename()
        if not name:
            continue
        ext = os.path.splitext(name)[1].lower()
        payload = part.get_payload(decode=True) or b""
        files.append({"name": name[:200], "size": len(payload), "ext": ext, "data": payload})
    allowed = [f for f in files if f["ext"] in settings.CA_ALLOWED_UPLOAD_EXT
               and f["size"] <= settings.CA_MAX_UPLOAD_MB * 1024 * 1024 and f["size"] > 0]
    note = "" if allowed else ("No attachment." if not files else "No attachment of an accepted type.")
    try:
        with transaction.atomic():
            m = MailMessage.objects.create(**row, gate_result=Receipt.PASSED, note=note,
                                           attachments=[{"name": f["name"], "size": f["size"],
                                                         "saved": f in allowed} for f in files])
    except IntegrityError:
        return 0
    source = m.account.source()
    queued = 0
    for n, f in enumerate(allowed, start=1):
        digest = hashlib.sha256(f["data"]).hexdigest()
        rel = f"incoming/m{m.pk}_{n}/{safe_name(f['name'])}"
        target = pipeline._staging(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        with open(target, "xb") as out:
            out.write(f["data"])
        if pipeline._sha256(target) != digest:
            raise MailError("Attachment copy failed verification.")
        ref = f"{m.message_id or m.uid}|{n}|{f['name']}"[:700]
        try:
            with transaction.atomic():
                r = Receipt.objects.create(source=source, external_ref=ref, original_name=f["name"][:255],
                                           size_bytes=f["size"], sha256=digest, staging_path=rel,
                                           stage=Receipt.COPIED, mail_message=m,
                                           note=f"From {m.sender} ({why})"[:300])
        except IntegrityError:
            continue
        pipeline.enqueue_receipt(r)
        queued += 1
    return queued
