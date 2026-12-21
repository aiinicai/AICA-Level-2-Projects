from django.conf import settings
from django.db import models
from django.utils import timezone


class Source(models.Model):
    FOLDER, MANUAL, MAIL = "FOLDER", "MANUAL", "MAIL"
    KINDS = [(FOLDER, "Incoming Notices folder"), (MANUAL, "Add Notice upload"), (MAIL, "Gmail (Phase 3)")]
    kind = models.CharField(max_length=8, choices=KINDS)
    name = models.CharField(max_length=80)
    folder_path = models.CharField(max_length=400, blank=True)
    recursive = models.BooleanField(default=False, help_text="Also look in sub-folders")
    enabled = models.BooleanField(default=True)
    last_poll_at = models.DateTimeField(null=True, blank=True)
    last_ok_at = models.DateTimeField(null=True, blank=True)
    last_error = models.CharField(max_length=300, blank=True)
    consecutive_failures = models.PositiveIntegerField(default=0)

    def __str__(self):
        return self.name

    @classmethod
    def manual(cls):
        obj, _ = cls.objects.get_or_create(kind=cls.MANUAL, defaults={"name": "Add Notice upload"})
        return obj


class MailAccount(models.Model):
    """A Gmail ID read over IMAP (read-only). The App Password is stored encrypted and never shown again."""

    address = models.EmailField(unique=True)
    secret = models.TextField(blank=True, editable=False)   # encrypted App Password
    enabled = models.BooleanField(default=True)
    mailbox = models.CharField(max_length=120, default="INBOX",
                               help_text="IMAP folder to read. INBOX, or [Gmail]/All Mail with a label filter.")
    label_filter = models.CharField(max_length=120, blank=True,
                                    help_text="Only mail with this Gmail label (blank = all mail in the folder)")
    since_date = models.DateField(null=True, blank=True, help_text="Ignore mail older than this date")
    interval_minutes = models.PositiveSmallIntegerField(default=10)
    no_read_labels = models.CharField("No-Read labels", max_length=400, blank=True,
                                      help_text="Comma-separated Gmail labels never opened (e.g. Seized, Client papers)")
    uid_validity = models.BigIntegerField(null=True, blank=True, editable=False)
    last_uid = models.BigIntegerField(default=0, editable=False)
    last_sync_at = models.DateTimeField(null=True, blank=True, editable=False)
    last_ok_at = models.DateTimeField(null=True, blank=True, editable=False)
    last_error = models.CharField(max_length=300, blank=True, editable=False)
    consecutive_failures = models.PositiveIntegerField(default=0, editable=False)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["address"]

    def __str__(self):
        return self.address

    @property
    def has_password(self):
        return bool(self.secret)

    def label_list(self):
        return [x.strip().lower() for x in self.no_read_labels.split(",") if x.strip()]

    def source(self):
        obj, _ = Source.objects.get_or_create(kind=Source.MAIL, name=f"Gmail {self.address}"[:80])
        return obj


class SenderRule(models.Model):
    """Notice gate for mail: exact address or @domain whose mail may be read."""

    pattern = models.CharField(max_length=200, unique=True, help_text="name@domain.in or @domain.in")
    note = models.CharField(max_length=200, blank=True)

    class Meta:
        ordering = ["pattern"]

    def __str__(self):
        return self.pattern

    def matches(self, address):
        a, p = (address or "").lower().strip(), self.pattern.lower().strip()
        if p.startswith("@"):  # the domain or any sub-domain (e.g. @incometax.gov.in covers cpc.incometax.gov.in)
            return a.endswith(p) or a.endswith("." + p[1:])
        return a == p


class MailSettings(models.Model):
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    allow_client_emails = models.BooleanField(
        default=True, help_text="Also read mail from email IDs in the Assessee master (decided 15-12-2026). "
                                "Their files are still read only if they look like a notice.")
    subject_keywords = models.CharField(
        max_length=300, blank=True, help_text="Optional: only mail whose subject has one of these words (comma-separated)")

    @classmethod
    def get(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)


class MailMessage(models.Model):
    """Metadata of every mail seen. Bodies of mail that fail the gate are never downloaded."""

    account = models.ForeignKey(MailAccount, on_delete=models.CASCADE, related_name="messages")
    uid_validity = models.BigIntegerField()
    uid = models.BigIntegerField()
    message_id = models.CharField(max_length=300, blank=True, db_index=True)
    thread_id = models.CharField(max_length=40, blank=True)
    sender = models.CharField(max_length=300, blank=True)
    recipients = models.TextField(blank=True)
    subject = models.CharField(max_length=500, blank=True)
    sent_at = models.DateTimeField(null=True, blank=True)
    labels = models.CharField(max_length=500, blank=True)
    gate_result = models.CharField(max_length=20, default="PASSED")
    sender_verified = models.BooleanField(null=True)
    attachments = models.JSONField(default=list)   # [{"name","size","saved"}]
    note = models.CharField(max_length=300, blank=True)
    fetched_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-fetched_at"]
        constraints = [models.UniqueConstraint(fields=["account", "uid_validity", "uid"], name="uniq_mail_uid")]

    def __str__(self):
        return f"{self.sender}: {self.subject[:60]}"


class NoReadZone(models.Model):
    """Folders (and, from Phase 3, Gmail labels) the pipeline must never open. AI is never called for them."""

    FOLDER, GMAIL_LABEL = "FOLDER", "GMAIL_LABEL"
    kind = models.CharField(max_length=12, choices=[(FOLDER, "Folder"), (GMAIL_LABEL, "Gmail label")], default=FOLDER)
    value = models.CharField("Folder path or label", max_length=400)
    allow_hash = models.BooleanField(default=False, help_text="Allow a SHA-256 of files here (content still never read)")
    note = models.CharField(max_length=200, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return self.value


class PendingFile(models.Model):
    """Settle check: a folder file becomes eligible only when size and mtime are unchanged across two polls."""

    source = models.ForeignKey(Source, on_delete=models.CASCADE)
    path = models.CharField(max_length=600)
    size = models.BigIntegerField()
    mtime_ns = models.BigIntegerField()
    first_seen_at = models.DateTimeField(default=timezone.now)

    class Meta:
        constraints = [models.UniqueConstraint(fields=["source", "path"], name="uniq_pending_file")]


class Receipt(models.Model):
    """One row per arrival (file seen in a folder, or uploaded)."""

    PASSED, NO_READ_ZONE, NOT_NOTICE_SOURCE, NOT_A_NOTICE = "PASSED", "NO_READ_ZONE", "NOT_NOTICE_SOURCE", "NOT_A_NOTICE"
    GATE = [(PASSED, "Passed"), (NO_READ_ZONE, "No-Read Zone"), (NOT_NOTICE_SOURCE, "Not a notice source"),
            (NOT_A_NOTICE, "Not a notice")]
    RECEIVED, COPIED, VALIDATED, EXTRACTED, PROPOSED = "RECEIVED", "COPIED", "VALIDATED", "EXTRACTED", "PROPOSED"
    NEEDS_PASSWORD, ZIP, INVALID, DUPLICATE, STOPPED, FAILED = ("NEEDS_PASSWORD", "ZIP", "INVALID", "DUPLICATE",
                                                                "STOPPED", "FAILED")
    STAGES = [(s, s.replace("_", " ").title()) for s in (RECEIVED, COPIED, VALIDATED, EXTRACTED, PROPOSED,
                                                          NEEDS_PASSWORD, ZIP, INVALID, DUPLICATE, STOPPED, FAILED)]

    source = models.ForeignKey(Source, on_delete=models.PROTECT, related_name="receipts")
    external_ref = models.CharField(max_length=700)
    source_path = models.CharField(max_length=600, blank=True)
    original_name = models.CharField(max_length=255)
    size_bytes = models.BigIntegerField(default=0)
    sha256 = models.CharField(max_length=64, blank=True)
    gate_result = models.CharField(max_length=20, choices=GATE, default=PASSED)
    stage = models.CharField(max_length=16, choices=STAGES, default=RECEIVED)
    staging_path = models.CharField(max_length=400, blank=True)
    document = models.ForeignKey("vault.Document", null=True, blank=True, on_delete=models.PROTECT, related_name="receipts")
    note = models.CharField(max_length=300, blank=True)
    case_hint = models.ForeignKey("cases.Case", null=True, blank=True, on_delete=models.SET_NULL)
    mail_message = models.ForeignKey("MailMessage", null=True, blank=True, on_delete=models.SET_NULL,
                                     related_name="receipts")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    received_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-received_at"]
        constraints = [models.UniqueConstraint(fields=["source", "external_ref"], name="uniq_receipt_arrival")]

    def __str__(self):
        return f"{self.original_name} ({self.get_stage_display()})"


class Proposal(models.Model):
    PENDING, APPROVED, REJECTED, RECLASSIFIED, DEFERRED, UNCLASSIFIED = (
        "PENDING", "APPROVED", "REJECTED", "RECLASSIFIED", "DEFERRED", "UNCLASSIFIED")
    STATUSES = [(s, s.title()) for s in (PENDING, APPROVED, REJECTED, RECLASSIFIED, DEFERRED, UNCLASSIFIED)]
    OPEN = (PENDING, DEFERRED, UNCLASSIFIED)

    document = models.OneToOneField("vault.Document", on_delete=models.PROTECT, related_name="proposal")
    status = models.CharField(max_length=14, choices=STATUSES, default=PENDING, db_index=True)
    category = models.CharField(max_length=30, blank=True)
    classification = models.CharField(max_length=12, default="NOTICE", help_text="NOTICE or UNCERTAIN")
    rule_extraction = models.JSONField(default=dict)   # original machine output, never overwritten
    human_values = models.JSONField(default=dict)      # what the verifier approved
    suggested_assessee = models.ForeignKey("masters.Assessee", null=True, blank=True, on_delete=models.SET_NULL,
                                           related_name="+")
    alternatives = models.JSONField(default=list)
    suggested_case = models.ForeignKey("cases.Case", null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    suggested_proceeding = models.ForeignKey("masters.ProceedingType", null=True, blank=True,
                                             on_delete=models.SET_NULL, related_name="+")
    suggested_folder = models.CharField(max_length=400, blank=True)
    related_notices = models.JSONField(default=list)
    warnings = models.JSONField(default=list)
    # AI suggestions: advisory only, shown beside the rule values; never applied without a verifier.
    ai_extraction = models.JSONField(default=dict, blank=True)
    ai_status = models.CharField(max_length=300, blank=True)
    ai_at = models.DateTimeField(null=True, blank=True)
    notice = models.ForeignKey("cases.Notice", null=True, blank=True, on_delete=models.PROTECT, related_name="+")
    reason = models.TextField(blank=True)
    defer_until = models.DateField(null=True, blank=True)
    decided_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT)
    decided_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return f"Proposal {self.pk} ({self.status})"

    def value(self, key):
        f = self.rule_extraction.get(key) or {}
        return f.get("value")

    def ai_value(self, key):
        f = (self.ai_extraction or {}).get(key) or {}
        return f.get("value") if isinstance(f, dict) else None


class AISettings(models.Model):
    """Optional AI suggestions (docs/SECURITY.md section 5). Off unless the admin turns it on per category.
    LOCAL = Ollama on this office network (text never leaves the office); CLOUD = Gemini or OpenAI, and the
    text is masked first (PAN, bank details, Aadhaar-like numbers, phone, email, address lines)."""
    OFF, LOCAL, CLOUD = "OFF", "LOCAL", "CLOUD"
    MODES = [(OFF, "Off"), (LOCAL, "Local (Ollama)"), (CLOUD, "Cloud (masked)")]
    GEMINI, OPENAI = "GEMINI", "OPENAI"
    CATEGORY_KEYS = ["SCRUTINY", "REASSESSMENT", "SEARCH", "PENALTY", "DEMAND", "RECTIFICATION", "APPEAL", "OTHER"]
    id = models.PositiveSmallIntegerField(primary_key=True, default=1, editable=False)
    cloud_provider = models.CharField(max_length=8, choices=[(GEMINI, "Google Gemini"), (OPENAI, "OpenAI")],
                                      default=GEMINI)
    cloud_model = models.CharField(max_length=80, default="gemini-2.5-flash",
                                   help_text="Model name as given by the provider; change it when a newer one is out.")
    cloud_api_key = models.TextField(blank=True, editable=False)  # encrypted
    local_url = models.CharField(max_length=200, default="http://localhost:11434", help_text="Ollama address")
    local_model = models.CharField(max_length=80, blank=True, help_text="e.g. llama3.1:8b (blank = Local off)")
    timeout_seconds = models.PositiveSmallIntegerField(default=45)
    max_pages = models.PositiveSmallIntegerField(default=10, help_text="Only the first pages are sent")
    modes = models.JSONField(default=dict, blank=True, help_text="Category -> OFF / LOCAL / CLOUD")

    @classmethod
    def get(cls):
        return cls.objects.filter(pk=1).first() or cls(pk=1)

    def mode_for(self, category):
        return (self.modes or {}).get(category or "OTHER") or (self.modes or {}).get("OTHER") or self.OFF

    def any_on(self):
        return any(v in (self.LOCAL, self.CLOUD) for v in (self.modes or {}).values())
