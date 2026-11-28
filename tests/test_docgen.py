import datetime as dt
import shutil
import subprocess

import pytest
from PIL import Image

from aidw import discovery, docgen
from aidw.config import Config
from aidw.db import init_db
from aidw.paths import Paths

BASE = dt.datetime(2026, 11, 20, 9, 0, 0).timestamp()


@pytest.fixture
def world(home):
    paths = Paths()
    paths.ensure_dirs()
    conn = init_db(paths.db_file)
    conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version)"
                 " VALUES ('alice','PC',?,?,'t')", (BASE, BASE))
    conn.execute("INSERT INTO sessions(username,hostname,started_at,last_heartbeat,agent_version)"
                 " VALUES ('bob','PC2',?,?,'t')", (BASE, BASE))
    shots = 0

    def seg(sid, day, t0, dur, app, title, dom=None, clicks=0, keys=0):
        t = BASE + day * 86400 + t0
        conn.execute("INSERT INTO app_segments(session_id,app_name,window_title,excluded,start_ts,end_ts,"
                     "url_domain,click_count,key_count) VALUES (?,?,?,0,?,?,?,?,?)",
                     (sid, app, title, t, t + dur, dom, clicks, keys))

    for day in range(4):
        sid = 1 if day % 2 == 0 else 2
        title = f"Daily sales {20 + day}-Nov.xlsx - Excel"
        t = 0
        seg(sid, day, t, 120, "EXCEL.EXE", title, clicks=5, keys=40); t += 120
        for _ in range(3):                                   # copy figures Excel <-> Tally
            seg(sid, day, t, 30, "Tally.exe", "Gateway of Tally & Co <Ledger>", clicks=3, keys=10); t += 30
            seg(sid, day, t, 30, "EXCEL.EXE", title, clicks=2, keys=5); t += 30
        if day == 3:                                         # a variant: also flips to e-mail
            for _ in range(3):
                seg(sid, day, t, 20, "chrome.exe", "Inbox", "mail.google.com"); t += 20
                seg(sid, day, t, 20, "EXCEL.EXE", title); t += 20
    conn.commit()
    cfg = Config()
    for day in range(4):
        discovery.run_discovery(conn, cfg, (dt.date.fromtimestamp(BASE) + dt.timedelta(days=day)))
    first = conn.execute("SELECT i.id, t.id tid, t.name FROM process_instances i JOIN process_types t "
                         "ON t.id=i.process_type_id WHERE i.day='2026-11-20'").fetchone()
    tid = first["tid"]
    day3 = conn.execute("SELECT id, process_type_id FROM process_instances WHERE day='2026-11-23'").fetchone()
    assert day3["process_type_id"] != tid                    # auto-grouping made it a separate process
    discovery.reassign_instance(conn, cfg, day3["id"], first["name"], "admin")   # administrator merges them
    # real screenshot files for one run
    for n, off in enumerate((10, 130, 250)):
        rel = f"2026-11-20/alice/{n}.jpg"
        f = paths.screenshots_dir / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        Image.new("RGB", (800, 450), (200, 220, 255)).save(f, "JPEG")
        conn.execute("INSERT INTO screenshots(session_id,ts,file_path,width,height,size_bytes,trigger)"
                     " VALUES (1,?,?,800,450,1000,'interval')", (BASE + off, rel))
    conn.commit()
    return paths, conn, tid


def test_model_is_derived_from_observations(world):
    paths, conn, tid = world
    m = docgen.build_model(conn, tid)
    assert m["name"] == "Excel: Daily sales.xlsx + Tally"
    assert m["stats"]["runs"] == 4 and m["stats"]["employees"] == 2 and m["stats"]["days"] == 4
    assert {a["name"] for a in m["applications"]} >= {"Excel", "Tally"}
    assert abs(sum(a["share"] for a in m["applications"]) - 1) < 1e-9
    assert m["steps"][0]["label"].startswith("Excel") and m["steps"][1]["label"] == "Tally"
    assert [s["n"] for s in m["steps"]] == list(range(1, len(m["steps"]) + 1))
    assert m["variant_total"] == 2 and m["variants"][0]["count"] == 3
    assert m["handled"] == ["Excel: Daily sales.xlsx", "Web: mail.google.com"]
    # the e-mail check happened in only 1 of 4 runs -> reported as a possible conditional step
    assert any("mail.google.com" in c and "1 of" in c for c in m["conditional"])
    # nothing invented: all human-authored fields are empty
    assert all(v == "" for v in m["details"].values())


def test_admin_details_saved_and_validated(world):
    paths, conn, tid = world
    docgen.save_details(conn, tid, {"objective": "Post daily sales to Tally", "approvals": "Manager"}, "admin")
    docgen.save_details(conn, tid, {"inputs": "Sales register"}, "admin")        # merges, keeps the rest
    d = docgen.get_details(conn, tid)
    assert d["objective"] == "Post daily sales to Tally" and d["inputs"] == "Sales register"
    with pytest.raises(ValueError):
        docgen.save_details(conn, tid, {"nonsense": "x"}, "admin")
    with pytest.raises(ValueError):
        docgen.save_details(conn, tid, {"objective": "x" * 6000}, "admin")
    with pytest.raises(ValueError):
        docgen.save_details(conn, 999, {"objective": "x"}, "admin")
    summary = [r for r in docgen.list_types_summary(conn) if r["id"] == tid][0]
    assert summary["filled"] == 3 and summary["runs"] == 4


def test_docx_and_pdf_written_with_honest_placeholders(world):
    paths, conn, tid = world
    docgen.save_details(conn, tid, {"objective": "Post daily sales to Tally"}, "admin")
    files = docgen.generate(conn, tid, paths.reports_dir, paths.screenshots_dir, actor="tester")
    assert [f.suffix for f in files] == [".docx", ".pdf"] and all(f.stat().st_size > 2000 for f in files)
    from docx import Document
    text = "\n".join(p.text for p in Document(files[0]).paragraphs)
    assert "Post daily sales to Tally" in text
    placeholders = [p.text for p in Document(files[0]).paragraphs
                    if p.text.startswith("Not determined automatically")]
    assert len(placeholders) == 7                                  # 8 fields, objective was filled
    assert "AUTO-GENERATED DRAFT" in text
    tables = Document(files[0]).tables
    assert any("Gateway of Tally & Co <Ledger>" in c.text for t in tables for r in t.rows for c in r.cells)
    assert files[1].read_bytes()[:5] == b"%PDF-"
    assert conn.execute("SELECT COUNT(*) FROM audit_log WHERE action='process_document_generated'").fetchone()[0] == 1
    if shutil.which("pdftotext"):
        out = subprocess.run(["pdftotext", str(files[1]), "-"], capture_output=True, text=True).stdout
        assert "Post daily sales to Tally" in out and "Gateway of Tally & Co <Ledger>" in out


def test_screenshots_only_when_asked(world):
    paths, conn, tid = world
    plain = docgen.build_model(conn, tid)
    assert all(s["screenshot"] is None for s in plain["steps"])
    with_shots = docgen.build_model(conn, tid, include_screenshots=True, screenshots_root=paths.screenshots_dir)
    assert any(s["screenshot"] for s in with_shots["steps"])
    files = docgen.generate(conn, tid, paths.reports_dir, paths.screenshots_dir, include_screenshots=True)
    from docx import Document
    assert len(Document(files[0]).inline_shapes) >= 1
    import os
    if os.environ.get("AIDW_KEEP"):                       # developer aid: keep samples to eyeball
        for f in files:
            shutil.copy(f, "/tmp/sample" + f.suffix)


def test_no_runs_and_bad_format(world):
    paths, conn, tid = world
    conn.execute("INSERT INTO process_types(name, source, created_at) VALUES ('Empty','admin',1)")
    conn.commit()
    eid = conn.execute("SELECT id FROM process_types WHERE name='Empty'").fetchone()[0]
    with pytest.raises(ValueError, match="no observed runs"):
        docgen.build_model(conn, eid)
    with pytest.raises(ValueError):
        docgen.generate(conn, tid, paths.reports_dir, paths.screenshots_dir, formats=("exe",))


def test_cli_document(world, capsys):
    from aidw.cli import main
    paths, conn, tid = world
    assert main(["document", "--all"]) == 0
    assert list(paths.reports_dir.glob("*.docx")) and list(paths.reports_dir.glob("*.pdf"))
    assert main(["document", "--process", "no such process"]) != 0
