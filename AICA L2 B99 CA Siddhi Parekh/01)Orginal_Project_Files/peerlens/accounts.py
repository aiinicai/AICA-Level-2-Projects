"""Local firm reviewer directory; one Windows profile, no remote service.
Legacy professional credentials may be migrated without resetting passwords.
"""
import json, os, hashlib
from pathlib import Path
from datetime import datetime, timezone
from argon2.exceptions import VerificationError, InvalidHashError
from .vault import PH, atomic, strong
from .professional import ProfessionalAuth

def data_root():
    return Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local'/'share')/'PeerLensAssurance'/'Professional'

def key(user): return user.strip().casefold()

def check_user(user):
    user=user.strip()
    if not user or len(user)>100 or user.upper().startswith('DEMO') or any(ord(c)<32 for c in user):raise ValueError('Enter a valid private reviewer ID (1–100 characters).')
    return user

def check_password(password):
    strong(password)
    if password.casefold() in ('demopass','synthetic-demo-passphrase-2026'):raise ValueError('Choose a private password.')

class Accounts:
    def __init__(self,root=None):
        self.root=Path(root) if root is not None else data_root();self.path=self.root/'reviewers.json';self.legacy=self.root/'auth.json'
    def configured(self):return self.path.exists() or self.legacy.exists()
    def _read(self):
        if self.path.exists():
            d=json.loads(self.path.read_text(encoding='utf-8'))
            if d.get('version')!=1 or not isinstance(d.get('users'),dict) or not d.get('validation_reference'):raise ValueError('Reviewer directory is invalid. Contact your administrator.')
            return d
        # Do not rewrite legacy file until authentication succeeds.
        if self.legacy.exists():
            old=ProfessionalAuth(self.legacy).record()
            return {'version':1,'validation_reference':old['validation_reference'],'users':{key(old['user']):{'user':old['user'],'hash':old['hash'],'role':'administrator','active':True}}}
        raise ValueError('Set up the firm administrator first.')
    def _write(self,d):atomic(self.path,json.dumps(d,ensure_ascii=False).encode('utf-8'))
    def setup(self,user,password,reference):
        if self.configured():raise ValueError('Reviewer directory already exists.')
        user=check_user(user);check_password(password);reference=reference.strip()
        if len(reference)<10:raise ValueError('Record the completed independent validation reference (at least 10 characters).')
        self._write({'version':1,'validation_reference':reference,'users':{key(user):{'user':user,'hash':PH.hash(password),'role':'administrator','active':True}}})
    def login(self,user,password):
        if len(password)>256:return None
        try:
            d=self._read();r=d['users'].get(key(user))
            if not r or not r['active'] or not PH.verify(r['hash'],password):return None
            if not self.path.exists():self._write(d)
            return Session(self,r['user'])
        except (OSError,ValueError,KeyError,VerificationError,InvalidHashError):return None
    def _admin(self,actor,password):
        s=self.login(actor,password)
        if not s or s.record()['role']!='administrator':raise ValueError('Administrator authentication required.')
        return self._read()
    def list_users(self,actor):
        d=self._read();r=d['users'].get(key(actor))
        if not r or not r['active'] or r['role']!='administrator':raise ValueError('Administrator access required.')
        return [(v['user'],v['role'],'Active' if v['active'] else 'Disabled') for v in d['users'].values()]
    def add(self,actor,password,user,new_password):
        d=self._admin(actor,password);user=check_user(user);check_password(new_password)
        if key(user) in d['users']:raise ValueError('Reviewer ID already exists. IDs are not reused.')
        d['users'][key(user)]={'user':user,'hash':PH.hash(new_password),'role':'reviewer','active':True};self._write(d)
    def set_active(self,actor,password,user,active):
        d=self._admin(actor,password);r=d['users'].get(key(user))
        if not r or r['role']=='administrator':raise ValueError('Administrator cannot be disabled through this screen.')
        r['active']=bool(active);self._write(d)

class Session:
    def __init__(self,directory,user):self.directory=directory;self.user=user
    def record(self):
        d=self.directory._read();r=d['users'].get(key(self.user))
        if not r or not r['active']:raise ValueError('Reviewer account unavailable.')
        return {'user':r['user'],'role':r['role'],'validation_reference':d['validation_reference']}
    def verify(self,user,password):return key(user)==key(self.user) and self.directory.login(user,password) is not None
    def change(self,old,new):
        if not self.verify(self.user,old):raise ValueError('Incorrect current password.')
        check_password(new);d=self.directory._read();d['users'][key(self.user)]['hash']=PH.hash(new);self.directory._write(d)
    def backup_dir(self):
        p=self.directory.root/'Backups'/hashlib.sha256(key(self.user).encode()).hexdigest()[:24];p.mkdir(parents=True,exist_ok=True);return p
