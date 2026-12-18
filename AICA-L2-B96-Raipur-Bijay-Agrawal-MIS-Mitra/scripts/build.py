"""
Build MIS Mitra from src/app.html.

  index.html                 -> loads Chart.js + SheetJS from a CDN (for GitHub Pages / quick use)
  dist/MIS-Mitra-offline.html -> libraries inlined; works with no internet (best for client data)

Both builds embed the fictional demo files from sample-data/ so "Load demo company" works.
Run: npm install && python scripts/build.py
"""
import base64, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
src = (ROOT / "src" / "app.html").read_text(encoding="utf-8")

demo = {p.name: base64.b64encode(p.read_bytes()).decode() for p in sorted((ROOT / "sample-data").glob("*.xlsx"))}
src = src.replace("/*__DEMO__*/", "const DEMO=" + json.dumps(demo) + ";")

cdn = ('<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.js"></script>\n'
       '<script src="https://cdn.jsdelivr.net/npm/xlsx@0.18.5/dist/xlsx.full.min.js"></script>')
(ROOT / "index.html").write_text(src.replace("<!--__LIBS__-->", cdn), encoding="utf-8")

libs = ""
for f in ["node_modules/chart.js/dist/chart.umd.js", "node_modules/xlsx/dist/xlsx.full.min.js"]:
    libs += "<script>\n" + (ROOT / f).read_text(encoding="utf-8").replace("</script", "<\\/script") + "\n</script>\n"
(ROOT / "dist").mkdir(exist_ok=True)
(ROOT / "dist" / "MIS-Mitra-offline.html").write_text(src.replace("<!--__LIBS__-->", libs), encoding="utf-8")
print("built index.html and dist/MIS-Mitra-offline.html")
