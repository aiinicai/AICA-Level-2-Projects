import re, secrets, json, csv, hashlib, os, tempfile
from pathlib import Path
from decimal import Decimal, ROUND_HALF_UP
from openpyxl import Workbook, load_workbook
PATTERNS={'PAN':r'\b[A-Z]{5}[0-9]{4}[A-Z]\b','TAN':r'\b[A-Z]{4}[0-9]{5}[A-Z]\b','EMAIL':r'\b[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}\b','PHONE':r'(?<!\d)[6-9]\d{9}(?!\d)','AADHAAR_CANDIDATE':r'(?<!\d)\d{12}(?!\d)'}
PATTERNS['GSTIN']=r'\b[0-9]{2}[A-Z]{5}[0-9]{4}[A-Z][0-9A-Z]Z[0-9A-Z]\b'
IDENTITY={'gstin','legalname','tradename','accountnumber','bankaccountnumber','ifsc','registeredaddress','pan','tan','name','taxpayername','deductorname','email','mobile','address','bankaccount','aadhaar'}
AMOUNTS={'amount','taxdeducted','taxdeposited','total','tds','income','transactionamount'}
class Blocked(Exception): pass
class Mapping:
    def __init__(self): self.values={}
    def add(self,value,kind='IDENTITY'):
        if not isinstance(value,str) or not value.strip(): return
        if value not in self.values:
            kind = next((k for k,p in PATTERNS.items() if re.fullmatch(p,value,re.I)),kind) if kind=='IDENTITY' else kind
            token=kind+'_'+''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(12))
            self.values[value]=token
    def replace(self,text):
        if not self.values:return text
        return re.sub('|'.join(re.escape(x) for x in sorted(self.values,key=len,reverse=True)),lambda m:self.values[m.group()],text)
    def discover(self,text):
        for line in text.splitlines():
            m=re.match(r"\s*(Name|Assessee|Taxpayer name|Deductor(?: name)?|Company name|Legal name)\s*:\s*(.+)",line,re.I)
            if m:
                label,value=m.groups(); label=label.lower()
                value=re.split(r"\s+(?:PAN|TAN|GSTIN|Bank account|Amount)\s*:",value,maxsplit=1,flags=re.I)[0].strip()
                if value and not re.fullmatch(r"[A-Z_]+_[A-Z]{12}",value):
                    self.add(value,"COMPANY" if label.startswith(("deductor","company","legal")) else "PERSON")
            for m in re.finditer(r"\b(?:Bank account(?: number| no\.?)?|A/c(?: number| no\.?)?|Account(?: number| no\.?))\s*:?\s*([0-9]{6,20})(?!\d)",line,re.I):
                self.add(m.group(1),"BANK")
        for kind,pattern in PATTERNS.items():
            for m in re.finditer(pattern,text,re.I): self.add(m.group(),kind)
    def discover_pdf_aliases(self,text):
        # Only derive observed, whole-word prefixes of explicitly labelled personal names.
        # Distinct aliases retain distinct reversible tokens; ambiguous names require review.
        names=[v for v,t in self.values.items() if t.startswith('PERSON_') and len(v.split())>=2]
        for name in names:
            parts=name.split()
            if not all(re.fullmatch(r"[A-Za-z][A-Za-z'-]*",p) for p in parts):continue
            for n in range(len(parts)-1,0,-1):
                alias=' '.join(parts[:n])
                if len(alias)<3:continue
                for match in re.finditer(r'(?<!\w)'+re.escape(alias)+r'(?!\w)',text,re.I):
                    if any(m.start()<=match.start() and match.end()<=m.end() for m in re.finditer(r'(?<!\w)'+re.escape(name)+r'(?!\w)',text,re.I)):continue
                    self.add(match.group(),'PERSON_ALIAS')
                    if self.values[match.group()].startswith('PERSON_ALIAS_') and len(self.values[match.group()])>19:
                        token='PA_'+''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(5))
                        while token in self.values.values():
                            token='PA_'+''.join(secrets.choice('ABCDEFGHJKLMNPQRSTUVWXYZ') for _ in range(5))
                        self.values[match.group()]=token

class Finance:
    def __init__(self,factor='2'):
        self.factor=Decimal(factor)
        if not self.factor.is_finite() or self.factor<=0 or self.factor!=self.factor.to_integral_value():raise Blocked('Use a positive integer multiplier')
    def transform(self,value):
        try:
            if isinstance(value,bool):raise ValueError()
            d=Decimal(str(value))
            from decimal import localcontext
            with localcontext() as ctx:
                ctx.prec=max(50,len(d.as_tuple().digits)+len(self.factor.as_tuple().digits)+10)
                result=d*self.factor
                if not d.is_finite() or result.quantize(Decimal('.01'))!=result:raise ValueError()
            return str(result)
        except Exception:raise Blocked('Unsupported financial precision or value') from None

def key(s):return re.sub(r'[^a-z0-9]','',str(s).lower())
def digest(p):return hashlib.sha256(p.read_bytes()).digest()
def pdf_module():
    try:from plugins import pdf_engine; return pdf_engine
    except ImportError:raise Blocked('PDF plugin not installed') from None

def unique_pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result:raise Blocked('Duplicate JSON key')
        result[k]=v
    return result

def load(p, password=None):
    ext=p.suffix.lower()
    if ext=='.json':return json.loads(p.read_text(encoding='utf-8-sig'),parse_float=Decimal,object_pairs_hook=unique_pairs,parse_constant=lambda x: (_ for _ in ()).throw(Blocked("Nonfinite JSON number")))
    if ext in ('.txt','.csv'):
        raw=p.read_text(encoding='utf-8-sig'); delim=',' if ext=='.csv' else '^'
        rows=list(csv.reader(__import__('io').StringIO(raw),delimiter=delim))
        if not rows or len(rows[0])<2 or any(len(r)!=len(rows[0]) for r in rows):raise Blocked('Unsupported delimited schema')
        return rows
    if ext=='.xlsx':
        w=load_workbook(p,data_only=False)
        if len(w.worksheets)!=1 or w.active.sheet_state!='visible':raise Blocked('Multiple or hidden sheets require manual review')
        s=w.active
        if any(c.data_type=='f' for row in s for c in row):raise Blocked('Formula workbook unsupported')
        if any(d.hidden for d in s.row_dimensions.values()) or any(d.hidden for d in s.column_dimensions.values()):raise Blocked('Hidden rows or columns unsupported')
        return [list(r) for r in s.values]
    if ext in ('.docx','.pptx'):
        from core.document_coverage import office_text
        return office_text(p)
    if ext=='.pdf':
        r=pdf_module().inspect_pdf(p, password=password)
        if r['blocked']:raise Blocked('PDF inspection blocked')
        return r['text']
    raise Blocked('Unsupported file type')

def fields(obj,ext):
    if ext=='.json':
        def walk(x):
            if isinstance(x,dict):
                for k,v in x.items():
                    if isinstance(v,(dict,list)):yield from walk(v)
                    else:yield key(k),v
            elif isinstance(x,list):
                for v in x:
                    if not isinstance(v,(dict,list)):raise Blocked('Unknown JSON array schema')
                    yield from walk(v)
        yield from walk(obj)
    elif ext!='.pdf':
        if not obj or any(len(r)!=len(obj[0]) for r in obj) or len(set(map(key,obj[0])))!=len(obj[0]):raise Blocked('Invalid header')
        for row in obj[1:]:
            for k,v in zip(obj[0],row):yield key(k),v

def run_batch(sources,out,mapping,finance=None,approved_fields=(), *, passwords=None, reconciliation_groups=()):
    passwords = passwords or {}
    out=Path(out); out.mkdir(parents=True,exist_ok=True); sources=list(map(Path,sources)); approved=set(map(key,approved_fields)); loaded=[]
    for p in sources:
        ext=p.suffix.lower(); h=digest(p); obj=load(p, passwords.get(p)); loaded.append((p,ext,obj,h))
        if ext=='.pdf':mapping.discover(obj);continue
        if ext in ('.docx','.pptx'):
            if finance:raise Blocked('Office financial transformation unsupported')
            for line in obj:mapping.discover(line)
            continue
        for k,v in fields(obj,ext):
            if k in IDENTITY:
                if v not in (None,'') and not isinstance(v,str):raise Blocked('Non-string identifier requires manual review')
                mapping.add(v,k.upper())
            elif k not in AMOUNTS and k not in approved and v not in (None,''):raise Blocked('Unknown field requires explicit approval')
            if isinstance(v,str) and k not in AMOUNTS:mapping.discover(v)
    for p,ext,obj,h in loaded:
        if ext=='.pdf':mapping.discover_pdf_aliases(obj)
    from core.schema import classify, reconcile_groups
    groups=[]
    for group in reconciliation_groups:
        if any(not isinstance(i,int) or i<1 or i>len(loaded) for i,k in group):raise Blocked("Invalid reconciliation source index")
        groups.append([(loaded[i-1][1],loaded[i-1][2],key(k)) for i,k in group])
    reconciliation=reconcile_groups(groups,finance)
    def convert(k,v):
        if v is None or v=='':return v
        if k in AMOUNTS and finance:
            s=finance.transform(v)
            return s if isinstance(v,str) else int(Decimal(s)) if isinstance(v,int) else Decimal(s)
        if isinstance(v,str):return mapping.replace(v)
        if k in IDENTITY:raise Blocked('Non-string identifier requires manual review')
        return v
    def walk(x):
        if isinstance(x,dict):return {k:walk(v) if isinstance(v,(dict,list)) else convert(key(k),v) for k,v in x.items()}
        return [walk(v) for v in x]
    def encode(x):
        if isinstance(x,Decimal):return str(x)
        if isinstance(x,dict):return '{'+','.join(json.dumps(k)+':'+encode(v) for k,v in x.items())+'}'
        if isinstance(x,list):return '['+','.join(map(encode,x))+']'
        return json.dumps(x,ensure_ascii=False)
    with tempfile.TemporaryDirectory(dir=out) as tmp:
        stage=Path(tmp); reports=[]
        for i,(p,ext,obj,h) in enumerate(loaded,1):
            dest=stage/f'output_{i:03d}{ext}'
            if ext=='.pdf':
                if finance:raise Blocked('PDF financial mapping requires explicit representation review')
                r=pdf_module().anonymise_pdf(p,dest,replacements=mapping.values, password=passwords.get(p), min_font_scale=0.30)
                if r.get('status')!='review_required':raise Blocked('PDF verification failed')
                if r.get('counts',{}).get('layout_overflow',0):raise Blocked('PDF replacement exceeds available space; use manual visual masking or review the source layout')
            elif ext in ('.docx','.pptx'):
                from core.document_coverage import rebuild_office
                rebuild_office(p,dest,mapping)
            elif ext=='.json':dest.write_text(encode(walk(obj)),encoding='utf-8')
            else:
                rows=[obj[0]]+[[convert(key(k),v) for k,v in zip(obj[0],r)] for r in obj[1:]]
                if ext=='.xlsx':
                    w=Workbook(); s=w.active
                    for row in rows:
                        s.append(row)
                        for c in s[s.max_row]:
                            if isinstance(c.value,str):c.data_type='s'
                    w.save(dest)
                else:
                    with dest.open('w',encoding='utf-8',newline='') as f:csv.writer(f,delimiter=',' if ext=='.csv' else '^').writerows(rows)
            if not dest.exists():raise Blocked('Missing staged output')
            check=load(dest)
            from core.output_check import verify_amounts
            verified_amounts=0 if ext in ('.docx','.pptx') else verify_amounts(obj,check,ext,finance)
            text=str(check)
            if any(x.casefold() in text.casefold() for x in mapping.values) or any(re.search(r,text,re.I) for r in PATTERNS.values()):raise Blocked('Residual candidate detected')
            reports.append({'file':dest.name,'status':'review_required','residual_candidates':0,'verified_amounts':verified_amounts,'profile':classify(obj,ext)})
        if any(digest(p)!=h for p,e,o,h in loaded):raise Blocked('Source changed')
        (stage/'review.json').write_text(json.dumps({'status':'review_required','files':reports,'reconciliation':reconciliation,'warning':'Residual scan is not proof of anonymity'},indent=2))
        from core.naming import publish_review
        final=publish_review(stage,out)
        return final
