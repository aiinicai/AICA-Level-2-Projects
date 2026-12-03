"""Versioned encrypted snapshots; restored versions never overwrite originals by default."""
from datetime import datetime,timezone
from pathlib import Path
import uuid,re
from .vault import save_project,load_project,cloud_warning

def owner(store,user):
    if store.project()['mode']!='professional' or store.project()['reviewer_id']!=user:raise ValueError('Assignment belongs to another reviewer.')

def is_versioned_backup(path):
    return bool(re.fullmatch(r'PeerLens_(?:[A-Za-z0-9_-]+_)?\d{8}T\d{12}Z_[0-9a-f]{8}\.peer',Path(path).name))

def make_backup(store,session,password,reason='Assignment snapshot',folder=None,reference='Assignment'):
    user=session.record()['user'];owner(store,user)
    if not reason.strip():raise ValueError('Enter a backup reason.')
    folder=Path(folder) if folder is not None else session.backup_dir()
    if cloud_warning(folder):raise ValueError('Choose a private local backup folder, not a synchronised or network location.')
    folder.mkdir(parents=True,exist_ok=True)
    reference=reference.strip()
    if not re.fullmatch(r'[A-Za-z0-9_-]{1,40}',reference):raise ValueError('Use a non-confidential assignment code of 1–40 letters, digits, hyphens or underscores.')
    stamp=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')
    path=folder/f'PeerLens_{reference}_{stamp}_{uuid.uuid4().hex[:8]}.peer'
    store.log('Encrypted assignment backup: '+reason.strip()[:500]);save_project(store,path,password);return path

def restore_backup(path,password,session):
    if cloud_warning(path):raise ValueError('Choose a private local backup file.')
    s=load_project(path,password,'professional')
    try:owner(s,session.record()['user']);s.log('Historical backup restored as a new working copy');return s
    except Exception:s.db.close();raise
