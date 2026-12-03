import json
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QWidget,QVBoxLayout,QHBoxLayout,QGridLayout,QFormLayout,QLineEdit,QComboBox,QCheckBox,QDialog,QMessageBox,QScrollArea,QFrame,QLabel,QPushButton)
from .theme import light_surface
from .widgets import label,button,card,heading,kpi,Table,BarChart
from .store import ROOT,display_date,date_iso,lakh,indian_number,fiscal_years

NAV=[('Overview',[('dashboard','Dashboard','▦')]),('Masters',[('practice','Practice Unit','▣'),('partners','Partner Master','♟'),('branches','Branch Master','◇'),('financials','Financial Information','₹')]),('Data Intake',[('import','UDIN Excel Import','↑'),('status','Import Status','▤'),('mapping','Column Mapping','▥'),('register','Engagement Register','▤'),('validation','Validation & Exceptions','!'),('additional','Selection Limitations','≡')]),('Sampling',[('criteria','ICAI Selection Criteria','✓'),('sampling','Automated Sampling','◎'),('approval','Final Sample Selection','✓')]),('Output & Control',[('reports','Excel & PDF Reports','▧'),('security','Security & Privacy','◈'),('audit','Audit Trail','◷')])]
TITLES={k:t for _,items in NAV for k,t,_ in items}

class Page(QWidget):
    def __init__(self,shell):
        super().__init__();light_surface(self,'PageSurface');self.shell=shell;self.s=shell.store;self.layout=QVBoxLayout(self);self.layout.setContentsMargins(28,24,28,28);self.layout.setSpacing(18)
    def finish(self):self.layout.addStretch(1)
    def notify(self,msg):self.shell.statusBar().showMessage(msg,7000)
    def error(self,e):QMessageBox.warning(self,'Check input',str(e))
    def leave_ok(self):return True
    def refresh(self):self.shell.navigate(self.shell.current,force=True)
    def confirm(self,msg):return QMessageBox.question(self,'Confirm',msg,QMessageBox.StandardButton.Yes|QMessageBox.StandardButton.No,QMessageBox.StandardButton.No)==QMessageBox.StandardButton.Yes

def line(value=''):
    w=QLineEdit();w.setText(str(value or ''));return w

def combo(options,selected=None):
    w=QComboBox()
    for opt in options:
        if isinstance(opt,tuple):w.addItem(opt[0],opt[1])
        else:w.addItem(opt,opt)
    idx=w.findData(selected)
    if idx>=0:w.setCurrentIndex(idx)
    return w

def field_value(w):return w.currentData() if isinstance(w,QComboBox) else (w.isChecked() if isinstance(w,QCheckBox) else w.text().strip())

def field_grid(layout,fields,columns=2):
    g=QGridLayout();g.setHorizontalSpacing(14);g.setVerticalSpacing(11)
    for i,(title,w) in enumerate(fields):
        box=QVBoxLayout();box.setSpacing(5);box.addWidget(label(title,'Muted',True));box.addWidget(w);g.addLayout(box,i//columns,i%columns)
    for i in range(columns):g.setColumnStretch(i,1)
    layout.addLayout(g)

class Editor(QDialog):
    def __init__(self,parent,title,description,fields,on_save):
        super().__init__(parent);self.setWindowTitle(title);self.setMinimumWidth(510);self.resize(610,520); self.fields=fields;self.on_save=on_save
        l=QVBoxLayout(self);l.setContentsMargins(22,22,22,22);l.setSpacing(14);l.addWidget(label(title,'SectionTitle'));l.addWidget(label(description,'Muted',True));scroll=QScrollArea();scroll.setObjectName('EditorScroll');scroll.setWidgetResizable(True);light_surface(scroll.viewport(),'EditorViewport');body=light_surface(QWidget(),'EditorBody');form=QFormLayout(body);form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow);form.setSpacing(12);form.setContentsMargins(4,4,10,4)
        for key,(name,w) in fields.items():form.addRow(label(name,wrap=True),w)
        scroll.setWidget(body);l.addWidget(scroll,1);self.error=label('','Error',True);l.addWidget(self.error);actions=QHBoxLayout();actions.addStretch();actions.addWidget(button('Cancel',self.reject,'Secondary'));actions.addWidget(button('Save changes',self.save));l.addLayout(actions)
    def save(self):
        try:self.on_save({key:field_value(w) for key,(_,w) in self.fields.items()})
        except (ValueError,RuntimeError) as e:self.error.setText(str(e));return
        except Exception as e:self.error.setText('Could not save. No changes committed. '+type(e).__name__);return
        self.accept()

class Dashboard(Page):
    def __init__(self,shell):
        super().__init__(shell);m=self.s.metrics();p=self.s.project()
        heading(self.layout,f'Peer review cycle · {p["review_reference"] or "New assignment"}', 'Assurance Dashboard','Consolidated master data and local intake counts.',[button('Backup & storage',lambda:shell.navigate('security'),'Secondary'),button('Import UDIN files',lambda:shell.navigate('import'),'Secondary'),button('Run sampling',lambda:shell.navigate('sampling'),'Gold')])
        g=QGridLayout();g.setSpacing(12)
        for i,(t,v,h,prog) in enumerate([('UDIN preview' if p['mode']=='demo' else 'Eligible engagements',indian_number(m['fixture'] if p['mode']=='demo' else m['validated']),'Synthetic fixture counts' if p['mode']=='demo' else 'Eligible imported instances',None),('Imported records',str(m['imported']),f'{m["validated"]} eligible instances',None),('Exceptions',str(self.s.engine.counts()['exceptions']),'Unresolved source rows',None),('Partners',str(m['partners']),f'{m["expected"]} expected file groups',None),('Samples selected',str(len({(r['token'],r['service']) for r in self.s.engine.eligible() if r['id'] in self.s.engine.selected})),'Countable draft groups',None)]):g.addWidget(kpi(t,v,h,prog),0,i);g.setColumnStretch(i,1)
        self.layout.addLayout(g)
        if getattr(self.s.engine,'focused',False) and m['imported']:
            expected=set(self.s.engine.expected());other=sum((r['partner'],r['year']) not in expected for r in self.s.engine.rows)
            if other or not m['validated']:
                w,l=card('Import reconciliation');l.addWidget(label(f'{other} of {m["imported"]} imported rows are outside expected partner-year groups or unassigned. {m["validated"]} eligible instances. Open Import Status to see every row and confirm allocations.','Muted',True));l.addWidget(button('Review import status',lambda:shell.navigate('status')));self.layout.addWidget(w)
        row=QHBoxLayout();row.setSpacing(15)
        from collections import Counter
        actual=Counter((r['partner'],r['year']) for r in self.s.engine.rows)
        w,l=card('Partner-wise × Year-wise UDIN coverage','Actual imported source rows' if m['imported'] else ('Fictional preview counts from Lovable; not evidence of receipt or coverage.' if p['mode']=='demo' else 'No UDIN files imported yet.'));groups=[(p['name'].replace('CA ','').split()[0],[actual[p['id'],v['fy']] if m['imported'] else v['fixture'] for v in vals]) for p,vals in self.s.matrix()];l.addWidget(BarChart(groups,[y['fy'] for y in self.s.years()]));row.addWidget(w,3)
        w,l=card('Review readiness','Current assignment tools');
        for a,b in [('Practice Unit','Available'),('Partner & branch masters','Available'),('Financial details','Available'),('UDIN import','Available'),('Rule execution','Available'),('Reports and vault','Available'),('Workspace','Professional' if p['mode']=='professional' else 'Training')]:
            x=QHBoxLayout();x.addWidget(label(a,'Muted',True),1);x.addWidget(label(b,'TealPill' if b=='Available' else 'GoldPill'));l.addLayout(x)
        l.addStretch();row.addWidget(w,2);self.layout.addLayout(row)
        w,l=card('Workspace summary');l.addWidget(label(f'{p["pu_name"]}  ·  {p["frn"]}  ·  {m["branches"]} offices',wrap=True));l.addWidget(label(f'Review: {display_date(p["review_start"])} to {display_date(p["review_end"])}  |  In-memory workspace; encrypted save available.','Muted',True));self.layout.addWidget(w);self.finish()

class Practice(Page):
    def __init__(self,shell):
        super().__init__(shell);p=self.s.project();m=self.s.metrics()
        heading(self.layout,'Masters','Practice Unit Master','Core profile of the practice unit being reviewed. Enter Practice Unit details for the active workspace.',[button('Save',self.save)])
        self.fields={
          'pu_name':('Practice unit name',line(p['pu_name'])), 'frn':('Firm registration number',line(p['frn'])),
          'constitution':('Constitution',combo(['LLP','Partnership','Proprietorship','Individual practice'],p['constitution'])), 'established_on':('Date established (DD-MM-YYYY)',line(display_date(p['established_on']))),
          'head_office':('Head office address',line(p['head_office'])), 'review_reference':('Peer review reference',line(p['review_reference'])),
          'cycle':('Peer review cycle',combo(['First','Subsequent','New Unit / special case'],p['cycle'])), 'scope':('Scope',combo(['HO and branches','HO only','Branch only / specific scope'],p['scope'])),
          'review_start':('Review period from (DD-MM-YYYY)',line(display_date(p['review_start']))), 'review_end':('Review period to (DD-MM-YYYY)',line(display_date(p['review_end']))),
          'application_date':('Application date (optional)',line(display_date(p['application_date']))), 'appointment_date':('Appointment date (optional)',line(display_date(p['appointment_date']))),
          'contact':('Contact partner',line(p['contact'])), 'email':('Email',line(p['email'])), 'previous':('Previous peer review',line(p['previous']))}
        self.original=self.values(); row=QHBoxLayout();row.setSpacing(16);w,l=card('Profile');field_grid(l,list(self.fields.values()));row.addWidget(w,3)
        w,l=card('Summary');l.addWidget(label(p['pu_name'],'SectionTitle',True));l.addWidget(label(p['frn'],'Muted',True));
        for a,b in [('Partners',m['partners']),('Offices',m['branches']),('Financial years',m['years']),('Expected file groups',m['expected']),('Imported UDIN records',indian_number(m['imported']))]:
            x=QHBoxLayout();x.addWidget(label(a,'Muted',True),1);x.addWidget(label(b));l.addLayout(x)
        l.addWidget(label('Professional' if self.s.project()['mode']=='professional' else 'Training','GoldPill'));l.addStretch();row.addWidget(w,1);self.layout.addLayout(row);self.layout.addWidget(label('The review period controls expected partner-year groups and financial years. Form 2 / 2A authority verification is not yet operational.','Pending',True));self.finish()
    def values(self):return {k:field_value(w) for k,(_,w) in self.fields.items()}
    def leave_ok(self):return self.values()==self.original or self.confirm('Discard unsaved Practice Unit changes?')
    def save(self):
        data=self.values()
        try:
            for k in ('established_on','application_date','appointment_date','review_start','review_end'):data[k]=date_iso(data[k],optional=k in ('established_on','application_date','appointment_date'))
            newyears={y[0] for y in fiscal_years(data['review_start'],data['review_end'])};oldyears={y['fy'] for y in self.s.years()}
            if oldyears-newyears and not self.confirm('Changing the review period removes out-of-scope financial entries. Continue?'):return
            self.s.profile_save(data);self.original=self.values();self.notify('Practice Unit saved in this session.');self.refresh()
        except Exception as e:self.error(e)

class Partners(Page):
    def __init__(self,shell):
        super().__init__(shell);ps=self.s.partners();heading(self.layout,'Masters','Dynamic Partner Master','Add, edit or retire partners. Historical partner records remain visible. No fixed partner limit.',[button('+ Add partner',self.edit)])
        g=QGridLayout();g.setSpacing(12)
        from collections import Counter
        counts=Counter(r['partner'] for r in self.s.engine.rows)
        for i,p in enumerate(ps):
            w,l=card();l.addWidget(label(p['name'],'SectionTitle',True));l.addWidget(label(p['role'] or 'Partner','Muted',True));l.addWidget(label(f'{indian_number(counts[p["id"]])} imported UDINs','TealPill',True));g.addWidget(w,i//4,i%4);g.setColumnStretch(i%4,1)
        if ps:self.layout.addLayout(g)
        w,l=card('Partners',f'{len(ps)} partner records · membership identifiers');self.table=Table(['ID','Partner','M. No.','Designation','Branch','Joined','Left','Assurance','Status'],[[p['id'],p['name'],p['membership_no'],p['role'],p['branch_name'],display_date(p['joined_on']),display_date(p['left_on']),p['assurance_status'].title(),'Left / retired' if p['left_on'] else 'Active'] for p in ps],[p['id'] for p in ps]);l.addWidget(self.table)
        self.table.table.cellDoubleClicked.connect(lambda *_:self.edit_selected());r=QHBoxLayout();r.addWidget(button('Edit selected',self.edit_selected,'Secondary'));r.addWidget(button('Remove partner',self.remove,'Danger'));r.addStretch();l.addLayout(r);self.layout.addWidget(w);self.finish()
    def edit_selected(self):
        id=self.table.selected_key()
        if id:self.edit(id)
        else:self.error('Select a partner row first.')
    def edit(self,id=None):
        p=next((x for x in self.s.partners() if x['id']==id),{})
        fields={'name':('Partner name',line(p.get('name'))),'membership_no':('Membership number',line(p.get('membership_no'))),'role':('Designation',line(p.get('role','Audit Partner'))),'branch_id':('Primary office',combo([(b['name'],b['id']) for b in self.s.branches()],p.get('branch_id'))),'joined_on':('Joined (DD-MM-YYYY)',line(display_date(p.get('joined_on')))),'left_on':('Left / retired (optional)',line(display_date(p.get('left_on')))),'assurance_status':('Renders assurance services',combo([('Yes','yes'),('No','no'),('Unknown','unknown')],p.get('assurance_status','unknown')))}
        def save(data):
            data['joined_on']=date_iso(data['joined_on'],True);data['left_on']=date_iso(data['left_on'],True);self.s.partner_save(data,id)
        if Editor(self,'Edit partner' if id else 'Add partner','Enter partner details. Leaving date does not delete historical partner data.',fields,save).exec()==QDialog.DialogCode.Accepted:self.notify('Partner saved.');self.refresh()
    def remove(self):
        id=self.table.selected_key()
        if not id:self.error('Select a partner row first.');return
        if self.confirm('Remove this partner and their linked information? For historical partners, use a leaving date instead.'):
            try:self.s.partner_delete(id);self.refresh()
            except Exception as e:self.error(e)

class Branches(Page):
    def __init__(self,shell):
        super().__init__(shell);bs=self.s.branches();heading(self.layout,'Masters','Branch Master','Office locations, branch heads and engagement volumes.',[button('+ Add branch',self.edit)])
        g=QGridLayout();g.setSpacing(14)
        from collections import Counter
        counts=Counter(r['branch'] for r in self.s.engine.rows)
        for i,b in enumerate(bs):
            w,l=card();l.addWidget(label('HEAD OFFICE' if b['is_ho'] else 'BRANCH','GoldPill' if b['is_ho'] else 'TealPill'));l.addWidget(label(b['name'],'SectionTitle',True));l.addWidget(label(b['address'],'Muted',True));
            for a,v in [('Branch head',b['head']),('Partners',b['partner_count']),('Staff',b['staff']),('Imported UDINs',indian_number(counts[b['id']]))]:
                r=QHBoxLayout();r.addWidget(label(a,'Muted',True),1);r.addWidget(label(v,wrap=True),1);l.addLayout(r)
            l.addWidget(button('Edit office',lambda id=b['id']:self.edit(id),'Secondary'));g.addWidget(w,i//3,i%3)
        for i in range(3):g.setColumnStretch(i,1)
        self.layout.addLayout(g);w,l=card('Office register');self.table=Table(['Office','City','Head','Staff','Assurance'],[[b['name'],b['city'],b['head'],b['staff'],b['assurance_status']] for b in bs],[b['id'] for b in bs]);l.addWidget(self.table);r=QHBoxLayout();r.addWidget(button('Edit selected',self.edit_selected,'Secondary'));r.addWidget(button('Remove selected',self.remove,'Danger'));r.addStretch();l.addLayout(r);self.layout.addWidget(w);self.finish()
    def edit_selected(self):
        id=self.table.selected_key()
        if id:self.edit(id)
        else:self.error('Select an office row first.')
    def edit(self,id=None):
        b=next((x for x in self.s.branches() if x['id']==id),{});ho=QCheckBox('Designate as head office');ho.setChecked(bool(b.get('is_ho')))
        fields={'name':('Office name',line(b.get('name'))),'city':('City',line(b.get('city'))),'state':('State',line(b.get('state'))),'address':('Address',line(b.get('address'))),'head':('Branch head',line(b.get('head'))),'staff':('Number of staff',line(str(b.get('staff',0)))),'is_ho':('Office type',ho),'assurance_status':('Assurance services',combo([('Yes','yes'),('No','no'),('Unknown','unknown')],b.get('assurance_status','unknown')))}
        def save(data):
            try:data['staff']=int(data['staff'])
            except ValueError:raise ValueError('Staff must be a whole number.') from None
            if not 0<=data['staff']<=2_147_483_647:raise ValueError('Staff count is outside allowed range.')
            self.s.branch_save(data,id)
        if Editor(self,'Edit office' if id else 'Add office','The existing head office remains designated; reassign linked partners before removing a branch.',fields,save).exec()==QDialog.DialogCode.Accepted:self.notify('Office saved.');self.refresh()
    def remove(self):
        id=self.table.selected_key()
        if not id:self.error('Select an office first.');return
        if self.confirm('Remove this branch?'):
            try:self.s.branch_delete(id);self.refresh()
            except Exception as e:self.error(e)

class Financials(Page):
    def __init__(self,shell):
        super().__init__(shell);data=self.s.finance();heading(self.layout,'Masters','Financial Information','Year-wise receipts and resources (₹ lakh). Keep assurance-client revenue separate from assurance-function revenue.',[button('Edit selected year',self.edit)])
        row=QHBoxLayout();row.setSpacing(14);w,l=card('Receipts by service line','Amounts as entered; missing amounts are not assumed to be zero.');groups=[(x['fy'],[x[k]/10_000_000 if x[k] is not None else None for k in ('assurance_function_revenue','tax_paise','other_paise')]) for x in data];l.addWidget(BarChart(groups,['Assurance','Taxation','Other'],'₹ lakh',True));row.addWidget(w,3)
        w,l=card('Revenue basis','Annexure B uses revenue from assurance service clients, not automatically audit fees or total receipts.');n=sum(x['revenue_from_assurance_clients'] is not None for x in data);l.addWidget(label(f'{n} / {len(data)}','Metric'));l.addWidget(label('Years with an assurance-client revenue input','Muted',True));l.addWidget(label('Use Automated Sampling to calculate the minimum after verifying the revenue basis.','Pending',True));l.addStretch();row.addWidget(w,2);self.layout.addLayout(row)
        w,l=card('Year summary','Double-click a row or use Edit selected year. Blank = not supplied.');self.table=Table(['FY','Assurance receipts','Taxation','Other','Total PU receipts','Assurance-client revenue','Staff','Articles'],[[x['fy'],lakh(x['assurance_function_revenue']),lakh(x['tax_paise']),lakh(x['other_paise']),lakh(x['total_pu_revenue']),lakh(x['revenue_from_assurance_clients']),x['staff'] if x['staff'] is not None else '',x['articles'] if x['articles'] is not None else ''] for x in data],[x['fy'] for x in data]);self.table.table.cellDoubleClicked.connect(lambda *_:self.edit());l.addWidget(self.table);self.layout.addWidget(w);self.finish()
    def edit(self):
        fy=self.table.selected_key()
        if not fy:self.error('Select a financial year row first.');return
        x=next(r for r in self.s.finance() if r['fy']==fy);names={'total_pu_revenue':'Total PU revenue (₹ lakh)','assurance_function_revenue':'Assurance-function revenue (₹ lakh)','revenue_from_assurance_clients':'Revenue from assurance clients (₹ lakh)','tax_paise':'Taxation breakdown (optional)','other_paise':'Other breakdown (optional)','staff':'Staff count (optional)','articles':'Articles count (optional)'}
        fields={k:(v,line(str(x[k]) if k in ('staff','articles') and x[k] is not None else '' if k in ('staff','articles') else lakh(x[k]))) for k,v in names.items()}
        if Editor(self,'Financial year '+fy,'Enter fictional amounts in ₹ lakh. Leave unknown amounts blank; zero is an explicit value.',fields,lambda d:self.s.finance_save(fy,d)).exec()==QDialog.DialogCode.Accepted:self.notify('Financial year saved.');self.refresh()

class Status(Page):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Data intake','Partner-wise & Year-wise Import Status','Dynamic matrix of the expected partner-year groups. Preview counts are synthetic, not imported evidence.')
        w,l=card('Import matrix','Every actual file status is pending until the Stage 3 parser is implemented.');ys=self.s.years();m=self.s.matrix();l.addWidget(Table(['Partner',*[x['fy'] for x in ys],'Preview total'],[[p['name'],*[f'{v["fixture"]} demo / '+('Pending' if v['expected'] else 'Not expected') for v in vals],sum(v['fixture'] for v in vals)] for p,vals in m]));self.layout.addWidget(w);self.finish()

class Criteria(Page):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','ICAI Selection Criteria','Read-only Stage 1 baseline. Selection results are displayed in Automated Sampling.');data=json.loads((ROOT/'resources/rules_baseline.json').read_text(encoding='utf-8'));w,l=card('Rule catalog',data['approval_status'].replace('_',' '));l.addWidget(Table(['ID','Rule','Source','Input required'],[[r['id'],r['title'],r['source'],r['inputs']] for r in data['rules']]));self.layout.addWidget(w);w,l=card('Minimum sample size bands','Annexure B – baseline display only. Age, population and Board directions can change the outcome.');l.addWidget(Table(['Lower (₹ crore)','Upper exclusive (₹ crore)','Minimum'],[[r['lower_crore_inclusive'],r['upper_crore_exclusive'] if r['upper_crore_exclusive'] is not None else 'No upper limit',r['minimum']] for r in data['minimum_bands']],search=False));self.layout.addWidget(w);self.finish()

class Audit(Page):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Output & control','Audit Trail','Actual master, intake, sampling and workspace events. Not an independently certified audit log.');w,l=card('Session events');rs=self.s.rows('SELECT * FROM audit_event ORDER BY id DESC');l.addWidget(Table(['UTC timestamp','Actor','Action','Object'],[[r['at_utc'],r['actor_id'],r['action'],r['object_token']] for r in rs]));self.layout.addWidget(w);self.finish()

class Security(Page):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Output & control','Security & Privacy','Privacy-first architecture; professional safeguards are not yet certified.');w,l=card('Current build controls');
        for a,b in [('Professional Mode','Locked'),('UDIN import from disk','Synthetic only'),('Cloud / external API functionality','Not included'),('Demo data storage','In-memory SQLite'),('Local login','Demo credential verifier'),('Encrypted project storage','Stage 4 – pending'),('PAN masking / tokenisation','Session HMAC; synthetic only'),('Security / network testing','Windows verification pending')]:
            r=QHBoxLayout();r.addWidget(label(a,wrap=True),1);r.addWidget(label(b,'Muted',True),1);l.addLayout(r)
        l.addWidget(label('Only fictional data. Closing the program discards this session. Do not use real client identifiers, PAN or UDIN files.','Pending',True));self.layout.addWidget(w);self.finish()

PENDING={
 'import':('Data intake','Multiple UDIN Excel File Import','Select original partner-wise and year-wise XLS, XLSX or CSV files.','Stage 3 will implement file/folder selection, safe parsing, and mapping. No files can be opened in Version 0.2.1.'),
 'mapping':('Data intake','Automatic Column Mapping','Map source headers without forcing a standard template.','Stage 3 will provide suggestions, confidence and reviewer mapping.'),
 'register':('Data intake','Consolidated Engagement Register','Retain UDIN, client, service, signing date and source lineage.','Stage 3 will populate this register using verified synthetic input.'),
 'validation':('Data intake','Validation & Exceptions','Resolve duplicates, revoked records, classification and reconciliation.','Stage 3 will implement exception management; no validation has been performed.'),
 'additional':('Data intake','Additional Information','Request only information absent from UDIN files and Form 1.','Stage 3 will provide evidence and Applicable / Not Applicable / Pending states.'),
 'sampling':('Sampling','Automated Sample Selection','Generate a defensible proposal from verified assurance engagements.','Stage 3 will implement mandatory coverage and independent validation. No sample selection is currently available.'),
 'approval':('Sampling','Reviewer Approval','Review proposed selections, replacements and reasons.','Approval requires a validated selection run; Stage 3–4.'),
 'reports':('Output & control','Excel & PDF Reports','Generate Annexure C and supporting schedules.','Report generation and controlled export are Stage 4 functionality.')}
class Pending(Page):
    def __init__(self,shell,key):
        super().__init__(shell);a,b,c,d=PENDING[key];heading(self.layout,a,b,c);w,l=card('Not yet implemented');l.addWidget(label('UPCOMING MODULE','GoldPill'));l.addWidget(label(d,'Pending',True))
        if key=='import':
            frame=QFrame();frame.setStyleSheet('QFrame { background:#e5f5f3; border:2px dashed #8abfba; border-radius:12px; }');x=QVBoxLayout(frame);x.setContentsMargins(24,42,24,42);t=label('↑   UDIN file intake','SectionTitle');t.setAlignment(Qt.AlignmentFlag.AlignCenter);x.addWidget(t);t=label('XLSX · XLS · CSV  |  Disabled in Stage 2','Muted');t.setAlignment(Qt.AlignmentFlag.AlignCenter);x.addWidget(t);row=QHBoxLayout();row.addStretch();
            for txt in ('Select files','Select folder'):
                b=button(txt,style='Secondary');b.setEnabled(False);row.addWidget(b)
            row.addStretch();x.addLayout(row);l.addWidget(frame)
        if key in ('sampling','approval','reports'):
            b=button({'sampling':'Generate sample','approval':'Approve selection','reports':'Export report'}[key]);b.setEnabled(False);l.addWidget(b)
        l.addWidget(button('Return to dashboard',lambda:shell.navigate('dashboard'),'Secondary'));self.layout.addWidget(w);self.finish()

PAGES={'dashboard':Dashboard,'practice':Practice,'partners':Partners,'branches':Branches,'financials':Financials,'status':Status,'criteria':Criteria,'audit':Audit,'security':Security}
