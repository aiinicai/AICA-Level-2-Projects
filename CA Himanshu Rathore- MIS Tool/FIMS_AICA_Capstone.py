# -*- coding: utf-8 -*-
"""FIMS — Financial Intelligence & MIS | AICA Level 2 Capstone Edition.
Adapted from the supplied financial reporting tool. Python 3.10+.
First run installs missing required libraries automatically using pip (internet required).
Run: python FIMS_AICA_Capstone.py   |   --self-test (no GUI required)
All working data lives in RAM; no login, database files, backups or logs.
Optional explicit report exports create files at a user-selected destination.
Synthetic demonstration records are fictional; no client data is bundled.
"""
import sys, os, ctypes, sqlite3, tempfile, json, uuid, hmac, hashlib, shutil
from pathlib import Path
from datetime import datetime, timezone
from contextlib import contextmanager
import struct, time, threading, queue, zipfile, html, textwrap, io
import gc, faulthandler

VERSION='1.0.1-capstone'
MAGIC=b'FIMS-DPAPI-V2\0'

def dpapi(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def key(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def now(): return datetime.datetime.now(timezone.utc).isoformat()
def atomic(path,data):
    return atomic_parts(path,(data,))

def atomic_parts(path,parts):
    path=Path(path); path.parent.mkdir(parents=True,exist_ok=True)
    fd,tmp=tempfile.mkstemp(dir=path.parent)
    try:
        with os.fdopen(fd,'wb') as f:
            for data in parts:f.write(data)
            f.flush(); os.fsync(f.fileno())
        os.replace(tmp,path)
    finally:
        if os.path.exists(tmp): os.unlink(tmp)

SCHEMA='''
PRAGMA foreign_keys=ON;
CREATE TABLE IF NOT EXISTS metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS snapshots(id TEXT PRIMARY KEY,company TEXT NOT NULL,start TEXT NOT NULL,end TEXT NOT NULL,created TEXT NOT NULL,source TEXT NOT NULL,status TEXT NOT NULL, digest TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS raw(snapshot TEXT REFERENCES snapshots(id),kind TEXT,payload BLOB,PRIMARY KEY(snapshot,kind));
CREATE TABLE IF NOT EXISTS ledgers(snapshot TEXT REFERENCES snapshots(id),name TEXT,parent TEXT,opening TEXT,closing TEXT,PRIMARY KEY(snapshot,name));
CREATE TABLE IF NOT EXISTS vouchers(snapshot TEXT REFERENCES snapshots(id),uid TEXT,date TEXT,type TEXT,number TEXT,party TEXT,narration TEXT,cancelled INTEGER,optional INTEGER, digest TEXT,PRIMARY KEY(snapshot,uid));
CREATE TABLE IF NOT EXISTS entries(snapshot TEXT,uid TEXT,seq INTEGER,ledger TEXT,amount TEXT,PRIMARY KEY(snapshot,uid,seq),FOREIGN KEY(snapshot,uid) REFERENCES vouchers(snapshot,uid));
CREATE TABLE IF NOT EXISTS stock(snapshot TEXT REFERENCES snapshots(id),name TEXT,parent TEXT,quantity TEXT,closing_value TEXT,PRIMARY KEY(snapshot,name));
CREATE TABLE IF NOT EXISTS issues(id TEXT PRIMARY KEY,snapshot TEXT REFERENCES snapshots(id),category TEXT,detail TEXT,ref TEXT,status TEXT,remarks TEXT,owner TEXT,created TEXT);
CREATE TABLE IF NOT EXISTS audit(seq INTEGER PRIMARY KEY,at TEXT,actor TEXT,event TEXT,detail TEXT,previous TEXT,mac TEXT);
CREATE TABLE IF NOT EXISTS reports(id TEXT PRIMARY KEY,snapshot TEXT REFERENCES snapshots(id),created TEXT,model TEXT);
CREATE TABLE IF NOT EXISTS statement_imports(id TEXT PRIMARY KEY,snapshot TEXT REFERENCES snapshots(id),created TEXT,source TEXT,rows TEXT);
CREATE TABLE IF NOT EXISTS adjustments(id TEXT PRIMARY KEY,snapshot TEXT REFERENCES snapshots(id),description TEXT,source TEXT,expected TEXT,recorded TEXT,ca TEXT,management TEXT,created TEXT);
'''
class Vault:
    """A new, isolated SQLite session; no database filename or disk checkpoint."""
    def __init__(self, *args, **kwargs):
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('PRAGMA temp_store=MEMORY; PRAGMA journal_mode=MEMORY; PRAGMA foreign_keys=ON;')
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO metadata VALUES('schema','1')")
        self.db.commit()
        ensure_client_schema(self.db)
        self._mutex = threading.RLock()
        self.closed = False
        self.disk_mode = False
        self.portable_session = None
    @contextmanager
    def transaction(self):
        with self._mutex:
            if self.closed or self.db.in_transaction:
                raise RuntimeError('Session closed or transaction already active.')
            with self.db:
                yield self.db
    def log(self, event, detail=''):
        prev = self.db.execute('SELECT mac FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
        previous = prev[0] if prev else ''
        at = now()
        payload = json.dumps([at, 'Session user', event, detail, previous], ensure_ascii=False)
        checksum = hashlib.sha256(payload.encode()).hexdigest()
        self.db.execute('INSERT INTO audit(at,actor,event,detail,previous,mac) VALUES(?,?,?,?,?,?)',
                        (at,'Session user',event,detail,previous,checksum))
    def save(self):
        # Compatibility shim: commits remain strictly in memory.
        return None
    def backup(self, *args, **kwargs):
        raise RuntimeError('Backups are disabled in the capstone edition.')
    def close(self):
        with self._mutex:
            if not self.closed:
                self.db.close()
                self.closed = True

"""Fixed export templates only. No user-supplied TDL or XML execution."""
import ipaddress, http.client, datetime, re, codecs, socket, xml.etree.ElementTree as E
class NoDTD(E.TreeBuilder):
    def doctype(self,*args): raise ValueError('DTD and XML entities are prohibited')

MAX=128*1024*1024
COLLECTIONS={'companies':('Company','Name,GUID'), 'groups':('Group','Name,Parent'), 'ledgers':('Ledger','Name,Parent,OpeningBalance,ClosingBalance'), 'vouchers':('Voucher','GUID,MasterID,AlterID,Date,VoucherTypeName,VoucherNumber,PartyLedgerName,Narration,IsCancelled,IsOptional,AllLedgerEntries.*'), 'stock':('StockItem','Name,Parent,OpeningValue,ClosingBalance,ClosingValue')}
REPORTS={'trial_balance':'Trial Balance','profit_loss':'Profit and Loss','balance_sheet':'Balance Sheet','stock_summary':'Stock Summary'}
REPORT_ALIASES={'profit_loss':('Profit and Loss','Profit & Loss A/c')}
CORE_KINDS=frozenset(('groups','ledgers','vouchers','stock','trial_balance'))
OPTIONAL_KINDS=frozenset(REPORTS)-CORE_KINDS

class TallyRejected(ValueError):
    pass

class ExtractionResult(dict):
    def __init__(self):
        super().__init__(); self.unavailable={}; self.report_names={}; self.roots={}; self.diagnostics={}; self.verification="full"; self.reviewed_reports={}; self.inconsistent={}

def request_xml(kind,company='',start='',end='',*,report_name=None):
    if kind not in COLLECTIONS and kind not in REPORTS: raise ValueError('Export not allowed')
    if report_name is not None and (kind not in REPORTS or report_name not in REPORT_ALIASES.get(kind,(REPORTS[kind],))): raise ValueError('Report name not allowlisted')
    if kind!='companies':
        if not company.strip(): raise ValueError('Company required')
        if datetime.date.fromisoformat(start)>datetime.date.fromisoformat(end): raise ValueError('Invalid period')
    root=E.Element('ENVELOPE'); h=E.SubElement(root,'HEADER')
    for k,v in [('VERSION','1'),('TALLYREQUEST','Export'),('TYPE','Collection' if kind in COLLECTIONS else 'Data'),('ID','FIMS_'+kind if kind in COLLECTIONS else (report_name or REPORTS[kind]))]: E.SubElement(h,k).text=v
    desc=E.SubElement(E.SubElement(root,'BODY'),'DESC'); sv=E.SubElement(desc,'STATICVARIABLES'); E.SubElement(sv,'SVEXPORTFORMAT').text='$$SysName:XML'
    if company: E.SubElement(sv,'SVCURRENTCOMPANY').text=company
    for k,v in [('SVFROMDATE',start),('SVTODATE',end)]:
        if v: E.SubElement(sv,k,TYPE='Date').text=v.replace('-','')
    if kind in ('trial_balance','profit_loss','balance_sheet'): E.SubElement(sv,'EXPLODEFLAG').text='Yes'
    if kind in COLLECTIONS:
        typ,fetch=COLLECTIONS[kind]; col=E.SubElement(E.SubElement(E.SubElement(desc,'TDL'),'TDLMESSAGE'),'COLLECTION',NAME='FIMS_'+kind,ISMODIFY='No'); E.SubElement(col,'TYPE').text=typ; E.SubElement(col,'NATIVEMETHOD').text=fetch
    return E.tostring(root,encoding='utf-8')
# Tally sometimes emits XML 1.0-forbidden C0 references (notably &#4; for
# system names such as Primary). Keep original bytes in encrypted snapshots.
# Only the parsing view is repaired; printable Unicode control pictures retain
# the presence and identity of the invalid characters instead of deleting text.
_XML_CONTROL = re.compile(r'<!--[\s\S]*?-->|<!\[CDATA\[[\s\S]*?\]\]>|<\?[\s\S]*?\?>|&#(?:[0-9]+|x[0-9a-fA-F]+);|[\x00-\x08\x0b\x0c\x0e-\x1f]')
_C0_INVALID = frozenset(range(32)) - {9, 10, 13}

def xml_text(raw):
    """Decode strictly, respecting BOM and declared XML encoding."""
    if isinstance(raw,str): return raw
    if raw.startswith((codecs.BOM_UTF32_LE,codecs.BOM_UTF32_BE)): return raw.decode('utf-32')
    if raw.startswith((codecs.BOM_UTF16_LE,codecs.BOM_UTF16_BE)): return raw.decode('utf-16')
    if raw.startswith(codecs.BOM_UTF8): return raw.decode('utf-8-sig')
    if raw[:4]==b'\x00\x00\x00<': return raw.decode('utf-32-be')
    if raw[:4]==b'<\x00\x00\x00': return raw.decode('utf-32-le')
    if raw[:2]==b'\x00<': return raw.decode('utf-16-be')
    if raw[:2]==b'<\x00': return raw.decode('utf-16-le')
    declaration=re.match(br'^<\?xml\s+[^?]*?encoding\s*=\s*["\']([A-Za-z0-9._-]+)["\']',raw[:1024],re.I)
    encoding=declaration.group(1).decode('ascii') if declaration else 'utf-8'
    return raw.decode(encoding,errors='strict')

def xml_preview(raw):
    try: return xml_text(raw)[:2000000]
    except (UnicodeError,LookupError): return raw[:2000000].decode('utf-8',errors='replace')

def repair_tally_xml(raw):
    count=0
    def substitute(match):
        nonlocal count
        token=match.group(0)
        if token.startswith(('<!--','<![CDATA[','<?')): return token
        if token.startswith('&#'):
            hexref=token.startswith('&#x')
            digits=token[3:-1] if hexref else token[2:-1]
            digits=digits.lstrip('0') or '0'
            # Only C0 controls qualify; leave other invalid references to fail.
            if len(digits)>2: return token
            cp=int(digits,16 if hexref else 10)
        else: cp=ord(token)
        if cp not in _C0_INVALID: return token
        count+=1
        return chr(0x2400+cp)
    cleaned=_XML_CONTROL.sub(substitute,xml_text(raw))
    return cleaned,count

def parse(raw, diagnostics=None):
    count=0
    try:
        root=E.fromstring(raw,parser=E.XMLParser(target=NoDTD()))
    except E.ParseError as first:
        if not str(first).startswith(('reference to invalid character number','not well-formed (invalid token)')): raise
        cleaned,count=repair_tally_xml(raw)
        if not count: raise
        # Strict second parse; no recovery mode, no DTD/entity support, no
        # acceptance of truncated XML or unrecognised malformed references.
        root=E.fromstring(cleaned,parser=E.XMLParser(target=NoDTD()))
    errors=[' '.join(''.join(x.itertext()).split()) for x in root.iter('LINEERROR')]
    errors=[x for x in errors if x]
    if errors: raise TallyRejected('Tally rejected export: '+ ' | '.join(errors)[:500])
    if root.tag not in ('ENVELOPE','RESPONSE'): raise ValueError('Unexpected Tally response')
    if any((x.text or '').strip()=='0' for x in root.iter('STATUS')): raise TallyRejected('Tally returned STATUS 0 (no detailed error message)')
    if diagnostics is not None: diagnostics['control_characters']=count
    return root
class ExtractionCancelled(Exception):
    pass

class Connector:
    # Socket read timeout is an inactivity limit, not a limit on the full job.
    # Fast mode makes one export pass; full verification is optional.
    KINDS=('groups','ledgers','vouchers','stock','trial_balance','profit_loss','balance_sheet','stock_summary')
    LABELS={'companies':'Company discovery','groups':'Accounting groups','ledgers':'Ledger balances','vouchers':'Vouchers','stock':'Stock items','trial_balance':'Trial balance','profit_loss':'Profit & loss','balance_sheet':'Balance sheet','stock_summary':'Stock summary'}
    def __init__(self,host,port=9000,timeout=180,*,connect_timeout=10,retries=1,retry_delay=2,progress=None,cancel_event=None,timing=None):
        if host=='localhost': host='127.0.0.1'
        ip=ipaddress.ip_address(host); allowed=[ipaddress.ip_network(x) for x in ['127.0.0.0/8','10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','::1/128','fc00::/7']]
        if not any(ip in n for n in allowed): raise ValueError('Use an authorised private LAN IP or localhost')
        self.host=str(ip); self.port=int(port); self.timeout=float(timeout)
        self.connect_timeout=float(connect_timeout); self.retries=int(retries); self.retry_delay=float(retry_delay)
        if not 1<=self.port<=65535 or not 1<=self.timeout<=3600 or not 1<=self.connect_timeout<=120 or not 0<=self.retries<=2 or not 0<=self.retry_delay<=120:
            raise ValueError('Invalid connection settings: read timeout must be 1–3600 seconds')
        self.progress=progress or (lambda message:None)
        self.cancel_event=cancel_event or threading.Event()
        self._socket_lock=threading.Lock(); self._active_socket=None
        self.timing=timing or (lambda stage,started:None);self._report_preferences={};self._scope="";self._discovered=None
    def check_cancel(self):
        if self.cancel_event.is_set(): raise ExtractionCancelled('Extraction cancelled. No new snapshot saved.')
    def cancel(self):
        self.cancel_event.set()
        # Interrupt a blocked HTTP read without touching Tally records. The
        # worker owns the connection and closes it in its own finally block.
        with self._socket_lock:
            if self._active_socket is not None:
                try:self._active_socket.shutdown(socket.SHUT_RDWR)
                except OSError:pass
    def _notify(self,message):
        self.progress((self._scope+" | " if self._scope else "")+message)
        # Log only fixed phase names, not company names, values, or XML.
        phase=re.match(r'(Fetch|Verify) (\d+/\d+) \| ([^|]+)',message)
        if phase:
            label=phase[3].strip();state='validating XML' if 'validating XML' in message else 'receiving data' if 'receiving ' in message else 'waiting for response' if 'waiting' in message else 'request'
            runtime_event(f'Tally {phase[1]} {phase[2]} | {label} | {state}')
        elif message.startswith(('Preparing ','Saving encrypted','Creating encrypted backup','Starting comparative','Saved period','Waiting for accounting')):
            runtime_event(message)
    def fetch(self,kind,company='',start='',end='',*,stage='',report_name=None):
        data=request_xml(kind,company,start,end,report_name=report_name)
        label=(stage+' | ' if stage else '')+self.LABELS[kind]+(f' [{report_name}]' if report_name else '')
        transient=(TimeoutError,ConnectionError,http.client.RemoteDisconnected,http.client.IncompleteRead)
        for attempt in range(self.retries+1):
            self.check_cancel()
            prefix=f'{label} | attempt {attempt+1}/{self.retries+1}'
            c=http.client.HTTPConnection(self.host,self.port,timeout=self.connect_timeout)
            phase='connecting'; received=0; failure=None; r=None; started=time.perf_counter(); outcome='failed'; self._last_root=None; self._last_diag={}
            try:
                self._notify(prefix+' — connecting to local Tally server')
                c.connect()
                with self._socket_lock:self._active_socket=c.sock
                self.check_cancel(); c.sock.settimeout(self.timeout)
                phase='sending export request'
                c.request('POST','/',data,{'Content-Type':'text/xml; charset=utf-8','Connection':'close','Accept-Encoding':'identity'})
                phase='waiting for Tally to generate the report'
                self._notify(prefix+f' — waiting for Tally (read timeout {self.timeout:g}s)')
                r=c.getresponse(); self.timing(f'Tally {kind} response headers',started); self.check_cancel()
                if r.status!=200: raise ValueError(f'{label}: Tally HTTP status {r.status}. No snapshot saved.')
                if r.length is not None and r.length>MAX: raise ValueError(f'{label}: Response exceeds 128 MiB; use a smaller reporting period.')
                phase='receiving report data'; buf=bytearray(); last_progress=0.0
                while True:
                    self.check_cancel()
                    # read1 returns available bytes rather than waiting for an
                    # entire large buffer. HTTP framing is still checked below.
                    block=r.read1(min(256*1024,MAX+1-len(buf)))
                    if not block:
                        if r.length not in (None,0): raise http.client.IncompleteRead(b'',r.length)
                        break
                    buf.extend(block); received=len(buf)
                    if received>MAX: raise ValueError(f'{label}: Response exceeds 128 MiB; use a smaller reporting period.')
                    tick=time.monotonic()
                    if tick-last_progress>=2:
                        if received>=16*1024*1024:memory_guard(received*4,'Receiving Tally XML')
                        self._notify(prefix+f' — receiving {received/1048576:.1f} MiB');last_progress=tick
                self.check_cancel(); memory_guard(received*5,'Validating Tally XML');raw=bytes(buf); del buf
                self.timing(f'Tally {kind} transfer ({received/1048576:.1f} MiB)',started)
                self._notify(prefix+f' — validating XML ({received/1048576:.1f} MiB)'); parse_started=time.perf_counter()
                try:
                    diag={}; self._last_root=parse(raw,diag); self._last_diag=diag
                except TallyRejected as exc: raise TallyRejected(f'{label}: {exc}') from exc
                except (E.ParseError,UnicodeError,ValueError,LookupError) as exc:
                    raise ValueError(f'{label}: {exc}. No snapshot saved; the original Tally records were not modified.') from exc
                self.timing(f'Tally {kind} XML validation',parse_started);self.check_cancel();outcome='success'; return raw
            except transient as exc:
                self.check_cancel(); failure=exc
            except OSError as exc:
                self.check_cancel()
                # Network unreachable / host unreachable are retryable. Other
                # OS errors are not automatically retried.
                if getattr(exc,'errno',None) not in (101,113,10051,10065): raise
                failure=exc
            finally:
                with self._socket_lock:self._active_socket=None
                if r is not None:r.close()
                c.close()
                self.timing(f'Tally {kind} {outcome} ({phase}, attempt {attempt+1})',started)
            if failure is not None:
                self.check_cancel()
                reason='timed out' if isinstance(failure,TimeoutError) else 'connection interrupted'
                limit=self.connect_timeout if phase=='connecting' else self.timeout
                details=f'{label}: {reason} while {phase} (attempt {attempt+1}/{self.retries+1}, timeout {limit:g}s, received {received/1048576:.1f} MiB).'
                # Do not repeat an already submitted export automatically: Tally may
                # still be processing it even after the HTTP client times out.
                if attempt==self.retries or phase!='connecting':
                    raise ValueError(details+' No automatic repeat of a submitted export. Check Tally is open and responsive; if it is still processing, wait for Tally to finish before explicitly retrying. Increase Read timeout for legitimate large reports. No incomplete snapshot will be saved without review.') from failure
                self._notify(details+f' Retrying connection only in {self.retry_delay:g}s.')
                if self.cancel_event.wait(self.retry_delay):self.check_cancel()
        raise RuntimeError('Unexpected extraction retry state')
    def companies(self,stage=''):
        raw=self.fetch('companies',stage=stage);root=self._last_root if self._last_root is not None else parse(raw)
        names=sorted({name(x) for x in root.iter('COMPANY') if name(x)});self._last_root=None;self._discovered=names;return names
    def fetch_report(self,kind,company,start,end,stage):
        if kind not in REPORTS:
            return self.fetch(kind,company,start,end,stage=stage),None
        failures=[]
        aliases=list(REPORT_ALIASES.get(kind,(REPORTS[kind],)));preferred=self._report_preferences.get(kind)
        if preferred in aliases:aliases.remove(preferred);aliases.insert(0,preferred)
        for report_name in aliases:
            self.check_cancel()
            try:
                raw=self.fetch(kind,company,start,end,stage=stage,report_name=report_name);self._report_preferences[kind]=report_name;return raw,report_name
            except TallyRejected as exc:
                failures.append(str(exc)); self._notify(str(exc)+' — checking available report names')
        raise TallyRejected(' | '.join(failures))
    def extract(self,company,start,end,*,allow_limited=False,verify=True,review=None):
        if company not in (self._discovered if self._discovered is not None else self.companies('Preflight')): raise ValueError('Company not found in discovery response; confirm authorised company first.')
        first=ExtractionResult(); first.verification='full' if verify else 'single-pass'
        for index,k in enumerate(self.KINDS,1):
            while True:
                self.check_cancel(); self._last_root=None; self._last_diag={}
                try:
                    first[k],report_name=self.fetch_report(k,company,start,end,f'Fetch {index}/{len(self.KINDS)}')
                    if report_name: first.report_names[k]=report_name
                    if self._last_root is not None:
                        first.diagnostics[k]=self._last_diag
                        if k in ('ledgers','stock') and len(first[k])<=8*1024*1024:first.roots[k]=self._last_root
                    self._last_root=None
                    break
                except (ValueError,OSError,http.client.HTTPException) as exc:
                    self.check_cancel()
                    if review:
                        decision=review('Report unavailable',self.LABELS[k],str(exc))
                    elif allow_limited and k in OPTIONAL_KINDS and isinstance(exc,TallyRejected): decision='accept'
                    else: raise
                    if decision=='retry': continue
                    if decision!='accept': raise ExtractionCancelled('Extraction cancelled by user. No new snapshot saved.')
                    first.unavailable[k]=str(exc); first.reviewed_reports[k]='Accepted unavailable; report not used'
                    self._notify(self.LABELS[k]+' unavailable — explicitly accepted limited coverage'); break
        if not first: raise ValueError('No readable report was retrieved. No snapshot can be saved.')
        if verify:
            for index,k in enumerate(self.KINDS,1):
                self.check_cancel()
                if k not in first: continue
                while True:
                    try:
                        first.roots.pop(k,None)
                        checked=self.fetch(k,company,start,end,stage=f'Verify {index}/{len(self.KINDS)}',report_name=first.report_names.get(k))
                        same=checked==first[k];del checked
                        if same and self._last_root is not None and k in ('ledgers','stock') and len(first[k])<=8*1024*1024:first.roots[k]=self._last_root
                        self._last_root=None
                        if not same:
                            raise ValueError('Report changed between reads; concurrent changes or non-stable export format possible.')
                        break
                    except (ValueError,OSError,http.client.HTTPException) as exc:
                        self.check_cancel()
                        if not review: raise
                        decision=review('Verification exception',self.LABELS[k],str(exc))
                        if decision=='retry': continue
                        if decision!='accept': raise ExtractionCancelled('Extraction cancelled by user. No new snapshot saved.')
                        first.inconsistent[k]=str(exc); first.reviewed_reports[k]='Accepted verification exception; first response retained, unverified'; break
        self._last_root=None; self.check_cancel(); self._notify(f'{len(first)}/8 exports fetched — preparing local exception review')
        return first

def name(x):
    for v in (x.attrib.get('NAME'),x.findtext('NAME'),x.findtext('LANGUAGENAME.LIST/NAME.LIST/NAME'),x.findtext('NAME.LIST/NAME')):
        if v and v.strip(): return v.strip()
    return ''

"""Conservative financial calculations. Tally signed ledger values are retained.
No automatic tax treatment or guessed stock valuation.
"""
from decimal import Decimal, InvalidOperation
import hashlib, uuid, json, datetime
D=Decimal

def money(v):
    if v is None or not str(v).strip(): return None
    x=D(str(v).strip().replace(',',''))
    if not x.is_finite(): raise ValueError('Non-finite amount')
    return x

def tally_amount_node(node):
    """Tally explicit empty amount cell denotes no amount; absent field is unknown.
    Negative signed values are valid debit balances. Explicit Dr/Cr suffixes
    are supported for ledger exports; report columns separately specify sides.
    """
    if node is None:return None
    if len(node):return None
    text=(node.text or '').strip()
    if not text:return D(0)
    text=text.replace('−','-').replace('₹','').strip()
    m=re.fullmatch(r'(.+?)\s*(Dr|Cr)\.?',text,re.I)
    if m:
        v=money(m.group(1));return -abs(v) if m.group(2).lower()=='dr' else abs(v)
    if text.startswith('(') and text.endswith(')'):text='-'+text[1:-1]
    return money(text)

def amount(x): return None if x is None else str(x)
def digest(b): return hashlib.sha256(b).hexdigest()
def canonical(x):
    import xml.etree.ElementTree as E
    return E.tostring(x,encoding='utf-8')
def issue(db,sid,category,detail,ref=''):
    db.execute('INSERT INTO issues VALUES(?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex,sid,category,detail,ref,'Identified','','',now()))
def prepare_snapshot(raw,start,end,progress=None,cancel=None):
    """Stage normalized rows without database writes; raw responses are unchanged."""
    progress=progress or (lambda message:None); cancel=cancel or (lambda:None)
    if datetime.date.fromisoformat(start)>datetime.date.fromisoformat(end): raise ValueError('Invalid period')
    required=set(Connector.KINDS); missing=required-set(raw); unavailable=getattr(raw,'unavailable',{})
    if not raw or set(raw)-required or set(unavailable)!=missing or any(not str(v).strip() for v in unavailable.values()): raise ValueError('Incomplete export set without explicit coverage information')
    plan={'rows':[], 'warnings':[], 'diagnostics':{}, 'groups':{}}
    def warn(category,detail,ref): plan['warnings'].append((category,detail,ref))
    def stage(kind,index,row,entries,flags,ref,raw_only=False):
        category=' / '.join(sorted(set(code for code,_ in flags))) if flags else ''
        detail='; '.join(text for _,text in flags)
        key=kind+' | '+category if category else ''
        if key:
            g=plan['groups'].setdefault(key,{'count':0,'samples':[],'raw_only':False})
            g['count']+=1; g['raw_only']|=raw_only
            if len(g['samples'])<8:g['samples'].append(ref+' — '+detail)
        plan['rows'].append((kind,row,entries,key,ref,detail,raw_only))
    def numeric(v,field,flags):
        try:return amount(money(v))
        except (ValueError,InvalidOperation):
            flags.append(('Invalid amount',field+' could not be parsed; value withheld'));return None
    def unique(original,seen,reserved,kind,i,flags):
        if not original:flags.append(('Unnamed '+kind,'Name/identifier absent; synthetic local reference only'))
        elif original in seen:flags.append(('Duplicate '+kind,'Repeated source name/identifier: '+original))
        else:seen.add(original);return original
        candidate=f'[FIMS unresolved {kind} #{i}]'
        while candidate in seen or candidate in reserved:candidate+='*'
        seen.add(candidate);return candidate
    for kind in raw:
        cancel();progress('Preparing '+Connector.LABELS[kind]+' locally')
        diag=getattr(raw,'diagnostics',{}).get(kind,{})
        root=getattr(raw,'roots',{}).pop(kind,None)
        if root is None and (kind in ('ledgers','vouchers','stock') or 'control_characters' not in diag):
            memory_guard(len(raw[kind])*4,'Normalizing '+kind);root=parse(raw[kind],diag)
        plan['diagnostics'][kind]=diag
        if kind not in ('ledgers','vouchers','stock'):continue
        tag={'ledgers':'LEDGER','vouchers':'VOUCHER','stock':'STOCKITEM'}[kind]
        records=[x for x in root.iter(tag) if any((y.text or '').strip() for y in x.iter() if len(y)==0) or (x.get('NAME') or '').strip()];seen=set()
        ident=lambda x: (x.findtext('GUID') or x.findtext('MASTERID') or '').strip() if kind=='vouchers' else name(x)
        reserved={ident(x) for x in records}
        if not records:warn('Completeness','No '+kind+' returned; verify company, period and export',kind)
        for i,x in enumerate(records,1):
            if i%1000==0:cancel();progress(f'Preparing {Connector.LABELS[kind]}: {i:,}/{len(records):,} records')
            flags=[]; original=ident(x);ref=f'{kind} XML record #{i}'+(' | '+original if original else '')
            if kind=='ledgers':
                # Ignore empty collection schema placeholders, not real named masters.
                if not original and all(x.find(t) is None or not (x.findtext(t) or '').strip() for t in ('PARENT','OPENINGBALANCE','CLOSINGBALANCE')):continue
                n=unique(original,seen,reserved,'ledger',i,flags)
                def balance_field(tag,label):
                    try:return amount(tally_amount_node(x.find(tag)))
                    except (ValueError,InvalidOperation):flags.append(('Invalid amount',label+' could not be parsed; value withheld'));return None
                op=balance_field('OPENINGBALANCE','Opening balance');cl=balance_field('CLOSINGBALANCE','Closing balance')
                if cl is None:flags.append(('Missing balance','Closing balance unavailable'))
                if 'suspense' in n.casefold() and cl is not None and D(cl)!=0:warn('Suspense','Non-zero suspense ledger',ref)
                stage(kind,i,(n,x.findtext('PARENT') or '',op,cl),[],flags,ref)
            elif kind=='stock':
                if not original and all(not (x.findtext(t) or '').strip() for t in ('PARENT','OPENINGVALUE','CLOSINGVALUE','CLOSINGBALANCE')):continue
                n=unique(original,seen,reserved,'stock item',i,flags);qty=x.findtext('CLOSINGBALANCE');val=numeric(x.findtext('CLOSINGVALUE'),'Closing value',flags)
                if qty and qty.strip().startswith('-'):warn('Negative stock','Negative quantity reported by Tally',ref)
                stage(kind,i,(n,x.findtext('PARENT') or '',qty,val),[],flags,ref)
            else:
                if not original and not any((x.findtext(t) or '').strip() for t in ('DATE','VOUCHERNUMBER','PARTYLEDGERNAME','NARRATION')) and not any((e.findtext('LEDGERNAME') or '').strip() or (e.findtext('AMOUNT') or '').strip() for e in x.findall('ALLLEDGERENTRIES.LIST')+x.findall('LEDGERENTRIES.LIST')):continue
                uid=unique(original,seen,reserved,'voucher identifier',i,flags);dt=x.findtext('DATE') or '';raw_only=False
                try:
                    if len(dt)!=8 or not dt.isascii() or not dt.isdigit():raise ValueError('Invalid voucher date')
                    dt=datetime.date(int(dt[:4]),int(dt[4:6]),int(dt[6:])).isoformat()
                except ValueError:flags.append(('Invalid voucher date','Date cannot be validated; original XML only'));raw_only=True
                if not raw_only and not start<=dt<=end:flags.append(('Voucher outside period','Outside selected period; original XML only'));raw_only=True
                canc=int((x.findtext('ISCANCELLED') or '').lower()=='yes');opt=int((x.findtext('ISOPTIONAL') or '').lower()=='yes'); es=[];vals=[]
                for j,e in enumerate(x.findall('ALLLEDGERENTRIES.LIST') or x.findall('LEDGERENTRIES.LIST')):
                    if not (e.findtext('LEDGERNAME') or '').strip() and not (e.findtext('AMOUNT') or '').strip() and not any(y.tag in ('BILLALLOCATIONS.LIST','INVENTORYALLOCATIONS.LIST','COSTCENTREALLOCATIONS.LIST') and any((z.text or '').strip() for z in y.iter() if len(z)==0) for y in e):continue
                    amt=numeric(e.findtext('AMOUNT'),f'Entry {j+1} amount',flags);ledger=e.findtext('LEDGERNAME') or '';amt='0' if amt is None and ledger.strip() and e.find('AMOUNT') is not None and not (e.findtext('AMOUNT') or '').strip() else amt;vals.append(None if amt is None else D(amt));es.append((uid,j,ledger,amt))
                    if not ledger or amt is None:flags.append(('Missing allocation','Entry '+str(j+1)+' incomplete'))
                if not canc and not opt:
                    if not vals or any(v is None for v in vals):flags.append(('Voucher validation','Ledger entries missing or incomplete'))
                    elif sum(vals)!=0:flags.append(('Voucher imbalance','Exported entries sum to '+str(sum(vals))))
                stage(kind,i,(uid,dt,x.findtext('VOUCHERTYPENAME') or '',x.findtext('VOUCHERNUMBER') or '',x.findtext('PARTYLEDGERNAME') or '',x.findtext('NARRATION') or '',canc,opt,digest(canonical(x))),es,flags,ref,raw_only)
        # Normalized rows contain only Python scalars; release the XML tree immediately.
        records.clear();root.clear();root=None;x=None
    cancel();return plan

def load_snapshot(vault,company,start,end,raw,source='Tally XML',*,plan=None,decisions=None,release_buffers=False):
    plan=plan if plan is not None else prepare_snapshot(raw,start,end);decisions=decisions or {}
    if set(decisions)!=set(plan['groups']) or any(decisions.get(k) not in ('accept','reject') for k in plan['groups']):raise ValueError('Exception review required before saving')
    missing=set(Connector.KINDS)-set(raw);unavailable=getattr(raw,'unavailable',{});sid=uuid.uuid4().hex
    repairs=sum(d.get('control_characters',0) for d in plan['diagnostics'].values())
    status='Provisional — company identity, completeness and Tally totals require CA validation'
    if getattr(raw,'verification','full')=='single-pass':status='FAST / SINGLE PASS — no repeat-export consistency check. '+status
    if missing or plan['groups'] or any(w[0]=='Completeness' for w in plan['warnings']) or getattr(raw,'inconsistent',{}):status='LIMITED — reviewed exceptions; not a complete MIS. '+status
    if missing:status+='; unavailable: '+', '.join(Connector.LABELS[k] for k in sorted(missing))
    if repairs:status+='; XML control characters normalised'
    if getattr(raw,'inconsistent',{}):status+='; verification exceptions accepted'
    export_kinds=sorted(raw)
    def review_rows():
        for kind,row,entries,group,ref,detail,raw_only in plan['rows']:
            decision=decisions.get(group,'accept')
            if group:
                outcome='Rejected — excluded from normalised records' if decision=='reject' else ('Accepted — raw XML only; not eligible for normalised analysis' if raw_only else 'Accepted — retained provisionally with warnings')
                yield (uuid.uuid4().hex,sid,'Extraction review',group+': '+detail,ref,outcome,'Explicit extraction review; original XML preserved','CA administrator',now())
    def accepted_rows(wanted):
        for kind,row,entries,group,ref,detail,raw_only in plan['rows']:
            if raw_only or decisions.get(group,'accept')=='reject':continue
            if wanted=='entries':
                for e in entries:yield (sid,*e)
            elif kind==wanted:yield (sid,*row)
    with vault.transaction() as db:
        h=hashlib.sha256()
        for k in sorted(raw):h.update(raw[k])
        db.execute('INSERT INTO snapshots VALUES(?,?,?,?,?,?,?,?)',(sid,company,start,end,now(),source,status,h.hexdigest()))
        db.executemany('INSERT INTO raw VALUES(?,?,?)',((sid,k,b) for k,b in raw.items()))
        for k,detail in unavailable.items():issue(db,sid,'Export unavailable',detail,k)
        for k,detail in getattr(raw,'inconsistent',{}).items():issue(db,sid,'Verification exception',detail,k)
        for k,decision in getattr(raw,'reviewed_reports',{}).items():vault.log('export_exception_review',f'{sid}: {k}: {decision}')
        for k,report_name in getattr(raw,'report_names',{}).items():vault.log('tally_report_name',f'{sid}: {k} = {report_name}')
        for k,d in plan['diagnostics'].items():
            if d.get('control_characters'):issue(db,sid,'XML compatibility',f"{d['control_characters']} XML control characters represented by visible symbols; original retained",k)
        for k,sql in [('ledgers','INSERT INTO ledgers VALUES(?,?,?,?,?)'),('vouchers','INSERT INTO vouchers VALUES(?,?,?,?,?,?,?,?,?,?)'),('entries','INSERT INTO entries VALUES(?,?,?,?,?)'),('stock','INSERT INTO stock VALUES(?,?,?,?,?)')]:db.executemany(sql,accepted_rows(k))
        db.executemany('INSERT INTO issues VALUES(?,?,?,?,?,?,?,?,?)',review_rows())
        for category,detail,ref in plan['warnings']:issue(db,sid,category,detail,ref)
        for k,decision in decisions.items():vault.log('record_exception_review',f"{sid}: {k}: {decision}; {plan['groups'][k]['count']} records")
        issue(db,sid,'Reliability','Validate company identity, opening balances, report totals, sign convention and period scope before reliance')
        vault.log('snapshot_created',sid+' | '+getattr(raw,'verification','full'))
        record_client_import(db,sid,company,start,end)
        if release_buffers:
            # All XML and normalised rows are already inside the pending SQLite
            # transaction. Release staging memory before the durable commit.
            raw.clear();getattr(raw,'roots',{}).clear();plan['rows'].clear();plan['warnings'].clear()
    return sid

def ratio(n,d):
    n,d=money(n),money(d)
    return None if n is None or d is None or d<=0 else n/d

def adjustment(expected,recorded):
    a,b=money(expected),money(recorded)
    return None if a is None or b is None else a-b

def scenario(revenue,variable,fixed):
    r,v,f=map(money,(revenue,variable,fixed))
    if any(x is None for x in (r,v,f)) or r<=0 or v<0 or f<0: raise ValueError('Enter positive revenue and non-negative costs')
    contribution=r-v; margin=contribution/r
    return {'Contribution':contribution,'Contribution margin (%)':margin*100,'Scenario profit':contribution-f,'Break-even revenue':None if margin<=0 else f/margin}

def changes(db,old,new):
    a,b=[db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(s,)).fetchone() for s in (old,new)]
    if not a or not b or tuple(a)!=tuple(b): raise ValueError('Compare same company and period only')
    def items(s): return {r['uid']:r['digest'] for r in db.execute('SELECT uid,digest FROM vouchers WHERE snapshot=?',(s,))}
    a,b=items(old),items(new)
    return [(k,'Added' if k not in a else 'Absent in newer export' if k not in b else 'Changed') for k in sorted(a.keys()|b.keys()) if a.get(k)!=b.get(k)]

def model(db,sid):
    s=db.execute('SELECT * FROM snapshots WHERE id=?',(sid,)).fetchone()
    if not s: raise ValueError('Select a snapshot')
    tables={}
    queries={'Ledger balances':('SELECT name,parent,opening,closing FROM ledgers WHERE snapshot=? ORDER BY name',['Ledger','Group','Opening (signed)','Closing (signed)']), 'Vouchers':('SELECT uid,date,type,number,party,cancelled,optional FROM vouchers WHERE snapshot=? ORDER BY date,uid',['ID','Date','Type','Number','Party','Cancelled','Optional']), 'Inventory':('SELECT name,parent,quantity,closing_value FROM stock WHERE snapshot=? ORDER BY name',['Stock item','Group','Reported quantity','Reported value']), 'Accounting exceptions':('SELECT id,category,detail,ref,status,owner,remarks FROM issues WHERE snapshot=? ORDER BY created',['Issue ID','Category','Observation','Source reference','Status','Owner','Remarks']), 'Adjustments':('SELECT description,source,expected,recorded,ca,management FROM adjustments WHERE snapshot=?',['Description','Source','Expected expense','Recorded expense','CA approval','Management approval'])}
    for title,(q,headers) in queries.items(): tables[title]={'headers':headers,'rows':[list(r) for r in db.execute(q,(sid,))]}
    bal=[money(r[3]) for r in tables['Ledger balances']['rows']]; total=None if 'LIMITED' in s['status'] or not bal or any(x is None for x in bal) else str(sum(bal))
    tables['Executive summary']={'headers':['Measure','Value'],'rows':[['Ledger count',len(bal)],['Voucher count',len(tables['Vouchers']['rows'])],['Stock item count',len(tables['Inventory']['rows'])],['Exceptions',len(tables['Accounting exceptions']['rows'])],['Signed closing balance sum (diagnostic only)',total],['Book profit',None],['Adjusted management profit',None]]}
    present={r[0] for r in db.execute('SELECT kind FROM raw WHERE snapshot=?',(sid,))}
    errors={r[0]:r[1] for r in db.execute("SELECT ref,detail FROM issues WHERE snapshot=? AND category='Export unavailable'",(sid,))}
    inconsistencies={r[0]:r[1] for r in db.execute("SELECT ref,detail FROM issues WHERE snapshot=? AND category='Verification exception'",(sid,))}
    tables['Extraction coverage']={'headers':['Report','Status','Details'],'rows':[[Connector.LABELS[k],('Verification exception' if k in inconsistencies else 'Fetched (single pass)' if 'SINGLE PASS' in s['status'] else 'Fetched (provisional)') if k in present else 'Unavailable',errors.get(k,inconsistencies.get(k,'Source reconciliation pending' if k in present else 'Not returned'))] for k in Connector.KINDS]}
    for title,k in [('Profit and loss','profit_loss'),('Balance sheet','balance_sheet'),('Trial balance','trial_balance')]:
        row=db.execute('SELECT payload FROM raw WHERE snapshot=? AND kind=?',(sid,k)).fetchone()
        if row:
            root=parse(row[0]); rows=[]
            def visit(node,path=''):
                if node.tag=='HEADER':return
                path=path+'/'+node.tag
                if len(node)==0 and (node.text or '').strip(): rows.append([path,node.text.strip()])
                for child in node:visit(child,path)
            visit(root)
            tables[title]={'headers':['Tally XML field (unmapped)','Reported text/value'],'rows':rows or [['No report fields returned',None]]}
        else:tables[title]={'headers':['Status','Details'],'rows':[['Unavailable',errors.get(k,'No report data')]]}
    imported=db.execute('SELECT * FROM statement_imports WHERE snapshot=? ORDER BY created DESC LIMIT 1',(sid,)).fetchone()
    if imported:
        results=calculate(json.loads(imported['rows']))
        tables['Supplementary statement source']={'headers':['Field','Value'],'rows':[['Source',imported['source']],['Status','User-attested supplementary trial balance; not independently reconciled to Tally'],['Imported',imported['created']]]}
        for title,rows in results.items(): tables[title]={'headers':['Measure','Value (supplementary basis)'],'rows':[[n,amount(v)] for n,v in rows]}
    return {'snapshot':sid,'company':s['company'],'period':s['start']+' to '+s['end'],'extracted':s['created'],'generated':now(),'version':uuid.uuid4().hex,'status':s['status'],'source':s['source'],'tables':tables}

"""CA-reviewed, explicit classification model; never auto-approves source data.
A signed period trial balance supplied by the CA is needed. Debit positive,
credit negative; P&L includes period movements, BS includes closing balances.
"""
from decimal import Decimal as D
import csv
CATEGORIES={'Sales','Other income','Cost of goods sold','Operating expenses','Depreciation','Finance costs','Tax expense','Current assets','Inventory','Cash and bank','Noncurrent assets','Current liabilities','Noncurrent liabilities','Partners capital'}
INCOME={'Sales','Other income'}; EXPENSE={'Cost of goods sold','Operating expenses','Depreciation','Finance costs','Tax expense'}; ASSETS={'Current assets','Inventory','Cash and bank','Noncurrent assets'}; LIAB={'Current liabilities','Noncurrent liabilities','Partners capital'}
def read_csv(path):
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f)
        if set(reader.fieldnames or [])!={'ledger','category','signed_amount'}:raise ValueError('CSV must contain ledger,category,signed_amount')
        return list(reader)
def calculate(rows):
    totals={c:D(0) for c in CATEGORIES}; seen=set()
    if not rows:raise ValueError('Empty trial balance')
    for r in rows:
        n=r['ledger'].strip(); c=r['category']; a=money(r['signed_amount'])
        if not n or n.casefold() in seen or c not in CATEGORIES or a is None: raise ValueError('Duplicate, incomplete or unmapped ledger: '+n)
        seen.add(n.casefold()); totals[c]+=a
    if sum(totals.values())!=0:raise ValueError('Signed trial balance does not reconcile to zero')
    sales=-totals['Sales']; other=-totals['Other income']; cogs=totals['Cost of goods sold']; gross=sales-cogs; ebitda=gross+other-totals['Operating expenses']; ebit=ebitda-totals['Depreciation']; profit=ebit-totals['Finance costs']-totals['Tax expense']; ca=sum(totals[c] for c in ['Current assets','Inventory','Cash and bank']); cl=-totals['Current liabilities']; assets=sum(totals[c] for c in ASSETS); liabilities=-totals['Current liabilities']-totals['Noncurrent liabilities']; capital=-totals['Partners capital']
    if assets!=liabilities+capital+profit: raise ValueError('Balance sheet does not reconcile')
    def percent(a,b):
        v=ratio(a,b);return v*100 if v is not None else None
    return {'Profit and loss':[['Sales',sales],['Other income',other],['Cost of goods sold',cogs],['Gross profit',gross],['Operating expenses',totals['Operating expenses']],['EBITDA',ebitda],['Depreciation',totals['Depreciation']],['Operating profit including other income',ebit],['Finance costs',totals['Finance costs']],['Tax expense',totals['Tax expense']],['Profit',profit]],'Balance sheet':[['Current assets including stock and cash',ca],['Noncurrent assets',totals['Noncurrent assets']],['Total assets',assets],['Current liabilities',cl],['Noncurrent liabilities',-totals['Noncurrent liabilities']],['Partners capital excluding current profit',capital],['Current profit',profit],['Total liabilities and capital',liabilities+capital+profit]],'Ratios':[['Gross margin (%)',percent(gross,sales)],['EBITDA margin (%)',percent(ebitda,sales)],['Profit margin (%)',percent(profit,sales)],['Current ratio',ratio(ca,cl)],['Quick ratio (excludes inventory only; review other illiquid assets)',ratio(ca-totals['Inventory'],cl)],['Cash ratio',ratio(totals['Cash and bank'],cl)],['Net working capital',ca-cl]]}


# Dependency-free report formats. Editable Office documents, basic tabular layout.
from xml.sax.saxutils import escape as xml_escape
import base64

def display(v): return 'Not available' if v is None else str(v)
def metadata(m): return [m['company'],m['period'],m['status'],'Source: '+m['source'],'Extracted: '+m['extracted'],'Generated: '+m['generated'],'Version: '+m['version'],'Currency: INR | Confidential - authorised CA firm only']
def xt(v):
    return xml_escape(''.join(c for c in display(v) if c in '\t\n\r' or ord(c)>=32 and ord(c) not in (0xfffe,0xffff)))
NS_REL='http://schemas.openxmlformats.org/package/2006/relationships'
OR='http://schemas.openxmlformats.org/officeDocument/2006/relationships/'
CT='http://schemas.openxmlformats.org/package/2006/content-types'
SS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
WN='http://schemas.openxmlformats.org/wordprocessingml/2006/main'

def relationships(items):
    return f'<Relationships xmlns="{NS_REL}">'+''.join(f'<Relationship Id="{i}" Type="{OR}{t}" Target="{p}"/>' for i,t,p in items)+'</Relationships>'
def types(items):
    return f'<Types xmlns="{CT}"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'+''.join(f'<Override PartName="/{p}" ContentType="{t}"/>' for p,t in items)+'</Types>'
def colname(n):
    s=''
    while n: n,r=divmod(n-1,26); s=chr(65+r)+s
    return s

def xlsx_bytes(m):
    b=io.BytesIO(); tables={'Report information':{'headers':['Report metadata'],'rows':[[x] for x in metadata(m)]},**m['tables']}; names=list(tables)
    prefix='application/vnd.openxmlformats-officedocument.spreadsheetml.'
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',types([('xl/workbook.xml',prefix+'sheet.main+xml'),('xl/styles.xml',prefix+'styles+xml')]+[(f'xl/worksheets/sheet{i}.xml',prefix+'worksheet+xml') for i in range(1,len(names)+1)]))
        z.writestr('_rels/.rels',relationships([('rId1','officeDocument','xl/workbook.xml')]))
        z.writestr('xl/_rels/workbook.xml.rels',relationships([(f'rId{i}','worksheet',f'worksheets/sheet{i}.xml') for i in range(1,len(names)+1)]+[('rIdStyles','styles','styles.xml')]))
        z.writestr('xl/workbook.xml',f'<workbook xmlns="{SS}" xmlns:r="{OR[:-1]}"><sheets>'+''.join(f'<sheet name="{xt(n[:31])}" sheetId="{i}" r:id="rId{i}"/>' for i,n in enumerate(names,1))+'</sheets></workbook>')
        z.writestr('xl/styles.xml',f'<styleSheet xmlns="{SS}"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><color rgb="FFFFFFFF"/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="4"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill><fill><patternFill patternType="solid"><fgColor rgb="FF0F2440"/><bgColor indexed="64"/></patternFill></fill><fill><patternFill patternType="solid"><fgColor rgb="FFFFF1D6"/><bgColor indexed="64"/></patternFill></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="3"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="2" borderId="0" xfId="0" applyFont="1" applyFill="1"/><xf numFmtId="0" fontId="0" fillId="3" borderId="0" xfId="0" applyFill="1"/></cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
        numeric={'Net sales','Purchases','Expenses','Sales change','Sales change %','Net cash movement','Net ledger amount','Share %','Opening debit','Closing debit','Period debit movement','Opening credit','Closing credit','Period credit movement','Opening signed','Closing signed','Period signed movement','Difference','Actual','Budget','Variance','Variance %','Input A','Input B','Period income / expense','Closing signed balance','Net movement Dr','Net movement Cr','Debit (positive)','Credit (positive)','Incremental expense','Current period','Comparison period','Operating candidate','Investing candidate','Financing candidate','Unclassified','Opening (signed)','Closing (signed)','Reported value','Expected expense','Recorded expense','Value (supplementary basis)','Signed amount','Opening receivable','Closing receivable','Opening payable','Closing payable','Opening advance','Closing advance'}
        for i,(n,t) in enumerate(tables.items(),1):
            h=t['headers']; rows=[h]+t['rows']; cols=len(h)
            if len(rows)>1048576 or cols>16384: raise ValueError('Excel worksheet size limit exceeded')
            stream=io.StringIO();stream.write(f'<worksheet xmlns="{SS}"><dimension ref="A1:{colname(cols)}{len(rows)}"/><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>')
            for j,name in enumerate(h,1):stream.write(f'<col min="{j}" max="{j}" width="{100 if n=="Report information" else min(55,max(20,len(name)+4))}" customWidth="1"/>')
            stream.write('</cols><sheetData>')
            for k,row in enumerate(rows,1):
                flagged=k>1 and (n in ('Reporting flags','Accounting exceptions','Reliability and gaps') or any(str(v).startswith(('FLAG:','WARNING:','PROVISIONAL MIS | WARNING:')) for v in row))
                style=2 if flagged else int(k==1)
                stream.write(f'<row r="{k}">')
                for j,v in enumerate(row,1):
                    ref=f'{colname(j)}{k}'; num=None
                    if k>1 and v is not None and (h[j-1] in numeric or h[j-1] in ('Amount / value','Value') or isinstance(v,(int,Decimal))):
                        try:num=money(v)
                        except (ValueError,InvalidOperation):pass
                    if num is not None: stream.write(f'<c r="{ref}" t="n" s="{style}"><v>{num}</v></c>')
                    else:
                        if len(display(v))>32767: raise ValueError('Excel cell text limit exceeded; use Word export')
                        stream.write(f'<c r="{ref}" t="inlineStr" s="{style}"><is><t xml:space="preserve">{xt(v)}</t></is></c>')
                stream.write('</row>')
            stream.write(f'</sheetData><autoFilter ref="A1:{colname(cols)}{len(rows)}"/></worksheet>');z.writestr(f'xl/worksheets/sheet{i}.xml',stream.getvalue())
    return b.getvalue()

def docx_bytes(m):
    b=io.BytesIO(); out=io.StringIO(); out.write(f'<w:document xmlns:w="{WN}"><w:body>')
    def p(v,head=False):return '<w:p><w:r>'+('<w:rPr><w:b/><w:color w:val="0F2440"/><w:sz w:val="32"/></w:rPr>' if head else '')+f'<w:t xml:space="preserve">{xt(v)}</w:t></w:r></w:p>'
    out.write(p('FIMS | Financial information',True));out.writelines(p(v) for v in metadata(m))
    for n,t in m['tables'].items():
        out.write(p(n,True)); width=14400//len(t['headers']);out.write('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>'+''.join(f'<w:{e} w:val="single" w:sz="4" w:color="CBD5E1"/>' for e in ['top','left','bottom','right','insideH','insideV'])+'</w:tblBorders></w:tblPr><w:tblGrid>'+f'<w:gridCol w:w="{width}"/>'*len(t['headers'])+'</w:tblGrid>')
        for i,row in enumerate([t['headers']]+t['rows']):
            out.write('<w:tr>'+('<w:trPr><w:tblHeader/></w:trPr>' if i==0 else ''))
            for v in row:out.write('<w:tc><w:tcPr><w:tcW w:type="dxa" w:w="'+str(width)+'"/>'+('<w:shd w:fill="DBEAFE"/>' if i==0 else '')+'</w:tcPr>'+p(v)+'</w:tc>')
            out.write('</w:tr>')
        out.write('</w:tbl>')
    out.write('<w:sectPr><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="900" w:right="900" w:bottom="900" w:left="900"/></w:sectPr></w:body></w:document>')
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        z.writestr('[Content_Types].xml',types([('word/document.xml','application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml')]))
        z.writestr('_rels/.rels',relationships([('rId1','officeDocument','word/document.xml')]))
        z.writestr('word/document.xml',out.getvalue())
    return b.getvalue()

def report_sections(m,width=115,limit=43):
    """Paginated complete textual representation; no omitted rows."""
    def wrap(s):return textwrap.wrap(display(s),width=width,replace_whitespace=True,drop_whitespace=True) or ['']
    sections=[('Report information',sum([wrap(x) for x in metadata(m)],[]))]
    for n,t in m['tables'].items():
        lines=[]
        for i,row in enumerate(t['rows'],1):
            lines.extend(wrap(f'{i}. '+' | '.join(f'{h}: {display(v)}' for h,v in zip(t['headers'],row))))
        sections.append((n,lines or ['No records returned']))
    for n,lines in sections:
        count=max(1,(len(lines)+limit-1)//limit)
        for i in range(count):yield f'{n} ({i+1}/{count})',lines[i*limit:(i+1)*limit]

def pdf_bytes(m):
    # Basic PDF using standard Courier. Non-Latin characters are explicitly escaped.
    objs=[None,None,b'<< /Type /Font /Subtype /Type1 /BaseFont /Courier /Encoding /WinAnsiEncoding >>'];pages=[]
    def esc(s):
        s=display(s).replace('₹','INR ').replace('−','-').replace('×','x').encode('cp1252','backslashreplace');return s.replace(b'\\',b'\\\\').replace(b'(',b'\\(').replace(b')',b'\\)')
    for i,(title,lines) in enumerate(report_sections(m,115,43),1):
        stream=b'0.06 0.14 0.25 rg BT /F1 15 Tf 35 555 Td ('+esc('FIMS | '+title)+b') Tj ET\n0 0 0 rg BT /F1 9 Tf 12 TL 35 530 Td '
        stream+=b'\n'.join(b'('+esc(line)+b') Tj T*' for line in lines)+b' ET\nBT /F1 9 Tf 35 25 Td ('+esc('Confidential | Page '+str(i))+b') Tj ET'
        p=len(objs)+1; c=p+1;pages.append(p);objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R >> >> /Contents {c} 0 R >>'.encode());objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream')
    objs[0]=b'<< /Type /Catalog /Pages 2 0 R >>';objs[1]=f'<< /Type /Pages /Count {len(pages)} /Kids [{" ".join(str(p)+" 0 R" for p in pages)}] >>'.encode()
    out=io.BytesIO();out.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n');offsets=[0]
    for i,obj in enumerate(objs,1):offsets.append(out.tell());out.write(f'{i} 0 obj\n'.encode()+obj+b'\nendobj\n')
    pos=out.tell();out.write(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode());out.writelines(f'{x:010d} 00000 n \n'.encode() for x in offsets[1:]);out.write(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n'.encode());return out.getvalue()

PPT_TEMPLATE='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'

def pptx_bytes(m):
    P='http://schemas.openxmlformats.org/presentationml/2006/main'; A='http://schemas.openxmlformats.org/drawingml/2006/main'; R=OR[:-1]
    with zipfile.ZipFile(io.BytesIO(base64.b64decode(PPT_TEMPLATE))) as z: files={n:z.read(n) for n in z.namelist()}
    pres=E.fromstring(files['ppt/presentation.xml']); ids=pres.find(f'{{{P}}}sldIdLst'); ids.clear()
    rel=E.fromstring(files['ppt/_rels/presentation.xml.rels']); ct=E.fromstring(files['[Content_Types].xml'])
    for e in list(rel):
        if e.get('Type')==OR+'slide':rel.remove(e)
    for e in list(ct):
        if e.get('PartName')=='/ppt/slides/slide1.xml':ct.remove(e)
    template=files.pop('ppt/slides/slide1.xml'); slide_rel=files.pop('ppt/slides/_rels/slide1.xml.rels')
    for i,(title,lines) in enumerate(report_sections(m,90,17),1):
        slide=E.fromstring(template)
        for sp in slide.iter(f'{{{P}}}sp'):
            nv=sp.find(f'{{{P}}}nvSpPr/{{{P}}}cNvPr'); tb=sp.find(f'{{{P}}}txBody'); p=tb.find(f'{{{A}}}p'); raw=E.tostring(p)
            vals=['FIMS | '+title] if nv.get('name')=='FIMS_TITLE' else lines
            tb.remove(p)
            for line in vals:
                pp=E.fromstring(raw); pp.find(f'.//{{{A}}}t').text=line;tb.append(pp)
        rid=f'rIdFIMS{i}'; E.SubElement(ids,f'{{{P}}}sldId',{'id':str(255+i),f'{{{R}}}id':rid});E.SubElement(rel,f'{{{NS_REL}}}Relationship',{'Id':rid,'Type':OR+'slide','Target':f'slides/slide{i}.xml'});E.SubElement(ct,f'{{{CT}}}Override',{'PartName':f'/ppt/slides/slide{i}.xml','ContentType':'application/vnd.openxmlformats-officedocument.presentationml.slide+xml'})
        files[f'ppt/slides/slide{i}.xml']=E.tostring(slide,encoding='utf-8',xml_declaration=True);files[f'ppt/slides/_rels/slide{i}.xml.rels']=slide_rel
    for name,tree in [('ppt/presentation.xml',pres),('ppt/_rels/presentation.xml.rels',rel),('[Content_Types].xml',ct)]:files[name]=E.tostring(tree,encoding='utf-8',xml_declaration=True)
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in files.items():z.writestr(n,v)
    return b.getvalue()

def export(m,path):
    path=Path(path); enc={'.xlsx':xlsx_bytes,'.docx':docx_bytes,'.pptx':pptx_bytes,'.pdf':pdf_bytes}.get(path.suffix.lower())
    if enc is None:raise ValueError('Use .xlsx, .docx, .pptx or .pdf')
    atomic(path,enc(m)); return path

# Windows-native desktop interface; standard Tcl/Tk, no package installation.
class Desktop:
    PAGES=['Executive summary','Extraction coverage','Ledger balances','Vouchers','Inventory','Trial balance','Profit and loss','Balance sheet','Ratios','Accounting exceptions','Adjustments','Historical comparison','Decision support','Raw Tally reports','Audit log','Module availability']
    def __init__(self,root,vault,home):
        import tkinter as tk
        from tkinter import ttk, messagebox, simpledialog, filedialog
        self.tk=tk;self.ttk=ttk;self.msg=messagebox;self.ask=simpledialog;self.fd=filedialog;self.root=root;self.v=vault;self.home=home;self.m=None;self.busy=False;self.q=queue.Queue();self.active_connector=None;self.progress_message='';self.progress_since=0.;self.rows_data=[];self.headers=[];self.idle=time.monotonic();self.page=self.PAGES[0];self.page_index=0;self.page_size=250;self.events=[]
        root.title('FIMS | Financial Intelligence & MIS');root.geometry('1320x850');root.minsize(980,690);root.configure(bg='#F1F5F9')
        style=ttk.Style(root);style.theme_use('clam')
        style.configure('.',font=('Segoe UI',10),background='#F1F5F9',foreground='#1E293B')
        style.configure('TFrame',background='#F1F5F9');style.configure('TLabel',background='#F1F5F9',foreground='#334155')
        style.configure('Panel.TFrame',background='#FFFFFF');style.configure('Panel.TLabel',background='#FFFFFF',foreground='#334155')
        style.configure('TButton',font=('Segoe UI',10),padding=(11,7),background='#FFFFFF',foreground='#1E3A5F',bordercolor='#CBD5E1',relief='flat')
        style.map('TButton',background=[('active','#DBEAFE'),('disabled','#E2E8F0')],foreground=[('disabled','#94A3B8')])
        style.configure('Blue.TButton',background='#2563EB',foreground='white',bordercolor='#2563EB');style.map('Blue.TButton',background=[('active','#1D4ED8'),('disabled','#94A3B8')],foreground=[('disabled','#FFFFFF')])
        style.configure('TEntry',padding=6,fieldbackground='white',bordercolor='#CBD5E1');style.configure('TCombobox',padding=6,fieldbackground='white',bordercolor='#CBD5E1');style.map('TCombobox',fieldbackground=[('readonly','white')],foreground=[('readonly','#0F2440')])
        style.configure('Treeview',font=('Segoe UI',10),rowheight=32,background='white',fieldbackground='white',bordercolor='#CBD5E1',foreground='#1E293B');style.map('Treeview',background=[('selected','#2563EB')],foreground=[('selected','white')]);style.configure('Treeview.Heading',font=('Segoe UI',10,'bold'),background='#E2E8F0',foreground='#0F2440',padding=8,relief='flat')
        style.configure('Title.TLabel',font=('Segoe UI',23,'bold'),foreground='#0F2440');style.configure('Section.TLabel',font=('Segoe UI',16,'bold'),foreground='#0F2440');style.configure('Horizontal.TProgressbar',background='#2563EB',troughcolor='#DBEAFE',bordercolor='#DBEAFE',lightcolor='#2563EB',darkcolor='#2563EB')
        left=tk.Frame(root,bg='#0F2440',width=210);left.pack(side='left',fill='y');left.pack_propagate(False);self.left=left
        tk.Label(left,text='FIMS',font=('Segoe UI',29,'bold'),fg='white',bg='#0F2440',anchor='w',padx=18,pady=13).pack(fill='x');tk.Label(left,text='FINANCE WORKSPACE',font=('Segoe UI',9,'bold'),fg='#93C5FD',bg='#0F2440',anchor='w',padx=18).pack(fill='x')
        navframe=tk.Frame(left,bg='#0F2440');navframe.pack(fill='both',expand=True,padx=8,pady=14)
        self.nav=tk.Listbox(navframe,background='#0F2440',foreground='#E2E8F0',selectbackground='#2563EB',selectforeground='white',font=('Segoe UI',11),bd=0,highlightthickness=0,activestyle='none',exportselection=False);self.nav.pack(side='left',fill='both',expand=True);ns=ttk.Scrollbar(navframe,command=self.nav.yview);ns.pack(side='right',fill='y');self.nav.configure(yscrollcommand=ns.set)
        for n in self.PAGES:self.nav.insert('end',n)
        self.nav.bind('<<ListboxSelect>>',lambda e:self.choose_page());self.nav.selection_set(0)
        tk.Label(left,text='OFFLINE  /  READ ONLY\nDevelopment '+VERSION,justify='left',fg='#BFDBFE',bg='#0F2440',font=('Segoe UI',10),pady=14).pack(side='bottom',fill='x')
        right=ttk.Frame(root,padding=(16,12));right.pack(fill='both',expand=True)
        top=ttk.Frame(right);top.pack(fill='x');ttk.Label(top,text='Financial Intelligence & MIS',style='Title.TLabel').pack(side='left');self.btn(top,'Lock',self.close).pack_configure(side='right')
        self.context=tk.StringVar(value='Demo Company  |  Select a company and reporting period');ttk.Label(right,textvariable=self.context,wraplength=1000).pack(anchor='w',pady=(0,9))
        connection=ttk.Frame(right,style='Panel.TFrame',padding=10);connection.pack(fill='x');connection.columnconfigure(5,weight=1)
        self.host=tk.StringVar(value='127.0.0.1');self.port=tk.StringVar(value='9000');self.company=tk.StringVar();self.start=tk.StringVar();self.end=tk.StringVar();d=datetime.date.today();self.start.set(f'{d.year if d.month>=4 else d.year-1}-04-01');self.end.set(d.isoformat());self.read_timeout=tk.StringVar(value='180');self.limited=tk.BooleanVar(value=False);self.verify=tk.BooleanVar(value=False);self.filter_job=None
        def field(parent,label,var,col,width,row=0):
            ttk.Label(parent,text=label,style='Panel.TLabel').grid(row=row,column=col,sticky='w',padx=(0,5),pady=3);w=ttk.Entry(parent,textvariable=var,width=width);w.grid(row=row,column=col+1,sticky='w',padx=(0,10),pady=3);return w
        field(connection,'Tally IP',self.host,0,15);field(connection,'Port',self.port,2,6)
        self.discover_button=ttk.Button(connection,text='Discover companies',command=lambda:self.safe(self.discover));self.discover_button.grid(row=0,column=4,padx=4,sticky='ew');self.co=ttk.Combobox(connection,textvariable=self.company,state='readonly',width=18);self.co.grid(row=0,column=5,columnspan=2,sticky='ew',padx=(5,0))
        field(connection,'From',self.start,0,12,1);field(connection,'To',self.end,2,12,1);field(connection,'Timeout (s)',self.read_timeout,4,7,1)
        self.extract_button=ttk.Button(connection,text='Extract data',style='Blue.TButton',command=lambda:self.safe(self.extract));self.extract_button.grid(row=1,column=6,sticky='e',pady=3)
        opts=ttk.Frame(right);opts.pack(fill='x',pady=(5,0));ttk.Checkbutton(opts,text='Full verification (slower; downloads reports twice)',variable=self.verify).pack(side='left');self.cancel_button=self.btn(opts,'Cancel',self.cancel_task);self.cancel_button.pack_configure(side='right');self.cancel_button.configure(state='disabled');self.btn(opts,'Extraction log',self.show_events).pack_configure(side='right')
        self.progressbar=ttk.Progressbar(right,maximum=16,mode='determinate');self.progressbar.pack(fill='x',pady=(6,3));self.status=tk.StringVar(value='Ready');ttk.Label(right,textvariable=self.status,foreground='#92400E',wraplength=940).pack(anchor='w',pady=(0,5))
        tools=ttk.Frame(right);tools.pack(fill='x',pady=4);self.snap=ttk.Combobox(tools,state='readonly',width=30);self.snap.pack(side='left',fill='x',expand=True,padx=(0,5));self.snap.bind('<<ComboboxSelected>>',lambda e:self.refresh())
        for n,fn in [('Refresh Tally',self.import_tb),('Export',self.export_report),('Print',self.preview),('Backup',self.backup)]:self.btn(tools,n,fn)
        self.dashboard=ttk.Frame(right);self.dashboard.pack(fill='x',pady=(6,0));self.cards=ttk.Frame(self.dashboard);self.cards.pack(fill='x');self.chart=tk.Canvas(self.dashboard,height=96,bg='white',highlightthickness=1,highlightbackground='#E2E8F0');self.chart.pack(fill='x',pady=(6,0));self.chart.bind('<Configure>',lambda e:self.draw_chart())
        bar=ttk.Frame(right);bar.pack(fill='x',pady=(10,5));self.heading=tk.StringVar(value=self.page);ttk.Label(bar,textvariable=self.heading,style='Section.TLabel').pack(side='left');self.action=self.btn(bar,'Open / action',self.special);self.action.pack_configure(side='right');self.search=tk.StringVar();ttk.Entry(bar,textvariable=self.search,width=20).pack(side='right',padx=5);ttk.Label(bar,text='Search').pack(side='right');self.search.trace_add('write',lambda *_:self.filter_changed())
        tableframe=ttk.Frame(right);tableframe.pack(fill='both',expand=True);self.table=ttk.Treeview(tableframe,show='headings',selectmode='browse');ys=ttk.Scrollbar(tableframe,orient='vertical',command=self.table.yview);xs=ttk.Scrollbar(tableframe,orient='horizontal',command=self.table.xview);self.table.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);self.table.grid(row=0,column=0,sticky='nsew');ys.grid(row=0,column=1,sticky='ns');xs.grid(row=1,column=0,sticky='ew');tableframe.columnconfigure(0,weight=1);tableframe.rowconfigure(0,weight=1);self.table.tag_configure('odd',background='#F1F5F9');self.table.bind('<Double-1>',lambda e:self.safe(self.special))
        footer=ttk.Frame(right);footer.pack(side='bottom',fill='x',pady=(5,0),before=tableframe);self.row_info=tk.StringVar();ttk.Label(footer,textvariable=self.row_info).pack(side='left');self.next_button=self.btn(footer,'Next ›',lambda:self.move_page(1));self.next_button.pack_configure(side='right');self.prev_button=self.btn(footer,'‹ Previous',lambda:self.move_page(-1));self.prev_button.pack_configure(side='right')
        root.bind_all('<KeyPress>',self.touch,add='+');root.bind_all('<ButtonPress>',self.touch,add='+');root.protocol('WM_DELETE_WINDOW',self.close);self.reload();root.after(200,self.poll);root.after(30000,self.check_idle)
    def show_events(self):
        self.text_window('Extraction log — local and confidential','\n'.join(self.events) or 'No extraction events yet.')
    def go(self,page):
        self.nav.selection_clear(0,'end');i=self.PAGES.index(page);self.nav.selection_set(i);self.nav.see(i);self.page=page;self.search.set('');self.show()
    def update_dashboard(self):
        for child in self.cards.winfo_children():child.destroy()
        counts={}
        if self.m:counts=dict(self.m['tables']['Executive summary']['rows'])
        for i,(label,key,page) in enumerate([('Ledgers','Ledger count','Ledger balances'),('Vouchers','Voucher count','Vouchers'),('Stock items','Stock item count','Inventory'),('Review issues','Exceptions','Accounting exceptions')]):
            self.cards.columnconfigure(i,weight=1,uniform='metrics');card=self.tk.Frame(self.cards,bg='white',highlightbackground='#CBD5E1',highlightthickness=1);card.grid(row=0,column=i,sticky='nsew',padx=(0,5 if i<3 else 0));value=counts.get(key);w=self.tk.Label(card,text='—' if value is None else f'{value:,}',bg='white',fg='#0F2440',font=('Segoe UI',21,'bold'),anchor='w',padx=12);w.pack(fill='x',pady=(5,0));t=self.tk.Label(card,text=label+'  ›',bg='white',fg='#2563EB',anchor='w',padx=12,pady=7);t.pack(fill='x');
            for widget in (card,w,t):widget.configure(cursor='hand2');widget.bind('<Button-1>',lambda e,p=page:self.go(p))
        self.draw_chart()
    def draw_chart(self):
        c=self.chart;c.delete('all');width=max(c.winfo_width(),300);c.create_text(12,12,anchor='nw',text='Voucher mix  /  record counts, not financial values',fill='#334155',font=('Segoe UI',10,'bold'))
        from collections import Counter
        counts=Counter(r[2] or 'Unknown' for r in self.m['tables']['Vouchers']['rows']) if self.m else Counter()
        if not counts:c.create_text(12,49,anchor='w',text='No voucher records loaded',fill='#64748B');return
        top=counts.most_common(3);maximum=max(counts.values());x0=120;end=max(x0+10,width-85)
        for i,(label,n) in enumerate(top):
            y=34+i*19;c.create_text(12,y+6,anchor='w',text=label[:16],fill='#334155');c.create_rectangle(x0,y,end,y+12,fill='#DBEAFE',outline='');c.create_rectangle(x0,y,x0+(end-x0)*n/maximum,y+12,fill='#2563EB',outline='');c.create_text(end+8,y+6,anchor='w',text=f'{n:,}',fill='#0F2440');
    def filter_changed(self):
        self.page_index=0
        if self.filter_job is not None:self.root.after_cancel(self.filter_job)
        self.filter_job=self.root.after(220,self.run_filter)
    def run_filter(self):
        self.filter_job=None;self.render()
    def move_page(self,delta):
        self.page_index=max(0,self.page_index+delta);self.render()
    def btn(self,parent,label,fn,blue=False):
        b=self.ttk.Button(parent,text=label,command=lambda:self.safe(fn),style='Blue.TButton' if blue else 'TButton');b.pack(side='left',padx=2);return b
    def safe(self,fn):
        try:fn()
        except Exception as e:
            diagnostic('UI action',e,self.home);self.msg.showerror('FIMS',str(e),parent=self.root)
    def touch(self,event=None):self.idle=time.monotonic()
    def check_idle(self):
        if time.monotonic()-self.idle>900 and not self.busy and not getattr(self,'_loading',False) and self.root.grab_current() is None and not any(t.is_alive() for t,_ in _ACTIVE_WORKERS):
            runtime_event('Inactivity lock (15 minutes); no active operation')
            self.msg.showinfo('FIMS session locked','The session has been inactive for 15 minutes. Saved data is retained. Reopen FIMS to continue.',parent=self.root);self.close()
        else:self.root.after(30000,self.check_idle)
    def task(self,fn,done,connector):
        if self.busy:raise ValueError('A Tally operation is already in progress')
        if getattr(self,'_loading',False):raise ValueError('Finish the current operation before importing')
        self.busy=True;self.active_connector=connector;self.cancel_button.configure(state='normal');self.extract_button.configure(state='disabled');self.discover_button.configure(state='disabled');self.progressbar['value']=0;self.progressbar['maximum']=8;self.events=[]
        self.progress_message='Contacting authorised local Tally server...';self.progress_since=time.monotonic();self.status.set(self.progress_message)
        def worker():
            try:self.q.put(('done',done,fn(),None))
            except Exception as e:
                diagnostic('Tally worker',e,self.home);self.q.put(('done',done,None,e.with_traceback(None)))
        launch_worker(worker,'Tally extraction')
    def cancel_task(self):
        if self.active_connector is not None:
            self.active_connector.cancel();self.cancel_button.configure(state='disabled');self.status.set('Cancelling local extraction. No incomplete snapshot will be saved.')
    def poll(self):
        try:
            while True:
                event=self.q.get_nowait()
                if event[0]=='progress':
                    self.progress_message=event[1];self.progress_since=time.monotonic();self.events.append(event[1]);self.events=self.events[-1500:]
                    stage=re.search(r'(Fetch|Verify) (\d+)/8',event[1])
                    if stage:
                        batch=re.match(r'Period (\d+)/(\d+)',event[1]);units=16 if getattr(self,'_batch_verify',False) else 8
                        if batch:self.progressbar['maximum']=int(batch[2])*units
                        elif stage[1]=='Verify':self.progressbar['maximum']=16
                        offset=(int(batch[1])-1)*units if batch else 0
                        self.progressbar['value']=max(float(self.progressbar['value']),offset+int(stage[2])-1+(8 if stage[1]=='Verify' else 0))
                    continue
                if event[0]=='review':
                    _,title,label,detail,reply=event
                    try:reply.put(self.review_report(title,label,detail))
                    except Exception as ex:diagnostic('Extraction report review',ex,self.home);reply.put('cancel')
                    continue
                if event[0]=='review_records':
                    _,groups,reply=event
                    try:reply.put(self.review_records(groups))
                    except Exception as ex:diagnostic('Extraction record review',ex,self.home);reply.put(None)
                    continue
                _,done,result,error=event
                cancelled=isinstance(error,ExtractionCancelled) or (self.active_connector is not None and self.active_connector.cancel_event.is_set())
                self.busy=False;self.active_connector=None;self.idle=time.monotonic();self.cancel_button.configure(state='disabled');self.extract_button.configure(state='normal');self.discover_button.configure(state='normal')
                saved=list(getattr(self,'_batch_saved',[]));self._batch_saved=[];self._batch_verify=False
                if saved:self.sync_snapshot_selector()
                backup_error=getattr(self.v,'portable_error',None)
                if backup_error:
                    self.v.portable_error=None;self.msg.showwarning('Portable backup failed','Financial snapshot saved. Automatic portable backup disabled for this session; re-enable via Client / Data Manager. '+backup_error,parent=self.root)
                if cancelled:self.status.set(f'Extraction stopped. {len(saved)} completed snapshots saved; incomplete period not saved.')
                elif error:
                    self.events.append(str(error));self.status.set(f'Tally operation failed. {len(saved)} completed snapshots retained.');self.msg.showerror('FIMS',str(error),parent=self.root)
                else:self.safe(lambda:done(result))
        except queue.Empty:pass
        finally:
            if self.busy and self.active_connector is not None:
                if self.active_connector.cancel_event.is_set():self.status.set('Cancelling local extraction. No incomplete snapshot will be saved.')
                else:self.status.set(f'{self.progress_message} | {int(time.monotonic()-self.progress_since)}s since last update')
            self.root.after(200,self.poll)
    def sync_snapshot_selector(self):
        rows=list(self.v.db.execute('SELECT * FROM snapshots ORDER BY created DESC'));old=self.m.get('snapshot') if self.m else None
        self.ids=[r['id'] for r in rows];self.snap['values']=[f"{r['company']} | {r['start']} - {r['end']} | {r['created'][:19]}" for r in rows]
        if old in self.ids:self.snap.current(self.ids.index(old))
        elif rows:self.snap.current(0)
    def connector(self):
        if self.busy:raise ValueError('A Tally operation is already in progress')
        try:t=int(self.read_timeout.get())
        except ValueError:raise ValueError('Enter a read timeout in whole seconds (30–3600).')
        if not 30<=t<=3600:raise ValueError('Enter a read timeout between 30 and 3600 seconds.')
        return Connector(self.host.get().strip(),int(self.port.get()),timeout=t,progress=lambda message:self.q.put(('progress',message)),timing=lambda stage,started:perf_log(self.home,stage,started))
    def discover(self):
        c=self.connector()
        if not self.msg.askyesno('Authorised Tally connection','Confirm this is your authorised local Tally server. Local HTTP is not encrypted.'):return
        def done(names):self.co['values']=names;self.company.set(names[0] if len(names)==1 else '');self.status.set(f'{len(names)} company name(s) returned. Confirm the selected company.')
        self.task(c.companies,done,c)
    def extract(self):
        c=self.connector();co=self.company.get();a=self.start.get();b=self.end.get()
        if not co:raise ValueError('Discover and select a company first')
        if datetime.date.fromisoformat(a)>datetime.date.fromisoformat(b):raise ValueError('Invalid reporting period')
        source_for(self.v.db,co,a,b) # validate mapping before starting worker
        verify=self.verify.get()
        if not self.msg.askyesno('Read-only extraction','Extract '+co+' for '+a+' to '+b+'? Confirm authorised company and period. '+('Full repeat-export verification.' if verify else 'Fast single-pass mode: no repeat-export consistency check; provisional only. Use a stable Tally dataset.')+' Recoverable exceptions are reviewed before saving.',parent=self.root):return
        def review(title,label,detail):
            reply=queue.Queue();self.q.put(('review',title,label,detail,reply))
            while True:
                c.check_cancel()
                try:return reply.get(timeout=.2)
                except queue.Empty:pass
        self._batch_saved=[]
        def worker():
            raw=c.extract(co,a,b,verify=verify,review=review)
            t=time.perf_counter();plan=prepare_snapshot(raw,a,b,progress=c._notify,cancel=c.check_cancel);c.timing('Local snapshot normalization',t)
            decisions=worker_record_review(self,c,plan['groups']);c.check_cancel()
            c._notify('Saving encrypted financial snapshot locally');t=time.perf_counter()
            stats=(len(raw.unavailable),bool(raw.inconsistent),sum(g['count'] for g in plan['groups'].values()))
            sid=load_snapshot(self.v,co,a,b,raw,plan=plan,decisions=decisions,release_buffers=True);self._batch_saved.append(sid);c.timing('Local encrypted snapshot save',t)
            del raw,plan,decisions
            session_backup42(self.v)
            backup_error=None
            try:
                c._notify('Creating encrypted backup locally');t=time.perf_counter();self.v.backup(self.home/'backups');c.timing('Local encrypted backup',t)
            except Exception as ex:backup_error=str(ex)
            return sid,*stats,backup_error
        def done(result):
            sid,unavailable,inconsistent,affected,backup_error=result
            best=preferred_exact_snapshot(self.v.db,co,a,b)
            chosen=best[0] if best else sid
            self.progressbar['value']=self.progressbar['maximum'];self.reload(chosen)
            if chosen!=sid:self.msg.showwarning('Import coverage','The new snapshot is saved, but an earlier exact-period snapshot has better coverage. It is selected for provisional review. Compare both snapshots and refresh if necessary; no data was deleted.',parent=self.root)
            if not snapshot_coverage(self.v.db,sid)[0]:self.msg.showwarning('Core extraction incomplete','The new import lacks one or more core Tally exports or usable ledger masters. Some financial figures may be unavailable. Inspect Extraction coverage and import-diagnostics.txt; do not treat unavailable amounts as zero.',parent=self.root)
            if backup_error:self.msg.showwarning('Backup failed',backup_error,parent=self.root)
            if unavailable or inconsistent or affected:
                self.msg.showwarning('Reviewed limited snapshot',f'Saved with explicit exception decisions. {affected} affected records reviewed; {unavailable} unavailable reports. See Accounting exceptions and Extraction coverage. Not a complete MIS.',parent=self.root)
        self.task(worker,done,c)
    def review_report(self,title,label,detail):
        w=self.tk.Toplevel(self.root);w.title('FIMS | '+title);w.geometry('760x360');w.transient(self.root);w.grab_set()
        frame=self.ttk.Frame(w,padding=16);frame.pack(fill='both',expand=True)
        self.ttk.Label(frame,text=label,style='Section.TLabel').pack(anchor='w')
        self.ttk.Label(frame,text='Accept the limitation and continue, or reject it and retry this report. No malformed or missing report will be treated as valid data.',wraplength=700).pack(anchor='w',pady=8)
        t=self.tk.Text(frame,height=7,wrap='word',font=('Segoe UI',10));t.pack(fill='both',expand=True);t.insert('1.0',detail);t.configure(state='disabled')
        out=['cancel'];buttons=self.ttk.Frame(frame);buttons.pack(fill='x',pady=(12,0))
        def choose(value):out[0]=value;w.destroy()
        self.ttk.Button(buttons,text='Accept exception & continue',style='Blue.TButton',command=lambda:choose('accept')).pack(side='left',padx=2)
        self.ttk.Button(buttons,text='Reject & retry report',command=lambda:choose('retry')).pack(side='left',padx=2)
        self.ttk.Button(buttons,text='Cancel extraction',command=lambda:choose('cancel')).pack(side='right',padx=2)
        self.root.wait_window(w);return out[0]
    def review_records(self,groups):
        if not groups:return {}
        w=self.tk.Toplevel(self.root);w.title('FIMS | Extraction exception review');w.geometry('1000x590');w.minsize(750,420);w.transient(self.root);w.grab_set()
        frame=self.ttk.Frame(w,padding=16);frame.pack(fill='both',expand=True)
        self.ttk.Label(frame,text='Review accounting exceptions',style='Section.TLabel').pack(anchor='w')
        self.ttk.Label(frame,text=f"{sum(g['count'] for g in groups.values()):,} affected records in {len(groups)} groups. Accept retains flagged records where safe; reject excludes them from analysis. Original XML always remains intact. Invalid/out-of-period voucher dates remain raw-only regardless.",wraplength=900).pack(anchor='w',pady=8)
        tree=self.ttk.Treeview(frame,columns=('group','count','decision'),show='headings',selectmode='extended',height=8)
        for col,label,width in [('group','Exception group',620),('count','Records',85),('decision','Decision',125)]:tree.heading(col,text=label);tree.column(col,width=width)
        tree.pack(fill='both',expand=True);keys=list(groups);decisions={};out=[None]
        for i,k in enumerate(keys):tree.insert('','end',iid=str(i),values=(k,groups[k]['count'],'Pending'))
        detail=self.tk.Text(frame,height=6,wrap='word',font=('Segoe UI',10));detail.pack(fill='x',pady=6)
        def preview(event=None):
            sel=tree.selection();detail.configure(state='normal');detail.delete('1.0','end')
            if sel:
                k=keys[int(sel[0])];detail.insert('end','Sample source references (up to 8):\n'+'\n'.join(groups[k]['samples']))
            detail.configure(state='disabled')
        tree.bind('<<TreeviewSelect>>',preview)
        buttons=self.ttk.Frame(frame);buttons.pack(fill='x');counter=self.tk.StringVar(value=f'0 / {len(keys)} groups decided')
        self.ttk.Label(frame,textvariable=counter).pack(anchor='w',pady=4)
        def mark(decision,all_rows=False):
            for iid in tree.get_children() if all_rows else tree.selection():
                k=keys[int(iid)];decisions[k]=decision;tree.set(iid,'decision',decision.title())
            counter.set(f'{len(decisions)} / {len(keys)} groups decided');apply.configure(state='normal' if len(decisions)==len(keys) else 'disabled')
        def finish():
            if len(decisions)==len(keys):out[0]=decisions.copy();w.destroy()
        for label,fn in [('Accept selected',lambda:mark('accept')),('Reject selected',lambda:mark('reject')),('Accept all',lambda:mark('accept',True)),('Reject all',lambda:mark('reject',True))]:self.ttk.Button(buttons,text=label,command=fn).pack(side='left',padx=2)
        self.ttk.Button(buttons,text='Cancel extraction',command=w.destroy).pack(side='right',padx=2)
        apply=self.ttk.Button(buttons,text='Apply & save',style='Blue.TButton',command=finish,state='disabled');apply.pack(side='right',padx=2)
        if keys:tree.selection_set('0');preview()
        self.root.wait_window(w);return out[0]
    def reload(self,sid=None):
        data=list(self.v.db.execute('SELECT * FROM snapshots ORDER BY created DESC'));self.ids=[r['id'] for r in data];self.snap['values']=[f"{r['company']} | {r['start']} - {r['end']} | {r['created'][:19]}" for r in data]
        if data:self.snap.current(self.ids.index(sid) if sid in self.ids else 0)
        else:self.snap.set('No snapshot')
        self.refresh()
    def refresh(self):
        i=self.snap.current();self.m=model(self.v.db,self.ids[i]) if i>=0 else None;self.status.set(self.m['status'] if self.m else 'No financial data loaded. Discover Tally companies and extract a period.');self.context.set((self.m['company']+'  |  '+self.m['period']+'  |  Snapshot '+self.m['extracted'][:19]) if self.m else 'Select a company and reporting period');self.show()
    def choose_page(self):
        sel=self.nav.curselection()
        if sel:self.page=self.PAGES[sel[0]];self.search.set('');self.show()
    def rows(self,headers,rows):self.headers=list(headers);self.rows_data=[list(r) for r in rows];self.page_index=0;self.sort_key=None;self.render()
    def render(self):
        self.table.delete(*self.table.get_children());cols=[str(i) for i in range(len(self.headers))];self.table['columns']=cols
        for i,h in enumerate(self.headers):self.table.heading(str(i),text=h,command=lambda j=i:self.sort(j));self.table.column(str(i),width=min(340,max(115,len(h)*9)),minwidth=70,stretch=True)
        q=self.search.get().casefold()
        filtered=range(len(self.rows_data)) if not q else [i for i,row in enumerate(self.rows_data) if any(q in display(x).casefold() for x in row)]
        self.page_index=min(self.page_index,max(0,(len(filtered)-1)//self.page_size));a=self.page_index*self.page_size;b=min(a+self.page_size,len(filtered))
        for i in filtered[a:b]:self.table.insert('','end',iid=str(i),values=[display(x) for x in self.rows_data[i]],tags=('odd',) if i%2 else ())
        self.row_info.set(f'{a+1 if b else 0}–{b} of {len(filtered):,} matching rows  |  {len(self.rows_data):,} total')
        self.prev_button.configure(state='normal' if a else 'disabled');self.next_button.configure(state='normal' if b<len(filtered) else 'disabled')
    def sort(self,j):
        def k(row):
            try:return (0,money(row[j])) if row[j] is not None and str(row[j]).strip() else (2,'')
            except Exception:return (1,display(row[j]).casefold())
        rev=getattr(self,'sort_key',None)==j and not getattr(self,'sort_rev',False);self.sort_key=j;self.sort_rev=rev;self.rows_data.sort(key=k,reverse=rev);self.page_index=0;self.render()
    def show(self):
        n=self.page;self.heading.set(n)
        if n=='Executive summary':
            if not self.dashboard.winfo_manager(): self.dashboard.pack(fill='x',pady=(6,0),before=self.action.master)
            self.update_dashboard()
        else:self.dashboard.pack_forget()
        self.action.configure(state='normal' if n in ['Historical comparison','Decision support','Raw Tally reports','Accounting exceptions','Adjustments','Vouchers'] else 'disabled')
        if n=='Module availability':self.rows(['Module','State'],[(x,'Not implemented or validated') for x in ['Consolidated statements','Tally-reconciled book and adjusted profitability','Supplier profitability','Bill-wise reconciliation','GST recomputation','Damage and scrap','Cash flow','Forecasts and budgets','Multi-user permissions','Approved report workflow']]);return
        if n=='Audit log':self.rows(['Time','Actor','Event','Reference'],list(self.v.db.execute('SELECT at,actor,event,detail FROM audit ORDER BY seq DESC')));return
        if self.m and n in self.m['tables']:t=self.m['tables'][n];self.rows(t['headers'],t['rows']);return
        if n=='Raw Tally reports' and self.m:self.rows(['Report','Bytes'],list(self.v.db.execute('SELECT kind,length(payload) FROM raw WHERE snapshot=?',(self.m['snapshot'],))));return
        self.rows(['Information'],[['Use Open / action.' if n=='Decision support' or self.m else 'No snapshot available']])
    def selected(self):
        s=self.table.selection()
        if not s:raise ValueError('Select a row first')
        return self.rows_data[int(s[0])]
    def ask_fields(self,title,labels):
        vals=[]
        for label in labels:
            x=self.ask.askstring(title,label,parent=self.root)
            if x is None:return None
            vals.append(x)
        return vals
    def special(self):
        n=self.page
        if n not in ['Historical comparison','Decision support','Raw Tally reports','Accounting exceptions','Adjustments','Vouchers']:return
        if n=='Decision support':
            vals=self.ask_fields('Scenario assumptions (INR)',['Revenue','Variable costs','Fixed costs'])
            if vals:self.rows(['Measure','Result (assumption only)'],list(scenario(*vals).items()))
            return
        if not self.m:raise ValueError('Select a snapshot first')
        sid=self.m['snapshot']
        if n=='Vouchers':
            if self.headers[0]!='ID':return
            uid=self.selected()[0];self.rows(['Ledger','Signed amount'],list(self.v.db.execute('SELECT ledger,amount FROM entries WHERE snapshot=? AND uid=?',(sid,uid))))
        elif n=='Raw Tally reports':
            kind=self.selected()[0];raw=self.v.db.execute('SELECT payload FROM raw WHERE snapshot=? AND kind=?',(sid,kind)).fetchone()[0];self.text_window('Raw XML preview (first 2 MB)',xml_preview(raw))
        elif n=='Historical comparison':
            opts=[(i,r) for i,r in enumerate(self.ids) if r!=sid];choices='\n'.join(f'{i+1}: {self.snap["values"][i]}' for i,r in opts)
            if not opts:raise ValueError('No other snapshot available')
            x=self.ask.askinteger('Compare snapshots','Choose older snapshot number:\n'+choices,parent=self.root)
            if x is not None and x-1 in dict(opts):self.rows(['Voucher ID','Change'],changes(self.v.db,self.ids[x-1],sid))
        elif n=='Accounting exceptions':
            iid=self.selected()[0];statuses=['Identified','Pending review','Under investigation','Awaiting CA approval','Correction pending in Tally','Awaiting verification','Exception accepted with explanation'];x=self.ask.askinteger('Issue status','\n'.join(f'{i+1}: {s}' for i,s in enumerate(statuses)),minvalue=1,maxvalue=len(statuses),parent=self.root)
            if x is None:return
            vals=self.ask_fields('Issue details',['Resolution remarks (required)','Responsible person (optional)'])
            if not vals or not vals[0].strip():return
            with self.v.transaction() as db:db.execute('UPDATE issues SET status=?,remarks=?,owner=? WHERE id=?',(statuses[x-1],vals[0],vals[1],iid));self.v.log('issue_status',iid+' '+statuses[x-1])
            self.refresh()
        elif n=='Adjustments':
            vals=self.ask_fields('Provisional adjustment',['Description','Supporting source','Expected expense','Already recorded expense'])
            if vals:
                if not all(vals):raise ValueError('All fields required')
                money(vals[2]);money(vals[3]);aid=uuid.uuid4().hex
                with self.v.transaction() as db:db.execute('INSERT INTO adjustments VALUES(?,?,?,?,?,?,?,?,?)',(aid,sid,*vals,'Pending','Pending',now()));self.v.log('adjustment_draft',aid)
                self.refresh()
    def import_tb(self):
        if not self.m:raise ValueError('Select a snapshot first')
        path=self.fd.askopenfilename(title='CA-reviewed trial balance CSV',filetypes=[('CSV','*.csv')]);
        if not path:return
        rows=read_csv(path);result=calculate(rows);preview='\n'.join(f'{k}: {v}' for k,v in result['Profit and loss'])
        if not self.msg.askyesno('Confirm supplementary statement',self.m['company']+' | '+self.m['period']+'\n'+preview+'\nConfirm CA review of classifications, period, stock and balances. Not a Tally reconciliation.'):return
        iid=uuid.uuid4().hex
        with self.v.transaction() as db:db.execute('INSERT INTO statement_imports VALUES(?,?,?,?,?)',(iid,self.m['snapshot'],now(),Path(path).name,json.dumps(rows)));self.v.log('supplementary_tb_import',iid)
        self.refresh();self.auto_backup()
    def export_report(self,only_pdf=False):
        if not self.m:raise ValueError('Select a snapshot first')
        if not self.msg.askyesno('Confidential export','Exported reports are not encrypted. Save only to authorised local storage. Continue?'):return
        opts=[('PDF','*.pdf')] if only_pdf else [('Excel','*.xlsx'),('PDF','*.pdf'),('Word','*.docx'),('PowerPoint','*.pptx')];p=self.fd.asksaveasfilename(initialfile='FIMS-report',defaultextension='.pdf' if only_pdf else '.xlsx',filetypes=opts)
        if not p:return
        m=model(self.v.db,self.m['snapshot']);export(m,p)
        with self.v.transaction() as db:db.execute('INSERT INTO reports VALUES(?,?,?,?)',(m['version'],m['snapshot'],m['generated'],json.dumps(m)));self.v.log('plaintext_export',m['version'])
        self.auto_backup();self.status.set('Report exported - provisional, unencrypted.')
        if only_pdf and os.name=='nt':os.startfile(p)
    def text_window(self,title,text):
        w=self.tk.Toplevel(self.root);w.title(title);w.geometry('920x650');t=self.tk.Text(w,wrap='word',font=('Consolas',10));t.pack(fill='both',expand=True);t.insert('1.0',text);t.configure(state='disabled');return w
    def preview(self):
        if not self.m:raise ValueError('Select a snapshot first')
        txt='\n\n'.join(n+'\n'+'\n'.join(lines) for n,lines in report_sections(self.m));w=self.text_window('Print preview - export PDF and print using your PDF viewer',txt);self.ttk.Button(w,text='Save / open PDF for printing',command=lambda:self.safe(lambda:self.export_report(True))).pack(pady=8)
    def auto_backup(self):
        return None
    def backup(self):
        return None
    def close(self):
        if self.busy:self.msg.showwarning('FIMS','Tally operation in progress. Close after it completes.');return
        reap_workers()
        if _ACTIVE_WORKERS:self.msg.showinfo('FIMS','A completed operation is still finalizing. Close after it finishes.');return
        runtime_event('User/session requested orderly close')
        try:self.v.close()
        finally:self.root.destroy()

# MIS calculation and presentation layer (v0.3). All financial amounts use Decimal.
from collections import defaultdict
from itertools import groupby
from functools import lru_cache
import zlib

MIS_GROUPS={
 'sales accounts':'Sales','purchase accounts':'Purchases','direct incomes':'Direct income','direct income':'Direct income','indirect incomes':'Other income','indirect income':'Other income',
 'direct expenses':'Direct costs','indirect expenses':'Operating expenses','sundry debtors':'Receivables','sundry creditors':'Payables','cash-in-hand':'Cash and bank','bank accounts':'Cash and bank','bank od a/c':'Current borrowings','bank occ a/c':'Current borrowings','stock-in-hand':'Inventory','fixed assets':'Fixed assets','investments':'Investments (review maturity)','current assets':'Other current assets','current liabilities':'Other current liabilities','duties & taxes':'GST and statutory (mixed)','capital account':'Partners capital','reserves & surplus':'Partners capital','deposits (asset)':'Other current assets','loans & advances (asset)':'Other current assets','provisions':'Other current liabilities','loans (liability)':'Borrowings (review maturity)','secured loans':'Borrowings (review maturity)','unsecured loans':'Borrowings (review maturity)','profit & loss a/c':'Retained earnings','profit and loss a/c':'Retained earnings','misc. expenses (asset)':'Other noncurrent assets'}
MIS_PL=['Sales','Purchases','Direct income','Other income','Direct costs','Operating expenses','Depreciation','Finance costs','Tax expense']
MIS_AS=['Receivables','Cash and bank','Inventory','Fixed assets','Other current assets','Other noncurrent assets','Investments (review maturity)']
MIS_LI=['Payables','Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Other current liabilities','Other noncurrent liabilities','GST and statutory (mixed)','Partners capital','Retained earnings']
MIS_CATS=MIS_PL+MIS_AS+MIS_LI+['Unmapped']
MIS_FIELDS=[('stock_mode','Stock treatment (periodic / cost-booked)'),('stock_open','Opening stock at period start (Tally reported INR)'),('stock_close','Closing stock at period end (Tally reported INR)'),('book_profit','Tally P&L net profit (read-only)'),('opening_confirmed','Period-start balance availability (automatic)'),('credit_sales','Identified credit sales (voucher estimate), INR'),('credit_purchases','Identified credit purchases (voucher estimate), INR'),('quick_exclusions','Other illiquid current assets to exclude, INR'),('budget_sales','Budget sales, INR'),('budget_profit','Budget profit, INR'),('variable_cost','Scenario variable costs, INR'),('fixed_cost','Scenario fixed costs, INR'),('damage_gross','Gross economic damage loss, INR'),('scrap_recovery','Scrap recovery against same loss, INR'),('other_recovery','Other damage compensation, INR'),('damage_extra','Incremental handling costs not already included, INR'),('gst_book','Booked GST liability from verified schedule, INR'),('gst_review','CA-approved recomputed GST liability, INR')]
MIS_CORE=['Executive summary','Trial balance','Native Tally trial balance','Native TB reconciliation','Trial balance check','Automatic financial sources','Native Tally P&L','Native Tally balance sheet','Native Tally stock summary','Profit and loss','Balance sheet','Ratios','Working capital','Monthly trends','Sales','Purchases','Income and expenses','Receivables','Payables','Inventory summary','Inventory','Inventory item exceptions','Cash flow','Cash reconciliation','Adjustments','Profit bridge','Budget and variance','Monthly budget and variance','Quarterly budget and variance','Annual budget','Decision support','Damage and scrap','GST analysis','Management observations','Reporting flags','Flag review history','Recovered extraction flags','Reliability and gaps','Extraction coverage','Accounting exceptions']

MIS_CORE[10:10]=['P&L by Tally head','P&L head layout','Profit reconciliation','Head budget and variance','Monthly head budgets','Quarterly head budgets','Annual head budgets','Advances from customers','Advances to suppliers']

def mis_norm(s):return ''.join(c for c in str(s or '') if not (0x2400<=ord(c)<=0x241f or ord(c)==127)).strip().casefold()
def mis_add(*args):return None if any(x is None for x in args) else sum(args,D(0))
def mis_sub(a,b):return None if a is None or b is None else a-b
def mis_div(a,b,factor=1):return None if a is None or b is None or b<=0 else a/b*factor
def mis_num(v):
    try:return money(v)
    except (ValueError,InvalidOperation,TypeError):return None

def mis_config(db,sid):
    r=db.execute('SELECT v FROM metadata WHERE k=?',('mis:'+sid,)).fetchone()
    return json.loads(r[0]) if r else {'mapping':{},'inputs':{}}

def mis_classify(ledger,parent,groups,overrides):
    if ledger in overrides and overrides[ledger] in MIS_CATS:return overrides[ledger],'CA mapping'
    if ledger.startswith('[FIMS unresolved'):return 'Unmapped','Unresolved source name'
    g=mis_norm(parent);seen=set()
    # More specific expense categories require explicit user mapping, not name heuristics.
    if mis_norm(ledger) in ('profit & loss a/c','profit and loss a/c'):return 'Retained earnings','Tally reserved ledger name'
    while g and g not in seen:
        if g in MIS_GROUPS:
            cat=MIS_GROUPS[g];label=mis_norm(ledger)
            if cat in ('Operating expenses','Direct costs'):
                if re.match(r'^(depreciation|amortisation|amortization)\b',label):return 'Depreciation','Expense name rule; review mapping'
                if re.match(r'^(income tax expense|income tax provision|provision for income tax|current tax expense|deferred tax expense)\b',label):return 'Tax expense','Expense name rule; review entity and accounting policy'
                if re.match(r'^(interest on (?:cc|business loan|machinery loan|bank|term loan|overdraft|loan)|loan processing charges)\b',label):return 'Finance costs','Borrowing expense name rule; review mapping'
                if label in ('freight inwards','freight inward','carriage inwards'):return 'Direct costs','Inward freight reporting rule; review mapping'
            return cat,'Tally group: '+g
        seen.add(g);g=groups.get(g,'')
    return 'Unmapped','No supported group ancestor'

def mis_months(start,end):
    a=datetime.date.fromisoformat(start).replace(day=1);b=datetime.date.fromisoformat(end)
    while a<=b:
        yield a.strftime('%Y-%m');a=datetime.date(a.year+(a.month==12),a.month%12+1,1)

# Native report readers. Never sum exploded parent and child rows together.
BUDGET_LINES=[('Net sales','income'),('Purchases','expense'),('Direct costs','expense'),('Cost of goods sold','expense'),('Gross profit','income'),('Direct income','income'),('Other income','income'),('Operating expenses','expense'),('Depreciation','expense'),('Finance costs','expense'),('Tax expense','expense'),('EBITDA','income'),('Operating profit incl. other income','income'),('Book profit (Tally reported)','income'),('Reconstructed profit','income'),('Closing inventory','neutral'),('Receivables','neutral'),('Payables','neutral'),('Cash and bank','neutral'),('Net working capital','neutral')]
ACTUAL_INPUT_KEYS={'pl_sign','pl_sales','pl_purchases','pl_direct','pl_direct_income','pl_other_income','pl_indirect','native_assets','native_current_assets','native_current_liabilities','native_capital','native_retained','native_gross','stock_mode','stock_open','stock_close','book_profit','opening_confirmed','credit_sales','credit_purchases','quick_exclusions','gst_book'}

def budget_key(db,sid):
    r=db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(sid,)).fetchone()
    return 'budget:'+digest(json.dumps(list(r),ensure_ascii=False).encode())

def get_budget(db,sid,cfg=None):
    r=db.execute('SELECT v FROM metadata WHERE k=?',(budget_key(db,sid),)).fetchone()
    if r:return json.loads(r[0])
    old=(cfg or mis_config(db,sid)).get('inputs',{})
    return {n:old[k] for n,k in [('Net sales','budget_sales'),('Book profit (Tally reported)','budget_profit')] if old.get(k) not in (None,'')}

MONTHLY_BASE=['Net sales','Purchases','Direct costs','Opening inventory','Closing inventory','Direct income','Other income','Operating expenses','Depreciation','Finance costs','Tax expense']
def monthly_budget_key(db,sid):
    r=db.execute('SELECT company,start FROM snapshots WHERE id=?',(sid,)).fetchone();dt=datetime.date.fromisoformat(r[1]);fy=dt.year if dt.month>=4 else dt.year-1
    return 'monthly-budget:'+digest(json.dumps([r[0],fy],ensure_ascii=False).encode())
def get_monthly_budget(db,sid):
    row=db.execute('SELECT v FROM metadata WHERE k=?',(monthly_budget_key(db,sid),)).fetchone();return json.loads(row[0]) if row else {}
def monthly_derived(data):
    v={k:mis_num(data.get(k)) for k in MONTHLY_BASE};v['Cost of goods sold']=mis_add(v['Purchases'],v['Direct costs'],mis_sub(v['Opening inventory'],v['Closing inventory']));v['Gross profit']=mis_sub(mis_add(v['Net sales'],v['Direct income']),v['Cost of goods sold']);v['EBITDA']=mis_sub(mis_add(v['Gross profit'],v['Other income']),v['Operating expenses']);v['Operating profit incl. other income']=mis_sub(v['EBITDA'],v['Depreciation']);v['Reconstructed profit']=mis_sub(mis_sub(v['Operating profit incl. other income'],v['Finance costs']),v['Tax expense']);v['Gross margin %']=mis_div(v['Gross profit'],v['Net sales'],100);v['Net margin %']=mis_div(v['Reconstructed profit'],v['Net sales'],100);return v

def native_pairs(root, names, amounts):
    """Pair within the same XML container; never associate with a later unrelated name."""
    for parent in root.iter():
        children=list(parent)
        for a,b in zip(children,children[1:]):
            if a.tag in names and b.tag in amounts:
                label=(a.findtext('.//DSPDISPNAME') or a.findtext('.//BSDISPNAME') or a.findtext('.//PLDISPNAME') or a.text or '').strip()
                if label:yield label,a,b

_native_parse_scope=threading.local()
def native_root(db,sid,kind):
    cache=getattr(_native_parse_scope,'cache',None);key=(id(db),sid,kind)
    if cache is not None and key in cache:return cache[key]
    rec=db.execute('SELECT payload FROM raw WHERE snapshot=? AND kind=?',(sid,kind)).fetchone()
    if rec:memory_guard(len(rec[0])*5,'Reading saved native report')
    root=parse(rec[0]) if rec else None
    # Bound optional parsed-report retention; larger reports can be reparsed
    # without retaining many native trees throughout MIS calculation.
    if cache is not None and (not rec or len(rec[0])<=2*1024*1024):
        if len(cache)>=6:cache.pop(next(iter(cache)))
        cache[key]=root
    return root

def report_cell(node):
    try:return tally_amount_node(node)
    except (ValueError,InvalidOperation,TypeError):return None

def tb_side(b,prefix):
    # Native report releases can omit an unused side entirely. A present
    # amount column (including an explicitly empty cell) establishes the row.
    dr=b.find('.//'+prefix+'DRAMTA');cr=b.find('.//'+prefix+'CRAMTA')
    if dr is None and cr is None:return None
    dv=report_cell(dr) if dr is not None else D(0);cv=report_cell(cr) if cr is not None else D(0)
    if dv is None or cv is None:return None
    return abs(dv),abs(cv)

def native_tb_full(db,sid):
    root=native_root(db,sid,'trial_balance')
    if root is None:return []
    out=[]
    for label,a,b in native_pairs(root,('DSPACCNAME',),('DSPACCINFO',)):
        op=tb_side(b,'DSPOP') or tb_side(b,'DSPOPN')
        cl=tb_side(b,'DSPCL')
        if op is not None or cl is not None:out.append((label,op,cl))
    return out

def statement_rows(db,sid,kind):
    root=native_root(db,sid,kind)
    if root is None:return []
    out=[]
    for label,a,b in native_pairs(root,('DSPACCNAME','BSNAME','PLNAME'),('PLAMT','BSAMT','DSPACCINFO')):
        main=[report_cell(x) for tag in ('PLMAINAMT','BSMAINAMT') for x in b.iter(tag)]
        sub=[report_cell(x) for tag in ('PLSUBAMT','BSSUBAMT') for x in b.iter(tag)]
        # Empty/zero transfer columns must not mask a populated sub-column.
        vals=([v for v in main if v not in (None,D(0))] or [v for v in sub if v not in (None,D(0))] or main or sub) if kind=='profit_loss' and re.match(r'^(?:gross|net)\b',statement_key(label)) else ([v for v in main if v!=D(0)] or [v for v in sub if v!=D(0)] or main or sub)
        if not vals and not len(b) and (b.text or '').strip():vals=[report_cell(b)]
        if not vals:
            vals=[report_cell(x) for x in b.iter() if x.tag in ('PLAMOUNT','BSAMOUNT','DSPAMOUNT') and (x.text or '').strip()]
        # For explicit profit/loss captions, mirrored opposite-side values
        # may be repeated in one amount container. Preserve magnitude only.
        key=statement_key(label)
        if vals and all(v is not None for v in vals):
            if all(v==vals[0] for v in vals):out.append((label,vals[0],a.tag,b.tag))
            elif re.match(r'^(?:gross|net) (?:profit|loss)\b',key) and len({abs(v) for v in vals if v!=0})==1:out.append((label,next(v for v in vals if v!=0),a.tag,b.tag))
    return out

def native_rows(db,sid,kind):
    if kind=='trial_balance':return [(n,*cl) for n,op,cl in native_tb_full(db,sid) if cl is not None]
    if kind in ('profit_loss','balance_sheet'):return [(n,v) for n,v,_,_ in statement_rows(db,sid,kind)]
    root=native_root(db,sid,kind)
    if root is None:return []
    out=[]
    if kind=='stock_summary':
        for label,a,b in native_pairs(root,('DSPACCNAME','DSPSTKNAME'),('DSPSTKINFO',)):
            v=report_cell(b.find('DSPSTKCL/DSPCLAMTA'))
            if v is not None:out.append((label,-v))
    return out

def statement_key(label):
    k=re.sub(r'\s+',' ',mis_norm(label)).strip(' :.-')
    k=k.replace('nett ','net ').replace('(', ' ').replace(')', ' ');return re.sub(r'\s+',' ',k).strip(' :.-')

def statement_value(rows,labels,*,profit_sign=None):
    """A gross profit/loss carried forward can occur twice on opposite sides.
    Only explicit matching captions qualify; distinct magnitudes are ambiguous.
    """
    keys={statement_key(x) for x in labels};selected=[v for n,v,*_ in rows if statement_key(n) in keys]
    if not selected:return None
    if profit_sign is not None:
        mags={abs(v) for v in selected};return next(iter(mags))*profit_sign if len(mags)==1 else None
    return selected[0] if all(v==selected[0] for v in selected) else None

def profit_total(rows,level):
    """Read explicit profit/loss labels, ignoring empty mirrored transfer cells.
    Unqualified signed Profit/Loss totals need a separate component cross-check.
    Never use the balance-sheet P&L account as a period result.
    """
    positive=set();negative=set();zeros=False
    for n,v,*_ in rows:
        k=statement_key(n)
        m=re.fullmatch(level+r' (profit|loss)(?:\s+(?:c/o|b/f|b/d|c/d|carried over|carried forward|brought forward|brought down|carried down|for the period|for the year|after tax|transferred to .+|carried over to .+|carried forward to .+))?',k)
        if not m or v is None:continue
        if v==0:zeros=True;continue
        (positive if m[1]=='profit' else negative).add(abs(v))
    if len(positive)>1 or len(negative)>1 or (positive and negative):return None
    if negative:return -next(iter(negative))
    if positive:return next(iter(positive))
    return D(0) if zeros else None


def native_opening_map(db,sid):
    return unique_named([(n,*op) for n,op,cl in native_tb_full(db,sid) if op is not None])

def raw_ledger_balances(db,sid):
    root=native_root(db,sid,'ledgers');out={};dups=set()
    if root is not None:
        for x in root.iter('LEDGER'):
            n=mis_norm(name(x))
            if not n:continue
            if n in out:dups.add(n)
            out[n]=(report_cell(x.find('OPENINGBALANCE')),report_cell(x.find('CLOSINGBALANCE')))
    return {n:v for n,v in out.items() if n not in dups}

def unique_named(rows):
    vals={};duplicates=set()
    for row in rows:
        k=mis_norm(row[0]).rstrip(' :')
        if k in vals:duplicates.add(k)
        vals[k]=row[1:]
    return {k:v for k,v in vals.items() if k not in duplicates}

def automatic_sources(db,sid,ledger_rows,groups,classification,start,*,prior_lookup=True):
    warnings=[];source={};inp={};tb=[];pl=[];bs=[]
    for kind,target in [('trial_balance','tb'),('profit_loss','pl'),('balance_sheet','bs')]:
        try:
            rows=native_rows(db,sid,kind)
            if kind=='trial_balance':tb=rows
            elif kind=='profit_loss':pl=rows
            else:bs=rows
        except (ValueError,E.ParseError,UnicodeError):warnings.append((kind+' XML','Native report could not be parsed; original retained','Financial reports'))
    tbmap=unique_named(tb);plmap=unique_named(pl);bsmap=unique_named(bs)
    try:opmap=native_opening_map(db,sid)
    except (ValueError,E.ParseError,UnicodeError):opmap={}
    try:raw_bal=raw_ledger_balances(db,sid)
    except (ValueError,E.ParseError,UnicodeError):raw_bal={}
    opening_sources={};previous_close={};previous_stock=None;previous_id=None
    if prior_lookup and start[5:]!='04-01':
        previous_day=(datetime.date.fromisoformat(start)-datetime.timedelta(days=1)).isoformat()
        ref=db.execute("SELECT p.id,p.start FROM snapshots p JOIN snapshots c ON c.company=p.company WHERE c.id=? AND p.end=? AND p.id!=c.id AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=p.id) AND EXISTS(SELECT 1 FROM raw WHERE snapshot=p.id AND kind='ledgers') ORDER BY p.start ASC,p.created DESC,p.id DESC LIMIT 1",(sid,previous_day)).fetchone()
        if ref:
            previous_id=ref[0];prevrows=list(db.execute('SELECT name,parent,opening,closing FROM ledgers WHERE snapshot=?',(previous_id,)))
            prevclass={r[0]:classification.get(r[0],mis_classify(r[0],r[1],groups,{})) for r in prevrows}
            try:
                prevrows,previnput,_,_,_,_,_=automatic_sources(db,previous_id,prevrows,groups,prevclass,ref[1],prior_lookup=False)
                previous_close={k:v[0] for k,v in unique_named([(r[0],mis_num(r[3])) for r in prevrows]).items() if v[0] is not None}
                previous_stock=mis_num(previnput.get('stock_close'))
            except (ValueError, E.ParseError, UnicodeError, InvalidOperation):previous_id=None
    # Match unique ledger names only, not group totals or duplicate rows.
    counts=defaultdict(int)
    for n,g,o,b in ledger_rows:counts[mis_norm(n)]+=1
    adjusted=[];native_count=0;diffs=0;ledger_source={}
    for n,g,o,b in ledger_rows:
        k=mis_norm(n);v=tbmap.get(k);original=mis_num(b)
        raw_o,raw_b=raw_bal.get(k,(None,None))
        if original is None and raw_b is not None:b=amount(raw_b);original=raw_b
        op=opmap.get(k) if k not in groups and k not in MIS_GROUPS and counts[k]==1 else None
        if op is not None:o=amount(op[1]-op[0]);opening_sources[n]='Native Tally TB opening'
        elif start[5:]=='04-01':
            if mis_num(o) is None and raw_o is not None:o=amount(raw_o)
            opening_sources[n]='Tally ledger opening (FY-start convention)' if mis_num(o) is not None else 'Unavailable'
        elif counts[k]==1 and k in previous_close and classification[n][0] not in MIS_PL:o=amount(previous_close[k]);opening_sources[n]='Prior-day Tally closing balance (matched ledger; provisional)'
        else:o=None;opening_sources[n]='Unavailable for custom period (FY master opening not substituted)'
        if v is not None and counts[k]==1 and k not in groups and k not in MIS_GROUPS and not n.startswith('[FIMS unresolved'):
            b=amount(v[1]-v[0]);native_count+=1
            if original is not None and original!=mis_num(b):diffs+=1
            ledger_source[n]='Native Tally Trial Balance'
        else:ledger_source[n]='Tally ledger collection'
        adjusted.append((n,g,o,b))
    if diffs:warnings.append(('Trial balance differences',f'{diffs} native ledger balances differ from ledger collection; native TB used for matched rows. Correct in Tally and refresh.','Trial balance, balance sheet'))
    if not tb:warnings.append(('Native trial balance unavailable','Using imported Tally ledger balances; native report schema not recognised or absent.','Trial balance'))
    elif native_count==0:warnings.append(('Native trial balance scope','Native report has group totals only or no unique ledger matches; ledger collection supplies detail. Group totals shown separately.','Trial balance'))
    # The native P&L opening line is debit, closing is credit. Balance sheet stock is debit.
    def assign(key,v,basis):
        if v is not None:inp[key]=amount(v);source[key]=basis
    def val(mapping,labels):
        candidates=[mapping[k][0] for k in labels if k in mapping]
        return candidates[0] if len(candidates)==1 else None
    opening=statement_value(pl,('opening stock','opening inventory'));closing=statement_value(bs,('stock-in-hand','closing stock','stock in hand','closing inventory'))
    # Closing stock may be displayed as a credit in P&L or as a debit-signed
    # stock amount. Prefer the balance sheet and Stock Summary, not abs().
    pl_closing=statement_value(pl,('closing stock','closing inventory'))
    if opening is not None:assign('stock_open',-opening,'Tally P&L opening stock (debit convention)')
    bs_orient=[]
    for label in ('fixed assets','investments'):
        v=statement_value(bs,(label,));t=tbmap.get(label)
        if v is not None and t is not None and v!=0:
            expected=t[1]-t[0]
            if v==expected:bs_orient.append(1)
            elif -v==expected:bs_orient.append(-1)
    bs_sign=-1 if bs_orient and set(bs_orient)=={-1} else 1
    if len(set(bs_orient))>1:warnings.append(('Balance sheet sign convention','Mixed report/TB sign comparisons; review source scope.','Balance sheet'))
    if closing is not None:assign('stock_close',-closing*bs_sign,'Tally balance sheet stock (debit sign; TB calibration where available)')
    if 'stock_open' not in inp and 'opening stock' in tbmap and start[5:]=='04-01':
        d,c=tbmap['opening stock'];assign('stock_open',d-c,'Native Trial Balance explicit opening stock row')
    if 'stock_close' not in inp:
        labels=[k for k in ('closing stock','stock-in-hand','stock in hand') if k in tbmap]
        if len(labels)==1 and labels[0]!='closing stock':
            d,c=tbmap[labels[0]];assign('stock_close',d-c,'Native Trial Balance stock-in-hand asset row')
    # Stock Summary uses debit-signed monetary balances. Do not use quantity signs.
    try:
        stmap=unique_named(native_rows(db,sid,'stock_summary'))
        stocktotal=val(stmap,('grand total','total','closing stock','stock-in-hand','stock in hand'))
        if 'stock_close' not in inp and stocktotal is not None:assign('stock_close',stocktotal,'Native Stock Summary explicit total; debit sign normalised')
    except (ValueError,E.ParseError,UnicodeError):pass
    stock_ledgers=[r for r in adjusted if classification[r[0]][0]=='Inventory']
    if stock_ledgers:
        if 'stock_close' not in inp and all(mis_num(r[3]) is not None for r in stock_ledgers):assign('stock_close',-sum((mis_num(r[3]) for r in stock_ledgers),D(0)),'Tally stock-in-hand ledger values')
        if 'stock_open' not in inp and start[5:]=='04-01' and all(mis_num(r[2]) is not None for r in stock_ledgers):assign('stock_open',-sum((mis_num(r[2]) for r in stock_ledgers),D(0)),'Tally stock-in-hand ledger opening values (FY start)')
    # Resolve stock P&L sign by a native gross-profit identity if available.
    # Native gross profit includes direct income; all components come from
    # the same statement, not unrelated voucher movements.
    native_gp=profit_total(pl,'gross');native_np=profit_total(pl,'net')
    pl_groups={}
    for key,labels in [('sales',('sales accounts','sales')),('purchases',('purchase accounts','purchases')),('direct',('direct expenses',)),('direct_income',('direct incomes','direct income')),('other_income',('indirect incomes','indirect income','other income')),('indirect',('indirect expenses',))]:
        # Prefer exact group captions, not similarly named ledger children.
        v=statement_value(pl,labels[:1])
        if v is None and len(labels)>1:v=statement_value(pl,labels[1:])
        if v is not None:pl_groups[key]=v if key in ('sales','direct_income','other_income') else -v
    # Some releases render the whole statement using the opposite sign.
    # Calibrate against matched native trial-balance group amounts at FY start.
    orient=[]
    if start[5:]=='04-01':
        for k,label in [('sales','sales accounts'),('purchases','purchase accounts'),('direct','direct expenses'),('indirect','indirect expenses')]:
            if k not in pl_groups or label not in tbmap or pl_groups[k]==0:continue
            d,c=tbmap[label];expected=c-d if k=='sales' else d-c
            if expected==pl_groups[k]:orient.append(1)
            elif expected==-pl_groups[k]:orient.append(-1)
    pl_sign=-1 if orient and set(orient)=={-1} else 1
    if pl_sign==-1:
        pl_groups={k:-v for k,v in pl_groups.items()}
        if opening is not None:assign('stock_open',opening,'Native P&L opening stock; report sign calibrated to native TB')
    elif len(set(orient))>1:warnings.append(('P&L sign convention','Mixed native report/TB sign comparisons; inspect source evidence and period scope.','Profit and loss'))
    # Native reports may use unsigned side-specific columns rather than a single
    # sign convention. Exact magnitude matches to the same-period TB resolve that.
    if start[5:]=='04-01':
        for k,label in [('sales','sales accounts'),('purchases','purchase accounts'),('direct','direct expenses'),('indirect','indirect expenses'),('direct_income','direct incomes'),('other_income','indirect incomes')]:
            if k in pl_groups and label in tbmap:
                d,c=tbmap[label];expected=c-d if k in ('sales','direct_income','other_income') else d-c
                if abs(expected)==abs(pl_groups[k]) and expected!=pl_groups[k]:
                    pl_groups[k]=expected
                    warnings.append(('P&L side calibration',label+' magnitude agrees with native TB; side normalised to TB.','Profit and loss'))
    if opening is not None and 'opening stock' in tbmap and start[5:]=='04-01':
        d,c=tbmap['opening stock'];expected=d-c
        if abs(expected)==abs(opening):assign('stock_open',expected,'Native P&L opening stock matched to TB')
    for k,v in pl_groups.items():assign('pl_'+k,v,'Native Tally P&L group amount (sign calibrated where native TB comparison available)')
    assign('pl_sign',D(pl_sign),'P&L amount sign orientation; native Tally TB cross-check where available')
    if 'stock_close' not in inp and pl_closing is not None:
        candidates={pl_closing,-pl_closing};opening_amount=mis_num(inp.get('stock_open'))
        selected=None
        if native_gp is not None and opening_amount is not None and all(k in pl_groups for k in ('sales','purchases','direct')):
            matches=[c for c in candidates if abs(pl_groups['sales']+pl_groups.get('direct_income',D(0))-pl_groups['purchases']-pl_groups['direct']-opening_amount+c-native_gp)<=D('.01')]
            if len(matches)==1:selected=matches[0]
        if selected is not None:assign('stock_close',selected,'Native P&L closing stock; sign reconciled to native gross profit')
        elif pl_closing==0:assign('stock_close',D(0),'Native P&L explicit zero closing stock')
        elif orient and len(set(orient))==1:assign('stock_close',pl_closing*pl_sign,'Native P&L credit-side closing stock; sign calibrated against TB; provisional')
        else:warnings.append(('Closing stock sign','Native P&L closing stock exists but debit/credit presentation could not be reconciled; prefer Stock Summary or Balance Sheet monetary total.','Profit, inventory'))
    # Use monetary fields only, including negative monetary values; never use quantities.
    raw_stock=db.execute("SELECT payload FROM raw WHERE snapshot=? AND kind='stock'",(sid,)).fetchone()
    if raw_stock and ('stock_open' not in inp or 'stock_close' not in inp):
        try:
            items=[x for x in parse(raw_stock[0]).iter('STOCKITEM') if name(x) or any((x.findtext(t) or '').strip() for t in ('PARENT','OPENINGVALUE','CLOSINGVALUE','CLOSINGBALANCE'))];names=[mis_norm(name(x)) for x in items]
            if items and all(names) and len(set(names))==len(names):
                for key,field in [('stock_open','OPENINGVALUE'),('stock_close','CLOSINGVALUE')]:
                    vs=[report_cell(x.find(field)) for x in items]
                    if key not in inp and all(v is not None for v in vs) and (key!='stock_open' or start[5:]=='04-01'):
                        assign(key,-sum(vs,D(0)),'Complete Tally stock item monetary values; debit sign normalised; provisional valuation')
        except (ValueError,E.ParseError,UnicodeError):pass
    if 'stock_open' not in inp and previous_stock is not None:assign('stock_open',previous_stock,'Prior-day Tally closing monetary stock value; provisional')
    if 'stock_open' in inp and 'stock_close' in inp:inp['stock_mode']='periodic'
    for key,labels,sign in [('native_assets',('total assets','assets total','total of assets'),-1),('native_current_assets',('current assets',),-1),('native_current_liabilities',('current liabilities',),1),('native_capital',('capital account',),1)]:
        v=val(bsmap,labels)
        if v is not None:assign(key,sign*v*bs_sign,'Native Balance Sheet explicit '+labels[0])
    # Native Balance Sheet P&L account is a closing equity balance, not monthly profit.
    retained=statement_value(bs,('profit & loss a/c','profit and loss a/c','profit & loss account','profit and loss account'))
    if retained is not None and (retained==0 or (bs_orient and len(set(bs_orient))==1)):
        assign('native_retained',retained*bs_sign,'Native Balance Sheet closing Profit & Loss account; sign calibrated to TB')
    if native_gp is not None:assign('native_gross',native_gp,'Native Tally P&L explicit gross profit/loss (duplicate transfer rows reconciled)')
    if native_np is not None:assign('book_profit',native_np,'Native Tally P&L explicit net profit/loss (duplicate transfer rows reconciled)')
    if adjusted and all(mis_num(r[2]) is not None for r in adjusted):
        inp['opening_confirmed']='yes';source['opening_confirmed']='Native TB period opening, FY-start ledger opening or matched prior-day closing, provisional'
    else:inp['opening_confirmed']='no';source['opening_confirmed']='Some opening fields missing; available opening amounts retained'
    if any(mis_num(inp.get(k)) is not None and mis_num(inp[k])<0 for k in ('stock_open','stock_close')):warnings.append(('Negative inventory monetary value','Reported monetary value retained; review valuation in Tally. Item quantity signs are ignored.','Profit, balance sheet, ratios'))
    return adjusted,inp,source,tb,ledger_source,warnings,opening_sources

def mis_model(db,sid,*,include_evidence=True,compact=False):
    previous=getattr(_native_parse_scope,'cache',None)
    _native_parse_scope.cache={}
    try:
        m=_mis_model_impl(db,sid,include_evidence=include_evidence,compact=compact)
        warnings=revision_notes(db,sid)
        fallback=fallback_note(db,sid)
        if fallback:warnings.append(fallback)
        if warnings:
            m['status']+=' | Historical import review required; figures remain provisional'
            flags=m['tables'].get('Reporting flags')
            if flags is not None:
                flags['rows'].append(['Historical import review','Saved period retained; verify overlap / coverage before reliance','Financial reports','OPEN — '+ ' '.join(warnings)])
            # Old acknowledgements do not cover new overlap/fallback warnings.
            fp=digest(json.dumps([m.get('flag_fingerprint'),warnings],ensure_ascii=False).encode())
            m['flag_fingerprint']=fp
            saved=mis_config(db,sid).get('report_review',{})
            m['flags_accepted']=bool(saved.get('fingerprint')==fp)
            if m['flags_accepted'] and flags:
                for row in flags['rows']:row[3]='ACCEPTED FOR PROVISIONAL REPORTING — verify before reliance'
        return m
    finally:_native_parse_scope.cache=previous

def _mis_model_impl(db,sid,*,include_evidence=True,compact=False):
    # Reuse original evidence and export tables, but defer raw-report flattening.
    s=db.execute('SELECT * FROM snapshots WHERE id=?',(sid,)).fetchone()
    if not s:raise ValueError('Select a snapshot')
    cfg=mis_config(db,sid);inp={k:v for k,v in cfg.get('inputs',{}).items() if k not in ACTUAL_INPUT_KEYS};over=cfg.get('mapping',{}); tables={}
    def table(n,h,rows):tables[n]={'headers':h,'rows':[[amount(v.quantize(D('.01'))) if isinstance(v,D) and h[i] in ('Share %','Sales change %','Variance %','Value share %') else amount(v) if isinstance(v,D) else v for i,v in enumerate(r)] for r in rows]}
    def inputs(k):return mis_num(inp.get(k))
    def pairs(n,rows):table(n,['Measure','Amount / value','Basis / limitation'],rows)
    present={r[0] for r in db.execute('SELECT kind FROM raw WHERE snapshot=?',(sid,))}
    groups={};gr=db.execute("SELECT payload FROM raw WHERE snapshot=? AND kind='groups'",(sid,)).fetchone()
    group_error=False
    if gr:
        try:
            for x in native_root(db,sid,'groups').iter('GROUP'):
                if name(x):groups[mis_norm(name(x))]=mis_norm(x.findtext('PARENT'))
        except (ValueError,E.ParseError,UnicodeError):group_error=True
    ledger_rows=list(db.execute('SELECT name,parent,opening,closing FROM ledgers WHERE snapshot=? ORDER BY name',(sid,)))
    lm={r[0]:mis_classify(r[0],r[1],groups,over) for r in ledger_rows};ledger_rows,auto,auto_source,native_tb,ledger_source,source_warnings,opening_sources=automatic_sources(db,sid,ledger_rows,groups,lm,s['start']);inp.update(auto);lookup={};collisions=set()
    for n in lm:
        k=mis_norm(n)
        if k in lookup:collisions.add(k)
        lookup[k]=n
    for k in collisions:lookup.pop(k,None)
    entry_lookup={}
    def resolve_entry(ref):
        if ref not in entry_lookup:
            n=lookup.get(mis_norm(ref));entry_lookup[ref]=(n,lm.get(n,('Unmapped',''))[0])
        return entry_lookup[ref]
    mov=defaultdict(lambda:D(0));head_mov=defaultdict(lambda:defaultdict(lambda:D(0)));monthly=defaultdict(lambda:defaultdict(lambda:D(0)));parties={k:defaultdict(lambda:D(0)) for k in ('Sales','Purchases')};details=[];cashrows=[];unknown_moves=defaultdict(lambda:D(0));invalid=0;active=0;usable=0;unknown_count=0;cashmonths=defaultdict(lambda:[D(0),D(0),D(0),D(0)]);credit_sales=D(0);credit_purchases=D(0);credit_uncertain=0
    parse_amount=lru_cache(maxsize=8192)(mis_num)
    parse_date=lru_cache(maxsize=4096)(datetime.date.fromisoformat)
    op=set(MIS_PL+['Receivables','Payables','Other current assets','Other current liabilities','GST and statutory (mixed)'])-{'Finance costs'}
    inv={'Fixed assets','Other noncurrent assets','Investments (review maturity)'};fin={'Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Partners capital'}
    q='''SELECT v.uid,v.date,v.type,v.number,v.party,e.ledger,e.amount FROM vouchers v LEFT JOIN entries e ON e.snapshot=v.snapshot AND e.uid=v.uid WHERE v.snapshot=? AND v.cancelled=0 AND v.optional=0 ORDER BY v.uid,e.seq'''
    for uid, rr in groupby(db.execute(q,(sid,)),key=lambda r:r[0]):
        rows=list(rr);active+=1;dt,typ,no,party=rows[0][1:5]
        try:
            vd=parse_date(dt)
            if not s['start']<=vd.isoformat()<=s['end']:raise ValueError('Outside selected period')
        except (TypeError,ValueError):invalid+=1;continue
        month=dt[:7];vals=[parse_amount(r[6]) for r in rows]
        if not vals or any(v is None for v in vals) or sum(vals)!=0 or any(not r[5] for r in rows):invalid+=1;continue
        usable+=1
        per=defaultdict(lambda:D(0)); names=[]
        for r,v in zip(rows,vals):
            n,c=resolve_entry(r[5]);per[c]+=v
            if n is None:unknown_moves[r[5]]+=v;unknown_count+=1
            else:
                mov[n]+=v
                if c in MIS_PL:head_mov[month][n]+=v
            monthly[month][c]+=v;names.append(c)
        for c in ('Sales','Purchases'):
            v=per[c] if c=='Sales' else -per[c]
            if v:
                parties[c][party or '(party not identified)']+=v
                if not compact:details.append([c,dt,typ,no,party or '(not identified)',uid,v])
        # Net cash movement by voucher; classify only unambiguous counterpart groups.
        cv=-per['Cash and bank']
        if cv:
            other={c for c in per if c!='Cash and bank' and per[c]}
            idx=0 if other and other<=op else 1 if other and other<=inv else 2 if other and other<=fin else 3
            cashmonths[month][idx]+=cv
            if not compact:cashrows.append([dt,typ,no,party,uid,['Operating candidate','Investing candidate','Financing candidate','Unclassified'][idx],cv])
        # Only clean credit voucher patterns, no estimates used as confirmed credit sales.
        if per['Sales'] or per['Purchases']:
            if per['Sales'] and per['Receivables'] and not per['Cash and bank'] and not per['Purchases']:credit_sales+=per['Sales']
            elif per['Purchases'] and per['Payables'] and not per['Cash and bank'] and not per['Sales']:credit_purchases-=per['Purchases']
            elif per['Receivables'] or per['Payables']:credit_uncertain+=1
    exceptions=list(db.execute('SELECT id,category,detail,ref,status,owner,remarks FROM issues WHERE snapshot=? ORDER BY created',(sid,)))
    # Existing snapshots keep historical exception records, but recovered
    # explicit zero/amount fields no longer count as active missing balances.
    known_close={mis_norm(n) for n,g,o,b in ledger_rows if mis_num(b) is not None}
    recovered=[r for r in exceptions if r[1]=='Extraction review' and r[2].startswith('ledgers | Missing balance:') and ' | ' in r[3] and mis_norm(r[3].split(' | ',1)[1]) in known_close]
    recovered_ids={r[0] for r in recovered}
    financial_exceptions=[r for r in exceptions if r[0] not in recovered_ids and r[1]!='Negative stock' and not (r[1]=='Extraction review' and r[2].startswith('stock |')) and r[3]!='stock'];financial_ex_ids={r[0] for r in financial_exceptions};missing_core=not {'ledgers','groups','vouchers'}<=present or group_error
    excluded=sum(1 for r in financial_exceptions if r[1]=='Extraction review' and ('excluded' in r[4].lower() or 'raw xml only' in r[4].lower()))
    voucher_review=sum(1 for r in exceptions if r[1]=='Extraction review' and r[2].startswith('vouchers |'))
    inconsistent=any(r[1]=='Verification exception' for r in exceptions)
    mapped_nonzero=[];recon=[];mappings=[]; close=defaultdict(lambda:D(0));opening=defaultdict(lambda:D(0));bad_close=set();bad_open=set();movcat=defaultdict(lambda:D(0)); ar=[];ap=[];tax=[];schedules=[]; mismatch=0
    for n,g,o,b in ledger_rows:
        c,why=lm[n];o=mis_num(o);b=mis_num(b);v=mov[n];movcat[c]+=v
        if o is None:bad_open.add(c)
        else:opening[c]+=o
        if b is None:bad_close.add(c)
        else:close[c]+=b
        diff=None if o is None or b is None else b-o-v
        if usable and c!='Retained earnings' and diff is not None and abs(diff)>D('0.01'):mismatch+=1
        if c=='Unmapped' and (b not in (None,D(0)) or v!=0 or o not in (None,D(0))):mapped_nonzero.append(n)
        mappings.append([n,g,c,why,o,b,v]);recon.append([n,c,o,v,b,diff]);schedules.append([c,n,(b if s['start'][5:]=='04-01' and o==0 and b is not None else v) if c in ('Sales','Direct income','Other income') else -(b if s['start'][5:]=='04-01' and o==0 and b is not None else v) if c in MIS_PL else None,b])
        if c in MIS_PL and b is None and v==0:schedules[-1][2]=None
        if c=='Receivables':ar.append([n,-o if o is not None else None,-b if b is not None else None,-v,'Customer advance' if b is not None and b>0 else 'Ledger balance; due date not confirmed'])
        if c=='Payables':ap.append([n,o,b,v,'Supplier advance' if b is not None and b<0 else 'Ledger balance; due date not confirmed'])
        if c=='GST and statutory (mixed)':tax.append([n,o,v,b,'Booked signed balance; GST vs other duties not inferred'])
    native_group=unique_named(native_tb)
    def native_side(label):
        return native_group.get(mis_norm(label),(None,None))
    def prefer_group(label,known,idx):
        v=native_side(label)[idx]
        if v is None:return known
        if known is not None and abs(v-known)>D('.01'):source_warnings.append(('Native group reconciliation',f'{label} side {idx+1}: native total {v}; available detail {known}; review hierarchy and coverage','Trial balance, balance sheet'))
        return v
    has_ledger='ledgers' in present and bool(ledger_rows);has_voucher='vouchers' in present and usable>0 and has_ledger
    tb_period=s['start'][5:]=='04-01' and has_ledger
    def mv(c):
        if tb_period and c in MIS_PL:
            label={'Sales':'Sales Accounts','Purchases':'Purchase Accounts','Direct income':'Direct Incomes','Other income':'Indirect Incomes'}.get(c)
            if label and label.casefold() in native_group and not over:
                d,k=native_side(label);return k-d
            if any(lm[n][0]==c for n,g,o,b in ledger_rows):
                vals=[mis_num(b) for n,g,o,b in ledger_rows if lm[n][0]==c]
                if any(v is not None for v in vals) and c not in bad_open:return close[c]-opening[c]
        if c in MIS_PL and c not in bad_open and c not in bad_close and any(lm[n][0]==c for n,g,o,b in ledger_rows):return close[c]-opening[c]
        return movcat[c] if has_voucher and (movcat[c]!=0 or (c not in bad_close and c not in bad_open)) else None
    def cb(c):return close[c] if has_ledger and (c not in bad_close or any(lm[n][0]==c and mis_num(b) is not None for n,g,o,b in ledger_rows)) else None
    def ob(c):return opening[c] if has_ledger and c not in bad_open else None
    def neg(x):return -x if x is not None else None
    def side(rows,idx,positive=True):
        if not has_ledger:return None
        vals=[r[idx] for r in rows if r[idx] is not None]
        if not vals and rows:return None
        return sum((max(v if positive else -v,D(0)) for v in vals),D(0))
    sales=mv('Sales');purchases=neg(mv('Purchases'));direct=neg(mv('Direct costs'));di=mv('Direct income');oi=mv('Other income');opex=neg(mv('Operating expenses'));dep=neg(mv('Depreciation'));fin=neg(mv('Finance costs'));taxexp=neg(mv('Tax expense'))
    # Native P&L ledger detail gives period amounts even for custom periods.
    # Only uniquely matched exact ledger names qualify; group totals never
    # masquerade as ledger details when a same-name group exists.
    try:pl_detail=unique_named(native_rows(db,sid,'profit_loss'))
    except (ValueError,E.ParseError,UnicodeError):pl_detail={}
    pl_orientation=inputs('pl_sign') or D(1)
    zero_flow_supported=has_voucher and not (invalid or unknown_count or excluded or voucher_review or inconsistent)
    @lru_cache(maxsize=8192)
    def ledger_period(n,o,b):
        k=mis_norm(n);v=pl_detail.get(k)
        if v is not None and k not in groups and k not in MIS_GROUPS:
            val=v[0]*pl_orientation;ov,bv=mis_num(o),mis_num(b)
            if ov is not None and bv is not None and abs(bv-ov)==abs(val):return bv-ov
            return val
        ov,bv=mis_num(o),mis_num(b)
        if ov is not None and bv is not None:return bv-ov
        return mov[n] if mov[n]!=0 or zero_flow_supported else None
    native_pl_used={}
    def choose_pl(k,old):
        v=inputs('pl_'+k)
        if v is not None:
            native_pl_used[k]=v
            if old is not None and abs(old-v)>D('.01'):source_warnings.append(('P&L source comparison',f'{k}: native P&L {v}; mapped period {old}. Native statement retained.','Profit and loss'))
            return v
        return old
    sales=choose_pl('sales',sales);purchases=choose_pl('purchases',purchases);di=choose_pl('direct_income',di);oi=choose_pl('other_income',oi)
    root_labels={'capital account','loans (liability)','current liabilities','fixed assets','investments','current assets','misc. expenses (asset)','suspense a/c','sales accounts','purchase accounts','direct expenses','indirect expenses','direct incomes','indirect incomes','branches / divisions'}
    root_labels.update(k for k,v in groups.items() if v=='primary' and k in native_group)
    root_values=[native_group[k] for k in root_labels if k in native_group]
    tb_scope_ok=tb_period and 'sales accounts' in native_group and len(root_values)>=4 and abs(sum((d-c for d,c in root_values),D(0)))<=D('.01')
    def tb_group_amount(label):
        v=native_group.get(label)
        return v[0]-v[1] if v is not None and tb_period else None
    def income_scope(old,label,cat):
        if old is not None:return old
        if (tb_scope_ok or zero_flow_supported) and label not in native_group and not any(lm[n][0]==cat and (mov[n]!=0 or (tb_scope_ok and mis_num(b) not in (None,D(0)))) for n,g,o,b in ledger_rows):
            source_warnings.append(('Omitted zero-flow group',f'{label} absent from available native group scope with no known nonzero period postings; provisional zero net flow, not a fabricated ledger balance.','Profit and loss'))
            return D(0)
        return None
    di=income_scope(di,'direct incomes','Direct income');oi=income_scope(oi,'indirect incomes','Other income');purchases=income_scope(purchases,'purchase accounts','Purchases')

    # Classify direct vs indirect expenses using Tally parent groups, then
    # reconcile reclassifications so interest/depreciation/freight are not
    # counted twice. Native parent totals take precedence over detail totals.
    def original_expense_group(parent):
        g=mis_norm(parent);seen=set()
        while g and g not in seen:
            if g in ('direct expenses','indirect expenses'):return g
            seen.add(g);g=groups.get(g,'')
        return None
    shifted=defaultdict(lambda:D(0));shift_missing=set()
    for n,g,o,b in ledger_rows:
        parent=original_expense_group(g);cat=lm[n][0]
        if parent is None:continue
        target='direct expenses' if cat=='Direct costs' else 'indirect expenses' if cat=='Operating expenses' else cat
        if target==parent:continue
        v=ledger_period(n,o,b);v=-v if v is not None else None
        if v is None:shift_missing.add((parent,target));continue
        shifted[(parent,target)]+=v
    pd=inputs('pl_direct');pi=inputs('pl_indirect')
    if pd is None:pd=tb_group_amount('direct expenses')
    if pi is None:pi=tb_group_amount('indirect expenses')
    for parent in ('direct expenses','indirect expenses'):
        items=[ledger_period(n,o,b) for n,g,o,b in ledger_rows if original_expense_group(g)==parent]
        candidate=-sum(items,D(0)) if items and all(v is not None for v in items) else (D(0) if not items and (tb_scope_ok or zero_flow_supported) and parent not in native_group else None)
        if parent=='direct expenses' and pd is None:pd=candidate
        if parent=='indirect expenses' and pi is None:pi=candidate
    # Split subcategories using explicit Tally P&L detail/period ledger values.
    # If a category has unresolved ledgers, its known subtotal is still useful
    # but the missing inputs remain flagged.
    for cat,var in [('Finance costs','fin'),('Depreciation','dep'),('Tax expense','tax')]:
        detail=[ledger_period(n,o,b) for n,g,o,b in ledger_rows if lm[n][0]==cat]
        available=[v for v in detail if v is not None]
        candidate=-sum(available,D(0)) if available else None
        if candidate is None and not detail and (tb_scope_ok or zero_flow_supported):candidate=D(0)
        if candidate is not None:
            if var=='fin':fin=candidate
            elif var=='dep':dep=candidate
            else:taxexp=candidate
    # Establish zero *identified* addbacks only when all original expense
    # head values are available and both original group totals reconcile.
    group_details_complete=True
    for parent,total in [('direct expenses',pd),('indirect expenses',pi)]:
        ds=[ledger_period(n,o,b) for n,g,o,b in ledger_rows if original_expense_group(g)==parent]
        if total is None or any(v is None for v in ds) or abs(-sum(ds,D(0))-total)>D('.01'):group_details_complete=False
    if group_details_complete:
        for cat in ('Finance costs','Depreciation','Tax expense'):
            if not any(lm[n][0]==cat for n,g,o,b in ledger_rows):
                if cat=='Finance costs' and fin is None:fin=D(0)
                if cat=='Depreciation' and dep is None:dep=D(0)
                if cat=='Tax expense' and taxexp is None:taxexp=D(0)
    # A fully reconciled expense parent can support a zero residual for
    # omitted zero-valued subcategories, but not a zero for missing ledger data.
    for parent,total in [('direct expenses',pd),('indirect expenses',pi)]:
        if total is None:continue
        ds=[ledger_period(n,o,b) for n,g,o,b in ledger_rows if original_expense_group(g)==parent]
        if ds and abs(-sum((v for v in ds if v is not None),D(0))-total)<=D('.01') and any(v is None for v in ds):
            source_warnings.append(('Expense group coverage',f'{parent} total agrees with available detail; omitted ledger values remain individually unknown.','Profit and loss'))

    if pd is not None:
        direct=pd-sum((v for (a,b),v in shifted.items() if a=='direct expenses'),D(0))+shifted[('indirect expenses','direct expenses')]
    if pi is not None:
        opex=pi-sum((v for (a,b),v in shifted.items() if a=='indirect expenses'),D(0))+shifted[('direct expenses','indirect expenses')]
    if (pd is not None or pi is not None) and shift_missing:source_warnings.append(('Expense classification coverage','Some reclassified ledger amounts are unavailable; native group totals are preserved but management cost split is provisional.','Profit and loss, EBITDA'))
    mode=inp.get('stock_mode','').lower();so=inputs('stock_open');sc=inputs('stock_close');stock_change=None
    stockrows=[list(r) for r in db.execute('SELECT name,parent,quantity,closing_value FROM stock WHERE snapshot=? ORDER BY name',(sid,))];stockvals=[mis_num(r[3]) for r in stockrows];stock_reported=-sum((v for v in stockvals if v is not None),D(0)) if any(v is not None for v in stockvals) else None
    if mode=='periodic' and so is not None and sc is not None:stock_change=so-sc
    elif mode=='cost-booked':stock_change=D(0)
    cogs=mis_add(purchases,direct,stock_change)
    reconstructed_gross=mis_sub(mis_add(sales,di),cogs)
    native_gross=inputs('native_gross')
    tally_cogs=mis_add(purchases,pd,stock_change)
    tally_calc_gross=mis_sub(mis_add(sales,di),tally_cogs)
    if native_gross==0 and tally_calc_gross is not None and abs(tally_calc_gross)>D('.01'):
        source_warnings.append(('Zero gross subtotal conflict','Native zero gross subtotal conflicts with complete Tally trading components; calculated signed gross used provisionally.','Profit and loss'))
        native_gross=None
    if native_gross is not None and native_gross>0 and tally_calc_gross is not None and tally_calc_gross<0 and abs(native_gross+tally_calc_gross)<=D('.01'):
        source_warnings.append(('Gross result sign conflict','Native profit caption and complete component bridge have opposite signs; using the reconciled signed calculation provisionally. Verify Tally P&L.','Profit and loss'))
        native_gross=None
    gross=native_gross if native_gross is not None else tally_calc_gross
    # Management gross may differ from native gross after direct/indirect
    # reclassification. Keep both, and use the management subtotal consistently
    # when calculating EBITDA. Direct income is already included in gross.
    mgross=gross+sum((v for (a,b),v in shifted.items() if a=='direct expenses'),D(0))-shifted[('indirect expenses','direct expenses')] if gross is not None else reconstructed_gross
    if native_gross is not None and tally_calc_gross is not None and abs(native_gross-tally_calc_gross)>D('.01'):
        source_warnings.append(('Gross profit reconciliation',f'Native gross {native_gross}; Tally-basis calculated gross {tally_calc_gross}; difference {tally_calc_gross-native_gross}. Native total retained; investigate stock and group coverage.','Profit and loss'))
    ebitda=mis_sub(mis_add(mgross,oi),opex);ebit=mis_sub(ebitda,dep);profit=mis_sub(mis_sub(ebit,fin),taxexp)
    # Independent native P&L subtotal bridge. No derived number is described
    # as Tally-reported net profit unless the explicit report total was read.
    native_group_gross=native_gross if native_gross is not None else mis_sub(mis_add(sales,di),mis_add(purchases,pd,stock_change))
    native_component_profit=mis_sub(mis_add(native_group_gross,oi),pi)
    if profit is not None and native_component_profit is not None and abs(profit-native_component_profit)>D('.01'):
        source_warnings.append(('P&L classification reconciliation',f'Management reconstruction {profit}; native group component subtotal {native_component_profit}; check reporting reclassifications and period coverage.','Profit and loss'))
    if profit is None and native_component_profit is not None:
        profit=native_component_profit
        source_warnings.append(('Native P&L reconstruction','Net subtotal calculated from native gross, indirect income and indirect expenses. Expense sub-classification may be incomplete.','Profit and loss'))
    # Explicit native result remains authoritative. If the caption cannot be
    # recognised, calculate on ORIGINAL Tally group basis, never use a plug.
    reported=inputs('book_profit')
    book=reported
    book_basis='Native Tally P&L explicit net profit/loss'
    if reported==0 and native_component_profit is not None and abs(native_component_profit)>D('.01'):
        book=None
        source_warnings.append(('Zero net subtotal conflict',f'Native zero net subtotal conflicts with signed Tally component result {native_component_profit}; using calculated result provisionally, not claiming explicit Tally confirmation.','Profit and loss, ratios'))
    if reported is not None and reported>0 and native_component_profit is not None and native_component_profit<0 and abs(reported+native_component_profit)<=D('.01'):
        book=None
        source_warnings.append(('Net result sign conflict','Native profit caption and complete component bridge have opposite signs; using the reconciled signed calculation provisionally. Verify Tally P&L.','Profit and loss, ratios'))
    if book is None and native_component_profit is not None and (native_gross is not None or (pd is not None and stock_change is not None)) and pi is not None:
        book=native_component_profit
        book_basis='Calculated from Tally gross profit + indirect income − original indirect expenses; provisional, not an explicit reported total'
        source_warnings.append(('Book profit calculation',book_basis,'Profit and loss, ratios'))
    elif book is None:
        book_basis='Unavailable: native net total not recognised and Tally-basis components incomplete'
    reconstructed_ebit=ebit;reconstructed_ebitda=ebitda
    # Anchor earnings metrics to booked net profit, with the classification
    # inputs separately disclosed. Never force the reconstructed net to match.
    if book is not None and fin is not None and taxexp is not None:
        ebit=book+fin+taxexp
        ebitda=mis_add(ebit,dep)
    elif book is not None and fin is not None and not any(lm[n][0]=='Tax expense' for n,g,o,b in ledger_rows):
        # A book-basis estimate with only identified addbacks; no assertion
        # that income tax is actually zero or that all tax is classified.
        ebit=book+fin;ebitda=mis_add(ebit,dep)
        source_warnings.append(('Earnings addbacks','EBIT/EBITDA use book-basis profit and identified addbacks; no separate tax expense established. May differ from complete pre-tax earnings.','EBIT, EBITDA, ratios'))
    elif ebitda is None and ebit is not None and dep is not None:ebitda=ebit+dep
    # Do not present a total as a full profit if important postings are unmapped.
    profit_block=missing_core or not has_voucher or invalid or unknown_count or mapped_nonzero or excluded or voucher_review or inconsistent or (inp.get('opening_confirmed','').lower()=='yes' and mismatch)
    # Exceptions flag partial mapped calculations, not a blanket veto. Missing operands still propagate None.
    diff=mis_sub(profit,book)
    if diff is not None and abs(diff)>D('.01'):source_warnings.append(('Profit reconciliation',f'Reconstructed profit {profit}; native Tally book profit {book}; difference {diff}. Native book profit remains authoritative.','Profit and loss, ratios'))
    # Gross customer/supplier balances separate advances and avoid netting.
    receiv=side(ar,2);custadv=side(ar,2,False);pay=side(ap,2);suppadv=side(ap,2,False)
    if not over:
        receiv=prefer_group('Sundry Debtors',receiv,0);custadv=prefer_group('Sundry Debtors',custadv,1);pay=prefer_group('Sundry Creditors',pay,1);suppadv=prefer_group('Sundry Creditors',suppadv,0)
    # Dedicated advance ledgers outside debtor/creditor groups are also included
    # once, if explicitly named and on the expected side. No netting.
    extra_cust=[];extra_supp=[]
    for n,g,o,b in ledger_rows:
        cat=lm[n][0];label=mis_norm(n).replace("'",'');bv=mis_num(b);ov=mis_num(o)
        if cat=='Other current liabilities' and re.search(r'\b(?:customer(?:s)? advances?|advances? (?:from|received from) (?:customers?|buyers?))\b',label+' '+mis_norm(g)) and bv is not None and bv>=0:
            extra_cust.append([n,ov,bv,'Dedicated liability ledger'])
        if cat=='Other current assets' and re.search(r'\b(?:supplier(?:s)? advances?|advances? (?:to|paid to) (?:suppliers?|vendors?))\b',label+' '+mis_norm(g)) and bv is not None and bv<=0:
            extra_supp.append([n,-ov if ov is not None else None,-bv,'Dedicated asset ledger'])
    extra_c=sum((r[2] for r in extra_cust),D(0));extra_s=sum((r[2] for r in extra_supp),D(0))
    custadv=mis_add(custadv,extra_c) if custadv is not None else (extra_c if extra_cust else None)
    suppadv=mis_add(suppadv,extra_s) if suppadv is not None else (extra_s if extra_supp else None)
    other_ca=mis_sub(neg(cb('Other current assets')),extra_s);other_cl=mis_sub(cb('Other current liabilities'),extra_c)
    cash=neg(cb('Cash and bank'));inv=sc
    # A debit bank balance is cash; overdraft is a liability. Mixed bank ledgers need review.
    bankvals=[mis_num(r[3]) for r in ledger_rows if lm[r[0]][0]=='Cash and bank'];bankod=None
    if has_ledger and all(v is not None for v in bankvals):cash=sum((max(-v,D(0)) for v in bankvals),D(0));bankod=sum((max(v,D(0)) for v in bankvals),D(0))
    gst=cb('GST and statutory (mixed)');gstasset=gstliab=None
    taxvals=[mis_num(r[3]) for r in ledger_rows if lm[r[0]][0]=='GST and statutory (mixed)']
    if has_ledger and all(v is not None for v in taxvals):gstasset=sum((max(-v,D(0)) for v in taxvals),D(0));gstliab=sum((max(v,D(0)) for v in taxvals),D(0))
    if has_ledger and taxvals and any(v is not None for v in taxvals):
        gstasset=sum((max(-v,D(0)) for v in taxvals if v is not None),D(0));gstliab=sum((max(v,D(0)) for v in taxvals if v is not None),D(0))
    # Keep gross statutory detail rather than replacing the entire mixed category
    # with a narrower group. Use the native group only for its own descendants.
    def belongs_to(n,g,root):
        root=mis_norm(root);seen=set();g=mis_norm(g)
        while g and g not in seen:
            if g==root:return True
            seen.add(g);g=groups.get(g,'')
        return mis_norm(n)==root
    if not over:
        native_tax=native_group.get('duties & taxes')
        if native_tax is not None:
            outside=[mis_num(b) for n,g,o,b in ledger_rows if lm[n][0]=='GST and statutory (mixed)' and not belongs_to(n,g,'duties & taxes')]
            if all(v is not None for v in outside):
                gstasset=native_tax[0]+sum((max(-v,D(0)) for v in outside),D(0));gstliab=native_tax[1]+sum((max(v,D(0)) for v in outside),D(0))
    # Suspense is a real source balance, not a balancing figure. It is shown
    # separately pending classification; it does not affect trade ageing.
    suspense_rows=[mis_num(b) for n,g,o,b in ledger_rows if lm[n][0]=='Unmapped' and (belongs_to(n,g,'suspense a/c') or belongs_to(n,g,'suspense account') or mis_norm(n)=='suspense')]
    suspense_dr=sum((max(-v,D(0)) for v in suspense_rows if v is not None),D(0)) if has_ledger and all(v is not None for v in suspense_rows) else None
    suspense_cr=sum((max(v,D(0)) for v in suspense_rows if v is not None),D(0)) if has_ledger and all(v is not None for v in suspense_rows) else None
    if not over:
        suspense_control=native_group.get('suspense a/c') or native_group.get('suspense account')
        if suspense_control is not None:suspense_dr,suspense_cr=suspense_control
    ca=mis_add(receiv,suppadv,cash,inv,other_ca,gstasset);cl=mis_add(pay,custadv,bankod,cb('Current borrowings'),other_cl,gstliab)
    debt=mis_add(cb('Current borrowings'),cb('Noncurrent borrowings'),cb('Borrowings (review maturity)'),bankod);fixed=neg(cb('Fixed assets'));nca=mis_add(fixed,neg(cb('Other noncurrent assets')),neg(cb('Investments (review maturity)')))
    assets=mis_add(ca,nca,suspense_dr);liabs=mis_add(cl,cb('Noncurrent borrowings'),cb('Other noncurrent liabilities'),cb('Borrowings (review maturity)'),suspense_cr)
    retained=cb('Retained earnings');capital=mis_add(cb('Partners capital'),retained)
    # Do not overwrite a gross subtotal with a native net-presented control.
    # Retain native controls for reconciliation and never infer a suspense balance.
    native_assets=inputs('native_assets');native_ca=inputs('native_current_assets');native_cl=inputs('native_current_liabilities')
    # Avoid shadowing the module-level XML name() helper used to parse GROUP records.
    for control_label,mapped,control in [('Assets',assets,native_assets),('Current assets',ca,native_ca),('Current liabilities',cl,native_cl)]:
        if mapped is not None and control is not None and abs(mapped-control)>D('.01'):
            source_warnings.append(('Native balance sheet control',f'{control_label}: gross component total {mapped}; native presentation {control}; review gross/net and scope. Gross total retained.','Balance sheet'))
    # If the independently read closing P&L account differs from the ledger
    # amount, use it only when the full balance sheet corroborates it.
    equity_gap=mis_sub(assets,mis_add(liabs,capital));retained_adjustment=D(0)
    native_retained=inputs('native_retained');candidate=mis_sub(native_retained,retained)
    if equity_gap is not None and abs(equity_gap)>D('.01') and candidate is not None and abs(equity_gap-candidate)<=D('.01'):
        retained_adjustment=candidate
        source_warnings.append(('Closing retained earnings','Native Balance Sheet closing P&L account used in place of ledger-only retained earnings; independently reconciled.','Balance sheet'))
    elif equity_gap is not None and abs(equity_gap)>D('.01') and s['start'][5:]=='04-01' and not bad_close and not mapped_nonzero and book is not None and retained is not None and ob('Retained earnings')==retained and abs(equity_gap-book)<=D('.01'):
        # Only FY-to-date profit, and only where the retained ledger has not
        # moved. Never add monthly profit or double-count already posted profit.
        retained_adjustment=book
        source_warnings.append(('Closing retained earnings','FY-to-date book profit not transferred to retained earnings; separately included after exact reconciliation.','Balance sheet'))
    capital=mis_add(capital,retained_adjustment)
    maturity=bool(cb('Borrowings (review maturity)') or cb('Investments (review maturity)'))
    if suspense_dr or suspense_cr:source_warnings.append(('Suspense balances','Imported suspense amounts shown separately pending classification, not assumed to be current assets or liabilities.','Balance sheet'))
    closing_block=not has_ledger or excluded or bool(mapped_nonzero) or bool(bad_close) or inconsistent
    wc=mis_sub(ca,cl)
    equity_gap=mis_sub(assets,mis_add(liabs,capital));period_gap=mis_sub(equity_gap,profit) if inp.get('opening_confirmed','').lower()=='yes' and s['start'][5:]=='04-01' and retained_adjustment==0 and equity_gap is not None and abs(equity_gap)>D('.01') else equity_gap if s['start'][5:]=='04-01' else None
    if equity_gap is not None and abs(equity_gap)>D('.01'):source_warnings.append(('Balance sheet reconciliation',f'Assets less liabilities and owners funds: {equity_gap}. Review source balances; no balancing entry inserted.','Balance sheet'))
    adjrows=[];adjusted=book;approved_total=D(0);pending=0
    for r in db.execute('SELECT id,description,source,expected,recorded,ca,management FROM adjustments WHERE snapshot=? ORDER BY created',(sid,)):
        delta=mis_sub(mis_num(r[3]),mis_num(r[4]));ok=r[5]=='Approved' and r[6]=='Approved' and delta is not None
        if ok:approved_total+=delta
        else:pending+=1
        adjrows.append([*r,delta,'Included' if ok else 'Excluded — pending approvals'])
    adjusted=mis_sub(book,approved_total)
    basis='FLAG: partial Tally TB / voucher reconstruction; see source and reporting flags' if profit_block else 'Tally trial balance and ledger period values (FY start where available), otherwise voucher movements; provisional'
    sbasis='FLAG: partial mapped closing balances; not complete totals' if closing_block else 'Mapped closing ledgers; no statutory audit or confirmed Tally reconciliation'
    pairs('Executive summary',[[k,v,n] for k,v,n in [('Net sales',sales,basis),('Gross profit',gross,'After stock treatment; see reporting flags'),('EBITDA',ebitda,'Provisional; review expense classification'),('Operating profit incl. other income',ebit,'Provisional'),('Book profit (Tally reported)',book,book_basis),('Reconstructed profit',profit,'Calculated from available Tally native groups / ledger classifications; see profit reconciliation'),('Adjusted management profit',adjusted,'Book less dual-approved incremental expenses'),('Total assets',assets,sbasis),('Total liabilities excluding capital',liabs,sbasis),('Partners capital and retained earnings',capital,sbasis),('Receivables',receiv,'Gross debit customer balances'),('Payables',pay,'Gross credit supplier balances'),('Advances from customers',custadv,'Separate liability; no netting'),('Advances to suppliers',suppadv,'Separate asset; no netting'),('Closing inventory',inv,'Tally monetary values only'),('Cash and bank',cash,'Gross debit cash/bank balances'),('Borrowings',debt,'Mapped borrowings plus overdrafts'),('Net working capital',wc,'Requires known maturity and available balances; see flags'),('Review issues',len(financial_exceptions),'Financial exceptions only; inventory item flags are separate')]])
    pairs('Profit and loss',[(k,v,basis if k!='Stock movement (opening less closing)' else 'Tally monetary opening less closing') for k,v in [('Net sales',sales),('Opening inventory',so),('Closing inventory',sc),('Purchases',purchases),('Direct costs',direct),('Stock movement (opening less closing)',stock_change),('Cost of goods sold',tally_cogs),('Gross profit',gross),('Management gross after reclassification',mgross),('Direct income',di),('Other income',oi),('Operating expenses',opex),('EBITDA',ebitda),('Depreciation',dep),('Operating profit incl. other income',ebit),('Finance costs',fin),('Tax expense',taxexp),('Reconstructed profit',profit),('Book profit (Tally reported)',book),('Reconstruction less book profit',diff)]])
    tables['Profit and loss']['rows'].append(['Native group component profit',amount(native_component_profit),'Calculated from native gross or native trading groups plus indirect income less indirect expenses; separate from explicit reported book profit'])
    pairs('Profit reconciliation', [('Tally gross profit (explicit)',native_gross,'Native P&L'),('Calculated Tally-basis gross profit',tally_calc_gross,'Sales + direct income − native purchases − native direct expenses − stock movement'),('Gross difference',mis_sub(tally_calc_gross,native_gross),'Calculated less explicit; not a plug'),('Management gross profit',mgross,'Tally gross after disclosed expense reclassifications'),('Native net profit (explicit)',reported,'Tally only'),('Book profit basis',book,book_basis),('Native group calculated net profit',native_component_profit,'Native gross + indirect income − indirect expenses'),('Native component difference',mis_sub(native_component_profit,reported),'Calculated less explicit'),('Reconstructed management net profit',profit,'Independent management reconstruction'),('Reconstructed net difference',diff,'Calculated less explicit'),('EBITDA (book anchored where available)',ebitda,'Book profit plus classified finance, tax and depreciation; provisional if expense split incomplete'),('Independent reconstructed EBITDA',reconstructed_ebitda,'Management component calculation')])
    for row in tables['Profit and loss']['rows']:
        k=row[0];nk={'Net sales':'sales','Purchases':'purchases','Direct income':'direct_income','Other income':'other_income'}.get(k)
        if nk in native_pl_used:row[2]='Native Tally P&L group value; provisional source scope'
        if k=='Direct income':row[2]+='; included in gross profit, not added again'
        if k=='Gross profit' and native_gross is not None:row[2]='Native Tally gross profit/loss; includes direct income'
        if k=='Gross profit' and native_gross is None:row[2]='Calculated on Tally original expense-group basis; not a native reported subtotal'
        if k=='Cost of goods sold':row[1]=amount(tally_cogs);row[2]='Original Tally trading costs and monetary stock; management direct reclassification separate'
        if k=='Direct costs' and pd is not None:row[1]=amount(pd)
        if k=='Book profit (Tally reported)':row[2]=book_basis
        if k=='Management gross after reclassification':row[2]='Management gross including direct income; expense reclassification disclosed separately'
        if k=='Direct costs':row[2]='Original Tally direct expense group; management reclassification shown in reconciliation'
        if k=='Operating expenses':row[2]='Management operating expenses excluding separately classified finance/depreciation; see Tally head report'
    tables['Profit and loss']['rows'].extend([['Tally indirect expenses (before reclassification)',amount(pi),'Original native group total; not additive to management expenses'],['Management direct costs',amount(direct),'Includes reporting-only reclassifications; not additive to Tally direct costs'],['Management cost of goods sold',amount(cogs),'Management trading costs; not additive to Tally COGS']])
    pairs('Balance sheet',[(k,v,sbasis) for k,v in [('Receivables',receiv),('Supplier advances',suppadv),('Cash and bank',cash),('Inventory',inv),('Other current assets',other_ca),('Statutory debit balances',gstasset),('Current assets',ca),('Fixed assets',fixed),('Other noncurrent assets',neg(cb('Other noncurrent assets'))),('Investments (maturity to review)',neg(cb('Investments (review maturity)'))),('Suspense debit balances',suspense_dr),('Total assets',assets),('Payables',pay),('Customer advances',custadv),('Bank overdraft balances',bankod),('Current borrowings',cb('Current borrowings')),('Other current liabilities',other_cl),('Statutory credit balances',gstliab),('Current liabilities',cl),('Noncurrent borrowings',cb('Noncurrent borrowings')),('Other noncurrent liabilities',cb('Other noncurrent liabilities')),('Borrowings (maturity to review)',cb('Borrowings (review maturity)')),('Suspense credit balances',suspense_cr),('Total liabilities excluding capital',liabs),('Partners capital and retained earnings',capital),('Closing retained earnings adjustment',retained_adjustment),('Native assets control',native_assets),('Native current assets control',native_ca),('Native current liabilities control',native_cl),('Unreconciled assets less liabilities and capital',equity_gap),('Difference after reconstructed period profit (FY start only)',period_gap)]])
    days=D((datetime.date.fromisoformat(s['end'])-datetime.date.fromisoformat(s['start'])).days+1)
    avg=lambda a,b:None if a is None or b is None else (a+b)/2
    try:opening_groups=native_opening_map(db,sid)
    except (ValueError,E.ParseError,UnicodeError):opening_groups={}
    ao_ar=opening_groups.get('sundry debtors',(None,None))[0];ao_ap=opening_groups.get('sundry creditors',(None,None))[1]
    if ao_ar is None and ar and all(r[1] is not None for r in ar):ao_ar=side(ar,1)
    if ao_ap is None and ap and all(r[1] is not None for r in ap):ao_ap=side(ap,1)
    avg_ar=avg(ao_ar,receiv);avg_ap=avg(ao_ap,pay);avg_inv=avg(so,inv) if mode=='periodic' else avg(neg(ob('Inventory')),inv)
    cs=credit_sales if has_voucher and credit_sales>0 else None;cp=credit_purchases if has_voucher and credit_purchases>0 else None;qe=D(0);equity=capital if equity_gap is not None and abs(equity_gap)<=D('.01') else None
    avg_assets=None;avg_equity=None;avg_ce=None
    if inp.get('opening_confirmed','').lower()=='yes' and not any(c in bad_open for c in MIS_AS+MIS_LI) and equity is not None:
        # Opening balance total must independently balance; use opening assets/liabilities with advances split.
        ao=sum((-opening[c] for c in MIS_AS),D(0));eo=mis_add(ob('Partners capital'),ob('Retained earnings'));lo=mis_add(*(ob(c) for c in MIS_LI if c not in ('Partners capital','Retained earnings')))
        if mode=='periodic' and so is not None and opening['Inventory']==0:ao+=so
        if eo is not None and lo is not None and abs(ao-lo-eo)<=D('.01'):
            avg_assets=avg(ao,assets);avg_equity=avg(eo,equity);avg_ce=avg(mis_sub(ao,sum((opening[c] for c in ['Payables','Current borrowings','Other current liabilities','GST and statutory (mixed)']),D(0))),mis_sub(assets,cl))
    ratio_rows=[]
    def rr(group,label,a,b,formula,unit='x',factor=1,note='Provisional; positive denominator required'):
        v=mis_div(a,b,factor)
        if label in ('Inventory turnover','Inventory holding days','Debtor turnover','DSO','Creditor turnover','DPO','DSO (total sales proxy)','DPO (total purchases proxy)','Debtor turnover (total sales proxy)','Creditor turnover (total purchases proxy)') and a is not None and a<0:v=None
        ratio_rows.append([group,label,v,unit,formula,a,b,note if v is not None else 'Unavailable: missing or non-positive denominator / incomplete inputs']);return v
    rr('Profitability','Gross profit margin',gross,sales,'Gross profit / sales × 100','%',100);rr('Profitability','EBITDA margin',ebitda,sales,'EBITDA / sales × 100','%',100);rr('Profitability','Operating profit margin',ebit,sales,'EBIT / sales × 100','%',100);rr('Profitability','Net profit margin (reconstructed)',profit,sales,'Reconstructed profit / sales × 100','%',100);rr('Profitability','Book profit margin',book,sales,'Book-basis profit / sales × 100','%',100,book_basis);rr('Profitability','Operating expense ratio',opex,sales,'Operating expense / sales × 100','%',100)
    curca=ca;curcl=cl
    rr('Liquidity','Current ratio',curca,curcl,'Current assets / current liabilities');rr('Liquidity','Quick ratio',mis_add(receiv,cash),curcl,'(Gross receivables + cash and bank) / known current liabilities; conservative proxy');rr('Liquidity','Cash ratio',cash,curcl,'Cash and bank / current liabilities');ratio_rows.append(['Liquidity','Net working capital',wc,'INR','Current assets − current liabilities',curca,curcl,'Maturity review required' if wc is None else 'Provisional'])
    rr('Efficiency','Inventory turnover',tally_cogs,avg_inv,'Tally-basis COGS / average inventory');dih=rr('Efficiency','Inventory holding days',avg_inv,tally_cogs,'Average inventory / Tally-basis COGS × period days','days',days);rr('Efficiency','Debtor turnover',cs,avg_ar,'Identified credit sales (voucher estimate) / average receivables');dso=rr('Efficiency','DSO',avg_ar,cs,'Average receivables / identified credit sales (voucher estimate) × period days','days',days);rr('Efficiency','Creditor turnover',cp,avg_ap,'Identified credit purchases (voucher estimate) / average payables');dpo=rr('Efficiency','DPO',avg_ap,cp,'Average payables / identified credit purchases (voucher estimate) × period days','days',days);oc=mis_add(dih,dso);ccc=mis_sub(oc,dpo);ratio_rows.extend([['Efficiency','Operating cycle',oc,'days','Inventory days + DSO',dih,dso,'Requires both ratios'],['Efficiency','Cash conversion cycle',ccc,'days','Operating cycle − DPO',oc,dpo,'Requires all three ratios']]);rr('Efficiency','Asset turnover',sales,avg_assets,'Sales / average total assets');rr('Solvency','Debt equity',debt,equity,'Borrowings / reconciled equity');rr('Solvency','Interest coverage',ebit,fin,'EBIT / finance costs');rr('Solvency','Debt to assets',debt,assets,'Borrowings / total assets');rr('Returns','ROCE',ebit,avg_ce,'Period EBIT / average capital employed × 100','%',100);rr('Returns','ROA',book,avg_assets,'Book-basis period profit / average assets × 100','%',100);rr('Returns','Return on partners capital',book,avg_equity,'Book-basis period profit / average equity × 100','%',100);ratio_rows.extend([['Solvency','Debt service coverage',None,'x','Cash available for debt service / debt service',None,None,'Repayment schedule required'],['Profitability','Contribution margin',mis_div(mis_sub(sales,inputs('variable_cost')),sales,100),'%','(Sales − configured variable cost) / sales × 100',sales,inputs('variable_cost'),'Scenario only; not booked contribution']])
    rr('Efficiency','DSO (total sales proxy)',avg_ar,sales,'Average gross receivables / total sales × period days','days',days,'Proxy: includes cash sales; not confirmed credit DSO')
    rr('Efficiency','DPO (total purchases proxy)',avg_ap,purchases,'Average gross payables / total purchases × period days','days',days,'Proxy: includes cash purchases; not confirmed credit DPO')
    rr('Efficiency','Debtor turnover (total sales proxy)',sales,avg_ar,'Total sales / average gross receivables','x',1,'Proxy: includes cash sales')
    rr('Efficiency','Creditor turnover (total purchases proxy)',purchases,avg_ap,'Total purchases / average gross payables','x',1,'Proxy: includes cash purchases')
    known_profit_before_unknown=None
    if gross is not None:
        components=[oi,opex,dep,fin,taxexp]
        if any(v is None for v in components):
            known_profit_before_unknown=(mgross if mgross is not None else gross)+sum((v for v in (oi,) if v is not None),D(0))-sum((v for v in (opex,dep,fin,taxexp) if v is not None),D(0))
            tables['Profit and loss']['rows'].append(['Available-component profit subtotal',amount(known_profit_before_unknown),'FLAG: excludes unavailable income/expenses; NOT final net profit'])
            rr('Profitability','Available-component profit margin',known_profit_before_unknown,sales,'Available-component subtotal / sales × 100','%',100,'FLAG: excludes unavailable components; not net margin')
    rr('Profitability','Purchases / sales',purchases,sales,'Purchases / sales × 100','%',100)
    rr('Profitability','Direct expense ratio',pd if pd is not None else direct,sales,'Direct costs / sales × 100','%',100)
    rr('Profitability','Finance cost ratio',fin,sales,'Finance costs / sales × 100','%',100)
    rr('Profitability','Total direct and operating expense ratio',mis_add(direct,opex),sales,'(Direct costs + operating expenses) / sales × 100','%',100)
    for r in ratio_rows:
        if r[2] is not None:r[2]=r[2].quantize(D('.01'))
    table('Ratios',['Category','Ratio','Value','Unit','Formula','Input A','Input B','Interpretation / status'],ratio_rows)
    pairs('Working capital',[(k,v,'Ledger-based provisional; due dates not inferred') for k,v in [('Receivables',receiv),('Payables',pay),('Advances from customers',custadv),('Advances to suppliers',suppadv),('Inventory',inv),('Current assets',curca),('Current liabilities',curcl),('Net working capital',wc),('Operating cycle (days)',oc),('Cash conversion cycle (days)',ccc),('Credit sales (voucher estimate)',cs),('Credit purchases (voucher estimate)',cp)]])
    trend=[];prev=None
    for month in mis_months(s['start'],s['end']):
        x=monthly[month];rev=x['Sales'] if has_voucher else None;cost=-x['Purchases'] if has_voucher else None;ex=-sum((x[c] for c in ['Direct costs','Operating expenses','Depreciation','Finance costs','Tax expense']),D(0)) if has_voucher else None
        partial_month=(month==s['start'][:7] and s['start'][8:]!='01') or (month==s['end'][:7] and datetime.date.fromisoformat(s['end']).day!=__import__('calendar').monthrange(int(month[:4]),int(month[5:]))[1])
        trend.append([month,rev,cost,ex,None if partial_month else mis_sub(rev,prev),None if partial_month else mis_div(mis_sub(rev,prev),prev,100),-x['Cash and bank'] if has_voucher else None,'Partial month; comparison suppressed' if partial_month else 'Mapped voucher movements; provisional']);prev=None if partial_month else rev
    table('Monthly trends',['Month','Net sales','Purchases','Expenses','Sales change','Sales change %','Net cash movement','Period coverage'],trend)
    for c in ('Sales','Purchases'):
        vals=parties[c];tot=sum(vals.values(),D(0));table(c,['Party (voucher header)','Net ledger amount','Share %','Basis'],[[n,v,mis_div(v,tot,100),'No customer-specific cost or invoice ageing inferred'] for n,v in sorted(vals.items(),key=lambda x:-x[1])])
    table('Sales and purchase vouchers',['Category','Date','Voucher type','Number','Party','Voucher ID','Net ledger amount'],details)
    table('Income and expenses',['Classification','Ledger','Period income / expense','Closing signed balance'],[r for r in schedules if r[0] in MIS_PL])
    table('Receivables',['Customer ledger','Opening receivable','Closing receivable','Opening advance','Closing advance','Net debit movement','Status'],[[r[0],max(r[1],D(0)) if r[1] is not None else None,max(r[2],D(0)) if r[2] is not None else None,max(-r[1],D(0)) if r[1] is not None else None,max(-r[2],D(0)) if r[2] is not None else None,r[3],r[4]] for r in ar])
    table('Payables',['Supplier ledger','Opening payable','Closing payable','Opening advance','Closing advance','Net credit movement','Status'],[[r[0],max(r[1],D(0)) if r[1] is not None else None,max(r[2],D(0)) if r[2] is not None else None,max(-r[1],D(0)) if r[1] is not None else None,max(-r[2],D(0)) if r[2] is not None else None,r[3],r[4]] for r in ap])
    for title,rows,extra,total in [('Advances from customers',ar,extra_cust,custadv),('Advances to suppliers',ap,extra_supp,suppadv)]:
        det=[[r[0],max(-r[1],D(0)) if r[1] is not None else None,max(-r[2],D(0)),'Opposite-side party balance; nature subject to review'] for r in rows if r[2] is not None and r[2]<0]+extra
        known=sum((r[2] for r in det),D(0));det.append(['Total identified detail',None,known,'Available ledger detail']);det.append(['Reported total',None,total,'Native group plus dedicated heads where available']);det.append(['Group less detail',None,mis_sub(total,known),'Reconciliation difference; not a balancing entry']);table(title,['Ledger','Opening advance','Closing advance','Basis'],det)
    table('Inventory',['Stock item','Group','Reported quantity','Reported value','Quantity status','Value share %'],[[*r,'Negative quantity — item analysis only' if str(r[2] or '').strip().startswith('-') else 'Quantity unavailable' if not str(r[2] or '').strip() else 'Reported',mis_div(-mis_num(r[3]) if mis_num(r[3]) is not None else None,stock_reported,100)] for r in stockrows]);pairs('Inventory summary',[('Available item monetary subtotal',stock_reported,'Debit sign normalised; missing items excluded; NOT confirmed closing stock' ),('Opening inventory value',so,'Tally monetary value'),('Closing inventory value',inv,'Tally monetary value'),('Stock items',len(stockrows),'Raw item count; quantities not combined across units'),('Negative quantities',sum(1 for r in stockrows if str(r[2] or '').strip().startswith('-')),'Item analysis only; no effect on financial MIS')])
    cash_open=side([[-mis_num(r[2]) if mis_num(r[2]) is not None else None] for r in ledger_rows if lm[r[0]][0]=='Cash and bank'],0) if any(mis_num(r[2]) is not None for r in ledger_rows if lm[r[0]][0]=='Cash and bank') else None
    cash_move=sum((sum(v,D(0)) for v in cashmonths.values()),D(0)) if has_voucher else None
    pairs('Cash reconciliation',[('Opening cash and bank (gross debit)',cash_open,'FY start ledger balances; provisional'),('Mapped net cash movement',cash_move,'Voucher candidate classes; partial coverage possible'),('Closing cash and bank (gross debit)',cash,'Tally mapped debit balances'),('Closing less opening and movements',mis_sub(mis_sub(cash,cash_open),cash_move),'Review excluded entries and overdraft movements')])
    table('Cash flow',['Month','Operating candidate','Investing candidate','Financing candidate','Unclassified','Net cash movement'],[[m,*cashmonths[m],sum(cashmonths[m],D(0))] for m in mis_months(s['start'],s['end'])] if has_voucher else []);table('Cash flow vouchers',['Date','Type','Number','Party','Voucher ID','Provisional class','Net cash movement'],cashrows)
    table('Adjustments',['ID','Description','Source','Expected expense','Recorded expense','CA approval','Management approval','Incremental expense','Treatment'],adjrows);pairs('Profit bridge',[('Book profit (Tally reported)',book,'Native Tally P&L total'),('Approved incremental expenses',approved_total,'Only dual-approved entries'),('Adjusted management profit',adjusted,'Book profit less approved incremental expenses'),('Pending adjustments',pending,'Excluded from adjusted profit')])
    bud=get_budget(db,sid,cfg);actual={r[0]:mis_num(r[1]) for page in ('Profit and loss','Executive summary','Balance sheet') for r in tables[page]['rows']};budget_rows=[]
    for label,direction in BUDGET_LINES:
        a=actual.get(label);b=mis_num(bud.get(label));delta=mis_sub(a,b);pct=None if delta is None or b==0 else delta/abs(b)*100;outcome='Not assessed' if delta is None or direction=='neutral' else 'On budget' if delta==0 else 'Favourable' if (delta>0)==(direction=='income') else 'Adverse';budget_rows.append([label,a,b,delta,pct,outcome])
    table('Budget and variance',['Measure','Actual','Budget','Variance','Variance %','Status'],budget_rows)
    mb=get_monthly_budget(db,sid);mr=[];quarter=defaultdict(list)
    for month in mis_months(s['start'],s['end']):
        bd=monthly_derived(mb.get(month,{}));x=monthly[month];partial=(month==s['start'][:7] and s['start'][8:]!='01') or (month==s['end'][:7] and datetime.date.fromisoformat(s['end']).day!=__import__('calendar').monthrange(int(month[:4]),int(month[5:]))[1]);q=(int(month[5:])-4)%12//3+1
        for label,b in bd.items():
            cat={'Net sales':'Sales','Purchases':'Purchases','Direct costs':'Direct costs','Direct income':'Direct income','Other income':'Other income','Operating expenses':'Operating expenses','Depreciation':'Depreciation','Finance costs':'Finance costs','Tax expense':'Tax expense'}.get(label)
            a=(x[cat] if cat in ('Sales','Direct income','Other income') else -x[cat]) if cat and has_voucher else None
            delta=mis_sub(a,b) if not partial else None;mr.append([month,label,a,b,delta,mis_div(delta,abs(b),100) if b is not None else None,'Partial month; full-month variance suppressed' if partial else 'Mapped actuals; stock-dependent monthly actuals require native monthly statements'])
            if not partial and label not in ('Opening inventory','Closing inventory','Gross margin %','Net margin %'):quarter[(q,label)].append((a,b))
    table('Monthly budget and variance',['Month','Measure','Actual','Budget','Variance','Variance %','Status'],mr)
    qr=[]
    for (q,label),vals in sorted(quarter.items()):
        a=mis_add(*(v[0] for v in vals));b=mis_add(*(v[1] for v in vals));d=mis_sub(a,b);qr.append([f'Q{q}',label,len(vals),a,b,d,mis_div(d,abs(b),100) if b is not None else None,'Complete months only; not full quarter unless 3 months'])
    table('Quarterly budget and variance',['Quarter','Measure','Months covered','Actual','Budget','Variance','Variance %','Status'],qr)
    dt=datetime.date.fromisoformat(s['start']);fy=dt.year if dt.month>=4 else dt.year-1;fy_months=[f'{fy+(i>=9)}-{(i+3)%12+1:02d}' for i in range(12)]
    annual={k:mis_add(*(mis_num(mb.get(m,{}).get(k)) for m in fy_months)) for k in MONTHLY_BASE if k not in ('Opening inventory','Closing inventory')};annual['Opening inventory']=mis_num(mb.get(fy_months[0],{}).get('Opening inventory'));annual['Closing inventory']=mis_num(mb.get(fy_months[-1],{}).get('Closing inventory'))
    ay=monthly_derived(annual);table('Annual budget',['Financial year','Measure','Budget','Basis'],[[f'{fy}-{fy+1}',k,v,'Full FY; all monthly inputs required; opening/closing stock counted once'] for k,v in ay.items()])
    vc=inputs('variable_cost');fc=inputs('fixed_cost');scen={}
    if sales is not None and vc is not None and fc is not None and sales>0 and vc>=0 and fc>=0:scen=scenario(sales,vc,fc)
    pairs('Decision support',[(k,v,'Scenario assumptions only') for k,v in scen.items()]+[('Assumed revenue',sales,'Mapped sales base'),('Variable cost assumption',vc,'Configure in planning assumptions'),('Fixed cost assumption',fc,'Configure in planning assumptions')])
    bg=inputs('damage_gross');cr=inputs('scrap_recovery');orr=inputs('other_recovery');be=inputs('damage_extra');net=mis_sub(mis_add(bg,be),mis_add(cr,orr));pairs('Damage and scrap',[('Gross damage loss',bg,'CA-supplied supporting schedule'),('Scrap recovery',cr,'Against same loss only'),('Other recovery',orr,'Against same loss only'),('Incremental handling costs',be,'Exclude costs already in gross loss'),('Net economic loss',net,'Supplementary, not an automatic P&L adjustment')])
    gb=inputs('gst_book');ga=inputs('gst_review');pairs('GST analysis',[('Tally duties and taxes gross debit',gstasset,'Native TB or available ledger amounts; includes non-GST duties if grouped together'),('Tally duties and taxes gross credit',gstliab,'Native TB or available ledger amounts; not statutory GST liability'),('Booked GST liability',gb,'Requires identified GST-only report, not manual actual entry'),('CA-approved recomputation',ga,'External approved computation only'),('Difference',mis_sub(ga,gb),'Not a tax return or automatic correction')]);table('Statutory ledger detail',['Ledger','Opening signed','Period movement','Closing signed','Basis'],tax)
    gaps=[['Classification',len(mapped_nonzero),'Unmapped ledgers with nonzero available balance or movement: map in Ledger mapping'],['Voucher integrity',invalid,'Unbalanced/incomplete active vouchers excluded from all MIS movement calculations'],['Unknown ledger references',unknown_count,'Unmatched entry references; mapping or re-extraction required'],['Extraction exclusions',excluded,'Rejected or raw-only records; inspect accounting exceptions'],['Voucher review records',voucher_review,'Flagged vouchers; mapped totals may be partial'],['Ledger reconciliation',mismatch,'Closing − opening − voucher movement; opening period must be verified'],['Stock treatment',mode or 'Not configured','Automatic Tally monetary values; if missing, correct source/export and refresh'],['Tally profit cross-check',diff,'Reconstructed less native Tally profit; no automatic book validation'],['Opening balances',inp.get('opening_confirmed','no'),'Native period opening columns, FY-start ledger openings or matched prior-day closing balances; missing values remain unknown'],['Loan/investment maturity','Review' if maturity else 'No unmapped maturity balance found','Map borrowings by maturity and review investments'],['Invoice ageing','Unavailable','Existing extraction does not establish bill allocation or contractual due dates'],['Supplier profitability','Unavailable','Party sales available; attributable costs/returns and deductions require matched source data'],['Consolidation','Unavailable','No automatic intercompany elimination or combined financial statements'],['GST','Review required','No statutory rule or rate inferred; margin scheme eligibility and freight treatment require CA validation'],['Damage','Supplementary totals only','No verified consignment-level loss or conversion factors'],['Cash flow','Candidate classes','Mixed counterparts unclassified; no statutory cash flow or fund flow'],['Forecasts','Scenario only','No validated statistical forecast or cash collection schedule'],['Security','Single administrator','Role-based permissions and Windows installer not implemented']]
    table('Reliability and gaps',['Area','Result / status','Required action or limitation'],gaps)
    obs=[]
    if wc is not None:obs.append(['Liquidity',f'Net working capital is {wc:,.2f} INR. '+('Current liabilities exceed current assets.' if wc<0 else 'Current assets exceed current liabilities or equal them.'),'Working capital'])
    if sales is not None and sales>0 and parties['Sales']:
        n,v=max(parties['Sales'].items(),key=lambda x:x[1]);obs.append(['Customer concentration',f'{n} accounts for {v/sales*100:.1f}% of mapped sales (voucher party header).','Sales'])
    if profit is None:obs.append(['Profitability','Reconstructed profit unavailable because required inputs or usable source data are missing.','Reliability and gaps'])
    elif diff is not None:obs.append(['Profitability',f'Reconstructed profit less Tally figure: {diff:,.2f} INR. Investigate differences before issuing MIS.','Profit and loss'])
    if mismatch:obs.append(['Reconciliation',f'{mismatch} ledger opening/movement/closing differences exceed INR 0.01; confirm period scope.','Ledger reconciliation'])
    if profit_block:obs.append(['Data reliability','Some source records were excluded or not matched. Movement-based subtotals are partial, not complete totals.','Accounting exceptions'])
    table('Management observations',['Area','Observation','Drill-down'],obs)
    table('Ledger mapping',['Ledger','Tally group','MIS classification','Mapping basis','Opening signed','Closing signed','Period signed movement'],mappings);table('Ledger reconciliation',['Ledger','Classification','Opening signed','Period signed movement','Closing signed','Difference'],recon);table('Unmatched entries',['Ledger reference','Net signed movement'],sorted(unknown_moves.items()));table('Ledger balances',['Ledger','Group','Opening (signed)','Closing (signed)'],ledger_rows)
    if not compact:table('Vouchers',['ID','Date','Type','Number','Party','Cancelled','Optional'],db.execute('SELECT uid,date,type,number,party,cancelled,optional FROM vouchers WHERE snapshot=? ORDER BY date,uid',(sid,)))
    table('Accounting exceptions',['Issue ID','Category','Observation','Source reference','Status','Owner','Remarks'],financial_exceptions)
    errors={r[3]:r[2] for r in exceptions if r[1]=='Export unavailable'};table('Extraction coverage',['Report','Status','Details'],[[Connector.LABELS[k],'Fetched — provisional' if k in present else 'Unavailable',errors.get(k,'Original XML retained' if k in present else 'Not returned')] for k in Connector.KINDS])
    def debit(v):return max(-v,D(0)) if v is not None else None
    def credit(v):return max(v,D(0)) if v is not None else None
    table('Trial balance',['Ledger','Classification','Opening debit','Opening credit','Net movement Dr','Net movement Cr','Closing debit','Closing credit','Opening source','Closing source'],[[n,lm[n][0],debit(mis_num(o)),credit(mis_num(o)),debit(mov[n]) if has_voucher else None,credit(mov[n]) if has_voucher else None,debit(mis_num(b)),credit(mis_num(b)),opening_sources.get(n,'Unavailable'),ledger_source[n]] for n,g,o,b in ledger_rows])
    try:full_tb=native_tb_full(db,sid)
    except (ValueError,E.ParseError,UnicodeError):full_tb=[]
    table('Native Tally trial balance',['Reported name (group or ledger)','Opening debit','Opening credit','Closing debit','Closing credit','Scope'],[[n,*(op or (None,None)),*(cl or (None,None)),'Native group/ledger; do not add parent and child rows'] for n,op,cl in full_tb])
    table('Recovered extraction flags',['Issue ID','Original observation','Source reference','Status'],[[r[0],r[2],r[3],'Recovered from explicit Tally amount field; original history retained'] for r in recovered])
    table('Inventory item exceptions',['Issue ID','Category','Observation','Source reference','Status','Owner','Remarks'],[r for r in exceptions if r[0] not in financial_ex_ids and r[0] not in recovered_ids]);table('Automatic financial sources',['Field','Imported value','Source'],[[k,v,auto_source.get(k,'Automatic period assessment')] for k,v in auto.items()]);
    for kind,title in [('profit_loss','Native Tally P&L'),('balance_sheet','Native Tally balance sheet'),('stock_summary','Native Tally stock summary')]:
        try: native=native_rows(db,sid,kind)
        except (ValueError,E.ParseError,UnicodeError):native=[]
        table(title,['Reported label','Value','Basis'],[[n,v,'Native report; may contain parent and child totals, do not sum'] for n,v in native])
    if include_evidence:tables['Tally statement evidence']=mis_evidence(db,sid)
    imported=db.execute('SELECT * FROM statement_imports WHERE snapshot=? ORDER BY created DESC LIMIT 1',(sid,)).fetchone()
    if False and imported:  # legacy CSV retained in vault, never used for actual MIS
        try:
            for title,rows in calculate(json.loads(imported['rows'])).items():
                table('Supplementary '+title,['Measure','Amount / value','Basis / limitation'],[[n,v,'CA-attested CSV '+imported['source']+'; separate from Tally MIS'] for n,v in rows])
        except (ValueError,InvalidOperation):pass
    tb_values=[mis_num(r[3]) for r in ledger_rows];tb_complete=bool(tb_values) and all(v is not None for v in tb_values);dr_total=sum((max(-v,D(0)) for v in tb_values if v is not None),D(0)) if tb_values else None;cr_total=sum((max(v,D(0)) for v in tb_values if v is not None),D(0)) if tb_values else None
    pairs('Trial balance check', [('Total debit closing balances',dr_total,'Unique normalised ledger rows; excludes native group subtotals'),('Total credit closing balances',cr_total,'Unique normalised ledger rows; excludes native group subtotals'),('Debit less credit difference',mis_sub(dr_total,cr_total),'Diagnostic only: stock integration and system ledgers may affect reconciliation'),('Ledger movement differences',mismatch,'Available voucher movements versus opening/closing balances; investigate source scope before correcting Tally')])
    opening_values=[mis_num(r[2]) for r in ledger_rows];od=sum((max(-v,D(0)) for v in opening_values if v is not None),D(0)) if any(v is not None for v in opening_values) else None;ocred=sum((max(v,D(0)) for v in opening_values if v is not None),D(0)) if od is not None else None
    tables['Trial balance check']['rows'].extend([['Available ledger opening debits',amount(od),'Ledger openings; excludes separately reported integrated stock'],['Available ledger opening credits',amount(ocred),'Ledger openings; reserved system ledgers included'],['Opening debit less credit',amount(mis_sub(od,ocred)),'Scope diagnostic only, not a closing TB difference'],['Missing ledger opening values',sum(v is None for v in opening_values),'Missing fields only; zero/negative balances are valid']])
    # Native top-level group totals are independent of ledger coverage. Exclude nested rows.
    roots={'capital account','loans (liability)','current liabilities','fixed assets','investments','current assets','misc. expenses (asset)','suspense a/c','sales accounts','purchase accounts','direct expenses','indirect expenses','direct incomes','indirect incomes','branches / divisions'}
    roots.update(k for k,v in groups.items() if v=='primary' and k in native_group)
    nr=[(n,d,c) for n,d,c in native_tb if mis_norm(n) in roots and mis_norm(n) in native_group]
    nd=sum((r[1] for r in nr),D(0)) if nr else None;nc=sum((r[2] for r in nr),D(0)) if nr else None
    ng_open=[(n,op[0],op[1]) for n,op,cl in full_tb if op is not None and mis_norm(n) in roots and mis_norm(n) in opening_groups]
    nod=sum((d for _,d,c in ng_open),D(0)) if ng_open else None;noc=sum((c for _,d,c in ng_open),D(0)) if ng_open else None
    table('Native TB reconciliation',['Top-level group (not children)','Opening debit','Opening credit','Closing debit','Closing credit'],[[n,*(opening_groups.get(mis_norm(n),(None,None))),d,c] for n,d,c in nr]+[['Recognised root subtotal',nod,noc,nd,nc]])
    tables['Trial balance check']['rows'].extend([['Native opening group debits',amount(nod),'Recognised root opening fields, if provided'],['Native opening group credits',amount(noc),'Recognised root opening fields, if provided'],['Native opening group difference',amount(mis_sub(nod,noc)),'Native opening scope; not closing reconciliation']])
    tables['Trial balance check']['rows'].extend([['Native recognised group debits',amount(nd),'Top-level groups only; review scope'],['Native recognised group credits',amount(nc),'Top-level groups only; review scope'],['Native group debit less credit',amount(mis_sub(nd,nc)),'Not a proof of complete extraction'],['Missing ledger closing values',sum(v is None for v in tb_values),'Available detail totals only'],['Opening stock shown separately',amount(so),'Not a ledger; avoid adding twice']])
    if nd is not None and nc is not None:
        reserved=next((mis_num(b) for n,g,o,b in ledger_rows if mis_norm(n) in ('profit & loss a/c','profit and loss a/c')),None)
        detail_delta=mis_sub(dr_total,cr_total)
        if so is not None and reserved is not None and detail_delta is not None:
            residual=detail_delta+so+reserved
            tables['Trial balance check']['rows'].extend([['Reserved P&L signed ledger balance',amount(reserved),'Separate from native trial balance; check scope'],['Diagnostic residual after opening stock and reserved P&L',amount(residual),'Explains scope difference only; not a balancing entry']])
    if nd is not None and nd!=nc:source_warnings.append(('Native group difference',f'Recognised root totals differ by {nd-nc}; review scope','Trial balance'))
    table('MIS inputs',['Setting','Configured value','Source'],[[label,inp.get(k),auto_source.get(k,'Tally source unavailable; refresh Tally') if k in ACTUAL_INPUT_KEYS else 'Local planning / supplementary assumption only'] for k,label in MIS_FIELDS if k not in ('budget_sales','budget_profit')]);table('Period comparison',['Measure','Current period','Comparison period','Variance','Variance %'],[])
    table('Raw Tally reports',['Report','Bytes'],db.execute('SELECT kind,length(payload) FROM raw WHERE snapshot=?',(sid,)))
    flags=[]
    def flag(code,detail,affected):flags.append([code,detail,affected])
    for code,detail,affected in source_warnings:flag(code,detail,affected)
    if has_voucher:flag('Credit turnover basis','Credit sales/purchases identified from voucher patterns; not confirmed invoice allocations.','Efficiency ratios')
    if cash is not None and receiv is not None:flag('Quick ratio basis','Quick ratio uses cash plus gross receivables; excludes advances and other potentially illiquid assets.','Liquidity ratios')
    if tb_complete and dr_total!=cr_total and (nd is None or nc is None or nd!=nc):flag('Trial balance difference','Available ledger closing debit less credit: '+str(dr_total-cr_total)+' INR; check scope and native group totals before concluding accounting error.','Trial balance and financial statements')
    if missing_core:flag('Core source coverage','Missing or unreadable core reports. Mapped results only.','All financial schedules')
    if not has_voucher:flag('No usable movement data','No usable balanced active vouchers with ledger data. Movement reports unavailable; FY-start ledger/TB P&L values may still be available.','Profit, trends, cash flow')
    if invalid:flag('Voucher integrity',f'{invalid} unusable vouchers excluded; original records preserved.','Profit, trends, ratios')
    if unknown_count:flag('Unknown ledger references',f'{unknown_count} unmatched entries; their classification is unknown.','Profit, trends, ratios')
    if mapped_nonzero:flag('Unmapped ledgers',f'{len(mapped_nonzero)} unmapped ledgers with nonzero available balance or movement.','Profit, balance sheet, ratios')
    if excluded:flag('Extraction exclusions',f'{excluded} rejected or raw-only records; not restored by acceptance.','All financial schedules')
    if voucher_review:flag('Flagged vouchers',f'{voucher_review} flagged voucher records.','Profit, trends, ratios')
    if inconsistent:flag('Consistency','Repeat exports differed.','All financial schedules')
    if bad_close:flag('Missing balances','Missing closing values in '+', '.join(sorted(bad_close)), 'Balance sheet, ratios')
    if mismatch:flag('Ledger reconciliation',f'{mismatch} opening/movement/closing discrepancies.','Balance sheet, profitability, ratios')
    if stock_change is None:flag('Stock treatment','One or both monetary inventory values unavailable. Native profit remains usable independently; no zero stock assumption.','COGS, inventory-dependent calculations and reconstructed profit')
    if reported is None:flag('Book profit',book_basis+'; review native P&L evidence. No accounting change implied.','Book and adjusted profit')
    if maturity:flag('Maturity classification','Borrowing or investment maturity not confirmed; known current balances only, liquidity measures provisional.','Liquidity ratios, working capital')
    if inp.get('opening_confirmed','').lower()!='yes':flag('Opening balances','Some period-start fields unavailable; known opening balances retained. FY master openings are not substituted for custom-period openings.','Average-balance ratios')
    if financial_exceptions:flag('Accounting exception register',f'{len(financial_exceptions)} financial issues. See Accounting exceptions; inventory quantity warnings separately.','All financial schedules')
    if set(Connector.KINDS)-present-{'stock','stock_summary'}:flag('Unavailable reports',', '.join(sorted(set(Connector.KINDS)-present-{'stock','stock_summary'})),'Extraction coverage')
    if 'SINGLE PASS' in s['status']:flag('Single-pass extraction','No repeat-export consistency check.','All financial schedules')
    fingerprint=digest(json.dumps([flags,[list(r) for r in exceptions],inp,over],ensure_ascii=False,sort_keys=True).encode())
    review=cfg.get('report_review',{});accepted=bool(flags and review.get('fingerprint')==fingerprint)
    review_status='ACCEPTED FOR PROVISIONAL REPORTING' if accepted else 'OPEN — review optional; export allowed'
    table('Reporting flags',['Flag','Impact / limitation','Affected reports','Reporting decision'],[r+[review_status] for r in flags])
    history=cfg.get('report_review_history',[]) or ([review] if review else [])
    table('Flag review history',['Decision','When (UTC)','Remarks'],[['Accepted for provisional reporting' if h.get('fingerprint')==fingerprint else 'Prior acceptance — superseded',h.get('at'),h.get('remarks')] for h in history])
    # Known group/ledger figures remain visible even when other inputs are missing.
    if receiv is not None and receiv>0 and ar:
        top=max((r for r in ar if r[2] is not None),key=lambda r:r[2],default=None)
        if top and top[2]>0:tables['Management observations']['rows'].append(['Debtor concentration',f'{top[0]} represents {top[2]/receiv*100:.2f}% of gross receivables; verify collection terms.','Receivables'])
    if profit_block or closing_block:
        for r in tables['Ratios']['rows']:
            if r[2] is not None:r[7]='FLAG: partial mapped inputs; '+r[7]
        for r in tables['Executive summary']['rows']:
            if r[1] is not None:r[2]='FLAG: see Reporting flags | '+r[2]
    build_head_reports(db,sid,tables,ledger_rows,lm,groups,ledger_period,monthly,has_voucher,s['start'],s['end'],{'Sales':sales,'Purchases':purchases,'Direct income':di,'Other income':oi,'Direct costs':pd,'Operating expenses':pi},mov,pl_detail,head_mov, bool(profit_block))
    tables['Calculation basis (internal)']={'headers':['Input','Value','Basis'],'rows':[[n,amount(v),b] for n,v,b in [('Period days',days,'Inclusive days'),('Opening gross receivables',ao_ar,'Native TB opening or complete gross ledger opening'),('Opening gross payables',ao_ap,'Native TB opening or complete gross ledger opening'),('Average gross receivables',avg_ar,'Mean of period-start and closing gross balances'),('Average gross payables',avg_ap,'Mean of period-start and closing gross balances'),('Average inventory',avg_inv,'Mean of monetary opening and closing stock'),('Average assets',avg_assets,'Reconciled period-start and closing assets'),('Average equity',avg_equity,'Reconciled period-start and closing equity'),('Average capital employed',avg_ce,'Average assets less current liabilities'),('Equity',equity,'Reconciled equity; not an arbitrary balancing plug'),('Tally-basis COGS',tally_cogs,'Original purchases + direct costs + opening stock − closing stock'),('Explicit net profit',reported,'Native P&L'),('Book-basis profit',book,book_basis),('Credit sales estimate',cs,'Balanced active vouchers with credit pattern'),('Credit purchases estimate',cp,'Balanced active vouchers with credit pattern')]]}
    status='PROVISIONAL MIS | '+(f'WARNING: {len(flags)} flags — '+('accepted, not resolved; ' if accepted else 'open; ') if flags else '')+('Partial movement coverage; ' if profit_block else '')+s['status']
    for t in tables.values():
        if t['headers'][:3]==['Measure','Amount / value','Basis / limitation']:
            for r in t['rows']:
                if r[0]=='Book profit (Tally reported)':r[2]=book_basis
    return {'snapshot':sid,'company':s['company'],'period':s['start']+' to '+s['end'],'extracted':s['created'],'generated':now(),'version':uuid.uuid4().hex,'status':status,'source':s['source'],'tables':tables,'mis_inputs':inp,'flag_fingerprint':fingerprint,'flags_accepted':accepted}

def mis_evidence(db,sid):
    evidence=[]
    for kind in ('profit_loss','balance_sheet','trial_balance','stock_summary'):
        row=db.execute('SELECT payload FROM raw WHERE snapshot=? AND kind=?',(sid,kind)).fetchone()
        if not row:continue
        try:
            root=parse(row[0]);last='';labels={'DSPDISPNAME','DSPACCNAME','DSPSTKNAME','DSPNAME','NAME','DSPLEDNAME'}
            for node in root.iter():
                tag=str(node.tag).upper();txt=(node.text or '').strip()
                if tag in labels and txt:last=txt
                if len(node)==0 and txt and tag not in labels:
                    v=mis_num(txt)
                    if v is not None:evidence.append([kind,last or '(unlabelled)',tag,v,'Unmapped original report field; review against Tally screen'])
        except (ValueError,E.ParseError):evidence.append([kind,'(parse unavailable)','',None,'Original response remains in encrypted snapshot'])
    return {'headers':['Source report','Nearest reported label','XML field','Reported value','Review status'],'rows':[[amount(v) if isinstance(v,D) else v for v in r] for r in evidence]}

def mis_cache_key(db,sid):
    h=hashlib.sha256(('FIMS-MIS-'+VERSION).encode())
    for query,args in [
        ('SELECT * FROM snapshots WHERE id=?',(sid,)),
        ('SELECT v FROM metadata WHERE k=?',('mis:'+sid,)),
        ('SELECT v FROM metadata WHERE k=?',(budget_key(db,sid),)),
        ('SELECT v FROM metadata WHERE k=?',(monthly_budget_key(db,sid),)),
        ('SELECT v FROM metadata WHERE k=?',(head_key(db,sid,'layout'),)),
        ('SELECT v FROM metadata WHERE k=?',(head_key(db,sid,'budget'),)),
        ('SELECT v FROM metadata WHERE k=?',(head_key(db,sid,'monthly'),)),
        ('SELECT * FROM issues WHERE snapshot=? ORDER BY id',(sid,)),
        ('SELECT * FROM ab_revision_review WHERE snapshot=? ORDER BY comparison',(sid,)),
        ('SELECT id,digest FROM snapshots WHERE company=(SELECT company FROM snapshots WHERE id=?) AND start=(SELECT start FROM snapshots WHERE id=?) AND end=(SELECT end FROM snapshots WHERE id=?) ORDER BY id',(sid,sid,sid)),
        ('SELECT * FROM adjustments WHERE snapshot=? ORDER BY id',(sid,)),
        ('SELECT * FROM statement_imports WHERE snapshot=? ORDER BY id',(sid,))]:
        h.update(query.encode())
        for row in db.execute(query,args):h.update(json.dumps(list(row),ensure_ascii=False,separators=(',',':')).encode()+b'\n')
    r=db.execute('SELECT company,start FROM snapshots WHERE id=?',(sid,)).fetchone()
    if r and r[1][5:]!='04-01':
        prior=(datetime.date.fromisoformat(r[1])-datetime.timedelta(days=1)).isoformat()
        for q in db.execute('SELECT id,digest FROM snapshots WHERE company=? AND end=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=snapshots.id) ORDER BY id',(r[0],prior)):h.update(json.dumps(list(q)).encode())
    return h.hexdigest()

def perf_log(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.

def cached_mis(vault,sid,home=None):
    # Calculate directly from this session's in-memory records; no file cache.
    return mis_model(vault.db,sid,include_evidence=False)

# Reporting-only head layouts and budgets. Actuals remain immutable Tally data.
HEAD_GROUPS={'sales accounts':'Sales','purchase accounts':'Purchases','direct incomes':'Direct income','direct income':'Direct income','indirect incomes':'Other income','indirect income':'Other income','direct expenses':'Direct costs','indirect expenses':'Operating expenses'}
HEAD_ORDER=['Sales','Direct income','Purchases','Direct costs','Other income','Operating expenses','Depreciation','Finance costs','Tax expense']
HEAD_INCOME={'Sales','Direct income','Other income'}
def head_key(db,sid,kind):
    r=db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(sid,)).fetchone();d=datetime.date.fromisoformat(r[1]);fy=d.year if d.month>=4 else d.year-1
    return 'heads-v1:'+kind+':'+digest(json.dumps([r[0],fy] if kind=='monthly' else [r[0],r[1],r[2]] if kind=='budget' else [r[0]],ensure_ascii=False).encode())
def head_get(db,sid,kind):
    r=db.execute('SELECT v FROM metadata WHERE k=?',(head_key(db,sid,kind),)).fetchone()
    if not r:return {}
    v=json.loads(r[0]);return v if isinstance(v,dict) else {}
def head_original(parent,groups,default):
    g=mis_norm(parent);seen=set()
    while g and g not in seen:
        if g in HEAD_GROUPS:return HEAD_GROUPS[g]
        seen.add(g);g=groups.get(g,'')
    return default

def build_head_reports(db,sid,tables,ledger_rows,lm,groups,period_value,monthly,has_voucher,start,end,totals,mov,pl_detail,head_mov,partial_mov):
    layout=head_get(db,sid,'layout');bud=head_get(db,sid,'budget');mb=head_get(db,sid,'monthly');heads={}
    group_names={}
    root=native_root(db,sid,'groups')
    if root is not None:
        for x in root.iter('GROUP'):
            if name(x):group_names[mis_norm(name(x))]=name(x)
    def face_head(n,g):
        # The outermost subgroup below the standard P&L category is the
        # collapsed Tally statement head; direct ledgers retain their names.
        current=mis_norm(g);seen=set();candidate=None
        while current and current not in seen:
            if current in HEAD_GROUPS:return candidate or n
            seen.add(current);candidate=group_names.get(current,g if current==mis_norm(g) else current);current=groups.get(current,'')
        return n
    for n,g,o,b in ledger_rows:
        cat=lm[n][0];original=head_original(g,groups,cat)
        if original not in HEAD_ORDER:continue
        v=period_value(n,o,b);v=v if original in HEAD_INCOME or v is None else -v
        heads['ledger:'+n]={'name':n,'face':face_head(n,g),'parent':g,'category':original,'actual':amount(v),'kind':'Tally ledger'}
    for k,v in layout.get('custom',{}).items():
        if k not in heads and isinstance(v,dict) and v.get('category') in HEAD_ORDER:
            heads[k]={'name':str(v.get('name','')),'parent':'FIMS budget only','category':v['category'],'actual':None,'kind':'Budget only'}
    for n in ('Opening inventory','Closing inventory'):
        v=next((r[1] for r in tables['Profit and loss']['rows'] if r[0]==n),None)
        heads['stock:'+n]={'name':n,'parent':'Tally monetary stock','category':'Inventory','actual':v,'kind':'Tally value'}
    merges=layout.get('merges',{});used=set();display_heads=[]
    for k,v in merges.items():
        ids=[i for i in dict.fromkeys(v.get('members',[])) if i in heads and i not in used and heads[i]['category']!='Inventory']
        if len(ids)<2 or len({heads[i]['category'] for i in ids})!=1:continue
        used.update(ids);display_heads.append((str(v.get('name','Merged head')),heads[ids[0]]['category'],ids))
    face_groups=defaultdict(list)
    for k,v in heads.items():
        if k not in used:face_groups[(v['category'],v.get('face',v['name']))].append(k)
    display_heads.extend((n,c,ids) for (c,n),ids in face_groups.items())
    display_heads.sort(key=lambda r:(HEAD_ORDER.index(r[1]) if r[1] in HEAD_ORDER else -1,r[0].casefold()))
    def total(ids,values,actual=False):
        ids=[i for i in ids if not(actual and heads[i]['kind']=='Budget only')]
        return mis_add(*(mis_num(values.get(i)) for i in ids)) if ids else None
    av={k:v['actual'] for k,v in heads.items()};rows=[];brows=[]
    for n,c,ids in display_heads:
        a=total(ids,av,True);b=total(ids,bud);delta=mis_sub(a,b);status='Budget only — not a Tally ledger' if all(heads[i]['kind']=='Budget only' for i in ids) else 'FLAG: some actual detail unavailable' if a is None else 'Available; provisional Tally period amounts'
        if any(heads[i]['kind']=='Budget only' for i in ids) and any(heads[i]['kind']!='Budget only' for i in ids):status+=' | includes budget-only head(s)'
        if delta is not None and c!='Inventory':status+= ' | '+('On budget' if delta==0 else 'Favourable' if (delta>0)==(c in HEAD_INCOME) else 'Adverse')
        rows.append([c,n,', '.join(heads[i]['name'] for i in ids),', '.join(dict.fromkeys(heads[i]['parent'] for i in ids)),a,b,delta,status]);brows.append([c,n,a,b,delta,mis_div(delta,abs(b),100) if b is not None else None,status])
    # Native group totals stay separate from ledger details, never become budget heads.
    for cat,v in totals.items():
        if v is None:continue
        ids=[k for k,h in heads.items() if h['category']==cat and h['kind']=='Tally ledger'];known=sum((mis_num(av[k]) for k in ids if mis_num(av[k]) is not None),D(0));residual=v-known
        rows.append([cat,'Native group total (not additive)',None,None,v,None,None,'Tally group control; do not sum with details'])
        rows.append([cat,'Group less available ledger detail',None,None,residual,None,None,'FLAG: reconcile source detail' if abs(residual)>D('.01') else 'Detail reconciles to group'])
    def derived(values):
        def cat(c):
            ids=[k for k,h in heads.items() if h['category']==c]
            return total(ids,values) if ids else None
        sales=cat('Sales');di=cat('Direct income');pu=cat('Purchases');dc=cat('Direct costs');oi=cat('Other income');op=cat('Operating expenses');dep=cat('Depreciation');fin=cat('Finance costs');tax=cat('Tax expense');opening=mis_num(values.get('stock:Opening inventory'));closing=mis_num(values.get('stock:Closing inventory'))
        # A nonexistent head category is not a budget requirement; explicit
        # blank entries in existing heads remain unknown.
        def optional(c,v):return v if any(h['category']==c for h in heads.values()) else D(0)
        di=optional('Direct income',di);oi=optional('Other income',oi);dc=optional('Direct costs',dc);op=optional('Operating expenses',op);dep=optional('Depreciation',dep);fin=optional('Finance costs',fin);tax=optional('Tax expense',tax)
        gp=mis_sub(mis_add(sales,di),mis_add(pu,dc,mis_sub(opening,closing)));np=mis_sub(mis_add(gp,oi),mis_add(op,dep,fin,tax))
        return {'Gross profit':gp,'Net profit':np,'Gross margin %':mis_div(gp,sales,100),'Net margin %':mis_div(np,sales,100)}
    actuals={r[0]:r[1] for r in tables['Profit and loss']['rows']};actuals['Net profit']=actuals.get('Book profit (Tally reported)');actuals['Gross margin %']=mis_div(mis_num(actuals.get('Gross profit')),mis_num(actuals.get('Net sales')),100);actuals['Net margin %']=mis_div(mis_num(actuals.get('Net profit')),mis_num(actuals.get('Net sales')),100)
    head_summary={n:b for n,b in derived(bud).items()}
    head_summary['Book profit (Tally reported)']=head_summary['Net profit'];head_summary['Reconstructed profit']=head_summary['Net profit']
    for label,cat in [('Net sales','Sales'),('Purchases','Purchases'),('Direct costs','Direct costs'),('Direct income','Direct income'),('Other income','Other income'),('Operating expenses','Operating expenses')]:
        ids=[k for k,h in heads.items() if h['category']==cat];head_summary[label]=total(ids,bud) if ids else None
    head_summary['Closing inventory']=mis_num(bud.get('stock:Closing inventory'))
    if bud:
        for rr in tables['Budget and variance']['rows']:
            b=head_summary.get(rr[0]);a=mis_num(rr[1]);d=mis_sub(a,b)
            if b is not None and rr[0]!='Operating expenses':
                rr[2:5]=[amount(b),amount(d),amount(mis_div(d,abs(b),100))];rr[5]='Head budget derived; see Head budget and variance'
    for n,b in derived(bud).items():
        a=mis_num(actuals.get(n));delta=mis_sub(a,b);brows.append(['Derived',n,a,b,delta,mis_div(delta,abs(b),100) if b is not None and not n.endswith('%') else None,'Actual native profit; budget from original heads; blanks remain unplanned'])
    mr=[];qrows=[];annual_rows=[];period_months=list(mis_months(start,end))
    # Month-level actuals are transaction movements; never claim an absent
    # amount is a confirmed zero when the extracted movements are partial.
    def month_actual(month):
        out={}
        for k,h in heads.items():
            if h['kind']=='Tally ledger' and has_voucher:
                v=head_mov.get(month,{}).get(h['name'])
                if v is None and not partial_mov:v=D(0)
                out[k]=v if v is None or h['category'] in HEAD_INCOME else -v
            elif h['kind']=='Tally value' and len(period_months)==1:out[k]=h['actual']
        return out
    def full_month(month):
        return (month!=start[:7] or start[8:]=='01') and (month!=end[:7] or int(end[8:])==__import__('calendar').monthrange(int(month[:4]),int(month[5:]))[1])
    for month in period_months:
        vals=mb.get(month,{});ma=month_actual(month);full=full_month(month)
        for n,c,ids in display_heads:
            a=total(ids,ma,True);b=total(ids,vals);d=mis_sub(a,b) if full else None
            mr.append([month,c,n,a,b,d,mis_div(d,abs(b),100) if b is not None else None,'FLAG: partial month; full-month variance withheld' if not full else 'FLAG: available voucher movements; partial coverage' if partial_mov else 'Voucher movements; stock totals only for exact selected month'])
        for n,b in derived(vals).items():
            a=derived(ma).get(n) if len(period_months)==1 else None;d=mis_sub(a,b) if full else None
            mr.append([month,'Derived',n,a,b,d,mis_div(d,abs(b),100) if b is not None and not n.endswith('%') else None,'Monthly profitability requires corresponding monetary stock and income/expense data'])
    dt=datetime.date.fromisoformat(start);fy=dt.year if dt.month>=4 else dt.year-1;fy_months=[f'{fy+(i>=9)}-{(i+3)%12+1:02d}' for i in range(12)]
    def aggregate_budget(months):
        result={}
        for k,h in heads.items():
            if k=='stock:Opening inventory':result[k]=mb.get(months[0],{}).get(k)
            elif k=='stock:Closing inventory':result[k]=mb.get(months[-1],{}).get(k)
            else:result[k]=mis_add(*(mis_num(mb.get(m,{}).get(k)) for m in months))
        return result
    for i in range(4):
        months=fy_months[i*3:i*3+3];v=aggregate_budget(months)
        for n,c,ids in display_heads:qrows.append([f'Q{i+1}',c,n,total(ids,v),'Full-quarter budget; missing head inputs remain unavailable'])
        for n,b in derived(v).items():qrows.append([f'Q{i+1}','Derived',n,b,'Opening/closing stock counted once'])
    v=aggregate_budget(fy_months)
    for n,c,ids in display_heads:annual_rows.append([f'{fy}-{fy+1}',c,n,total(ids,v),'Full financial-year budget'])
    for n,b in derived(v).items():annual_rows.append([f'{fy}-{fy+1}','Derived',n,b,'Opening/closing stock counted once'])
    def tab(n,h,rows):tables[n]={'headers':h,'rows':[[amount(x.quantize(D('.01'))) if isinstance(x,D) else x for x in r] for r in rows]}
    tab('P&L by Tally head',['Tally category','Reporting head','Original ledger heads','Tally group','Actual','Budget','Variance','Basis'],rows)
    tab('P&L head layout',['Reporting head','Tally category','Original heads','Type'],[[n,c,', '.join(heads[i]['name'] for i in ids),'Merged' if len(ids)>1 else heads[ids[0]]['kind']] for n,c,ids in display_heads])
    tab('Private reporting head members',['Reporting head','Tally category','Ledger'],[[n,c,heads[i]['name']] for n,c,ids in display_heads for i in ids if heads[i]['kind']=='Tally ledger'])
    # Face-only income/expense table; preserve private ledger-level evidence for
    # adjustments and voucher workings. Signed closing balance is not a flow.
    tables['Private income expense ledger detail']=tables.get('Income and expenses',{'headers':[],'rows':[]})
    tab('Income and expenses',['Classification','Reporting head','Period income / expense','Closing signed balance'],[[r[0],r[1],r[2],None] for r in brows if r[0] in HEAD_ORDER])
    tab('Head budget and variance',['Tally category','Reporting head','Actual','Budget','Variance','Variance %','Basis'],brows)
    tab('Monthly head budgets',['Month','Tally category','Reporting head','Actual','Budget','Variance','Variance %','Basis'],mr)
    tab('Quarterly head budgets',['Quarter','Tally category','Reporting head','Budget','Basis'],qrows)
    tab('Annual head budgets',['Financial year','Tally category','Reporting head','Budget','Basis'],annual_rows)
    # Internal editor data is also JSON-safe for encrypted caching.
    tab('Head budget inputs',['Head ID','Original head','Tally category','Tally group','Actual','Type'],[[k,h['name'],h['category'],h['parent'],h['actual'],h['kind']] for k,h in heads.items()])


class MISDesktop(Desktop):
    PAGES=['Executive summary','Profit and loss','Balance sheet','Ratios','Working capital','Monthly trends','Sales','Purchases','Income and expenses','Receivables','Payables','Inventory summary','Inventory','Cash flow','Cash reconciliation','Profit bridge','Adjustments','Budget and variance','Monthly budget and variance','Quarterly budget and variance','Annual budget','Decision support','Damage and scrap','GST analysis','Management observations','Period comparison','Reporting flags','Flag review history','Recovered extraction flags','Reliability and gaps','MIS inputs','Ledger mapping','Ledger reconciliation','Trial balance','Native Tally trial balance','Native TB reconciliation','Trial balance check','Automatic financial sources','Native Tally P&L','Native Tally balance sheet','Native Tally stock summary','Tally statement evidence','Inventory item exceptions','Ledger balances','Vouchers','Sales and purchase vouchers','Cash flow vouchers','Statutory ledger detail','Unmatched entries','Accounting exceptions','Extraction coverage','Historical comparison','Raw Tally reports','Audit log','Module availability']
    PAGES=PAGES[:2]+['P&L by Tally head','P&L head layout','Profit reconciliation','Head budget and variance','Monthly head budgets','Quarterly head budgets','Annual head budgets','Advances from customers','Advances to suppliers']+PAGES[2:]
    def __init__(self,root,vault,home):
        self._compare=None;self._compact_ready=False;self._loading=False;super().__init__(root,vault,home)
        root.title('FIMS '+VERSION+' | Management reporting');root.geometry('1440x880')
        try:root.state('zoomed')
        except Exception:pass
        # Reuse the working extraction widgets but put them behind a dedicated toggle.
        right=self.context_label_parent();children=right.pack_slaves()
        self.conn_panels=[w for w in children if w in (self.discover_button.master,self.cancel_button.master,self.progressbar)]
        self.conn_visible=False;self.conn_anchor=self.snap.master
        self.toggle_button=self.btn(self.context_top(right),'Tally connection',self.toggle_connection);self.toggle_button.pack_configure(side='right',padx=4);self.btn(self.context_top(right),'Performance',self.performance_view).pack_configure(side='right')
        for w in self.conn_panels:w.pack_forget()
        self._compact_ready=True
        self.context_top(right).configure(padding=(0,0,0,3))
        self.table.bind('<Double-1>',lambda e:self.safe(self.open_selected_working) if self.page in WORKING_PAGES else self.safe(self.special))
        self.btn(self.action.master,'Internal working / Excel',lambda:self.safe(self.open_selected_working)).pack(side='right',padx=5)
        self.root.bind('<Control-f>',lambda e:self.search_entry_focus());self.show();self.root.after(50,self.refresh)
    def performance_view(self):
        p=self.home/'performance.txt';self.text_window('Local performance timings',p.read_text(encoding='utf-8')[-16000:] if p.exists() else 'No timings recorded yet.')
    def context_label_parent(self):return self.snap.master.master
    def context_top(self,right):return right.pack_slaves()[0]
    def search_entry_focus(self):
        for w in self.action.master.winfo_children():
            if isinstance(w,self.ttk.Entry):w.focus_set();break
    def toggle_connection(self):
        if self.conn_visible and self.busy:raise ValueError('Extraction running — cancel or finish before hiding connection controls.')
        self.conn_visible=not self.conn_visible
        if self.conn_visible:
            for w in self.conn_panels:w.pack(fill='x',pady=(4,0),before=self.conn_anchor)
        else:
            for w in self.conn_panels:w.pack_forget()
        self.toggle_button.configure(text='Hide connection' if self.conn_visible else 'Tally connection')
    def refresh(self):
        if not self._compact_ready:return
        if self._loading:return
        if self.busy:
            if self.m and self.m['snapshot'] in self.ids:self.snap.current(self.ids.index(self.m['snapshot']))
            else:self.snap.set('No snapshot')
            return
        i=self.snap.current();self._compare=None
        if i<0:
            self.m=None;self.status.set('No snapshot — use Tally connection to import.');self.show();return
        sid=self.ids[i];self._loading=True;self.m=None;self.status.set('Building MIS from saved snapshot — please keep FIMS open.');self.show()
        w=self.tk.Toplevel(self.root);w.title('FIMS | Preparing management MIS');w.geometry('560x180');w.transient(self.root);w.protocol('WM_DELETE_WINDOW',lambda:None)
        self.ttk.Label(w,text='Preparing your financial MIS',style='Section.TLabel').pack(anchor='w',padx=22,pady=(22,8));self.ttk.Label(w,text='Reading saved ledgers, vouchers, ratios and reporting flags.\nYour Tally records are not being changed.',wraplength=500).pack(anchor='w',padx=22);bar=self.ttk.Progressbar(w,mode='indeterminate');bar.pack(fill='x',padx=22,pady=16);bar.start(12);w.grab_set()
        result=queue.Queue()
        def worker():
            try:result.put((cached_mis(self.v,sid,self.home),None))
            except Exception as e:
                diagnostic('MIS calculation',e,self.home)
                if isinstance(e,MemoryError):result.put((None,'MemoryError'));return
                try:result.put((mis_recovery_model(self.v.db,sid),type(e).__name__))
                except Exception as recovery:diagnostic('MIS recovery',recovery,self.home);result.put((None,type(e).__name__))
        def check():
            try:m,err=result.get_nowait()
            except queue.Empty:self.root.after(100,check);return
            bar.stop();w.destroy();self._loading=False;self.m=m;self.idle=time.monotonic()
            if m:
                flags=len(m['tables'].get('Reporting flags',{}).get('rows',[]));self.status.set(('MIS calculation failed — saved import intact' if err else f'PROVISIONAL • {flags} reporting flags • '+('Historical import review required' if 'Historical import review required' in m.get('status','') else 'Accepted, not resolved' if m.get('flags_accepted') else 'Review optional; export available')))
                self.context.set(m['company']+'  |  '+m['period']+'  |  Extracted '+m['extracted'][:19]);self.show()
            else:self.status.set('MIS calculation failed. Select a different snapshot or retry. See local diagnostics.');self.show()
            if err:self.msg.showwarning('MIS calculation warning','A calculation failed ('+err+'). '+('A limited recovery report is available. ' if m else '')+'Your saved snapshot is intact. Local diagnostics: '+str(self.home/'startup-diagnostics.txt'),parent=self.root)
        # Vault connection is used by only one thread at a time; the modal window and guards prevent other access.
        launch_worker(worker,'MIS calculation');self.root.after(100,check)
    def safe(self,fn):
        if self._loading:return
        if self.busy and fn not in (self.cancel_task,self.show_events):return
        return super().safe(fn)
    def choose_page(self):
        if not self._loading and not self.busy:super().choose_page()
    def go(self,page):
        if not self._loading and not self.busy:super().go(page)
    def close(self):
        if self._loading:self.msg.showinfo('FIMS','The MIS is still being prepared.');return
        super().close()
    def check_idle(self):
        if self._loading:self.root.after(30000,self.check_idle);return
        super().check_idle()
    def accept_flags(self):
        if not self.m or not self.m.get('flag_fingerprint'):raise ValueError('No reviewable reporting flags in this snapshot.')
        if not self.m['tables']['Reporting flags']['rows']:return
        remarks=self.ask.askstring('Accept reporting flags','Enter review remarks. This acknowledges limitations for provisional reporting only; it does not resolve issues, restore excluded records or certify figures.',parent=self.root)
        if remarks is None:return
        if not remarks.strip():raise ValueError('Review remarks are required.')
        cfg=mis_config(self.v.db,self.m['snapshot']);history=cfg.setdefault('report_review_history',[cfg['report_review']] if cfg.get('report_review') else []);cfg['report_review']={'fingerprint':self.m['flag_fingerprint'],'at':now(),'remarks':remarks.strip()};history.append(cfg['report_review'])
        with self.v.transaction() as db:
            db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',('mis:'+self.m['snapshot'],json.dumps(cfg,ensure_ascii=False)));self.v.log('report_flags_accepted',self.m['snapshot'])
        self.m['flags_accepted']=True
        for r in self.m['tables']['Reporting flags']['rows']:r[3]='ACCEPTED FOR PROVISIONAL REPORTING'
        fp=self.m['flag_fingerprint'];self.m['tables']['Flag review history']['rows']=[['Accepted for provisional reporting' if h.get('fingerprint')==fp else 'Prior acceptance — superseded',h.get('at'),h.get('remarks')] for h in history]
        self.m['status']=self.m['status'].replace('flags — open; ','flags — accepted, not resolved; ',1)
        self.status.set('PROVISIONAL • flags accepted, not resolved • export available');self.show()
    def update_dashboard(self):
        for child in self.cards.winfo_children():child.destroy()
        values={r[0]:r[1] for r in self.m['tables']['Executive summary']['rows']} if self.m else {}
        items=[('Net sales','Net sales','Profit and loss'),('Gross profit','Gross profit','Profit and loss'),('Book profit (Tally basis)','Book profit (Tally reported)','Profit bridge'),('Adjusted profit','Adjusted management profit','Profit bridge'),('Receivables','Receivables','Receivables'),('Payables','Payables','Payables'),('Customer advances','Advances from customers','Advances from customers'),('Supplier advances','Advances to suppliers','Advances to suppliers'),('Working capital','Net working capital','Working capital'),('Cash & bank','Cash and bank','Balance sheet')]
        for i,(label,key,page) in enumerate(items):
            col=i%4;self.cards.columnconfigure(col,weight=1,uniform='metrics');card=self.tk.Frame(self.cards,bg='white',highlightbackground='#CBD5E1',highlightthickness=1);card.grid(row=i//4,column=col,sticky='nsew',padx=(0,6),pady=(0,6));v=mis_num(values.get(key));value=mis_compact(v)
            t=self.tk.Label(card,text=label+'  ›',bg='white',fg='#2563EB',anchor='w',padx=10,font=('Segoe UI',10,'bold'));t.pack(fill='x',pady=(7,0));w=self.tk.Label(card,text=value,bg='white',fg='#0F2440',font=('Segoe UI',19,'bold'),anchor='w',padx=10);w.pack(fill='x',pady=(2,9));
            for x in (card,t,w):x.configure(cursor='hand2');x.bind('<Button-1>',lambda e,k=key:self.safe(lambda:self.open_metric_working('Executive summary',k)))
        self.chart.configure(height=150);self.draw_chart()
    def draw_chart(self):
        c=self.chart;c.delete('all');w=max(c.winfo_width(),300);h=max(c.winfo_height(),150);c.create_text(12,9,anchor='nw',text='Monthly sales and purchases  •  mapped INR  •  click chart for detail',fill='#0F2440',font=('Segoe UI',10,'bold'))
        rows=self.m['tables'].get('Monthly trends',{}).get('rows',[]) if self.m else []
        vals=[(r[0],mis_num(r[1]),mis_num(r[2])) for r in rows if r[1] is not None and r[2] is not None]
        if not vals:c.create_text(12,65,anchor='w',text='No mapped transaction values available',fill='#64748B');return
        vals=vals[-18:];mx=max([abs(x) for _,a,b in vals for x in (a,b)]+[D(1)]);x0=45;step=(w-x0-20)/len(vals);base=h/2+10;scale=(h/2-38)/float(mx);c.create_line(x0,base,w-12,base,fill='#CBD5E1')
        for i,(month,a,b) in enumerate(vals):
            x=x0+i*step+step*.14;bw=step*.31
            for j,v in enumerate((a,b)):
                y=base-float(v)*scale;tag='m'+str(i);c.create_rectangle(x+j*bw,min(y,base),x+(j+1)*bw-1,max(y,base),fill=('#2563EB','#93C5FD')[j],outline='',tags=(tag,));c.tag_bind(tag,'<Button-1>',lambda e:self.go('Monthly trends'))
            if step>32:c.create_text(x+step*.25,h-12,text=month[5:]+'/'+month[2:4],font=('Segoe UI',8),fill='#64748B')
        c.create_rectangle(w-174,13,w-164,23,fill='#2563EB',outline='');c.create_text(w-159,18,text='Sales',anchor='w',fill='#334155');c.create_rectangle(w-100,13,w-90,23,fill='#93C5FD',outline='');c.create_text(w-85,18,text='Purchases',anchor='w',fill='#334155');c.bind('<Button-1>',lambda e:self.go('Monthly trends'))
    def show(self):
        n=self.page;self.heading.set(n)
        if n=='Executive summary':
            if not self.dashboard.winfo_manager():self.dashboard.pack(fill='x',pady=(6,0),before=self.action.master)
            self.update_dashboard()
        else:self.dashboard.pack_forget()
        actions={'Reporting flags':'Accept flags','MIS inputs':'Configure inputs','Ledger mapping':'Map selected ledger','Period comparison':'Choose comparison','Adjustments':'Add / approve','Profit and loss':'Open detailed P&L heads','Budget and variance':'Enter Tally-head budget','Monthly budget and variance':'Enter monthly Tally-head budget','Trial balance':'Refresh Tally','Native Tally trial balance':'Refresh Tally','Profit bridge':'Adjustments','Decision support':'Run scenario','Ratios':'Ratio explanation','Sales':'Party vouchers','Purchases':'Party vouchers','Receivables':'Ledger vouchers','Payables':'Ledger vouchers','Ledger balances':'Ledger vouchers','Income and expenses':'Ledger vouchers','Ledger reconciliation':'Ledger vouchers','Sales and purchase vouchers':'Voucher entries','Cash flow vouchers':'Voucher entries','Vouchers':'Voucher entries','Management observations':'Open supporting page','Historical comparison':'Compare snapshots','Raw Tally reports':'View original XML','Accounting exceptions':'Review issue','Executive summary':'Report centre','Tally statement evidence':'View Tally sources'}
        actions.update({'P&L by Tally head':'Configure income / expense heads','P&L head layout':'Merge / demerge / add heads','Head budget and variance':'Enter head budgets','Monthly head budgets':'Enter monthly head budgets'})
        self.action.configure(text=actions.get(n,'Open / action'),state='normal' if n in actions else 'disabled')
        if self.m and n=='Tally statement evidence' and n not in self.m['tables']:
            self.m['tables'][n]=mis_evidence(self.v.db,self.m['snapshot'])
        if self.m and n in self.m['tables']:
            t=self.m['tables'][n];self.rows(t['headers'],t['rows']);return
        if n=='Module availability' and self.m:self.go('Reliability and gaps');return
        if n=='Audit log':self.rows(['Time','Actor','Event','Reference'],list(self.v.db.execute('SELECT at,actor,event,detail FROM audit ORDER BY seq DESC')));return
        self.rows(['Information'],[['Select a saved snapshot or import Tally data.' if not self.m else 'Use the action button.']])
    def rows(self,headers,rows):
        if self.filter_job is not None:
            self.root.after_cancel(self.filter_job);self.filter_job=None
        self.headers=list(headers);self.rows_data=list(rows);self.page_index=0;self.sort_key=None;self._filter_cache=None;self.render()
    def sort(self,j):
        def k(row):
            v=row[j];n=mis_num(v)
            return (0,n) if n is not None else (1,display(v).casefold())
        rev=self.sort_key==j and not getattr(self,'sort_rev',False);self.sort_key=j;self.sort_rev=rev;self.rows_data.sort(key=k,reverse=rev);self._filter_cache=None;self.page_index=0;self.render()
    def render(self):
        self.table.delete(*self.table.get_children());cols=[str(i) for i in range(len(self.headers))]
        if getattr(self,'_render_headers',None)!=self.headers:
            self.table['columns']=cols
            for j,h in enumerate(self.headers):
                self.table.heading(str(j),text=h,command=lambda j=j:self.sort(j))
                width=370 if h in ('Basis / limitation','Required action or limitation','Observation','Interpretation / status','Formula','Details','Mapping basis','Basis') else 250 if h in ('Measure','Ledger','Customer ledger','Supplier ledger','Party (voucher header)','Ratio','Description','Setting') else 145
                self.table.column(str(j),width=width,minwidth=85,stretch=len(self.headers)<=3,anchor='e' if h in self.MONEY_HEADERS else 'w')
            self._render_headers=list(self.headers)
        self.table['displaycolumns']=[str(i) for i,h in enumerate(self.headers) if h not in ('Original ledger heads','Original heads')]
        q=self.search.get().casefold();cache=getattr(self,'_filter_cache',None)
        if cache is None or cache[0]!=q:
            filtered=range(len(self.rows_data)) if not q else [i for i,row in enumerate(self.rows_data) if any(q in display(x).casefold() for x in row)]
            self._filter_cache=(q,filtered)
        else:filtered=cache[1]
        self.page_index=min(self.page_index,max(0,(len(filtered)-1)//self.page_size));a=self.page_index*self.page_size;b=min(a+self.page_size,len(filtered))
        self.table.tag_configure('flag',background='#FFF1D6',foreground='#92400E');flagpage=self.page in ('Reporting flags','Accounting exceptions','Reliability and gaps')
        for i in filtered[a:b]:
            row=self.rows_data[i];out=[]
            for j,v in enumerate(row):
                n=mis_num(v) if self.headers[j] in self.MONEY_HEADERS else None
                out.append(mis_indian(n) if n is not None else ('—' if v is None else str(v).replace('Book profit (Tally reported)','Book profit (Tally basis)')))
            flagged=flagpage or any(str(x).startswith('FLAG:') for x in row)
            self.table.insert('','end',iid=str(i),values=out,tags=('flag',) if flagged else ('odd',) if i%2 else ())
        self.row_info.set(f'{a+1 if b else 0}–{b} of {len(filtered):,} matching rows  |  {len(self.rows_data):,} total')
        self.prev_button.configure(state='normal' if a else 'disabled');self.next_button.configure(state='normal' if b<len(filtered) else 'disabled')
    MONEY_HEADERS={'Opening receivable','Closing receivable','Opening payable','Closing payable','Opening advance','Closing advance','Net debit movement','Net credit movement','Amount / value','Net sales','Purchases','Expenses','Sales change','Net cash movement','Net ledger amount','Opening debit','Closing debit','Period debit movement','Opening credit','Closing credit','Period credit movement','Opening signed','Closing signed','Period signed movement','Difference','Actual','Budget','Variance','Input A','Input B','Reported value','Period income / expense','Closing signed balance','Debit (positive)','Credit (positive)','Expected expense','Recorded expense','Incremental expense','Current period','Comparison period','Operating candidate','Investing candidate','Financing candidate','Unclassified'} | {'Value','Share %','Variance %','Sales change %','Value share %','Imported value'}
    def _store_config(self,cfg,event):
        with self.v.transaction() as db:
            db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',('mis:'+self.m['snapshot'],json.dumps(cfg,ensure_ascii=False)));self.v.log(event,self.m['snapshot'])
        self.refresh()
    def configure_inputs(self):
        cfg=mis_config(self.v.db,self.m['snapshot']);w=self.tk.Toplevel(self.root);w.title('Planning assumptions only');w.geometry('850x690');w.transient(self.root);w.grab_set();ttk=self.ttk;tk=self.tk
        ttk.Label(w,text='Planning and supplementary assumptions',style='Section.TLabel').pack(anchor='w',padx=18,pady=(15,4));ttk.Label(w,text='Actual financial values are read-only from Tally. Correct them in Tally and refresh. These optional fields are planning assumptions or separate supplementary analysis, never replacements for booked figures.',wraplength=790).pack(anchor='w',padx=18,pady=(0,12))
        holder=ttk.Frame(w);holder.pack(fill='both',expand=True,padx=18);can=tk.Canvas(holder,background='#F1F5F9',highlightthickness=0);scroll=ttk.Scrollbar(holder,orient='vertical',command=can.yview);can.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');can.pack(side='left',fill='both',expand=True);f=ttk.Frame(can);win=can.create_window(0,0,window=f,anchor='nw');f.bind('<Configure>',lambda e:can.configure(scrollregion=can.bbox('all')));can.bind('<Configure>',lambda e:can.itemconfigure(win,width=e.width));f.columnconfigure(1,weight=1);vs={}
        for i,(k,label) in enumerate((x for x in MIS_FIELDS if x[0] not in ACTUAL_INPUT_KEYS and x[0] not in ('budget_sales','budget_profit'))):
            ttk.Label(f,text=label,wraplength=490).grid(row=i,column=0,sticky='w',padx=5,pady=5);v=tk.StringVar(value=cfg.get('inputs',{}).get(k,''));vs[k]=v
            if k in ('stock_mode','opening_confirmed'):ttk.Combobox(f,textvariable=v,values=('', 'periodic','cost-booked') if k=='stock_mode' else ('','yes','no'),state='readonly').grid(row=i,column=1,sticky='ew',padx=5,pady=5)
            else:ttk.Entry(f,textvariable=v).grid(row=i,column=1,sticky='ew',padx=5,pady=5)
        def save():
            try:
                data={k:v.get().strip() for k,v in vs.items() if v.get().strip()}
                for k,v in data.items():
                    if k not in ('stock_mode','opening_confirmed'):
                        x=money(v)
                        if x is None or (k not in ('book_profit','budget_profit','gst_book','gst_review') and x<0):raise ValueError('Invalid value: '+dict(MIS_FIELDS)[k])
                        data[k]=str(x)
                if not self.msg.askyesno('Confirm accounting basis','Confirm these are planning or supplementary assumptions only. Booked actuals are read-only; changes to actual accounting figures must be made in Tally.',parent=w):return
                cfg['inputs']={**{k:v for k,v in cfg.get('inputs',{}).items() if k in ACTUAL_INPUT_KEYS or k in ('budget_sales','budget_profit')},**data};w.destroy();self._store_config(cfg,'Planning assumptions updated')
            except Exception as e:self.msg.showerror('MIS inputs',str(e),parent=w)
        ttk.Button(w,text='Save reviewed inputs',style='Blue.TButton',command=save).pack(side='right',padx=18,pady=12);ttk.Button(w,text='Cancel',command=w.destroy).pack(side='right',pady=12)
    def map_ledger(self):
        if self.headers[0]!='Ledger':raise ValueError('Open Ledger mapping first')
        row=self.selected();cfg=mis_config(self.v.db,self.m['snapshot']);w=self.tk.Toplevel(self.root);w.title('Review ledger classification');w.geometry('600x260');w.transient(self.root);w.grab_set();ttk=self.ttk
        ttk.Label(w,text=row[0],style='Section.TLabel',wraplength=560).pack(anchor='w',padx=18,pady=(15,3));ttk.Label(w,text='Tally group: '+row[1]+' | current: '+row[2],wraplength=560).pack(anchor='w',padx=18);v=self.tk.StringVar(value=row[2]);ttk.Combobox(w,textvariable=v,values=MIS_CATS,state='readonly').pack(fill='x',padx=18,pady=15);same=self.tk.BooleanVar(value=False);ttk.Checkbutton(w,text='Apply to all ledgers with this exact Tally group (review carefully)',variable=same).pack(anchor='w',padx=18)
        def save():
            if v.get() not in MIS_CATS:return
            targets=[r[0] for r in self.m['tables']['Ledger mapping']['rows'] if r[1]==row[1]] if same.get() and row[1] else [row[0]]
            if not self.msg.askyesno('Confirm mapping',f'Apply {v.get()} to {len(targets)} ledger(s) for this snapshot?',parent=w):return
            cfg.setdefault('mapping',{}).update({n:v.get() for n in targets});w.destroy();self._store_config(cfg,'MIS ledger mapping updated')
        ttk.Button(w,text='Save mapping',style='Blue.TButton',command=save).pack(side='right',padx=18,pady=15)
    def compare_period(self):
        s=self.v.db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(self.m['snapshot'],)).fetchone();options=list(self.v.db.execute('SELECT id,start,end,created FROM snapshots WHERE company=? AND id<>? ORDER BY created DESC',(s[0],self.m['snapshot'])))
        if not options:raise ValueError('No other saved snapshot for this company.')
        w=self.tk.Toplevel(self.root);w.title('Compare reporting periods');w.geometry('620x220');w.transient(self.root);w.grab_set();ttk=self.ttk;ttk.Label(w,text='Choose a comparison snapshot',style='Section.TLabel').pack(anchor='w',padx=18,pady=12);cb=ttk.Combobox(w,state='readonly',values=[f'{r[1]} to {r[2]} | {r[3][:19]}' for r in options]);cb.pack(fill='x',padx=18);cb.current(0)
        def apply():
            r=options[cb.current()];other=mis_model(self.v.db,r[0]);a={r[0]:mis_num(r[1]) for r in self.m['tables']['Executive summary']['rows']};b={r[0]:mis_num(r[1]) for r in other['tables']['Executive summary']['rows']};rows=[[k,amount(v),amount(b.get(k)),amount(mis_sub(v,b.get(k))),amount(mis_div(mis_sub(v,b.get(k)),b.get(k),100))] for k,v in a.items()];self.m['tables']['Period comparison']={'headers':['Measure','Current period','Comparison period','Variance','Variance %'],'rows':rows};self._compare=other['period'];w.destroy();self.show();self.status.set('Comparison: '+self._compare+' | Unequal period lengths are not normalised.')
        ttk.Button(w,text='Compare',style='Blue.TButton',command=lambda:self.safe(apply)).pack(pady=15)
    def adjustment_dialog(self):
        sid=self.m['snapshot'];choice=self.msg.askyesnocancel('Management adjustments','Yes: create adjustment.\nNo: record approvals for the selected adjustment.\nCancel: return.');
        if choice is None:return
        if choice:
            vals=self.ask_fields('New management adjustment',['Description','Supporting source / calculation basis','Expected expense INR','Exact underlying Tally expense ledger name (from Ledger balances)']);
            if not vals:return
            if not vals[0].strip() or not vals[1].strip() or mis_num(vals[2]) is None:raise ValueError('Description, basis and expected expense are required.')
            matches=[r for r in self.m['tables'].get('Private income expense ledger detail',self.m['tables']['Income and expenses'])['rows'] if r[1]==vals[3] and r[0] in ('Direct costs','Operating expenses','Depreciation','Finance costs','Tax expense')]
            if len(matches)!=1 or mis_num(matches[0][2]) is None:raise ValueError('Choose an exact expense ledger with an available imported period amount.')
            vals[1]+=' | Actual from Tally ledger: '+vals[3];vals[3]=amount(mis_num(matches[0][2]))
            aid=uuid.uuid4().hex
            with self.v.transaction() as db:db.execute('INSERT INTO adjustments VALUES(?,?,?,?,?,?,?,?,?)',(aid,sid,*vals,'Pending','Pending',now()));self.v.log('adjustment_draft',aid)
        else:
            row=self.selected();aid=row[0];vals=self.ask_fields('Record independent approvals',['CA approval evidence/reference (blank = pending)','Management approval evidence/reference (blank = pending)']);
            if vals is None:return
            if not self.msg.askyesno('Confirm approval evidence','Only record approvals actually obtained. This is administrator-attested, not independent electronic signatures. Continue?'):return
            with self.v.transaction() as db:db.execute('UPDATE adjustments SET ca=?,management=? WHERE id=? AND snapshot=?',('Approved' if vals[0].strip() else 'Pending','Approved' if vals[1].strip() else 'Pending',aid,sid));self.v.log('adjustment_approval_evidence',json.dumps([aid,*vals]))
        self.refresh()
    def special(self):
        n=self.page
        if not self.m:raise ValueError('Select a saved snapshot first')
        if n=='Reporting flags':return self.accept_flags()
        if n=='Executive summary':return self.export_report()
        if n=='MIS inputs':return self.configure_inputs()
        if n=='Profit and loss':return self.go('P&L by Tally head')
        if n=='Tally statement evidence':return self.go('Automatic financial sources')
        if n in ('P&L by Tally head','P&L head layout'):return self.head_layout_dialog()
        if n=='Head budget and variance':return self.head_budget_dialog()
        if n=='Monthly head budgets':return self.head_budget_dialog(True)
        if n=='Budget and variance':return self.head_budget_dialog()
        if n=='Monthly budget and variance':return self.head_budget_dialog(True)
        if n in ('Trial balance','Native Tally trial balance'):return self.import_tb()
        if n=='Ledger mapping':return self.map_ledger()
        if n=='Period comparison':return self.compare_period()
        if n=='Profit bridge':return self.go('Adjustments')
        if n=='Adjustments':return self.adjustment_dialog()
        if n=='Ratios':return self.open_selected_working()
        if False:
            r=self.selected();return self.text_window(r[1],f'{r[0]} | {r[1]}\nValue: {display(r[2])} {r[3]}\nFormula: {r[4]}\nInput A: {display(r[5])}\nInput B: {display(r[6])}\n{r[7]}\nReview flags and correct accounting records in Tally, then refresh.')
        if n=='Management observations':return self.go(self.selected()[2])
        if n in ('Sales','Purchases'):
            party=self.selected()[0];self.go('Sales and purchase vouchers');t=self.m['tables'][self.page];self.rows(t['headers'],[r for r in t['rows'] if r[0]==n and r[4]==party]);return
        if n=='Income and expenses':return self.open_selected_working()
        if n in ('Receivables','Payables','Ledger balances','Ledger reconciliation'):
            r=self.selected();ledger=r[1] if n=='Income and expenses' else r[0];sid=self.m['snapshot'];data=list(self.v.db.execute('SELECT v.date,v.type,v.number,v.party,v.uid,e.amount FROM entries e JOIN vouchers v ON v.snapshot=e.snapshot AND v.uid=e.uid WHERE e.snapshot=? AND e.ledger=? ORDER BY v.date,v.uid',(sid,ledger)));return self.drill_window('Ledger: '+ledger,['Date','Type','Number','Party','Voucher ID','Signed amount'],data,4)
        if n in ('Sales and purchase vouchers','Cash flow vouchers','Vouchers'):
            row=self.selected();uid=row[5] if n=='Sales and purchase vouchers' else row[4] if n=='Cash flow vouchers' else row[0];return self.drill_window('Voucher '+uid,['Ledger','Signed amount'],list(self.v.db.execute('SELECT ledger,amount FROM entries WHERE snapshot=? AND uid=?',(self.m['snapshot'],uid))))
        return super().special()
    def drill_window(self,title,headers,rows,uidcol=None):
        w=self.tk.Toplevel(self.root);w.title(title);w.geometry('900x530');ttk=self.ttk;ttk.Label(w,text=title,style='Section.TLabel',wraplength=850).pack(anchor='w',padx=14,pady=12);f=ttk.Frame(w);f.pack(fill='both',expand=True,padx=14,pady=(0,14));tree=ttk.Treeview(f,columns=list(range(len(headers))),show='headings');ys=ttk.Scrollbar(f,orient='vertical',command=tree.yview);xs=ttk.Scrollbar(f,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);tree.grid(row=0,column=0,sticky='nsew');ys.grid(row=0,column=1,sticky='ns');xs.grid(row=1,column=0,sticky='ew');f.columnconfigure(0,weight=1);f.rowconfigure(0,weight=1)
        for j,h in enumerate(headers):tree.heading(j,text=h);tree.column(j,width=200)
        for i,r in enumerate(rows[:10000]):tree.insert('','end',iid=str(i),values=[display(v) for v in r]);
        if len(rows)>10000:ttk.Label(w,text='Showing first 10,000 records; full records remain in the database.').pack()
        if uidcol is not None:
            drill_sid=self.m['snapshot']
            def detail(e):
                if self.busy or self._loading:return
                sel=tree.selection()
                if sel:
                    uid=rows[int(sel[0])][uidcol];self.drill_window('Voucher '+uid,['Ledger','Signed amount'],list(self.v.db.execute('SELECT ledger,amount FROM entries WHERE snapshot=? AND uid=?',(drill_sid,uid))))
            tree.bind('<Double-1>',detail)
    def import_tb(self):
        if not self.conn_visible:self.toggle_connection()
        if self.m:
            row=self.v.db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(self.m['snapshot'],)).fetchone()
            if row:
                self.start.set(row[1]);self.end.set(row[2]);self.company.set(row[0])
        self.status.set('Tally actuals are read-only. Discover/select the company and click Extract data to refresh all actual figures including Trial Balance.')
    def budget_dialog(self):
        sid=self.m['snapshot'];old=get_budget(self.v.db,sid);w=self.tk.Toplevel(self.root);w.title('FIMS | Budget entry');w.geometry('890x660');w.transient(self.root);w.grab_set();tk=self.tk;ttk=self.ttk
        ttk.Label(w,text='Budget entry • INR',style='Section.TLabel').pack(anchor='w',padx=18,pady=(14,4))
        ttk.Label(w,text=self.m['company']+' | '+self.m['period']+' | Actuals are read-only. Blank budget = not planned; zero is a valid budget.',wraplength=820).pack(anchor='w',padx=18,pady=(0,8))
        frame=ttk.Frame(w);frame.pack(fill='both',expand=True,padx=18);can=tk.Canvas(frame,background='#F1F5F9',highlightthickness=0);scroll=ttk.Scrollbar(frame,command=can.yview);can.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');can.pack(side='left',fill='both',expand=True);grid=ttk.Frame(can);win=can.create_window(0,0,anchor='nw',window=grid);grid.bind('<Configure>',lambda e:can.configure(scrollregion=can.bbox('all')));can.bind('<Configure>',lambda e:can.itemconfigure(win,width=e.width));grid.columnconfigure(0,weight=1);grid.columnconfigure(2,weight=1)
        for i,h in enumerate(('Financial measure','Tally actual (INR)','Budget (editable INR)')):ttk.Label(grid,text=h,style='Section.TLabel').grid(row=0,column=i,sticky='w',padx=6,pady=6)
        actual={r[0]:r[1] for r in self.m['tables']['Budget and variance']['rows']};vs={}
        for i,(n,_) in enumerate(BUDGET_LINES,1):
            ttk.Label(grid,text=n).grid(row=i,column=0,sticky='w',padx=6,pady=3);ttk.Label(grid,text=mis_indian(mis_num(actual.get(n)))).grid(row=i,column=1,sticky='e',padx=12,pady=3);v=tk.StringVar(value=old.get(n,''));vs[n]=v;ttk.Entry(grid,textvariable=v).grid(row=i,column=2,sticky='ew',padx=6,pady=3)
        def save():
            try:
                result={}
                for n,v in vs.items():
                    if v.get().strip():result[n]=amount(money(v.get()))
                with self.v.transaction() as db:
                    db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',(budget_key(db,sid),json.dumps(result,ensure_ascii=False)));self.v.log('budget_saved',sid)
                w.destroy();self.safe(self.refresh)
            except Exception as e:self.msg.showerror('Budget entry',str(e),parent=self.root)
        ttk.Button(w,text='Monthly budget grid',command=lambda:(w.destroy(),self.monthly_budget_dialog())).pack(side='left',padx=18,pady=12);ttk.Button(w,text='Save budget & recalculate',style='Blue.TButton',command=save).pack(side='right',padx=18,pady=12);ttk.Button(w,text='Cancel',command=w.destroy).pack(side='right',pady=12)

    def monthly_budget_dialog(self):
        sid=self.m['snapshot'];data=get_monthly_budget(self.v.db,sid);dt=datetime.date.fromisoformat(self.m['period'][:10]);fy=dt.year if dt.month>=4 else dt.year-1;months=[f'{fy+(i>=9)}-{(i+3)%12+1:02d}' for i in range(12)]
        w=self.tk.Toplevel(self.root);w.title('FIMS | Monthly budgets');w.geometry('1000x620');w.transient(self.root);w.grab_set();tk=self.tk;ttk=self.ttk
        ttk.Label(w,text='Monthly budget grid | INR | blank = not budgeted',style='Section.TLabel').pack(pady=12)
        f=ttk.Frame(w);f.pack(fill='both',expand=True,padx=12);can=tk.Canvas(f,highlightthickness=0);sx=ttk.Scrollbar(f,orient='horizontal',command=can.xview);sy=ttk.Scrollbar(f,command=can.yview);sx.pack(side='bottom',fill='x');sy.pack(side='right',fill='y');can.pack(side='left',fill='both',expand=True);can.configure(xscrollcommand=sx.set,yscrollcommand=sy.set);g=ttk.Frame(can);can.create_window(0,0,anchor='nw',window=g);g.bind('<Configure>',lambda e:can.configure(scrollregion=can.bbox('all')));vs={}
        for j,m in enumerate(months,1):ttk.Label(g,text=m).grid(row=0,column=j,padx=4,pady=5)
        for i,n in enumerate(MONTHLY_BASE,1):
            ttk.Label(g,text=n).grid(row=i,column=0,sticky='w',padx=6,pady=4)
            for j,m in enumerate(months,1):
                v=tk.StringVar(value=data.get(m,{}).get(n,''));vs[m,n]=v;ttk.Entry(g,textvariable=v,width=13).grid(row=i,column=j,padx=3,pady=3)
        def save():
            try:
                result={m:{} for m in months}
                for (m,n),v in vs.items():
                    if v.get().strip():result[m][n]=amount(money(v.get()))
                with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',(monthly_budget_key(db,sid),json.dumps(result)));self.v.log('monthly_budget_saved',sid)
                w.destroy();self.safe(self.refresh)
            except Exception as e:self.msg.showerror('Budget',str(e),parent=self.root)
        ttk.Button(w,text='Save monthly budgets & derive profit',style='Blue.TButton',command=save).pack(pady=12)
    def save_head_data(self,sid,kind,value,w):
        """Single background writer. Keep editor alive on failure; refresh only after commit."""
        if self._loading or self.busy:return
        # Serialise and validate before starting the worker.
        payload=json.dumps(value,ensure_ascii=False,allow_nan=False);k=head_key(self.v.db,sid,kind)
        self._loading=True;self.status.set('Saving '+kind+' securely...');w.protocol('WM_DELETE_WINDOW',lambda:None)
        widgets=[]
        def disable(parent):
            for ch in parent.winfo_children():
                try:
                    if isinstance(ch,(self.ttk.Button,self.ttk.Entry,self.ttk.Combobox)):
                        widgets.append((ch,ch.cget('state')));ch.configure(state='disabled')
                except self.tk.TclError:pass
                disable(ch)
        disable(w);notice=self.ttk.Label(w,text='Saving securely. Your original Tally figures remain unchanged.');notice.pack(pady=4);progress=self.ttk.Progressbar(w,mode='indeterminate');progress.pack(fill='x',padx=18,pady=(0,8));progress.start(15);q=queue.Queue()
        def worker():
            try:
                with self.v.transaction() as db:
                    db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',(k,payload));self.v.log('head_'+kind+'_saved',sid)
                q.put(None)
            except Exception as e:diagnostic('Head '+kind+' save',e,self.home);q.put(e.with_traceback(None))
        def done():
            try:err=q.get_nowait()
            except queue.Empty:self.root.after(100,done);return
            self._loading=False;self.idle=time.monotonic();progress.stop();progress.destroy();notice.destroy()
            if err is not None:
                for ch,state in widgets:
                    if ch.winfo_exists():ch.configure(state=state)
                w.protocol('WM_DELETE_WINDOW',w.destroy);self.status.set('Save failed; previous budget preserved.');self.msg.showerror('FIMS',str(err),parent=w);return
            w.destroy();self.status.set('Saved successfully; recalculating MIS');self.safe(self.refresh)
        launch_worker(worker,'Budget save');self.root.after(100,done)

    def head_layout_dialog(self):
        from tkinter import simpledialog
        sid=self.m['snapshot'];layout=head_get(self.v.db,sid,'layout');layout.setdefault('merges',{});layout.setdefault('custom',{});tk=self.tk;ttk=self.ttk
        heads={r[0]:r for r in self.m['tables'].get('Head budget inputs',{}).get('rows',[])};w=tk.Toplevel(self.root);w.title('FIMS | Income and expense head layout');w.geometry('900x650');w.transient(self.root);w.grab_set()
        ttk.Label(w,text='Configure P&L reporting heads',style='Section.TLabel').pack(anchor='w',padx=16,pady=10)
        ttk.Label(w,text='Select two or more heads in the same original Tally category. Merging changes display only; budgets stay attached to original heads.',wraplength=850).pack(anchor='w',padx=16)
        f=ttk.Frame(w);f.pack(fill='both',expand=True,padx=16,pady=8);tree=ttk.Treeview(f,columns=('name','category','members'),show='headings',selectmode='extended');sb=ttk.Scrollbar(f,command=tree.yview);sb.pack(side='right',fill='y');tree.configure(yscrollcommand=sb.set);tree.pack(fill='both',expand=True)
        for c,t,wd in [('name','Reporting head',260),('category','Original Tally category',160),('members','Underlying heads',360)]:tree.heading(c,text=t);tree.column(c,width=wd)
        def redraw():
            tree.delete(*tree.get_children());used=set()
            for k,v in layout['merges'].items():
                ids=[i for i in v['members'] if i in heads];used.update(ids)
                if ids:tree.insert('','end',iid=k,values=(v['name'],heads[ids[0]][2],', '.join(heads[i][1] for i in ids)))
            for k,r in heads.items():
                if k not in used and r[2]!='Inventory':tree.insert('','end',iid=k,values=(r[1],r[2],r[3]))
        def merge():
            ids=[];sel=tree.selection()
            if len(sel)<2:self.msg.showwarning('Merge','Select at least two reporting heads.',parent=w);return
            for k in sel:ids.extend(layout['merges'].get(k,{}).get('members',[k]))
            ids=list(dict.fromkeys(i for i in ids if i in heads))
            if len(ids)<2 or len({heads[i][2] for i in ids})!=1:self.msg.showwarning('Merge','Choose heads within one original Tally category to preserve gross and net profit.',parent=w);return
            n=simpledialog.askstring('Merge','Name for combined reporting head:',parent=w)
            if not n or not n.strip():return
            for k in sel:layout['merges'].pop(k,None)
            layout['merges']['merge:'+uuid.uuid4().hex]={'name':n.strip(),'members':ids};redraw()
        def split():
            for k in tree.selection():layout['merges'].pop(k,None)
            redraw()
        def add():
            n=simpledialog.askstring('New head','New budget-only income or expense head:',parent=w)
            if not n or not n.strip():return
            if any(mis_norm(r[1])==mis_norm(n) for r in heads.values()):self.msg.showwarning('New head','A head with that name already exists.',parent=w);return
            d=tk.Toplevel(w);d.title('Choose head category');d.transient(w);d.grab_set();v=tk.StringVar(value='Operating expenses');ttk.Combobox(d,textvariable=v,values=HEAD_ORDER,state='readonly').pack(padx=20,pady=15)
            def confirm():
                k='custom:'+uuid.uuid4().hex;layout['custom'][k]={'name':n.strip(),'category':v.get()};heads[k]=[k,n.strip(),v.get(),'FIMS budget only',None,'Budget only'];d.destroy();w.grab_set();redraw()
            ttk.Button(d,text='Add budget-only head',command=confirm).pack(pady=10);d.protocol('WM_DELETE_WINDOW',lambda:(d.destroy(),w.grab_set()))
        bar=ttk.Frame(w);bar.pack(fill='x',padx=16,pady=8)
        for n,fn in [('Merge selected',merge),('Demerge selected',split),('Add head',add),('Save layout',lambda:self.save_head_data(sid,'layout',layout,w)),('Cancel',w.destroy)]:ttk.Button(bar,text=n,command=fn).pack(side='left',padx=3)
        redraw()

    def head_budget_dialog(self,monthly_mode=False):
        sid=self.m['snapshot'];kind='monthly' if monthly_mode else 'budget';old=head_get(self.v.db,sid,kind);tk=self.tk;ttk=self.ttk;heads=self.m['tables'].get('Head budget inputs',{}).get('rows',[]);dt=datetime.date.fromisoformat(self.m['period'][:10]);fy=dt.year if dt.month>=4 else dt.year-1;months=[f'{fy+(i>=9)}-{(i+3)%12+1:02d}' for i in range(12)]
        w=tk.Toplevel(self.root);w.title('FIMS | '+('Monthly' if monthly_mode else 'Period')+' head budgets');w.geometry('1120x660');w.transient(self.root);w.grab_set()
        ttk.Label(w,text='Private budget inputs by underlying Tally ledger',style='Section.TLabel').pack(anchor='w',padx=16,pady=8)
        ttk.Label(w,text='Actuals are read-only. Enter INR, including explicit zero; blank = not planned. Merged report budgets sum their original head entries. New heads are budget-only.',wraplength=1060).pack(anchor='w',padx=16)
        f=ttk.Frame(w);f.pack(fill='both',expand=True,padx=12,pady=8);can=tk.Canvas(f,highlightthickness=0);sx=ttk.Scrollbar(f,orient='horizontal',command=can.xview);sy=ttk.Scrollbar(f,command=can.yview);sx.pack(side='bottom',fill='x');sy.pack(side='right',fill='y');can.pack(side='left',fill='both',expand=True);can.configure(xscrollcommand=sx.set,yscrollcommand=sy.set);g=ttk.Frame(can);can.create_window(0,0,anchor='nw',window=g);g.bind('<Configure>',lambda e:can.configure(scrollregion=can.bbox('all')));vs={}
        cols=['Original head','Category','Actual for selected period']+(months if monthly_mode else ['Budget'])
        for j,n in enumerate(cols):ttk.Label(g,text=n).grid(row=0,column=j,padx=5,pady=5,sticky='w')
        for i,r in enumerate(sorted(heads,key=lambda r:(r[2],r[1].casefold())),1):
            k,n,c,_,a,typ=r;ttk.Label(g,text=n).grid(row=i,column=0,sticky='w',padx=5);ttk.Label(g,text=c).grid(row=i,column=1,sticky='w',padx=5);ttk.Label(g,text=mis_indian(mis_num(a))).grid(row=i,column=2,sticky='e',padx=8)
            for j,mo in enumerate(months if monthly_mode else ['period'],3):
                val=old.get(mo,{}).get(k,'') if monthly_mode else old.get(k,'');v=tk.StringVar(value=val if val is not None else '');vs[mo,k]=v;ttk.Entry(g,textvariable=v,width=15).grid(row=i,column=j,padx=3,pady=2)
        def save():
            try:
                # Preserve budgets for heads absent in the current snapshot.
                result=json.loads(json.dumps(old));
                for (mo,k),v in vs.items():
                    target=result.setdefault(mo,{}) if monthly_mode else result
                    text=v.get().strip()
                    if not text:target.pop(k,None);continue
                    parsed=money(text.replace('₹','').replace('−','-').strip())
                    if parsed is None or abs(parsed)>D('1e20'):raise ValueError('Enter a finite INR amount within the supported range for '+k)
                    target[k]=amount(parsed.quantize(D('.01')))
                self.save_head_data(sid,kind,result,w)
            except Exception as e:self.msg.showerror('Budget entry',str(e),parent=w)
        b=ttk.Frame(w);b.pack(fill='x',padx=16,pady=10);ttk.Button(b,text='Save budgets & recalculate',style='Blue.TButton',command=save).pack(side='right',padx=5);ttk.Button(b,text='Cancel',command=w.destroy).pack(side='right');ttk.Button(b,text='Switch to '+('period' if monthly_mode else 'monthly')+' budgets',command=lambda:(w.destroy(),self.head_budget_dialog(not monthly_mode))).pack(side='left')
        ttk.Button(b,text='Legacy summary budgets',command=lambda:(w.destroy(),self.monthly_budget_dialog() if monthly_mode else self.budget_dialog())).pack(side='left',padx=5)

    def choose_export_formats(self,formats):
        w=self.tk.Toplevel(self.root);w.title('FIMS | Export formats');w.transient(self.root);w.grab_set();w.geometry('420x350');selected=[];vs={}
        self.ttk.Label(w,text='Select report formats',style='Section.TLabel').pack(anchor='w',padx=20,pady=12)
        for label,ext in formats:
            v=self.tk.BooleanVar(value=True);vs[ext]=v;self.ttk.Checkbutton(w,text=label+' ('+ext+')',variable=v).pack(anchor='w',padx=24,pady=5)
        def go():
            selected.extend(ext for ext,v in vs.items() if v.get());w.destroy()
        self.ttk.Button(w,text='Export selected formats',style='Blue.TButton',command=go).pack(pady=12);self.ttk.Button(w,text='Cancel',command=w.destroy).pack();self.root.wait_window(w);return selected
    def export_report(self,only_pdf=False):
        if not self.m:raise ValueError('Select a saved snapshot first')
        if not self.msg.askyesno('Confidential report','Reports are unencrypted once exported. Save to authorised local storage only. Provisional figures and limitations will be included. Continue?'):return
        m=dict(self.m);m['version']=uuid.uuid4().hex;m['generated']=now();m['client_scope']='summary'
        if not only_pdf:
            ans=self.msg.askyesnocancel('Client report scope','Yes: concise client MIS (ratios, highlights and available charts).\nNo: ratios-only report.\nCancel: return.')
            if ans is None:return
            if not ans:m['client_scope']='ratios'
        m=client_report(m)
        if not m['tables']:raise ValueError('No client report data is available.')
        formats=[('Interactive HTML','.html'),('Excel','.xlsx'),('PDF','.pdf'),('Word','.docx'),('PowerPoint','.pptx')]
        chosen=['.pdf'] if only_pdf else self.choose_export_formats(formats)
        if not chosen:return
        if len(chosen)>1:
            folder=self.fd.askdirectory(title='Choose destination for all selected report formats')
            if not folder:return
            paths=[Path(folder)/('FIMS-MIS-'+m['version'][:8]+ext) for ext in chosen]
        else:
            ext=chosen[0];label=next(n for n,x in formats if x==ext);p=self.fd.asksaveasfilename(initialfile='FIMS-MIS'+ext,defaultextension=ext,filetypes=[(label,'*'+ext)])
            if not p:return
            target=Path(p);paths=[target if target.suffix.lower()==ext else target.with_suffix(ext)]
            if paths[0].exists() and paths[0]!=target and not self.msg.askyesno('Replace report',str(paths[0])+' exists. Replace?'):return
        self._loading=True;w=self.tk.Toplevel(self.root);w.title('FIMS | Export');w.geometry('520x145');w.transient(self.root);w.protocol('WM_DELETE_WINDOW',lambda:None)
        self.ttk.Label(w,text='Generating management report',style='Section.TLabel').pack(pady=(18,5));self.ttk.Label(w,text='Creating the report and saving its version securely.').pack();bar=self.ttk.Progressbar(w,mode='indeterminate');bar.pack(fill='x',padx=25,pady=12);bar.start(12);w.grab_set();result=queue.Queue()
        def work():
            t=time.perf_counter();saved=False;warning=None
            try:
                failures=[];written=[]
                for target in paths:
                    try:
                        if target.suffix.lower()=='.html':atomic(target,mis_html(m))
                        else:export(m,target)
                        written.append(target.name)
                    except Exception as err:diagnostic('Export '+target.suffix,err,self.home);failures.append(target.suffix+': '+type(err).__name__)
                saved=bool(written)
                if not saved:raise ValueError('No selected format could be exported: '+', '.join(failures))
                if failures:warning='Some formats failed: '+', '.join(failures)
                with self.v.transaction() as db:db.execute('INSERT INTO reports VALUES(?,?,?,?)',(m['version'],m['snapshot'],m['generated'],json.dumps(m)));self.v.log('plaintext_MIS_export',m['version'])
                try:self.v.backup(self.home/'backups')
                except Exception as e:warning=(warning+'; ' if warning else '')+'Report saved, but backup failed: '+type(e).__name__;diagnostic('Export backup',e,self.home)
                result.put((True,('Saved: '+', '.join(written)) + ('\n'+warning if warning else '')))
            except Exception as e:diagnostic('MIS export',e,self.home);result.put((False,('File was written, but report history may not have been saved. ' if saved else 'Export failed. ')+type(e).__name__))
            finally:perf_log(self.home,'Report export and backup',t)
        def finish():
            try:ok,warning=result.get_nowait()
            except queue.Empty:self.root.after(100,finish);return
            bar.stop();w.destroy();self._loading=False;self.idle=time.monotonic();self.status.set('Provisional report export completed; check format results' if ok else 'Report export incomplete; see local diagnostics')
            if warning:self.msg.showwarning('FIMS export',warning,parent=self.root)
            if ok and len(paths)==1 and paths[0].exists() and os.name=='nt':
                try:os.startfile(str(paths[0]))
                except OSError:pass
        launch_worker(work,'Office export');self.root.after(100,finish)
    def preview(self):
        if not self.m:raise ValueError('Select a saved snapshot first')
        m=client_report(self.m);txt='\n\n'.join(n+'\n'+'\n'.join(lines) for n,lines in report_sections(m));w=self.text_window('Management MIS preview',txt);self.ttk.Button(w,text='Save / open PDF to print',command=lambda:self.safe(lambda:self.export_report(True))).pack(pady=8)

def mis_indian(v):
    if v is None:return '—'
    s=f'{abs(v):.2f}';a,b=s.split('.');last=a[-3:];left=a[:-3];parts=[]
    while left:parts.insert(0,left[-2:]);left=left[:-2]
    return ('−' if v<0 else '')+','.join(parts+[last])+'.'+b

def mis_compact(v):
    if v is None:return 'Not available'
    if abs(v)>=D(10000000):return f'₹ {v/D(10000000):,.2f} Cr'
    if abs(v)>=D(100000):return f'₹ {v/D(100000):,.2f} L'
    return '₹ '+mis_indian(v)

def mis_html(m):
    m=dict(m);m['tables']=dict(sorted(m['tables'].items(),key=lambda kv:kv[0]!='Executive summary'))
    def fmt(v,h):
        n=mis_num(v)
        if n is not None and (h in ('Value','Amount / value','Input A','Input B','Actual','Budget','Variance','Variance %','Share %','Sales change %','Net sales','Purchases','Expenses','Net ledger amount','Debit (positive)','Credit (positive)','Closing signed','Reported value','Value share %','Opening receivable','Closing receivable','Opening payable','Closing payable','Opening advance','Closing advance','Net debit movement','Net credit movement','Opening debit','Closing debit','Opening credit','Closing credit','Net movement Dr','Net movement Cr','Net movement Dr','Net movement Cr','Period income / expense')):return mis_indian(n)
        return '—' if v is None else str(v)
    # No network calls, external scripts or untrusted markup. Export explicitly unencrypted.
    e=lambda x:html.escape('—' if x is None else str(x),quote=True);sections=[];nav=[]
    for i,(n,t) in enumerate(m['tables'].items()):
        nav.append(f'<button data-id="p{i}">{e(n)}</button>');headers=''.join(f'<th tabindex="0">{e(h)}</th>' for h in t['headers']);rows=''.join(('<tr class="flag">' if n in ('Reporting flags','Accounting exceptions','Reliability and gaps') or any(str(x).startswith('FLAG:') for x in r) else '<tr>')+''.join(f'<td>{e(fmt(v,h))}</td>' for v,h in zip(r,t['headers']))+'</tr>' for r in t['rows']);sections.append(f'<section id="p{i}"'+('' if i==0 else ' hidden')+f'><h2>{e(n)}</h2><input placeholder="Filter this report" aria-label="Filter report"><div class="scroll"><table><thead><tr>{headers}</tr></thead><tbody>{rows}</tbody></table></div></section>')
    page_ids={n:'p'+str(i) for i,n in enumerate(m['tables'])}
    def card_target(label):
        return page_ids.get({'Receivables':'Receivables','Payables':'Payables','Advances from customers':'Advances from customers','Advances to suppliers':'Advances to suppliers','Closing inventory':'Inventory summary','Cash and bank':'Balance sheet','Borrowings':'Balance sheet','Net working capital':'Working capital','Total assets':'Balance sheet','Total liabilities excluding capital':'Balance sheet','Partners capital and retained earnings':'Balance sheet'}.get(label,'Profit and loss'),page_ids.get('Executive summary','p0'))
    cards=''.join(f'<button class="kpi" data-jump="{e(card_target(r[0]))}"><small>{e(r[0])}</small><strong>{e(mis_compact(mis_num(r[1])))}</strong></button>' for r in sorted(m['tables'].get('Executive summary',{}).get('rows',[]),key=lambda r:r[1] is None) if r[0]!='Review issues');chart=''
    vals=[(r[0],mis_num(r[1]),mis_num(r[2])) for r in m['tables'].get('Monthly trends',{}).get('rows',[]) if r[1] is not None and r[2] is not None][-24:]
    if vals:
        mx=max([abs(v) for _,a,b in vals for v in (a,b)]+[D(1)]);step=900/len(vals);parts=['<svg role="img" aria-label="Monthly mapped sales and purchases" viewBox="0 0 960 220" style="width:100%;max-height:240px;background:white"><text x="15" y="19" fill="#0f2440">Monthly mapped sales and purchases (INR)</text><line x1="35" x2="940" y1="110" y2="110" stroke="#cbd5e1"/>']
        for i,(month,a,b) in enumerate(vals):
            x=35+i*step
            for j,v in enumerate((a,b)):
                y=110-float(v/mx)*80;parts.append(f'<rect x="{x+j*step*.32:.2f}" y="{min(y,110):.2f}" width="{step*.29:.2f}" height="{abs(y-110):.2f}" fill="{("#2563eb","#93c5fd")[j]}"><title>{e(month)} {("Sales","Purchases")[j]}: {e(mis_indian(v))}</title></rect>')
            if step>=35:parts.append(f'<text x="{x+step*.25:.2f}" y="205" font-size="11" text-anchor="middle">{e(month)}</text>')
        parts.append('<text x="700" y="19" fill="#2563eb">Sales</text><text x="780" y="19" fill="#475569">Purchases (light blue)</text></svg>');chart=''.join(parts)
    head='''<!doctype html><html lang="en"><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"><title>FIMS Management MIS</title><style> *{box-sizing:border-box}body{margin:0;background:#f1f5f9;color:#1e293b;font:15px 'Segoe UI',sans-serif}header{background:#0f2440;color:white;padding:24px 32px}header h1{margin:0 0 6px}main{padding:24px;max-width:1600px;margin:auto}.notice{background:#fff7ed;color:#92400e;padding:13px;border-left:4px solid #d97706;margin-bottom:18px}.cards{display:grid;grid-template-columns:repeat(auto-fit,minmax(185px,1fr));gap:12px;margin:16px 0}.kpi{background:white;border:1px solid #dbeafe;padding:16px;border-radius:8px}.kpi small{display:block;color:#64748b}.kpi strong{font-size:22px;display:block;margin-top:9px;color:#0f2440}nav{display:flex;gap:5px;flex-direction:column;float:left;width:220px;max-height:72vh;overflow:auto;margin:18px 16px 18px 0}section{margin-left:236px;min-height:300px} @media(max-width:760px){nav{float:none;width:100%;max-height:180px}section{margin-left:0}} @media print{section{margin-left:0}}button{border:1px solid #cbd5e1;background:white;color:#1d4ed8;padding:9px 13px;cursor:pointer;border-radius:5px}button.active{background:#2563eb;color:white}section{background:white;padding:20px;border-radius:8px}input{padding:10px;border:1px solid #cbd5e1;border-radius:5px;margin:0 0 12px;min-width:230px}.scroll{overflow:auto;max-height:65vh}table{border-collapse:collapse;width:100%;font-size:14px}th{position:sticky;top:0;background:#0f2440;color:white;cursor:pointer;text-align:left}td,th{padding:10px;border-bottom:1px solid #e2e8f0}tr:nth-child(even){background:#f8fafc}tr.flag{background:#fff1d6;color:#92400e}footer{clear:both;padding:18px;color:#64748b}@media print{nav,input,button{display:none}section[hidden]{display:block!important}section{break-before:page}.scroll{max-height:none;overflow:visible}th{position:static}header{color:black;background:white}}</style>'''
    script='''<script>const pages=[...document.querySelectorAll('section')],buttons=[...document.querySelectorAll('nav button')];buttons.forEach(b=>b.onclick=()=>{pages.forEach(p=>p.hidden=p.id!==b.dataset.id);buttons.forEach(x=>x.classList.toggle('active',x===b));});if(buttons.length)buttons[0].classList.add('active');document.querySelectorAll('[data-jump]').forEach(b=>b.onclick=()=>buttons.find(x=>x.dataset.id===b.dataset.jump)?.click());pages.forEach(p=>{let body=p.querySelector('tbody');p.querySelector('input').oninput=ev=>{let q=ev.target.value.toLowerCase();[...body.rows].forEach(r=>r.hidden=!r.textContent.toLowerCase().includes(q));};p.querySelectorAll('th').forEach((h,i)=>{let asc=true;function sort(){let rows=[...body.rows];rows.sort((a,b)=>{let x=a.cells[i].textContent,y=b.cells[i].textContent;let nx=Number(x.replace(/,/g,'').replace('−','-')),ny=Number(y.replace(/,/g,'').replace('−','-'));return (x.trim()&&y.trim()&&Number.isFinite(nx)&&Number.isFinite(ny)?nx-ny:x.localeCompare(y,undefined,{numeric:true}))*(asc?1:-1);});rows.forEach(r=>body.append(r));asc=!asc;}h.onclick=sort;h.onkeydown=e=>{if(e.key==='Enter')sort();};});});</script>'''
    return (head+'<header><h1>FIMS | Management MIS</h1>'+e(m['company'])+' · '+e(m['period'])+' · INR</header><main><div class="notice">'+e(m['status'])+'<br>Extracted '+e(m['extracted'])+' | Version '+e(m['version'])+'</div><div class="cards">'+cards+'</div>'+chart+'<nav>'+''.join(nav)+'</nav>'+''.join(sections)+'</main><footer>Confidential · CA firm use only · Generated '+e(m['generated'])+'</footer>'+script+'</html>').encode('utf-8')


def diagnostic(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.

def mis_recovery_model(db,sid):
    s=db.execute('SELECT * FROM snapshots WHERE id=?',(sid,)).fetchone()
    if not s:raise ValueError('Snapshot missing')
    t={}
    def add(n,h,rows):t[n]={'headers':h,'rows':[list(r) for r in rows]}
    add('Executive summary',['Measure','Amount / value','Basis / limitation'],[['MIS calculation',None,'FLAG: calculation failed; no reconstructed financial totals available']]);add('Monthly trends',['Month','Net sales','Purchases'],[])
    add('Reporting flags',['Flag','Impact / limitation','Affected reports','Reporting decision'],[['Calculation failure','Financial calculations unavailable; stored evidence remains intact','All financial reports','OPEN — recovery report only']]);add('Reliability and gaps',['Area','Status','Required action'],[['MIS engine','Unavailable','See local startup diagnostics; no amounts fabricated']]);add('Accounting exceptions',['Issue ID','Category','Observation','Source reference','Status','Owner','Remarks'],db.execute('SELECT id,category,detail,ref,status,owner,remarks FROM issues WHERE snapshot=?',(sid,)));add('Ledger balances',['Ledger','Group','Opening (signed)','Closing (signed)'],db.execute('SELECT name,parent,opening,closing FROM ledgers WHERE snapshot=?',(sid,)));add('Vouchers',['ID','Date','Type','Number','Party','Cancelled','Optional'],db.execute('SELECT uid,date,type,number,party,cancelled,optional FROM vouchers WHERE snapshot=?',(sid,)));add('Raw Tally reports',['Report','Bytes'],db.execute('SELECT kind,length(payload) FROM raw WHERE snapshot=?',(sid,)))
    add('Ratios',['Category','Ratio','Value','Unit','Formula','Input A','Input B','Interpretation / status'],[])
    return {'snapshot':sid,'company':s['company'],'period':s['start']+' to '+s['end'],'extracted':s['created'],'generated':now(),'version':uuid.uuid4().hex,'status':'RECOVERY REPORT ONLY | WARNING: MIS calculation failed; no financial conclusions','source':s['source'],'tables':t}

_ACTIVE_WORKERS=[]
_RUNTIME_HOME=None
_CRASH_STREAM=None

def runtime_event(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.

def init_runtime(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.

def reap_workers():
    for item in list(_ACTIVE_WORKERS):
        if not item[0].is_alive():
            item[0].join();_ACTIVE_WORKERS.remove(item)

def launch_worker(target,stage):
    # Retain the closure on the UI thread until worker termination so that
    # references to Tk dialogs are not last-released by the background thread.
    reap_workers()
    def guarded():
        runtime_event(stage+' started')
        try:target()
        finally:runtime_event(stage+' ended')
    thread=threading.Thread(target=guarded,daemon=True,name='FIMS-'+stage)
    _ACTIVE_WORKERS.append((thread,target));thread.start();return thread

def run():
    return run_qt()

def main():
    try:return run()
    except Exception as e:
        diagnostic('Startup',e,Path(os.environ.get('LOCALAPPDATA',str(Path.home())))/'FIMS-SingleFile')
        if os.name=='nt':
            try:ctypes.windll.user32.MessageBoxW(None,'FIMS could not start:\n'+str(e)+'\nA standard CPython installation with Tcl/Tk and SQLite is required. No packages were downloaded.','FIMS startup error',0x10)
            except Exception:pass
        print('FIMS could not start:',e,file=sys.stderr);return 1

# v0.3.7: separate confidential workings from client-facing presentation.
WORKING_PAGES={'Executive summary','Profit and loss','Balance sheet','Ratios','Working capital','Profit bridge','Profit reconciliation','P&L by Tally head','Income and expenses','Trial balance','Ledger reconciliation','Ledger balances','Receivables','Payables','Advances from customers','Advances to suppliers','Inventory summary','Inventory','Monthly trends','Cash flow','Budget and variance','Head budget and variance'}
CLIENT_PAGES={'Executive summary','Profit and loss','P&L by Tally head','Balance sheet','Ratios','Working capital','Monthly trends','Sales','Purchases','Receivables','Payables','Advances from customers','Advances to suppliers','Inventory summary','Inventory','Cash flow','Cash reconciliation','Profit bridge','Budget and variance','Monthly budget and variance','Quarterly budget and variance','Annual budget','Head budget and variance','Monthly head budgets','Quarterly head budgets','Annual head budgets','Decision support','Damage and scrap','GST analysis','Management observations','Reporting flags','Period comparison'}

def client_report(model):
    """Allowlist client schedules. No calculation inputs, native XML, voucher IDs,
    internal mappings, source ledger lists, issue references or review remarks."""
    m={k:v for k,v in model.items() if k not in ('tables','mis_inputs','flag_fingerprint')};out={}
    for name,t in model['tables'].items():
        if name not in CLIENT_PAGES:continue
        h=t['headers']; rows=t['rows']
        if name=='Ratios':
            out[name]={'headers':['Category','Ratio','Value','Unit','Status'],'rows':[[r[0],r[1],r[2],r[3],('Not available' if r[2] is None else 'Provisional / estimate' if any(x in str(r[7]).lower() for x in ('proxy','estimate','flag','provisional','scenario','calculated')) else 'Available') ] for r in rows]};continue
        if name=='Reporting flags':
            # Do not export IDs, raw error text, calculations or voucher references.
            out[name]={'headers':['Area','Affected reports','Status'],'rows':[[r[0],r[2],r[3]] for r in rows]};continue
        if name=='Management observations':
            out[name]={'headers':['Area','Observation'],'rows':[[r[0],r[1]] for r in rows if r[0]!='Reconciliation']};continue
        keep=[i for i,k in enumerate(h) if k not in ('Original ledger heads','Tally group','Formula','Input A','Input B','Source reference','Voucher ID','ID','Drill-down','Mapping basis')]
        new=[]
        for r in rows:
            if name=='Profit and loss' and r[0] in ('Native group component profit','Reconstruction less book profit','Tally indirect expenses (before reclassification)','Management cost of goods sold'):continue
            vals=[r[i] for i in keep]
            if name=='P&L by Tally head' and len(r)>1 and ('group less available' in str(r[1]).lower()):continue
            for j,i in enumerate(keep):
                if h[i] in ('Basis','Basis / limitation','Interpretation / status'):
                    raw=str(vals[j]);low=raw.lower()
                    # Retain qualifications, not derivation formulas or internal source evidence.
                    vals[j]='Not available / incomplete data' if 'unavailable' in low or 'not available' in low else 'Budget only' if 'budget only' in low else 'Native Tally subtotal — not additive' if 'not additive' in low else 'Calculated from Tally data; provisional' if 'calculated from tally' in low or 'calculated from native' in low else 'Reported by Tally' if 'explicit net profit' in low else 'Provisional; review reporting flags' if 'flag' in low or 'partial' in low or 'provisional' in low or 'review' in low else 'See reporting flags for limitations'
                if vals[j]=='Book profit (Tally reported)':vals[j]='Book profit (Tally basis)'
            new.append(vals)
        out[name]={'headers':[h[i] for i in keep],'rows':new}
    m['tables']=out;return m

# Exact calculation inputs are preserved in the internal ratio table.  Native
# statement/ledger balances are not falsely represented as sums of vouchers.
_RATIO_DEPS={
 'Gross profit margin':['Sales','Direct income','Purchases','Direct costs','Inventory'],
 'EBITDA margin':MIS_PL+['Inventory'],'Operating profit margin':MIS_PL+['Inventory'],'Net profit margin (reconstructed)':MIS_PL+['Inventory'],'Book profit margin':MIS_PL+['Inventory'],
 'Operating expense ratio':['Operating expenses','Sales'],'Purchases / sales':['Purchases','Sales'],'Direct expense ratio':['Direct costs','Sales'],'Finance cost ratio':['Finance costs','Sales'],'Total direct and operating expense ratio':['Direct costs','Operating expenses','Sales'],
 'Current ratio':MIS_AS+MIS_LI,'Quick ratio':['Receivables','Cash and bank']+MIS_LI,'Cash ratio':['Cash and bank']+MIS_LI,'Net working capital':MIS_AS+MIS_LI,
 'Inventory turnover':['Inventory','Purchases','Direct costs'],'Inventory holding days':['Inventory','Purchases','Direct costs'],
 'Debtor turnover':['Sales','Receivables'],'DSO':['Sales','Receivables'],'Creditor turnover':['Purchases','Payables'],'DPO':['Purchases','Payables'],
 'Operating cycle':['Inventory','Purchases','Direct costs','Sales','Receivables'],'Cash conversion cycle':['Inventory','Purchases','Direct costs','Sales','Receivables','Payables'],
 'Asset turnover':['Sales']+MIS_AS,'Debt equity':['Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Cash and bank','Partners capital','Retained earnings']+MIS_PL,'Interest coverage':MIS_PL+['Inventory'],'Debt to assets':MIS_AS+['Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Cash and bank'],
 'ROCE':MIS_PL+MIS_AS+MIS_LI,'ROA':MIS_PL+MIS_AS,'Return on partners capital':MIS_PL+['Partners capital','Retained earnings'],'Debt service coverage':['Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Cash and bank'],'Contribution margin':['Sales'],'Available-component profit margin':MIS_PL+['Inventory'],
 'DSO (total sales proxy)':['Sales','Receivables'],'DPO (total purchases proxy)':['Purchases','Payables'],'Debtor turnover (total sales proxy)':['Sales','Receivables'],'Creditor turnover (total purchases proxy)':['Purchases','Payables']}
_METRIC_DEPS={'Net sales':['Sales'],'Purchases':['Purchases'],'Direct costs':['Direct costs'],'Direct income':['Direct income'],'Other income':['Other income'],'Operating expenses':['Operating expenses'],'Depreciation':['Depreciation'],'Finance costs':['Finance costs'],'Tax expense':['Tax expense'],'Receivables':['Receivables'],'Payables':['Payables'],'Advances from customers':['Receivables','Other current liabilities'],'Customer advances':['Receivables','Other current liabilities'],'Advances to suppliers':['Payables','Other current assets'],'Supplier advances':['Payables','Other current assets'],'Cash and bank':['Cash and bank'],'Closing inventory':['Inventory'],'Opening inventory':['Inventory'],'Inventory':['Inventory'],'Cost of goods sold':['Purchases','Direct costs','Inventory'],'Stock movement (opening less closing)':['Inventory'],'Fixed assets':['Fixed assets'],'Borrowings':['Current borrowings','Noncurrent borrowings','Borrowings (review maturity)','Cash and bank'],'Current assets':MIS_AS+['Payables','GST and statutory (mixed)'],'Current liabilities':MIS_LI+['Receivables','Cash and bank'],'Total assets':MIS_AS+['Payables','GST and statutory (mixed)'],'Total liabilities excluding capital':MIS_LI+['Receivables','Cash and bank'],'Partners capital and retained earnings':['Partners capital','Retained earnings'],'Net working capital':MIS_AS+MIS_LI}
_METRIC_FORMULAS={'Net sales':'Net credit less debit movements of sales accounts; native P&L group takes priority.','Gross profit':'Explicit native gross profit/loss when present; otherwise sales + direct income − purchases − original direct expenses − opening inventory + closing inventory.','Book profit (Tally reported)':'Explicit native net profit/loss, otherwise original Tally gross profit + indirect income − original indirect expenses. The fallback is calculated, not an explicit native subtotal.','Adjusted management profit':'Book-basis profit less incremental expenses with both approvals.','EBITDA':'Book-basis profit + separately classified finance costs + tax expense + depreciation, where available.','Operating profit incl. other income':'Book-basis profit + separately classified finance costs + tax expense; includes other income.','Reconstructed profit':'Management gross + other income − management operating expenses − depreciation − finance costs − tax.','Receivables':'Gross debit balances of customer ledgers / native Sundry Debtors debit total; customer credit balances excluded.','Payables':'Gross credit balances of supplier ledgers / native Sundry Creditors credit total; supplier debit balances excluded.','Advances from customers':'Customer credit balances plus dedicated customer advance liability ledgers, without netting.','Advances to suppliers':'Supplier debit balances plus dedicated supplier advance asset ledgers, without netting.','Customer advances':'Customer credit balances plus identified dedicated advance ledgers.','Supplier advances':'Supplier debit balances plus identified dedicated advance ledgers.','Net working capital':'Current assets − current liabilities; maturity unknowns are flagged.','Cost of goods sold':'Tally purchases + original direct expenses + opening monetary stock − closing monetary stock.','Stock movement (opening less closing)':'Opening monetary inventory − closing monetary inventory; physical quantities not used.','Closing inventory':'Native monetary stock valuation; item quantities do not determine validity.','Opening inventory':'Native period-start monetary stock valuation.','Inventory':'Native monetary stock valuation.','Cash and bank':'Gross debit balances of cash and bank ledgers; overdrafts classified separately.','Borrowings':'Current + noncurrent + maturity-unclassified borrowings + bank overdrafts.'}

def working_model(db,model,page,row):
    sid=model['snapshot'];tables=model['tables'];ratio_page=page=='Ratios';label=str(row[1] if ratio_page or page in ('P&L by Tally head','Head budget and variance','Income and expenses') else row[0]);cats=set(_RATIO_DEPS.get(label,_METRIC_DEPS.get(label,MIS_PL+['Inventory'] if 'profit' in label.lower() or 'EBIT' in label else [])));exact_names=set();month=None
    if page in ('Trial balance','Ledger balances','Ledger reconciliation','Receivables','Payables','Advances from customers','Advances to suppliers'):exact_names={mis_norm(row[0])}
    if page=='Income and expenses':exact_names={mis_norm(r[2]) for r in tables.get('Private reporting head members',{}).get('rows',[]) if r[:2]==[row[1],row[0]]} or {mis_norm(row[1])};cats={row[0]}
    if page in ('P&L by Tally head','Head budget and variance'):
        layout=head_get(db,sid,'layout');members=[]
        for v in layout.get('merges',{}).values():
            if v.get('name')==label:members.extend(x[7:] for x in v.get('members',[]) if x.startswith('ledger:'))
        members.extend(r[2] for r in tables.get('Private reporting head members',{}).get('rows',[]) if r[0]==label and r[1]==row[0]);exact_names={mis_norm(n) for n in (members or [label])};cats={row[0]} if row[0] in MIS_CATS else set(MIS_PL)
        if 'group total' in label.lower() or 'group less' in label.lower():exact_names=set()
    if page in ('Monthly trends','Cash flow'):month=str(row[0]);cats=set(MIS_PL if page=='Monthly trends' else ['Cash and bank'])
    if page=='Inventory':cats={'Inventory'};exact_names=set()
    if not cats and not exact_names:cats=set(MIS_PL+MIS_AS+MIS_LI) if label in ('Net working capital','Total assets','Total liabilities excluding capital') else set()
    maps=tables.get('Ledger mapping',{}).get('rows',[]);cat_by={mis_norm(r[0]):r[2] for r in maps};original_by={mis_norm(r[1]):r[2] for r in tables.get('Head budget inputs',{}).get('rows',[]) if r[5]=='Tally ledger'};ledger_rows=[r for r in maps if (mis_norm(r[0]) in exact_names if exact_names else r[2] in cats or original_by.get(mis_norm(r[0])) in cats)]
    selected={mis_norm(r[0]) for r in ledger_rows};source_rows=tables.get('Automatic financial sources',{}).get('rows',[])
    actual_formula=row[4] if ratio_page else _METRIC_FORMULAS.get(label,'See the selected report row and source ledger schedule; no unsupported exact derivation is asserted.')
    summary=[['Selected report',page],['Selected measure',label],['Method',actual_formula],['Period',model['period']],['Source basis','Native totals take priority over ledger reconstruction. Related vouchers are not proof of the opening balance or native statement total.'],['Voucher inclusion','Only active, in-period, balanced vouchers with complete allocations. Excluded and related records are labelled.']]
    if ratio_page:
        summary += [['Result',row[2]],['Unit',row[3]],['Input A',row[5]],['Input B',row[6]],['Status',row[7]]]
        a,b=mis_num(row[5]),mis_num(row[6]);v=None
        period_days=D((datetime.date.fromisoformat(model['period'].split(' to ')[1])-datetime.date.fromisoformat(model['period'].split(' to ')[0])).days+1)
        if label=='Net working capital' or label=='Cash conversion cycle':v=mis_sub(a,b)
        elif label=='Operating cycle':v=mis_add(a,b)
        elif label=='Contribution margin':v=mis_div(mis_sub(a,b),a,100)
        elif row[3] in ('%','x','days'):v=mis_div(a,b,100 if row[3]=='%' else period_days if row[3]=='days' else 1)
        if v is not None and row[2] is not None:summary.append(['Recomputed from displayed inputs',amount(v.quantize(D('.01')))])
        if row[3]=='days':summary.append(['Period days',str((datetime.date.fromisoformat(model['period'].split(' to ')[1])-datetime.date.fromisoformat(model['period'].split(' to ')[0])).days+1)])
    else:summary += [[str(h),v] for h,v in zip(tables[page]['headers'],row)]
    credit_mode='sales' if ratio_page and label in ('Debtor turnover','DSO') else 'purchases' if ratio_page and label in ('Creditor turnover','DPO') else None
    # Query only on demand; do not cache private working entries in client model.
    entries=[];relevant_count=0;start,end=model['period'].split(' to ')
    q='SELECT v.uid,v.date,v.type,v.number,v.party,v.cancelled,v.optional,e.ledger,e.amount FROM vouchers v LEFT JOIN entries e ON e.snapshot=v.snapshot AND e.uid=v.uid WHERE v.snapshot=? ORDER BY v.uid,e.seq'
    for uid,group in groupby(db.execute(q,(sid,)),key=lambda r:r[0]):
        vr=list(group);r0=vr[0];dt=r0[1];vs=[mis_num(r[8]) for r in vr];hit=[i for i,r in enumerate(vr) if mis_norm(r[7]) in selected]
        if not hit or (month and str(dt)[:7]!=month):continue
        usable=bool(dt and start<=dt<=end and not r0[5] and not r0[6] and all(v is not None for v in vs) and all(r[7] for r in vr) and sum(vs,D(0))==0)
        per=defaultdict(lambda:D(0))
        if usable:
            for r,v in zip(vr,vs):per[cat_by.get(mis_norm(r[7]),'Unmapped')]+=v
        credit_ok=(per['Sales']!=0 and per['Receivables']!=0 and per['Cash and bank']==0 and per['Purchases']==0) if credit_mode=='sales' else (per['Purchases']!=0 and per['Payables']!=0 and per['Cash and bank']==0 and per['Sales']==0) if credit_mode=='purchases' else False
        if usable:relevant_count+=1
        for i,r in enumerate(vr):
            matched=i in hit
            if not usable:status='Excluded from movement engine'
            elif credit_mode and credit_ok and cat_by.get(mis_norm(r[7]))==('Sales' if credit_mode=='sales' else 'Purchases'):status='Included in identified credit turnover input'
            elif month and matched:status='Included in mapped movement schedule'
            elif matched:status='Related active movement; native / opening totals may differ'
            else:status='Counterpart entry; not selected component'
            entries.append([dt,r[2],r[3],r[4],uid,r[7],r[8],cat_by.get(mis_norm(r[7]),'Unmapped'),status])
    summary.append(['Related usable vouchers',str(relevant_count)])
    sums=defaultdict(lambda:D(0))
    for r in entries:
        if mis_norm(r[5]) in selected and r[8]!='Excluded from movement engine' and mis_num(r[6]) is not None:sums[mis_norm(r[5])]+=mis_num(r[6])
    checks=[]
    for r in ledger_rows:
        n=r[0];o=mis_num(r[4]);c=mis_num(r[5]);v=sums[mis_norm(n)]
        checks.append([n,original_by.get(mis_norm(n),r[2]),amount(o),amount(v),amount(c),amount(mis_sub(mis_sub(c,o),v)), 'Period subset' if month else 'Signed ledger reconciliation; source balances may be native aggregates'])
    if not entries:summary.append(['Voucher coverage','No matching voucher entries available; source may be native aggregate, opening balances, stock summary, budget or unavailable data.'])
    # Native source lines are included as evidence, with explicit no-sum warnings.
    native=[]
    labels={mis_norm(n) for n in exact_names}|selected|{k for k,v in MIS_GROUPS.items() if v in cats}
    if set(MIS_PL)&cats:labels.update({'gross profit','gross loss','net profit','net loss','opening stock','closing stock'})
    for name in ('Native Tally P&L','Native Tally trial balance','Native Tally balance sheet','Native Tally stock summary'):
        for r in tables.get(name,{}).get('rows',[]):
            k=statement_key(r[0]);
            if k in labels or (set(MIS_PL)&cats and re.match(r'^(gross|net) (profit|loss)\b',k)) or ('Inventory' in cats and name=='Native Tally stock summary'):
                native.append([name,str(r[0]),' | '.join(display(v) for v in r[1:]),'Native report row; may be parent subtotal or child, do not sum'])
    out={'Calculation':{'headers':['Item','Value'],'rows':summary},'Related ledger balances':{'headers':tables.get('Ledger mapping',{}).get('headers',['Ledger']),'rows':ledger_rows},'Voucher evidence':{'headers':['Date','Type','Number','Party','Voucher ID','Ledger','Signed amount','Classification','Inclusion status'],'rows':entries},'Ledger movement check':{'headers':['Ledger','Original category','Opening signed','Period signed movement','Closing signed','Difference','Basis'],'rows':checks},'Native statement evidence':{'headers':['Report','Label','Reported fields','Treatment'],'rows':native},'Automatic sources':{'headers':['Field','Imported value','Source'],'rows':source_rows},'Ratio input basis':tables.get('Calculation basis (internal)',{'headers':['Input','Value','Basis'],'rows':[]})}
    return {**{k:model[k] for k in ('snapshot','company','period','extracted','source')},'status':'PRIVATE CA WORKING — not for client distribution; '+model['status'],'generated':now(),'version':uuid.uuid4().hex,'tables':out}

def open_metric_working(self,page,label):
    rows=self.m['tables'].get(page,{}).get('rows',[])
    r=next((r for r in rows if r[0]==label),None)
    if r is None:raise ValueError('This measure is unavailable in the selected snapshot')
    return open_working_dialog(self,page,r)

def open_selected_working(self):
    if not self.m or self.page not in WORKING_PAGES:raise ValueError('Select a financial measure, ratio, ledger or supported schedule first')
    return open_working_dialog(self,self.page,self.selected())

def open_working_dialog(self,page,row):
    if self._loading or self.busy:raise ValueError('Another operation is running')
    snapshot=self.m;self._loading=True;w=self.tk.Toplevel(self.root);w.title('FIMS | Confidential calculation working');w.geometry('1180x690');w.transient(self.root);w.grab_set();ttk=self.ttk;w.protocol('WM_DELETE_WINDOW',lambda:None)
    ttk.Label(w,text='Internal calculation working · CA only',style='Section.TLabel').pack(anchor='w',padx=16,pady=12)
    info=ttk.Label(w,text='Preparing source evidence…');info.pack(anchor='w',padx=16);bar=ttk.Progressbar(w,mode='indeterminate');bar.pack(fill='x',padx=16,pady=12);bar.start(12);result=queue.Queue()
    def work():
        try:result.put((working_model(self.v.db,snapshot,page,row),None))
        except Exception as exc:diagnostic('Internal working',exc,self.home);result.put((None,exc.with_traceback(None)))
    def finish():
        try:m,err=result.get_nowait()
        except queue.Empty:self.root.after(80,finish);return
        self._loading=False;bar.destroy();w.protocol('WM_DELETE_WINDOW',w.destroy);self.idle=time.monotonic()
        if err:info.configure(text=str(err));ttk.Button(w,text='Close',command=w.destroy).pack();return
        info.configure(text='Source amounts, formula, ledger balances and voucher evidence. Native totals may not equal the related voucher sum.')
        nb=ttk.Notebook(w);nb.pack(fill='both',expand=True,padx=16,pady=12)
        for title,t in m['tables'].items():
            f=ttk.Frame(nb);nb.add(f,text=title);h=t['headers'];rs=t['rows'];tree=ttk.Treeview(f,columns=list(range(len(h))),show='headings');ys=ttk.Scrollbar(f,orient='vertical',command=tree.yview);xs=ttk.Scrollbar(f,orient='horizontal',command=tree.xview);tree.configure(yscrollcommand=ys.set,xscrollcommand=xs.set);tree.grid(row=0,column=0,sticky='nsew');ys.grid(row=0,column=1,sticky='ns');xs.grid(row=1,column=0,sticky='ew');f.columnconfigure(0,weight=1);f.rowconfigure(0,weight=1)
            for j,k in enumerate(h):tree.heading(j,text=k);tree.column(j,width=650 if title=='Calculation' and j==1 else 210,minwidth=90)
            for i,r in enumerate(rs[:5000]):tree.insert('','end',iid=str(i),values=[display(v) for v in r])
            ttk.Label(f,text=f'{min(len(rs),5000):,} of {len(rs):,} rows displayed; Excel includes all rows.').grid(row=2,column=0,sticky='w')
        def save():
            if not self.msg.askyesno('Private Excel export','This workbook contains confidential internal voucher evidence and is not encrypted. Save only to authorised storage. Continue?',parent=w):return
            p=self.fd.asksaveasfilename(parent=w,initialfile='FIMS-INTERNAL-WORKING.xlsx',defaultextension='.xlsx',filetypes=[('Excel workbook','*.xlsx')])
            if not p:return
            try:atomic(Path(p).with_suffix('.xlsx'),xlsx_bytes(m));self.msg.showinfo('Internal working','Excel working exported successfully.',parent=w)
            except Exception as e:self.msg.showerror('Internal export',str(e),parent=w)
        ttk.Button(w,text='Export full internal working to Excel',style='Blue.TButton',command=save).pack(side='right',padx=16,pady=10);ttk.Button(w,text='Close',command=w.destroy).pack(side='right')
    launch_worker(work,'Internal working');self.root.after(80,finish)
MISDesktop.open_metric_working=open_metric_working
MISDesktop.open_selected_working=open_selected_working

# Client visualisations: self-contained SVG for interactive HTML and portable
# raster graphics for printed / Office reports. No external assets or libraries.
import math
CHART_PALETTE=('#2563EB','#0F766E','#D97706','#7C3AED','#64748B','#0891B2','#B45309','#475569')

def chart_specs(m):
    t=m['tables'];spec=[]
    def values(name):return {r[0]:mis_num(r[1]) for r in t.get(name,{}).get('rows',[]) if len(r)>1}
    trend=t.get('Monthly trends',{}).get('rows',[])[-24:]
    if any(mis_num(r[1]) is not None for r in trend):
        spec.append({'title':'Monthly performance trend','type':'line','note':'Mapped voucher movements; provisional. Partial months labelled MTD.','labels':[r[0]+('*' if 'Partial month' in str(r[-1]) else '') for r in trend],'series':[(n,[mis_num(r[i]) for r in trend]) for i,n in [(1,'Sales'),(2,'Purchases'),(3,'Expenses')]]})
    p=values('Profit and loss');e=values('Executive summary');b=values('Balance sheet')
    # Only nonnegative actual constituents are used for pie composition; no totals mixed with children.
    items=[('Purchases',p.get('Purchases')),('Direct costs (management)',p.get('Management direct costs')),('Operating expenses',p.get('Operating expenses')),('Depreciation',p.get('Depreciation')),('Finance costs',p.get('Finance costs')),('Tax expense',p.get('Tax expense'))]
    available=[(n,v) for n,v in items if v is not None and v>0]
    if available and not any(v is not None and v<0 for n,v in items):
        spec.append({'title':'Expense composition','type':'pie','note':'Available positive expense categories; missing amounts excluded. Excludes stock movement.','items':available})
    sales=[(str(r[0]),mis_num(r[1])) for r in t.get('Sales',{}).get('rows',[]) if len(r)>1]
    if sales and all(v is not None and v>=0 for n,v in sales) and sum((v for n,v in sales),D(0))>0:
        sales=sorted(sales,key=lambda r:-r[1]);top=sales[:5];others=sum((v for n,v in sales[5:]),D(0));spec.append({'title':'Customer sales concentration','type':'pie','note':'Share of available mapped sales, not confirmed invoice collections.','items':[(n,v) for n,v in top+([('Other customers',others)] if others else []) if v>0]})
    fig=[(n,e.get(n,b.get(n))) for n in ('Receivables','Advances to suppliers','Payables','Advances from customers','Closing inventory','Cash and bank','Borrowings','Net working capital')];fig=[(n,v) for n,v in fig if v is not None]
    if fig:spec.append({'title':'Working capital and funding','type':'bar','note':'Separate gross balances; not a stacked total.','items':fig})
    pl=[(n,p.get(n,e.get(n))) for n in ('Net sales','Gross profit','EBITDA','Book profit (Tally basis)','Reconstructed profit','Adjusted management profit')];pl=[(n.replace(' (Tally basis)',''),v) for n,v in pl if v is not None]
    if pl:spec.append({'title':'Profitability overview','type':'bar','note':'Book-basis or native amounts as labelled in report.','items':pl})
    budget=[(r[0],mis_num(r[1]),mis_num(r[2])) for r in t.get('Budget and variance',{}).get('rows',[]) if len(r)>2 and mis_num(r[1]) is not None and mis_num(r[2]) is not None]
    if budget:
        budget=budget[:12];spec.append({'title':'Actual versus budget','type':'compare','note':'Only measures with both actual and entered budget.','labels':[n for n,a,b in budget],'series':[('Actual',[a for n,a,b in budget]),('Budget',[b for n,a,b in budget])]})
    return spec

# Chart layout in common coordinates. SVG tooltips include exact values;
# chart colours, legends and numeric labels also appear in print versions.
def chart_ops(spec):
    W,H=1000,500;ops=[]
    def rect(x,y,w,h,c,tip='',series=''):ops.append(('rect',x,y,w,h,c,tip,series))
    def line(x,y,X,Y,c,width=2,series=''):ops.append(('line',x,y,X,Y,c,width,series))
    def text(x,y,t,c='#334155',size=16):ops.append(('text',x,y,str(t),c,size))
    def poly(points,c,tip='',series=''):ops.append(('poly',points,c,tip,series))
    def dot(x,y,c,tip,series):ops.append(('dot',x,y,5,c,tip,series))
    rect(0,0,W,H,'#FFFFFF');rect(0,0,W,6,'#2563EB');text(30,23,spec['title'],'#0F2440',24);text(30,57,spec['note'][:105],'#64748B',13)
    typ=spec['type'];unit=lambda v: ('-' if v<0 else '')+f'{abs(v)/D(100000):.2f} L';exact=lambda v:'INR '+mis_indian(v)
    if typ=='pie':
        items=spec['items'];total=sum((v for _,v in items),D(0));angle=-math.pi/2;cx,cy,R=245,280,172
        for i,(name,v) in enumerate(items):
            a=angle+float(v/total)*2*math.pi;c=CHART_PALETTE[i%len(CHART_PALETTE)];n=max(2,int((a-angle)*50));pts=[(cx,cy)]+[(cx+R*math.cos(angle+(a-angle)*j/n),cy+R*math.sin(angle+(a-angle)*j/n)) for j in range(n+1)];poly(pts,c,f'{name}: {exact(v)} ({v/total*100:.2f}%)');angle=a
            y=112+i*48;rect(475,y+3,16,16,c);text(505,y,str(name)[:36],size=17);text(505,y+23,f'{v/total*100:.2f}%   |   {unit(v)}','#64748B',14)
    elif typ=='bar':
        items=spec['items'];maxv=max([abs(v) for _,v in items]+[D(1)]);zero=600;scale=175/float(maxv);line(zero,100,zero,465,'#CBD5E1');step=min(48,350/max(1,len(items)))
        for i,(name,v) in enumerate(items):
            y=105+i*step;L=float(v)*scale;text(28,y+5,str(name)[:30],size=15);rect(min(zero,zero+L),y+2,abs(L),25,CHART_PALETTE[i%len(CHART_PALETTE)],f'{name}: {exact(v)}');text(800,y+5,unit(v),'#0F2440',16)
    else:
        labels=spec['labels'];series=spec['series'];vv=[v for n,arr in series for v in arr if v is not None];lo=min(vv+[D(0)]);hi=max(vv+[D(1)]);lo=lo if lo!=hi else lo-D(1);X0,X1,Y0,Y1=105,955,115,390
        Y=lambda v:Y1-float((v-lo)/(hi-lo))*(Y1-Y0)
        step=(X1-X0)/max(1,len(labels));X=lambda i:X0+step*(i+.5)
        for j in range(5):
            v=lo+(hi-lo)*D(j)/4;y=Y(v);line(X0,y,X1,y,'#E2E8F0');text(12,y-7,unit(v),'#64748B',13)
        line(X0,Y(D(0)),X1,Y(D(0)),'#94A3B8');
        for j,(n,arr) in enumerate(series):
            c=CHART_PALETTE[j];rect(110+j*230,84,15,15,c);text(132+j*230,83,n,size=15);prev=None
            for i,v in enumerate(arr):
                if v is None:prev=None;continue
                x=X(i);y=Y(v);tip=f'{labels[i]} | {n}: {exact(v)}'
                if typ=='line':
                    if prev is not None:line(prev[0],prev[1],x,y,c,3,n)
                    dot(x,y,c,tip,n);prev=(x,y)
                else:
                    group_width=step*.76;bw=group_width/max(1,len(series));xx=x-group_width/2+j*bw;z=Y(D(0));rect(xx,min(z,y),bw*.90,max(abs(y-z),1),c,tip,n)
        for i,n in enumerate(labels):
            if len(labels)<=12 or i%2==0:text(X(i)-24,405,(str(n)[:9]+('*' if 'MTD' in str(n) or '*' in str(n) else '')) if typ=='line' else str(n)[:18],'#475569',11)
        text(105,454,'Values in INR lakh. * Partial month. Missing data is not plotted.' if typ=='line' else 'Values in INR lakh. Actual and budget use the same reporting period.','#64748B',14)
    return W,H,ops

def svg_chart(spec,idx):
    W,H,ops=chart_ops(spec);e=lambda x:html.escape(str(x),quote=True);out=[f'<svg role="img" aria-label="{e(spec["title"])}" viewBox="0 0 {W} {H}" class="abchart">']
    for op in ops:
        kind=op[0];tip='';series=''
        if kind=='rect':_,x,y,w,h,c,tip,series=op;tag=f'<rect x="{x:.2f}" y="{y:.2f}" width="{w:.2f}" height="{h:.2f}" fill="{c}"'
        elif kind=='line':_,x,y,X,Y,c,width,series=op;tag=f'<line x1="{x:.2f}" y1="{y:.2f}" x2="{X:.2f}" y2="{Y:.2f}" stroke="{c}" stroke-width="{width}"'
        elif kind=='poly':_,pts,c,tip,series=op;tag='<polygon points="'+' '.join(f'{x:.2f},{y:.2f}' for x,y in pts)+f'" fill="{c}"'
        elif kind=='dot':_,x,y,r,c,tip,series=op;tag=f'<circle cx="{x:.2f}" cy="{y:.2f}" r="{r}" fill="{c}"'
        else:
            _,x,y,t,c,size=op;out.append(f'<text x="{x:.2f}" y="{y+size:.2f}" font-size="{size}" fill="{c}">{e(t)}</text>');continue
        if series:tag+=f' data-series="{e(series)}"'
        if tip:out.append(tag+f' tabindex="0" data-tip="{e(tip)}"><title>{e(tip)}</title></'+{'rect':'rect','line':'line','poly':'polygon','dot':'circle'}[kind]+'>')
        else:out.append(tag+'/>')
    out.append('</svg>');buttons=''.join(f'<button type="button" data-toggle="{e(n)}" aria-pressed="true">{e(n)}</button>' for n,_ in spec.get('series',[]));return f'<div class="chartbox" id="chart{idx}">{buttons}<div class="charttip" aria-live="polite">Select a chart value for detail</div>'+''.join(out)+'</div>'

# Hand-authored minimal stroke font, used only inside portable chart images.
_GLYPHS={}
for _k,_v in zip('ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789-.,:%/()+*? ',[
 '01110/10001/10001/11111/10001/10001/10001','11110/10001/10001/11110/10001/10001/11110','01111/10000/10000/10000/10000/10000/01111','11110/10001/10001/10001/10001/10001/11110','11111/10000/10000/11110/10000/10000/11111','11111/10000/10000/11110/10000/10000/10000','01111/10000/10000/10111/10001/10001/01111','10001/10001/10001/11111/10001/10001/10001','11111/00100/00100/00100/00100/00100/11111','00111/00010/00010/00010/00010/10010/01100','10001/10010/10100/11000/10100/10010/10001','10000/10000/10000/10000/10000/10000/11111','10001/11011/10101/10101/10001/10001/10001','10001/11001/10101/10011/10001/10001/10001','01110/10001/10001/10001/10001/10001/01110','11110/10001/10001/11110/10000/10000/10000','01110/10001/10001/10001/10101/10010/01101','11110/10001/10001/11110/10100/10010/10001','01111/10000/10000/01110/00001/00001/11110','11111/00100/00100/00100/00100/00100/00100','10001/10001/10001/10001/10001/10001/01110','10001/10001/10001/10001/10001/01010/00100','10001/10001/10001/10101/10101/11011/10001','10001/10001/01010/00100/01010/10001/10001','10001/10001/01010/00100/00100/00100/00100','11111/00001/00010/00100/01000/10000/11111',
 '01110/10001/10011/10101/11001/10001/01110','00100/01100/00100/00100/00100/00100/01110','01110/10001/00001/00010/00100/01000/11111','11110/00001/00001/01110/00001/00001/11110','00010/00110/01010/10010/11111/00010/00010','11111/10000/10000/11110/00001/00001/11110','01110/10000/10000/11110/10001/10001/01110','11111/00001/00010/00100/01000/01000/01000','01110/10001/10001/01110/10001/10001/01110','01110/10001/10001/01111/00001/00001/01110',
 '00000/00000/00000/11111/00000/00000/00000','00000/00000/00000/00000/00000/00110/00110','00000/00000/00000/00000/00110/00110/00100','00000/00110/00110/00000/00110/00110/00000','11001/11010/00100/01000/10110/00110/00000','00001/00010/00010/00100/01000/01000/10000','00010/00100/01000/01000/01000/00100/00010','01000/00100/00010/00010/00010/00100/01000','00000/00100/00100/11111/00100/00100/00000','00000/10101/01110/11111/01110/10101/00000','01110/10001/00010/00100/00100/00000/00100','00000/00000/00000/00000/00000/00000/00000']):_GLYPHS[_k]=_v.split('/')

def chart_image(spec):
    W,H,ops=chart_ops(spec);buf=bytearray(b'\xff'*(W*H*3))
    def rgb(c):return bytes.fromhex(c[1:])
    def rect(x,y,w,h,c):
        x0=max(0,int(x));y0=max(0,int(y));x1=min(W,math.ceil(x+w));y1=min(H,math.ceil(y+h));
        if x1<=x0 or y1<=y0:return
        span=rgb(c)*(x1-x0)
        for yy in range(y0,y1):i=(yy*W+x0)*3;buf[i:i+len(span)]=span
    def line(x,y,X,Y,c,w=2):
        n=max(1,int(max(abs(X-x),abs(Y-y))));
        for j in range(n+1):rect(x+(X-x)*j/n-w/2,y+(Y-y)*j/n-w/2,w,w,c)
    def poly(pts,c):
        for y in range(max(0,int(min(p[1] for p in pts))),min(H,math.ceil(max(p[1] for p in pts)))):
            xs=[];yy=y+.5
            for a,b in zip(pts,pts[1:]+pts[:1]):
                if min(a[1],b[1])<=yy<max(a[1],b[1]):xs.append(a[0]+(yy-a[1])*(b[0]-a[0])/(b[1]-a[1]))
            xs.sort()
            for a,b in zip(xs[::2],xs[1::2]):rect(a,y,b-a,1,c)
    for o in ops:
        k=o[0]
        if k=='rect':rect(*o[1:6])
        elif k=='line':line(*o[1:7])
        elif k=='poly':poly(o[1],o[2])
        elif k=='dot':_,x,y,r,c,*_=o;poly([(x+r*math.cos(j*math.pi/12),y+r*math.sin(j*math.pi/12)) for j in range(24)],c)
        elif k=='text':
            _,x,y,t,c,size=o;scale=max(1,round(size/9));t=t.upper().replace('−','-').replace('—','-').replace('₹','INR ')
            for ch in t:
                for yy,bits in enumerate(_GLYPHS.get(ch,_GLYPHS['?'])):
                    for xx,bit in enumerate(bits):
                        if bit=='1':rect(x+xx*scale,y+yy*scale,scale,scale,c)
                x+=6*scale
                if x>=W-5:break
    def chunk(k,v):return struct.pack('>I',len(v))+k+v+struct.pack('>I',zlib.crc32(k+v)&0xffffffff)
    png=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',W,H,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(b''.join(b'\0'+buf[y*W*3:(y+1)*W*3] for y in range(H)),6))+chunk(b'IEND',b'')
    return W,H,bytes(buf),png

# Keep the earlier editable tables; add visual summary pages before schedules.
_base_html=mis_html;_base_docx=docx_bytes;_base_pptx=pptx_bytes;_base_pdf=pdf_bytes;_base_xlsx=xlsx_bytes

def mis_html(m):
    m=client_report(m) if 'Calculation basis (internal)' in m.get('tables',{}) else m
    raw=_base_html(m).decode('utf-8');spec=chart_specs(m);charts='<div class="chartgrid">'+''.join(svg_chart(s,i) for i,s in enumerate(spec))+'</div>'
    # Remove old single bar chart, replace with multi-chart dashboard.
    raw=re.sub(r'<svg role="img" aria-label="Monthly mapped sales and purchases".*?</svg>','',raw,count=1,flags=re.S)
    raw=raw.replace('<nav>',charts+'<nav>',1)
    raw=raw.replace('</style>',' .chartgrid{display:grid;grid-template-columns:repeat(auto-fit,minmax(340px,1fr));gap:16px;margin:18px 0}.chartbox{background:#fff;border:1px solid #dbeafe;border-radius:10px;padding:12px;min-width:0}.abchart{width:100%;height:auto}.charttip{font-size:13px;color:#475569;min-height:24px}.chartbox [data-tip]{cursor:pointer}.chartbox [data-tip]:hover,.chartbox [data-tip]:focus{stroke:#0f2440;stroke-width:2}.chartbox button[aria-pressed=false]{opacity:.45}@media print{.chartgrid{display:block}.chartbox{break-inside:avoid}.charttip{display:none}.chartbox [data-series]{display:inline!important}button.kpi{display:block!important}section[hidden]{display:block!important}tr[hidden]{display:table-row!important}.cards{display:grid}}</style>',1)
    script="""<script>document.querySelectorAll('.chartbox').forEach(box=>{const tip=box.querySelector('.charttip');box.querySelectorAll('[data-tip]').forEach(el=>{const f=()=>tip.textContent=el.dataset.tip;el.addEventListener('mouseenter',f);el.addEventListener('focus',f);el.addEventListener('click',f);el.addEventListener('keydown',e=>{if(e.key==='Enter')f()})});box.querySelectorAll('[data-toggle]').forEach(b=>b.onclick=()=>{const on=b.getAttribute('aria-pressed')!=='true';b.setAttribute('aria-pressed',String(on));box.querySelectorAll('[data-series]').forEach(el=>{if(el.dataset.series===b.dataset.toggle)el.style.display=on?'':'none'})})});</script>"""
    return raw.replace('</html>',script+'</html>').encode('utf-8')

def zip_read(raw):
    with zipfile.ZipFile(io.BytesIO(raw)) as z:return {n:z.read(n) for n in z.namelist()}
def zip_write(files):
    b=io.BytesIO()
    with zipfile.ZipFile(b,'w',zipfile.ZIP_DEFLATED) as z:
        for n,v in files.items():z.writestr(n,v)
    return b.getvalue()
def add_png_type(files):
    root=E.fromstring(files['[Content_Types].xml'])
    if not any(x.get('Extension')=='png' for x in root):E.SubElement(root,f'{{{CT}}}Default',Extension='png',ContentType='image/png')
    files['[Content_Types].xml']=E.tostring(root,encoding='utf-8',xml_declaration=True)

def docx_bytes(m):
    if 'Calculation basis (internal)' in m.get('tables',{}):m=client_report(m)
    raw=_base_docx(m);spec=chart_specs(m)
    if not spec:return raw
    files=zip_read(raw);add_png_type(files);root=E.fromstring(files['word/document.xml']);body=root.find(f'{{{WN}}}body');pos=min(9,len(body)-1)
    WPD='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing';A='http://schemas.openxmlformats.org/drawingml/2006/main';PIC='http://schemas.openxmlformats.org/drawingml/2006/picture';R=OR[:-1]
    rel=E.Element(f'{{{NS_REL}}}Relationships')
    for i,s in enumerate(spec,1):
        _,_,_,png=chart_image(s);files[f'word/media/fimsChart{i}.png']=png;E.SubElement(rel,f'{{{NS_REL}}}Relationship',Id=f'rIdChart{i}',Type=OR+'image',Target=f'media/fimsChart{i}.png')
        # 10.0 x 5.0 inch chart fits the landscape document.
        frag=f'''<w:p xmlns:w="{WN}" xmlns:wp="{WPD}" xmlns:a="{A}" xmlns:pic="{PIC}" xmlns:r="{R}"><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="9144000" cy="4572000"/><wp:docPr id="{i}" name="FIMS chart {i}"/><wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="{PIC}"><pic:pic><pic:nvPicPr><pic:cNvPr id="0" name="Chart {i}"/><pic:cNvPicPr/></pic:nvPicPr><pic:blipFill><a:blip r:embed="rIdChart{i}"/><a:stretch><a:fillRect/></a:stretch></pic:blipFill><pic:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="9144000" cy="4572000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></pic:spPr></pic:pic></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>'''
        body.insert(pos,E.fromstring(frag));pos+=1
    files['word/document.xml']=E.tostring(root,encoding='utf-8',xml_declaration=True);files['word/_rels/document.xml.rels']=E.tostring(rel,encoding='utf-8',xml_declaration=True);return zip_write(files)

def pptx_bytes(m):
    if 'Calculation basis (internal)' in m.get('tables',{}):m=client_report(m)
    raw=_base_pptx(m);spec=chart_specs(m)
    if not spec:return raw
    files=zip_read(raw);add_png_type(files);P='http://schemas.openxmlformats.org/presentationml/2006/main';A='http://schemas.openxmlformats.org/drawingml/2006/main';R=OR[:-1];pres=E.fromstring(files['ppt/presentation.xml']);ids=pres.find(f'{{{P}}}sldIdLst');rel=E.fromstring(files['ppt/_rels/presentation.xml.rels']);ct=E.fromstring(files['[Content_Types].xml']);base=len(ids);size=pres.find(f'{{{P}}}sldSz');cx=int(size.get('cx'));cy=int(size.get('cy'));w=int(min(cx*.94,cy*1.8));h=w//2;x=(cx-w)//2;y=(cy-h)//2
    for j,s in enumerate(spec,1):
        i=base+j;_,_,_,png=chart_image(s);files[f'ppt/media/fimsChart{j}.png']=png;slide=E.fromstring(files['ppt/slides/slide1.xml']);tree=slide.find(f'.//{{{P}}}spTree')
        for el in list(tree):
            if el.tag not in (f'{{{P}}}nvGrpSpPr',f'{{{P}}}grpSpPr'):tree.remove(el)
        frag=f'''<p:pic xmlns:p="{P}" xmlns:a="{A}" xmlns:r="{R}"><p:nvPicPr><p:cNvPr id="20" name="FIMS chart"/><p:cNvPicPr/><p:nvPr/></p:nvPicPr><p:blipFill><a:blip r:embed="rIdChart"/><a:stretch><a:fillRect/></a:stretch></p:blipFill><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></p:spPr></p:pic>''';tree.append(E.fromstring(frag));files[f'ppt/slides/slide{i}.xml']=E.tostring(slide,encoding='utf-8',xml_declaration=True)
        sr=E.fromstring(files['ppt/slides/_rels/slide1.xml.rels']);E.SubElement(sr,f'{{{NS_REL}}}Relationship',Id='rIdChart',Type=OR+'image',Target=f'../media/fimsChart{j}.png');files[f'ppt/slides/_rels/slide{i}.xml.rels']=E.tostring(sr,encoding='utf-8',xml_declaration=True)
        rid=f'rIdFIMSChart{j}';node=E.Element(f'{{{P}}}sldId',{'id':str(255+i),f'{{{R}}}id':rid});ids.insert(j,node);E.SubElement(rel,f'{{{NS_REL}}}Relationship',Id=rid,Type=OR+'slide',Target=f'slides/slide{i}.xml');E.SubElement(ct,f'{{{CT}}}Override',PartName=f'/ppt/slides/slide{i}.xml',ContentType='application/vnd.openxmlformats-officedocument.presentationml.slide+xml')
    # Native editable PowerPoint tables for key client summaries; remaining
    # full detailed schedules remain present in the existing presentation.
    if m.get('tables'):
        for name in ('Executive summary','Profit and loss','Balance sheet','Ratios','Working capital','Budget and variance'):
            t=m['tables'].get(name)
            if not t or not t['rows']:continue
            hh=t['headers'];keep=[0,1,2,3,4] if name=='Ratios' else [i for i,k in enumerate(hh) if k not in ('Basis','Basis / limitation','Interpretation / status')]
            keep=[i for i in keep if i<len(hh)];headers=[hh[i] for i in keep];nr=len(headers)
            if nr<2:continue
            rows=[[r[i] for i in keep] for r in t['rows']];chunk=12;parts=(len(rows)+chunk-1)//chunk
            for part in range(parts):
                i=len(ids)+1;slide=E.fromstring(files['ppt/slides/slide1.xml']);tree=slide.find(f'.//{{{P}}}spTree')
                for el in list(tree):
                    if el.tag==f'{{{P}}}sp':
                        nv=el.find(f'.//{{{P}}}cNvPr')
                        if nv is not None and nv.get('name')=='FIMS_TITLE':el.find(f'.//{{{A}}}t').text=f'{name} | {part+1}/{parts}'
                        else:tree.remove(el)
                x,y,ww=457200,1188720,cx-914400;rr=[headers]+rows[part*chunk:(part+1)*chunk];rh=min(425000,(cy-y-420000)//len(rr));hhgt=rh*len(rr)
                weights=([1.0,1.55,.65,.50,1.10] if nr==5 and name=='Ratios' else [2.2]+[1.0]*(nr-1));cw=[int(ww*v/sum(weights)) for v in weights];cw[-1]+=ww-sum(cw)
                def txtcell(v,head,odd):
                    tx=xt(display(v));sz='1150' if nr<=4 else '1000';fill='0F2440' if head else 'F1F5F9' if odd else 'FFFFFF';fg='FFFFFF' if head else '1E293B'
                    return f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr sz="{sz}" b="{int(head)}"><a:solidFill><a:srgbClr val="{fg}"/></a:solidFill><a:latin typeface="Arial"/></a:rPr><a:t>{tx}</a:t></a:r></a:p></a:txBody><a:tcPr marL="55000" marR="55000" marT="35000" marB="35000"><a:solidFill><a:srgbClr val="{fill}"/></a:solidFill></a:tcPr></a:tc>'
                tbl='<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>'+''.join(f'<a:gridCol w="{v}"/>' for v in cw)+'</a:tblGrid>'+''.join(f'<a:tr h="{rh}">'+''.join(txtcell(v,k==0,k%2==1) for v in row)+'</a:tr>' for k,row in enumerate(rr))+'</a:tbl>'
                frag=f'<p:graphicFrame xmlns:p="{P}" xmlns:a="{A}"><p:nvGraphicFramePr><p:cNvPr id="21" name="FIMS table"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{ww}" cy="{hhgt}"/></p:xfrm><a:graphic><a:graphicData uri="{A}/table">{tbl}</a:graphicData></a:graphic></p:graphicFrame>';tree.append(E.fromstring(frag));files[f'ppt/slides/slide{i}.xml']=E.tostring(slide,encoding='utf-8',xml_declaration=True);files[f'ppt/slides/_rels/slide{i}.xml.rels']=files['ppt/slides/_rels/slide1.xml.rels'];rid=f'rIdFIMSTable{i}';nd=E.Element(f'{{{P}}}sldId',{'id':str(255+i),f'{{{R}}}id':rid});ids.insert(len(spec)+1+sum(1 for item in ids if 'Table' in item.get(f'{{{R}}}id','')),nd);E.SubElement(rel,f'{{{NS_REL}}}Relationship',Id=rid,Type=OR+'slide',Target=f'slides/slide{i}.xml');E.SubElement(ct,f'{{{CT}}}Override',PartName=f'/ppt/slides/slide{i}.xml',ContentType='application/vnd.openxmlformats-officedocument.presentationml.slide+xml')
    size.set('type','screen16x9')
    for name,tree in [('ppt/presentation.xml',pres),('ppt/_rels/presentation.xml.rels',rel),('[Content_Types].xml',ct)]:files[name]=E.tostring(tree,encoding='utf-8',xml_declaration=True)
    return zip_write(files)

def pdf_bytes(m):
    if 'Calculation basis (internal)' in m.get('tables',{}):m=client_report(m)
    # Standard PDF, image XObjects for chart pages and readable vector table text.
    spec=chart_specs(m)
    objs=[None,None,b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>'];pages=[]
    def esc(s):return display(s).replace('₹','INR ').replace('−','-').replace('×','x').encode('cp1252','backslashreplace').replace(b'\\',b'\\\\').replace(b'(',b'\\(').replace(b')',b'\\)')
    def page(stream,extra=b''):
        p=len(objs)+1;c=p+1;pages.append(p);objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 842 595] /Resources << /Font << /F1 3 0 R >>'.encode()+extra+f' >> /Contents {c} 0 R >>'.encode());objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream')
    sections=list(report_sections(m,115,43));
    def textpage(title,lines):
        stream=b'0.06 0.14 0.25 rg BT /F1 15 Tf 35 555 Td ('+esc('FIMS | '+title)+b') Tj ET\n0 0 0 rg BT /F1 9 Tf 12 TL 35 530 Td '+b'\n'.join(b'('+esc(l)+b') Tj T*' for l in lines)+b' ET\nBT /F1 9 Tf 35 25 Td ('+esc('Confidential | Page '+str(len(pages)+1))+b') Tj ET';page(stream)
    textpage(*sections[0])
    for s in spec:
        W,H,raw,_=chart_image(s);data=zlib.compress(raw,6);i=len(objs)+1;objs.append(f'<< /Type /XObject /Subtype /Image /Width {W} /Height {H} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /FlateDecode /Length {len(data)} >>\nstream\n'.encode()+data+b'\nendstream');page(b'q 770 0 0 385 36 112 cm /Im1 Do Q\nBT /F1 10 Tf 36 35 Td ('+esc('Confidential | Page '+str(len(pages)+1))+b') Tj ET',f' /XObject << /Im1 {i} 0 R >>'.encode())
    # Real printable tables, repeated headings and wrapped cells. No row is silently omitted.
    def tablepages(title,t):
        heads=t['headers'];nc=len(heads)
        if not nc:return
        widths=[max(65,min(230,10+len(str(h))*6)) for h in heads]
        for j,h in enumerate(heads):
            if h in ('Basis','Basis / limitation','Observation','Status','Affected reports','Reporting decision','Period coverage','Interpretation / status'):widths[j]=max(widths[j],200)
        factor=770/sum(widths);widths=[x*factor for x in widths]
        font=8 if nc<=8 else 7;lh=font+3
        def wrapped(row):
            return [textwrap.wrap(display(v).replace('₹','INR ').replace('−','-'),width=max(5,int((w-10)/(font*.60))),break_long_words=True,break_on_hyphens=True) or [''] for v,w in zip(row,widths)]
        def drawrow(lines,y,ishead=False,alt=False):
            height=max(len(x) for x in lines)*lh+10;cmd=[];x=36
            cmd.append((('0.06 0.14 0.25' if ishead else '0.95 0.97 0.99' if alt else '1 1 1')+f' rg 36 {y-height:.2f} 770 {height:.2f} re f').encode())
            for col,w in zip(lines,widths):
                cmd.append(f'0.82 0.86 0.91 RG 0.4 w {x:.2f} {y-height:.2f} {w:.2f} {height:.2f} re S'.encode())
                cmd.append((('1 1 1' if ishead else '0.12 0.16 0.23')+f' rg BT /F1 {font} Tf {lh} TL {x+5:.2f} {y-font-4:.2f} Td ').encode()+b' '.join(b'('+esc(z)+b') Tj T*' for z in col)+b' ET');x+=w
            return b'\n'.join(cmd),height
        header=wrapped(heads);page_no=0;cmd=[];y=0
        def begin():
            nonlocal page_no,cmd,y
            page_no+=1;cmd=[b'0.06 0.14 0.25 rg BT /F1 15 Tf 36 555 Td ('+esc('FIMS | '+title+' | '+str(page_no))+b') Tj ET'];y=528;v,ht=drawrow(header,y,True);cmd.append(v);y-=ht
        def finish():
            cmd.append(b'0.35 0.40 0.48 rg BT /F1 9 Tf 36 26 Td ('+esc('Confidential | Page '+str(len(pages)+1))+b') Tj ET');page(b'\n'.join(cmd))
        begin()
        for i,row in enumerate(t['rows'] or [['No records available']+['']*(nc-1)]):
            lines=wrapped(row);height=max(map(len,lines))*lh+10
            # Split exceptionally long cells across continuation rows to avoid clipping.
            maxlines=max(1,int((y-58-10)/lh));total=max(map(len,lines));offset=0
            if height>y-58 and y<500:finish();begin()
            while offset<total:
                maxlines=max(1,int((y-58-10)/lh));part=[c[offset:offset+maxlines] or [''] for c in lines];v,ht=drawrow(part,y,False,i%2==1);cmd.append(v);y-=ht;offset+=maxlines
                if offset<total:finish();begin()
        finish()
    for title,t in m['tables'].items():tablepages(title,t)
    objs[0]=b'<< /Type /Catalog /Pages 2 0 R >>';objs[1]=f'<< /Type /Pages /Count {len(pages)} /Kids [{" ".join(str(p)+" 0 R" for p in pages)}] >>'.encode();out=io.BytesIO();out.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n');offsets=[0]
    for i,o in enumerate(objs,1):offsets.append(out.tell());out.write(f'{i} 0 obj\n'.encode()+o+b'\nendobj\n')
    pos=out.tell();out.write(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode());out.writelines(f'{x:010d} 00000 n \n'.encode() for x in offsets[1:]);out.write(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n'.encode());return out.getvalue()

# Only client-facing XLSX receives embedded charts. Private working remains
# numeric editable cells and evidence; no client sanitisation in its exporter.
def xlsx_bytes(m):
    if 'Calculation basis (internal)' in m.get('tables',{}):m=client_report(m)
    raw=_base_xlsx(m);spec=chart_specs(m)
    if not spec:return raw
    files=zip_read(raw);add_png_type(files);XDR='http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing';A='http://schemas.openxmlformats.org/drawingml/2006/main';R=OR[:-1];draw=E.Element(f'{{{XDR}}}wsDr');rel=E.Element(f'{{{NS_REL}}}Relationships');ct=E.fromstring(files['[Content_Types].xml']);E.SubElement(ct,f'{{{CT}}}Override',PartName='/xl/drawings/fimsCharts.xml',ContentType='application/vnd.openxmlformats-officedocument.drawing+xml');files['[Content_Types].xml']=E.tostring(ct,encoding='utf-8',xml_declaration=True)
    for i,s in enumerate(spec,1):
        _,_,_,png=chart_image(s);files[f'xl/media/fimsChart{i}.png']=png;E.SubElement(rel,f'{{{NS_REL}}}Relationship',Id=f'rIdChart{i}',Type=OR+'image',Target=f'../media/fimsChart{i}.png');y=200000+(i-1)*4900000
        frag=f'''<xdr:absoluteAnchor xmlns:xdr="{XDR}" xmlns:a="{A}" xmlns:r="{R}"><xdr:pos x="6100000" y="{y}"/><xdr:ext cx="9144000" cy="4572000"/><xdr:pic><xdr:nvPicPr><xdr:cNvPr id="{i}" name="FIMS Chart {i}"/><xdr:cNvPicPr/></xdr:nvPicPr><xdr:blipFill><a:blip r:embed="rIdChart{i}"/><a:stretch><a:fillRect/></a:stretch></xdr:blipFill><xdr:spPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="9144000" cy="4572000"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom></xdr:spPr></xdr:pic><xdr:clientData/></xdr:absoluteAnchor>''';draw.append(E.fromstring(frag))
    files['xl/drawings/fimsCharts.xml']=E.tostring(draw,encoding='utf-8',xml_declaration=True);files['xl/drawings/_rels/fimsCharts.xml.rels']=E.tostring(rel,encoding='utf-8',xml_declaration=True);sheet=E.fromstring(files['xl/worksheets/sheet1.xml']);E.SubElement(sheet,f'{{{SS}}}drawing',{f'{{{R}}}id':'rIdCharts'});files['xl/worksheets/sheet1.xml']=E.tostring(sheet,encoding='utf-8',xml_declaration=True);files['xl/worksheets/_rels/sheet1.xml.rels']=relationships([('rIdCharts','drawing','../drawings/fimsCharts.xml')]).encode();return zip_write(files)


# v0.3.8: concise, presentation-quality client reporting. Financial engine,
# local vault and the internal evidence workbook are intentionally unchanged.
_previous_client_report=client_report
_private_xlsx=xlsx_bytes
_legacy_print_preview=MISDesktop.preview

_CLIENT_PRIMARY=(
 ('Profitability','Gross profit margin','Gross profit margin'),('Profitability','Book profit margin','Net profit margin'),('Profitability','EBITDA margin','EBITDA margin'),('Profitability','Operating profit margin','Operating profit margin'),('Profitability','Operating expense ratio','Operating expense / sales'),('Profitability','Purchases / sales','Purchases / sales'),('Profitability','Direct expense ratio','Direct expense / sales'),('Profitability','Finance cost ratio','Finance cost / sales'),
 ('Liquidity','Current ratio','Current ratio'),('Liquidity','Quick ratio','Quick ratio'),('Liquidity','Cash ratio','Cash ratio'),('Liquidity','Net working capital','Net working capital'),
 ('Efficiency','Inventory turnover','Inventory turnover'),('Efficiency','Inventory holding days','Inventory holding period'),('Efficiency','Debtor turnover','Receivables turnover'),('Efficiency','DSO','Collection period (DSO)'),('Efficiency','Creditor turnover','Payables turnover'),('Efficiency','DPO','Payment period (DPO)'),('Efficiency','Operating cycle','Operating cycle'),('Efficiency','Cash conversion cycle','Cash conversion cycle'),('Efficiency','Asset turnover','Asset turnover'),
 ('Solvency','Debt equity','Debt / equity'),('Solvency','Interest coverage','Interest coverage'),('Solvency','Debt to assets','Debt / assets'),('Solvency','Debt service coverage','Debt service coverage'),('Returns','ROCE','Return on capital employed'),('Returns','ROA','Return on assets'),('Returns','Return on partners capital','Return on partners capital'))
_CLIENT_PROXY={'DSO':'DSO (total sales proxy)','DPO':'DPO (total purchases proxy)','Debtor turnover':'Debtor turnover (total sales proxy)','Creditor turnover':'Creditor turnover (total purchases proxy)'}
_CLIENT_KPIS=[('Net sales','Revenue'),('Gross profit','Gross profit'),('Book profit (Tally reported)','Book profit'),('EBITDA','EBITDA'),('Receivables','Trade receivables'),('Payables','Trade payables'),('Advances from customers','Customer advances'),('Advances to suppliers','Supplier advances'),('Closing inventory','Inventory value'),('Cash and bank','Cash and bank'),('Borrowings','Borrowings'),('Net working capital','Net working capital')]
_CLIENT_COLOURS=['2563EB','0F766E','D97706','64748B','7C3AED','0891B2','B45309','94A3B8']

def client_report(model):
    if model.get('client_edition')=='concise-v1':return model
    tables=model.get('tables',{});out={};ratio_only=model.get('client_scope')=='ratios'
    def rows(n):return tables.get(n,{}).get('rows',[])
    def num(v):
        x=mis_num(v)
        return None if x is None or not x.is_finite() else x
    def amt(v):
        x=num(v);return None if x is None else str(x.quantize(D('.01')))
    def lakh(v):return None if v is None else str(v/D(100000))
    def tab(n,h,r):out[n]={'headers':h,'rows':r}
    # Select only client-facing values. Never copy arbitrary internal rows or metadata.
    e={r[0]:r for r in rows('Executive summary') if len(r)>=2};p={r[0]:r for r in rows('Profit and loss') if len(r)>=2}
    metrics=[]
    for key,label in _CLIENT_KPIS:
        if key=='Book profit (Tally reported)' and key not in e:key='Book profit (Tally basis)'
        r=e.get(key,p.get(key,[key,None,'']));v=amt(r[1]);note=str(r[2]).lower() if len(r)>2 else ''
        status='Not available' if v is None else 'Calculated; provisional' if key.startswith('Book profit') and 'calculated' in note else 'Reported; provisional' if key.startswith('Book profit') and ('native' in note or 'explicit' in note) else 'Provisional'
        metrics.append([label,v,status])
    if not ratio_only:tab('Financial highlights',['Measure','Value (INR lakh)','Status'],[[n,lakh(num(v)) if v is not None else None,s] for n,v,s in metrics])
    rr={r[1]:r for r in rows('Ratios') if len(r)>=8};ratios=[]
    for cat,key,label in _CLIENT_PRIMARY:
        r=rr.get(key);v=num(r[2]) if r else None;proxy=False
        if v is None and key in _CLIENT_PROXY:
            pr=rr.get(_CLIENT_PROXY[key]);pv=num(pr[2]) if pr else None
            if pv is not None:r=pr;v=pv;proxy=True
        unit=r[3] if r else ('%' if cat in ('Profitability','Returns') else 'days' if key in ('DSO','DPO','Inventory holding days','Operating cycle','Cash conversion cycle') else 'INR' if key=='Net working capital' else 'x')
        # Monetary ratio measures use INR lakh consistently; no currency symbol in print.
        if unit=='INR':unit='INR lakh';v=v/D(100000) if v is not None else None
        status='Not available' if v is None else 'Proxy estimate' if proxy else 'Estimate' if r and any(x in str(r[7]).lower() for x in ('proxy','estimate','scenario')) else 'Provisional'
        ratios.append([cat,label, str(v) if unit=='INR lakh' and v is not None else amt(v),unit,status])
    tab('Ratios',['Category','Ratio','Value','Unit','Status'],ratios)
    charts=[]
    if not ratio_only:
        trend=[]
        for r in rows('Monthly trends')[-12:]:
            if len(r)<4:continue
            label=str(r[0])+(' MTD' if 'partial month' in str(r[-1]).lower() or (len(str(r[0]))==7 and str(r[0])==str(model.get('period',''))[-10:-3] and str(model.get('period',''))[-2:].isdigit() and int(str(model.get('period',''))[-2:])<__import__('calendar').monthrange(int(str(r[0])[:4]),int(str(r[0])[5:]))[1]) else '')
            vals=[num(x) for x in r[1:4]];trend.append([label]+[lakh(v) if v is not None else None for v in vals])
        if any(v is not None for r in trend for v in r[1:]):
            tab('Monthly performance',['Month','Sales (L)','Purchases (L)','Expenses (L)'],trend)
            charts.append({'sheet':'Monthly performance','title':'Monthly performance','type':'line','labels':[r[0] for r in trend],'series':[(n,[num(r[i]) for r in trend]) for i,n in [(1,'Sales'),(2,'Purchases'),(3,'Expenses')]],'note':'INR lakh. MTD = partial month; mapped movements are provisional.'})
        items=[]
        for k,l in [('Purchases','Purchases'),('Management direct costs','Direct costs'),('Operating expenses','Operating expenses'),('Depreciation','Depreciation'),('Finance costs','Finance costs'),('Tax expense','Tax expense')]:
            r=p.get(k,p.get('Direct costs') if k=='Management direct costs' else None);v=num(r[1]) if r else None;items.append((l,v))
        # Positive non-overlapping management expense components; do not graph negative amounts as pie slices.
        # If management direct costs are absent, use a non-composition chart only: original and reclassified costs may overlap.
        if 'Management direct costs' in p and not any(v is not None and v<0 for _,v in items):
            positive=[(n,v) for n,v in items if v is not None and v>0];total=sum((v for _,v in positive),D(0))
            if total>0:
                vals=[[n,lakh(v),amt(v/total*100)] for n,v in positive]
                tab('Expense composition',['Expense category','Value (INR lakh)','Share (%)'],vals)
                charts.append({'sheet':'Expense composition','title':'Expense composition','type':'pie','items':[(n,num(v)) for n,v,_ in vals],'note':'Share of available positive expense categories; excludes stock movement.'})
        else:
            # A revenue concentration chart adds value without exporting customer identities.
            vals=[num(r[1]) for r in rows('Sales') if len(r)>1]
            if vals and all(v is not None and v>=0 for v in vals) and sum(vals,D(0))>0:
                total=sum(vals,D(0));top=sorted(vals,reverse=True);a=top[0];b=sum(top[1:3],D(0));c=total-a-b
                shares=[(n,v) for n,v in [('Largest customer',a),('Next two customers',b),('Other customers',c)] if v>0]
                tab('Sales concentration',['Customer segment','Value (INR lakh)','Share (%)'],[[n,lakh(v),amt(v/total*100)] for n,v in shares]);charts.append({'sheet':'Sales concentration','title':'Sales concentration','type':'pie','items':[(n,v/D(100000)) for n,v in shares],'note':'Available mapped sales; customers anonymised.'})
        budget=[]
        br={r[0]:r for r in rows('Budget and variance') if len(r)>=3};head={r[1]:r for r in rows('Head budget and variance') if len(r)>=4 and r[0]=='Derived'}
        for k,l in [('Net sales','Revenue'),('Gross profit','Gross profit'),('Book profit (Tally reported)','Book profit'),('EBITDA','EBITDA'),('Purchases','Purchases'),('Operating expenses','Operating expenses')]:
            r=br.get(k);a=num(r[1]) if r else None;b=num(r[2]) if r else None
            h=head.get('Net profit' if k.startswith('Book profit') else k)
            if h and num(h[3]) is not None:a=num(h[2]);b=num(h[3])
            if a is not None and b is not None:budget.append([l,lakh(a),lakh(b),lakh(a-b),amt((a-b)/abs(b)*100) if b else None])
        if budget:
            tab('Budget comparison',['Measure','Actual (L)','Budget (L)','Variance (L)','Variance (%)'],budget);charts.append({'sheet':'Budget comparison','title':'Actual versus budget','type':'compare','labels':[r[0] for r in budget],'series':[(n,[num(r[i]) for r in budget]) for n,i in [('Actual',1),('Budget',2)]],'note':'INR lakh. Matched period budgets only; variance = actual less budget.'})
    flags=rows('Reporting flags');nmissing=sum(r[2] is None for r in ratios)
    # Store chart numbers as strings, not Decimal, for encrypted JSON report history.
    for c in charts:
        if 'series' in c:c['series']=[(n,[None if v is None else str(v) for v in vs]) for n,vs in c['series']]
        if 'items' in c:c['items']=[(n,str(v)) for n,v in c['items'] if v>0]
    charts=[c for c in charts if c.get('items') or c.get('series')]
    return {**{k:str(model.get(k,'')) for k in ('company','period','snapshot','extracted','generated','version')},'source':'Tally accounting data','status':'Provisional management information; not audited.','client_edition':'concise-v1','client_scope':'ratios' if ratio_only else 'summary','client_note':f'{len(flags)} reporting flags in source snapshot; {nmissing} ratios unavailable. Figures are provisional; unavailable inputs are not treated as zero.','tables':out,'charts':charts}

def _client_fmt(value,unit=''):
    if value is None:return 'Not available'
    v=mis_num(value)
    if v is None:return str(value)
    if unit=='days':return f'{v:,.1f}'
    return f'{v:,.2f}'

def _client_pages(m):
    """One concise report plan for PDF, Word and presentation."""
    t=m['tables'];pages=[]
    if 'Financial highlights' in t:pages.append(('Financial highlights',t['Financial highlights'],None,'INR lakh | Selected financial balances'))
    r=t.get('Ratios',{});rows=r.get('rows',[])
    for cats,title in [(('Profitability','Liquidity'),'Profitability & liquidity'),(('Efficiency','Solvency','Returns'),'Efficiency, solvency & returns')]:
        rs=[x for x in rows if x[0] in cats]
        if rs:pages.append((title,{'headers':r['headers'],'rows':rs},None,'Financial ratios | Reporting-period basis'))
    for c in m.get('charts',[]):
        if c['sheet'] in t:pages.append((c['title'],t[c['sheet']],c,c['note']))
    return pages

def _client_cell(t,row,i):
    h=t['headers'][i];v=row[i]
    if h=='Value' and 'Unit' in t['headers']:return _client_fmt(v,row[t['headers'].index('Unit')])
    if h.startswith(('Value (','Sales (','Purchases (','Expenses (','Actual (','Budget (','Variance (','Share (')):return _client_fmt(v)
    return 'Not available' if v is None else str(v)

# SVG and vector PDF use the same clean drawing coordinates (all money in lakh).
def _client_ops(c):
    cc=dict(c)
    if 'series' in cc:cc['series']=[(n,[None if v is None else D(v)*100000 for v in vs]) for n,vs in cc['series']]
    if 'items' in cc:cc['items']=[(n,D(v)*100000) for n,v in cc['items']]
    # Existing vector layout is retained for HTML and PDF; bitmap font is no longer used.
    return chart_ops(cc)

def _client_svg(c,i):
    cc=dict(c)
    if 'series' in cc:cc['series']=[(n,[None if v is None else D(v)*100000 for v in vs]) for n,vs in cc['series']]
    if 'items' in cc:cc['items']=[(n,D(v)*100000) for n,v in cc['items']]
    return svg_chart(cc,i)

def mis_html(m):
    m=client_report(m);e=lambda s:html.escape(str(s),quote=True);parts=[]
    for n,t in m['tables'].items():
        id='s'+str(len(parts));rs=[]
        for r in t['rows']:
            rs.append('<tr>'+''.join(f'<td class="{"numeric" if isinstance(mis_num(v),D) else ""}">{e(_client_cell(t,r,i))}</td>' for i,v in enumerate(r))+'</tr>')
        chart=next((c for c in m['charts'] if c['sheet']==n),None);controls='<input aria-label="Search ratios" placeholder="Find a ratio"><select aria-label="Ratio category"><option>All categories</option>'+''.join('<option>'+e(k)+'</option>' for k in dict.fromkeys(r[0] for r in t['rows']))+'</select>' if n=='Ratios' else ''
        parts.append((id,n,f'<section id="{id}"><h2>{e(n)}</h2>{controls}{_client_svg(chart,len(parts)) if chart else ""}<div class="tablewrap"><table><thead><tr>'+''.join('<th tabindex="0">'+e(h)+'</th>' for h in t['headers'])+'</tr></thead><tbody>'+''.join(rs)+'</tbody></table></div></section>'))
    nav=''.join(f'<a href="#{id}">{e(n)}</a>' for id,n,_ in parts)
    css='''*{box-sizing:border-box}body{margin:0;background:#f4f7fb;color:#172b45;font:15px Segoe UI,Arial,sans-serif}header{background:#0f2440;color:white;padding:28px max(24px,calc((100% - 1180px)/2))}h1{font-size:30px;margin:6px 0}header p{color:#dbeafe;margin:8px 0}nav{position:sticky;top:0;background:white;border-bottom:1px solid #dbeafe;display:flex;flex-wrap:wrap;gap:20px;padding:14px max(24px,calc((100% - 1180px)/2));z-index:5}nav a{color:#1d4ed8;text-decoration:none;font-weight:600;white-space:nowrap}main{max-width:1180px;margin:auto;padding:24px}section{background:white;border:1px solid #e2e8f0;border-radius:12px;padding:22px;margin:0 0 20px;scroll-margin-top:90px}h2{margin:0 0 16px;font-size:21px}.notice{padding:13px 16px;background:#fff7ed;color:#92400e;border-left:4px solid #d97706;margin-bottom:18px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th{background:#0f2440;color:white;text-align:left;padding:12px;cursor:pointer}td{border-bottom:1px solid #e2e8f0;padding:10px 12px}tbody tr:nth-child(even){background:#f8fafc}.numeric{text-align:right}input,select,button{font:inherit;padding:8px 12px;border:1px solid #cbd5e1;border-radius:6px;background:white;color:#1d4ed8;margin:0 8px 12px 0}.tablewrap{overflow-x:auto}.abchart{width:100%;height:auto}.chartbox{max-width:950px;margin:0 auto 18px}.charttip{color:#64748b;min-height:24px}.chartbox [data-tip]{cursor:pointer}.chartbox button[aria-pressed=false]{opacity:.45}footer{color:#64748b;padding:20px;text-align:center}@media print{nav,input,select,button,.charttip{display:none}body,section{background:white}section{break-inside:avoid;border:0;padding:0}tr[hidden]{display:table-row!important}.chartbox [data-series]{display:inline!important}thead{display:table-header-group}}'''
    script='''document.querySelectorAll('section').forEach(s=>{const b=s.querySelector('tbody'),q=s.querySelector('input'),sel=s.querySelector('select');function filter(){[...b.rows].forEach(r=>r.hidden=!!((q&&!r.textContent.toLowerCase().includes(q.value.toLowerCase()))||(sel&&sel.value!=='All categories'&&r.cells[0].textContent!==sel.value)))}if(q)q.oninput=filter;if(sel)sel.onchange=filter;s.querySelectorAll('th').forEach((h,i)=>{let asc=true;function sort(){[...b.rows].sort((a,c)=>{let x=a.cells[i].textContent,y=c.cells[i].textContent,n=Number(x.replaceAll(',','')),m=Number(y.replaceAll(',',''));return (Number.isFinite(n)&&Number.isFinite(m)?n-m:x.localeCompare(y,undefined,{numeric:true}))*(asc?1:-1)}).forEach(r=>b.append(r));asc=!asc}h.onclick=sort;h.onkeydown=e=>{if(e.key==='Enter')sort()}})});document.querySelectorAll('.chartbox').forEach(b=>{b.querySelectorAll('[data-tip]').forEach(el=>{const f=()=>b.querySelector('.charttip').textContent=el.dataset.tip;el.onmouseenter=f;el.onfocus=f;el.onclick=f});b.querySelectorAll('[data-toggle]').forEach(x=>x.onclick=()=>{const on=x.getAttribute('aria-pressed')!=='true';x.setAttribute('aria-pressed',String(on));b.querySelectorAll('[data-series]').forEach(el=>{if(el.dataset.series===x.dataset.toggle)el.style.display=on?'':'none'})})});'''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>Management MIS</title><style>'+css+'</style></head><body><header><small>FIMS / MANAGEMENT REPORT</small><h1>'+e(m['company'])+'</h1><p>'+e(m['period'])+' | INR lakh</p></header><nav>'+nav+'</nav><main><div class="notice">'+e(m['status']+' '+m['client_note'])+'</div>'+''.join(x[2] for x in parts)+'</main><footer>Confidential | Report '+e(m['version'][:8])+' | Extracted '+e(m['extracted'][:10])+'</footer><script>'+script+'</script></body></html>').encode('utf-8')

# PDF: vector drawing rather than screenshots, with clear typography and page grid.
def pdf_bytes(m):
    if m.get('client_edition')!='concise-v1':m=client_report(m)
    objs=[None,None,b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>',b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold /Encoding /WinAnsiEncoding >>'];pages=[];W,H=842,595
    def esc(v):return str(v).replace('₹','INR ').replace('−','-').replace('×','x').encode('cp1252','replace').replace(b'\\',b'\\\\').replace(b'(',b'\\(').replace(b')',b'\\)')
    def col(c):return ' '.join(f'{int(c.lstrip("#")[i:i+2],16)/255:.4f}' for i in (0,2,4))
    def tx(x,y,s,size=11,bold=False,c='172B45'):
        return f'{col(c)} rg BT /F{2 if bold else 1} {size} Tf {x:.2f} {H-y-size:.2f} Td ('.encode()+esc(s)+b') Tj ET'
    def rect(x,y,w,h,c):return f'{col(c)} rg {x:.2f} {H-y-h:.2f} {w:.2f} {h:.2f} re f'.encode()
    def line(x,y,X,Y,c='E2E8F0',w=.7):return f'{col(c)} RG {w:.2f} w {x:.2f} {H-y:.2f} m {X:.2f} {H-Y:.2f} l S'.encode()
    def poly(pts,c):return (col(c)+' rg '+ ' '.join(f'{x:.2f} {H-y:.2f} '+('m' if j==0 else 'l') for j,(x,y) in enumerate(pts))+' h f').encode()
    def drawchart(c,x,y,w):
        cw,ch,ops=_client_ops(c);z=w/cw;cmd=[]
        for o in ops:
            k=o[0]
            if k=='rect':_,a,b,d,f,g,*_=o;cmd.append(rect(x+a*z,y+b*z,d*z,f*z,g))
            elif k=='line':_,a,b,d,f,g,ww,*_=o;cmd.append(line(x+a*z,y+b*z,x+d*z,y+f*z,g,ww*z))
            elif k=='text':_,a,b,s,g,sz=o;cmd.append(tx(x+a*z,y+b*z,s,max(7,sz*z),sz>=22,g))
            elif k=='poly':cmd.append(poly([(x+a*z,y+b*z) for a,b in o[1]],o[2]))
            elif k=='dot':_,a,b,r,g,*_=o;cmd.append(poly([(x+(a+r*math.cos(i*math.pi/12))*z,y+(b+r*math.sin(i*math.pi/12))*z) for i in range(24)],g))
        return cmd
    def table(t,x,y,w,maxheight):
        hs=t['headers'];rs=t['rows'];n=len(hs);weights=([1.15,2.8,.85,.8,1.25] if hs[0]=='Category' else [2.2,1.25,1.5] if n==3 and hs[-1]=='Status' else [1.7]+[1]*(n-1));ws=[w*a/sum(weights) for a in weights];height=min(24,maxheight/(len(rs)+1));fs=10.5 if height>=20 else 9;cmd=[]
        for k,r in enumerate([hs]+rs):
            yy=y+k*height;cmd.append(rect(x,yy,w,height,'0F2440' if k==0 else 'F1F5F9' if k%2==0 else 'FFFFFF'));xx=x
            for i,(v,ww) in enumerate(zip(r,ws)):
                s=str(v) if k==0 else _client_cell(t,r,i);alignright=k>0 and (hs[i]=='Value' or '(' in hs[i]);offset=max(8,ww-8-len(s)*fs*.55) if alignright else 8;cmd.append(tx(xx+offset,yy+(height-fs)/2-1,s,fs,k==0,'FFFFFF' if k==0 else '64748B' if s=='Not available' else '172B45'));xx+=ww
            cmd.append(line(x,yy+height,x+w,yy+height))
        return cmd
    for title,t,c,note in _client_pages(m):
        cmd=[rect(0,0,W,77,'0F2440'),tx(32,12,'FIMS  /  MANAGEMENT REPORT',10,True,'BFDBFE'),tx(32,28,m['company'][:90],20,True,'FFFFFF'),tx(32,54,m['period'][:100],10,False,'DBEAFE'),tx(32,92,title,21,True),tx(32,122,note[:120],10,False,'64748B')]
        if c:
            cmd=cmd[:4];cmd+=drawchart(c,32,96,778)
        else:cmd+=table(t,32,148,778,385)
        def finish(cmd):
            cmd += [line(32,550,810,550),tx(32,556,m['client_note'][:143],8,False,'64748B'),tx(32,573,'Confidential  |  Provisional management information',9,False,'64748B'),tx(755,573,f'{len(pages)+1:02d}',10,True)]
            stream=b'\n'.join(cmd);i=len(objs)+1;pages.append(i);objs.append(f'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 {W} {H}] /Resources << /Font << /F1 3 0 R /F2 4 0 R >> >> /Contents {i+1} 0 R >>'.encode());objs.append(f'<< /Length {len(stream)} >>\nstream\n'.encode()+stream+b'\nendstream')
        finish(cmd)
    if not pages:raise ValueError('No client report pages available')
    objs[0]=b'<< /Type /Catalog /Pages 2 0 R >>';objs[1]=f'<< /Type /Pages /Count {len(pages)} /Kids [{" ".join(str(p)+" 0 R" for p in pages)}] >>'.encode();out=io.BytesIO();out.write(b'%PDF-1.4\n%\xe2\xe3\xcf\xd3\n');offsets=[0]
    for i,o in enumerate(objs,1):offsets.append(out.tell());out.write(f'{i} 0 obj\n'.encode()+o+b'\nendobj\n')
    pos=out.tell();out.write(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode());out.writelines(f'{x:010d} 00000 n \n'.encode() for x in offsets[1:]);out.write(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{pos}\n%%EOF\n'.encode());return out.getvalue()

# Native Office charts: standard DrawingML chart parts, cached series and a
# local embedded workbook for Word/PowerPoint. No network or external packages.
_CNS='http://schemas.openxmlformats.org/drawingml/2006/chart'
_ANS='http://schemas.openxmlformats.org/drawingml/2006/main'
_RNS=OR[:-1]
_PNS='http://schemas.openxmlformats.org/presentationml/2006/main'
_WPNS='http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing'

def _package_xml(root):
    raw=E.tostring(root,encoding='utf-8')
    return raw.replace(b'xmlns:ns0=',b'xmlns=').replace(b'<ns0:',b'<').replace(b'</ns0:',b'</')

def _office_chart(c,sheet,embedded=False,first=2):
    if c['type']=='pie':labels=[n for n,v in c['items']];series=[('Value',[v for n,v in c['items']])]
    else:labels=c['labels'];series=c['series']
    n=len(labels);sf="'"+sheet.replace("'","''")+"'!";last=first+n-1
    def shape(color,line=False):return f'<c:spPr><a:solidFill><a:srgbClr val="{color}"/></a:solidFill>'+ (f'<a:ln w="32000"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill></a:ln>' if line else '<a:ln><a:noFill/></a:ln>')+'</c:spPr>'
    def cat():return f'<c:cat><c:strRef><c:f>{xt(sf)}$A${first}:$A${last}</c:f><c:strCache><c:ptCount val="{n}"/>'+''.join(f'<c:pt idx="{i}"><c:v>{xt(x)}</c:v></c:pt>' for i,x in enumerate(labels))+'</c:strCache></c:strRef></c:cat>'
    def val(j,vs):
        a=colname(j+2);return f'<c:val><c:numRef><c:f>{xt(sf)}${a}${first}:${a}${last}</c:f><c:numCache><c:formatCode>0.00</c:formatCode><c:ptCount val="{n}"/>'+''.join(f'<c:pt idx="{i}"><c:v>{xt(x)}</c:v></c:pt>' for i,x in enumerate(vs) if x is not None)+'</c:numCache></c:numRef></c:val>'
    ser=[]
    for j,(name,vs) in enumerate(series):
        color=_CLIENT_COLOURS[j%len(_CLIENT_COLOURS)];a=colname(j+2)
        s=f'<c:ser><c:idx val="{j}"/><c:order val="{j}"/><c:tx><c:strRef><c:f>{xt(sf)}${a}${first-1}</c:f><c:strCache><c:ptCount val="1"/><c:pt idx="0"><c:v>{xt(name)}</c:v></c:pt></c:strCache></c:strRef></c:tx>'+shape(color,c['type']=='line')
        if c['type']=='line':s+='<c:marker><c:symbol val="circle"/><c:size val="5"/>'+shape(color)+'</c:marker>'
        if c['type']=='pie':s+=''.join(f'<c:dPt><c:idx val="{i}"/>{shape(_CLIENT_COLOURS[i%len(_CLIENT_COLOURS)])}</c:dPt>' for i in range(n))
        s+=cat()+val(j,vs)+('<c:smooth val="0"/>' if c['type']=='line' else '')+'</c:ser>';ser.append(s)
    if c['type']=='pie':plot='<c:pieChart><c:varyColors val="1"/>'+''.join(ser)+'<c:dLbls><c:dLblPos val="outEnd"/><c:showLegendKey val="0"/><c:showVal val="0"/><c:showCatName val="0"/><c:showSerName val="0"/><c:showPercent val="1"/><c:showLeaderLines val="1"/></c:dLbls><c:firstSliceAng val="270"/></c:pieChart>';axes=''
    else:
        if c['type']=='line':plot='<c:lineChart><c:grouping val="standard"/><c:varyColors val="0"/>'+''.join(ser)+'<c:marker val="1"/><c:smooth val="0"/><c:axId val="123456"/><c:axId val="123457"/></c:lineChart>'
        else:plot='<c:barChart><c:barDir val="col"/><c:grouping val="clustered"/><c:varyColors val="0"/>'+''.join(ser)+'<c:gapWidth val="65"/><c:overlap val="0"/><c:axId val="123456"/><c:axId val="123457"/></c:barChart>'
        axes='<c:catAx><c:axId val="123456"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="b"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="low"/><c:crossAx val="123457"/><c:crosses val="autoZero"/><c:auto val="1"/><c:lblAlgn val="ctr"/><c:lblOffset val="100"/></c:catAx><c:valAx><c:axId val="123457"/><c:scaling><c:orientation val="minMax"/></c:scaling><c:delete val="0"/><c:axPos val="l"/><c:majorGridlines><c:spPr><a:ln><a:solidFill><a:srgbClr val="E2E8F0"/></a:solidFill></a:ln></c:spPr></c:majorGridlines><c:numFmt formatCode="0.0" sourceLinked="0"/><c:majorTickMark val="none"/><c:minorTickMark val="none"/><c:tickLblPos val="nextTo"/><c:crossAx val="123456"/><c:crosses val="autoZero"/><c:crossBetween val="between"/></c:valAx>'
    # Explicit font family and visual hierarchy; title is supplied by document/slide.
    return (f'<c:chartSpace xmlns:c="{_CNS}" xmlns:a="{_ANS}" xmlns:r="{_RNS}"><c:date1904 val="0"/><c:lang val="en-IN"/><c:roundedCorners val="0"/><c:chart><c:autoTitleDeleted val="1"/><c:plotArea><c:layout/>{plot}{axes}</c:plotArea><c:legend><c:legendPos val="b"/><c:layout/><c:overlay val="0"/></c:legend><c:plotVisOnly val="1"/><c:dispBlanksAs val="gap"/><c:showDLblsOverMax val="0"/></c:chart><c:spPr><a:solidFill><a:srgbClr val="FFFFFF"/></a:solidFill><a:ln><a:noFill/></a:ln></c:spPr><c:txPr><a:bodyPr/><a:lstStyle/><a:p><a:pPr><a:defRPr sz="1200"><a:solidFill><a:srgbClr val="334155"/></a:solidFill><a:latin typeface="Calibri"/></a:defRPr></a:pPr><a:endParaRPr lang="en-IN"/></a:p></c:txPr>'+('<c:externalData r:id="rIdData"><c:autoUpdate val="0"/></c:externalData>' if embedded else '')+'</c:chartSpace>').encode()

def _embedded_chart_data(m,c):
    t=m['tables'][c['sheet']];cols=2 if c['type']=='pie' else 1+len(c['series'])
    data={'headers':t['headers'][:cols],'rows':[[r[0]]+[None if x is None else D(str(x)) for x in r[1:cols]] for r in t['rows']]}
    files=zip_read(_base_xlsx({**m,'tables':{'Data':data}}))
    # A missing numeric observation must be a blank cell, not a text value
    # which some spreadsheet chart engines display as zero.
    root=E.fromstring(files['xl/worksheets/sheet2.xml'])
    missing={f'{colname(j)}{i}' for i,row in enumerate(data['rows'],2) for j,v in enumerate(row,1) if v is None}
    for cell in root.iter(f'{{{SS}}}c'):
        if cell.get('r') in missing:
            cell.attrib.pop('t',None)
            for child in list(cell):cell.remove(child)
    files['xl/worksheets/sheet2.xml']=E.tostring(root,encoding='utf-8')
    return zip_write(files)

def _add_chart_part(files,ct,m,c,folder,i,embedded):
    path=f'{folder}/charts/chart{i}.xml';files[path]=_office_chart(c,'Data' if embedded else c['sheet'],embedded)
    E.SubElement(ct,f'{{{CT}}}Override',PartName='/'+path,ContentType='application/vnd.openxmlformats-officedocument.drawingml.chart+xml')
    if embedded:
        target=f'../embeddings/chartData{i}.xlsx';files[f'{folder}/embeddings/chartData{i}.xlsx']=_embedded_chart_data(m,c);files[f'{folder}/charts/_rels/chart{i}.xml.rels']=relationships([('rIdData','package',target)]).encode()
        if not any(e.get('Extension')=='xlsx' for e in ct):E.SubElement(ct,f'{{{CT}}}Default',Extension='xlsx',ContentType='application/vnd.openxmlformats-officedocument.spreadsheetml.sheet')
    return path

def docx_bytes(m):
    m=client_report(m);files={};ct=E.fromstring(types([('word/document.xml','application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml'),('word/styles.xml','application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml'),('word/footer1.xml','application/vnd.openxmlformats-officedocument.wordprocessingml.footer+xml')]))
    rr=[('rIdStyles','styles','styles.xml'),('rIdFooter','footer','footer1.xml')];body=[]
    def p(s,size=22,bold=False,color='172B45',after=100,before=0,align='left'):
        return f'<w:p><w:pPr><w:spacing w:before="{before}" w:after="{after}" w:line="260" w:lineRule="auto"/><w:jc w:val="{align}"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="{size}"/><w:color w:val="{color}"/>'+('<w:b/>' if bold else '')+f'</w:rPr><w:t xml:space="preserve">{xt(s)}</w:t></w:r></w:p>'
    def table(t):
        h=t['headers'];n=len(h);weights=([1.2,2.8,.85,.8,1.25] if h[0]=='Category' else [2.2,1.25,1.5] if n==3 and h[-1]=='Status' else [1.7]+[1]*(n-1));widths=[round(14500*v/sum(weights)) for v in weights];widths[-1]+=14500-sum(widths)
        s='<w:tbl><w:tblPr><w:tblW w:w="14500" w:type="dxa"/><w:tblLayout w:type="fixed"/><w:tblCellMar><w:top w:w="85" w:type="dxa"/><w:left w:w="140" w:type="dxa"/><w:bottom w:w="85" w:type="dxa"/><w:right w:w="140" w:type="dxa"/></w:tblCellMar></w:tblPr><w:tblGrid>'+''.join(f'<w:gridCol w:w="{w}"/>' for w in widths)+'</w:tblGrid>'
        for j,r in enumerate([h]+t['rows']):
            s+='<w:tr><w:trPr><w:cantSplit/>'+('<w:tblHeader/>' if j==0 else '')+'</w:trPr>'
            for i,v in enumerate(r):
                z=str(v) if j==0 else _client_cell(t,r,i);color='FFFFFF' if j==0 else '64748B' if z=='Not available' else '172B45';bg='0F2440' if j==0 else 'F1F5F9' if j%2==0 else 'FFFFFF'
                s+=f'<w:tc><w:tcPr><w:tcW w:w="{widths[i]}" w:type="dxa"/><w:shd w:fill="{bg}"/><w:vAlign w:val="center"/></w:tcPr>'+p(z,22,j==0,color,0,0,'right' if j and (h[i]=='Value' or '(' in h[i]) else 'left')+'</w:tc>'
            s+='</w:tr>'
        return s+'</w:tbl>'
    for i,(title,t,c,note) in enumerate(_client_pages(m),1):
        if i>1:body.append('<w:p><w:r><w:br w:type="page"/></w:r></w:p>')
        body.extend([p('FIMS  /  MANAGEMENT REPORT',19,True,'2563EB'),p(m['company'],36,True,'0F2440'),p(m['period'],21,False,'64748B'),p(title,32,True,'0F2440',100,110),p(note,20,False,'64748B')])
        if c:
            _add_chart_part(files,ct,m,c,'word',i,True);rid=f'rIdChart{i}';rr.append((rid,'chart',f'charts/chart{i}.xml'))
            body.append(f'<w:p><w:pPr><w:jc w:val="center"/></w:pPr><w:r><w:drawing><wp:inline distT="0" distB="0" distL="0" distR="0"><wp:extent cx="9100000" cy="4100000"/><wp:docPr id="{i}" name="{xt(title)}"/><wp:cNvGraphicFramePr/><a:graphic><a:graphicData uri="{_CNS}"><c:chart r:id="{rid}"/></a:graphicData></a:graphic></wp:inline></w:drawing></w:r></w:p>')
        else:body.append(table(t))
        if i==1:body.append(p(m['client_note'],18,False,'64748B',0,140))
    body.append('<w:sectPr><w:footerReference w:type="default" r:id="rIdFooter"/><w:pgSz w:w="16838" w:h="11906" w:orient="landscape"/><w:pgMar w:top="650" w:right="1169" w:bottom="650" w:left="1169" w:header="300" w:footer="300"/></w:sectPr>')
    files['word/document.xml']=(f'<w:document xmlns:w="{WN}" xmlns:wp="{_WPNS}" xmlns:a="{_ANS}" xmlns:c="{_CNS}" xmlns:r="{_RNS}"><w:body>'+''.join(body)+'</w:body></w:document>').encode()
    files['word/styles.xml']=(f'<w:styles xmlns:w="{WN}"><w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri"/><w:sz w:val="22"/></w:rPr></w:rPrDefault></w:docDefaults><w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style></w:styles>').encode()
    files['word/footer1.xml']=(f'<w:ftr xmlns:w="{WN}">'+p('Confidential  |  Provisional management information',18,False,'64748B',0)+'</w:ftr>').encode();files['word/_rels/document.xml.rels']=relationships(rr).encode();files['_rels/.rels']=relationships([('rId1','officeDocument','word/document.xml')]).encode();files['[Content_Types].xml']=_package_xml(ct);return zip_write(files)

def pptx_bytes(m):
    m=client_report(m);P,A,R=_PNS,_ANS,_RNS;files=zip_read(base64.b64decode(PPT_TEMPLATE));pres=E.fromstring(files['ppt/presentation.xml']);ids=pres.find(f'{{{P}}}sldIdLst');ids.clear();size=pres.find(f'{{{P}}}sldSz');size.set('cx','12192000');size.set('cy','6858000');size.set('type','screen16x9');rel=E.fromstring(files['ppt/_rels/presentation.xml.rels']);ct=E.fromstring(files['[Content_Types].xml']);template=files.pop('ppt/slides/slide1.xml');slide_rel=files.pop('ppt/slides/_rels/slide1.xml.rels')
    for x in list(rel):
        if x.get('Type')==OR+'slide':rel.remove(x)
    for x in list(ct):
        if x.get('PartName')=='/ppt/slides/slide1.xml':ct.remove(x)
    def textshape(id,s,x,y,w,h,sz=18,bold=False,color='172B45',fill=None):
        f=f'<a:solidFill><a:srgbClr val="{fill}"/></a:solidFill>' if fill else '<a:noFill/>'
        return f'<p:sp><p:nvSpPr><p:cNvPr id="{id}" name="Text {id}"/><p:cNvSpPr txBox="1"/><p:nvPr/></p:nvSpPr><p:spPr><a:xfrm><a:off x="{x}" y="{y}"/><a:ext cx="{w}" cy="{h}"/></a:xfrm><a:prstGeom prst="rect"><a:avLst/></a:prstGeom>{f}<a:ln><a:noFill/></a:ln></p:spPr><p:txBody><a:bodyPr wrap="square" lIns="0" tIns="0" rIns="0" bIns="0"/><a:lstStyle/><a:p><a:r><a:rPr lang="en-IN" sz="{sz*100}" b="{int(bold)}"><a:solidFill><a:srgbClr val="{color}"/></a:solidFill><a:latin typeface="Calibri"/></a:rPr><a:t>{xt(s)}</a:t></a:r></a:p></p:txBody></p:sp>'
    def tableshape(t):
        hs=t['headers'];n=len(hs);rs=[hs]+t['rows'];weights=([1.2,2.8,.85,.8,1.25] if hs[0]=='Category' else [2.2,1.25,1.5] if n==3 and hs[-1]=='Status' else [1.7]+[1]*(n-1));w=11000000;cw=[round(w*v/sum(weights)) for v in weights];cw[-1]+=w-sum(cw);rh=min(380000,4450000//len(rs));font=1400 if rh>=325000 else 1200
        def cell(v,i,j):
            s=str(v) if i==0 else _client_cell(t,rs[i],j);fg='FFFFFF' if i==0 else '64748B' if s=='Not available' else '172B45';bg='0F2440' if i==0 else 'F1F5F9' if i%2==0 else 'FFFFFF'
            return f'<a:tc><a:txBody><a:bodyPr/><a:lstStyle/><a:p><a:pPr algn="{"r" if i and (hs[j]=="Value" or "(" in hs[j]) else "l"}"/><a:r><a:rPr sz="{font}" b="{int(i==0)}"><a:solidFill><a:srgbClr val="{fg}"/></a:solidFill><a:latin typeface="Calibri"/></a:rPr><a:t>{xt(s)}</a:t></a:r></a:p></a:txBody><a:tcPr marL="90000" marR="90000" marT="24000" marB="24000" anchor="ctr"><a:solidFill><a:srgbClr val="{bg}"/></a:solidFill></a:tcPr></a:tc>'
        tbl='<a:tbl><a:tblPr firstRow="1" bandRow="1"/><a:tblGrid>'+''.join(f'<a:gridCol w="{v}"/>' for v in cw)+'</a:tblGrid>'+''.join(f'<a:tr h="{rh}">'+''.join(cell(v,i,j) for j,v in enumerate(r))+'</a:tr>' for i,r in enumerate(rs))+'</a:tbl>'
        return f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="20" name="Financial table"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="596000" y="1690000"/><a:ext cx="{w}" cy="{rh*len(rs)}"/></p:xfrm><a:graphic><a:graphicData uri="http://schemas.openxmlformats.org/drawingml/2006/table">{tbl}</a:graphicData></a:graphic></p:graphicFrame>'
    for i,(title,t,c,note) in enumerate(_client_pages(m),1):
        slide=E.fromstring(template);tree=slide.find(f'.//{{{P}}}spTree');slide.set('showMasterSp','0')
        for el in list(tree):
            if el.tag not in (f'{{{P}}}nvGrpSpPr',f'{{{P}}}grpSpPr'):tree.remove(el)
        frag=[textshape(2,'',0,0,12192000,6858000,12,fill='FFFFFF'),textshape(3,'',0,0,12192000,995000,12,fill='0F2440'),textshape(4,'FIMS  /  MANAGEMENT REPORT',596000,130000,10900000,240000,12,True,'BFDBFE'),textshape(5,m['company'][:95],596000,385000,10900000,370000,25,True,'FFFFFF'),textshape(6,m['period'],596000,770000,10900000,210000,12,False,'DBEAFE'),textshape(7,title,596000,1100000,10900000,360000,24,True),textshape(8,note,596000,1480000,11000000,230000,12,False,'64748B'),textshape(9,'Confidential | Provisional management information',596000,6490000,10000000,230000,12,False,'64748B'),textshape(10,f'{i:02d}',11100000,6490000,600000,230000,12,True,'2563EB')]
        sr=E.fromstring(slide_rel)
        if c:
            _add_chart_part(files,ct,m,c,'ppt',i,True);rid='rIdChart';E.SubElement(sr,f'{{{NS_REL}}}Relationship',Id=rid,Type=OR+'chart',Target=f'../charts/chart{i}.xml')
            frag.append(f'<p:graphicFrame><p:nvGraphicFramePr><p:cNvPr id="20" name="{xt(title)}"/><p:cNvGraphicFramePr/><p:nvPr/></p:nvGraphicFramePr><p:xfrm><a:off x="800000" y="1850000"/><a:ext cx="10592000" cy="4450000"/></p:xfrm><a:graphic><a:graphicData uri="{_CNS}"><c:chart r:id="{rid}"/></a:graphicData></a:graphic></p:graphicFrame>')
        else:frag.append(tableshape(t))
        if i==1:frag.append(textshape(11,m['client_note'],596000,6200000,11000000,250000,10,False,'64748B'))
        for f in frag:tree.append(E.fromstring(f'<root xmlns:p="{P}" xmlns:a="{A}" xmlns:c="{_CNS}" xmlns:r="{R}">{f}</root>')[0])
        rid=f'rIdFIMS{i}';E.SubElement(ids,f'{{{P}}}sldId',{'id':str(255+i),f'{{{R}}}id':rid});E.SubElement(rel,f'{{{NS_REL}}}Relationship',Id=rid,Type=OR+'slide',Target=f'slides/slide{i}.xml');E.SubElement(ct,f'{{{CT}}}Override',PartName=f'/ppt/slides/slide{i}.xml',ContentType='application/vnd.openxmlformats-officedocument.presentationml.slide+xml');files[f'ppt/slides/slide{i}.xml']=E.tostring(slide,encoding='utf-8');files[f'ppt/slides/_rels/slide{i}.xml.rels']=_package_xml(sr)
    for n,x in [('ppt/presentation.xml',pres),('ppt/_rels/presentation.xml.rels',rel),('[Content_Types].xml',ct)]:files[n]=_package_xml(x) if n.endswith(('.rels','[Content_Types].xml')) else E.tostring(x,encoding='utf-8')
    return zip_write(files)

# Workbook uses numerical cells, clear grouped ratio tables and native charts.
def xlsx_bytes(m):
    if m.get('client_edition')!='concise-v1':
        if 'Calculation' in m.get('tables',{}) and 'Voucher evidence' in m['tables']:return _private_xlsx(m)
        # All other legacy callers, including old internal exports, retain their prior behavior.
        if 'Ratios' not in m.get('tables',{}):return _private_xlsx(m)
        m=client_report(m)
    sheets=m['tables'];names=list(sheets);files={};prefix='application/vnd.openxmlformats-officedocument.spreadsheetml.';ct=E.fromstring(types([('xl/workbook.xml',prefix+'sheet.main+xml'),('xl/styles.xml',prefix+'styles+xml')]+[(f'xl/worksheets/sheet{i}.xml',prefix+'worksheet+xml') for i in range(1,len(names)+1)]));files['_rels/.rels']=relationships([('rId1','officeDocument','xl/workbook.xml')]).encode();files['xl/_rels/workbook.xml.rels']=relationships([(f'rId{i}','worksheet',f'worksheets/sheet{i}.xml') for i in range(1,len(names)+1)]+[('rIdStyles','styles','styles.xml')]).encode();files['xl/workbook.xml']=(f'<workbook xmlns="{SS}" xmlns:r="{_RNS}"><sheets>'+''.join(f'<sheet name="{xt(n)}" sheetId="{i}" r:id="rId{i}"/>' for i,n in enumerate(names,1))+'</sheets></workbook>').encode()
    # Style indices: title, subtitle, header, text, alternate, number, alternate number, warning.
    files['xl/styles.xml']=(f'<styleSheet xmlns="{SS}"><numFmts count="1"><numFmt numFmtId="164" formatCode="#,##0.00;[Red](#,##0.00);0.00"/></numFmts><fonts count="4"><font><sz val="11"/><color rgb="FF172B45"/><name val="Calibri"/></font><font><b/><sz val="20"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><b/><sz val="11"/><color rgb="FFFFFFFF"/><name val="Calibri"/></font><font><sz val="11"/><color rgb="FF64748B"/><name val="Calibri"/></font></fonts><fills count="5"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill>'+''.join(f'<fill><patternFill patternType="solid"><fgColor rgb="FF{x}"/><bgColor indexed="64"/></patternFill></fill>' for x in ('0F2440','F1F5F9','FFF7ED'))+'</fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="8">'+''.join(f'<xf numFmtId="{n}" fontId="{f}" fillId="{b}" borderId="0" xfId="0" applyNumberFormat="1" applyFont="1" applyFill="1" applyAlignment="1"><alignment vertical="center" wrapText="1" horizontal="{"right" if n==164 else "left"}"/></xf>' for n,f,b in [(0,1,2),(0,3,0),(0,2,2),(0,0,0),(0,0,3),(164,0,0),(164,0,3),(0,3,4)])+'</cellXfs><cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>').encode()
    XDR='http://schemas.openxmlformats.org/drawingml/2006/spreadsheetDrawing'
    for i,(name,t) in enumerate(sheets.items(),1):
        hs=t['headers'];rs=t['rows'];nc=len(hs);end=5+len(rs);widths=[20,37,18,15,22] if hs[0]=='Category' else [34]+[22]*(nc-1);widths=widths[:nc]
        def cell(r,j,v,style,numeric=False):
            ref=f'{colname(j)}{r}'
            if numeric and v is not None:return f'<c r="{ref}" s="{style}" t="n"><v>{xt(v)}</v></c>'
            if v is None and name in ('Monthly performance','Budget comparison','Expense composition','Sales concentration'):return f'<c r="{ref}" s="{style}"/>'
            return f'<c r="{ref}" s="{style}" t="inlineStr"><is><t xml:space="preserve">{xt("Not available" if v is None else v)}</t></is></c>'
        lines=[f'<row r="1" ht="35" customHeight="1">{cell(1,1,m["company"],0)}</row>',f'<row r="2" ht="24" customHeight="1">{cell(2,1,name+" | "+m["period"],1)}</row>',f'<row r="3" ht="32" customHeight="1">{cell(3,1,m["client_note"],1)}</row>',f'<row r="5" ht="25" customHeight="1">'+''.join(cell(5,j,v,2) for j,v in enumerate(hs,1))+'</row>']
        for k,r in enumerate(rs,6):
            cells=[]
            for j,v in enumerate(r,1):
                num=(hs[j-1]=='Value' or '(' in hs[j-1]) and mis_num(v) is not None;sty=(6 if k%2==0 else 5) if num else 7 if v is None else 4 if k%2==0 else 3;cells.append(cell(k,j,v,sty,num))
            lines.append(f'<row r="{k}" ht="24" customHeight="1">'+''.join(cells)+'</row>')
        c=next((c for c in m['charts'] if c['sheet']==name),None);drawing=''
        if c:
            path=f'xl/charts/chart{i}.xml';files[path]=_office_chart(c,name,False,first=6);E.SubElement(ct,f'{{{CT}}}Override',PartName='/'+path,ContentType='application/vnd.openxmlformats-officedocument.drawingml.chart+xml');E.SubElement(ct,f'{{{CT}}}Override',PartName=f'/xl/drawings/drawing{i}.xml',ContentType='application/vnd.openxmlformats-officedocument.drawing+xml');files[f'xl/drawings/drawing{i}.xml']=(f'<xdr:wsDr xmlns:xdr="{XDR}" xmlns:a="{_ANS}" xmlns:c="{_CNS}" xmlns:r="{_RNS}"><xdr:oneCellAnchor><xdr:from><xdr:col>0</xdr:col><xdr:colOff>0</xdr:colOff><xdr:row>{end+1}</xdr:row><xdr:rowOff>0</xdr:rowOff></xdr:from><xdr:ext cx="8500000" cy="4300000"/><xdr:graphicFrame><xdr:nvGraphicFramePr><xdr:cNvPr id="1" name="{xt(c["title"])}"/><xdr:cNvGraphicFramePr/></xdr:nvGraphicFramePr><xdr:xfrm><a:off x="0" y="0"/><a:ext cx="8500000" cy="4300000"/></xdr:xfrm><a:graphic><a:graphicData uri="{_CNS}"><c:chart r:id="rIdChart"/></a:graphicData></a:graphic></xdr:graphicFrame><xdr:clientData/></xdr:oneCellAnchor></xdr:wsDr>').encode();files[f'xl/drawings/_rels/drawing{i}.xml.rels']=relationships([('rIdChart','chart',f'../charts/chart{i}.xml')]).encode();files[f'xl/worksheets/_rels/sheet{i}.xml.rels']=relationships([('rIdDrawing','drawing',f'../drawings/drawing{i}.xml')]).encode();drawing='<drawing r:id="rIdDrawing"/>'
        files[f'xl/worksheets/sheet{i}.xml']=(f'<worksheet xmlns="{SS}" xmlns:r="{_RNS}"><dimension ref="A1:{colname(nc)}{end}"/><sheetViews><sheetView showGridLines="0" workbookViewId="0"><pane ySplit="5" topLeftCell="A6" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><cols>'+''.join(f'<col min="{j}" max="{j}" width="{w}" customWidth="1"/>' for j,w in enumerate(widths,1))+'</cols><sheetData>'+''.join(lines)+f'</sheetData><autoFilter ref="A5:{colname(nc)}{end}"/><mergeCells count="3">'+''.join(f'<mergeCell ref="A{r}:{colname(nc)}{r}"/>' for r in (1,2,3))+'</mergeCells><pageMargins left="0.3" right="0.3" top="0.4" bottom="0.4" header="0.2" footer="0.2"/><pageSetup orientation="landscape" fitToWidth="1" fitToHeight="1"/>'+drawing+'</worksheet>').encode()
    files['[Content_Types].xml']=_package_xml(ct);return zip_write(files)

# Print preview opens the real styled PDF instead of a text-only dump. User
# chooses the destination and receives the same export confidentiality warning.
def _client_print_preview(self):return self.export_report(True)
MISDesktop.preview=_client_print_preview


# v0.3.10: comparative monthly client report. Source snapshots are immutable.
import calendar, csv, subprocess

_MONTH_PL=[('sales','Net sales excluding GST','Net sales'),('stock_open','Opening stock','Opening inventory'),('purchases','Add: Purchases','Purchases'),('direct_expense','Add: Direct expenses (Tally basis)','Direct costs'),('stock_close','Less: Closing stock','Closing inventory'),('cogs','Cost of goods sold (COGS)','Cost of goods sold'),('direct_income','Add: Direct income','Direct income'),('gross_calc','Calculated gross profit',''),('gross','Gross profit (Tally basis)','Gross profit'),('gross_margin','Gross margin (%)',''),('gross_reclass','Direct / indirect expense reclassification',''),('mgross','Management gross profit','Management gross after reclassification'),('other_income','Add: Other income','Other income'),('opex','Less: Operating expenses','Operating expenses'),('calc_ebitda','EBITDA (component calculation)',''),('dep','Less: Depreciation','Depreciation'),('calc_ebit','Operating profit incl. other income',''),('finance','Less: Finance costs','Finance costs'),('calc_pbt','Profit before income tax',''),('tax','Less: Tax expense','Tax expense'),('calc_net','Calculated net profit',''),('book','Book-basis net profit','Book profit (Tally reported)'),('net_margin','Net margin (%)',''),('profit_gap','Book less calculated net profit','')]
_MONTH_PERCENT={'gross_margin','net_margin'}
_AUDIT_PL=[r for r in _MONTH_PL if r[0] not in ('gross_calc','gross_reclass','mgross','calc_ebitda','calc_ebit','calc_pbt','calc_net','profit_gap')]+[('operating','Operating profit incl. other income',''),('pbt','Profit before income tax',''),('ebitda','EBITDA',''),('freight','Outward freight',''),('other_cost','Other operating costs excluding outward freight',''),('units','Units sold (if applicable)','')]
_MONTH_EMPH={'sales','cogs','gross_calc','gross','gross_margin','mgross','calc_ebitda','calc_ebit','calc_pbt','calc_net','book','net_margin','wc'}

_BS_DETAIL=[('capital','Owners’ funds / capital and retained earnings','Partners capital and retained earnings'),('long_debt','Long-term borrowings','Noncurrent borrowings'),('long_other','Other non-current liabilities','Other noncurrent liabilities'),('short_debt','Short-term borrowings','Current borrowings'),('overdraft','Bank overdrafts','Bank overdraft balances'),('creditors','Trade payables','Payables'),('customer_adv','Advances from customers','Customer advances'),('stat_credit','Statutory liabilities','Statutory credit balances'),('other_cl','Other current liabilities','Other current liabilities'),('cl','Current liabilities — total','Current liabilities'),('debt_maturity','Borrowings pending maturity classification','Borrowings (maturity to review)'),('suspense_cr','Suspense credit balances','Suspense credit balances'),('liabs','Total liabilities excluding owners’ funds','Total liabilities excluding capital'),('funds_total','Total owners’ funds and liabilities',''),('fixed','Property, plant and equipment / fixed assets','Fixed assets'),('other_nca','Other non-current assets','Other noncurrent assets'),('investments','Investments — maturity to be confirmed','Investments (maturity to review)'),('inventory','Inventories','Inventory'),('debtors','Trade receivables','Receivables'),('supplier_adv','Advances to suppliers','Supplier advances'),('cash','Cash and bank balances','Cash and bank'),('stat_debit','Statutory debit balances','Statutory debit balances'),('other_ca','Other current assets','Other current assets'),('ca','Current assets — total','Current assets'),('suspense_dr','Suspense debit balances','Suspense debit balances'),('assets','Total assets','Total assets')]
_MONTH_BS=[('debtors','Trade receivables','Receivables'),('creditors','Trade payables','Payables'),('customer_adv','Advances from customers','Customer advances'),('supplier_adv','Advances to suppliers','Supplier advances'),('inventory','Closing inventory value','Inventory'),('cash','Cash and bank','Cash and bank'),('ca','Current assets','Current assets'),('cl','Current liabilities','Current liabilities'),('assets','Total assets','Total assets'),('borrowings','Borrowings','Borrowings'),('wc','Net working capital','Net working capital')]
_AGE_BUCKETS=['Current','1–30 days','31–60 days','61–90 days','Over 90 days','Due date unknown']

def month_bounds(month):
    if not re.fullmatch(r'\d{4}-\d{2}',str(month)):raise ValueError('Use YYYY-MM for report month')
    d=datetime.date.fromisoformat(str(month)+'-01');return d.isoformat(),d.replace(day=calendar.monthrange(d.year,d.month)[1]).isoformat()
def month_shift(month,n):
    d=datetime.date.fromisoformat(month+'-01'); y,m=divmod(d.year*12+d.month-1+n,12);return f'{y:04d}-{m+1:02d}'
def monthly_key(company,kind,period):return 'client-month-v1:'+kind+':'+digest(json.dumps([company,period],ensure_ascii=False).encode())
def monthly_meta(db,company,kind,period):
    r=db.execute('SELECT v FROM metadata WHERE k=?',(monthly_key(company,kind,period),)).fetchone();return json.loads(r[0]) if r else None
def month_snapshot(db,company,month):
    a,b=month_bounds(month);return preferred_exact_snapshot(db,company,a,b)
def month_number(v):
    x=mis_num(v);return x if x is not None and x.is_finite() else None

def month_values(model,monthly_budget_override=True):
    t=model.get('tables',{});p={r[0]:month_number(r[1]) for r in t.get('Profit and loss',{}).get('rows',[]) if len(r)>1};b={r[0]:month_number(r[1]) for r in t.get('Balance sheet',{}).get('rows',[]) if len(r)>1};e={r[0]:month_number(r[1]) for r in t.get('Executive summary',{}).get('rows',[]) if len(r)>1}
    v={k:p.get(src) for k,_,src in _MONTH_PL};v.update({k:b.get(src,e.get(src)) for k,_,src in _MONTH_BS});v['gross_margin']=mis_div(v['gross'],v['sales'],100);v['pbt']=mis_add(v['book'],p.get('Tax expense'))
    v['gross_calc']=mis_sub(mis_add(v['sales'],v['direct_income']),v['cogs'])
    v['gross_reclass']=mis_sub(v['mgross'],v['gross'])
    v['calc_ebitda']=mis_sub(mis_add(v['mgross'],v['other_income']),v['opex'])
    v['calc_ebit']=mis_sub(v['calc_ebitda'],v['dep']);v['calc_pbt']=mis_sub(v['calc_ebit'],v['finance']);v['calc_net']=mis_sub(v['calc_pbt'],v['tax'])
    v['profit_gap']=mis_sub(v['book'],v['calc_net']);v['net_margin']=mis_div(v['book'],v['sales'],100)
    v['operating']=p.get('Operating profit incl. other income');v['units']=None
    v.update({k:b.get(src,e.get(src)) for k,_,src in _BS_DETAIL if k not in v})
    v['funds_total']=mis_add(v.get('capital'),v.get('liabs'))
    w={r[0]:month_number(r[1]) for r in t.get('Working capital',{}).get('rows',[]) if len(r)>1}
    v.update({k:w.get(src) for k,src in [('operating_cycle','Operating cycle (days)'),('cash_cycle','Cash conversion cycle (days)'),('credit_sales','Credit sales (voucher estimate)'),('credit_purchases','Credit purchases (voucher estimate)')]})

    # Only identifiable outward freight heads; do not guess that absence means zero.
    heads=t.get('P&L by Tally head',{}).get('rows',[]);fr=[];details=[]
    for r in heads:
        if len(r)<8 or r[1] in ('Native group total (not additive)','Group less available ledger detail') or r[0]=='Derived':continue
        # use reporting head label only, never disclose original ledger references
        if r[0] in HEAD_ORDER:details.append([str(r[0]),str(r[1]),month_number(r[4]),month_number(r[5])])
        if r[0]=='Operating expenses' and re.search(r'\b(freight outward[s]?|outward[s]? freight|outward carriage|carriage outward[s]?)\b',str(r[1]),re.I):fr.append(month_number(r[4]))
    if fr and all(x is not None for x in fr):v['freight']=sum(fr,D(0));v['other_cost']=mis_sub(p.get('Operating expenses'),v['freight'])
    month=model.get('period','')[:7];mb={(r[1],r[2]):month_number(r[4]) for r in t.get('Monthly head budgets',{}).get('rows',[]) if len(r)>4 and r[0]==month};details=[[c,n,a,mb.get((c,n)) if monthly_budget_override and mb.get((c,n)) is not None else b] for c,n,a,b in details]
    rr={r[1]:r for r in t.get('Ratios',{}).get('rows',[]) if len(r)>=8};rat={}
    for cat,key,label in _CLIENT_PRIMARY:
        r=rr.get(key);val=month_number(r[2]) if r else None
        # never compare proxy with exact as if the same measure
        if val is None and key in _CLIENT_PROXY:
            r=rr.get(_CLIENT_PROXY[key]);val=month_number(r[2]) if r else None
        if r and val is not None:rat[key]={'value':val,'unit':r[3],'basis':'total turnover proxy' if 'proxy' in str(r[1]).lower() else 'estimate' if any(x in (str(r[7])+' '+str(r[4])).lower() for x in ('estimate','proxy','scenario','candidate')) else 'provisional mapped inputs' if any(x in str(r[7]).lower() for x in ('flag','partial','provisional')) else 'reported basis'}
    return v,rat,details

_COMPARATIVE_TABLES=frozenset(('Profit and loss','Balance sheet','Executive summary','Working capital','P&L by Tally head','Monthly head budgets','Annual head budgets','Annual budget','Ratios','Monthly trends','Ledger reconciliation','Sales','Budget and variance'))
def comparative_model(db,sid):
    model=mis_model(db,sid,include_evidence=False,compact=True)
    model['tables']={k:v for k,v in model['tables'].items() if k in _COMPARATIVE_TABLES}
    return model

def load_month(db,company,month,cache=None):
    if cache is None:cache={}
    def model_for(sid):
        if sid not in cache:cache[sid]=comparative_model(db,sid)
        return cache[sid]
    exact=month_snapshot(db,company,month)
    if exact:
        m=model_for(exact[0]);v,r,h=month_values(m)
        if not any(vv is not None for vv in v.values()):
            return {'month':month,'source':'Tally snapshot contains no usable financial values; absence not confirmed','values':{},'ratios':{},'heads':[],'status':'Unavailable','sid':exact[0],'model':None}
        return {'month':month,'source':'Exact monthly Tally snapshot','values':v,'ratios':r,'heads':h,'status':m['status'],'sid':exact[0],'model':m}
    # A wider snapshot can provide monthly movements, not month-end balances or monthly profitability.
    a,b=month_bounds(month);rows=db.execute('SELECT id FROM snapshots WHERE company=? AND start<=? AND end>=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=snapshots.id) ORDER BY created DESC,id DESC',(company,a,b)).fetchall()
    for row in rows[:1]:
        m=model_for(row[0])
        for r in m.get('tables',{}).get('Monthly trends',{}).get('rows',[]):
            if r[0]==month:
                return {'month':month,'source':'Mapped voucher movements from wider Tally snapshot; partial coverage possible','values':{'sales':month_number(r[1])},'ratios':{},'heads':[],'status':m['status'],'sid':row[0],'model':None}
    return {'month':month,'source':'No saved Tally data for complete month','values':{},'ratios':{},'heads':[],'status':'Unavailable','sid':None,'model':None}

def parse_bill_csv(path):
    # Canonical adapter for verified Tally bill-wise export; no inferred due dates.
    out=[];seen=set()
    with open(path,encoding='utf-8-sig',newline='') as f:
        reader=csv.DictReader(f);required={'side','party','bill','due_date','outstanding'}
        if not required.issubset(reader.fieldnames or []):raise ValueError('CSV requires side,party,bill,due_date,outstanding; dates YYYY-MM-DD; amounts positive INR.')
        for r in reader:
            side=r['side'].strip().lower();party=r['party'].strip();bill=r['bill'].strip();due=r['due_date'].strip();a=month_number(r['outstanding'])
            if side not in ('debtor','creditor') or not party or not bill or a is None or a<0:raise ValueError('Invalid bill record at CSV line '+str(reader.line_num))
            if due:due=datetime.date.fromisoformat(due).isoformat()
            k=(side,party.casefold(),bill.casefold())
            if k in seen:raise ValueError('Duplicate bill reference at line '+str(reader.line_num)+'; combine split allocations before import.')
            seen.add(k)
            if a:out.append([side,party,bill,due,str(a)])
    return out

def month_age(db,company,end):
    data=monthly_meta(db,company,'ageing',end)
    if data is None:return None
    result={side:{k:D(0) for k in _AGE_BUCKETS} for side in ('debtor','creditor')};parties={side:{} for side in result};asof=datetime.date.fromisoformat(end);next7=D(0)
    for side,party,bill,due,a in data['rows']:
        days=(asof-datetime.date.fromisoformat(due)).days if due else None
        key='Due date unknown' if days is None else 'Current' if days<=0 else '1–30 days' if days<=30 else '31–60 days' if days<=60 else '61–90 days' if days<=90 else 'Over 90 days'
        result[side][key]+=D(a)
        pa=parties[side].setdefault(party,{k:D(0) for k in _AGE_BUCKETS});pa[key]+=D(a)
        if side=='creditor' and days is not None and -7<=days<=0:next7+=D(a)
    for side in result:
        result[side]['Total open bills']=sum(result[side].values(),D(0));result[side]['Overdue']=sum(result[side][k] for k in _AGE_BUCKETS[1:5])
    return {'buckets':result,'parties':parties,'next7':next7,'source':'Verified bill-wise Tally export as at '+end}

def audited_derived(record):
    if not record:return None
    result=dict(record);v={k:month_number(x) for k,x in record.get('values',{}).items()};r=dict(record.get('ratios',{}));g=lambda k:v.get(k)
    derived={'Gross profit margin':mis_div(g('gross'),g('sales'),100),'Book profit margin':mis_div(g('book'),g('sales'),100),'Operating profit margin':mis_div(g('operating'),g('sales'),100),'Current ratio':mis_div(g('ca'),g('cl')),'Quick ratio':mis_div(mis_add(g('debtors'),g('cash')),g('cl')),'Cash ratio':mis_div(g('cash'),g('cl')),'Net working capital':mis_sub(g('ca'),g('cl')),'Debt to assets':mis_div(g('borrowings'),g('assets')),'Finance cost ratio':mis_div(g('finance'),g('sales'),100),'Interest coverage':mis_div(g('operating'),g('finance'))}
    for k,x in derived.items():
        if k not in r and x is not None:r[k]=str(x)
    vv=dict(record.get('values',{}))
    for k,x in [('gross_margin',derived['Gross profit margin']),('wc',derived['Net working capital'])]:
        if k not in vv and x is not None:vv[k]=str(x)
    result['values']=vv;result['ratios']=r;return result

def audited_latest(db,company,before):
    # Metadata rows carry company and exact fiscal period, selected only before target month.
    candidates=[]
    for r in db.execute("SELECT v FROM metadata WHERE k LIKE 'client-month-v1:audit:%'"):
        d=json.loads(r[0]);
        if d.get('company')==company and d.get('end','9999')<before:candidates.append(d)
    return audited_derived(max(candidates,key=lambda d:d['end'])) if candidates else None

# Text extraction is optional, strictly local. Scanned PDFs require a verified manual transcription.
def audit_pdf_text(path):
    try:
        from pypdf import PdfReader
        return '\n'.join(f'PAGE {i+1}\n'+(p.extract_text() or '') for i,p in enumerate(PdfReader(str(path)).pages))[:200000]
    except Exception:pass
    exe=shutil.which('pdftotext')
    if exe:
        try:return subprocess.run([exe,'-layout',str(path),'-'],capture_output=True,timeout=20,check=True).stdout.decode('utf-8','replace')[:200000]
        except Exception:pass
    return ''

# v0.3.10: uniform transaction-date FIFO, annual planning, commentary.
from collections import deque
_FIFO_BUCKETS=['0–30 days','31–60 days','61–90 days','91–120 days','121–180 days','More than 180 days','Insufficient history','Unreconciled balance']

def fifo_bucket(days):
    return 'Insufficient history' if days is None else '0–30 days' if days<=30 else '31–60 days' if days<=60 else '61–90 days' if days<=90 else '91–120 days' if days<=120 else '121–180 days' if days<=180 else 'More than 180 days'

def fifo_allocate(opening, movements, asof):
    """Amounts positive for a trade claim, negative for settlement. No cross-party netting.
    Opening claims have unknown origin dates. Advances consume later claims; no negative ageing buckets.
    Movements are (date ISO, stable voucher order, signed claim amount)."""
    lots=deque();advance=D(0)
    def apply(dt,v):
        nonlocal advance
        if v>0:
            used=min(v,advance);advance-=used;v-=used
            if v:lots.append([dt,v])
        elif v<0:
            rem=-v
            while rem and lots:
                used=min(rem,lots[0][1]);lots[0][1]-=used;rem-=used
                if not lots[0][1]:lots.popleft()
            advance+=rem
    apply(None,opening)
    for dt,order,v in sorted(movements,key=lambda r:(r[0],r[1])):
        if dt<=asof:apply(dt,v)
    return list(lots),advance

def fifo_snapshot(db,company,end):
    # One non-overlapping historical extraction; never concatenate snapshots with duplicate vouchers.
    rows=db.execute("SELECT s.id,s.start FROM snapshots s WHERE company=? AND end=? AND EXISTS(SELECT 1 FROM raw WHERE snapshot=s.id AND kind='vouchers') ORDER BY start ASC,created DESC,id DESC",(company,end)).fetchall()
    return max(rows,key=lambda r:snapshot_coverage(db,r[0])) if rows else None

def fifo_age(db,company,end,cache=None):
    src=fifo_snapshot(db,company,end)
    if not src:return None
    sid,start=src;cache={} if cache is None else cache
    if sid not in cache:cache[sid]=comparative_model(db,sid)
    model=cache[sid];tables=model.get('tables',{});rr=tables.get('Ledger reconciliation',{}).get('rows',[])
    claims={};lookup={};duplicates=set()
    for r in rr:
        if len(r)<6 or r[1] not in ('Receivables','Payables'):continue
        side='debtor' if r[1]=='Receivables' else 'creditor';sign=D(-1) if side=='debtor' else D(1)
        key=mis_norm(r[0]);n=str(r[0]);o,c=month_number(r[2]),month_number(r[4]);claims[n]=(side,None if o is None else o*sign,None if c is None else c*sign,sign)
        if key in lookup:duplicates.add(key)
        lookup[key]=n
    if not claims and not rr:return None
    moves=defaultdict(list);bad=set();excluded=0;unmatched=0
    q="""SELECT v.uid,v.date,v.number,e.ledger,e.amount FROM vouchers v LEFT JOIN entries e ON e.snapshot=v.snapshot AND e.uid=v.uid WHERE v.snapshot=? AND v.cancelled=0 AND v.optional=0 ORDER BY v.uid,e.seq"""
    for uid,rs in groupby(db.execute(q,(sid,)),key=lambda r:r[0]):
        rows=list(rs);dt=rows[0][1];vals=[month_number(r[4]) for r in rows]
        refs={lookup.get(mis_norm(r[3])) for r in rows if r[3]};refs.discard(None)
        try:valid=start<=datetime.date.fromisoformat(dt).isoformat()<=end
        except (TypeError,ValueError):valid=False
        if not valid or not vals or any(x is None for x in vals) or sum(vals,D(0))!=0 or any(not r[3] for r in rows):
            excluded+=1;bad.update(refs);continue
        net=defaultdict(lambda:D(0))
        for r,v in zip(rows,vals):
            k=mis_norm(r[3]);n=lookup.get(k)
            if k in duplicates:bad.add(n);unmatched+=1;continue
            if n is not None:net[n]+=v*claims[n][3]
        for n,v in net.items():
            if v:moves[n].append((dt,str(uid),v))
    buckets={s:{k:D(0) for k in _FIFO_BUCKETS} for s in ('debtor','creditor')};parties={s:{} for s in buckets};checks=[];advances={s:D(0) for s in buckets};missing={s:0 for s in buckets};unresolved={s:0 for s in buckets};date=datetime.date.fromisoformat(end)
    for n,(side,o,c,sign) in claims.items():
        p={k:D(0) for k in _FIFO_BUCKETS};movement=sum((r[2] for r in moves[n]),D(0));gap=mis_sub(c,mis_add(o,movement));status='Reconciled FIFO estimate'
        if c is None:
            missing[side]+=1;status='Closing balance missing; not aged'
        elif o is None or gap is None or abs(gap)>D('.01') or n in bad or mis_norm(n) in duplicates:
            p['Unreconciled balance']=max(c,D(0));advances[side]+=max(-c,D(0));unresolved[side]+=1;status='Closing balance retained; opening or movement coverage not reconciled'
        else:
            lots,adv=fifo_allocate(o,moves[n],end)
            # A few paise difference is never hidden: reconciliation remains disclosed.
            for dt,v in lots:
                days=(date-datetime.date.fromisoformat(dt)).days if dt else (date-datetime.date.fromisoformat(start)).days+1
                key=fifo_bucket(days) if dt or days>180 else 'Insufficient history'
                p[key]+=v
            advances[side]+=adv
        if any(p.values()):parties[side][n]=p
        for k,v in p.items():buckets[side][k]+=v
        checks.append([side,n,o,movement,c,gap,status])
    v,_,_=month_values(model);controls={s:v.get(k) for s,k in [('debtor','debtors'),('creditor','creditors')]};differences={}
    for side in buckets:
        subtotal=sum(buckets[side].values(),D(0));diff=mis_sub(controls[side],subtotal);differences[side]=diff
        # Native gross balance is authoritative; any positive gap has no attributable date.
        # Do not subtract from dated buckets if detail exceeds the group control.
        if diff is not None and diff>0:
            buckets[side]['Unreconciled balance']+=diff
            parties[side]['(Unallocated native group balance)']={k:diff if k=='Unreconciled balance' else D(0) for k in _FIFO_BUCKETS}
        buckets[side]['Total open bills']=sum(buckets[side].values(),D(0))
        if controls[side] is None and (missing[side] and not any(p for p in parties[side].values())):
            for key in _FIFO_BUCKETS+['Total open bills']:buckets[side][key]=None
        buckets[side]['Overdue']=None # invoice age is not contractual overdue
    return {'buckets':buckets,'parties':parties,'next7':None,'source':'FIFO estimated transaction-age from '+start+' to '+end,'start':start,'end':end,'checks':checks,'advances':advances,'controls':controls,'differences':differences,'missing':missing,'unresolved':unresolved,'excluded':excluded,'unmatched':unmatched,'status':model.get('status','Provisional')}

_ANNUAL_LINES=[('sales','Net sales','Net sales'),('direct_income','Direct income','Direct income'),('cogs','Cost of goods sold','Cost of goods sold'),('gross','Gross profit','Gross profit'),('other_income','Other income','Other income'),('indirect','Tally indirect expenses (total)','Tally indirect expenses (before reclassification)'),('finance','Finance costs (included in indirect where applicable)','Finance costs'),('dep','Depreciation (included in indirect where applicable)','Depreciation'),('tax','Tax expense (identified)','Tax expense'),('ebitda','EBITDA','EBITDA'),('operating','Operating profit incl. other income','Operating profit incl. other income'),('book','Book-basis net profit','Book profit (Tally reported)')]

def annual_projection(db,company,month,cache=None):
    cache={} if cache is None else cache
    a,b=month_bounds(month);dt=datetime.date.fromisoformat(a);fy=dt.year if dt.month>=4 else dt.year-1;start=f'{fy}-04-01';end=f'{fy+1}-03-31';n=(dt.year-fy)*12+dt.month-3;months=[month_shift(start[:7],i) for i in range(n)]
    def get(sid):
        if sid not in cache:cache[sid]=comparative_model(db,sid)
        return cache[sid]
    def pl(m):return {k:month_number(r[1]) for k,_,label in _ANNUAL_LINES for r in m.get('tables',{}).get('Profit and loss',{}).get('rows',[]) if r[0]==label}
    exact=preferred_exact_snapshot(db,company,start,b);model=None;actual_models=[]
    if exact:
        model=get(exact[0]);actual_models=[model];actual=pl(model);source='Exact FY-to-date Tally snapshot '+start+' to '+b
    else:
        refs=[month_snapshot(db,company,m) for m in months]
        if all(refs):
            ms=[get(r[0]) for r in refs];actual_models=ms;ps=[pl(m) for m in ms];actual={k:mis_add(*(p.get(k) for p in ps)) for k,_,_ in _ANNUAL_LINES};model=ms[-1];source='Sum of all '+str(n)+' exact monthly Tally snapshots; provisional'
        else:
            actual={};source='Missing full FY-to-date coverage. Fetch '+start+' to '+b+' or every completed month.'
            ref=month_snapshot(db,company,month) or db.execute('SELECT id FROM snapshots WHERE company=? AND start>=? AND end<=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=snapshots.id) ORDER BY end DESC,created DESC LIMIT 1',(company,start,b)).fetchone();model=get(ref[0]) if ref else None
    if not actual:
        wide=db.execute('SELECT id,start,end FROM snapshots WHERE company=? AND start<=? AND end>=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=snapshots.id) ORDER BY created DESC,id DESC',(company,start,b)).fetchall()
        for wr in wide:
            wm=get(wr[0]);rows=wm.get('tables',{}).get('Monthly trends',{}).get('rows',[]);sm={r[0]:month_number(r[1]) for r in rows if len(r)>1 and r[0] in months}
            if all(sm.get(mm) is not None for mm in months):
                actual={'sales':sum((sm[mm] for mm in months),D(0))};source='Indicative sales-only run rate from mapped movements in wider Tally snapshot; '+start+' to '+b+'. May be partial. Exact YTD extraction needed for profitability.';break
    sales=actual.get('sales');proj={};rates={}
    for k,_,_ in _ANNUAL_LINES:
        x=actual.get(k);rates[k]=mis_div(x,sales,100)
        proj[k]=x if n==12 else x*D(12)/D(n) if x is not None and (k=='sales' or (sales is not None and sales>0)) else None
    # The scaling of expenses is exactly the YTD expense/sales percentage applied to annual sales.
    # Book and gross are separately scaled authoritative YTD subtotals; no invented balancing plug.
    audit=monthly_meta(db,company,'audit',f'{fy}-03-31');prior=bool(audit and audit.get('company')==company and audit.get('start')==f'{fy-1}-04-01' and audit.get('end')==f'{fy}-03-31')
    av={k:month_number(audit.get('values',{}).get(k)) for k,_,_ in _ANNUAL_LINES} if prior else {}
    prior_tally=preferred_exact_snapshot(db,company,f'{fy-1}-04-01',f'{fy}-03-31')
    prior_values=pl(get(prior_tally[0])) if prior_tally else {}
    for k,num in [('gross_margin','gross'),('net_margin','book'),('ebitda_margin','ebitda')]:prior_values[k]=mis_div(prior_values.get(num),prior_values.get('sales'),100)
    budget={};basis='No full-year budget available';head_rows=[]
    if model:
        sid=model['snapshot'];tab=model.get('tables',{});head_rows=tab.get('Annual head budgets',{}).get('rows',[])
        hb=head_get(db,sid,'monthly');legacy=get_monthly_budget(db,sid)
        if hb:
            groups=defaultdict(list);derived={};stock={}
            for r in head_rows:
                if len(r)<4 or r[0]!=f'{fy}-{fy+1}':continue
                if r[1]=='Derived':derived[r[2]]=month_number(r[3])
                elif r[1]=='Inventory':stock[r[2]]=month_number(r[3])
                else:groups[r[1]].append(month_number(r[3]))
            def g(c):return mis_add(*groups[c]) if c in groups else D(0)
            budget={'sales':g('Sales') if 'Sales' in groups else None,'direct_income':g('Direct income'),'other_income':g('Other income'),'cogs':mis_add(g('Purchases'),g('Direct costs'),mis_sub(stock.get('Opening inventory'),stock.get('Closing inventory'))),'gross':derived.get('Gross profit'),'book':derived.get('Net profit'),'indirect':mis_add(g('Operating expenses'),g('Finance costs'),g('Depreciation'),g('Tax expense'))}
            # Original Tally indirect group may contain finance/depreciation; no false separate budget split.
            basis='Full-year ledger-head budget; separate classified expense budgets not inferred from original Tally groups'
        elif legacy:
            br={r[1]:month_number(r[2]) for r in tab.get('Annual budget',{}).get('rows',[]) if len(r)>2 and r[0]==f'{fy}-{fy+1}'}
            budget={k:br.get({'book':'Reconstructed profit','dep':'Depreciation','tax':'Tax expense'}.get(k,label)) for k,_,label in _ANNUAL_LINES};budget['indirect']=mis_add(*(br.get(x) for x in ('Operating expenses','Finance costs','Depreciation','Tax expense')));basis='Full-year summary monthly budget'
    for k,num in [('gross_margin','gross'),('net_margin','book'),('ebitda_margin','ebitda')]:
        actual[k]=mis_div(actual.get(num),sales,100);proj[k]=mis_div(proj.get(num),proj.get('sales'),100);budget[k]=mis_div(budget.get(num),budget.get('sales'),100);av[k]=mis_div(av.get(num),av.get('sales'),100)
    def headmap(m):
        rows=m.get('tables',{}).get('P&L by Tally head',{}).get('rows',[]);out={}
        for r in rows:
            if len(r)>=8 and r[0] in HEAD_ORDER and r[1] not in ('Native group total (not additive)','Group less available ledger detail'):
                out[(str(r[0]),str(r[1]))]=month_number(r[4])
        return out
    hm=[headmap(m) for m in actual_models];annual_head_budget={(str(r[1]),str(r[2])):month_number(r[3]) for r in head_rows if len(r)>=4 and r[0]==f'{fy}-{fy+1}' and r[1] in HEAD_ORDER} if model and head_get(db,model['snapshot'],'monthly') else {}
    keys=set(annual_head_budget)
    for h in hm:keys.update(h)
    detail=[]
    for k in sorted(keys):
        y=mis_add(*(h.get(k) for h in hm)) if hm else None
        ratio=mis_div(y,sales,100);f=y if n==12 else mis_div(y,sales)*proj['sales'] if ratio is not None and proj.get('sales') is not None else None
        detail.append([k[0],k[1],y,ratio,f,annual_head_budget.get(k)])
    return {'prior_tally':prior_values,'heads':detail,'start':start,'end':end,'asof':b,'months':n,'source':source,'actual':actual,'projection':proj,'rates':rates,'budget':budget,'budget_source':basis,'audit':av,'audit_label':audit['end'] if prior else None,'average_sales':mis_div(sales,D(n)),'bridge_gross':mis_sub(actual.get('gross'),mis_sub(mis_add(sales,actual.get('direct_income')),actual.get('cogs'))),'bridge_net':mis_sub(actual.get('book'),mis_sub(mis_add(actual.get('gross'),actual.get('other_income')),actual.get('indirect')))}


def comparative_data(db,company,month,ageing_mode='fifo',cache=None):
    if ageing_mode not in ('fifo','due'):raise ValueError('Invalid ageing mode')
    ms=[month,month_shift(month,-1),month_shift(month,-12)];cache={} if cache is None else cache;data=[load_month(db,company,m,cache) for m in ms];a,b=month_bounds(month);audit=audited_latest(db,company,a) if not any(v is not None for v in data[2]['values'].values()) else None
    get_age=lambda end:fifo_age(db,company,end,cache) if ageing_mode=='fifo' else month_age(db,company,end)
    ages=[get_age(month_bounds(m)[1]) for m in ms];ages.append(get_age(audit['end']) if audit else None)
    return data,ages,audit

def custom_periods(start,end):
    a=datetime.date.fromisoformat(start);b=datetime.date.fromisoformat(end)
    if a>b:raise ValueError('From date must not exceed To date')
    if b>datetime.date.today():raise ValueError('Report end date cannot be in the future')
    length=b-a+datetime.timedelta(days=1)
    # Same number of days immediately preceding selected period; previous-year
    # comparison starts on the anniversary (Feb 29 becomes Feb 28).
    try:y=a.replace(year=a.year-1)
    except ValueError:y=a.replace(year=a.year-1,day=28)
    return [(str(a),str(b)),(str(a-length),str(a-datetime.timedelta(days=1))),(str(y),str(y+length-datetime.timedelta(days=1)))]

def load_exact_period(db,company,a,b,cache):
    row=preferred_exact_snapshot(db,company,a,b)
    data={'month':b[:7],'start':a,'end':b,'source':'Exact period Tally snapshot unavailable','values':{},'ratios':{},'heads':[],'status':'Unavailable','sid':None,'model':None}
    if not row:return data
    sid=row[0]
    if sid not in cache:cache[sid]=comparative_model(db,sid)
    m=cache[sid];v,r,h=month_values(m,monthly_budget_override=False)
    if any(x is not None for x in v.values()):data.update(source='Exact period Tally snapshot',values=v,ratios=r,heads=h,status=m['status'],sid=sid,model=m)
    return data

def custom_comparative_data(db,company,start,end,mode,cache):
    data=[load_exact_period(db,company,a,b,cache) for a,b in custom_periods(start,end)]
    audit=audited_latest(db,company,start) if not data[2]['model'] else None
    get_age=lambda e:fifo_age(db,company,e,cache) if mode=='fifo' else month_age(db,company,e)
    ages=[get_age(d['end']) for d in data]+[get_age(audit['end']) if audit else None]
    return data,ages,audit

def custom_fetch_plan(db,company,start,end,fifo=True):
    dates=set(custom_periods(start,end));base=list(dates)
    e=datetime.date.fromisoformat(end);completed=end[:7] if e.day==calendar.monthrange(e.year,e.month)[1] else month_shift(end[:7],-1)
    # Annual projection only uses completed months. Use existing planner's
    # coverage logic for annual inputs, not its unrelated monthly comparisons.
    ca,cb=month_bounds(completed);f=int(ca[:4])-(int(ca[5:7])<4)
    dates.update([(f'{f}-04-01',cb),(f'{f-1}-04-01',f'{f}-03-31')])
    for a,b in base:
        if a[5:]!='04-01':
            prev=str(datetime.date.fromisoformat(a)-datetime.timedelta(days=1))
            saved=db.execute("SELECT 1 FROM snapshots s WHERE company=? AND end=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=s.id) AND EXISTS(SELECT 1 FROM raw WHERE snapshot=s.id AND kind='ledgers') AND EXISTS(SELECT 1 FROM raw WHERE snapshot=s.id AND kind='stock_summary') LIMIT 1",(company,prev)).fetchone()
            if not saved and not any(e==prev for _,e in dates):dates.add(month_bounds(prev[:7]) if a[8:]=='01' else (prev,prev))
        if fifo:
            d=datetime.date.fromisoformat(b);y=d.year-(d.month<4);first=datetime.date(y,4,1)
            if (d-first).days<181:first=datetime.date(y-1,4,1)
            if not any(ee==b and aa<=str(first) for aa,ee in dates):
                existing=fifo_snapshot(db,company,b)
                if not existing or existing[1]>str(first):dates.add((str(first),b))
    def usable(a,b):
        r=preferred_exact_snapshot(db,company,a,b)
        if not r:return False
        kinds={x[0] for x in db.execute('SELECT kind FROM raw WHERE snapshot=?',(r[0],))}
        missing=set(Connector.KINDS)-kinds
        if not set(CORE_KINDS)<=kinds:return False
        accepted={x[0] for x in db.execute("SELECT ref FROM issues WHERE snapshot=? AND category='Export unavailable'",(r[0],))} if missing else set()
        return not missing or missing<=OPTIONAL_KINDS and missing<=accepted
    return [(a,b) for a,b in sorted(dates,key=lambda p:(p[1],p[0])) if not usable(a,b)]

# Client report only: fixed-order first-page P&L, tabbed workspace, and local interaction.
_MONTHLY_CLIENT_CSS=r'''
*{box-sizing:border-box}html{scroll-behavior:smooth}body{margin:0;background:#f1f5f9;color:#1e293b;font:14px 'Segoe UI',Arial,sans-serif}header{background:#0f2440;color:white;padding:22px 32px;border-bottom:4px solid #2563eb}header small{font-weight:700;letter-spacing:.09em;color:#bfdbfe}header h1{margin:6px 0;font-size:27px}header p{margin:0;color:#dbeafe}main{max-width:1540px;margin:auto;padding:22px}h2{font-size:21px;margin:0 0 12px;color:#0f2440}h3{font-size:15px;color:#0f2440;margin:15px 0 9px}p{margin:8px 0;line-height:1.5}a{color:#1d4ed8}a:hover{text-decoration:none}button,.period-link{font:inherit;background:white;border:1px solid #cbd5e1;color:#1d4ed8;padding:8px 12px;border-radius:6px;cursor:pointer}button:hover,.period-link:hover{background:#eff6ff}button:focus-visible,a:focus-visible,th:focus-visible{outline:2px solid #2563eb;outline-offset:2px}.front,section{background:white;border:1px solid #dbe3ee;border-radius:9px;padding:19px;margin-bottom:18px;min-width:0}.notice{background:#fff7ed;color:#92400e;border-left:4px solid #d97706;padding:9px 12px;margin-bottom:12px}.kpis{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:10px;margin:12px 0 18px}.kpi{display:block;border:1px solid #dbeafe;background:#f8fafc;padding:14px;border-radius:7px;color:#0f2440;text-decoration:none}.kpi small{display:block;color:#64748b}.kpi strong{font-size:24px;display:block;margin:6px 0;color:#0f2440}.kpi span{font-size:11px;color:#2563eb}.sectionbar{display:flex;align-items:center;justify-content:space-between;gap:10px;margin-bottom:8px}.sectionbar h2{margin:0}.tablewrap{overflow:auto;max-width:100%;margin-bottom:10px}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums;font-size:13px}thead th{background:#0f2440;color:#fff;font-weight:600;text-align:right;white-space:normal}thead th:first-child{text-align:left}td,th{padding:8px 10px;border-bottom:1px solid #e2e8f0}tbody th{text-align:left;font-weight:500;min-width:150px}tbody tr:nth-child(even){background:#f8fafc}tbody tr:hover{background:#eff6ff}.num{text-align:right;white-space:nowrap}.num a{font-weight:500;text-decoration:none;border-bottom:1px dotted #93c5fd}.num a:hover{border-bottom:1px solid #2563eb}.emph{background:#e8effa!important;font-weight:700}.emph th,.emph a{font-weight:700}.note{font-size:12px;color:#526478}.caution{background:#fff7ed;border-left:3px solid #d97706;padding:8px 10px}.workspace{display:grid;grid-template-columns:235px minmax(0,1fr);gap:18px;align-items:start;scroll-margin-top:10px}.workspace nav{position:sticky;top:12px;display:flex;flex-direction:column;gap:5px;max-height:86vh;overflow:auto;background:#fff;border:1px solid #dbe3ee;border-radius:9px;padding:12px}.navtitle{font-size:11px;color:#64748b;letter-spacing:.1em;font-weight:700;padding:7px}.workspace nav a{border:1px solid #e2e8f0;border-radius:5px;padding:9px 11px;text-decoration:none;font-weight:500;line-height:1.35}.workspace nav a.active{background:#2563eb;color:white;border-color:#2563eb}.panels{min-width:0}.panels section{min-height:280px}.panels section[hidden],article[hidden],tr[hidden]{display:none}.panels .tablewrap{max-height:66vh}.panels thead th{position:sticky;top:0;z-index:1;cursor:pointer}.panels thead th[aria-sort=ascending]:after{content:' ▲'}.panels thead th[aria-sort=descending]:after{content:' ▼'}.table-tools{display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin:7px 0}.table-tools input{font:inherit;border:1px solid #cbd5e1;border-radius:5px;padding:8px;min-width:210px}.table-tools span{font-size:11px;color:#64748b}.period-links{display:flex;flex-wrap:wrap;gap:8px;margin-bottom:12px}.period-link{text-decoration:none}.period-link.active{background:#2563eb;color:#fff}.party-period{scroll-margin-top:12px}.selected-age{background:#dbeafe!important;color:#0f2440!important}.pinned{font-weight:bold}.chartgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:14px}.chartbox{background:#fff;border:1px solid #dbeafe;border-radius:8px;padding:9px;min-width:0;margin:0}.chartbox button{font-size:12px;padding:5px 8px;margin:2px}.chartbox button[aria-pressed=false]{opacity:.48}.abchart{width:100%;height:auto;display:block}.charttip{min-height:22px;font-size:12px;color:#475569;padding:3px}.chartbox [data-tip]{cursor:pointer}.chartbox [data-tip]:hover,.chartbox [data-tip]:focus{stroke:#0f2440;stroke-width:2}.back{display:inline-block;margin-top:12px;font-size:12px}footer{text-align:center;color:#64748b;padding:14px}#summary .tablewrap{max-height:none}#summary tbody th{min-width:230px}#summary td,#summary th{padding:5px 8px}.agefront table{max-width:100%}.dashboard-charts{margin-bottom:20px}article{margin-bottom:15px}.panels #details article{scroll-margin-top:16px}
@media(max-width:1000px){.chartgrid{grid-template-columns:1fr}.workspace{grid-template-columns:200px minmax(0,1fr)}}@media(max-width:740px){header{padding:18px}main{padding:9px}.kpis{grid-template-columns:repeat(2,minmax(0,1fr))}.workspace{display:block}.workspace nav{position:static;max-height:240px;margin-bottom:12px}.front,section{padding:12px}.sectionbar{align-items:flex-start}.sectionbar button{font-size:11px}}
@page{size:A4 landscape;margin:10mm}@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}body,main,.front,section{background:white;margin:0;padding:0;border:none;max-width:none}header{background:white;color:#0f2440;padding:0 0 5px;border-bottom:1px solid #2563eb}header small,header p{color:#475569}header h1{font-size:19px;margin:3px 0}.workspace{display:block}nav,button,.table-tools,.period-links,.back,.charttip,.kpi span,.dashboard-charts{display:none!important}.panels section[hidden]{display:block!important}.panels article[hidden]{display:block!important}tr[hidden]{display:table-row!important}.panels section{min-height:0;break-before:page}.panels #details,.panels #profitability{display:none!important}#summary{break-after:page;font-size:10px}#summary .kpis{margin:5px 0;gap:5px}#summary .kpi{padding:5px}#summary .kpi strong{font-size:15px;margin:2px 0}#summary .notice{padding:3px;margin:4px 0}#summary h2{font-size:14px}#summary td,#summary th{padding:2px 5px;font-size:9px;line-height:1.16}#summary .note{font-size:9px;line-height:1.2}.agefront{break-after:page}h2{font-size:16px;margin:6px 0}.tablewrap,.panels .tablewrap{overflow:visible;max-height:none;margin-bottom:6px}.panels thead th{position:static}thead{display:table-header-group}td,th{font-size:10px;padding:4px 5px}tr{break-inside:avoid}.chartgrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr))}.chartbox{break-inside:avoid}.chartbox [data-series]{display:inline!important}a{color:inherit;text-decoration:none!important}body.printone .front:not(.printing),body.printone .panels section:not(.printing),body.printone footer{display:none!important}body.printone .panels section.printing{display:block!important;break-before:auto}body.printone .front.printing{break-after:auto}body.printone .workspace{display:block}body.printone #summary.printing{display:block!important}#annual td,#annual th{font-size:9px}.selected-age{background:inherit!important;color:inherit!important}}
'''
_MONTHLY_CLIENT_CSS+=r'''
.print-identity{display:none}.bs-subheading th{background:#eaf0f8;color:#0f2440;font-weight:700}.statement-heading{background:#edf3fb;border-left:3px solid #2563eb;padding:8px 11px;margin:15px 0 8px}.pl-head{scroll-margin-top:12px}.comment-grid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}.comment-field{min-width:0;border:1px solid #dbe3ee;background:#f8fafc;border-radius:8px;padding:14px}.comment-field label{display:block;color:#0f2440;font-weight:600;margin-bottom:8px}.comment-field textarea{width:100%;min-height:150px;resize:vertical;font:inherit;line-height:1.5;padding:10px;background:#fff;color:#1e293b;border:1px solid #cbd5e1;border-radius:5px}.comment-print{display:none;white-space:pre-wrap;overflow-wrap:anywhere}.comment-actions{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin-top:12px}.pnl-notes{margin:12px 0 10px;break-inside:avoid}.pnl-note-actions{margin:7px 0 0}.summary-page h2{color:#0f2440}@media(max-width:740px){.comment-grid{grid-template-columns:1fr}}
@media print{#summary{break-after:auto}#summary td,#summary th{font-size:11px;padding:2px 5px;line-height:1.12}#summary .note{font-size:10px}.print-identity{display:block;color:#475569;font-size:10px;margin:0 0 9px;font-weight:600}#age-summary,#ratio-summary{break-before:page;break-after:auto}.summary-page{break-inside:avoid}.summary-page .tablewrap{break-inside:avoid}#age-summary td,#age-summary th{padding:4px 6px;font-size:11px}#ratio-summary td,#ratio-summary th{padding:2.5px 5px;font-size:11px;line-height:1.13}#ratio-summary tbody th{min-width:190px}#ratio-summary .note{font-size:10px;line-height:1.2}#ratio-summary h2{font-size:15px}body.printone .panels #ratios.printing,body.printone .panels #profitability.printing,body.printone .panels #details.printing{display:block!important}body.printsummary .workspace,body.printsummary .front:not(.summary-page),body.printsummary footer{display:none!important}body.printsummary #ratio-summary{break-after:auto}.comment-boxes{break-before:page}.comment-field textarea,.comment-actions{display:none!important}.comment-print{display:block;min-height:60px;font-size:11px}.comment-field{break-inside:auto;border:1px solid #dbe3ee;background:#fff}.comment-grid{display:block}.comment-field+.comment-field{margin-top:12px}.comment-field label{break-after:avoid}.pnl-notes{break-inside:avoid;margin:8px 0;padding:8px}.pnl-notes .comment-print{min-height:24px;font-size:10px;line-height:1.25}.pnl-note-actions{display:none!important}body.printone #comments.printing{break-before:auto}.statement-heading{break-after:avoid}.pl-head{break-inside:avoid}.pl-head .tablewrap{break-inside:auto}.panels #position .tablewrap{break-inside:avoid}.panels #working-capital .tablewrap{break-inside:avoid}}
'''
_MONTHLY_CLIENT_JS=r'''
(()=>{
const $=(s,r=document)=>r.querySelector(s), $$=(s,r=document)=>Array.from(r.querySelectorAll(s));
const panels=$$('.panels > section'), nav=$$('.workspace nav [data-panel]');
function show(target,scroll=true,agecol=null){
 let el=document.getElementById(target);if(!el)return;
 const section=el.closest('.panels > section');
 if(section){panels.forEach(p=>p.hidden=p!==section);nav.forEach(a=>{const active=a.dataset.panel===section.id;a.classList.toggle('active',active);if(active)a.setAttribute('aria-current','page');else a.removeAttribute('aria-current')});
 if(section.id==='details'){const articles=$$('article',section);articles.forEach(a=>a.hidden=el!==section&&a!==el.closest('article'))}
 const periods=$$('.party-period',section);if(periods.length){let chosen=el.closest('.party-period')||periods[0];periods.forEach(p=>p.hidden=p!==chosen);$$('.period-link',section).forEach(a=>a.classList.toggle('active',a.hash==='#'+chosen.id));$$('.selected-age',section).forEach(c=>c.classList.remove('selected-age'));if(agecol!==null){$$('input[type=search]',chosen).forEach(x=>{x.value='';x.dispatchEvent(new Event('input'))});$$('tr',chosen).forEach(row=>{if(row.cells[agecol])row.cells[agecol].classList.add('selected-age')})}if(el===section)el=chosen;}
 if(scroll)el.scrollIntoView({behavior:'smooth',block:'start'});
 }else if(scroll)el.scrollIntoView({behavior:'smooth',block:'start'});
}
show('position',false);if(location.hash&&location.hash!=='#top')show(location.hash.slice(1),false);
document.addEventListener('click',e=>{const a=e.target.closest('a[href^="#"]');if(!a)return;const id=a.hash.slice(1);if(!document.getElementById(id))return;e.preventDefault();if(location.hash!==a.hash){try{history.pushState(null,'',a.hash)}catch(_){}}show(id,true,a.dataset.agecol===undefined?null:Number(a.dataset.agecol));});
window.addEventListener('popstate',()=>show(location.hash.slice(1)||'top'));
// Separate controls per table; never reorder accounting subtotals on the P&L bridge.
$$('.panels .tablewrap').forEach(w=>{const t=$('table',w),body=t&&t.tBodies[0];if(!body)return;const section=w.closest('section');if(['profitability','details','position','working-capital'].includes(section.id)||w.closest('#pl-trading,#pl-earnings,#pl-inventory'))return;
 const controls=document.createElement('div');controls.className='table-tools';const search=document.createElement('input');search.type='search';search.placeholder='Search this table…';search.setAttribute('aria-label','Search this table');const status=document.createElement('span');controls.append(search,status);w.before(controls);
 function filter(){const q=search.value.trim().toLocaleLowerCase();let n=0;Array.from(body.rows).forEach(r=>{r.hidden=!r.classList.contains('pinned')&&!r.textContent.toLocaleLowerCase().includes(q);if(!r.hidden&&!r.classList.contains('pinned'))n++});status.textContent=n+' rows shown'}search.addEventListener('input',filter);filter();
 $$('.panels thead th',t).forEach((h,i)=>{h.tabIndex=0;h.title='Sort this column';let asc=true;const sort=()=>{const rows=Array.from(body.rows),normal=rows.filter(r=>!r.classList.contains('pinned')),pinned=rows.filter(r=>r.classList.contains('pinned'));function val(x){const v=x.cells[i]?.textContent.trim()||'';const z=v.replace(/,/g,'').replace('−','-');return [v,z!==''&&z!=='—'&&Number.isFinite(Number(z))?Number(z):null]}
 normal.sort((a,b)=>{const [x,n]=val(a),[y,m]=val(b);if(x==='—'||y==='—')return x===y?0:x==='—'?1:-1;return (n!==null&&m!==null?n-m:x.localeCompare(y,undefined,{numeric:true}))*(asc?1:-1)});normal.concat(pinned).forEach(r=>body.append(r));$$('thead th',t).forEach(th=>th.removeAttribute('aria-sort'));h.setAttribute('aria-sort',asc?'ascending':'descending');asc=!asc;filter()};h.onclick=sort;h.onkeydown=e=>{if(e.key==='Enter'||e.key===' '){e.preventDefault();sort()}}});});
$$('[data-print]').forEach(b=>b.onclick=()=>{const el=document.getElementById(b.dataset.print);if(!el)return;if(el.id==='summary'){document.body.classList.add('printsummary')}else{document.body.classList.add('printone');el.classList.add('printing')}window.print()});window.addEventListener('afterprint',()=>{document.body.classList.remove('printone','printsummary');$$('.printing').forEach(x=>x.classList.remove('printing'))});
const commentKeys=['ca','management'];function syncComments(){commentKeys.forEach(k=>{const t=document.getElementById('comment-'+k),p=document.getElementById('print-'+k);if(t&&p)p.textContent=t.value||'No comments supplied.'})}
commentKeys.forEach(k=>document.getElementById('comment-'+k)?.addEventListener('input',syncComments));
const pnlNoteInput=document.getElementById('pnl-note');function syncPnlNote(){const p=document.getElementById('print-pnl-note');if(p)p.textContent=(pnlNoteInput?.value||'').trim()||'No notes supplied.'}
pnlNoteInput?.addEventListener('input',syncPnlNote);window.addEventListener('beforeprint',()=>{syncComments();syncPnlNote()});syncComments();syncPnlNote();
function saveReportCopy(){syncComments();syncPnlNote();const copy=document.documentElement.cloneNode(true);commentKeys.forEach(k=>{const t=copy.querySelector('#comment-'+k),live=document.getElementById('comment-'+k);if(t&&live)t.textContent=live.value});const noteCopy=copy.querySelector('#pnl-note');if(noteCopy)noteCopy.textContent=pnlNoteInput?.value||'';const notePrint=copy.querySelector('#print-pnl-note');if(notePrint)notePrint.textContent=(pnlNoteInput?.value||'').trim()||'No notes supplied.';copy.querySelector('body').classList.remove('printone','printsummary');copy.querySelectorAll('.printing').forEach(x=>x.classList.remove('printing'));copy.querySelectorAll('.table-tools').forEach(x=>x.remove());copy.querySelectorAll('tr[hidden]').forEach(x=>x.removeAttribute('hidden'));const blob=new Blob(['<!doctype html>'+copy.outerHTML],{type:'text/html;charset=utf-8'}),url=URL.createObjectURL(blob),a=document.createElement('a');a.href=url;a.download='FIMS-monthly-with-notes-and-comments.html';document.body.append(a);a.click();a.remove();setTimeout(()=>URL.revokeObjectURL(url),3000);const status=document.getElementById('comment-status');if(status)status.textContent='A new HTML copy with the current P&L notes and CA/management comments has been requested. Keep it confidential.'}
const saveComments=document.getElementById('save-comments-copy');if(saveComments)saveComments.onclick=saveReportCopy;
$$('.chartbox').forEach(b=>{$$('[data-tip]',b).forEach(el=>{const f=()=>{const t=$('.charttip',b);if(t)t.textContent=el.dataset.tip};el.onmouseenter=f;el.onfocus=f;el.onclick=f;el.onkeydown=e=>{if(e.key==='Enter')f()}});$$('[data-toggle]',b).forEach(x=>x.onclick=()=>{const on=x.getAttribute('aria-pressed')!=='true';x.setAttribute('aria-pressed',String(on));$$('[data-series]',b).forEach(el=>{if(el.dataset.series===x.dataset.toggle)el.style.display=on?'':'none'})})});
})();
'''

def comparative_html(db,company,month,include_parties=False,ageing_mode='fifo',*,period=None):
    cache={}
    if period:
        a,b=period;data,ages,audit=custom_comparative_data(db,company,a,b,ageing_mode,cache)
        month=b[:7]
    else:
        data,ages,audit=comparative_data(db,company,month,ageing_mode,cache);a,b=month_bounds(month)
    cur,prev,prior=data;E=lambda x:html.escape(str(x),quote=True)
    fifo=ageing_mode=='fifo';age_buckets=_FIFO_BUCKETS[:6] if fifo else _AGE_BUCKETS[:5];age_total='Total outstanding' if fifo else 'Total open bills';age_caption='FIFO transaction-date ageing (estimated)' if fifo else 'Verified contractual due-date ageing'
    completed=month if not period or b==month_bounds(month)[1] else month_shift(month,-1)
    annual=annual_projection(db,company,completed,cache)
    if period and b[5:7]=='04' and completed[5:7]=='03':
        fy=int(b[:4]);annual={**annual,'start':f'{fy}-04-01','end':f'{fy+1}-03-31','months':0,'source':'No completed month in current financial year; annual projection unavailable.','actual':{},'projection':{},'rates':{},'budget':{},'audit':{},'prior_tally':{},'heads':[],'audit_label':None,'budget_source':'No current-year projection basis','average_sales':None,'bridge_gross':None,'bridge_net':None}
    report_period_key=a+' to '+b if period else month
    comments=monthly_meta(db,company,'comments',report_period_key) or {}
    pnl_notes_record=monthly_meta(db,company,'pnl_notes',report_period_key) or {}
    if isinstance(pnl_notes_record,dict):
        pnl_note_text=str(pnl_notes_record.get('text') or '')
    else:
        # Backward-compatible handling if an earlier build stored plain text.
        pnl_note_text=str(pnl_notes_record or '')
    def fmt(v,unit='INR',delta=False):
        if v is None:return '—'
        x=month_number(v)
        if x is None:return '—'
        if unit=='INR':x/=D(100000)
        x=x.quantize(D('1') if unit=='units' else D('.01'));x=abs(x) if x==0 else x
        return (('+' if x>0 else '') if delta else '')+format(x,',.0f' if unit=='units' else ',.2f')
    def cell(v,unit='INR',target=None,delta=False,agecol=None):
        text=E(fmt(v,unit,delta));attr=f' data-agecol="{agecol}"' if agecol is not None else ''
        return '<td class="num">'+(f'<a href="#{target}"{attr}>{text}</a>' if target and v is not None else text)+'</td>'
    def table(headers,rows):return '<div class="tablewrap"><table><thead><tr>'+''.join('<th>'+E(x)+'</th>' for x in headers)+'</tr></thead><tbody>'+''.join(rows)+'</tbody></table></div>'
    def tr(name,cells,cls='',target=None):return f'<tr class="{cls}"><th scope="row">'+(f'<a href="#{target}">{E(name)}</a>' if target else E(name))+'</th>'+''.join(cells)+'</tr>'
    def label(m):return datetime.date.fromisoformat(m+'-01').strftime('%b %Y')
    def period_label(d):return (datetime.date.fromisoformat(d['start']).strftime('%d %b %y')+' – '+datetime.date.fromisoformat(d['end']).strftime('%d %b %y')) if period else label(d['month'])
    report_label=period_label(cur)
    report_title='Custom-period management report' if period else 'Monthly management report'
    def av(k):
        if not audit:return None
        v=audit.get('values',{});
        if k=='funds_total':return mis_add(month_number(v.get('capital')),month_number(v.get('liabs')))
        alias={'calc_ebit':'operating','calc_pbt':'pbt','calc_ebitda':'ebitda','stock_close':'inventory'}
        value=month_number(v.get(k));value=value if value is not None else month_number(v.get(alias.get(k,'')))
        return mis_div(month_number(v.get('book')),month_number(v.get('sales')),100) if k=='net_margin' and value is None else value
    def material(k):
        return any(d['values'].get(k) is not None and abs(d['values'][k])>D('.01') for d in data)
    def same(k,j):
        return all(d['values'].get(k) is not None and d['values'].get(j) is not None and abs(d['values'][k]-d['values'][j])<=D('.01') for d in data if d.get('model')) and any(d.get('model') for d in data)
    pl_spec=[r for r in _MONTH_PL if not (r[0]=='gross_calc' and same('gross_calc','gross')) and not (r[0] in ('gross_reclass','mgross') and same('mgross','gross')) and not (r[0]=='profit_gap' and not material('profit_gap'))]
    # If component net matches book exactly, retain the book line as the calculated closing subtotal.
    if same('calc_net','book'):pl_spec=[r for r in pl_spec if r[0]!='calc_net']
    head_ids={'Sales':'pl-sales','Direct income':'pl-direct-income','Purchases':'pl-purchases','Direct costs':'pl-direct-costs','Other income':'pl-other-income','Operating expenses':'pl-operating-expenses','Depreciation':'pl-depreciation','Finance costs':'pl-finance-costs','Tax expense':'pl-tax-expense'}
    pl_targets={'sales':'pl-sales','stock_open':'pl-inventory','stock_close':'pl-inventory','purchases':'pl-purchases','direct_expense':'pl-direct-costs','direct_income':'pl-direct-income','other_income':'pl-other-income','opex':'pl-operating-expenses','dep':'pl-depreciation','finance':'pl-finance-costs','tax':'pl-tax-expense','cogs':'pl-trading','gross':'pl-trading','gross_calc':'pl-trading','gross_margin':'pl-trading','gross_reclass':'pl-earnings','mgross':'pl-earnings','calc_ebitda':'pl-earnings','calc_ebit':'pl-earnings','calc_pbt':'pl-earnings','calc_net':'pl-earnings','book':'pl-earnings','net_margin':'pl-earnings','profit_gap':'pl-earnings'}
    def compare_rows(spec,stock=False,detail=False):
        rows=[]
        for k,title,_ in spec:
            unit='%' if k in _MONTH_PERCENT else 'units' if k=='units' else 'INR';vs=[d['values'].get(k) for d in data];target=('metric-'+k if detail else pl_targets.get(k,'metric-'+k))
            targets=[age_target(i,'debtor' if k=='debtors' else 'creditor') if k in ('debtors','creditors') and ages[i] else (None if detail else target) for i in range(3)]
            rows.append(tr(title,[cell(vs[0],unit,targets[0]),cell(vs[1],unit,targets[1]),cell(mis_sub(vs[0],vs[1]),unit,delta=True),cell(vs[2],unit,targets[2]),cell(mis_sub(vs[0],vs[2]),unit,delta=True),cell(av(k),unit,None if detail else target)]+([cell(mis_sub(vs[0],av(k)),unit,delta=True)] if stock else []),'emph' if k in _MONTH_EMPH or k in ('funds_total','assets','ca','cl','liabs') else '',pl_targets.get(k) if not detail else None))
        return rows
    ah='Audited FY / as at '+audit['end'] if audit else 'Audited reference'
    hdr=['Metric',report_label,period_label(prev),'Prior period Δ' if period else 'MoM Δ',period_label(prior),'Prior year Δ' if period else 'YoY Δ',ah]
    def agevalue(i,side,k):return ages[i]['buckets'][side].get('Total open bills' if k==age_total else k) if ages[i] else None
    def age_target(i,side):return ('receivables' if side=='debtor' else 'payables')+'-period-'+str(i)
    def age_cell(i,side,k):
        col=age_buckets.index(k)+1 if k in age_buckets else len(age_buckets)+1 if k==age_total else None
        return cell(agevalue(i,side,k),target=age_target(i,side) if ages[i] else None,agecol=col)
    def age_remainder(i,side):
        if not ages[i]:return None
        total=agevalue(i,side,age_total);known=mis_add(*(agevalue(i,side,k) for k in age_buckets));return mis_sub(total,known)
    def age_note(i,side):
        if not ages[i]:return ''
        r=age_remainder(i,side);fa=ages[i];control=fa.get('controls',{}).get(side);total=agevalue(i,side,age_total)
        gap=mis_sub(control,total)
        if (r is not None and abs(r)>D('.01')) or (gap is not None and abs(gap)>D('.01')):
            return '<p class="note caution">Age-wise allocation is incomplete for this balance.'+(' Amount not allocated to dated bands: ₹'+E(fmt(r))+' L.' if r is not None and abs(r)>D('.01') else '')+(' Reported trade balance: ₹'+E(fmt(control))+' L.' if gap is not None and abs(gap)>D('.01') else '')+' Contact your CA for clarification.</p>'
        return ''
    ageing=[]
    for side in ('debtor','creditor'):
        for k in age_buckets+[age_total]+([] if fifo else ['Overdue']):
            vs=[agevalue(i,side,k) for i in range(3)];ageing.append(tr(side.title()+' · '+k,[age_cell(0,side,k),age_cell(1,side,k),cell(mis_sub(vs[0],vs[1]),delta=True),age_cell(2,side,k),cell(mis_sub(vs[0],vs[2]),delta=True),age_cell(3,side,k),cell(mis_sub(vs[0],agevalue(3,side,k)),delta=True)],'emph' if k in ('Overdue',age_total) else ''))
    summary_age=[tr(k,[age_cell(i,side,k) for i in range(3) for side in ('debtor','creditor')],'emph' if k==age_total else '') for k in age_buckets+[age_total]]
    def card(n,v,target):return f'<a class="kpi" href="#{target}"><small>{E(n)}</small><strong>{E(fmt(v))}'+(' L' if v is not None else '')+'</strong><span>View schedule ›</span></a>'
    kpis=''.join([card('Net sales',cur['values'].get('sales'),'pl-sales'),card('Book profit',cur['values'].get('book'),'pl-earnings'),card('Outstanding debtors' if fifo else 'Overdue debtors',agevalue(0,'debtor',age_total if fifo else 'Overdue'),age_target(0,'debtor') if ages[0] else 'receivables'),card('Outstanding creditors' if fifo else 'Overdue creditors',agevalue(0,'creditor',age_total if fifo else 'Overdue'),age_target(0,'creditor') if ages[0] else 'payables')])
    sources='; '.join(period_label(d)+': '+d['source'] for d in data)
    notes=[]
    if not cur['model']:notes.append('Import the exact selected period to obtain profit, stock and balance-sheet ratios.')
    if not prior['model']:notes.append('Prior-year exact comparison snapshot unavailable. Tally history takes priority. Audited annual reference is used only if no usable prior-year comparison data is saved; failed extraction is not proof of absence.')
    if ages[0] and fifo:
        fa=ages[0];notes.append('FIFO ageing is estimated from dated ledger movements, not agreed bill allocations or overdue dates. History begins '+fa['start']+'.')
        for k in ('More than 180 days',):
            notes.append(k+': debtors ₹'+fmt(agevalue(0,'debtor',k))+' L; creditors ₹'+fmt(agevalue(0,'creditor',k))+' L.')
    elif ages[0]:
        notes.append('Follow up on ₹'+fmt(agevalue(0,'debtor','Overdue'))+' L in overdue receivables; supplier bills due today through the next seven days: ₹'+fmt(ages[0]['next7'])+' L.')
        for side,k in [('debtor','debtors'),('creditor','creditors')]:
            v=cur['values'].get(k);diff=mis_sub(agevalue(0,side,age_total),v)
            if diff is not None and abs(diff)>D('.01'):notes.append(side.title()+' ageing coverage differs from the reported trade balance; consult your CA.')
    else:notes.append('Ageing unavailable: fetch historical Tally vouchers ending on the selected date.' if fifo else 'Verified bill-wise ageing not available; import outstanding CSV for this date.')
    if annual['average_sales'] is None:notes.append('Annual projection requires full FY-to-date sales coverage; fetch YTD from the report centre.')
    elif annual['source'].startswith('Indicative'):notes.append('Annual sales projection is indicative only; exact YTD P&L is not available.')
    if cur['values'].get('book') is None:notes.append('Book profit unavailable; review native P&L and monetary stock valuation.')
    if audit:notes.append('Audited reference period: '+audit['start']+' to '+audit['end']+'; verified separately by CA.')
    sv=cur['values'].get('sales');pv=prev['values'].get('sales');growth=mis_div(mis_sub(sv,pv),abs(pv),100) if pv is not None else None
    if growth is not None:notes.append(('Sales change versus preceding equal-length period: ' if period else 'Sales month-on-month change: ')+fmt(growth,'%',True)+'%; verify comparable source coverage.')
    rr=cur['ratios'].get('Operating expense ratio') or cur['ratios'].get('Operating expense / sales')
    if rr and rr['value']>100:notes.append('Operating expenses exceed mapped period sales; review gross profit and cost base before decisions.')
    if ages[0] and fifo:
        for side in ('debtor','creditor'):
            ps=sorted((sum(v.values(),D(0)) for k,v in ages[0]['parties'][side].items() if not k.startswith('(Unallocated')),reverse=True)
            total=agevalue(0,side,age_total);share=mis_div(ps[0],total,100) if ps else None
            if share is not None and share>=25:notes.append(side.title()+' concentration: largest party '+fmt(share,'%')+'% of gross outstanding.')
    if not prev['model']:notes.append('Previous comparison period exact snapshot unavailable; comparative balances and ratios may be missing.')
    count=sum(1 for _,k,_ in _CLIENT_PRIMARY if cur['ratios'].get(k,{}).get('value') is not None)
    notes.append(f'Ratio coverage: {count}/{len(_CLIENT_PRIMARY)} available; absent measures require source data.')
    notes.append('All current Tally figures are provisional. Missing data is shown as —; consult your CA before relying on estimates.')
    noteshtml='<ul>'+''.join('<li>'+E(n)+'</li>' for n in notes)+'</ul>'
    parts=[]
    def section(id,title,body):parts.append((id,title,f'<section id="{id}"><div class="sectionbar"><h2>{E(title)}</h2><button class="printpart" data-print="{id}">Print / PDF section</button></div>{body}<a class="back" href="#top">Back to summary ↑</a></section>'))
    bsmap={r[0]:r for r in _BS_DETAIL};bs_headers=hdr+['Δ vs audited date']
    def bs_group(title,groups):
        rows=[]
        for group,keys in groups:
            if group:rows.append('<tr class="bs-subheading"><th colspan="8">'+E(group)+'</th></tr>')
            rows.extend(compare_rows([bsmap[k] for k in keys],True,True))
        return '<h3 class="statement-heading">'+E(title)+'</h3>'+table(bs_headers,rows)
    bs_body=bs_group('I. Owners’ funds and liabilities', [('Capital and retained funds',['capital']),('Non-current liabilities',['long_debt','long_other']),('Current liabilities',['short_debt','overdraft','creditors','customer_adv','stat_credit','other_cl','cl']),('Other funding and totals',['debt_maturity','suspense_cr','liabs','funds_total'])])
    bs_body+=bs_group('II. Assets and investments',[('Non-current assets',['fixed','other_nca']),('Investments',['investments']),('Current assets',['inventory','debtors','supplier_adv','cash','stat_debit','other_ca','ca']),('Other assets pending classification',['suspense_dr']),('', ['assets'])])
    # Never force an unreconciled source to balance; show provisional note only when needed.
    gaps=[mis_sub(d['values'].get('assets'),d['values'].get('funds_total')) for d in data]
    if any(g is not None and abs(g)>D('.01') for g in gaps):bs_body+='<p class="notice">Balance sheet difference (assets less owners’ funds and liabilities, INR lakh): '+E(' · '.join(period_label(d)+': '+fmt(g) for d,g in zip(data,gaps) if g is not None and abs(g)>D('.01')))+'. Review source balances; no balancing amount has been inserted.</p>'
    bs_body+='<p class="note">Management presentation inspired by the ICAI non-corporate entity balance-sheet structure, not a statutory financial statement. Subtotals are calculated from the displayed gross components. Native Tally controls are retained in the internal working; gross presentation can differ from net Tally presentation. Suspense balances, if any, are separately shown pending classification. Investments and borrowings awaiting maturity classification are not assumed to be current or non-current. Amounts as at each comparison end date. Totals use unrounded amounts.</p>'
    section('position','Balance sheet',bs_body)
    wc_spec=_MONTH_BS[:8]+[_MONTH_BS[-1],('credit_sales','Credit sales (voucher estimate)',''),('credit_purchases','Credit purchases (voucher estimate)','')]
    wc_rows=compare_rows(wc_spec,True,True)
    for k,n in [('operating_cycle','Operating cycle (days)'),('cash_cycle','Cash conversion cycle (days)')]:
        vs=[d['values'].get(k) for d in data];wc_rows.append(tr(n,[cell(vs[0],'days'),cell(vs[1],'days'),cell(mis_sub(vs[0],vs[1]),'days',delta=True),cell(vs[2],'days'),cell(mis_sub(vs[0],vs[2]),'days',delta=True),cell(None,'days'),cell(None,'days')]))
    section('working-capital','Working capital analysis',table(bs_headers,wc_rows)+'<p class="note">Gross advances are separate from trade balances. Credit turnover is estimated from vouchers; liquidity depends on recoverability and the maturity of borrowings.</p><p><a href="#receivables">Receivable analysis ›</a> · <a href="#payables">Payable analysis ›</a></p>')
    ratios=[]
    for cat,key,title in _CLIENT_PRIMARY:
        rr=[d['ratios'].get(key) for d in data];unit=next((r['unit'] for r in rr if r),'%' if cat in ('Profitability','Returns') else 'days' if key in ('DSO','DPO','Inventory holding days','Operating cycle','Cash conversion cycle') else 'INR' if key=='Net working capital' else 'x');vs=[r['value'] if r else None for r in rr];comparable=lambda i:rr[0] and rr[i] and rr[0]['basis']==rr[i]['basis'] and rr[0]['unit']==rr[i]['unit'];change=lambda i:mis_sub(vs[0],vs[i]) if comparable(i) and key not in ('Inventory turnover','Debtor turnover','Creditor turnover','Asset turnover','ROCE','ROA','Return on partners capital') else None
        ar=audit.get('ratios',{}).get(key) if audit else None
        ratios.append(tr(cat+' · '+title+' ('+str(unit)+')'+(' · proxy/estimate' if any(r and r['basis']!='reported basis' for r in rr) else ''),[cell(vs[0],unit,'ratio-'+str(len(ratios))),cell(vs[1],unit,'ratio-'+str(len(ratios))),cell(change(1),unit,delta=True),cell(vs[2],unit,'ratio-'+str(len(ratios))),cell(change(2),unit,delta=True),cell(month_number(ar),unit),cell(mis_sub(vs[0],month_number(ar)),unit,delta=True) if key in ('Current ratio','Cash ratio','Net working capital','Debt to assets') and rr[0] and rr[0]['basis']=='reported basis' else cell(None,unit)]))
    section('ratios','Ratio analysis',table(hdr+['Δ vs audited date'],ratios)+'<p class="note">Period-based returns and turnover are not annualised; raw values are shown without changes. Estimated and reported-basis measures are not mixed for variance. Audited ratio references are entered or derived from verified audited figures. Audit-date changes are shown only for comparable point-in-time measures; annual flow ratios are references only.</p>')
    section('ageing','Comparative ageing analysis',table(hdr+['Δ vs audited date'],ageing)+''.join(age_note(i,s) for i in range(4) for s in ('debtor','creditor'))+'<p class="note">'+E('FIFO estimates transaction age, not contractual overdue days. Select any value to view party details for that date.' if fifo else 'Verified contractual due-date ageing. Select any value to view party details for that date.')+'</p>')
    # Technical coverage remains in fifo_age / internal Excel. Client view shows dated bands only.
    for side in ('debtor','creditor'):
        blocks=[];section_id='receivables' if side=='debtor' else 'payables';title='Receivable analysis' if side=='debtor' else 'Payable analysis'
        dates=[d['end'] if period else month_bounds(d['month'])[1] for d in data]+([audit['end']] if audit else [])
        for i,dt in enumerate(dates):
            target=age_target(i,side);fa=ages[i]
            if not fa:
                blocks.append(f'<article id="{target}"><h3>{E(dt)}</h3><p>Ageing not available for this date.</p></article>');continue
            party_rows=[];parties=sorted(fa['parties'][side].items(),key=lambda x:(-sum(x[1].values(),D(0)),x[0]))
            for j,(party,buckets) in enumerate(parties,1):
                if party=='(Unallocated native group balance)':continue
                n=party if include_parties else side.title()+' '+str(j)
                party_rows.append(tr(n,[cell(buckets.get(k)) for k in age_buckets]+[cell(sum(buckets.values(),D(0)))]))
            sums=[agevalue(i,side,k) for k in age_buckets];total=agevalue(i,side,age_total)
            # Totals remain visible and include any amounts not yet allocable to a dated band.
            totalrow=tr('Total outstanding',[cell(v) for v in sums]+[cell(total)],'emph pinned')
            tb=table(['Party']+age_buckets+['Total'],party_rows+ [totalrow])
            blocks.append(f'<article class="party-period" id="{target}"><h3>As at {E(dt)}</h3>{tb}'+age_note(i,side)+'</article>')
        links=''.join(f'<a class="period-link" href="#{age_target(i,side)}">{E(dt)}</a>' for i,dt in enumerate(dates))
        section(section_id,title,'<div class="period-links">'+links+'</div>'+''.join(blocks)+'<p class="note">Amounts in INR lakh. '+('Party names shown.' if include_parties else 'Party names anonymised independently for each date.')+' '+('FIFO estimated transaction age; not contractual overdue days.' if fifo else 'Verified contractual due-date ageing.')+'</p>')
    projrows=[];pa=annual['actual'];pp=annual['projection'];pb=annual['budget'];audited_prior=annual['audit'];prior_is_audited=any(v is not None for v in audited_prior.values());py=audited_prior if prior_is_audited else annual.get('prior_tally',{});prior_name='Prior audited FY' if prior_is_audited else 'Prior FY Tally (unaudited)' if any(v is not None for v in py.values()) else 'Prior FY reference';annual_lines=[(k,n,'INR') for k,n,_ in _ANNUAL_LINES]+[('gross_margin','Gross profit margin','%'),('net_margin','Net profit margin','%'),('ebitda_margin','EBITDA margin','%')]
    for k,title,u in annual_lines:
        a0,p0,b0,y0=(z.get(k) for z in (pa,pp,pb,py));d1=mis_sub(p0,b0);d2=mis_sub(p0,y0)
        projrows.append(tr(title+(' (%)' if u=='%' else ''),[cell(a0,u),cell(annual['rates'].get(k),'%'),cell(p0,u),cell(b0,u),cell(d1,u,delta=True),cell(mis_div(d1,abs(b0),100) if b0 is not None and u!='%' else None,'%'),cell(y0,u),cell(d2,u,delta=True),cell(mis_div(d2,abs(y0),100) if y0 is not None and u!='%' else None,'%')],'emph' if k in ('sales','gross','book','gross_margin','net_margin') else ''))
    pc={'title':'Annual performance · INR lakh','type':'compare','labels':['Sales','Gross profit','Book profit'],'series':[(name,[str(z[k]/D(100000)) if z.get(k) is not None else None for k in ('sales','gross','book')]) for name,z in [(prior_name,py),('FY budget',pb),('FY projection',pp)]],'note':'Full financial-year values only; projection is a run-rate estimate.'}
    pchart=_client_svg(pc,300) if any(v is not None for _,vals in pc['series'] for v in vals) else ''
    section('annual','Projected annual performance · '+annual['start']+' to '+annual['end'],'<p class="notice">Projection, not actual financial statements. '+E(annual['source'])+(' · Projection cutoff: '+E(completed) if period else '')+'</p><p>Completed months: '+str(annual['months'])+' / 12 · Average monthly sales: '+E(fmt(annual['average_sales']))+' L. Expense and income percentages use the full completed YTD sales base.</p>'+table(['Metric','YTD actual','YTD % of sales','FY projected','FY budget','Δ vs budget','Δ %',prior_name,'Δ vs prior FY','Δ %'],projrows)+pchart+'<p class="note">'+E(annual['budget_source'])+'. '+E('Prior audited FY ended '+str(annual['audit_label']) if prior_is_audited else 'Prior FY Tally reference is unaudited.' if any(v is not None for v in py.values()) else 'No usable prior FY reference; no older year substituted.')+' Profit and expense rows can overlap (finance/depreciation may be included in indirect costs); do not sum all rows. Projection assumes the existing sales run rate and expense mix continue; no seasonality, tax or balance-sheet forecast is inferred. Percentage changes for margins are percentage points. Unbudgeted or missing figures remain —.</p><p class="note">YTD gross bridge difference: '+E(fmt(annual['bridge_gross']))+' L; YTD net bridge difference: '+E(fmt(annual['bridge_net']))+' L. No balancing amounts invented.</p>')
    if annual['heads']:
        hs=[]
        for cat,name,y,rate,pv,bv in annual['heads']:
            delta=mis_sub(pv,bv)
            hs.append(tr(cat+' · '+name,[cell(y),cell(rate,'%'),cell(pv),cell(bv),cell(delta,delta=True),cell(mis_div(delta,abs(bv),100) if bv is not None else None,'%')]))
        section('annual-heads','Annual projection by income and expense head',table(['Reporting head','YTD actual','% of sales','FY projection','FY head budget','Δ vs budget','Δ %'],hs)+'<p class="note">Original Tally reporting categories and configured merges. These are individual head projections; group totals, stock balances and profit subtotals are excluded to prevent double counting. Missing head data and incomplete budgets remain unavailable. Prior audited head figures are not inferred from aggregate audited statements.</p>')
    pnl_notes_box='<div class="comment-field pnl-notes" id="pnl-notes"><label for="pnl-note">Notes on Profit &amp; Loss</label><textarea id="pnl-note" maxlength="20000" placeholder="Enter notes explaining significant movements, unusual items or other context for the P&amp;L summary…">'+E(pnl_note_text)+'</textarea><div class="comment-print" id="print-pnl-note">'+E(pnl_note_text or 'No notes supplied.')+'</div><div class="pnl-note-actions"><span class="note">These notes relate only to this reporting period. Printing includes the current text. To retain edits made in this browser, use “Save HTML copy with notes and comments” at the end of the report.</span></div></div>'
    comment_boxes='<div class="front comment-boxes" id="comments"><div class="sectionbar"><h2>CA and management comments</h2><button data-print="comments">Print comments</button></div><div class="comment-grid">'+''.join('<div class="comment-field"><label for="comment-'+k+'">'+E(title)+'</label><textarea id="comment-'+k+'" maxlength="20000" placeholder="Enter comments here…">'+E(comments.get(k) or '')+'</textarea><div class="comment-print" id="print-'+k+'">'+E(comments.get(k) or 'No comments supplied.')+'</div></div>' for k,title in [('ca','CA observations and recommendations'),('management','Management comments and response')])+'</div><div class="comment-actions"><button type="button" id="save-comments-copy">Save HTML copy with notes and comments</button><span class="note" id="comment-status" role="status">Edits in this offline report do not change Tally or FIMS. Save a new HTML copy to retain them; printing includes current edits.</span></div></div>'
    # Detailed management heads, without internal ledger names, vouchers or formulas.
    hmap=[]
    for d in data:hmap.append({(c,n):(v,bu) for c,n,v,bu in d['heads']})
    allheads=sorted(set().union(*(set(h) for h in hmap)));heads=[]
    hh=['Reporting head',report_label,period_label(prev),period_label(prior),'Budget','Variance']
    def group_control(d,cat):
        m=d.get('model') or {}
        return next((month_number(r[4]) for r in m.get('tables',{}).get('P&L by Tally head',{}).get('rows',[]) if len(r)>4 and r[0]==cat and r[1]=='Native group total (not additive)'),None)
    def detail_group(cat):
        rows=[]
        for c,n in allheads:
            if c!=cat:continue
            vals=[h.get((c,n),(None,None))[0] for h in hmap];budget=hmap[0].get((c,n),(None,None))[1]
            rows.append(tr(n,[cell(vals[0]),cell(vals[1]),cell(vals[2]),cell(budget),cell(mis_sub(vals[0],budget),delta=True)]))
        vs=[group_control(d,cat) for d in data]
        if any(v is not None for v in vs):rows.append(tr('Tally group total (not additional)',[cell(v) for v in vs]+[cell(None),cell(None)],'emph pinned'))
        mk={'Operating expenses':'opex','Depreciation':'dep','Finance costs':'finance','Tax expense':'tax'}.get(cat)
        if mk:
            vals=[d['values'].get(mk) for d in data]
            if any(v is not None for v in vals):rows.append(tr('Management P&L amount (not additional)',[cell(v) for v in vals]+[cell(None),cell(None)],'emph pinned'))
        return '<article class="pl-head" id="'+head_ids[cat]+'"><h3 class="statement-heading">'+E(cat if cat!='Direct costs' else 'Direct expenses')+'</h3>'+(table(hh,rows) if rows else '<p>No separate ledger-head detail available for this category.</p>')+'</article>'
    def bridge_block(id,title,keys):
        return '<article class="pl-head" id="'+id+'"><h3 class="statement-heading">'+E(title)+'</h3>'+table(hdr,compare_rows([r for r in _MONTH_PL if r[0] in keys],detail=True))+'</article>'
    # Ledger categories retain Tally classification, including interest/depreciation within indirect expenses when applicable.
    detail_html=detail_group('Sales')+bridge_block('pl-inventory','Inventory valuation',{'stock_open','stock_close'})+detail_group('Purchases')+detail_group('Direct costs')+detail_group('Direct income')+bridge_block('pl-trading','Trading result',{'cogs','gross_calc','gross','gross_margin'})+detail_group('Other income')+detail_group('Operating expenses')+detail_group('Depreciation')+detail_group('Finance costs')+detail_group('Tax expense')+bridge_block('pl-earnings','Profit and loss bridge',{'gross','gross_reclass','mgross','other_income','opex','calc_ebitda','dep','calc_ebit','finance','calc_pbt','tax','calc_net','book','net_margin','profit_gap'})
    # Classified finance, tax and depreciation may be originally booked under indirect expenses. Show their supporting heads in their linked sections as non-additive references.
    for cat,pattern in [('Finance costs',r'\b(interest|loan processing|finance charge|borrowing cost)\b'),('Depreciation',r'\b(depreciation|amortisation|amortization)\b'),('Tax expense',r'\b(income tax|tax expense|provision for tax)\b')]:
        rows=[]
        for c,n in allheads:
            if c!='Operating expenses' or not re.search(pattern,n,re.I):continue
            vals=[h.get((c,n),(None,None))[0] for h in hmap];budget=hmap[0].get((c,n),(None,None))[1];rows.append(tr(n,[cell(vals[0]),cell(vals[1]),cell(vals[2]),cell(budget),cell(mis_sub(vals[0],budget),delta=True)]))
        if rows:
            marker='<article class="pl-head" id="'+head_ids[cat]+'">';pos=detail_html.index('</article>',detail_html.index(marker));detail_html=detail_html[:pos]+'<p class="note">Related original indirect-expense heads (non-additive; classification is subject to CA review).</p>'+table(hh,rows)+detail_html[pos:]
    section('heads','Detailed profit & loss',detail_html+'<p class="note">Original Tally reporting heads and configured merges are retained. Original indirect expenses may include finance costs, depreciation and tax; the management earnings bridge shows their separate treatment. Do not add group controls or reference tables to ledger detail. Missing values remain —.</p>')
    # Source-specific comparison graphs, use gaps rather than zeros for missing months.
    specs=[]
    def chart(title,keys,labels):
        series=[(n,[None if d['values'].get(k) is None else str(d['values'][k]/D(100000)) for d in reversed(data)]) for k,n in zip(keys,labels)]
        series=[(n,vs) for n,vs in series if any(v is not None for v in vs)]
        if series:specs.append({'title':title,'type':'compare','labels':[period_label(d) for d in reversed(data)],'series':series,'note':'INR lakh; missing values omitted.'})
    chart('Period profitability comparison' if period else 'Monthly profitability comparison',['sales','gross','book'],['Sales','Gross profit','Book profit']);chart('Working capital position',['debtors','creditors','inventory'],['Receivables','Payables','Inventory'])
    trendmap={};wide=db.execute('SELECT id FROM snapshots WHERE company=? AND start<=? AND end>=? AND NOT EXISTS(SELECT 1 FROM ab_stale z WHERE z.snapshot=snapshots.id) ORDER BY start ASC,created DESC LIMIT 1',(company,a,b)).fetchone()
    if wide:
        if wide[0] not in cache:cache[wide[0]]=comparative_model(db,wide[0])
        for r in cache[wide[0]].get('tables',{}).get('Monthly trends',{}).get('rows',[]):
            if len(r)>3 and r[0]<=month and 'partial month' not in str(r[-1]).lower():trendmap[r[0]]=[month_number(r[j]) for j in (1,2,3)]
    for d in ([] if period else data):
        if d['month']<month_shift(month,-11):continue
        if d['model']:
            for r in d['model'].get('tables',{}).get('Monthly trends',{}).get('rows',[]):
                if r[0]==d['month'] and len(r)>3:trendmap[r[0]]=[month_number(r[j]) for j in (1,2,3)]
        if d['values'].get('sales') is not None:trendmap.setdefault(d['month'],[None,None,None])[0]=d['values']['sales']
    if trendmap:
        months=[month_shift(month,i) for i in range(-11,1)];series=[(name,[None if trendmap.get(mm,[None]*3)[j] is None else str(trendmap[mm][j]/D(100000)) for mm in months]) for j,name in enumerate(('Sales','Purchases','Expenses'))]
        series=[(n,vs) for n,vs in series if any(v is not None for v in vs)]
        if series:specs.append({'title':'Monthly performance trend','type':'line','labels':[label(m) for m in months],'series':series,'note':'Mapped monthly movements; provisional.'})
    # Monthly expense composition on a non-overlapping management basis.
    vals=cur['values'];costs=[('Purchases',vals.get('purchases')),('Management direct costs',mis_sub(mis_sub(mis_sub(mis_add(vals.get('sales'),vals.get('direct_income')),vals.get('mgross')),mis_sub(vals.get('stock_open'),vals.get('stock_close'))),vals.get('purchases'))),('Operating expenses',vals.get('opex')),('Depreciation',vals.get('dep')),('Finance costs',vals.get('finance')),('Tax expense',vals.get('tax'))]
    items=[(n,str(v/D(100000))) for n,v in costs if v is not None and v>0]
    if items and not any(v is not None and v<0 for _,v in costs):specs.append({'title':'Period expense composition' if period else 'Monthly expense composition','type':'pie','items':items,'note':'Available expense categories; excludes stock movement.'})
    if cur.get('model'):
        for c in chart_specs(cur['model']):
            if c['title']!='Customer sales concentration':continue
            items=[((n if include_parties else 'Customer '+str(j+1)) if n!='Other customers' else n,str(v/D(100000))) for j,(n,v) in enumerate(c['items'])]
            specs.append({**c,'items':items})
    budget_items=[(n,v,b) for c,n,v,b in cur.get('heads',[]) if v is not None and b is not None]
    if budget_items:
        chosen=sorted(budget_items,key=lambda x:max(abs(x[1]),abs(x[2])),reverse=True)[:6]
        specs.append({'title':'Period actual versus budget' if period else 'Monthly actual versus budget','type':'compare','labels':[n for n,_,_ in chosen],'series':[(title,[str(r[j]/D(100000)) for r in chosen]) for j,title in ((1,'Actual'),(2,'Budget'))],'note':'Selected largest heads with both actual and entered period budget.'})
    for side in ('debtor','creditor'):
        if not ages[0]:continue
        vals=[(k,agevalue(0,side,k)) for k in age_buckets];items=[(k,str(v/D(100000))) for k,v in vals if v is not None and v>0]
        if items:specs.append({'title':side.title()+' ageing composition','type':'pie','items':items,'note':'Dated ageing allocation only; INR lakh.'})
        series=[(period_label(data[i]),[str(v/D(100000)) if (v:=agevalue(i,side,k)) is not None else None for k in age_buckets]) for i in (2,1,0) if ages[i]]
        if series:specs.append({'title':side.title()+' ageing comparison','type':'compare','labels':age_buckets,'series':series,'note':'Transaction age (FIFO) or verified due-date age; INR lakh.'})
    chart_html='<div class="chartgrid">'+''.join(_client_svg(c,i+100).replace('Actual and budget use the same reporting period.','Periods separately sourced; missing values omitted.') for i,c in enumerate(specs))+'</div>' if specs else '<p>Insufficient chart data.</p>'
    section('charts','Financial charts and trends',chart_html)
    # Clicking a figure navigates to its individual comparison, not to confidential evidence.
    cards=[]
    for k,title,_ in _MONTH_PL+_MONTH_BS+[r for r in _BS_DETAIL if r[0] not in {z[0] for z in _MONTH_BS}]:
        unit='%' if k in _MONTH_PERCENT else 'units' if k=='units' else 'INR';vs=[d['values'].get(k) for d in data]
        related='heads' if k in {r[0] for r in _MONTH_PL} else 'receivables' if k=='debtors' else 'payables' if k=='creditors' else 'position';cards.append(f'<article id="metric-{k}"><h3>{E(title)}</h3><p><a href="#{related}">View supporting management schedule</a></p>'+table(['Period','Value','Source'],[tr(period_label(d),[cell(v,unit),'<td>'+E(d['source'])+'</td>']) for d,v in zip(data,vs)]+([tr(ah,[cell(av(k),unit),'<td>Verified audited reference</td>'])] if audit else []))+'</article>')
    for i,(cat,key,title) in enumerate(_CLIENT_PRIMARY):
        cards.append(f'<article id="ratio-{i}"><h3>{E(title)}</h3>'+table(['Period','Value','Basis'],[tr(period_label(d),[cell(d['ratios'].get(key,{}).get('value'),d['ratios'].get(key,{}).get('unit','x')),'<td>'+E(d['ratios'].get(key,{}).get('basis','Unavailable'))+'</td>']) for d in data])+'</article>')
    section('details','Linked financial figure schedules',''.join(cards))
    section('actions','Management notes and actions',noteshtml+'<p class="note">'+E(sources)+'</p>')
    css=_MONTHLY_CLIENT_CSS
    js=_MONTHLY_CLIENT_JS
    order=['position','heads','ratios','working-capital','receivables','payables','ageing','annual','annual-heads','charts','actions']
    lookup={i:(n,body) for i,n,body in parts};order=[i for i in order if i in lookup]
    nav='<nav aria-label="Report sections"><div class="navtitle">REPORT SECTIONS</div>'+''.join(f'<a href="#{i}" data-panel="{i}">{E(lookup[i][0])}</a>' for i in order)+'<a href="#comments">CA / management comments ↓</a><a href="#summary">Comparative summary ↑</a><button type="button" data-print="summary">Print summary</button><button type="button" onclick="window.print()">Print / Save full PDF</button></nav>'
    front='<div class="front summary-page" id="summary"><div class="notice">Provisional management information · INR lakh unless stated · — = unavailable</div><div class="kpis">'+kpis+'</div><div class="sectionbar"><h2>Comparative Profit &amp; Loss</h2><button type="button" data-print="summary">Print / PDF summary</button></div>'+table(hdr,compare_rows(pl_spec))+pnl_notes_box+'<p class="note">Gross profit includes direct income. Management reclassifications are shown separately where applicable. Earnings subtotals here follow the displayed components; ratios may use book-basis earnings. Book profit is retained on Tally basis; no balancing entries. Audited annual flows are references only.</p></div>'
    ageing_front='<div class="front agefront summary-page" id="age-summary"><div class="print-identity">'+E(company)+(' · MIS · ' if period else ' · Monthly MIS · ')+E(report_label)+'</div><h2>Trade ageing overview · '+E(b)+'</h2>'+table(['Transaction age' if fifo else 'Due date status']+[period_label(d)+' · '+side for d in data for side in ('Receivables','Payables')],summary_age)+''.join(age_note(0,s) for s in ('debtor','creditor'))+'<p class="note">Select any amount for the corresponding party-wise table. '+E('FIFO transaction age is an estimate, not contractual overdue days.' if fifo else 'Verified due-date ageing.')+'</p></div>'
    key_ratio_names={'Gross profit margin','Book profit margin','EBITDA margin','Current ratio','Quick ratio','Inventory holding days','DSO','DPO','Debt equity','Interest coverage','ROCE'}
    key_ratios=[row for (_,key,_),row in zip(_CLIENT_PRIMARY,ratios) if key in key_ratio_names]
    ratio_front='<div class="front summary-page" id="ratio-summary"><div class="print-identity">'+E(company)+(' · MIS · ' if period else ' · Monthly MIS · ')+E(report_label)+'</div><h2>Key financial ratios · '+E(report_label)+'</h2>'+table(hdr+['Δ vs audited date'],key_ratios)+'<p class="note">INR lakh for monetary measures; ratios in stated units. Changes in percentage ratios are percentage points. Proxies and estimates are identified; annual turnover and return measures are references only.</p><p><a class="back" href="#ratios">View detailed ratio analysis ›</a></p></div>'
    # Dashboard visual cards above the navigation, like the older report, while retaining a compact printable first page.
    featured='<div class="front dashboard-charts"><div class="sectionbar"><h2>Financial dashboard</h2><a href="#charts">All charts ›</a></div><div class="chartgrid">'+''.join(_client_svg(c,i+500).replace('Actual and budget use the same reporting period.','Periods separately sourced; missing values omitted.') for i,c in enumerate(specs[:4]))+'</div></div>' if specs else ''
    return ('<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'; form-action \'none\'"><title>FIMS | '+E(report_title)+'</title><style>'+css+'</style></head><body id="top"><header><small>'+E(company.upper())+'</small><h1>FIMS | '+E(report_title)+'</h1><p>'+E(report_label)+' · Ageing as at '+E(b)+'</p></header><main>'+front+ageing_front+ratio_front+featured+'<div class="workspace" id="reports">'+nav+'<div class="panels">'+''.join(lookup[i][1] for i in order)+lookup['details'][1]+'</div></div>'+comment_boxes+'</main><footer>Confidential client MIS · Offline · Generated '+E(now()[:10])+'</footer><script>'+js+'</script></body></html>').encode('utf-8')

# Desktop entry point: leave all previous internal/export functions intact.
_legacy_export_39=MISDesktop.export_report
_old_init_39=MISDesktop.__init__
def _monthly_init(self,*args,**kw):
    _old_init_39(self,*args,**kw)
    self.btn(self.snap.master,'Monthly client MIS',self.monthly_dialog,blue=True).pack_configure(side='left')

def report_fetch_plan(db,company,month,fifo=True,refresh=False):
    """Reuse exact completed snapshots and explicitly accepted optional limitations.
    Avoid redundant YTD ranges whose end-date controls are already scheduled.
    The current YTD, monthly comparisons and sufficient FIFO history remain required.
    """
    required=set(Connector.KINDS);core=set(CORE_KINDS)
    saved=defaultdict(list);seen=set()
    for r in db.execute('SELECT id,start,end FROM snapshots WHERE company=? ORDER BY created DESC,id DESC',(company,)):
        period=(r[1],r[2])
        if period in seen:continue # match latest exact snapshot used by reporting
        seen.add(period)
        preferred=preferred_exact_snapshot(db,company,*period)
        if not preferred:continue
        r=(preferred[0],period[0],period[1])
        kinds={x[0] for x in db.execute('SELECT kind FROM raw WHERE snapshot=?',(r[0],))}
        if core<=kinds:
            missing=required-kinds
            accepted={x[0] for x in db.execute("SELECT ref FROM issues WHERE snapshot=? AND category='Export unavailable'",(r[0],))} if missing else set()
            if not missing or missing<=OPTIONAL_KINDS and missing<=accepted:saved[(r[1],r[2])].append(r[0])
    dates=set();months=(month,month_shift(month,-1),month_shift(month,-12))
    for mm in months:dates.add(month_bounds(mm))
    a,b=month_bounds(month);dt=datetime.date.fromisoformat(a);fy=dt.year if dt.month>=4 else dt.year-1
    dates.add((f'{fy}-04-01',b))
    # Prior FY benchmark remains available to the annual projection engine.
    dates.add((f'{fy-1}-04-01',f'{fy}-03-31'))
    if fifo:
        for mm in months:
            a,b=month_bounds(mm);d=datetime.date.fromisoformat(a);y=d.year if d.month>=4 else d.year-1
            cutoff=datetime.date.fromisoformat(b);begin=datetime.date(y,4,1)
            if (cutoff-begin).days<181:begin=datetime.date(y-1,4,1)
            bound=begin.isoformat()
            if not refresh and any(e==b and st<=bound for st,e in saved):continue
            if not any(e==b and st<=bound for st,e in dates):dates.add((bound,b))
    # A prior-day close can come from an exact month or any adequate historical snapshot.
    # Do not request a second full year merely to obtain the same closing balance.
    for mm in months:
        a,b=month_bounds(mm);d=datetime.date.fromisoformat(a)
        if d.month==4:continue # FY opening source already supported by calculation engine
        prev_end=(d-datetime.timedelta(days=1)).isoformat()
        if any(e==prev_end for st,e in dates) or (not refresh and any(e==prev_end for st,e in saved)):continue
        dates.add(month_bounds(prev_end[:7]))
    return [(a,b) for a,b in sorted(dates,key=lambda x:(x[1],x[0])) if refresh or (a,b) not in saved]

def worker_record_review(desktop,connector,groups):
    if not groups:return {}
    reply=queue.Queue();connector._notify('Waiting for accounting exception review');desktop.q.put(('review_records',groups,reply))
    while True:
        connector.check_cancel()
        try:
            result=reply.get(timeout=.2)
            if result is None:raise ExtractionCancelled('Review cancelled. No incomplete snapshot saved.')
            return result
        except queue.Empty:pass

def fetch_reporting_periods(self,company,periods,finished):
    """One cancellable sequential batch, one company preflight, no parallel Tally load.
    Each reviewed snapshot is durably saved before requesting the next period.
    """
    periods=list(periods);unavailable=[];routed=[]
    periods,split_notes=expand_registered_periods(self.v.db,company,periods)
    unavailable.extend(split_notes)
    for a,b in periods:
        try:source_for(self.v.db,company,a,b);routed.append((a,b))
        except ValueError as exc:unavailable.append(str(exc)+' ('+a+' to '+b+')')
    if unavailable:
        if not self.msg.askyesno('Unavailable registered source periods','Review these FY source restrictions or split historical ranges:\n'+'\n'.join(unavailable)+'\nContinue using only eligible periods? Missing values remain unavailable.'):return
    periods=routed
    if not periods:finished();return
    total=len(periods);verify=self.verify.get();c=self.connector();self._batch_saved=[];self._batch_verify=verify
    def review(title,label,detail):
        reply=queue.Queue();self.q.put(('review',title,c._scope+' | '+label,detail,reply))
        while True:
            c.check_cancel()
            try:return reply.get(timeout=.2)
            except queue.Empty:pass
    def work():
        t0=time.perf_counter()
        try:
            names=c.companies('Preflight')
            for i,(a,b) in enumerate(periods,1):
                c.check_cancel();c._scope=f'Period {i}/{total} ({a} to {b})';t=time.perf_counter()
                source=source_for(self.v.db,company,a,b);actual=source['company'] if source else company
                # Missing prior-FY companies must not abort valid current-FY
                # periods. The operator explicitly accepts any skipped range.
                while actual not in names:
                    decision=review('Tally company not loaded','Source unavailable',f'Registered source {actual} was not returned by Tally company discovery. Open that company in Tally and retry, or accept skipping this period. Saved periods are retained.')
                    if decision=='retry':names=c.companies('Preflight retry');continue
                    if decision!='accept':raise ExtractionCancelled('Comparative extraction cancelled; completed snapshots retained.')
                    break
                if actual not in names:
                    c._notify('Skipped unavailable company period with explicit approval');continue
                c._notify('Starting comparative extraction')
                raw=c.extract(company,a,b,verify=verify,review=review)
                prep=time.perf_counter();plan=prepare_snapshot(raw,a,b,progress=c._notify,cancel=c.check_cancel);c.timing(c._scope+' | Local comparative normalization',prep)
                decisions=worker_record_review(self,c,plan['groups']);c.check_cancel()
                c._notify('Saving encrypted snapshot locally');save_started=time.perf_counter()
                sid=load_snapshot(self.v,company,a,b,raw,plan=plan,decisions=decisions,release_buffers=True);self._batch_saved.append(sid)
                c.timing(c._scope+' | Local comparative encrypted save',save_started);c.timing(c._scope+' | Comparative period total (includes review)',t)
                c._notify(f'Saved period {i}/{total}; {total-i} remaining');del raw,plan,decisions
                session_backup42(self.v)
            return len(self._batch_saved)
        finally:c.timing('Comparative extraction batch total (includes review)',t0)
    def done(count):
        self.progressbar['value']=self.progressbar['maximum'];self.status.set(f'Comparative extraction finished: {count} new snapshots saved.');finished()
    self.task(work,done,c)

def internal_fifo_model(db,company,month):
    cache={};coverage=[];ledger_checks=[];party_rows=[]
    for mm in (month,month_shift(month,-1),month_shift(month,-12)):
        _,end=month_bounds(mm);fa=fifo_age(db,company,end,cache)
        if not fa:
            coverage.append([end,'Unavailable',None,None,None,None,None,None,None,'No historical snapshot']);continue
        for side in ('debtor','creditor'):
            coverage.append([end,side,fa['controls'][side],fa['buckets'][side]['Total open bills'],fa['differences'][side],fa['advances'][side],fa['missing'][side],fa['unresolved'][side],fa['excluded'],fa['source']])
            for party,buckets in fa['parties'][side].items():
                party_rows.append([end,side,party]+[buckets.get(k) for k in _FIFO_BUCKETS]+[sum(buckets.values(),D(0))])
        ledger_checks.extend([[end]+list(r) for r in fa['checks']])
    return {'company':company,'period':month,'status':'PRIVATE CA WORKING — not for client distribution','source':'Saved Tally snapshots; estimated FIFO transaction age','extracted':'See coverage dates','generated':now(),'version':VERSION,'tables':{'FIFO coverage':{'headers':['Reporting date','Side','Tally control','Ageing total','Difference','Advances','Missing balances','Unreconciled ledgers','Excluded vouchers (all parties)','Source'],'rows':coverage},'FIFO ledger checks':{'headers':['Reporting date','Side','Ledger','Opening claim','Movement','Closing claim','Difference','Status'],'rows':ledger_checks},'Party ageing':{'headers':['Reporting date','Side','Party']+_FIFO_BUCKETS+['Total'],'rows':party_rows}}}

def _monthly_dialog(self):
    if self.busy or self._loading:raise ValueError('Finish current operation first')
    if not self.m:raise ValueError('Select a company snapshot first')
    company=self.m['company'];end=self.m['period'][-10:];d=datetime.date.fromisoformat(end);default=end[:7] if d.day==calendar.monthrange(d.year,d.month)[1] else month_shift(end[:7],-1)
    w=self.tk.Toplevel(self.root);w.title('FIMS | Monthly client MIS');w.geometry('870x740');w.transient(self.root);w.grab_set();T=self.ttk
    T.Label(w,text=company+' | Monthly comparative MIS',style='Section.TLabel').pack(anchor='w',padx=16,pady=12)
    row=T.Frame(w);row.pack(fill='x',padx=16);T.Label(row,text='Report month (YYYY-MM)').pack(side='left');mvar=self.tk.StringVar(value=default);T.Entry(row,textvariable=mvar,width=12).pack(side='left',padx=8)
    status=self.tk.StringVar();T.Label(w,textvariable=status,wraplength=740,justify='left').pack(anchor='w',padx=16,pady=12)
    sel=self.tk.StringVar(value='Current month');T.Combobox(w,textvariable=sel,state='readonly',values=['Current month','Previous month','Same month previous year'],width=30).pack(anchor='w',padx=16)
    def chosen():return month_shift(mvar.get().strip(),{'Current month':0,'Previous month':-1,'Same month previous year':-12}[sel.get()])
    def refresh():
        try:
            month=mvar.get().strip();a,b=month_bounds(month)
            ls=[]
            for mm in [month,month_shift(month,-1),month_shift(month,-12)]:
                _,ee=month_bounds(mm);ls.append(mm+' — '+('exact Tally snapshot available' if month_snapshot(self.v.db,company,mm) else 'exact snapshot missing; fetch if available')+' | '+('FIFO history available' if fifo_snapshot(self.v.db,company,ee) else 'FIFO history missing')+' | '+('verified due-date CSV available' if monthly_meta(self.v.db,company,'ageing',ee) is not None else 'no due-date CSV'))
            au=audited_latest(self.v.db,company,a);ls.append('Audited reference: '+(au['start']+' to '+au['end'] if au else 'not supplied'));status.set('\n'.join(ls))
        except Exception as ex:status.set(str(ex))
    def fetch():
        a,b=month_bounds(chosen())
        if datetime.date.fromisoformat(b)>datetime.date.today():raise ValueError('Select a completed month.')
        # Existing authorised extraction UI and exception review, not an import into Tally.
        w.destroy();self.company.set(company);self.start.set(a);self.end.set(b)
        if not self.conn_visible:self.toggle_connection()
        self.extract()
    def history():
        a,b=month_bounds(chosen());dt=datetime.date.fromisoformat(a);fy=dt.year if dt.month>=4 else dt.year-1
        from tkinter import simpledialog
        begin=simpledialog.askstring('Historical Tally extraction','Start date for FIFO history / YTD (YYYY-MM-DD). Earlier dates improve ageing when period openings are available. Default = financial-year start.',initialvalue=f'{fy-1 if (datetime.date.fromisoformat(b)-datetime.date(fy,4,1)).days<181 and not self.v.db.execute("SELECT 1 FROM ab_units WHERE workspace=?",(company,)).fetchone() else fy}-04-01',parent=w)
        if begin is None:return
        begin=datetime.date.fromisoformat(begin).isoformat()
        if begin>b or datetime.date.fromisoformat(b)>datetime.date.today():raise ValueError('Invalid or incomplete historical period')
        w.destroy();self.company.set(company);self.start.set(begin);self.end.set(b)
        if not self.conn_visible:self.toggle_connection()
        self.extract()
    def export_fifo():
        month=mvar.get().strip();month_bounds(month)
        if not self.msg.askyesno('Private Excel working','This workbook contains party names and internal ageing reconciliation details. It is unencrypted. Save only to authorised storage. Continue?',parent=w):return
        path=self.fd.asksaveasfilename(parent=w,initialfile='FIMS-INTERNAL-FIFO-'+month+'.xlsx',defaultextension='.xlsx',filetypes=[('Excel','*.xlsx')]);
        if not path:return
        self._loading=True;q=queue.Queue();progress=self.tk.Toplevel(w);progress.title('Building private FIFO working');progress.transient(w);progress.grab_set();progress.protocol('WM_DELETE_WINDOW',lambda:None);T.Label(progress,text='Preparing internal FIFO reconciliation...',padding=16).pack();bar=T.Progressbar(progress,mode='indeterminate');bar.pack(fill='x',padx=16,pady=12);bar.start(12)
        def work():
            try:atomic(Path(path).with_suffix('.xlsx'),_base_xlsx(internal_fifo_model(self.v.db,company,month)));q.put((True,'Internal FIFO workbook saved.'))
            except Exception as ex:diagnostic('Private FIFO Excel',ex,self.home);q.put((False,str(ex)))
        def finish():
            try:ok,msg=q.get_nowait()
            except queue.Empty:self.root.after(100,finish);return
            bar.stop();progress.destroy();self._loading=False;self.idle=time.monotonic();w.grab_set()
            (self.msg.showinfo if ok else self.msg.showerror)('Internal FIFO Excel',msg,parent=w)
        launch_worker(work,'FIFO Excel export');self.root.after(100,finish)
    def edit_comments():
        mm=mvar.get().strip();month_bounds(mm);saved=monthly_meta(self.v.db,company,'comments',mm) or {}
        c=self.tk.Toplevel(w);c.title('CA / management comments · '+mm);c.geometry('760x540');c.transient(w);c.grab_set();fields={}
        for k,title in [('ca','CA observations (client-facing)'),('management','Management response / comments (client-facing)')]:
            T.Label(c,text=title).pack(anchor='w',padx=12,pady=(10,3));t=self.tk.Text(c,height=8,wrap='word');t.pack(fill='both',expand=True,padx=12);t.insert('1.0',saved.get(k,''));fields[k]=t
        def close():c.destroy();w.grab_set()
        def store():
            vals={k:t.get('1.0','end-1c').strip() for k,t in fields.items()}
            if any(len(v)>20000 for v in vals.values()):raise ValueError('Maximum 20,000 characters per comment section')
            vals['updated']=now()
            with self.v.transaction() as db:
                db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'comments',mm),json.dumps(vals,ensure_ascii=False)));self.v.log('client_report_comments_saved',company+' '+mm)
            close();refresh()
        T.Button(c,text='Save comments',style='Blue.TButton',command=lambda:self.safe(store)).pack(pady=10);c.protocol('WM_DELETE_WINDOW',close)
    def edit_pnl_notes():
        mm=mvar.get().strip();month_bounds(mm)
        if self.msg.askyesno('P&L notes period','Edit notes for a custom reporting period instead of the selected month?',parent=w):
            aa=self.ask.askstring('P&L notes','From date (YYYY-MM-DD)',initialvalue=month_bounds(mm)[0],parent=w)
            if aa is None:return
            bb=self.ask.askstring('P&L notes','To date (YYYY-MM-DD)',initialvalue=month_bounds(mm)[1],parent=w)
            if bb is None:return
            custom_periods(aa,bb);mm=aa+' to '+bb
        saved=monthly_meta(self.v.db,company,'pnl_notes',mm) or {}
        current=saved.get('text','') if isinstance(saved,dict) else str(saved)
        c=self.tk.Toplevel(w);c.title('P&L notes · '+mm);c.geometry('760x460');c.transient(w);c.grab_set()
        T.Label(c,text='Notes on Profit & Loss · '+mm,style='Section.TLabel').pack(anchor='w',padx=12,pady=(12,4))
        T.Label(c,text='Enter context for significant sales, purchase, expense or profitability movements. These notes appear immediately below the P&L summary in the client report.',wraplength=710,justify='left').pack(anchor='w',padx=12,pady=(0,8))
        t=self.tk.Text(c,height=14,wrap='word');t.pack(fill='both',expand=True,padx=12,pady=4);t.insert('1.0',current)
        def close():c.destroy();w.grab_set()
        def store():
            value=t.get('1.0','end-1c').strip()
            if len(value)>20000:raise ValueError('Maximum 20,000 characters for P&L notes')
            record={'text':value,'updated':now()}
            with self.v.transaction() as db:
                db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'pnl_notes',mm),json.dumps(record,ensure_ascii=False)));self.v.log('client_report_pnl_notes_saved',company+' '+mm)
            close();refresh()
        T.Button(c,text='Save P&L notes',style='Blue.TButton',command=lambda:self.safe(store)).pack(pady=10);c.protocol('WM_DELETE_WINDOW',close)
    def age():
        _,ee=month_bounds(chosen());path=self.fd.askopenfilename(parent=w,title='Verified Tally bill-wise outstanding CSV',filetypes=[('CSV','*.csv')]);
        if not path:return
        records=parse_bill_csv(path)
        if not self.msg.askyesno('Verify ageing scope',f'Confirm {company}, as at {ee}, complete open bills for both debtors and creditors. Amounts are positive outstanding INR, not invoice amounts.\n{len(records)} nonzero bills. Confirm both sides are represented, even if one is truly zero. Blank due dates remain unknown. Continue?',parent=w):return
        with self.v.transaction() as db:
            db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'ageing',ee),json.dumps({'rows':records,'source_hash':digest(Path(path).read_bytes()),'confirmed':now()})));self.v.log('verified_ageing_import',company+' '+ee)
        refresh()
    def template():
        path=self.fd.asksaveasfilename(parent=w,defaultextension='.csv',initialfile='Tally-ageing-template.csv',filetypes=[('CSV','*.csv')]);
        if path:atomic(path,b'side,party,bill,due_date,outstanding\n')
    def aud():
        path=self.fd.askopenfilename(parent=w,title='Audited financial statements PDF',filetypes=[('PDF','*.pdf')]);
        if not path:return
        if not Path(path).read_bytes().startswith(b'%PDF-'):raise ValueError('Invalid PDF')
        text=audit_pdf_text(path);_audit_entry(self,w,company,path,text,refresh)
    party_choice=self.tk.BooleanVar(value=True);age_mode=self.tk.StringVar(value='fifo');auto_fetch=self.tk.BooleanVar(value=True)
    def custom(workspace=False):
        from tkinter import simpledialog
        a=simpledialog.askstring('Custom MIS period','From date (YYYY-MM-DD)',initialvalue=self.m['period'][:10],parent=w)
        if not a:return
        b=simpledialog.askstring('Custom MIS period','To date (YYYY-MM-DD)',initialvalue=self.m['period'][-10:],parent=w)
        if not b:return
        custom_periods(a,b);include_parties=party_choice.get();mode=age_mode.get()
        if workspace:
            row=preferred_exact_snapshot(self.v.db,company,a,b)
            if row:w.destroy();self.reload(row[0]);return
            if not self.msg.askyesno('Exact period needed','An exact saved snapshot is not available. Fetch the selected period from Tally? This avoids prorating stock, profit or closing balances.',parent=w):return
            w.destroy();self.company.set(company);self.start.set(a);self.end.set(b)
            if not self.conn_visible:self.toggle_connection()
            self.extract();return
        if not self.msg.askyesno('Confidential HTML','Export a custom-period client report? The offline file is unencrypted.',parent=w):return
        path=self.fd.asksaveasfilename(parent=w,initialfile='FIMS-'+a+'-to-'+b+'.html',defaultextension='.html',filetypes=[('HTML','*.html')])
        if not path:return
        p=Path(path).with_suffix('.html');periods=custom_fetch_plan(self.v.db,company,a,b,mode=='fifo') if auto_fetch.get() else []
        if periods:
            answer=self.msg.askyesnocancel('Read-only extraction',f'{len(periods)} exact or supporting periods missing. Fetch from Tally? Yes: fetch; No: saved data only; Cancel: return.',parent=w)
            if answer is None:return
            if not answer:periods=[]
        w.destroy()
        if periods:
            if not self.conn_visible:self.toggle_connection()
            fetch_reporting_periods(self,company,periods,lambda:generate(p,b[:7],include_parties,mode,period=(a,b)))
        else:generate(p,b[:7],include_parties,mode,period=(a,b))
    def save():
        month=mvar.get().strip();a,b=month_bounds(month);include_parties=party_choice.get();mode=age_mode.get()
        if datetime.date.fromisoformat(b)>datetime.date.today():raise ValueError('Choose a completed month; partial months are not comparable.')
        if not self.msg.askyesno('Confidential HTML','The client report is offline but unencrypted. It contains financial summaries and reporting-head amounts, not vouchers or internal formulas. Export?',parent=w):return
        p=self.fd.asksaveasfilename(parent=w,initialfile='FIMS-monthly-'+month+'.html',defaultextension='.html',filetypes=[('HTML','*.html')]);
        if not p:return
        original=Path(p);p=original.with_suffix('.html')
        if p!=original and p.exists() and not self.msg.askyesno('Replace report',str(p)+' exists. Replace?',parent=w):return
        periods=report_fetch_plan(self.v.db,company,month,mode=='fifo') if auto_fetch.get() else []
        if periods:
            lines='\n'.join(a+' to '+b for a,b in periods);requests=len(periods)*len(Connector.KINDS)*(2 if self.verify.get() else 1)+1
            answer=self.msg.askyesnocancel('Read-only comparative extraction',f'{len(periods)} missing periods; up to {requests} planned export requests before aliases or explicit retries.\n'+lines+'\n\nComplete and explicitly reviewed optional-report snapshots are reused. Yes: fetch missing periods. No: export saved data only. Cancel: return. A connection failure is not proof of no history.',parent=w)
            if answer is None:return
            if not answer:periods=[]
        w.destroy()
        if periods:
            if not self.conn_visible:self.toggle_connection()
            fetch_reporting_periods(self,company,periods,lambda:generate(p,month,include_parties,mode));return
        generate(p,month,include_parties,mode)
    def generate(p,month,include_parties,mode,period=None):
        self._loading=True
        progress=self.tk.Toplevel(self.root);progress.title('Building comparative report');progress.transient(self.root);progress.protocol('WM_DELETE_WINDOW',lambda:None);T.Label(progress,text='Calculating historical comparisons and building HTML...',padding=18).pack();bar=T.Progressbar(progress,mode='indeterminate');bar.pack(fill='x',padx=16,pady=12);bar.start(12);progress.grab_set();q=queue.Queue()
        def work():
            try:
                t=time.perf_counter();payload=comparative_html(self.v.db,company,month,include_parties=include_parties,ageing_mode=mode,period=period);_archive(self.v,company,(' to '.join(period) if period else month),payload);perf_log(self.home,'Local comparative MIS / HTML rendering',t);t=time.perf_counter();atomic(p,payload);perf_log(self.home,'Local HTML file save',t);q.put((True,str(p)))
            except Exception as ex:diagnostic('Comparative HTML',ex,self.home);q.put((False,str(ex)))
        def finish():
            try:ok,msg=q.get_nowait()
            except queue.Empty:self.root.after(100,finish);return
            bar.stop();progress.destroy();self._loading=False;self.idle=time.monotonic()
            if ok:
                self.msg.showinfo('Monthly report saved',msg,parent=self.root)
                if os.name=='nt':
                    try:os.startfile(str(p))
                    except OSError:pass
            else:self.msg.showerror('Monthly export failed',msg,parent=self.root)
        launch_worker(work,'Comparative HTML export');self.root.after(100,finish)
    buttons=T.Frame(w);buttons.pack(fill='x',padx=16,pady=8)
    for title,fn in [('Fetch selected period from Tally',fetch),('Import ageing CSV',age),('CSV template',template),('Audited PDF',aud)]:T.Button(buttons,text=title,command=lambda f=fn:self.safe(f)).pack(side='left',padx=3)
    extra=T.Frame(w);extra.pack(fill='x',padx=16,pady=5)
    T.Button(extra,text='Fetch FIFO history / FY-to-date',command=lambda:self.safe(history)).pack(side='left',padx=3)
    T.Button(extra,text='Edit P&L notes',command=lambda:self.safe(edit_pnl_notes)).pack(side='left',padx=3)
    T.Button(extra,text='Edit CA / management comments',command=lambda:self.safe(edit_comments)).pack(side='left',padx=3)
    T.Button(extra,text='Private FIFO checks (Excel)',command=lambda:self.safe(export_fifo)).pack(side='left',padx=3)
    T.Label(w,text='Fetch exact monthly P&L snapshots and FY-to-date history for annual projections. FIFO uses the longest saved history ending on each comparison date; no assumed due dates. Audited PDF values require CA review.',wraplength=810).pack(anchor='w',padx=16,pady=9)
    T.Radiobutton(w,text='Uniform FIFO transaction-date ageing (default)',variable=age_mode,value='fifo').pack(anchor='w',padx=16)
    T.Radiobutton(w,text='Verified due-date ageing (CSV, separate methodology)',variable=age_mode,value='due').pack(anchor='w',padx=16)
    T.Checkbutton(w,text='Automatically fetch missing comparison periods, YTD and longer FIFO history before export',variable=auto_fetch).pack(anchor='w',padx=16)
    T.Checkbutton(w,text='Include party names in supporting ageing (otherwise anonymised)',variable=party_choice).pack(anchor='w',padx=16)
    actions=T.Frame(w);actions.pack(fill='x',padx=16,pady=12);T.Button(actions,text='Load custom period in workspace',command=lambda:self.safe(lambda:custom(True))).pack(side='left',padx=3);T.Button(actions,text='Generate custom-period HTML',command=lambda:self.safe(custom)).pack(side='left',padx=3);T.Button(actions,text='Generate interactive monthly HTML',style='Blue.TButton',command=lambda:self.safe(save)).pack(side='right',padx=3);mvar.trace_add('write',lambda *_:refresh());refresh()

def _audit_entry(self,parent,company,path,text,refresh):
    T=self.ttk;w=self.tk.Toplevel(parent);w.title('Verify audited statement figures');w.geometry('1060x790');w.transient(parent);w.grab_set();top=T.Frame(w);top.pack(fill='x',padx=12,pady=8)
    T.Label(top,text='Audited comparison (verified figures only; enter INR, not lakhs)').pack(anchor='w')
    dates=T.Frame(top);dates.pack(fill='x');d=datetime.date.fromisoformat(self.m['period'][-10:]);fy=d.year if d.month>=4 else d.year-1;a=self.tk.StringVar(value=f'{fy-1}-04-01');b=self.tk.StringVar(value=f'{fy}-03-31');
    for name,var in [('Period start',a),('Period end',b)]:T.Label(dates,text=name).pack(side='left');T.Entry(dates,textvariable=var,width=12).pack(side='left',padx=5)
    T.Label(top,text='Review PDF text on right. If no local PDF reader or scanned PDF, open the original PDF separately and transcribe verified values. Leave unknown fields blank.',wraplength=980).pack(anchor='w',pady=6)
    body=T.Frame(w);body.pack(fill='both',expand=True,padx=12);left=T.Frame(body);left.pack(side='left',fill='both',expand=True);right=T.Frame(body);right.pack(side='right',fill='both',expand=True)
    c=self.tk.Canvas(left,highlightthickness=0,width=475);c.pack(side='left',fill='both',expand=True);scroll=T.Scrollbar(left,orient='vertical',command=c.yview);scroll.pack(side='right',fill='y');c.configure(yscrollcommand=scroll.set);grid=T.Frame(c);c.create_window((0,0),window=grid,anchor='nw');grid.bind('<Configure>',lambda e:c.configure(scrollregion=c.bbox('all')))
    t=self.tk.Text(right,wrap='none',width=54);t.pack(side='left',fill='both',expand=True);s=T.Scrollbar(right,command=t.yview);s.pack(side='right',fill='y');t.configure(yscrollcommand=s.set);t.insert('1.0',text or 'PDF text unavailable. Open original PDF in your local viewer; enter verified figures on left.');t.configure(state='disabled')
    fields={};rfields={}
    for i,(k,n,_) in enumerate(_AUDIT_PL+_MONTH_BS+[(k,n,l) for k,n,l in _BS_DETAIL if k not in {z[0] for z in _MONTH_BS} and k!='funds_total']+[(k,n,l) for k,n,l in _ANNUAL_LINES if k not in {z[0] for z in _AUDIT_PL+_MONTH_BS}]):
        T.Label(grid,text=n).grid(row=i,column=0,sticky='w',padx=4,pady=3);v=self.tk.StringVar();fields[k]=v;T.Entry(grid,textvariable=v,width=16).grid(row=i,column=1,padx=4)
    offset=len(fields);T.Label(grid,text='Audited ratios (optional, verified units)').grid(row=offset,column=0,sticky='w',pady=6)
    for i,(cat,k,n) in enumerate(_CLIENT_PRIMARY,offset+1):
        T.Label(grid,text=n).grid(row=i,column=0,sticky='w',padx=4,pady=3);v=self.tk.StringVar();rfields[k]=v;T.Entry(grid,textvariable=v,width=16).grid(row=i,column=1,padx=4)
    def save():
        aa=datetime.date.fromisoformat(a.get()).isoformat();bb=datetime.date.fromisoformat(b.get()).isoformat()
        if aa>bb:raise ValueError('Invalid audited period')
        def parse_fields(ff):
            out={}
            for k,v in ff.items():
                if v.get().strip():
                    x=month_number(v.get().replace(',',''))
                    if x is None:raise ValueError('Invalid audited amount for '+k)
                    out[k]=str(x)
            return out
        vals=parse_fields(fields);rat=parse_fields(rfields)
        if not vals and not rat:raise ValueError('Enter at least one verified value')
        if not self.msg.askyesno('Confirm audited reference',f'Confirm audited statements belong to {company}, {aa} to {bb}, and amounts/units have been checked against the PDF. This is reference data only; Tally actuals are unchanged.',parent=w):return
        record={'company':company,'start':aa,'end':bb,'values':vals,'ratios':rat,'source_hash':digest(Path(path).read_bytes()),'source_name':Path(path).name,'confirmed':now()}
        with self.v.transaction() as db:
            db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'audit',bb),json.dumps(record)));self.v.log('audited_reference_verified',company+' '+bb)
        w.destroy();parent.grab_set();refresh()
    T.Button(w,text='Save verified audited reference',style='Blue.TButton',command=lambda:self.safe(save)).pack(pady=8)
    w.protocol('WM_DELETE_WINDOW',lambda:(w.destroy(),parent.grab_set()))

MISDesktop.__init__=_monthly_init
MISDesktop.monthly_dialog=_monthly_dialog
# Make monthly comparative HTML the ordinary Export path, retain prior formats explicitly.
def _export_39(self,only_pdf=False):
    if self.m and self.v.db.execute('SELECT 1 FROM ab_stale WHERE snapshot=?',(self.m['snapshot'],)).fetchone():raise ValueError('Selected data has a historical revision. Refresh exact period before generating new reports.')
    if only_pdf:return _legacy_export_39(self,True)
    ans=self.msg.askyesnocancel('Report export','Yes: comparative monthly HTML (recommended).\nNo: previous concise MIS / ratios-only Office and PDF exports.\nCancel: return.',parent=self.root)
    if ans is True:return self.monthly_dialog()
    if ans is False:return _legacy_export_39(self,False)
MISDesktop.export_report=_export_39

# Integrated single-user client data manager. No multi-user or cloud database.
CLIENT_SCHEMA = '''
CREATE TABLE IF NOT EXISTS ab_clients(id TEXT PRIMARY KEY,name TEXT NOT NULL UNIQUE);
CREATE TABLE IF NOT EXISTS ab_units(id TEXT PRIMARY KEY,client TEXT NOT NULL REFERENCES ab_clients(id),name TEXT NOT NULL,workspace TEXT NOT NULL UNIQUE,UNIQUE(client,name));
CREATE TABLE IF NOT EXISTS ab_sources(id TEXT PRIMARY KEY,unit TEXT NOT NULL REFERENCES ab_units(id),company TEXT NOT NULL,fy TEXT NOT NULL,UNIQUE(unit,fy));
CREATE TABLE IF NOT EXISTS ab_imports(snapshot TEXT PRIMARY KEY REFERENCES snapshots(id),source TEXT NOT NULL REFERENCES ab_sources(id),count INTEGER NOT NULL,changed INTEGER NOT NULL,removed INTEGER NOT NULL,added INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS ab_stale(snapshot TEXT PRIMARY KEY REFERENCES snapshots(id),reason TEXT NOT NULL,detected TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ab_revision_review(snapshot TEXT NOT NULL REFERENCES snapshots(id),comparison TEXT NOT NULL,reason TEXT NOT NULL,detected TEXT NOT NULL,PRIMARY KEY(snapshot,comparison));
CREATE INDEX IF NOT EXISTS ab_revision_snapshot ON ab_revision_review(snapshot);
CREATE TABLE IF NOT EXISTS ab_archive(id TEXT PRIMARY KEY,workspace TEXT NOT NULL,period TEXT NOT NULL,created TEXT NOT NULL,version TEXT NOT NULL,hash TEXT NOT NULL,payload BLOB NOT NULL,source_ids TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ab_consolidation_review(client TEXT NOT NULL REFERENCES ab_clients(id),start TEXT NOT NULL,end TEXT NOT NULL,source_ids TEXT NOT NULL,confirmed TEXT NOT NULL,PRIMARY KEY(client,start,end));
CREATE TABLE IF NOT EXISTS ab_eliminations(id TEXT PRIMARY KEY,client TEXT NOT NULL REFERENCES ab_clients(id),start TEXT NOT NULL,end TEXT NOT NULL,kind TEXT NOT NULL,unit_a TEXT NOT NULL REFERENCES ab_units(id),unit_b TEXT NOT NULL REFERENCES ab_units(id),value TEXT NOT NULL,evidence TEXT NOT NULL,ref_a TEXT NOT NULL,ref_b TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS ab_market_raw(id TEXT PRIMARY KEY,source TEXT NOT NULL REFERENCES ab_sources(id),start TEXT NOT NULL,end TEXT NOT NULL,created TEXT NOT NULL,payload BLOB NOT NULL);
CREATE INDEX IF NOT EXISTS ab_market_period ON ab_market_raw(source,start,end,created);
CREATE TABLE IF NOT EXISTS ab_market_prefix(unit TEXT NOT NULL REFERENCES ab_units(id),prefix TEXT NOT NULL,district TEXT NOT NULL,PRIMARY KEY(unit,prefix));
CREATE TABLE IF NOT EXISTS ab_market_item(unit TEXT NOT NULL REFERENCES ab_units(id),item TEXT NOT NULL,supplier TEXT NOT NULL,brand TEXT NOT NULL,size TEXT NOT NULL,uom TEXT NOT NULL,factor TEXT NOT NULL,PRIMARY KEY(unit,item,uom));
CREATE TABLE IF NOT EXISTS ab_market_supplier(client TEXT NOT NULL REFERENCES ab_clients(id),month TEXT NOT NULL,supplier TEXT NOT NULL,district TEXT NOT NULL,brand TEXT NOT NULL,size TEXT NOT NULL,qty TEXT NOT NULL,evidence TEXT NOT NULL,PRIMARY KEY(client,month,supplier,district,brand,size));
CREATE INDEX IF NOT EXISTS ab_snap_period ON snapshots(company,start,end,created);
CREATE INDEX IF NOT EXISTS ab_archive_period ON ab_archive(workspace,period,created);
'''
_old_vault_init40=Vault.__init__
def _vault_init40(self,*a,**kw):
    _old_vault_init40(self,*a,**kw)
    try:
        changed=ensure_client_schema(self.db)
        # Persist schema migration before subsequent transactions can roll back.
        if changed:self.save()
    except BaseException:self.close();raise
Vault.__init__=_vault_init40

def ensure_client_schema(db):
    new=not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='ab_revision_review'").fetchone()
    db.executescript(CLIENT_SCHEMA)
    migrated=bool(db.execute('SELECT 1 FROM ab_stale LIMIT 1').fetchone())
    with db:
        # 0.4.0 treated absent identifiers and XML differences as proof of revision.
        # Preserve the original evidence as an unconfirmed review, not a hard exclusion.
        db.execute("INSERT OR IGNORE INTO ab_revision_review SELECT snapshot,'legacy-0.4.0',reason,detected FROM ab_stale")
        db.execute('DELETE FROM ab_stale')
    return new or migrated

def revision_notes(db,sid):
    rows=db.execute('SELECT reason FROM ab_revision_review WHERE snapshot=? ORDER BY detected DESC LIMIT 3',(sid,)).fetchall()
    return [r[0] for r in rows]

def snapshot_coverage(db,sid):
    kinds={r[0] for r in db.execute('SELECT kind FROM raw WHERE snapshot=?',(sid,))}
    # An empty master list is not evidence of a zero-balance business.
    ledgers=db.execute('SELECT count(*) FROM ledgers WHERE snapshot=?',(sid,)).fetchone()[0]
    native=int('profit_loss' in kinds)+int('balance_sheet' in kinds)+int('stock_summary' in kinds)
    return (bool(ledgers and set(CORE_KINDS)<=kinds),bool(ledgers),len(kinds & set(CORE_KINDS)),native,len(kinds))

def preferred_exact_snapshot(db,company,a,b):
    rows=db.execute('SELECT id FROM snapshots WHERE company=? AND start=? AND end=? ORDER BY created DESC,id DESC',(company,a,b)).fetchall()
    if not rows:return None
    # A usable complete core outranks a newer limited core. Within the same
    # coverage class the most recent exact period wins; never merge snapshots.
    return max(rows,key=lambda r:snapshot_coverage(db,r[0]))

def fallback_note(db,sid):
    row=db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(sid,)).fetchone()
    if not row:return ''
    latest=db.execute('SELECT id FROM snapshots WHERE company=? AND start=? AND end=? ORDER BY created DESC,id DESC LIMIT 1',tuple(row)).fetchone()
    if latest and latest[0]!=sid:
        return 'An older exact snapshot has been selected because a later import has different or incomplete coverage. Verify or refresh this period before relying on its figures.'
    return ''

def client_fy(d):
    x=datetime.date.fromisoformat(d);return str(x.year if x.month>=4 else x.year-1)
def source_for(db,workspace,a,b):
    u=db.execute('SELECT id FROM ab_units WHERE workspace=?',(workspace,)).fetchone()
    if not u:return None
    if client_fy(a)!=client_fy(b):raise ValueError('Registered unit: import separately within each financial year. Cross-year source files must not be mixed.')
    r=db.execute('SELECT * FROM ab_sources WHERE unit=? AND fy=?',(u[0],client_fy(a))).fetchone()
    if not r:raise ValueError('No Tally source registered for '+workspace+' / FY '+client_fy(a)+'-'+str(int(client_fy(a))+1)[-2:]+'. Open Client / Data Manager > Register financial-year Tally source, or import the actual company directly in Tally connection.')
    return r

def expand_registered_periods(db,workspace,periods):
    if not db.execute('SELECT 1 FROM ab_units WHERE workspace=?',(workspace,)).fetchone():return list(periods),[]
    output=set();notes=[]
    for a,b in periods:
        if client_fy(a)==client_fy(b):output.add((a,b));continue
        notes.append('Cross-FY range '+a+' to '+b+' is split into individual FY imports. Exact cross-FY P&L and continuous FIFO are not inferred; current-FY history is used where available.')
        cursor=datetime.date.fromisoformat(a);last=datetime.date.fromisoformat(b)
        while cursor<=last:
            fy=int(client_fy(cursor.isoformat()));stop=min(last,datetime.date(fy+1,3,31));lo,hi=str(cursor),str(stop)
            preferred=preferred_exact_snapshot(db,workspace,lo,hi)
            if not preferred or not snapshot_coverage(db,preferred[0])[0]:output.add((lo,hi))
            cursor=stop+datetime.timedelta(days=1)
    return sorted(output,key=lambda p:(p[1],p[0])),notes

def register_client(vault,n):
    n=n.strip()
    if not n:raise ValueError('Client name required')
    i=uuid.uuid4().hex
    with vault.transaction() as db:
        db.execute('INSERT INTO ab_clients VALUES(?,?)',(i,n));vault.log('client_created',i)
    return i

def register_unit(vault,c,n,legacy=None):
    n=n.strip();db=vault.db
    if not n:raise ValueError('Unit name required')
    cn=db.execute('SELECT name FROM ab_clients WHERE id=?',(c,)).fetchone()
    if not cn:raise ValueError('Unknown client')
    i=uuid.uuid4().hex;workspace=legacy or f'{cn[0]} / {n} [{i[:8]}]'
    with vault.transaction() as db:
        if legacy and not db.execute('SELECT 1 FROM snapshots WHERE company=?',(legacy,)).fetchone():raise ValueError('Legacy company not found')
        if not legacy and db.execute('SELECT 1 FROM snapshots WHERE company=?',(workspace,)).fetchone():raise ValueError('Workspace already exists')
        db.execute('INSERT INTO ab_units VALUES(?,?,?,?)',(i,c,n,workspace));vault.log('unit_created',i)
    return i

def register_source(vault,u,company,fy):
    company=company.strip();fy=str(fy).strip()
    if not company or not re.fullmatch(r'\d{4}',fy) or not 1900<=int(fy)<=2200:raise ValueError('Enter exact Tally company name and FY starting year, e.g. 2026')
    i=uuid.uuid4().hex
    with vault.transaction() as db:
        if db.execute('SELECT 1 FROM ab_sources s JOIN ab_units u ON u.id=s.unit WHERE u.client=(SELECT client FROM ab_units WHERE id=?) AND s.fy=? AND s.company=? COLLATE NOCASE',(u,fy,company)).fetchone():raise ValueError('This company name is already registered for this client and financial year')
        db.execute('INSERT INTO ab_sources VALUES(?,?,?,?)',(i,u,company,fy));vault.log('tally_source_registered',i)
    return i

def record_client_import(db,sid,company,a,b):
    src=source_for(db,company,a,b)
    if not src:return
    changed=removed=added=0
    # Compare one representative per overlapping exact range, scoped to the
    # same registered source. Legacy unlinked records have uncertain identity.
    seen=set(); affected=[]
    rows=db.execute('SELECT p.id,p.start,p.end FROM snapshots p JOIN ab_imports i ON i.snapshot=p.id WHERE p.company=? AND p.id<>? AND p.start<=? AND p.end>=? AND i.source=? ORDER BY p.created DESC,p.id DESC',(company,sid,b,a,src['id'])).fetchall()
    for old in rows:
        period=(old['start'],old['end']);oid=old['id']
        if period in seen:continue
        seen.add(period);lo=max(a,period[0]);hi=min(b,period[1])
        if not all(db.execute("SELECT 1 FROM raw WHERE snapshot=? AND kind='vouchers'",(v,)).fetchone() for v in (sid,oid)):continue
        c,r,n=overlap_counts42(db,oid,sid,lo,hi)
        changed+=c;removed+=r;added+=n
        if c or r or n:
            reason=f'Overlap review: {c} differing, {r} absent, {n} additional voucher identifiers. Export scope, normalization and actual revisions must be checked; absence does not prove deletion.'
            db.execute('INSERT OR REPLACE INTO ab_revision_review VALUES(?,?,?,?)',(oid,sid,reason,now()))
            affected.append(oid)
    db.execute('INSERT INTO ab_imports VALUES(?,?,?,?,?,?)',(sid,src['id'],db.execute('SELECT count(*) FROM vouchers WHERE snapshot=?',(sid,)).fetchone()[0],changed,removed,added))
    if affected:
        # Do not cascade hard stale flags to all later periods. Keep immutable
        # evidence and tell the reviewer that differences need reconciliation.
        reason=f'Overlap review: {changed} differing, {removed} absent, {added} additional identifiers (across compared periods). No deletion or confirmed financial change inferred. Reconcile affected dates and later balances before reliance.'
        db.execute('INSERT OR REPLACE INTO ab_revision_review VALUES(?,?,?,?)',(sid,sid,reason,now()))
        issue(db,sid,'Historical revision review',reason)

# Route all existing exact-period and comparative fetching through registered source names.
_old_connector40=Desktop.connector
def _connector40(self):
    c=_old_connector40(self);db=self.v.db;original=c.extract
    def routed(workspace,a,b,**kw):
        src=source_for(db,workspace,a,b);return original(src['company'] if src else workspace,a,b,**kw)
    c.extract=routed;return c
Desktop.connector=_connector40

def _archive(vault,workspace,period,payload,ids=None):
    rid=uuid.uuid4().hex
    if ids is None:ids=[r[0] for r in vault.db.execute('SELECT id FROM snapshots WHERE company=? ORDER BY created',(workspace,))]
    with vault.transaction() as db:
        db.execute('INSERT INTO ab_archive VALUES(?,?,?,?,?,?,?,?)',(rid,workspace,period,now(),VERSION,digest(payload),zlib.compress(payload,6),json.dumps(ids)));vault.log('report_archived',rid)
    return rid

# Portable backups use Windows CNG AES-256-GCM, authenticated header, and PBKDF2.
PORTABLE_MAGIC=b'FIMS-PORTABLE-AESGCM-1\0'
def _aes_gcm(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def portable_pack(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def portable_unpack(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def validate_database(plain):
    db=sqlite3.connect(':memory:');db.row_factory=sqlite3.Row
    try:
        db.deserialize(plain)
        if db.execute('PRAGMA integrity_check').fetchone()[0]!='ok':raise ValueError('SQLite integrity check failed')
        if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('Database foreign key check failed')
        if db.execute("SELECT v FROM metadata WHERE k='schema'").fetchone()[0]!='1':raise ValueError('Unsupported database schema')
        return db
    except BaseException:db.close();raise

def portable_backup(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def portable_restore(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

# Market collection intentionally separate from financial extraction.
COLLECTIONS['market_vouchers']=('Voucher','GUID,MasterID,AlterID,Date,VoucherTypeName,VoucherNumber,IsCancelled,IsOptional,AllInventoryEntries.*,InventoryEntries.*,AllLedgerEntries.InventoryAllocations.*')
Connector.LABELS['market_vouchers']='Market inventory voucher quantities'
def market_quantities(db,source,month,sales_types,return_types):
    a,b=month_bounds(month);src=db.execute('SELECT * FROM ab_sources WHERE id=?',(source,)).fetchone()
    if not src:raise ValueError('Unknown market source')
    raw=db.execute('SELECT payload FROM ab_market_raw WHERE source=? AND start=? AND end=? ORDER BY created DESC,id DESC LIMIT 1',(source,a,b)).fetchone()
    if not raw:raise ValueError('Import exact market month first')
    prefixes=list(db.execute('SELECT prefix,district FROM ab_market_prefix WHERE unit=? ORDER BY length(prefix) DESC',(src['unit'],)))
    items={(r['item'],r['uom']):r for r in db.execute('SELECT * FROM ab_market_item WHERE unit=?',(src['unit'],))}
    results=defaultdict(lambda:D(0));problems=[];seen=set();root=parse(raw[0]);sales={mis_norm(t) for t in sales_types};returns={mis_norm(t) for t in return_types}
    if not sales or sales&returns:raise ValueError('Configure distinct sales and quantity-return voucher types')
    records=list(root.iter('VOUCHER'))
    if not records:problems.append('No vouchers returned; verify source completeness before calculating coverage.')
    for v in records:
        typ=mis_norm(v.findtext('VOUCHERTYPENAME'));num=v.findtext('VOUCHERNUMBER') or '';uid=v.findtext('GUID') or v.findtext('MASTERID')
        if typ not in sales|returns or any(mis_norm(v.findtext(t))=='yes' for t in ('ISCANCELLED','ISOPTIONAL')):continue
        dt=v.findtext('DATE') or ''
        if not uid or uid in seen or not re.fullmatch(r'\d{8}',dt) or not a.replace('-','')<=dt<=b.replace('-',''):
            problems.append(num+': duplicate/missing identifier or date outside period');continue
        seen.add(uid);matches=[r for r in prefixes if num.startswith(r[0])]
        if not matches:problems.append(num+': district prefix not mapped');continue
        district=matches[0][1];lines=v.findall('ALLINVENTORYENTRIES.LIST') or v.findall('INVENTORYENTRIES.LIST')
        if not lines:lines=[e for l in v.findall('ALLLEDGERENTRIES.LIST') for e in l.findall('INVENTORYALLOCATIONS.LIST')]
        if not lines:problems.append(num+': no inventory quantities (or value-only credit note)');continue
        for line in lines:
            item=line.findtext('STOCKITEMNAME') or '';qty=(line.findtext('ACTUALQTY') or '').strip();m=re.fullmatch(r'([+-]?[0-9][0-9,]*(?:\.[0-9]+)?)\s*(.*?)',qty)
            if not m or (item,m[2]) not in items:problems.append(num+': unmapped item/unit or unavailable actual quantity: '+item+' '+qty);continue
            r=items[item,m[2]];factor=D(r['factor']);q=abs(D(m[1].replace(',','')))*factor
            if not factor.is_finite() or factor<=0 or not q.is_finite():raise ValueError('Invalid conversion factor')
            results[(r['supplier'],district,r['brand'],r['size'])]+=q*(1 if typ in sales else -1)
    return results,problems

def market_report(db,client,month,lag,sales_types,return_types):
    ref=month_shift(month,-lag);sources=list(db.execute('SELECT s.id,u.name FROM ab_sources s JOIN ab_units u ON u.id=s.unit WHERE u.client=? AND s.fy=?',(client,client_fy(month+'-01'))));expected=db.execute('SELECT count(*) FROM ab_units WHERE client=?',(client,)).fetchone()[0]
    combined=defaultdict(lambda:D(0));unit_rows=[];problems=[]
    if len(sources)!=expected:problems.append('Not every registered unit has a source for this financial year.')
    for source,n in sources:
        try:q,p=market_quantities(db,source,month,sales_types,return_types)
        except ValueError as ex:problems.append(n+': '+str(ex));continue
        problems.extend(n+': '+x for x in p)
        for k,v in q.items():combined[k]+=v;unit_rows.append([n,*k,str(v)])
    supplier={(r['supplier'],r['district'],r['brand'],r['size']):D(r['qty']) for r in db.execute('SELECT * FROM ab_market_supplier WHERE client=? AND month=?',(client,ref))}
    rows=[]
    for k in sorted(combined.keys()|supplier.keys()):
        # Missing client quantity is not treated as zero. Coverage withheld whenever source mapping incomplete.
        q=combined.get(k);den=supplier.get(k);coverage=mis_div(q,den,100) if not problems else None
        rows.append([*k,amount(q),amount(den),amount(coverage)])
    return rows,unit_rows,problems,ref

# Confirmed eliminations are management adjustments only, tied to exact source snapshots.
ELIM_KINDS=('Internal sale / purchase','Reciprocal trade balance','Closing unrealised inventory profit','Opening unrealised inventory profit')
def consolidated_values(db,client,a,b):
    units=list(db.execute('SELECT * FROM ab_units WHERE client=? ORDER BY name',(client,)))
    if len(units)<2:raise ValueError('At least two units are required')
    data=[];notes=[];ids=[];cache={}
    for u in units:
        d=load_exact_period(db,u['workspace'],a,b,cache)
        if not d['sid'] or not d['values']:raise ValueError('Exact period missing for '+u['name']+' — import it first; no prorating')
        if db.execute('SELECT 1 FROM ab_stale WHERE snapshot=?',(d['sid'],)).fetchone():raise ValueError('Refresh affected exact snapshot for '+u['name'])
        data.append((u,d['values']));ids.append(d['sid']);notes.append(u['name']+': '+d['status'])
    keys=set().union(*(v.keys() for _,v in data));combined={k:mis_add(*(v.get(k) for _,v in data)) for k in keys};adjust=defaultdict(lambda:D(0));used=set();working=[]
    for r in db.execute('SELECT * FROM ab_eliminations WHERE client=? AND start=? AND end=? ORDER BY id',(client,a,b)):
        if r['ref_a'] not in ids or r['ref_b'] not in ids:raise ValueError('Elimination references a superseded snapshot. Review and recreate.')
        if r['unit_a']==r['unit_b']:raise ValueError('Elimination units must differ')
        k=r['kind'];x=D(r['value']);token=(k,r['unit_a'],r['unit_b'],r['evidence'])
        if token in used:raise ValueError('Duplicate elimination evidence')
        used.add(token)
        if k==ELIM_KINDS[0]:fields={'sales':-x,'purchases':-x,'cogs':-x}
        elif k==ELIM_KINDS[1]:fields={i:-x for i in ('debtors','creditors','ca','cl','assets','liabs','funds_total')}
        elif k==ELIM_KINDS[2]:fields={i:-x for i in ('stock_close','inventory','gross','mgross','book','capital','funds_total','assets','ca')};fields['cogs']=x
        elif k==ELIM_KINDS[3]:fields={'stock_open':-x,'cogs':-x,'gross':x,'mgross':x,'book':x}
        else:raise ValueError('Unknown elimination type')
        for f,d in fields.items():
            if combined.get(f) is None:raise ValueError('Cannot apply elimination to unavailable '+f)
            adjust[f]+=d
        working.append([k,str(x),r['evidence'],r['ref_a'],r['ref_b']])
    out={k:(v+adjust[k] if v is not None else None) for k,v in combined.items()}
    for k in ('sales','purchases','debtors','creditors','inventory'):
        if combined.get(k) is not None and combined[k]>=0 and out.get(k) is not None and out[k]<0:raise ValueError('Elimination exceeds combined '+k)
    out['gross_calc']=mis_sub(mis_add(out.get('sales'),out.get('direct_income')),out.get('cogs'));out['gross_reclass']=mis_sub(out.get('mgross'),out.get('gross'));out['calc_ebitda']=mis_sub(mis_add(out.get('mgross'),out.get('other_income')),out.get('opex'));out['calc_ebit']=mis_sub(out['calc_ebitda'],out.get('dep'));out['calc_pbt']=mis_sub(out['calc_ebit'],out.get('finance'));out['calc_net']=mis_sub(out['calc_pbt'],out.get('tax'));out['profit_gap']=mis_sub(out.get('book'),out['calc_net']);out['gross_margin']=mis_div(out.get('gross'),out.get('sales'),100);out['net_margin']=mis_div(out.get('book'),out.get('sales'),100);out['wc']=mis_sub(out.get('ca'),out.get('cl'));out['funds_total']=mis_add(out.get('capital'),out.get('liabs'))
    return data,combined,out,working,notes,ids

def simple_report(title,subtitle,sections,notes=''):
    E=html.escape
    body=''
    for name,headers,rows in sections:
        body+='<section><h2>'+E(name)+'</h2><div class="tablewrap"><table><thead><tr>'+''.join('<th>'+E(str(h))+'</th>' for h in headers)+'</tr></thead><tbody>'+''.join('<tr>'+''.join('<td>'+E('—' if v is None else str(v))+'</td>' for v in r)+'</tr>' for r in rows)+'</tbody></table></div></section>'
    return ('<!doctype html><html><head><meta charset="utf-8"><meta http-equiv="Content-Security-Policy" content="default-src \'none\'; style-src \'unsafe-inline\'; script-src \'unsafe-inline\'; base-uri \'none\'"><title>'+E(title)+'</title><style>'+_MONTHLY_CLIENT_CSS+'section{display:block!important}td:first-child{text-align:left}td{text-align:right}@media print{section{break-inside:auto}tr{break-inside:avoid}thead{display:table-header-group}}</style></head><body><header><h1>'+E(title)+'</h1><p>'+E(subtitle)+'</p></header><main><button onclick="window.print()">Print / PDF</button><p class="notice">'+E(notes)+'</p>'+body+'</main></body></html>').encode()

# Desktop integration; all operations retain the original single-user login.
def _choice(self,title,rows):
    if not rows:raise ValueError('No records available for '+title)
    w=self.tk.Toplevel(self.root);w.title(title);w.geometry('850x400');w.transient(self.root);w.grab_set();T=self.ttk;lb=self.tk.Listbox(w,exportselection=False,font=('Segoe UI',11));lb.pack(fill='both',expand=True,padx=12,pady=12)
    for key,label in rows:lb.insert('end',label)
    lb.selection_set(0);out=[None]
    def choose():
        sel=lb.curselection()
        if sel:out[0]=rows[sel[0]][0];w.destroy()
    T.Button(w,text='Select',command=choose,style='Blue.TButton').pack(pady=8);lb.bind('<Double-1>',lambda _:choose());self.root.wait_window(w);return out[0]

def _ask40(self,title,prompt,initial=None,secret=False):
    kw={'parent':self.root}
    if initial is not None:kw['initialvalue']=initial
    if secret:kw['show']='*'
    v=self.ask.askstring(title,prompt,**kw)
    if v is None:raise ExtractionCancelled('Operation cancelled')
    if not v.strip():raise ValueError('Value required: '+prompt)
    return v if secret else v.strip()

def _choose_client(self):
    c=_choice(self,'Select client',[(r[0],r[1]) for r in self.v.db.execute('SELECT id,name FROM ab_clients ORDER BY name')]);
    if not c:raise ExtractionCancelled('Selection cancelled')
    return c

def _choose_unit(self,c):
    u=_choice(self,'Select business unit',[(r[0],r[1]+' | '+r[2]) for r in self.v.db.execute('SELECT id,name,workspace FROM ab_units WHERE client=? ORDER BY name',(c,))]);
    if not u:raise ExtractionCancelled('Selection cancelled')
    return u

def _period40(self):
    a=_ask40(self,'Reporting period','From date (YYYY-MM-DD)',self.start.get());b=_ask40(self,'Reporting period','To date (YYYY-MM-DD)',self.end.get());custom_periods(a,b);return a,b

def _ui_clients(self):
    c=self.v.db
    action=_choice(self,'Client and data manager',[(x,x) for x in ('Create client','Create business unit','Link existing company history to new unit','Register financial-year Tally source','Import / refresh a selected unit and period','Open saved unit snapshot','Import history and revision checks','Historical report archive','Consolidated management report','Record verified inter-unit elimination','Review / withdraw elimination','Inter-unit candidate review','Market Intelligence')])
    if not action:return
    if action=='Create client':register_client(self.v,_ask40(self,'Client master','Client name'));return self.msg.showinfo('Client master','Client created.')
    if action=='Backup and recovery':return _backup_menu(self)
    if action=='Historical report archive':return _ui_archive(self)
    if action=='Market Intelligence':return _market_menu(self)
    client=_choose_client(self)
    if action in ('Create business unit','Link existing company history to new unit'):
        n=_ask40(self,'Unit master','Business unit name');legacy=None
        if action.startswith('Link'):
            legacy=_choice(self,'Choose existing company — all years and metadata will remain together',[(r[0],r[0]) for r in c.execute('SELECT DISTINCT company FROM snapshots WHERE company NOT IN (SELECT workspace FROM ab_units) ORDER BY company')]);
            if not legacy:return
            if not self.msg.askyesno('Confirm legacy identity','Confirm every existing snapshot and associated budget for '+legacy+' belongs exclusively to this client and unit. This preserves its original workspace key.'):return
        register_unit(self.v,client,n,legacy);return self.msg.showinfo('Unit master','Unit registered. Register its financial-year Tally sources next.')
    if action=='Consolidated management report':return _ui_consolidation(self,client)
    if action=='Record verified inter-unit elimination':return _ui_elimination(self,client)
    if action=='Review / withdraw elimination':
        r=_choice(self,'Confirmed elimination records',[(x[0],f'{x[1]} to {x[2]} | {x[3]} | INR {x[4]} | {x[5]}') for x in c.execute('SELECT id,start,end,kind,value,evidence FROM ab_eliminations WHERE client=? ORDER BY start,end,id',(client,))])
        if r and self.msg.askyesno('Withdraw elimination','Remove this confirmed adjustment from future reports? Archived reports and original Tally records remain unchanged.'):
            with self.v.transaction() as db:
                row=db.execute('SELECT start,end FROM ab_eliminations WHERE id=? AND client=?',(r,client)).fetchone()
                if row:db.execute('DELETE FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,row[0],row[1]));db.execute('DELETE FROM ab_eliminations WHERE id=? AND client=?',(r,client));self.v.log('elimination_withdrawn',r)
        return
    if action=='Inter-unit candidate review':return _ui_candidates(self,client)
    if action=='Import history and revision checks':
        rows=c.execute('SELECT u.name,s.company,p.start,p.end,p.created,p.status,i.count,i.changed,i.removed,i.added,coalesce((SELECT r.reason FROM ab_revision_review r WHERE r.snapshot=p.id ORDER BY detected DESC LIMIT 1),\'\') FROM snapshots p JOIN ab_units u ON u.workspace=p.company LEFT JOIN ab_imports i ON i.snapshot=p.id LEFT JOIN ab_sources s ON s.id=i.source LEFT JOIN ab_stale st ON st.snapshot=p.id WHERE u.client=? ORDER BY p.created DESC',(client,)).fetchall();return self.text_window('Import history and revisions','\n\n'.join(' | '.join(display(v) for v in r) for r in rows) or 'No imports yet')
    unit=_choose_unit(self,client);u=c.execute('SELECT * FROM ab_units WHERE id=?',(unit,)).fetchone();workspace=u['workspace']
    if action=='Register financial-year Tally source':
        name=_ask40(self,'Source registration','Exact individual member Tally company name (never the group company)');fy=_ask40(self,'Source registration','Financial year starting year (e.g. 2026)',client_fy(datetime.date.today().isoformat()))
        if not self.msg.askyesno('Confirm source','Confirm this is the individual unit company, not the group company, and belongs to the selected client/unit/FY.'):return
        register_source(self.v,unit,name,fy);return self.msg.showinfo('Source registration','Source registered.')
    if action=='Open saved unit snapshot':
        sid=_choice(self,'Saved exact periods',[(r[0],f'{r[1]} to {r[2]} | {r[3]}'+(' | REVIEW REQUIRED' if r[4] else '')) for r in c.execute('SELECT p.id,p.start,p.end,p.created,(SELECT r.reason FROM ab_revision_review r WHERE r.snapshot=p.id ORDER BY detected DESC LIMIT 1) FROM snapshots p WHERE p.company=? ORDER BY p.created DESC',(workspace,))]);
        if sid:
            if revision_notes(c,sid) or fallback_note(c,sid):
                self.msg.showwarning('Historical snapshot review','Saved data is available, but import differences or coverage need review. Refresh the exact period before relying on the figures.')
            self.reload(sid)
        return
    a,b=_period40(self);source_for(c,workspace,a,b);self.company.set(workspace);self.start.set(a);self.end.set(b)
    if not self.conn_visible:self.toggle_connection()
    self.extract()

def _ui_archive(self):
    r=_choice(self,'Historical report versions',[(x[0],f'{x[1]} | {x[2]} | {x[3]} | {x[4]}') for x in self.v.db.execute('SELECT id,workspace,period,created,version FROM ab_archive ORDER BY created DESC')]);
    if not r:return
    row=self.v.db.execute('SELECT hash,payload FROM ab_archive WHERE id=?',(r,)).fetchone();p=zlib.decompress(row[1]);
    if digest(p)!=row[0]:raise ValueError('Archived report checksum mismatch')
    path=self.fd.asksaveasfilename(defaultextension='.html',filetypes=[('HTML','*.html')],initialfile='FIMS-archive-'+r[:8]+'.html')
    if path:atomic(path,p);self.msg.showinfo('Archived report','Original historical report saved; unencrypted HTML, keep confidential.')

def _background40(self,title,fn,done):
    if self.busy or self._loading:raise ValueError('Finish existing operation')
    self._loading=True;w=self.tk.Toplevel(self.root);w.title(title);w.transient(self.root);w.protocol('WM_DELETE_WINDOW',lambda:None);self.ttk.Label(w,text=title,padding=20).pack();bar=self.ttk.Progressbar(w,mode='indeterminate');bar.pack(fill='x',padx=16,pady=12);bar.start(12);w.grab_set();q=queue.Queue()
    def worker():
        try:q.put((True,fn()))
        except Exception as ex:diagnostic(title,ex,self.home);q.put((False,str(ex)))
    def poll():
        try:ok,val=q.get_nowait()
        except queue.Empty:self.root.after(100,poll);return
        bar.stop();w.destroy();self._loading=False;self.idle=time.monotonic()
        if ok:self.safe(lambda:done(val))
        else:self.msg.showerror(title,val,parent=self.root)
    launch_worker(worker,title);self.root.after(100,poll)

def _backup_menu(self):
    raise RuntimeError('Backups are disabled in the session edition.')

def _exact_sid(db,u,a,b):
    workspace=db.execute('SELECT workspace FROM ab_units WHERE id=?',(u,)).fetchone()
    r=preferred_exact_snapshot(db,workspace[0],a,b) if workspace else None
    if not r:raise ValueError('Exact snapshot required for both units')
    return r[0]

def _ui_elimination(self,client):
    a,b=_period40(self);ua=_choose_unit(self,client);ub=_choose_unit(self,client)
    if ua==ub:raise ValueError('Choose different source and destination units')
    k=_choice(self,'Elimination type',[(x,x) for x in ELIM_KINDS]);
    if not k:return
    x=D(_ask40(self,'Elimination value','Verified amount in INR, positive; exclude GST for internal sales/purchases'))
    if not x.is_finite() or x<=0:raise ValueError('Enter positive finite amount')
    evidence=_ask40(self,'Supporting evidence','Both voucher references / matching ledger balances / inventory cost working and CA confirmation')
    sa=_exact_sid(self.v.db,ua,a,b);sb=_exact_sid(self.v.db,ub,a,b)
    if not self.msg.askyesno('Confirm management elimination','Confirm matched source evidence, no duplicate adjustment, and correct treatment. This does not change Tally.'):return
    with self.v.transaction() as db:
        db.execute('INSERT INTO ab_eliminations VALUES(?,?,?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex,client,a,b,k,ua,ub,str(x),evidence,sa,sb));db.execute('DELETE FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,a,b));self.v.log('consolidation_elimination_confirmed',client+' '+a+' '+b)

def _ui_candidates(self,client):
    a,b=_period40(self);u1=_choose_unit(self,client);u2=_choose_unit(self,client)
    if u1==u2:raise ValueError('Choose different units')
    s1=_exact_sid(self.v.db,u1,a,b);s2=_exact_sid(self.v.db,u2,a,b)
    p1=_ask40(self,'Inter-unit ledger mapping','Exact counterparty ledger in first unit');p2=_ask40(self,'Inter-unit ledger mapping','Exact counterparty ledger in second unit')
    rows=[]
    for sid,p in ((s1,p1),(s2,p2)):
        if not self.v.db.execute('SELECT 1 FROM ledgers WHERE snapshot=? AND name=?',(sid,p)).fetchone():raise ValueError('Mapped ledger not found: '+p)
        r=self.v.db.execute('SELECT opening,closing FROM ledgers WHERE snapshot=? AND name=?',(sid,p)).fetchone();rows.append('Ledger '+p+' | opening '+display(r[0])+' | closing '+display(r[1]))
        for v in self.v.db.execute('SELECT v.date,v.type,v.number,v.narration,e.amount FROM vouchers v JOIN entries e ON e.snapshot=v.snapshot AND e.uid=v.uid WHERE v.snapshot=? AND e.ledger=? AND v.cancelled=0 AND v.optional=0 ORDER BY v.date,v.uid',(sid,p)):
            rows.append(' | '.join(display(x) for x in v))
    self.text_window('Candidate inter-unit transactions — confirm matching references manually','\n'.join(rows))

def _ui_consolidation(self,client):
    a,b=_period40(self);name=self.v.db.execute('SELECT name FROM ab_clients WHERE id=?',(client,)).fetchone()[0]
    if not self.msg.askyesno('Consolidated management report','Confirm all relevant internal balances and transfers have been reviewed. This report uses only explicitly confirmed eliminations; incomplete or unmatched eliminations remain provisional.'):return
    p=self.fd.asksaveasfilename(defaultextension='.html',initialfile='FIMS-consolidated-'+a+'-'+b+'.html',filetypes=[('HTML','*.html')]);
    if not p:return
    def work():
        db=self.v.db;data,base,out,working,notes,ids=consolidated_values(db,client,a,b);heads=['Particulars']+[u['name'] for u,v in data]+['Combined before elimination','Eliminations','Consolidated'];sections=[]
        def f(v,percent=False):return '—' if v is None else (f'{v:,.2f}%' if percent else mis_indian(v))
        for title,spec in [('Comparative unit P&L',_MONTH_PL),('Balance sheet',_BS_DETAIL),('Working capital',_MONTH_BS)]:
            rows=[]
            for k,n,_ in spec:
                pct=k in _MONTH_PERCENT;before=base.get(k);after=out.get(k)
                if pct:before=mis_div(base.get('gross' if k=='gross_margin' else 'book'),base.get('sales'),100)
                rows.append([n,*[f(v.get(k),pct) for u,v in data],f(before,pct),f(mis_sub(after,before),pct),f(after,pct)])
            sections.append((title,heads,rows))
        with self.v.transaction() as d:
            d.execute('INSERT OR REPLACE INTO ab_consolidation_review VALUES(?,?,?,?,?)',(client,a,b,json.dumps(sorted(ids)),now()));self.v.log('consolidation_scope_reviewed',client+' '+a+' '+b)
        def reviewed(lo,hi):
            rec=db.execute('SELECT source_ids FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,lo,hi)).fetchone()
            if not rec:return {}
            try:
                _,_,vv,_,_,ss=consolidated_values(db,client,lo,hi)
                if sorted(ss)!=json.loads(rec[0]):return {}
                return vv
            except ValueError:return {}
        periods=([month_bounds(b[:7]),month_bounds(month_shift(b[:7],-1)),month_bounds(month_shift(b[:7],-12))] if (a,b)==month_bounds(b[:7]) else custom_periods(a,b));previous=reviewed(*periods[1]);prior=reviewed(*periods[2])
        sections.append(('Historical consolidated performance',['Measure',a+' to '+b,'Previous period '+periods[1][0]+' to '+periods[1][1],'Prior year '+periods[2][0]+' to '+periods[2][1]],[ [n,f(out.get(k),k in _MONTH_PERCENT),f(previous.get(k),k in _MONTH_PERCENT),f(prior.get(k),k in _MONTH_PERCENT)] for k,n,_ in _MONTH_PL]))
        completed=b[:7] if b==month_bounds(b[:7])[1] else month_shift(b[:7],-1);fy=int(client_fy(completed+'-01'));y0=f'{fy}-04-01';y1=month_bounds(completed)[1];months=(int(completed[:4])-fy)*12+int(completed[5:])-3; ytd=out if (a,b)==(y0,y1) else reviewed(y0,y1);annual=reviewed(f'{fy-1}-04-01',f'{fy}-03-31')
        ar=[]
        for k,n in [('sales','Net sales'),('cogs','Cost of goods sold'),('gross','Gross profit'),('other_income','Other income'),('opex','Operating expenses'),('dep','Depreciation'),('finance','Finance costs'),('tax','Tax expense'),('book','Book profit')]:
            y=ytd.get(k);proj=y*D(12)/D(months) if y is not None and months>0 and (k=='sales' or (ytd.get('sales') or D(0))>0) else None;ar.append([n,f(y),f(proj),f(annual.get(k))])
        sections.append(('Annual run-rate projection — reviewed consolidated periods only',['Measure','YTD actual','FY projected','Prior FY Tally (unaudited)'],ar))
        # Unit ageing is independently useful, but cannot be labelled consolidated without party-specific matching.
        age_rows=[]
        for u,_ in data:
            age=fifo_age(db,u['workspace'],b)
            for side in ('debtor','creditor'):
                vals=age['buckets'][side] if age else {};age_rows.append([u['name'],side,*[f(vals.get(k)) for k in _FIFO_BUCKETS[:6]],f(vals.get('Total open bills'))])
        sections.append(('Unit FIFO ageing before inter-unit elimination',['Unit','Side',*_FIFO_BUCKETS[:6],'Total'],age_rows))
        sections.append(('Balance sheet control',['Measure','INR'],[['Assets less funds and liabilities',f(mis_sub(out.get('assets'),out.get('funds_total')))]]))
        rr=[['Gross profit margin',f(out.get('gross_margin'),True)],['Net profit margin',f(out.get('net_margin'),True)],['Current ratio',f(mis_div(out.get('ca'),out.get('cl')))],['Quick ratio',f(mis_div(mis_sub(out.get('ca'),out.get('inventory')),out.get('cl')))],['Debt / equity',f(mis_div(out.get('borrowings'),out.get('capital')))]];sections.append(('Consolidated key ratios',['Measure','Value'],rr))
        sections.append(('Confirmed elimination summary',['Type','INR'],[[r[0],r[1]] for r in working]));payload=simple_report(name+' | Consolidated MIS',a+' to '+b+' · INR',sections,'Provisional. Exact unit snapshots. Confirmed eliminations only. Historical comparison and annual projection use independently reviewed exact periods; missing reviews remain blank. FIFO ageing shown by unit before elimination, not consolidated external-party ageing. Annual budget/audited comparator and full detailed consolidated ratios require further integration. '+ ' | '.join(notes));_archive(self.v,'client:'+client,a+' to '+b,payload,ids);atomic(p,payload);return p
    _background40(self,'Building consolidated management report',work,lambda v:self.msg.showinfo('Report saved',str(v)))

def _market_menu(self):
    client=_choose_client(self);action=_choice(self,'Market Intelligence — independent module',[(x,x) for x in ('Map voucher prefix to district','Map stock item to supplier / brand / size / unit conversion','Enter supplier reported volume','Extract market voucher quantities','Generate market coverage report')]);
    if not action:return
    db=self.v.db
    if action=='Enter supplier reported volume':
        m=_ask40(self,'Supplier statement','Reference month (YYYY-MM)');month_bounds(m);br=_ask40(self,'Supplier statement','Supplier');district=_ask40(self,'Supplier statement','District');brand=_ask40(self,'Supplier statement','Brand');size=_ask40(self,'Supplier statement','Unit size');qty=D(_ask40(self,'Supplier statement','Number of units (not cases)'));e=_ask40(self,'Supplier statement','Statement reference / date received')
        if not qty.is_finite() or qty<0:raise ValueError('Quantity must be nonnegative')
        with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_supplier VALUES(?,?,?,?,?,?,?,?)',(client,m,br,district,brand,size,str(qty),e));self.v.log('supplier_volume_saved',client+' '+m)
        return
    if action=='Generate market coverage report':
        m=_ask40(self,'Market report','Client sales month YYYY-MM');month_bounds(m);lag=int(_ask40(self,'Market report','Supplier reference lag in months','4'))
        if not 0<=lag<=24:raise ValueError('Lag must be 0–24 months')
        st=[x.strip() for x in _ask40(self,'Market report','Exact external sales voucher types (comma separated)','Sales').split(',') if x.strip()];rt=[x.strip() for x in _ask40(self,'Market report','Exact quantity-return voucher types, or NONE','Credit Note').split(',') if x.strip() and x.strip().upper()!='NONE']
        if not self.msg.askyesno('Confirm volume scope','Confirm selected types exclude all inter-unit transfers and include only the intended unit movements; value-only credits must not be treated as quantity returns.'):return
        path=self.fd.asksaveasfilename(defaultextension='.html',initialfile='FIMS-market-'+m+'.html',filetypes=[('HTML','*.html')]);
        if not path:return
        def work():
            rows,ur,issues,ref=market_report(db,client,m,lag,st,rt);name=db.execute('SELECT name FROM ab_clients WHERE id=?',(client,)).fetchone()[0];payload=simple_report(name+' | Market intelligence','Client '+m+' · Supplier reference '+ref,[('Supplier reported volume coverage',['Supplier','District','Brand','Size','Client units','Supplier units','Coverage %'],rows),('Unit-wise unit quantities',['Unit','Supplier','District','Brand','Size','Units'],ur),('Coverage checks',['Measure','Count'],[['Items requiring internal review',len(issues)]])], 'Provisional: coverage is share of supplier-reported volume, not total district market share. '+('Coverage withheld: incomplete source or mapping.' if issues else 'Based on configured voucher types and actual inventory quantities.'));_archive(self.v,'market:'+client,m,payload,[]);atomic(path,payload);return path,issues
        def done(result):
            path,issues=result;self.msg.showinfo('Market report saved',path)
            if issues:self.text_window('Private market mapping review','\n'.join(issues))
        return _background40(self,'Calculating separate market intelligence',work,done)
    unit=_choose_unit(self,client)
    if action.startswith('Map voucher'):
        prefix=_ask40(self,'District mapping','Exact voucher prefix including delimiter, e.g. A/');district=_ask40(self,'District mapping','District name')
        with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_prefix VALUES(?,?,?)',(unit,prefix,district));self.v.log('market_prefix_saved',unit)
    elif action.startswith('Map stock'):
        item=_ask40(self,'Stock mapping','Exact Tally stock item name');br=_ask40(self,'Stock mapping','Supplier');brand=_ask40(self,'Stock mapping','Brand');size=_ask40(self,'Stock mapping','Unit size');uom=_ask40(self,'Stock mapping','Exact Tally quantity unit, or NONE if no unit shown');factor=D(_ask40(self,'Stock mapping','Units per Tally quantity unit','1'))
        if not factor.is_finite() or factor<=0:raise ValueError('Positive unit conversion required')
        with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_item VALUES(?,?,?,?,?,?,?)',(unit,item,br,brand,size,'' if uom=='NONE' else uom,str(factor)));self.v.log('market_item_saved',unit)
    else:
        m=_ask40(self,'Market import','Client sales month YYYY-MM');a,b=month_bounds(m);workspace=db.execute('SELECT workspace FROM ab_units WHERE id=?',(unit,)).fetchone()[0];src=source_for(db,workspace,a,b);c=self.connector()
        if not self.msg.askyesno('Authorised local extraction','Fetch inventory voucher quantities from '+src['company']+'? Separate read-only market extraction.'):return
        def work():
            if src['company'] not in c.companies():raise ValueError('Registered Tally company is not open')
            payload=c.fetch('market_vouchers',src['company'],a,b);c.check_cancel()
            with self.v.transaction() as d:d.execute('INSERT INTO ab_market_raw VALUES(?,?,?,?,?,?)',(uuid.uuid4().hex,src['id'],a,b,now(),payload));self.v.log('market_quantity_import',src['id']+' '+m)
            return len(payload)
        self.task(work,lambda n:self.msg.showinfo('Market data saved',f'{n:,} XML bytes saved. Configure mappings before report.'),c)

_old_init40=MISDesktop.__init__
def _init40(self,*a,**kw):
    _old_init40(self,*a,**kw)
    self.btn(self.context_top(self.context_label_parent()),'Client / Data Manager',lambda:_ui_clients(self),blue=True).pack_configure(side='right',padx=3)
MISDesktop.__init__=_init40
# Report-level review disclosure, rather than silently hiding previously imported values.
_old_comparative_html40=comparative_html
def comparative_html(db,company,month,include_parties=False,ageing_mode='fifo',*,period=None):
    a,b=period or month_bounds(month)
    ranges=custom_periods(a,b) if period else [month_bounds(x) for x in (month,month_shift(month,-1),month_shift(month,-12))]
    warnings=[]
    for lo,hi in ranges:
        r=preferred_exact_snapshot(db,company,lo,hi)
        if r:
            if revision_notes(db,r[0]):warnings.append(lo+' to '+hi+': overlap review pending')
            if fallback_note(db,r[0]):warnings.append(lo+' to '+hi+': older better-covered snapshot used')
    # Also disclose possible changes to historical supports without claiming
    # that every such record necessarily contributes to this report.
    if db.execute('SELECT 1 FROM ab_revision_review r JOIN snapshots p ON p.id=r.snapshot WHERE p.company=? AND p.start<=? LIMIT 1',(company,b)).fetchone():
        warnings.append('Historical import comparisons for this workspace require review; verify affected periods and opening/closing balances before reliance.')
    current=preferred_exact_snapshot(db,company,a,b)
    if not current:
        warnings.append('No exact current-period snapshot available. Import the selected dates from the correct Tally company; only supported partial values may appear.')
    elif not snapshot_coverage(db,current[0])[0]:
        warnings.append('Current-period core extraction incomplete; verify Tally export coverage before interpreting unavailable values.')
    payload=_old_comparative_html40(db,company,month,include_parties,ageing_mode,period=period)
    if warnings:
        marker=b'<div class="notice">Provisional management information'
        warning=('<p class="note" style="color:#92400e;font-weight:bold">'+html.escape('Import review: '+'; '.join(warnings))+ '</p>').encode('utf-8')
        # Keep the existing summary layout and insert warning after its notice.
        idx=payload.find(marker)
        if idx>=0:
            pos=payload.index(b'</div>',idx)+len(b'</div>');payload=payload[:pos]+warning+payload[pos:]
    return payload

# v0.4.2: bounded-memory storage, backup, and crash supervision.
def memory_status_values42():
    if os.name!='nt':return None
    class MemoryStatus(ctypes.Structure):
        _fields_=[('length',ctypes.c_ulong),('load',ctypes.c_ulong)]+[(n,ctypes.c_ulonglong) for n in ('totalPhys','availPhys','totalPage','availPage','totalVirtual','availVirtual','availExt')]
    try:
        st=MemoryStatus();st.length=ctypes.sizeof(st)
        fn=ctypes.WinDLL('kernel32',use_last_error=True).GlobalMemoryStatusEx;fn.argtypes=[ctypes.POINTER(MemoryStatus)];fn.restype=ctypes.c_int
        if fn(ctypes.byref(st)):return st.availPhys,st.availPage
    except Exception:pass
    return None

def memory_status42():
    st=memory_status_values42()
    return ('RAM available %.0f MiB; commit available %.0f MiB'%(st[0]/1048576,st[1]/1048576)) if st else 'memory telemetry unavailable'

def memory_guard(estimate,stage):
    st=memory_status_values42()
    # Available commit is the hard allocation constraint. Physical RAM alone is not.
    if st and st[1]<int(estimate)+128*1024*1024:
        runtime_event('Memory guard stopped '+stage)
        raise MemoryError(stage+': insufficient available Windows commit memory. Completed imports remain in RAM until exit. Close other applications or use a smaller period. No incomplete data is substituted.')

def database_bytes(db):
    return db.execute('PRAGMA page_count').fetchone()[0]*db.execute('PRAGMA page_size').fetchone()[0]

def overlap_counts42(db,old,new,lo,hi):
    # Date filters also apply to the joined side (a voucher moved outside the
    # overlap is absent in that overlap, matching the earlier dict comparison).
    valid="substr({a}.uid,1,18)<>'[FIMS unresolved '"
    old_filter=valid.format(a='o');new_filter=valid.format(a='n')
    fields=('date','type','number','party','narration','cancelled','optional','digest')
    diff=' OR '.join('o.'+f+' IS NOT n.'+f for f in fields)
    c,r=db.execute(f'''SELECT coalesce(sum(CASE WHEN n.uid IS NOT NULL AND ({diff}) THEN 1 ELSE 0 END),0),
       coalesce(sum(CASE WHEN n.uid IS NULL THEN 1 ELSE 0 END),0)
       FROM vouchers o LEFT JOIN vouchers n ON n.snapshot=? AND n.uid=o.uid AND n.date BETWEEN ? AND ? AND {new_filter}
       WHERE o.snapshot=? AND o.date BETWEEN ? AND ? AND {old_filter}''',(new,lo,hi,old,lo,hi)).fetchone()
    n=db.execute(f'''SELECT count(*) FROM vouchers n LEFT JOIN vouchers o ON o.snapshot=? AND o.uid=n.uid AND o.date BETWEEN ? AND ? AND {old_filter}
       WHERE n.snapshot=? AND n.date BETWEEN ? AND ? AND {new_filter} AND o.uid IS NULL''',(old,lo,hi,new,lo,hi)).fetchone()[0]
    return c,r,n

def session_backup42(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.

_DISK_AUTH42='__fims_disk_auth_v1'
_DISK_PROOF42=b''  # Legacy storage disabled.

def disk_location42(vault_path):return Path(vault_path).parent/'sqlite-private'/'financial.sqlite3'

def efs_status42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def efs_require42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def efs_directory42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def private_temp42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def disk_connect42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def check_database42(db,full=True):
    if db.execute('PRAGMA '+('integrity_check' if full else 'quick_check')).fetchone()[0]!='ok':raise ValueError('SQLite integrity check failed')
    if db.execute('PRAGMA foreign_key_check').fetchone():raise ValueError('SQLite foreign key check failed')
    r=db.execute("SELECT v FROM metadata WHERE k='schema'").fetchone()
    if not r or r[0]!='1':raise ValueError('Unsupported database schema')

def disk_auth42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

_LegacyVault42=Vault
class Vault:
    """A new, isolated SQLite session; no database filename or disk checkpoint."""
    def __init__(self, *args, **kwargs):
        self.db = sqlite3.connect(':memory:', check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript('PRAGMA temp_store=MEMORY; PRAGMA journal_mode=MEMORY; PRAGMA foreign_keys=ON;')
        self.db.executescript(SCHEMA)
        self.db.execute("INSERT INTO metadata VALUES('schema','1')")
        self.db.commit()
        ensure_client_schema(self.db)
        self._mutex = threading.RLock()
        self.closed = False
        self.disk_mode = False
        self.portable_session = None
    @contextmanager
    def transaction(self):
        with self._mutex:
            if self.closed or self.db.in_transaction:
                raise RuntimeError('Session closed or transaction already active.')
            with self.db:
                yield self.db
    def log(self, event, detail=''):
        prev = self.db.execute('SELECT mac FROM audit ORDER BY seq DESC LIMIT 1').fetchone()
        previous = prev[0] if prev else ''
        at = now()
        payload = json.dumps([at, 'Session user', event, detail, previous], ensure_ascii=False)
        checksum = hashlib.sha256(payload.encode()).hexdigest()
        self.db.execute('INSERT INTO audit(at,actor,event,detail,previous,mac) VALUES(?,?,?,?,?,?)',
                        (at,'Session user',event,detail,previous,checksum))
    def save(self):
        # Compatibility shim: commits remain strictly in memory.
        return None
    def backup(self, *args, **kwargs):
        raise RuntimeError('Backups are disabled in the capstone edition.')
    def close(self):
        with self._mutex:
            if not self.closed:
                self.db.close()
                self.closed = True

# Authenticated chunk format. Each chunk authenticates immutable header, index
# and implied length. Header includes total size, which detects truncation and
# extra data. Random salt/nonce prefix per backup, independent local key wrap.
CHUNK_MAGIC42=b'FIMS-AESGCM-CHUNKS-2\0'
CHUNK_SIZE42=1024*1024

def stream_hash42(path):
    h=hashlib.sha256()
    with open(path,'rb') as f:
        for block in iter(lambda:f.read(CHUNK_SIZE42),b''):h.update(block)
    return h.digest()

def copy_verified42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def read_exact42(f,n):
    b=f.read(n)
    if len(b)!=n:raise ValueError('Backup truncated')
    return b

def chunk_encrypt42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

def chunk_decrypt42(*args, **kwargs):
    raise RuntimeError('Persistent encrypted storage is not supported by this edition.')

@contextmanager
def backup_source42(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def chunk_backup42(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def portable_backup(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def restore_candidate42(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

@contextmanager
def _restore_candidate42(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def portable_restore(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

def supervised_main42(*args, **kwargs):
    raise RuntimeError('Persistent storage is disabled in this edition.')

# ---------------------------------------------------------------------------
# FIMS Capstone — PySide6 desktop interface, with RAM-only session storage.
# ---------------------------------------------------------------------------

# Match requirements.txt; do not upgrade compatible installations.
CAPSTONE_DEPENDENCIES = (
    ('PySide6-Essentials', 'PySide6-Essentials>=6.5,<7',
     'from PySide6 import QtCore, QtGui, QtWidgets', (6, 5), (7, 0)),
    ('pypdf', 'pypdf>=5,<7', 'from pypdf import PdfReader', (5, 0), (7, 0)),
)

# Extend the existing diagnostics so handled Python exceptions and native Qt
# failures are both visible in the same local crash log.
_legacy_diagnostic_qt = diagnostic
def diagnostic(*args, **kwargs):
    return None  # No persistent diagnostics or automatic backup.


def _native_message(title, message, flags=0x40):
    try:
        if os.name == 'nt':
            ctypes.windll.user32.MessageBoxW(None, str(message), str(title), flags)
        else:
            print(f'{title}: {message}', file=sys.stderr)
    except Exception:
        print(f'{title}: {message}', file=sys.stderr)


def _dependency_ready(dependency):
    """Check importability and supported version in a fresh interpreter."""
    name, requirement, import_code, minimum, maximum = dependency
    probe = (
        'import re, sys; from importlib.metadata import version\n'
        f'm = re.match(r"^(\\d+)\\.(\\d+)", version({name!r}))\n'
        f'assert m and {minimum!r} <= tuple(map(int, m.groups())) < {maximum!r}\n'
        + import_code
    )
    result = subprocess.run([sys.executable, '-B', '-c', probe],
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    return result.returncode == 0


def ensure_qt_dependencies():
    """Install missing or incompatible dependencies before importing Qt."""
    if sys.version_info < (3, 10):
        raise RuntimeError('FIMS requires Python 3.10 or newer.')
    if getattr(sys, 'frozen', False):
        # Packaged executables must already contain their dependencies.
        from PySide6 import QtCore, QtGui, QtWidgets
        from pypdf import PdfReader
        return Path.cwd()
    missing = [d for d in CAPSTONE_DEPENDENCIES if not _dependency_ready(d)]
    if missing:
        requirements = [d[1] for d in missing]
        print('FIMS first-run setup: installing ' + ', '.join(requirements), flush=True)
        print('Internet access and permission to install Python packages are required.', flush=True)
        cmd = [sys.executable, '-m', 'pip', 'install', '--disable-pip-version-check',
               '--no-cache-dir', '--no-input', *requirements]
        try:
            subprocess.run(cmd, check=True)
        except (OSError, subprocess.CalledProcessError) as exc:
            raise RuntimeError(
                'Automatic dependency installation failed. Check internet access, '
                'pip and Python environment permissions. If necessary, run '
                'python -m ensurepip --upgrade, then retry or install manually with:\n'
                'python -m pip install "PySide6-Essentials>=6.5,<7" "pypdf>=5,<7"'
            ) from exc
        remaining = [d[0] for d in CAPSTONE_DEPENDENCIES if not _dependency_ready(d)]
        if remaining:
            raise RuntimeError('Dependencies could not be imported after installation: '
                               + ', '.join(remaining)
                               + '. Check Python compatibility or repair the environment.')
        # Refresh import paths in case pip added packages to a previously absent
        # user-site directory; this also handles newly installed native modules.
        import importlib, site
        if site.ENABLE_USER_SITE and os.path.isdir(site.getusersitepackages()):
            site.addsitedir(site.getusersitepackages())
        importlib.invalidate_caches()
        print('FIMS setup complete. Opening the application.', flush=True)
    return Path.cwd()  # Used only as a UI context, never for data storage.


# PySide imports are deliberately delayed until after the first-run installer.
def run_qt():
    home = ensure_qt_dependencies()
    from PySide6.QtCore import (Qt, QObject, Signal, Slot, QThread, QTimer, QEvent, QEventLoop,
                                QAbstractTableModel, QModelIndex, QSortFilterProxyModel,
                                QUrl, QSize)
    from PySide6.QtGui import (QFont, QColor, QBrush, QPainter, QPen, QDesktopServices,
                               QAction, QKeySequence)
    from PySide6.QtWidgets import (
        QApplication, QMainWindow, QWidget, QFrame, QLabel, QPushButton,
        QToolButton, QListWidget, QListWidgetItem, QVBoxLayout, QHBoxLayout,
        QGridLayout, QFormLayout, QLineEdit, QComboBox, QCheckBox, QGroupBox,
        QProgressBar, QTableView, QHeaderView, QAbstractItemView, QDialog,
        QDialogButtonBox, QMessageBox, QInputDialog, QFileDialog, QPlainTextEdit,
        QTabWidget, QScrollArea, QTableWidget, QTableWidgetItem, QSplitter,
        QStatusBar, QMenu, QDateEdit, QDoubleSpinBox, QSpinBox, QStackedWidget,
        QSizePolicy, QSpacerItem, QProgressDialog
    )

    BLUE = '#2563EB'
    NAVY = '#0F2440'
    PALE = '#F1F5F9'
    BORDER = '#CBD5E1'
    TEXT = '#1E293B'
    MUTED = '#64748B'
    WHITE = '#FFFFFF'

    def set_item_text(item, value):
        item.setText('—' if value is None else str(value))

    class ReviewRequest:
        def __init__(self, kind, payload):
            self.kind = kind
            self.payload = payload
            self.answer = None
            self.event = threading.Event()

    class QtWorker(QThread):
        progress = Signal(str)
        succeeded = Signal(object)
        failed = Signal(str)
        review_requested = Signal(object)

        def __init__(self, fn, stage):
            super().__init__()
            self.fn = fn
            self.stage = stage

        def ask_review(self, kind, payload):
            req = ReviewRequest(kind, payload)
            self.review_requested.emit(req)
            if not req.event.wait(1800):
                return None
            return req.answer

        def run(self):
            runtime_event(self.stage + ' started')
            try:
                self.succeeded.emit(self.fn(self))
            except ExtractionCancelled as exc:
                self.failed.emit('CANCELLED: ' + str(exc))
            except BaseException as exc:
                diagnostic(self.stage, exc, home)
                self.failed.emit(f'{type(exc).__name__}: {exc}')
            finally:
                runtime_event(self.stage + ' ended')

    class DataTableModel(QAbstractTableModel):
        MONEY_HEADERS = getattr(MISDesktop, 'MONEY_HEADERS', set())

        def __init__(self, headers=None, rows=None, flagged=False):
            super().__init__()
            self.headers = list(headers or [])
            self.rows = list(rows or [])
            self.flagged = flagged

        def rowCount(self, parent=QModelIndex()):
            return 0 if parent.isValid() else len(self.rows)

        def columnCount(self, parent=QModelIndex()):
            return 0 if parent.isValid() else len(self.headers)

        def data(self, index, role=Qt.ItemDataRole.DisplayRole):
            if not index.isValid():
                return None
            value = self.rows[index.row()][index.column()]
            header = self.headers[index.column()]
            if role == Qt.ItemDataRole.DisplayRole:
                if value is None:
                    return '—'
                n = mis_num(value) if header in self.MONEY_HEADERS else None
                if n is not None:
                    return mis_indian(n)
                return str(value).replace('Book profit (Tally reported)', 'Book profit (Tally basis)')
            if role == Qt.ItemDataRole.UserRole:
                n = mis_num(value)
                return n if n is not None else str(value or '').casefold()
            if role == Qt.ItemDataRole.TextAlignmentRole:
                if header in self.MONEY_HEADERS:
                    return int(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
                return int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
            if role == Qt.ItemDataRole.BackgroundRole:
                if self.flagged or any(str(x).startswith('FLAG:') for x in self.rows[index.row()]):
                    return QBrush(QColor('#FFF1D6'))
                if index.row() % 2:
                    return QBrush(QColor('#F8FAFC'))
            if role == Qt.ItemDataRole.ForegroundRole and self.flagged:
                return QBrush(QColor('#92400E'))
            if role == Qt.ItemDataRole.ToolTipRole:
                return str(value) if value is not None else 'Not available in the imported source data'
            return None

        def headerData(self, section, orientation, role=Qt.ItemDataRole.DisplayRole):
            if role == Qt.ItemDataRole.DisplayRole:
                if orientation == Qt.Orientation.Horizontal and section < len(self.headers):
                    return self.headers[section]
                if orientation == Qt.Orientation.Vertical:
                    return str(section + 1)
            return None

        def sort(self, column, order=Qt.SortOrder.AscendingOrder):
            if not 0 <= column < len(self.headers):
                return
            self.layoutAboutToBeChanged.emit()
            def key(row):
                v = row[column]
                n = mis_num(v)
                return (0, n) if n is not None else (1, str(v or '').casefold())
            self.rows.sort(key=key, reverse=order == Qt.SortOrder.DescendingOrder)
            self.layoutChanged.emit()

        def replace(self, headers, rows, flagged=False):
            self.beginResetModel()
            self.headers = list(headers or [])
            self.rows = list(rows or [])
            self.flagged = flagged
            self.endResetModel()

    class NumericProxy(QSortFilterProxyModel):
        def lessThan(self, left, right):
            a = left.data(Qt.ItemDataRole.UserRole)
            b = right.data(Qt.ItemDataRole.UserRole)
            if isinstance(a, D) and isinstance(b, D):
                return a < b
            return str(a).casefold() < str(b).casefold()

    class SalesChart(QWidget):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.values = []
            self.setMinimumHeight(150)
            self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)

        def set_values(self, rows):
            self.values = [(str(r[0]), mis_num(r[1]), mis_num(r[2])) for r in rows
                           if len(r) > 2 and mis_num(r[1]) is not None and mis_num(r[2]) is not None][-18:]
            self.update()

        def paintEvent(self, event):
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            rect = self.rect().adjusted(10, 8, -10, -8)
            p.fillRect(rect, QColor(WHITE))
            p.setPen(QColor(NAVY)); p.setFont(QFont('Segoe UI', 10, QFont.Weight.Bold))
            p.drawText(12, 20, 'Monthly sales and purchases  •  mapped INR  •  indicative trend')
            if not self.values:
                p.setPen(QColor(MUTED)); p.drawText(16, 75, 'No mapped monthly transaction values available')
                return
            top = 38; bottom = rect.bottom() - 22; base = (top + bottom) / 2
            mx = max([abs(float(v)) for _, a, b in self.values for v in (a, b)] + [1.0])
            scale = max(1.0, (bottom - top) / 2 - 8) / mx
            p.setPen(QPen(QColor(BORDER), 1)); p.drawLine(45, int(base), rect.right()-8, int(base))
            step = max(12.0, (rect.width()-65) / max(1, len(self.values)))
            for i, (month, sales, purchases) in enumerate(self.values):
                x = 48 + i * step
                bw = max(3.0, min(12.0, step * .30))
                for j, val in enumerate((sales, purchases)):
                    y = base - float(val) * scale
                    color = QColor(BLUE if j == 0 else '#93C5FD')
                    p.fillRect(int(x + j*bw), int(min(y, base)), int(max(2,bw-1)), int(max(1,abs(y-base))), color)
                if step > 26:
                    p.setPen(QColor(MUTED)); p.setFont(QFont('Segoe UI', 7))
                    p.drawText(int(x), rect.bottom()-3, month[5:] + '/' + month[2:4])
            p.setPen(QColor(BLUE)); p.drawText(rect.right()-150, 20, '■ Sales')
            p.setPen(QColor('#93C5FD')); p.drawText(rect.right()-85, 20, '■ Purchases')

    class RecordsReviewDialog(QDialog):
        def __init__(self, groups, parent=None):
            super().__init__(parent)
            self.setWindowTitle('FIMS | Review accounting exceptions')
            self.resize(980, 560)
            self.groups = groups
            self.decisions = {}
            layout = QVBoxLayout(self)
            layout.addWidget(QLabel(f"{sum(g['count'] for g in groups.values()):,} affected records in {len(groups)} exception groups. Accept retains eligible records with flags; reject excludes them. Original Tally XML remains preserved."))
            self.table = QTableWidget(len(groups), 4)
            self.table.setHorizontalHeaderLabels(['Exception group', 'Affected records', 'Raw-only records', 'Decision'])
            self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
            self.table.horizontalHeader().setSectionResizeMode(3, QHeaderView.ResizeMode.ResizeToContents)
            self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
            for i, (name, detail) in enumerate(groups.items()):
                it = QTableWidgetItem(name); it.setToolTip('\n'.join(detail.get('samples', [])))
                self.table.setItem(i, 0, it)
                self.table.setItem(i, 1, QTableWidgetItem(str(detail['count'])))
                self.table.setItem(i, 2, QTableWidgetItem('Yes' if detail.get('raw_only') else 'No'))
                cb = QComboBox(); cb.addItem('Choose…', None); cb.addItem('Accept with flag', 'accept'); cb.addItem('Reject from analysis', 'reject')
                self.table.setCellWidget(i, 3, cb)
            layout.addWidget(self.table)
            buttons = QHBoxLayout()
            accept_all = QPushButton('Accept all'); reject_all = QPushButton('Reject all')
            accept_all.clicked.connect(lambda: self._set_all('accept'))
            reject_all.clicked.connect(lambda: self._set_all('reject'))
            buttons.addWidget(accept_all); buttons.addWidget(reject_all); buttons.addStretch(1)
            layout.addLayout(buttons)
            bb = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
            bb.accepted.connect(self.accept); bb.rejected.connect(self.reject); layout.addWidget(bb)

        def _set_all(self, value):
            for i in range(self.table.rowCount()):
                cb = self.table.cellWidget(i, 3)
                cb.setCurrentIndex(1 if value == 'accept' else 2)

        def get_decisions(self):
            out = {}
            for i, key in enumerate(self.groups):
                cb = self.table.cellWidget(i, 3)
                val = cb.currentData()
                if val not in ('accept', 'reject'):
                    raise ValueError('Choose accept or reject for every exception group.')
                out[key] = val
            return out

    class MainWindow(QMainWindow):
        review_requested = Signal(object)

        def __init__(self, vault, app_home):
            super().__init__()
            self.v = vault
            self.home = Path(app_home)
            self.m = None
            self.current_page = 'Executive summary'
            self.current_sid = None
            self.snapshot_rows = []
            self.worker = None
            self.worker_result = None
            self.worker_error = None
            self.worker_callback = None
            self.current_connector = None
            self.busy = False
            self.last_activity = time.monotonic()
            self.events = []
            self._close_requested = False
            self.review_requested.connect(self.handle_review_request)
            self.setWindowTitle('FIMS ' + VERSION + ' | Financial Intelligence & MIS')
            self.resize(1500, 930)
            self.setMinimumSize(1100, 720)
            self.setStyleSheet(self._stylesheet())
            self._build_ui()
            self._refresh_snapshots()
            self.statusBar().showMessage('Ready • In-memory processing • No automatic saving')
            self.activity_timer = QTimer(self); self.activity_timer.timeout.connect(self._check_idle); self.activity_timer.stop()
            QApplication.instance().installEventFilter(self)

        def _stylesheet(self):
            return f"""
            QWidget {{ font-family:'Segoe UI'; font-size:10pt; color:{TEXT}; }}
            QMainWindow, QWidget#MainSurface {{ background:{PALE}; }}
            QFrame#Sidebar {{ background:{NAVY}; border:0; }}
            QLabel#Brand {{ color:white; font-size:28pt; font-weight:800; padding:12px 12px 2px 12px; }}
            QLabel#SideCaption {{ color:#93C5FD; font-size:9pt; font-weight:700; padding:0 14px 12px 14px; }}
            QListWidget#Navigation {{ background:{NAVY}; color:#E2E8F0; border:0; outline:0; padding:4px; }}
            QListWidget#Navigation::item {{ padding:8px 10px; border-radius:5px; margin:1px 0; }}
            QListWidget#Navigation::item:selected {{ background:{BLUE}; color:white; font-weight:700; }}
            QLabel#MainTitle {{ color:{NAVY}; font-size:23pt; font-weight:800; }}
            QLabel#SectionTitle {{ color:{NAVY}; font-size:16pt; font-weight:750; }}
            QFrame#Panel, QGroupBox {{ background:white; border:1px solid {BORDER}; border-radius:7px; }}
            QGroupBox {{ margin-top:8px; padding:10px 10px 8px 10px; font-weight:700; }}
            QGroupBox::title {{ subcontrol-origin:margin; left:12px; padding:0 5px; color:{NAVY}; }}
            QPushButton {{ background:white; border:1px solid {BORDER}; border-radius:5px; padding:8px 12px; color:#1E3A5F; }}
            QPushButton:hover {{ background:#DBEAFE; }}
            QPushButton:disabled {{ color:#94A3B8; background:#E2E8F0; }}
            QPushButton#Primary {{ background:{BLUE}; color:white; border-color:{BLUE}; font-weight:700; }}
            QPushButton#Primary:hover {{ background:#1D4ED8; }}
            QLineEdit, QComboBox, QDateEdit, QSpinBox, QDoubleSpinBox, QPlainTextEdit {{ background:white; border:1px solid {BORDER}; border-radius:4px; padding:6px; selection-background-color:{BLUE}; }}
            QTableView {{ background:white; alternate-background-color:#F8FAFC; border:1px solid {BORDER}; gridline-color:#E2E8F0; selection-background-color:{BLUE}; selection-color:white; }}
            QHeaderView::section {{ background:#E2E8F0; color:{NAVY}; font-weight:700; padding:8px; border:0; border-right:1px solid {BORDER}; border-bottom:1px solid {BORDER}; }}
            QProgressBar {{ background:#DBEAFE; border:0; border-radius:4px; height:9px; text-align:center; }}
            QProgressBar::chunk {{ background:{BLUE}; border-radius:4px; }}
            QTabWidget::pane {{ background:white; border:1px solid {BORDER}; }}
            QTabBar::tab {{ background:#E2E8F0; padding:8px 13px; margin-right:2px; }}
            QTabBar::tab:selected {{ background:white; color:{BLUE}; font-weight:700; }}
            QStatusBar {{ background:white; border-top:1px solid {BORDER}; }}
            """

        def _build_ui(self):
            central = QWidget(); central.setObjectName('MainSurface'); self.setCentralWidget(central)
            root = QHBoxLayout(central); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
            side = QFrame(); side.setObjectName('Sidebar'); side.setFixedWidth(245)
            sl = QVBoxLayout(side); sl.setContentsMargins(10,12,10,10); sl.setSpacing(4)
            brand = QLabel('FIMS'); brand.setObjectName('Brand'); sl.addWidget(brand)
            sub = QLabel('FINANCE WORKSPACE'); sub.setObjectName('SideCaption'); sl.addWidget(sub)
            self.nav = QListWidget(); self.nav.setObjectName('Navigation'); self.nav.setUniformItemSizes(True)
            self.page_names = list(MISDesktop.PAGES)
            for name in self.page_names: self.nav.addItem(QListWidgetItem(name))
            self.nav.currentTextChanged.connect(self.show_page); sl.addWidget(self.nav,1)
            foot = QLabel('SESSION ONLY / RAM\nNo automatic saving • ' + VERSION); foot.setStyleSheet('color:#BFDBFE;padding:12px;font-size:9pt;'); sl.addWidget(foot)
            root.addWidget(side)

            content = QWidget(); cl = QVBoxLayout(content); cl.setContentsMargins(18,14,18,12); cl.setSpacing(8); root.addWidget(content,1)
            top = QHBoxLayout(); title = QLabel('Financial Intelligence & MIS'); title.setObjectName('MainTitle'); top.addWidget(title); top.addStretch(1)
            self.performance_btn = QPushButton('Load demo data'); self.performance_btn.clicked.connect(self.load_demo); top.addWidget(self.performance_btn)
            self.connection_toggle = QPushButton('Tally connection'); self.connection_toggle.clicked.connect(self.toggle_connection); top.addWidget(self.connection_toggle)
            self.client_btn = QPushButton('Client / Data Manager'); self.client_btn.clicked.connect(self.client_manager); top.addWidget(self.client_btn)
            self.lock_btn = QPushButton('Lock'); self.lock_btn.hide()
            cl.addLayout(top)
            self.context_label = QLabel('Demo Company  |  Select a company and reporting period'); self.context_label.setWordWrap(True); self.context_label.setStyleSheet(f'color:{MUTED};padding:1px 0 5px 0;'); cl.addWidget(self.context_label)

            self.connection_group = QGroupBox('Authorised local Tally connection — read-only extraction')
            self.connection_group.setCheckable(True); self.connection_group.setChecked(False)
            cg = QGridLayout(self.connection_group)
            self.host_edit = QLineEdit('127.0.0.1'); self.host_edit.setMaximumWidth(150)
            self.port_edit = QLineEdit('9000'); self.port_edit.setMaximumWidth(75)
            self.company_combo = QComboBox(); self.company_combo.setEditable(True)
            d = datetime.date.today(); fy = d.year if d.month >= 4 else d.year-1
            self.start_edit = QLineEdit(f'{fy}-04-01'); self.start_edit.setMaximumWidth(120)
            self.end_edit = QLineEdit(d.isoformat()); self.end_edit.setMaximumWidth(120)
            self.timeout_edit = QLineEdit('180'); self.timeout_edit.setMaximumWidth(80)
            self.verify_check = QCheckBox('Full verification (repeat export; slower)')
            self.discover_btn = QPushButton('Discover companies'); self.discover_btn.clicked.connect(self.discover_companies)
            self.extract_btn = QPushButton('Extract data'); self.extract_btn.setObjectName('Primary'); self.extract_btn.clicked.connect(self.extract_data)
            self.cancel_btn = QPushButton('Cancel'); self.cancel_btn.setEnabled(False); self.cancel_btn.clicked.connect(self.cancel_operation)
            cg.addWidget(QLabel('Tally IP'),0,0); cg.addWidget(self.host_edit,0,1)
            cg.addWidget(QLabel('Port'),0,2); cg.addWidget(self.port_edit,0,3)
            cg.addWidget(self.discover_btn,0,4); cg.addWidget(QLabel('Company / workspace'),0,5); cg.addWidget(self.company_combo,0,6,1,2)
            cg.addWidget(QLabel('From (YYYY-MM-DD)'),1,0); cg.addWidget(self.start_edit,1,1)
            cg.addWidget(QLabel('To'),1,2); cg.addWidget(self.end_edit,1,3)
            cg.addWidget(QLabel('Timeout (s)'),1,4); cg.addWidget(self.timeout_edit,1,5)
            cg.addWidget(self.verify_check,2,0,1,3); cg.addWidget(self.extract_btn,2,6); cg.addWidget(self.cancel_btn,2,7)
            cg.setColumnStretch(7,1)
            self.connection_group.toggled.connect(lambda checked: self.connection_group.setMaximumHeight(16777215 if checked else 42))
            cl.addWidget(self.connection_group)

            tools = QHBoxLayout()
            self.snapshot_combo = QComboBox(); self.snapshot_combo.setMinimumWidth(340); self.snapshot_combo.currentIndexChanged.connect(self._snapshot_changed); tools.addWidget(self.snapshot_combo,1)
            self.refresh_btn = QPushButton('Refresh Tally'); self.refresh_btn.clicked.connect(self.extract_data); tools.addWidget(self.refresh_btn)
            self.monthly_btn = QPushButton('Monthly client MIS'); self.monthly_btn.setObjectName('Primary'); self.monthly_btn.clicked.connect(self.monthly_dialog); tools.addWidget(self.monthly_btn)
            self.export_btn = QPushButton('Export'); self.export_btn.clicked.connect(self.export_report); tools.addWidget(self.export_btn)
            self.print_btn = QPushButton('Print'); self.print_btn.clicked.connect(self.preview_report); tools.addWidget(self.print_btn)
            self.backup_btn = QPushButton('Backup'); self.backup_btn.hide()
            cl.addLayout(tools)
            self.progress = QProgressBar(); self.progress.setRange(0,100); self.progress.setValue(0); self.progress.setTextVisible(False); cl.addWidget(self.progress)
            self.status_label = QLabel('Ready'); self.status_label.setWordWrap(True); self.status_label.setStyleSheet('color:#92400E;'); cl.addWidget(self.status_label)

            self.dashboard = QWidget(); dl = QVBoxLayout(self.dashboard); dl.setContentsMargins(0,0,0,0); dl.setSpacing(5)
            self.cards_widget = QWidget(); self.cards_grid = QGridLayout(self.cards_widget); self.cards_grid.setContentsMargins(0,0,0,0); self.cards_grid.setSpacing(7); dl.addWidget(self.cards_widget)
            self.chart = SalesChart(); dl.addWidget(self.chart); cl.addWidget(self.dashboard)

            bar = QHBoxLayout(); self.section_title = QLabel('Executive summary'); self.section_title.setObjectName('SectionTitle'); bar.addWidget(self.section_title); bar.addStretch(1)
            self.action_btn = QPushButton('Report centre'); self.action_btn.clicked.connect(self.run_page_action); bar.addWidget(self.action_btn)
            self.working_btn = QPushButton('Internal working / Excel'); self.working_btn.clicked.connect(self.open_selected_working); bar.addWidget(self.working_btn)
            self.search_edit = QLineEdit(); self.search_edit.setPlaceholderText('Search this table…'); self.search_edit.setMaximumWidth(240); self.search_edit.textChanged.connect(self._filter_table); bar.addWidget(self.search_edit)
            cl.addLayout(bar)

            self.table = QTableView(); self.table.setAlternatingRowColors(True); self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows); self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection); self.table.setSortingEnabled(True); self.table.setWordWrap(False); self.table.setTextElideMode(Qt.TextElideMode.ElideRight)
            self.table.horizontalHeader().setStretchLastSection(True); self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive); self.table.verticalHeader().setDefaultSectionSize(29)
            self.table.doubleClicked.connect(lambda *_: self._guard_ui(self._open_row_action))
            self.base_model = DataTableModel(); self.proxy = NumericProxy(self); self.proxy.setSourceModel(self.base_model); self.proxy.setFilterCaseSensitivity(Qt.CaseSensitivity.CaseInsensitive); self.proxy.setFilterKeyColumn(-1); self.table.setModel(self.proxy)
            cl.addWidget(self.table,1)
            self.row_info = QLabel('No snapshot selected'); cl.addWidget(self.row_info)
            self.setCentralWidget(central)
            self.nav.setCurrentRow(0)
            self._set_busy(False)

        def eventFilter(self, obj, event):
            if event.type() in (QEvent.Type.MouseButtonPress, QEvent.Type.KeyPress, QEvent.Type.Wheel):
                self.last_activity = time.monotonic()
            return super().eventFilter(obj, event)

        def _check_idle(self):
            return  # No authentication or idle lock in the session edition.

        def _set_busy(self, value):
            self.busy = bool(value)
            for w in (self.performance_btn, self.discover_btn, self.extract_btn, self.refresh_btn, self.monthly_btn, self.export_btn, self.client_btn, self.backup_btn, self.nav, self.snapshot_combo, self.table, self.action_btn, self.working_btn):
                w.setEnabled(not value)
            self.cancel_btn.setEnabled(value and self.current_connector is not None)
            if value:
                self.progress.setRange(0,0)
            else:
                self.progress.setRange(0,100); self.progress.setValue(0)
                if hasattr(self,'action_btn'): self._update_action_button()

        def _start_worker(self, title, fn, callback=None, connector=None):
            if self.busy:
                raise ValueError('Another operation is already running.')
            self.last_activity = time.monotonic(); self._worker_callback = callback
            self.worker_result = None; self.worker_error = None; self.current_connector = connector
            worker = QtWorker(fn, title); self.worker = worker
            worker.progress.connect(self._on_progress)
            worker.succeeded.connect(self._on_worker_result)
            worker.failed.connect(self._on_worker_error)
            worker.review_requested.connect(self.handle_review_request)
            worker.finished.connect(self._on_worker_finished)
            self._set_busy(True); self.status_label.setText(title + '…')
            worker.start()

        @Slot(str)
        def _on_progress(self, message):
            self.status_label.setText(message)
            self.events.append(message); self.events = self.events[-1500:]
            match = re.search(r'(?:Fetch|Verify) (\d+)/(\d+)', message)
            if match:
                self.progress.setRange(0,100); self.progress.setValue(int(int(match.group(1))/int(match.group(2))*100))

        @Slot(object)
        def _on_worker_result(self, result):
            self.worker_result = result

        @Slot(str)
        def _on_worker_error(self, error):
            self.worker_error = error

        @Slot()
        def _on_worker_finished(self):
            finished_worker = self.worker
            self._set_busy(False); self.current_connector = None; self.last_activity = time.monotonic()
            err = self.worker_error; result = self.worker_result; callback = self._worker_callback
            self.worker = None; self._worker_callback = None
            try:
                if err:
                    if err.startswith('CANCELLED:'):
                        self.status_label.setText(err.replace('CANCELLED: ', 'Cancelled — '))
                    else:
                        self.status_label.setText('Operation failed. Existing session data remains in memory.')
                        QMessageBox.critical(self, 'FIMS operation failed', err + '\n\nNo diagnostic file was created.')
                elif callback:
                    try: callback(result)
                    except Exception as exc:
                        diagnostic('Qt completion callback', exc, self.home)
                        QMessageBox.critical(self, 'FIMS', str(exc))
                else:
                    self.status_label.setText('Completed.')
            finally:
                if finished_worker is not None: finished_worker.deleteLater()

        @Slot(object)
        def handle_review_request(self, req):
            try:
                if req.kind == 'report':
                    title, label, detail = req.payload
                    box = QMessageBox(self); box.setWindowTitle('FIMS | Accounting exception')
                    box.setIcon(QMessageBox.Icon.Warning); box.setText(f'{title}: {label}')
                    box.setInformativeText(detail + '\n\nAccept the limitation and continue, retry this report, or cancel extraction. No incomplete report is silently treated as valid.')
                    accept = box.addButton('Accept exception & continue', QMessageBox.ButtonRole.AcceptRole)
                    retry = box.addButton('Reject & retry report', QMessageBox.ButtonRole.ActionRole)
                    cancel = box.addButton('Cancel extraction', QMessageBox.ButtonRole.RejectRole)
                    box.exec(); clicked = box.clickedButton()
                    req.answer = 'accept' if clicked is accept else 'retry' if clicked is retry else 'cancel'
                elif req.kind == 'records':
                    dlg = RecordsReviewDialog(req.payload, self)
                    if dlg.exec() == QDialog.DialogCode.Accepted:
                        req.answer = dlg.get_decisions()
                    else:
                        req.answer = None
            except Exception as exc:
                diagnostic('Qt exception review dialog', exc, self.home); req.answer = None
            finally:
                req.event.set()

        def _refresh_snapshots(self, select_sid=None):
            rows = list(self.v.db.execute('SELECT id,company,start,end,created,status FROM snapshots ORDER BY created DESC,id DESC'))
            self.snapshot_rows = rows; self.snapshot_combo.blockSignals(True); self.snapshot_combo.clear()
            for r in rows:
                self.snapshot_combo.addItem(f"{r['company']} | {r['start']} - {r['end']} | {r['created'][:19]}", r['id'])
            idx = -1
            if select_sid:
                for i, r in enumerate(rows):
                    if r['id'] == select_sid: idx = i; break
            if idx < 0 and rows: idx = 0
            self.snapshot_combo.setCurrentIndex(idx); self.snapshot_combo.blockSignals(False)
            if idx >= 0:
                self._load_snapshot(rows[idx]['id'])
            else:
                self.current_sid = None; self.m = None; self.context_label.setText('No session data. Load demo data or connect to authorised Tally.'); self.show_page(self.current_page)

        def _snapshot_changed(self, index):
            if index < 0 or self.busy: return
            sid = self.snapshot_combo.currentData()
            if sid: self._load_snapshot(sid)

        def _load_snapshot(self, sid):
            if self.busy: return
            self.current_sid = sid
            def work(worker):
                try:
                    model = cached_mis(self.v, sid, self.home)
                    return (model, None)
                except Exception as exc:
                    diagnostic('MIS calculation', exc, self.home)
                    try: return (mis_recovery_model(self.v.db, sid), type(exc).__name__)
                    except Exception as recovery:
                        diagnostic('MIS recovery', recovery, self.home)
                        raise RuntimeError('MIS calculation failed and a limited recovery model could not be created: '+str(recovery))
            def done(result):
                self.m, err = result
                if self.m:
                    flags = len(self.m['tables'].get('Reporting flags',{}).get('rows',[]))
                    self.context_label.setText(self.m['company']+'  |  '+self.m['period']+'  |  Extracted '+self.m['extracted'][:19])
                    self.status_label.setText(('MIS calculation failed — limited recovery report' if err else f'PROVISIONAL • {flags} reporting flags • review before reliance'))
                    self.show_page(self.current_page)
                    if err: QMessageBox.warning(self,'MIS calculation warning','A calculation failed ('+err+'). A limited recovery report is available. Your session snapshot remains in memory.')
                else:
                    self.status_label.setText('MIS calculation failed. Saved Tally data remains intact.')
            self._start_worker('Preparing financial MIS', work, done)

        def show_page(self, page):
            if not page: return
            if page == 'Module availability' and self.m and 'Reliability and gaps' in self.page_names:
                page='Reliability and gaps'; self._navigate(page); return
            self.current_page = page; self.section_title.setText(page); self.search_edit.clear()
            if self.m and page == 'Tally statement evidence' and page not in self.m['tables']:
                self.m['tables'][page] = mis_evidence(self.v.db, self.m['snapshot'])
            if self.m and page in self.m['tables']:
                t = self.m['tables'][page]
                flagged = page in ('Reporting flags','Accounting exceptions','Reliability and gaps')
                self.base_model.replace(t.get('headers',[]), t.get('rows',[]), flagged)
                self.row_info.setText(f"{len(t.get('rows',[])):,} rows • Double-click a measure for confidential calculation workings where available")
            elif page == 'Audit log':
                rows = list(self.v.db.execute('SELECT at,actor,event,detail FROM audit ORDER BY seq DESC LIMIT 10000'))
                self.base_model.replace(['Time','Actor','Event','Reference'], rows)
                self.row_info.setText(f'{len(rows):,} audit events')
            else:
                self.base_model.replace(['Information'], [[('Select a saved snapshot or import Tally data.' if not self.m else 'No data table is available for this section in the selected snapshot.')]])
                self.row_info.setText('No rows available')
            self.proxy.setFilterFixedString('')
            if self.base_model.columnCount() <= 12 and self.base_model.rowCount() <= 200:
                self.table.resizeColumnsToContents()
            else:
                for j in range(self.base_model.columnCount()): self.table.setColumnWidth(j, 160)
            if page == 'Executive summary':
                self.dashboard.show(); self._update_dashboard()
            else:
                self.dashboard.hide()
            self._update_action_button()

        def _update_action_button(self):
            mapping = {
                'Executive summary':'Report centre','Reporting flags':'Accept flags','MIS inputs':'Configure inputs',
                'Ledger mapping':'Map selected ledger','Period comparison':'Choose comparison','Adjustments':'Add / approve',
                'Profit and loss':'Open detailed P&L heads','P&L by Tally head':'Configure income / expense heads',
                'P&L head layout':'Merge / demerge / add heads','Head budget and variance':'Enter head budgets',
                'Monthly head budgets':'Enter monthly head budgets','Budget and variance':'Enter head budgets',
                'Monthly budget and variance':'Enter monthly head budgets','Trial balance':'Refresh Tally',
                'Native Tally trial balance':'Refresh Tally','Ratios':'Ratio explanation','Decision support':'Run scenario','Receivables':'Ledger vouchers',
                'Payables':'Ledger vouchers','Ledger balances':'Ledger vouchers','Income and expenses':'Ledger vouchers',
                'Sales':'Party vouchers','Purchases':'Party vouchers','Historical comparison':'Compare snapshots',
                'Raw Tally reports':'View original XML','Tally statement evidence':'View Tally sources'
            }
            self.action_btn.setText(mapping.get(self.current_page, 'Open / action'))
            self.action_btn.setEnabled(bool(self.m) or self.current_page in ('Audit log',))
            self.working_btn.setEnabled(bool(self.m) and self.current_page in WORKING_PAGES)

        def _update_dashboard(self):
            while self.cards_grid.count():
                item = self.cards_grid.takeAt(0); w = item.widget()
                if w: w.deleteLater()
            # Fresh RAM-only sessions have no MIS model until demo/import completes.
            tables = (self.m or {}).get('tables') or {}
            values = {r[0]:r[1] for r in tables.get('Executive summary',{}).get('rows',[])}
            cards = [
                ('Net sales','Net sales','Profit and loss'),('Gross profit','Gross profit','Profit and loss'),
                ('Book profit (Tally basis)','Book profit (Tally reported)','Profit bridge'),('Adjusted profit','Adjusted management profit','Profit bridge'),
                ('Receivables','Receivables','Receivables'),('Payables','Payables','Payables'),
                ('Customer advances','Customer advances','Advances from customers'),('Supplier advances','Supplier advances','Advances to suppliers'),
                ('Working capital','Net working capital','Working capital'),('Cash & bank','Cash and bank','Balance sheet')]
            for i,(title,key,page) in enumerate(cards):
                frame = QFrame(); frame.setObjectName('Panel'); lay = QVBoxLayout(frame); lay.setContentsMargins(11,8,11,8)
                btn = QToolButton(); btn.setText(title+'  ›'); btn.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly); btn.setStyleSheet(f'color:{BLUE};font-weight:700;text-align:left;border:0;padding:0;'); btn.clicked.connect(lambda checked=False,p=page:self._navigate(p)); lay.addWidget(btn)
                val = QLabel(mis_compact(mis_num(values.get(key)))); val.setStyleSheet(f'color:{NAVY};font-size:18pt;font-weight:800;'); lay.addWidget(val)
                self.cards_grid.addWidget(frame,i//4,i%4)
            self.chart.set_values(tables.get('Monthly trends',{}).get('rows',[]))

        def _navigate(self, page):
            i = self.page_names.index(page) if page in self.page_names else 0
            self.nav.setCurrentRow(i)

        def _filter_table(self, text):
            self.proxy.setFilterFixedString(text)
            self.row_info.setText(f'{self.proxy.rowCount():,} matching rows • {self.base_model.rowCount():,} total rows')

        def _selected_row(self):
            idx = self.table.currentIndex()
            if not idx.isValid(): raise ValueError('Select a table row first.')
            src = self.proxy.mapToSource(idx)
            return self.base_model.rows[src.row()]

        def _start_connector(self):
            try:
                timeout = int(self.timeout_edit.text().strip())
                port = int(self.port_edit.text().strip())
                if not 30 <= timeout <= 3600: raise ValueError('Read timeout must be between 30 and 3600 seconds.')
                return Connector(self.host_edit.text().strip(), port, timeout=timeout,
                    progress=lambda s: self.worker.progress.emit(s) if self.worker else None,
                    timing=lambda stage, started: perf_log(self.home, stage, started))
            except Exception as exc:
                raise ValueError('Tally connection settings: '+str(exc))

        def toggle_connection(self):
            self.connection_group.setChecked(not self.connection_group.isChecked())

        def discover_companies(self):
            if QMessageBox.question(self,'Authorised Tally connection','Confirm this is your authorised local Tally server. The connection is read-only; local HTTP is not encrypted.') != QMessageBox.StandardButton.Yes:
                return
            c = self._start_connector(); self.current_connector = c
            def work(worker):
                c.progress = worker.progress.emit
                return c.companies('Company discovery')
            def done(names):
                self.company_combo.clear(); self.company_combo.addItems(names)
                if len(names)==1: self.company_combo.setCurrentIndex(0)
                self.status_label.setText(f'{len(names)} company name(s) returned. Confirm the selected company or registered workspace.')
            self._start_worker('Discovering Tally companies', work, done, c)

        def _workspace_and_source(self, workspace, start, end):
            src = source_for(self.v.db, workspace, start, end)
            return (src['company'] if src else workspace), src

        def extract_data(self):
            if self.busy: return
            workspace = self.company_combo.currentText().strip()
            a = self.start_edit.text().strip(); b = self.end_edit.text().strip()
            if not workspace: raise ValueError('Discover and select a Tally company or enter a registered workspace.')
            custom_periods(a,b)
            actual, src = self._workspace_and_source(workspace,a,b)
            c = self._start_connector()
            verify = self.verify_check.isChecked()
            if QMessageBox.question(self,'Read-only Tally extraction',
                f'Extract {actual} for {a} to {b}?\n\nTally records will not be modified. '
                +('Full repeat-export verification is enabled.' if verify else 'Fast single-pass extraction is enabled; the snapshot remains provisional.')) != QMessageBox.StandardButton.Yes:
                return
            self.current_connector = c
            def work(worker):
                c.progress = worker.progress.emit
                c._discovered = c.companies('Preflight')
                if actual not in c._discovered: raise ValueError('Registered Tally company is not open: '+actual)
                raw = c.extract(actual,a,b,verify=verify,
                    review=lambda title,label,detail: worker.ask_review('report',(title,label,detail)))
                plan = prepare_snapshot(raw,a,b,progress=worker.progress.emit,cancel=c.check_cancel)
                decisions = {}
                if plan['groups']:
                    decisions = worker.ask_review('records',plan['groups'])
                    if decisions is None: raise ExtractionCancelled('Accounting exception review cancelled; no new snapshot saved.')
                sid = load_snapshot(self.v,workspace,a,b,raw,plan=plan,decisions=decisions,release_buffers=True)
                del raw, plan, decisions
                return {'sid':sid,'workspace':workspace,'start':a,'end':b}
            def done(result):
                self._refresh_snapshots(result['sid'])
                cov = snapshot_coverage(self.v.db,result['sid'])
                if not cov[0]: QMessageBox.warning(self,'Import coverage','The session snapshot has incomplete coverage. Do not treat unavailable values as zero. Inspect Extraction coverage.')
                self.status_label.setText('Tally data loaded into memory for this session. Original Tally records were not modified.')
            self._start_worker('Tally extraction and local import',work,done,c)

        def cancel_operation(self):
            if self.current_connector:
                self.current_connector.cancel(); self.cancel_btn.setEnabled(False)
                self.status_label.setText('Cancelling extraction. Completed snapshots remain saved; incomplete period will not be saved.')

        def _ask_text(self, title, prompt, initial=''):
            value, ok = QInputDialog.getText(self,title,prompt,QLineEdit.EchoMode.Normal,initial)
            if not ok or not value.strip(): raise ExtractionCancelled('Operation cancelled or required value was blank.')
            return value.strip()

        def _choose(self, title, rows):
            if not rows: raise ValueError('No records available for '+title)
            labels=[str(label) for _,label in rows]
            value, ok = QInputDialog.getItem(self,title,'Select:',labels,0,False)
            if not ok: raise ExtractionCancelled('Selection cancelled')
            return rows[labels.index(value)][0]

        def _choose_client(self):
            return self._choose('Select client',[(r['id'],r['name']) for r in self.v.db.execute('SELECT id,name FROM ab_clients ORDER BY name')])

        def _choose_unit(self, client):
            return self._choose('Select business unit',[(r['id'],r['name']+' | '+r['workspace']) for r in self.v.db.execute('SELECT id,name,workspace FROM ab_units WHERE client=? ORDER BY name',(client,))])

        def _period_dialog(self, title='Reporting period', start=None, end=None):
            d = QDialog(self); d.setWindowTitle(title); d.resize(430,170); f=QFormLayout(d)
            a=QLineEdit(start or self.start_edit.text()); b=QLineEdit(end or self.end_edit.text())
            f.addRow('From (YYYY-MM-DD)',a); f.addRow('To (YYYY-MM-DD)',b)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Ok|QDialogButtonBox.StandardButton.Cancel);f.addRow(bb)
            bb.accepted.connect(d.accept);bb.rejected.connect(d.reject)
            if d.exec()!=QDialog.DialogCode.Accepted: raise ExtractionCancelled('Period selection cancelled')
            custom_periods(a.text().strip(),b.text().strip())
            return a.text().strip(),b.text().strip()

        def client_manager(self):
            actions=['Create client','Create business unit','Link existing company history to new unit','Register financial-year Tally source','Import / refresh a selected unit and period','Open saved unit snapshot','Import history and revision checks','Historical report archive','Consolidated management report','Record verified inter-unit elimination','Review / withdraw elimination','Inter-unit candidate review','Market Intelligence']
            action,ok=QInputDialog.getItem(self,'Client and data manager','Choose operation:',actions,0,False)
            if not ok:return
            if action=='Create client':
                register_client(self.v,self._ask_text('Client master','Client name'));self._refresh_snapshots();QMessageBox.information(self,'Client master','Client created.');return
            if action=='Historical report archive':return self.archive_menu()
            if action=='Market Intelligence':return self.market_menu()
            client=self._choose_client();db=self.v.db
            if action in ('Create business unit','Link existing company history to new unit'):
                n=self._ask_text('Unit master','Business unit name');legacy=None
                if action.startswith('Link'):
                    legacy=self._choose('Existing company history',[(r[0],r[0]) for r in db.execute('SELECT DISTINCT company FROM snapshots WHERE company NOT IN (SELECT workspace FROM ab_units) ORDER BY company')])
                    if QMessageBox.question(self,'Confirm legacy identity',f'Confirm all saved history for {legacy} belongs exclusively to this client/unit?')!=QMessageBox.StandardButton.Yes:return
                register_unit(self.v,client,n,legacy);QMessageBox.information(self,'Unit master','Unit registered. Register its financial-year Tally sources next.');return
            if action=='Consolidated management report':return self.consolidated_report(client)
            if action=='Record verified inter-unit elimination':return self.record_elimination(client)
            if action=='Review / withdraw elimination':return self.review_elimination(client)
            if action=='Inter-unit candidate review':return self.interunit_candidates(client)
            if action=='Import history and revision checks':
                rows=db.execute('SELECT u.name,s.company,p.start,p.end,p.created,p.status,i.count,i.changed,i.removed,i.added,coalesce((SELECT r.reason FROM ab_revision_review r WHERE r.snapshot=p.id ORDER BY detected DESC LIMIT 1),\'\') FROM snapshots p JOIN ab_units u ON u.workspace=p.company LEFT JOIN ab_imports i ON i.snapshot=p.id LEFT JOIN ab_sources s ON s.id=i.source WHERE u.client=? ORDER BY p.created DESC',(client,)).fetchall()
                return self.show_text('Import history and revision checks','\n\n'.join(' | '.join(display(v) for v in r) for r in rows) or 'No imports yet.')
            unit=self._choose_unit(client);u=db.execute('SELECT * FROM ab_units WHERE id=?',(unit,)).fetchone();workspace=u['workspace']
            if action=='Register financial-year Tally source':
                name=self._ask_text('Source registration','Exact individual Tally company name (not group company)')
                fy=self._ask_text('Source registration','Financial year starting year, e.g. 2026',client_fy(datetime.date.today().isoformat()))
                if QMessageBox.question(self,'Confirm source','Confirm this individual Tally company belongs to the selected unit and financial year?')!=QMessageBox.StandardButton.Yes:return
                register_source(self.v,unit,name,fy);QMessageBox.information(self,'Source registration','Financial-year source registered.');return
            if action=='Open saved unit snapshot':
                rows=db.execute('SELECT id,start,end,created,(SELECT reason FROM ab_revision_review r WHERE r.snapshot=p.id ORDER BY detected DESC LIMIT 1) FROM snapshots p WHERE company=? ORDER BY created DESC',(workspace,)).fetchall()
                sid=self._choose('Saved unit snapshots',[(r['id'],f"{r['start']} to {r['end']} | {r['created'][:19]}"+(' | REVIEW REQUIRED' if r[4] else '')) for r in rows])
                if revision_notes(db,sid) or fallback_note(db,sid):QMessageBox.warning(self,'Historical snapshot review','Saved data is available but needs overlap/coverage review. Refresh before relying on figures.')
                self._refresh_snapshots(sid);return
            a,b=self._period_dialog('Import / refresh selected unit')
            source_for(db,workspace,a,b)
            self.company_combo.setCurrentText(workspace);self.start_edit.setText(a);self.end_edit.setText(b);self.connection_group.setChecked(True)
            self.extract_data()

        def backup_menu(self):
            QMessageBox.information(self,'Session storage','Backups and restore are disabled. All session records disappear on exit.')

        def archive_menu(self):
            rows=self.v.db.execute('SELECT id,workspace,period,created,version FROM ab_archive ORDER BY created DESC').fetchall()
            rid=self._choose('Historical report versions',[(r['id'],f"{r['workspace']} | {r['period']} | {r['created']} | {r['version']}") for r in rows])
            row=self.v.db.execute('SELECT hash,payload FROM ab_archive WHERE id=?',(rid,)).fetchone();payload=zlib.decompress(row['payload'])
            if digest(payload)!=row['hash']:raise ValueError('Archived report checksum mismatch.')
            path,_=QFileDialog.getSaveFileName(self,'Save archived HTML report',f'FIMS-archive-{rid[:8]}.html','HTML (*.html)')
            if path:atomic(path,payload);QMessageBox.information(self,'Archived report','Historical HTML saved. The exported report is unencrypted; keep it confidential.')

        def _archive_payload(self, workspace, period, payload, ids=None):
            _archive(self.v,workspace,period,payload,ids)

        def consolidated_report(self, client):
            a,b=self._period_dialog('Consolidated management report')
            if QMessageBox.question(self,'Consolidated management report','Confirm all relevant internal balances and transfers have been reviewed. Only explicitly confirmed eliminations will be applied; unmatched items remain provisional.')!=QMessageBox.StandardButton.Yes:return
            path,_=QFileDialog.getSaveFileName(self,'Save consolidated HTML report',f'FIMS-consolidated-{a}-{b}.html','HTML (*.html)')
            if not path:return
            def work(worker):
                db=self.v.db;data,base,out,working,notes,ids=consolidated_values(db,client,a,b)
                heads=['Particulars']+[u['name'] for u,v in data]+['Combined before elimination','Eliminations','Consolidated'];sections=[]
                def f(v,percent=False):return '—' if v is None else (f'{v:,.2f}%' if percent else mis_indian(v))
                for title,spec in [('Comparative unit P&L',_MONTH_PL),('Balance sheet',_BS_DETAIL),('Working capital',_MONTH_BS)]:
                    rows=[]
                    for k,n,_ in spec:
                        pct=k in _MONTH_PERCENT;before=base.get(k);after=out.get(k)
                        if pct:before=mis_div(base.get('gross' if k=='gross_margin' else 'book'),base.get('sales'),100)
                        rows.append([n,*[f(v.get(k),pct) for u,v in data],f(before,pct),f(mis_sub(after,before),pct),f(after,pct)])
                    sections.append((title,heads,rows))
                with self.v.transaction() as d:
                    d.execute('INSERT OR REPLACE INTO ab_consolidation_review VALUES(?,?,?,?,?)',(client,a,b,json.dumps(sorted(ids)),now()));self.v.log('consolidation_scope_reviewed',client+' '+a+' '+b)
                def reviewed(lo,hi):
                    rec=db.execute('SELECT source_ids FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,lo,hi)).fetchone()
                    if not rec:return {}
                    try:
                        _,_,vv,_,_,ss=consolidated_values(db,client,lo,hi)
                        return vv if sorted(ss)==json.loads(rec[0]) else {}
                    except ValueError:return {}
                periods=([month_bounds(b[:7]),month_bounds(month_shift(b[:7],-1)),month_bounds(month_shift(b[:7],-12))] if (a,b)==month_bounds(b[:7]) else custom_periods(a,b))
                previous=reviewed(*periods[1]);prior=reviewed(*periods[2])
                sections.append(('Historical consolidated performance',['Measure',a+' to '+b,'Previous period','Prior year'],[[n,f(out.get(k),k in _MONTH_PERCENT),f(previous.get(k),k in _MONTH_PERCENT),f(prior.get(k),k in _MONTH_PERCENT)] for k,n,_ in _MONTH_PL]))
                completed=b[:7] if b==month_bounds(b[:7])[1] else month_shift(b[:7],-1);fy=int(client_fy(completed+'-01'));y0=f'{fy}-04-01';y1=month_bounds(completed)[1];months=(int(completed[:4])-fy)*12+int(completed[5:])-3;ytd=out if (a,b)==(y0,y1) else reviewed(y0,y1);annual=reviewed(f'{fy-1}-04-01',f'{fy}-03-31')
                ar=[]
                for k,n in [('sales','Net sales'),('cogs','Cost of goods sold'),('gross','Gross profit'),('other_income','Other income'),('opex','Operating expenses'),('dep','Depreciation'),('finance','Finance costs'),('tax','Tax expense'),('book','Book profit')]:
                    y=ytd.get(k);proj=y*D(12)/D(months) if y is not None and months>0 and (k=='sales' or (ytd.get('sales') or D(0))>0) else None;ar.append([n,f(y),f(proj),f(annual.get(k))])
                sections.append(('Annual run-rate projection',['Measure','YTD actual','FY projected','Prior FY Tally'],ar))
                age_rows=[]
                for u,_ in data:
                    age=fifo_age(db,u['workspace'],b)
                    for side in ('debtor','creditor'):
                        vals=age['buckets'][side] if age else {};age_rows.append([u['name'],side,*[f(vals.get(k)) for k in _FIFO_BUCKETS[:6]],f(vals.get('Total open bills'))])
                sections.append(('Unit FIFO ageing before elimination',['Unit','Side',*_FIFO_BUCKETS[:6],'Total'],age_rows))
                sections.append(('Balance sheet control',['Measure','INR'],[['Assets less funds and liabilities',f(mis_sub(out.get('assets'),out.get('funds_total')))]]))
                rr=[['Gross profit margin',f(out.get('gross_margin'),True)],['Net profit margin',f(out.get('net_margin'),True)],['Current ratio',f(mis_div(out.get('ca'),out.get('cl')))],['Quick ratio',f(mis_div(mis_sub(out.get('ca'),out.get('inventory')),out.get('cl')))],['Debt / equity',f(mis_div(out.get('borrowings'),out.get('capital')))]]
                sections.append(('Consolidated key ratios',['Measure','Value'],rr));sections.append(('Confirmed elimination summary',['Type','INR'],[[r[0],r[1]] for r in working]))
                payload=simple_report(db.execute('SELECT name FROM ab_clients WHERE id=?',(client,)).fetchone()[0]+' | Consolidated MIS',a+' to '+b+' · INR',sections,'Provisional. Exact unit snapshots and confirmed eliminations only. FIFO ageing is shown by unit before elimination, not as consolidated external-party ageing. '+ ' | '.join(notes))
                self._archive_payload('client:'+client,a+' to '+b,payload,ids);atomic(path,payload);return path
            self._start_worker('Building consolidated management report',work,lambda p:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).resolve()))))

        def record_elimination(self, client):
            a,b=self._period_dialog('Inter-unit elimination period')
            u1=self._choose_unit(client);u2=self._choose_unit(client)
            if u1==u2:raise ValueError('Choose two different units.')
            kind=self._choose('Elimination type',[(x,x) for x in ELIM_KINDS])
            value=self._ask_text('Elimination value','Verified positive INR amount')
            x=D(value.replace(',',''))
            if not x.is_finite() or x<=0:raise ValueError('Enter a positive finite amount.')
            evidence=self._ask_text('Supporting evidence','Both voucher references / matching ledger balances / inventory cost working and CA confirmation')
            sa=_exact_sid(self.v.db,u1,a,b);sb=_exact_sid(self.v.db,u2,a,b)
            if QMessageBox.question(self,'Confirm management elimination','Confirm matching source evidence, no duplicate adjustment and correct treatment. Tally records will not be changed.')!=QMessageBox.StandardButton.Yes:return
            with self.v.transaction() as db:
                db.execute('INSERT INTO ab_eliminations VALUES(?,?,?,?,?,?,?,?,?,?,?)',(uuid.uuid4().hex,client,a,b,kind,u1,u2,str(x),evidence,sa,sb));db.execute('DELETE FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,a,b));self.v.log('consolidation_elimination_confirmed',client+' '+a+' '+b)
            QMessageBox.information(self,'Elimination','Confirmed management elimination saved.')

        def review_elimination(self, client):
            rows=self.v.db.execute('SELECT id,start,end,kind,value,evidence FROM ab_eliminations WHERE client=? ORDER BY start,end,id',(client,)).fetchall()
            rid=self._choose('Confirmed elimination records',[(r['id'],f"{r['start']} to {r['end']} | {r['kind']} | INR {r['value']} | {r['evidence']}") for r in rows])
            if QMessageBox.question(self,'Withdraw elimination','Remove this confirmed adjustment from future reports? Archived reports and Tally records remain unchanged.')!=QMessageBox.StandardButton.Yes:return
            with self.v.transaction() as db:
                row=db.execute('SELECT start,end FROM ab_eliminations WHERE id=? AND client=?',(rid,client)).fetchone()
                if row:
                    db.execute('DELETE FROM ab_consolidation_review WHERE client=? AND start=? AND end=?',(client,row[0],row[1]));db.execute('DELETE FROM ab_eliminations WHERE id=? AND client=?',(rid,client));self.v.log('elimination_withdrawn',rid)

        def interunit_candidates(self, client):
            a,b=self._period_dialog('Inter-unit candidate period');u1=self._choose_unit(client);u2=self._choose_unit(client)
            if u1==u2:raise ValueError('Choose different units.')
            s1=_exact_sid(self.v.db,u1,a,b);s2=_exact_sid(self.v.db,u2,a,b)
            p1=self._ask_text('Inter-unit ledger mapping','Exact counterparty ledger in first unit');p2=self._ask_text('Inter-unit ledger mapping','Exact counterparty ledger in second unit')
            lines=[]
            for sid,p in ((s1,p1),(s2,p2)):
                if not self.v.db.execute('SELECT 1 FROM ledgers WHERE snapshot=? AND name=?',(sid,p)).fetchone():raise ValueError('Mapped ledger not found: '+p)
                r=self.v.db.execute('SELECT opening,closing FROM ledgers WHERE snapshot=? AND name=?',(sid,p)).fetchone();lines.append('Ledger '+p+' | opening '+display(r[0])+' | closing '+display(r[1]))
                for v in self.v.db.execute('SELECT v.date,v.type,v.number,v.narration,e.amount FROM vouchers v JOIN entries e ON e.snapshot=v.snapshot AND e.uid=v.uid WHERE v.snapshot=? AND e.ledger=? AND v.cancelled=0 AND v.optional=0 ORDER BY v.date,v.uid',(sid,p)):
                    lines.append(' | '.join(display(x) for x in v))
            self.show_text('Candidate inter-unit transactions — manually confirm matches','\n'.join(lines))

        def market_menu(self):
            client=self._choose_client()
            actions=['Map voucher prefix to district','Map stock item to supplier / brand / size / unit conversion','Enter supplier reported volume','Extract market voucher quantities','Generate market coverage report']
            action,ok=QInputDialog.getItem(self,'Market Intelligence — independent module','Choose operation:',actions,0,False)
            if not ok:return
            db=self.v.db
            if action=='Generate market coverage report':
                m=self._ask_text('Market report','Client sales month YYYY-MM');month_bounds(m)
                lag=int(self._ask_text('Market report','Supplier reference lag in months','4'))
                if not 0<=lag<=24:raise ValueError('Lag must be between 0 and 24 months.')
                st=[x.strip() for x in self._ask_text('Market report','Exact external sales voucher types (comma separated)','Sales').split(',') if x.strip()]
                rt=[x.strip() for x in self._ask_text('Market report','Exact quantity-return voucher types, or NONE','Credit Note').split(',') if x.strip() and x.strip().upper()!='NONE']
                if QMessageBox.question(self,'Confirm quantity scope','Confirm selected voucher types exclude inter-unit transfers and include only intended unit movements. Value-only credit notes must not be treated as quantity returns.')!=QMessageBox.StandardButton.Yes:return
                path,_=QFileDialog.getSaveFileName(self,'Save market report',f'FIMS-market-{m}.html','HTML (*.html)')
                if not path:return
                def work(worker):
                    rows,ur,issues,ref=market_report(db,client,m,lag,st,rt)
                    name=db.execute('SELECT name FROM ab_clients WHERE id=?',(client,)).fetchone()[0]
                    payload=simple_report(name+' | Market intelligence','Client '+m+' · Supplier reference '+ref,[('Supplier reported volume coverage',['Supplier','District','Brand','Size','Client units','Supplier units','Coverage %'],rows),('Unit-wise unit quantities',['Unit','Supplier','District','Brand','Size','Units'],ur),('Coverage checks',['Measure','Count'],[['Items requiring internal review',len(issues)]])],'Coverage is share of supplier-reported volume, not total district market share. '+('Coverage withheld: incomplete source or mapping.' if issues else 'Based on configured voucher types and actual inventory quantities.'))
                    _archive(self.v,'market:'+client,m,payload,[]);atomic(path,payload);return path,issues
                def done(result):
                    p,issues=result;QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(p).resolve())))
                    if issues:self.show_text('Private market mapping review','\n'.join(issues))
                self._start_worker('Generating separate market intelligence report',work,done);return
            unit=self._choose_unit(client)
            if action=='Map voucher prefix to district':
                prefix=self._ask_text('District mapping','Exact voucher prefix including delimiter, e.g. A/')
                district=self._ask_text('District mapping','District name')
                with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_prefix VALUES(?,?,?)',(unit,prefix,district));self.v.log('market_prefix_saved',unit)
                return
            if action=='Map stock item to supplier / brand / size / unit conversion':
                item=self._ask_text('Stock mapping','Exact Tally stock item name');br=self._ask_text('Stock mapping','Supplier');brand=self._ask_text('Stock mapping','Brand');size=self._ask_text('Stock mapping','Unit size');uom=self._ask_text('Stock mapping','Exact Tally quantity unit, or NONE if no unit shown')
                factor=D(self._ask_text('Stock mapping','Units per Tally quantity unit','1'))
                if not factor.is_finite() or factor<=0:raise ValueError('Positive unit conversion required.')
                with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_item VALUES(?,?,?,?,?,?,?)',(unit,item,br,brand,size,'' if uom.upper()=='NONE' else uom,str(factor)));self.v.log('market_item_saved',unit)
                return
            if action=='Enter supplier reported volume':
                m=self._ask_text('Supplier statement','Reference month YYYY-MM');month_bounds(m);br=self._ask_text('Supplier statement','Supplier');district=self._ask_text('Supplier statement','District');brand=self._ask_text('Supplier statement','Brand');size=self._ask_text('Supplier statement','Unit size');qty=D(self._ask_text('Supplier statement','Number of units (not cases)'));e=self._ask_text('Supplier statement','Statement reference / date received')
                if not qty.is_finite() or qty<0:raise ValueError('Quantity must be nonnegative.')
                with self.v.transaction() as d:d.execute('INSERT OR REPLACE INTO ab_market_supplier VALUES(?,?,?,?,?,?,?,?)',(client,m,br,district,brand,size,str(qty),e));self.v.log('supplier_volume_saved',client+' '+m)
                return
            m=self._ask_text('Market import','Client sales month YYYY-MM');a,b=month_bounds(m);workspace=db.execute('SELECT workspace FROM ab_units WHERE id=?',(unit,)).fetchone()[0];src=source_for(db,workspace,a,b)
            if not src: raise ValueError('Register the unit and its financial-year Tally source before importing market quantities.')
            actual=src['company']
            if QMessageBox.question(self,'Authorised local extraction','Fetch inventory voucher quantities from '+actual+'? This is a separate read-only market extraction.')!=QMessageBox.StandardButton.Yes:return
            c=self._start_connector();self.current_connector=c
            def work(worker):
                c.progress=worker.progress.emit;c._discovered=c.companies('Market preflight')
                if actual not in c._discovered:raise ValueError('Registered Tally company is not open.')
                payload=c.fetch('market_vouchers',actual,a,b,stage='Market quantity import');c.check_cancel()
                with self.v.transaction() as d:d.execute('INSERT INTO ab_market_raw VALUES(?,?,?,?,?,?)',(uuid.uuid4().hex,src['id'],a,b,now(),payload));self.v.log('market_quantity_import',workspace+' '+m)
                return len(payload)
            self._start_worker('Extracting market voucher quantities',work,lambda n:QMessageBox.information(self,'Market data saved',f'{n:,} XML bytes saved. Configure mappings before calculating market coverage.'),c)

        def show_text(self, title, text):
            d=QDialog(self);d.setWindowTitle(title);d.resize(950,650);l=QVBoxLayout(d);t=QPlainTextEdit();t.setReadOnly(True);t.setPlainText(str(text));l.addWidget(t);bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);bb.rejected.connect(d.reject);bb.accepted.connect(d.accept);l.addWidget(bb);d.exec()

        def _update_action_button(self):
            super_update = None
            mapping = {
                'Executive summary':'Report centre','Reporting flags':'Accept flags','MIS inputs':'Configure inputs',
                'Ledger mapping':'Map selected ledger','Period comparison':'Choose comparison','Adjustments':'Add / approve',
                'Profit and loss':'Open detailed P&L heads','P&L by Tally head':'Configure income / expense heads',
                'P&L head layout':'Merge / demerge / add heads','Head budget and variance':'Enter head budgets',
                'Monthly head budgets':'Enter monthly head budgets','Budget and variance':'Enter head budgets',
                'Monthly budget and variance':'Enter monthly head budgets','Trial balance':'Refresh Tally',
                'Native Tally trial balance':'Refresh Tally','Ratios':'Ratio explanation','Decision support':'Run scenario','Receivables':'Ledger vouchers',
                'Payables':'Ledger vouchers','Ledger balances':'Ledger vouchers','Income and expenses':'Ledger vouchers',
                'Sales':'Party vouchers','Purchases':'Party vouchers','Historical comparison':'Compare snapshots',
                'Raw Tally reports':'View original XML','Tally statement evidence':'View Tally sources'}
            self.action_btn.setText(mapping.get(self.current_page,'Open / action'))
            self.action_btn.setEnabled(bool(self.m) or self.current_page=='Audit log')
            self.working_btn.setEnabled(bool(self.m) and self.current_page in WORKING_PAGES)

        def _selected_row(self):
            idx=self.table.currentIndex()
            if not idx.isValid():raise ValueError('Select a table row first.')
            src=self.proxy.mapToSource(idx)
            return self.base_model.rows[src.row()]

        def _open_row_action(self):
            if self.current_page in WORKING_PAGES:
                return self.open_selected_working()
            return self.run_page_action()

        def run_page_action(self):
            if self.busy:return
            n=self.current_page
            if n=='Executive summary':return self.monthly_dialog()
            if n=='Reporting flags':return self.accept_flags()
            if n=='MIS inputs':return self.configure_inputs()
            if n=='Profit and loss':return self._navigate('P&L by Tally head')
            if n in ('P&L by Tally head','P&L head layout'):return self.head_layout_dialog()
            if n in ('Head budget and variance','Monthly head budgets','Budget and variance','Monthly budget and variance'):
                return self.head_budget_dialog(n in ('Monthly head budgets','Monthly budget and variance'))
            if n in ('Trial balance','Native Tally trial balance'):return self.extract_data()
            if n=='Ledger mapping':return self.map_ledger()
            if n=='Period comparison':return self.compare_period()
            if n=='Adjustments':return self.adjustment_dialog()
            if n=='Profit bridge':return self._navigate('Adjustments')
            if n=='Ratios':return self.open_selected_working()
            if n=='Decision support':return self.run_scenario()
            if n in ('Sales','Purchases','Receivables','Payables','Ledger balances','Ledger reconciliation','Income and expenses','Sales and purchase vouchers','Cash flow vouchers','Vouchers'):
                return self.drill_selected()
            if n=='Historical comparison':return self.compare_period()
            if n=='Raw Tally reports':return self.show_raw_reports()
            if n=='Tally statement evidence':return self.show_text('Tally statement evidence','\n'.join(' | '.join(display(x) for x in r) for r in self.m['tables'].get(n,{}).get('rows',[])))
            if n=='Audit log':return self.show_text('Audit log','\n'.join(' | '.join(display(x) for x in r) for r in self.v.db.execute('SELECT at,actor,event,detail FROM audit ORDER BY seq DESC LIMIT 1000')))
            QMessageBox.information(self,'FIMS', 'No additional action is required for this table. Double-click a row for internal workings where available.')

        def run_scenario(self):
            if not self.m: raise ValueError('Select a snapshot first.')
            revenue=D(self._ask_text('Decision support scenario','Scenario revenue / sales INR'))
            variable=D(self._ask_text('Decision support scenario','Variable costs INR'))
            fixed=D(self._ask_text('Decision support scenario','Fixed costs INR'))
            result=scenario(revenue,variable,fixed)
            rows=[[k,display(v)] for k,v in result.items()]
            self._show_drill('Indicative decision-support scenario',['Measure','Value'],rows)

        def accept_flags(self):
            if not self.m or not self.m.get('flag_fingerprint'):raise ValueError('No reviewable reporting flags in this snapshot.')
            rows=self.m['tables'].get('Reporting flags',{}).get('rows',[])
            if not rows:return
            remarks=self._ask_text('Accept reporting flags','Enter review remarks. This acknowledges limitations for provisional reporting only; it does not resolve issues or certify figures.')
            cfg=mis_config(self.v.db,self.m['snapshot']);history=cfg.setdefault('report_review_history',[cfg['report_review']] if cfg.get('report_review') else [])
            cfg['report_review']={'fingerprint':self.m['flag_fingerprint'],'at':now(),'remarks':remarks};history.append(cfg['report_review'])
            with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',('mis:'+self.m['snapshot'],json.dumps(cfg,ensure_ascii=False)));self.v.log('report_flags_accepted',self.m['snapshot'])
            self._load_snapshot(self.m['snapshot'])

        def _store_config(self,cfg,event):
            with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',('mis:'+self.m['snapshot'],json.dumps(cfg,ensure_ascii=False)));self.v.log(event,self.m['snapshot'])
            self._load_snapshot(self.m['snapshot'])

        def configure_inputs(self):
            cfg=mis_config(self.v.db,self.m['snapshot']);d=QDialog(self);d.setWindowTitle('Planning assumptions only');d.resize(760,700);outer=QVBoxLayout(d)
            note=QLabel('Actual financial values are read-only from Tally. These optional fields are planning assumptions or supplementary analysis, never replacements for booked figures. Correct actuals in Tally and refresh.');note.setWordWrap(True);outer.addWidget(note)
            scroll=QScrollArea();scroll.setWidgetResizable(True);body=QWidget();form=QFormLayout(body);vs={}
            for k,label in ((x for x in MIS_FIELDS if x[0] not in ACTUAL_INPUT_KEYS and x[0] not in ('budget_sales','budget_profit'))):
                if k in ('stock_mode','opening_confirmed'):
                    w=QComboBox();w.addItems(['','periodic','cost-booked'] if k=='stock_mode' else ['','yes','no']);w.setCurrentText(cfg.get('inputs',{}).get(k,''))
                else:
                    w=QLineEdit(cfg.get('inputs',{}).get(k,''))
                vs[k]=w;form.addRow(label,w)
            scroll.setWidget(body);outer.addWidget(scroll)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);outer.addWidget(bb)
            def save():
                data={}
                for k,w in vs.items():
                    val=w.currentText().strip() if isinstance(w,QComboBox) else w.text().strip()
                    if not val:continue
                    if k not in ('stock_mode','opening_confirmed'):
                        x=money(val)
                        if x is None or (k not in ('book_profit','budget_profit','gst_book','gst_review') and x<0):raise ValueError('Invalid value: '+dict(MIS_FIELDS)[k])
                        val=str(x)
                    data[k]=val
                if QMessageBox.question(d,'Confirm accounting basis','Confirm these are planning or supplementary assumptions only. Booked actuals remain read-only and must be changed in Tally.')!=QMessageBox.StandardButton.Yes:return
                cfg['inputs']={**{k:v for k,v in cfg.get('inputs',{}).items() if k in ACTUAL_INPUT_KEYS or k in ('budget_sales','budget_profit')},**data};d.accept();self._store_config(cfg,'Planning assumptions updated')
            bb.accepted.connect(save);bb.rejected.connect(d.reject);d.exec()

        def map_ledger(self):
            if not self.base_model.headers or self.base_model.headers[0]!='Ledger':raise ValueError('Open Ledger mapping first and select a ledger row.')
            row=self._selected_row();cfg=mis_config(self.v.db,self.m['snapshot']);d=QDialog(self);d.setWindowTitle('Review ledger classification');f=QFormLayout(d)
            f.addRow(QLabel(row[0]+' | Tally group: '+str(row[1])+' | current: '+str(row[2])))
            cat=QComboBox();cat.addItems(MIS_CATS);cat.setCurrentText(row[2]);f.addRow('Management category',cat)
            same=QCheckBox('Apply to all ledgers with this exact Tally group');f.addRow(same)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);f.addRow(bb)
            def save():
                targets=[r[0] for r in self.m['tables']['Ledger mapping']['rows'] if r[1]==row[1]] if same.isChecked() and row[1] else [row[0]]
                if QMessageBox.question(d,'Confirm mapping',f'Apply {cat.currentText()} to {len(targets)} ledger(s) for this snapshot?')!=QMessageBox.StandardButton.Yes:return
                cfg.setdefault('mapping',{}).update({n:cat.currentText() for n in targets});d.accept();self._store_config(cfg,'MIS ledger mapping updated')
            bb.accepted.connect(save);bb.rejected.connect(d.reject);d.exec()

        def compare_period(self):
            s=self.v.db.execute('SELECT company,start,end FROM snapshots WHERE id=?',(self.m['snapshot'],)).fetchone()
            options=list(self.v.db.execute('SELECT id,start,end,created FROM snapshots WHERE company=? AND id<>? ORDER BY created DESC',(s[0],self.m['snapshot'])))
            sid=self._choose('Compare reporting periods',[(r[0],f'{r[1]} to {r[2]} | {r[3][:19]}') for r in options])
            other=mis_model(self.v.db,sid);a={r[0]:mis_num(r[1]) for r in self.m['tables']['Executive summary']['rows']};b={r[0]:mis_num(r[1]) for r in other['tables']['Executive summary']['rows']}
            rows=[[k,amount(v),amount(b.get(k)),amount(mis_sub(v,b.get(k))),amount(mis_div(mis_sub(v,b.get(k)),b.get(k),100))] for k,v in a.items()]
            self.m['tables']['Period comparison']={'headers':['Measure','Current period','Comparison period','Variance','Variance %'],'rows':rows};self._navigate('Period comparison');self.status_label.setText('Comparison: '+other['period']+' | Unequal period lengths are not normalised.')

        def adjustment_dialog(self):
            choice=QMessageBox.question(self,'Management adjustments','Yes: create a new adjustment draft. No: approve the selected adjustment. Cancel: return.',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No|QMessageBox.StandardButton.Cancel)
            if choice==QMessageBox.StandardButton.Cancel:return
            sid=self.m['snapshot']
            if choice==QMessageBox.StandardButton.Yes:
                fields=[]
                for label,initial in [('Description',''),('Supporting source / calculation basis',''),('Expected expense INR',''),('Exact underlying Tally expense ledger name','')]:fields.append((label,self._ask_text('New management adjustment',label,initial)))
                vals=[x[1] for x in fields]
                if not vals[0].strip() or not vals[1].strip() or mis_num(vals[2]) is None:raise ValueError('Description, basis and expected expense are required.')
                matches=[r for r in self.m['tables'].get('Private income expense ledger detail',self.m['tables'].get('Income and expenses',{})).get('rows',[]) if r[1]==vals[3] and r[0] in ('Direct costs','Operating expenses','Depreciation','Finance costs','Tax expense')]
                if len(matches)!=1 or mis_num(matches[0][2]) is None:raise ValueError('Choose an exact expense ledger with an available imported period amount.')
                vals[1]+=' | Actual from Tally ledger: '+vals[3];vals[3]=amount(mis_num(matches[0][2]));aid=uuid.uuid4().hex
                with self.v.transaction() as db:db.execute('INSERT INTO adjustments VALUES(?,?,?,?,?,?,?,?,?)',(aid,sid,*vals,'Pending','Pending',now()));self.v.log('adjustment_draft',aid)
            else:
                row=self._selected_row();aid=row[0];ca=self._ask_text('Record independent approvals','CA approval evidence/reference (enter PENDING if not approved)');mg=self._ask_text('Record independent approvals','Management approval evidence/reference (enter PENDING if not approved)')
                if QMessageBox.question(self,'Confirm approval evidence','Only record approvals actually obtained. Continue?')!=QMessageBox.StandardButton.Yes:return
                with self.v.transaction() as db:db.execute('UPDATE adjustments SET ca=?,management=? WHERE id=? AND snapshot=?',(ca,mg,aid,sid));self.v.log('adjustment_approval_evidence',aid)
            self._load_snapshot(sid)

        def head_layout_dialog(self):
            sid=self.m['snapshot'];layout=head_get(self.v.db,sid,'layout');layout.setdefault('merges',{});layout.setdefault('custom',{})
            heads={r[0]:r for r in self.m['tables'].get('Head budget inputs',{}).get('rows',[])}
            d=QDialog(self);d.setWindowTitle('P&L reporting head layout');d.resize(900,620);v=QVBoxLayout(d)
            v.addWidget(QLabel('Merge only heads within the same original Tally category. This changes presentation only; actuals remain unchanged and budgets stay attached to original heads.'))
            table=QTableWidget(0,3);table.setHorizontalHeaderLabels(['Reporting head','Original Tally category','Underlying heads']);table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows);table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection);table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.ResizeToContents);table.horizontalHeader().setSectionResizeMode(2,QHeaderView.ResizeMode.Stretch);v.addWidget(table)
            def redraw():
                table.setRowCount(0);used=set()
                for k,val in layout['merges'].items():
                    ids=[i for i in val['members'] if i in heads];used.update(ids)
                    if ids:
                        r=table.rowCount();table.insertRow(r);table.setItem(r,0,QTableWidgetItem(val['name']));table.setItem(r,1,QTableWidgetItem(heads[ids[0]][2]));table.setItem(r,2,QTableWidgetItem(', '.join(heads[i][1] for i in ids)));table.item(r,0).setData(Qt.ItemDataRole.UserRole,k)
                for k,row in heads.items():
                    if k not in used and row[2]!='Inventory':
                        r=table.rowCount();table.insertRow(r);table.setItem(r,0,QTableWidgetItem(row[1]));table.setItem(r,1,QTableWidgetItem(row[2]));table.setItem(r,2,QTableWidgetItem(row[3]));table.item(r,0).setData(Qt.ItemDataRole.UserRole,k)
            def selected_keys():return [table.item(i,0).data(Qt.ItemDataRole.UserRole) for i in sorted({x.row() for x in table.selectedIndexes()})]
            rowbtn=QHBoxLayout();merge=QPushButton('Merge selected');split=QPushButton('Demerge selected');add=QPushButton('Add budget-only head');save=QPushButton('Save layout');save.setObjectName('Primary')
            def do_merge():
                sel=selected_keys()
                if len(sel)<2:raise ValueError('Select at least two reporting heads.')
                ids=[]
                for k in sel:ids.extend(layout['merges'].get(k,{}).get('members',[k]))
                ids=list(dict.fromkeys(i for i in ids if i in heads))
                if len(ids)<2 or len({heads[i][2] for i in ids})!=1:raise ValueError('Select heads within one original Tally category.')
                name=self._ask_text('Merge heads','Name for combined reporting head')
                for k in sel:layout['merges'].pop(k,None)
                layout['merges']['merge:'+uuid.uuid4().hex]={'name':name,'members':ids};redraw()
            def do_split():
                for k in selected_keys():layout['merges'].pop(k,None)
                redraw()
            def do_add():
                name=self._ask_text('New P&L head','New budget-only income or expense head')
                if any(mis_norm(r[1])==mis_norm(name) for r in heads.values()):raise ValueError('A head with that name already exists.')
                cat,ok=QInputDialog.getItem(d,'Head category','Choose category:',HEAD_ORDER,5,False)
                if not ok:return
                k='custom:'+uuid.uuid4().hex;layout['custom'][k]={'name':name,'category':cat};heads[k]=[k,name,cat,'FIMS budget only',None,'Budget only'];redraw()
            def do_save():
                payload=json.dumps(layout,ensure_ascii=False,allow_nan=False);k=head_key(self.v.db,sid,'layout')
                with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',(k,payload));self.v.log('head_layout_saved',sid)
                d.accept();self._load_snapshot(sid)
            merge.clicked.connect(lambda:self._guard_ui(do_merge));split.clicked.connect(lambda:self._guard_ui(do_split));add.clicked.connect(lambda:self._guard_ui(do_add));save.clicked.connect(lambda:self._guard_ui(do_save))
            for b in (merge,split,add,save):rowbtn.addWidget(b)
            v.addLayout(rowbtn);bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);bb.rejected.connect(d.reject);bb.accepted.connect(d.accept);v.addWidget(bb);redraw();d.exec()

        def _guard_ui(self, fn):
            try:fn()
            except ExtractionCancelled:return
            except Exception as exc:QMessageBox.warning(self,'FIMS',str(exc))

        def head_budget_dialog(self, monthly_mode=False):
            sid=self.m['snapshot'];kind='monthly' if monthly_mode else 'budget';old=head_get(self.v.db,sid,kind)
            heads=self.m['tables'].get('Head budget inputs',{}).get('rows',[]);dt=datetime.date.fromisoformat(self.m['period'][:10]);fy=dt.year if dt.month>=4 else dt.year-1
            months=[f'{fy+(i>=9)}-{(i+3)%12+1:02d}' for i in range(12)]
            cols=['Original head','Category','Actual for selected period']+(months if monthly_mode else ['Budget'])
            d=QDialog(self);d.setWindowTitle('Private P&L head budgets');d.resize(1200,700);v=QVBoxLayout(d)
            v.addWidget(QLabel('Actuals are read-only from Tally. Enter INR, including explicit zero; blank means not budgeted. Merged report budgets sum their original heads.'))
            table=QTableWidget(len(heads),len(cols));table.setHorizontalHeaderLabels(cols);table.horizontalHeader().setSectionResizeMode(0,QHeaderView.ResizeMode.Stretch)
            for i,r in enumerate(sorted(heads,key=lambda r:(r[2],r[1].casefold()))):
                k,n,c,_,actual,typ=r
                for j,val in enumerate([n,c,mis_indian(mis_num(actual))]):
                    cell=QTableWidgetItem(str(val));cell.setFlags(cell.flags() & ~Qt.ItemFlag.ItemIsEditable);table.setItem(i,j,cell)
                for j,mo in enumerate(months if monthly_mode else ['period'],3):
                    val=old.get(mo,{}).get(k,'') if monthly_mode else old.get(k,'')
                    table.setItem(i,j,QTableWidgetItem('' if val is None else str(val)))
            v.addWidget(table)
            save=QPushButton('Save budgets & recalculate');save.setObjectName('Primary');v.addWidget(save)
            def do_save():
                result=json.loads(json.dumps(old))
                for i,r in enumerate(sorted(heads,key=lambda r:(r[2],r[1].casefold()))):
                    k=r[0]
                    for j,mo in enumerate(months if monthly_mode else ['period'],3):
                        item=table.item(i,j);text=item.text().strip() if item else ''
                        target=result.setdefault(mo,{}) if monthly_mode else result
                        if not text:target.pop(k,None);continue
                        parsed=money(text.replace('₹','').replace('−','-').strip())
                        if parsed is None or abs(parsed)>D('1e20'):raise ValueError('Enter a finite INR amount for '+k)
                        target[k]=amount(parsed.quantize(D('.01')))
                payload=json.dumps(result,ensure_ascii=False,allow_nan=False);keyname=head_key(self.v.db,sid,kind)
                with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata(k,v) VALUES(?,?)',(keyname,payload));self.v.log('head_'+kind+'_saved',sid)
                d.accept();self._load_snapshot(sid)
            save.clicked.connect(lambda:self._guard_ui(do_save));d.exec()

        def _working_dialog(self, title, model):
            d=QDialog(self);d.setWindowTitle(title+' — confidential CA working');d.resize(1250,760);v=QVBoxLayout(d)
            tabs=QTabWidget();v.addWidget(tabs)
            for name,t in model.get('tables',{}).items():
                page=QWidget();pl=QVBoxLayout(page);table=QTableWidget(len(t.get('rows',[])),len(t.get('headers',[])));table.setHorizontalHeaderLabels(t.get('headers',[]));table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents);table.horizontalHeader().setStretchLastSection(True)
                for i,row in enumerate(t.get('rows',[])):
                    for j,val in enumerate(row):table.setItem(i,j,QTableWidgetItem(display(val)))
                pl.addWidget(table);tabs.addTab(page,name)
            btns=QHBoxLayout();export=QPushButton('Export complete internal working to Excel');export.setObjectName('Primary');close=QPushButton('Close');btns.addWidget(export);btns.addStretch(1);btns.addWidget(close);v.addLayout(btns)
            def save_xlsx():
                path,_=QFileDialog.getSaveFileName(d,'Save private working workbook','FIMS-internal-working.xlsx','Excel (*.xlsx)')
                if path:atomic(Path(path).with_suffix('.xlsx'),_base_xlsx(model));QMessageBox.information(d,'Internal working','Private Excel working exported. Keep it confidential.')
            export.clicked.connect(save_xlsx);close.clicked.connect(d.accept);d.exec()

        def open_selected_working(self):
            if not self.m or self.current_page not in WORKING_PAGES:raise ValueError('Select a financial measure, ratio, ledger or supported schedule first.')
            row=self._selected_row();model=working_model(self.v.db,self.m,self.current_page,row);self._working_dialog(str(row[0] if row else self.current_page),model)

        def drill_selected(self):
            row=self._selected_row();n=self.current_page;sid=self.m['snapshot']
            if n in ('Receivables','Payables','Ledger balances','Ledger reconciliation','Income and expenses'):
                ledger=row[0] if n!='Income and expenses' else row[1]
                data=list(self.v.db.execute('SELECT v.date,v.type,v.number,v.party,v.uid,e.amount FROM entries e JOIN vouchers v ON v.snapshot=e.snapshot AND v.uid=e.uid WHERE e.snapshot=? AND e.ledger=? ORDER BY v.date,v.uid',(sid,ledger)))
                return self._show_drill('Ledger: '+str(ledger),['Date','Type','Number','Party','Voucher ID','Signed amount'],data,4)
            if n in ('Vouchers','Sales and purchase vouchers','Cash flow vouchers'):
                uid=row[0] if n=='Vouchers' else row[5] if n=='Sales and purchase vouchers' else row[4]
                data=list(self.v.db.execute('SELECT ledger,amount FROM entries WHERE snapshot=? AND uid=?',(sid,uid)))
                return self._show_drill('Voucher '+str(uid),['Ledger','Signed amount'],data)
            if n in ('Sales','Purchases'):
                party=row[0];self._navigate('Sales and purchase vouchers')
                t=self.m['tables'].get('Sales and purchase vouchers',{});filtered=[r for r in t.get('rows',[]) if r[0]==n and r[4]==party]
                self.base_model.replace(t.get('headers',[]),filtered);return
            return self.open_selected_working()

        def _show_drill(self,title,headers,rows,uidcol=None):
            d=QDialog(self);d.setWindowTitle(title);d.resize(1050,650);v=QVBoxLayout(d);table=QTableWidget(min(len(rows),10000),len(headers));table.setHorizontalHeaderLabels(headers);table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents);table.horizontalHeader().setStretchLastSection(True)
            for i,row in enumerate(rows[:10000]):
                for j,val in enumerate(row):table.setItem(i,j,QTableWidgetItem(display(val)))
            v.addWidget(table)
            if len(rows)>10000:v.addWidget(QLabel(f'Showing first 10,000 of {len(rows):,} rows. Full data remains in the database.'))
            if uidcol is not None:
                def detail():
                    r=table.currentRow()
                    if r>=0:
                        uid=rows[r][uidcol];data=list(self.v.db.execute('SELECT ledger,amount FROM entries WHERE snapshot=? AND uid=?',(self.m['snapshot'],uid)));self._show_drill('Voucher '+str(uid),['Ledger','Signed amount'],data)
                table.doubleClicked.connect(detail)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);bb.rejected.connect(d.reject);bb.accepted.connect(d.accept);v.addWidget(bb);d.exec()

        def show_raw_reports(self):
            sid=self.m['snapshot'];rows=list(self.v.db.execute('SELECT kind,payload FROM raw WHERE snapshot=? ORDER BY kind',(sid,)))
            if not rows:raise ValueError('No original Tally XML is stored for this snapshot.')
            kind=self._choose('Original Tally report',[(r['kind'],r['kind']) for r in rows]);raw=next(r['payload'] for r in rows if r['kind']==kind)
            self.show_text('Original Tally XML — '+kind,xml_preview(raw))

        def load_demo(self):
            if self.busy:return
            if self.v.db.execute("SELECT 1 FROM snapshots WHERE source='Synthetic demonstration' LIMIT 1").fetchone():
                QMessageBox.information(self,'Demo','Demo records already exist in this session. Select them from the snapshot list.');return
            self._start_worker('Loading fictional demo records',lambda worker: capstone_demo(self.v),lambda sid: self._refresh_snapshots(sid))

        def show_performance(self):
            self.show_text('Session storage','RAM only. No performance or diagnostic files are recorded.')

        def export_report(self, only_pdf=False):
            if not self.m:raise ValueError('Select a session snapshot first.')
            if self.v.db.execute('SELECT 1 FROM ab_stale WHERE snapshot=?',(self.m['snapshot'],)).fetchone():raise ValueError('Selected data has a historical revision. Refresh exact period before exporting.')
            if QMessageBox.question(self,'Confidential report','Reports are unencrypted once exported. Save to authorised local storage only. Provisional limitations will be included. Continue?')!=QMessageBox.StandardButton.Yes:return
            m=dict(self.m);m['version']=uuid.uuid4().hex;m['generated']=now();m['client_scope']='summary';m=client_report(m)
            if not m['tables']:raise ValueError('No client report data is available.')
            formats=[('Interactive HTML','.html'),('Excel','.xlsx'),('PDF','.pdf'),('Word','.docx'),('PowerPoint','.pptx')]
            chosen=['.pdf'] if only_pdf else [ext for label,ext in formats if QMessageBox.question(self,'Select export format',f'Export as {label}?',QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes]
            if not chosen:return
            folder=QFileDialog.getExistingDirectory(self,'Choose destination folder for selected report formats')
            if not folder:return
            paths=[Path(folder)/('FIMS-MIS-'+m['version'][:8]+ext) for ext in chosen]
            def work(worker):
                failures=[];written=[]
                for target in paths:
                    try:
                        if target.suffix.lower()=='.html':atomic(target,mis_html(m))
                        else:export(m,target)
                        written.append(target.name)
                    except Exception as err:diagnostic('Export '+target.suffix,err,self.home);failures.append(target.suffix+': '+type(err).__name__)
                if not written:raise ValueError('No selected format could be exported: '+', '.join(failures))
                with self.v.transaction() as db:db.execute('INSERT INTO reports VALUES(?,?,?,?)',(m['version'],m['snapshot'],m['generated'],json.dumps(m)));self.v.log('plaintext_MIS_export',m['version'])
                return written,failures
            def done(result):
                written,failures=result;QMessageBox.information(self,'FIMS export','Saved: '+', '.join(written)+(('\nSome formats failed: '+', '.join(failures)) if failures else ''))
            self._start_worker('Exporting MIS reports',work,done)

        def preview_report(self):
            if not self.m:raise ValueError('Select a session snapshot first.')
            model=client_report(self.m);txt='\n\n'.join(n+'\n'+'\n'.join(lines) for n,lines in report_sections(model))
            d=QDialog(self);d.setWindowTitle('Management MIS print preview');d.resize(1050,720);v=QVBoxLayout(d)
            t=QPlainTextEdit();t.setReadOnly(True);t.setPlainText(txt);v.addWidget(t)
            row=QHBoxLayout();pdf=QPushButton('Export PDF for printing');pdf.setObjectName('Primary');close=QPushButton('Close');row.addWidget(pdf);row.addStretch(1);row.addWidget(close);v.addLayout(row)
            pdf.clicked.connect(lambda:(d.accept(),self.export_report(True)));close.clicked.connect(d.accept);d.exec()

        def monthly_dialog(self):
            if self.busy or not self.m:raise ValueError('Select a session company snapshot first.')
            company=self.m['company'];end=self.m['period'][-10:];dt=datetime.date.fromisoformat(end);default=end[:7] if dt.day==calendar.monthrange(dt.year,dt.month)[1] else month_shift(end[:7],-1)
            d=QDialog(self);d.setWindowTitle('Monthly / custom-period client MIS');d.resize(760,650);v=QVBoxLayout(d)
            v.addWidget(QLabel(company+' | Comparative client MIS'))
            form=QFormLayout();month=QLineEdit(default);form.addRow('Report month (YYYY-MM)',month)
            status=QLabel();status.setWordWrap(True);form.addRow('Saved coverage',status)
            mode=QComboBox();mode.addItems(['Uniform FIFO transaction-date ageing','Verified due-date ageing (CSV)']);form.addRow('Ageing method',mode)
            include=QCheckBox('Include party names in supporting ageing');include.setChecked(True);form.addRow(include)
            auto=QCheckBox('Automatically fetch missing comparison periods, YTD and FIFO history');auto.setChecked(True);form.addRow(auto)
            v.addLayout(form)
            def refresh_status():
                try:
                    mm=month.text().strip();a,b=month_bounds(mm);lines=[]
                    for x in [mm,month_shift(mm,-1),month_shift(mm,-12)]:
                        _,ee=month_bounds(x);lines.append(x+' — '+('exact Tally snapshot available' if month_snapshot(self.v.db,company,x) else 'exact snapshot missing')+' | '+('FIFO history available' if fifo_snapshot(self.v.db,company,ee) else 'FIFO history missing')+' | '+('due-date CSV available' if monthly_meta(self.v.db,company,'ageing',ee) is not None else 'no due-date CSV'))
                    au=audited_latest(self.v.db,company,a);lines.append('Audited reference: '+(au['start']+' to '+au['end'] if au else 'not supplied'));status.setText('\n'.join(lines))
                except Exception as exc:status.setText(str(exc))
            month.textChanged.connect(refresh_status);refresh_status()
            row=QHBoxLayout();notes_btn=QPushButton('Edit P&L notes');comments_btn=QPushButton('Edit CA / management comments');age_btn=QPushButton('Import ageing CSV');template_btn=QPushButton('CSV template');audit_btn=QPushButton('Audited PDF');row.addWidget(notes_btn);row.addWidget(comments_btn);v.addLayout(row)
            row2=QHBoxLayout();row2.addWidget(age_btn);row2.addWidget(template_btn);row2.addWidget(audit_btn);v.addLayout(row2)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Close);v.addWidget(bb);bb.rejected.connect(d.reject);bb.accepted.connect(d.accept)
            def edit_notes():
                mm=month.text().strip();month_bounds(mm)
                if QMessageBox.question(d,'P&L notes period','Edit notes for a custom reporting period instead of the selected month?')==QMessageBox.StandardButton.Yes:
                    aa,bbdate=self._period_dialog('P&L notes custom period',month_bounds(mm)[0],month_bounds(mm)[1]);mm=aa+' to '+bbdate
                key=monthly_key(company,'pnl_notes',mm);saved=monthly_meta(self.v.db,company,'pnl_notes',mm) or {};current=saved.get('text','') if isinstance(saved,dict) else str(saved)
                ed=QDialog(d);ed.setWindowTitle('P&L notes — '+mm);ed.resize(700,450);el=QVBoxLayout(ed);el.addWidget(QLabel('Notes appear immediately below the comparative P&L summary on the first page. They do not change financial calculations.'))
                text=QPlainTextEdit();text.setPlainText(current);el.addWidget(text);buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);el.addWidget(buttons)
                def save():
                    val=text.toPlainText().strip()
                    if len(val)>20000:raise ValueError('Maximum 20,000 characters for P&L notes.')
                    with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(key,json.dumps({'text':val,'updated':now()},ensure_ascii=False)));self.v.log('client_report_pnl_notes_saved',company+' '+mm)
                    ed.accept();QMessageBox.information(d,'P&L notes','Notes saved for '+mm+'.')
                buttons.accepted.connect(lambda:self._guard_ui(save));buttons.rejected.connect(ed.reject);ed.exec();refresh_status()
            def edit_comments():
                mm=month.text().strip();month_bounds(mm);saved=monthly_meta(self.v.db,company,'comments',mm) or {}
                ed=QDialog(d);ed.setWindowTitle('CA / management comments — '+mm);ed.resize(720,540);el=QVBoxLayout(ed);fields={}
                for k,title in [('ca','CA observations (client-facing)'),('management','Management response / comments (client-facing)')]:
                    el.addWidget(QLabel(title));t=QPlainTextEdit();t.setPlainText(saved.get(k,''));el.addWidget(t);fields[k]=t
                buttons=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);el.addWidget(buttons)
                def save():
                    vals={k:t.toPlainText().strip() for k,t in fields.items()}
                    if any(len(x)>20000 for x in vals.values()):raise ValueError('Maximum 20,000 characters per comments field.')
                    vals['updated']=now();key=monthly_key(company,'comments',mm)
                    with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(key,json.dumps(vals,ensure_ascii=False)));self.v.log('client_report_comments_saved',company+' '+mm)
                    ed.accept()
                buttons.accepted.connect(lambda:self._guard_ui(save));buttons.rejected.connect(ed.reject);ed.exec();refresh_status()
            def import_age():
                path,_=QFileDialog.getOpenFileName(d,'Verified Tally bill-wise outstanding CSV','','CSV (*.csv)')
                if not path:return
                records=parse_bill_csv(path);_,ee=month_bounds(month.text().strip())
                if QMessageBox.question(d,'Verify ageing scope',f'Confirm {company}, as at {ee}, complete open bills for both debtors and creditors. Amounts are positive outstanding INR, not invoice amounts. {len(records)} nonzero bills. Confirm both sides are represented?')!=QMessageBox.StandardButton.Yes:return
                with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'ageing',ee),json.dumps({'rows':records,'source_hash':digest(Path(path).read_bytes()),'confirmed':now()})));self.v.log('verified_ageing_import',company+' '+ee)
                refresh_status()
            def make_template():
                path,_=QFileDialog.getSaveFileName(d,'Save ageing CSV template','Tally-ageing-template.csv','CSV (*.csv)')
                if path:atomic(path,b'side,party,bill,due_date,outstanding\n')
            def import_audit():
                path,_=QFileDialog.getOpenFileName(d,'Audited financial statements PDF','','PDF (*.pdf)')
                if not path:return
                if not Path(path).read_bytes().startswith(b'%PDF-'):raise ValueError('Invalid PDF file.')
                text=audit_pdf_text(path);self.audit_entry_dialog(d,company,path,text,refresh_status)
            notes_btn.clicked.connect(lambda:self._guard_ui(edit_notes));comments_btn.clicked.connect(lambda:self._guard_ui(edit_comments));age_btn.clicked.connect(lambda:self._guard_ui(import_age));template_btn.clicked.connect(make_template);audit_btn.clicked.connect(lambda:self._guard_ui(import_audit))
            def export_month():
                mm=month.text().strip();a,b=month_bounds(mm)
                if datetime.date.fromisoformat(b)>datetime.date.today():raise ValueError('Choose a completed month; partial months are not comparable.')
                path,_=QFileDialog.getSaveFileName(d,'Export interactive monthly MIS',f'FIMS-monthly-{mm}.html','HTML (*.html)')
                if not path:return
                p=Path(path).with_suffix('.html');fifo=mode.currentIndex()==0;periods=report_fetch_plan(self.v.db,company,mm,fifo) if auto.isChecked() else []
                if periods:
                    lines='\n'.join(x+' to '+y for x,y in periods)
                    answer=QMessageBox.question(d,'Read-only comparative extraction',f'{len(periods)} exact or supporting periods are missing:\n{lines}\n\nFetch these periods from the registered Tally sources before export?')
                    if answer!=QMessageBox.StandardButton.Yes:periods=[]
                include_parties=include.isChecked();age_mode='fifo' if fifo else 'due';d.accept()
                def build_report(worker=None):
                    payload=comparative_html(self.v.db,company,mm,include_parties=include_parties,ageing_mode=age_mode)
                    _archive(self.v,company,mm,payload);atomic(p,payload);return str(p)
                if periods:
                    connector=self._start_connector();verify=self.verify_check.isChecked()
                    def work(worker):self._fetch_periods_in_worker(worker,company,periods,connector,verify);return build_report(worker)
                    self._start_worker('Fetching comparative history and generating client MIS',work,lambda out:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).resolve()))),connector)
                else:
                    def work(worker):return build_report(worker)
                    self._start_worker('Generating interactive monthly client MIS',work,lambda out:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).resolve()))))
            export_btn=QPushButton('Generate interactive monthly HTML');export_btn.setObjectName('Primary');export_btn.clicked.connect(lambda:self._guard_ui(export_month));v.addWidget(export_btn)
            def custom_report():
                a,b=self._period_dialog('Custom-period client MIS',self.m['period'].split(' to ')[0],self.m['period'].split(' to ')[1])
                if datetime.date.fromisoformat(b)>datetime.date.today():raise ValueError('Choose a completed reporting period; future dates are not supported.')
                if client_fy(a)!=client_fy(b):raise ValueError('A custom-period client MIS must remain within one financial year. Import and report each financial year separately; cross-FY P&L and continuous FIFO are not automatically combined.')
                fifo=mode.currentIndex()==0;periods=custom_fetch_plan(self.v.db,company,a,b,fifo) if auto.isChecked() else []
                path,_=QFileDialog.getSaveFileName(d,'Export custom-period MIS',f'FIMS-{a}-to-{b}.html','HTML (*.html)')
                if not path:return
                p=Path(path).with_suffix('.html');include_parties=include.isChecked();age_mode='fifo' if fifo else 'due';d.accept()
                def build(worker=None):
                    payload=comparative_html(self.v.db,company,b[:7],include_parties=include_parties,ageing_mode=age_mode,period=(a,b));_archive(self.v,company,a+' to '+b,payload);atomic(p,payload);return str(p)
                if periods:
                    connector=self._start_connector();verify=self.verify_check.isChecked()
                    def work(worker):self._fetch_periods_in_worker(worker,company,periods,connector,verify);return build(worker)
                    self._start_worker('Fetching custom-period history and generating MIS',work,lambda out:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).resolve()))),connector)
                else:self._start_worker('Generating custom-period MIS',lambda worker:build(worker),lambda out:QDesktopServices.openUrl(QUrl.fromLocalFile(str(Path(out).resolve()))))
            custom_btn=QPushButton('Generate custom-period HTML');custom_btn.clicked.connect(lambda:self._guard_ui(custom_report));v.addWidget(custom_btn)
            d.exec()

        def _fetch_periods_in_worker(self, worker, workspace, periods, connector, verify):
            periods, split_notes = expand_registered_periods(self.v.db,workspace,periods)
            for note in split_notes:worker.progress.emit(note)
            c=connector
            c.progress=worker.progress.emit
            for i,(a,b) in enumerate(periods,1):
                c.check_cancel();worker.progress.emit(f'Period {i}/{len(periods)} | {a} to {b}')
                src=source_for(self.v.db,workspace,a,b);actual=src['company'] if src else workspace
                worker.progress.emit('Discovering current Tally company for '+a+' to '+b)
                c._discovered=c.companies('Preflight')
                if actual not in c._discovered:raise ValueError('Tally company '+actual+' is not currently open. Open that financial-year company and retry the remaining periods.')
                raw=c.extract(actual,a,b,verify=verify,review=lambda title,label,detail:worker.ask_review('report',(title,label,detail)))
                plan=prepare_snapshot(raw,a,b,progress=worker.progress.emit,cancel=c.check_cancel)
                decisions=worker.ask_review('records',plan['groups']) if plan['groups'] else {}
                if decisions is None:raise ExtractionCancelled('Accounting exception review cancelled; no incomplete period saved.')
                sid=load_snapshot(self.v,workspace,a,b,raw,plan=plan,decisions=decisions,release_buffers=True)
                worker.progress.emit('Saved period '+a+' to '+b+' | '+sid[:8])

        def audit_entry_dialog(self,parent,company,path,text,refresh):
            d=QDialog(parent);d.setWindowTitle('Verify audited statement figures');d.resize(1100,760);root=QVBoxLayout(d)
            dateform=QFormLayout();dt=datetime.date.fromisoformat(self.m['period'][-10:]);fy=dt.year if dt.month>=4 else dt.year-1;a=QLineEdit(f'{fy-1}-04-01');b=QLineEdit(f'{fy}-03-31');dateform.addRow('Period start',a);dateform.addRow('Period end',b);root.addLayout(dateform)
            splitter=QSplitter();left=QScrollArea();left.setWidgetResizable(True);body=QWidget();form=QFormLayout(body);fields={};ratios={}
            specs=_AUDIT_PL+_MONTH_BS+[(k,n,l) for k,n,l in _BS_DETAIL if k not in {z[0] for z in _MONTH_BS} and k!='funds_total']+[(k,n,l) for k,n,l in _ANNUAL_LINES if k not in {z[0] for z in _AUDIT_PL+_MONTH_BS}]
            for k,n,_ in specs:
                w=QLineEdit();fields[k]=w;form.addRow(n,w)
            form.addRow(QLabel('Optional audited ratios'))
            for cat,k,n in _CLIENT_PRIMARY:
                w=QLineEdit();ratios[k]=w;form.addRow(n,w)
            left.setWidget(body);right=QPlainTextEdit();right.setReadOnly(True);right.setPlainText(text or 'PDF text extraction unavailable. Open the original PDF and transcribe verified values on the left.');splitter.addWidget(left);splitter.addWidget(right);root.addWidget(splitter)
            bb=QDialogButtonBox(QDialogButtonBox.StandardButton.Save|QDialogButtonBox.StandardButton.Cancel);root.addWidget(bb)
            def save():
                aa=datetime.date.fromisoformat(a.text().strip()).isoformat();bbdate=datetime.date.fromisoformat(b.text().strip()).isoformat()
                if aa>bbdate:raise ValueError('Invalid audited period.')
                def parse_fields(ff):
                    out={}
                    for k,w in ff.items():
                        val=w.text().strip()
                        if val:
                            x=month_number(val.replace(',',''))
                            if x is None:raise ValueError('Invalid audited amount for '+k)
                            out[k]=str(x)
                    return out
                vals=parse_fields(fields);rat=parse_fields(ratios)
                if not vals and not rat:raise ValueError('Enter at least one verified value.')
                if QMessageBox.question(d,'Confirm audited reference',f'Confirm these audited statements belong to {company}, {aa} to {bbdate}, and all entered values were checked against the PDF. Tally actuals are unchanged.')!=QMessageBox.StandardButton.Yes:return
                record={'company':company,'start':aa,'end':bbdate,'values':vals,'ratios':rat,'source_hash':digest(Path(path).read_bytes()),'source_name':Path(path).name,'confirmed':now()}
                with self.v.transaction() as db:db.execute('INSERT OR REPLACE INTO metadata VALUES(?,?)',(monthly_key(company,'audit',bbdate),json.dumps(record)));self.v.log('audited_reference_verified',company+' '+bbdate)
                d.accept();refresh()
            bb.accepted.connect(lambda:self._guard_ui(save));bb.rejected.connect(d.reject);d.exec()

        def export_report_notes(self):
            if not self.m:raise ValueError('Select a snapshot first.')
            self.monthly_dialog()

        def lock_session(self):
            return  # No password prompt in the session edition.

        def _guard_ui(self, fn):
            try: return fn()
            except ExtractionCancelled:return None
            except Exception as exc:
                diagnostic('Qt UI action',exc,self.home);QMessageBox.warning(self,'FIMS',str(exc));return None

        def closeEvent(self,event):
            if self.busy:
                QMessageBox.warning(self,'FIMS','Finish or cancel the current operation before closing.')
                event.ignore();return
            if QMessageBox.question(self,'End session','All imported records, settings and report history in memory will be discarded. Explicitly exported files are not deleted. Close?') != QMessageBox.StandardButton.Yes:
                event.ignore();return
            self.v.close();event.accept()

    # Add small convenience handlers after the class body to keep Qt callbacks
    # centralised and exception-safe.
    def _open_working_or_action(self):
        try:
            if self.current_page in WORKING_PAGES:self.open_selected_working()
            else:self.run_page_action()
        except ExtractionCancelled:return
        except Exception as exc:diagnostic('Qt action',exc,self.home);QMessageBox.warning(self,'FIMS',str(exc))

    MainWindow.open_selected_working = MainWindow.open_selected_working

    def _install_callback_guards(window):
        # Avoid uncaught slot exceptions terminating the Qt event loop.
        app = QApplication.instance()
        old = sys.excepthook
        def hook(tp, value, tb):
            diagnostic('Uncaught Qt callback', value, home)
            try: QMessageBox.critical(window,'FIMS',f'{tp.__name__}: {value}\n\nExisting session records remain in memory until exit.')
            except Exception: pass
            old(tp,value,tb)
        sys.excepthook = hook

    def _open_initial_database(app):
        return Vault()

    def _run_child():
        app=QApplication.instance() or QApplication(sys.argv)
        app.setApplicationName('FIMS Capstone'); app.setOrganizationName('AICA Capstone')
        app.setFont(QFont('Segoe UI',10))
        v=_open_initial_database(app)
        try:
            window=MainWindow(v,home)
            _install_callback_guards(window)
            window.showMaximized()
            return app.exec()
        finally:
            v.close()

    return _run_child()


def main():
    if '--self-test' in sys.argv:
        return capstone_self_test()
    try:
        return run_qt()
    except Exception as exc:
        _native_message('FIMS startup error',str(exc),0x10)
        return 1


def capstone_demo(vault):
    """Fictional, balanced accounting example. No real organization or transactions."""
    start,end='2025-04-01','2025-04-30'
    raw=ExtractionResult();raw.verification='single-pass'
    def pack(kind,items):
        root=E.Element('ENVELOPE');data=E.SubElement(root,'DATA')
        for tag,fields in items:
            node=E.SubElement(data,tag)
            for key,value in fields.items():E.SubElement(node,key).text=str(value)
        raw[kind]=E.tostring(root,encoding='utf-8')
    ledger_data=[('Demo Capital','Capital Account',100000,100000),('Demo Bank','Bank Accounts',-100000,-110000),('Demo Sales','Sales Accounts',0,50000),('Demo Purchases','Purchase Accounts',0,-25000),('Demo Rent','Indirect Expenses',0,-5000),('Demo Customer A','Sundry Debtors',0,-10000)]
    pack('groups',[('GROUP',{'NAME':g,'PARENT':'Primary'}) for g in sorted({r[1] for r in ledger_data})])
    pack('ledgers',[('LEDGER',{'NAME':n,'PARENT':g,'OPENINGBALANCE':o,'CLOSINGBALANCE':c}) for n,g,o,c in ledger_data])
    root=E.Element('ENVELOPE');data=E.SubElement(root,'DATA')
    for i,(typ,party,entries) in enumerate([
        ('Sales','Demo Customer A',[('Demo Customer A',-50000),('Demo Sales',50000)]),
        ('Receipt','Demo Customer A',[('Demo Bank',-40000),('Demo Customer A',40000)]),
        ('Purchase','Demo Bank',[('Demo Purchases',-25000),('Demo Bank',25000)]),
        ('Payment','Demo Bank',[('Demo Rent',-5000),('Demo Bank',5000)])],1):
        node=E.SubElement(data,'VOUCHER')
        for k,v in {'GUID':f'DEMO-{i}','DATE':f'202504{5*i:02d}','VOUCHERTYPENAME':typ,'VOUCHERNUMBER':f'DEMO-{i:03d}','PARTYLEDGERNAME':party,'NARRATION':'Fictional transaction','ISCANCELLED':'No','ISOPTIONAL':'No'}.items():E.SubElement(node,k).text=v
        for ledger,amt in entries:
            e=E.SubElement(node,'ALLLEDGERENTRIES.LIST');E.SubElement(e,'LEDGERNAME').text=ledger;E.SubElement(e,'AMOUNT').text=str(amt)
    raw['vouchers']=E.tostring(root,encoding='utf-8')
    pack('stock',[('STOCKITEM',{'NAME':'Demo Product A','PARENT':'Primary','CLOSINGBALANCE':'0','CLOSINGVALUE':'0','OPENINGVALUE':'0'})])
    # Native Tally statements are intentionally not fabricated: report coverage is limited.
    raw.unavailable={k:'Synthetic demonstration: native Tally statement not supplied' for k in Connector.KINDS if k not in raw}
    plan=prepare_snapshot(raw,start,end)
    decisions={k:'accept' for k in plan['groups']}
    return load_snapshot(vault,'Fictional Demo Company',start,end,raw,source='Synthetic demonstration',plan=plan,decisions=decisions)

def capstone_self_test():
    """Exercise the session engine without Qt, Tally, credentials or file writes."""
    v=Vault()
    try:
        assert v.db.execute('PRAGMA database_list').fetchone()[2]==''
        assert v.db.execute('PRAGMA temp_store').fetchone()[0]==2
        sid=capstone_demo(v)
        assert v.db.execute('SELECT count(*) FROM vouchers').fetchone()[0]==4
        assert sum(D(r[0]) for r in v.db.execute('SELECT closing FROM ledgers'))==0
        m=cached_mis(v,sid)
        assert m['company']=='Fictional Demo Company'
        assert 'Profit and loss' in m['tables']
        figures={row[0]:row[1] for row in m['tables']['Executive summary']['rows']}
        assert D(figures['Net sales'])==50000 and D(figures['Gross profit'])==25000
        assert D(figures['Adjusted management profit'])==20000
        assert D(figures['Total assets'])==120000
        assert scenario(100,60,20)['Scenario profit']==20
        report=client_report(m)
        assert mis_html(report).startswith(b'<!doctype')
        assert pdf_bytes(report).startswith(b'%PDF')
        for builder in (docx_bytes,xlsx_bytes,pptx_bytes):
            with zipfile.ZipFile(io.BytesIO(builder(report))) as z:assert z.testzip() is None
        assert b'Fictional Demo Company' in comparative_html(v.db,m['company'],'2025-04')
        try:
            with v.transaction() as db:
                db.execute("INSERT INTO metadata VALUES('rollback-test','1')")
                raise ValueError('test rollback')
        except ValueError:pass
        assert not v.db.execute("SELECT 1 FROM metadata WHERE k='rollback-test'").fetchone()
        fresh=Vault()
        try:assert fresh.db.execute('SELECT count(*) FROM snapshots').fetchone()[0]==0
        finally:fresh.close()
        print('PASS: RAM-only database, synthetic import, financial totals, scenario, five export builders, comparative MIS, rollback and session isolation.')
        return 0
    finally:v.close()

if __name__ == '__main__':
    raise SystemExit(main())
