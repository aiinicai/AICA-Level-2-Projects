"""Input tax credit reconciliation: GSTR-3B (month-wise) vs Tally ITC ledgers, cross-checked with registers."""
import os, re, collections, datetime as dt
import openpyxl
from openpyxl import Workbook
import crossyear as CY
from fill_values import fill
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.formatting.rule import FormulaRule
from openpyxl.worksheet.datavalidation import DataValidation
from sales_reco import M, num, put, note, widths, read_register, five, pdf_text, classify, ledger_as_party, note_table, same_company, OTHER

H=['IGST','CGST','SGST']
ROLES=['Input tax','Pending ITC','Reversal 4B(1)','Reversal 4B(2)','Set-off (excluded)','Ordinary']
def rows_of(p): return [list(r) for r in openpyxl.load_workbook(p,data_only=True).worksheets[0].iter_rows(values_only=True)]
def head_of(n):
    return next((h for h in H if h in n.upper()),None)
OVERRIDE={}
def role(n):
    if n in OVERRIDE: return OVERRIDE[n]
    u=n.lower()
    if re.search(r'output|credit ledger|cash ledger|liability ledger',u): return 'Set-off (excluded)'
    if re.search(r'deferred tax|tax expense',u): return 'Ordinary'
    if re.search(r'next year|pending|deferred|temporary|suspense itc',u): return 'Pending ITC'
    if 'revers' in u: return 'Reversal 4B(1)' if re.search(r'4[23]|17\(5\)|38',u) else 'Reversal 4B(2)'
    if re.search(r'input|\bitc\b',u) and head_of(n): return 'Input tax'
    return 'Ordinary'

def read_ledgers(p):
    R=rows_of(p); out={}; starts=[i for i,r in enumerate(R) if r[0]=='Ledger:']
    for k,i in enumerate(starts):
        b=R[i:starts[k+1] if k+1<len(starts) else len(R)]
        name=str(b[0][1]).strip(); ent=[]; opening=0.0; closing=0.0; cur=None
        for r in b[2:]:
            if isinstance(r[0],dt.datetime):
                if r[2]=='Opening Balance': opening=num(r[7])-num(r[8]); cur=None; continue
                cur=dict(date=r[0],vtype=str(r[5]),no=str(r[6]),dr=num(r[7]),cr=num(r[8]),counter=[] if r[2]=='(as per details)' else [str(r[2]).strip()]); ent.append(cur)
            elif r[2]=='Closing Balance': closing=num(r[8])-num(r[7]); cur=None
            elif cur and isinstance(r[2],str) and (r[7] not in (None,'') or r[8] not in (None,'')): cur['counter'].append(r[2].strip())
        net=opening+sum(e['dr']-e['cr'] for e in ent)
        out[name]=dict(opening=opening,entries=ent,closing=closing,net=round(net,2))
    return out

def read_3b_itc(p):
    R=rows_of(p); res={}; key=None
    start=next(i for i,r in enumerate(R) if str(r[0]).startswith('4. Eligible ITC'))
    for r in R[start:]:
        a=str(r[0] or '').strip(); m=re.match(r'(4[ABD]\(\d\))',a)
        if m: key=m.group(1); res[key]={h:[0.0]*12 for h in H}; continue
        if a.startswith('5'): break
        if a.startswith('C.'): key=None
        if key and a.split('/')[0] in H: res[key][a.split('/')[0]]=[num(x) for x in r[1:13]]
    return res

def read_journal(p,inputs):
    tot=collections.Counter()
    for r in rows_of(p):
        if r[1] and str(r[1]).strip() in inputs: tot[(str(r[1]).strip(),'dr')]+=num(r[6]); tot[(str(r[1]).strip(),'cr')]+=num(r[7])
    return tot

def build(monthwise,annual3b,ledger_file,purchase_reg,journal_reg,out,note_registers=(),no_credit_notes=False,no_debit_notes=False,confirmed=False,sales_map=None,cross=None,extra=None):
    pb=read_3b_itc(monthwise); led=read_ledgers(ledger_file); review=[]
    inputs=[n for n in led if role(n)=='Input tax']
    if not inputs: raise ValueError('No input tax ledger found. Set the role "Input tax" on the input ledgers.')
    bad=[n for n in inputs if not head_of(n)]
    if bad: raise ValueError('Input ledger names must contain IGST, CGST or SGST: '+', '.join(bad))
    # annual 3B file check
    t=pdf_text(annual3b)
    gstin=re.search(r'GSTIN\s+(\w{15})',t).group(1); fy=re.search(r'Financial [Yy]ear\s+(\d{4}-\d{2})',t).group(1)
    name=re.search(r'Legal Name of the Registered Person\s+(.+)',t).group(1).strip()
    mgstin=next(str(r[1]) for r in rows_of(monthwise) if str(r[0]).startswith('GSTIN'))
    if mgstin!=gstin: raise ValueError('Month-wise 3B and annual 3B have different GSTINs')
    y=int(fy[:4]); start,end=dt.datetime(y,4,1),dt.datetime(y+1,3,31,23,59)
    for n in led:
        if any(not start<=e['date']<=end for e in led[n]['entries']): raise ValueError(f'ITC ledger {n} has entries outside FY {fy}')
    m=re.search(r'\(5\) All other ITC\s+([\d,.]+)\s+([\d,.]+)\s+([\d,.]+)',t)
    for h,v in zip(H,m.groups()):
        if abs(sum(pb['4A(5)'][h])-num(v))>2: review.append(('File check','4A(5) '+h,'Month-wise 3B does not agree with annual 3B'))
    d2=sum(pb['4D(2)']['CGST'])
    if d2: review.append(('Information','4D(2) ineligible ITC',f'3B reports {d2:,.2f} each of CGST and SGST. Check how this is treated in books; it is not part of 4A(5) here.'))
    # one row per entry in an input ledger
    E=[]; counters=collections.OrderedDict()
    for n in inputs:
        for e in led[n]['entries']:
            c=sorted(e['counter'],key=lambda x:(role(x) in ('Ordinary','Input tax'),))
            key=c[0] if c else ''
            counters.setdefault(key,role(key))
            E.append([M[(e['date'].month-4)%12],e['date'],e['vtype'],e['no'],n,head_of(n),key,e['dr'],e['cr']])
    E.sort(key=lambda x:(x[1],x[2],x[3]))
    maplist=[(n,'Input tax') for n in inputs]+[(n,role(n)) for n in led if role(n)=='Pending ITC']
    for k,v in counters.items():
        if k and k not in [x[0] for x in maplist] and (v!='Ordinary' or any(x[6]==k and x[2]!='Purchase' for x in E)): maplist.append((k,v))
    wb=Workbook(); S=wb.active; S.title='Summary'
    MW,MP,BE,PD,LP,P,RV=[wb.create_sheet(x) for x in ('Monthwise','Ledger_Mapping','Books_Entries','Pending_ITC','Ledger_Proof','Portal_3B','Review')]
    put(MP,1,['Ledger (as in Tally)','Role (change if wrong)','Confirmed by you (Yes/No)'],'h')
    for i,(n,v) in enumerate(maplist,2):
        put(MP,i,[n,v,'Yes' if confirmed else 'No'],'i')
        for c in (2,3): MP.cell(i,c).fill=PatternFill('solid',fgColor='FFF2CC')
    last=len(maplist)+30
    dv=DataValidation(type='list',formula1='"'+','.join(ROLES)+'"'); MP.add_data_validation(dv); dv.add(f'B2:B{last}')
    note(MP,last+2,'You can add a ledger in an empty row. Roles are suggested from names; please confirm.'); widths(MP,[44,24,26])
    put(BE,1,['Month','Date','Voucher type','Number','Input ledger','Tax head','Other ledger','Debit','Credit','Role of other ledger','Treatment','ITC availed','Reversed 4B(1)','Reversed 4B(2)'],'h')
    for i,e in enumerate(E,2):
        put(BE,i,e,'i')
        f=[f'=IFERROR(INDEX(Ledger_Mapping!$B$2:$B${last},MATCH(G{i},Ledger_Mapping!$A$2:$A${last},0)),"Ordinary")',
           f'=IF(AND(J{i}="Set-off (excluded)",I{i}>0),"Set-off",IF(J{i}="Pending ITC",IF(I{i}>0,"Moved to pending","Released from pending"),IF(AND(J{i}="Reversal 4B(1)",I{i}>0),"Reversal 4B(1)",IF(AND(J{i}="Reversal 4B(2)",I{i}>0),"Reversal 4B(2)",IF(H{i}>0,"Availed",IF(OR(C{i}="Debit Note",C{i}="Credit Note"),"Purchase return","Review"))))))',
           f'=IF(OR(K{i}="Availed",K{i}="Released from pending",K{i}="Purchase return",K{i}="Moved to pending"),H{i}-I{i},0)',
           f'=IF(K{i}="Reversal 4B(1)",I{i},0)', f'=IF(K{i}="Reversal 4B(2)",I{i},0)']
        for c,x in enumerate(f,10):
            y=BE.cell(i,c,x); y.font=Font(name='Arial',size=10); y.number_format='#,##0.00;-#,##0.00;"-"'
    N=len(E)+1; rg=lambda c:f'Books_Entries!${c}$2:${c}${N}'
    widths(BE,[8,11,13,9,18,9,34,14,14,20,22,14,14,14]); BE.freeze_panes='B2'
    # portal
    put(P,1,['Month']+[f'{k} {h}' for k in ('4A(5)','4B(1)','4B(2)') for h in H],'h')
    for i,mn in enumerate(M,2): put(P,i,[mn]+[pb[k][h][i-2] for k in ('4A(5)','4B(1)','4B(2)') for h in H],'i')
    put_=[f'4A(1) to 4A(4) {h}' for h in H]
    for j,x in enumerate(put_): put(P,1,['Month']+[f'{k} {h}' for k in ('4A(5)','4B(1)','4B(2)') for h in H]+put_,'h')
    for i in range(12):
        for j,h in enumerate(H):
            c=P.cell(i+2,11+j,round(sum(pb.get(k,{}).get(h,[0.0]*12)[i] for k in ('4A(1)','4A(2)','4A(3)','4A(4)')),2)); c.number_format='#,##0.00;-#,##0.00;"-"'; c.font=Font(name='Arial',size=10)
    widths(P,[8]+[15]*9+[18]*3)
    # month-wise
    r=1; totals={}
    for title,col,pc in (('ITC availed: 4A(5)','L',0),('Reversed: 4B(1)','M',3),('Reversed: 4B(2)','N',6)):
        note(MW,r,title,11,True)
        put(MW,r+1,['Month']+[f'{s} {h}' for s in ('3B','Books','Difference') for h in H]+['Status'],'h'); r+=2; first=r
        for i,mn in enumerate(M):
            L='ABCDEFGHIJKLMNOPQ'
            put(MW,r,[mn]+[f'=Portal_3B!{L[1+pc+j]}{i+2}' for j in range(3)]+[f'=SUMIFS({rg(col)},{rg("A")},$A{r},{rg("F")},"{h}")' for h in H]
                +[f'=ROUND({L[1+j]}{r}-{L[4+j]}{r},2)' for j in range(3)]+[f'=IF(MAX(ABS(MIN(H{r}:J{r})),ABS(MAX(H{r}:J{r})))<=1,"Matched","Differs")']); r+=1
        put(MW,r,['Total']+[f'=SUM({c}{first}:{c}{r-1})' for c in 'BCDEFGHIJ']+[f'=COUNTIF(K{first}:K{r-1},"Differs")&" month(s) differ"'],'t')
        MW.conditional_formatting.add(f'K{first}:K{r-1}',FormulaRule(formula=[f'$K{first}="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
        totals[title]=r; r+=2
    note(MW,r,'Net ITC (table 4C): all of 4A less 4B',11,True)
    put(MW,r+1,['Month']+[f'{s_} {h}' for s_ in ('3B','Books','Difference') for h in H]+['Status'],'h'); r+=2; first=r
    for i,mn in enumerate(M):
        put(MW,r,[mn]+[f'=Portal_3B!{p}{i+2}-Portal_3B!{q}{i+2}-Portal_3B!{t}{i+2}+Portal_3B!{o}{i+2}' for p,q,t,o in (('B','E','H','K'),('C','F','I','L'),('D','G','J','M'))]
            +[f'=SUMIFS({rg("L")},{rg("A")},$A{r},{rg("F")},"{h}")-SUMIFS({rg("M")},{rg("A")},$A{r},{rg("F")},"{h}")-SUMIFS({rg("N")},{rg("A")},$A{r},{rg("F")},"{h}")' for h in H]
            +[f'=ROUND({x}{r}-{y}{r},2)' for x,y in zip('BCD','EFG')]+[f'=IF(MAX(ABS(MIN(H{r}:J{r})),ABS(MAX(H{r}:J{r})))<=1,"Matched","Differs")']); r+=1
    put(MW,r,['Total']+[f'=SUM({c}{first}:{c}{r-1})' for c in 'BCDEFGHIJ']+[f'=COUNTIF(K{first}:K{r-1},"Differs")&" month(s) differ"'],'t')
    MW.conditional_formatting.add(f'K{first}:K{r-1}',FormulaRule(formula=[f'$K{first}="Differs"'],fill=PatternFill('solid',bgColor='F8CBAD')))
    widths(MW,[8]+[15]*9+[20])
    # summary
    note(S,1,'Input tax credit reconciliation: '+name,14,True); note(S,2,f'GSTIN {gstin}  |  FY {fy}  |  Amounts in Rs  |  GSTR-2B not considered')
    put(S,4,['Particulars','Source','IGST','CGST','SGST','Result'],'h'); r=5; net=[]
    for title,row in totals.items():
        for src,cols in (('GSTR-3B','BCD'),('Books','EFG'),('Difference','HIJ')):
            put(S,r,[title if src=='GSTR-3B' else '',src]+[f'=Monthwise!{c}{row}' for c in cols]+[f'=Monthwise!K{row}' if src=='Difference' else ''],'t' if src=='Difference' else ''); r+=1
    for src,o in (('GSTR-3B',0),('Books',1),('Difference',2)):
        other={'C':'K','D':'L','E':'M'}
        if o<2: f_=[f'={c}{5+o}-{c}{8+o}-{c}{11+o}'+(f'+SUM(Portal_3B!{other[c]}2:{other[c]}13)' if o==0 else '') for c in 'CDE']
        else: f_=[f'=ROUND({c}{r-2}-{c}{r-1},2)' for c in 'CDE']
        put(S,r,['Net ITC (3B table 4C)' if o==0 else '',src]+f_+[''],'t' if o==2 else ''); r+=1
    r+=1; note(S,r,'How the books figure is built',11,True); r+=1
    put(S,r,['Treatment','','IGST','CGST','SGST'],'h'); r+=1; first=r
    for tr in ('Availed','Released from pending','Purchase return','Moved to pending'):
        put(S,r,[tr,'']+[f'=SUMIFS({rg("H")},{rg("K")},"{tr}",{rg("F")},"{h}")-SUMIFS({rg("I")},{rg("K")},"{tr}",{rg("F")},"{h}")' for h in H]); r+=1
    put(S,r,['ITC availed as per books','']+[f'=SUM({c}{first}:{c}{r-1})' for c in 'CDE'],'t'); av=r; r+=1
    put(S,r,['Control: less month-wise books total','']+[f'=ROUND({c}{av}-{c}6,2)' for c in 'CDE']); r+=2
    note(S,r,('Ledger roles confirmed by user.' if confirmed else 'Ledger roles are suggested and not yet confirmed: see Ledger_Mapping.')+' Follow-up points are in Review.')
    widths(S,[34,16,15,16,16,22])
    # pending
    put(PD,1,['Pending ledger','Opening balance','Added (debit)','Released / written off (credit)','Closing balance'],'h'); r=2
    for n,l in led.items():
        if role(n)=='Pending ITC':
            put(PD,r,[n,l['opening'],sum(e['dr'] for e in l['entries']),sum(e['cr'] for e in l['entries']),f'=B{r}+C{r}-D{r}']); r+=1
    note(PD,r+1,'Closing balance is credit not yet claimed, as per books.'); widths(PD,[40,18,16,30,18])
    # ledger proof
    put(LP,1,['Input ledger','Opening','Debit: all entries','Credit: all entries','Closing by entries','Closing as per Tally','Difference'],'h')
    for r,n in enumerate(inputs,2):
        l=led[n]
        put(LP,r,[n,l['opening'],f'=SUMIFS({rg("H")},{rg("E")},A{r})',f'=SUMIFS({rg("I")},{rg("E")},A{r})',f'=B{r}+C{r}-D{r}',l['closing'],f'=ROUND(E{r}-F{r},2)'])
    widths(LP,[22,14,18,18,18,20,12])
    # cross-checks
    jt=read_journal(journal_reg,inputs) if journal_reg else None
    for n in inputs if jt is not None else []:
        for side,word in (('dr','debit'),('cr','credit')):
            x=sum(e[side] for e in led[n]['entries'] if e['vtype']=='Journal')
            if abs(x-jt[(n,side)])>1: review.append(('Journal register',n,f'{word}: ledger {x:,.2f}, journal register {jt[(n,side)]:,.2f}'))
    reg=read_register(purchase_reg)
    if not same_company(reg['company'],name): raise ValueError(f"Purchase register belongs to {reg['company']}, not to {name}")
    for h in H:
        rv=sum(a for v in reg['rows'] for n,a in v['led'].items() if role(n)=='Input tax' and head_of(n)==h)
        lv=sum(e['dr']-e['cr'] for n in inputs if head_of(n)==h for e in led[n]['entries'] if e['vtype']=='Purchase')
        if abs(rv-lv)>1: review.append(('Purchase register',h,f'Register {rv:,.2f}, ledger (purchase vouchers) {lv:,.2f}, difference {rv-lv:,.2f}'))
    kinds=set(); checked=[]; missing={}; sm=sales_map or {}
    cat=lambda n: sm.get(n) or ('Taxable' if re.search(r'sale',n,re.I) else OTHER if re.search(r'purchase',n,re.I) else None)
    for p in note_registers:
        x=read_register(p)
        if not same_company(x['company'],name): review.append(('File left out',os.path.basename(p),f"Belongs to {x['company']}, not to {name}")); continue
        kind='Debit' if 'Debit' in x['kind'] else 'Credit'; kinds.add(kind); keep=[]
        for v in x['rows']:
            roles={n:role(n) for n in v['led'] if role(n) in ('Input tax','Pending ITC')}
            top=str(v.get('party') or '').strip()
            if role(top) in ('Input tax','Pending ITC'): roles[top]=role(top)
            side,why=classify(v,cat,roles,{n for n,c in sm.items() if str(c).startswith('Tax:')},sm)
            top=ledger_as_party(v,roles,sm)
            if top:
                why+=f'. "{top}" is under Particulars'
                if side!='sales': review.append(('Note needs manual check',v['no'],f'"{top}" is a ledger but appears under Particulars. Check this voucher against the ITC ledger.'))
            checked.append((x['kind'],v['date'],v['no'],v['party'],', '.join(v['led']),{'sales':'Sales','purchase':'Purchase / input','unclear':'Not classified'}[side],why))
            if side=='purchase':
                if not top: keep.append(v)
                for n in roles:
                    if roles[n]=='Input tax' and n not in led: missing.setdefault(n,[]).append(f"{kind.lower()} note {v['no']}")
            elif side=='unclear': review.append(('Note not classified',v['no'],f"{v['party']}: {why}. Check the voucher."))
        for h in H:
            rv=sum(a for v in keep for n,a in v['led'].items() if role(n)=='Input tax' and head_of(n)==h)
            lv=sum(abs(e['dr']-e['cr']) for n in inputs if head_of(n)==h for e in led[n]['entries'] if e['vtype']==kind+' Note')
            if abs(rv-lv)>1: review.append((kind+' note register',h,f'Register {rv:,.2f}, ledger {lv:,.2f}'))
    for n,w in missing.items(): review.append(('Ledger not in ITC export',n,f"Used in {len(w)} note(s), such as {w[0]}, but not in the ITC ledgers file. Export it too."))
    for kind,none in (('Debit',no_debit_notes),('Credit',no_credit_notes)):
        x=sum(1 for n in inputs for e in led[n]['entries'] if e['vtype']==kind+' Note')
        if x and none: review.append((kind+' notes',f'Ticked "No {kind.lower()} notes"',f'But the ITC ledgers have {x} {kind.lower()} note entries. They are included from the ledgers.'))
        elif x and kind not in kinds: review.append((kind+' notes','Register not uploaded',f'{x} entries taken from the ITC ledgers.'))
    for e in E:
        if e[8]>0 and counters[e[6]]=='Ordinary' and e[2] not in ('Debit Note','Credit Note'): review.append(('Credit in input ledger',f'{e[2]} {e[3]} ({e[0]})',f'{e[4]} {e[8]:,.2f} against {e[6]}'))
    mb={h:[0.0]*12 for h in H}; mr={h:[0.0]*12 for h in H}
    for e in E:
        r_=counters[e[6]]; i=M.index(e[0])
        if r_.startswith('Reversal') and e[8]>0: mr[e[5]][i]+=e[8]
        elif r_=='Pending ITC' or (r_!='Set-off (excluded)' and (e[7]>0 or e[2] in ('Debit Note','Credit Note'))): mb[e[5]][i]+=e[7]-e[8]
    for i,mn in enumerate(M):
        for h in H:
            portal=sum(pb.get(k,{}).get(h,[0.0]*12)[i] for k in ('4A(1)','4A(2)','4A(3)','4A(4)','4A(5)'))-pb.get('4B(1)',{}).get(h,[0.0]*12)[i]-pb.get('4B(2)',{}).get(h,[0.0]*12)[i]
            own=mb[h][i]-mr[h][i]
            if abs(portal-own)>1: review.append((f'Month differs ({h})',mn,f"Net ITC (4C): 3B {portal:,.2f}; books {own:,.2f}; difference {portal-own:,.2f}"))
    if checked: note_table(wb.create_sheet('Note_Check'),checked)
    cross=CY.prefill(led,role,head_of) if cross is None else CY.clean(cross)
    CY.sheet(wb,cross,fy,totals['ITC availed: 4A(5)'])
    vouchers=collections.OrderedDict()
    for e in E:
        r_=counters[e[6]]
        if r_=='Set-off (excluded)': continue
        v=vouchers.setdefault((M.index(e[0]),e[1],e[2],e[3]),[e[0],f'{e[1]:%d-%m-%Y}',e[2],e[3],e[6],0.0,0.0,0.0])
        if not v[4]: v[4]=e[6]
        v[5+H.index(e[5])]+=e[7]-e[8]
    vouchers=[v[:5]+[round(x,2) for x in v[5:]] for k,v in sorted(vouchers.items(),key=lambda kv:kv[0][:2])]
    MV=wb.create_sheet('Month_Vouchers'); put(MV,1,['Month','Date','Voucher type','Number','Party or other ledger','IGST','CGST','SGST'],'h')
    for i,v in enumerate(vouchers,2): put(MV,i,v)
    widths(MV,[8,12,18,18,44,14,14,14]); MV.freeze_panes='B2'; MV.auto_filter.ref=f'A1:H{len(vouchers)+1}'
    if extra: extra(wb,review)
    put(RV,1,['Point','Item','Details (as at the time of generation)'],'h')
    for i,x in enumerate(review,2):
        put(RV,i,list(x))
        for c in (1,2,3): RV.cell(i,c).alignment=Alignment(wrap_text=True,vertical='top')
    widths(RV,[26,28,110])
    for ws in (S,MW): ws.sheet_properties.pageSetUpPr.fitToPage=True
    wb.save(out)   # formula values are filled by the caller, once, after the remarks are added
    bk={h:[0.0]*12 for h in H}; rv={h:[0.0]*12 for h in H}
    for e in E:
        r_=counters[e[6]]; i=M.index(e[0])
        if r_.startswith('Reversal') and e[8]>0: rv[e[5]][i]+=e[8]
        elif r_=='Pending ITC' or (r_!='Set-off (excluded)' and (e[7]>0 or e[2] in ('Debit Note','Credit Note'))): bk[e[5]][i]+=e[7]-e[8]
    return review,maplist,dict(pb=pb,books=bk,reversed=rv,vouchers=vouchers,name=name,gstin=gstin,fy=fy,notes=checked,cross=cross)

