"""Stage 3 demo-only repository. Master tables use RAM SQLite; no professional import."""
from pathlib import Path
import sqlite3, uuid, hashlib, hmac, secrets, json
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation

ROOT = Path(__file__).resolve().parent.parent
DEMO_USER = 'DEMO-REVIEWER-01'
# Public demo credential only, not a professional authentication system.
_SALT = bytes.fromhex('f62ec5db1b66fd803e379c2903ca3f5b')
# Precomputed PBKDF2 verifier, not plaintext. Demo password is documented.
_VERIFIER = bytes.fromhex('1cc09ff543be27096be7b947b9838f0d108bf65cac573ce81a555e8fd2f20116')

def authenticate(user, password):
    if user.strip() != DEMO_USER or len(password)>256: return False
    got=hashlib.pbkdf2_hmac('sha256',password.encode(),_SALT,310_000)
    return hmac.compare_digest(got,_VERIFIER)

def date_iso(value, optional=False):
    if not value.strip() and optional: return None
    try: return datetime.strptime(value.strip(),'%d-%m-%Y').date().isoformat()
    except ValueError: raise ValueError('Use a valid date in DD-MM-YYYY format.') from None

def display_date(value):
    return date.fromisoformat(value).strftime('%d-%m-%Y') if value else ''

def fiscal_years(start,end):
    s,e=date.fromisoformat(start),date.fromisoformat(end)
    if s>e: raise ValueError('Review start must not be after review end.')
    a=s.year-(s.month<4); b=e.year-(e.month<4)
    if b-a>30: raise ValueError('Check the review period: more than 31 financial years.')
    return [(f'{y}-{(y+1)%100:02}',f'{y}-04-01',f'{y+1}-03-31') for y in range(a,b+1)]

def paise(value, unit="lakh"):
    if unit not in ("lakh", "rupees"): raise ValueError("Unknown amount unit.")
    if not str(value).strip(): return None
    try: d=Decimal(str(value).replace(',','').strip())*(100 if unit=='rupees' else 10_000_000)
    except InvalidOperation: raise ValueError('Enter a valid amount in '+('₹ (full rupees).' if unit=='rupees' else '₹ lakh.')) from None
    if not d.is_finite() or d<0 or d!=d.to_integral_value() or d>9_000_000_000_000_000_000:
        raise ValueError('Amount must be nonnegative, within range and exact to the paise ('+('up to 2 decimal places in rupees' if unit=='rupees' else 'up to 7 decimal places in lakh')+').')
    return int(d)

def indian_number(n):
    s=str(abs(int(n))); tail=s[-3:]; head=s[:-3]; groups=[]
    while head: groups.insert(0,head[-2:]); head=head[:-2]
    return ('-' if n<0 else '')+','.join(groups+[tail])

def lakh(n):
    if n is None:return ''
    a,b=divmod(n,10_000_000)
    return indian_number(a)+(('.'+f'{b:07}'.rstrip('0')) if b else '')

def rupees(n):
    if n is None:return ''
    a,b=divmod(n,100)
    return indian_number(a)+(f'.{b:02}' if b else '')

class Store:
    def __init__(self):
        self.db=sqlite3.connect(':memory:'); self.db.row_factory=sqlite3.Row; self.db.execute('PRAGMA temp_store=MEMORY')
        self.db.executescript((ROOT/'resources/schema.sql').read_text(encoding='utf-8'))
        self.db.executescript('''CREATE TABLE demo_profile(key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE demo_branch(id TEXT PRIMARY KEY REFERENCES branch(id) ON DELETE CASCADE, city TEXT, state TEXT, head TEXT, staff INTEGER CHECK(staff>=0));
        CREATE TABLE demo_financial(fy TEXT PRIMARY KEY REFERENCES review_year(fy) ON DELETE CASCADE, tax_paise INTEGER, other_paise INTEGER, staff INTEGER, articles INTEGER);
        CREATE TABLE demo_fixture(partner_id TEXT REFERENCES partner(id) ON DELETE CASCADE, fy TEXT REFERENCES review_year(fy) ON DELETE CASCADE, n INTEGER, PRIMARY KEY(partner_id,fy));''')
        self._audit_key=secrets.token_bytes(32)
        self._seed()
        from .engine import Engine
        self.engine=Engine(self)
    def rows(self,sql,args=()): return [dict(r) for r in self.db.execute(sql,args)]
    def _seed(self):
        with self.db:
            self.db.execute('''INSERT INTO project(id,mode,pu_name,frn,constitution,established_on,review_reference,cycle,review_start,review_end,scope,reviewer_id) VALUES(1,'demo',?,?,?,?,?,?,?,?,?,?)''',('Arvind Mehra & Associates LLP','FRN 1XXXXXW (Demo)','LLP','1998-04-01','DEMO-2026','Subsequent','2022-04-01','2025-03-31','HO and branches',DEMO_USER))
            self.db.executemany('INSERT INTO review_year VALUES(?,?,?)',fiscal_years('2022-04-01','2025-03-31'))
            self.db.executemany('INSERT INTO demo_profile VALUES(?,?)',[('head_office','Fictional Tower, Nariman Point, Mumbai'),('contact','CA Arvind Mehra (Demo)'),('email','demo@example.invalid'),('previous','Completed — 2023 (Demo)')])
            for id,name,city,state,head,staff,ho in [('B1','Mumbai (Head Office)','Mumbai','Maharashtra','CA Arvind Mehra',42,1),('B2','Pune Branch','Pune','Maharashtra','CA Rohan Desai',23,0),('B3','Bengaluru Branch','Bengaluru','Karnataka','CA Priya Venkatesh',17,0)]:
                self.db.execute('INSERT INTO branch VALUES(?,?,?,?,?)',(id,name,city+', '+state,ho,'yes'))
                self.db.execute('INSERT INTO demo_branch VALUES(?,?,?,?,?)',(id,city,state,head,staff))
            names=[('CA Arvind Mehra','Managing Partner','B1',1998),('CA Neha Kulkarni','Audit Partner','B1',2006),('CA Rohan Desai','Audit Partner','B2',2010),('CA Priya Venkatesh','Tax & Assurance','B3',2014),('CA Imran Shaikh','Assurance Partner','B2',2017)]
            counts=[118,102,87,96,64,109,97,91,104,72,121,113,98,128,100]
            for i,(name,role,branch,year) in enumerate(names):
                id=f'P{i+1}'; joined=f'{year}-04-01'
                self.db.execute('INSERT INTO partner VALUES(?,?,?,?,?,?,?)',(id,name,f'0XXX{i+1:02}',joined,None,role,'yes'))
                self.db.execute('INSERT INTO partner_branch VALUES(?,?,?,?)',(id,branch,joined,None))
                for y,n in zip(self.years(),counts[i*3:i*3+3]): self.db.execute('INSERT INTO demo_fixture VALUES(?,?,?)',(id,y['fy'],n))
            for y,(a,t,o,staff,articles) in zip(self.years(),[(312,186,74,74,31),(348,201,88,79,34),(391,224,97,82,36)]):
                for m,v in [('total_pu_revenue',a+t+o),('assurance_function_revenue',a),('revenue_from_assurance_clients',None)]:
                    self.db.execute('INSERT INTO financial_fact VALUES(?,?,?,?,?)',(y['fy'],m,paise(v) if v is not None else None,'Synthetic illustration' if v is not None else None,None))
                self.db.execute('INSERT INTO demo_financial VALUES(?,?,?,?,?)',(y['fy'],paise(t),paise(o),staff,articles))
    def audit(self,action,token='workspace',detail='Local session event'):
        previous=self.db.execute('SELECT digest FROM audit_event ORDER BY id DESC LIMIT 1').fetchone(); prev=previous[0] if previous else ''
        now=datetime.now(timezone.utc).isoformat(timespec='seconds')
        actor=self.project()['reviewer_id']
        digest=hmac.new(self._audit_key,json.dumps([prev,now,actor,action,token,detail],separators=(',',':')).encode(),'sha256').hexdigest()
        self.db.execute('INSERT INTO audit_event(at_utc,actor_id,action,object_token,detail_redacted,previous_digest,digest) VALUES(?,?,?,?,?,?,?)',(now,actor,action,token,detail,prev,digest))
    def log(self,action):
        with self.db:self.audit(action)
    def project(self):
        return self.rows('SELECT * FROM project')[0] | {r['key']:r['value'] for r in self.rows('SELECT * FROM demo_profile')}
    def years(self):return self.rows('SELECT * FROM review_year ORDER BY start_date')
    def partners(self):
        return self.rows('''SELECT p.*, pb.branch_id,b.name AS branch_name, COALESCE((SELECT SUM(n) FROM demo_fixture f WHERE f.partner_id=p.id),0) AS fixture_count FROM partner p LEFT JOIN partner_branch pb ON pb.partner_id=p.id LEFT JOIN branch b ON b.id=pb.branch_id ORDER BY p.rowid''')
    def branches(self):
        return self.rows('''SELECT b.*,d.city,d.state,d.head,d.staff,(SELECT COUNT(*) FROM partner_branch pb WHERE pb.branch_id=b.id) AS partner_count,COALESCE((SELECT SUM(f.n) FROM demo_fixture f JOIN partner_branch pb ON pb.partner_id=f.partner_id WHERE pb.branch_id=b.id),0) AS fixture_count FROM branch b JOIN demo_branch d ON d.id=b.id ORDER BY b.is_ho DESC,b.rowid''')
    def finance(self):
        result=[]
        for y in self.years():
            facts={r['measure']:r['amount_paise'] for r in self.rows('SELECT * FROM financial_fact WHERE fy=?',(y['fy'],))}
            extra=self.rows('SELECT * FROM demo_financial WHERE fy=?',(y['fy'],))
            result.append({'fy':y['fy'],**{m:facts.get(m) for m in ('total_pu_revenue','assurance_function_revenue','revenue_from_assurance_clients')},**(extra[0] if extra else dict(tax_paise=None,other_paise=None,staff=None,articles=None))})
        return result
    def profile_save(self, data):
        self._guard_intake()
        for k in ('pu_name','frn','constitution'):
            if not data[k].strip(): raise ValueError('Firm name, registration number and constitution are required.')
        if data['established_on'] and data['established_on']>data['review_end']:raise ValueError('Establishment date is after the review period.')
        years=fiscal_years(data['review_start'],data['review_end']); keep={y[0] for y in years}; old={y['fy'] for y in self.years()}
        with self.db:
            # Only demo facts exist. Remove out-of-scope demo data; UI requires confirmation.
            for fy in old-keep:
                self.db.execute('DELETE FROM financial_fact WHERE fy=?',(fy,))
                self.db.execute('DELETE FROM review_year WHERE fy=?',(fy,))
            self.db.executemany('INSERT OR IGNORE INTO review_year VALUES(?,?,?)',years)
            keys=('pu_name','frn','constitution','established_on','review_reference','cycle','review_start','review_end','scope','application_date','appointment_date')
            self.db.execute('UPDATE project SET '+','.join(k+'=?' for k in keys)+' WHERE id=1',tuple(data[k] for k in keys))
            for k in ('head_office','contact','email','previous'):self.db.execute('INSERT OR REPLACE INTO demo_profile VALUES(?,?)',(k,data[k]))
            self.audit('Practice Unit saved')
    def partner_save(self,data,id=None):
        self._guard_intake()
        name=data['name'].strip(); membership=data['membership_no'].strip().upper()
        if not name or not membership:raise ValueError('Partner name and membership number are required.')
        if data['left_on'] and (not data['joined_on'] or data['left_on']<data['joined_on']):raise ValueError('Leaving date requires a valid joining date and cannot precede it.')
        if not self.db.execute('SELECT 1 FROM branch WHERE id=?',(data['branch_id'],)).fetchone():raise ValueError('Select an existing branch.')
        existing=self.db.execute('SELECT id FROM partner WHERE membership_no=? COLLATE NOCASE',(membership,)).fetchone()
        if existing and existing[0]!=id:raise ValueError('This membership number already exists.')
        new=id is None; id=id or 'P-'+uuid.uuid4().hex[:10].upper()
        with self.db:
            vals=(name,membership,data['joined_on'],data['left_on'],data['role'],data['assurance_status'])
            if new:self.db.execute('INSERT INTO partner VALUES(?,?,?,?,?,?,?)',(id,*vals))
            else:
                if not self.db.execute('SELECT 1 FROM partner WHERE id=?',(id,)).fetchone():raise ValueError('Partner no longer exists.')
                self.db.execute('UPDATE partner SET name=?,membership_no=?,joined_on=?,left_on=?,role=?,assurance_status=? WHERE id=?',(*vals,id))
                self.db.execute('DELETE FROM partner_branch WHERE partner_id=?',(id,))
            self.db.execute('INSERT INTO partner_branch VALUES(?,?,?,?)',(id,data['branch_id'],data['joined_on'] or self.project()['review_start'],data['left_on']))
            self.audit('Partner added' if new else 'Partner updated',id)
        return id
    def partner_delete(self,id):
        self._guard_intake()
        with self.db:
            self.db.execute('DELETE FROM partner_branch WHERE partner_id=?',(id,));self.db.execute('DELETE FROM partner WHERE id=?',(id,));self.audit('Partner removed',id)
    def branch_save(self,data,id=None):
        self._guard_intake()
        if not data['name'].strip() or not data['city'].strip():raise ValueError('Office name and city are required.')
        if data['staff']<0:raise ValueError('Staff count must be nonnegative.')
        new=id is None; id=id or 'B-'+uuid.uuid4().hex[:10].upper()
        ho=self.db.execute('SELECT id FROM branch WHERE is_ho=1').fetchone()
        if data['is_ho'] and ho and ho[0]!=id:raise ValueError('Head office already exists. Edit the existing head office rather than creating another.')
        if not data['is_ho'] and ho and ho[0]==id:raise ValueError('Keep the existing head office designated as head office in this version.')
        if self.db.execute('SELECT 1 FROM branch WHERE lower(name)=lower(?) AND id<>?',(data['name'].strip(),id)).fetchone():raise ValueError('Office name already exists.')
        with self.db:
            vals=(data['name'].strip(),data['address'],int(data['is_ho']),data['assurance_status'])
            if new:self.db.execute('INSERT INTO branch VALUES(?,?,?,?,?)',(id,*vals))
            else:self.db.execute('UPDATE branch SET name=?,address=?,is_ho=?,assurance_status=? WHERE id=?',(*vals,id))
            self.db.execute('INSERT OR REPLACE INTO demo_branch VALUES(?,?,?,?,?)',(id,data['city'],data['state'],data['head'],data['staff']))
            self.audit('Branch added' if new else 'Branch updated',id)
        return id
    def branch_delete(self,id):
        self._guard_intake()
        b=self.db.execute('SELECT is_ho FROM branch WHERE id=?',(id,)).fetchone()
        if b and b[0]:raise ValueError('Head office cannot be removed.')
        if self.db.execute('SELECT 1 FROM partner_branch WHERE branch_id=?',(id,)).fetchone():raise ValueError('Reassign linked partners before removing this office.')
        with self.db:self.db.execute('DELETE FROM branch WHERE id=?',(id,));self.audit('Branch removed',id)
    def finance_save(self,fy,data,*,unit="lakh"):
        if fy not in [y['fy'] for y in self.years()]:raise ValueError('Financial year is outside this review.')
        ms=('total_pu_revenue','assurance_function_revenue','revenue_from_assurance_clients')
        a={k:paise(data[k],unit) for k in (*ms,'tax_paise','other_paise')}
        total=a[ms[0]]
        if total is not None and any(a[k] is not None and a[k]>total for k in ms[1:]):raise ValueError('Assurance or assurance-client receipts cannot exceed total PU revenue.')
        breakdown=[a[k] for k in (ms[1],'tax_paise','other_paise')]
        if total is not None and all(x is not None for x in breakdown) and sum(breakdown)!=total:raise ValueError('Assurance + tax + other breakdown must equal total, or leave optional breakdown blank.')
        nums=[]
        for k in ('staff','articles'):
            try:n=int(data[k]) if str(data[k]).strip() else None
            except ValueError:raise ValueError('Staff and articles must be whole numbers.') from None
            if n is not None and not 0<=n<=2_147_483_647:raise ValueError('Staff and articles must be nonnegative whole numbers within range.')
            nums.append(n)
        with self.db:
            for k in ms:self.db.execute('INSERT OR REPLACE INTO financial_fact VALUES(?,?,?,?,?)',(fy,k,a[k],'Reviewer input' if a[k] is not None else None,None))
            self.db.execute('INSERT OR REPLACE INTO demo_financial VALUES(?,?,?,?,?)',(fy,a['tax_paise'],a['other_paise'],*nums));self.audit('Financial information saved',fy)
        if hasattr(self,'engine'):self.engine.touch('Financial basis changed');self.engine.facts['R11']=('Information Pending','')
    def matrix(self):
        years=self.years(); result=[]
        for p in self.partners():
            vals=[]; fixture={r['fy']:r['n'] for r in self.rows('SELECT fy,n FROM demo_fixture WHERE partner_id=?',(p['id'],))}
            for y in years:
                expect=(p['assurance_status']!='no' and (not p['joined_on'] or p['joined_on']<=min(y['end_date'],self.project()['review_end'])) and (not p['left_on'] or p['left_on']>=max(y['start_date'],self.project()['review_start'])))
                vals.append({'fy':y['fy'],'expected':expect,'fixture':fixture.get(y['fy'],0)})
            result.append((p,vals))
        return result
    def metrics(self):
        matrix=self.matrix(); return dict(partners=len(matrix),branches=len(self.branches()),years=len(self.years()),expected=sum(v['expected'] for _,vals in matrix for v in vals),fixture=sum(v['fixture'] for _,vals in matrix for v in vals),imported=len(self.engine.rows) if hasattr(self,"engine") else 0,validated=len(self.engine.eligible()) if hasattr(self,"engine") else 0)

    def _guard_intake(self):
        if self.engine.rows:raise ValueError("Back up, then clear the imported population before changing structural masters. Financial amounts can still be updated.")
