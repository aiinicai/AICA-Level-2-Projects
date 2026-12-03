"""Simplified selection-only screens; no Form 1 questionnaire or reconciliation."""
from collections import Counter, defaultdict
from PySide6.QtWidgets import QGridLayout,QSpinBox,QInputDialog,QCheckBox,QDialog,QMessageBox,QHBoxLayout,QFileDialog
from .stage3_pages import StagePage,Intake,Mapping,Approval,Validation
from .pages import Editor,line,combo
from .widgets import heading,card,label,button,kpi,Table
from .store import display_date,rupees
from .engine import group
from .intake import SERVICES
from .focused import FocusedEngine
from .revised_selection import RULES, FACT_RULES, REVISION
from .engine import truth

class FocusIntake(Intake):
    def __init__(self,shell):
        StagePage.__init__(self,shell)
        heading(self.layout,'Data intake','UDIN Excel Import','Import one file for each partner containing all three years, or separate year-wise files.',[button('Select files',self.files),button('Select folder',self.folder,'Secondary')])
        w,l=card('Combined multi-year files supported','Excel row 1 must contain the headings. Non-UDIN summary worksheets are skipped and listed in the import summary. The signing date determines each review financial year.');l.addWidget(label('Import first: incomplete rows are retained. Saved Excel formula values are read without executing formulas; unavailable values are left blank. The standard template maps Name of Signing Partner and Name of Branch automatically. Match these names to your masters. For blank or absent columns, select the applicable partner and signing office in the mapping dialog. Leave year as All review years for a combined file. Use only data permitted by the active workspace.','Muted',True));l.addWidget(button('Clear imported population',self.clear,'Secondary'));self.layout.addWidget(w)
        w,l=card('Revise previously imported UDIN data','Remove only the affected partner / year, then use the scoped import button. All other imported rows remain. Back up the assignment first. Existing samples and evidence confirmations must be regenerated/reconfirmed after changes.')
        l.addWidget(button('Remove data by partner / financial year',lambda:self.act(self.remove_partner),'Secondary'))
        l.addWidget(button('Import revised data for partner / financial year',lambda:self.act(self.import_partner),'Gold'))
        self.layout.addWidget(w)
        self.table('Imported worksheets',['Source','Sheet','Header row','Mapping','Rows'],self.e.mappings)
        sets=self.e.source_sets();self.src,l=self.table('Remove a specific source worksheet',['Source','Worksheet','Active rows'],[[name,sheet,count] for _,name,sheet,count in sets],[key for key,_,_,_ in sets],subtitle='Useful for a complete revised worksheet or when its partner is still unassigned. Removes only the selected imported source, including unmatched rows.')
        l.addWidget(button('Remove selected source worksheet',lambda:self.act(self.remove_worksheet),'Secondary'));self.finish()
    def scope_fields(self,with_reason=False):
        partners=[('Choose signing partner','')]+[(p['name'],p['id']) for p in self.s.partners()]
        years=sorted({y['fy'] for y in self.s.years()}|{r['year'] for r in self.e.rows if r['year']})
        fields={'partner':('Signing partner',combo(partners)), 'year':('Signing financial year',combo([('All financial years (including unknown)','__ALL__')]+[(y,y) for y in years]+[('Missing / invalid signing date','')]))}
        if with_reason:fields['reason']=('Reason for revision',line())
        return fields
    def scope_value(self,d):
        return d['partner'],None if d['year']=='__ALL__' else d['year']
    def remove_partner(self):
        def save(d):
            partner,year=self.scope_value(d);rs=self.e.scope_rows(partner,year)
            if not rs:raise ValueError('No rows match this partner / year. Reconcile unmatched records first or remove their source worksheet.')
            if not d['reason'].strip():raise ValueError('Enter a reason for revision.')
            name=next(p['name'] for p in self.s.partners() if p['id']==partner)
            if not self.confirm(f'Remove {len(rs)} rows for {name} / {year if year is not None else "all financial years"}? {len(self.e.rows)-len(rs)} other rows remain. Existing sampling will be cleared. Confirm you have saved any required backup.') :raise ValueError('Removal cancelled. No rows changed.')
            n=self.e.remove_scope(partner,year,d['reason']);self.notify(f'{n} imported rows removed. Use scoped import to add the revised data.')
        self.edit('Remove partner / year data','Only rows allocated to the chosen partner and signing year are removed. Unassigned rows can be removed by source worksheet. Original Excel files and existing backup files are not changed.',self.scope_fields(True),save)
    def import_partner(self):
        scope=[]
        def save(d):
            partner,year=self.scope_value(d)
            if self.e.scope_rows(partner,year):raise ValueError('This scope still contains imported rows. Back up and remove the old scope first, to avoid duplication.')
            scope.append((partner,year))
        d=Editor(self,'Import revised partner / year data','Select the same scope you removed. A combined multi-year workbook may be selected: only rows matching this partner and signing year are added. Unmatched rows are reported, not assigned automatically.',self.scope_fields(),save)
        if not d.exec():return
        paths,_=QFileDialog.getOpenFileNames(self,'Select revised UDIN files','','UDIN data (*.xlsx *.xls *.csv)')
        if paths:self.load(paths,scope=scope[0])
    def remove_worksheet(self):
        key=tuple(self.selected(self.src));item=next((x for x in self.e.source_sets() if x[0]==key),None)
        if item is None:raise ValueError('Select a current source worksheet.')
        reason,ok=QInputDialog.getText(self,'Remove source worksheet',f'{item[1]} / {item[2]} — {item[3]} rows. Enter revision reason:')
        if not ok:return
        if not reason.strip():raise ValueError('Enter a reason for revision.')
        if not self.confirm(f'Remove exactly {item[3]} rows from this source worksheet? All other rows remain. Existing sampling will be cleared. Confirm you have saved any required backup.'):return
        self.e.remove_source(key,reason);self.refresh()
    def clear(self):
        if self.confirm('Clear imported rows and sample selection? Masters remain.'):
            self.s.engine=FocusedEngine(self.s);self.s.log('Local intake cleared');self.refresh()

class FocusRegister(StagePage):
    def __init__(self,shell):
        super().__init__(shell);c=self.e.counts();heading(self.layout,'Data intake','Engagement Register','One simple list of eligible client/service groups. The same client and service across different years counts once.')
        g=QGridLayout()
        for i,(key,title,desc) in enumerate([('raw','UDIN rows','All imported records'),('clients','Clients','Eligible identities'),('groups','Sample population','Distinct client / service groups'),('exceptions','To review','Unresolved records')]):g.addWidget(kpi(title,c[key],desc),0,i)
        self.layout.addLayout(g);self.names={p['id']:p['name'] for p in self.s.partners()};self.offices={p['id']:p['name'] for p in self.s.branches()};by=defaultdict(list)
        for r in self.e.eligible():by[group(r)].append(r)
        self.by=by;keys=sorted(by,key=lambda k:(by[k][0]['client'].casefold(),k[1],k[0]));self.t,l=self.table('Eligible client / service groups',['Client name','Service','Signing partner(s)','Financial years','UDIN instances'],[[by[k][0]['client'] or 'Unnamed client',k[1],', '.join(sorted({self.names.get(r['partner'],r['partner']) for r in by[k]})),', '.join(sorted({r['year'] for r in by[k]})),len(by[k])] for k in keys],keys)
        l.addWidget(button('Show selected group details',lambda:self.act(self.detail),'Secondary'));l.addWidget(button('Review exceptions',lambda:shell.navigate('validation')));self.finish()
    def detail(self):
        k=self.selected(self.t);k=tuple(k);rs=self.by[k];d=QDialog(self);d.setWindowTitle('Source UDIN details');d.setSizeGripEnabled(True);d.resize(900,500);from PySide6.QtWidgets import QVBoxLayout
        l=QVBoxLayout(d);l.addWidget(label(rs[0]['client']+' — '+rs[0]['service'],'SectionTitle',True));l.addWidget(Table(['UDIN','Partner','Signing date','Financial year','Office','Source file','Sheet','Row','Status','Turnover (₹ lakh)','Borrowing (₹ lakh)','Networth (₹ lakh)'],[[r['udin'],self.names.get(r['partner'],r['partner']),display_date(r['signed']),r['year'],self.offices.get(r['branch'],r['branch']),r['source'],r['sheet'],r['row'],r['status'],*[str(r[k]*100) if r.get(k) is not None else '' for k in ('turnover','borrowing','networth')]] for r in rs]));l.addWidget(button('Close',d.accept));d.exec()

class FocusValidation(Validation):
    def __init__(self,shell):
        StagePage.__init__(self,shell);heading(self.layout,'Data intake','Validation & Exceptions','Only source data issues. No Form 1 reconciliation. Correct unclear rows or generate a clearly marked draft from eligible records.');issues=self.e.issues();rs=[r for r in self.e.rows if r['id'] in issues];names={p['id']:p['name'] for p in self.s.partners()};self.t,l=self.table('Records to review',['UDIN','Client','Partner','Year','Issue','Source','Row'],[[r['udin'],r['client'],names.get(r['partner'],r['partner']),r['year'],'; '.join(issues[r['id']]),r['source'],r['row']] for r in rs],[r['id'] for r in rs]);l.addWidget(button('Review / correct selected row',lambda:self.act(lambda:self.correct(self.selected(self.t)))));w,l=card('Optional classification rule');l.addWidget(button('Add keyword rule',self.keyword,'Secondary'));self.layout.addWidget(w);self.table('All imported rows (including incomplete records)',['UDIN','Client','Signing partner (source)','Branch (source)','Signing date','Engagement description','Turnover (₹ lakh)','Borrowing (₹ lakh)','Networth (₹ lakh)','Source','Sheet','Row','Import notes'],[[r['udin'],r['client'],r.get('source_partner',names.get(r['partner'],r['partner'])),r.get('source_branch',r['branch']),display_date(r['signed']),r['description'],*[str(r[k]*100) if r.get(k) is not None else '' for k in ('turnover','borrowing','networth')],r['source'],r['sheet'],r['row'],'; '.join(r.get('intake_notes',[]))] for r in self.e.rows]);self.finish()
    def correct(self,id):
        r=next(x for x in self.e.rows if x['id']==id);rev=QCheckBox('Underlying engagement independently confirmed');rev.setChecked(r['confirmed_revoked']);ex=QCheckBox('Exclude with reason');ex.setChecked(r['excluded']);fields={'udin':('UDIN (correct if missing / invalid)',line(r['udin'])),'client':('Client name',line(r['client'])),'identifier':('Correct PAN / client identifier (optional)',line()),'partner':('Signing partner',combo(self.partners(),r['partner'])),'branch':('Signing office',combo(self.branches(),r['branch'])),'signed':('Signing date DD-MM-YYYY',line(display_date(r['signed']))),'file_year':('Year restriction (blank = combined)',combo(self.years(),r['file_year'])),'service':('Service type',combo(list(dict.fromkeys(SERVICES+[r['service']])),r['service'])),'status':('UDIN status',combo(['active','revoked','unknown'],r['status'])),'confirmed_revoked':('Revoked UDIN',rev),'replacement':('Replacement UDIN (if any)',line(r['replacement'])),'excluded':('Exclude record',ex),'reason':('Correction reason',line())};self.edit('Correct source row','Only fix information needed to select a sample. Source partner: '+r.get('source_partner','')+'; source office: '+r.get('source_branch','')+'. No Form 1 fields.',fields,lambda d:self.e.correction(id,{k:v for k,v in d.items() if k!='reason'},d['reason']))

class FocusStatus(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Data intake','Import Status','Every imported row is accounted for, including unmatched signing partners and dates. Confirm source allocations without reimporting your workbooks.');rows=self.e.import_status();names={p['id']:p['name'] for p in self.s.partners()};offices={b['id']:b['name'] for b in self.s.branches()};expected=set(self.e.expected());counts=self.e.counts();allocated=sum(raw for p,y,raw,_,_ in rows if (p,y) in expected)
        g=QGridLayout()
        for i,(t,v,h) in enumerate([('Imported rows',counts['raw'],'All source worksheets'),('Expected groups',allocated,'Rows assigned to expected partner/year'),('Other / unmatched',counts['raw']-allocated,'Not lost; see tables below'),('Eligible instances',counts['engagements'],'Available for sampling')]):g.addWidget(kpi(t,v,h),0,i)
        self.layout.addLayout(g)
        self.t,l=self.table('Partner / year coverage — all imported rows',['Partner','Financial year','Imported rows','Eligible instances','Status'],[[names.get(p,p or 'Unassigned partner'),y or 'Unknown signing FY',raw,eligible,status] for p,y,raw,eligible,status in rows],[(p,y) for p,y,*_ in rows],subtitle=f'Total imported: {counts["raw"]} · Total shown: {sum(r[2] for r in rows)}');l.addWidget(button('Confirm NIL for selected group',lambda:self.act(self.nil),'Secondary'))
        groups=self.e.allocation_groups();self.alloc,self.al=self.table('Source worksheet reconciliation / bulk correction',['File','Sheet','Partner in Excel','Branch in Excel','Signing FY','Assigned partner','Assigned office','Rows','Eligible','Reasons not eligible'],[[x['source'],x['sheet'],x['source_partner'] or '(blank)',x['source_branch'] or '(blank)',x['year'] or 'Unknown',names.get(x['partner'],x['partner'] or 'Unassigned'),offices.get(x['branch'],x['branch'] or 'Unassigned'),x['rows'],x['eligible'],'; '.join(f'{k} ({v})' for k,v in x['issues'].most_common()) or ('Linked instances / duplicates' if x['eligible']<x['rows'] else 'None')] for x in groups],[x['key'] for x in groups],subtitle='Select a source group, then confirm the actual signing partner and office. This changes only that group; original Excel values and dates remain intact.');self.al.addWidget(button('Confirm partner / office for selected source group',lambda:self.act(self.allocate)))
        for i in range(self.alloc.table.rowCount()):
            for j in range(self.alloc.table.columnCount()):
                item=self.alloc.table.item(i,j)
                if item:item.setToolTip(item.text())
        self.al.addWidget(button('Review individual records and exceptions',lambda:shell.navigate('validation'),'Secondary'))
        uc=self.e.unclassified_groups();self.uc,ul=self.table('Unrecognised engagement descriptions',['Exact description in Excel','Rows'],[[d or '(blank)',n] for d,n in uc],[d for d,n in uc],subtitle='Select a description to confirm its assurance service for all currently unclassified records with that exact description. Verify the nature of the work first.');ul.addWidget(button('Confirm engagement type for selected description',lambda:self.act(self.classify_description),'Secondary'));self.finish()
    def nil(self):
        p,y=self.selected(self.t)
        if (p,y) not in self.e.expected():raise ValueError('NIL can only be confirmed for an expected partner/year.')
        reason,ok=QInputDialog.getText(self,'Confirm NIL','Reason why no assurance UDIN records are expected:')
        if ok:self.e.set_nil(p,y,reason);self.refresh()
    def allocate(self):
        key=tuple(self.selected(self.alloc));g=next(x for x in self.e.allocation_groups() if x['key']==key)
        fields={'partner':('Confirm signing partner',combo([('Keep existing allocation','')]+[(p['name'],p['id']) for p in self.s.partners()],g['partner'])),'branch':('Confirm signing office',combo([('Keep existing allocation','')]+[(b['name'],b['id']) for b in self.s.branches()],g['branch'])),'clear_year':('File year restriction',QCheckBox('Use actual signing dates / all review years')),'reason':('Reason / confirmation',line())}
        self.edit('Confirm source allocation',f"{g['source']} / {g['sheet']} — {g['rows']} rows. Source partner: {g['source_partner'] or '(blank)'}. Source office: {g['source_branch'] or '(blank)'}. Verify that these rows belong to the selected partner and office. Signing dates will not change. Existing sampling is invalidated if anything changes.",fields,lambda d:self.e.allocate_group(key,d['partner'],d['branch'],d['clear_year'],d['reason']))
    def classify_description(self):
        desc=self.selected(self.uc)
        if not desc:raise ValueError('Blank descriptions may represent different services. Correct these records individually in Validation & Exceptions.')
        self.edit('Confirm engagement type','Apply only to currently unclassified rows with this exact source description: '+desc+'. Verify all such rows represent the same type of engagement.',{'service':('Verified service type',combo(['Unclassified']+[s for s in SERVICES if s!='Unclassified'])),'reason':('Reason / confirmation',line())},lambda d:self.e.classify_group(desc,d['service'],d['reason']))

class FocusFinancial(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Masters','Financial Information','Only annual revenue from assurance service clients is needed for the ordinary Annexure B revenue band. Enter the full amount in rupees, e.g. 4,00,00,000 for ₹4 crore. No staff, tax or other Form 1 details.');self.t,l=self.table('Annual assurance-client revenue',['Financial year','Revenue (₹ – actual amount)'],[[r['fy'],rupees(r['revenue_from_assurance_clients'])] for r in self.s.finance()],[r['fy'] for r in self.s.finance()]);l.addWidget(button('Edit selected year',lambda:self.act(self.change)));self.finish()
    def change(self):
        y=self.selected(self.t);r=next(x for x in self.s.finance() if x['fy']==y)
        def save(d):
            data={k:'' for k in ('total_pu_revenue','assurance_function_revenue','tax_paise','other_paise','staff','articles')};data['revenue_from_assurance_clients']=d['revenue'];self.s.finance_save(y,data,unit="rupees")
        self.edit('Revenue for '+y,'Enter the full annual revenue from assurance service clients in rupees (e.g. 4,00,00,000 or 40000000), not the turnover of an individual client. Up to two decimal places; commas are optional.',{'revenue':('Revenue (₹ – actual amount)',line(rupees(r['revenue_from_assurance_clients'])))},save)

class FocusSampling(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','Automated Sample Selection','Choose the calculated minimum or request a larger sample. Known mandatory coverage can increase the final count.',[button('Generate samples',lambda:self.act(self.generate),'Gold')]);e=self.e.eligible();base,full,note=self.e.minimum(e);n=len({group(r) for r in e});selected=[r for r in e if r['id'] in self.e.selected];g=QGridLayout()
        for i,(t,v,h) in enumerate([('Population',n,'Countable client / service groups'),('Revenue-band minimum',base if base is not None else 'Unknown','Ordinary Annexure B basis'),('Selected samples',len({group(r) for r in selected}),'Distinct client / service groups')]):g.addWidget(kpi(t,v,h),0,i)
        self.layout.addLayout(g);w,l=card('Choose sample size',note);self.target=QSpinBox();self.target.setRange(0,max(n,self.e.requested));self.target.setSpecialValueText('Automatic minimum');self.target.setValue(self.e.requested);l.addWidget(label('Requested samples (0 = automatic minimum; e.g. 12 or 15)'));l.addWidget(self.target);self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(self.e.seed);l.addWidget(label('Seed for repeatable selection'));l.addWidget(self.seed);l.addWidget(label('Confirm optional evidence under ICAI Selection Criteria. Unassessed criteria remain visible in the reports.','Pending',True));self.layout.addWidget(w);self.table('Coverage checks',['Rule','Condition','Result','Coverage'],self.e.results());self.layout.addWidget(button('Confirm selection-specific evidence',lambda:shell.navigate('criteria'),'Secondary'));self.layout.addWidget(button('Review selected samples',lambda:shell.navigate('approval')));self.layout.addWidget(button('Export current selection',lambda:shell.navigate('reports'),'Secondary'));self.finish()
    def generate(self):
        reason=''
        if self.e.selected:
            reason,ok=QInputDialog.getText(self,'Regenerate sample selection','Reason for rerunning (e.g. PRB instruction). Create a backup before replacing the previous proposal:')
            if not ok:return
            if not reason.strip():raise ValueError('Enter a revision reason.')
        self.e.generate(self.seed.value(),self.target.value())
        if reason:self.s.log('Selection rerun: '+reason.strip()[:500])
        self.refresh()

class FocusApproval(Approval):
    def __init__(self,shell):
        StagePage.__init__(self,shell);heading(self.layout,'Sampling','Review & Final Selection','Review the proposed samples; add or replace items if necessary. Finalised means reviewer accepted a provisional selection, not ICAI compliance.');rs=[r for r in self.e.eligible() if r['id'] in self.e.selected];names={p['id']:p['name'] for p in self.s.partners()};offices={p['id']:p['name'] for p in self.s.branches()};w,l=card('Sample selection',f'{len({group(r) for r in rs})} countable samples / {len(rs)} selected instances');l.addWidget(label('Reviewer-finalised provisional selection' if self.e.approved else 'Draft selection','SectionTitle'));self.layout.addWidget(w)
        self.t,l=self.table('Proposed samples',['Client','Service','Signing partner','Office','Financial year','UDIN','Reason'],[[r['client'],r['service'],names.get(r['partner'],r['partner']),offices.get(r['branch'],r['branch']),r['year'],r['udin'],'; '.join(self.e.selected[r['id']])] for r in rs],[r['id'] for r in rs]);l.addWidget(button('Remove selected sample',lambda:self.act(self.remove),'Secondary'));avail=[r for r in self.e.eligible() if r['id'] not in self.e.selected];self.a,al=self.table('Available alternatives',['Client','Service','Partner','Year','UDIN'],[[r['client'],r['service'],names.get(r['partner'],r['partner']),r['year'],r['udin']] for r in avail],[r['id'] for r in avail]);al.addWidget(button('Add selected alternative',lambda:self.act(self.add)));al.addWidget(button('Replace selected sample with selected alternative',lambda:self.act(self.replace),'Secondary'));self.table('Known coverage checks',['Rule','Condition','Status','Coverage'],self.e.results());w,l=card('Reviewer acknowledgement','No Form 1 entry is required. Verify unassessed facts, applicability, age/scope and the representative mix independently. Finalising does not certify compliance.');l.addWidget(button('Finalise provisional selection',lambda:self.act(self.approve),'Gold'));l.addWidget(button('Export sample selection',lambda:shell.navigate('reports'),'Secondary'));self.layout.addWidget(w);self.table('Selection revision history',['Action','Detail'],[['Generated',f'Seed {h[0]} · {len(h[1])} instances'] if isinstance(h[0],int) else ['Modified',f'{len(h[1])} → {len(h[2])} instances · {h[3]}'] if h[0]=='modified' else ['Selection invalidated',h[-1]] if h[0]=='invalidated' else ['Record correction',h[-1]] for h in self.e.history]);self.finish()
    def approve(self):
        if self.confirm('Confirm that the unassessed ICAI criteria must be checked separately. Finalise this provisional selection?'):super().approve()

class FocusLimits(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','Selection limitations','Review unassessed criteria here. Selection-specific evidence can be entered on ICAI Selection Criteria; no Form 1 entry.');self.table('Checks not independently assessed',['Rule','Condition','Status','Detail'],[x for x in self.e.results() if x[2]=='Not assessed']);self.finish()

class FocusCriteria(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','ICAI Selection Criteria','Ten criteria from the supplied ICAI PDF, page 4, plus Annexure B/C. Confirm only facts needed for selection; no Form 1 questionnaire.')
        self.table('Ten official criteria and implementation',['Rule','Requirement','Selection treatment'],RULES+[('R02X','Supplementary reviewer interpretation','Highest combined statutory / tax turnover; never replaces R02.'),('R11','Annexure B minimum','Revenue-band minimum; full eligible population if smaller; exceptional age/scope verify externally.'),('R12','Annexure C counting','Client/service counts once across years; distinct services count separately.')])
        self.ft,fl=self.table('Confirm completeness / applicability',['Rule','Requirement','Evidence status','Reviewer reference'],[[k,title,*self.e.facts.get(k,('Information Pending',''))] for k,title,_ in RULES if k in FACT_RULES],[k for k,_,_ in RULES if k in FACT_RULES],subtitle='First mark applicable client/engagement facts below. Then confirm each rule’s evidence. Pending is not Not Applicable. Changes to source data require reconfirmation.')
        fl.addWidget(button('Confirm selected criterion',lambda:self.act(self.confirm_fact)))
        fl.addWidget(button('Optional: confirm Annexure B firm-age exception',lambda:self.act(self.confirm_age),'Secondary'))
        rs=self.e.rows;names={p['id']:p['name'] for p in self.s.partners()};offices={b['id']:b['name'] for b in self.s.branches()}
        self.rt,rl=self.table('Selection-specific client / engagement facts',['Client','Service','Signing partner','Office','Year','Turnover (₹ lakh)','Entity type','Revenue share %','Tender','Advisory','Source row'],[[r['client'],r['service'],names.get(r['partner'],r['partner']),offices.get(r['branch'],r['branch']),r['year'],str(r['turnover']*100) if r['turnover'] is not None else '',r['entity'],str(r['concentration']) if r['concentration'] is not None else '',r['tender'],r['advisory'],f"{r['source']} / {r['sheet']} / {r['row']}"] for r in rs],[r['id'] for r in rs],subtitle='Search for the applicable engagement, select it, and record verified facts. Blank values remain unknown. Bank / insurance service classification is handled in Validation & Exceptions or Import Status.')
        rl.addWidget(button('Mark selected engagement facts',lambda:self.act(self.mark)))
        uc=self.e.unclassified_groups();self.ct,cl=self.table('Other verified assurance service types',['Original description','Rows'],uc,[r[0] for r in uc],subtitle='If an audit is not recognised, enter its verified specific service type (not a generic Others bucket).')
        cl.addWidget(button('Confirm distinct assurance type',lambda:self.act(self.custom)))
        self.layout.addWidget(button('Go to Automated Sampling',lambda:shell.navigate('sampling'),'Gold'));self.finish()
    def confirm_fact(self):
        key=self.selected(self.ft);state,note=self.e.facts[key]
        self.edit('Confirm criterion '+key,'Applicable means you have identified the relevant engagements and verified completeness. Not Applicable requires a reason and must not contradict known facts.',{'status':('Evidence status',combo(['Information Pending','Applicable','Not Applicable'],state)),'note':('Evidence reference / reason',line(note))},lambda d:self.e.set_fact(key,d['status'],d['note']))
    def confirm_age(self):
        self.edit('Annexure B age exception','Only necessary for applying the exceptional 1–3 financial year rules. Leave Unconfirmed if not established. Board intimation and certificate validity are verified separately.',{'age':('Firm age category',combo(['Unconfirmed','>3 FY','1–3 FY'],self.e.age)),'note':('Evidence / reason',line())},self.save_age)
    def save_age(self,d):
        if not d['note'].strip():raise ValueError('Enter evidence / reason.')
        self.e.age=d['age'];self.e.touch('Annexure B firm-age category confirmed: '+d['age']+'; '+d['note'][:250])
    def mark(self):
        key=self.selected(self.rt);r=next(r for r in self.e.rows if r['id']==key);highest=QCheckBox('Independently confirmed highest statutory audit');highest.setChecked(r.get('highest',False))
        self.edit('Mark selection facts','Only record verified information. Turnover is in lakh as in the input file. Revenue share is contribution to total firm revenue, not the client’s turnover.',{'entity':('Entity classification',combo([('Unknown',''),('Listed','listed'),('Central PSU','central psu'),('State PSU','state psu'),('Central cooperative society','central cooperative society'),('Other entity','other')],r['entity'])),'turnover':('Client turnover (₹ lakh)',line(str(r['turnover']*100) if r['turnover'] is not None else '')),'concentration':('Firm revenue contribution (%)',line(str(r['concentration']) if r['concentration'] is not None else '')),'tender':('Tender assignment',combo([('Unknown',''),('Yes','Yes'),('No','No')],'Yes' if truth(r['tender']) else 'No' if r['tender'].lower()=='no' else '')),'advisory':('FRRB / regulator advisory',combo([('Unknown',''),('Yes','Yes'),('No','No')],'Yes' if truth(r['advisory']) else 'No' if r['advisory'].lower()=='no' else '')),'highest':('Highest turnover confirmation',highest),'category':('Optional Annexure C A–K category',combo(['']+list('ABCDEFGHIJK'),r['category'])),'reason':('Evidence reference / reason',line(r.get('rule_evidence','')))},lambda d:self.save_mark(key,d))
    def save_mark(self,key,d):
        from .intake import number
        val=d['turnover'];num=number(val)
        if val and num is None:raise ValueError('Enter valid turnover in lakh or leave blank.')
        d['turnover']=str(num/100) if num is not None else '';reason=d.pop('reason');self.e.mark_selection_evidence(key,d,reason)
    def custom(self):
        desc=self.selected(self.ct)
        self.edit('Confirm specific assurance type','Verify that the service is an assurance engagement before classifying. All unresolved records with this exact description will be updated.',{'service':('Verified specific type',line()),'reason':('Evidence / justification',line())},lambda d:self.e.confirm_custom_type(desc,d['service'],d['reason']))

FOCUSED_PAGES={'import':FocusIntake,'register':FocusRegister,'validation':FocusValidation,'status':FocusStatus,'financials':FocusFinancial,'sampling':FocusSampling,'approval':FocusApproval,'additional':FocusLimits,'criteria':FocusCriteria}
