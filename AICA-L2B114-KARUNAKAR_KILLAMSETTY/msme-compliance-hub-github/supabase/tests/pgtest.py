"""Spin up a throwaway PostgreSQL, apply shim + migrations (+ seed), and give a psycopg2 connection.

Usage: python3 -I pgtest.py <pg_bin_dir>      (runs run_tests.py checks)
Requires: psycopg2, a PostgreSQL bin dir (initdb, pg_ctl, postgres).
"""
import glob, os, shutil, subprocess, sys, tempfile, time
import psycopg2

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


class PG:
    def __init__(self, bindir, port=55432):
        self.bindir, self.port = bindir, port
        self.dir = tempfile.mkdtemp(prefix="msmehub_pg_")
        data = os.path.join(self.dir, "data")
        subprocess.run([os.path.join(bindir, "initdb"), "-D", data, "-U", "postgres", "-A", "trust", "-E", "UTF8"],
                       check=True, stdout=subprocess.DEVNULL)
        subprocess.run([os.path.join(bindir, "pg_ctl"), "-D", data, "-o", f"-p {port} -k {self.dir}", "-l",
                        os.path.join(self.dir, "log"), "start", "-w"], check=True, stdout=subprocess.DEVNULL)
        self.data = data

    def connect(self):
        c = psycopg2.connect(host=self.dir, port=self.port, user="postgres", dbname="postgres")
        c.autocommit = True
        return c

    def stop(self):
        subprocess.run([os.path.join(self.bindir, "pg_ctl"), "-D", self.data, "stop", "-m", "fast"],
                       stdout=subprocess.DEVNULL)
        shutil.rmtree(self.dir, ignore_errors=True)


def apply_all(conn, with_seed=True):
    files = [os.path.join(HERE, "supabase_shim.sql")] + sorted(glob.glob(os.path.join(ROOT, "migrations", "*.sql")))
    if with_seed and os.path.exists(os.path.join(ROOT, "seed.sql")):
        files.append(os.path.join(ROOT, "seed.sql"))
    cur = conn.cursor()
    for f in files:
        sql = open(f, encoding="utf-8").read()
        try:
            cur.execute(sql)
        except Exception as e:
            raise SystemExit(f"FAILED applying {os.path.basename(f)}: {e}")
        print("applied", os.path.basename(f))
