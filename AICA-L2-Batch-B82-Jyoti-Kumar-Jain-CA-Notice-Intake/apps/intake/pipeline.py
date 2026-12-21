"""Notice intake pipeline (docs/PIPELINE.md).

poll folder -> settle check -> receipt -> copy-and-verify to staging -> validate -> dedupe ->
extract text / OCR -> classify -> rule extraction -> match -> Proposal (human approves).

Rules that matter here:
* The source file is only ever opened read-only; it is never moved, renamed or deleted.
* Files in a No-Read Zone are never opened (metadata only; hash only if the zone allows it).
* Text is extracted only from files that look like notices. If a file turns out not to be a
  notice (seized material, working papers, statements...) its text and previews are deleted.
* Every stage is idempotent: re-running a job continues from the stage already reached.
* Document text never goes into logs, job payloads or error messages.
"""
import hashlib
import logging
import os
import shutil
from pathlib import Path

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.core import paths
from apps.core.files import ensure_inside, safe_name
from apps.core.jobs import enqueue, handler
from apps.vault.models import Document, DocumentText

from . import extract as ex
from . import gate, match, rules
from .models import NoReadZone, PendingFile, Proposal, Receipt, Source

log = logging.getLogger("ca.intake")
JOB_KIND = "intake.process_receipt"


# ------------------------------------------------------------------ helpers

def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def staging_root():
    root = paths.staging_root()
    root.mkdir(parents=True, exist_ok=True)
    return root


def _staging(rel):
    return ensure_inside(staging_root(), staging_root() / rel)


def preview_dir(document):
    return _staging(f"doc_{document.sha256[:16]}/preview")


def preview_path(document, page):
    return _staging(f"doc_{document.sha256[:16]}/preview/page-{int(page)}.png")


def enqueue_receipt(receipt, delay_seconds=0):
    return enqueue(JOB_KIND, {"receipt_id": receipt.pk}, key=f"{JOB_KIND}:{receipt.pk}", delay_seconds=delay_seconds)


# ------------------------------------------------------------------ arrivals

def poll_folder(source):
    """Scan one Incoming folder. Returns the number of new receipts. Never modifies the folder."""
    now = timezone.now()
    source.last_poll_at = now
    created = 0
    try:
        root = source.folder_path
        if not root or not os.path.isdir(root):
            raise FileNotFoundError("Folder not found or not reachable")
        problem = gate.validate_source_folder(root, source.recursive)
        if problem:
            raise PermissionError(problem)
        seen = set()
        for dirpath, dirnames, filenames in os.walk(root):
            if not source.recursive:
                dirnames[:] = []
            else:  # never descend into a No-Read Zone
                dirnames[:] = [d for d in dirnames if not gate.is_temp_name(d)
                               and not gate.zone_for_path(os.path.join(dirpath, d))]
            for name in filenames:
                if gate.is_temp_name(name):
                    continue
                path = os.path.join(dirpath, name)
                if os.path.islink(path) or not os.path.isfile(path):
                    continue
                rel = os.path.relpath(path, root)
                seen.add(rel)
                created += _consider(source, path, rel, name)
        PendingFile.objects.filter(source=source).exclude(path__in=seen).delete()
        source.last_ok_at, source.last_error, source.consecutive_failures = now, "", 0
    except Exception as e:  # noqa: BLE001
        source.last_error = f"{type(e).__name__}: {str(e)[:250]}"
        source.consecutive_failures += 1
        log.warning("poll of source %s failed: %s", source.pk, source.last_error)
    source.save(update_fields=["last_poll_at", "last_ok_at", "last_error", "consecutive_failures"])
    return created


def _consider(source, path, rel, name):
    st = os.stat(path)
    ref = f"{rel}|{st.st_size}|{st.st_mtime_ns}"
    if Receipt.objects.filter(source=source, external_ref=ref).exists():
        return 0
    zone = gate.zone_for_path(path)
    if zone:  # defensive: validate_source_folder should already prevent this
        _zone_receipt(source, path, ref, name, st.st_size, zone)
        return 1
    pending = PendingFile.objects.filter(source=source, path=rel).first()
    if not pending or pending.size != st.st_size or pending.mtime_ns != st.st_mtime_ns:
        PendingFile.objects.update_or_create(source=source, path=rel,
                                             defaults={"size": st.st_size, "mtime_ns": st.st_mtime_ns})
        return 0  # wait one more poll: the file may still be being written
    try:
        with transaction.atomic():
            r = Receipt.objects.create(source=source, external_ref=ref, source_path=path, original_name=name,
                                       size_bytes=st.st_size)
    except IntegrityError:
        return 0
    pending.delete()
    enqueue_receipt(r)
    return 1


def _zone_receipt(source, path, ref, name, size, zone):
    digest = _sha256(path) if zone.allow_hash else ""
    Receipt.objects.get_or_create(source=source, external_ref=ref, defaults=dict(
        source_path=path, original_name=name, size_bytes=size, sha256=digest,
        gate_result=Receipt.NO_READ_ZONE, stage=Receipt.STOPPED, note="In a No-Read Zone; not opened."))


def create_manual_receipt(uploaded, user, case_hint=None):
    """Add Notice upload: write the upload straight into staging, then queue processing."""
    ext = os.path.splitext(uploaded.name)[1].lower()
    if ext not in settings.CA_ALLOWED_UPLOAD_EXT:
        raise ex.Invalid(f"File type {ext or '(none)'} is not accepted.")
    if uploaded.size > settings.CA_MAX_UPLOAD_MB * 1024 * 1024:
        raise ex.Invalid(f"File is larger than {settings.CA_MAX_UPLOAD_MB} MB.")
    source = Source.manual()
    token = hashlib.sha256(f"{user.pk}|{timezone.now().isoformat()}|{uploaded.name}|{os.urandom(8).hex()}"
                           .encode()).hexdigest()[:24]
    rel = f"incoming/u_{token}/{safe_name(uploaded.name)}"
    target = _staging(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    h = hashlib.sha256()
    with open(target, "xb") as out:
        for chunk in uploaded.chunks():
            h.update(chunk)
            out.write(chunk)
    digest = h.hexdigest()
    if _sha256(target) != digest:
        raise ex.Invalid("The upload failed verification. Please try again.")
    r = Receipt.objects.create(source=source, external_ref=f"upload:{token}", original_name=uploaded.name[:255],
                               size_bytes=uploaded.size, sha256=digest, staging_path=rel, stage=Receipt.COPIED,
                               uploaded_by=user, case_hint=case_hint)
    enqueue_receipt(r)
    return r


# ------------------------------------------------------------------ processing

@handler(JOB_KIND)
def process_receipt(receipt_id):
    r = Receipt.objects.select_related("source").get(pk=receipt_id)
    for _ in range(8):  # each step moves the stage forward; stop at a final stage
        step = STEPS.get(r.stage)
        if step is None:
            return r.stage
        step(r)
    return r.stage


def _set(r, **kw):
    for k, v in kw.items():
        setattr(r, k, v)
    r.save(update_fields=list(kw))


def _copy(r):
    """Copy-and-verify from the Incoming folder into staging. The source is opened read-only."""
    src = r.source_path
    if gate.zone_for_path(src):
        _set(r, gate_result=Receipt.NO_READ_ZONE, stage=Receipt.STOPPED, note="In a No-Read Zone; not opened.")
        return
    if not os.path.isfile(src):
        raise FileNotFoundError("The file is no longer in the Incoming folder")
    rel = f"incoming/r{r.pk}/{safe_name(r.original_name)}"
    target = _staging(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists():  # an interrupted earlier attempt; start that copy again
        target.unlink()
    h = hashlib.sha256()
    with open(src, "rb") as fin, open(target, "xb") as fout:
        for chunk in iter(lambda: fin.read(1 << 20), b""):
            h.update(chunk)
            fout.write(chunk)
    digest = h.hexdigest()
    if _sha256(target) != digest:
        target.unlink()
        raise IOError("Staging copy failed verification")
    _set(r, sha256=digest, staging_path=rel, size_bytes=target.stat().st_size, stage=Receipt.COPIED)


def _validate(r):
    path = _staging(r.staging_path)
    try:
        ext = ex.check_type(path, r.original_name)
    except ex.Invalid as e:
        _set(r, stage=Receipt.INVALID, note=str(e)[:300])
        return
    if ext == ".zip":
        try:
            entries = ex.inspect_zip(path)
        except (ex.Invalid, OSError, ValueError) as e:
            _set(r, stage=Receipt.INVALID, note=str(e)[:300] or "Damaged ZIP file.")
            return
        names = ", ".join(e["name"] for e in entries[:10])
        _set(r, stage=Receipt.ZIP, note=(f"ZIP with {len(entries)} file(s), not opened: {names}")[:300])
        return
    _set(r, stage=Receipt.VALIDATED)


def _dedupe_and_extract(r):
    existing = Document.objects.filter(sha256=r.sha256).first()
    if existing and existing.receipts.exclude(pk=r.pk).exists():
        first = existing.receipts.exclude(pk=r.pk).order_by("received_at").first()
        _set(r, document=existing, stage=Receipt.DUPLICATE, gate_result=first.gate_result,
             note=f"Identical to a file received on {timezone.localtime(first.received_at):%d-%m-%Y %H:%M}.")
        return
    ext = os.path.splitext(r.original_name)[1].lower()
    doc = existing or _make_document(r, ext)
    if r.document_id != doc.pk:
        _set(r, document=doc)
    _extract(r, doc, ext, password=None)


def _make_document(r, ext):
    rel = f"doc_{r.sha256[:16]}/original{ext}"
    target = _staging(rel)
    target.parent.mkdir(parents=True, exist_ok=True)
    if not target.exists():
        shutil.copyfile(_staging(r.staging_path), target)
    if _sha256(target) != r.sha256:
        target.unlink()
        raise IOError("Document copy failed verification")
    try:
        with transaction.atomic():
            return Document.objects.create(sha256=r.sha256, original_name=r.original_name[:255], ext=ext,
                                           size_bytes=r.size_bytes, staging_path=rel)
    except IntegrityError:
        return Document.objects.get(sha256=r.sha256)


def _extract(r, doc, ext, password):
    """Extract, classify and propose. Password (if any) is used in memory only, never stored."""
    pdir = preview_dir(doc)
    try:
        res = ex.extract(str(_staging(doc.staging_path)), ext, str(pdir), password=password)
    except ex.NeedsPassword:
        doc.is_encrypted = True
        doc.save(update_fields=["is_encrypted"])
        _ensure_proposal(doc, r, {}, "UNCERTAIN", ["This PDF is password protected. Enter the password to read it "
                                                  "(the password is not stored)."], ext)
        _set(r, stage=Receipt.NEEDS_PASSWORD)
        return
    except ex.Invalid as e:
        _set(r, stage=Receipt.INVALID, note=str(e)[:300])
        return
    pages = res["pages"]
    verdict = rules.classify(pages) if res["method"] != "NONE" else "UNCERTAIN"
    force = r.note.startswith("Sent for processing by")
    if verdict == "NOT_A_NOTICE" and not force:
        purge_content(doc)
        _set(r, gate_result=Receipt.NOT_A_NOTICE, stage=Receipt.STOPPED,
             note="Does not look like a notice (seized material, statement or working paper). Text not kept.")
        return
    DocumentText.objects.update_or_create(document=doc, defaults=dict(
        content="\n\f\n".join(pages), method=res["method"], pages=pages, unreadable_pages=res["unreadable"]))
    doc.page_count, doc.is_scanned, doc.preview_pages = res["page_count"], res["scanned"], res["previews"]
    doc.save(update_fields=["page_count", "is_scanned", "preview_pages"])
    warnings = []
    if res["ocr_missing"]:
        warnings.append("OCR (Tesseract) is not installed, so scanned pages could not be read.")
    if res["unreadable"]:
        warnings.append("Pages not read: " + ", ".join(str(p) for p in res["unreadable"][:20]) + ".")
    if res["method"] == "NONE":
        warnings.append("Word/Excel file: enter the notice details by hand.")
    if verdict == "UNCERTAIN" and res["method"] != "NONE":
        warnings.append("This may not be a notice. Check before approving.")
    fields = rules.extract_fields(pages)
    p = _ensure_proposal(doc, r, fields, "NOTICE" if verdict == "NOTICE" else "UNCERTAIN", warnings, ext)
    _set(r, stage=Receipt.PROPOSED)
    if p is not None and p.classification == "NOTICE" and p.status in Proposal.OPEN:
        from . import ai
        ai.maybe_enqueue(p)


def _ensure_proposal(doc, r, fields, classification, warnings, ext):
    sug = match.suggest(fields) if fields else dict(assessee=None, alternatives=[], proceeding=None, case=None,
                                                   related=[], folder="", warnings=[])
    case = sug["case"]
    if r.case_hint_id and not case:
        case = r.case_hint
    assessee = sug["assessee"] or (case.assessee if case else None)
    mm = r.mail_message
    extra_w = []
    if mm is not None:
        if assessee is None and mm.sender:
            from apps.masters.models import AssesseeEmail
            hits = list(AssesseeEmail.objects.filter(email__iexact=mm.sender, assessee__is_active=True)
                        .select_related("assessee")[:2])
            if len(hits) == 1:
                assessee = hits[0].assessee
                extra_w.append(f"Matched by the sender's email only ({mm.sender}). Check the PAN.")
        if mm.sender_verified is False:
            extra_w.append(f"Sender not verified: the mail from {mm.sender} failed DKIM/DMARC checks.")
    section = (fields.get("section") or {}).get("value")
    other = (fields.get("other_pans") or {}).get("value")
    w = list(warnings) + sug["warnings"] + extra_w
    if other:
        w.append("Other PANs also appear in this notice: " + ", ".join(other[:5]) + ".")
    if any("Same DIN" in x["why"] for x in sug["related"]):
        w.append("A notice with the same DIN is already on record.")
    values = dict(category=rules.category_for(section), classification=classification, rule_extraction=fields,
                  suggested_assessee=assessee, alternatives=sug["alternatives"], suggested_case=case,
                  suggested_proceeding=sug["proceeding"] or (case.proceeding_type if case else None),
                  suggested_folder=sug["folder"], related_notices=sug["related"], warnings=w,
                  status=Proposal.PENDING if assessee else Proposal.UNCLASSIFIED)
    p = Proposal.objects.filter(document=doc).first()
    if p is None:
        try:
            with transaction.atomic():
                return Proposal.objects.create(document=doc, **values)
        except IntegrityError:
            p = Proposal.objects.get(document=doc)
    if p.status in Proposal.OPEN:  # refresh machine suggestions; human values are untouched
        for k, v in values.items():
            setattr(p, k, v)
        p.save()
    return p


def purge_content(doc):
    """Delete extracted text and previews of a file that is not a notice."""
    DocumentText.objects.filter(document=doc).delete()
    shutil.rmtree(preview_dir(doc), ignore_errors=True)
    if doc.preview_pages or doc.page_count:
        doc.preview_pages, doc.page_count = 0, None
        doc.save(update_fields=["preview_pages", "page_count"])


def retry_with_password(proposal, password):
    """Called from the Verification Inbox. Returns True if the password opened the file."""
    doc = proposal.document
    r = doc.receipts.order_by("received_at").first()
    try:
        ex.open_pdf(str(_staging(doc.staging_path)), password).close()
    except ex.NeedsPassword:
        return False
    _extract(r, doc, doc.ext, password=password)
    return True


def send_for_processing(receipt, user):
    """A verifier says a stopped file IS a notice: read it after all."""
    _set(receipt, note=f"Sent for processing by {user.get_username()}"[:300], gate_result=Receipt.PASSED,
         stage=Receipt.VALIDATED)
    doc = Document.objects.filter(sha256=receipt.sha256).first()
    if doc:
        _set(receipt, document=doc)
        _extract(receipt, doc, doc.ext, password=None)
    else:
        enqueue_receipt(receipt)


STEPS = {
    Receipt.RECEIVED: _copy,
    Receipt.COPIED: _validate,
    Receipt.VALIDATED: _dedupe_and_extract,
}


# ------------------------------------------------------------------ housekeeping

def poll_all():
    n = 0
    for s in Source.objects.filter(kind=Source.FOLDER, enabled=True):
        n += poll_folder(s)
    return n


def clean_staging():
    """Remove staged copies of arrivals older than the retention period, once filed or closed.
    Only our own staging copies are removed, never anything in the Incoming folder or the vault."""
    cutoff = timezone.now() - timezone.timedelta(days=settings.CA_STAGING_RETENTION_DAYS)
    removed = 0
    for r in Receipt.objects.filter(received_at__lt=cutoff).exclude(staging_path=""):
        doc = r.document
        if doc and hasattr(doc, "proposal") and doc.proposal.status in Proposal.OPEN:
            continue
        shutil.rmtree(_staging(r.staging_path).parent, ignore_errors=True)
        _set(r, staging_path="")
        removed += 1
    return removed


def zone_kinds():
    return NoReadZone.FOLDER, NoReadZone.GMAIL_LABEL
