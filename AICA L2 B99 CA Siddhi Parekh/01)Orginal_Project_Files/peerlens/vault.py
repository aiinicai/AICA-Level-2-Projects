"""Offline demo vault. No pickle, no plaintext DB files; authenticated versioned snapshot."""
import os, json, base64, hashlib, hmac, secrets, tempfile, sqlite3, re
from pathlib import Path
from decimal import Decimal
from datetime import datetime, timezone
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from cryptography.exceptions import InvalidTag
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError, VerificationError, InvalidHashError
from .store import Store, DEMO_USER, authenticate
MAGIC=b'PEERLENS\x00DEMO\x01'; PRO_MAGIC=b'PEERLENS\x00PROF\x01'; MAX=100_000_000
FIELDS=('secret','rows','files','mappings','facts','declared','form1','nil','selected','approved','seed','patterns','rep','min_note','age','full_review','history')
PH=PasswordHasher(time_cost=3,memory_cost=65536,parallelism=2)

def atomic(path,data):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(prefix='.peerlens-',dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:f.write(data);f.flush();os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def cloud_warning(path):
    p=Path(path).resolve(); known=[os.getenv(k) for k in ('OneDrive','OneDriveCommercial','OneDriveConsumer')]
    return any(x in str(p).lower() for x in ('onedrive','dropbox','google drive','googledrive','icloud','sharepoint')) or any(k and (p==Path(k).resolve() or Path(k).resolve() in p.parents) for k in known) or str(p).startswith('\\\\')

def strong(password):
    if not 12<=len(password)<=256:raise ValueError('Use a passphrase of 12–256 characters. Keep it in a safe place; there is no recovery.')

class Auth:
    """Local demo password verifier. First launch retains the documented demo password."""
    def __init__(self,path=None):
        base=Path(os.getenv('LOCALAPPDATA') or Path.home()/'.local'/'share')/'PeerLensAssurance'/'Demo'
        self.path=Path(path) if path is not None else base/'auth.json'
    def verify(self,user,password):
        if user.strip()!=DEMO_USER or len(password)>256:return False
        if not self.path.exists():return authenticate(user,password)
        try:return PH.verify(json.loads(self.path.read_text(encoding='utf-8'))['hash'],password)
        except (OSError,ValueError,KeyError,VerificationError,InvalidHashError):return False
    def change(self,old,new):
        if not self.verify(DEMO_USER,old):raise ValueError('Incorrect current password.')
        strong(new);atomic(self.path,json.dumps({'hash':PH.hash(new),'mode':'demo'}).encode())

# Explicit tagged JSON preserves Decimal, tuple keys, sets and bytes without executable deserialisation.
def pack(x):
    if x is None or isinstance(x,(str,int,bool,float)):return x
    if isinstance(x,Decimal):return {'d':str(x)}
    if isinstance(x,bytes):return {'b':base64.b64encode(x).decode()}
    if isinstance(x,tuple):return {'t':[pack(v) for v in x]}
    if isinstance(x,set):return {'s':[pack(v) for v in sorted(x,key=repr)]}
    if isinstance(x,list):return [pack(v) for v in x]
    if isinstance(x,dict):return {'m':[[pack(k),pack(v)] for k,v in x.items()]}
    raise TypeError('Unsupported snapshot value')

def unpack(x):
    if isinstance(x,list):return [unpack(v) for v in x]
    if not isinstance(x,dict):return x
    if set(x)=={'d'}:return Decimal(x['d'])
    if set(x)=={'b'}:return base64.b64decode(x['b'],validate=True)
    if set(x)=={'t'}:return tuple(map(unpack,x['t']))
    if set(x)=={'s'}:return set(map(unpack,x['s']))
    if set(x)=={'m'}:return {unpack(k):unpack(v) for k,v in x['m']}
    raise ValueError('Unknown snapshot type')

def verify_audit(store):
    prev=''
    for r in store.rows('SELECT * FROM audit_event ORDER BY id'):
        msg=json.dumps([prev,r['at_utc'],r['actor_id'],r['action'],r['object_token'],r['detail_redacted']],separators=(',',':')).encode()
        digest=hmac.new(store._audit_key,msg,'sha256').hexdigest()
        if r['previous_digest']!=prev or not hmac.compare_digest(digest,r['digest']):return False
        prev=digest
    return True

def derive(password,salt):
    return Scrypt(salt=salt,length=32,n=2**16,r=8,p=1).derive(password.encode())

def save_project(store,path,password):
    strong(password)
    mode=store.project()['mode']
    if mode not in ('demo','professional'):raise ValueError('Invalid project mode.')
    if mode=='professional' and not getattr(store,'confidentiality',False):raise ValueError('Professional confidentiality declaration required.')
    if not verify_audit(store):raise ValueError('Audit integrity check failed.')
    if mode=='demo' and any(not re.fullmatch(r'DEMO-UDIN-[A-Za-z0-9_-]+',r['udin']) for r in store.engine.rows):raise ValueError('Demo identifiers required.')
    if mode=='professional':
        from .professional import valid_udin
        if not store.engine.partial_intake() and any(not valid_udin(r['udin']) for r in store.engine.rows):raise ValueError('Invalid professional identifier.')
    store.db.commit()
    state={'version':1,'mode':mode,'db':store.db.serialize(),'audit_key':store._audit_key,'engine':{k:getattr(store.engine,k) for k in FIELDS},'retention_days':getattr(store,'retention_days',90),'confidentiality':getattr(store,'confidentiality',False),'saved_utc':datetime.now(timezone.utc).isoformat(),'selection_only':bool(getattr(store.engine,'focused',False)),'requested':int(getattr(store.engine,'requested',0)),'selection_rule_revision':getattr(store.engine,'selection_rule_revision',''),'mapping_keys':store.engine._mapping_keys() if getattr(store.engine,'focused',False) else []}
    payload=json.dumps(pack(state),ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
    if len(payload)>MAX:raise ValueError('Project exceeds the 100 MB encrypted snapshot safety limit.')
    salt=secrets.token_bytes(16);nonce=secrets.token_bytes(12);header=(MAGIC if mode=='demo' else PRO_MAGIC)+salt+nonce
    atomic(path,header+AESGCM(derive(password,salt)).encrypt(nonce,payload,header))

def load_project(path,password,expected_mode='demo'):
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>MAX+128:raise ValueError('Invalid or oversized project.')
    raw=p.read_bytes();magic=MAGIC if expected_mode=='demo' else PRO_MAGIC if expected_mode=='professional' else b'INVALID';n=len(magic)
    if not raw.startswith(magic) or len(raw)<n+44:raise ValueError('Not a PeerLens project for this workspace mode.')
    if not 1<=len(password)<=256:raise ValueError('Invalid passphrase.')
    try:payload=AESGCM(derive(password,raw[n:n+16])).decrypt(raw[n+16:n+28],raw[n+28:],raw[:n+28])
    except InvalidTag:raise ValueError('Incorrect passphrase or damaged/tampered project.') from None
    d=unpack(json.loads(payload))
    if d['version']!=1 or d['mode']!=expected_mode or set(d['engine'])!=set(FIELDS):raise ValueError('Unsupported project format.')
    s=Store()
    try:
        s.db.deserialize(d['db']);s.db.execute('PRAGMA foreign_keys=ON');s.db.execute('PRAGMA trusted_schema=OFF');s.db.execute('PRAGMA temp_store=MEMORY')
        if s.db.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or s.db.execute('PRAGMA foreign_key_check').fetchone() or s.project()['mode']!=expected_mode:raise ValueError('Invalid project database.')
        s._audit_key=d['audit_key']
        if d.get('selection_only'):
            from .focused import FocusedEngine
            s.engine=FocusedEngine(s);s.engine.requested=int(d.get('requested',0))
        for k,v in d['engine'].items():setattr(s.engine,k,v)
        if d.get('selection_only'):s.engine.mapping_keys=d.get('mapping_keys',[])
        if expected_mode=='demo' and any(not re.fullmatch(r'DEMO-UDIN-[A-Za-z0-9_-]+',r['udin']) for r in s.engine.rows):raise ValueError('Non-demo data rejected.')
        if expected_mode=='professional':
            from .professional import valid_udin
            if not d.get('selection_only') or not d.get('confidentiality') or (not s.engine.partial_intake() and any(not valid_udin(r['udin']) for r in s.engine.rows)):raise ValueError('Invalid professional workspace.')
        if not verify_audit(s):raise ValueError('Audit integrity check failed.')
        if s.engine.partial_intake():
            from .revised_selection import REVISION, EXTRA_PATTERNS
            s.engine.selection_rule_revision=d.get('selection_rule_revision','legacy')
            for pat in EXTRA_PATTERNS:
                if pat not in s.engine.patterns:s.engine.patterns.append(pat)
            if s.engine.selection_rule_revision!=REVISION:
                s.engine.approved=False;s.engine.rep=''
        if s.engine.approved and (not s.engine.selected or any(r[2] in ('Pending','Unmet') for r in s.engine.results())):raise ValueError('Stored approval does not revalidate.')
        s.retention_days=int(d['retention_days']);s.confidentiality=bool(d['confidentiality']);s.saved_utc=d['saved_utc'];return s
    except Exception:s.db.close();raise

def new_assignment(name):
    if not name.strip():raise ValueError('Enter a fictional Practice Unit name.')
    s=Store()
    with s.db:
        s.db.execute('DELETE FROM demo_fixture');s.db.execute('DELETE FROM partner_branch');s.db.execute('DELETE FROM partner');s.db.execute('DELETE FROM branch WHERE is_ho=0');s.db.execute("UPDATE branch SET name='Head Office',address='',assurance_status='unknown'");s.db.execute("UPDATE demo_branch SET city='',state='',head='',staff=0");s.db.execute('DELETE FROM financial_fact');s.db.execute('DELETE FROM demo_financial');s.db.execute("UPDATE demo_profile SET value=''");s.db.execute("UPDATE project SET pu_name=?,frn='DEMO-FRN',established_on=NULL,review_reference='DEMO-NEW',confidentiality_confirmed=0,eligibility_confirmed=0",(name.strip(),));s.audit('New fictional assignment created')
    return s
