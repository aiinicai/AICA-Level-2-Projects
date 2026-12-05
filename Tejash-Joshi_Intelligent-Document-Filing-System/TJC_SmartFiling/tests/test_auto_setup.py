"""Automatic set-up: learning the folder structure from a template folder and building the client index."""
from pathlib import Path

from conftest import ABC_GSTIN, ABC_PAN, PQR_GSTIN, XYZ_GSTIN, invoice_text, make_pdf
from core import errors as E
from core.client_master import ClientMaster
from core.document_reader import DocumentReader
from core.folder_mapper import FolderMapper, MapContext
from core.index_builder import build_index
from core.processing_engine import MODE_AUTO, ProcessingEngine
from core.structure_learning import learn_and_apply, learn_structure
from database.database_manager import load_rules, reset_user_rules
from datetime import date


def _tree(base: Path, dirs: list[str]):
    for d in dirs:
        (base / d).mkdir(parents=True, exist_ok=True)


def test_learn_fy_month_type_structure(tmp_path):
    t = tmp_path / "ABC Limited"
    months = ["04 - April", "05 - May", "12 - December"]
    dirs = []
    for fy in ("FY 2025-26", "FY 2026-27"):
        for m in months:
            dirs += [f"{fy}/{m}/Purchase Bills", f"{fy}/{m}/Sales Bills", f"{fy}/{m}/Bank Statements"]
        dirs += [f"{fy}/GST Returns/GSTR-3B", f"{fy}/GST Returns/GSTR-1", f"{fy}/Audit"]
    dirs += ["Income Tax/AY 2026-27", "Permanent Documents/KYC", "Permanent Documents/GST Certificate", "Permanent Documents/Deeds"]
    _tree(t, dirs)
    res = learn_structure(t)
    s = res["suggested_templates"]
    assert s["purchase_invoice"] == "{ClientPath}/{FY}/{Month}/Purchase Bills"
    assert s["sales_invoice"] == "{ClientPath}/{FY}/{Month}/Sales Bills"
    assert s["bank_statement"] == "{ClientPath}/{FY}/{Month}/Bank Statements"
    assert s["gstr3b"] == "{ClientPath}/{FY}/GST Returns/GSTR-3B"
    assert s["gstr1"] == "{ClientPath}/{FY}/GST Returns/GSTR-1"
    assert s["itr_ack"] == "{ClientPath}/Income Tax/{AY}"
    assert s["pan_card"] == "{ClientPath}/Permanent Documents/KYC"
    assert s["gst_registration"] == "{ClientPath}/Permanent Documents/GST Certificate"
    assert s["partnership_deed"] == "{ClientPath}/Permanent Documents/Deeds"
    assert s["audit_report"] == "{ClientPath}/{FY}/Audit"
    assert res["fy_format"] == "FY YYYY-YY" and res["month_format"] == "num_full"


def test_learn_type_then_month_order(tmp_path):
    t = tmp_path / "Sample"
    _tree(t, ["2026-27/Purchase/Apr", "2026-27/Purchase/Dec", "2026-27/Sales/Apr", "2026-27/Bank/HDFC"])
    s = learn_structure(t)["suggested_templates"]
    assert s["purchase_invoice"] == "{ClientPath}/{FY}/Purchase/{Month}"
    assert s["sales_invoice"] == "{ClientPath}/{FY}/Sales/{Month}"
    assert s["bank_statement"] == "{ClientPath}/{FY}/Bank"   # 'HDFC' below Bank is a literal, not a destination


def test_learned_structure_is_applied_and_used(env):
    t = env["tmp"] / "Template"
    _tree(t, ["FY 2026-27/12 - December/Purchase Bills", "FY 2026-27/12 - December/Sales Bills"])
    try:
        learn_and_apply(env["db"], t)
        rules = load_rules("folder_rules.json")
        assert rules["learned_from"] == str(t)
        settings = dict(env["settings"], fy_format="FY YYYY-YY", month_format="num_full")
        fm = FolderMapper(env["db"], rules, settings)
        r = fm.resolve(MapContext(str(env["clients"] / "ABC"), "ABC", "purchase_invoice", "Purchase Invoice", "Accounting",
                                  date(2026, 12, 5)))
        assert r.path == env["clients"] / "ABC" / "FY 2026-27" / "12 - December" / "Purchase Bills"
        # and a later month that does not exist yet follows the same structure
        r = fm.resolve(MapContext(str(env["clients"] / "ABC"), "ABC", "sales_invoice", "Sales Invoice", "Accounting",
                                  date(2027, 2, 1)))
        assert r.path == env["clients"] / "ABC" / "FY 2026-27" / "02 - February" / "Sales Bills"
    finally:
        reset_user_rules("folder_rules.json")


def test_build_index_reads_identity_documents(env):
    root = env["clients"]
    for n in ("ABC Limited", "XYZ Traders", "PQR Mills"):
        (root / n / "Permanent Documents").mkdir(parents=True)
    # ABC: own GST certificate (name matches) -> accepted automatically, client verified
    make_pdf(root / "ABC Limited" / "Permanent Documents" / "reg.pdf",
             f"Government of India\nForm GST REG-06\nRegistration Certificate\nRegistration Number: {ABC_GSTIN}\n"
             "Legal Name ABC LIMITED\nConstitution of Business Public Limited Company")
    # XYZ: a supplier's certificate kept in XYZ's folder (name does NOT match) -> suggestion only
    make_pdf(root / "XYZ Traders" / "Permanent Documents" / "supplier_reg.pdf",
             f"Form GST REG-06\nRegistration Certificate\nRegistration Number: {PQR_GSTIN}\nLegal Name PQR MILLS PRIVATE LIMITED")
    m = ClientMaster(env["db"])
    res = build_index(env["db"], env["settings"], DocumentReader(None, False))
    ids = {c["folder_name"]: c for c in m.list_clients()}
    assert res.clients == 3 and res.new_clients == 3
    abc = ids["ABC Limited"]
    assert abc["verification_status"] == "Verified"
    vals = {(i["kind"], i["value"]) for i in m.identifiers(abc["id"])}
    assert ("GSTIN", ABC_GSTIN) in vals and ("PAN", ABC_PAN) in vals
    xyz = ids["XYZ Traders"]
    assert not m.identifiers(xyz["id"], "GSTIN")
    assert any(s["value"] == PQR_GSTIN for s in m.pending_suggestions(xyz["id"]))
    # second run only looks at clients not scanned before
    assert build_index(env["db"], env["settings"], DocumentReader(None, False)).scanned == 0


def test_zero_setup_end_to_end(env):
    """Only the two folders are given: index built automatically, invoice filed automatically."""
    root = env["clients"]
    (root / "ABC Limited").mkdir()
    (root / "PQR Mills").mkdir()
    make_pdf(root / "ABC Limited" / "gst.pdf", f"Form GST REG-06\nRegistration Certificate\nRegistration Number: "
             f"{ABC_GSTIN}\nLegal Name ABC LIMITED")
    build_index(env["db"], env["settings"], DocumentReader(None, False))
    make_pdf(env["dl"] / "123.pdf", invoice_text("Some Supplier Co", "24AAACS9999A1Z1", "ABC Limited", ABC_GSTIN))
    s, results, _ = ProcessingEngine(env["db"], dict(env["settings"])).run_batch(MODE_AUTO)
    assert results[0].status == E.ST_MOVED, (results[0].error_code, results[0].error_desc)
    assert results[0].category == "purchase_invoice"
    assert (root / "ABC Limited" / "2026-27" / "December" / "Purchase").is_dir()


def test_unrecognised_type_gets_client_and_folder_from_index(env):
    from conftest import setup_clients
    from core.processing_engine import MODE_PREVIEW, Overrides
    m, ids = setup_clients(env)
    p = make_pdf(env["dl"] / "scan77.pdf", f"ABC Limited\nGSTIN: {ABC_GSTIN}\nTo whom it may concern\n"
                                          "We confirm the meeting held on 05/12/2026 regarding office premises.")
    eng = ProcessingEngine(env["db"], dict(env["settings"]))
    _, results, _ = eng.run_batch(MODE_PREVIEW)
    r = results[0]
    assert r.error_code == "E002" and not r.ready           # never filed automatically
    assert r.client_id == ids["ABC Limited"]                # but the client comes from the client index
    client_dir = env["clients"] / "ABC Limited"
    assert Path(r.dest_dir).is_relative_to(client_dir) and r.new_name == "scan77.pdf"
    # one click in the Exception Centre: the proposal is sent back unchanged
    r2 = eng.reprocess(p, Overrides(client_id=r.client_id, dest_dir=r.dest_dir, filename=r.new_name))
    assert r2.status == E.ST_MOVED, (r2.error_code, r2.error_desc)
    assert (Path(r.dest_dir) / "scan77.pdf").exists()


def test_unrecognised_type_without_client_stays_open(env):
    from conftest import setup_clients
    from core.processing_engine import MODE_PREVIEW
    setup_clients(env)
    make_pdf(env["dl"] / "note.pdf", "random note")
    _, results, _ = ProcessingEngine(env["db"], dict(env["settings"])).run_batch(MODE_PREVIEW)
    assert results[0].error_code == "E002" and not results[0].client_id and not results[0].dest_dir


def test_template_folder_picked_automatically_from_index(env):
    root = env["clients"]
    _tree(root, ["Plain Client/misc", "Good Client/FY 2026-27/12 - December/Purchase Bills",
                 "Good Client/FY 2026-27/12 - December/Sales Bills", "Good Client/FY 2026-27/Bank Statements",
                 "Half Client/2026-27/Purchase"])
    settings = dict(env["settings"], structure_template="", structure_learned=False)
    try:
        res = build_index(env["db"], settings, DocumentReader(None, False))
        assert res.template_folder == str(root / "Good Client")
        rules = load_rules("folder_rules.json")
        assert rules["templates"]["purchase_invoice"] == "{ClientPath}/{FY}/{Month}/Purchase Bills"
        assert env["db"].get_setting("structure_template") == str(root / "Good Client")
        # once learned, later runs do not pick again
        settings2 = dict(settings, structure_learned=True)
        assert build_index(env["db"], settings2, DocumentReader(None, False)).template_folder == ""
    finally:
        reset_user_rules("folder_rules.json")
