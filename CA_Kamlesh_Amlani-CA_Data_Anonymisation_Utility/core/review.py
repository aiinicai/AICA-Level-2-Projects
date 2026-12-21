"""Local review record bound to exact output bytes; not authenticated authorisation."""
import json, hashlib, re, stat
from pathlib import Path
from datetime import datetime, timezone

def manifest(folder):
    folder=Path(folder)
    if folder.is_symlink() or not folder.is_dir(): raise ValueError('Invalid review folder')
    result={}
    for p in sorted(folder.iterdir()):
        if p.name in {'review.json','local_review_approval.json'}:
            if p.is_symlink() or not p.is_file(): raise ValueError('Invalid review record')
            continue
        if not re.fullmatch(r'output_\d{3,}\.[a-z0-9]+',p.name) or p.is_symlink() or not stat.S_ISREG(p.lstat().st_mode):
            raise ValueError('Unexpected review folder content')
        with p.open('rb') as f: result[p.name]=hashlib.file_digest(f,'sha256').hexdigest()
    return result

def approve(folder, expected, confirmed):
    folder=Path(folder)
    if not confirmed or not expected or manifest(folder)!=expected: raise ValueError('Review incomplete or output changed')
    with (folder/'local_review_approval.json').open('x',encoding='utf-8') as f:
        json.dump({'status':'locally_reviewed','utc':datetime.now(timezone.utc).isoformat(),'sha256':expected,'warning':'Not proof of anonymity or permission to disclose'},f,indent=2)

def verify_approval(folder):
    folder=Path(folder)
    try:
        actual=manifest(folder)
        record=json.loads((folder/'local_review_approval.json').read_text(encoding='utf-8'))
        return bool(actual and record['status']=='locally_reviewed' and record['sha256']==actual)
    except (OSError,ValueError,KeyError,TypeError): return False
