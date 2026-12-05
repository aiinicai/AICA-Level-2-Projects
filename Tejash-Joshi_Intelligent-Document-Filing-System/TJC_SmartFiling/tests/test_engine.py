from pathlib import Path

from openpyxl import load_workbook

from conftest import ABC_GSTIN, PQR_GSTIN, XYZ_GSTIN, invoice_text, make_pdf, setup_clients
from core import errors as E
from core.processing_engine import MODE_AUTO, MODE_PREVIEW, Overrides, ProcessingEngine
from core.recovery_engine import RecoveryEngine


def _engine(env, **over):
    s = dict(env["settings"])
    s.update(over)
    return ProcessingEngine(env["db"], s)


def _snapshot(folder: Path):
    return sorted(str(p.relative_to(folder)) for p in folder.rglob("*") if p.is_file())


def test_preview_changes_nothing(env):
    setup_clients(env)
    make_pdf(env["dl"] / "123.pdf", invoice_text("PQR Mills Pvt Ltd", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    before = _snapshot(env["dl"]), _snapshot(env["clients"])
    summary, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    r = results[0]
    assert r.status == E.ST_PREVIEW, (r.error_code, r.error_desc, r.evidence)
    assert r.category == "purchase_invoice" and r.client_name == "ABC Limited"
    assert r.new_name == "Purchase_2026-12-05_PQR_Mills_Inv105.pdf"
    assert r.dest_dir.endswith(str(Path("ABC Limited") / "2026-27" / "December" / "Purchase"))
    assert (_snapshot(env["dl"]), _snapshot(env["clients"])) == before
    assert Path(summary.report_path).exists()


def test_auto_files_document_end_to_end(env):
    setup_clients(env)
    make_pdf(env["dl"] / "123.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    make_pdf(env["dl"] / "Download.pdf", invoice_text("XYZ Traders", XYZ_GSTIN, "PQR Mills", PQR_GSTIN, inv="77"))
    make_pdf(env["dl"] / "IMG001.pdf", "Holiday notes, nothing useful here at all.")
    (env["dl"] / "old.doc").write_bytes(b"\xd0\xcf\x11\xe0legacy")
    eng = _engine(env, auto_create_folders=True)
    summary, results, recon = eng.run_batch(MODE_AUTO)
    by = {r.original_name: r for r in results}
    assert by["123.pdf"].status == E.ST_MOVED
    dest = env["clients"] / "ABC Limited" / "2026-27" / "December" / "Purchase" / "Purchase_2026-12-05_PQR_Mills_Inv105.pdf"
    assert dest.exists() and not (env["dl"] / "123.pdf").exists()
    assert by["Download.pdf"].status == E.ST_MOVED and by["Download.pdf"].category == "sales_invoice"
    assert by["IMG001.pdf"].status == E.ST_REVIEW and by["IMG001.pdf"].error_code == "E002"
    assert by["old.doc"].status == E.ST_SKIPPED and by["old.doc"].error_code == "E011"
    # documents that need a person are put aside in MANUAL CHECK; an unknown type keeps its name
    parked = Path(by["IMG001.pdf"].current_path)
    assert parked.parent == env["dl"] / "MANUAL CHECK" and parked.exists() and not (env["dl"] / "IMG001.pdf").exists()
    assert parked.name == "IMG001.pdf"
    assert by["IMG001.pdf"].parked == "manual"
    assert (env["dl"] / "old.doc").exists()
    # every filed file was renamed first (journal: rename in the download folder, then the move)
    j = env["db"].query("SELECT src_path, dest_path FROM journal WHERE file_record_id=? ORDER BY id", (by["123.pdf"].record_id,))
    assert len(j) == 2 and Path(j[0]["dest_path"]).parent == env["dl"] and Path(j[0]["dest_path"]).name == dest.name
    # the open exceptions list finds the parked file at its new location
    assert any(x["current_path"] == str(parked) for x in eng.open_exceptions())
    # totals reconcile
    assert summary.total_files == 4 == summary.moved + summary.review + summary.skipped + summary.errors + summary.duplicates + summary.preview_ready
    wb = load_workbook(summary.report_path)
    assert wb.sheetnames == ["Processing Summary", "Detailed Movement Report", "Error and Exception Report",
                             "Client Index Reconciliation", "Client-wise Summary"]
    assert wb["Detailed Movement Report"].max_row == 5
    # undo whole batch
    res = RecoveryEngine(env["db"]).undo_batch(summary.batch_id)
    assert all(u.ok for u in res) and len(res) == 5      # 2 renames + 2 moves + 1 put aside
    assert (env["dl"] / "123.pdf").exists() and not dest.exists()
    assert (env["dl"] / "IMG001.pdf").exists()


def test_missing_folder_without_auto_create(env):
    setup_clients(env)
    make_pdf(env["dl"] / "a.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    s, results, _ = _engine(env, auto_create_folders=False).run_batch(MODE_AUTO)
    assert results[0].error_code == "E007"
    # not filed; put aside in MANUAL CHECK of the common download folder (never in a client folder) under its
    # ordinary name
    parked = Path(results[0].current_path)
    assert parked.parent == env["dl"] / "MANUAL CHECK" and parked.exists()
    assert parked.name == "Purchase_2026-12-05_PQR_Mills_Inv105.pdf"
    assert not (env["clients"] / "ABC Limited" / "MANUAL CHECK").exists()


def test_exact_duplicate(env):
    setup_clients(env)
    txt = invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN)
    make_pdf(env["dl"] / "a.pdf", txt)
    eng = _engine(env, auto_create_folders=True)
    eng.run_batch(MODE_AUTO)
    import shutil
    filed = next((env["clients"] / "ABC Limited").rglob("*.pdf"))
    shutil.copy2(filed, env["dl"] / "again.pdf")
    _, results, _ = eng.run_batch(MODE_AUTO)
    assert results[0].status == E.ST_DUPLICATE and (env["dl"] / "DUPLICATE" / "again.pdf").exists()
    # a later run does not pick up files already put aside
    _, results, _ = eng.run_batch(MODE_AUTO)
    assert results == []


def test_business_duplicate(env):
    setup_clients(env)
    eng = _engine(env, auto_create_folders=True)
    make_pdf(env["dl"] / "a.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    eng.run_batch(MODE_AUTO)
    make_pdf(env["dl"] / "b.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN) + "\nScanned copy")
    _, results, _ = eng.run_batch(MODE_AUTO)
    assert results[0].status == E.ST_DUPLICATE and "Possible duplicate" in results[0].error_desc


def test_missing_date_goes_to_review(env):
    setup_clients(env)
    make_pdf(env["dl"] / "nodate.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, dt=""))
    _, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    assert results[0].error_code == "E003"


def test_unknown_and_unverified_clients(env):
    setup_clients(env, verified=False)
    make_pdf(env["dl"] / "x.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    make_pdf(env["dl"] / "y.pdf", invoice_text("PQR Mills", PQR_GSTIN, "Stranger Co", "24AAACS9999A1Z1"))
    _, results, _ = _engine(env, require_verified_clients_for_auto=True).run_batch(MODE_PREVIEW)
    by = {r.original_name: r for r in results}
    assert by["x.pdf"].error_code == "E017"
    assert by["y.pdf"].error_code == "E001"


def test_password_protected_pdf(env):
    setup_clients(env)
    p = make_pdf(env["dl"] / "locked.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN), password="s3cret")
    eng = _engine(env)
    _, results, _ = eng.run_batch(MODE_PREVIEW)
    assert results[0].error_code == "E005"
    eng.passwords[str(p)] = "s3cret"
    _, results, _ = eng.run_batch(MODE_PREVIEW)
    assert results[0].status == E.ST_PREVIEW
    # the password must not appear in the database
    dump = "\n".join(str(tuple(r)) for r in env["db"].query("SELECT * FROM file_records"))
    assert "s3cret" not in dump


def test_multi_invoice_pdf_flagged(env):
    setup_clients(env)
    make_pdf(env["dl"] / "multi.pdf", "", pages=[
        invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, inv="101"),
        invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, inv="102")])
    _, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    assert results[0].error_code == "E015"


def test_bank_statement_by_account(env):
    setup_clients(env)
    make_pdf(env["dl"] / "stmt.pdf", "HDFC BANK\nStatement of Account\nRajesh Shah\nAccount No: 50100123454589\n"
             "Period: 01/12/2026 to 31/12/2026\nDate Narration Chq Withdrawal Deposit Closing Balance\nOpening Balance 1,000.00")
    _, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    r = results[0]
    assert r.status == E.ST_PREVIEW, (r.error_code, r.error_desc)
    assert r.new_name == "HDFC_4589_2026-12.pdf"
    assert r.dest_dir.endswith(str(Path("Rajesh Shah") / "2026-27" / "December" / "Bank"))
    assert "50100123454589" not in r.new_name


def test_different_financial_years(env):
    setup_clients(env)
    make_pdf(env["dl"] / "mar.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, inv="1", dt="31/03/2026"))
    make_pdf(env["dl"] / "apr.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, inv="2", dt="01/04/2026"))
    _, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    by = {r.original_name: r for r in results}
    assert by["mar.pdf"].fy == "2025-26" and by["apr.pdf"].fy == "2026-27"


def test_exception_centre_manual_correction(env):
    m, ids = setup_clients(env)
    p = make_pdf(env["dl"] / "odd.pdf", "Some letter from the landlord about rent\nDated 02/12/2026")
    eng = _engine(env)
    _, results, _ = eng.run_batch(MODE_PREVIEW)
    assert results[0].status == E.ST_REVIEW
    assert any(r["original_name"] == "odd.pdf" for r in eng.open_exceptions())
    # type is not recognised: the user only chooses client, folder and filename - never the document type
    r = eng.reprocess(p, Overrides(client_id=ids["Nem Fashion LLP"]))
    assert r.error_code == "E002"
    dest = env["clients"] / "Nem Fashion LLP" / "Letters"
    r = eng.reprocess(p, Overrides(client_id=ids["Nem Fashion LLP"], dest_dir=str(dest), filename="Landlord letter"))
    assert r.status == E.ST_MOVED, (r.error_code, r.error_desc)
    assert (dest / "Landlord letter.pdf").exists()


def test_exception_centre_client_choice_decides_purchase_or_sales(env):
    m, ids = setup_clients(env)
    p = make_pdf(env["dl"] / "both.pdf", invoice_text("XYZ Traders", XYZ_GSTIN, "ABC Limited", ABC_GSTIN))
    eng = _engine(env)
    _, results, _ = eng.run_batch(MODE_PREVIEW)
    assert results[0].error_code == "E004"
    r = eng.reprocess(p, Overrides(client_id=ids["XYZ Traders"]))
    assert r.status == E.ST_MOVED and r.category == "sales_invoice", (r.error_code, r.error_desc)


def test_filename_conflict_never_overwrites(env):
    setup_clients(env)
    dest = env["clients"] / "ABC Limited" / "2026-27" / "December" / "Purchase"
    dest.mkdir(parents=True)
    (dest / "Purchase_2026-12-05_PQR_Mills_Inv105.pdf").write_bytes(b"existing different file")
    make_pdf(env["dl"] / "a.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    _, results, _ = _engine(env).run_batch(MODE_AUTO)
    assert results[0].status == E.ST_MOVED
    assert (dest / "Purchase_2026-12-05_PQR_Mills_Inv105.pdf").read_bytes() == b"existing different file"
    assert (dest / "Purchase_2026-12-05_PQR_Mills_Inv105_2.pdf").exists()


def test_file_still_downloading_skipped(env):
    setup_clients(env)
    (env["dl"] / "big.pdf.crdownload").write_bytes(b"partial")
    p = make_pdf(env["dl"] / "fresh.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    import os, time
    os.utime(p, (time.time(), time.time()))
    _, results, _ = _engine(env, min_file_age_seconds=60).run_batch(MODE_PREVIEW)
    assert {r.error_code for r in results} == {"E014"}


def test_second_instance_is_blocked(env):
    import pytest
    from core.processing_engine import ProcessingLock
    setup_clients(env)
    held = ProcessingLock(env["dl"], env["tmp"])
    assert held.acquire()
    try:
        with pytest.raises(RuntimeError):
            _engine(env).run_batch(MODE_AUTO)
    finally:
        held.release()
    _engine(env).run_batch(MODE_AUTO)  # works again once released


def test_cancel_marks_remaining(env):
    setup_clients(env)
    for i in range(3):
        make_pdf(env["dl"] / f"f{i}.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN, inv=str(i)))
    eng = _engine(env)

    def prog(i, n, msg):
        if i == 2:
            eng.cancel_event.set()
    s, results, _ = eng.run_batch(MODE_PREVIEW, progress=prog)
    assert s.cancelled and len(results) == 3 and s.total_files == 3


def _stmt(holder_block, rows):
    return ("Bank of Baroda\n" + holder_block + "\nIFSC Code: BARB0SACHIN\nAccount No: 027XXXXXXXX026\n"
            "Statement Period from 01/05/2026 to 07/06/2026\nTRAN DATE VALUE DATE NARRATION WITHDRAWAL DEPOSIT BALANCE\n"
            + "\n".join(rows))


def test_bank_statement_main_holder_and_month_with_most_entries(env):
    setup_clients(env)
    rows = [f"{d:02d}/05/2026 {d:02d}/05/2026 NEFT KOTAK BANK 1,000.00 5,000.00Cr" for d in range(3, 20)]
    rows += [f"07/06/2026 07/06/2026 IMPS 500.00 4,500.00Cr"] * 4
    # a joint holder is another client: the main holder decides
    block = "Main Account Holder Name :ABC Limited   Address :\nJOINT HOLDER OF ACCOUNT:Rajesh Shah"
    make_pdf(env["dl"] / "BOB.pdf", _stmt(block, rows))
    _, results, _ = _engine(env).run_batch(MODE_PREVIEW)
    r = results[0]
    assert r.status == E.ST_PREVIEW, (r.error_code, r.error_desc, r.evidence)
    assert r.client_name == "ABC Limited"
    assert r.new_name == "BOB_026_2026-05.pdf"                 # bank from the IFSC, not the KOTAK narrations
    assert r.dest_dir.endswith(str(Path("ABC Limited") / "2026-27" / "May" / "Bank"))


def test_bank_statement_unclear_month_goes_to_manual_check(env):
    setup_clients(env)
    rows = [f"{d:02d}/05/2026 {d:02d}/05/2026 NEFT 1,000.00 5,000.00Cr" for d in range(3, 9)]
    rows += [f"{d:02d}/06/2026 {d:02d}/06/2026 IMPS 500.00 4,500.00Cr" for d in range(1, 6)]
    make_pdf(env["dl"] / "BOB.pdf", _stmt("Main Account Holder Name :ABC Limited", rows))
    _, results, _ = _engine(env, auto_create_folders=True).run_batch(MODE_AUTO)
    r = results[0]
    assert r.error_code == "E016"
    assert Path(r.current_path).parent == env["dl"] / "MANUAL CHECK"
    assert not Path(r.current_path).name.startswith("CHECK")
