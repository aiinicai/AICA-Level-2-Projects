"""Phase 2: folder intake, extraction, verification inbox and vault. Synthetic documents only."""
import builtins
import hashlib
import io
import os
import shutil

import pymupdf
import pytest
from django.utils import timezone

from apps.audit.models import AuditLog
from apps.cases.models import Notice, NoticeLink
from apps.core import jobs
from apps.core.middleware import acting_as
from apps.core.models import Job
from apps.intake import extract as ex
from apps.intake import pipeline, services
from apps.intake.models import NoReadZone, PendingFile, Proposal, Receipt, Source
from apps.vault.models import Document, DocumentText, DocumentVersion
from apps.vault.services import file_document, vault_abs

NOTICE = """Government of India
Income Tax Department
Office of the Income Tax Officer, Ward 1(1), Synthetic City
DIN: ITBA/AST/F/148/2026-27/{din}(1)
Dated: 05-12-2026
To,
{name}
PAN: {pan}
Assessment Year: 2023-24
Notice under section 148 of the Income-tax Act, 1961
You are required to furnish a return of income on or before 20-12-2026.
{extra}
"""
PANCHNAMA = """Panchnama
Inventory of seized material found at the premises
Annexure A - loose papers
Statement recorded on oath of the person present
"""


def pdf_bytes(text, password=None, scanned=False):
    doc = pymupdf.open()
    page = doc.new_page()
    page.insert_text((50, 60), text, fontsize=11)
    if scanned:
        pix = page.get_pixmap(dpi=200)
        doc2 = pymupdf.open()
        p2 = doc2.new_page()
        p2.insert_image(p2.rect, stream=pix.tobytes("png"))
        doc = doc2
    buf = io.BytesIO()
    if password:
        doc.save(buf, encryption=pymupdf.PDF_ENCRYPT_AES_256, user_pw=password, owner_pw=password + "-owner")
    else:
        doc.save(buf)
    return buf.getvalue()


def notice_pdf(din="1000000001", pan="AAAPA1234A", name="Synthetic Person", extra="", **kw):
    return pdf_bytes(NOTICE.format(din=din, pan=pan, name=name, extra=extra), **kw)


@pytest.fixture
def roots(settings, tmp_path):
    settings.CA_VAULT_ROOT = tmp_path / "vault"
    settings.CA_STAGING_ROOT = tmp_path / "staging"
    incoming = tmp_path / "incoming"
    incoming.mkdir()
    return dict(incoming=incoming, vault=tmp_path / "vault", staging=tmp_path / "staging", tmp=tmp_path)


@pytest.fixture
def intake(base, roots, people):
    base["pt"].section_hints = "148, 148A"
    base["pt"].save()
    src = Source.objects.create(kind=Source.FOLDER, name="Incoming", folder_path=str(roots["incoming"]))
    return dict(src=src, **roots)


def drop(folder, name, data):
    path = folder / name
    path.write_bytes(data)
    return path


def poll_twice_and_run(src):
    pipeline.poll_folder(src)
    pipeline.poll_folder(src)
    jobs.run_pending()


def sha(path):
    return hashlib.sha256(open(path, "rb").read()).hexdigest()


# ---------------------------------------------------------------- folder intake

def test_settle_check_then_proposal_and_source_untouched(intake, case_factory):
    case = case_factory()
    path = drop(intake["incoming"], "notice.pdf", notice_pdf())
    before = (sha(path), os.stat(path).st_mtime_ns)
    pipeline.poll_folder(intake["src"])
    assert Receipt.objects.count() == 0 and PendingFile.objects.count() == 1   # not settled yet
    pipeline.poll_folder(intake["src"])
    assert Receipt.objects.count() == 1
    jobs.run_pending()
    r = Receipt.objects.get()
    assert r.stage == Receipt.PROPOSED and r.gate_result == Receipt.PASSED
    p = Proposal.objects.get()
    assert p.status == Proposal.PENDING
    assert p.suggested_assessee.pan == "AAAPA1234A" and p.suggested_case == case
    assert p.value("section") == "148" and p.value("assessment_year") == "2023-24"
    assert p.value("stated_deadline") == "2026-12-20" and p.value("notice_date") == "2026-12-05"
    assert p.rule_extraction["pan"]["page"] == 1
    assert (sha(path), os.stat(path).st_mtime_ns) == before                     # original never modified
    pipeline.poll_folder(intake["src"])
    assert Receipt.objects.count() == 1                                          # no second arrival


def test_temp_files_ignored(intake):
    drop(intake["incoming"], "~$draft.pdf", notice_pdf())
    drop(intake["incoming"], "download.pdf.crdownload", notice_pdf())
    poll_twice_and_run(intake["src"])
    assert Receipt.objects.count() == 0


def test_identical_notice_is_duplicate(intake):
    data = notice_pdf()
    drop(intake["incoming"], "a.pdf", data)
    poll_twice_and_run(intake["src"])
    drop(intake["incoming"], "copy of a.pdf", data)
    poll_twice_and_run(intake["src"])
    assert Receipt.objects.count() == 2
    assert Document.objects.count() == 1 and Proposal.objects.count() == 1
    assert Receipt.objects.filter(stage=Receipt.DUPLICATE).count() == 1


def approve_data(p, case=None, **kw):
    data = dict(pan=p.suggested_assessee.pan if p.suggested_assessee else "AAAPA1234A", case=case.pk if case else None,
                proceeding_type=None, assessment_year="", tax_year="", block_period="", search_date=None,
                accountable_partner=None, act="IT1961", section=p.value("section") or "", din=p.value("din") or "",
                notice_date=None, service_date=None, receipt_date=None, stated_deadline=None, hearing_at=None,
                authority=None, demand_amount=None, penalty_amount=None, description="", earlier_notice=None,
                relation="", category="Notices", document_type=None, create_tasks=True)
    data.update(kw)
    return data


def test_revised_notice_is_new_notice_linked_to_earlier(intake, case_factory, people, base):
    case = case_factory()
    drop(intake["incoming"], "first.pdf", notice_pdf(din="1000000001"))
    poll_twice_and_run(intake["src"])
    p1 = Proposal.objects.get()
    n1, tasks = services.approve(people["p1"], p1, approve_data(p1, case), base["a1"])
    assert tasks and n1.document and n1.section == base["sec"]
    drop(intake["incoming"], "revised.pdf", notice_pdf(din="1000000002", extra="This revises the earlier notice."))
    poll_twice_and_run(intake["src"])
    p2 = Proposal.objects.exclude(pk=p1.pk).get()
    assert any(r["id"] == n1.pk for r in p2.related_notices)
    n2, _ = services.approve(people["p1"], p2, approve_data(p2, case, earlier_notice=n1.pk, relation="REVISES"),
                             base["a1"])
    assert n2.pk != n1.pk and Notice.objects.count() == 2
    assert NoticeLink.objects.filter(from_notice=n2, to_notice=n1, relation="REVISES").exists()
    assert DocumentVersion.objects.count() == 2


def test_same_din_again_warns(intake, case_factory, people, base):
    case = case_factory()
    drop(intake["incoming"], "first.pdf", notice_pdf(din="1000000009"))
    poll_twice_and_run(intake["src"])
    p1 = Proposal.objects.get()
    services.approve(people["p1"], p1, approve_data(p1, case), base["a1"])
    drop(intake["incoming"], "again.pdf", notice_pdf(din="1000000009", extra="Reminder."))
    poll_twice_and_run(intake["src"])
    p2 = Proposal.objects.exclude(pk=p1.pk).get()
    assert any("same DIN" in w for w in p2.warnings)


# ---------------------------------------------------------------- awkward files

def test_password_protected_pdf(intake, case_factory):
    case_factory()
    drop(intake["incoming"], "locked.pdf", notice_pdf(password="Secret123"))
    poll_twice_and_run(intake["src"])
    r = Receipt.objects.get()
    assert r.stage == Receipt.NEEDS_PASSWORD
    p = Proposal.objects.get()
    assert p.document.is_encrypted and any("password" in w for w in p.warnings)
    assert not DocumentText.objects.exists()
    assert pipeline.retry_with_password(p, "wrong") is False
    assert pipeline.retry_with_password(p, "Secret123") is True
    p.refresh_from_db()
    assert p.value("pan") == "AAAPA1234A" and p.suggested_assessee is not None
    # the password is not stored anywhere
    for blob in [str(p.rule_extraction), str(p.warnings), str(list(Job.objects.values_list("payload", flat=True))),
                 str(list(Receipt.objects.values_list("note", flat=True)))]:
        assert "Secret123" not in blob


@pytest.mark.skipif(not ex.ocr_available(), reason="Tesseract not installed")
def test_scanned_pdf_is_ocrd(intake, case_factory):
    case_factory()
    drop(intake["incoming"], "scan.pdf", notice_pdf(scanned=True))
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    assert p.document.is_scanned
    assert p.document.text.method == "OCR"
    assert p.value("pan") == "AAAPA1234A"


def test_unknown_pan_goes_to_unclassified(intake):
    drop(intake["incoming"], "x.pdf", notice_pdf(pan="ZZZPZ9999Z", name="Nobody Known"))
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    assert p.status == Proposal.UNCLASSIFIED and p.suggested_assessee is None
    assert any("not in the assessee master" in w for w in p.warnings)
    from apps.masters.models import Assessee
    assert not Assessee.objects.filter(pan="ZZZPZ9999Z").exists()    # never auto-created


def test_pan_name_mismatch_warns(intake):
    drop(intake["incoming"], "x.pdf", notice_pdf(pan="BBBFB1234B", name="Completely Different Name"))
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    assert p.suggested_assessee.pan == "BBBFB1234B"
    assert any("Check the PAN" in w for w in p.warnings)


def test_not_a_notice_is_stopped_and_text_not_kept(intake):
    drop(intake["incoming"], "panchnama.pdf", pdf_bytes(PANCHNAMA))
    poll_twice_and_run(intake["src"])
    r = Receipt.objects.get()
    assert r.stage == Receipt.STOPPED and r.gate_result == Receipt.NOT_A_NOTICE
    assert not DocumentText.objects.exists() and not Proposal.objects.exists()
    assert not pipeline.preview_dir(r.document).exists()


def test_invalid_file_type_content(intake):
    drop(intake["incoming"], "fake.pdf", b"this is not a pdf")
    drop(intake["incoming"], "script.exe", b"MZ....")
    poll_twice_and_run(intake["src"])
    stages = sorted(Receipt.objects.values_list("stage", flat=True))
    assert stages == [Receipt.INVALID, Receipt.INVALID]


def test_zip_is_listed_not_extracted(intake):
    import zipfile
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("inner.pdf", notice_pdf())
    drop(intake["incoming"], "bundle.zip", buf.getvalue())
    poll_twice_and_run(intake["src"])
    r = Receipt.objects.get()
    assert r.stage == Receipt.ZIP and "inner.pdf" in r.note
    assert not Document.objects.exists()


# ---------------------------------------------------------------- No-Read Zones

def test_no_read_zone_file_never_opened(intake, monkeypatch):
    zone_dir = intake["tmp"] / "seized"
    zone_dir.mkdir()
    secret = drop(zone_dir, "panchnama.pdf", pdf_bytes(PANCHNAMA))
    NoReadZone.objects.create(value=str(zone_dir))
    opened = []
    real_open = builtins.open

    def spy(file, *a, **kw):
        opened.append(os.path.realpath(str(file)) if isinstance(file, (str, os.PathLike)) else file)
        return real_open(file, *a, **kw)

    monkeypatch.setattr(builtins, "open", spy)
    monkeypatch.setattr(ex, "extract", lambda *a, **k: pytest.fail("extract called on a No-Read Zone file"))
    st = os.stat(secret)
    pipeline._consider(intake["src"], str(secret), "panchnama.pdf", "panchnama.pdf")
    r = Receipt.objects.get()
    assert r.gate_result == Receipt.NO_READ_ZONE and r.stage == Receipt.STOPPED and r.sha256 == ""
    jobs.run_pending()
    assert os.path.realpath(str(secret)) not in opened
    assert os.stat(secret).st_mtime_ns == st.st_mtime_ns


def test_incoming_folder_cannot_contain_or_be_in_zone(intake):
    sub = intake["incoming"] / "seized"
    sub.mkdir()
    drop(sub, "s.pdf", pdf_bytes(PANCHNAMA))
    NoReadZone.objects.create(value=str(sub))
    src = intake["src"]
    src.recursive = True
    src.save()
    poll_twice_and_run(src)
    src.refresh_from_db()
    assert "No-Read Zone" in src.last_error and Receipt.objects.count() == 0
    from apps.intake.gate import validate_zone
    assert validate_zone(str(intake["tmp"]))   # a zone around the Incoming folder is refused


# ---------------------------------------------------------------- interruptions

def test_interrupted_processing_resumes_without_duplicates(intake, monkeypatch):
    drop(intake["incoming"], "n.pdf", notice_pdf())
    pipeline.poll_folder(intake["src"])
    pipeline.poll_folder(intake["src"])
    real = ex.extract
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("power cut")
        return real(*a, **k)

    monkeypatch.setattr(ex, "extract", flaky)
    jobs.run_pending()
    job = Job.objects.get()
    assert job.status == Job.QUEUED and job.attempts == 1 and "power cut" in job.last_error
    Job.objects.update(next_run_at=timezone.now())
    jobs.run_pending()
    assert Job.objects.get().status == Job.DONE
    assert Document.objects.count() == 1 and Proposal.objects.count() == 1
    assert Receipt.objects.get().stage == Receipt.PROPOSED


def test_stale_running_job_is_requeued(intake):
    drop(intake["incoming"], "n.pdf", notice_pdf())
    pipeline.poll_folder(intake["src"])
    pipeline.poll_folder(intake["src"])
    job = jobs.claim()   # the worker died right after claiming
    Job.objects.filter(pk=job.pk).update(heartbeat_at=timezone.now() - timezone.timedelta(hours=1))
    assert jobs.requeue_stale() == 1
    jobs.run_pending()
    assert Proposal.objects.count() == 1


# ---------------------------------------------------------------- vault

def test_vault_never_overwrites(intake, case_factory, people):
    case = case_factory()
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    doc = Document.objects.get()
    with acting_as(people["p1"]):
        v1 = file_document(doc, case, "Notices", "notice.pdf", people["p1"])
        v2 = file_document(doc, case, "Notices", "notice.pdf", people["p1"])
    assert v1.file_name == "notice.pdf" and v2.file_name == "notice_v2.pdf"
    assert sha(vault_abs(v1)) == doc.sha256 == sha(vault_abs(v2))
    assert v1.folder.rel_path.startswith("Group One/Synthetic Person AAAPA1234A/AY 2023-24/REASSESS/Notices")


def test_logs_never_contain_document_text(intake, case_factory, caplog, monkeypatch):
    case_factory()
    caplog.set_level("DEBUG")
    drop(intake["incoming"], "n.pdf", notice_pdf(extra="Unique-Secret-Phrase-XYZ"))
    real = ex.extract
    calls = {"n": 0}

    def flaky(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("boom")
        return real(*a, **k)

    monkeypatch.setattr(ex, "extract", flaky)
    poll_twice_and_run(intake["src"])
    Job.objects.update(next_run_at=timezone.now())
    jobs.run_pending()
    assert "Unique-Secret-Phrase-XYZ" not in caplog.text and "AAAPA1234A" not in caplog.text


# ---------------------------------------------------------------- screens and permissions

def test_verify_and_approve_through_the_screen(intake, case_factory, people, login, base):
    case = case_factory()
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    c = login(people["p1"])
    assert c.get("/intake/").status_code == 200
    page = c.get(f"/intake/item/{p.pk}/")
    assert page.status_code == 200 and b"AAAPA1234A" in page.content
    assert c.get(f"/intake/item/{p.pk}/page/1.png").status_code == 200
    resp = c.post(f"/intake/item/{p.pk}/", {
        "pan": "AAAPA1234A", "case": case.pk, "act": "IT1961", "section": "148", "din": p.value("din"),
        "notice_date": "2026-12-05", "stated_deadline": "2026-12-20", "category": "Notices", "create_tasks": "on"})
    assert resp.status_code == 302, resp.content[:2000]
    p.refresh_from_db()
    assert p.status == Proposal.APPROVED and p.notice.document is not None
    assert p.notice.source == Notice.FOLDER
    assert p.human_values["section"] == "148"
    assert AuditLog.objects.filter(action="NOTICE_APPROVED").exists()
    v = p.notice.document
    assert c.get(f"/vault/file/{v.pk}/").status_code == 200
    assert c.get("/vault/?q=AAAPA1234A").content.count(v.file_name.encode()) >= 1
    assert c.get("/vault/?text=furnish").status_code == 200
    # cannot be approved twice
    resp = c.post(f"/intake/item/{p.pk}/", {"pan": "AAAPA1234A", "case": case.pk, "act": "IT1961",
                                            "category": "Notices"})
    assert Notice.objects.count() == 1


def test_new_case_on_approval_and_corrections_kept(intake, people, base):
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    assert p.suggested_case is None
    data = approve_data(p, None, proceeding_type=base["pt"], assessment_year="2023-24",
                        accountable_partner=people["p1"], section="148", din="CORRECTED-DIN-1")
    n, _ = services.approve(people["p1"], p, data, base["a1"])
    assert n.case.case_code.startswith("148IT ") and n.din == "CORRECTED-DIN-1"
    p.refresh_from_db()
    assert "din" in services.corrections(p)
    assert p.rule_extraction["din"]["value"] != "CORRECTED-DIN-1"    # machine output kept as it was


def test_reject_and_reclassify(intake, people):
    drop(intake["incoming"], "a.pdf", notice_pdf(din="1000000011"))
    drop(intake["incoming"], "b.pdf", notice_pdf(din="1000000012"))
    poll_twice_and_run(intake["src"])
    a, b = Proposal.objects.order_by("pk")
    with pytest.raises(Exception):
        services.reject(people["p1"], a, "")
    services.reject(people["p1"], a, "Wrong client")
    services.reclassify(people["p1"], b, "It is a working paper")
    assert not DocumentText.objects.filter(document=b.document).exists()
    a.refresh_from_db()
    assert a.status == Proposal.REJECTED


def test_defer_hides_until_date(intake, people, login):
    drop(intake["incoming"], "a.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    services.defer(people["p1"], p, timezone.localdate() + timezone.timedelta(days=3), "Waiting for client")
    c = login(people["p1"])
    assert p.document.original_name.encode() not in c.get("/intake/?tab=pending").content
    assert p.document.original_name.encode() in c.get("/intake/?tab=deferred").content


def test_junior_cannot_verify_but_can_upload(intake, people, login, case_factory):
    case = case_factory()
    c = login(people["j1"])
    assert c.get("/intake/").status_code == 403
    from django.core.files.uploadedfile import SimpleUploadedFile
    f = SimpleUploadedFile("upload.pdf", notice_pdf(), content_type="application/pdf")
    resp = c.post("/intake/add/", {"file": f, "case": case.pk})
    assert resp.status_code == 302
    r = Receipt.objects.get()
    assert r.source.kind == Source.MANUAL and r.uploaded_by == people["j1"]
    jobs.run_pending()
    assert Proposal.objects.get().suggested_case == case


def test_vault_file_hidden_from_users_who_cannot_see_case(intake, case_factory, people, login, base):
    case = case_factory(assessee=base["a2"], partner=people["p2"], restricted=True)
    drop(intake["incoming"], "n.pdf", notice_pdf(pan="BBBFB1234B", name="Synthetic Firm"))
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    n, _ = services.approve(people["p2"], p, approve_data(p, case), base["a2"])
    c = login(people["p1"])
    assert c.get(f"/vault/file/{n.document.pk}/").status_code == 404
    assert c.get(f"/intake/item/{p.pk}/").status_code == 403


def test_admin_settings_validate_folders(intake, people, login):
    c = login(people["p1"])
    new_dir = intake["tmp"] / "new incoming"
    resp = c.post("/intake/settings/folder/new/", {"s-name": "Office", "s-folder_path": str(new_dir),
                                                  "s-enabled": "on", "s-create_folder": "on"})
    assert resp.status_code == 302 and new_dir.is_dir()
    resp = c.post("/intake/settings/zone/new/", {"z-kind": "FOLDER", "z-value": str(intake["tmp"])})
    assert resp.status_code == 200 and NoReadZone.objects.count() == 0     # would swallow an Incoming folder
    assert login(people["s1"]).get("/intake/settings/").status_code == 403


def test_worker_once(intake, case_factory):
    from django.core.management import call_command
    case_factory()
    drop(intake["incoming"], "n.pdf", notice_pdf())
    call_command("run_worker", "--once")
    call_command("run_worker", "--once")
    assert Proposal.objects.count() == 1
    from apps.core.models import WorkerHeartbeat
    assert WorkerHeartbeat.objects.filter(name="worker").exists()


def test_staging_cleanup_keeps_open_items(intake, settings):
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    Receipt.objects.update(received_at=timezone.now() - timezone.timedelta(days=90))
    assert pipeline.clean_staging() == 0        # still waiting for a verifier
    Proposal.objects.update(status=Proposal.REJECTED)
    assert pipeline.clean_staging() == 1
    shutil.rmtree(intake["staging"], ignore_errors=True)


def test_admin_pages_render(intake, people, login):
    c = login(people["p1"])
    NoReadZone.objects.create(value=str(intake["tmp"] / "elsewhere"))
    for url in ["/intake/settings/", "/intake/status/", "/intake/add/", "/intake/?tab=not_processed",
                "/intake/?tab=unclassified", "/intake/?tab=done", "/vault/", "/vault/browse/", "/"]:
        assert c.get(url).status_code == 200, url
    assert c.post("/intake/status/", {"action": "poll"}).status_code == 302


def test_initial_setup_creates_folders_and_source(roots, people, login, settings):
    c = login(people["p1"])
    page = c.get("/")
    assert b"Initial setup is not finished" in page.content
    base = roots["tmp"] / "app"
    data = {"incoming_path": str(base / "Incoming Notices"), "vault_path": str(base / "var" / "vault"),
            "staging_path": str(base / "var" / "staging")}
    resp = c.post("/intake/setup/", data)
    assert resp.status_code == 302
    for p in data.values():
        assert os.path.isdir(p) and os.listdir(p) == []
    src = Source.objects.get(kind=Source.FOLDER)
    assert src.folder_path == data["incoming_path"]
    from apps.core import paths
    assert str(paths.vault_root()) == data["vault_path"] and str(paths.staging_root()) == data["staging_path"]
    assert b"Initial setup is not finished" not in c.get("/").content
    # nested folders are refused
    bad = dict(data, vault_path=str(base / "Incoming Notices" / "vault"))
    assert c.post("/intake/setup/", bad).status_code == 200
    assert login(people["s1"]).get("/intake/setup/").status_code == 403


def test_title_section_beats_sections_in_body():
    from apps.intake.rules import category_for, extract_fields
    text = ("This is to inform you that the assessment will be made in accordance with the provisions of "
            "section 144B and u/s 143(3).\nShow Cause Notice under section 148A(b) of the Income-tax Act, 1961\n"
            "Income has escaped assessment within the meaning of section 147.")
    f = extract_fields([text])
    assert f["section"]["value"] == "148A(b)" and category_for(f["section"]["value"]) == "REASSESSMENT"
    assert category_for("144B") == "OTHER"


def test_setup_allows_moving_incoming_and_copied_vault(intake, case_factory, people, login):
    case = case_factory()
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    services.approve(people["p1"], p, approve_data(p, case), p.suggested_assessee)
    c = login(people["p1"])
    other = intake["tmp"] / "office2"
    data = {"incoming_path": str(other / "Incoming"), "vault_path": str(intake["vault"]),
            "staging_path": str(intake["staging"])}
    assert c.post("/intake/setup/", data).status_code == 302          # Incoming moves freely
    assert Source.objects.get(kind=Source.FOLDER).folder_path == data["incoming_path"]
    moved = dict(data, vault_path=str(other / "vault"))
    assert c.post("/intake/setup/", moved).status_code == 200         # vault not copied yet: refused
    shutil.copytree(intake["vault"], other / "vault")
    assert c.post("/intake/setup/", moved).status_code == 302         # copied: accepted
    from apps.core import paths
    assert str(paths.vault_root()) == moved["vault_path"]
    v = DocumentVersion.objects.get()
    assert sha(vault_abs(v)) == v.sha256_verified


def test_add_assessee_from_unmatched_notice(intake, people, login):
    drop(intake["incoming"], "x.pdf", notice_pdf(pan="ABCPD1234E", name="New Client Sharma"))
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    assert p.status == Proposal.UNCLASSIFIED
    c = login(people["p1"])
    page = c.get(f"/intake/item/{p.pk}/").content.decode()
    assert "+ Add as new assessee" in page
    from urllib.parse import unquote
    import re as _re
    url = unquote(_re.search(r'href="(/masters/assessee/new/\?[^"]+)"', page).group(1)).replace("&amp;", "&")
    form = c.get(url).content.decode()
    assert 'value="ABCPD1234E"' in form and "New Client Sharma" in form
    from apps.masters.models import Assessee
    assert not Assessee.objects.filter(pan="ABCPD1234E").exists()        # nothing created until saved
    resp = c.post(url, {"name": "New Client Sharma", "pan": "ABCPD1234E", "status": "INDIVIDUAL", "is_active": "on",
                        "next": f"/intake/item/{p.pk}/"})
    assert resp.status_code == 302 and f"/intake/item/{p.pk}/?assessee=" in resp["Location"]
    r2 = c.get(resp["Location"])
    assert r2.status_code == 302, (resp["Location"], r2.status_code)
    p.refresh_from_db()
    assert p.status == Proposal.PENDING and p.suggested_assessee.pan == "ABCPD1234E"
    assert not any("not in the assessee master" in w for w in p.warnings)
    assert login(people["j1"]).get(f"/masters/assessee/new/?pan=ABCPD1234E").status_code == 403


def test_task_created_even_without_template_and_allotment_window(intake, people, login, base):
    from apps.cases.models import Case
    from apps.masters.models import ProceedingType, TaskType
    from apps.tasks.models import Task
    with acting_as(people["p1"]):
        pt = ProceedingType.objects.create(code="RA-01", name="Proceedings under section 148A", case_prefix="RA01",
                                           period_kind="AY")
        tt = TaskType.objects.create(name="RA-01 Proceedings under section 148A", is_compliance=True)
        case = Case(assessee=base["a1"], proceeding_type=pt, assessment_year="2023-24",
                    accountable_partner=people["p1"])
        case.save()
    drop(intake["incoming"], "n.pdf", notice_pdf())
    poll_twice_and_run(intake["src"])
    p = Proposal.objects.get()
    c = login(people["p1"])
    resp = c.post(f"/intake/item/{p.pk}/", {"pan": "AAAPA1234A", "case": case.pk, "act": "IT1961", "section": "148",
                                            "notice_date": "2026-12-05", "stated_deadline": "2026-12-20",
                                            "category": "Notices", "create_tasks": "on"})
    assert resp.status_code == 302 and "/tasks/allot/notice/" in resp["Location"]
    t = Task.objects.get()
    assert t.task_type == tt and t.title == "Reply to notice u/s 148 dated 05-12-2026"
    assert t.executor is None                                   # never auto-assigned
    assert t.internal_deadline is not None and t.internal_deadline < timezone.datetime(2026, 12, 20).date()
    page = c.get(resp["Location"])
    assert page.status_code == 200 and b"Save allotment" in page.content
    r = c.post(resp["Location"], {f"t{t.pk}-executor": people["s1"].pk, f"t{t.pk}-junior": people["j1"].pk,
                                  f"t{t.pk}-internal_deadline": "2026-12-16", "next": "/intake/"})
    assert r.status_code == 302 and r["Location"] == "/intake/"
    t.refresh_from_db()
    assert t.executor == people["s1"] and t.junior == people["j1"] and str(t.internal_deadline) == "2026-12-16"
    assert login(people["j2"]).get(resp["Location"].split("?")[0]).status_code == 403
