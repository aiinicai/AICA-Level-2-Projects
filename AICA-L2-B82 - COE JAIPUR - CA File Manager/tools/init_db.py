"""Create / upgrade the CAFM SQLite database.   python tools/init_db.py [path\to\cafm.db]"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from cafm.config import Config
from cafm import db

cfg = Config.load()
path = sys.argv[1] if len(sys.argv) > 1 else cfg["database_path"]
cfg["database_path"] = path
conn = db.open_db(cfg)
rep = db.integrity_report(conn)
tables = [r[0] for r in conn.execute("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%' ORDER BY name")]
print(f"Database ready: {path}\nTables ({len(tables)}): {', '.join(tables)}\nIntegrity: {'OK' if rep['ok'] else rep['problems']}")
