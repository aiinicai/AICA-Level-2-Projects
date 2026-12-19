import os, time, shutil, datetime
from pathlib import Path
import pytest
from conftest import make_pdf
from cafm import clients, patterns as P, compliance, reports, security
from cafm.scanner import Scanner, reclassify_all
from cafm.duplicates import DuplicateEngine
from cafm.fileops import FileOps, OpError
from cafm import routing
from cafm.classifier import Classifier, destination_dir
from cafm.db import integrity_report

ITRV = ["INDIAN INCOME TAX RETURN VERIFICATION FORM", "PAN: AAAPD0001D", "Name: Alpha Demo Traders", "Assessment Year 2025-26",
        "Acknowledgement Number 123456789012345"]


def add_client(conn, **kw):
    d = {"name": "Alpha Demo Traders", "pan": "AAAPD0001D", "category": "Proprietorship", "gstins": ["27AAAPD0001D1Z5"],
         "fys": "2024-25,2025-26", "flags": {"tax_audit": True}}
    d.update(kw)
    return clients.save_client(conn, d)


def scan(cfg, src, **k):
    return Scanner(cfg).run([str(src)], **k)


def test_identifiers_and_fy():
    assert P.find_fy_ay("Assessment Year 2025-26")[:2] == ("2024-25", "2025-26")
    assert P.find_fy_ay("F.Y. 2023-24")[0] == "2023-24"
    assert P.find_fy_ay("x 2023-25 y", True)[0] is None
    ids = P.find_ids("PAN AAAPD0001D GSTIN 27AAAPD0001D1Z5 CIN U12345MH2010PTC123456 junk ZZZZZ9999Z")
    assert ids["pan"][0] == "AAAPD0001D" and ids["gstin"] and ids["cin"]
    assert "ZZZZZ9999Z" not in ids["pan"]            # 4th char must be a valid holder type
    assert P.gstin_checksum_ok("27AAAPD0001D1ZX")
    assert P.name_key("Final_new.xlsx") == P.name_key("Final2.xlsx") == P.name_key("Final_latest.xlsx") == P.name_key("Final.xlsx")


def test_classification_and_organise_undo(env):
    cfg, conn, src, tmp = env
    cid = add_client(conn)
    make_pdf(src / "random_name.pdf", ITRV)
    scan(cfg, src)
    f = conn.execute("SELECT * FROM files WHERE name='random_name.pdf'").fetchone()
    assert f["client_id"] == cid and f["doc_type"] == "ITR_V" and f["fy"] == "2024-25"
    assert f["status"] == "ready" and f["confidence"] >= .85
    assert f["suggested_dest"].endswith(os.path.join("Alpha Demo Traders", "FY 2024-25", "Income Tax"))
    res = routing.organise_ready(conn, cfg)
    assert res["moved"] == 1
    f = conn.execute("SELECT * FROM files WHERE id=?", (f["id"],)).fetchone()
    assert os.path.exists(f["path"]) and f["status"] == "organised" and not (src / "random_name.pdf").exists()
    out = FileOps(conn, cfg).undo_batch(res["batch"])
    assert out["undone"] == 1 and (src / "random_name.pdf").exists()


def test_no_fuzzy_auto_assign(env):
    cfg, conn, src, _ = env
    add_client(conn, name="Beta Demo Enterprises", pan="AAAPS1111A", gstins=[])
    make_pdf(src / "Betaa Demo Enterprise 2024-25 26AS.pdf", ["Form 26AS Annual Tax Statement", "Financial Year 2024-25"])
    scan(cfg, src)
    f = conn.execute("SELECT * FROM files WHERE name LIKE 'Betaa%'").fetchone()
    assert f["status"] == "review" and f["confidence"] < cfg["classification"]["auto_move_threshold"]
    assert "fuzzy" in f["reason"]


def test_ambiguous_clients_go_to_review(env):
    cfg, conn, src, _ = env
    add_client(conn)
    add_client(conn, name="Other Co", pan="AAAPO2222B", gstins=[])
    make_pdf(src / "x.pdf", ITRV + ["PAN: AAAPO2222B"])
    scan(cfg, src)
    f = conn.execute("SELECT * FROM files").fetchone()
    assert f["status"] == "review" and "multiple clients" in f["reason"]


def test_incremental_and_resume(env):
    cfg, conn, src, _ = env
    make_pdf(src / "a.pdf", ["hello world " * 30])
    s1 = scan(cfg, src)
    assert s1["new"] == 1
    s2 = scan(cfg, src)
    assert s2["new"] == 0 and s2["changed"] == 0 and s2["processed"] == 0       # nothing re-processed
    time.sleep(0.05)
    make_pdf(src / "a.pdf", ["changed content " * 30])
    s3 = scan(cfg, src)
    assert s3["changed"] == 1 and s3["processed"] == 1
    (src / "a.pdf").unlink()
    s4 = scan(cfg, src)
    assert s4["removed"] == 1
    # resume: rows left at stage<2 are picked up by the next run
    make_pdf(src / "b.pdf", ["bbb " * 40])
    conn.execute("INSERT INTO files(path,dir,name,ext,size,mtime,ctime,stage,status) VALUES(?,?,?,?,?,?,?,1,'new')",
                 (str(src / "b.pdf"), str(src), "b.pdf", ".pdf", (src / "b.pdf").stat().st_size, (src / "b.pdf").stat().st_mtime, 0))
    s5 = scan(cfg, src)
    assert conn.execute("SELECT stage FROM files WHERE name='b.pdf'").fetchone()[0] == 2


def test_duplicates_all_kinds(env):
    cfg, conn, src, _ = env
    text = ["Statement of Account", "Opening Balance 1000"] + [f"line {i} narration payment received invoice {i} amount {i*7}" for i in range(40)]
    make_pdf(src / "orig.pdf", text, title="A")
    shutil.copy(src / "orig.pdf", src / "orig copy.pdf")                       # exact
    make_pdf(src / "resaved.pdf", text, title="totally different metadata")  # same text, different bytes
    # versions
    import openpyxl
    for i, n in enumerate(["Final.xlsx", "Final2.xlsx", "Final_new.xlsx", "Final_latest.xlsx"]):
        wb = openpyxl.Workbook(); ws = wb.active
        for r in range(30):
            ws.append([f"item {r}", r * 3, "sales ledger entry"])
        ws.append(["rev", i])
        wb.save(src / n); os.utime(src / n, (time.time() - 1000 + i * 100,) * 2)
    # images
    from PIL import Image, ImageDraw
    img = Image.new("RGB", (400, 300), "white"); d = ImageDraw.Draw(img)
    for k in range(12):
        d.rectangle([k * 30, k * 20, k * 30 + 60, k * 20 + 80], fill=(k * 20 % 255, 100, 255 - k * 15))
    d.ellipse([200, 100, 350, 250], fill="black")
    img.save(src / "pic.png"); img.resize((200, 150)).save(src / "pic_small.jpg", quality=60)
    # tally
    (src / "Tally Backup ACME LTD 10-04-2025.tbk").write_bytes(os.urandom(5000))
    (src / "Tally Backup ACME LTD 20-06-2025.tbk").write_bytes(os.urandom(5000))
    (src / "Tally Backup ACME LTD 25-06-2025.tbk").write_bytes(b"\x00" * 5000)  # invalid
    scan(cfg, src)
    out = DuplicateEngine(cfg).run_all()
    kinds = {r[0]: r[1] for r in conn.execute("SELECT kind, COUNT(*) FROM dup_groups GROUP BY kind")}
    assert kinds.get("exact") == 1, kinds
    assert kinds.get("content", 0) >= 1, kinds
    assert kinds.get("version") == 1, kinds
    assert kinds.get("image") == 1, kinds
    assert kinds.get("tally") == 1, kinds
    v = conn.execute("SELECT g.id, f.name FROM dup_groups g JOIN files f ON f.id=g.keep_file_id WHERE g.kind='version'").fetchone()
    assert v["name"] == "Final_latest.xlsx"                                  # latest by modified date recommended
    t = conn.execute("SELECT f.name FROM dup_groups g JOIN files f ON f.id=g.keep_file_id WHERE g.kind='tally'").fetchone()
    assert "20-06-2025" in t["name"]                                          # latest *valid* backup
    assert out["summary"]["recoverable_bytes"] > 0
    assert conn.execute("SELECT COUNT(*) FROM files").fetchone()[0] == 12     # nothing deleted


def test_quarantine_restore_purge(env):
    cfg, conn, src, _ = env
    make_pdf(src / "a.pdf", ["abc " * 50]); shutil.copy(src / "a.pdf", src / "b.pdf")
    scan(cfg, src); DuplicateEngine(cfg).exact()
    dup = conn.execute("SELECT file_id FROM dup_members WHERE role='duplicate'").fetchone()[0]
    ops = FileOps(conn, cfg)
    qid = ops.quarantine(dup, "duplicate")
    q = conn.execute("SELECT * FROM quarantine WHERE id=?", (qid,)).fetchone()
    assert os.path.exists(q["q_path"]) and q["expires"] > datetime.date.today().isoformat()
    ops.restore(qid)
    assert conn.execute("SELECT in_quarantine FROM files WHERE id=?", (dup,)).fetchone()[0] == 0
    qid = ops.quarantine(dup, "duplicate")
    with pytest.raises(OpError):
        ops.purge(qid, approved=False)
    assert os.path.exists(conn.execute("SELECT q_path FROM quarantine WHERE id=?", (qid,)).fetchone()[0])
    ops.purge(qid, approved=True)
    assert conn.execute("SELECT status FROM quarantine WHERE id=?", (qid,)).fetchone()[0] == "purged"
    assert conn.execute("SELECT COUNT(*) FROM audit WHERE action='purge'").fetchone()[0] == 1


def test_never_overwrites(env):
    cfg, conn, src, tmp = env
    cid = add_client(conn)
    make_pdf(src / "one.pdf", ITRV); make_pdf(src / "two.pdf", ITRV + ["extra"])
    scan(cfg, src)
    res = routing.organise_ready(conn, cfg)
    assert res["moved"] == 2
    dest = Path(cfg["destination_root"], "Alpha Demo Traders", "FY 2024-25", "Income Tax")
    assert len(list(dest.glob("*.pdf"))) == 2
    # same name already present at the destination
    make_pdf(src / "one.pdf", ITRV + ["third"]); scan(cfg, src)
    routing.organise_ready(conn, cfg)
    assert len(list(dest.glob("*.pdf"))) == 3
    with pytest.raises(OpError):
        from cafm.fileops import validate_dest_dir
        validate_dest_dir("C:/Windows/System32", cfg)


def test_review_learning(env):
    cfg, conn, src, _ = env
    cid = add_client(conn)
    make_pdf(src / "scan_0042.pdf", ["some unrelated text"])
    scan(cfg, src)
    f = conn.execute("SELECT * FROM files").fetchone()
    assert f["status"] == "unclassified"
    conn.execute("INSERT INTO review_queue(file_id,reason) VALUES(?, 'test')", (f["id"],))
    rid = conn.execute("SELECT id FROM review_queue").fetchone()[0]
    new = routing.resolve_review(conn, cfg, rid, cid, "2024-25", "BANK_STATEMENT")
    assert new and "Bank Statements" in new
    make_pdf(src / "scan_0043.pdf", ["another unrelated text"])
    scan(cfg, src)
    f2 = conn.execute("SELECT * FROM files WHERE name='scan_0043.pdf'").fetchone()
    assert f2["client_id"] == cid and f2["doc_type"] == "BANK_STATEMENT"      # learned from the correction


def test_compliance_and_reports(env):
    cfg, conn, src, tmp = env
    cid = add_client(conn)
    make_pdf(src / "itrv.pdf", ITRV)
    scan(cfg, src)
    rows = compliance.check(conn, cfg, cid)
    miss = {(r["fy"], r["doc_type"]) for r in rows if r["status"] == "missing"}
    assert ("2024-25", "FORM_26AS") in miss and ("2024-25", "TAX_AUDIT_REPORT") in miss     # tax_audit flag set
    assert ("2024-25", "GSTR1") in miss                                                     # has GSTIN
    assert any(r["doc_type"] == "ITR_ACK" and r["fy"] == "2024-25" and r["status"] == "present" for r in rows)  # ITR-V satisfies ack
    c2 = add_client(conn, name="Salaried Sam", pan="AAAPS3333C", gstins=[], flags={}, category="Salaried Individual")
    r2 = compliance.check(conn, cfg, c2)
    assert not any(r["doc_type"] in ("GSTR1", "TAX_AUDIT_REPORT", "FIN_STMT") for r in r2)  # not assumed mandatory
    compliance.set_override(conn, cid, "2024-25", "FORM_26AS", "waived", "client has no TDS")
    assert any(r["doc_type"] == "FORM_26AS" and r["fy"] == "2024-25" and r["status"] == "waived" for r in compliance.check(conn, cfg, cid))
    cfg["reports"]["output_dir"] = str(tmp / "rep")
    out = reports.generate(cfg)
    assert Path(out["xlsx"]).stat().st_size > 2000 and Path(out["pdf"]).stat().st_size > 1500


def test_security_flags(env):
    cfg, conn, src, tmp = env
    dl = tmp / "Downloads"; dl.mkdir()
    (dl / "invoice.pdf.exe").write_bytes(b"MZ" + b"\0" * 100)
    (dl / "setup.exe").write_bytes(b"MZ" + b"\0" * 100)
    (dl / "book.xlsm").write_bytes(b"PK\x03\x04")
    import pymupdf as fitz
    d = fitz.open(); d.new_page().insert_text((50, 50), "secret"); d.save(dl / "locked.pdf", encryption=fitz.PDF_ENCRYPT_AES_256, user_pw="x", owner_pw="y"); d.close()
    scan(cfg, dl)
    fl = {r["name"]: r["sec_flags"] for r in conn.execute("SELECT name, sec_flags FROM files")}
    assert "double_extension" in fl["invoice.pdf.exe"]
    assert "executable_in_downloads" in fl["setup.exe"]
    assert "macro_enabled" in fl["book.xlsm"]
    assert "password_protected" in fl["locked.pdf"]
    assert conn.execute("SELECT pwd FROM files WHERE name='locked.pdf'").fetchone()[0] == 1


def test_watcher_pipeline(env):
    cfg, conn, src, tmp = env
    add_client(conn)
    dl = tmp / "dl"; dl.mkdir()
    make_pdf(dl / "download (3).pdf", ITRV)
    out = routing.process_new_file(cfg, str(dl / "download (3).pdf"))
    assert out["action"] == "moved" and "Income Tax" in out["detail"]
    make_pdf(dl / "mystery.pdf", ["nothing recognisable here"])
    out = routing.process_new_file(cfg, str(dl / "mystery.pdf"))
    assert out["action"] == "review"
    shutil.copy(out["detail"] if False else Path(cfg["destination_root"], "Alpha Demo Traders", "FY 2024-25", "Income Tax", "download (3).pdf"), dl / "again.pdf")
    out = routing.process_new_file(cfg, str(dl / "again.pdf"))
    assert out["action"] == "review" and "duplicate" in out["detail"]
    assert conn.execute("SELECT COUNT(*) FROM review_queue WHERE status='pending'").fetchone()[0] == 2


def test_client_import_export(env, tmp_path):
    cfg, conn, src, tmp = env
    t = tmp / "tpl.xlsx"
    clients.export_template(t)
    r = clients.import_clients(conn, t)
    assert r["added"] == 1 and not r["errors"]
    r = clients.import_clients(conn, t)
    assert r["updated"] == 1
    import openpyxl
    wb = openpyxl.load_workbook(t); wb["Clients"].append(["", "Bad Pan Ltd", "BADPAN", "", "", "", "", "", "", ""]); wb.save(t)
    r = clients.import_clients(conn, t)
    assert len(r["errors"]) == 1
    made = clients.create_skeleton(conn, cfg, conn.execute("SELECT id FROM clients").fetchone()[0])
    assert any("PAN" in m for m in made) and any("Bank Statements" in m for m in made)


def test_db_integrity(env):
    cfg, conn, src, _ = env
    assert integrity_report(conn)["ok"]


def test_rename_and_undo(env):
    cfg, conn, src, tmp = env
    cfg["rename"].update(enabled=True, pattern="{client}_{doc}_{fy}")
    add_client(conn)
    make_pdf(src / "download (7).pdf", ITRV)
    scan(cfg, src)
    res = routing.organise_ready(conn, cfg)
    dest = Path(cfg["destination_root"], "Alpha Demo Traders", "FY 2024-25", "Income Tax")
    assert [p.name for p in dest.iterdir()] == ["Alpha Demo Traders_ITR-V_2024_25.pdf"]
    FileOps(conn, cfg).undo_batch(res["batch"])
    assert (src / "download (7).pdf").exists()                      # original name restored


def _state(conn):
    return {r["name"]: (r["status"], r["client_id"], r["fy"], r["doc_type"], r["confidence"], r["suggested_dest"])
            for r in conn.execute("SELECT * FROM files")}


def _messy(conn, src):
    add_client(conn)
    make_pdf(src / "short.pdf", ITRV)                                  # under 200 characters of text
    (src / "long.txt").write_text("filler words " * 2500 + "\n" + "\n".join(ITRV), encoding="utf-8")   # identifiers after 20,000 characters
    (src / "Tally Backup Alpha Demo Traders 31-03-2025.tbk").write_bytes(b"x" * 5000)


def test_reclassify_keeps_results(env):
    cfg, conn, src, _ = env
    _messy(conn, src)
    scan(cfg, src)
    before = _state(conn)
    assert before["short.pdf"][0] == "ready" and before["long.txt"][3] == "ITR_V"
    assert before["Tally Backup Alpha Demo Traders 31-03-2025.tbk"][0] == "unclassified"
    reclassify_all(cfg)
    assert _state(conn) == before
    assert conn.execute("SELECT COUNT(*) FROM review_queue").fetchone()[0] == 0


def test_reclassify_repairs_index_made_by_older_version(env):
    cfg, conn, src, _ = env
    _messy(conn, src)
    make_pdf(src / "gone.pdf", ITRV + ["second copy"])
    scan(cfg, src)
    before = _state(conn)
    conn.execute("DELETE FROM file_text WHERE LENGTH(text)<200")       # what older versions left behind
    conn.execute("UPDATE file_text SET text=SUBSTR(text,1,20000)")
    (src / "gone.pdf").unlink()                                        # cannot be read again: must be left as it was
    reclassify_all(cfg)
    assert _state(conn) == before
    assert conn.execute("SELECT text FROM file_text t JOIN files f ON f.id=t.file_id WHERE f.name='short.pdf'").fetchone()
