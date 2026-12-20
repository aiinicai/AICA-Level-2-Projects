"""Make the dummy demo database for the READY folder (no real client data).
Usage: python tests/make_demo_db.py <ready folder>"""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import demo_data

ready = os.path.abspath(sys.argv[1])
db_dir, root = os.path.join(ready, "Demo data"), os.path.join(ready, "Demo data", "Filing folders")
os.makedirs(root, exist_ok=True)
d, ids = demo_data.build(os.path.join(db_dir, "form146-demo.db"), root)
d.add_user("Demo Staff", "staff", "5678")
demo_data.add_v2(d, ids, root, os.path.join(ready, "Demo data", "Sample files to drop"))
print("demo db:", os.path.join(db_dir, "form146-demo.db"), "forms:", ids)
