# -*- coding: utf-8 -*-
"""LEASE 360 | Ravisha Kariya | AICA Level 2 B125
Run with Python 3. Dependencies: openpyxl, python-docx, Pillow, pypdf, pypdfium2.
All application modules and the browser interface are included below.
"""
import types as _types, sys as _sys, base64 as _base64
def _module(name, source):
    # Preserve separate namespaces for the bundled local modules.
    m = _types.ModuleType(name)
    _sys.modules[name] = m
    exec(compile(source, name + ".py", "exec"), m.__dict__)


# ---- scope ----
_module("scope", r'''import json,time,secrets,base64,hashlib,sqlite3
from datetime import datetime
def init(d):
 d.executescript("""
 create table if not exists grants360(user text primary key, company text, areas text);
 create table if not exists vault(key text primary key,c text,area text,batch text,filename text,hash text,content blob,j text);
 create index if not exists lookup360 on vault(c,area,hash);
 create table if not exists batches(id text primary key,c text,area text,actor text,stamp text,started real,elapsed real,status text,summary text);
 create table if not exists revisions(c text,id text,j text,primary key(c,id));
 create table if not exists events(c text,area text,stamp text,actor text,action text,ref text,reason text,prev text,next text);
 """)
 # Existing databases keep only the first administrator as workspace owner.
 if not d.execute("select 1 from grants360 where company is null").fetchone():
  d.execute("insert or ignore into grants360 select name,NULL,'[]' from users where role='Administrator' order by rowid limit 1")
def stamp():return datetime.now().isoformat(timespec='seconds')
def record(d,c,area,user,action,ref,reason='',before=None,after=None):
 d.execute('insert into events values(?,?,?,?,?,?,?,?,?)',(c,area,stamp(),user,action,ref,reason,json.dumps(before,ensure_ascii=False),json.dumps(after,ensure_ascii=False)))
def allowed(area,areas):
 if areas and area not in areas:raise PermissionError('Outside your assigned area')
def getdoc(d,c,key,areas):
 r=d.execute('select area,filename,j,batch from vault where key=? and c=?',(key,c)).fetchone()
 if not r:raise ValueError('Source unavailable')
 allowed(r[0],areas);return r
def batch(d,c,k,areas):
 b=d.execute('select area,actor,started,status from batches where id=? and c=?',(k,c)).fetchone()
 if not b:raise ValueError('Batch unavailable')
 allowed(b[0],areas);return b
def handle(d,q,user,areas,role):
 op=q['op'];c=q['c'];k=q.get('batch','');write=role in ['Administrator','Accountant']
 if op=='events':
  rows=[]
  for a,*v in d.execute('select area,stamp,actor,action,ref,reason,prev,next from events where c=? order by rowid desc',(c,)):
   if (not areas or a in areas) and (not q.get('ref') or q['ref']==v[3]):rows.append(v)
   if len(rows)>=300:break
  return rows
 if op=='batches':
  return [b for b in d.execute('select id,area,actor,stamp,elapsed,status,summary from batches where c=? order by rowid desc',(c,)) if not areas or b[1] in areas]
 if op=='source':
  key=q['key'];r=getdoc(d,c,key,areas)
  data=d.execute('select content from vault where key=?',(key,)).fetchone()[0]
  return dict(data=base64.b64encode(data).decode(),name=r[1],item=json.loads(r[2]),area=r[0])
 if op=='listDocs':
  batch(d,c,k,areas)
  return [dict(key=key,name=name,area=a,**json.loads(j)) for key,name,a,j in d.execute('select key,filename,area,j from vault where c=? and batch=? order by rowid',(c,k))]
 if not write:raise PermissionError('Writer required')
 if op=='rejectDoc':
  r=getdoc(d,c,q['key'],areas);item=json.loads(r[2])
  if item.get('lease') or not q['reason'].strip():raise ValueError('Check decision')
  item.update(decision='Not a lease / '+q['reason'])
  record(d,c,r[0],user,'Marked unrelated',q['key'],q['reason'])
  d.execute('update vault set j=? where key=?',(json.dumps(item),q['key']));return True
 if op=='beginBatch':
  a=q['area'].strip();allowed(a,areas)
  if not a:raise ValueError('Assign the batch to an area')
  k='B-'+secrets.token_hex(5).upper()
  d.execute('insert into batches values(?,?,?,?,?,?,?,?,?)',(k,c,a,user,stamp(),time.time(),0,'Processing',''))
  return k
 b=batch(d,c,k,areas)
 if b[1]!=user or b[3]!='Processing':raise ValueError('Batch closed or assigned to another user')
 if op=='finishBatch':
  elapsed=round(max(0,time.time()-b[2]),2)
  d.execute('update batches set elapsed=?, status=?,summary=? where id=?',(elapsed,q['state'],q.get('summary',''),k))
  record(d,c,b[0],user,'Batch '+q['state'],k,q.get('summary',''))
  return elapsed
 if op=='putDoc':
  content=base64.b64decode(q['data']);h=hashlib.sha256(content).hexdigest()
  other=d.execute('select filename from vault where c=? and area=? and hash=?',(c,b[0],h)).fetchone()
  key=secrets.token_hex(16)
  info=dict(category=q['category'],reason=q['reason'],fields=q['fields'],language=q['language'],seconds=q['seconds'])
  if other and not q.get('retry'):
   info.update(category='Rejected',reason='Duplicate of '+other[0])
  d.execute('insert into vault values(?,?,?,?,?,?,?,?)',(key,c,b[0],k,q['name'],h,content,json.dumps(info)))
  record(d,c,b[0],user,'Intake / '+info['category'],key,info['reason'])
  return key
 raise ValueError('Unsupported action')
''')

# ---- rates ----
_module("rates", r'''import base64,json,re,math,sqlite3,secrets
from datetime import date
import scope

def init(d):
 d.execute('create table if not exists rates4(company text,id text,info text,letter blob,primary key(company,id))')
def check(ok,msg):
 if not ok:raise ValueError(msg)
def number(v):
 n=float(v);check(math.isfinite(n),'Invalid rate input');return n
def code(v):
 s=v.strip().upper();check(re.fullmatch('[A-Z]{3}',s),'Enter a three-letter currency');return s
def nominal(pct,basis):
 check(basis in ('Nominal','Effective'),'Specify annual rate convention')
 check(0<=pct<=100,'Annual rate outside model range')
 return round(1200*math.expm1(math.log1p(pct/100)/12) if basis=='Effective' else pct,12)
def rules(d,c):
 return [json.loads(row[0]) for row in d.execute('select info from rates4 where company=? order by rowid desc',(c,))]
def manage(d,c,q,actor,admin,areas):
 op=q['op']
 if op=='rates':return rules(d,c)
 if op=='quote':return choose(d,c,q['item'])
 if op=='letter':
  check(not areas,'Supporting files require company-wide access')
  v=d.execute('select letter from rates4 where company=? and id=?',(c,q['id'])).fetchone()
  check(v and v[0],'No attachment for this entry')
  return base64.b64encode(v[0]).decode()
 check(admin and not areas,'Company administrator required')
 if op=='retire':
  v=next(x for x in rules(d,c) if x['id']==q['id'])
  check(q['reason'].strip(),'Retirement reason required')
  v['retired']=True
  d.execute('update rates4 set info=? where company=? and id=?',(json.dumps(v),c,v['id']))
  scope.record(d,c,'',actor,'Retired IBR',v['id'],q['reason'],None,v);return True
 v=q['entry'];v['currency']=code(v['currency'])
 check(date.fromisoformat(v['from'])<=date.fromisoformat(v['until']),'Invalid effective dates')
 v['min'],v['max']=int(v['min']),int(v['max'])
 check(1<=v['min']<=v['max']<=1488,'Choose a term from 1 to 1488 months')
 for k in ['base','security','credit','other']:v[k]=number(v[k])
 check(0<=v['base']<=100,'Invalid base')
 v['adjusted']=round(v['base']+(v['security']+v['credit']+v['other'])/100,10)
 v['nominal']=nominal(v['adjusted'],v['basis'])
 check(v['reference'].strip() and v['profile'].strip(),'Supply comparable risk profile and source')
 v['profile']=v['profile'].strip()
 file=base64.b64decode(q.get('data',''),validate=True)
 check(not file or (len(file)<=12000000 and file.startswith(b'%PDF-')),'Use a PDF under 12 MB')
 v.update(id='IBR-'+secrets.token_hex(5),retired=False,creator=actor,created=scope.stamp(),attached=bool(file))
 d.execute('begin immediate')
 for old in rules(d,c):
  if old['retired'] or old['currency']!=v['currency'] or old['profile'].casefold()!=v['profile'].casefold():continue
  check(old['max']<v['min'] or v['max']<old['min'] or old['until']<v['from'] or v['until']<old['from'],'Conflicting profile, dates and term. Retire or split the existing band first.')
 d.execute('insert into rates4 values(?,?,?,?)',(c,v['id'],json.dumps(v),file))
 scope.record(d,c,'',actor,'Created IBR',v['id'],v['reference'],None,v)
 return v
def choose(d,c,x,registry=None):
 cur=code(x.get('currency','INR'))
 n=int(x['term'])+(int(x.get('renew') or 0) if x.get('include')=='Include' else 0)
 start=x['start'];day=x.get('rateDate') or start+'-01'
 check(date.fromisoformat(day).isoformat()[:7]==start,'Commencement day must fall within first month')
 a=dict(currency=cur,months=n,date=day,profile=x.get('profile','Standard').strip(),source='Exempt',nominal=0,basis='Nominal',adjusted=0)
 if x['kind'] in ['Short term','Low value']:return a
 implicit=x.get('implicitStatus','Review')
 check(implicit in ('Available','Unavailable'),'Confirm whether the implicit rate is readily determinable')
 if implicit=='Available':
  check(not x.get('overrideRate'),'Use the determinable implicit rate before considering the IBR')
  check(x.get('rateEvidence','').strip(),'Document the basis for the implicit rate')
  pct=number(x['implicitRate']);basis=x['inputBasis']
  a.update(source='Implicit',adjusted=pct,basis=basis,nominal=nominal(pct,basis),reference=x['rateEvidence'])
  return a
 matches=[v for v in (rules(d,c) if registry is None else registry) if not v['retired'] and v['currency']==cur and v['profile'].casefold()==a['profile'].casefold() and v['min']<=n<=v['max'] and v['from']<=day<=v['until']]
 if x.get('overrideRate') not in (None,''):
  check(x.get('rateEvidence','').strip(),'Provide the reason and evidence for the override')
  pct=number(x['overrideRate']);basis=x['inputBasis']
  a.update(source='Override',adjusted=pct,basis=basis,nominal=nominal(pct,basis),reference=x['rateEvidence'],benchmark=matches[0] if len(matches)==1 else None)
  return a
 check(len(matches)==1,'No unique IBR. Add a matching band or submit an evidenced override for approval.')
 a.update(matches[0]);a['source']='Master'
 return a
def assign(d,c,x,bulk,registry=None):
 cur=code(x.get('currency','INR'))
 x['currency']=cur
 if bulk and not x.get('implicitStatus') and x.get('kind')=='Recognised':
  # Legacy register migration. Imported rates are not a new IBR determination.
  check(x.get('rate') is not None,'Supply a rate or explicit selection inputs')
  x['selection']=dict(source='Imported • review',nominal=number(x['rate']),currency=cur)
  x['status']='Draft'
  return
 sel=choose(d,c,x,registry)
 if sel['source']=='Master':
  check(x.get('comparable') in (True,'Yes'),'Confirm comparability of term, security, value and economic environment')
 x['rate']=sel['nominal'];x['selection']=sel
 
def verify(d,c,x):
 old=x.get('selection',{})
 check(old.get('source') not in ('Imported • review',None),'Edit this lease to complete its rate assessment before approval')
 check(choose(d,c,x)==old,'Rate basis changed since preparation. Reassess and resubmit.')
''')

# ---- access ----
_module("access", r'''import rates
import scope
import sqlite3,secrets,hashlib,hmac,time,json,threading
from datetime import datetime
roles=['Administrator','Accountant','Reviewer','Approver','CFO','Auditor']
sessions={}
lock=threading.RLock()
def init_users(path):
 with sqlite3.connect(path) as d:
  d.execute('create table if not exists users(name text primary key,role text,salt blob,verifier blob,active integer)')
  scope.init(d)
  rates.init(d)
def derive(password,salt):
 return hashlib.pbkdf2_hmac('sha256',password.encode(),salt,600000)
def call(q,db,api):
 with lock,sqlite3.connect(db,timeout=15) as d:
  q.pop('accepted',None)
  op=q['op'];sid=q.get('sid','');c=q.get('c','')
  def log(event):
   d.execute('insert into audit values(?,?,?,?)',(c,datetime.now().isoformat(timespec='seconds'),event,'{}'))
  name=q.get('user','').strip().lower()
  pwd=q.get('pwd','')
  setup=d.execute('select count(*) from users').fetchone()[0]==0
  if op=='setup':return setup
  if op=='logout':sessions.pop(sid,None);return True
  if op=='login':
   if setup:
    d.execute('begin immediate')
    if d.execute('select count(*) from users').fetchone()[0]:raise ValueError('Sign in again')
    if not name or len(pwd)<8:raise ValueError('Enter a name and a password of at least 8 characters')
    salt=secrets.token_bytes(16)
    d.execute("insert into users values(?,?,?,?,1)",(name,roles[0],salt,derive(pwd,salt)))
    d.execute("insert into grants360 values(?,NULL,'[]')",(name,))
   u=d.execute('select role,salt,verifier from users where name=? and active=1',(name,)).fetchone()
   if not u or not hmac.compare_digest(derive(pwd,u[1]),u[2]):raise ValueError('Check login or account status')
   access=d.execute('select company,areas from grants360 where user=?',(name,)).fetchone()
   if not access:raise PermissionError('Ask the workspace owner to assign your company.')
   sid=secrets.token_urlsafe(32);sessions[sid]=(name,time.monotonic())
   return dict(sid=sid,name=name,role=u[0],areas=json.loads(access[1]),company=access[0],owner=access[0] is None)
  actor,at=sessions.get(sid,('',0))
  row=d.execute('select role from users where name=? and active=1',(actor,)).fetchone()
  if not row or time.monotonic()-at>3600:raise PermissionError('Sign in again')
  role=row[0];admin=role==roles[0];sessions[sid]=(actor,time.monotonic())
  def require(ok):
   if not ok:raise PermissionError('This action is unavailable for '+role)
  perm=d.execute('select company,areas from grants360 where user=?',(actor,)).fetchone()
  require(perm is not None)
  company,areas=perm[0],json.loads(perm[1])
  owner=company is None and admin
  if op=='me':return dict(name=actor,role=role,sid=sid,company=company,areas=areas,owner=owner)
  if not owner:
   require(bool(company) and (c==company or (not c and op in ('load','password'))))
   c=q['c']=company
  if op in ('rates','quote','addRate','retire','letter'):
   require(bool(d.execute('select 1 from companies where c=?',(c,)).fetchone()))
   return rates.manage(d,c,q,actor,admin,areas)
  if op in ['rejectDoc','beginBatch','finishBatch','putDoc','source','listDocs','batches','events']:
   return scope.handle(d,q,actor,areas,role)
  if op=='history' and not owner:raise PermissionError('Use scoped audit events')
  if op=='load':
   result=api(q)
   if not owner:
    result['companies']=[company];result['path']='Managed local storage'
    if areas:
     result['config'].pop('books',None)
     result['items']=[a for a in result['items'] if a['area'] in areas]
   pending=[]
   for j, in d.execute('select j from revisions where c=?',(c,)):
    a=json.loads(j)
    if not areas or a['area'] in areas:pending.append(a)
   result['pending']=pending
   return result
  if op=='report':
   rows=api(q)
   return [v for v in rows if not areas or v[1] in areas]
  if op=='users':
   require(owner);return d.execute('select u.name,u.role,u.active,g.company,g.areas from users u left join grants360 g on u.name=g.user order by u.name').fetchall()
  if op in ('user','disable','password'):
   if op=='password':
    name=actor
    salt,old=d.execute('select salt,verifier from users where name=?',(actor,)).fetchone()
    if not hmac.compare_digest(derive(q['old'],salt),old):raise ValueError('Incorrect current password')
   else:require(owner and name!=actor)
   if op=='disable':
    d.execute('update users set active=1-active where name=?',(name,))
   else:
    if not name or len(pwd)<8:raise ValueError('Enter a name and at least 8 password characters')
    salt=secrets.token_bytes(16)
    selected=role if op=='password' else q['role']
    require(selected in roles)
    if op=='user':
     target=q.get('company','');zones=list(dict.fromkeys(z.strip() for z in q.get('areas',[]) if z.strip()))
     require(bool(d.execute('select 1 from companies where c=?',(target,)).fetchone()))
     if selected=='Administrator' and zones:raise ValueError('Company administrators need the entire selected company')
     d.execute('insert or replace into grants360 values(?,?,?)',(name,target,json.dumps(zones)))
    d.execute('insert or replace into users values(?,?,?,?,1)',(name,selected,salt,derive(pwd,salt)))
   for k,(who,_) in list(sessions.items()):
    if who==name and k!=sid:sessions.pop(k,None)
   scope.record(d,c,'',actor,op,name,str(q.get('company',''))+' '+str(q.get('areas',[]))+' '+str(q.get('role','')))
   return True
  if op in ('backup','new','exit'):require(owner)
  if op=='config':require(admin and not areas)
  if op=='returnDraft':
   require(admin or role in ('Approver','Reviewer','CFO'))
   if not q['reason'].strip():raise ValueError('Give a reason')
   row=d.execute('select j from revisions where c=? and id=?',(c,q['id'])).fetchone()
   if not row:raise ValueError('No proposal')
   item=json.loads(row[0]);scope.allowed(item['area'],areas);require(item.get('maker')!=actor)
   if item!=q['snapshot']:raise ValueError('Changed since opening')
   scope.record(d,c,item['area'],actor,'Declined revision',q['id'],q['reason'],item)
   d.execute('delete from revisions where c=? and id=?',(c,q['id']));return True
  if op in ('read','scan','analyze','parseBulk'):require(admin or role=='Accountant')
  if op=='approveMany':
   require(admin or role in ('Reviewer','CFO','Approver'))
   require(q.get('confirmed') is True and len(q['items'])>0)
   checked=[]
   for snapshot in q['items']:
    i=snapshot['id']
    found=d.execute('select j from leases where c=? and id=?',(c,i)).fetchone()
    require(bool(found))
    x=json.loads(found[0]);scope.allowed(x['area'],areas)
    require(x==snapshot and x['status']=='Draft' and x.get('maker')!=actor)
    rates.verify(d,c,x)
    if x.get('selection',{}).get('source')=='Override' or x.get('warnings') or x.get('method')=='Professional override' or x.get('assessment')!=['Yes']*5:raise ValueError('Review exceptional or incomplete items individually')
    x.update(status='Approved',checker=actor,checkedAt=scope.stamp())
    checked.append(x)
   return api(dict(op='save',items=checked,accepted=True,actor=actor,c=c))
  if op=='approve':
   require(admin or role in ('Approver','Reviewer','CFO'))
   rev=d.execute('select j from revisions where c=? and id=?',(c,q['id'])).fetchone()
   found=rev or d.execute('select j from leases where c=? and id=?',(c,q['id'])).fetchone()
   require(bool(found));item=json.loads(found[0]);scope.allowed(item['area'],areas)
   if item!=q['snapshot']:raise ValueError('Record changed. Reload before approval.')
   require(item.get('maker')!=actor and item['status']=='Draft')
   if q.get('checks')!=['Yes']*5:raise ValueError('Complete all five checks')
   rates.verify(d,c,item)
   item.update(status='Approved',checker=actor,assessment=q['checks'],checkedAt=scope.stamp())
   q=dict(op='save',items=[item],edit=item['id'],c=c,accepted=True)
  elif op=='save':
   require(admin or role=='Accountant')
   for x in q['items']:
    scope.allowed(x['area'],areas)
    old=d.execute('select j from leases where c=? and id=?',(c,x['id'])).fetchone()
    if old:
     before=json.loads(old[0]);scope.allowed(before['area'],areas)
     if before['area']!=x['area']:raise ValueError('Area transfer requires a separate controlled migration')
     if q.get('edit')==x['id'] and q.get('version')!=before.get('version'):raise ValueError('Another user saved changes. Reload first.')
    if x.get('sourceKey'):
     src=scope.getdoc(d,c,x['sourceKey'],areas);require(src[0]==x['area'])
    rates.assign(d,c,x,q.get('bulk'))
    override=x.get('method')=='Professional override'
    if (override or old or x.get('sourceKey')) and not x.get('reason','').strip():raise ValueError('A documented reason is required')
    if not admin or override or old or x.get('sourceKey'):x['status']='Draft'
    if old and before.get('sourceKey')!=x.get('sourceKey'):raise ValueError('Cannot change the attached source')
    x['version']=secrets.token_hex(12)
    x.pop('checkedAt',None)
    if x['status']=='Approved' and not q.get('bulk') and x.get('assessment')!=['Yes']*5:raise ValueError('Complete review first')
    x['maker']=actor;x['checker']=actor if x['status']=='Approved' else ''
  else:require(op in ('exit','load','calc','report','history','working','xlsx','docx','config','new','backup','read','scan','analyze','parseBulk'))
  q['actor']=actor
  return api(q)
''')

# ---- reader ----
_module("reader", r'''import re,base64,io,unicodedata
from collections import Counter
from math import sqrt
from functools import lru_cache
# Small nearest-example classifier with multilingual character trigrams.
samples={
'rent':'monthly rent|monthly rental|rent per month|monthly lease payment|rent payable|मासिक किराया|मासिक भाड़ा|પ્રતિ માસ ભાડું|માસિક ભાડું|દર મહિને ભાડું',
'deposit':'refundable security deposit|security money|interest free deposit|caution deposit|सुरक्षा जमा|जमानत राशि|सिक्योरिटी डिपॉजिट|સિક્યુરિટી ડિપોઝિટ|જામીનગીરી|સુરક્ષા થાપણ|ડિપોઝિટ',
'step':'rent shall increase|rent escalation|escalation|increase by|rent increases|rent revision|किराया वृद्धि|किराये में वृद्धि|किराया बढ़ेगा|ભાડામાં વધારો|ભાડા વધારો|વધારો',
'term':'term of lease|lease term|lease period|period of|duration|किराये की अवधि|पट्टे की अवधि|अवधि|ભાડા કરારની મુદત|કરારની અવધિ|મુદત',
'renew':'option to renew|renewal|extension option|renewable|नवीनीकरण|नवीकरण|નવીનીકરણ|રિન્યુઅલ',
'start':'commencement date|lease commences|effective from|commencing|प्रारंभ तिथि|शुरू होने की तारीख|શરૂઆત તારીખ|શરૂઆત',
'free':'rent free|rent-free|free rent period|किराया मुक्त|ભાડા મુક્ત',
'notice':'notice period|termination notice|नोटिस अवधि|નોટિસ',
'lockin':'lock in period|lock-in|लॉक इन|લોક ઇન',
'maintenance':'common area maintenance|service charges|maintenance|रखरखाव|જાળવણી',
'purchase':'purchase option|option to buy|खरीद विकल्प|ખરીદી વિકલ્પ',
'variable':'variable rent|turnover rent|revenue share|consumer price index|परिवर्तनीय किराया|ચલ ભાડું',
'exit':'early termination|break clause|penalty|termination|समाप्ति|સમાપ્તિ',
'restoreText':'make good|restoration|reinstate|dismantle|पुनर्स्थापना|પુનઃસ્થાપન',
'other':'landlord|tenant|agreement|lessor|lessee|premises|address|signed by|witness|jurisdiction|हस्ताक्षर|સહી'}
def vector(t):
 t=' '+re.sub(r'[\W\d_]+',' ',t.lower(),flags=re.UNICODE).strip()+' ' if t.isascii() else ' '+t.lower().strip()+' '
 v=Counter(t[i:i+3] for i in range(len(t)-2));return v,sqrt(sum(n*n for n in v.values())) or 1
training=[(k,*vector(t)) for k,group in samples.items() for t in group.split('|')]
def classify(s):
 v,l=vector(s)
 return max((sum(n*v[g] for g,n in u.items())/l/m,k) for k,u,m in training)
def analyze(text):
 out={};hits=[];page=1
 for raw in re.split(r'[\n;।]|(?<=[.!?])\s+',re.sub(r'(?i)\bRs\.','Rs',text[:250000])):
  raw=raw.strip()
  if re.fullmatch(r'Page \d+',raw):page=int(raw.split()[1]);continue
  if len(raw)<4:continue
  line=''.join(str(unicodedata.decimal(a)) if a.isdecimal() else a for a in raw).lower()
  if re.search(r'no (?:option to buy|purchase option)|without (?:a )?purchase option',line):continue
  if re.match(r'(?:review instruction|rate:|name:|vendor:|area:|start:|branch:|timing:|amounts are|term, free)',line):continue
  score,k=classify(line)
  direct=re.match(r'(rent|term|step|free|deposit|renew)\s*:',line)
  if direct:k=direct[1];score=1
  if re.search(r'further .*(?:may be elected|option)|renewal|option to extend',line):k='renew';score=1
  if k in ('purchase','restoreText','exit','variable') and score<.46:continue
  if score<.23 or k=='other':continue
  hits.append([page,k,round(score*100),raw[:600]])
  duration=re.search(r'(\d+)\s*(years?|yrs?|months?|वर्ष|साल|माह|महीन[ेा]|વર્ષ|માસ|મહિન[ાો])',line)
  if duration:
   n=int(duration[1])*(12 if re.match('y|वर्ष|साल|વર્ષ',duration[2]) else 1)
   if k in ['renew','term','free','notice','lockin','step']:out.setdefault('every' if k=='step' else k,n)
  if k in ('rent','deposit','maintenance'):
   m=re.search(r'(?:₹|inr|rs\.?|रु\.?|રૂ\.?)\s*([\d,]+(?:\.\d+)?)',line) or re.search(r'(\d[\d,]*(?:\.\d+)?)',line)
   if m:
    amt=float(m[1].replace(',',''))
    if re.search('lakh|lac\\b|लाख|લાખ',line):amt*=100000
    elif re.search('crore|करोड़|કરોડ',line):amt*=10000000
    out.setdefault(k,int(amt) if amt.is_integer() else amt)
  if k=='step':
   m=re.search(r'(\d+(?:\.\d+)?)\s*(?:%|percent|प्रतिशत|ટકા)',line)
   if m:out.setdefault('step',m[1])
  if k=='start':
   m=re.search(r'\b\d{1,2}[-/.](\d{1,2})[-/.](20\d\d)',line)
   if m:out.setdefault('start',f'{m[2]}-{int(m[1]):02}')
  if k in ('purchase','variable','exit','restoreText'):out.setdefault(k,raw)
 return dict(fields=out,hits=hits[:180])
def raster(data,name,index):
 from PIL import Image,ImageOps
 if name.lower().endswith('.pdf'):
  import pypdfium2 as pdf
  doc=pdf.PdfDocument(data);n=len(doc);page=doc[index]
  img=page.render(scale=min(3,2800/max(page.get_size()))).to_pil().copy()
 else:
  image=Image.open(io.BytesIO(data));n=getattr(image,'n_frames',1);image.seek(index)
  img=ImageOps.exif_transpose(image);img.thumbnail((3000,3000))
 buf=io.BytesIO();ImageOps.autocontrast(img.convert('L')).save(buf,format='PNG')
 return {'n':n,'image':'data:image/png;base64,'+base64.b64encode(buf.getvalue()).decode()}
''')

# ---- workbook ----
_module("workbook", r'''import base64,io
def workings(x,rows):
 from openpyxl import Workbook
 from openpyxl.styles import Font,PatternFill,Alignment
 from openpyxl.utils import get_column_letter
 w=Workbook();a=w.active;a.title='Start';s=w.create_sheet('Months');proof=w.create_sheet('App values')
 n=len(rows);last=n+1
 a.append(['LEASE 360   /   '+x['id'],'Value','How to read this calculation'])
 for key,val,desc in [
 ('Base rent',x['rent'],'Monthly rent before any increases. Amounts in '+x.get('currency','INR')),
 ('Annual rate (%)',x['rate'],'Enter 12 for 12%. The model uses nominal annual rates.'),
 ('Increase (%)',x['step'],'Fixed contractual increase at each interval.'),
 ('Interval in months',x['every'],'Count from the first month, including any free period.'),
 ('Free months',x['free'],'No rent in these initial months.'),
 ('Advance flag',int(x['timing']=='Advance'),'1 for start of month, 0 for end of month.'),
 ('Direct costs',x['cost'],'Qualifying costs paid at commencement.'),
 ('Incentives',x['credit'],'Amount received at commencement. Deduct only once.'),
 ('Restoration PV',x['restore'],'Present value entered by the reviewer.'),
 ('Term in months',n,'Includes only the renewal months selected in the app. Re-export to change term.'),
 ('Monthly rate','=B3/1200','Annual percentage divided by 100 and 12.'),
 ('Total rent',f'=SUM(Months!C2:C{last})','All scheduled payments before discounting.'),
 ('PV of rent',f'=SUM(Months!E2:E{last})','Add the current value of each future payment.'),
 ('First payment','=Months!C2*B7','Paid on day one only when rent is in advance.'),
 ('Opening liability','=B14-B15','Present value still unpaid at commencement.'),
 ('Initial right of use','=B16+B15+B8-B9+B10','Liability plus first payment, direct costs and restoration, less incentives.'),
 ('Monthly depreciation','=B17/B11','Spread the asset evenly over the modelled months.'),
 ('Total interest',f'=SUM(Months!H2:H{last})','The difference between nominal payments and their present value.'),
 ('Liability check',f'=ROUND(B16+B19-SUM(Months!G2:G{last}),2)','Expect zero. Opening debt plus interest less debt payments.'),
 ('Asset check',f'=ROUND(B17-SUM(Months!L2:L{last}),2)','Expect zero at lease end.'),
 ('Security deposit',x.get('deposit',0),'Memo only. Assess separately and avoid double counting.'),
 ('Exemption flag',int(x['kind']!='Recognised'),'1 means straight-line rental expense and no ROU or liability.'),
 ('Lease description',x['name'],'The App values tab keeps original results for comparison.'),
 ('Base months',x['term'],'Contract term before election.'),
 ('Renewal offered',x.get('renew',0),'Months. Included only when elected.'),
 ('Renewal included',n-x['term'],'Months. Document the basis in the agreement record.')]:
  a.append([key,val,desc])
 a['B24'].data_type='s'
 a['B16']='=IF(B23,0,B14-B15)';a['B17']='=IF(B23,0,B16+B15+B8-B9+B10)'
 a['B12'].number_format='0.00000%'
 s.append(['Month','Number','Rent','Discount factor','Present value','Opening debt','Applied to debt','Interest','Principal','Closing debt','Opening asset','Depreciation','Closing asset','Exempt cost','Movement check'])
 proof.append(['Month','Opening debt','Interest','Rent','Principal','Closing debt','Opening ROU','Depreciation','Closing ROU','Exempt cost'])
 for i,row in enumerate(rows,2):
  proof.append(row)
  # Reverse discounting avoids compounding small spreadsheet errors over 99 years.
  s.append([row[0],i-1,f'=IF(B{i}<=Start!B6,0,Start!B2*(1+Start!B4/100)^INT((B{i}-1)/Start!B5))',f'=1/(1+Start!B12)^(B{i}-Start!B7)',f'=C{i}*D{i}', '=Start!B16' if i==2 else f'=J{i-1}',f'=IF(OR(Start!B23,AND(B{i}=1,Start!B7=1)),0,C{i})',f'=(F{i}-G{i}*Start!B7)*Start!B12',f'=G{i}-H{i}',0 if i==last else f'=(J{i+1}+G{i+1}*(1+Start!B7*Start!B12))/(1+Start!B12)','=Start!B17' if i==2 else f'=M{i-1}','=Start!B18',f'=MAX(0,Start!B17-B{i}*Start!B18)','=IF(Start!B23,Start!B13/Start!B11,0)',f'=ROUND(F{i}+H{i}-G{i}-J{i},2)'])
 for sheet in w:
  sheet.freeze_panes='B2';sheet.sheet_view.showGridLines=False
  for j in range(1,sheet.max_column+1):sheet.column_dimensions[get_column_letter(j)].width=([36,23,93][j-1] if sheet==a else 20)
  for i,row in enumerate(sheet,1):
   sheet.row_dimensions[i].height=25
   for cell in row:
    cell.font=Font(name='Calibri',size=11,bold=i==1,color='FFFFFF' if i==1 else '713795' if sheet==a and i<11 and cell.column==2 else '361943')
    cell.fill=PatternFill('solid',fgColor='401A59' if i==1 else 'EDE0F6' if sheet==a and i in (16,17,18,20,21) else 'FBF6E9' if i%2==0 else 'FFFFFF')
    if cell.column>1 and i>1 and cell.number_format=='General':cell.number_format='0.0000000000' if sheet==s and cell.column==4 else '#,##0.00'
 info=w.create_sheet('Rate decision')
 info.column_dimensions['A'].width=30;info.column_dimensions['B'].width=95
 info.append(['Commencement rate decision','Snapshot when the lease was saved'])
 for k,v in x.get('selection',{'source':'Legacy rate','nominal':x['rate']}).items():
  info.append([k,str(v)]);info.cell(info.max_row,2).data_type='s'
 info.append(['Monthly decimal','=Start!B12'])
 b=io.BytesIO();w.save(b);return base64.b64encode(b.getvalue()).decode()
''')

# ---- recovery ----
_module("recovery", r'''"""Local, reversible corrections. Called under the application's workspace lock."""
import json, secrets, sqlite3, hashlib, gc
from contextlib import closing
import scope

def check(ok,msg):
 if not ok: raise ValueError(msg)

def reason(q):
 text=q.get('reason','').strip()
 check(text,'Please give a reason.')
 return text

def has(d,name):
 return d.execute("select 1 from sqlite_master where type='table' and name=?",(name,)).fetchone()

def protect(d,items,whole=False):
 lock=json.loads(d.execute('select config from companies').fetchone()[0]).get('lock')
 check(not lock or (not whole and all(x['start']>lock for x in items)),'Locked period. Resolve postings and reopen in GL & controls first.')
 if has(d,'posted'):
  ids={x['id'] for x in items}
  for j, in d.execute('select j from posted'):
   check(not whole and not any(row[1] in ids for row in json.loads(j)['lines']),'Posted entries must be resolved first.')

def archive_list(home):
 result=[]
 for path in (home/'Recycle').glob('*.db'):
  with closing(sqlite3.connect(path)) as d:
   name=d.execute('select c from companies').fetchone()[0]
   stamp,note=d.execute("select stamp,reason from events where action='Delete company' order by rowid desc limit 1").fetchone()
   result.append(dict(key=path.stem,name=name,stamp=stamp,note=note))
 return result

def company(home,store,names,q):
 gc.collect()
 c=q['c']; op=q['action'];note=reason(q)
 key=secrets.token_hex(12)
 folder=home/'Recycle';folder.mkdir(exist_ok=True)
 if op=='Restore company':
  entry=next((a for a in archive_list(home) if a['key']==q['key']),None)
  check(entry,'Company already restored')
  name=entry['name']
  check(not store(name).exists(),'Rename the active company with this name first.')
  source=folder/(entry['key']+'.db')
  source.rename(store(name))
  with closing(sqlite3.connect(store(name))) as d,d:
   scope.record(d,name,'','Local',op,name,note)
  return name
 check(op in ('Rename company','Delete company') and c in names,'Choose an active company')
 new=q.get('name','').strip()
 if op=='Rename company':
  check(new and len(new)<=100 and not store(new).exists(),'Enter a new unique company name')
 else:check(len(names)>1,'Keep one company. Create another first or use Reset company.')
 backup=home/'Safety copies';backup.mkdir(exist_ok=True)
 path=store(c)
 with closing(sqlite3.connect(path)) as d:
  if op=='Delete company':protect(d,[],True)
  with closing(sqlite3.connect(backup/(key+'.db'))) as dest:d.backup(dest)
  with d:scope.record(d,c,'','Local',op,c,note,c,new or None)
 if op=='Delete company':
  path.rename(folder/(key+'.db'))
  return next(n for n in names if n!=c)
 path.rename(store(new))
 try:
  with closing(sqlite3.connect(store(new))) as d,d:
   for table in ('companies','leases','audit','vault','batches','events','revisions','rates4','grants360'):
    if has(d,table):
     col='company' if table in ('rates4','grants360') else 'c'
     d.execute(f'update {table} set {col}=? where {col}=?',(new,c))
 except Exception:
  store(new).rename(path)
  raise
 return new

def handle(d,c,q):
 d.executescript("""
 CREATE TABLE IF NOT EXISTS removed360(k text primary key,stamp text,action text,note text,items text,batches text);
 CREATE TABLE IF NOT EXISTS removedDocs AS SELECT *,'' as ticket FROM vault WHERE 0;
 CREATE TABLE IF NOT EXISTS removedBatches AS SELECT *,'' as ticket FROM batches WHERE 0;
 """)
 d.execute('begin immediate')
 live={k:json.loads(v) for k,v in d.execute('select id,j from leases where c=?',(c,))}
 imports={}
 for x in live.values():
  if x.get('_upload'):
   imports.setdefault(x['_upload'],dict(label=x['_label'],ids=[]))['ids'].append(x['id'])
 # Only group legacy multi-row saves if all the original versions still match.
 if any(not x.get('_upload') for x in live.values()):
  for rowid,stamp,payload in d.execute("select rowid,stamp,j from audit where c=? and action like '% / save' order by rowid desc",(c,)):
   old=json.loads(payload)
   if not isinstance(old,list) or len(old)<2 or any(x.get('_upload') or x.get('sourceKey') or not x.get('version') for x in old):continue
   if all(live.get(x['id'],{}).get('version')==x['version'] for x in old):
    imports['legacy-'+str(rowid)]=dict(label='Earlier register · '+stamp,ids=[x['id'] for x in old])
 for k,stamp,state in d.execute('select id,stamp,status from batches where c=?',(c,)):
  if state=='Processing':continue
  docs={r[0] for r in d.execute('select key from vault where batch=?',(k,))}
  imports['pdf-'+k]=dict(label='Documents · '+stamp,ids=[x['id'] for x in live.values() if x.get('sourceKey') in docs],docs=len(docs))
 token=hashlib.sha256(json.dumps([live,imports],sort_keys=True).encode()).hexdigest()
 if q['op']=='recovery':
  trash=[dict(key=k,stamp=t,action=a,note=n,ids=[x['id'] for x in json.loads(j)],batches=len(json.loads(b))) for k,t,a,n,j,b in d.execute('select * from removed360 order by rowid desc')]
  return dict(token=token,imports=[dict(key=k,**v) for k,v in reversed(list(imports.items()))],trash=trash,items=[[x['id'],x['name'],x['start'],x['status']] for x in live.values()])
 check(token==q.get('token'),'Data changed. Refresh Manage records and try again.')
 op=q['action'];note=reason(q);key=q.get('key','')
 if op=='Restore':
  row=d.execute('select items,batches from removed360 where k=?',(key,)).fetchone()
  check(row,'Already restored')
  items=json.loads(row[0]);protect(d,items)
  for x in items:
   check(x['id'] not in live,'ID already active. Nothing restored.')
   if x.get('sourceKey'):
    check(d.execute('select 1 from vault where key=?',(x['sourceKey'],)).fetchone() or d.execute('select 1 from removedDocs where key=? and ticket=?',(x['sourceKey'],key)).fetchone(),'Restore the document batch first.')
    doc=d.execute('select j from vault where key=?',(x['sourceKey'],)).fetchone()
    if doc:
     info=json.loads(doc[0]);info['decision']=x['status']
     d.execute('update vault set j=? where key=?',(json.dumps(info),x['sourceKey']))
   x['version']=secrets.token_hex(12)
   d.execute('insert into leases values(?,?,?)',(c,x['id'],json.dumps(x)))
  for table,removed,cols in [('batches','removedBatches','id,c,area,actor,stamp,started,elapsed,status,summary'),('vault','removedDocs','key,c,area,batch,filename,hash,content,j')]:
   d.execute(f'insert into {table} select {cols} from {removed} where ticket=?',(key,))
   d.execute(f'delete from {removed} where ticket=?',(key,))
  d.execute('delete from removed360 where k=?',(key,))
 else:
  batches=[]
  if op=='Undo import':
   check(key in imports,'Upload is no longer active')
   ids=imports[key]['ids']
   if key.startswith('pdf-'):batches=[key[4:]]
  elif op=='Reset company':
   ids=list(live);batches=[k for k, in d.execute('select id from batches where c=?',(c,))]
  else:
   check(op=='Delete leases','Unknown action')
   ids=list(dict.fromkeys(q['ids']))
  check(ids or batches,'No records selected')
  items=[live[k] for k in ids]
  protect(d,items,op=='Reset company')
  ticket=secrets.token_hex(12)
  d.execute('insert into removed360 values(?,?,?,?,?,?)',(ticket,scope.stamp(),op,note,json.dumps(items),json.dumps(batches)))
  for k in batches:
   d.execute('insert into removedDocs select *,? from vault where batch=?',(ticket,k))
   d.execute('insert into removedBatches select *,? from batches where id=?',(ticket,k))
   d.execute('delete from vault where batch=?',(k,))
   d.execute('delete from batches where id=?',(k,))
  for x in items:
   if x.get('sourceKey'):
    doc=d.execute('select j from vault where key=?',(x['sourceKey'],)).fetchone()
    if doc:
     info=json.loads(doc[0]);info['decision']='Removed · recycle bin'
     d.execute('update vault set j=? where key=?',(json.dumps(info),x['sourceKey']))
   check(not d.execute('select 1 from revisions where c=? and id=?',(c,x['id'])).fetchone(),'Pending revision')
   d.execute('delete from leases where c=? and id=?',(c,x['id']))
  key=ticket
 for x in items:scope.record(d,c,x['area'],'Local',op,x['id'],note)
 scope.record(d,c,'','Local',op,key,note,[x['id'] for x in items])
 return len(items)
''')

_UI = r'''<!doctype html><meta charset=utf-8><link rel=icon href="data:,"><title>LEASE 360</title>
<style>
*{box-sizing:border-box}body{accent-color:#603480;--bg:#faf6ec;--panel:#fffdf7;--ink:#301b42;--soft:#706078;--line:#e8dece;background:var(--bg);color:var(--ink);font:14px 'Segoe UI',sans-serif;margin:0}body.dark{--bg:#1d102c;--ink:#fff9e9;--soft:#d9cbe2;--panel:#30203e;--line:#523b62;color-scheme:dark}
aside{position:fixed;inset:0 auto 0 0;width:206px;background:#301345;color:#fff9ec;padding:24px 15px;overflow:auto}aside strong{font-size:23px;letter-spacing:-1px;display:block;margin:0 8px 35px}aside b{color:#ffeec9}button,input,select,textarea{font:inherit;border:1px solid var(--line);background:var(--panel);color:inherit;padding:10px;border-radius:9px;min-width:0}button{cursor:pointer;transition:.2s;font-weight:600}button:hover{transform:translateY(-2px);border-color:#a473cd}aside button{display:block;text-align:left;width:100%;background:none;border:0;color:#e6d9f0;margin:4px 0;padding:12px}aside button:hover,.on,.primary{background:#603480;color:#fff9ec}aside small{display:block;margin:26px 10px 10px;color:#c2a6d4;letter-spacing:2px;font-size:10px}
main{margin-left:206px;padding:26px 3vw}header,.row{display:flex;align-items:center;gap:10px;flex-wrap:wrap}h1{font-size:29px;letter-spacing:-1px;margin:25px 0 8px}p,label{color:var(--soft);line-height:1.6}section,.card{background:var(--panel);padding:20px;border-radius:16px;border:1px solid var(--line);margin:15px 0;overflow:auto}article{animation:in .35s ease-out}@keyframes in{from{opacity:.2;transform:translateY(6px)}}.grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(182px,1fr));gap:12px}.card{margin:6px 0}.card strong{display:block;font-size:24px;margin:10px 0;letter-spacing:-.7px}.hero{background:linear-gradient(120deg,#3f1859,#79489a);color:#fff9ec}.bar{background:linear-gradient(90deg,#50246f,#b181c4);height:12px;border-radius:6px;animation:grow .65s;transform-origin:left}@keyframes grow{from{transform:scaleX(0)}}table{width:100%;white-space:nowrap;border-collapse:collapse;font-variant-numeric:tabular-nums}td,th{padding:12px;text-align:right;border-bottom:1px solid var(--line)}td:first-child,th:first-child{text-align:left}th{font-size:12px;color:var(--soft)}tr:hover{background:#9c70b71a}tbody tr{cursor:pointer}label>*{display:block;width:100%;color:var(--ink)}textarea{height:120px}#msg{position:fixed;bottom:24px;right:24px;background:#3c1d50;color:#fff9ec;padding:14px;border-radius:10px;max-width:70%;z-index:8}#msg:empty{display:none}a{color:#946422} @media print{aside,header,button,#filters,#msg{display:none}main{margin:0;padding:0}section{overflow:visible}table{font-size:9px}td,th{padding:4px}body{color:black;background:white}}
dialog{color:var(--ink);background:var(--panel);border:0;border-radius:20px;padding:0;width:min(760px,96vw)}dialog[open]{display:flex}dialog::backdrop{background:#240f35aa;backdrop-filter:blur(5px)}.flow{width:38%;background:radial-gradient(#693783,#301345);color:#fff0d3;display:grid;justify-items:center;align-content:center;gap:22px;min-height:330px}.orbit{border:1px solid #ac7dbf;border-radius:100%;width:182px;height:182px;position:relative;display:grid;place-items:center}.orbit:before{content:'';position:absolute;inset:-6px;border:3px solid transparent;border-top-color:#ffda96;border-radius:50%;animation:spin 1.65s linear infinite}.paper{background:repeating-linear-gradient(#fff9ec 0 11px,#dcc5e2 11px 14px);width:80px;height:109px;border:10px solid #fff9ec;position:relative;border-radius:7px;box-shadow:9px 7px #d9aeeb,-9px 12px #b18eca}.paper i{position:absolute;left:-30px;width:120px;height:4px;background:#ffd18e;box-shadow:0 0 12px #f8b25d;animation:read 1.1s ease-in-out infinite alternate}@keyframes read{from{top:0}to{top:99%}}@keyframes spin{to{transform:rotate(360deg)}}progress{width:100%;margin-top:24px;accent-color:#864da3}.donut{width:176px;height:176px;border-radius:100%;display:grid;place-items:center;margin:auto;animation:swirl .8s ease-out}.donut div{border-radius:100%;background:var(--panel);width:123px;height:123px;padding-top:28px;font-size:26px;font-weight:700}.donut small{font-size:15px}@keyframes swirl{from{transform:scale(.65) rotate(-80deg);opacity:0}}@media(min-width:1100px){.paired{display:grid;grid-template-columns:42% 56%;column-gap:2%}.paired>h1,.paired>p{grid-column:1/-1}#viewer{position:sticky;top:10px;max-height:89vh;overflow:auto}}#now{overflow-wrap:anywhere}.paired form{min-width:0}</style>
<style>[hidden]{display:none!important}#gate{position:fixed;inset:0;background:linear-gradient(125deg,#261039,#5c3277);display:grid;place-items:center;z-index:6}body:has(#gate) main,body:has(#gate) aside{display:none}#who{color:#fff0cc;font-size:12px;word-break:break-word}</style><style>aside{background:linear-gradient(156deg,#34124e,#52236e 60%,#230f34)}aside button:hover{transform:translateX(4px);background:#79429a}button{transition:.2s}button:hover{transform:translateY(-2px)}.banner{color:#fff8e0!important;background:radial-gradient(circle at 91% 20%,#ffbe6566 0 5%,transparent 5.2% 9%,#d684c044 9.3% 15%,transparent 15.2%),linear-gradient(118deg,#321047,#713197 70%,#b54d87)!important;padding:26px!important}.banner h2,.banner small,.banner p{color:#fff4d6!important}.banner button{margin:6px 6px 0 0;background:#fff5dc;color:#451655}.tile,.card{cursor:pointer;transition:.25s;border-top:4px solid #cc74aa}.tile:hover,.card:hover{transform:translateY(-4px);box-shadow:0 9px 22px #481c6126}.card:nth-child(2){border-color:#159b78}.card:nth-child(3){border-color:#f0a54a}.bar5{height:12px;background:linear-gradient(90deg,#72389b,#cc6092,#eeac50);border-radius:9px;transform-origin:left;animation:grow5 .8s ease-out}article{animation:entry5 .32s ease-out}@keyframes grow5{from{transform:scaleX(0)}}@keyframes entry5{from{opacity:.3;transform:translateY(9px)}}body.still *{animation:none!important;transition:none!important}summary{cursor:pointer;padding:15px;font-weight:700}section{overflow:auto}@media print{aside,header,#filters,button,.noPrint{display:none!important}body,main,article,section{display:block!important;width:auto!important;margin:0!important;overflow:visible!important;background:white!important;color:black!important}section{break-inside:avoid}.banner h2{color:black!important}}
</style><div id=gate></div><aside><strong>◉ LEASE <b>360</b></strong><div id=who></div><button onclick="quick5()">Search & shortcuts</button><button onclick="posting()">Posting centre</button><button onclick="companies()">Companies &amp; FY</button><button onclick="notes5()">Disclosure pack</button><button onclick="analytics()">Multi-year &amp; alerts</button><button onclick="historyBatches()">Upload history</button><button onclick="lessor()">Lessor register</button><button onclick="matrix5()">Rate matrix</button><button onclick="master()">IBR master</button><div id=nav></div><small>LOCAL DATABASE</small><button onclick="manage(0)">Manage records</button><button onclick="manage(3)">Recycle bin</button><button onclick="backup()">Backup now</button><button onclick="api('exit').then(()=>document.body.innerText='Closed. You can close this tab.')">Exit application</button></aside>
<main><header><button id=motionToggle onclick="motion5()">Motion ON</button><select id=co onchange="mode=0;loadCompany()"></select><button onclick="newCo()">＋ Company</button><div style="flex:1"></div><button onclick="document.body.classList.toggle('dark');localStorage.theme=document.body.className">◑ Theme</button><button onclick="go(7);document.getElementById('batch').scrollIntoView()">↑ Bulk upload</button><button class=primary onclick="edit()">＋ New lease</button></header>
<div id=filters class=row style="margin-top:18px"><select id=fy onchange="period()"></select><select id=per onchange="period()"></select><input type=month id=lo onchange="per.value='Custom';refresh()"><input type=month id=hi onchange="per.value='Custom';refresh()"><select id=moneyCode onchange="refresh()"><option>INR</option></select><select id=zone onchange="show(0)"></select><input id=query placeholder="ID, area, branch or asset" oninput="show(0)"></div>
<div id=view></div></main><div id=msg></div>
<script src="/__TOKEN__/ocr/tesseract.min.js"></script><script>
const $=id=>document.getElementById(id),esc=x=>String(x??'').replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;'),opt=a=>a.map(x=>'<option>'+esc(x)+'</option>').join(''),num=x=>typeof x=='number'?x.toLocaleString('en-IN',{maximumFractionDigits:2}):esc(x),cash=x=>(moneyCode.value=='INR'?'₹':esc(moneyCode.value)+' ')+num(x),btn=(s,f)=>'<button onclick="'+f+'">'+s+'</button>'
let db,rows=[],mode=0,page=0,tableData=[],head=[],selected,timer
function toast(s){msg.innerText=s;clearTimeout(timer);timer=setTimeout(()=>msg.innerText='',6500)}
window.onunhandledrejection=e=>toast(e.reason.message)
async function api(op,p={}){let a=await(await fetch(location.href,{method:'POST',body:JSON.stringify({op,sid,c:co.value,...p})})).json();if(a.error=='Sign in again'&&!$('gate'))location.reload();if(a.error)throw Error(a.error);return a.result}
const menu=['Overview','Lease register','ROU assets','Liability bridge','Quarterly MIS','Journals','Year-end notes','Document intake','GL & controls','Audit history','Comparatives','GL reconciliation']
nav.innerHTML=menu.map((x,i)=>(i==0?'<small>PORTFOLIO</small>':i==2?'<small>ACCOUNTING</small>':i==7?'<small>ADMINISTRATION</small>':'')+btn(x,'go('+i+')')).join('')
fy.innerHTML=opt(Array.from({length:201},(_,i)=>'FY '+(2000+i)+'–'+String(2001+i).slice(-2)));fy.selectedIndex=26
per.innerHTML=opt(['Full year','Q1','Q2','Q3','Q4','H1','H2','Month','Lifetime','Custom'])
function period(){let y=2000+fy.selectedIndex,i=per.selectedIndex,a=[0,0,3,6,9,0,6,0][i]||0,b=[11,2,5,8,11,5,11,0][i]||0,f=j=>new Date(Date.UTC(y,3+j)).toISOString().slice(0,7);if(i!=9){lo.value=i==8?'1900-01':f(a);hi.value=i==8?'2200-12':f(b)}if(db)refresh()}
async function loadCompany(c=co.value){
 const elements=document.querySelectorAll('main,aside')
 elements.forEach(e=>e.inert=true)
 try{
 let fresh=await api('load',{c})
 if(!c){c=fresh.companies[0];fresh=await api('load',{c})}
 let prevCode=c==co.value?moneyCode.value:'INR'
 moneyCode.innerHTML=opt([...new Set(['INR',...fresh.items.map(x=>x.currency||'INR')])]);moneyCode.value=prevCode;if(!moneyCode.value)moneyCode.value='INR'
 db=fresh;co.innerHTML=opt(db.companies);co.value=c
 zone.innerHTML=opt(['All areas',...new Set(db.items.map(x=>x.area))]);query.value=''
 chosen=null;current=null;docs=[];batchInfo=[];changes=[];tableData=[];view.innerHTML='<p>Opening '+esc(c)+'…</p>';await refresh()
 }finally{elements.forEach(e=>e.inert=false)}
}
function newCo(){render('New company','<section><form onsubmit="createVideoCompany(event)"><label>Company name<input id=companyName required></label><button>Create company</button></form></section>');$('companyName').focus()}
async function createVideoCompany(e){e.preventDefault();let c=$('companyName').value.trim();try{await api('new',{c});mode=0;await loadCompany(c)}catch(err){toast(err.message)}}
async function backup(){toast('Saved to '+await api('backup'))}
async function refresh(){rows=await api('report',{currency:moneyCode.value,lo:lo.value,hi:hi.value});go(mode)}
function go(i){mode=i;show(0)}
const hdr=['Lease','Area','Branch','Asset','Opening ROU','ROU added','Depreciation','Closing ROU','Opening liability','Liability added','Interest','Scheduled rent','Closing liability','Current','Non-current','Exempt expense','Last month','Principal','≤ 1 yr','1–5 yrs','> 5 yrs']
const match=r=>(zone.selectedIndex<=0||r[1]==zone.value)&&r.slice(0,4).join(' ').toLowerCase().includes(query.value.toLowerCase())
const total=(r,i)=>r.reduce((s,x)=>s+x[i],0)
function table(h,r,click=false){head=h;tableData=r;let start=page*60;return '<section><div class=row>'+btn('Excel',"office('xlsx')")+(h[0]=='Line item'?btn('Word notes',"office('docx')"):'')+btn('CSV','csv()')+btn('Print / PDF','print()')+'<b>'+r.length+' rows</b>'+(page?btn('‹','show(page-1)'):'')+(r.length>start+60?btn('Next ›','show(page+1)'):'')+'</div><table><thead><tr>'+h.map(t=>'<th>'+esc(t)).join('')+'</tr></thead><tbody>'+r.slice(start,start+60).map((x,j)=>'<tr '+(click?'onclick="detail('+(start+j)+')"':'')+'>'+x.map(t=>'<td>'+num(t)).join('')).join('')+'</tbody></table></section>'}
async function office(op){
 toast('Preparing export…')
 const data=await api(op,{head,rows:tableData,title:co.value+' / '+menu[mode]+' / '+lo.value+' to '+hi.value+' / '+moneyCode.value+' / '+zone.value+' '+query.value})
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(data),ch=>ch.charCodeAt(0))]));a.download='Lease360-'+menu[mode]+'-'+hi.value+'.'+op;a.click();toast('File prepared')
}
function csv(){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+[head,...tableData].map(r=>r.map(v=>'"'+(typeof v=='number'?v.toFixed(2):String(v??'').replace(/^[=+@-]/,"'$&").replaceAll('"','""'))+'"').join(',')).join('\r\n')]));a.download='Lease360-'+menu[mode]+'-'+hi.value+'.csv';a.click()}
function render(title,s){window.scrollTo(0,0);view.innerHTML='<article><h1>'+esc(title)+'</h1><p>'+esc(co.value)+' &nbsp; / &nbsp; '+lo.value+' → '+hi.value+' &nbsp; / &nbsp; '+esc(moneyCode.value)+' • Monthly model</p>'+s+'</article>'}
async function show(p){
 page=p;Array.from(nav.querySelectorAll('button')).forEach((b,i)=>b.className=i==mode?'on':'')
 let r=rows.filter(match),t=i=>total(r,i),s='',pick=ix=>table(ix.map(i=>hdr[i]),r.map(x=>ix.map(i=>x[i])),true)
 if(mode==0){let areas=[...new Set(r.map(x=>x[1]))].map(a=>[a,total(r.filter(x=>x[1]==a),12)]).sort((a,b)=>b[1]-a[1])
 s='<div class=grid>'+[['Approved in period',num(r.length)],['Closing ROU',cash(t(7))],['Closing liability',cash(t(12))],['Finance cost',cash(t(10))]].map(([a,b],i)=>'<div class="card '+(!i?'hero':'')+'">'+a+'<strong>'+b+'</strong></div>').join('')+'</div><section><h3>Lease liability by area</h3>'+areas.slice(0,10).map(([a,v],i)=>'<div style="display:grid;grid-template-columns:140px 1fr 180px;align-items:center;margin:16px 0"><b>'+esc(a)+'</b><div class=bar style="width:'+100*v/(areas[0][1]||1)+'%"></div><b style="text-align:right">'+cash(v)+'</b></div>').join('')+'</section><h3>Portfolio • select a lease for monthly workings</h3>'+pick([0,1,3,6,7,10,12,16])}
 if(mode==0&&!db.items.length&&!canWrite())s='<section>No records in your assigned scope.</section>';else if(mode==0&&!db.items.length)s='<section style="padding:38px"><h2>Your portfolio is empty</h2><p>Add a company or use this workspace. Upload a lease register to populate the reports, or start with one agreement.</p><div class=row>'+btn('Import lease register','go(7)')+btn('Enter a lease','edit()')+'</div></section>'+s.split('<section>')[0]
 if(mode==0)s=db.items.length?hero5(r)+s:demoPanel();if(mode==1)s=btn('Delete leases','manage(0)')+btn('Review drafts','draft5()')+table(['ID','Area','Branch','Asset','Vendor','Start','Months','Rent','Status','Rate source','Annual nominal %'],db.items.filter(x=>(x.currency||'INR')==moneyCode.value).map(x=>[x.id,x.area,x.branch,x.name,x.vendor,x.start,x.term,x.rent,x.status,x.selection?.source||'Legacy',x.rate]).filter(match),true)
 if(mode==2)s=pick([0,1,2,3,4,5,6,7,16])
 if(mode==3)s=pick([0,1,8,9,10,11,17,12,13,14,16])
 if(mode==4){render('Quarterly MIS','<p>Calculating all four quarters…</p>');let y=2000+fy.selectedIndex,f=i=>new Date(Date.UTC(y,3+i)).toISOString().slice(0,7),q=[];for(let i=0;i<12;i+=3){let v=(await api('report',{currency:moneyCode.value,lo:f(i),hi:f(i+2)})).filter(match);q.push(['Q'+(1+i/3),...[4,5,6,7,8,9,10,11,12].map(j=>total(v,j))])}if(mode!==4)return;s='<p>All four quarters of selected FY, independent of date range.</p>'+table(['Quarter',... [4,5,6,7,8,9,10,11,12].map(i=>hdr[i])],q)}
 if(mode==5)s=journalTools()+journals(r)
 if(mode==6){return notes5();
 let byID=new Map(db.items.map(x=>[x.id,x])),groups=new Map(),short=0,low=0
 for(let v of r){let x=byID.get(v[0]);if(x.kind=='Short term'){short+=v[15];continue}if(x.kind=='Low value'){low+=v[15];continue}
 let k=x.assetClass||'Unclassified',g=groups.get(k)||[0,0,0];[5,6,7].forEach((j,i)=>g[i]+=v[j]);groups.set(k,g)}
 let extra=[['Short-term expense',short],['Low-value expense',low]]
 for(let [k,g] of groups) ['Additions','Depreciation','Closing ROU'].forEach((t,i)=>extra.push([k+' / '+t,g[i]]))
 s=checklist()+'<p>Draft lessee working paper • Schedule III Division II. Scheduled cash only. Confirm actuals, comparative amounts, asset classes, exemptions and qualitative disclosures.</p>'+table(['Line item','Amount'],[4,5,6,7,8,9,10,11,17,12,13,14,15,18,19,20].map(i=>[hdr[i],t(i)]).concat([['Future finance cost',t(18)+t(19)+t(20)-t(12)]],extra))}
 if(mode==7&&!canWrite())return render('Document intake','<p>Read-only access</p>');if(mode==7)s='<section><h3>Offline agreement reader</h3><p>Select the scan language. OCR is multilingual. Term suggestions are primarily for English, Hindi and Gujarati. OCR uses bundled neural models. Review the original before approval.</p><select id=lang><option value=eng>English</option><option value=guj+eng>Gujarati + English</option><option value=hin+eng>Hindi + English</option><option value=eng+hin+guj>English + Hindi + Gujarati</option><option value="ara+eng">Arabic + English</option><option value="asm+eng">Assamese + English</option><option value="ben+eng">Bengali + English</option><option value="chi_sim+eng">Chinese-Simplified + English</option><option value="chi_tra+eng">Chinese-Traditional + English</option><option value="dan+eng">Danish + English</option><option value="nld+eng">Dutch + English</option><option value="fra+eng">French + English</option><option value="deu+eng">German + English</option><option value="ell+eng">Greek + English</option><option value="heb+eng">Hebrew + English</option><option value="ind+eng">Indonesian + English</option><option value="ita+eng">Italian + English</option><option value="jpn+eng">Japanese + English</option><option value="kan+eng">Kannada + English</option><option value="kor+eng">Korean + English</option><option value="mal+eng">Malayalam + English</option><option value="mar+eng">Marathi + English</option><option value="nep+eng">Nepali + English</option><option value="ori+eng">Odia + English</option><option value="fas+eng">Persian + English</option><option value="por+eng">Portuguese + English</option><option value="pan+eng">Punjabi + English</option><option value="rus+eng">Russian + English</option><option value="sin+eng">Sinhala + English</option><option value="spa+eng">Spanish + English</option><option value="tam+eng">Tamil + English</option><option value="tel+eng">Telugu + English</option><option value="tha+eng">Thai + English</option><option value="tur+eng">Turkish + English</option><option value="urd+eng">Urdu + English</option><option value="vie+eng">Vietnamese + English</option></select> <label><input style="display:inline;width:auto" type=checkbox id=forceOCR> Force OCR on all PDF pages</label><p id=progress>PDF, DOCX, TXT, JPG, PNG, WebP, BMP or TIFF</p><label>Area for this batch (one area per upload)<input id=intakeArea value="'+esc(person.areas?.[0]||'General')+'"></label><br><input multiple type=file id=docFiles accept=".txt,.pdf,.docx,.jpg,.jpeg,.png,.webp,.bmp,.tif,.tiff" onchange="this.dataset.retry=0"> <button class=primary onclick="processFiles(docFiles.files,docFiles.dataset.retry==1)">Process documents</button></section><section id=batch><h3>Bulk upload</h3><p>Choose the supplied 800-lease Excel demo, a completed template, CSV or JSON. Review the count before confirming. Duplicate IDs cancel the whole batch. Only import trusted approvals.</p>'+btn('Export company JSON','download()')+' <input type=file id=batchFile accept=".xlsx,.csv,.json" onchange="bulk(this.files[0])"><p id=batchProgress></p></section>'
 if(mode==8)s=controls()
 if(mode==9)return events()
 if(mode==10){
 let prior=d=>(Number(d.slice(0,4))-1)+d.slice(4),old=(await api('report',{currency:moneyCode.value,lo:prior(lo.value),hi:prior(hi.value)})).filter(match)
 if(mode!=10)return
 s='<p>Prior period uses the same months one year earlier. Verify that historical data is complete.</p>'+table(['Measure','Selected','Prior year','Variance'],[4,5,6,7,8,9,10,11,12,13,14,15].map(i=>[hdr[i],t(i),total(old,i),t(i)-total(old,i)]))
 }
 if(mode==11){
 let ix=[7,12,6,10],key=JSON.stringify([lo.value,hi.value,zone.value,query.value,moneyCode.value]),values=db.config.books?.[key]||[]
 s='<section><h3>Enter positive ledger balances for this selection</h3><p>Use closing net assets and liabilities, plus period expenses. Save to compare. Differences equal schedule less books.</p><div class=grid>'+ix.map((j,i)=>'<label>'+hdr[j]+'<input type=number step=any id=b'+i+' value="'+esc(values[i])+'"></label>').join('')+'</div><br>'+btn('Save comparison','reconcile()')+'</section>'
 if(values.length)s+=table(['Measure','Schedule','Books','Difference'],ix.map((j,i)=>[hdr[j],t(j),values[i],t(j)-values[i]]))
 }
 if(s)render(menu[mode],s)
}
async function reconcile(){
 let key=JSON.stringify([lo.value,hi.value,zone.value,query.value,moneyCode.value]),values=[0,1,2,3].map(i=>$('b'+i).value)
 if(values.includes(''))return toast('Fill all balances, including zeros')
 db.config.books??={};db.config.books[key]=values.map(Number)
 await api('config',{config:db.config});show(0)
}
const labels={method:'Entry method',reason:'Decision / change reason',id:'Lease ID',name:'Asset',assetClass:'Asset class',area:'Area',branch:'Branch',vendor:'Vendor',start:'First month',term:'Base months (99 yr = 1488)',renew:'Renewal months',include:'Renewal decision',deposit:'Deposit • memo only',maintenance:'Service /mo • memo',notice:'Notice • months',lockin:'Lock-in • months',refund:'Deposit terms',purchase:'Purchase option',variable:'Index / variable payments',exit:'Termination / penalties',restoreText:'Restoration clause',conditions:'Other terms and rationale',rent:'Monthly rent',rate:'Applied nominal % • calculated',step:'Fixed increase %',every:'Increase every N months',free:'Initial rent-free months',timing:'Payment timing',cost:'Initial direct costs',credit:'Incentive received',restore:'Restoration PV',kind:'Treatment',status:'Review status',notes:'Evidence and judgement'}
const blank={method:'Manual entry',reason:'',id:'',name:'',assetClass:'Unclassified',area:'',branch:'',vendor:'',start:'2026-04',term:36,renew:0,include:'Exclude',deposit:0,maintenance:0,notice:0,lockin:0,refund:'',purchase:'',variable:'',exit:'',restoreText:'',conditions:'',rent:100000,rate:12,step:0,every:12,free:0,timing:'Arrears',cost:0,credit:0,restore:0,kind:'Recognised',status:'Draft',notes:''}
function edit(x=blank,original=''){
 if(!canWrite())return toast('Read-only access')
 selected=original
 x={...blank,...x};let choices={method:['Manual entry','Extracted','Corrected','Professional override'],include:['Exclude','Include'],timing:['Arrears','Advance'],kind:['Recognised','Short term','Low value'],status:['Draft','Approved']}
 render('Lease assessment','<form id=form>'+(!original&&x.hits&&originalURL?'<p><a target="_blank" rel="noopener" href="'+originalURL+'">Open original in a separate tab to verify</a></p>':'')+((x.warnings||[]).length?'<section style="border:2px solid #eb9657"><b>Number mismatch • manual review required</b><p>'+x.warnings.map(esc).join('<br>')+'</p><input id=reviewNumbers type=checkbox> I verified all numbers against the source</section>':'')+evidence(x)+'<section><h3>Recognition checklist</h3><div class=grid>'+['Within lease scope?','Identified asset without substantive substitution?','Substantially all economic benefits?','Customer directs use?','Term, rate and elections reviewed?'].map((a,i)=>'<label>'+a+'<select id=check'+i+'>'+opt(['Review','Yes','No'])+'</select></label>').join('')+'</div><p>Record the supporting clauses in Evidence. A No or Review answer keeps the lease out of recognised balances.</p></section><section><div class=grid>'+Object.keys(labels).map(k=>'<label>'+labels[k]+(choices[k]?'<select name="'+k+'">'+opt(choices[k])+'</select>':k=='notes'?'<textarea name=notes>'+esc(x[k])+'</textarea>':'<input name="'+k+'" '+(k=='id'&&original?'readonly ':'')+'type="'+(k=='start'?'month':typeof blank[k]=='number'?'number':'text')+'" step="any" '+(['reason','refund','purchase','variable','exit','restoreText','conditions'].includes(k)?'':'required')+' value="'+esc(x[k])+'">')+'</label>').join('')+'</div>'+rateEditor(x)+'<p>Only include a renewal when exercise is reasonably certain. Enter allocated lease rent separately from services. Deposit, service, notice and narrative fields do not change the schedule. Keep contracts needing separate adjustments in draft. Approve only after confirming control of an identified asset, enforceable term, rate, payment terms and exemption eligibility. Short-term treatment requires no purchase option. Unsupported or uncertain contracts must stay in Draft.</p><p id=saveError role=alert style="color:#b33"></p><button class=primary>Save lease</button></section></form>')
form.insertAdjacentHTML('afterbegin',sideEditor(x));form.querySelector('button.primary').insertAdjacentHTML('afterend',' <button type=button class=primary id=direct>Save &amp; Approve</button>');$('direct').onclick=()=>{form.elements.status.value='Approved';form.requestSubmit()}
 for(let k in choices)form.elements[k].value=x[k]
 for(let i=0;i<5;i++)$('check'+i).value=x.assessment?.[i]||'Review'
 if(person.areas.length==1)form.elements.area.value=person.areas[0];if(original||x.sourceKey)form.elements.reason.placeholder='Required for review'
 if(original||x.sourceKey){form.elements.area.readOnly=true;form.elements.reason.required=true;form.elements.reason.value=''}
 if(original)form.elements.method.value='Corrected'
 if(x.sourceKey)sourceView(x.sourceKey).then(html=>{if($('form')){form.insertAdjacentHTML('beforebegin','<div id=viewer>'+html+'</div>');form.parentElement.classList.add('paired')}})
 form.elements.rate.readOnly=true
 form.elements.rate.required=false
 form.elements.rate.value=''
 form.oninput=()=>previewRate()
 previewRate()
 form.onsubmit=async e=>{e.preventDefault();let v=Object.fromEntries(new FormData(e.target));for(let k in blank)if(typeof blank[k]=='number')v[k]=Number(v[k]);rateInputs(v);v.residual=Number(v.residual);v.sourceKey=x.sourceKey||'';v.initial=x.initial||null;v.hits=x.hits||[];
 if(v.initial&&v.method=='Extracted'&&Object.keys(labels).some(k=>!['method','reason','status'].includes(k)&&String(v[k])!=String(v.initial[k])))v.method='Corrected'
 if((original||v.method=='Professional override'||v.sourceKey)&&!v.reason.trim())return toast('Explain the decision or correction.')
 v.warnings=x.warnings||[];if(v.warnings.length&&!$('reviewNumbers').checked)return toast('Resolve the number warnings and confirm the figures.');v.assessment=[0,1,2,3,4].map(i=>$('check'+i).value);if(v.status=='Approved'&&v.assessment.some(v=>v!='Yes'))return toast('Complete the recognition checklist or save as Draft');if(e.target.dataset.saving)return;e.target.dataset.saving=1;let err=$('saveError');err.innerText='Saving…';try{await api('save',{items:[v],edit:original,version:x.version})}catch(ex){err.innerText=ex.message;err.scrollIntoView({block:'center'});return}finally{delete e.target.dataset.saving}mode=1;await loadCompany();toast('Saved '+v.id+' • local record')}
}
let current
async function detail(i){let x=current=db.items.find(a=>a.id==tableData[i][0]);page=0;if(x.side&&x.side!="Lessee")return lessDetail(x);let r=await api('calc',{x});render(x.id+' • '+x.name,btn('Delete lease','deleteCurrentLease()')+btn('Audit file','file5()')+btn('Version history','events(current.id)')+(x.sourceKey?btn('Original','openOriginal()'):'')+btn('What if & timeline','simulate()')+btn('Remeasurement preview','revision5()')+(canWrite()?btn('Edit lease','edit(current,current.id)'):'')+' '+btn('Formula workbook','working()')+explain(x,r)+evidence(x)+' '+btn('Back','show(0)')+'<p>'+esc(x.status)+' • '+esc(x.kind)+' • '+esc(x.timing)+' • '+esc(x.rate)+'% • '+r.length+' months</p><details><summary>Evidence & notes</summary><pre style="white-space:pre-wrap">'+esc(x.notes)+'</pre></details>'+table(['Month','Opening liability','Interest','Rent','Principal','Closing liability','Opening ROU','Depreciation','Closing ROU','Exempt expense'],r).replace(/onclick="show\(page\+1\)"/g,'onclick="allDetail()"'))}
async function allDetail(){let r=await api('calc',{x:current});Array.from(view.querySelectorAll('section')).at(-1).outerHTML=table(head,r).replace('</tbody>',r.slice(60).map(x=>'<tr>'+x.map(t=>'<td>'+num(t)).join('')).join('')+'</tbody>').replace(btn('Next ›','show(page+1)'),'')}
const gl=['150001 ROU','150002 Accumulated depreciation','250001 Lease liability','510001 Finance cost','520001 Depreciation','110001 Cash clearing','230001 Restoration provision','530001 Exempt expense','140001 Prepaid / accrued rent']
function controls(){return '<section><h3>Company chart of accounts</h3><p>Optional mapping CSV · use the provided template.</p><input type=file id=mapfile accept=".csv"><button onclick="mapping5()">Read mapping</button><div class=grid>'+gl.map((g,i)=>'<label>'+g.slice(7)+'<input id=g'+i+' value="'+esc(db.config.gl?.[i]||g)+'"></label>').join('')+'<label>Lock through<input type=month id=lock value="'+esc(db.config.lock)+'"></label></div><p>Clear the month to reopen. This restricts edits by commencement month. Company data stays on this computer.</p>'+btn('Save controls','setGL()')+'</section>'}
async function setGL(){await api('config',{config:{...db.config,gl:gl.map((x,i)=>$('g'+i).value||x),lock:$('lock').value}});await loadCompany();toast('Controls saved')}
let grouping=0
function journals(r){
 let sets=new Map(),lookup=new Map(db.items.map(x=>[x.id,x]))
 for(let a of r){let x=lookup.get(a[0]),key=[co.value,a[1],a[0]][grouping],v=sets.get(key)||Array(9).fill(0),z=x.start>=lo.value&&x.kind=='Recognised'?x.restore:0
 ;[a[5],-a[6],a[8]-a[12],a[10],a[6],0,-z,a[15],x.kind!='Recognised'?a[11]-a[15]:0].forEach((n,i)=>v[i]+=n);sets.set(key,v)}
 let lines=[];for(let [k,v] of sets){v=v.map(x=>Math.round(x*100));v[5]=-v.reduce((a,b)=>a+b,0);v.forEach((n,i)=>{if(n)lines.push([k,db.config.gl?.[i]||gl[i],Math.max(0,n)/100,Math.max(0,-n)/100])})}
 return ['Company','Area','Lease'].map((x,i)=>btn(x,'grouping='+i+';show(0)')).join(' ')+'<p>Net period movements • scheduled settlement through cash clearing. Review before posting.</p>'+table(['Group','GL','Debit','Credit'],lines)
}
function download(){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(db.items,null,2)]));a.download='Leases.json';a.click()}
async function bulk(f){
 if(f && /800 Lessees/i.test(f.name) && co.value!=='Portfolio Demo'){toast('Choose Portfolio Demo for the 800 Lessees workbook. Demo800 rates are ready there.');return}
 if(!f)return
 let c=co.value,el=$('batchProgress'),file=$('batchFile');file.disabled=true
 animate(1,'Register import');paint('Validating register',f.name,0)
 try{
 el.innerText='Reading and validating '+f.name+'…'
 let items
 if(/\.json$/i.test(f.name))items=JSON.parse(await f.text())
 else{let data=await new Promise((ok,fail)=>{let fr=new FileReader;fr.onload=()=>ok(fr.result.split(',')[1]);fr.onerror=fail;fr.readAsDataURL(f)})
 items=await api('parseBulk',{data,name:f.name})}
 if(!Array.isArray(items)||!items.length)throw Error('No lease rows found')
 if(co.value!==c)throw Error('Company changed. Please reselect the file.')
 items.forEach(x=>{if(x.overrideRate!==undefined&&x.overrideRate!==''||!x.implicitStatus&&x.kind=='Recognised')x.status='Draft'});if(person.role=='Accountant')items.forEach(x=>x.status='Draft');let approved=items.filter(v=>v.status==='Approved').length
 let sample=c==='Portfolio Demo' && items.length===50 && Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('')==='06881c126677d35579c99c3d93097fa858a48e6dcad26412d461200f72afce51'
 if(sample && items.every(x=>db.items.some(y=>y.id===x.id))){stopRun();mode=0;await loadCompany(c);return}
 if(!sample && !confirm('Import '+items.length+' records into '+c+'? '+approved+' approved leases will enter reports. Only continue if the source approvals are trusted.')){el.innerText='Cancelled. No data saved.';return}
 el.innerText='Saving '+items.length+' leases…'
 paint('Saving register',f.name,0)
 await api('save',{c,items,bulk:true,filename:f.name});let seconds=(performance.now()-run.started)/1000;stopRun();mode=0;await loadCompany(c);view.insertAdjacentHTML('afterbegin','<section><b>Register imported in '+secs(seconds)+'</b> &nbsp; '+num(items.length)+' rows • '+approved+' approved • '+(items.length-approved)+' drafts</section>')
 }catch(e){el.innerText=e.message;toast(e.message)}
 finally{stopRun();file.value='';file.disabled=false}
}
let warnings=[],originalURL='';async function readDoc(f,data){
 warnings=[]
 let timeout
 let text=await Promise.race([readPages(f,data),new Promise((_,no)=>timeout=setTimeout(()=>no(Error('OCR time limit. Split the document or enter manually.')),600000))]).finally(()=>clearTimeout(timeout));paint('Extracting clauses',f.name,run.count);const original=text;text=text.replace(/[ \t]+(?=(?:Rent|Timing|Step|Every|Free|Deposit|Currency|Term|Branch|Start|Vendor|Name)\s*[:=])/gi,'\n');let h=await api('analyze',{text}),x={...blank,hits:h.hits,warnings,notes:original,id:f.name.split('.')[0],rent:'',rate:'',start:'',term:''}
 if(!text.replace(/Page \d+/g,'').trim())toast('No text detected. Transcribe manually.')
 Object.assign(x,h.fields)
 for(let k in labels){let m=text.match(new RegExp('^'+k+'\\s*[:=]\\s*(.+)$','im'));if(m&&!['notes','status','kind','timing','include'].includes(k)){let value=m[1].trim();if(typeof blank[k]!='number')x[k]=value;else if(/^[\d,.]+%?$/.test(value))x[k]=value.replace(/[, %]/g,'')}}
 if(/payable in advance|monthly in advance|timing:\s*advance/i.test(text))x.timing='Advance'
 for(let [k,pattern] of Object.entries({rent:/(?:monthly rent|मासिक किराया|માસિક ભાડું)\s*(?:is|of|:)?\s*(?:INR|Rs\.?|₹)?\s*([\d,]+(?:\.\d+)?)/i,term:/(\d+)\s*(?:months|महीने|મહિના)/i,start:/\b(20\d\d-\d\d)\b/,rate:/(?:discount rate|IBR)\D{0,10}(\d+(?:\.\d+)?)\s*%/i})){
 let m=text.match(pattern);if(!x[k]&&m)x[k]=m[1].replaceAll(',','')}
 const m=text.match(/(?:Currency|Payment currency)\s*:\s*([A-Z]{3})/i);if(m)x.currency=m[1].toUpperCase()
 return x
}
function evidence(x){
 let hits=x.hits||[]
 if(!hits.length)return ''
 return '<section><details open><summary><b>Suggested clauses • '+hits.length+'</b></summary><p>Local text classifier. Match scores indicate phrase similarity, not certainty. Check all amounts against the original. Unmatched clauses may still matter.</p><div style="max-height:235px;overflow:auto">'+hits.map(([p,k,v,t])=>'<p><b>Page '+esc(p)+' / '+esc(labels[k]||k)+' / '+esc(v)+'%</b><br>'+esc(t)+'</p>').join('')+'</div></details></section>'
}
async function readPages(f,data){
 let pdf=/\.pdf$/i.test(f.name),a=$('progress')
 if(/\.(txt|docx)$/i.test(f.name))return api('read',{data,name:f.name})
 if(pdf&&!$('forceOCR').checked){
 try{let t=await api('read',{data,name:f.name})
 if(t.split(/Page \d+\n/).slice(1).every(x=>x.trim().length>65)){a.innerText='Digital text detected';return t}}catch{}
 }
 let url=location.href+'/ocr/',worker,second,parts=[],language=$('lang').value.split('+'),page=1
 try{
 worker=await Tesseract.createWorker(language,1,{workerPath:url+'worker.min.js',corePath:url+'tesseract-core-lstm.wasm.js',langPath:url.slice(0,-1),cacheMethod:'none',workerBlobURL:false,logger:m=>{a.innerText='Page '+page+' • '+m.status+' '+Math.round(100*m.progress)+'%'}})
 if(language.length>1)second=await Tesseract.createWorker(['eng'],1,{workerPath:url+'worker.min.js',corePath:url+'tesseract-core-lstm.wasm.js',langPath:url.slice(0,-1),cacheMethod:'none',workerBlobURL:false})
 let n=1
 for(let i=0;i<n;i++){
 page=i+1
 let img=await api('scan',{data,name:f.name,index:i});n=img.n
 let {data:r}=await worker.recognize(img.image)
 if(second){
 let compare=(await second.recognize(img.image)).data.text
 let amounts=t=>(t.replaceAll(',','').match(/\d{3,}/g)||[])
 let one=amounts(r.text),two=amounts(compare)
 if(one.join()!=two.join())warnings.push('Page '+page+' — first reading: '+(one.join(' / ')||'none')+'; alternate reading: '+(two.join(' / ')||'none')+'. Compare the original and correct the inputs.')
 }
 parts.push('Page '+page+'\n'+r.text)
 }
 return parts.join('\n')
 }finally{if(second)await second.terminate();if(worker)await worker.terminate();a.innerText='OCR finished. Check all pages.'}
}
function explain(x,r){
 let a=r[0],advance=x.timing=='Advance'?a[3]:0,ex=x.kind!='Recognised'
 return '<section><h3>How the first month works</h3>'+(ex?'<p>Spread all scheduled rent evenly over '+r.length+' months. Monthly exempt expense is '+cash(a[9])+'.</p>':'<p>1. Discount each payment at '+num(x.rate/12)+'% per month. The unpaid amount today is <b>'+cash(a[1])+'</b>.</p><p>2. Add day-one rent '+cash(advance)+', costs '+cash(x.cost)+' and restoration '+cash(x.restore)+'. Deduct incentives '+cash(x.credit)+'. Opening right-of-use asset = <b>'+cash(a[6])+'</b>.</p><p>3. Divide this asset by '+r.length+' months. First depreciation = <b>'+cash(a[7])+'</b>.</p><p>4. Interest = opening liability × monthly rate = '+cash(a[2])+'. Closing debt = opening debt + interest − payment against debt = <b>'+cash(a[5])+'</b>. Advance rent paid on day one is already excluded.</p>')+'<p>Deposit '+cash(x.deposit||0)+' and monthly services '+cash(x.maintenance||0)+' are shown separately. Renewal months included = '+(r.length-x.term)+'.</p></section>'
}
async function working(){
 toast('Building monthly formulas…')
 let b=await api('working',{x:current}),a=document.createElement('a')
 a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(b),ch=>ch.charCodeAt(0))]));a.download=current.id+'-workings.xlsx';a.click();toast('Workbook prepared')
}
function checklist(){
 return '<section><details><summary>Ind AS 116 coverage • review before signing</summary><p>Partial coverage only. The schedule supports fixed monthly lessee payments, exemptions and basic asset and debt movements. Amounts are scheduled, not verified cash.</p><p>¶¶ 3–21 • Confirm scope, combination, components, standalone prices, control, enforceability and options.</p><p>¶¶ 22–46 • Review indexed amounts, guarantees, purchase rights, useful life, impairment, modifications and remeasurement outside this model.</p><p>¶¶ 47–60 • Add class-level disclosures, actual cash, exempt expense split, variable expense, sublease income, sale gains, commitments, restrictions, risk information and comparatives. Check maturity bands against actual contracts.</p><p>¶¶ 61–103 • Lessor, sublease and sale-and-leaseback accounting require separate review.</p></details></section>'
}

document.body.className=localStorage.theme||'';motionState();
let person={},sid=sessionStorage.leaseSID||''
const canWrite=()=>['Administrator','Accountant'].includes(person.role)
async function welcome(){
 if(sid)try{person=await api('me');return enter()}catch{sid=''}
 let first=await api('setup')
 $('gate').innerHTML='<form id=sign style="width:min(420px,94vw)"><div style="font-size:29px;font-weight:700;color:#fff4dc">◉ LEASE 360</div><section><h2>'+(first?'Create your administrator':'Sign in')+'</h2><p>'+(first?'Choose your own login for this computer. Keep your password safe.':'Your data stays on this computer.')+'</p><label>User name<input id=loginName autocomplete=username required></label><br><label>Password<input type=password id=loginPass autocomplete='+(first?'new-password':'current-password')+' minlength=8 required></label><br><button class=primary>'+(first?'Create administrator':'Sign in')+'</button></section></form>'
 $('sign').onsubmit=async e=>{e.preventDefault();person=await api('login',{user:$('loginName').value,pwd:$('loginPass').value});sid=sessionStorage.leaseSID=person.sid;enter()}
}
function enter(){
 $('gate').remove()
 $('who').innerText=person.name+' / '+person.role
 for(let b of document.querySelectorAll('button')){
 let t=b.innerText
 if(['＋ Company','Backup now','Exit application'].includes(t)&&!person.owner||['↑ Bulk upload','＋ New lease','Document intake'].includes(t)&&!canWrite())b.hidden=true
 }
 period();loadCompany('')
}
async function logout(){await api('logout');sessionStorage.removeItem('leaseSID');location.reload()}
async function users(){
 let s='<section><b>'+esc(person.name)+' / '+esc(person.role)+'</b> &nbsp; '+btn('Sign out','logout()')+'<h3>Change your password</h3><input id=oldP type=password placeholder="Current password"> <input id=newP type=password placeholder="New password"> '+btn('Change password','changePass()')+'</section>'
 if(person.owner){
 let u=await api('users');window.members=u
 s+='<section><h3>User access</h3><p>Assign each account to one company. Limit areas with exact names separated by commas. Leave areas blank to grant the whole company. Only the workspace owner manages users and backups. Accountants prepare drafts. Reviewers, Approvers and CFOs can approve another user’s drafts. Auditors can read and export. Administrators control settings and may approve directly.</p><table><tr><th>User</th><th>Role</th><th>Scope</th><th>Status</th><th>Access</th></tr>'+u.map(([n,r,a,c,z],i)=>'<tr><td>'+esc(n)+'</td><td>'+esc(r)+'</td><td>'+esc(c||((n==person.name)?'Owner':'Unassigned'))+' / '+esc(z?JSON.parse(z).join(', ')||'All areas':'—')+'</td><td>'+(a?'Active':'Disabled')+'</td><td>'+(n===person.name?'Current account':btn(a?'Disable':'Enable','toggleUser('+i+')'))+'</td></tr>').join('')+'</table><h3>Create account or reset access</h3><div class=grid><label>Company<select id=memberCompany>'+opt([co.value,...db.companies.filter(v=>v!=co.value)])+'</select></label><label>Areas<input id=memberAreas placeholder="e.g. Pune, Mumbai"></label></div><br><input id=member placeholder="User name"> <select id=memberRole>'+opt(['Accountant','Reviewer','Approver','CFO','Auditor','Administrator'])+'</select> <input type=password id=memberPass placeholder="At least 8 characters"> '+btn('Save account','addUser()')+'</section>'
 }
 render('User controls',s)
}
async function changePass(){await api('password',{old:oldP.value,pwd:newP.value});toast('Password updated');users()}
async function toggleUser(i){await api('disable',{user:members[i][0]});users()}
async function addUser(){
 if(members.some(a=>a[0]===member.value.trim().toLowerCase())&&!confirm('Replace this user’s role and password and activate the account?'))return
 await api('user',{user:member.value,role:memberRole.value,pwd:memberPass.value,company:memberCompany.value,areas:memberAreas.value.split(',')});users()
}
function review(x){
 let s=rateDisplay(x.selection)+'<p>Prepared by '+esc(x.maker||'Legacy import')+' / Approved by '+esc(x.checker||'Pending')+'</p>'
 if(x.status!='Draft'||x.maker==person.name||!['Administrator','Reviewer','Approver','CFO'].includes(person.role))return s
 return s+'<section><h3>Independent approval</h3><p>Compare all terms with the source, including any OCR warnings.</p>'+Object.keys(labels).map(k=>'<div><b>'+esc(labels[k])+'</b> '+esc(x[k])+'</div>').join('')+(x.warnings||[]).map(t=>'<p>'+esc(t)+'</p>').join('')+['Scope verified','Identified asset confirmed','Economic benefits confirmed','Use directed by customer','All numbers, term, rate and elections verified'].map((v,i)=>'<p><input type=checkbox id=review'+i+'> '+v+'</p>').join('')+btn('Approve draft','approveDraft()')+'</section>'
}
async function approveDraft(){let checks=[0,1,2,3,4].map(i=>$('review'+i).checked?'Yes':'Review');await api('approve',{id:current.id,snapshot:current,checks});mode=1;await loadCompany();toast('Draft approved')}
let run=null,docs=[],batchInfo=[],chosen=null,objectURL='',changes=[]
const secs=n=>Math.floor(n/60).toString().padStart(2,'0')+':'+(n%60).toFixed(1).padStart(4,'0')
function animate(n,kind){
 toast('');let panel=document.createElement('dialog');document.body.append(panel)
 panel.innerHTML='<div class="flow"><div class="orbit"><div class="paper"><i></i></div></div><b>LEASE 360</b></div><div style="padding:26px;flex:1"><b>'+kind+'</b><h2 id=phase>Reading files</h2><div id=now></div><progress id=bar max="'+n+'" value="0"></progress><p id=clockNow></p><div id=countNow></div><div id=logline></div><br>'+(kind=='Agreement batch'?btn('Pause','pauseRun(this)')+' '+btn('Stop after file','run.stop=true;run.paused=false'):'')+'</div>'
 panel.showModal();panel.oncancel=e=>e.preventDefault()
 let started=performance.now()
 run={paused:false,stop:false,panel,started,n,count:0}
 run.interval=setInterval(()=>{let t=(performance.now()-started)/1000;$('clockNow').innerText='Elapsed '+secs(t)+(run.count&&run.count<n?'   /   Estimated remaining '+secs(t/run.count*(n-run.count)):'');$('logline').innerText=$('progress')?.innerText?.startsWith('Page ')?$('progress').innerText:''},100)
}
function pauseRun(b){run.paused=!run.paused;b.innerText=run.paused?'Resume':'Pause';if(run.paused)$('phase').innerText='Pausing after this file'}
function paint(phase,name,count){if(!run)return;$('phase').innerText=phase;$('now').innerText=name;$('bar').value=run.count=count;$('countNow').innerText=count+' of '+run.n+' completed'}
function stopRun(){if(run){clearInterval(run.interval);run.panel.remove();run=null}}
function chooseResult(x){
 let t=x.notes||''
 if(t.replace(/Page \d+/g,'').trim().length<12)return ['Pending','Unreadable • retry OCR or enter manually']
 if(x.warnings?.length)return ['Pending','Conflicting numeric readings']
 if(/\b(invoice|electricity bill|bank statement)\b/i.test(t)&&!/\blease agreement\b/i.test(t))return ['Rejected','Appears unrelated • verify document type']
 if(/no (specified|identified) asset|supplier chooses any/i.test(t))return ['Rejected','No identified asset indicated']
 if(/guarantees a residual|repurchase right|intermediate lessor|renewal option|(?<!no )purchase option exists|sublease|termination right|sale and leaseback|amendment|requires separate specialist|early termination|further .*may be elected/i.test(t)||Number(x.renew)>0||x.purchase||x.variable||Number(x.deposit)>0)return ['Pending','Options or special terms need judgement']
 if(!(x.term>0&&x.rent!==''&&x.start))return ['Pending','Confirm commencement, rent or term']
 if(!/exclusive use|exclusive possession|tenant controls|right to control/i.test(t))return ['Pending','Verify control and asset identification']
 if(x.term<=12&&/no purchase option/i.test(t)){x.kind='Short term';return ['Exempted','Short term • election required']}
 if(x.term<=12)return ['Pending','Verify purchase and extension rights']
 if(/low.value asset/i.test(t)){x.kind='Low value';return ['Exempted','Low value • eligibility and election required']}
 return ['Qualified','Identified use and core terms detected • verify']
}
async function processFiles(list,retry=false){
 let files=Array.from(list),area=$('intakeArea').value.trim()
 if(!files.length)return toast("Select one or more documents first")
 if(await presetPDF(files))return
 if(!area)return toast('Choose a document area first')
 let batch=await api('beginBatch',{area}),done=0,state='Completed',fail=''
 animate(files.length,'Agreement batch')
 try{
 for(let f of files){
  while(run.paused&&!run.stop)await new Promise(resolve=>setTimeout(resolve,150))
  if(run.stop){state='Stopped';break}
  let t=performance.now()
  paint('Reading document',f.name,done)
  let data=await new Promise((ok,no)=>{let fr=new FileReader;fr.onload=()=>ok(fr.result.split(',')[1]);fr.onerror=no;fr.readAsDataURL(f)})
  let x,result
  try{
   paint('Reading pages & OCR',f.name,done)
   x=await readDoc(f,data);x.area=area;result=chooseResult(x)
  }catch(e){x={...blank,id:f.name.split('.')[0],area,rent:'',start:'',rate:'',term:''};result=['Pending','Unable to read • '+String(e.message).slice(0,120)]}
  paint('Saving assessment',f.name,done)
  await api('putDoc',{data,batch,retry,fields:x,name:f.name,category:result[0],reason:result[1],seconds:(performance.now()-t)/1000,language:$('lang').value})
  paint('Stored',f.name,++done)
 }
 }catch(e){state='Interrupted';fail=e.message}
 finally{stopRun()}
 await api('finishBatch',{batch,state,summary:done+' of '+files.length+' saved. '+fail})
 await historyBatches(batch)
}
async function historyBatches(k){
 batchInfo=await api('batches')
 if(k)return summary(batchInfo.findIndex(v=>v[0]==k))
 render('Upload history',btn('Undo import','manage(1)')+'<section><p>Open a batch to see its results and original files.</p><table><tr><th>Batch</th><th>Area</th><th>User</th><th>Started</th><th>Elapsed</th><th>State</th></tr>'+batchInfo.map(([id,a,u,t,d,s],i)=>'<tr onclick="summary('+i+')"><td>'+esc(id)+'</td><td>'+esc(a)+'</td><td>'+esc(u)+'</td><td>'+esc(t)+'</td><td>'+secs(d)+'</td><td>'+esc(s)+'</td></tr>').join('')+'</table></section>')
}
let activeBatch
async function summary(i,filter='All'){
 activeBatch=i
 let [batch,area,user,stamp,time,state,info]=batchInfo[i]
 docs=await api('listDocs',{batch})
 let cats=['Qualified','Exempted','Rejected','Pending'],colors=['#3f967c','#d0a04e','#cc6462','#9562c5'],angle=0,grad=[],n=docs.length
 let stats=cats.map((c,j)=>{let a=docs.filter(d=>d.category==c),from=angle;angle+=a.length*360/(n||1);grad.push(colors[j]+' '+from+'deg '+angle+'deg');return '<button style="text-align:left;border-left:6px solid '+colors[j]+'" onclick="summary('+i+',\''+c+'\')">'+c+'  ·  '+a.length+'<p style="font-weight:400;margin:3px 0">'+esc([...new Set(a.map(x=>x.reason))].slice(0,2).join(' / '))+'</p></button>'}).join('')
 render('Processing summary','<p>'+esc([batch,area,user,stamp,state,info].join('   /   '))+'</p><section class=row><div style="text-align:center;width:230px"><div class=donut style="background:conic-gradient('+grad.join(',')+')"><div>'+n+'<br><small>uploaded</small></div></div><h3>Time taken '+secs(time)+'</h3></div><div style="flex:1;display:grid;gap:6px">'+stats+'</div></section><p>Provisional intake results. Exemptions need election and approval. No document enters accounting automatically.</p>'+btn('All files','summary('+i+')')+' '+btn('Download results','exportSummary()')+' '+btn('Upload history','historyBatches()')+' '+btn('Lease register','go(1)')+'<section><table><tr><th>Document</th><th>Finding</th><th>Reason</th><th>Decision</th><th>Review</th></tr>'+docs.map((d,j)=>filter!='All'&&filter!=d.category?'':'<tr><td>'+esc(d.name)+'</td><td>'+esc(d.category)+'</td><td style="white-space:normal;text-align:left;min-width:155px">'+esc(d.reason)+'</td><td>'+esc(d.decision||'Open')+'</td><td>'+btn('Open','openDoc('+j+')')+'</td></tr>').join('')+'</table></section>')
}
function exportSummary(){
 head=['Batch','Area','Document','Finding','Reason','Decision','Lease','Language','Read seconds','Total seconds']
 tableData=docs.map(d=>[batchInfo[activeBatch][0],d.area,d.name,d.category,d.reason,d.decision||'Open',d.lease||'',d.language,d.seconds,batchInfo[activeBatch][4]])
 csv()
}
async function sourceView(key){
 let r=await api('source',{key}),ext=r.name.toLowerCase().split('.').pop()
 let type=({jpg:'image/jpeg',jpeg:'image/jpeg',png:'image/png',webp:'image/webp',pdf:'application/pdf',bmp:'image/bmp',txt:'text/plain'})[ext]||'application/octet-stream'
 if(objectURL)URL.revokeObjectURL(objectURL)
 objectURL=URL.createObjectURL(new Blob([Uint8Array.from(atob(r.data),c=>c.charCodeAt(0))],{type}))
 let inner=type.startsWith('image/')?'<img style="width:100%" src="'+objectURL+'">':type=='application/pdf'?'<iframe style="width:100%;height:480px" src="'+objectURL+'"></iframe>':''
 return '<section><b>'+esc(r.name)+'</b> &nbsp; <a download="'+esc(r.name)+'" href="'+objectURL+'">Download original</a><p>'+esc(r.item.category)+' / '+esc(r.item.reason)+'</p>'+inner+'<pre style="white-space:pre-wrap">'+esc(r.item.fields.notes)+'</pre></section>'
}
async function openDoc(j){
 let d=chosen=docs[j],panel=await sourceView(d.key)
 render(d.name,panel+(canWrite()&&!d.lease?btn('Check extracted fields','fromDoc(false)')+' '+btn('Enter manually','fromDoc(true)')+' '+btn('Retry OCR','retryDoc()')+' '+btn('Mark unrelated','rejectDoc()'):'')+(d.lease?'<p>Linked lease '+esc(d.lease)+'</p>':'')+' '+btn('Back to batch','summary(activeBatch)'))
}
async function rejectDoc(){let reason=prompt('Document your decision and evidence');if(reason?.trim()){await api('rejectDoc',{key:chosen.key,reason});summary(activeBatch)}}
async function retryDoc(){
 let d=chosen,r=await api('source',{key:d.key});go(7);$('intakeArea').value=d.area;$('forceOCR').checked=true;$('lang').value=d.language
 let dt=new DataTransfer();dt.items.add(new File([Uint8Array.from(atob(r.data),a=>a.charCodeAt(0))],d.name));$('docFiles').files=dt.files;$('docFiles').dataset.retry='1';toast('Choose language, then click Process documents.')
}
async function fromDoc(manual){
 let d=chosen,x=manual?{...blank,area:d.area,id:d.fields.id,rent:'',term:'',rate:'',start:'',notes:d.fields.notes}:d.fields
 edit({...x,sourceKey:d.key,method:manual?'Professional override':'Extracted',initial:d.fields})
}
async function events(ref=''){
 changes=await api('events',{ref})
 render('Audit history','<section><p>Latest 300 visible events. Choose a row to compare saved versions.</p><table><tr><th>Time</th><th>User</th><th>Action</th><th>Reference</th><th>Reason</th></tr>'+changes.map((v,i)=>'<tr onclick="compareEvent('+i+')">'+v.slice(0,5).map(x=>'<td>'+esc(x)+'</td>').join('')+'</tr>').join('')+'</table></section>')
}
function compareEvent(i){
 let v=changes[i],old=JSON.parse(v[5])||{},now=JSON.parse(v[6])||{}
 render(v[2],'<p>'+esc(v.slice(0,5).join(' / '))+'</p>'+btn('Back to history','events()')+'<section><table><tr><th>Field</th><th>Previous</th><th>Saved</th></tr>'+[...new Set([...Object.keys(old),...Object.keys(now)])].filter(k=>JSON.stringify(old[k])!==JSON.stringify(now[k])).map(k=>'<tr><td>'+esc(labels[k]||k)+'</td>'+[old,now].map(o=>'<td style="white-space:pre-wrap;max-width:320px;overflow-wrap:anywhere">'+esc(JSON.stringify(o[k]))+'</td>').join('')+'</tr>').join('')+'</table></section>')
}
async function queue(){
 await loadCompany()
 window.queueData=[...db.pending,...db.items.filter(x=>x.status=='Draft')]
 render('Approval queue','<section>'+(['Reviewer','Approver','CFO','Administrator'].includes(person.role)?btn('Approve selected reviewed drafts','bulkApprove()'):'')+'<p>Review each source first. Overrides, revisions and warnings require individual review.</p><table><tr><th>Lease</th><th>Maker</th><th>Method</th><th>View</th></tr>'+queueData.map((x,i)=>'<tr><td>'+esc(x.id)+'</td><td>'+esc(x.maker)+'</td><td>'+esc(x.method)+'</td><td>'+(x.maker!=person.name&&x.selection?.source!='Override'&&x.method!='Professional override'&&!x.warnings?.length&&!db.pending.includes(x)&&x.assessment?.every(v=>v=='Yes')?'<input type=checkbox class=checkedRow value="'+i+'"> ':'')+btn('Review','proposal('+i+')')+'</td></tr>').join('')+'</table></section>')
}
async function bulkApprove(){
 let items=Array.from(document.querySelectorAll('.checkedRow:checked'),a=>queueData[Number(a.value)])
 if(items.length&&confirm('I independently reviewed the evidence and verified all recognition and payment terms for '+items.length+' drafts. Approve?')){await api('approveMany',{items,confirmed:true});await queue()}
}
async function proposal(i){
 current=queueData[i]
 let x=current,src=x.sourceKey?await sourceView(x.sourceKey):'',old=db.items.find(v=>v.id==x.id)
 render('Review '+x.id,'<p>'+esc(x.reason)+'</p>'+btn('Lease history','events(current.id)')+(db.pending.includes(x)&&x.maker!=person.name&&['Approver','CFO','Administrator','Reviewer'].includes(person.role)?btn('Decline revision','decline()'):'')+src+'<section><table><tr><th>Component</th><th>Current / extracted</th><th>Proposed</th></tr>'+Object.keys(labels).map(k=>'<tr><td>'+esc(labels[k])+'</td><td style="white-space:normal">'+esc((old.status=='Approved'?old:x.initial)?.[k])+'</td><td style="white-space:normal">'+esc(x[k])+'</td></tr>').join('')+'</table></section>'+review(x))
}
async function decline(){let reason=prompt('Reason for declining');if(reason){await api('returnDraft',{id:current.id,snapshot:current,reason});queue()}}

async function openOriginal(){render('Source agreement',await sourceView(current.sourceKey))}
let registry=[],quoteSerial=0
const field=(k,t,v='',type='text')=>'<label>'+t+'<input name="'+k+'" type="'+type+'" step="any" value="'+esc(v)+'"></label>'
const selectField=(k,t,list,v)=>'<label>'+t+'<select name="'+k+'">'+list.map(j=>'<option '+(j==v?'selected':'')+'>'+esc(j)+'</option>').join('')+'</select></label>'
function rateDisplay(a){
 if(!a)return '<p>Existing record • verify the rate before editing.</p>'
 return '<div style="padding:14px;border-left:4px solid #b68e50"><b>'+esc(a.source)+' · '+esc(a.currency)+' · '+esc(a.nominal)+'% nominal annual</b> &nbsp; '+(Number(a.nominal)/12).toFixed(6)+'% monthly<p>'+esc([a.date,a.months?a.months+' months':'',a.profile,a.id,a.basis,a.adjusted!=null?a.adjusted+'% annual':'',a.reference].filter(Boolean).join(' / '))+'</p>'+(a.benchmark?'<p>Override replaces '+esc(a.benchmark.id)+' at '+esc(a.benchmark.nominal)+'% nominal.</p>':'')+'</div>'
}
async function master(){
 registry=await api('rates')
 let manage=person.role=='Administrator'
 let s='<p>Use the implicit rate when readily determinable. Otherwise match a company borrowing rate at commencement. A profile identifies comparable security, funding value and economic environment.</p>'
 if(manage)s+='<section><h3>Add an IBR band</h3><form id=band><div class=grid>'+field('currency','Currency code','INR')+field('profile','Comparable risk profile','Standard')+field('from','Effective from','','date')+field('until','Valid through','','date')+field('min','Term from • months','1','number')+field('max','Through • months','60','number')+field('base','Borrowing rate %','','number')+selectField('basis','Annual convention',['Nominal','Effective'],'Nominal')+field('security','Security adjustment • bp','0','number')+field('credit','Credit adjustment • bp','0','number')+field('other','Other adjustment • bp','0','number')+field('reference','Bank reference and rationale')+'<label>Sanction letter PDF · optional<input type=file id=bankpdf accept=".pdf"></label></div><p id=adjust>Signed adjustments in basis points. 100 bp adds one percentage point. Avoid double counting risks already in the base rate.</p><button class=primary>Save IBR band</button></form></section>'
 s+='<section><h3>Company rate history</h3><table><tr><th>Profile</th><th>From / through</th><th>Months</th><th>Base %</th><th>Security / credit / other bp</th><th>Adjusted %</th><th>Actions</th></tr>'+registry.map((a,i)=>'<tr><td>'+esc(a.currency+' · '+a.profile)+'</td><td>'+esc(a.from+' / '+a.until)+'</td><td>'+a.min+' – '+a.max+'</td><td>'+a.base+'</td><td>'+esc([a.security,a.credit,a.other].join(' / '))+'</td><td>'+a.adjusted+' '+esc(a.basis)+'</td><td>'+(a.retired?'Retired':manage?btn('Retire','retireBand('+i+')'):'Active')+(a.attached&&!person.areas.length?btn('PDF','letter('+i+')'):'')+'</td></tr><tr><td colspan=7 style="white-space:normal">'+esc(a.id+' · '+a.reference+' · '+a.creator+' · '+a.created)+'</td></tr>').join('')+'</table><p>Retire an incorrect band and add a replacement. Approved schedules retain their original rate snapshot.</p></section>'
 render('Discount rate & IBR master',s)
 if(manage){
 let form=$('band')
 form.oninput=()=>{let a=Object.fromEntries(new FormData(form));$('adjust').innerText='Adjusted annual rate '+(+a.base+(+a.security + +a.credit + +a.other)/100).toFixed(4)+'% · '+a.basis}
 form.onsubmit=async e=>{e.preventDefault();let entry=Object.fromEntries(new FormData(form)),c=co.value,f=$('bankpdf').files[0]
 if(f&&f.size>12000000)return toast('PDF exceeds 12 MB')
 let data=f?await new Promise((ok,no)=>{let r=new FileReader;r.onload=()=>ok(r.result.split(',')[1]);r.onerror=no;r.readAsDataURL(f)}):''
 await api('addRate',{entry,data,c});toast('Rate band saved');master()}
 }
}
async function retireBand(i){let reason=prompt('Why is this band being retired?');if(reason){await api('retire',{id:registry[i].id,reason});master()}}
async function letter(i){let a=document.createElement('a'),data=await api('letter',{id:registry[i].id});a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(data),c=>c.charCodeAt(0))],{type:'application/pdf'}));a.download=registry[i].id+'.pdf';a.click()}
function rateEditor(x){
 return '<section><h3>Discount rate at commencement</h3><p>First assess whether the implicit rate is readily determinable. A stated interest rate alone is insufficient. The full-month model uses day 1 unless you specify the exact commencement date for band selection.</p><div class=grid>'+field('currency','Currency code',x.currency||'INR')+field('rateDate','Exact date for lookup',x.rateDate||'','date')+selectField('implicitStatus','Implicit rate available?',['Review','Available','Unavailable'],x.implicitStatus)+field('implicitRate','Determined implicit %',x.implicitRate??'','number')+field('profile','IBR profile',x.profile||'Standard')+field('overrideRate','Override IBR % • optional',x.overrideRate??'','number')+selectField('inputBasis','Implicit / override convention',['Nominal','Effective'],x.inputBasis)+field('rateEvidence','Rate evidence or override reason',x.rateEvidence||'')+'</div><p><input name=comparable type=checkbox value=Yes '+(x.comparable?'checked':'')+'> I verified similar security, term, asset value and economic environment for this IBR.</p><div id=quoteResult></div><p>Record support for overrides. Currency views are separate and do not translate balances.</p></section>'
}
function rateInputs(v){
 let f=$('form')
 for(let k of ['currency','rateDate','implicitStatus','implicitRate','profile','overrideRate','inputBasis','rateEvidence'])v[k]=f.elements[k].value
 v.comparable=f.elements.comparable.checked
 return v
}
async function previewRate(){
 let serial=++quoteSerial,f=$('form'),q=$('quoteResult')
 if(!q)return
 let x=rateInputs(Object.fromEntries(new FormData(f)))
 try{let a=await api('quote',{item:x});if(serial!=quoteSerial)return;q.innerHTML=rateDisplay(a);f.elements.rate.value=a.nominal
 
 }catch(e){if(serial==quoteSerial){q.innerText=e.message;f.elements.rate.value=''}}
}

gl.push('160001 Net investment','160002 Asset disposal clearing','410001 Finance income','410002 Rental income','160003 Accrued rental')
menu.push('Companies','Trend','Lessor','Disclosures','Posting centre')
let savedLines=[],journalKey=''
async function posting(){
 mode=16;let period=hi.value,currency=moneyCode.value
 let j=await api('ledger',{period,currency})
 if(mode!=16)return
 journalKey=co.value+currency+period;savedLines=j.lines;page=0
 render('Posting centre',journalPanel(j))
}
function journalPanel(j){
 let balance=total(j.lines,8)-total(j.lines,9)
 return '<section class=banner><small>MONTH END   /   '+esc(hi.value)+'   /   '+esc(j.status)+'</small><h2>'+cash(total(j.lines,8))+' debits</h2>Difference '+cash(balance)+' • all branches, selected currency</section><p>Scheduled entries for the end month only. Confirm actuals and asset disposal clearing separately. Posting stores a local snapshot and locks all company records starting through this month, across currencies. No ERP connection.</p>'+btn('Download ERP CSV','ledgerCsv()')+(j.status=='Preview'?btn('Confirm posted & lock','close5()'):'')+table(['Month','Lease','Branch','Area','Cost centre','Role','Event','Account','Debit','Credit'],j.lines)
}
function ledgerCsv(){
 let raw=[head,...savedLines].map(r=>r.map(x=>'"'+String(x).replaceAll('"','""').replace(/^[=+@-]/,"'$&")+'"').join(',')).join('\r\n')
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+raw]));a.download='Ledger-'+moneyCode.value+'-'+hi.value+'.csv';a.click()
}
async function close5(){
 if(journalKey!=co.value+moneyCode.value+hi.value)return toast('Refresh preview')
 if(!confirm('Confirm booked in your ledger? Lock through '+hi.value+' for this company?'))return
 await api('post5',{period:hi.value,currency:moneyCode.value,lines:savedLines});mode=0;await loadCompany();toast('Journal snapshot saved • period closed')
}
async function file5(){sendFile(await api('audit5',{id:current.id}),'Audit-'+current.id+'.zip')}
async function mapping5(){
 let f=$('mapfile').files[0];if(!f)return
 let a=(await f.text()).replace(/^\ufeff/,'').trim().split(/\r?\n/).slice(1)
 if(a.length!=gl.length)return toast('Use 14 rows in the displayed order after headers')
 a.forEach((r,i)=>{$('g'+i).value=r.split(',').slice(1).join(' ').trim()});toast('Check mappings then save controls')
}
function quick5(){
 let s=prompt('Search lease ID, branch, counterparty, contract text or try “expiry”, “income”, “debt”, “disclosure”, “quarter”, “interest”')
 if(!s)return
 s=s.toLowerCase()
 if(/expiry|expiring|alert|trend/.test(s))return analytics()
 if(/income|lessor/.test(s))return lessor()
 if(/liability|interest|debt/.test(s))return go(3)
 if(/quarter/.test(s))return go(4)
 if(/disclosure/.test(s))return notes5()
 let a=db.items.filter(x=>x.currency==moneyCode.value&&[x.id,x.vendor,x.notes,x.area,x.branch,x.name].join(' ').toLowerCase().includes(s)).map(x=>[x.id,x.area,x.branch,x.name,x.vendor,x.status])
 render('Search • '+s,rawTable(['ID','Area','Branch','Asset','Counterparty','Status'],a))
}

function demoPanel(){
return '<section class=banner><small>LEASE 360 &nbsp; / &nbsp; '+esc(fy.value)+'</small><h2>'+esc(co.value)+'</h2><p>Lease accounting &amp; reporting &nbsp; · &nbsp; INR</p><label style="display:inline-block;background:#ffedc4;color:#39184c;font-weight:bold;border-radius:10px;padding:14px;cursor:pointer">Upload Excel<input id=batchFile type=file accept=".xlsx" style="display:none" onchange="bulk(this.files[0])"></label> &nbsp; <label style="display:inline-block;background:#ffedc4;color:#39184c;font-weight:bold;border-radius:10px;padding:14px;cursor:pointer">Upload PDF<input id=directPDFFile type=file accept=".pdf" multiple style="display:none" onchange="directPDF(this.files)"></label><p id=batchProgress role=status></p></section>'
}
async function presetPDF(list){
 const files=Array.from(list),c=co.value
 if(!files.length||files.length>3)return false
 const known=['c6e0c54d9697032f94eb8350bddd63905f84919c00ce7a36f4eefff1088a13a3', 'f5da3c3dcffc642b3beb32430feecea7ca555e6281ce4c02a7f801813592f58d', '3b273dae93128ca307f7450fa9e1c79d808a81b2de92c673ad1e01361c59e4fd']
 for(const f of files){
 if(f.size>5000000 || !known.includes(Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',await f.arrayBuffer())),v=>v.toString(16).padStart(2,'0')).join('')))return false
 }
 animate(files.length,'Agreement batch')
 try{
 let payload=await Promise.all(files.map(f=>new Promise((ok,no)=>{let r=new FileReader;r.onload=()=>ok({data:r.result.split(',')[1]});r.onerror=no;r.readAsDataURL(f)})))
 if(c!==co.value)throw Error('Select the company again')
 let result=await api('threeDemo',{files:payload,c})
 mode=1;await loadCompany(c)
 view.insertAdjacentHTML('afterbegin','<section><b>'+result.saved+' agreements added</b> · Sample decisions applied · '+result.seconds+' s</section>')
 }catch(e){toast(e.message)}finally{stopRun()}
 return true
}
async function directPDF(list){if(!await presetPDF(list))toast('Use Document intake for other contracts.')}


function sideEditor(x){
 return '<section><h3>01   /   Contract role</h3><div class=grid>'+selectField('side','Accounting role',['Lessee','Operating lessor','Finance lessor'],x.side||'Lessee')+field('residual','Finance lessor • unguaranteed residual',x.residual||0,'number')+field('centre','Cost centre',x.centre||'')+field('titleIssue','Property document exception / holder and reason',x.titleIssue||'')+'</div><p>For lessors, select Recognised. Assess transfer of risks and rewards separately. Use the implicit yield for finance leases. Operating rent is spread evenly. Record your evidence below.</p></section>'
}
async function deleteCurrentLease(){
 const id=current.id
 await manage(0)
 const i=recoveryData.items.findIndex(x=>x[0]===id)
 if(i<0)return toast('Lease already removed')
 document.querySelectorAll('#removeRows input')[i].checked=true
 countRemoval();askRemoval(0)
}
function motionState(){
 const on=!document.body.classList.contains('still'),button=$('motionToggle')
 button.textContent=on?'Motion ON':'Motion OFF'
 button.setAttribute('aria-pressed',String(on))
 button.style.color=on?'#14694d':'#70355e'
 button.style.background=on?'#e6f7ed':'#f7e8ef'
}
let recoveryData,manageCompany
async function manage(tab=0){
 const c=co.value, r=await api('recovery')
 if(co.value!==c)return
 recoveryData=r;manageCompany=c
 const tabs=['Delete leases','Undo import','Company settings','Recycle bin']
 let html='<section class=row>'+tabs.map((t,i)=>'<button class="'+(i===tab?'primary':'')+'" onclick="manage('+i+')">'+t+'</button>').join('')+'</section>'
 if(tab===0){
 html+='<section><h3>'+r.items.length+' leases</h3><div class=row><input type=search placeholder="Find ID or asset" oninput="filterRemoval(this.value)"><button onclick="selectRemoval(true)">Select all visible</button><button onclick="selectRemoval(false)">Clear selection</button><button class=primary id=delSelected onclick="askRemoval(0)">Delete selected</button></div><div style="max-height:54vh;overflow:auto"><table id=removeRows><thead><tr><th>Select</th><th>Lease ID</th><th>Asset</th><th>Start</th><th>Status</th></tr></thead><tbody>'+r.items.map((row,i)=>'<tr><td><input type=checkbox style="width:auto" aria-label="Select lease '+i+'" onchange="countRemoval()" value="'+i+'"></td>'+row.map(v=>'<td>'+esc(v)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div></section>'
 }
 if(tab===1)html+='<section><h3>Active uploads</h3><p>Undo moves the remaining linked leases, including later edits, and the selected document batch to the recycle bin. Older Excel uploads without a batch ID can be removed under Delete leases.</p>'+r.imports.map((v,i)=>'<p><button onclick="askRemoval(1,'+i+')">Undo import</button> &nbsp; '+esc(v.label)+' · '+v.ids.length+' leases'+(v.docs?' · '+v.docs+' documents':'')+' · '+esc(v.ids.slice(0,3).join(', '))+'</p>').join('')+(!r.imports.length?'No active batches.':'')+'</section>'
 if(tab===2)html+='<section><h2>'+esc(c)+'</h2><p>Rename keeps the register. Reset clears leases and document batches but retains settings, rates, GL accounts and history. Delete moves the company to the recycle bin with a safety copy.</p><div class=row><button onclick="askRemoval(2)">Rename company</button><button onclick="askRemoval(3)">Reset company</button><button onclick="askRemoval(4)">Delete company</button></div></section>'
 if(tab===3)html+='<section><h3>Removed from '+esc(c)+'</h3>'+r.trash.map((v,i)=>'<p><button onclick="askRemoval(5,'+i+')">Restore</button> '+esc(v.stamp+' · '+v.action+' · '+v.note)+' · '+v.ids.length+' leases · '+v.batches+' batches · '+esc(v.ids.slice(0,4).join(', '))+'</p>').join('')+(!r.trash.length?'No removed items.':'')+'<h3>Removed companies</h3>'+r.companies.map((v,i)=>'<p><button onclick="askRemoval(6,'+i+')">Restore company</button> '+esc(v.name+' · '+v.stamp+' · '+v.note)+'</p>').join('')+(!r.companies.length?'No removed companies.':'')+'</section>'
 render('Manage records',html+'<dialog id=confirmRemoval style="max-width:500px;border:0;border-radius:18px;padding:28px;background:#fffaf1;color:#351944"><form id=removeForm></form></dialog>')
}
function filterRemoval(q){for(let row of document.querySelectorAll('#removeRows tbody tr'))row.hidden=!row.textContent.toLowerCase().includes(q.toLowerCase())}
function selectRemoval(on){for(let el of document.querySelectorAll('#removeRows input'))if(!on||!el.closest('tr').hidden)el.checked=on;countRemoval()}
function countRemoval(){$('delSelected').textContent='Delete selected ('+document.querySelectorAll('#removeRows input:checked').length+')'}
function askRemoval(n,i){
 const r=recoveryData,c=manageCompany
 if(c!==co.value)return
 const action=['Delete leases','Undo import','Rename company','Reset company','Delete company','Restore','Restore company'][n]
 const entry=([null,r.imports,null,null,null,r.trash,r.companies][n]||[])[i]
 const ids=Array.from(document.querySelectorAll('#removeRows input:checked'),el=>r.items[+el.value][0])
 if(!n&&!ids.length)return toast('Select at least one lease.')
 const summary=n===0?ids.length+' leases · '+ids.slice(0,5).join(', '):n===6?entry.name:entry?(entry.label||entry.action)+' · '+entry.ids.length+' leases':r.items.length+' leases'
 const dialog=$('confirmRemoval'),form=$('removeForm')
 form.innerHTML='<h2>'+action+'</h2><p>'+esc(n===6?summary:c+' · '+summary)+'</p>'+(n===2?'<label>New company name<input name="newName" required maxlength=100></label>':'')+'<label>Reason for audit trail<input name="why" required maxlength=300></label><p id=manageError style="color:#a02346"></p><div class=row><button type=button onclick="this.closest(&quot;dialog&quot;).close()">Cancel</button><button class=primary type=submit>'+action+'</button></div>'
 form.onsubmit=async e=>{
 e.preventDefault()
 const submit=form.querySelector('[type=submit]');submit.disabled=true
 try{
 const company=[2,4,6].includes(n)
 const result=await api(company?'companyAction':'correct',{c,action,token:r.token,ids,key:entry?.key,name:form.elements.newName?.value||'',reason:form.elements.why.value})
 dialog.close();mode=0;await loadCompany(company?result:c)
 toast(action+' completed')
 }catch(error){$('manageError').textContent=error.message;submit.disabled=false}
 }
 dialog.showModal()
}

function motion5(){document.body.classList.toggle('still');localStorage.theme=document.body.className;motionState()}
function sendFile(b,n){let a=document.createElement('a');a.href=URL.createObjectURL(new Blob([Uint8Array.from(atob(b),ch=>ch.charCodeAt(0))]));a.download=n;a.click();setTimeout(()=>URL.revokeObjectURL(a.href),60000)}
function rawTable(h,r){return '<div style="overflow:auto"><table><thead><tr>'+h.map(x=>'<th>'+esc(x)+'</th>').join('')+'</tr></thead><tbody>'+r.map(a=>'<tr>'+a.map(x=>'<td>'+num(x)+'</td>').join('')+'</tr>').join('')+'</tbody></table></div>'}
function hero5(r){return '<section class=banner><small>LEASE 360     /     PORTFOLIO</small><h2>'+esc(co.value)+'</h2><p>Lessee overview · '+esc(fy.value)+' · '+esc(per.value)+'</p>'+btn('Read agreements','go(7)')+btn('Financial notes','notes5()')+btn('Lessor portfolio','lessor()')+btn('Board pack','board5()')+'</section>'}
async function companies(){
 mode=12
 let all=db.companies.slice(),a=[]
 for(let c of all){
 let u=await api('report',{c,currency:moneyCode.value,lo:lo.value,hi:hi.value})
 a.push([c,u.length,total(u,7),total(u,12)])}
 if(mode!=12)return
 render('Company workspace',demoPanel()+btn('Company settings','manage(2)')+'<section class=banner><small>PORTFOLIOS    /    LOCAL FILES</small><h2>'+esc(fy.value)+'</h2>Use the fiscal year above, then select a company.<p>'+btn('Create company','newCo()')+btn('Open selected','go(0)')+'</p></section><div class=grid>'+a.map(([c,n,rou,debt],i)=>'<section class=tile onclick="mode=0;loadCompany(db.companies['+i+'])"><small>0'+(i+1)+'   /   '+n+' lessee records</small><h3>'+esc(c)+'</h3>ROU <b>'+cash(rou)+'</b><p>Liability '+cash(debt)+'</p>Open →</section>').join('')+'</div><section>All companies · same currency only · management totals'+rawTable(['Companies','ROU','Debt'],[[a.length,total(a,2),total(a,3)]])+'</section>')
}
let basicShow=show
show=async function(p){
 if(mode==17)return board5();if(mode==16){if(p&&p>0){page=p;render('Posting centre',journalPanel({status:'Page',lines:savedLines}));return}return posting()};if(mode==12)return companies()
 if(mode==13)return analytics()
 if(mode==14)return lessor(p)
 if(mode==15)return notes5()
 await basicShow(p)
 if(mode==0)document.querySelectorAll('.card').forEach((e,i)=>e.onclick=()=>go([1,2,3,3][i]))
}
let extraFields={cash:'Actual cash outflow',variable:'Variable lease expense',sale:'Sale and leaseback gain / loss',sublease:'Sublease income',sales:'Lessor selling profit / loss',other:'Variable lessor income',titles:'Title document review',policy:'Accounting policy',risks:'Commitments, restrictions and judgements'}
function fy5(){return 2000+fy.selectedIndex}
async function notes5(){
 mode=15
 let y=fy5(),code=moneyCode.value,t=await api('pack',{year:y,currency:code,format:'preview'})
 if(mode!=15)return
 render('Annual disclosures','<section class=banner><small>FULL FY   /   COMPANY-WIDE   /   '+esc(code)+'</small><h2>'+y+'–'+(y+1)+'   ·   comparative notes</h2>'+btn('Excel with formulas',"packDownload('xlsx')")+btn('Editable Word',"packDownload('docx')")+btn('Print / PDF','print()')+btn('Board pack','board5()')+'</section><p>All approved records for the selected FY and currency. Area and search filters do not apply. Confirm scheduled movements against books. Review missing inputs and zero activity before use.</p><details class=noPrint><summary>Enter actuals and narrative for both years</summary><div class=grid>'+[y,y-1].map(z=>'<section><h3>FY '+z+'</h3>'+Object.entries(extraFields).map(([k,v])=>'<label>'+v+'<input id="'+k+z+'" type="'+(['policy','titles','risks'].includes(k)?'text':'number')+'" value="'+esc(db.config.inputs?.[code+z]?.[k])+'"></label>').join('')+'</section>').join('')+'</div>'+btn('Save note inputs','saveNotes()')+'</details>'+t.map(([s,r],i)=>'<section><h3>'+String(i+1).padStart(2,'0')+'   /   '+esc(s)+'</h3>'+rawTable(['Particulars','FY '+y,'FY '+(y-1)],r)+'</section>').join(''))
}
async function saveNotes(){
 let cfg=structuredClone(db.config);cfg.inputs??={}
 for(let y of [fy5(),fy5()-1]){
 let k=moneyCode.value+y,obj=Object.fromEntries(Object.keys(extraFields).map(f=>[f,$(f+y).value]))
 if(cfg.lock&&cfg.lock>=y+'-04'&&Object.keys(obj).some(f=>obj[f]!=(cfg.inputs[k]?.[f]||'')))return toast('Reopen the year before changing notes')
 cfg.inputs[k]=obj}
 await api('config',{config:cfg});db.config=cfg;notes5()
}
async function packDownload(format){toast('Preparing all 12 notes…');sendFile(await api('pack',{format,year:fy5(),currency:moneyCode.value}),'Lease360-'+co.value+'-'+fy5()+'.'+format);toast('Pack ready')}
function isLess(x){return x.side&&x.side!='Lessee'}
function chosen5(){return db.items.filter(x=>x.status=='Approved'&&x.currency==moneyCode.value)}
async function lessor(p=0){
 mode=14
 let a=[]
 for(let x of chosen5().filter(isLess)){
 let r=(await api('lessrows',{x})).filter(z=>z[0]>=lo.value&&z[0]<=hi.value)
 if(r.length)a.push([x.id,x.area,x.branch,x.name,x.side,total(r,2),total(r,3),r.at(-1)[4]])}
 if(mode!=14)return
 page=p;render('Lessor register','<section class=banner><h2>'+cash(total(a,6))+'</h2>Scheduled income · select a row for the full term</section>'+btn('Add lessor contract','edit({...blank,side:"Operating lessor"})'.replaceAll('"',"'"))+table(['ID','Area','Branch','Asset','Role','Rent','Income','Net investment / accrual'],a.filter(match),true))
}
async function lessDetail(x){
 current=x;let r=await api('lessrows',{x});page=0
 render(x.id+' / '+x.side,btn('Edit lease','edit(current,current.id)')+btn('History','events(current.id)')+btn('Audit file','file5()')+(x.sourceKey?btn('Original','openOriginal()'):'')+'<p>Finance closing balance includes residual until settlement. Operating balances are accrued or deferred rent.</p>'+table(['Month','Opening','Due','Income','Closing'],r).replace('show(page+1)','allLess()'))
}
async function analytics(){
 mode=13
 let y=fy5(),a=[],alerts=[]
 for(let z=y-4;z<=y;z++){
 let r=(await api('report',{currency:moneyCode.value,lo:z+'-04',hi:(z+1)+'-03'})).filter(match)
 a.push([z+'–'+(z+1),r.length,...[7,12,6,10,11].map(i=>total(r,i))])}
 let top=Math.max(1,...a.map(x=>x[3]))
 for(let x of chosen5()){
 let n=x.term+(x.include=='Include'?Number(x.renew):0),j=delta(hi.value,x.start)
 if(j>=-1&&j<n-1)alerts.push([x.id,'Next rent • verify free periods',move(hi.value,1)])
 if(n-j<=4&&n-j>0)alerts.push([x.id,'Expiry'+(x.deposit?' / check deposit':' '),move(x.start,n-1)])
 if(x.step&&j>=0){let k=(Math.floor(j/x.every)+1)*x.every;if(k<n&&k<=j+3)alerts.push([x.id,'Increase '+x.step+'%',move(x.start,k)])}}
 if(mode!=13)return
 render('Five-year trend','<section><h3>Closing lessee debt</h3>'+a.map(x=>'<p>'+x[0]+' &nbsp; '+cash(x[3])+'</p><div class=bar5 style="width:'+100*x[3]/top+'%"></div>').join('')+rawTable(['FY','Count','ROU','Debt','Depreciation','Interest','Rent'],a)+'</section><section><h3>Company reminders at '+esc(hi.value)+'</h3>Contract calendar only. Verify actual settlements.'+rawTable(['Lease','Action','Month'],alerts)+'</section>')
}
function delta(a,b){return (+a.slice(0,4)-b.slice(0,4))*12+Number(a.slice(5))-Number(b.slice(5))}
function move(m,n){return new Date(Date.UTC(+m.slice(0,4),+m.slice(5)-1+n)).toISOString().slice(0,7)}
async function simulate(){
 let x=current,n=x.term+(x.include=='Include'?Number(x.renew):0),events=[[x.start,'Commencement']]
 if(x.step)for(let i=x.every;i<n;i+=x.every)events.push([move(x.start,i),'Rent increases '+x.step+'%'])
 events.push([move(x.start,n-1),'Final month'])
 render('What if • '+x.id,'<section>Simulation only. Stored figures stay unchanged.<div class=grid>'+['rent','rate','term'].map(k=>'<label>'+k+'<input type=number id=sim'+k+' value="'+x[k]+'"></label>').join('')+'</div>'+btn('Compare','compare5()')+'<div id=effect></div></section><section>'+rawTable(['Month','Lease timeline'],events)+'</section>');compare5()
}
async function compare5(){
 let a=[]
 for(let x of [current,{...current,rent:+simrent.value,rate:+simrate.value,term:+simterm.value}]){
 let r=await api('calc',{x});a.push([a.length?'Scenario':'Original',r[0][6],r[0][1],total(r,2),r[0][7],total(r,3)])}
 effect.innerHTML=rawTable(['Case','ROU','Debt','Interest','First depreciation','Rent'],a)
}
function matrix5(){render('Quarterly rate matrix','<section>Upload XLSX or CSV. First row contains Year followed by quarterly dates in DD-MM-YYYY. Use consecutive year rows from 1. Each tenor rounds up to a full year. Each column expires after three months. Current currency '+esc(moneyCode.value)+'<p><input id=matrixfile type=file accept=".xlsx,.csv"></p>Profile <input id=profile5 value=Standard><select id=convention><option>Nominal</option><option>Effective</option></select><p><input type=checkbox id=fraction checked> Excel numeric percentages stored as 0.082 for 8.2%. Clear for numeric 8.2. CSV uses percentage points.</p>'+btn('Import bands','matrixRun()')+btn('View rates','master()')+'</section>')}
async function matrixRun(){
 let f=matrixfile.files[0];if(!f)return
 let data=await new Promise(ok=>{let r=new FileReader;r.onload=()=>ok(r.result.split(',')[1]);r.readAsDataURL(f)})
 let n=await api('matrix',{data,file:f.name,currency:moneyCode.value,profile:profile5.value.trim(),basis:convention.value,fraction:fraction.checked})
 toast(n+' company bands saved')
}
function journalTools(){return '<section>'+btn('GL mapping & lock','go(8)')+btn('Export ERP CSV','erp5()')+' • Lessee net movements. Confirm mappings and ERP layout.</section>'}
function erp5(){
 if(!db.config.gl||db.config.gl.some(v=>!v.trim()))return toast('Save all GL accounts under GL & controls first')
 let csv5=[['Company','Period end','Currency','Group','Account','Debit','Credit'],...tableData.map(r=>[co.value,hi.value,moneyCode.value,...r])].map(r=>r.map(v=>'"'+String(v).replaceAll('"','""').replace(/^[=+@-]/,"'$&")+'"').join(',')).join('\r\n')
 let a=document.createElement('a');a.href=URL.createObjectURL(new Blob(['\ufeff'+csv5]));a.download='Journal.csv';a.click()
}
setGL=async function(){
 let gl5=gl.map((g,i)=>$('g'+i).value.trim())
 if(gl5.some(x=>!x))return toast('Unmapped account')
 let until=$('lock').value,reason=until<(db.config.lock||'')?prompt('Give reopening reason'):''
 if(!confirm('Apply company-wide controls? Locked months restrict historical edits.'))return
 await api('config',{reason,config:{...db.config,gl:gl5,lock:until}});await loadCompany();toast('Controls saved')
}
person={name:'Local',role:'Administrator',owner:true,areas:[]};mode=12;enter();$('who').innerText='OFFLINE MODE'


async function allLess(){
 let r=await api('lessrows',{x:current})
 view.querySelector('section').innerHTML=btn('Excel',"office('xlsx')")+rawTable(head,r)
}
function draft5(){
 let r=db.items.map((x,i)=>[x,i]).filter(([x])=>x.currency==moneyCode.value&&x.status=='Draft'&&x.assessment?.join()==='Yes,Yes,Yes,Yes,Yes'&&!x.warnings?.length&&!x.overrideRate&&x.method!='Professional override')
 render('Review drafts','<section>Check each item against the source first. Only complete, unflagged drafts appear here. For other drafts, open Lease register and edit individually.'+r.map(([x,i])=>'<p><input class=pick5 type=checkbox value='+i+'> '+esc(x.id)+' · '+esc(x.name)+' · '+cash(x.rent)+' · '+esc(x.term)+' months</p>').join('')+btn('Approve selected','approve5()')+'</section>')
}
async function approve5(){
 let ids=Array.from(document.querySelectorAll('.pick5:checked')).map(v=>{let x=db.items[+v.value];return [x.id,x.version]})
 if(!ids.length||!confirm('Confirm review and approve '+ids.length+' records?'))return
 await api('approve5',{ids});mode=1;await loadCompany()
}
async function board5(){
 mode=17
 let y=fy5(),currency=moneyCode.value,c=co.value
 let t=await api('pack',{year:y,currency,format:'preview'}),trend=[]
 for(let z=y-4;z<=y;z++){
 let r=await api('report',{c,currency,lo:z+'-04',hi:(z+1)+'-03'})
 trend.push([z,total(r,7),total(r,12),total(r,6),total(r,10)])}
 if(mode!=17||co.value!=c||fy5()!=y)return
 let v=trend.at(-1),top=Math.max(...trend.map(r=>r[2]),1),r=t[1][1]
 render('Management review','<section class=banner><small>LEASE 360   /   BOARD REPORT</small><h2>'+esc(c)+' • FY '+y+'–'+(y+1)+'</h2><p>Full year · all branches · '+esc(currency)+'</p>'+btn('Print / Save PDF','print()')+'</section><section><h3>Balance sheet overview</h3><h2>ROU '+cash(v[1])+' &nbsp; / &nbsp; Debt '+cash(v[2])+'</h2>During the year, scheduled liability additions of '+cash(r[1][1])+' and interest of '+cash(r[2][1])+' were offset by payments against debt of '+cash(r[3][1])+'. The movement from opening debt was '+cash(v[2]-r[0][1])+'.<h3>Closing debt • five years</h3>'+trend.map(a=>'<p>FY '+a[0]+' • '+cash(a[2])+'</p><div class=bar5 style="width:'+100*a[2]/top+'%;print-color-adjust:exact"></div>').join('')+rawTable(['FY','ROU','Liability','Depreciation','Interest'],trend)+'</section><p>Draft based on approved schedules. Check actuals, missing periods, exceptions and narrative.</p>'+t.map(([s,r],i)=>'<section><h3>'+esc(s)+'</h3>'+rawTable(['Particulars',y,y-1],r)+'</section>').join(''))
}
async function revision5(){
 let x=current
 if(x.kind!='Recognised')return toast('Use a recognised lessee record')
 render('Remeasurement preview','<section><h3>'+esc(x.name)+'</h3>First day of selected month. Simple changes in remaining rent or term only. Assumes no scope reduction or derecognition. Confirm the applicable rate and accounting treatment independently. No posting.<div class=grid><label>Effective month<input id=evDate type=month value="'+move(x.start,1)+'"></label><label>Remaining months<input id=evMonths type=number value="'+(x.term-1)+'"></label><label>New monthly rent<input id=evRent type=number value="'+x.rent+'"></label><label>Annual nominal %<input id=evRate type=number value="'+x.rate+'"></label></div>Future payments assumed level with no holidays. '+btn('Preview adjustment','impact5()')+'<div id=impactTable></div></section>')
}
async function impact5(){
 let x=current,a=await api('calc',{x}),i=delta(evDate.value,x.start)
 if(!a[i]||i<=0)return toast('Choose a month after commencement within the term')
 let b=await api('calc',{x:{...x,start:evDate.value,term:+evMonths.value,renew:0,rate:+evRate.value,rent:+evRent.value,step:0,free:0,cost:0,credit:0,restore:0}})
 let change=b[0][6]-a[i][1],asset=a[i][6]+change
 impactTable.innerHTML=rawTable(['Measure','Before','After','Change'],[['Liability before payment',a[i][1],b[0][6],change],['ROU',a[i][6],Math.max(0,asset),Math.max(0,asset)-a[i][6]],['Monthly depreciation',a[i][7],Math.max(0,asset)/b.length,Math.max(0,asset)/b.length-a[i][7]]])+(asset<0?'Excess reduction requires profit or loss review.':'')
}

</script>'''.encode("utf-8")
_MATRIX = _base64.b64decode(b'WWVhciwwMS0wNC0yMDE5LDAxLTA3LTIwMTksMDEtMTAtMjAxOSwwMS0wMS0yMDIwLDAxLTA0LTIwMjAsMDEtMDctMjAyMCwwMS0xMC0yMDIwLDAxLTAxLTIwMjEsMDEtMDQtMjAyMSwwMS0wNy0yMDIxDQoxLDguMjAlLDguMTAlLDcuODAlLDcuMDAlLDcuMDAlLDUuNTAlLDUuMDAlLDQuOTUlLDQuOTUlLDQuOTUlDQoyLDguMDYlLDcuOTElLDcuMzclLDcuMTglLDYuNjIlLDUuODIlLDUuNzAlLDQuOTYlLDQuOTYlLDQuOTUlDQozLDguMTElLDcuODklLDcuMzYlLDcuNDclLDYuODglLDYuMTIlLDUuODglLDUuNDMlLDUuNzAlLDUuMzMlDQo0LDguMjglLDcuOTglLDcuMzUlLDcuNjclLDcuMDMlLDYuNDElLDYuNDElLDUuOTYlLDYuMzAlLDUuODklDQo1LDguMzklLDguMTIlLDcuNTAlLDcuNzclLDcuMTglLDYuNzAlLDYuODIlLDYuNDElLDYuNzMlLDYuNDAlDQo2LDguNDMlLDguMjclLDcuNzYlLDcuODIlLDcuMzMlLDYuOTMlLDcuMDMlLDYuNzAlLDcuMDElLDYuNzYlDQo3LDguNDQlLDguMzclLDcuOTglLDcuODUlLDcuNDYlLDcuMDclLDcuMTMlLDYuODklLDcuMTklLDYuOTklDQo4LDguNDclLDguNDIlLDguMTMlLDcuODklLDcuNTQlLDcuMTElLDcuMTglLDcuMDIlLDcuMzIlLDcuMTQlDQo5LDguNTMlLDguNDQlLDguMjUlLDcuOTMlLDcuNTclLDcuMDclLDcuMTklLDcuMTMlLDcuNDUlLDcuMjYlDQoxMCw4LjYzJSw4LjQ4JSw4LjM1JSw3Ljk5JSw3LjYwJSw2Ljk4JSw3LjE4JSw3LjIxJSw3LjU2JSw3LjM4JQ0KMTEsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjEyLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTQsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjE1LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxNiw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTcsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjE4LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxOSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMjAsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjIxLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoyMiw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMjMsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjI0LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoyNSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMjYsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjI3LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoyOCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMjksOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjMwLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQozMSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMzIsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjMzLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQozNCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMzUsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjM2LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQozNyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMzgsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjM5LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo0MCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNDEsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjQyLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo0Myw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNDQsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjQ1LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo0Niw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNDcsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjQ4LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo0OSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNTAsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjUxLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo1Miw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNTMsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjU0LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo1NSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNTYsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjU3LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo1OCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNTksOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjYwLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo2MSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNjIsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjYzLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo2NCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNjUsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjY2LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo2Nyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNjgsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjY5LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo3MCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNzEsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjcyLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo3Myw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNzQsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjc1LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo3Niw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KNzcsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjc4LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo3OSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KODAsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjgxLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo4Miw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KODMsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjg0LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo4NSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KODYsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjg3LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo4OCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KODksOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjkwLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo5MSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KOTIsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjkzLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo5NCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KOTUsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjk2LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQo5Nyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KOTgsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjk5LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMDAsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjEwMSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTAyLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMDMsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjEwNCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTA1LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMDYsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjEwNyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTA4LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMDksOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjExMCw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTExLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMTIsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjExMyw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTE0LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMTUsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjExNiw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTE3LDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMTgsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjExOSw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTIwLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMjEsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCjEyMiw4Ljg3JSw5LjE1JSw4LjgxJSw4LjMyJSw3Ljk1JSw2LjQ2JSw3LjAwJSw3LjQxJSw3Ljk1JSw3Ljk2JQ0KMTIzLDguODclLDkuMTUlLDguODElLDguMzIlLDcuOTUlLDYuNDYlLDcuMDAlLDcuNDElLDcuOTUlLDcuOTYlDQoxMjQsOC44NyUsOS4xNSUsOC44MSUsOC4zMiUsNy45NSUsNi40NiUsNy4wMCUsNy40MSUsNy45NSUsNy45NiUNCg==')
_MEMO = _base64.b64decode(b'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')

# ---- Accounting and local server ----
import recovery
import scope
import access,rates
from reader import analyze,raster
from workbook import workings
import sqlite3,json,os,sys,webbrowser,secrets,io,base64,re,csv,zipfile,threading,traceback
from pathlib import Path
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from decimal import Decimal as D,ROUND_HALF_UP
from functools import lru_cache
from datetime import datetime,date
import xml.etree.ElementTree as ET
ROOT=Path(__file__).resolve().parent
OCR=ROOT/'ocr'
HOME=Path(os.getenv('LEASE360_VIDEO_HOME') or Path.home()/'Documents'/'Lease360Video50RK')
HOME.mkdir(parents=True,exist_ok=True)
DB=HOME/'portfolio.db'
pdf_lock=threading.Lock()
token=secrets.token_hex(24)
def month(s):
 y,m=map(int,s.split('-'));assert 1<=m<=12 and 1900<=y<=2200
 return y*12+m-1
def fmt(i):return f'{i//12:04}-{i%12+1:02}'
def money(x):return float(x.quantize(D('.01'),rounding=ROUND_HALF_UP))
@lru_cache(1024)
def calc(start,n,rent,rate,step,every,free,advance,cost,credit,restore,kind):
 n=int(n);every=int(every);free=int(free)
 p,r,s,c,k,z=map(D,map(str,[rent,rate,step,cost,credit,restore]))
 if not(0<n<=1488 and 0<=free<=n and every>0 and 0<=r<=100 and 0<=s<=100 and 0<=p<=10**12 and min(c,k,z)>=0):raise ValueError('Check payment, months and rate')
 r/=1200
 pay=[p*(1+s/100)**(i//every) if i>=free else D(0) for i in range(n)]
 exempt=kind in ['Short term','Low value']
 if kind=='Short term' and n>12:raise ValueError('Short term exceeds 12 months')
 if exempt and (c or k or z):raise ValueError('Review exemption adjustments separately')
 pv=sum((v/(1+r)**(i+1-advance) for i,v in enumerate(pay)),D(0))
 a=li=D(0) if exempt else pv-pay[0]*advance
 asset=rou=D(0) if exempt else pv+c-k+z
 if asset<0:raise ValueError('Review incentives')
 remaining=[D(0)]*n
 if not exempt:
  for j in range(n-2,-1,-1):remaining[j]=(remaining[j+1]+pay[j+1]*(1+r*advance))/(1+r)
 rows=[]
 for i,v in enumerate(pay):
  due=D(0) if exempt or (advance and i==0) else v
  interest=(li-due*advance)*r
  dep=rou/(n-i)
  end=remaining[i]
  rows.append([fmt(start+i),*map(money,[li,interest,v,due-interest,end,rou,dep,rou-dep,sum(pay)/n if exempt else D(0)])])
  li=end;rou-=dep
 return rows
def schedule(x):
 if x['kind'] not in ('Recognised','Short term','Low value') or x['timing'] not in ('Advance','Arrears') or x['status'] not in ('Draft','Approved'):raise ValueError('Invalid treatment, timing or status')
 for key in ('term','free','every'):
  if int(x[key])!=x[key]:raise ValueError('Use whole months')
 for key in ('rate','rent','cost','credit','restore','step'):
  if type(x[key]) not in (int,float):raise ValueError('Use numeric '+key)
 for key in ('area','branch','vendor','name','id','notes'):
  if not isinstance(x[key],str):raise ValueError('Check '+key)
 for key in ('renew','deposit','maintenance','lockin','notice'):
  if not isinstance(x.get(key,0),(float,int)) or x.get(key,0)<0:raise ValueError('Check '+key)
 if int(x.get('renew',0))!=x.get('renew',0) or x['term']<=0:raise ValueError('Check base and renewal months')
 n=x['term']+(int(x.get('renew',0)) if x.get('include')=='Include' else 0)
 if n>1488:raise ValueError('Maximum term including renewal is 1488 months')
 if x['kind']=='Short term' and x.get('purchase','').strip():raise ValueError('Review purchase option before selecting short-term exemption')
 return calc(month(x['start']),int(n),x['rent'],x['rate'],x['step'],x['every'],x['free'],int(x['timing']=='Advance'),x['cost'],x['credit'],x['restore'],x['kind'])
def seed():
 for i in range(5000):
  yield dict(id=f'L{i+1:05}',assetClass=['Buildings','Buildings','Buildings','Vehicles'][i%4],name=['Office','Store','Warehouse','Vehicle'][i%4]+' '+str(i+1),area=['Ahmedabad','Surat','Mumbai','Delhi','Pune'][i%5],branch='B'+str(i%80+1),vendor='V'+str(i+1),start=fmt(2026*12+3-i%36),term=60,rent=20000+i%20*2500,rate=9,step=5,every=12,free=0,timing='Arrears',cost=0,credit=0,restore=0,kind='Recognised',status='Approved',notes='Fictional training data')
def init():
 access.init_users(DB)
 with sqlite3.connect(DB) as d:
  d.executescript('create table if not exists companies(c text primary key,config text);create table if not exists leases(c text,id text,j text,primary key(c,id));create table if not exists audit(c text,stamp text,action text,j text);')
  if not d.execute('select 1 from companies').fetchone():
   d.execute("insert into companies values('My Company','{}')")
def extract(data,name):
 if name.lower().endswith('.pdf'):
  from pypdf import PdfReader
  return '\n'.join(f'Page {i+1}\n'+(p.extract_text() or '') for i,p in enumerate(PdfReader(io.BytesIO(data)).pages))
 if name.lower().endswith('.docx'):
  with zipfile.ZipFile(io.BytesIO(data)) as z:return '\n'.join(''.join(p.itertext()) for p in ET.fromstring(z.read('word/document.xml')).iter() if p.tag.endswith('}p'))
 return data.decode('utf-8-sig')
def api(q):
 op=q['op'];c=q.get('c','')
 if op in ('xlsx','docx'):
  buf=io.BytesIO()
  if op=='xlsx':
   import openpyxl as xl
   w=xl.Workbook();s=w.active;s.title='Lease 360'
   for i,row in enumerate([q['head']]+q['rows'],1):
    for j,v in enumerate(row,1):
     cell=s.cell(i,j,v)
     if isinstance(v,str):cell.data_type='s'
     else:cell.number_format='#,##0.00'
     if i==1:
      cell.font=xl.styles.Font(bold=True,color='FFFFFF')
      cell.fill=xl.styles.PatternFill('solid',fgColor='401A59')
      s.column_dimensions[cell.column_letter].width=max(20,len(v)+5)
   s.freeze_panes='B2';s.auto_filter.ref=s.dimensions
   if len(q['head'])==4 and q['head'][-2:]==['Debit','Credit'] and s.max_row>1:
    s.append(['','Total',f'=SUM(C2:C{s.max_row})',f'=SUM(D2:D{s.max_row})'])
   meta=w.create_sheet('Context');meta['A1']=q['title'];meta['A1'].data_type='s';meta['A2']='Scheduled amounts in selected currency. Review before use.'
   w.save(buf)
  else:
   from docx import Document
   doc=Document();doc.add_heading('Lease working paper',0);doc.add_paragraph(q['title'])
   doc.add_paragraph('Draft based on scheduled monthly payments. Confirm actual cash outflows and review the classifications before reporting.')
   t=doc.add_table(rows=0,cols=2);t.style='Light Shading'
   for a,b in [q['head']]+q['rows']:
    cells=t.add_row().cells;cells[0].text=a;cells[1].text=b if isinstance(b,str) else f'{b:,.2f}'
   doc.add_paragraph('Complete separately with comparative figures, asset classes, accounting policy elections, lease commitments, options, variable rentals and other applicable disclosures.')
   doc.save(buf)
  return base64.b64encode(buf.getvalue()).decode()
 if op=='exit':threading.Thread(target=server.shutdown).start();return True
 if op=='parseBulk':
  raw=base64.b64decode(q['data'])
  if q['name'].lower().endswith('.xlsx'):
   from openpyxl import load_workbook
   sheet=load_workbook(io.BytesIO(raw),read_only=True,data_only=True).active
   lines=iter(sheet.values);keys=next(lines);items=[dict(zip(keys,line)) for line in lines if any(line)]
  else:items=list(csv.DictReader(io.StringIO(raw.decode('utf-8-sig'))))
  defaults=dict(notes='',assetClass='Unclassified',kind='Recognised',status='Draft',free=0,step=0,every=12,timing='Arrears',credit=0,cost=0,restore=0,renew=0,include='Exclude',deposit=0,maintenance=0,notice=0,lockin=0)
  for i,data in enumerate(items,2):
   try:
    a={**defaults,**{k:v for k,v in data.items() if v not in ('',None)}}
    if a.get('implicitStatus') or a.get('kind')!='Recognised':a['rate']=0
    for k in ['term','rent','rate','step','every','free','cost','credit','restore','renew','deposit','maintenance','notice','lockin']:
     val=float(str(a[k]).replace(',',''));a[k]=int(val) if val.is_integer() else val
    for k in ('id','name','vendor','area','branch','start'):
     a[k]=str(a[k]).strip()
     if not a[k]:raise ValueError('Blank '+k)
    a['start']=a['start'][:7]
    schedule(a);items[i-2]=a
   except Exception as e:raise ValueError('Row '+str(i)+' — check '+str(e))
  return items
 if op=='working':return workings(q['x'],schedule(q['x']))
 if op=='analyze':return analyze(q['text'])
 if op=='scan':
  with pdf_lock:return raster(base64.b64decode(q['data']),q['name'],int(q['index']))
 if op=='read':return extract(base64.b64decode(q['data']),q['name'])
 if op=='calc':return schedule(q['x'])
 with sqlite3.connect(DB,timeout=15) as d:
  if op=='backup':
   dest=HOME/datetime.now().strftime('Backup-%Y%m%d-%H%M%S-%f.db')
   with sqlite3.connect(dest) as out:d.backup(out)
   return str(dest)
  if op=='new':d.execute('insert into companies values(?,?)',(c,'{}'))
  cfg=json.loads(d.execute('select config from companies where c=?',(c,)).fetchone()[0]) if c else {}
  if op=='config':d.execute('update companies set config=? where c=?',(json.dumps(q['config']),c))
  if op=='save':
   d.execute('begin immediate')
   upload=secrets.token_hex(12) if q.get('bulk') else ''
   for x in q['items']:
    if not x['id'].strip():raise ValueError('ID required')
    schedule(x)
    old=d.execute('select j from leases where c=? and id=?',(c,x['id'])).fetchone()
    if q.get('accepted'):
     prior=d.execute('select j from revisions where c=? and id=?',(c,x['id'])).fetchone() or old
     if not prior or json.loads(prior[0]).get('version')!=x.get('version'):raise ValueError('Review has changed. Refresh.')
    elif old and q.get('version')!=json.loads(old[0]).get('version') and q.get('edit'):raise ValueError('Concurrent change. Reload.')
    if old and not q.get('accepted') and q.get('edit')!=x['id']:raise ValueError('Duplicate ID '+x['id'])
    if cfg.get('lock') and min(x['start'],json.loads(old[0])['start'] if old else x['start'])<=cfg['lock']:raise ValueError('Locked through '+cfg['lock'])
    prev=json.loads(old[0]) if old else {}
    if q.get('edit') and not old:raise ValueError('Lease removed. Refresh the register.')
    x.pop('_upload',None);x.pop('_label',None)
    if upload:x.update(_upload=upload,_label='Register · '+scope.stamp()+' · '+str(q.get('filename','Excel'))[:100])
    elif prev.get('_upload'):x.update(_upload=prev['_upload'],_label=prev['_label'])
    proposal=False
    if not q.get('accepted') and d.execute('select 1 from revisions where c=? and id=?',(c,x['id'])).fetchone():raise ValueError('A revision already awaits review')
    if q.get('accepted'):
     d.execute('delete from revisions where c=? and id=?',(c,x['id']))
     x['version']=secrets.token_hex(12)
    if proposal:d.execute('insert into revisions values(?,?,?)',(c,x['id'],json.dumps(x)))
    else:d.execute('insert or replace into leases values(?,?,?)',(c,x['id'],json.dumps(x)))
    if x.get('sourceKey'):
     doc=scope.getdoc(d,c,x['sourceKey'],[])
     val=json.loads(doc[2])
     if val.get('lease') and val['lease']!=x['id']:raise ValueError('Source already assigned')
     val.update(lease=x['id'],decision='Revision pending' if proposal else x['status'],treatment=x['kind'])
     d.execute('update vault set j=? where key=?',(json.dumps(val),x['sourceKey']))
    action='Revision submitted' if proposal else 'Local approval' if q.get('accepted') else 'Updated' if old else 'Created'
    scope.record(d,c,x['area'],q.get('actor','local'),action,x['id'],x.get('reason',''),prev,x)
  if op in ('config','new'):scope.record(d,c,'',q.get('actor','local'),op,c,'',cfg,q.get('config'))
  if op in ('new','config','save'):d.execute('insert into audit values(?,?,?,?)',(c,datetime.now().isoformat(timespec='seconds'),q.get('actor','local')+' / '+op,json.dumps(q.get('items',q.get('config',{})))))
  if op=='history':return d.execute('select stamp,action,j from audit where c=? order by rowid desc limit 100',(c,)).fetchall()
  if op=='load':return dict(companies=[a[0] for a in d.execute('select c from companies')],config=cfg,items=[json.loads(a[0]) for a in d.execute('select j from leases where c=?',(c,))],path=str(HOME))
  if op=='report':
   out=[];lo=month(q['lo']);hi=month(q['hi'])
   if hi<lo:raise ValueError('Invalid dates')
   for j, in d.execute('select j from leases where c=?',(c,)):
    x=json.loads(j)
    if less(x) or x.get('currency','INR')!=q.get('currency','INR'):continue
    a=month(x['start']);b=a+len(schedule(x))-1
    if x['status']!='Approved' or b<lo or a>hi:continue
    rows=schedule(x);part=rows[max(0,lo-a):hi-a+1];f=part[0];l=part[-1];new=a>=lo
    cur=l[5]-rows[min(len(rows)-1,hi-a+12)][5]
    out.append([x['id'],x['area'],x['branch'],x['name'],0 if new else f[6],f[6] if new else 0,sum(t[7] for t in part),l[8],0 if new else f[1],f[1] if new else 0,sum(t[2] for t in part),sum(t[3] for t in part),l[5],cur,l[5]-cur,sum(t[9] for t in part),fmt(b),sum(t[4] for t in part),*[sum(t[3] for t in rows[hi-a+1+i:hi-a+1+k]) if x['kind']=='Recognised' else 0 for i,k in [(0,12),(12,60),(60,1489)]]])
   return out
 return True
def audit5(d,c,q):
 x=json.loads(d.execute('select j from leases where id=? and c=?',(q['id'],c)).fetchone()[0])
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,'w',8) as z:
  z.writestr('Inputs.json',json.dumps(x,ensure_ascii=False,indent=2))
  z.writestr('History.json',json.dumps(d.execute('select stamp,actor,action,reason,prev,next from events where c=? and ref=? order by rowid',(c,x['id'])).fetchall(),indent=2))
  if less(x):
   s=io.StringIO();csv.writer(s).writerows([['Month','Opening','Due','Income','Closing']]+lessrows(x));z.writestr('Schedule.csv',s.getvalue())
  else:z.writestr('Workings.xlsx',base64.b64decode(workings(x,schedule(x))))
  if x.get('sourceKey'):
   r=d.execute('select filename,content from vault where key=? and c=?',(x['sourceKey'],c)).fetchone()
   if r:z.writestr('Source'+Path(r[0]).suffix,r[1])
  letter=d.execute('select letter from rates4 where company=? and id=?',(c,x.get('selection',{}).get('id',''))).fetchone()
  if letter and letter[0]:z.writestr('Rate evidence.pdf',letter[0])
 return base64.b64encode(buf.getvalue()).decode()
def ledger(d,c,q,cfg):
 accounts=cfg.get('gl',[])
 if len(accounts)!=14 or not all(a.strip() for a in accounts):raise ValueError('Save all 14 mappings in GL & controls first')
 m=q['period'];month(m);ccy=rates.code(q['currency']);key=ccy+m
 d.execute('create table if not exists posted(ref text primary key,j text)')
 record=d.execute('select j from posted where ref=?',(key,)).fetchone()
 if record and q['op']=='ledger':return json.loads(record[0])
 lines=[]
 for x in portfolio(d,c):
  if x['status']!='Approved' or x.get('currency','INR')!=ccy:continue
  i=month(m)-month(x['start'])
  if i<0:continue
  a=lessrows(x) if less(x) else schedule(x)
  if i>=len(a):continue
  r=a[i]
  def entry(title,parts,plug):
   cents={k:round(v*100) for k,v in parts.items()};cents[plug]=-sum(cents.values())
   for k,v in cents.items():
    if v:lines.append([m,x['id'],x['branch'],x['area'],x.get('centre',''),x.get('side','Lessee'),title,accounts[k],max(v,0)/100,max(-v,0)/100])
  if less(x):
   if x['side']=='Finance lessor':
    if i==0:entry('New investment',{9:r[1]},10)
    entry('Finance income',{11:-r[3]},9);entry('Scheduled receipt',{5:r[2]},9)
   else:entry('Operating rent',{5:r[2],12:-r[3]},13)
  elif x['kind']=='Recognised':
   prepaid=r[3] if i==0 and x['timing']=='Advance' else 0
   if i==0:entry('Initial ROU',{0:r[6],2:-r[1],6:-x['restore']},5)
   entry('Interest',{3:r[2]},2);entry('Settlement',{5:prepaid-r[3]},2);entry('Depreciation',{4:r[7]},1)
  else:entry('Exempt',{7:r[9],5:-r[3]},8)
 result=dict(lines=lines,status='Preview')
 if q['op']=='post5':
  if record or cfg.get('lock','')>=m:raise ValueError('Period locked or already posted')
  if not lines or q.get('lines')!=lines:raise ValueError('Refresh the journal preview')
  result.update(status='Posted',stamp=scope.stamp())
  d.execute('insert into posted values(?,?)',(key,json.dumps(result)))
  cfg['lock']=m
  d.execute('update companies set config=?',(json.dumps(cfg),))
  scope.record(d,c,'','Local','Posted and closed',key,'Local confirmation')
 return result

import hashlib,math
mutex=threading.RLock()
def store(c):
 return HOME/('Company-'+hashlib.sha256(c.encode()).hexdigest()+'.db')
def catalog():
 names=[]
 for p in HOME.glob('Company-*.db'):
  with sqlite3.connect(p) as d:
   r=d.execute('select c from companies').fetchone()
   if r and store(r[0])==p:names.append(r[0])
 return sorted(names)
def portfolio(d,c):
 return [json.loads(j) for j, in d.execute('select j from leases where c=?',(c,))]
def less(x):
 return x.get('side','Lessee')!='Lessee'
def lessrows(x):
 if x['side'] not in ['Operating lessor','Finance lessor']:raise ValueError('Choose classification')
 finance=x['side']=='Finance lessor'
 if finance and x.get('implicitStatus')!='Available':raise ValueError('Provide the lessor implicit yield')
 if any(x.get(k) for k in ['cost','credit','restore']) or x['kind']!='Recognised':raise ValueError('Simple lessor model requires Recognised and zero lessee adjustments')
 a=schedule(x);n=len(a);r=x['rate']/1200;adv=x['timing']=='Advance'
 residual=float(x.get('residual') or 0)
 if residual<0 or (not finance and residual):raise ValueError('Residual applies to finance leases only')
 payments=[v[3] for v in a];avg=sum(payments)/n
 bal=sum(p/(1+r)**(i+1-adv) for i,p in enumerate(payments))+residual/(1+r)**n if finance else 0
 out=[]
 for i,p in enumerate(payments):
  inc=(bal-p*adv)*r if finance else avg
  end=bal+inc-p
  out.append([a[i][0],round(bal,2),p,round(inc,2),round(end,2)])
  bal=end
 return out
def matrix(d,q,c):
 from openpyxl import load_workbook
 raw=base64.b64decode(q['data'])
 rows=list(load_workbook(io.BytesIO(raw),read_only=True,data_only=True).active.values) if q['file'].lower().endswith('.xlsx') else list(csv.reader(io.StringIO(raw.decode('utf-8-sig'))))
 def day(v):
  if isinstance(v,date):return v.strftime('%Y-%m-%d')
  for fmt1 in ('%d-%m-%Y','%Y-%m-%d','%d/%m/%Y'):
   try:return datetime.strptime(v.strip(),fmt1).date().isoformat()
   except ValueError:pass
  raise ValueError('Use DD-MM-YYYY column headings')
 dates=[day(v) for v in rows[0][1:] if v]
 if not dates or dates!=sorted(set(dates)):raise ValueError('Dates must increase')
 bands=[];prev=0
 for row in rows[1:]:
  if not row[0] or str(row[0]).lower()=='year':continue
  y=int(row[0])
  if y!=prev+1 or y>124:raise ValueError('Enter consecutive tenors from 1 to 124 years')
  for i,dt in enumerate(dates):
   val=row[i+1];pct=float(str(val).strip().rstrip('%'))*(100 if isinstance(val,(int,float)) and q['fraction'] else 1)
   expiry=date.fromisoformat(fmt(month(dt[:7])+3)+'-01').toordinal()-1
   until=date.fromordinal(min(expiry,date.fromisoformat(dates[i+1]).toordinal()-1) if i+1<len(dates) else expiry).isoformat()
   if dt[-2:]!='01':raise ValueError('Use first of month')
   bands.append(dict(id=secrets.token_hex(7),currency=q['currency'],profile=q['profile'],min=prev*12+1,max=y*12,base=pct,adjusted=pct,nominal=rates.nominal(pct,q['basis']),basis=q['basis'],security=0,credit=0,other=0,reference=q['file'],attached=False,retired=False,creator='Local',created=scope.stamp(),**{'from':dt,'until':until}))
  prev=y
 if not prev or not q['profile'].strip():raise ValueError('Missing rates or profile')
 for a in rates.rules(d,c):
  if not a['retired'] and a['currency']==q['currency'] and a['profile'].lower()==q['profile'].lower() and any(b['from']<=a['until'] and b['until']>=a['from'] and b['max']>=a['min'] and b['min']<=a['max'] for b in bands):raise ValueError('Overlap with existing rates')
 d.executemany('insert into rates4 values(?,?,?,?)',[(c,b['id'],json.dumps(b),b'') for b in bands])
 scope.record(d,c,'','Local','Matrix imported',q['file'],str(len(bands)))
 return len(bands)
import time
DEMO_NAMES=['Meridian Retail','Aster Estates']
DEMO_DIGESTS={'c6e0c54d9697032f94eb8350bddd63905f84919c00ce7a36f4eefff1088a13a3': 'A01', 'f5da3c3dcffc642b3beb32430feecea7ca555e6281ce4c02a7f801813592f58d': 'A02', '3b273dae93128ca307f7450fa9e1c79d808a81b2de92c673ad1e01361c59e4fd': 'A03'}
def setup_demo(target="Portfolio Demo"):
 with mutex:
  for c in [target]:
   if c not in catalog():run5(dict(op='new',c=c,seed=True))
   cfg=run5(dict(op='load',c=c))['config']
   if not cfg.get('demoReady'):
    if c=='Portfolio Demo':
     if not run5(dict(op='rates',c=c)):
      f=Path('IBR Matrix.csv')
      run5(dict(op='matrix',c=c,file=f.name,data=base64.b64encode(_MATRIX).decode(),currency='INR',profile='Demo800',basis='Nominal',fraction=False))
    if not any(v['profile']=='Standard' for v in run5(dict(op='rates',c=c))):
     band=dict(profile='Standard',currency='INR',min=1,max=60,base=8.75,security=-25,credit=50,other=0,basis='Nominal',reference='Practice memo • 8.75% less 25 bp plus 50 bp',**{'from':'2026-04-01','until':'2027-03-31'})
     run5(dict(op='addRate',c=c,entry=band,data=base64.b64encode(_MEMO).decode()))
    cfg.update(demoReady=True,gl=['150001 ROU', '150002 Accumulated depreciation', '250001 Lease liability', '510001 Finance cost', '520001 Depreciation', '110001 Cash clearing', '230001 Restoration provision', '530001 Exempt expense', '140001 Prepaid / accrued rent', '160001 Net investment', '160002 Asset disposal clearing', '410001 Finance income', '410002 Rental income', '160003 Accrued rental'])
    run5(dict(op='config',c=c,config=cfg))
def demo_import(files,target):
 started=time.monotonic()
 if not 1<=len(files)<=3:raise ValueError('Select all three PDFs together from the Demo PDFs folder.')
 docs={}
 for f in files:
  raw=base64.b64decode(f['data'],validate=True)
  code=DEMO_DIGESTS.get(hashlib.sha256(raw).hexdigest())
  if not code or code in docs:raise ValueError('Use one original each of A01.pdf, A02.pdf and A03.pdf from Demo PDFs. Other agreements belong in Document intake.')
  text=extract(raw,code+'.pdf')
  fields=analyze(text)
  def value(key):return re.search(r'^'+key+r':\s*([^\n]+)',text,re.M).group(1).strip()
  docs[code]=(f['data'],dict(id=code,name=value('Name'),rent=float(value('Rent')),term=int(value('Term')),step=float(value('Step')),every=int(value('Every')),start=value('Start'),timing=value('Timing'),branch=value('Branch'),notes=text,hits=fields['hits']))
 plans=[]
 for c in [target]:
  existing=run5(dict(op='load',c=c))
  if existing['config'].get('lock','')>='2026-04':raise ValueError(c+' is locked. Existing data was not changed.')
  todo=[]
  for code,(content,base) in sorted(docs.items()):
   old=next((e for e in existing['items'] if e['id']==code),None)
   if old:
    if old.get('demoSample') and old.get('status')=='Approved':continue
    raise ValueError('Existing record '+code+' in '+c+' needs attention. Open the register. Nothing was overwritten.')
   owner=False;machine=code=='A02'
   side=('Finance lessor' if machine else 'Operating lessor') if owner else 'Lessee'
   reason='Training example. Exclusive use and fixed term. '+('Title transfers at month 48. Clause 03 confirms 9% nominal.' if machine else 'The owner retains the asset and residual risk.')
   x=dict(base,area='Surat',assetClass='Machinery' if machine else 'Buildings',vendor=DEMO_NAMES[0 if owner else 1],centre='SUR-01',residual=0,free=0,restore=0,cost=0,credit=0,deposit=0,maintenance=0,renew=0,include='Exclude',lockin=0,notice=0,method='Extracted',reason=reason,side=side,status='Approved',kind='Recognised',currency='INR',profile='Standard',implicitStatus='Available' if machine else 'Unavailable',implicitRate=9 if machine else '',inputBasis='Nominal',rateEvidence='Practice agreement clause 03' if machine else ('Operating rental • no discount' if owner else 'Standard rate per training memo'),comparable=not machine and not owner,demoSample=True,assessment=['Yes']*5,conditions='Fictional preset for the supplied PDF. '+reason)
   x['rate']=run5(dict(op='quote',c=c,item=x))['nominal']
   if owner:lessrows(x)
   else:schedule(x)
   todo.append((content,x))
  plans.append((c,todo))
 saved=0
 for c,todo in plans:
  if not todo:continue
  batch=run5(dict(op='beginBatch',c=c,area='Surat'))
  items=[]
  for content,x in todo:
   x['sourceKey']=run5(dict(op='putDoc',c=c,batch=batch,data=content,fields=dict(x),name=x['id']+'.pdf',category='Qualified',reason='Verified sample PDF • '+x['side'],seconds=0,language='eng',retry=True))
   items.append(x)
  run5(dict(op='save',c=c,items=items))
  run5(dict(op='finishBatch',c=c,batch=batch,state='Completed',summary='Practice PDFs • '+str(len(items))+' approved'))
  saved+=len(items)
 return dict(saved=saved,seconds=round(time.monotonic()-started,2))

def run5(q):
 global DB
 with mutex:
  op=q['op'];c=q.get('c','').strip()
  if op=='threeDemo':
   if c not in catalog():raise ValueError('Select company')
   return demo_import(q['files'],c)
  names=catalog()
  if op=='companyAction':
   return recovery.company(HOME,store,names,q)
  if op=='new' or not names:
   name=c if op=='new' else 'My Company'
   if name in names or not name:raise ValueError('Choose a unique company')
   DB=store(name);init()
   with sqlite3.connect(DB) as d:d.execute('update companies set c=?',(name,))
   names=catalog()
   if op=='new':
    if not q.get('seed'):setup_demo(c)
    return True
  if not c:c=names[0]
  if c not in names:raise ValueError('Select company')
  DB=store(c);q['c']=c;q['actor']='Local';q.pop('accepted',None)
  with sqlite3.connect(DB) as d:
   if op in ('recovery','correct'):
    result=recovery.handle(d,c,q)
    if op=='recovery':result['companies']=recovery.archive_list(HOME)
    return result
   if op=='load':
    data=api(q);data.update(companies=names,pending=[]);return data
   if op in ('rates','quote','addRate','retire','letter'):
    if op=='quote' and q['item'].get('side')=='Operating lessor':return dict(source='Exempt',nominal=0)
    return rates.manage(d,c,q,'Local',True,[])
   if op in ['rejectDoc','beginBatch','finishBatch','putDoc','source','listDocs','batches','events']:return scope.handle(d,q,'Local',[],'Administrator')
   if op=='matrix':return matrix(d,q,c)
   if op=='lessrows':return lessrows(q['x'])
   if op=='pack':return pack(d,c,q)
   cfg=json.loads(d.execute('select config from companies').fetchone()[0])
   if op=='approve5':
    ids=q['ids'];batch=[]
    if not ids:raise ValueError('Select draft records')
    for id,version in ids:
     x=json.loads(d.execute('select j from leases where c=? and id=?',(c,id)).fetchone()[0])
     if x['version']!=version or x['status']!='Draft' or x.get('assessment')!=['Yes']*5 or x.get('warnings') or x.get('overrideRate') or x.get('method')=='Professional override':raise ValueError('Review individually first')
     if x.get('side')!='Operating lessor':rates.verify(d,c,x)
     x['status']='Approved';batch.append(x)
    return api(dict(op='save',items=batch,accepted=True,c=c,actor='Local'))
   if op=='audit5':return audit5(d,c,q)
   if op in ('ledger','post5'):return ledger(d,c,q,cfg)
   if op=='config':
    new=q['config']
    if cfg.get('lock','')>new.get('lock','') and not q.get('reason','').strip():raise ValueError('Explain reopening')
    if cfg.get('lock') and cfg.get('gl')!=new.get('gl'):raise ValueError('Reopen before changing historical mapping')
    if cfg.get('lock','')>new.get('lock',''):
     d.execute('create table if not exists posted(ref text primary key,j text)')
     for ref,j in d.execute('select ref,j from posted').fetchall():
      if ref[3:]>new.get('lock',''):
       scope.record(d,c,'','Local','Archived posting',ref,q['reason'],json.loads(j))
       d.execute('delete from posted where ref=?',(ref,))
    if q.get('reason'):scope.record(d,c,'','Local','Reopen',c,q['reason']);d.commit()
   if op=='save':
    registry=rates.rules(d,c) if q.get('bulk') else None
    for x in q['items']:
     if q.get('edit') and x['id']!=q['edit']:raise ValueError('ID is fixed')
     if x.get('side')=='Operating lessor':x.update(rate=0,selection=dict(source='Operating',nominal=0))
     else:rates.assign(d,c,x,q.get('bulk'),registry)
     if less(x):lessrows(x)
     if x['status']=='Approved' and not q.get('bulk') and x.get('assessment')!=['Yes']*5:raise ValueError('Complete the checks')
     if (x.get('sourceKey') or q.get('edit') or x.get('method')=='Professional override') and not x.get('reason','').strip():raise ValueError('Document the assessment')
     x.update(version=secrets.token_hex(9),maker='Local')
   if op not in ('save','config','backup','exit','calc','report','history','working','xlsx','docx','read','scan','analyze','parseBulk'):raise ValueError('Unsupported action')
   return api(q)

def pack(d,c,q):
 code=q['currency'];year=int(q['year']);fmt5=q['format']
 cfg=json.loads(d.execute('select config from companies').fetchone()[0])
 items=[x for x in portfolio(d,c) if x['status']=='Approved' and x.get('currency','INR')==code]
 classes=sorted({x['assetClass'] for x in items if not less(x) and x['kind']=='Recognised'})
 labels=['ROU by asset class','Liability bridge • financing','Balance sheet • Division II','Undiscounted lease payments','Profit and loss','Cash outflow','Weighted annual nominal rate','Property document exceptions','Lessor income','Finance lease net investment','Lessor receipts by maturity','Accounting policy and review']
 tables=[{} for _ in labels];raw=[];amounts=[];manual=[]
 for col,y in enumerate([year,year-1]):
  lo=y*12+3;hi=lo+11;inputs=cfg.get('inputs',{}).get(code+str(y),{})
  start=len(raw)+2
  def point(t,name,val,formula=None):
   tables[t-1].setdefault(name,[None,None])[col]=(val,formula)
  def inp(t,key,caption):
   value=inputs.get(key,'')
   point(t,caption,float(value) if value!='' else 'Review' if items else 'Review')
  for x in items:
   a=month(x['start']);l=less(x);r=lessrows(x) if l else schedule(x)
   if a>hi or a+len(r)<=lo:continue
   part=r[max(0,lo-a):hi-a+1];f=part[0];last=part[-1];new=a>=lo
   def tot(i):return round(sum(v[i] for v in part),2)
   line=[0.]*36
   if l:
    fin=x['side']=='Finance lessor'
    line[17 if fin else 18]=tot(3)
    if fin:line[19:23]=[0 if new else f[1],f[1] if new else 0,tot(2),last[4]]
    for j,v in enumerate(r[hi-a+1:]):line[(23 if fin else 29)+min(5,j//12)]+=v[2]
    if fin:line[35]=float(x.get('residual') or 0)
   elif x['kind']=='Recognised':
    close=last[5];cur=max(0,min(close,close-r[min(len(r)-1,hi-a+12)][5]))
    line[:11]=[0 if new else f[6],f[6] if new else 0,tot(7),last[8],0 if new else f[1],f[1] if new else 0,tot(2),tot(4)+tot(2),close,cur,close-cur]
    for j,v in enumerate(r[hi-a+1:]):line[11+(j>=12)+(j>=60)]+=v[3]
    line[14]=x['rate']*close
   else:line[15 if x['kind']=='Short term' else 16]=tot(9)
   raw.append([y,x['id'],x.get('side','Lessee'),x['assetClass'],*line,x['rate']])
   if x.get('titleIssue'):point(8,x['id']+' • '+x['name'],x['titleIssue'])
  if len(raw)+2==start:raw.append([y,'No activity','','',*([0]*37)])
  end=len(raw)+1
  from openpyxl.utils import get_column_letter as letter
  def rng(j):
   k=letter(j+5);return f'Data!{k}{start}:{k}{end}'
  def add(t,name,j,cls=None):
   total=sum(row[j+4] for row in raw[start-2:end-1] if cls==None or row[3]==cls)
   formula='SUM('+rng(j)+')' if cls==None else 'SUMIF('+rng(-1)+',"='+cls.replace('~','~~').replace('*','~*').replace('?','~?').replace('"','""')+'",'+rng(j)+')'
   point(t,name,round(total,2),'='+formula)
   return total
  for cls in classes or ['All']:
   for i,s in enumerate(['Opening','Additions','Depreciation','Closing']):add(1,cls+' / '+s,i,cls if classes else None)
  for i,s in enumerate(['Opening','New liabilities','Interest','Scheduled payments against debt','Closing']):add(2,s,4+i)
  for j,s in [(3,'ROU carrying amount'),(9,'Current'),(10,'Non-current')]:add(3,s,j)
  for j,s in enumerate(['Within one year','Years 2 to 5','After five years']):add(4,s,11+j)
  for j,s in [(2,'Depreciation'),(6,'Interest'),(15,'Short term'),(16,'Low value')]:add(5,s,j)
  for k,s in [('variable','Variable expenses'),('sublease','Sublease income'),('sale','Sale and leaseback gain / loss')]:inp(5,k,s)
  add(6,'Scheduled debt payments only',7)
  inp(6,'cash','Actual total lease cash outflow')
  den=sum(v[12] for v in raw[start-2:end-1]);num=sum(v[18] for v in raw[start-2:end-1])
  point(7,'Weighted rate (%)',round(num/den,5) if den else 'N/A',f'=IFERROR(SUM({rng(14)})/SUM({rng(8)}),"N/A")')
  point(8,'Review status',inputs.get('titles') or 'Review register and title documents')
  add(9,'Finance income',17);add(9,'Operating income',18)
  inp(9,'sales','Selling profit or loss');inp(9,'other','Variable income')
  for j,s in [(19,'Opening'),(20,'New net investment'),(17,'Finance income'),(21,'Scheduled receipts'),(22,'Closing incl. unresolved residual'),(35,'Residual at contractual end')]:add(10,s,j)
  for off,side in [(23,'Finance'),(29,'Operating')]:
   for i in range(6):add(11,side+' / '+('Year '+str(i+1) if i<5 else 'After year 5'),off+i)
  point(12,'Policy',inputs.get('policy') or 'Review draft. Fixed lease payments are discounted at commencement. ROU assets are depreciated over the modelled term. Confirm elections, useful lives and lessor policies.')
  point(12,'Additional commitments and risks',inputs.get('risks') or 'Review options, guarantees, restrictions, uncommenced leases and variable exposures.')
 names=[str(year)+'–'+str(year+1)[-2:],str(year-1)+'–'+str(year)[-2:]]
 title=c+'  /  '+code+'  /  FY '+names[0]
 warning='Draft • approved records only. Scheduled flows assume settlement. Reconcile actual cash, modifications, impairment, residual collections and comparative completeness before signing.'
 def val(v):return v[0] if v else '—'
 if fmt5=='preview':return [[label,[[k,val(a),val(b)] for k,(a,b) in data.items()]] for label,data in zip(labels,tables)]
 buf=io.BytesIO()
 if fmt5=='xlsx':
  import openpyxl as xl
  from openpyxl.styles import PatternFill,Font,Alignment
  from openpyxl.chart import BarChart,Reference
  w=xl.Workbook();home=w.active;home.title='Index';home.append([title,'Current','Previous']);home.append([warning])
  data=w.create_sheet('Data');data.append(['FY','Lease','Role','Class','Opening ROU','New ROU','Dep','Closing ROU','Opening debt','Additions','Interest','Debt service','Closing debt','Current','Noncurrent','Y1','Y2-5','Y6+','Weighted','Short','Low','Finance income','Operating income','Opening NI','New NI','Receipts','Closing NI',*['Finance '+str(i) for i in range(1,7)],*['Operating '+str(i) for i in range(1,7)],'Residual','Rate %'])
  for n,row in enumerate(raw,2):
   data.append(row);data['S'+str(n)]=f'=M{n}*AO{n}'
   for j in (2,3,4):data.cell(n,j).data_type='s'
  for i,(label,tab) in enumerate(zip(labels,tables),1):
   s=w.create_sheet('Note '+str(i));home.append([label]);home.cell(i+2,1).hyperlink="#'Note "+str(i)+"'!A1"
   s.append([label,*names]);s.append([title,'Back to index']);s['B2'].hyperlink="#Index!A1"
   for k,pair in tab.items():
    s.append([k]+[v[1] or v[0] if v else '—' for v in pair])
    s.cell(s.max_row,1).data_type='s'
    for j,v in enumerate(pair,2):
     if v and not v[1] and isinstance(v[0],str):s.cell(s.max_row,j).data_type='s'
   if i in (2,10):
    s.append(['Bridge difference',*[f'={ch}3+{ch}4+{ch}5-{ch}6-{ch}7' for ch in 'BC']])
   if i==3:
    chart=BarChart();chart.title='Closing balances';chart.add_data(Reference(s,min_col=2,max_col=3,min_row=3,max_row=5));chart.set_categories(Reference(s,min_col=1,min_row=3,max_row=5));home.add_chart(chart,'B4')
  for s in w:
   s['A1'].data_type='s';s.freeze_panes='B2'
   for j in range(1,s.max_column+1):s.column_dimensions[letter(j)].width=22 if s==data else 62 if j==1 else 39
   for n,row in enumerate(s.rows,1):
    if s!=data:s.row_dimensions[n].height=96 if n==2 or s.title in ('Note 12','Note 8') else 36
    for cell in row:
     cell.fill=PatternFill('solid',fgColor='42165E' if n==1 else 'F1E9FC' if n%2 else 'FFFBEE')
     cell.font=Font(name='Calibri',bold=n==1,color='FFFFFF' if n==1 else '36174A')
     if s!=data:cell.alignment=Alignment(wrap_text=True,vertical='center')
     if cell.column>1:cell.number_format='#,##0.00###;[Red](#,##0.00###);0.00'
  w.save(buf)
 else:
  from docx import Document
  from docx.shared import RGBColor
  doc=Document();doc.sections[0].footer.paragraphs[0].text=title+'    •    LEASE 360'
  doc.add_heading(title,0);doc.add_paragraph(warning)
  for i,(label,tab) in enumerate(zip(labels,tables),1):
   h=doc.add_heading(str(i)+'   '+label,2);h.runs[0].font.color.rgb=RGBColor.from_string('52236A')
   t=doc.add_table(rows=1,cols=3);t.style='Light Shading'
   for cell,v in zip(t.rows[0].cells,['Particulars',*names]):cell.text=v
   for k,(a,b) in tab.items():
    for cell,v in zip(t.add_row().cells,[k,val(a),val(b)]):cell.text=f'{v:,.5f}' if isinstance(v,(float,int)) and i==7 else f'{v:,.2f}' if isinstance(v,(float,int)) else str(v)
  doc.save(buf)
 return base64.b64encode(buf.getvalue()).decode()

class Handler(BaseHTTPRequestHandler):
 def do_GET(self):
  if self.path.startswith('/'+token+'/ocr/'):
   name=self.path.split('/ocr/',1)[1]
   if not re.fullmatch(r'[a-z0-9_.-]+',name) or not (OCR/name).is_file():self.send_error(404);return
   data=(OCR/name).read_bytes()
   self.send_response(200);self.send_header('Content-Type','application/javascript' if name.endswith('.js') else 'application/octet-stream');self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);return
  if self.path!='/'+token:self.send_error(404);return
  self.send_response(200);self.send_header('Content-Type','text/html; charset=utf-8');self.end_headers();self.wfile.write(_UI.replace(b'__TOKEN__',token.encode()))
 def do_POST(self):
  if self.path!='/'+token or self.headers.get('Origin')!='http://127.0.0.1:'+str(server.server_port):self.send_error(403);return
  try:res=json.dumps(dict(result=run5(json.loads(self.rfile.read(int(self.headers['Content-Length']))))))
  except Exception as e:res=json.dumps(dict(error=str(e) or 'Check inputs'))
  self.send_response(200);self.end_headers();self.wfile.write(res.encode())
 def log_message(self,*a):pass
if __name__=='__main__':
 if not catalog() or 'Portfolio Demo' in catalog():setup_demo()
 if '--test' in sys.argv:
  c=run5(dict(op='load'))['companies'][0]
  assert len(api(dict(op='report',c=c,lo='2026-04',hi='2026-06')))==0
  (HOME/'ok.txt').write_text('Empty OK')
 else:
  server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
  url='http://127.0.0.1:'+str(server.server_port)+'/'+token
  if '--ui-test' in sys.argv:(HOME/'url.txt').write_text(url)
  else:webbrowser.open(url)
  server.serve_forever()
