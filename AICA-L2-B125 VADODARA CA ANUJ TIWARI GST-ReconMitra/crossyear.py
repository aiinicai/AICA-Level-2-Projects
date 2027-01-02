"""Prior-year ITC availed this year, and this year's ITC availed next year: GSTR-9 and 9C view."""
from openpyxl.styles import PatternFill, Alignment
from openpyxl.worksheet.datavalidation import DataValidation
from sales_reco import M, put, note, widths

H=['IGST','CGST','SGST']
R37='Rule 37 / 37A reclaim'
TYPES={'PY':['First claim or other reclaim',R37],
       'CY':['New claim: domestic','New claim: import / RCM / ISD','Reclaim (not Rule 37 / 37A)',R37,'Not to be claimed']}
MONTHS=M+['Not yet availed']

def prefill(led,role,head_of):
    """Rows that the Pending ITC ledgers can show. The user confirms them."""
    rows={}
    def add(part,ref,month,h,amt):
        k=(part,ref,month)
        if k not in rows: rows[k]=dict(part=part,ref=ref,type=TYPES[part][0],month=month,booked='Yes',igst=0.0,cgst=0.0,sgst=0.0)
        rows[k][h.lower()]=round(rows[k][h.lower()]+amt,2)
    for n,l in led.items():
        h=head_of(n)
        if role(n)!='Pending ITC' or not h: continue
        brought=max(l['opening'],0)
        for e in sorted(l['entries'],key=lambda e:e['date']):
            if e['cr']<=0: continue
            used=min(e['cr'],brought); brought-=used   # oldest credit is used first
            if used>0 and any(role(c)=='Input tax' for c in e['counter']):
                add('PY','Released from pending ledger',M[(e['date'].month-4)%12],h,used)
        left=round(l['closing']-brought,2)
        if left>0: add('CY','Closing balance of pending ledger','Not yet availed',h,left)
    return list(rows.values())

def clean(rows):
    out=[]
    for x in rows:
        part=x.get('part')
        if part not in TYPES: continue
        y=dict(part=part,ref=str(x.get('ref') or '')[:120],type=x.get('type') if x.get('type') in TYPES[part] else TYPES[part][0],
            month=x.get('month') if x.get('month') in MONTHS else 'Not yet availed',booked='No' if x.get('booked')=='No' else 'Yes')
        for h in H: y[h.lower()]=round(float(x.get(h.lower()) or 0),2)
        out.append(y)
    return out

def sheet(wb,rows,fy,availed_row):
    """availed_row: row of the 4A(5) total on the Monthwise sheet (columns B to D)"""
    ws=wb.create_sheet('CrossYear_ITC',1); y=int(fy[:4]); prev=f'{y-1}-{y%100:02d}'; nxt=f'{y+1}-{(y+2)%100:02d}'
    note(ws,1,'ITC across years, for GSTR-9 and GSTR-9C',14,True)
    note(ws,2,'Yellow cells can be edited. Entries typed here are not read back by the tool: enter them in the tool to keep them.')
    r=4; spans={}
    for part,title,book in (('PY',f'A. ITC of {prev} (earlier year) availed in {fy}','Booked in an earlier year’s books? (record only)'),
                            ('CY',f'B. ITC of {fy} availed, or to be availed, in {nxt}',f'Booked in {fy} books?')):
        note(ws,r,title,11,True); put(ws,r+1,['Particulars','Type','GSTR-3B month availed',book,'IGST','CGST','SGST','Check'],'h'); r+=2; first=r
        mine=[x for x in rows if x['part']==part]
        for x in mine+[None]*8:
            put(ws,r,[x['ref'],x['type'],x['month'],x['booked'],x['igst'],x['cgst'],x['sgst']] if x else ['']*7,'i')
            for c in range(1,8): ws.cell(r,c).fill=PatternFill('solid',fgColor='FFF2CC')
            put_=ws.cell(r,8,f'=IF(AND(OR(C{r}="Nov",C{r}="Dec",C{r}="Jan",C{r}="Feb",C{r}="Mar"),B{r}<>"{R37}"),"After the 30 November limit?","")')
            put_.alignment=Alignment(wrap_text=True)
            r+=1
        spans[part]=(first,r-1)
        for col,vals in (('B',TYPES[part]),('C',MONTHS),('D',['Yes','No'])):
            dv=DataValidation(type='list',formula1='"'+','.join(vals)+'"'); ws.add_data_validation(dv); dv.add(f'{col}{first}:{col}{r-1}')
        r+=1
    def total(part,col,crit,availed=False):
        a,b=spans[part]; more=f',C{a}:C{b},"<>Not yet availed"' if availed else ''
        return '+'.join(f'SUMIFS({col}{a}:{col}{b},{c}{a}:{c}{b},"{v}"{more})' for c,v in crit)
    def line(label,exprs,kind=''):
        nonlocal r
        put(ws,r,[label,'','','']+exprs,kind); r+=1
    cy=TYPES['CY']
    note(ws,r,f'C. GSTR-9 of {fy}',11,True); put(ws,r+1,['Table','','','','IGST','CGST','SGST'],'h'); r+=2
    six=r; line('4A(5) ITC availed as per GSTR-3B (part of Table 6A)',[f'=Monthwise!{c}{availed_row}' for c in 'BCD'])
    line(f'6A1: ITC of {prev} availed this year',['='+total('PY',c,[('B',TYPES['PY'][0])]) for c in 'EFG'])
    line('4A(5) less 6A1: current-year part',[f'={c}{six}-{c}{six+1}' for c in 'EFG'],'t')
    line(f'8C: domestic ITC of {fy} first claimed in {nxt}',['='+total('CY',c,[('B',cy[0])],True) for c in 'EFG'])
    line(f'13: ITC of {fy} availed in {nxt}',['='+total('CY',c,[('B',v) for v in cy[:3]],True) for c in 'EFG'])
    r+=1; note(ws,r,f'D. GSTR-9C of {fy}, Table 12',11,True); put(ws,r+1,['Table','','','','IGST','CGST','SGST'],'h'); r+=2
    line('12C: booked this year, to be claimed in later years (less)',['='+total('CY',c,[('D','Yes')]) for c in 'EFG'])
    r+=1
    for t in ('8C and 13 count a row only once you pick the month it was availed.',
              'Table 6A also includes imports, reverse charge and ISD credit (4A(1) to 4A(4)), which this tool does not read.',
              'Rule 37 / 37A reclaims are left out of 6A1, 8C and 13. They go in Table 6H of the year of reclaim.',
              'Next-year claims count up to 30 November, or the date of filing the annual return if earlier.',
              'No 12B adjustment for earlier-year credit: Table 12E already leaves out 6A1 credit.'):
        note(ws,r,t); r+=1
    widths(ws,[56,32,22,24,15,15,15,28])
