"""Invoice-level check: filed GSTR-1 JSON (one file per return period) against the books."""
import json, re, zipfile, datetime as dt
from sales_reco import M, put, note, widths

def load(path):
    """-> list of return dicts in a .json file or a .zip of .json files"""
    bad='This is not a GSTR-1 JSON file (or a ZIP of JSON files) as downloaded from the portal.'
    try:
        if zipfile.is_zipfile(path):
            with zipfile.ZipFile(path) as z:
                names=[n for n in z.namelist() if n.lower().endswith('.json')]
                if sum(z.getinfo(n).file_size for n in names)>200_000_000: raise ValueError(bad)
                docs=[json.loads(z.read(n).decode('utf-8-sig')) for n in names]
        else:
            with open(path,encoding='utf-8-sig') as h: docs=[json.load(h)]
    except (UnicodeDecodeError,json.JSONDecodeError,zipfile.BadZipFile): raise ValueError(bad)
    if not docs or not all(isinstance(d,dict) and d.get('gstin') and re.fullmatch(r'\d{6}',str(d.get('fp',''))) for d in docs): raise ValueError(bad)
    return docs

def amounts(x):
    items=[i.get('itm_det',i) for i in x.get('itms',[])] or [x]
    return [round(sum(float(i.get(k) or 0) for i in items),2) for k in ('txval','iamt','camt','samt')]

def documents(docs):
    """-> invoice-wise rows, B2C summary by month, warnings"""
    rows=[]; b2cs={}; warn=[]; seen=set()
    for d in docs:
        fp=str(d['fp'])
        if fp in seen: raise ValueError(f'Two files for return period {fp[:2]}/{fp[2:]} were selected')
        seen.add(fp); month=M[(int(fp[:2])-4)%12]
        def add(doc,no,date,gstin,x,sign=1,kind=''):
            rows.append(dict(month=month,doc=doc,no=str(no),date=str(date),gstin=str(gstin or ''),kind=kind,v=[sign*a for a in amounts(x)]))
        for c in d.get('b2b',[]):
            for i in c.get('inv',[]): add('Invoice',i.get('inum'),i.get('idt'),c.get('ctin'),i,kind='B2B')
        for s in d.get('b2cl',[]):
            for i in s.get('inv',[]): add('Invoice',i.get('inum'),i.get('idt'),'',i,kind='B2C large')
        for s in d.get('exp',[]):
            for i in s.get('inv',[]): add('Invoice',i.get('inum'),i.get('idt'),'',i,kind='Export')
        for c in d.get('cdnr',[]):
            for n in c.get('nt',[]):
                t='Credit note' if n.get('ntty')=='C' else 'Debit note'
                add(t,n.get('nt_num'),n.get('nt_dt'),c.get('ctin'),n,-1 if t=='Credit note' else 1,'B2B note')
        for n in d.get('cdnur',[]):
            t='Credit note' if n.get('ntty')=='C' else 'Debit note'
            add(t,n.get('nt_num'),n.get('nt_dt'),'',n,-1 if t=='Credit note' else 1,'Unregistered note')
        for x in d.get('b2cs',[]):
            b2cs[month]=[round(a+b,2) for a,b in zip(b2cs.get(month,[0]*4),amounts(x))]
        for k in ('b2ba','b2cla','b2csa','cdnra','cdnura','expa','at','txpd'):
            if d.get(k): warn.append((month,k))
    return rows,b2cs,warn,sorted({M[(int(f[:2])-4)%12] for f in seen},key=M.index)

def key(no): return re.sub(r'[^A-Z0-9]','',str(no).upper()).lstrip('0')

def compare(paths,lines,gstin,fy,live=lambda l:True,journal=()):
    docs=[d for p in paths for d in load(p)]
    y=int(fy[:4])
    for d in docs:
        if d['gstin']!=gstin: raise ValueError(f"GSTR-1 JSON belongs to GSTIN {d['gstin']}, not {gstin}")
        mm,yy=int(str(d['fp'])[:2]),int(str(d['fp'])[2:])
        if (yy if mm>=4 else yy-1)!=y: raise ValueError(f"GSTR-1 JSON for {mm:02d}/{yy} is not in FY {fy}")
    rows,b2cs,warn,months=documents(docs)
    books={}
    for l in lines:
        if not live(l): continue
        k=(l[2],l[3],l[1],l[5],l[4])
        x=books.setdefault(k,dict(month=l[0],doc=l[2],no=l[3],date=l[1],gstin=l[5],party=l[4],v=[0.0]*4))
        x['v']=[round(a+b,2) for a,b in zip(x['v'],l[8:12])]
    books=list(books.values()); out=[]; used=set()
    def same(a,b): return all(abs(p-q)<=1 for p,q in zip(a,b))
    def find(r,test):
        hits=[i for i,b in enumerate(books) if i not in used and b['doc']==r['doc'] and b['gstin']==r['gstin'] and test(b)]
        hits.sort(key=lambda i:(books[i]['month']!=r['month'],not same(books[i]['v'],r['v'])))
        return hits[0] if hits else None
    def record(status,r=None,b=None):
        x=r or b; g=r['v'] if r else [0.0]*4; k=b['v'] if b else [0.0]*4
        out.append([status,x['month'],x['doc'],r['no'] if r else '',b['no'] if b else '',x['gstin'],b['party'] if b else '']+g+k+[round(p-q,2) for p,q in zip(g,k)])
    later=[]; taken=set()
    for r in rows:
        i=find(r,lambda b:key(b['no'])==key(r['no']))
        if i is None: later.append(r); continue
        used.add(i); b=books[i]
        record('Amount differs' if not same(r['v'],b['v']) else 'Reported in another month' if b['month']!=r['month'] else 'Matched',r,b)
    for r in later:
        i=find(r,lambda b:same(b['v'],r['v']))
        if i is None:
            j=next((n for n,x in enumerate(journal) if n not in taken and same(r['v'],x[5:9])),None)
            if j is None: record('In GSTR-1, not in books',r)
            else:
                taken.add(j); x=journal[j]
                record('Matched with a journal sale (by amount)',r,dict(month=x[0],doc=r['doc'],no=x[3],date=x[2],gstin=r['gstin'],party=x[4],v=x[5:9]))
        else: used.add(i); record('Number differs (matched by amount)',r,books[i])
    small={}
    for i,b in enumerate(books):
        if i in used or b['month'] not in months: continue
        if b['gstin']: record('In books, not in GSTR-1',b=b)
        else: small[b['month']]=[round(a+c,2) for a,c in zip(small.get(b['month'],[0]*4),b['v'])]
    for m in months:   # B2C is filed as a summary, so it can only be compared in total
        g=b2cs.get(m,[0]*4); k=small.get(m,[0]*4)
        if any(g) or any(k):
            out.append(['Matched' if same(g,k) else 'B2C total differs',m,'B2C summary','','','','All unregistered']+g+k+[round(p-q,2) for p,q in zip(g,k)])
    out.sort(key=lambda x:(M.index(x[1]),x[0].startswith('Matched'),str(x[3] or x[4])))
    return out,months,warn

def sheet(wb,out,months):
    ws=wb.create_sheet('Invoice_Match')
    note(ws,1,'Invoice-level check: filed GSTR-1 against books. Months checked: '+', '.join(months),12,True)
    put(ws,2,['Result','Month','Document','Number in GSTR-1','Number in books','Customer GSTIN','Party']+[f'{s} {h}' for s in ('GSTR-1','Books','Difference') for h in ('Taxable','IGST','CGST','SGST')],'h')
    for i,x in enumerate(out,3): put(ws,i,x)
    widths(ws,[34,8,13,18,18,20,36]+[14]*12); ws.freeze_panes='B3'
