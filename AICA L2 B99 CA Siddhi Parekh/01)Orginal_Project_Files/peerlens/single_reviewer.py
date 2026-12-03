"""Single-reviewer testing workspace: no application login, no account migration.
Windows user access is the outer security boundary. Existing firm accounts are untouched.
"""
import os
from pathlib import Path
from .professional import _blank_workspace

REVIEWER = 'Local Reviewer'

def data_root():
    return Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local'/'share')/'PeerLensAssurance'/'SingleReviewer'

class LocalSession:
    def __init__(self, root=None):
        self.root = Path(root) if root is not None else data_root()
    def record(self):
        return {'user': REVIEWER, 'role': 'local', 'validation_status': 'Independent validation pending'}
    def backup_dir(self):
        p=self.root/'Backups';p.mkdir(parents=True,exist_ok=True);return p
    def new_workspace(self):
        s=_blank_workspace(REVIEWER)
        s.log('Single-reviewer workspace opened without application authentication; independent validation pending')
        return s
