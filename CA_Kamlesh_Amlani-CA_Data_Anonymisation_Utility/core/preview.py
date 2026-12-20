"""Local-only bounded text preview; not a visual PDF security review."""
from pathlib import Path
from core.engine import load

def preview(path,password=None):
    obj=load(Path(path),password)
    if isinstance(obj,list):
        text='\n'.join(' | '.join(str(v) for v in row) for row in obj)
    else: text=str(obj)
    return text[:100000]+('\n[Preview truncated; inspect full document]' if len(text)>100000 else '')
