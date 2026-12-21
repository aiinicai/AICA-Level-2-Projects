"""Sequential local names; reserve directories atomically, never overwrite."""
import re, shutil
from pathlib import Path

def next_number(root, prefix, suffix=''):
    pattern=re.compile(re.escape(prefix)+r'_(\d+)'+re.escape(suffix)+r'$',re.I)
    return max((int(m.group(1)) for p in Path(root).iterdir() if (m:=pattern.fullmatch(p.name))),default=0)+1

def publish_review(stage, root):
    root=Path(root); n=next_number(root,'review')
    while True:
        final=root/f'review_{n:03d}'
        try: final.mkdir(); break
        except FileExistsError: n+=1
    try:
        for p in Path(stage).iterdir(): shutil.move(str(p),str(final/p.name))
    except Exception:
        shutil.rmtree(final); raise
    return final
