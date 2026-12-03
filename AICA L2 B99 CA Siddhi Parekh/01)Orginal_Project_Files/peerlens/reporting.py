"""Local demo report generation. No external resources, no executable cell content."""
from collections import Counter, defaultdict
from datetime import datetime, date, timezone
from decimal import Decimal
from pathlib import Path
import re, io, hashlib, math
from xml.sax.saxutils import escape
from .engine import group
from .store import display_date, DEMO_USER, indian_number
from .vault import atomic, verify_audit
from .professional import CREATOR, professional
NAVY='#142D4F'; TEAL='#16848A'; GOLD='#D8B66B'; LIGHT='#F4F7FB'
ANNEX='ICAI Annexure C'
ANNEX_HEADERS=['Sr. No.','Name/Code of client','HO/Name of Branch','Name of signing Partner','Relevant Clause 21 & 22 (A to K)','Financial Year(s) of sample taken','Central Statutory Audit','Statutory Audit (including branch audit)','Tax Audit','Internal Audit','*Others (specify nature of assignment)']
NOTES=['Multiple samples of one client for different years count as one for the same service type.','Each type of assurance service for the same client counts separately.','Under Others, specify the nature of the engagement.','Source: supplied ICAI Sample Selection Criteria, Annexure C, PDF page 5. Separate rows preserve signing partner/location/year detail; distinct client/service groups determine the sample count. Financial years shown are signing years; underlying engagement years are in the selection register.']
REPORT_NAMES=['Executive Summary','Practice Unit Profile','Partner Master','Branch Master','Financial Information','Partner-wise UDIN Summary','Year-wise UDIN Summary','Consolidated Engagement Register','Duplicate and Revoked UDINs','Validation and Exceptions','Form 1 Reconciliation','Minimum Sample Size','Mandatory Criteria Compliance','Final Sample Selection','ICAI Annexure C','Selection Justification','Reviewer Modification History','Audit Trail']
FOCUSED_REPORT_NAMES=['Executive Summary','Final Sample Selection','Selection Coverage','ICAI Annexure C']
SHEET_NAMES={n: n if len(n)<=31 else 'Consolidated Register' for n in set(REPORT_NAMES+FOCUSED_REPORT_NAMES)}

def redact(value):
    if not isinstance(value,str):return value
    # Suppress common full PAN/UDIN and demo identifiers anywhere in free text.
    value=re.sub(r'\b[A-Z]{5}[0-9]{4}[A-Z]\b','[PAN masked]',value,flags=re.I)
    value=re.sub(r'\b\d{8}[A-Z0-9]{10}\b','[UDIN masked]',value,flags=re.I)
    value=re.sub(r'\bDEMO-(?:PAN|CLIENT|UDIN)-[A-Za-z0-9_-]+','[identifier masked]',value,flags=re.I)
    return ''.join(c if c in '\n\t' or ord(c)>=32 else ' ' for c in value)

def client(r):return 'CL-'+r['token'] if r['token'] else 'Unidentified'
def ref(r):return 'REF-'+hashlib.sha256(r['id'].encode()).hexdigest()[:16]
def status(s):
    e=s.engine
    if professional(s):return 'REVIEWER-FINALISED PROPOSAL' if e.approved and e.selected and all(r[2] not in ('Pending','Unmet') for r in e.results()) else 'PROVISIONAL DRAFT'
    if getattr(e,'focused',False):return 'FINALISED PROVISIONAL DEMO' if e.approved and e.selected and all(r[2] not in ('Pending','Unmet') for r in e.results()) else 'PROVISIONAL DRAFT'
    return 'APPROVED DEMO' if e.approved and e.selected and all(r[2] not in ('Pending','Unmet') for r in e.results()) else 'DRAFT / NOT APPROVED'
def money(v):return float(Decimal(v)/100) if v is not None else None

def focused_reports(s):
    e=s.engine;p=s.project();c=e.counts();eligible=e.eligible();selected=[r for r in eligible if r['id'] in e.selected];groups=sorted({group(r) for r in selected});gn={g:i+1 for i,g in enumerate(groups)};selected.sort(key=lambda r:(gn[group(r)],r['year'],r['partner'],r['id']));ps={r['id']:r['name'] for r in s.partners()};bs={r['id']:r['name'] for r in s.branches()};base,full,note=e.minimum(eligible);reports={}
    def add(n,h,rows):reports[n]=(h,[[redact(v) for v in r] for r in rows])
    add('Executive Summary',['Metric','Value'],[['Report status',status(s)],['Practice Unit',p['pu_name']],['Review period',display_date(p['review_start'])+' to '+display_date(p['review_end'])],['Source UDIN rows',c['raw']],['Countable population',c['groups']],['Revenue-band minimum (provisional)',base],['Requested sample count',e.requested or 'Automatic minimum'],['Selected instances',len(selected)],['Countable selected samples',len(groups)],['Unresolved source records',c['exceptions']],['Calculation basis',note],['Reviewer rationale',e.rep],['Limitations','Selection proposal; no Form 1 ingestion. Evidence completeness, age/scope and unassessed criteria require independent reviewer verification.']])
    add('Final Sample Selection',['Sample no.','Client code',('Client name' if professional(s) else 'Client name (synthetic)'),'Signing partner','Branch','Signing FY','Service','UDIN suffix','Source file / worksheet / row','Selection reason'],[[gn[group(r)],client(r),r['client'],ps.get(r['partner'],r['partner']),bs.get(r['branch'],r['branch']),r['year'],r['service'],'…'+r['udin'][-10:],f"{r['source']} / {r['sheet']} / {r['row']}",'; '.join(e.selected[r['id']])] for r in selected])
    if e.partial_intake():
        h,rows=reports['Final Sample Selection'];h.insert(7,'Client turnover (INR lakh)')
        for row,r in zip(rows,selected):row.insert(7,r['turnover']*100 if r['turnover'] is not None else None)
    add('Selection Coverage',['Rule','Condition','Result','Coverage / limitation'],e.results())
    ag=defaultdict(set)
    for r in selected:ag[(group(r),r['partner'],r['branch'],r['category'] if e.partial_intake() and r['category'] in 'ABCDEFGHIJK' and r['category'] else 'Not assessed')].add(r['year'])
    ann=[]
    for (g,partner,branch,category),years in sorted(ag.items(),key=lambda item:(gn[item[0][0]],item[0][1:])):
        t=g[1];cols=['']*5;idx=0 if t.startswith('Central Statutory') else 1 if t in ('Statutory Audit','Statutory Bank Branch Audit') else 2 if t=='Tax Audit' else 3 if t=='Internal Audit' else 4;cols[idx]=t
        ann.append([len(ann)+1,'CL-'+g[0],bs.get(branch,branch),ps.get(partner,partner),category,', '.join(sorted(years)),*cols])
    add(ANNEX,ANNEX_HEADERS,ann)
    return reports

def build_reports(s):
    if getattr(s.engine,'focused',False):return focused_reports(s)
    e=s.engine;p=s.project();c=e.counts();eligible=e.eligible();eligible_ids={r['id'] for r in eligible};byid={r['id']:r for r in e.rows};selected=[r for r in eligible if r['id'] in e.selected];groups={group(r) for r in selected};issues=e.issues();unresolved=e.unresolved();ps={r['id']:r['name'] for r in s.partners()};bs={r['id']:r['name'] for r in s.branches()};target,full,note=e.minimum(eligible);results=e.results();state=status(s);reports={}
    def add(n,h,rows):reports[n]=(h,[[redact(v) for v in r] for r in rows])
    add(REPORT_NAMES[0],['Metric','Value'],[['Report status',state],['Practice Unit',p['pu_name']],['Review period',display_date(p['review_start'])+' to '+display_date(p['review_end'])],['Reviewer',p['reviewer_id']],['Source rows',c['raw']],['Unique UDINs',c['unique']],['Eligible clients',c['clients']],['Eligible instances',c['engagements']],['Countable population',c['groups']],['Unresolved records',c['exceptions']],['Prescribed minimum',target],['Selected instances',len(selected)],['Countable selected groups',len(groups)],['Selected partners',len({r['partner'] for r in selected})],['Selected signing years',len({r['year'] for r in selected})],['Selected locations',len({r['branch'] for r in selected})],['Selected service types',len({r['service'] for r in selected})],['Pending/unmet rule checks',sum(x[2] in ('Pending','Unmet') for x in results)],['Seed',e.seed],['Review rationale',e.rep],['Scope','Synthetic demonstration only; no professional certification.']])
    add(REPORT_NAMES[1],['Field','Value'],[[k.replace('_',' ').title(),display_date(v) if k in ('established_on','application_date','appointment_date','review_start','review_end') and v else v] for k,v in p.items() if k not in ('email','contact','head_office','id')])
    add(REPORT_NAMES[2],['Code','Partner','Role','Office','Joined','Retired','Assurance'],[[r['id'],r['name'],r['role'],r['branch_name'],display_date(r['joined_on']),display_date(r['left_on']),r['assurance_status']] for r in s.partners()])
    add(REPORT_NAMES[3],['Code','Office','City','State','Head office','Assurance','Staff'],[[r['id'],r['name'],r['city'],r['state'],'Yes' if r['is_ho'] else 'No',r['assurance_status'],r['staff']] for r in s.branches()])
    add(REPORT_NAMES[4],['FY','Total PU revenue (INR)','Assurance functions (INR)','Revenue from assurance clients (INR)','Tax (INR)','Other (INR)','Staff','Articles'],[[r['fy'],*[money(r[k]) for k in ('total_pu_revenue','assurance_function_revenue','revenue_from_assurance_clients','tax_paise','other_paise')],r['staff'],r['articles']] for r in s.finance()])
    for n,k,values in [(REPORT_NAMES[5],'partner',list(ps)),(REPORT_NAMES[6],'year',[r['fy'] for r in s.years()])]:
        values=list(dict.fromkeys(values+sorted({r[k] for r in e.rows})))
        add(n,['Partner' if k=='partner' else 'Signing FY','Source rows','Eligible instances','Selected instances','Selected groups'],[[ps.get(v,v) if k=='partner' else v or 'Unknown',sum(r[k]==v for r in e.rows),sum(r[k]==v for r in eligible),sum(r[k]==v for r in selected),len({group(r) for r in selected if r[k]==v})] for v in values])
    add(REPORT_NAMES[7],['Reference','Client code','Partner','Branch','Signing date','Generation date','Signing FY','Engagement FY','Service','A–K','UDIN status','Eligibility','Source file','Worksheet','Row'],[[ref(r),client(r),ps.get(r['partner'],'Unmapped'),bs.get(r['branch'],'Unmapped'),display_date(r['signed']),display_date(r['generated']),r['year'],r['fy'],r['service'],r['category'],r['status'],'Eligible' if r['id'] in eligible_ids else '; '.join(issues.get(r['id'],['Linked engagement duplicate'])),r['source'],r['sheet'],r['row']] for r in e.rows])
    add(REPORT_NAMES[8],['Reference','Client code','Status','Issue','Resolution'],[[ref(r),client(r),r['status'],'; '.join(issues.get(r['id'],[])),r['resolution']] for r in e.rows if r['status']=='revoked' or any('duplicate' in x.lower() for x in issues.get(r['id'],[]))])
    add(REPORT_NAMES[9],['Reference','Issue','Disposition','Evidence / resolution'],[[ref(r),'; '.join(issues.get(r['id'],[])) or 'Resolved correction','Pending' if r['id'] in unresolved else 'Resolved / excluded / informational',r['resolution']] for r in e.rows if r['id'] in issues or r['resolution']])
    add(REPORT_NAMES[10],['Basis','Partner / Category','Year / Service','Derived','Declared','Status'],[['Partner/year',ps.get(a,a),b,c,d,f] for a,b,c,d,f in e.reconciliation()]+[['Category/service',a,b,c,d,f] for a,b,c,d,f in e.category_recon()])
    amounts=[r['revenue_from_assurance_clients'] for r in s.finance()];avg=money(sum(amounts))/len(amounts) if amounts and all(x is not None for x in amounts) else None
    add(REPORT_NAMES[11],['Metric','Value'],[['Age basis',e.age],['Average annual assurance-client revenue (INR)',avg],['Countable population',c['groups']],['Minimum',target],['Full population required','Yes' if full else 'No'],['Calculation / limitations',note],['Source','ICAI Sample Selection Criteria, Annexure B, p. 3']])
    add(REPORT_NAMES[12],['Rule','Condition','Status','Detail'],results)
    # Each selected instance stays visible; a shared client-service group code prevents double count.
    ordered=sorted(groups);groupnum={g:i+1 for i,g in enumerate(ordered)}
    selected.sort(key=lambda r:(groupnum[group(r)],r['year'],r['partner'],r['id']))
    add(REPORT_NAMES[13],['Group no.','Reference','Client code','Partner','Branch','Signing FY','Engagement FY','Service','Category','Reason'],[[groupnum[group(r)],ref(r),client(r),ps.get(r['partner'],r['partner']),bs.get(r['branch'],r['branch']),r['year'],r['fy'],r['service'],r['category'],'; '.join(e.selected[r['id']])] for r in selected])
    ag=defaultdict(set)
    for r in selected:ag[(group(r),r['partner'],r['branch'],r['category'])].add(r['year'])
    ann=[]
    for (g,partner,branch,cat),years in sorted(ag.items(),key=lambda item:(groupnum[item[0][0]],item[0][1:])):
        t=g[1];cols=['']*5;idx=0 if t.startswith('Central Statutory') else 1 if t in ('Statutory Audit','Statutory Bank Branch Audit') else 2 if t=='Tax Audit' else 3 if t=='Internal Audit' else 4;cols[idx]=t
        ann.append([len(ann)+1,'CL-'+g[0],bs.get(branch,branch),ps.get(partner,partner),cat,', '.join(sorted(years)),*cols])
    add(ANNEX,ANNEX_HEADERS,ann)
    add(REPORT_NAMES[15],['Group no.','Client code','Service','Reference','Selection reason'],[[groupnum[group(r)],client(r),r['service'],ref(r),'; '.join(e.selected[r['id']])] for r in selected])
    history=[]
    for i,h in enumerate(e.history,1):
        if h[0]=='modified':history.append([i,'Modified',len(h[1]),len(h[2]),h[3]])
        elif h[0]=='invalidated':history.append([i,'Invalidated',len(h[1]),0,h[2]])
        elif h[0]=='correction':history.append([i,'Record correction',None,None,h[-1]])
        else:history.append([i,'Generated (seed '+str(h[0])+')',None,len(h[1]),'Draft generated'])
    history.append([len(history)+1,state,None,len(selected),e.rep])
    add(REPORT_NAMES[16],['Event','Action','Before instances','After instances','Rationale'],history)
    add(REPORT_NAMES[17],['UTC timestamp','Actor','Action','Object','Detail','Digest'],[[r[k] for k in ('at_utc','actor_id','action','object_token','detail_redacted','digest')] for r in s.rows('SELECT * FROM audit_event ORDER BY id')])
    return reports

def ensure_exportable(s,only=None):
    e=s.engine
    if getattr(e,'focused',False) and only in (None,'Final Sample Selection',ANNEX):
        if e.partial_intake():
            from .revised_selection import REVISION
            if e.selected and e.selection_rule_revision!=REVISION:raise ValueError('This selection uses earlier rules. Preserve your original backup and regenerate samples using the revised engine before exporting.')
        eligible={r['id'] for r in e.eligible()}
        if not e.selected or not set(e.selected)<=eligible:raise ValueError('No valid samples to export. Open Automated Sampling, click Generate samples, and verify the selected count before exporting. Changes to input data invalidate the previous selection.')
    if professional(s) and not getattr(s,'confidentiality',False):raise ValueError('Confirm the confidentiality declaration in Security & Privacy before export.')

def excel_bytes(s,only=None):
    ensure_exportable(s,only)
    import xlsxwriter
    if not verify_audit(s):raise ValueError('Audit integrity check failed.')
    reports=build_reports(s);out=io.BytesIO();w=xlsxwriter.Workbook(out,{'in_memory':True,'strings_to_formulas':False,'strings_to_urls':False});w.set_properties({'title':'PeerLens Assurance – Selection report','author':'CA SIDDHI PAREKH','comments':'Reviewer verification required; not professional certification.'})
    title=w.add_format({'bold':True,'font_size':16,'font_color':'#FFFFFF','bg_color':NAVY,'valign':'vcenter'})
    meta=w.add_format({'font_color':NAVY,'bg_color':'#E9EFF7','text_wrap':True,'valign':'vcenter'})
    head=w.add_format({'bold':True,'font_color':'#FFFFFF','bg_color':TEAL,'text_wrap':True,'valign':'vcenter','border':1,'border_color':'#CBD5E1'})
    body=[w.add_format({'bg_color':color,'font_color':NAVY,'text_wrap':True,'valign':'top','bottom':1,'bottom_color':'#E1E8EF'}) for color in ('#FFFFFF',LIGHT)]
    amt=[w.add_format({'bg_color':color,'font_color':NAVY,'num_format':'[$-en-IN]#,##0.00','valign':'top'}) for color in ('#FFFFFF',LIGHT)]
    datefmt=[w.add_format({'bg_color':color,'font_color':NAVY,'num_format':'dd-mm-yyyy','valign':'top'}) for color in ('#FFFFFF',LIGHT)];integer=w.add_format({'num_format':'0','font_color':NAVY}); p=s.project(); stamp=datetime.now().strftime('%d-%m-%Y %H:%M')
    chosen=[only] if only else (FOCUSED_REPORT_NAMES if getattr(s.engine,'focused',False) else REPORT_NAMES)
    for n in chosen:
        headers,rows=reports[n];sh=w.add_worksheet(SHEET_NAMES[n]);sh.hide_gridlines(2);sh.set_tab_color(TEAL if n!=ANNEX else GOLD);last=len(headers)-1
        sh.merge_range(0,0,0,last,'PEERLENS ASSURANCE | '+n,title);sh.set_row(0,29)
        sh.merge_range(1,0,1,last,redact(p['pu_name'])+' | '+display_date(p['review_start'])+' to '+display_date(p['review_end']),meta);sh.set_row(1,25)
        sh.merge_range(2,0,2,last,status(s)+(' • PROFESSIONAL' if professional(s) else ' • SYNTHETIC DATA')+' • CONFIDENTIAL – PEER REVIEW PURPOSE ONLY'+(' • Verify unassessed criteria in Selection Coverage' if s.engine.partial_intake() else ''),meta);sh.set_row(2,28)
        sh.merge_range(3,0,3,last,'Reviewer: '+redact(p['reviewer_id'])+' | Generated: '+stamp+' | '+CREATOR,meta);sh.set_row(3,24)
        hr=4
        if n==ANNEX:
            sh.merge_range(4,0,4,5,'Suggested Format for List of Samples Selected',head);sh.merge_range(4,6,4,10,'Type of Engagement',head);hr=5
        for j,h in enumerate(headers):sh.write_string(hr,j,h,head)
        sh.set_row(hr,52 if n==ANNEX else 34)
        widths=[]
        for j,h in enumerate(headers):
            mx=max([len(h)]+[len(str(row[j] or '')) for row in rows[:200]]);width= min(44,max(13,mx*.85+2))
            if n==ANNEX:width=[8,31,24,25,15,17,22,23,15,15,24][j]
            sh.set_column(j,j,width);widths.append(width)
        for i,row in enumerate(rows,hr+1):
            for j,v in enumerate(row):
                if v is None:sh.write_blank(i,j,None,body[i%2])
                elif isinstance(v,(int,float,Decimal)) and not isinstance(v,bool):sh.write_number(i,j,float(v),amt[i%2] if 'INR' in headers[j] or (n==REPORT_NAMES[11] and j==1 and 'INR' in str(row[0])) else body[i%2])
                elif headers[j] in ('Signing date','Generation date','Joined','Retired') and isinstance(v,str) and re.fullmatch(r'\d{2}-\d{2}-\d{4}',v):sh.write_datetime(i,j,datetime.strptime(v,'%d-%m-%Y'),datefmt[i%2])
                else:sh.write_string(i,j,str(v),body[i%2])
            lines=max([1]+[math.ceil(len(str(v or ''))/max(8,widths[j]-2)) for j,v in enumerate(row)])
            sh.set_row(i,min(180,max(20,15*lines)))
        sh.freeze_panes(hr+1,0);sh.autofilter(hr,0,max(hr+1,hr+len(rows)),last)
        if n==ANNEX:
            for i,txt in enumerate(NOTES,hr+len(rows)+2):sh.merge_range(i,0,i,last,txt,meta);sh.set_row(i,30)
        if n==REPORT_NAMES[0] and not only and not getattr(s.engine,'focused',False):
            # Cached formula values are computed from the same immutable snapshot. Other figures remain explicit snapshot counts.
            for metric,source,source_col in [('Selected instances',REPORT_NAMES[13],0),('Source rows',REPORT_NAMES[7],0)]:
                pos=next(i for i,row in enumerate(rows,hr+1) if row[0]==metric);count=len(reports[source][1]);end=5+count
                if count:sh.write_formula(pos,1,f'=COUNTA(\'{SHEET_NAMES[source]}\'!A6:A{end})',integer,count)
        sh.set_landscape();sh.set_paper(9);sh.fit_to_pages(1,0);sh.repeat_rows(hr);sh.set_footer('&LConfidential&CPage &P of &N&R'+CREATOR)
    w.close();return out.getvalue()

def pdf_bytes(s,only=None):
    ensure_exportable(s,only)
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import A4, landscape
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, LongTable, TableStyle, PageBreak
    if not verify_audit(s):raise ValueError('Audit integrity check failed.')
    reports=build_reports(s);out=io.BytesIO();size=landscape(A4);p=s.project();state=status(s)
    doc=SimpleDocTemplate(out,pagesize=size,leftMargin=30,rightMargin=30,topMargin=74,bottomMargin=40,title='PeerLens Assurance – Selection report',author='CA SIDDHI PAREKH')
    styles=getSampleStyleSheet();styles.add(ParagraphStyle(name='CellPL',fontName='Helvetica',fontSize=8,leading=10,textColor=colors.HexColor(NAVY),splitLongWords=True));styles.add(ParagraphStyle(name='HeadPL',parent=styles['CellPL'],fontName='Helvetica-Bold',textColor=colors.white));styles.add(ParagraphStyle(name='NotePL',parent=styles['CellPL'],fontSize=9,leading=12));styles['Heading1'].textColor=colors.HexColor(NAVY)
    def par(v,sty='CellPL'):
        if v is None:v=''
        if isinstance(v,float):
            whole,frac=f'{v:.2f}'.split('.');v=indian_number(int(whole))+'.'+frac
        elif isinstance(v,int) and not isinstance(v,bool):v=indian_number(v)
        t=escape(str(v).replace('₹','INR ').replace('…','...').replace('–','-').replace('—','-').replace('≥','>=')).replace('\n','<br/>');return Paragraph(t,styles[sty])
    def page(canvas,doc):
        canvas.saveState();W,H=size;canvas.setFillColor(colors.HexColor(NAVY));canvas.rect(0,H-46,W,46,fill=1,stroke=0);canvas.setFillColor(colors.HexColor(GOLD));canvas.setFont('Helvetica-Bold',14);canvas.drawString(30,H-20,'PEERLENS ASSURANCE');canvas.setFont('Helvetica',8);canvas.setFillColor(colors.white);canvas.drawString(30,H-34,redact(p['pu_name'])[:100]+' | '+display_date(p['review_start'])+' to '+display_date(p['review_end']));canvas.drawRightString(W-30,H-20,state+(' | PROFESSIONAL' if professional(s) else ' | SYNTHETIC DATA'));canvas.setFillColor(colors.HexColor(TEAL));canvas.setFont('Helvetica',8);canvas.drawString(30,20,'CONFIDENTIAL | '+CREATOR+' | '+datetime.now().strftime('%d-%m-%Y'));canvas.drawRightString(W-30,20,'Page '+str(doc.page));canvas.restoreState()
    chosen=[only] if only else (FOCUSED_REPORT_NAMES if getattr(s.engine,'focused',False) else [REPORT_NAMES[i] for i in (0,11,5,6,12,13,14,15,9,16)]);story=[]
    for ni,n in enumerate(chosen):
        if ni:story.append(PageBreak())
        headers,rows=reports[n];story.append(Paragraph(escape(n if n!=ANNEX else 'Annexure-C | Suggested Format for List of Samples Selected'),styles['Heading1']));story.append(Spacer(1,8));available=size[0]-60
        if s.engine.partial_intake() and n in ('Final Sample Selection',ANNEX):
            story.append(par('Selection proposal only. Verify unassessed criteria in Selection Coverage before reliance.','NotePL'));story.append(Spacer(1,6))
        if n==ANNEX:weights=[.045,.15,.105,.12,.075,.08,.09,.09,.07,.07,.105]
        elif len(headers)==2:weights=[.37,.63]
        else:weights=[max(1,min(3,max(len(h),max((len(str(row[j] or '')) for row in rows[:40]),default=0))/18)) for j,h in enumerate(headers)]
        widths=[available*x/sum(weights) for x in weights];data=[[par(h,'HeadPL') for h in headers]]+[[par(v) for v in row] for row in rows];span=[];repeat=1
        if n==ANNEX:data.insert(0,[par('Suggested Format','HeadPL'),*['']*5,par('Type of Engagement','HeadPL'),*['']*4]);span=[('SPAN',(0,0),(5,0)),('SPAN',(6,0),(10,0))];repeat=2
        tab=LongTable(data,colWidths=widths,repeatRows=repeat,splitByRow=1,splitInRow=1);tab.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,repeat-1),colors.HexColor(TEAL)),('VALIGN',(0,0),(-1,-1),'TOP'),('ROWBACKGROUNDS',(0,repeat),(-1,-1),[colors.white,colors.HexColor(LIGHT)]),('GRID',(0,0),(-1,-1),.35,colors.HexColor('#CCD7E2')),('LEFTPADDING',(0,0),(-1,-1),4),('RIGHTPADDING',(0,0),(-1,-1),4),('TOPPADDING',(0,0),(-1,-1),3 if n==REPORT_NAMES[0] else 5),('BOTTOMPADDING',(0,0),(-1,-1),3 if n==REPORT_NAMES[0] else 5)]+span));story.append(tab)
        if not rows:story.append(par('No records available.','NotePL'))
        if n==ANNEX:
            story.append(Spacer(1,10))
            for note in NOTES:story.append(par(note,'NotePL'));story.append(Spacer(1,4))
        if n in (REPORT_NAMES[0],ANNEX,REPORT_NAMES[16]):story.append(Spacer(1,15));story.append(par('Reviewer signature: _______________________   Date: __________________ (reviewer verification required)','NotePL'))
    doc.build(story,onFirstPage=page,onLaterPages=page);return out.getvalue()

def export_report(s,path,kind,only=None):
    if kind not in ('xlsx','pdf'):raise ValueError('Unknown report type.')
    data=excel_bytes(s,only) if kind=='xlsx' else pdf_bytes(s,only);atomic(path,data);digest=hashlib.sha256(data).hexdigest()
    with s.db:s.audit('Masked local '+kind.upper()+' report exported: '+(only or 'complete'),digest,'SHA-256 of exported bytes')
    return digest
