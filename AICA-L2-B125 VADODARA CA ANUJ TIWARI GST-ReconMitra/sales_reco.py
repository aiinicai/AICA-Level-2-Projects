"""Sales reconciliation: GSTR-1 vs GSTR-3B (annual), then month-wise GSTR-3B vs Tally registers."""
import hashlib
import os, re, difflib, datetime as dt
import pdfplumber, openpyxl
from openpyxl import Workbook
from fill_values import fill
from openpyxl.styles import Font, PatternFill, Border, Side, Alignment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.datavalidation import DataValidation
from openpyxl.utils import get_column_letter as CL

M=['Apr','May','Jun','Jul','Aug','Sep','Oct','Nov','Dec','Jan','Feb','Mar']
RATES=[0,0.1,0.25,1,1.5,3,5,6,7.5,12,18,28,40]
CATS=['Taxable','Export with payment','Export without payment','SEZ with payment','SEZ without payment','Deemed export','Reverse charge supply (buyer pays)','Exempt','Nil rated','Non-GST','Ignore (not turnover)','Purchase / expense (not sales)','Sale of capital asset','Tax: CGST','Tax: SGST','Tax: IGST','Round off']
OTHER='Purchase / expense (not sales)'
TURN=('Sale of capital asset','Taxable','Export with payment','Export without payment','SEZ with payment','SEZ without payment','Deemed export','Reverse charge supply (buyer pays)','Exempt','Nil rated','Non-GST')
NOTAX=(OTHER,'Export without payment','SEZ without payment','Reverse charge supply (buyer pays)','Exempt','Nil rated','Non-GST','Ignore (not turnover)')
num=lambda s: float(str(s).replace(',','')) if s not in (None,'') else 0.0

PDF={}   # text of each PDF already read, by its contents
def pdf_text(p):
    with open(p,'rb') as h: k=hashlib.sha256(h.read()).digest()
    if k not in PDF: PDF[k]=_pdf_text(p)
    return PDF[k]
def _pdf_text(p):
    with pdfplumber.open(p) as d:  # large watermark letters are filtered out
        return '\n'.join(pg.filter(lambda o:o.get('object_type')!='char' or o['size']<50).extract_text() for pg in d.pages)
AMT=r'(-?[\d,]+\.\d\d)'
def five(text,after):
    m=re.search(after+r'.*?'+r'\s+'.join([AMT]*5),text,re.S)
    if not m: raise ValueError('This PDF is not the annual summary this box expects.')
    return [num(x) for x in m.groups()]

def read_gstr1(p):
    t=pdf_text(p)
    liab=five(t,r'Total Liability \(Outward supplies other than Reverse charge\)')
    b2b=re.search(r'4A - Taxable.*?Total \(GSTR-1\+GSTR-1A\)\s+(\d+)',t,re.S)
    hsn=five(t,r'12 - HSN-wise summary.*?Total \(GSTR-1\+GSTR-1A\)')
    t8=re.search(r'8 - Nil rated, exempted.*?Total \(GSTR-1\+GSTR-1A\)\s+'+AMT,t,re.S)
    return dict(gstin=re.search(r'GSTIN\s+(\w{15})',t).group(1), name=re.search(r'registered person\s+(.+)',t).group(1).strip(),
        fy=re.search(r'Financial [Yy]ear\s+(\d{4}-\d{2})',t).group(1),taxable=liab[0],igst=liab[1],cgst=liab[2],sgst=liab[3],nil=num(t8.group(1)),b2b_count=int(b2b.group(1)),hsn=hsn,tables=read_gstr1_tables(t))

def read_gstr1_tables(t):
    """Annual GSTR-1, section by section -> {key: [taxable, IGST, CGST, SGST]}; None if the sections are not there"""
    heads=[('b2b',r'4A - Taxable'),('rcm',r'4B - Taxable'),('b2cl',r'5 ?- Taxable outward inter-state'),('exp',r'6A . Exports'),('sez',r'6B - Supplies'),('de',r'6C - Deemed'),
        ('b2cs',r'7 ?- Taxable supplies'),('nil',r'8 - Nil rated'),('amd',r'9A - Amendment'),('cdnr',r'9B - Credit/Debit Notes \(Registered\)'),('cdnur',r'9B - Credit/Debit Notes \(Unregistered\)'),('rest',r'9C - Amended')]
    at=[(m.start(),k) for k,h in heads for m in [re.search(h,t)] if m]; at.sort(); at.append((len(t),None))
    sec={k:t[a:b] for (a,k),(b,_) in zip(at,at[1:])}
    if not {'b2b','exp','sez','b2cs','cdnr'}<=set(sec): return None
    V=r'((?:-?[\d,]+\.\d\d[ \t]*){1,5})'
    def vals(text):   # five figures: value, IGST, CGST, SGST, cess. Three: value, IGST, cess. One: value
        x=[num(v) for v in text.split()]
        return x[:4] if len(x)==5 else [x[0],x[1],0.0,0.0] if len(x)==3 else [x[0],0.0,0.0,0.0]
    def find(k,label):
        m=re.search(label+r'\s+(?:\d+\s+(?:Invoice|Note|Net Value)\s+)?'+V,sec.get(k,''),re.S)
        return vals(m.group(1)) if m else [0.0]*4
    total=r'Total \(GSTR-1\+GSTR-1A\)'
    out={k:find(k,total) for k in ('b2b','rcm','b2cl','de','b2cs')}
    def part(k,word):   # the combined GSTR-1 and 1A lines come last in the section
        s=sec.get(k,''); s=s[re.search(total,s).start():] if re.search(total,s) else ''
        m=re.search(r'- '+word+r'\s+\d+\s+Invoice\s+'+V,s)
        return vals(m.group(1)) if m else [0.0]*4
    out.update(expwp=part('exp','EXPWP'),expwop=part('exp','EXPWOP'),sezwp=part('sez','SEZWP'),sezwop=part('sez','SEZWOP'))
    n=sec.get('nil',''); n=n[re.search(total,n).start():] if re.search(total,n) else ''
    for k,word in (('nilr','Nil'),('exempt','Exempted'),('nongst','Non-GST')):
        m=re.search(r'- '+word+r'\s+'+V,n); out[k]=vals(m.group(1)) if m else [0.0]*4
    notes=sec['cdnr']; j=notes.find('Total Net off'); notes=notes[j:] if j>=0 else notes
    lines=[vals(m) for m in re.findall(r'Net Total \(Debit notes . Credit notes\)\s+\d+\s+Note\s+'+V,notes)][:4]   # B2B, reverse charge, SEZ, deemed export
    lines+=[[0.0]*4]*(4-len(lines))
    out['cdnr']=[round(lines[0][i]+lines[2][i]+lines[3][i],2) for i in range(4)]; out['cdnr_rcm']=lines[1]
    out['cdnur']=find('cdnur',r'Total - Net off debit/credit notes \(Debit notes - Credit notes\)') if 'cdnur' in sec else [0.0]*4
    amd=[vals(m) for m in re.findall(r'Total Net differential amount \(Amended - Original\)\s+'+V,t)]
    out['amd']=[round(sum(x[i] for x in amd),2) for i in range(4)]
    return out

# level 2 rows: GSTR-9 name, sections of GSTR-1, the books break-up rows that correspond
LEVEL2=[('B2C supplies, net of their notes (4A)',('b2cl','b2cs','cdnur'),('4A',)),('B2B supplies (4B)',('b2b',),('4B',)),
    ('Exports with payment of tax (4C)',('expwp',),('4C',)),('SEZ supplies with payment of tax (4D)',('sezwp',),('4D',)),('Deemed exports (4E)',('de',),('4E',)),
    ('Credit and debit notes: registered, SEZ, deemed (4I, 4J, 5H, 5I)',('cdnr','cdnr_rcm'),('4I','4J','5H','5I')),
    ('Exports without payment of tax (5A)',('expwop',),('5A',)),('SEZ supplies without payment of tax (5B)',('sezwop',),('5B',)),('Reverse charge, buyer pays (5C)',('rcm',),('5C',)),
    ('Exempted (5D)',('exempt',),('5D',)),('Nil rated (5E)',('nilr',),('5E',)),('Non-GST supply (5F)',('nongst',),('5F',)),
    ('Amendments, net (GSTR-1 tables 9A and 9C)',('amd',),())]

NOT_IN_LIABILITY=('Reverse charge','Exempted','Nil rated','Non-GST')   # not part of the GSTR-1 total liability

def level2_figures(g1):
    """-> [(label, GSTR-1 figures, books rows)] plus anything in the GSTR-1 total that the rows do not explain"""
    t=g1['tables']
    if not t: return None
    rows=[(label,[round(sum(t[k][i] for k in keys),2) for i in range(4)],codes) for label,keys,codes in LEVEL2]
    rest=[round(g1[k]-sum(x[i] for label,x,_ in rows if not label.startswith(NOT_IN_LIABILITY)),2) for i,k in enumerate(('taxable','igst','cgst','sgst'))]
    if max(map(abs,rest))>1: rows.append(('Other GSTR-1 entries (advances and the like)',rest,()))
    return rows

def unallocated(c,last):
    return f'=SUM(Adjustments!${c}$2:${c}${last})-SUMIFS(Adjustments!${c}$2:${c}${last},Adjustments!$J$2:$J${last},"4A")-SUMIFS(Adjustments!${c}$2:${c}${last},Adjustments!$J$2:$J${last},"4B")'

def level2_sheet(wb,rows,turnover_rows,adj_rows,pending):
    """Annual GSTR-1 against the books break-up. The books side points at the Turnover sheet."""
    ws=wb.create_sheet('Level2_GSTR1_vs_Books',wb.sheetnames.index('3B_vs_Books')+2)
    note(ws,1,'Turnover level 2: annual GSTR-1 against books',12,True)
    put(ws,2,['Particulars']+[f'{s} {h}' for s in ('GSTR-1','Books','GSTR-1 less books') for h in ('Taxable','IGST','CGST','SGST')]+['Status'],'h')
    index={row[0]:k for k,row in enumerate(G9) if row[0]}; r=3
    def row(label,g1_,books):
        put(ws,r,[label]+g1_+books+[f'=ROUND({x}{r}-{y}{r},2)' for x,y in zip('BCDE','FGHI')]
            +['On hold' if pending else f'=IF(MAX(ABS(MIN(J{r}:M{r})),ABS(MAX(J{r}:M{r})))<=1,"Matched","Differs")'])
    for label,g1_,codes in rows:
        books=['='+'+'.join(f'Turnover!N{turnover_rows[h][0]+index[c]}' for c in codes) if codes else 0 for h in ('Taxable','IGST','CGST','SGST')]
        row(label,g1_,books); r+=1
    row('Reconciling items not in 4A or 4B (Adjustments)',[0,0,0,0],[unallocated(c,adj_rows) for c in 'FGHI']); r+=1
    put(ws,r,['Total']+[f'=SUM({CL(c)}3:{CL(c)}{r-1})' for c in range(2,14)]+[''],'t')
    ws.conditional_formatting.add(f'N3:N{r}',FormulaRule(formula=['$N3="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
    widths(ws,[62]+[15]*12+[12]); ws.freeze_panes='B3'
    return 3,r-1

def read_3b(p):
    t=pdf_text(p); a=five(t,r'\(a\) Outward taxable'); b=five(t,r'\(b\) Outward taxable'); c=five(t,r'\(c\) Other outward'); e=five(t,r'\(e\) Non-GST')
    d=five(t,r'\(d\) Inward supplies')
    def itc(label):
        m=re.search(label+r'[^\n]*?\s'+r'\s+'.join([r'(-?[\d,]+\.\d\d)']*3),t[t.find('4. Eligible'):],re.S)
        return [num(x) for x in m.groups()] if m else [0.0]*3
    other={k:itc(v) for k,v in (('4A(1)',r'\(1\) Import of goods'),('4A(2)',r'\(2\) Import of services'),('4A(3)',r'\(3\) Inward supplies liable'),('4A(4)',r'\(4\) Inward supplies from ISD'),('4A(5)',r'\(5\) All other ITC'),('4B(1)',r'\(1\) As per rules'),('4B(2)',r'\(2\) Others'))}
    return dict(cats={'1.':a[:4],'2.':b[:4],'3.':c[:4],'5.':e[:4]},rcm=d[:4],itc=other,gstin=re.search(r'GSTIN\s+(\w{15})',t).group(1),fy=re.search(r'Financial [Yy]ear\s+(\d{4}-\d{2})',t).group(1),taxable=a[0]+b[0],igst=a[1]+b[1],cgst=a[2]+b[2],sgst=a[3]+b[3],nil=c[0]+e[0])

def read_monthwise(p):
    ws=openpyxl.load_workbook(p,data_only=True).worksheets[0]
    rows=[list(r) for r in ws.iter_rows(values_only=True)]
    gstin=next(r[1] for r in rows if r and str(r[0]).startswith('GSTIN'))
    s=next(i for i,r in enumerate(rows) if r and str(r[0]).strip()=='Total Of Outward Supplies')
    blk={str(r[0])[:2]:r[1:13] for r in rows[s+1:s+6]}
    return gstin,{M[i]:[num(blk[k][i]) for k in ('a)','b)','c)','d)')] for i in range(12)}

# GSTR-3B table 3.1 rows, and the book categories that belong to each
CAT31=[('3.1(a) Taxable (other than zero rated, nil, exempt)','1.',('Taxable','Sale of capital asset','Deemed export')),
    ('3.1(b) Zero rated: exports and SEZ','2.',('Export with payment','Export without payment','SEZ with payment','SEZ without payment')),
    ('3.1(c) Nil rated and exempted','3.',('Exempt','Nil rated')),
    ('3.1(e) Non-GST','5.',('Non-GST',)),
    ('Outward supplies on reverse charge (buyer pays)',None,('Reverse charge supply (buyer pays)',))]

def read_monthwise_cats(p):
    """Month-wise 3B, table 3.1 -> {row number: [[taxable, IGST, CGST, SGST] for each month]}"""
    R=[list(r) for r in openpyxl.load_workbook(p,data_only=True).worksheets[0].iter_rows(values_only=True)]
    out={}; key=None; on=False
    for r in R:
        a=str(r[0] or '').replace('\xa0',' ').strip()
        if re.match(r'3\.1(?!\.)',a): on=True; continue
        if a.startswith('3.1.1') or a.startswith('3.2'): on=False
        if not on: continue
        m=re.match(r'([1-5]\.)\s',a)
        if m: key=m.group(1); continue
        k={'a)':0,'b)':1,'c)':2,'d)':3}.get(a[:2])
        if key and k is not None and key!='4.':
            rows=out.setdefault(key,[[0.0]*4 for _ in M])
            for i,x in enumerate((r[1:13]+[None]*12)[:12]): rows[i][k]=num(x)
    if not {'1.','2.','3.','5.'}<=set(out): raise ValueError('Month-wise 3B: the rows of table 3.1 were not found. Send this file so that the reader can be adjusted.')
    return out

def category_figures(p,lines,jrows):
    """-> [(label, book categories, 3B month x head, books month x head)]. Sales taken from the journal are taxable, 3.1(a)."""
    three=read_monthwise_cats(p); out=[]
    for label,row,cats in CAT31:
        b3=three.get(row) or [[0.0]*4 for _ in M]
        bk=[[round(sum(l[8+i] for l in lines if l[0]==m and suggest(l[6]) in cats)+(sum(x[5+i] for x in jrows if x[0]==m) if row=='1.' else 0),2) for i in range(4)] for m in M]
        if row or any(x for r in bk for x in r): out.append((label,cats,b3,bk))
    return out

def category_sheet(wb,figures,books_range,adj_rows,pending,annual):
    """GSTR-3B against books for each 3.1 row, for the year and by month. The books side is a live formula."""
    ws=wb.create_sheet('Category_3B_vs_Books',wb.sheetnames.index('3B_vs_Books')+1)
    head=['Category','Month']+[f'{s} {h}' for s in ('3B','Books','3B less books') for h in ('Taxable','IGST','CGST','SGST')]+['Status']
    def books(cats,label,col,adj,month):
        when=f',{books_range("A")},$B{{r}}' if month else ''
        parts=[f'SUMIFS({books_range(col)},{books_range("M")},"{c}"{when})' for c in cats]
        if label.startswith('3.1(a)'): parts.append(f'SUMIFS(Adjustments!${adj}$2:${adj}${adj_rows},Adjustments!$A$2:$A${adj_rows},$B{{r}})' if month else f'SUM(Adjustments!${adj}$2:${adj}${adj_rows})')
        return '='+'+'.join(parts)
    def row(r,label,cats,month,b3):
        put(ws,r,[label,month or 'Year']+b3+[books(cats,label,c,a,month).replace('{r}',str(r)) for c,a in zip('IJKL','FGHI')]
            +[f'=ROUND({x}{r}-{y}{r},2)' for x,y in zip('CDEF','GHIJ')]
            +['On hold' if pending else f'=IF(MAX(ABS(MIN(K{r}:N{r})),ABS(MAX(K{r}:N{r})))<=1,"Matched","Differs")'])
    note(ws,1,'Sales by category: GSTR-3B table 3.1 against books, for the year',12,True); put(ws,2,head,'h'); r=3
    for label,cats,b3,bk in figures:
        row(r,label,cats,None,annual.get(next(k for l,k,_ in CAT31 if l==label),[0.0]*4)); r+=1
    put(ws,r,['Total','Year']+[f'=SUM({CL(c)}3:{CL(c)}{r-1})' for c in range(3,15)]+[''],'t'); r+=3
    note(ws,r-1,'By month',12,True); put(ws,r,head,'h'); first=r+1; r+=1
    for label,cats,b3,bk in figures:
        for i,m in enumerate(M): row(r,label,cats,m,[round(v,2) for v in b3[i]]); r+=1
    ws.conditional_formatting.add(f'O3:O{r}',FormulaRule(formula=['$O3="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
    note(ws,r+1,'3.1(b) covers exports and SEZ supplies, with or without tax. Sales taken from the journal and rows in Adjustments are counted in 3.1(a).')
    widths(ws,[50,8]+[15]*12+[12])

def read_payment(p):
    """Table 6.1 of the month-wise 3B -> {head: tax paid through IGST, CGST, SGST credit and in cash}"""
    R=[list(r) for r in openpyxl.load_workbook(p,data_only=True).worksheets[0].iter_rows(values_only=True)]
    out={h:[0.0]*4 for h in ('IGST','CGST','SGST')}; head=None; on=False
    for r in R:
        a=str(r[0] or '').replace('\xa0',' ').strip()
        if a.startswith('6.1'): on=True; continue
        if a.startswith('6.2'): break
        if not on: continue
        m=re.match(r'[1-4]\.?\s*(Integrated|Central|State|Cess)',a)
        if m: head={'Integrated':'IGST','Central':'CGST','State':'SGST'}.get(m.group(1)); continue
        if a.startswith('5'): head=None
        k={'a)':0,'b)':1,'c)':2,'f)':3}.get(a[:2])
        if head and k is not None: out[head][k]=round(sum(num(x) for x in r[1:13]),2)
    return out

def read_journal(p):
    """Detailed Journal Register -> vouchers with their ledger lines"""
    R=[list(r) for r in openpyxl.load_workbook(p,data_only=True).worksheets[0].iter_rows(values_only=True)]
    h=next((i for i,r in enumerate(R) if r and r[0]=='Date' and 'Debit' in r and 'Credit' in r),None)
    if h is None: raise ValueError('This is not a Journal Register with Debit and Credit columns. Export it in Detailed view.')
    d,c=R[h].index('Debit'),R[h].index('Credit'); vt=R[h].index('Vch Type') if 'Vch Type' in R[h] else None; vn=R[h].index('Vch No.') if 'Vch No.' in R[h] else None
    gc=R[h].index('GSTIN/UIN') if 'GSTIN/UIN' in R[h] else None
    out=[]; cur=None
    for r in R[h+1:]:
        if isinstance(r[0],dt.datetime): cur=dict(date=r[0],no=str(r[vn]) if vn is not None else '',type=str(r[vt] or '') if vt is not None else '',lines=[],gstin={}); out.append(cur)
        elif r[0] not in (None,''): cur=None; continue
        name=str(r[1] or '').strip()
        if cur and name and (r[d] not in (None,'') or r[c] not in (None,'')):
            cur['lines'].append((name,num(r[d]),num(r[c])))
            if gc is not None and r[gc]: cur['gstin'][name]=str(r[gc]).strip()
    return out

ASSET=re.compile(r'sale of|vehicle|machin|computer|furniture|equipment|plant|car\b|asset|profit on|loss on',re.I)
def journal_sales(vouchers,cat,itc,known,skipped=None):
    """Vouchers that record a sale: output tax is credited, or a sales / asset-sale ledger is used"""
    found=[]
    for v in vouchers:
        names=[n for n,_,_ in v['lines']]
        if any(re.search(r'rcm|reverse',n,re.I) for n in names): continue
        out_tax=sum(c-d for n,d,c in v['lines'] if tax_side(n,itc,())=='out' or (taxhead(n) in ('IGST','CGST','SGST') and tax_side(n,itc,())!='in' and c>0))
        if any(tax_side(n,itc,())=='in' for n in names): continue
        # an asset ledger alone is not a sale (purchase, depreciation, transfer): it needs output tax
        sale=[n for n in names if n in known and cat(n) in TURN and cat(n)!='Sale of capital asset' and not taxhead(n)]
        asset=[n for n in names if n in known and cat(n)=='Sale of capital asset']
        if out_tax>0.5 or sale: found.append(v)
        elif asset and skipped is not None: skipped.append((v,asset[0]))
    return found

def read_gstr1_monthwise(p):
    """Month-wise GSTR-1 summary: supplies (notes are already signed in the file), plus warnings"""
    wb=openpyxl.load_workbook(p,data_only=True); main=wb.worksheets[0]
    rows=[list(r) for r in main.iter_rows(values_only=True)]
    info={str(r[0]).strip(' :'):r[2] for r in rows[:6] if r and r[0] and len(r)>2 and r[2]}
    hdr=next((r for r in rows if r and r[0]=='Type of Supplies'),None)
    if not hdr or 'GSTIN' not in info: raise ValueError('This is not the month-wise GSTR-1 summary format')
    col={str(v).strip():j for j,v in enumerate(hdr) if v}
    data={m:[0.0]*4 for m in M}; sec=0; advance=False
    for r in rows:
        label=str(r[0] or '').strip()
        if label=='Yearly Summary': break
        h=re.match(r'(\d)\.',label)
        if h: sec=int(h.group(1)); continue
        bare=re.sub(r'^(?:[ivx]+|[a-z])\)\s*','',label)
        if sec in (8,9):
            advance=advance or any(num(r[col[m]]) for m in M); continue
        if sec==4: k=0 if re.match(r'(?:Inter|Intra) State',bare) else None
        elif bare.startswith('Taxable Value'): k=0
        else: k={'IGST':1,'CGST':2,'SGST/UTGST':3}.get(bare)
        if k is not None and sec:
            for m in M: data[m][k]+=num(r[col[m]])
    amended=any(isinstance(r[col[m]],(int,float)) and r[col[m]] for ws in wb.worksheets[1:] for r in ws.iter_rows(values_only=True) if r and r[0] and len(r)>max(col.values())-1 for m in M if str(r[0])!='Type of Supplies')
    return dict(gstin=str(info['GSTIN']),fy=str(info.get('Financial Year','')),data=data,advance=advance,amended=amended)

def read_register(p):
    rows=[list(r) for r in openpyxl.load_workbook(p,data_only=True).worksheets[0].iter_rows(values_only=True)]
    h=next((i for i,r in enumerate(rows) if r and r[0]=='Date' and 'Particulars' in r),None)
    if h is None: raise ValueError('No "Date / Particulars" heading found. This does not look like a Tally register.')
    head=[str(x or '').strip() for x in rows[h]]; company=str(rows[0][0])
    if 'Debit' in head or 'Credit' in head or 'Gross Total' not in head:
        raise ValueError('This is not a columnar register (it has Debit / Credit columns or no Gross Total). A Journal Register goes only in the "Journal register" box. For any other register, export it again from Tally in Columnar view.')
    kind=next(str(r[0]) for r in rows[:h] if r[0] and 'Register' in str(r[0]))
    skip={'Date','Particulars','Voucher Type','Voucher No.','GSTIN/UIN','Narration','Value','Gross Total','Addl. Cost',''}
    out=[]; grand=None
    for r in rows[h+1:]:
        led={head[j]:num(r[j]) for j in range(len(head)) if head[j] not in skip and r[j] not in (None,'')}
        if str(r[1]).strip()=='Grand Total': grand=num(r[head.index('Gross Total')]); continue
        if not isinstance(r[0],dt.datetime): continue
        g=lambda n: r[head.index(n)] if n in head else None
        out.append(dict(date=r[0],party=g('Particulars'),no=str(g('Voucher No.')),gstin=(g('GSTIN/UIN') or '').strip(),gross=num(g('Gross Total')),led=led))
    purchase=any(re.search(r'input|purchase',x,re.I) for x in head)
    if grand is not None and abs(sum(x['gross'] for x in out)-grand)>1: raise ValueError(f'{kind}: rows do not add up to Grand Total')
    return dict(company=company,kind=kind,rows=out,purchase=purchase,has_gstin='GSTIN/UIN' in head,grand=grand,file=p)

def taxhead(n):
    if n in OVERRIDE: return {'Tax: CGST':'CGST','Tax: SGST':'SGST','Tax: IGST':'IGST','Round off':'round'}.get(OVERRIDE[n])
    if re.search(r'round',n,re.I): return 'round'
    for k in ('IGST','CGST','SGST','UTGST'):
        # a tax ledger says output / input, or is nothing but the tax name and rate, e.g. "CGST 9%"
        bare=not re.sub(r'IGST|CGST|SGST|UTGST|GST|TAX|PAYABLE|A/C|[\d.@%()\s_-]','',n,flags=re.I)
        if re.search(k,n,re.I) and (bare or (re.search(r'output|input|\bitc\b',n,re.I) and not re.search(r'sale|purchase|freight|charg',n,re.I))):
            return 'SGST' if k=='UTGST' else k
# turnover break-up in the order of GSTR-9 Tables 4 and 5: (table, label), ('', label, tables added) for a sub-total
G9=[('4A','Supplies to unregistered persons (B2C), net of their notes'),('4B','Supplies to registered persons (B2B)'),('4C','Exports with payment of tax'),
    ('4D','SEZ supplies with payment of tax'),('4E','Deemed exports'),('4I','Less: credit notes on 4B to 4E'),('4J','Add: debit notes on 4B to 4E'),
    ('','Table 4: tax payable',('4A','4B','4C','4D','4E','4I','4J')),
    ('5A','Exports without payment of tax'),('5B','SEZ supplies without payment of tax'),('5C','Supplies where the recipient pays tax on reverse charge'),
    ('5D','Exempted'),('5E','Nil rated'),('5F','Non-GST supply'),('5H','Less: credit notes on 5A to 5F'),('5I','Add: debit notes on 5A to 5F'),
    ('','Table 5: tax not payable',('5A','5B','5C','5D','5E','5F','5H','5I'))]
WITH_TAX={'Export with payment':'4C','SEZ with payment':'4D','Deemed export':'4E'}
NO_TAX={'Export without payment':'5A','SEZ without payment':'5B','Reverse charge supply (buyer pays)':'5C','Exempt':'5D','Nil rated':'5E','Non-GST':'5F'}
def g9_table(cat,doc,gstin):
    if cat in NO_TAX: return {'Credit note':'5H','Debit note':'5I'}.get(doc,NO_TAX[cat])
    if cat not in ('Taxable','Sale of capital asset') and cat not in WITH_TAX: return ''
    if cat not in WITH_TAX and not gstin: return '4A'
    return {'Credit note':'4I','Debit note':'4J'}.get(doc,WITH_TAX.get(cat,'4B'))
def g9_formula(i):
    """g9_table as a live formula on Books_Sales: C document, F GSTIN, M category"""
    note_=lambda cr,dr,inv:f'IF(C{i}="Credit note","{cr}",IF(C{i}="Debit note","{dr}",{inv}))'
    out='""'
    for k,v in NO_TAX.items(): out=f'IF(M{i}="{k}",{note_("5H","5I",chr(34)+v+chr(34))},{out})'
    for k,v in WITH_TAX.items(): out=f'IF(M{i}="{k}",{note_("4I","4J",chr(34)+v+chr(34))},{out})'
    b2b=note_('4I','4J','"4B"')
    return f'=IF(OR(M{i}="Taxable",M{i}="Sale of capital asset"),IF(F{i}="","4A",{b2b}),{out})'

OVERRIDE={}
def suggest(n):
    if n in OVERRIDE: return OVERRIDE[n]
    u=n.lower()
    if 'deemed export' in u: return 'Deemed export'
    if re.search(r'\bsez\b',u): return 'SEZ without payment'
    if 'export' in u or 'lut' in u: return 'Export without payment' if ('lut' in u or 'without' in u) else 'Export with payment'
    if 'nil' in u or re.search(r'\b0 ?%',u): return 'Nil rated'
    if 'exempt' in u: return 'Exempt'
    if 'purchase' in u: return OTHER
    return 'Taxable'

def split(v):
    """-> ledger lines (name, amount), tax dict, rate or None, difference against Gross Total"""
    tax={'IGST':0.0,'CGST':0.0,'SGST':0.0}; lines=[]; other=0.0
    for n,a in v['led'].items():
        h=taxhead(n)
        if h=='round': other+=a
        elif h: tax[h]+=a
        else: lines.append((n,a))
    base=sum(a for n,a in lines if suggest(n) in ('Taxable','Sale of capital asset','Export with payment','SEZ with payment','Deemed export')); t=sum(tax.values()); rate=None
    if base:
        r=t/base*100; near=min(RATES,key=lambda x:abs(x-r))
        if abs(base*near/100-t)<=1: rate=near
    elif abs(t)<0.01: rate=0
    gap=round(v['gross']-sum(a for _,a in lines)-t-other,2)
    return lines,tax,rate,gap,base

def tax_side(n,itc,sales_tax=()):
    """'in' or 'out' for a tax ledger, None for any other ledger or when the direction is not known"""
    if not (taxhead(n) not in (None,'round') or itc.get(n) in ('Input tax','Pending ITC')): return None
    if itc.get(n) in ('Input tax','Pending ITC') or re.search(r'input|\bitc\b',n,re.I): return 'in'
    if re.search(r'output',n,re.I) or str(OVERRIDE.get(n,'')).startswith('Tax:') or n in sales_tax: return 'out'

def ledger_as_party(v,itc,known):
    """The name under Particulars when it is itself a tax ledger or a mapped ledger, not a party"""
    p=str(v.get('party') or '').strip()
    return p if p and (taxhead(p) or itc.get(p) in ('Input tax','Pending ITC') or p in known) else None

def classify(v,cat,itc,sales_tax=(),known=()):
    """A debit / credit note -> ('sales' | 'purchase' | 'unclear', reason). Tax ledgers decide first, then the ledger mapping."""
    top=ledger_as_party(v,itc,known); names=([top] if top else [])+list(v['led'])
    side={n:tax_side(n,itc,sales_tax) for n in names}
    inp=[n for n in side if side[n]=='in']; out=[n for n in side if side[n]=='out']
    if inp and out: return 'unclear','Has both input and output tax ledgers: '+', '.join(inp+out)
    if inp: return 'purchase','Input tax ledger: '+inp[0]
    if out: return 'sales','Output tax ledger: '+out[0]
    s=[n for n in names if not taxhead(n) and cat(n) in TURN]; p=[n for n in names if not taxhead(n) and cat(n)==OTHER]
    if s and not p: return 'sales','Sales ledger: '+s[0]
    if p and not s: return 'purchase','Purchase / expense ledger: '+p[0]
    if s: return 'unclear','Has both a sales ledger and a purchase ledger: '+s[0]+', '+p[0]
    return 'unclear','No tax ledger and no mapped sales or purchase ledger'

def note_table(ws,rows):
    put(ws,1,['Register','Date','Number','Party','Ledgers in the entry','Treated as','Decided by'],'h')
    for i,x in enumerate(rows,2):
        put(ws,i,list(x))
        for c in (4,5,7): ws.cell(i,c).alignment=Alignment(wrap_text=True,vertical='top')
    widths(ws,[20,12,14,36,48,18,52])

def norm(s):
    u=re.sub(r'\bPVT\b','PRIVATE',re.sub(r'\bLTD\b','LIMITED',re.sub(r'M/S\.?','',str(s).upper())))
    return re.sub(r'[^A-Z]','',u)
def same_company(a,b): return difflib.SequenceMatcher(None,norm(a),norm(b)).ratio()>0.85

# ---------- workbook ----------
NF='#,##0.00;-#,##0.00;"-"'; NAVY=PatternFill('solid',fgColor='1F3864'); SOFT=PatternFill('solid',fgColor='D9E1F2'); EDIT=PatternFill('solid',fgColor='FFF2CC')
bd=Border(*[Side(style='thin',color='BFBFBF')]*4)
def put(ws,r,vals,kind=''):
    for c,v in enumerate(vals,1):
        x=ws.cell(r,c,v); x.border=bd; x.font=Font(name='Arial',size=10,bold=kind in ('h','t'),color='FFFFFF' if kind=='h' else '0000FF' if kind=='i' else '000000')
        if kind=='h': x.fill=NAVY; x.alignment=Alignment(wrap_text=True,vertical='center')
        if kind=='t': x.fill=SOFT
        if isinstance(v,dt.date): x.number_format='dd-mmm-yy'
        elif kind!='h': x.number_format=NF
def note(ws,r,t,size=10,bold=False): ws.cell(r,1,t).font=Font(name='Arial',size=size,bold=bold,italic=not bold)
def widths(ws,w):
    for i,x in enumerate(w,1): ws.column_dimensions[CL(i)].width=x
    ws.page_setup.orientation='landscape'; ws.sheet_properties.pageSetUpPr.fitToPage=True; ws.page_setup.fitToHeight=0

def build(gstr1,gstr3b,monthwise,registers,out,no_credit_notes=False,no_debit_notes=False,confirmed=False,gstr1_monthwise=None,corrections=None,itc_roles=None,journal=None,json_files=()):
    g1=read_gstr1(gstr1); b3=read_3b(gstr3b); mg,mw=read_monthwise(monthwise)
    if len({g1['gstin'],b3['gstin'],mg})!=1: raise ValueError('GSTIN differs between the portal files')
    if g1['fy']!=b3['fy']: raise ValueError(f"GSTR-1 is for {g1['fy']} but GSTR-3B is for {b3['fy']}")
    gm=read_gstr1_monthwise(gstr1_monthwise) if gstr1_monthwise else None
    if gm and (gm['gstin']!=g1['gstin'] or gm['fy'][:4]!=g1['fy'][:4]): raise ValueError('Month-wise GSTR-1 is for a different GSTIN or year')
    y=int(g1['fy'][:4]); start,end=dt.datetime(y,4,1),dt.datetime(y+1,3,31,23,59)
    review=[]; used=[]; checked=[]; uploaded=set(); itc=itc_roles or {}
    regs=[(p,read_register(p)) for p in registers]
    sales_tax={n for _,r_ in regs if 'Note' not in r_['kind'] and not r_['purchase'] for v in r_['rows'] for n in v['led'] if taxhead(n)}
    for p,reg in regs:
        nm=os.path.basename(p)
        if not same_company(reg['company'],g1['name']): review.append(('File left out',nm,f"Belongs to {reg['company']}, not to {g1['name']}")); continue
        if 'Note' in reg['kind']:
            uploaded.add(reg['kind']); keep=[]
            for v in reg['rows']:
                side,why=classify(v,suggest,itc,sales_tax,OVERRIDE); top=ledger_as_party(v,itc,OVERRIDE)
                if top: why+=f'. "{top}" is under Particulars'
                checked.append((reg['kind'],v['date'],v['no'],v['party'],', '.join(v['led']),{'sales':'Sales','purchase':'Purchase / input','unclear':'Not classified'}[side],why))
                if top and side!='purchase':
                    review.append(('Note needs manual check',v['no'],f'"{top}" is a ledger but appears under Particulars, so the amounts cannot be read reliably. Left out of sales: enter it under Adjustments if it belongs to sales.'))
                    continue
                if side=='sales':
                    keep.append(v)
                    continue
                if side=='unclear': review.append(('Note not classified',v['no'],f"{v['party']}: {why}. Left out of sales. Check the ledger mapping or the voucher."))
            if not keep: continue
            reg['rows']=keep
        elif reg['purchase']: review.append(('File left out',nm,'Purchase-side ledgers: this is not a sales register')); continue
        if any(not start<=v['date']<=end for v in reg['rows']): raise ValueError(f"{nm}: has entries outside FY {g1['fy']}")
        used.append(reg)
    parties={v['party']:v['gstin'] for reg in used for v in reg['rows'] if v['gstin']}
    for reg in used:
        if 'Note' in reg['kind']:
            for v in reg['rows']: v['gstin']=v['gstin'] or parties.get(v['party'],'')
            if not reg['has_gstin']: review.append(('GSTIN column missing',reg['kind'],'GSTIN taken from the sales register by party name. Other parties are treated as B2C. Export with the GSTIN/UIN column.'))
    if not used: raise ValueError('No usable sales register for this client. '+'; '.join(f'{a}: {c}' for _,a,c in review))
    kinds={r['kind'] for r in used}
    for k,none,word in (('Credit Note Register',no_credit_notes,'credit'),('Debit Note Register',no_debit_notes,'debit')):
        if none and k in kinds: raise ValueError(f'"No {word} notes" is ticked but a sales {word} note register was also selected')
        if none: review.append(('Declared by user',k,f'No sales {word} notes in this period. No file uploaded.'))
        elif k not in kinds and k not in uploaded: review.append(('Please confirm',k,f'No sales {word} note register was used. Upload it, or select "No {word} notes".'))
    for reg in used:
        for v in reg['rows']:
            for n in v['led']:
                if not taxhead(n) and suggest(n)==OTHER: review.append(('Purchase ledger in a sales entry',v['no'],f"{v['party']}: {n} is mapped as purchase / expense. Check the category."))
    lines=[]; ledgers=list(dict.fromkeys(n for _,r_ in regs for v in r_['rows'] for n in v['led'] if not taxhead(n))); corr=corrections or {}; items=[]; fixed=[]; changes=[]
    for reg in used:
        doc='Credit note' if 'Credit' in reg['kind'] else 'Debit note' if 'Debit' in reg['kind'] else 'Invoice'; sg=-1 if doc=='Credit note' else 1
        for v in reg['rows']:
            ls,tax,rate,gap,base=split(v)
            key=f"{doc}|{v['no']}|{v['date']:%Y-%m-%d}"; total=round(sum(tax.values()),2); split_by=None
            if rate is None:
                c=[[float(r_),float(t_)] for r_,t_ in corr.get(key,[])]
                items.append(dict(key=key,doc=doc,no=v['no'],date=f"{v['date']:%d-%m-%Y}",party=v['party'],taxable=round(base,2),igst=round(tax['IGST'],2),cgst=round(tax['CGST'],2),sgst=round(tax['SGST'],2),
                    ledgers=[[n,round(a,2)] for n,a in ls],split=c,applied=False))
                items[-1]['open']=bool(base)
                if c and base and abs(sum(t_ for _,t_ in c)-base)<=1 and all(r_ in RATES and t_*base>0 for r_,t_ in c):
                    split_by=c; items[-1]['applied']=True
                    due=sum(r_*t_/100 for r_,t_ in c)
                    for r_,t_ in c: fixed.append([doc,v['no'],v['date'],v['party'],r_,sg*t_,sg*round(r_*t_/100,2)])
                    if abs(due-total)>1:
                        if total: new={h:round(due*tax[h]/total,2) for h in tax}
                        else:
                            inter=bool(v['gstin']) and v['gstin'][:2]!=g1['gstin'][:2]
                            new={'IGST':round(due,2) if inter else 0.0,'CGST':0.0 if inter else round(due/2,2),'SGST':0.0 if inter else round(due/2,2)}
                        changes.append([M[(v['date'].month-4)%12],doc,v['no'],v['party']]+[sg*tax[h] for h in ('IGST','CGST','SGST')]+[sg*new[h] for h in ('IGST','CGST','SGST')])
                        review.append(('Books tax corrected',v['no'],f"{v['party']}: tax in books {total:,.2f}, corrected to {due:,.2f} at the rates you entered. Pass the correction entry in Tally or reverse this in the tool."))
                        tax=new
                else:
                    why='taxable amounts entered do not add up to the invoice' if c else 'tax does not match a single GST rate'
                    review.append(('Rate not determinable',v['no'],f"{v['party']}: {why}"))
            if abs(gap)>1: review.append(('Invoice does not add up',v['no'],f'Difference of {gap} against Gross Total'))
            for n,a in ls:
                if n not in ledgers: ledgers.append(n)
                taxed=base and suggest(n) in ('Taxable','Sale of capital asset','Export with payment','SEZ with payment','Deemed export'); share=a/base if taxed else 0
                head=[M[(v['date'].month-4)%12],v['date'],doc,v['no'],v['party'],v['gstin'],n]
                if taxed and split_by:
                    # books figures stay as booked; only their spread across rates changes
                    tb=sum(t_ for _,t_ in split_by); wt=sum(r_*t_ for r_,t_ in split_by); left=[sg*a]+[round(sg*tax[h]*share,2) for h in ('IGST','CGST','SGST')]
                    for k_,(r_,t_) in enumerate(split_by):
                        f_=r_*t_/wt if wt else t_/tb
                        part=left[:] if k_==len(split_by)-1 else [round(sg*a*t_/tb,2)]+[round(sg*tax[h]*share*f_,2) for h in ('IGST','CGST','SGST')]
                        if k_<len(split_by)-1: left=[x-y for x,y in zip(left,part)]
                        lines.append(head+[r_]+[round(x,2) for x in part])
                else:
                    r_=0 if suggest(n) in NOTAX else rate if rate is not None else 'Review'
                    lines.append(head+[r_,sg*a]+[round(sg*tax[h]*share,2) for h in ('IGST','CGST','SGST')])
    lines.sort(key=lambda x:x[1])
    pending=sum(1 for i in items if i['open'] and not i['applied'])

    wb=Workbook(); S=wb.active; S.title='Summary'
    MP,GV,C,RW,TO,ADJ,BK,PD,RV=[wb.create_sheet(n) for n in ('Ledger_Mapping','GSTR1_vs_3B','3B_vs_Books','Ratewise','Turnover','Adjustments','Books_Sales','Portal_3B','Review')]
    # mapping
    put(MP,1,['Sales ledger (as in Tally)','Category (change if wrong)','Confirmed by you (Yes/No)'],'h')
    for i,n in enumerate(ledgers,2):
        put(MP,i,[n,suggest(n),'Yes' if confirmed else 'No'],'i'); MP.cell(i,2).fill=EDIT; MP.cell(i,3).fill=EDIT
    nm=len(ledgers)+1
    dv=DataValidation(type='list',formula1='"'+','.join(CATS)+'"'); MP.add_data_validation(dv); dv.add(f'B2:B{nm}')
    note(MP,nm+2,'Categories are suggested from ledger names. Please confirm each one.')
    widths(MP,[46,28,26])
    # books
    put(BK,1,['Month','Date','Document','Number','Party','Customer GSTIN','Sales ledger','Rate %','Taxable','IGST','CGST','SGST','Category','GSTR-9 table'],'h')
    N=len(lines)+1
    for i,l in enumerate(lines,2):
        put(BK,i,l,'i'); BK.cell(i,8).number_format='General'
        put_f=[f'=INDEX(Ledger_Mapping!$B$2:$B${nm},MATCH(G{i},Ledger_Mapping!$A$2:$A${nm},0))',
               g9_formula(i)]
        for c,f in enumerate(put_f,13): x=BK.cell(i,c,f); x.font=Font(name='Arial',size=10); x.border=bd
    widths(BK,[8,11,12,14,40,20,42,8,16,13,14,14,22,22]); BK.freeze_panes='B2'
    R=lambda c: f'Books_Sales!${c}$2:${c}${N}'
    LIVE=f'{R("M")},"<>Ignore (not turnover)",{R("M")},"<>{OTHER}"'
    # sales passed through the Journal Register
    jrows=[]
    if journal:
        J=read_journal(journal)
        skipped=[]; picked=journal_sales(J,suggest,itc,set(OVERRIDE),skipped)
        for v,n in skipped:
            amount=sum(c-d for x,d,c in v['lines'] if x==n)
            review.append(('Asset entry without output tax',v['no'],f"{v['date']:%d-%m-%Y} {n}: {abs(amount):,.2f}. Not treated as a sale. If it is one (exempt or untaxed), add it in Adjustments."))
        for v in picked:
            if not start<=v['date']<=end: continue
            tax={h:0.0 for h in ('IGST','CGST','SGST')}; taxable=0.0; used_=[]; asset=False; unmapped=[]
            for n,d,c in v['lines']:
                h=taxhead(n)
                if h in tax: tax[h]+=c-d
                elif not h and n in OVERRIDE and suggest(n) in TURN+('Sale of capital asset',):
                    taxable+=c-d; used_.append(n); asset=asset or suggest(n)=='Sale of capital asset'
                elif not h and c>0 and n not in OVERRIDE: unmapped.append(n)
            vals=[round(taxable,2)]+[round(tax[h],2) for h in ('IGST','CGST','SGST')]
            if not any(vals): continue
            if not used_:
                review.append(('Journal entry with output tax',v['no'],f"{v['date']:%d-%m-%Y}: no ledger mapped as a sale ({', '.join(unmapped) or 'no credit ledger'}). Not included.")); continue
            # asset sale with output GST: the buyer is the party debited; a GSTIN makes it B2B (4B), otherwise B2C (4A)
            buyer=next((g_ for n,d,c in v['lines'] if d>0 and not taxhead(n) for g_ in [v['gstin'].get(n) or parties.get(n)] if g_),'')
            jrows.append([M[(v['date'].month-4)%12],'Sale of capital asset' if asset else 'Sale booked outside sales register',v['date'],'Journal '+v['no'],', '.join(used_)]+vals+[('4B' if buyer else '4A') if asset and any(vals[1:]) else '',buyer])
            t_=sum(vals[1:]); rate=t_/vals[0]*100 if vals[0] else 0
            if not vals[0] or (t_ and min(abs(rate-x) for x in RATES)>0.05):
                review.append(('Check journal sale value',v['no'],f"{v['date']:%d-%m-%Y}: taxable {vals[0]:,.2f} with tax {t_:,.2f} does not match a GST rate. Map the profit or loss ledger too, or correct the row in Adjustments."))
            else: review.append(('Sale taken from journal',v['no'],f"{v['date']:%d-%m-%Y} {', '.join(used_)}: taxable {vals[0]:,.2f}, tax {t_:,.2f}, shown {('in 4B (buyer '+buyer+')' if buyer else 'in 4A (buyer has no GSTIN)') if jrows[-1][9] else 'as a reconciling item. If it is a capital asset sale, map the ledger as Sale of capital asset'}. Confirm."))
    # adjustments
    AN=max(31,len(jrows)+21)
    put(ADJ,1,['Month (Apr..Mar)','Type','Date','Reference','Remarks','Taxable','IGST','CGST','SGST','GSTR-9 table (4A / 4B)','Buyer GSTIN'],'h')
    for r in range(2,AN+1):
        put(ADJ,r,jrows[r-2] if r-2<len(jrows) else ['']*11,'i')
        for c in range(1,12): ADJ.cell(r,c).fill=EDIT
        ADJ.cell(r,3).number_format='dd-mmm-yy'
    d1=DataValidation(type='list',formula1='"'+','.join(M)+'"'); d2=DataValidation(type='list',formula1='"Sale of capital asset,Sale booked outside sales register,Section 18(6) amount,Advance / timing difference,Other"')
    ADJ.add_data_validation(d1); ADJ.add_data_validation(d2); d1.add(f'A2:A{AN}'); d2.add(f'B2:B{AN}')
    d3=DataValidation(type='list',formula1='"4A,4B"'); ADJ.add_data_validation(d3); d3.add(f'J2:J{AN}')
    note(ADJ,AN+2,'Enter items that explain why GSTR-3B differs from the sales registers. Use + for amounts that are in 3B but not in the registers.')
    widths(ADJ,[18,34,12,18,40,16,14,14,14,24,22])
    # portal month-wise
    put(PD,1,['Month','Taxable','IGST','CGST','SGST'],'h')
    for i,m in enumerate(M,2): put(PD,i,[m]+mw[m],'i')
    put(PD,14,['Total']+[f'=SUM({c}2:{c}13)' for c in 'BCDE'],'t'); widths(PD,[10,18,16,16,16])
    # GSTR1 vs 3B
    put(GV,1,['Source (annual)','Taxable','IGST','CGST','SGST','Nil / exempt / non-GST','Result'],'h')
    for r,(lab,d) in enumerate((('GSTR-1 (with 1A)',g1),('GSTR-3B',b3)),2): put(GV,r,[lab]+[d[k] for k in ('taxable','igst','cgst','sgst','nil')],'i')
    put(GV,4,['GSTR-1 less 3B']+[f'={c}2-{c}3' for c in 'BCDEF']+['=IF(MAX(ABS(MIN(B4:F4)),ABS(MAX(B4:F4)))<=1,"GSTR-1 and 3B agree","Month-wise comparison required")'],'t')
    note(GV,6,'Differences up to Rs 1 per column are treated as rounding.')
    widths(GV,[22,18,14,16,16,22,34])
    # month-wise 3B vs books
    put(C,1,['Month']+[f'{s} {h}' for s in ('3B','Books','Adjustments','Unexplained') for h in ('Taxable','IGST','CGST','SGST')]+['Status'],'h')
    for i,m in enumerate(M):
        r=i+2
        put(C,r,[m]+[f'=Portal_3B!{c}{r}' for c in 'BCDE']+[f'=SUMIFS({R(c)},{R("A")},$A{r},{LIVE})' for c in 'IJKL']
            +[f'=SUMIFS(Adjustments!${c}$2:${c}${AN},Adjustments!$A$2:$A${AN},$A{r})' for c in 'FGHI']
            +[f'=ROUND({a}{r}-{b}{r}-{c}{r},2)' for a,b,c in zip('BCDE','FGHI','JKLM')]
            +['On hold' if pending else f'=IF(MAX(ABS(MIN(N{r}:Q{r})),ABS(MAX(N{r}:Q{r})))<=1,IF(SUMPRODUCT(ABS(J{r}:M{r}))>0,"Explained","Matched"),"Differs")'])
    put(C,14,['Total']+[f'=SUM({CL(c)}2:{CL(c)}13)' for c in range(2,18)]+[f'On hold: {pending} invoice(s) need a rate' if pending else '=COUNTIF(R2:R13,"Differs")&" month(s) differ"'],'t')
    C.conditional_formatting.add('R2:R13',FormulaRule(formula=['$R2="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
    widths(C,[9]+[15]*16+[20]); C.freeze_panes='B2'
    # rate-wise
    rates=sorted({l[7] for l in lines},key=lambda x:(isinstance(x,str),x if not isinstance(x,str) else 0))
    def block(r,label,m=None):
        note(RW,r,label,11,True); put(RW,r+1,['Rate %','Taxable','IGST','CGST','SGST','Total tax'],'h'); r+=2; first=r
        for rt in rates:
            cond=f'{R("H")},$A{r},{LIVE}'+(f',{R("A")},"{m}"' if m else '')
            put(RW,r,[rt]+[f'=SUMIFS({R(c)},{cond})' for c in 'IJKL']+[f'=SUM(C{r}:E{r})']); RW.cell(r,1).number_format='General'; r+=1
        put(RW,r,['Total']+[f'=SUM({c}{first}:{c}{r-1})' for c in 'BCDEF'],'t'); return first,r
    a1,a2=block(1,'Annual: rate-wise sales as per books (net of CN and DN)'); r=a2+2
    for m in M:
        _,e=block(r,'Month: '+m,m); r=e+2
    widths(RW,[10,18,14,16,16,16])
    # turnover
    r=1; tot={}
    for head,col in (('Taxable','I'),('IGST','J'),('CGST','K'),('SGST','L')):
        note(TO,r,head,11,True); put(TO,r+1,['Particulars']+M+['Total'],'h'); r+=2; first=r
        at={}
        for row_ in G9:
            code,lab=row_[:2]
            if code:
                ac=dict(zip('IJKL','FGHI'))[col]
                adj=lambda m:f'+SUMIFS(Adjustments!${ac}$2:${ac}${AN},Adjustments!$J$2:$J${AN},"{code}",Adjustments!$A$2:$A${AN},"{m}")' if code in ('4A','4B') else ''
                put(TO,r,[f'{code}  {lab}']+[f'=SUMIFS({R(col)},{R("N")},"{code}",{R("A")},"{m}")'+adj(m) for m in M]+[f'=SUM(B{r}:M{r})']); at[code]=r
            else: put(TO,r,[lab]+['='+'+'.join(f'{CL(c)}{at[k]}' for k in row_[2]) for c in range(2,15)],'t'); at[lab]=r
            r+=1
        a_,b_=at['Table 4: tax payable'],at['Table 5: tax not payable']
        put(TO,r,['Net turnover as per books']+[f'={CL(c)}{a_}+{CL(c)}{b_}' for c in range(2,15)],'t'); tot[head]=(first,r); r+=2
    widths(TO,[52]+[14]*13); TO.freeze_panes='B3'
    # review
    n1=sum(1 for l in {(l[2],l[3],l[5]) for l in lines} if l[0]=='Invoice' and l[2])
    nj=sum(1 for x in jrows if x[5]>0)
    if n1+nj!=g1['b2b_count']: review.insert(0,('Invoice count',f"GSTR-1: {g1['b2b_count']} B2B invoices",f'Sales register: {n1} B2B invoices; sales from journal: {nj}. Trace the difference.'))
    hd=round(g1['hsn'][0]-g1['taxable'],2)
    if abs(hd)>1: review.insert(1,('HSN summary (Table 12)',f"Taxable {g1['hsn'][0]:,.2f}",f"Outward supplies total {g1['taxable']:,.2f}. Table 12 is higher by {hd:,.2f} although its tax agrees. Check the HSN entry."))
    for m in M:
        books=sum(l[8] for l in lines if l[0]==m); d=round(mw[m][0]-books,2)
        dt_=[round(mw[m][i]-sum(l[8+i] for l in lines if l[0]==m)-sum(x[5+i] for x in jrows if x[0]==m),2) for i in range(4)]
        if not pending and max(abs(x) for x in dt_)>1: review.append(('Month differs',m,'3B less books: '+', '.join(f'{n} {x:,.2f}' for n,x in zip(('taxable','IGST','CGST','SGST'),dt_))))
    for l,k in (('Taxable','taxable'),('CGST','cgst')):
        s=sum(mw[m][0 if k=='taxable' else 2] for m in M)
        if abs(s-b3[k])>2: review.append(('File check',l,'Month-wise 3B does not agree with annual 3B. Check that both are for the same year.'))
    differ=any(abs(g1[k]-b3[k])>1 for k in ('taxable','igst','cgst','sgst','nil'))
    if gm:
        G=wb.create_sheet('GSTR1_Monthwise',3)
        put(G,1,['Month']+[f'{s} {h}' for s in ('GSTR-1','3B','Difference') for h in ('Taxable','IGST','CGST','SGST')]+['Status'],'h')
        for i,m in enumerate(M):
            r=i+2
            put(G,r,[m]+[round(x,2) for x in gm['data'][m]]+[f'=Portal_3B!{c}{r}' for c in 'BCDE']+[f'=ROUND({a}{r}-{b}{r},2)' for a,b in zip('BCDE','FGHI')]
                +[f'=IF(MAX(ABS(MIN(J{r}:M{r})),ABS(MAX(J{r}:M{r})))<=1,"Matched","Differs")'])
        put(G,14,['Total']+[f'=SUM({CL(c)}2:{CL(c)}13)' for c in range(2,14)]+['=COUNTIF(N2:N13,"Differs")&" month(s) differ"'],'t')
        G.conditional_formatting.add('N2:N13',FormulaRule(formula=['$N2="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
        widths(G,[9]+[15]*12+[20]); G.freeze_panes='B2'
        put(S,9,['Month-wise GSTR-1 less 3B']+[f'=GSTR1_Monthwise!{c}14' for c in 'JKLM']+['=GSTR1_Monthwise!N14'])
        for m in M:
            d=[gm['data'][m][i]-mw[m][i] for i in range(4)]
            if max(abs(x) for x in d)>1: review.append(('GSTR-1 and 3B differ',m,'GSTR-1 less 3B: '+', '.join(f'{n} {x:,.2f}' for n,x in zip(('taxable','IGST','CGST','SGST'),d))))
        for i,k in enumerate(('taxable','igst','cgst','sgst')):
            if abs(sum(gm['data'][m][i] for m in M)-g1[k])>2: review.append(('File check','Month-wise GSTR-1',f'{k} total does not agree with annual GSTR-1. Check amendments and advances.'))
        if gm['advance']: review.append(('Please check','Advances in GSTR-1','Advance rows have amounts. They are not included in the month-wise figures.'))
        if gm['amended']: review.append(('Please check','Amendments in GSTR-1','The amendments sheet has amounts. They are not included in the month-wise figures.'))
    elif differ: review.append(('Month-wise comparison required','Annual GSTR-1 and 3B differ','Upload the month-wise GSTR-1 to find the months.'))
    figures=category_figures(monthwise,[l for l in lines if suggest(l[6]) not in ('Ignore (not turnover)',OTHER)],jrows)
    category_sheet(wb,figures,R,AN,pending,b3['cats'])
    level2=level2_figures(g1); level2_at=level2_sheet(wb,level2,tot,AN,pending) if level2 else None
    if not level2: review.append(('Level 2 not compared','Annual GSTR-1','The section-wise tables were not found in this GSTR-1 PDF.'))
    if not pending:   # differences between categories can cancel out in the month total
        for i,m in enumerate(M):
            d=[[round(b3[i][k]-bk[i][k],2) for k in range(4)] for _,_,b3,bk in figures]
            if max(abs(sum(x[k] for x in d)) for k in range(4))<=1:
                for (label,*_),x in zip(figures,d):
                    if max(map(abs,x))>1: review.append(('Category differs',f'{m} {label}','The month total agrees, but this category does not. 3B less books: '+', '.join(f'{n} {v:,.2f}' for n,v in zip(('taxable','IGST','CGST','SGST'),x))))
    change_row=0
    if fixed:
        RC=wb.create_sheet('Rate_Corrections')
        put(RC,1,['Document','Number','Date','Party','Rate % entered','Taxable','Tax at this rate'],'h')
        for i,x in enumerate(fixed,2): put(RC,i,x,'i'); RC.cell(i,5).number_format='General'
        r=len(fixed)+3; note(RC,r,'Change to tax in books because of these entries (nil when your split agrees with the books)',11,True)
        put(RC,r+1,['Month','Document','Number','Party','Books IGST','Books CGST','Books SGST','Corrected IGST','Corrected CGST','Corrected SGST','Change IGST','Change CGST','Change SGST'],'h'); r+=2; f0=r
        for x in changes:
            put(RC,r,x+[f'={a}{r}-{b}{r}' for a,b in zip('HIJ','EFG')]); r+=1
        put(RC,r,['Total']+['']*9+([f'=SUM({c}{f0}:{c}{r-1})' for c in 'KLM'] if changes else [0,0,0]),'t'); change_row=r
        widths(RC,[12,14,12,40,16,16,18,16,16,16,14,14,14])
    match=None
    if json_files:
        import gstr1_json as GJ
        match=GJ.compare(json_files,lines,g1['gstin'],g1['fy'],lambda l:suggest(l[6]) not in ('Ignore (not turnover)',OTHER),jrows)
        GJ.sheet(wb,match[0],match[1])
        for x in match[0]:
            if not x[0].startswith('Matched'): review.append((x[0],f'{x[1]} {x[3] or x[4] or x[2]}',f"{x[2]} {x[6] or x[5]}: GSTR-1 taxable {x[7]:,.2f}, books {x[11]:,.2f}; tax difference {sum(x[16:19]):,.2f}"))
        for m_,k_ in match[2]: review.append(('Please check','GSTR-1 JSON '+m_,f'The file has a "{k_}" section (amendments or advances). It is not compared.'))
    if checked: note_table(wb.create_sheet('Note_Check'),checked)
    put(RV,1,['Point','Item','Details (as at the time of generation)'],'h')
    for i,x in enumerate(review,2):
        put(RV,i,list(x))
        for c in range(1,4): RV.cell(i,c).alignment=Alignment(wrap_text=True,vertical='top')
    widths(RV,[26,34,100])
    # summary
    note(S,1,f"Sales reconciliation: {g1['name']}",14,True); note(S,2,f"GSTIN {g1['gstin']}  |  FY {g1['fy']}  |  Amounts in Rs")
    note(S,4,'1. Annual GSTR-1 vs GSTR-3B',11,True)
    put(S,5,['Source','Taxable','IGST','CGST','SGST','Result'],'h')
    for r,sr,lab in ((6,2,'Annual GSTR-1'),(7,3,'Annual GSTR-3B'),(8,4,'GSTR-1 less 3B')): put(S,r,[lab]+[f'=GSTR1_vs_3B!{c}{sr}' for c in 'BCDE']+['=GSTR1_vs_3B!G4' if r==8 else ''],'t' if r==8 else '')
    note(S,10,'2. GSTR-3B vs books',11,True)
    put(S,11,['Particulars','Taxable','IGST','CGST','SGST','Result'],'h')
    put(S,12,['GSTR-3B (month-wise total)']+[f"='3B_vs_Books'!{c}14" for c in 'BCDE']+[''])
    put(S,13,['Sales as per registers, as booked']+[f'={c}15-{c}14' for c in 'BCDE']+[''])
    put(S,14,['Add: rate corrections']+[0]+([f'=Rate_Corrections!{c}{change_row}' for c in 'KLM'] if change_row else [0,0,0])+[''])
    put(S,15,['Sales as per books (after corrections)']+[f"='3B_vs_Books'!{c}14" for c in 'FGHI']+[''],'t')
    put(S,16,['Add: reconciling items (Adjustments)']+[f"='3B_vs_Books'!{c}14" for c in 'JKLM']+[''])
    put(S,17,['Unexplained difference (3B less books)']+[f"='3B_vs_Books'!{c}14" for c in 'NOPQ']+["='3B_vs_Books'!R14"],'t')
    if pending: note(S,10,f'2. GSTR-3B vs books: ON HOLD, {pending} invoice(s) need a rate. Figures below are provisional.',11,True)
    # turnover at three levels: nature of supply, GSTR-9 break-up, rate
    r=19; note(S,r,'3. Turnover level 1: nature of supply, books against GSTR-3B table 3.1',11,True); r+=1
    put(S,r,['Particulars','Taxable','IGST','CGST','SGST','Result'],'h'); r+=1
    totals=[]; year_row=3
    for label,cats,*_ in figures:
        note(S,r,label,10,True); r+=1; first=r
        for c in cats: put(S,r,['     '+c]+[f'=SUMIFS({R(col)},{R("M")},"{c}")' for col in 'IJKL']+['']); r+=1
        if label.startswith('3.1(a)'): put(S,r,['     Sales from journal and reconciling items (Adjustments)']+[f'=SUM(Adjustments!${c}$2:${c}${AN})' for c in 'FGHI']+['']); r+=1
        put(S,r,['Books total']+[f'=SUM({c}{first}:{c}{r-1})' for c in 'BCDE']+[''],'t'); totals.append(r); r+=1
        put(S,r,['As per GSTR-3B']+[f'=Category_3B_vs_Books!{c}{year_row}' for c in 'CDEF']+['']); r+=1
        put(S,r,['Difference (3B less books)']+[f'=ROUND({c}{r-1}-{c}{r-2},2)' for c in 'BCDE']
            +['On hold' if pending else f'=IF(MAX(ABS(MIN(B{r}:E{r})),ABS(MAX(B{r}:E{r})))<=1,"Matched","Differs")']); r+=1
        year_row+=1
    r+=1
    if level2_at:       # same layout as level 1
        note(S,r,'4. Turnover level 2: GSTR-9 Tables 4 and 5, books against annual GSTR-1',11,True); r+=1
        put(S,r,['Particulars','Taxable','IGST','CGST','SGST','Result'],'h'); r+=1
        L='Level2_GSTR1_vs_Books!'; index={row[0]:k for k,row in enumerate(G9) if row[0]}; name={row[0]:row[1] for row in G9 if row[0]}
        present={g9_table(suggest(l[6]),l[2],l[5]) for l in lines if suggest(l[6]) not in ('Ignore (not turnover)',OTHER)}|{x[9] for x in jrows}
        def block(src):
            nonlocal r
            put(S,r,['Books total']+[f'={L}{c}{src}' for c in 'FGHI']+[''],'t'); r+=1
            put(S,r,['As per GSTR-1']+[f'={L}{c}{src}' for c in 'BCDE']+['']); r+=1
            put(S,r,['Difference (GSTR-1 less books)']+[f'={L}{c}{src}' for c in 'JKLM']+[f'={L}N{src}' if src<=level2_at[1] else ('On hold' if pending else f'=IF(MAX(ABS(MIN(B{r}:E{r})),ABS(MAX(B{r}:E{r})))<=1,"Matched","Differs")')]); r+=1
        for src,(label,g1_,codes) in enumerate(level2,level2_at[0]):
            if not (any(g1_) or any(c in present for c in codes)): continue
            note(S,r,label,10,True); r+=1
            for c in codes: put(S,r,[f'     {c} {name[c]}']+[f'=Turnover!N{tot[h][0]+index[c]}' for h in ('Taxable','IGST','CGST','SGST')]+['']); r+=1
            block(src)
        note(S,r,'Total turnover',10,True); r+=1
        put(S,r,['     Reconciling items not in 4A or 4B (Adjustments)']+[unallocated(c,AN) for c in 'FGHI']+['']); r+=1
        level2_total=r; block(level2_at[1]+1)
    else:
        note(S,r,'4. Turnover level 2: B2B, B2C, exports, exempt and notes as per books (GSTR-9 Tables 4 and 5)',11,True); r+=1
        put(S,r,['Particulars','Taxable','IGST','CGST','SGST','Total tax'],'h'); r+=1; level2_total=r+len(G9)
        for k,row_ in enumerate(G9+[('','Net turnover as per books')]):
            lab=f'{row_[0]}  {row_[1]}' if row_[0] else row_[1]
            put(S,r,[lab]+[f'=Turnover!N{tot[h][0]+k}' for h in ('Taxable','IGST','CGST','SGST')]+[f'=SUM(C{r}:E{r})'],'' if row_[0] else 't'); r+=1
    r+=1; note(S,r,'5. Turnover level 3: rate-wise (net of credit and debit notes)',11,True); r+=1
    put(S,r,['Rate %','Taxable','IGST','CGST','SGST','Total tax'],'h'); r+=1; rate_first=r
    for src in range(a1,a2+1):
        put(S,r,[f'=Ratewise!{c}{src}' for c in 'ABCDEF'],'t' if src==a2 else ''); S.cell(r,1).number_format='General'; r+=1
    r+=1
    put(S,r,['Control: books less level 1 total']+[f'=ROUND({c}15+{c}16-('+'+'.join(f'{c}{t}' for t in totals)+'),2)' for c in 'BCDE']); r+=1
    put(S,r,['Control: books less level 2 total']+[f'=ROUND({c}15+{c}16-{c}{level2_total},2)' if level2_at else f'=ROUND({c}15+SUMIFS(Adjustments!{a}2:{a}{AN},Adjustments!J2:J{AN},"4A")+SUMIFS(Adjustments!{a}2:{a}{AN},Adjustments!J2:J{AN},"4B")-{c}{level2_total},2)' for c,a in zip('BCDE','FGHI')]); r+=1
    put(S,r,['Control: books less level 3 total']+[f'=ROUND({c}15-{c}{rate_first+a2-a1},2)' for c in 'BCDE']); r+=2
    note(S,r,('Category mapping confirmed by user.' if confirmed else 'Category mapping is suggested and not yet confirmed: see Ledger_Mapping.')+' Points to follow up are in Review. RCM and cess are not covered.')
    widths(S,[62,18,14,16,16,28])
    wb.save(out)   # formula values are filled by the caller, once, after the remarks are added
    return review,lines,dict(g1=g1,b3=b3,mw=mw,gm=gm,items=items,notes=checked,pending=pending,changes=changes,jrows=jrows,match=match,cats=figures,level2=level2,
        parties=[v['party'] for reg in used for v in reg['rows']],docnos=[v['no'] for reg in used for v in reg['rows']])

