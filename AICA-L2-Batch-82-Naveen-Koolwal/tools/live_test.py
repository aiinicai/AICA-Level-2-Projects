import os, sys, time, tempfile, subprocess
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
t = tempfile.mkdtemp(prefix="cafm_live_"); os.environ["CAFM_HOME"] = t + "/home"
def main():
    from cafm.config import Config
    from cafm import db, clients, routing, compliance
    from cafm.scanner import Scanner
    from cafm.duplicates import DuplicateEngine
    from cafm.fileops import FileOps
    from cafm.watcher import DownloadsWatcher
    demo = t + "/drive"
    subprocess.run([sys.executable, "tools/make_sample_data.py", demo], check=True, capture_output=True)
    dl = t + "/Downloads"; os.makedirs(dl)
    cfg = Config({"database_path": t + "/x.db", "destination_root": t + "/Client Documents", "quarantine_path": t + "/Q",
                  "ocr": {"enabled": False}, "watcher": {"folders": [dl], "stable_seconds": 1}})
    conn = db.open_db(cfg)
    print("import:", clients.import_clients(conn, "sample_data/sample_client_master.xlsx"))
    print("scan:", Scanner(cfg).run([demo]))
    print("dups:", DuplicateEngine(cfg).run_all()["summary"])
    r = routing.organise_ready(conn, cfg); print("organise:", {k: r[k] for k in ("moved", "skipped", "failed")})
    for root, _, fs in os.walk(cfg["destination_root"]):
        for f in fs: print("  ->", os.path.relpath(os.path.join(root, f), cfg["destination_root"]))
    ops = FileOps(conn, cfg)
    dup = conn.execute("SELECT file_id FROM dup_members WHERE role='duplicate' LIMIT 1").fetchone()
    if dup:
        q = ops.quarantine(dup[0]); print("quarantined id", q); print("restored ->", os.path.basename(ops.restore(q)))
    print("undo organise:", ops.undo_batch(r["batch"]))
    print("review pending:", conn.execute("SELECT COUNT(*) FROM review_queue WHERE status='pending'").fetchone()[0])
    print("missing docs:", sum(1 for x in compliance.check(conn, cfg) if x["status"] == "missing"))
    evs = []
    w = DownloadsWatcher(cfg, evs.append); w.start()
    import shutil
    shutil.copy(demo + "/form26as_alpha.pdf", dl + "/new_download.pdf"); time.sleep(8)
    w.stop()
    print("watcher events:", [(e["action"], os.path.basename(e["detail"])) for e in evs])
if __name__ == "__main__":
    main()
