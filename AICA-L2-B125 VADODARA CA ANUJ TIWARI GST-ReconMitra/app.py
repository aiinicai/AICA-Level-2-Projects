"""GST reconciliation tool. Runs only on this computer: http://127.0.0.1"""
import openpyxl
from openpyxl.styles import Alignment
from fill_values import fill
import atexit, copy, hashlib, base64, json, os, re, secrets, shutil, tempfile, threading, traceback, webbrowser, datetime as dt
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import sales_reco as S, itc_reco as I
import gstr1_json as GJ, annual as A, ainote, tally_xml as TX, bills8a as B8, highlight
LAST={}   # last result of each reconciliation, for the Ask AI page
ASK={}    # codes of the last masked text, to restore the reply

HERE=os.path.dirname(os.path.abspath(__file__)); OUT=os.path.join(HERE,'Output'); MAPS=os.path.join(HERE,'Saved mappings')
TOKEN=secrets.token_urlsafe(16); LOCK=threading.Lock()
NEED={'sales':['gstr1','gstr3b','monthwise','sales'],'itc':['gstr3b','monthwise','ledgers','purchase']}
LABEL={'gstr1':'Annual GSTR-1','gstr3b':'Annual GSTR-3B','monthwise':'Month-wise GSTR-3B','sales':'Sales register','ledgers':'ITC ledgers','purchase':'Purchase register'}

def save_files(files,d):
    paths={}
    for slot,f in files.items():
        if not re.fullmatch(r'[a-z0-9]+',slot): raise ValueError('Bad file slot')
        sub=os.path.join(d,slot); os.mkdir(sub)
        name=re.sub(r'[^\w .()-]','_',os.path.basename(f['name']))
        p=os.path.join(sub,name)
        with open(p,'wb') as h: h.write(base64.b64decode(f['data']))
        paths[slot]=p
    return paths

BOX={**LABEL,'gstr1m':'Month-wise GSTR-1','creditnotes':'Credit note register','debitnotes':'Debit note register','journal':'Journal register','daybook':'Day Book XML','master':'Masters XML','gstr1json':'GSTR-1 JSON','a8cy':'Table 8A (this year)','a8py':'Table 8A (previous year)'}
def check_boxes(p):
    """Read every file on its own first, so that a problem names the box and the file"""
    def journal_(f):
        if not any(r and r[0]=='Date' and 'Debit' in r and 'Credit' in r for r in I.rows_of(f)):
            raise ValueError('This is not a Journal Register with Debit and Credit columns. Export it in Detailed view.')
    def ledgers(f):
        if not I.read_ledgers(f): raise ValueError('No "Ledger:" sections found. Export the ITC ledgers in the normal ledger view.')
    readers=dict(daybook=lambda f:None,master=lambda f:None,gstr1=S.read_gstr1,gstr3b=S.read_3b,monthwise=S.read_monthwise,gstr1m=S.read_gstr1_monthwise,sales=S.read_register,
        purchase=S.read_register,creditnotes=S.read_register,debitnotes=S.read_register,ledgers=ledgers,journal=journal_,gstr1json=GJ.load,a8cy=B8.read,a8py=B8.read)
    for slot,path in p.items():
        slot=re.sub(r'^gstr1json\d+$','gstr1json',slot)
        try: readers[slot](path)
        except Exception as e:
            why=str(e) if isinstance(e,ValueError) and 'could not convert' not in str(e) else 'The layout is not what this box expects. Check that the right file is selected.'
            raise ValueError(f'{BOX[slot]} box, file "{os.path.basename(path)}": {why}')

CONV={}; CONV_LOCK=threading.Lock()   # the converted Day Book is kept while the tool is open
CACHE=tempfile.mkdtemp(prefix='reconmitra_'); atexit.register(shutil.rmtree,CACHE,True)
def digest(path):
    h=hashlib.sha256()
    if path:
        with open(path,'rb') as f:
            for piece in iter(lambda:f.read(1<<22),b''): h.update(piece)
    return h.hexdigest()
def converted(p,folder,gstin,name,fy,old,books):
    """TX.convert, run again only when the files, or the ledgers marked as input tax, have changed"""
    itc=lambda n:(old.get(n) or I.role(n)) in ('Input tax','Pending ITC')
    changed=tuple(sorted((n,itc(n)) for n in old if itc(n)!=(I.role(n) in ('Input tax','Pending ITC'))))
    key=(digest(p['daybook']),digest(p.get('master')),gstin,name,fy,changed)
    with CONV_LOCK:
        if key not in CONV:
            keep=tempfile.mkdtemp(dir=CACHE); bills=[]
            paths,info=TX.convert(p['daybook'],p.get('master'),keep,gstin,name,fy,itc,bills)
            CONV.clear(); CONV[key]=(paths,info,bills)   # one client at a time is enough
        paths,info,bills=CONV[key]
        os.makedirs(folder,exist_ok=True)
        if books is not None: books.extend(copy.deepcopy(bills))
        return {k:shutil.copy(v,folder) for k,v in paths.items()},list(info)
def from_daybook(mod,p,d,flags,books=None):
    """Make the registers out of a Day Book XML. A register chosen by the user is kept in place of the made one."""
    if 'gstr3b' not in p: raise ValueError('Please choose: Annual GSTR-3B')
    try:
        t=S.pdf_text(p['gstr3b']); gstin=re.search(r'GSTIN\s+(\w{15})',t).group(1); fy=re.search(r'Financial [Yy]ear\s+(\d{4}-\d{2})',t).group(1)
        name=re.search(r'Legal Name of the Registered Person\s+(.+)',t).group(1).strip()
    except Exception: raise ValueError('Annual GSTR-3B box: this PDF is not the annual summary this box expects.')
    old=saved('itc',gstin); I.OVERRIDE.clear()
    try: paths,info=converted(p,os.path.join(d,'conv'),gstin,name,fy,old,books)
    except ValueError as e: raise ValueError(f'Day Book box: {e}')
    except Exception as e: raise ValueError(f'Day Book box: the XML could not be read. Export the Day Book again in XML format. ({type(e).__name__}: {e})')
    mine=('sales','creditnotes','debitnotes','journal') if mod=='sales' else ('ledgers','purchase','journal','creditnotes','debitnotes')
    for k in mine:
        if k in paths: p.setdefault(k,paths[k])
    for k,flag in (('creditnotes','nocn'),('debitnotes','nodn')): flags[flag]=k not in p
    lack=[w for k,w in (('sales','sales'),) if mod=='sales' and k not in p]+[w for k,w in (('purchase','purchase'),('ledgers','input tax ledger')) if mod=='itc' and k not in p]
    if lack:      # say what the Day Book did hold, so that the reason can be seen
        raise ValueError(f"Day Book box: no {' or '.join(lack)} entries were found for FY {fy}. {' '.join(f'{a}: {b}' for a,b in info)} "
            "Check that the Day Book was exported for 1 April to 31 March, and choose the Masters XML (all masters) as well.")
    return [('Day Book',a,b) for a,b in info]

def map_file(mod,gstin): return os.path.join(MAPS,f'{gstin}_{mod}.json')
def saved(mod,gstin):
    try:
        with open(map_file(mod,gstin),encoding='utf-8') as h: return json.load(h)
    except (OSError,ValueError): return {}

def scan(mod,p):
    """Ledgers to be confirmed, with saved choices first and suggestions for new ones"""
    S.OVERRIDE.clear(); I.OVERRIDE.clear()
    if mod=='sales':
        g1=S.read_gstr1(p['gstr1']); gstin=g1['gstin']; names=[]; insales=set(); seen={}
        old=saved(mod,gstin); itc=saved('itc',gstin)
        for k in ('sales','creditnotes','debitnotes'):
            if k not in p: continue
            reg=S.read_register(p[k])
            if not S.same_company(reg['company'],g1['name']): continue
            for v in reg['rows']:
                own=[n for n in v['led'] if not S.taxhead(n)]; names+=own
                if k=='sales': insales.update(own)
                for n in own:
                    seen.setdefault(n,set()).update(S.tax_side(x,itc,()) for x in v['led'])
        fromj=set()
        if 'journal' in p:
            cat=lambda n: old.get(n) or (S.suggest(n) if n in insales else None)
            for v in S.journal_sales(S.read_journal(p['journal']),cat,itc,insales|set(old)):
                for n,d,c in v['lines']:
                    if not S.taxhead(n) and n not in names and c>d: names.append(n); fromj.add(n)
        def guess(n):
            if n in fromj: return 'Sale of capital asset' if S.ASSET.search(n) else 'Taxable' if re.search(r'sale',n,re.I) else ''
            if n in insales: return S.suggest(n)
            if re.search(r'purchase|expense',n,re.I) or ('in' in seen.get(n,()) and 'out' not in seen[n]): return S.OTHER
            if 'out' in seen.get(n,()) or re.search(r'sale',n,re.I): return S.suggest(n)
            return ''   # nothing to go by: the user has to choose
        choices=S.CATS
    else:
        gstin=re.search(r'GSTIN\s+(\w{15})',S.pdf_text(p['gstr3b'])).group(1); led=I.read_ledgers(p['ledgers'])
        old=saved(mod,gstin); I.OVERRIDE.update(old)
        names=list(led)
        for n,l in led.items():
            if I.role(n)=='Input tax':
                for e in l['entries']:
                    if e['vtype']!='Purchase': names+=e['counter']
        I.OVERRIDE.clear(); guess=I.role; choices=I.ROLES
    names=list(dict.fromkeys(names))
    for n in old:
        if n not in names: names.append(n)
    return dict(gstin=gstin,choices=choices,ledgers=[dict(name=n,role=old.get(n) or guess(n),new=n not in old) for n in names])

def load(name):
    try:
        with open(os.path.join(MAPS,name),encoding='utf-8') as h: return json.load(h)
    except (OSError,ValueError): return {}
def store(name,value):
    os.makedirs(MAPS,exist_ok=True)
    with open(os.path.join(MAPS,name),'w',encoding='utf-8') as h: json.dump(value,h,indent=1)

def add_remarks(path,review,notes):
    wb=openpyxl.load_workbook(path); ws=wb['Review']
    S.put(ws,1,['Point','Item','Details (as at the time of generation)','Status','Your remarks'],'h')
    for i,x in enumerate(review,2):
        st,rm=notes.get(x[0]+'|'+x[1],['Open',''])
        S.put(ws,i,list(x)+[st,rm]); ws.cell(i,3).alignment=ws.cell(i,5).alignment=Alignment(wrap_text=True,vertical='top')
    S.widths(ws,[30,28,90,12,50]); highlight.apply(wb); wb.save(path); fill(path)

def run(mod,p,mapping,flags,corrections=None,remarks=None,cross=None,extra=(),books=()):
    jsons=[p[k] for k in sorted(p) if k.startswith('gstr1json')]
    S.OVERRIDE.clear(); I.OVERRIDE.clear()
    empty=[n for n,c in mapping.items() if not c]
    if empty: raise ValueError('Choose a category for: '+', '.join(empty))
    (S.OVERRIDE if mod=='sales' else I.OVERRIDE).update(mapping)
    os.makedirs(OUT,exist_ok=True); tmp=os.path.join(os.path.dirname(os.path.dirname(next(iter(p.values())))),'out.xlsx')
    nocn=bool(flags.get('nocn')); nodn=bool(flags.get('nodn'))
    notes=[p[k] for k in ('creditnotes','debitnotes') if k in p]
    M=S.M; rate_items=[]
    ident=S.read_3b(p['gstr3b']); tag=f"{ident['gstin']}_{ident['fy']}_{mod}"
    corrections=load(tag+'_rates.json') if corrections is None else corrections
    remarks={**load(tag+'_remarks.json'),**(remarks or {})}
    if mod=='sales':
        review,lines,d=S.build(p['gstr1'],p['gstr3b'],p['monthwise'],[p['sales']]+notes,tmp,nocn,nodn,True,p.get('gstr1m'),corrections,saved('itc',ident['gstin']),p.get('journal'),jsons)
        rate_items=d['items']
        g,b,mw=d['g1'],d['b3'],d['mw']; gstin,fy=g['gstin'],g['fy']
        keys=('taxable','igst','cgst','sgst')
        diff=[g[k]-b[k] for k in keys]+[g['nil']-b['nil']]
        ok=max(abs(x) for x in diff)<=1
        live=[l for l in lines if mapping.get(l[6]) not in ('Ignore (not turnover)',S.OTHER)]
        add=lambda rows:[sum(l[i] for l in rows) for i in (8,9,10,11)]
        head=['','Taxable','IGST','CGST','SGST']
        books=add(live); three=[sum(mw[m][i] for m in M) for i in range(4)]
        jr=[sum(x[5+i] for x in d['jrows']) for i in range(4)]
        change=[0.0]+[sum(c[7+i]-c[4+i] for c in d['changes']) for i in range(3)]
        tables=[('Annual GSTR-1 vs GSTR-3B',head,[['GSTR-1']+[g[k] for k in keys],['GSTR-3B']+[b[k] for k in keys],['Difference']+diff[:4]]),
          ('Sales as per books vs GSTR-3B',head,[['As booked in registers']+[x-y for x,y in zip(books,change)],['Add: rate corrections']+change,['Sales as per books']+books]+([['Add: sales from journal']+jr] if d['jrows'] else [])+[['GSTR-3B']+three,['3B less books']+[x-y-z for x,y,z in zip(three,books,jr)]]),
          ('GSTR-3B less books, month-wise',head,[[m]+[mw[m][i]-add([l for l in live if l[0]==m])[i]-sum(x[5+i] for x in d['jrows'] if x[0]==m) for i in range(4)] for m in M]+[['Year']+[three[i]-books[i]-jr[i] for i in range(4)]])]
        rate_table=('Turnover level 3: rate-wise sales as per books',['Rate %']+head[1:],[[str(r)]+add([l for l in live if l[7]==r]) for r in sorted({l[7] for l in live},key=str)]+[['Total']+books])
        total=lambda rows:[round(sum(x[i] for x in rows),2) for i in range(4)]
        level1=[]; monthly=[]; none=['']*4
        for label,cats,b3_,bk_ in d['cats']:
            t3,tb=b['cats'].get(next(k for l,k,_ in S.CAT31 if l==label),[0.0]*4),total(bk_)
            level1.append([label]+none)
            level1+=[['.... '+c]+add([l for l in live if S.suggest(l[6])==c]) for c in cats]
            if label.startswith('3.1(a)') and d['jrows']: level1.append(['.... Sales from journal']+jr)
            level1+=[['Books total']+tb,['As per GSTR-3B']+t3,['Difference (3B less books)']+[x-y for x,y in zip(t3,tb)]]
            for i,m in enumerate(M):
                diff_=[round(x-y,2) for x,y in zip(b3_[i],bk_[i])]
                if max(map(abs,diff_))>1: monthly.append([m,label]+diff_)
        tables+=[('Turnover level 1: nature of supply, books vs GSTR-3B table 3.1',['Particulars']+head[1:],level1),
            ('Level 1 differences by month (3B less books)',['Month','Category']+head[1:],monthly or [['All months','All categories agree',0,0,0,0]])]
        pending=d['pending']
        if pending: tables=tables[:1]   # no comparison with 3B until every rate is settled
        if d['gm']:
            gm=d['gm']['data']
            tables.insert(1,('GSTR-1 less GSTR-3B, month-wise',head,[[m]+[gm[m][i]-mw[m][i] for i in range(4)] for m in M]))
        kinds={}; notes5={}
        for l in live:
            cat=mapping.get(l[6]) or S.suggest(l[6])
            kinds.setdefault(S.g9_table(cat,l[2],l[5]),[]).append(l)
            if l[2]!='Invoice' and cat in S.NO_TAX:
                part={'5A':'zero','5B':'zero','5C':'rcm'}.get(S.NO_TAX[cat],'exempt'); notes5[part]=round(notes5.get(part,0)+l[8],2)
        rows9=[]; val={k:add(v) for k,v in kinds.items()}
        for x in d['jrows']:      # asset sales with GST: 4B if the buyer has a GSTIN, else 4A
            if x[9]: val[x[9]]=[p_+q for p_,q in zip(val.get(x[9],[0]*4),x[5:9])]
        other=[sum(x[5+i] for x in d['jrows'] if not x[9]) for i in range(4)]
        for row_ in S.G9:
            if row_[0]: rows9.append([f'{row_[0]}  {row_[1]}']+val.get(row_[0],add([])))
            else: rows9.append([row_[1]]+[round(sum(x),2) for x in zip(*[val.get(k,add([])) for k in row_[2]])])
        title='Turnover level 2: GSTR-9 Tables 4 and 5, books vs annual GSTR-1'
        if d['level2'] and not pending:      # same layout as level 1
            index={row_[0]:v[1:] for row_,v in zip(S.G9,rows9) if row_[0]}; name={row_[0]:row_[1] for row_ in S.G9 if row_[0]}
            level2=[]; g1_total=[0.0]*4
            for label,g1_,codes in d['level2']:
                g1_total=[x+y for x,y in zip(g1_total,g1_)]
                bk2=total([index[c] for c in codes]) if codes else [0.0]*4
                if not (any(g1_) or any(bk2)): continue
                level2.append([label]+none)
                level2+=[[f'.... {c} {name[c]}']+index[c] for c in codes]
                level2+=[['Books total']+bk2,['As per GSTR-1']+g1_,['Difference (GSTR-1 less books)']+[x-y for x,y in zip(g1_,bk2)]]
            all_books=[x+y for x,y in zip(books,jr)]
            level2.append(['Total turnover']+none)
            if any(other): level2.append(['.... Other sales from journal (reconciling item)']+other)
            level2+=[['Books total']+all_books,['As per GSTR-1']+g1_total,['Difference (GSTR-1 less books)']+[x-y for x,y in zip(g1_total,all_books)]]
            tables.append((title,['Particulars']+head[1:],level2))
        else:
            tables.append(('Turnover level 2: B2B, B2C, exports, exempt and notes as per books (GSTR-9 Tables 4 and 5)',head,rows9+[['Net turnover']+[x+y for x,y in zip(books,jr)]]))
        tables.append(rate_table)
        status='GSTR-1 and 3B agree' if ok else 'Month-wise comparison required'
        if d['gm']:
            short=[g[k]-sum(d['gm']['data'][m][i] for m in M) for i,k in enumerate(keys)]
            if max(abs(x) for x in short)>2: status+=f'. The month-wise GSTR-1 file does not add up to the annual GSTR-1 (short by taxable {short[0]:,.2f}), so some monthly differences may be from the file itself'
        if d['match']:
            bad=sum(1 for x in d['match'][0] if not x[0].startswith('Matched'))
            status+=f". Invoice check for {', '.join(d['match'][1])}: {bad} difference(s)"
            tables.append(('Invoice-level check: differences',['Result','Month','Number','Party','GSTR-1 taxable','Books taxable','GSTR-1 tax','Books tax'],
                [[x[0],x[1],str(x[3] or x[4] or x[2]),str(x[6] or x[5]),x[7],x[11],sum(x[8:11]),sum(x[12:15])] for x in d['match'][0] if not x[0].startswith('Matched')]))
        elif not ok: status+='. Attach the filed GSTR-1 JSON of the months that differ for an invoice-level check.'
        if d['jrows']:
            tables.append(('Sales taken from the Journal Register',['Month','Type','Voucher','Ledger','Taxable','IGST','CGST','SGST','GSTR-9 table','Buyer GSTIN'],[[x[0],x[1],x[3],x[4]]+x[5:] for x in d['jrows']]))
        grp={k:v for k,v in val.items() if k}
        rates={}
        for l in live: rates.setdefault(str(l[7]),[]).append(l)
        for x in d['jrows']:
            t_=sum(x[6:9])/x[5]*100 if x[5] else 0; near=min(S.RATES,key=lambda v:abs(v-t_))
            rates.setdefault(str(near if abs(near-t_)<=0.05 else 'Review'),[]).append([None]*8+x[5:9])
        summary=dict(name=g['name'],gstin=gstin,fy=fy,turnover=grp,notes5=notes5,rates=[[k if k=='Review' else float(k),add(v)] for k,v in sorted(rates.items(),key=lambda kv:(kv[0]=='Review',0 if kv[0]=='Review' else float(kv[0])))],
            journal=[round(x,2) for x in other],liability=[b[k]+b['rcm'][i+1] for i,k in enumerate(('igst','cgst','sgst'))],rcm3b=b['rcm'],itc3b=b['itc'],payment=S.read_payment(p['monthwise']),pending=d['pending'],
            returns=[b['taxable']+b['rcm'][0]]+[b[k]+b['rcm'][i+1] for i,k in enumerate(('igst','cgst','sgst'))],
            asset=round(sum(x[5] for x in d['jrows'] if x[1]=='Sale of capital asset')+sum(l[8] for l in live if (mapping.get(l[6]) or S.suggest(l[6]))=='Sale of capital asset'),2))
        names=[g['name']]+[l[4] for l in lines]+[x[6] for x in (d['match'] or [[]])[0]]+[x[3] for x in d['notes']]
        if pending: status+=f'. Books are not yet compared with 3B: enter the rate for {pending} invoice(s) below.'; ok=False
    else:
        bills=None
        if 'a8cy' in p or 'a8py' in p:
            if books:
                if 'a8cy' not in p: raise ValueError('Please choose Table 8A for this year as well')
                bills=B8.match(books,B8.read(p['a8cy']),B8.read(p['a8py']) if 'a8py' in p else [],S.read_3b(p['gstr3b'])['fy'])
            else: extra=list(extra)+[('Bill matching not done','Table 8A','Bill matching needs the Day Book XML, which has the supplier bill numbers. Choose "Day Book XML" at the top of the screen.')]
        review,_,d=I.build(p['monthwise'],p['gstr3b'],p['ledgers'],p['purchase'],p.get('journal'),tmp,notes,nocn,nodn,True,saved('sales',ident['gstin']),
            None if cross=='reset' else cross if cross is not None else load(tag+'_crossyear.json').get('rows'),
            None if bills is None else lambda wb,review:B8.sheets(wb,bills,'a8py' in p))
        pb,bk,gstin,fy=d['pb'],d['books'],d['gstin'],d['fy']; H=['IGST','CGST','SGST']
        diff=lambda i:[pb['4A(5)'][h][i]-bk[h][i] for h in H]
        n=sum(1 for i in range(12) if max(abs(x) for x in diff(i))>1)
        tot=lambda t:[sum(t[h]) for h in H]
        tables=[]
        NONE={h:[0.0]*12 for h in H}
        net3=lambda h,i:sum(pb.get(k,NONE)[h][i] for k in ('4A(1)','4A(2)','4A(3)','4A(4)','4A(5)'))-pb.get('4B(1)',NONE)[h][i]-pb.get('4B(2)',NONE)[h][i]
        netb=lambda h,i:bk[h][i]-d['reversed'][h][i]
        T3=[sum(net3(h,i) for i in range(12)) for h in H]; TB=[sum(netb(h,i) for i in range(12)) for h in H]
        nd=sum(1 for i in range(12) if max(abs(net3(h,i)-netb(h,i)) for h in H)>1)
        line=lambda k:[sum(pb.get(k,NONE)[h]) for h in H]
        tables.append(('Net ITC: GSTR-3B table 4C vs books',['','IGST','CGST','SGST'],[['4A(5) all other ITC']+line('4A(5)'),
            ['Add: import, reverse charge and ISD, 4A(1) to (4)']+[sum(line(k)[j] for k in ('4A(1)','4A(2)','4A(3)','4A(4)')) for j in range(3)],
            ['Less: reversals 4B(1) and 4B(2)']+[-(line('4B(1)')[j]+line('4B(2)')[j]) for j in range(3)],
            ['GSTR-3B net ITC']+T3,['Books net ITC']+TB,['Difference']+[a-b for a,b in zip(T3,TB)]]))
        tables.append(('Net 4C less books, month-wise',['Month','IGST','CGST','SGST'],[[m]+[net3(h,i)-netb(h,i) for h in H] for i,m in enumerate(M)]))
        if bills is not None:
            tables.append(('Supplier bills: books against Table 8A',B8.SUMHEAD,[[x[0],str(int(x[1])),*x[2:]] for x in B8.summary(bills)]))
            for title,pick,side in (("Last year's credit taken this year (candidates for GSTR-9 6A1)",B8.earlier_year,1),("This year's credit that may go to next year (candidates for 8C / 13)",B8.carry_forward,2)):
                data,total=B8.year_list(pick(bills),side)
                tables.append((f'{title}: {len(data)} bill(s)'+(', first 300 shown; all in Excel' if len(data)>300 else ''),B8.YEARHEAD,data[:300]+[['Total','','','','']+total]))
            diff_=B8.listing(bills,False)
            tables.append((f'Bills that do not agree: {len(diff_)}'+(', first 300 shown; all in Excel' if len(diff_)>300 else ''),B8.HEAD,diff_[:300]))
        tables+=[('Gross credit, 4A(5) only: ITC availed, annual',['','IGST','CGST','SGST'],[['GSTR-3B']+tot(pb['4A(5)']),['Books']+tot(bk),['Difference']+[a-b for a,b in zip(tot(pb['4A(5)']),tot(bk))]]),
          ('GSTR-3B less books, month-wise',['Month','IGST','CGST','SGST'],[[m]+diff(i) for i,m in enumerate(M)])]
        cyr=d['cross']
        if cross=='reset':
            try: os.remove(os.path.join(MAPS,tag+'_crossyear.json'))
            except OSError: pass
        elif cross is not None: store(tag+'_crossyear.json',{'rows':cyr})
        cyt=lambda part,key,vals,done=False:[sum(x[h.lower()] for x in cyr if x['part']==part and x[key] in vals and (not done or x['month']!='Not yet availed')) for h in H]
        T=I.CY.TYPES
        tables.append(('GSTR-9 and 9C: ITC across years',['Table','IGST','CGST','SGST'],[
            ['GSTR-9 6A1: earlier-year ITC availed this year']+cyt('PY','type',T['PY'][:1]),
            ['GSTR-9 8C: domestic ITC first claimed next year']+cyt('CY','type',T['CY'][:1],True),
            ['GSTR-9 13: ITC of this year availed next year']+cyt('CY','type',T['CY'][:3],True),
            ['GSTR-9C 12C: booked this year, claimed later']+cyt('CY','booked',['Yes'])]))
        add3=lambda t:[round(sum(t[h]),2) for h in H]
        summary=dict(name=d['name'],gstin=gstin,fy=fy,books=add3(bk),bookrev=add3(d['reversed']),rev=[add3(pb['4B(1)']),add3(pb['4B(2)'])],
            cross={'6A1':cyt('PY','type',T['PY'][:1]),'8C':cyt('CY','type',T['CY'][:1],True),'13':cyt('CY','type',T['CY'][:3],True),'12B':cyt('PY','booked',['Yes']),'12C':cyt('CY','booked',['Yes'])})
        names=[d['name']]+[m[0] for m in _ if m[1] in ('Ordinary','Pending ITC')]+[x[3] for x in d['notes']]
        status='Net ITC (table 4C) agrees with books in all months' if not nd else f'Net ITC (table 4C) differs from books in {nd} month(s)'
        if bills is not None: status+=f'. Supplier bills: {sum(1 for x in bills if x[0]!="Matched"):,} of {len(bills):,} need a look'
        ok=not nd
    if d['notes']:
        tables.append(('Debit and credit notes: how each was classified',['Register','Number','Party','Treated as','Decided by'],[[str(x[0]),str(x[2]),str(x[3]),x[5],x[6]] for x in d['notes']]))
    review=list(review)+list(extra)
    add_remarks(tmp,review,remarks); store(f'{gstin}_{fy}_summary_{mod}.json',summary); store(tag+'_rates.json',corrections); store(tag+'_remarks.json',remarks)
    name=f"{'Sales' if mod=='sales' else 'ITC'} Reconciliation {gstin} FY {fy}.xlsx"; dest=os.path.join(OUT,name)
    try: shutil.copyfile(tmp,dest)
    except PermissionError: name=name[:-5]+dt.datetime.now().strftime(' %H%M%S')+'.xlsx'; dest=os.path.join(OUT,name); shutil.copyfile(tmp,dest)
    os.makedirs(MAPS,exist_ok=True)
    with open(map_file(mod,gstin),'w',encoding='utf-8') as h: json.dump(mapping,h,indent=1)
    with open(dest,'rb') as h: data=base64.b64encode(h.read()).decode()
    result=dict(status=status,ok=ok,file=name,folder=OUT,data=data,review=[list(map(str,x))+remarks.get(f'{x[0]}|{x[1]}',['Open','']) for x in review],rate_items=rate_items,rates=S.RATES,cross=None if mod=='sales' else dict(rows=d['cross'],types=I.CY.TYPES,months=I.CY.MONTHS),vouchers=d['vouchers'] if mod=='itc' else None,
        tables=[dict(title=t,head=h,rows=[[c if isinstance(c,str) else round(float(c),2) for c in r] for r in rows]) for t,h,rows in tables])
    docs=[x['no'] for x in rate_items]; names+=[x['party'] for x in rate_items]
    if mod=='itc':
        names+=[v[4] for v in d['vouchers']]; docs+=[v[3] for v in d['vouchers']]+[x[2] for x in d['notes']]
        for r in bills or []:
            for side in r[1:]:
                if side: names.append(side['name']); docs.append(side['no'])
    else: names+=d['parties']; docs+=d['docnos']
    LAST[mod]=dict(docs=docs,title=f"{'Sales / output tax' if mod=='sales' else 'Input tax credit'}, FY {fy}",status=status,tables=result['tables'],review=result['review'],names=names,file=dest)
    return result

def clients():
    out={}
    for n in os.listdir(MAPS) if os.path.isdir(MAPS) else []:
        m=re.fullmatch(r'(\w{15})_(\d{4}-\d{2})_summary_(sales|itc)\.json',n)
        if m:
            c=out.setdefault((m[1],m[2]),dict(gstin=m[1],fy=m[2],name=load(n).get('name',''),done=[])); c['done'].append(m[3])
    return dict(clients=[dict(c,inputs=load(f"{c['gstin']}_{c['fy']}_annual.json"),books=A.from_books(load(f"{c['gstin']}_{c['fy']}_summary_sales.json") or None)) for c in out.values()],rates=S.RATES,types=A.RCM_TYPES,adjust=[[k,l,s] for k,l,s in A.ADJ])

def annual(q):
    gstin,fy=str(q.get('gstin')),str(q.get('fy'))
    if not re.fullmatch(r'\w{15}',gstin) or not re.fullmatch(r'\d{4}-\d{2}',fy): raise ValueError('Choose a client and year')
    tag=f'{gstin}_{fy}'; s={m:load(f'{tag}_summary_{m}.json') or None for m in ('sales','itc')}
    if s['sales'] and 'notes5' not in s['sales']: raise ValueError('Generate the sales reconciliation again: the turnover break-up now follows the GSTR-9 tables')
    inp=A.clean(q.get('inputs',{})); os.makedirs(OUT,exist_ok=True)
    name=f'GSTR-9 9C draft {gstin} FY {fy}.xlsx'; dest=os.path.join(OUT,name)
    try: A.build(s,inp,dest)
    except PermissionError: raise ValueError('Close the draft workbook in Excel and try again')
    store(tag+'_annual.json',inp)
    with open(dest,'rb') as h: data=base64.b64encode(h.read()).decode()
    return dict(file=name,folder=OUT,data=data,checks=A.checks(s,inp),sheets=A.preview(dest))

def ask_mask(q):
    lasts=[LAST[m] for m in ('sales','itc') if m in q.get('include',[]) and m in LAST]
    if not lasts and not str(q.get('question','')).strip(): raise ValueError('Type a question, or include the results of a reconciliation')
    text,table=ainote.build(q.get('question',''),lasts,q.get('hide',''))
    ASK.clear(); ASK.update(table=table,files=[x['file'] for x in lasts])
    return dict(text=text,codes=[[k,v] for k,v in table.items()])

def ask_reply(q,save):
    if not ASK: raise ValueError('Mask the question first')
    note_=ainote.restore(str(q.get('reply','')),ASK['table']).strip()
    if not note_: raise ValueError('Paste the reply of the AI assistant first')
    if not save: return dict(text=note_)
    if not ASK['files']: raise ValueError('To save to Excel, include the results of a reconciliation and mask again')
    last=dict(file=ASK['files'][0])
    wb=openpyxl.load_workbook(last['file'])
    if 'AI_Observations' in wb.sheetnames: del wb['AI_Observations']
    ws=wb.create_sheet('AI_Observations'); ws.column_dimensions['A'].width=130
    ws['A1']='AI-drafted observations. Verify every point against the records before use.'; ws['A1'].font=openpyxl.styles.Font(bold=True)
    for i,line in enumerate(note_.split('\n'),3):
        c=ws.cell(i,1,line[:32000]); c.data_type='s'; c.alignment=Alignment(wrap_text=True,vertical='top')
    try: wb.save(last['file'])
    except PermissionError: raise ValueError('Close the workbook in Excel and try again')
    fill(last['file'])
    with open(last['file'],'rb') as h: data=base64.b64encode(h.read()).decode()
    return dict(file=os.path.basename(last['file']),data=data)

class H(BaseHTTPRequestHandler):
    def log_message(self,*a): pass
    def send(self,code,body,kind='application/json'):
        self.send_response(code); self.send_header('Content-Type',kind+'; charset=utf-8'); self.send_header('Content-Length',str(len(body))); self.send_header('Cache-Control','no-store'); self.end_headers(); self.wfile.write(body)
    def local(self): return self.headers.get('Host','').split(':')[0] in ('127.0.0.1','localhost')
    def do_GET(self):
        if not self.local() or self.path!='/': return self.send(404,b'')
        with open(os.path.join(HERE,'page.html'),encoding='utf-8') as h: self.send(200,h.read().replace('__TOKEN__',TOKEN).encode(),'text/html')
    def do_POST(self):
        if not self.local() or self.headers.get('X-Token')!=TOKEN: return self.send(403,b'{}')
        d=tempfile.mkdtemp()
        try:
            q=json.loads(self.rfile.read(int(self.headers['Content-Length'])))
            if self.path!='/scan' and self.path!='/run':
                with LOCK: res={'/clients':lambda:clients(),'/annual':lambda:annual(q),'/ai_mask':lambda:ask_mask(q),'/ai_restore':lambda:ask_reply(q,False),'/ai_save':lambda:ask_reply(q,True)}[self.path]()
                return self.send(200,json.dumps(res).encode())
            mod=q['mod']; p=save_files(q['files'],d)
            flags=q.get('flags',{}); extra=[]
            books=[]
            if 'daybook' in p: extra=from_daybook(mod,p,d,flags,books)
            miss=[LABEL[k] for k in NEED[mod] if k not in p]
            if miss: raise ValueError('Please choose: '+', '.join(miss))
            check_boxes(p)
            with LOCK: res=scan(mod,p) if self.path=='/scan' else run(mod,p,q['mapping'],flags,q.get('corrections'),q.get('notes'),q.get('crossyear'),extra,books)
            self.send(200,json.dumps(res).encode())
        except Exception as e:
            traceback.print_exc()
            msg=str(e) if isinstance(e,ValueError) else f'Could not read one of the files. Check that each file is in the right box. ({type(e).__name__}: {e})'
            self.send(400,json.dumps({'error':msg}).encode())
        finally: shutil.rmtree(d,ignore_errors=True)

if __name__=='__main__':
    port=int(os.environ.get('GST_PORT','0'))
    srv=ThreadingHTTPServer(('127.0.0.1',port),H); url=f'http://127.0.0.1:{srv.server_port}/'
    print('GST ReconMitra is running at',url,'\nKeep this window open while you work. Close it to stop.')
    if not os.environ.get('GST_NO_BROWSER'): webbrowser.open(url)
    srv.serve_forever()
