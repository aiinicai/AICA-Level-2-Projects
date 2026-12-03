"""Local, demo-only intake. Never executes formulas, macros or links."""
import csv, hashlib, io, re, zipfile, difflib
from pathlib import Path
from datetime import datetime, date
from decimal import Decimal, InvalidOperation
from dataclasses import dataclass
from itertools import zip_longest

@dataclass(frozen=True)
class SavedCell:
    value: object
    note: str

def cell_value(v):
    return v.value if isinstance(v, SavedCell) else v

def has_data(v):
    return isinstance(v, SavedCell) or bool(txt(v))

ALIASES={
 'serial':['s no','sr no','serial no','serial number'],
 'udin':['udin','udin no','udin number','unique document identification number'],
 'client':['client name','entity name','assessee name','name of party','client','name of client','name of entity'],
 'pan':['pan','pan no','client pan','permanent account number','client identifier'],
 'partner':['partner','partner name','membership number','mrn','membership no','signing partner','member registration number','name of signing partner','name of partner'],
 'branch':['branch','branch location','office','location','signing location','name of branch','name of office'],
 'signed':['signing date','document date','date of signing','date signed','date of signing document','date of signing the document','date of signing of document'],
 'generated':['generation date','udin generated on','generated on','udin date','date of generation of udin','udin generation date'],
 'fy':['financial year','engagement fy','audit period','fy','period'],
 'description':['document description','description','particulars','nature of assignment','audit type','document type','type of engagement','nature of engagement'],
 'status':['udin status','status'], 'replacement':['replacement udin','replaced by'],
 'engagement':['engagement id','assignment id','engagement reference'],
 'category':['form 1 category','client category','category a k'],
 'entity':['entity type','special entity type'], 'turnover':['turnover crore','client turnover crore','turnover rs in lakh','turnover in lakh','turnover rs in lakhs','turnover in lakhs','turnover rs','turnover in rupees','turnover rs in crore'],
 'borrowing':['borrowing rs in lakh','borrowings rs in lakh','borrowing in lakh','borrowings in lakh','borrowing crore','borrowings crore','borrowing in rupees'],
 'networth':['networth rs in lakh','net worth rs in lakh','networth in lakh','net worth in lakh','networth crore','net worth crore','net worth in rupees'],
 'concentration':['revenue share percent','client revenue percent'], 'tender':['tender','tender assignment'],
 'advisory':['regulatory advisory','frrb advisory'], 'portal':['portal mandatory','portal selected'],
}
SERVICES=['Central Statutory Audit - Bank','Central Statutory Audit - Insurance','Statutory Bank Branch Audit','Statutory Audit','Tax Audit','Internal Audit','Concurrent Audit','Stock Audit','Trust Audit','GST Audit','Certification','Systems Audit','Special Audit','Revenue Audit','RERA Audit','Forensic Audit','VAT Audit','Non-assurance','Unclassified']
PATTERNS=[('Central Statutory Audit - Bank',r'central statutory audit.*bank|bank.*central statutory audit'),('Central Statutory Audit - Insurance',r'central statutory audit.*insurance|insurance.*central statutory audit'),('Statutory Bank Branch Audit',r'bank branch audit|statutory bank branch audit'),('Tax Audit',r'tax audit|44ab|\b3ca\b|\b3cb\b'),('Trust Audit',r'trust audit|\b10bb?\b'),('Internal Audit',r'internal audit'),('Concurrent Audit',r'concurrent audit'),('Stock Audit',r'stock audit'),('GST Audit',r'gst audit'),('Systems Audit',r'systems? audit'),('RERA Audit',r'\brera audit\b|\breal estate regulatory authority audit\b'),('Forensic Audit',r'\bforensic audit\b'),('VAT Audit',r'\bvat audit\b'),('Special Audit',r'special audit'),('Revenue Audit',r'revenue audit'),('Statutory Audit',r'statutory audit|companies act audit'),('Certification',r'certificate|certification'),('Non-assurance',r'tax return|consultancy|representation|due diligence|compilation')]

def norm(s):return re.sub(r'[^a-z0-9]+',' ',str(s if s is not None else '').lower()).strip()
def txt(v):
    v=cell_value(v)
    return '' if v is None else str(v).strip()
def classify(s, patterns=PATTERNS):
    n=norm(s); matches=[name for name,p in patterns if re.search(p,n)]
    if any(x.startswith('Central Statutory') or x=='Statutory Bank Branch Audit' for x in matches):matches=[x for x in matches if x!='Statutory Audit']
    if len(set(matches))==1:return matches[0]
    return 'Unclassified'
def parse_date(v):
    v=cell_value(v)
    if isinstance(v,(date,datetime)):return v.strftime('%Y-%m-%d')
    s=txt(v)
    for fmt in ('%Y-%m-%d','%d-%m-%Y','%d/%m/%Y','%Y/%m/%d','%Y-%m-%d %H:%M:%S'):
        try:return datetime.strptime(s,fmt).date().isoformat()
        except ValueError:pass
    return ''
def fy_of(s):
    if not s:return ''
    d=date.fromisoformat(s); y=d.year-(d.month<4);return f'{y}-{(y+1)%100:02}'
def number(v):
    try:
        d=Decimal(txt(v).replace(',','').replace('%',''));return d if d.is_finite() and d>=0 else None
    except InvalidOperation:return None

def amount_crore(value, heading, *, signed=False):
    """Read explicit units from source header. Canonical comparison unit is crore.
    Legacy manually mapped columns with no unit use crore, as in previous versions.
    """
    try:
        d=Decimal(txt(value).replace(',',''))
    except InvalidOperation:
        return None
    if not d.is_finite() or (not signed and d<0):return None
    h=norm(heading);words=h.split()
    if any(w in words for w in ('lakh','lakhs','lac','lacs')):return d/100
    if any(w in words for w in ('crore','crores','cr')):return d
    if any(w in words for w in ('rupees','rupee','inr','rs')):return d/10_000_000
    return d

def detect(rows):
    best=(-1,0,{},[])
    for i,row in enumerate(rows[:50]):
        m={}; uncertain=[]
        for j,v in enumerate(row):
            n=norm(v)
            if not n:continue
            exact=[k for k,a in ALIASES.items() if n in a]
            if len(exact)==1 and exact[0] not in m:m[exact[0]]=j
            elif exact:uncertain.append(j)
        score=len(m)+10*('udin' in m)
        if score>best[0]:best=(score,i,m,uncertain)
    _,i,m,u=best
    return i,m

def row_one_mapping(rows):
    """Single-reviewer import contract: headings are on physical Excel row 1.
    Never search later rows or mistake financial summaries for UDIN lists.
    Return (mapping, skip reason). An exact UDIN alias is the worksheet gate.
    """
    if not rows or not any(txt(v) for v in rows[0]):
        return {}, 'Row 1 is empty; UDIN headings must be on Excel row 1.'
    headers=rows[0]
    if sum(norm(v) in ALIASES['udin'] for v in headers)!=1:
        return {}, 'Row 1 must contain exactly one recognised UDIN heading; worksheet not imported.'
    _,mapping=detect([headers])
    return mapping, ''

def suggestions(headers):
    result={}
    for j,h in enumerate(headers):
        n=norm(h)
        if not n:continue
        scores=sorted(((max(difflib.SequenceMatcher(None,n,a).ratio() for a in aliases),k) for k,aliases in ALIASES.items()),reverse=True)
        if scores[0][0]>=.72 and scores[0][0]-scores[1][0]>.04:result[j]=scores[0][1]
    return result

def read_file(path, *, saved_values=False):
    p=Path(path)
    if p.is_symlink() or p.stat().st_size>30_000_000:raise ValueError('Link or file over 30 MB; use a smaller local batch.')
    raw=p.read_bytes(); digest=hashlib.sha256(raw).hexdigest(); sheets=[]
    def checked(rows):
        out=[]
        for r in rows:
            if len(out)>=100000 or len(r)>250:raise ValueError('Sheet exceeds safe processing limits; split into smaller files.')
            out.append(list(r))
        return out
    if p.suffix.lower()=='.xlsx':
        import openpyxl
        with zipfile.ZipFile(io.BytesIO(raw)) as z:
            if sum(x.file_size for x in z.infolist())>150_000_000:raise ValueError('Workbook decompressed size exceeds safety limit.')
            if any('vbaproject' in n.lower() for n in z.namelist()):raise ValueError('Macro workbook rejected.')
        w=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=False,keep_links=False)
        cached=None
        try:
            if saved_values:cached=openpyxl.load_workbook(io.BytesIO(raw),read_only=True,data_only=True,keep_links=False)
            for sh in w:
                if sh.sheet_state!='visible':continue
                if (sh.max_column or 0)>250 or (sh.max_row or 0)>100000:raise ValueError('Sheet exceeds safe processing limits.')
                if not saved_values:
                    sheets.append((sh.title,checked(sh.values)));continue
                def safe_rows():
                    for row,values in zip_longest(sh.iter_rows(),cached[sh.title].iter_rows(),fillvalue=()):
                        result=[]
                        for c,v in zip_longest(row,values,fillvalue=None):
                            if getattr(c,'data_type',None)=='f':
                                value=getattr(v,'value',None)
                                if getattr(v,'data_type',None)=='e' or value is None or value=='':
                                    result.append(SavedCell(None,'Formula has no usable saved result'))
                                else:result.append(SavedCell(value,'Formula saved result used; verify freshness'))
                            elif getattr(c,'data_type',None)=='e':result.append(SavedCell(None,'Excel error value; no usable value'))
                            else:result.append(getattr(c,'value',None))
                        yield result
                sheets.append((sh.title,checked(safe_rows())))
        finally:
            w.close()
            if cached is not None:cached.close()
    elif p.suffix.lower()=='.xls':
        import xlrd
        w=xlrd.open_workbook(file_contents=raw,on_demand=True)
        try:
            for sh in w.sheets():
                if sh.visibility:continue
                def vals():
                    for i in range(sh.nrows):
                        yield [SavedCell(None,'Excel error value; no usable value') if saved_values and c.ctype==xlrd.XL_CELL_ERROR else xlrd.xldate_as_datetime(c.value,w.datemode) if c.ctype==xlrd.XL_CELL_DATE else c.value for c in sh.row(i)]
                sheets.append((sh.name,checked(vals())))
        finally:w.release_resources()
    elif p.suffix.lower()=='.csv':
        try:s=raw.decode('utf-8-sig')
        except UnicodeDecodeError:s=raw.decode('cp1252')
        try:dialect=csv.Sniffer().sniff(s[:8192],delimiters=',;\t')
        except csv.Error:dialect=csv.excel
        sheets=[('CSV',checked(csv.reader(io.StringIO(s),dialect)))]
    else:raise ValueError('Use XLS, XLSX or CSV.')
    return digest, sheets
