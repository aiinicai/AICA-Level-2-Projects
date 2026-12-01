"""Checks the pocket app (Day 4 web app). Run:  python tests_pwa.py
Needs Node.js for the chart and click-through tests (they are skipped, and said so, if Node is missing)."""
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET
from pathlib import Path

HERE = Path(__file__).parent
PWA = HERE / "pwa"
ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)


# 1. the data the app reads matches a fresh run of the engine
tmp = Path(tempfile.mkdtemp())
subprocess.run([sys.executable, str(HERE / "export_pwa_data.py"), "--out", str(tmp)], check=True, capture_output=True, cwd=HERE)
fresh, shipped = json.loads((tmp / "riskpulse_data.json").read_text(encoding="utf-8")), json.loads((PWA / "data" / "riskpulse_data.json").read_text(encoding="utf-8"))
for d in (fresh, shipped):
    d["meta"].pop("generated", None)
check("App data is current: identical to a fresh engine run", fresh == shipped)
c1, c2 = shipped["cycles"]
check("App data: cycle 1 has 24/32 tests, 12 cases, exposure 250,700; cycle 2 has 32/32, 10 cases, 215,400",
      (c1["kpi"]["tests_ran"], len(c1["cases"]), round(c1["kpi"]["exposure"])) == (24, 12, 250700) and (c2["kpi"]["tests_ran"], len(c2["cases"]), round(c2["kpi"]["exposure"])) == (32, 10, 215400))
check("App data: each existing audit row carries the programme outcome for all four ratings", all(set(a["outcomes"]) == {"Low", "Medium", "High", "Critical"} for a in c1["audit"] if not a["special"]))
check("App data: every case has a pattern tag, questions, and links between its parties (when it has more than one)",
      all(c["entities"] and c["pattern"] and c["questions"] and (len(c["entities"]) < 2 or c["edges"]) for c in c1["cases"] + c2["cases"]))
check("data/riskpulse_data.js loads without a server (window.RISKPULSE_DATA)", (PWA / "data" / "riskpulse_data.js").read_text(encoding="utf-8").startswith("window.RISKPULSE_DATA = "))

# 2. installable PWA: manifest, icons, service worker
man = json.loads((PWA / "manifest.webmanifest").read_text(encoding="utf-8"))
check("Manifest has name, start_url, standalone display and theme colour", all(man.get(k) for k in ("name", "short_name", "start_url", "display", "theme_color")) and man["display"] == "standalone")
sizes = {i["sizes"] for i in man["icons"]}
check("Manifest has 192 and 512 icons and the files exist", {"192x192", "512x512"} <= sizes and all((PWA / i["src"]).exists() for i in man["icons"]))
try:
    from PIL import Image
    check("Icon files really are 192x192 and 512x512", Image.open(PWA / "icons/icon-192.png").size == (192, 192) and Image.open(PWA / "icons/icon-512.png").size == (512, 512))
except ImportError:
    print("SKIP icon size check (Pillow not installed)")
sw = (PWA / "sw.js").read_text(encoding="utf-8")
cached = re.findall(r"'\./([^']*)'", re.search(r"var FILES = \[(.*?)\];", sw, re.S).group(1))
check("Service worker caches only files that exist: " + ", ".join(f or "(root)" for f in cached), all((PWA / f).exists() for f in cached if f))
check("Service worker serves same-origin requests only", "origin !== self.location.origin" in sw)
html = (PWA / "index.html").read_text(encoding="utf-8")
check("Page links the manifest, icons and viewport", all(s in html for s in ('rel="manifest"', 'rel="apple-touch-icon"', 'name="viewport"', 'name="theme-color"')))

try:
    ET.parse(PWA / "hero.svg")
    hero_ok = True
except ET.ParseError:
    hero_ok = False
hero = (PWA / "hero.svg").read_text(encoding="utf-8")
check("Animated hero map is valid SVG with moving signals, and matches the main app's banner", hero_ok and hero.count("animateMotion") >= 12
      and hero == __import__("riskpulse.theme", fromlist=["x"]).hero_svg())

# 3. offline and private by construction: no external addresses, no network calls in the app code
files = [PWA / n for n in ("index.html", "app.js", "render.js", "style.css", "sw.js", "manifest.webmanifest", "hero.svg")]
urls = {u for f in files for u in re.findall(r"https?://[^\s\"')<>]+", f.read_text(encoding="utf-8"))}
check(f"No external web addresses in the app files (found: {sorted(urls) or 'none'})", urls <= {"http://www.w3.org/2000/svg"})
code = (PWA / "app.js").read_text(encoding="utf-8") + (PWA / "render.js").read_text(encoding="utf-8")
check("App code makes no network calls (no fetch, XMLHttpRequest, WebSocket, or external scripts)", not re.search(r"fetch\(|XMLHttpRequest|WebSocket|importScripts|<script src=\"http", code))

# 4. charts and click-through (Node)
node = shutil.which("node")
if not node:
    print("SKIP chart and click-through tests (Node.js not installed)")
else:
    svgdir = tmp / "svg"
    r = subprocess.run([node, str(PWA / "test_render.js"), str(svgdir)], capture_output=True, text=True)
    stats = json.loads(r.stdout.strip().splitlines()[-1]) if r.returncode == 0 else {}
    check(f"Charts render for every case and cycle: {stats}", stats.get("heat") == 4 and stats.get("networks") == 22 and stats.get("timelines") == 19)
    bad = []
    for f in svgdir.glob("*.svg"):
        try:
            ET.parse(f)
        except ET.ParseError as e:
            bad.append((f.name, str(e)))
    check(f"All {len(list(svgdir.glob('*.svg')))} generated charts are well-formed SVG", not bad)
    probe = subprocess.run([node, "-e", "require('jsdom')"], capture_output=True, text=True)
    if probe.returncode != 0:
        print("SKIP click-through test (run 'npm install jsdom' in this folder to enable it)")
    else:
        r = subprocess.run([node, str(PWA / "test_dom.js")], capture_output=True, text=True)
        lines = [l for l in r.stdout.splitlines() if l.startswith(("PASS", "FAIL"))]
        check(f"Click-through in a simulated browser: {sum(l.startswith('PASS') for l in lines)} of {len(lines)} steps pass", r.returncode == 0 and lines and all(l.startswith("PASS") for l in lines))
shutil.rmtree(tmp, ignore_errors=True)
assert ok, "pocket app checks failed"
print("POCKET APP CHECKS PASSED")
