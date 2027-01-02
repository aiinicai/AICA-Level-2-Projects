"""Read a Tally Day Book XML (and optionally a Masters XML) and write the registers and ITC ledgers in the
same layout as Tally's Excel exports, so that one export replaces them all. Either file may be zipped."""
import codecs, collections, gzip, io, os, re, zipfile, datetime as dt
import xml.etree.ElementTree as ET
import openpyxl

BAD_REF=re.compile(r'&#(?:x0*(?:[0-8bBcCeEfF]|1[0-9a-fA-F])|0*(?:[0-8]|1[124-9]|2\d|3[01]));')
BAD_CHR=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')
# voucher types that are not books of account, whatever they carry
OUTSIDE=('proforma','performa','praforma','quotation','estimate','order','memo','delivery','receipt note','reversing')

def stream(path):
    """The XML as decoded pieces, whether plain or zipped, UTF-16 or UTF-8"""
    if zipfile.is_zipfile(path):
        z=zipfile.ZipFile(path); names=[n for n in z.namelist() if n.lower().endswith('.xml')]
        if len(names)!=1: raise ValueError('The ZIP file must contain exactly one XML file')
        h=z.open(names[0])
    else:
        h=open(path,'rb'); magic=h.read(4)
        if magic==b'Rar!': raise ValueError('RAR files cannot be read. Choose the XML file itself: no compression is needed.')
        h.seek(0)
        if magic[:2]==b'\x1f\x8b': h.close(); h=gzip.open(path,'rb')
    with h:
        first=h.read(1<<20)
        dec=codecs.getincrementaldecoder('utf-16' if first[:2] in (b'\xff\xfe',b'\xfe\xff') else 'utf-8-sig')('replace')
        while first:
            yield dec.decode(first)
            first=h.read(1<<22)

def objects(path,tags):
    """Each <VOUCHER>, <LEDGER> ... element, one at a time, so that a large file fits in memory"""
    start=re.compile(r'<(%s)(?=[ >])[^>]*?(/?)>'%'|'.join(tags)); buf=''
    for piece in stream(path):
        buf+=piece; pos=0
        while True:
            m=start.search(buf,pos)
            if not m: pos=max(pos,len(buf)-400); break
            if m[2]: pos=m.end(); continue
            end=buf.find(f'</{m[1]}>',m.end())
            if end<0: pos=m.start(); break
            end+=len(m[1])+3
            text=BAD_CHR.sub('',BAD_REF.sub('',buf[m.start():end]))
            yield m[1],ET.fromstring(re.sub(r'<(/?)(\w+):',r'<\1\2_',text)); pos=end
        buf=buf[pos:]

def amount(t):
    m=re.search(r'-?\d+(?:\.\d+)?',str(t or '').replace(',',''))
    return float(m[0]) if m else 0.0

def clean(s):
    """Tally names can carry stray line breaks; one name must always read the same"""
    return ' '.join((s or '').split())

def base_type(name,parents):
    seen=set(); n=name
    while True:
        low=n.lower()
        if any(w in low for w in OUTSIDE): return 'outside'
        for k,word in (('Credit Note','credit note'),('Debit Note','debit note'),('Purchase','purchase'),('Sales','sales'),('Journal','journal'),('Payment','payment'),('Receipt','receipt'),('Contra','contra')):
            if low==word: return k
        p=parents.get(n)
        if not p or p==n or n in seen: break
        seen.add(n); n=p
    low=name.lower()
    for k in ('Credit Note','Debit Note','Purchase','Sales','Journal','Payment','Receipt','Contra'):
        if k.lower() in low: return k
    # a company's own name such as "Tax Invoice GST", when the Masters XML does not say what it is
    if 'invoice' in low and not any(w in low for w in ('purch','supplier','inward','vendor','expense')): return 'Sales'
    return 'unknown'

def read(daybook,master=None):
    parents={}; ledgers={}; vouchers=[]; company=''
    def master_(tag,o):
        if tag=='VOUCHERTYPE': parents[clean(o.get('NAME'))]=clean(o.findtext('PARENT'))
        elif tag=='LEDGER' and o.get('NAME'):
            g=(o.findtext('PARTYGSTIN') or o.findtext('.//GSTIN') or '').strip().upper()
            ledgers[clean(o.get('NAME'))]=dict(group=clean(o.findtext('PARENT')),opening=amount(o.findtext('OPENINGBALANCE')),gstin=g if len(g)==15 else '')
    if master:
        for tag,o in objects(master,['LEDGER','VOUCHERTYPE']): master_(tag,o)
    m=re.search(r'<SVCURRENTCOMPANY>([^<]*)<',next(stream(daybook),''))
    company=m[1] if m else ''
    for tag,v in objects(daybook,['VOUCHER','LEDGER','VOUCHERTYPE']):
        if tag!='VOUCHER': master_(tag,v); continue
        lines=[]
        def take(e):
            n=clean(e.findtext('LEDGERNAME')); a=e.findtext('AMOUNT')
            if n and a: lines.append((n,amount(a)))       # credit positive, debit negative
        for e in v:
            if e.tag in ('LEDGERENTRIES.LIST','ALLLEDGERENTRIES.LIST'): take(e)
            elif e.tag in ('ALLINVENTORYENTRIES.LIST','INVENTORYENTRIES.LIST','INVENTORYENTRIESIN.LIST','INVENTORYENTRIESOUT.LIST'):
                for a in e.findall('ACCOUNTINGALLOCATIONS.LIST'): take(a)
        d=v.findtext('DATE')
        if not d: continue
        vouchers.append(dict(date=dt.datetime.strptime(d,'%Y%m%d'),type=clean(v.findtext('VOUCHERTYPENAME') or v.get('VCHTYPE')),
            no=(v.findtext('VOUCHERNUMBER') or '').strip(),party=clean(v.findtext('PARTYLEDGERNAME') or v.findtext('PARTYNAME')),
            gstin=(v.findtext('PARTYGSTIN') or '').strip(),ref=clean(v.findtext('REFERENCE')),refdate=(v.findtext('REFERENCEDATE') or '').strip(),own=(v.findtext('CMPGSTIN') or '').strip(),
            out=v.findtext('ISCANCELLED')=='Yes' or v.findtext('ISOPTIONAL')=='Yes' or v.findtext('ISDELETED')=='Yes',lines=lines))
    if not vouchers: raise ValueError('No vouchers found. Export the Day Book in XML (Data Interchange) format.')
    for v in vouchers: v['base']=base_type(v['type'],parents)
    return dict(company=company,ledgers=ledgers,vouchers=vouchers)

# ---------- writing the same layouts as Tally's Excel exports ----------
def book(rows,path):
    wb=openpyxl.Workbook(write_only=True); ws=wb.create_sheet('Sheet1')
    for r in rows: ws.append(r)
    wb.save(path); return path

def register(vs,kind,company,sign,path):
    """sign +1: a credit is shown as positive (sales, debit note); -1: a debit is positive (purchase, credit note)"""
    out=[]; cols={}
    for v in vs:
        led=collections.OrderedDict(); party=0.0
        for n,a in v['lines']:
            if n==v['party']: party+=a
            else: led[n]=round(led.get(n,0)+sign*a,2); cols[n]=1
        name=v['party'] or (v['lines'][0][0] if v['lines'] else '')
        out.append((v,name,led,round(-sign*party,2) if party else round(sum(led.values()),2)))
    cols=list(cols)
    rows=[[company],[kind],['Date','Particulars','Voucher Type','Voucher No.','GSTIN/UIN','Gross Total']+cols]
    for v,name,led,gross in out: rows.append([v['date'],name,v['type'],v['no'],v['gstin'],gross]+[led.get(c) for c in cols])
    rows.append([None,'Grand Total',None,None,None,round(sum(x[3] for x in out),2)]+[None]*len(cols))
    return book(rows,path)

def journal(vs,company,path,gstins={}):
    rows=[[company],['Journal Register'],['Date','Particulars',None,None,'Vch Type','Vch No.','Debit','Credit','GSTIN/UIN']]
    for v in vs:
        for i,(n,a) in enumerate(v['lines']):
            rows.append([v['date'] if i==0 else None,n,None,None,v['type'] if i==0 else None,v['no'] if i==0 else None,-a if a<0 else None,a if a>0 else None,
                (v['gstin'] if n==v['party'] and v['gstin'] else gstins.get(n)) or None])
    return book(rows,path)

def itc_ledgers(data,names,company,path):
    lines=collections.defaultdict(list)
    for v in data:
        for n in {n for n,_ in v['lines']}&set(names): lines[n].append(v)
    rows=[[company]]
    for n,opening in names.items():          # opening is debit-positive
        rows+=[['Ledger:',n],['Date',None,'Particulars',None,None,'Vch Type','Vch No.','Debit','Credit']]
        year=lines[n][0]['date'] if lines[n] else dt.datetime(2000,4,1)
        if opening: rows.append([year,None,'Opening Balance',None,None,None,None,opening if opening>0 else None,-opening if opening<0 else None])
        net=opening
        for v in lines[n]:
            a=sum(x for m,x in v['lines'] if m==n); net-=a
            rows.append([v['date'],None,'(as per details)',None,None,v['base'] if v['base']!='unknown' else v['type'],v['no'],round(-a,2) if a<0 else 0,round(a,2) if a>0 else 0])
            for m,x in v['lines']:
                if m!=n: rows.append([None,None,m,None,None,None,None,-x if x<0 else None,x if x>0 else None])
        net=round(net,2)
        rows.append([None,None,'Closing Balance',None,None,None,None,-net if net<0 else None,net if net>0 else None])
    return book(rows,path)

def bills(vouchers,is_itc):
    """One record for each voucher that carries input tax, with the supplier's own number. Set-off entries are not bills."""
    out=[]
    for v in vouchers:
        tax={'IGST':0.0,'CGST':0.0,'SGST':0.0}; setoff=False
        for n,a in v['lines']:
            if re.search(r'output',n,re.I): setoff=True
            h=next((h for h in tax if h in n.upper()),None)
            if h and is_itc(n): tax[h]-=a
        if setoff or not any(abs(x)>0.005 for x in tax.values()): continue
        when=dt.datetime.strptime(v['refdate'],'%Y%m%d') if re.fullmatch(r'\d{8}',v['refdate']) else v['date']
        out.append(dict(gstin=v['gstin'].upper(),name=v['party'],no=v['ref'] or v['no'],date=when,booked=v['date'],voucher=f"{v['type']} {v['no']} dt {v['date']:%d-%m-%Y}",tax=[tax['IGST'],tax['CGST'],tax['SGST']]))
    return out

def convert(daybook,master,folder,gstin,name,fy,is_itc,collect=None):
    """-> ({slot: file written}, [(item, details) for the Review sheet]). is_itc(ledger) says which ledgers the ITC working needs."""
    d=read(daybook,master); y=int(fy[:4]); start,end=dt.datetime(y,4,1),dt.datetime(y+1,3,31,23,59)
    own=collections.Counter(v['own'] for v in d['vouchers'] if v['own'])
    if own and gstin not in own: raise ValueError(f'The Day Book belongs to GSTIN {own.most_common(1)[0][0]}, but the returns are of {gstin}')
    info=[]; use=[]
    outside=collections.Counter(); unknown=collections.Counter(); skipped=other=year=0
    for v in d['vouchers']:
        if v['out']: skipped+=1
        elif not start<=v['date']<=end: year+=1
        elif v['own'] and v['own']!=gstin: other+=1
        elif v['base']=='outside': outside[v['type']]+=1
        else:
            if v['base']=='unknown': unknown[v['type']]+=1
            use.append(v)
    if not use: raise ValueError(f'The Day Book has no vouchers for FY {fy}')
    unbalanced=[v for v in use if abs(sum(a for _,a in v['lines']))>1]
    info.append(('Vouchers read',f"{len(use):,} used from {len(d['vouchers']):,}. Left out: {skipped:,} cancelled or optional, {year:,} outside FY {fy}, {other:,} of another GSTIN, {sum(outside.values()):,} not books of account."))
    if outside: info.append(('Not books of account',', '.join(f'{k}: {n}' for k,n in outside.items())+'. Check that these are not accounting entries.'))
    guessed=collections.Counter(v['type'] for v in use if v['base']=='sales' and v['type'] not in parents and 'sales' not in v['type'].lower() and 'invoice' in v['type'].lower())
    if guessed: info.append(('Treated as sales by name',', '.join(f'{k}: {n}' for k,n in guessed.items())+'. Confirm. Choose the Masters XML with all masters so that voucher types are read from Tally.'))
    if unknown: info.append(('Unknown voucher type',', '.join(f'{k}: {n}' for k,n in unknown.items())+'. Not put in any register. Export the Masters XML as well.'))
    if unbalanced: info.append(('Voucher does not balance',f"{len(unbalanced)} voucher(s), such as {unbalanced[0]['type']} {unbalanced[0]['no']}. Figures may be incomplete."))
    months={v['date'].month for v in use}
    if len(months)<12: info.append(('Months in the Day Book',f'Only {len(months)} of 12 months have entries. Check the period of the export.'))
    if collect is not None: collect.extend(bills(use,is_itc))
    by=collections.defaultdict(list)
    for v in use: by[v['base']].append(v)
    os.makedirs(folder,exist_ok=True); f=lambda n:os.path.join(folder,n+'.xlsx'); paths={}
    for slot,base,kind,sign in (('sales','Sales','Sales Register',1),('creditnotes','Credit Note','Credit Note Register',-1),('debitnotes','Debit Note','Debit Note Register',1),('purchase','Purchase','Purchase Register',-1)):
        if by[base]: paths[slot]=register(by[base],kind,name,sign,f(slot))
    if by['Journal']: paths['journal']=journal(by['Journal'],name,f('journal'),{n:l.get('gstin') for n,l in d['ledgers'].items()})
    used={n for v in use for n,_ in v['lines']}
    wanted={n:-d['ledgers'].get(n,{}).get('opening',0.0) for n in sorted(used|set(d['ledgers'])) if is_itc(n) and (n in used or d['ledgers'].get(n,{}).get('opening'))}
    if wanted: paths['ledgers']=itc_ledgers(use,wanted,name,f('ledgers'))
    if not d['ledgers']: info.append(('Ledger masters missing','Opening balances are taken as nil. Add the Masters XML.'))
    return paths,info
