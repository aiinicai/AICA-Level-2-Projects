"""Phase 3: Gmail intake. A fake IMAP reader stands in for Gmail; synthetic mails only."""
import re
from email.message import EmailMessage
from pathlib import Path

import pytest

from apps.core import jobs, secrets
from apps.intake import mail, pipeline
from apps.intake.models import MailAccount, MailMessage, MailSettings, NoReadZone, Proposal, Receipt, SenderRule
from apps.masters.models import AssesseeEmail
from apps.vault.models import Document

from .test_intake import drop, notice_pdf, poll_twice_and_run


class FakeBox:
    """A fake Gmail mailbox. Records which UIDs had their full body downloaded."""

    def __init__(self, uid_validity=1):
        self.uid_validity = uid_validity
        self.msgs = {}
        self.raw_fetched = []
        self.fail = None

    def add(self, uid, sender, subject="Notice u/s 148", attach=None, labels=(), auth="", size=None):
        m = EmailMessage()
        m["From"] = f"Sender <{sender}>"
        m["To"] = "office@example.com"
        m["Subject"] = subject
        m["Date"] = "Fri, 18 Dec 2026 10:00:00 +0530"
        m["Message-ID"] = f"<msg{uid}.{sender}@example.com>"
        if auth:
            m["Authentication-Results"] = auth
        m.set_content("Please find the notice attached.")
        for name, data in (attach or []):
            m.add_attachment(data, maintype="application", subtype="pdf", filename=name)
        raw = m.as_bytes()
        hdr = b"".join(line + b"\r\n" for line in raw.split(b"\n\n", 1)[0].split(b"\n"))
        self.msgs[uid] = dict(raw=raw, header=hdr, labels=list(labels), size=size or len(raw))
        return m


class FakeReader:
    def __init__(self, box):
        self.box = box
        self.uid_validity = box.uid_validity

    def __enter__(self):
        if self.box.fail:
            raise mail.MailError(self.box.fail)
        return self

    def __exit__(self, *exc):
        return False

    def search(self, after_uid, since=None):
        return sorted(u for u in self.box.msgs if u > after_uid)

    def headers(self, uids):
        return [{"uid": u, "thread_id": f"t{u}", "size": self.box.msgs[u]["size"],
                 "labels": self.box.msgs[u]["labels"], "header": self.box.msgs[u]["header"]} for u in uids]

    def raw(self, uid):
        self.box.raw_fetched.append(uid)
        return self.box.msgs[uid]["raw"]


@pytest.fixture
def mailroots(settings, tmp_path, base, people):
    settings.CA_VAULT_ROOT = tmp_path / "vault"
    settings.CA_STAGING_ROOT = tmp_path / "staging"
    settings.CA_SECRETS_KEY_FILE = str(tmp_path / "keys" / "secrets.key")
    base["pt"].section_hints = "148, 148A"
    base["pt"].save()
    return tmp_path


def account(address="office@gmail.example", password="abcdabcdabcdabcd", **kw):
    return MailAccount.objects.create(address=address, secret=secrets.encrypt(password), enabled=True, **kw)


def run(acct, box):
    n = mail.poll_account(acct, lambda a: FakeReader(box))
    jobs.run_pending()
    acct.refresh_from_db()
    return n


# ---------------------------------------------------------------- secrets

def test_secret_round_trip_and_key_outside_db(mailroots):
    token = secrets.encrypt("abcd efgh")
    assert token and "abcd" not in token
    assert secrets.decrypt(token) == "abcd efgh"
    assert Path(secrets.key_path()).exists()
    Path(secrets.key_path()).write_bytes(b"x" * 44)   # wrong key
    with pytest.raises(ValueError):
        secrets.decrypt(token)


def test_reader_has_no_mail_changing_commands():
    code = Path(mail.__file__).read_text()
    calls = set(re.findall(r"\.imap\.(\w+)\(", code))
    assert calls <= {"login", "select", "uid", "logout"}, calls
    uid_cmds = set(re.findall(r'\.imap\.uid\("(\w+)"', code))
    assert uid_cmds == {"SEARCH", "FETCH"}, uid_cmds
    for word in ("STORE", "EXPUNGE", "+FLAGS", "\\Seen", "X-GM-LABELS ("):
        assert not re.search(r'["\']' + re.escape(word), code.split('"""', 2)[2]), word
    assert "readonly=True" in code
    fetches = re.findall(r'"\(([^"]*BODY[^"]*)\)"', code) + re.findall(r'f"\(([^"]*BODY[^"]*)\)"', code)
    assert fetches and all("BODY.PEEK[" in f for f in fetches), fetches


def test_parse_header_fetch():
    data = [(b'1 (UID 42 X-GM-THRID 1777 RFC822.SIZE 5120 X-GM-LABELS ("\\\\Inbox" "Income Tax" Seized) '
             b'BODY[HEADER.FIELDS (FROM SUBJECT)] {40}', b"From: a@b.c\r\nSubject: Notice\r\n\r\n"), b")"]
    [h] = mail.parse_header_fetch(data)
    assert h["uid"] == 42 and h["thread_id"] == "1777" and h["size"] == 5120
    assert h["labels"] == ["\\\\Inbox", "Income Tax", "Seized"]
    assert h["header"].startswith(b"From:")


# ---------------------------------------------------------------- gate and pipeline

def test_allowed_sender_attachment_reaches_inbox(mailroots, case_factory):
    case_factory()
    acct = account()
    box = FakeBox()
    box.add(1, "noreply@incometax.gov.in", attach=[("notice.pdf", notice_pdf())],
            auth="mx.google.com; dkim=pass header.i=@incometax.gov.in; dmarc=pass")
    assert run(acct, box) == 1
    m = MailMessage.objects.get()
    assert m.gate_result == Receipt.PASSED and m.sender_verified is True and m.thread_id == "t1"
    assert m.attachments[0]["name"] == "notice.pdf" and m.attachments[0]["saved"]
    r = Receipt.objects.get()
    assert r.mail_message == m and r.source.kind == r.source.MAIL
    p = Proposal.objects.get()
    assert p.suggested_assessee.pan == "AAAPA1234A" and p.value("section") == "148"
    assert acct.last_uid == 1 and acct.consecutive_failures == 0 and acct.last_ok_at
    run(acct, box)                                      # second poll: nothing new
    assert Receipt.objects.count() == 1 and box.raw_fetched == [1]


def test_sub_domain_sender_allowed(mailroots):
    assert SenderRule.objects.filter(pattern="@incometax.gov.in").exists()   # seeded default
    assert mail.sender_allowed("x@eportal.incometax.gov.in")[0]
    assert not mail.sender_allowed("x@incometax.gov.in.evil.example")[0]


def test_unknown_sender_never_downloaded(mailroots):
    acct = account()
    box = FakeBox()
    box.add(1, "stranger@example.com", attach=[("notice.pdf", notice_pdf())])
    run(acct, box)
    assert box.raw_fetched == [] and Receipt.objects.count() == 0
    assert MailMessage.objects.get().gate_result == Receipt.NOT_NOTICE_SOURCE
    assert acct.last_uid == 1


def test_client_email_sender_allowed_and_flagged(mailroots, base):
    AssesseeEmail.objects.create(assessee=base["a1"], email="client@example.com")
    acct = account()
    box = FakeBox()
    box.add(1, "client@example.com", attach=[("n.pdf", notice_pdf(pan="ZZZPZ9999Z", name="Nobody"))])
    run(acct, box)
    assert box.raw_fetched == [1]
    p = Proposal.objects.get()
    assert p.suggested_assessee == base["a1"]
    assert any("sender's email" in w for w in p.warnings)
    MailSettings(pk=1, allow_client_emails=False).save()
    box.add(2, "client@example.com", attach=[("m.pdf", notice_pdf(din="2"))])
    run(acct, box)
    assert box.raw_fetched == [1]


def test_no_read_label_never_downloaded(mailroots):
    NoReadZone.objects.create(kind=NoReadZone.GMAIL_LABEL, value="Seized")
    acct = account(no_read_labels="Private")
    box = FakeBox()
    box.add(1, "noreply@incometax.gov.in", attach=[("a.pdf", notice_pdf())], labels=["Seized"])
    box.add(2, "noreply@incometax.gov.in", attach=[("b.pdf", notice_pdf(din="2"))], labels=["private"])
    run(acct, box)
    assert box.raw_fetched == [] and Receipt.objects.count() == 0
    assert set(MailMessage.objects.values_list("gate_result", flat=True)) == {Receipt.NO_READ_ZONE}


def test_dkim_fail_is_warned(mailroots):
    acct = account()
    box = FakeBox()
    box.add(1, "noreply@incometax.gov.in", attach=[("a.pdf", notice_pdf())],
            auth="mx.google.com; dkim=fail header.i=@incometax.gov.in; dmarc=fail")
    run(acct, box)
    assert MailMessage.objects.get().sender_verified is False
    assert any("not verified" in w for w in Proposal.objects.get().warnings)


def test_same_notice_two_accounts_and_folder_gives_one_document(mailroots, tmp_path):
    from apps.intake.models import Source

    data = notice_pdf()
    a1, a2 = account("one@gmail.example"), account("two@gmail.example")
    b1, b2 = FakeBox(), FakeBox()
    b1.add(5, "noreply@incometax.gov.in", attach=[("n.pdf", data)])
    b2.add(9, "noreply@incometax.gov.in", attach=[("n.pdf", data)])
    run(a1, b1)
    run(a2, b2)
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    src = Source.objects.create(kind=Source.FOLDER, name="Incoming", folder_path=str(incoming))
    drop(incoming, "n.pdf", data)
    poll_twice_and_run(src)
    assert Receipt.objects.count() == 3
    assert Document.objects.count() == 1 and Proposal.objects.count() == 1


def test_uidvalidity_change_rescans_without_duplicates(mailroots):
    acct = account()
    box = FakeBox(uid_validity=1)
    box.add(1, "noreply@incometax.gov.in", attach=[("a.pdf", notice_pdf())])
    run(acct, box)
    box.uid_validity = 2                      # Gmail renumbered the folder
    run(acct, box)
    assert acct.uid_validity == 2 and acct.last_uid == 1
    assert Document.objects.count() == 1 and Proposal.objects.count() == 1


def test_failure_counts_and_recovers(mailroots, login, people):
    acct = account()
    box = FakeBox()
    box.fail = "Gmail refused the login."
    for _ in range(3):
        run(acct, box)
    assert acct.consecutive_failures == 3 and "refused" in acct.last_error
    page = login(people["p1"]).get("/").content.decode()
    assert "office@gmail.example" in page and "Gmail" in page          # alert banner
    box.fail = None
    run(acct, box)
    assert acct.consecutive_failures == 0 and acct.last_error == ""


def test_large_mail_and_bad_attachment_recorded_only(mailroots, settings):
    settings.CA_MAIL_MAX_MESSAGE_MB = 1
    acct = account()
    box = FakeBox()
    box.add(1, "noreply@incometax.gov.in", attach=[("a.pdf", notice_pdf())], size=5 * 1024 * 1024)
    box.add(2, "noreply@incometax.gov.in", attach=[("run.exe", b"MZ....")])
    run(acct, box)
    assert box.raw_fetched == [2] and Receipt.objects.count() == 0
    notes = dict(MailMessage.objects.values_list("uid", "note"))
    assert "too large" in notes[1] and "accepted type" in notes[2]


def test_due_accounts_respects_interval(mailroots):
    from django.utils import timezone

    a = account(interval_minutes=10)
    assert list(mail.due_accounts()) == [a]
    MailAccount.objects.filter(pk=a.pk).update(last_sync_at=timezone.now())
    assert list(mail.due_accounts()) == []
    MailAccount.objects.filter(pk=a.pk).update(enabled=False, last_sync_at=None)
    assert list(mail.due_accounts()) == []


# ---------------------------------------------------------------- admin screen

def test_admin_adds_edits_and_disconnects_account(mailroots, login, people):
    c = login(people["p1"])
    assert c.get("/intake/mail/").status_code == 200
    r = c.post("/intake/mail/account/new/", {"address": "partner@gmail.example", "password": "abcd efgh ijkl mnop",
                                             "enabled": "on", "mailbox": "INBOX", "interval_minutes": 10})
    assert r.status_code == 302
    a = MailAccount.objects.get()
    assert secrets.decrypt(a.secret) == "abcdefghijklmnop"
    page = c.get(f"/intake/mail/account/{a.pk}/").content.decode() + c.get("/intake/mail/").content.decode()
    assert "abcdefghijklmnop" not in page and a.secret not in page
    from apps.audit.models import AuditLog
    assert "abcdefgh" not in str(list(AuditLog.objects.values_list("diff", flat=True)))
    # edit without retyping the password keeps it
    c.post(f"/intake/mail/account/{a.pk}/", {"address": a.address, "mailbox": "INBOX", "interval_minutes": 30,
                                            "label_filter": "Notices"})
    a.refresh_from_db()
    assert a.interval_minutes == 30 and not a.enabled and secrets.decrypt(a.secret) == "abcdefghijklmnop"
    c.post(f"/intake/mail/account/{a.pk}/disconnect/")
    a.refresh_from_db()
    assert a.secret == "" and not a.enabled


def test_admin_sender_list_and_settings(mailroots, login, people):
    c = login(people["p1"])
    c.post("/intake/mail/", {"form": "sender", "r-pattern": "@Insight.gov.in.example", "r-note": "x"})
    assert SenderRule.objects.filter(pattern="@insight.gov.in.example").exists()
    rule = SenderRule.objects.get(pattern="@insight.gov.in.example")
    c.post(f"/intake/mail/sender/{rule.pk}/delete/")
    assert not SenderRule.objects.filter(pk=rule.pk).exists()
    c.post("/intake/mail/", {"form": "settings", "m-subject_keywords": "notice, order"})
    assert MailSettings.get().subject_keywords == "notice, order" and not MailSettings.get().allow_client_emails


def test_max_five_accounts(mailroots, login, people):
    for i in range(5):
        account(f"a{i}@gmail.example")
    r = login(people["p1"]).post("/intake/mail/account/new/", {"address": "six@gmail.example", "password": "x" * 16,
                                                              "mailbox": "INBOX", "interval_minutes": 10})
    assert r.status_code == 200 and MailAccount.objects.count() == 5


def test_mail_screens_need_admin(mailroots, login, people):
    c = login(people["j1"])
    assert c.get("/intake/mail/").status_code == 403
    assert c.post("/intake/mail/account/new/", {"address": "x@gmail.example"}).status_code == 403
    assert c.get("/intake/mail/log/").status_code == 403
    assert login(people["p1"]).get("/intake/mail/log/").status_code == 200
