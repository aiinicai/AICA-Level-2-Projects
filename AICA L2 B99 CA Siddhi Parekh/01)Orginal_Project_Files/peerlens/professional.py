"""Separate, explicitly authorised professional release-candidate workspace."""
import json, os, re
from pathlib import Path
from datetime import datetime, timezone
from argon2.exceptions import VerificationError, InvalidHashError
from .vault import PH, atomic, strong, new_assignment
from .focused import enable_focus
CREATOR = "Created by: CA SIDDHI PAREKH"
VERSION = "1.3.7"

def professional(s):
    return s.project()['mode']=='professional'

def valid_udin(value):
    return bool(re.fullmatch(r'[0-9]{8}[A-Z0-9]{10}',value.upper()))

def valid_identifier(value):
    return bool(re.fullmatch(r'[A-Z]{5}[0-9]{4}[A-Z]',value.upper()) or re.fullmatch(r'CLIENT-[A-Z0-9_-]{1,80}',value.upper()))

class ProfessionalAuth:
    def __init__(self,path=None):
        self.path=Path(path) if path is not None else Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local'/'share')/'PeerLensAssurance'/'Professional'/'auth.json'
    def configured(self):return self.path.exists()
    def record(self):
        d=json.loads(self.path.read_text(encoding='utf-8'))
        if d.get('mode')!='professional' or not d.get('validation_reference'):raise ValueError('Professional validation record missing.')
        return d
    def setup(self,user,password,reference):
        if self.configured():raise ValueError('Professional account already exists.')
        user=user.strip();reference=reference.strip()
        if not user or user.upper().startswith('DEMO') or len(user)>100:raise ValueError('Enter your own reviewer ID (not a demo ID).')
        if len(reference)<10:raise ValueError('Enter the independent regulatory, security and Windows validation reference.')
        strong(password)
        if password.casefold() in ('demopass','synthetic-demo-passphrase-2026'):raise ValueError('Choose a private password.')
        atomic(self.path,json.dumps({'mode':'professional','user':user,'hash':PH.hash(password),'validation_reference':reference,'created_utc':datetime.now(timezone.utc).isoformat()}).encode())
    def verify(self,user,password):
        if len(password)>256:return False
        try:
            d=self.record();return user.strip()==d['user'] and PH.verify(d['hash'],password)
        except (OSError,ValueError,KeyError,VerificationError,InvalidHashError):return False
    def change(self,old,new):
        d=self.record()
        if not self.verify(d['user'],old):raise ValueError('Incorrect current password.')
        strong(new)
        if new.casefold() in ('demopass','synthetic-demo-passphrase-2026'):raise ValueError('Choose a private password.')
        d['hash']=PH.hash(new);atomic(self.path,json.dumps(d).encode())

def blank_professional(reviewer,validation_reference):
    if not reviewer.strip() or len(validation_reference.strip())<10:raise ValueError('Independent validation reference and reviewer required.')
    s=_blank_workspace(reviewer)
    s.log('Professional release-candidate workspace created; reviewer recorded external validation')
    return s

def _blank_workspace(reviewer):
    s=enable_focus(new_assignment('New Practice Unit'))
    with s.db:
        s.db.execute('DELETE FROM audit_event')
        s.db.execute("UPDATE project SET mode='professional',frn='',review_reference='',reviewer_id=?,cycle='Subsequent',scope='HO and branches',established_on=NULL,application_date=NULL,appointment_date=NULL",(reviewer,))
        s.db.execute("UPDATE branch SET assurance_status='unknown'")
        s.db.execute("UPDATE project SET constitution='Partnership'")
    s.confidentiality=False
    return s
