"""Build app/src/main/assets/i18n/<tag>.txt from tools/i18n/<tag>.tsv ("<line>\t<translation>", 1-based line of en.txt).

Lines are matched by number, so a missing or extra entry can't shift the others. Later entries win.
Usage: python -I tools/i18n_build.py <project-root>
"""
import re
import sys
from pathlib import Path

root = Path(sys.argv[1])
en = (root / "app/src/main/assets/i18n/en.txt").read_text(encoding="utf-8").split("\n")
if en and en[-1] == "": en.pop()
ph = re.compile(r"\{\d+\}")
problems = 0
for src in sorted((root / "tools/i18n").glob("*.tsv")):
    tag = src.stem
    out = {}
    for n, raw in enumerate(src.read_text(encoding="utf-8").split("\n"), 1):
        if not raw.strip() or raw.startswith("#"): continue
        num, _, text = raw.partition("\t")
        if not num.strip().isdigit():
            print(f"{src.name}:{n}: bad line"); problems += 1; continue
        i = int(num) - 1
        if not 0 <= i < len(en):
            print(f"{src.name}:{n}: line {i + 1} not in en.txt"); problems += 1; continue
        text = text.rstrip("\r")
        if sorted(ph.findall(text)) != sorted(ph.findall(en[i])):
            print(f"{src.name}:{n}: placeholders differ for line {i + 1}: {en[i]!r} -> {text!r}"); problems += 1; continue
        # keep the English leading/trailing spaces (" · weekly")
        lead = en[i][: len(en[i]) - len(en[i].lstrip(" "))]
        trail = en[i][len(en[i].rstrip(" ")):]
        out[i] = lead + text.strip(" ") + trail
    size = max(out) + 1 if out else 0
    lines = [out.get(i, "") for i in range(size)]
    (root / f"app/src/main/assets/i18n/{tag}.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"{tag}: {len(out)} of {len(en)} lines")
sys.exit(1 if problems else 0)
