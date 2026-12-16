"""List string literals in UI code that look like visible English text but aren't wrapped in tr()/trn()."""
import re, sys
from pathlib import Path
ns = {}; exec(Path(__file__).with_name("i18n_wrap.py").read_text(encoding="utf-8").split("def main")[0], ns)
scan = ns["scan_literals"]
root = Path(sys.argv[1]) / "app/src/main/java/com/ghabga/app"
skip = ("Legal.kt", "SvgArt.kt", "Memberships.kt", "Illustrations.kt", "ApplianceArt.kt", "Brand.kt", "Motion.kt")
files = [p for p in list(root.glob("ui/**/*.kt")) + [root / "notify/Notifier.kt", root / "util/Time.kt"] if "theme" not in p.parts and p.name not in skip]
tot = 0
for p in sorted(files):
    s = p.read_text(encoding="utf-8"); hits = []
    for a, b, body in scan(s):
        before = s[max(0, a - 80):a]
        if re.search(r"\btrn?\([^\"]*$", before) or before.rstrip().endswith("tr("): continue
        plain = re.sub(r"\$\{[^}]*\}|\$\w+", "", body)
        if re.search(r"[A-Za-z]{3,}\s+[A-Za-z]{2,}", plain) and not re.search(r"\\\\[bsdw]|\(\?|Regex\(", body + before[-10:]):
            hits.append((s.count("\n", 0, a) + 1, body[:150]))
    if hits:
        print("==", p.relative_to(root), len(hits)); tot += len(hits)
        for l, b in hits: print("  ", l, b)
print("TOTAL", tot)
