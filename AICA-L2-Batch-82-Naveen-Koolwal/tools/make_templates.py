"""Generates config.example.json, sample Excel templates and the app icon. Safe to re-run."""
import json, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("CAFM_HOME", os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data", "_home"))
from cafm.defaults import DEFAULT_CONFIG
from cafm import clients, compliance
from cafm.config import Config

root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
os.makedirs(os.path.join(root, "templates"), exist_ok=True)

cfg = json.loads(json.dumps(DEFAULT_CONFIG))
cfg["database_path"] = "C:/CAFM/cafm.db"
cfg["source_folders"] = ["D:/Office Data", "C:/Users/<you>/Downloads"]
cfg["destination_root"] = "D:/Client Documents"
cfg["quarantine_path"] = "D:/CAFM_Quarantine"
cfg["watcher"]["folders"] = ["C:/Users/<you>/Downloads"]
json.dump(cfg, open(os.path.join(root, "config.example.json"), "w", encoding="utf-8"), indent=2, ensure_ascii=False)

clients.export_template(os.path.join(root, "templates", "client_master_template.xlsx"))
compliance.export_matrix(Config(), os.path.join(root, "templates", "document_requirement_matrix.xlsx"))

# app icon (blue rounded square with a folder + check mark)
from PIL import Image, ImageDraw
S = 256
im = Image.new("RGBA", (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
d.rounded_rectangle([8, 8, S - 8, S - 8], 48, fill=(31, 78, 121, 255))
d.rounded_rectangle([44, 90, 212, 192], 14, fill=(255, 255, 255, 255))
d.polygon([(44, 100), (44, 76), (100, 76), (116, 94), (116, 100)], fill=(255, 255, 255, 255))
d.line([(88, 142), (118, 170), (172, 114)], fill=(31, 111, 235, 255), width=16, joint="curve")
im.save(os.path.join(root, "templates", "app.ico"), sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
print("templates written")

# demo client master matching tools/make_sample_data.py
import openpyxl
clients.export_template(os.path.join(root, "sample_data", "sample_client_master.xlsx"), with_examples=False)
wb = openpyxl.load_workbook(os.path.join(root, "sample_data", "sample_client_master.xlsx")); ws = wb["Clients"]
ws.append(["C0001", "Alpha Demo Traders", "AAAPD0001D", "27AAAPD0001D1Z5", "", "Proprietorship", "", "2024-25, 2025-26", "Alpha Demo Trading Co", "tax_audit"])
ws.append(["C0002", "Beta Demo Enterprises Private Limited", "AAACD0002D", "07AAACD0002D1Z2", "U12345MH2010PTC123456", "Private Limited Company", "", "2024-25, 2025-26", "Beta Demo Enterprises", "books, gstr9c"])
wb.save(os.path.join(root, "sample_data", "sample_client_master.xlsx"))
print("sample client master written")
