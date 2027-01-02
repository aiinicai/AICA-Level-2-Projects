"""Match the supplier bills in the books with the portal's "Table 8A document details" for this year and the year before."""
import io, re, zipfile, collections, datetime as dt
import openpyxl

H=['IGST','CGST','SGST']
GSTIN=re.compile(r'^\d{2}[A-Z0-9]{13}$')

def num(v):
    try: return float(str(v).replace(',','').strip() or 0)
    except ValueError: return 0.0

def date_of(v):
    if isinstance(v,dt.datetime): return v
    for f in ('%d-%m-%Y','%d/%m/%Y','%d-%b-%Y','%d-%b-%y','%Y-%m-%d'):
        try: return dt.datetime.strptime(str(v).strip(),f)
        except ValueError: pass
    return None

def books_file(path):
    """The workbook itself, or the one inside the ZIP the portal gives"""
    if not zipfile.is_zipfile(path): raise ValueError('Choose the Excel or ZIP file downloaded from the portal')
    z=zipfile.ZipFile(path)
    if '[Content_Types].xml' in z.namelist(): return [path]
    inner=[n for n in z.namelist() if n.lower().endswith('.xlsx')]
    if not inner: raise ValueError('The ZIP file has no Excel file in it')
    return [io.BytesIO(z.read(n)) for n in inner]

def columns(rows,start):
    """Heading text for each column, from the heading rows (up to three, with merged group headings)"""
    end=start+1
    while end<min(start+3,len(rows)) and not any(GSTIN.match(str(c or '').strip().upper()) for c in rows[end]): end+=1
    width=max(len(r) for r in rows[start:end]); heads=rows[start:end]; out=[]; group=''
    for c in range(width):
        cells=[str(h[c]).strip() for h in heads if c<len(h) and h[c] not in (None,'')]
        top=str(heads[0][c]).strip() if c<len(heads[0]) and heads[0][c] not in (None,'') else ''
        if top: group=top
        elif cells and len(heads)>1: cells=[group]+cells
        out.append(' '.join(cells).lower())
    return end,out

def pick(heads,pattern,avoid=None,last=False):
    hit=[i for i,h in enumerate(heads) if re.search(pattern,h) and not (avoid and re.search(avoid,h))]
    return (hit[-1] if last else hit[0]) if hit else None

def read(path):
    docs=[]; seen=[]
    for src in books_file(path):
        wb=openpyxl.load_workbook(src,data_only=True)   # the portal states wrong sheet sizes, so read-only mode misses rows
        for ws in wb.worksheets:
            tab=ws.title.upper().replace(' ','')
            if not re.search(r'B2B|CDNR|ECO',tab): continue
            rows=[list(r) for r in ws.iter_rows(values_only=True)]
            start=next((i for i,r in enumerate(rows[:20]) if any('gstin' in str(c or '').lower() for c in r) and sum(c not in (None,'') for c in r)>3),None)
            if start is None: continue
            end,h=columns(rows,start)
            note='CDNR' in tab; amended=tab.rstrip().endswith('A')
            col=dict(gstin=pick(h,r'gstin',r'recipient'),name=pick(h,r'trade|legal name'),
                no=pick(h,r'(invoice|note|document) (number|no\b)',r'original' if amended else None,last=True),
                date=pick(h,r'(invoice|note|document) date',r'original' if amended else None,last=True),
                old=pick(h,r'(invoice|note|document) (number|no\b)') if amended else None,
                taxable=pick(h,r'taxable'),type=pick(h,r'note type|document type|invoice type'),rc=pick(h,r'reverse'),
                avail=pick(h,r'itc.*(availab|eligib)'))
            for head,pat in (('IGST',r'integrated|igst'),('CGST',r'central|cgst'),('SGST',r'state.*tax|sgst')):
                actual=next((i for i,x in enumerate(h) if re.search(pat,x) and 'actual' in x),None)
                col[head]=actual if actual is not None else pick(h,pat,r'place|actual')
            missing=[k for k in ('gstin','no','IGST','CGST','SGST') if col[k] is None]
            if missing: raise ValueError(f'Sheet "{ws.title}": the columns for {", ".join(missing)} were not found. Send this file so that the reader can be adjusted.')
            seen.append(ws.title)
            get=lambda r,k:r[col[k]] if col.get(k) is not None and col[k]<len(r) else None
            for r in rows[end:]:
                g=str(get(r,'gstin') or '').strip().upper(); no=str(get(r,'no') or '').strip()
                if not GSTIN.match(g) or not no: continue
                sign=-1 if note and str(get(r,'type') or '').strip().lower().startswith('c') else 1
                docs.append(dict(gstin=g,name=str(get(r,'name') or '').strip(),no=no,date=date_of(get(r,'date')),old=str(get(r,'old') or '').strip(),
                    taxable=sign*abs(num(get(r,'taxable'))),tax=[sign*abs(num(get(r,k))) for k in H],
                    avail=not str(get(r,'avail') or '').strip().lower().startswith('n'),rc=str(get(r,'rc') or '').strip().lower().startswith('y'),sheet=ws.title))
    if not docs: raise ValueError('No documents found. Choose the "Table 8A document details" file.'+('' if seen else ' It should have sheets such as B2B and B2B-CDNR.'))
    # an amended document replaces its original
    replaced={(d['gstin'],key(d['old'])) for d in docs if d['old']}
    return [d for d in docs if d['old'] or (d['gstin'],key(d['no'])) not in replaced]

def key(no):
    """Invoice numbers are typed differently by different people: compare letters and digits only, without leading zeros"""
    return re.sub(r'(?<![0-9])0+(?=[0-9])','',re.sub(r'[^A-Z0-9]+','-',str(no).upper())).replace('-','')

def group(docs):
    out=collections.OrderedDict()
    for d in docs:
        k=(d['gstin'],key(d['no']),sum(d['tax'])<0)
        if k in out: out[k]['tax']=[a+b for a,b in zip(out[k]['tax'],d['tax'])]
        else: out[k]=dict(d,tax=list(d['tax']))
    return out

def same(a,b,tol=1.0): return max(abs(x-y) for x,y in zip(a,b))<=tol

CHECKDATE="Same number and tax in last year's 8A but date differs: check"
def match(books,cy,py,fy):
    """-> rows (result, book entry or None, portal entry or None)"""
    start=dt.datetime(int(fy[:4]),4,1)
    for files,year,box_ in ((cy,int(fy[:4]),'this year'),(py,int(fy[:4])-1,'previous year')):
        dated=[d['date'] for d in files if d['date']]
        if dated and sum(dt.datetime(year,4,1)<=x<dt.datetime(year+1,4,1) for x in dated)<len(dated)/2:
            raise ValueError(f'The Table 8A file in the "{box_}" box has mostly bills of another year. It should be for FY {year}-{(year+1)%100:02d}.')
    b=group(books); c=group(cy); p=group(py); rows=[]; left=dict(b)
    def pair(k,src,kk,label):
        x,y=left.pop(k),src.pop(kk); rows.append((label(x,y),x,y))
    def verdict(year):
        def f(x,y):
            if not y['avail']: return 'Booked, but portal says ITC not available'
            if year: return 'Earlier-year bill, booked this year' if same(x['tax'],y['tax']) else 'Earlier-year bill, tax differs'
            return 'Matched' if same(x['tax'],y['tax']) else 'Tax differs'
        return f
    for src,year in ((c,False),(p,True)):
        for k in list(left):
            if k not in src: continue
            x,y=left[k],src[k]
            # bill numbers often restart every April, so an earlier-year match also needs the date to agree
            if year and not (x['date'] and (x['date']<start or (y['date'] and abs((x['date']-y['date']).days)<=7))):
                if same(x['tax'],y['tax']): pair(k,src,k,lambda a,z:CHECKDATE)
                continue
            pair(k,src,k,verdict(year))
    # books often carry only the serial ("4176") of the supplier's full number ("G-4176/25-26")
    for src,year in ((c,False),(p,True)):
        by=collections.defaultdict(list)
        for kk,y in src.items(): by[y['gstin']].append(kk)
        for k in list(left):
            x=left[k]
            if not x['no'].strip().isdigit(): continue
            serial=int(x['no'])
            near=[kk for kk in by[x['gstin']] if kk in src and serial in [int(n) for n in re.findall(r'\d+',src[kk]['no'])]
                and same(x['tax'],src[kk]['tax']) and x['date'] and src[kk]['date'] and abs((x['date']-src[kk]['date']).days)<=7]
            if len(near)==1: pair(k,src,near[0],verdict(year))
    # number typed differently: same supplier and same tax, and only one candidate
    for src,year in ((c,False),(p,True)):
        by=collections.defaultdict(list)
        for kk,y in src.items(): by[y['gstin']].append(kk)
        for k in list(left):
            x=left[k]
            near=[kk for kk in by[x['gstin']] if kk in src and same(x['tax'],src[kk]['tax']) and x['date'] and src[kk]['date'] and abs((x['date']-src[kk]['date']).days)<=7]
            if len(near)==1:
                pair(k,src,near[0],lambda a,z,yr=year:('Earlier-year bill, number differs' if yr else 'Matched on amount, number differs') if z['avail'] else 'Booked, but portal says ITC not available')
    for x in left.values(): rows.append(('Earlier-year bill, in neither Table 8A' if x['date'] and x['date']<start else 'In books, not in Table 8A' if x['gstin'] else 'No supplier GSTIN in books',x,None))
    for y in c.values(): rows.append(('Reverse charge document in Table 8A' if y['rc'] else 'In Table 8A, ITC not available, not booked' if not y['avail'] else 'In Table 8A, not in books',None,y))
    return rows

ORDER=['In books, not in Table 8A',CHECKDATE,'In Table 8A, not in books','Tax differs','Booked, but portal says ITC not available','Earlier-year bill, booked this year','Earlier-year bill, tax differs',
    'Earlier-year bill, number differs','Earlier-year bill, in neither Table 8A','Matched on amount, number differs','No supplier GSTIN in books','Reverse charge document in Table 8A','In Table 8A, ITC not available, not booked','Matched']

def summary(rows):
    out=[]
    for name in ORDER:
        x=[r for r in rows if r[0]==name]
        if x: out.append([name,len(x)]+[round(sum(r[1]['tax'][i] for r in x if r[1]),2) for i in range(3)]+[round(sum(r[2]['tax'][i] for r in x if r[2]),2) for i in range(3)])
    return out

def listing(rows,everything=True):
    out=[]
    for res,x,y in sorted(rows,key=lambda r:(ORDER.index(r[0]),(r[1] or r[2])['name'],(r[1] or r[2])['no'])):
        if not everything and res=='Matched': continue
        a=x or y
        out.append([res,a['name'],a['gstin'],x['no'] if x else '',y['no'] if y else '',f"{a['date']:%d-%m-%Y}" if a['date'] else '',x['voucher'] if x else '']
            +[round(v,2) for v in (x['tax'] if x else [0,0,0])]+[round(v,2) for v in (y['tax'] if y else [0,0,0])])
    return out

SUMHEAD=['Result','Bills','Books IGST','Books CGST','Books SGST','8A IGST','8A CGST','8A SGST']
HEAD=['Result','Supplier','GSTIN','Number in books','Number in 8A','Date','Tally voucher','Books IGST','Books CGST','Books SGST','8A IGST','8A CGST','8A SGST']

def earlier_year(rows):
    """Credit of an earlier year that is in this year's books (candidates for GSTR-9 6A1)"""
    return [r for r in rows if r[1] and r[0].startswith('Earlier-year')]

def carry_forward(rows):
    """This year's bills on the portal that this year's books do not have (candidates for 8C / 13, to be confirmed from next year)"""
    return [r for r in rows if r[0]=='In Table 8A, not in books' and r[2]['avail'] and not r[2]['rc']]

YEARHEAD=['Supplier','GSTIN','Bill number','Bill date','Booked in','IGST','CGST','SGST']
def year_list(rows,side):
    out=[]
    for r in sorted(rows,key=lambda r:(r[side]['name'],r[side]['no'])):
        a=r[side]; out.append([a['name'],a['gstin'],a['no'],f"{a['date']:%d-%m-%Y}" if a['date'] else '',r[1]['voucher'] if r[1] else 'Not in this year\'s books']+[round(v,2) for v in a['tax']])
    total=[round(sum(r[side]['tax'][i] for r in rows),2) for i in range(3)]
    return out,total

def sheets(wb,rows,has_py):
    from sales_reco import put, note, widths
    S=wb.create_sheet('Bill_Summary'); note(S,1,'Supplier bills: books against Table 8A',12,True)
    put(S,3,SUMHEAD,'h')
    for i,x in enumerate(summary(rows),4): put(S,i,x)
    note(S,len(summary(rows))+5,'Bills are matched on supplier GSTIN and bill number. Check every difference before acting on it.'); widths(S,[46,8,15,15,15,15,15,15])
    def sheet(name,head,data,w,first=None):
        ws=wb.create_sheet(name); r=1
        if first: note(ws,1,first,10,True); r=3
        put(ws,r,head,'h')
        for i,x in enumerate(data,r+1): put(ws,i,x)
        widths(ws,w); ws.freeze_panes=f'A{r+1}'; ws.auto_filter.ref=f'A{r}:{openpyxl.utils.get_column_letter(len(head))}{r+max(len(data),1)}'
    sheet('Bill_Match',HEAD,listing(rows),[36,34,19,20,20,12,36]+[13]*6)
    sheet('PY_ITC_This_Year',YEARHEAD,year_list(earlier_year(rows),1)[0],[34,19,20,12,40,13,13,13],
        "Earlier-year credit in this year's books: candidates for GSTR-9 6A1. Confirm it was taken in this year's GSTR-3B."+('' if has_py else ' Previous-year Table 8A not uploaded: found by bill date only.'))
    sheet('CY_ITC_Next_Year',YEARHEAD,year_list(carry_forward(rows),2)[0],[34,19,20,12,40,13,13,13],
        "This year's bills not in this year's books: candidates only for GSTR-9 8C / 13. Confirm from next year's books and GSTR-3B.")
