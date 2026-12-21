from django.conf import settings
from django.db import models
from django.utils import timezone


class Document(models.Model):
    """One row per unique file content (SHA-256). Repeat arrivals link to the same Document."""

    sha256 = models.CharField(max_length=64, unique=True)
    original_name = models.CharField(max_length=255)
    mime = models.CharField(max_length=80, blank=True)
    ext = models.CharField(max_length=10, blank=True)
    size_bytes = models.BigIntegerField()
    page_count = models.PositiveIntegerField(null=True, blank=True)
    is_scanned = models.BooleanField(default=False)
    is_encrypted = models.BooleanField(default=False)
    staging_path = models.CharField(max_length=400, blank=True, help_text="Relative to the staging root")
    preview_pages = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now)

    def __str__(self):
        return f"{self.original_name} ({self.sha256[:10]})"


class DocumentText(models.Model):
    """Extracted text of NOTICES only. Deleted if the file turns out not to be a notice. Never logged."""

    TEXT, OCR, MIXED, NONE = "TEXT", "OCR", "MIXED", "NONE"
    document = models.OneToOneField(Document, on_delete=models.CASCADE, primary_key=True, related_name="text")
    content = models.TextField(blank=True)
    method = models.CharField(max_length=6, default=TEXT)
    pages = models.JSONField(default=list, help_text="Per-page text (list of strings)")
    unreadable_pages = models.JSONField(default=list)


class VaultFolder(models.Model):
    group = models.ForeignKey("masters.Group", null=True, blank=True, on_delete=models.PROTECT)
    assessee = models.ForeignKey("masters.Assessee", on_delete=models.PROTECT)
    period = models.CharField(max_length=60)
    proceeding_type = models.ForeignKey("masters.ProceedingType", on_delete=models.PROTECT)
    category = models.CharField(max_length=60)
    rel_path = models.CharField(max_length=400, unique=True)

    class Meta:
        ordering = ["rel_path"]

    def __str__(self):
        return self.rel_path


class DocumentVersion(models.Model):
    """A filed, write-once copy of a Document in the vault."""

    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="versions")
    folder = models.ForeignKey(VaultFolder, on_delete=models.PROTECT, related_name="versions")
    file_name = models.CharField(max_length=200)
    version_no = models.PositiveIntegerField(default=1)
    sha256_verified = models.CharField(max_length=64)
    document_type = models.ForeignKey("masters.DocumentType", null=True, blank=True, on_delete=models.PROTECT)
    case = models.ForeignKey("cases.Case", null=True, blank=True, on_delete=models.PROTECT, related_name="documents")
    filed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    filed_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-filed_at"]
        constraints = [models.UniqueConstraint(fields=["folder", "file_name"], name="uniq_vault_file")]

    def __str__(self):
        return f"{self.folder.rel_path}/{self.file_name}"

    @property
    def rel_path(self):
        return f"{self.folder.rel_path}/{self.file_name}"


class AccessLog(models.Model):
    VIEW, DOWNLOAD = "VIEW", "DOWNLOAD"
    version = models.ForeignKey(DocumentVersion, null=True, blank=True, on_delete=models.PROTECT, related_name="access")
    document = models.ForeignKey(Document, on_delete=models.PROTECT, related_name="access")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    action = models.CharField(max_length=8)
    at = models.DateTimeField(default=timezone.now)
    ip = models.GenericIPAddressField(null=True, blank=True)

    class Meta:
        ordering = ["-at"]
