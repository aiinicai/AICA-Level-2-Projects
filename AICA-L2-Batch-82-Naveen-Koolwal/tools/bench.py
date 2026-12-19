"""Quick scalability benchmark: python tools/bench.py [N]"""
import os, sys, time, tempfile, shutil
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    N = int(sys.argv[1]) if len(sys.argv) > 1 else 20000
    tmp = tempfile.mkdtemp(prefix="cafm_bench_")
    os.environ["CAFM_HOME"] = os.path.join(tmp, "home")
    from cafm.config import Config
    from cafm import db
    from cafm.scanner import Scanner
    from cafm.duplicates import DuplicateEngine
    src = os.path.join(tmp, "src")
    for i in range(N):
        d = os.path.join(src, f"d{i % 200}"); os.makedirs(d, exist_ok=True)
        body = f"Client {i % 500} PAN ABCPK{1000 + i % 500}F ledger entry {i} " * 8
        if i % 10 == 0: body = "shared duplicate body " * 20
        open(os.path.join(d, f"file_{i}.txt"), "w").write(body)
    cfg = Config({"database_path": os.path.join(tmp, "b.db"), "ocr": {"enabled": False}, "destination_root": os.path.join(tmp, "dest"), "scan": {"use_processes": True}})
    db.open_db(cfg).close()
    t = time.time(); st = Scanner(cfg).run([src]); t1 = time.time() - t
    print(f"first scan  {N} files: {t1:.1f}s ({N / t1:.0f} files/s) {st['processed']} analysed")
    t = time.time(); st = Scanner(cfg).run([src]); t2 = time.time() - t
    print(f"rescan (incremental): {t2:.1f}s, re-processed {st['processed']}")
    t = time.time(); r = DuplicateEngine(cfg).run_all(); print(f"duplicate detection: {time.time() - t:.1f}s {r['summary']}")
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    import multiprocessing; multiprocessing.freeze_support(); main()
