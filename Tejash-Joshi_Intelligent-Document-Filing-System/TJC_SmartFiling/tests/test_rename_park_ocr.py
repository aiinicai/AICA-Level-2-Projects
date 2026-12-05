"""Rename-then-move, DUPLICATE / MANUAL CHECK folders, layout-aware PDF text, office template styles, OCR repair."""
import os
import shutil
from datetime import date
from pathlib import Path

import fitz

from conftest import ABC_GSTIN, PQR_GSTIN, invoice_text, make_pdf, setup_clients
from core import errors as E
from core.document_reader import DocumentReader
from core.folder_mapper import FolderMapper, MapContext
from core.information_extractor import InformationExtractor
from core.invoice_classifier import extract_parties
from core.processing_engine import MODE_AUTO, ProcessingEngine
from core.structure_learning import learn_and_apply, learn_structure, month_pattern, quarter_pattern
from database.database_manager import load_rules, reset_user_rules
from utils.date_utils import month_label, quarter_label
from utils.validation_utils import repair_gstin, repair_ocr_identifiers


def _jeweller_invoice(path: Path, buyer: str, inv: str):
    """Layout like a real billing program: label and value are separate text objects, written out of order."""
    doc = fitz.open()
    pg = doc.new_page()
    put = lambda x, y, s: pg.insert_text((x, y), s, fontsize=9)
    put(40, 30, "ABC LIMITED")
    put(450, 40, f"-{inv}")                     # value written before its label
    put(40, 60, f"GSTIN : {ABC_GSTIN}")
    put(400, 50, "ORIGINAL FOR")
    put(400, 75, "RECIPIENT")                   # copy marker split over two lines
    put(250, 100, "Tax Invoice")
    put(350, 123, "Invoice No :")
    put(350, 141, "Invoice Date :")
    put(450, 141, "15/11/2026")
    put(40, 171, "Details of Receiver (Billed to) :")
    put(40, 189, "Name :")
    put(90, 189, buyer)
    put(400, 189, "08669")                      # a number in the next column
    put(40, 204, "Address : VACHALU FALIYA , UMBER")
    put(40, 400, "Total Amount :")
    put(300, 400, "11502.00")
    doc.save(str(path))
    doc.close()
    # the value of "Invoice No" sits on the label's line, to its right
    doc = fitz.open(str(path))
    pg = doc[0]
    pg.insert_text((450, 123), f"-{inv}", fontsize=9)
    doc.saveIncr()
    doc.close()
    old = path.stat().st_mtime - 3600
    os.utime(path, (old, old))
    return path


def test_layout_text_reads_label_value_pairs(tmp_path):
    p = _jeweller_invoice(tmp_path / "191.pdf", "HETALBEN NIKUNJBHAI PATEL", "00191")
    d = DocumentReader(None, False).read(p)
    info = InformationExtractor().extract(d.text, "invoice", d.pages)
    assert info.invoice_no == "00191" and info.doc_date == date(2026, 11, 15)
    parties = extract_parties(d.text)
    roles = [(x.role, x.name) for x in parties]
    assert ("buyer", "HETALBEN NIKUNJBHAI PATEL") in roles        # no "08669" from the next column
    assert not any(x.label.upper() == "RECIPIENT" for x in parties)  # copy marker is not a party


def test_rename_first_then_move_and_duplicate_folder(env):
    m, ids = setup_clients(env)
    a = make_pdf(env["dl"] / "191 (1).pdf", invoice_text("ABC Limited", ABC_GSTIN, "Some Buyer", PQR_GSTIN, inv="191"))
    shutil.copy2(a, env["dl"] / "191.pdf")      # same file downloaded twice
    eng = ProcessingEngine(env["db"], dict(env["settings"], auto_create_folders=True))
    s, results, _ = eng.run_batch(MODE_AUTO)
    by = {r.original_name: r for r in results}
    assert by["191 (1).pdf"].status == E.ST_MOVED, (by["191 (1).pdf"].error_code, by["191 (1).pdf"].error_desc)
    assert by["191.pdf"].status == E.ST_DUPLICATE and by["191.pdf"].parked == "duplicate"
    assert (env["dl"] / "DUPLICATE" / "191.pdf").exists()
    steps = env["db"].query("SELECT dest_path FROM journal WHERE file_record_id=? ORDER BY id", (by["191 (1).pdf"].record_id,))
    assert Path(steps[0]["dest_path"]).parent == env["dl"]          # 1) renamed in the download folder
    assert Path(steps[1]["dest_path"]).is_relative_to(env["clients"])  # 2) then moved
    # undo of the file brings it back under its original name
    from core.recovery_engine import RecoveryEngine
    assert all(u.ok for u in RecoveryEngine(env["db"]).undo_record(by["191 (1).pdf"].record_id))
    assert (env["dl"] / "191 (1).pdf").exists()


def test_office_template_styles(tmp_path):
    t = tmp_path / "Sample client folder template" / "00 CLIENT TEMPLET"
    months = ["01 APRIL", "08 NOVEMBER", "12 MARCH"]
    for mth in months:
        for k in ("BANK STATEMENT", "PURCHASE", "SALES"):
            (t / "20XX-XX" / "01 ACCOUNTS" / mth / k).mkdir(parents=True)
        (t / "20XX-XX" / "02 GST" / mth).mkdir(parents=True)
    for q in ("01 QUARTER 1 (APR-JUN)", "03 QUARTER 3 (OCT-DEC)"):
        (t / "20XX-XX" / "04 TDS" / q).mkdir(parents=True)
    for d in ("03 INCOME TAX", "05 AUDIT", "06 LOAN", "07 INVESTMENT", "08 NOTICE - LEGAL/01 PENDING", "10 OTHER"):
        (t / "20XX-XX" / d).mkdir(parents=True)
    (t / "DOCUMENTS - PERMANENT").mkdir()
    res = learn_structure(t.parent)          # the wrapper folder is stepped into automatically
    s = res["suggested_templates"]
    assert res["fy_format"] == "YYYY-YY" and res["month_format"] == "{FN} {FULL}"
    assert res["quarter_format"] == "{QQ} QUARTER {Q} ({RANGE})"
    assert s["sales_invoice"] == "{ClientPath}/{FY}/01 ACCOUNTS/{Month}/SALES"
    assert s["bank_statement"] == "{ClientPath}/{FY}/01 ACCOUNTS/{Month}/BANK STATEMENT"
    assert s["gstr3b"] == "{ClientPath}/{FY}/02 GST/{Month}"
    assert s["gstr9"] == "{ClientPath}/{FY}/02 GST"                 # annual return: not in a month folder
    assert s["itr_ack"] == "{ClientPath}/{FY}/03 INCOME TAX"
    assert s["form16"] == "{ClientPath}/{FY}/04 TDS"
    assert s["pan_card"] == "{ClientPath}/DOCUMENTS - PERMANENT"
    assert s["it_notice"] == "{ClientPath}/{FY}/08 NOTICE - LEGAL"
    assert s["fixed_deposit_receipt"] == "{ClientPath}/{FY}/07 INVESTMENT"
    assert s["unclassified"] == "{ClientPath}/{FY}/10 OTHER"
    assert month_label(11, "{FN} {FULL}") == "08 NOVEMBER"
    assert quarter_label(11, res["quarter_format"]) == "03 QUARTER 3 (OCT-DEC)"


def test_learned_office_style_resolves_real_paths(env):
    t = env["tmp"] / "T" / "00 CLIENT TEMPLET"
    (t / "20XX-XX" / "01 ACCOUNTS" / "08 NOVEMBER" / "SALES").mkdir(parents=True)
    (t / "20XX-XX" / "01 ACCOUNTS" / "01 APRIL" / "SALES").mkdir(parents=True)
    try:
        res = learn_and_apply(env["db"], t)
        fm = FolderMapper(env["db"], load_rules("folder_rules.json"),
                          dict(env["settings"], fy_format=res["fy_format"], month_format=res["month_format"]))
        r = fm.resolve(MapContext(str(env["clients"] / "SHREE"), "SHREE", "sales_invoice", "Sales Invoice", "Accounting",
                                  date(2026, 11, 15)))
        assert r.path == env["clients"] / "SHREE" / "2026-27" / "01 ACCOUNTS" / "08 NOVEMBER" / "SALES"
    finally:
        reset_user_rules("folder_rules.json")


def test_month_and_quarter_patterns():
    assert month_pattern("12 - December") == "num_full"
    assert month_pattern("01 APRIL") == "{FN} {FULL}"
    assert month_pattern("Apr") == "short"
    assert month_pattern("PURCHASE") is None
    assert quarter_pattern("Q2") == ""
    assert quarter_pattern("01 QUARTER 2 (JUL-SEP)") is None      # inconsistent numbering is not guessed


def test_ocr_gstin_repair():
    assert repair_gstin("27AACCK7B88A1ZF") == "27AACCK7588A1ZF"      # B read for 5
    assert repair_gstin("27TAACCK7588A1ZF") == "27AACCK7588A1ZF"     # stray character
    assert repair_gstin("24GQAPKT727N1ZD") == "24GQAPK7727N1ZD"      # T read for 7
    assert repair_gstin("ABCDEFGHIJKLMNO") is None
    assert repair_ocr_identifiers("GSTIN : 24GQAPKT727N1ZD Mob") == "GSTIN : 24GQAPK7727N1ZD Mob"


def _ocr_doc(passes):
    from core.document_reader import DocContent
    d = DocContent(Path("x.jpeg"))
    d.pages = [passes[0][0]]
    d.used_ocr = True
    d.ocr_passes = passes
    return d


def test_check_name_uses_only_reliable_ocr_values(tmp_path):
    from core.check_namer import propose_check_name
    from core.information_extractor import InformationExtractor
    t1 = "KESHMA CREATIONS PVT. LTD.\nTAX INVOICE\nInvoice No 8LI26-27/12271\nInvoice Date 12-11-2028"
    t2 = "KESHMA CREATIONS PVT. LTD.\nTAX INVOICE\nInvoice No 8126271227)\nInvoice Date 12-11-2026"
    w1 = {"KESHMA": 90, "CREATIONS": 96, "PVT": 92, "LTD": 96, "8LI26-27/12271": 0, "12-11-2028": 79}
    w2 = {"KESHMA": 92, "CREATIONS": 96, "PVT": 96, "LTD": 96, "8126271227)": 23, "12-11-2026": 83}
    doc = _ocr_doc([(t1, 73.0, w1), (t2, 70.0, w2)])
    p = tmp_path / "WhatsApp Image 2026-11-24 at 2.34.50 PM.jpeg"
    info = InformationExtractor().extract(t1, "invoice", [t1])
    name = propose_check_name(p, doc, info, [], "invoice", "Tax Invoice")
    # 2028 is impossible for a photo received on 24-11-2026; the unreadable invoice number is left out
    assert name == "Invoice_2026-11-12_KESHMA_CREATIONS_PVT_LTD.jpeg"


def test_check_name_none_when_nothing_reliable(tmp_path):
    from core.check_namer import propose_check_name
    doc = _ocr_doc([("~~ ## ..\n12-11-2026", 20.0, {"12-11-2026": 10})])
    assert propose_check_name(tmp_path / "a.jpeg", doc, None, [], None, "") is None


def test_template_learned_from_program_made_folders_is_dropped(env):
    from core.index_builder import build_index
    from core.structure_learning import app_made_dirs
    root = env["clients"]
    c = root / "SHREE RANG JEWELLERS"
    made = c / "2026-27" / "November" / "Sales"
    made.mkdir(parents=True)
    f = made / "Sales_x.pdf"
    f.write_bytes(b"x")
    env["db"].execute("INSERT INTO journal(batch_id,src_path,dest_path,sha256,state,created_at,updated_at) "
                      "VALUES('b','dl/x.pdf',?, 'h','COMPLETED','t','t')", (str(f),))
    assert str(made).lower() in app_made_dirs(env["db"]) and str(c).lower() in app_made_dirs(env["db"])
    try:
        learn_and_apply(env["db"], c)       # what an earlier version picked automatically
        settings = dict(env["settings"], structure_template=str(c), structure_learned=True)
        res = build_index(env["db"], settings, DocumentReader(None, False))
        assert res.template_dropped == str(c) and res.template_folder == ""
        assert env["db"].get_setting("structure_template") == ""
        assert "learned_from" not in load_rules("folder_rules.json")
    finally:
        reset_user_rules("folder_rules.json")


def test_engine_records_folders_it_creates(env):
    setup_clients(env)
    make_pdf(env["dl"] / "a.pdf", invoice_text("PQR Mills", PQR_GSTIN, "ABC Limited", ABC_GSTIN))
    ProcessingEngine(env["db"], dict(env["settings"], auto_create_folders=True)).run_batch(MODE_AUTO)
    made = {r["path"] for r in env["db"].query("SELECT path FROM app_created_dirs")}
    assert str(env["clients"] / "ABC Limited" / "2026-27" / "December" / "Purchase") in made
    assert str(env["clients"] / "ABC Limited" / "2026-27") in made


def test_check_name_drops_copy_marker_words():
    from core.check_namer import clean_name
    assert clean_name("Triplicate PARSHWANATH TEX PARTS") == "PARSHWANATH TEX PARTS"
    assert clean_name("ABC TRADERS ORIGINAL FOR RECIPIENT") == "ABC TRADERS"
    assert clean_name("Supplier Copy KRISHNA FASHION") == "KRISHNA FASHION"
    assert clean_name("COPYRIGHT TRADERS") == "COPYRIGHT TRADERS"
