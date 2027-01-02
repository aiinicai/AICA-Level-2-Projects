"""Draft working for GSTR-9 and GSTR-9C from the saved results of the two reconciliations and the user's inputs."""
import highlight
from openpyxl import Workbook, load_workbook
from openpyxl.styles import PatternFill, Alignment, Font
from sales_reco import put, note, widths, RATES
from fill_values import fill

H=['IGST','CGST','SGST']
RCM_TYPES=['Unregistered supplier','Registered supplier','Import of services']
ADJ=[('5B','Unbilled revenue at the beginning of the year',1),('5C','Unadjusted advances at the end of the year',1),('5D','Deemed supplies under Schedule I',1),
     ('5E','Credit notes issued after year end but reflected in the annual return',1),('5F','Trade discounts in accounts but not permissible under GST',1),
     ('5G','Turnover from April 2017 to June 2017',-1),('5H','Unbilled revenue at the end of the year',-1),('5I','Unadjusted advances at the beginning of the year',-1),
     ('5J','Credit notes in accounts but not permissible under GST',1),('5K','Adjustments for supplies by SEZ units to DTA units',-1),('5L','Turnover for the period under composition scheme',-1),
     ('5M','Adjustments under section 15 and rules (+ or -)',1),('5N','Foreign exchange fluctuation (+ or -)',1),('5O','Other reasons (+ or -)',1)]
BOOKS='From books'; B3='From GSTR-3B'; YOU='Your input'; CALC='Calculated'; NO='Not covered: fill yourself'
YELLOW=PatternFill('solid',fgColor='FFF2CC')

def clean(inp):
    rcm=[]
    for x in inp.get('rcm',[]):
        rate=float(x.get('rate') or 0)
        if rate not in RATES: raise ValueError('Choose a GST rate for every reverse charge line')
        rcm.append(dict(type=x.get('type') if x.get('type') in RCM_TYPES else RCM_TYPES[0],rate=rate,taxable=round(float(x.get('taxable') or 0),2),inter='Yes' if x.get('inter')=='Yes' else 'No'))
    nums={k:float(v) for k,v in inp.get('nine_c',{}).items() if str(v).strip()!='' and (k in ('5A','12A_IGST','12A_CGST','12A_SGST','PAID_IGST','PAID_CGST','PAID_SGST') or k in [a[0] for a in ADJ])}
    return dict(rcm=rcm,nine_c=nums)

def from_books(sa):
    """Starting figures for GSTR-9C from the sales reconciliation. Capital asset sales are not turnover in the accounts,
    so they are kept out of 5A and added back in 5O."""
    if not sa: return {}
    total=sum(v[0] for v in sa['turnover'].values())+sa['journal'][0]; asset=sa.get('asset',0)
    return {'5A':round(total-asset,2),'5O':round(asset,2)}

def preview(path):
    """The draft as rows, for showing on screen"""
    out=[]
    for ws in load_workbook(path,data_only=True):
        rows=[[c.value if not isinstance(c.value,float) else round(c.value,2) for c in r] for r in ws.iter_rows()]
        out.append(dict(name=ws.title,rows=[r for r in rows if any(x not in (None,'') for x in r)]))
    return out

def rcm_tax(x):
    t=round(x['rate']*x['taxable']/100,2)
    return [t,0.0,0.0] if x['inter']=='Yes' or x['type']=='Import of services' else [0.0,round(t/2,2),round(t/2,2)]

def checks(s,inp):
    """Points the user should see next to the download"""
    out=[]; three=s['sales']['rcm3b'] if s.get('sales') else None
    mine=[round(sum(x['taxable'] for x in inp['rcm']),2)]+[round(sum(rcm_tax(x)[i] for x in inp['rcm']),2) for i in range(3)]
    if three is None: out.append('Run the sales reconciliation first: turnover, tax and reverse charge totals come from it.')
    elif max(abs(a-b) for a,b in zip(mine,three))>1:
        out.append('Reverse charge lines do not agree with GSTR-3B 3.1(d). Entered: taxable {:,.2f}, IGST {:,.2f}, CGST {:,.2f}, SGST {:,.2f}. 3B: {:,.2f}, {:,.2f}, {:,.2f}, {:,.2f}.'.format(*mine,*three))
    if not s.get('itc'): out.append('Run the input tax credit reconciliation as well: Tables 6, 7 and 12 need it.')
    if s.get('sales') and s['sales'].get('pending'): out.append(f"{s['sales']['pending']} invoice(s) still need a rate in the sales reconciliation.")
    if '5A' not in inp['nine_c']: out.append('5A is taken from books (capital asset sales are added back in 5O). Replace it with turnover as per the audited financial statements.')
    it=s.get('itc')
    if it and 'bookrev' not in it: out.append('Generate the input tax credit reconciliation again before using Table 12.')
    elif it and max(abs(it['rev'][0][i]+it['rev'][1][i]-it['bookrev'][i]) for i in range(3))>2:
        out.append('Reversals in GSTR-3B (4B) differ from reversals booked in the ITC ledgers. 12A takes the books figure as it stands, net of booked reversals only: if ineligible credit was booked as expense, no change is needed.')
    sa=s.get('sales')
    if sa and 'returns' not in sa: out.append('Generate the sales reconciliation again so that the draft can be checked against GSTR-3B.')
    elif sa:
        tax=[sum(v[i] for v in sa['turnover'].values())+sa['journal'][i] for i in (1,2,3)]
        if max(abs(sa['liability'][i]-tax[i]-sum(rcm_tax(x)[i] for x in inp['rcm'])) for i in range(3))>2:
            out.append('Tax in the GSTR-9 draft differs from GSTR-3B. See the difference row under Table 4. If sales went through the Journal Register, attach it in the sales reconciliation.')

    return out

def build(s,inp,out):
    sa=s.get('sales'); it=s.get('itc'); head=sa or it
    if not head: raise ValueError('Run a reconciliation for this client and year first')
    wb=Workbook(); G=wb.active; G.title='GSTR9'; C=wb.create_sheet('GSTR9C'); P=wb.create_sheet('Payable_Excess'); R=wb.create_sheet('RCM_Ratewise'); N=wb.create_sheet('Notes')
    # reverse charge by rate
    note(R,1,'Reverse charge, rate-wise (entered by you, checked against GSTR-3B 3.1(d))',12,True)
    put(R,2,['Supplier type','Rate %','Taxable','IGST','CGST','SGST'],'h'); r=3
    for x in inp['rcm']:
        put(R,r,[x['type'],x['rate'],x['taxable']]+rcm_tax(x),'i'); R.cell(r,2).number_format='General'; r+=1
    last=max(r-1,3)
    put(R,r,['Total','']+[f'=SUM({c}3:{c}{last})' if inp['rcm'] else 0 for c in 'CDEF'],'t'); tr=r
    three=sa['rcm3b'] if sa else [0]*4
    put(R,r+1,['GSTR-3B 3.1(d)','']+three); put(R,r+2,['Difference','']+[f'={c}{tr}-{c}{tr+1}' for c in 'CDEF'],'t'); widths(R,[34,10,18,16,16,16])
    def sheet(ws,title):
        note(ws,1,f"{title} draft: {head['name']}  |  GSTIN {head['gstin']}  |  FY {head['fy']}",13,True)
        note(ws,2,'A working draft for review, not a filed return. Yellow cells are your inputs.')
        put(ws,3,['Table','Particulars','Taxable / value','IGST','CGST','SGST','Source'],'h')
    r=4; at={}
    def row(ws,t,label,vals,src,kind='',yellow=False):
        nonlocal r
        put(ws,r,[t,label]+[None if x=='' else x for x in vals]+[src],kind); at[(ws.title,t)]=r
        ws.cell(r,2).alignment=Alignment(wrap_text=True,vertical='top')
        if yellow or src in (YOU,NO):
            for c in range(3,7): ws.cell(r,c).fill=YELLOW
        r+=1
    def section(ws,label):
        nonlocal r
        note(ws,r,label,11,True); r+=1
    def expr(ws,parts,cols='CDEF'):
        """parts: [(table, sign)] -> one formula per column"""
        return ['='+''.join(('-' if s_<0 else '+')+f'{c}{at[(ws.title,t)]}' for t,s_ in parts).lstrip('+') if parts else 0 for c in cols]
    T=(lambda k,sign=1:[round(sign*v,2) for v in sa['turnover'].get(k,[0]*4)]) if sa else (lambda k,sign=1:['']*4)
    plus=lambda *a:[round(sum(v),2) for v in zip(*a)] if sa else ['']*4
    src=BOOKS if sa else NO
    # ---------- GSTR-9 ----------
    sheet(G,'GSTR-9'); section(G,'Table 4: supplies on which tax is payable')
    row(G,'4A','Supplies to unregistered persons (net of their credit / debit notes)',T('4A'),src)
    row(G,'4B','Supplies to registered persons',T('4B'),src)
    row(G,'4C','Zero rated supply (export) with payment of tax',T('4C'),src)
    row(G,'4D','Supplies to SEZ with payment of tax',T('4D'),src)
    row(G,'4E','Deemed exports',T('4E'),src)
    row(G,'4F','Advances on which tax is paid but invoice not issued',['']*4,NO)
    row(G,'4G','Inward supplies on which tax is paid on reverse charge',[f'=RCM_Ratewise!{c}{tr}' for c in 'CDEF'],YOU+' (RCM sheet)')
    row(G,'4G1','Supplies on which an e-commerce operator pays tax under section 9(5)',['']*4,NO)
    if sa and any(sa['journal']): row(G,'4A/4B','Sales from the Journal Register / Adjustments: move to 4A or 4B by recipient',sa['journal'],'Your input: allocate',yellow=True)
    four=[(t,1) for t in ('4A','4B','4C','4D','4E','4F','4G','4G1')]+([('4A/4B',1)] if ('GSTR9','4A/4B') in at else [])
    row(G,'4H','Sub-total (A to G1)',expr(G,four),CALC,'t')
    row(G,'4I','Credit notes to registered persons (less)',T('4I',-1),src); row(G,'4J','Debit notes to registered persons (add)',T('4J'),src)
    for t,l in (('4K','Amendments: supplies increased'),('4L','Amendments: supplies reduced')): row(G,t,l,['']*4,NO)
    row(G,'4M','Sub-total (I to L)',expr(G,[('4I',-1),('4J',1),('4K',1),('4L',-1)]),CALC,'t')
    row(G,'4N','Supplies and advances on which tax is payable (H + M)',expr(G,[('4H',1),('4M',1)]),CALC,'t')
    section(G,'Table 5: supplies on which tax is not payable')
    zero=['']*4
    row(G,'5A','Zero rated supply (export) without payment of tax',T('5A'),src)
    row(G,'5B','Supply to SEZ without payment of tax',T('5B'),src)
    row(G,'5C','Supplies on which the recipient pays tax on reverse charge',T('5C'),src)
    row(G,'5C1','Supplies on which an e-commerce operator pays tax under section 9(5)',zero,NO)
    row(G,'5D','Exempted',T('5D'),src); row(G,'5E','Nil rated',T('5E'),src); row(G,'5F','Non-GST supply',T('5F'),src)
    row(G,'5G','Sub-total (A to F)',expr(G,[(t,1) for t in ('5A','5B','5C','5C1','5D','5E','5F')]),CALC,'t')
    row(G,'5H','Credit notes on the above (less)',T('5H',-1),src); row(G,'5I','Debit notes on the above (add)',T('5I'),src)
    for t,l in (('5J','Amendments: increased'),('5K','Amendments: reduced')): row(G,t,l,zero,NO)
    row(G,'5L','Sub-total (H to K)',expr(G,[('5H',-1),('5I',1),('5J',1),('5K',-1)]),CALC,'t')
    row(G,'5M','Turnover on which tax is not to be paid (G + L)',expr(G,[('5G',1),('5L',1)]),CALC,'t')
    row(G,'5N','Total turnover including advances (4N + 5M - 4G - 4G1)',expr(G,[('4N',1),('5M',1),('4G',-1),('4G1',-1)]),CALC,'t')
    if sa and 'returns' in sa:
        row(G,'3B','Check: supplies declared in GSTR-3B (3.1 a, b and d)',sa['returns'],B3)
        diff=expr(G,[('3B',1),('4N',-1),('5A',-1),('5B',-1)]); diff[0]+=f"-({sa.get('notes5',{}).get('zero',0)})"
        row(G,'Diff','Check: GSTR-3B less (4N + zero rated without payment, net of notes). Should be nil',diff,CALC,'t')
    section(G,'Table 6: ITC availed (tax columns only)')
    blank=['','','','']
    I3=(lambda k:['']+sa['itc3b'][k]) if sa else (lambda k:blank)
    total3b=['']+[round(sum(sa['itc3b'][f'4A({i})'][j] for i in range(1,6)),2) for j in range(3)] if sa else blank
    cy=it['cross'] if it else {}
    six1=['']+cy.get('6A1',[0,0,0]) if it else blank
    row(G,'6A','Total ITC availed through GSTR-3B (4A)',total3b,B3 if sa else NO)
    row(G,'6A1','ITC of preceding year availed this year',six1,BOOKS if it else NO)
    row(G,'6A2','Net ITC of this year (6A - 6A1)',['']+expr(G,[('6A',1),('6A1',-1)],'DEF'),CALC,'t')
    row(G,'6B','Inward supplies (other than imports and reverse charge): split into inputs, capital goods, input services',['']+[round(sa['itc3b']['4A(5)'][j]-cy.get('6A1',[0,0,0])[j],2) for j in range(3)] if sa else blank,'4A(5) less 6A1: split yourself',yellow=True)
    def rc(kind):
        v=[round(sum(rcm_tax(x)[i] for x in inp['rcm'] if x['type']==kind),2) for i in range(3)]; return ['']+v
    row(G,'6C','ITC on reverse charge: unregistered suppliers',rc(RCM_TYPES[0]),'Your input (RCM sheet)')
    row(G,'6D','ITC on reverse charge: registered suppliers',rc(RCM_TYPES[1]),'Your input (RCM sheet)')
    row(G,'6E','Import of goods',I3('4A(1)'),B3 if sa else NO)
    row(G,'6F','Import of services',I3('4A(2)'),B3 if sa else NO)
    row(G,'6G','ITC from ISD',I3('4A(4)'),B3 if sa else NO)
    row(G,'6H','ITC reclaimed (other than 6B)',blank,NO)
    section(G,'Table 7: ITC reversed and ineligible')
    rev=['']+[round(it['rev'][0][j]+it['rev'][1][j],2) for j in range(3)] if it else (['']+[round(sa['itc3b']['4B(1)'][j]+sa['itc3b']['4B(2)'][j],2) for j in range(3)] if sa else blank)
    row(G,'7I','Total ITC reversed (split into 7A to 7H by rule)',rev,B3+': split yourself',yellow=True)
    row(G,'7J','Net ITC available for utilisation (6A2 - 7I)',['']+expr(G,[('6A2',1),('7I',-1)],'DEF'),CALC,'t')
    section(G,'Table 8: ITC against GSTR-2B')
    row(G,'8A-8B','GSTR-2B figures and their reconciliation',blank,NO)
    row(G,'8C','ITC of this year first claimed in next year',['']+cy.get('8C',[0,0,0]) if it else blank,BOOKS if it else NO)
    section(G,'Table 9: tax payable and paid (this table: taxable column = tax payable)')
    pay=sa['payment'] if sa else None
    for i,h in enumerate(H):
        if pay:
            p=pay[h]; put(G,r,['9',f'{h}: payable per GSTR-3B | paid via IGST, CGST, SGST credit | paid in cash',sa['liability'][i],p[0],p[1],p[2],B3+f'; cash {p[3]:,.2f}']); r+=1
        else: row(G,'9'+h,h+' payable and paid',blank,NO)
    if pay: note(G,r,'In Table 9 rows the three tax columns are the IGST, CGST and SGST credit used.'); r+=1
    section(G,'Tables 10 to 17')
    for t,l in (('10','Supplies declared through amendments next year (+)'),('11','Supplies reduced through amendments next year (-)'),('12','ITC reversed next year')): row(G,t,l,blank,NO)
    row(G,'13','ITC of this year availed next year',['']+cy.get('13',[0,0,0]) if it else blank,BOOKS if it else NO)
    for t,l in (('14','Differential tax paid on 10 and 11'),('15-16','Demands, refunds, composition, job work'),('17-18','HSN summary')): row(G,t,l,blank,NO)
    widths(G,[8,70,18,16,16,16,30]); G.freeze_panes='C4'
    # ---------- GSTR-9C ----------
    at.clear(); r=4; sheet(C,'GSTR-9C'); v=inp['nine_c']; val=lambda k,d='':[v.get(k,d),'','','']
    section(C,'Table 5: reconciliation of gross turnover')
    fb=from_books(sa); auto='From books: confirm with audited accounts'
    def nine(k,l,d):
        row(C,k,l,val(k,fb.get(k,d)),YOU if k in v or k not in fb else auto,yellow=True)
    nine('5A','Turnover as per audited financial statements','')
    for k,l,sign in ADJ: nine(k,('Other reasons, including sale of capital assets (+ or -)' if k=='5O' else l)+(' (subtract: enter as positive)' if sign<0 else ''),0)
    row(C,'5P','Annual turnover after adjustments',['='+f"C{at[('GSTR9C','5A')]}"+''.join(f"{'+' if s_>0 else '-'}C{at[('GSTR9C',k)]}" for k,_,s_ in ADJ),'','',''],CALC,'t')
    row(C,'5Q','Turnover as declared in annual return (GSTR-9: 5N + 10 - 11)',[f"=GSTR9!C{_find(G,'5N')}+GSTR9!C{_find(G,'10')}-GSTR9!C{_find(G,'11')}",'','',''],CALC)
    row(C,'5R','Unreconciled turnover (Q - P): give reasons in Table 6',[f"=C{at[('GSTR9C','5Q')]}-C{at[('GSTR9C','5P')]}",'','',''],CALC,'t')
    row(C,'6','Reasons for unreconciled turnover',['','','',''],YOU)
    section(C,'Table 7: reconciliation of taxable turnover')
    row(C,'7A','Annual turnover after adjustments (5P)',[f"=C{at[('GSTR9C','5P')]}",'','',''],CALC)
    n5=lambda k:(sa or {}).get('notes5',{}).get(k,0)
    row(C,'7B','Exempted, nil rated, non-GST and no-supply turnover',[f"=GSTR9!C{_find(G,'5D')}+GSTR9!C{_find(G,'5E')}+GSTR9!C{_find(G,'5F')}+{n5('exempt')}",'','',''],CALC)
    row(C,'7C','Zero rated supplies without payment of tax',[f"=GSTR9!C{_find(G,'5A')}+GSTR9!C{_find(G,'5B')}+{n5('zero')}",'','',''],CALC)
    row(C,'7D','Supplies on which the recipient pays tax on reverse charge',[f"=GSTR9!C{_find(G,'5C')}+{n5('rcm')}",'','',''],CALC)
    row(C,'7E','Taxable turnover (A - B - C - D)',[f"=C{r-4}-C{r-3}-C{r-2}-C{r-1}",'','',''],CALC,'t')
    row(C,'7F','Taxable turnover as declared in annual return (4N - 4G)',[f"=GSTR9!C{_find(G,'4N')}-GSTR9!C{_find(G,'4G')}",'','',''],CALC)
    row(C,'7G','Unreconciled taxable turnover (F - E)',[f"=C{r-1}-C{r-2}",'','',''],CALC,'t')
    section(C,'Table 9: rate-wise tax liability (supplies with tax only; exempt and without-payment supplies are deducted in Table 7)')
    first=r
    for rate,vals in ([x for x in sa['rates'] if x[0]!=0] if sa else []): row(C,'9',f'Outward supplies at {rate}%' if rate!='Review' else 'Rate still to be entered',vals,BOOKS)
    for rate in sorted({x['rate'] for x in inp['rcm']}):
        mine=[x for x in inp['rcm'] if x['rate']==rate]
        row(C,'9',f'Reverse charge inward supplies at {rate:g}%',[round(sum(x['taxable'] for x in mine),2)]+[round(sum(rcm_tax(x)[i] for x in mine),2) for i in range(3)],'Your input (RCM sheet)')
    row(C,'9P','Total liability as computed',[f'=SUM({c}{first}:{c}{r-1})' if r>first else 0 for c in 'CDEF'],CALC,'t')
    if sa:
        row(C,'9Q','Tax paid / payable as per GSTR-3B (outward and reverse charge)',['']+[round(sa['liability'][i],2) for i in range(3)],B3)
        row(C,'9R','Unreconciled payment (Q - P)',['']+[f'={c}{r-1}-{c}{r-2}' for c in 'DEF'],CALC,'t')
    section(C,'Table 12: reconciliation of ITC')
    c12=cy.get('12C',[0,0,0]); py=cy.get('6A1',[0,0,0])
    # ITC booked in this year's accounts = availed, less reversed, less earlier-year credit, plus credit still to be claimed
    booked=[round(it['books'][j]-it.get('bookrev',[0,0,0])[j]-py[j]+c12[j],2) for j in range(3)] if it else [0,0,0]
    keys=['12A_'+h for h in H]; typed=any(k in v for k in keys)
    row(C,'12A','ITC as per audited financial statements for this year',['']+[v.get(k,booked[j] if it else '') for j,k in enumerate(keys)],YOU if typed else ('From books: confirm with audited accounts' if it else NO),yellow=True)
    row(C,'12B','ITC booked in earlier years, claimed this year: nil here, as 12E already leaves this credit out (GSTR-9 6A1)',['',0,0,0],CALC)
    row(C,'12C','ITC booked this year, to be claimed later',['']+c12,BOOKS if it else NO)
    row(C,'12D','ITC that should be availed (A + B - C)',['']+expr(C,[('12A',1),('12B',1),('12C',-1)],'DEF'),CALC,'t')
    row(C,'12E','ITC claimed in annual return (GSTR-9 7J)',['']+[f"=GSTR9!{c}{_find(G,'7J')}" for c in 'DEF'],CALC)
    row(C,'12F','Unreconciled ITC (D - E)',['']+expr(C,[('12D',1),('12E',-1)],'DEF'),CALC,'t')
    for t,l in (('13','Reasons for unreconciled ITC'),('14','Expense-head wise ITC (optional table)')): row(C,t,l,['','','',''],NO)
    due=payable(P,head,sa,it,v,G,C,at,inp['rcm'])
    row(C,'Part V','Additional liability recommended: tax only, interest not worked out (see Payable_Excess sheet)',
        ['']+[f'=Payable_Excess!{c}{due}' for c in 'BCD'] if due else ['','','',''],'Proposed: confirm before paying' if due else NO,yellow=True)
    widths(C,[8,70,18,16,16,16,30]); C.freeze_panes='C4'
    put(N,1,['Point to check'],'h')
    for i,x in enumerate(checks(s,inp)+['12B is left nil because 12E (GSTR-9 7J) already excludes earlier-year credit. If such credit was booked in this year\'s accounts and is inside your 12A figure, explain it in Table 13.',
            'Table numbering and instructions change from year to year. Check each row against the form for this year before filing.',
            'Advances, amendments, GSTR-2B and HSN are not worked out by this tool.'],2):
        put(N,i,[x]); N.cell(i,1).alignment=Alignment(wrap_text=True,vertical='top')
    widths(N,[120])
    highlight.apply(wb); wb.save(out); fill(out)

TOL=10  # differences up to this are treated as rounding

def payable(P,head,sa,it,v,G,C,at,rcm):
    """What is short paid, excess paid, unclaimed or over-claimed, head by head. Returns the row holding the amount to pay."""
    put(P,1,['Payable and excess summary: proposed, confirm the reason for each difference before acting']); P.cell(1,1).font=Font(bold=True,size=13)
    put(P,2,[f'Differences up to Rs {TOL} are treated as rounding. One tax head is never set off against another, or excess against shortfall.'])
    put(P,3,['Particulars','IGST','CGST','SGST','What to do'],'h'); r=4
    def line(label,vals,remark='',kind='',yellow=False):
        nonlocal r
        put(P,r,[label]+vals+[remark],kind)
        for c in (1,5): P.cell(r,c).alignment=Alignment(wrap_text=True,vertical='top')
        if yellow:
            for c in range(2,5): P.cell(r,c).fill=YELLOW
        r+=1; return r-1
    def over(a,b): return [f'=IF({c}{a}-{c}{b}>{TOL},{c}{a}-{c}{b},0)' for c in 'BCD']
    out=bool(sa and 'returns' in sa); credit=bool(sa and it); owe=[]
    if out:
        a=line('Output tax as per books (GSTR-9 4N)',[f"=GSTR9!{c}{_find(G,'4N')}" for c in 'DEF'],'Includes the reverse charge lines you entered')
        b=line('Output tax as declared in GSTR-3B',[f"=GSTR9!{c}{_find(G,'3B')}" for c in 'DEF'])
        owe.append(line('Output tax short paid',over(a,b),'Pay through DRC-03 with interest, unless already paid','t'))
        line('Output tax paid in excess',over(b,a),'Enter the reverse charge lines first: part of this may be reverse charge tax' if any(abs(sum(rcm_tax(x)[i] for x in rcm)-sa['rcm3b'][i+1])>1 for i in range(3)) else 'No payment. Check the books first; any refund is a separate claim','t')
    else: line('Output tax: generate the sales reconciliation again',['','',''])
    if credit:
        a=line('ITC that should be availed as per books (GSTR-9C 12D)',[f"=GSTR9C!{c}{at[('GSTR9C','12D')]}" for c in 'DEF'])
        b=line('ITC claimed in annual return (GSTR-9C 12E)',[f"=GSTR9C!{c}{at[('GSTR9C','12E')]}" for c in 'DEF'])
        y=int(head['fy'][:4])+1
        line('ITC in books not claimed',over(a,b),f'Cannot be claimed in GSTR-9 or 9C. General time limit: 30/11/{y}','t')
        owe.append(line('ITC claimed in excess of books',over(b,a),'Check for earlier-year credit or unbooked invoices; if truly excess, reverse or pay through DRC-03 with interest','t'))
    else: line('ITC: run both the sales and the input tax credit reconciliations',['','',''])
    if not owe: return None
    paid=line('Less: already paid by DRC-03 or a later GSTR-3B (your input)',[v.get('PAID_'+h,0) for h in H],'',yellow=True)
    due=line('Proposed amount payable (tax only)',[f"=MAX(0,{'+'.join(c+str(x) for x in owe)}-{c}{paid})" for c in 'BCD'],'Interest is not worked out','t')
    widths(P,[62,18,18,18,60]); return due

def _find(ws,table):
    return next(i for i in range(1,ws.max_row+1) if ws.cell(i,1).value==table)
