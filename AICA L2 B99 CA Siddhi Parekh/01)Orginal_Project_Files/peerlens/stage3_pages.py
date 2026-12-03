"""Native Qt views for the Stage 3 demo workflow."""
from pathlib import Path
from collections import Counter
from PySide6.QtWidgets import QFileDialog, QDialog, QVBoxLayout, QHBoxLayout, QGridLayout, QSpinBox, QInputDialog, QMessageBox, QCheckBox, QScrollArea, QWidget, QFormLayout, QComboBox, QSizePolicy, QTableWidget, QTableWidgetItem, QAbstractItemView, QHeaderView
from PySide6.QtCore import Qt
from .pages import Page, Editor, line, combo, field_value
from .widgets import heading, card, label, button, Table, kpi, BarChart
from .theme import light_surface
from .intake import ALIASES, SERVICES, detect, suggestions, read_file, row_one_mapping
from .engine import FACTS, group
from .mapping_ui import BASIC_FIELDS, FIELD_LABELS, partner_suggestion, mapped_preview, mapping_error
from .store import display_date, indian_number

class StagePage(Page):
    def __init__(self,shell):super().__init__(shell);self.e=self.s.engine
    def table(self,title,headers,rows,keys=None,subtitle=None):
        w,l=card(title,subtitle);t=Table(headers,rows,keys);l.addWidget(t);self.layout.addWidget(w);return t,l
    def selected(self,t):
        k=t.selected_key()
        if k is None:raise ValueError('Select a row in the table first.')
        return k
    def act(self,fn):
        try:fn()
        except Exception as ex:self.error(ex)
    def edit(self,title,desc,fields,save):
        d=Editor(self,title,desc,fields,save)
        if d.exec():self.refresh()
    def partners(self):return [('Unmapped','')]+[(p['name'],p['id']) for p in self.s.partners()]
    def branches(self):return [('Unmapped','')]+[(b['name'],b['id']) for b in self.s.branches()]
    def years(self):return ['']+[y['fy'] for y in self.s.years()]

class MappingDialog(QDialog):
    def __init__(self,parent,name,rows,engine):
        super().__init__(parent)
        self.setWindowTitle('Simple column mapping')
        self.setWindowFlag(Qt.WindowType.WindowMaximizeButtonHint, True)
        self.setSizeGripEnabled(True)
        self.engine=engine;self.rows=rows;self.mapping={};self.widgets={};self.focused=getattr(engine,'focused',False)
        self.suggested_branch=''
        l=QVBoxLayout(self);l.setContentsMargins(16,12,16,12);l.setSpacing(8)
        l.addWidget(label('Confirm column mapping','SectionTitle'))
        self.scroll=QScrollArea();self.scroll.setObjectName('EditorScroll')
        self.scroll.setWidgetResizable(True);self.scroll.setMinimumSize(0,0)
        self.scroll.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Expanding)
        light_surface(self.scroll.viewport(),'EditorViewport')
        self.body=light_surface(QWidget(),'EditorBody')
        content=QVBoxLayout(self.body);content.setContentsMargins(8,8,12,8);content.setSpacing(8)
        content.addWidget(label(name,'SectionTitle',True))
        content.addWidget(label('Check the automatically mapped Excel headings. If Name of Signing Partner and Name of Branch are present, use the mapped columns; the partner and office dropdowns above are only needed for blank or absent values. For a combined file, keep All review years selected.','Muted',True))
        content.addWidget(label('1. File information','SectionTitle'))
        self.h=QSpinBox();self.h.setRange(1,max(1,min(len(rows),100000)));i,m=detect(rows) if not self.focused else (0,row_one_mapping(rows)[0]);self.h.setValue(i+1)
        if self.focused:self.h.setRange(1,1);self.h.setReadOnly(True);self.h.setToolTip('Fixed: Excel row 1 contains the UDIN headings.')
        self.p=combo([('Choose partner / use mapped column','')]+[x for x in parent.partners() if x[1]]);self.y=combo([('All review years (combined file)','')]+[(y,y) for y in parent.years() if y]);self.b=combo([('Choose office / use mapped column','')]+[x for x in parent.branches() if x[1]])
        f=QFormLayout();self.configure_form(f)
        f.addRow(label('Header row (fixed: Excel row 1)' if self.focused else 'Header row (Excel row number)',wrap=True),self.h)
        for title,w in [('Select Partner',self.p),('File contains',self.y),('Select Office / Branch',self.b)]:
            self.configure_combo(w);f.addRow(label(title,wrap=True),w)
        content.addLayout(f)
        content.addWidget(label('Partner and office selections apply only to rows without those values. A suggested office is the partner’s primary office; confirm the actual signing office.','Muted',True))
        content.addWidget(label('2. Identify Excel columns','SectionTitle'))
        content.addWidget(label('The ten standard headings from your UDIN template are shown below. PAN and UDIN status are optional under Advanced mapping. The signing year comes from Date of Signing of Document. Financial headings labelled lakh are converted internally to crore for comparison; no change to the source workbook.','Muted',True))
        self.form=QFormLayout();self.configure_form(self.form);content.addLayout(self.form)
        self.advanced_toggle=button('Show advanced mapping (optional)',self.toggle_advanced,'Secondary');self.advanced_toggle.setCheckable(True);content.addWidget(self.advanced_toggle)
        self.advanced=light_surface(QWidget(),'EditorBody');self.advanced_form=QFormLayout(self.advanced);self.configure_form(self.advanced_form);content.addWidget(self.advanced);self.advanced.hide()
        self.advanced_note=label('','Muted',True);content.addWidget(self.advanced_note)
        content.addWidget(label('3. Preview first five data rows','SectionTitle'))
        self.preview=QTableWidget(0,7);self.preview.setHorizontalHeaderLabels(['UDIN','Client Name','PAN','Signing Date','Signing FY','Nature of Assignment','Status']);self.preview.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers);self.preview.setAlternatingRowColors(True);self.preview.verticalHeader().hide();self.preview.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive);self.preview.horizontalHeader().setDefaultSectionSize(140);self.preview.setMinimumHeight(200);content.addWidget(self.preview)
        content.addWidget(label('Preview only. PAN is hidden. Saved Excel formula results are read, not calculated; missing results are left blank. Incomplete rows are imported for review.','Muted',True));content.addStretch(1)
        self.scroll.setWidget(self.body);l.addWidget(self.scroll,1)
        self.note=label('','Error',True);l.addWidget(self.note)
        r=QHBoxLayout();r.addStretch()
        r.addWidget(button('Skip sheet',self.reject,'Secondary'))
        self.confirm_button=button('Confirm & Import',self.ok);self.confirm_button.setObjectName('ConfirmMappingButton');r.addWidget(self.confirm_button)
        l.addLayout(r)
        self.h.valueChanged.connect(self.rebuild);self.rebuild()
        self.p.currentIndexChanged.connect(self.suggest_branch)
        if self.focused:
            hint=partner_suggestion(name,self.engine.s.partners())
            if hint and self.p.findData(hint)>=0 and self.widgets['partner'].currentData()==-1:self.p.setCurrentIndex(self.p.findData(hint))
        screen=parent.screen() or self.screen();area=screen.availableGeometry()
        width=min(900,max(1,area.width()-48));height=min(760,max(1,area.height()-96))
        self.setMinimumSize(min(380,width),min(260,height));self.resize(width,height);self.move(area.center()-self.rect().center())
    def toggle_advanced(self):
        shown=self.advanced_toggle.isChecked();self.advanced.setVisible(shown);self.advanced_toggle.setText('Hide advanced mapping' if shown else 'Show advanced mapping (optional)')
    def suggest_branch(self,*_):
        if self.b.currentData() and self.b.currentData()!=self.suggested_branch:return
        p=next((r for r in self.engine.s.partners() if r['id']==self.p.currentData()),None)
        new=p.get('branch_id','') if p else '';i=self.b.findData(new)
        if i>=0:self.b.setCurrentIndex(i);self.suggested_branch=new
    @staticmethod
    def configure_form(form):
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        form.setRowWrapPolicy(QFormLayout.RowWrapPolicy.WrapLongRows)
        form.setSpacing(8)
    @staticmethod
    def configure_combo(w):
        w.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        w.setMinimumContentsLength(12)
        w.setSizePolicy(QSizePolicy.Policy.Expanding,QSizePolicy.Policy.Fixed)
        w.setToolTip(w.currentText());w.currentTextChanged.connect(w.setToolTip)
    def rebuild(self,*_):
        self.widgets={}
        for form in (self.form,self.advanced_form):
            while form.rowCount():form.removeRow(0)
        headers=self.rows[self.h.value()-1];auto=row_one_mapping(self.rows)[0] if self.focused else detect([headers])[1];opts=[('Not mapped',-1)]+[(f'{i+1}: {str(h).strip()[:100]}',i) for i,h in enumerate(headers) if h is not None and str(h).strip()]
        for k in (*BASIC_FIELDS,*(x for x in ALIASES if x not in BASIC_FIELDS)):
            if self.focused and k in ('category','advisory','portal'):continue
            w=combo(opts,auto.get(k,-1));self.configure_combo(w);self.widgets[k]=w
            (self.form if k in BASIC_FIELDS else self.advanced_form).addRow(label(FIELD_LABELS[k],wrap=True),w)
        for w in self.widgets.values():w.currentIndexChanged.connect(self.update_preview)
        self.update_preview()
    def current_mapping(self):return {k:w.currentData() for k,w in self.widgets.items() if w.currentData()!=-1}
    def update_preview(self,*_):
        m=self.current_mapping();advanced=[FIELD_LABELS[k] for k in m if k not in BASIC_FIELDS]
        self.advanced_note.setText('Advanced auto-mapped fields: '+', '.join(advanced)+'. Expand to review or clear them.' if advanced else 'Advanced fields are not mapped. Leave them closed unless the Excel contains relevant columns.')
        data=mapped_preview(self.rows,self.h.value()-1,m);self.preview.setRowCount(len(data))
        for i,row in enumerate(data):
            for j,value in enumerate(row):self.preview.setItem(i,j,QTableWidgetItem(value))
    def ok(self):
        self.mapping=self.current_mapping();error=row_one_mapping(self.rows)[1] if self.focused else ''
        error=error or mapping_error(self.mapping,self.p.currentData(),self.b.currentData(),self.focused,partial=self.engine.partial_intake())
        if error:self.note.setText(error);return
        self.accept()

class Intake(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Data intake','Multiple UDIN Excel File Import','Read-only local XLSX / XLS / CSV parsing. No external services.',[button('Select files',self.files),button('Select folder',self.folder,'Secondary'),button('Quick demo import',self.quick,'Gold')]);w,l=card('Synthetic data only','Use the supplied Stage 3 testing package or your own fictional copies with DEMO-UDIN and DEMO-PAN identifiers.');l.addWidget(label('A mapping confirmation is displayed for each visible sheet. Unmapped information stays pending. Identical file/sheet hashes are skipped.','Muted',True));l.addWidget(button('Clear imported population',self.clear,'Secondary'));self.layout.addWidget(w);self.table('Imported sheets',['Source','Sheet','Header row','Mapping','Rows'],self.e.mappings);self.finish()
    def files(self):
        paths,_=QFileDialog.getOpenFileNames(self,'Select UDIN files','','UDIN data (*.xlsx *.xls *.csv)');self.load(paths)
    def folder(self):
        folder=QFileDialog.getExistingDirectory(self,'Select UDIN folder')
        if folder:self.load([str(p) for p in sorted(Path(folder).rglob('*')) if p.is_file() and not p.is_symlink() and p.suffix.lower() in ('.xlsx','.xls','.csv')])
    def quick(self):
        folder=QFileDialog.getExistingDirectory(self,"Select extracted synthetic testing folder")
        if folder:
            paths=sorted(Path(folder).glob("P*_FY_*_Synthetic.xlsx"))+sorted(Path(folder).glob("P*_Combined_3_Years.xlsx"))
            if not paths:QMessageBox.information(self,"Choose UDIN folder","Select the folder containing the supplied synthetic UDIN workbooks, not the parent folder.");return
            self.load([str(p) for p in paths],quick=True)
    def load(self,paths,quick=False,scope=None):
        if not paths:return
        pro=self.s.project()['mode']=='professional'
        if pro:
            from .vault import cloud_warning
            if any(cloud_warning(path) for path in paths):self.error('Move authorised inputs to a private, non-synchronised local folder before import.');return
        if pro and not getattr(self.s,'confidentiality',False):self.error('Confirm the confidentiality declaration in Security & Privacy first.');return
        if not self.confirm(f'Import {len(paths)} local files? '+('Confirm that you are authorised to process these records on this protected device.' if pro else 'Confirm all contents are fictional. No live data.')):return
        n=0;errors=[];skipped=[];start=len(self.e.rows);outside_scope=0
        for path in paths:
            try:
                digest,sheets=read_file(path,saved_values=self.e.partial_intake())
                for name,rows in sheets:
                    if scope is None and (digest,name) in self.e.files:continue
                    # Focused workspace uses physical row 1 only. Summary sheets are not UDIN data.
                    if getattr(self.e,'focused',False):
                        h=0;m,reason=row_one_mapping(rows)
                        if reason:
                            skipped.append(Path(path).name+' / '+name+': '+reason);continue
                    else:
                        if not rows:continue
                        h,m=detect(rows)
                    if quick and set(ALIASES)-{'serial','borrowing','networth'}<=set(m):
                        if getattr(self.e,'focused',False):m={k:v for k,v in m.items() if k not in ('category','advisory','portal')}
                        n+=self.e.import_sheet(path,digest,name,rows,h,m);continue
                    d=MappingDialog(self,Path(path).name+' / '+name,rows,self.e)
                    if d.exec():
                        n+=self.e.import_sheet(path,digest,name,rows,d.h.value()-1,d.mapping,d.p.currentData(),d.y.currentData(),d.b.currentData(),scope=scope)
                        if scope is not None:outside_scope+=self.e.last_scope_skipped
                    else:skipped.append(Path(path).name+' / '+name+': Skipped by reviewer.')
            except Exception as ex:errors.append(Path(path).name+': '+(str(ex) if isinstance(ex,ValueError) else 'Could not read file; check format and mapping.'))
        summary=f'{n} rows added. {len(errors)} file errors. {len(skipped)} worksheets skipped.'
        if scope is not None:summary+=f'\n\n{outside_scope} rows were not added because they are outside the selected partner/year or already retained. Check unmatched names and signing dates before relying on the revised population.'
        if skipped:summary+='\n\nSkipped worksheets (not imported):\n'+'\n'.join(skipped[:15])
        if len(skipped)>15:summary+=f'\n... and {len(skipped)-15} more.'
        if errors:summary+='\n\nFile errors:\n'+'\n'.join(errors[:12])
        if n and self.e.partial_intake():
            imported=self.e.rows[start:];pending=self.e.unresolved();review=sum(r['id'] in pending for r in imported);notes=sum(bool(r.get('intake_notes')) for r in imported)
            summary+=f'\n\n{review} imported rows need review; {notes} rows have import notes (formula results, missing cached values or other issues). All retained rows are available in Validation & Exceptions / All imported rows. Open Import Status to reconcile unmatched partners, offices and years in bulk. Eligible rows can be used for provisional sampling.'
        if not n:summary+='\n\nNo new rows imported. Check that the correct workbook has a UDIN column on Excel row 1; summary sheets do not contain individual engagements.'
        QMessageBox.information(self,'Import summary',summary);self.refresh()
    def clear(self):
        if self.confirm('Clear all imported rows, mapping, declarations and selections? Masters remain.'):
            from .engine import Engine
            self.s.engine=type(self.e)(self.s);self.s.log('Synthetic intake cleared');self.refresh()

class Mapping(StagePage):
    def __init__(self,shell):super().__init__(shell);heading(self.layout,'Data intake','Automatic Column Mapping','Confirmed mappings and original sheet header positions. To remap a file, remove its source worksheet from UDIN Excel Import and reimport it.');self.table('Mapping history',['File','Sheet','Header row','Mappings','Rows'],self.e.mappings);self.finish()

class Register(StagePage):
    def __init__(self,shell):
        super().__init__(shell);c=self.e.counts();heading(self.layout,'Data intake','Consolidated Engagement Register','Search and sort source records. Client tokens are project-specific; full PAN is not retained.');g=QGridLayout()
        for i,(k,v) in enumerate(c.items()):g.addWidget(kpi(k,v,'Actual session count'),0,i)
        self.layout.addLayout(g);issues=self.e.issues();rs=self.e.rows;self.t,l=self.table('UDIN source register',['UDIN','Client','Masked ID','Partner','Office','Signed','Generated','Underlying FY','Signing FY','Description','Service','Engagement ref','Status','Source','Sheet','Row','Validation','Resolution'],[[r['udin'],r['client'],r['mask'],r['partner'],r['branch'],display_date(r['signed']),display_date(r['generated']),r['fy'],r['year'],r['description'],r['service'],r['engagement'],r['status'],r['source'],r['sheet'],r['row'],'; '.join(issues.get(r['id'],['Eligible'])),r['resolution']] for r in rs],[r['id'] for r in rs]);l.addWidget(button('Correct selected record',lambda:self.act(lambda:self.correct(self.selected(self.t)))));self.finish()
    def correct(self,id):
        r=next(x for x in self.e.rows if x['id']==id);fields={'client':('Fictional client name',line(r['client'])),'identifier':('New DEMO-PAN / CLIENT (leave unchanged if blank)',line()),'partner':('Signing partner',combo(self.partners(),r['partner'])),'branch':('Signing office',combo(self.branches(),r['branch'])),'signed':('Signing date DD-MM-YYYY',line(display_date(r['signed']))),'file_year':('File year check',combo(self.years(),r['file_year'])),'fy':('Underlying engagement FY',line(r['fy'])),'service':('Confirmed service',combo(SERVICES,r['service'])),'status':('UDIN status',combo(['active','revoked','unknown'],r['status'])),'engagement':('Distinct engagement reference',line(r['engagement'])),'category':('Form 1 category A–K',combo(['']+list('ABCDEFGHIJK'),r['category'])),'entity':('Special entity type',combo(['','other','listed','central psu','state psu','central cooperative society','bank','insurance'],r['entity'])),'turnover':('Turnover ₹ crore',line(str(r['turnover']) if r['turnover'] is not None else '')),'concentration':('Revenue share %',line(str(r['concentration']) if r['concentration'] is not None else '')),'tender':('Tender',combo(['','yes','no'],r['tender'].lower())),'advisory':('Regulatory advisory',combo(['','yes','no'],r['advisory'].lower())),'portal':('Portal mandatory',combo(['','yes','no'],r['portal'].lower())),'replacement':('Replacement UDIN',line(r['replacement'])),'highest':('Highest statutory turnover',QCheckBox('Independently verified highest assignment / tie')),'confirmed_revoked':('Revoked UDIN',QCheckBox('Underlying engagement independently confirmed')),'excluded':('Exclude from population with evidence',QCheckBox('Confirmed exclusion')),'reason':('Evidence / justification',line())};fields['excluded'][1].setChecked(r['excluded']);fields['confirmed_revoked'][1].setChecked(r['confirmed_revoked']);fields['highest'][1].setChecked(r['highest']);self.edit('Correct synthetic record','Original file / sheet / row lineage is retained. Corrections invalidate selections.',fields,lambda d:self.e.correction(id,{k:v for k,v in d.items() if k!='reason'},d['reason']))

class Validation(Register):
    def __init__(self,shell):
        StagePage.__init__(self,shell);heading(self.layout,'Data intake','Validation & Exceptions','Correct unresolved records and reconcile against independently entered Form 1 counts.');issues=self.e.issues();rs=[r for r in self.e.rows if r['id'] in issues];self.t,l=self.table('Exceptions and exclusions',['UDIN','Client','Partner','Year','Issue','Source','Row'],[[r['udin'],r['client'],r['partner'],r['year'],'; '.join(issues[r['id']]),r['source'],r['row']] for r in rs],[r['id'] for r in rs]);l.addWidget(button('Review / correct selected row',lambda:self.act(lambda:self.correct(self.selected(self.t)))));self.table('Form 1 partner / year reconciliation',['Partner','Signing FY','Eligible instances','Declared','Status'],self.e.reconciliation());self.table('Form 1 A–K / service reconciliation',['Category','Service','Eligible instances','Declared','Status'],self.e.category_recon());w,l=card('Classification rules','Local keyword matching; unclear descriptions require reviewer confirmation.');l.addWidget(button('Add keyword rule',self.keyword,'Secondary'));l.addWidget(button('Enter reconciliation',lambda:shell.navigate('status')));self.layout.addWidget(w);self.finish()
    def keyword(self):
        self.edit('Add classification keyword','Literal phrase for future imports; overlapping matches remain unclassified.',{'service':('Service',combo(SERVICES[:-1])),'phrase':('Keyword phrase',line())},self.add_keyword)
    def add_keyword(self,d):
        import re
        from .intake import norm
        if not norm(d['phrase']):raise ValueError('Enter a keyword.')
        self.e.patterns.append((d['service'],re.escape(norm(d['phrase']))));self.e.s.log('Local classification rule added')

class Status(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Data intake','Partner-wise & Year-wise Import Status','Actual imported rows, eligible instances and Form 1 declarations. NIL requires confirmation.');raw=Counter((r['partner'],r['year']) for r in self.e.rows);rec=self.e.reconciliation();self.t,l=self.table('Expected partner-year groups',['Partner','Signing FY','Raw rows','Eligible','Form 1 declared','Status'],[[p,y,raw[p,y],c,d,status] for p,y,c,d,status in rec],[(p,y) for p,y,*_ in rec]);l.addWidget(button('Enter declared count',lambda:self.act(lambda:self.declare(self.selected(self.t)))));l.addWidget(button('Confirm NIL',lambda:self.act(lambda:self.nil(self.selected(self.t))),'Secondary'));self.ct,cl=self.table('Form 1 category / service counts',['Category','Service','Eligible','Declared','Status'],self.e.category_recon(),[(x[0],x[1]) for x in self.e.category_recon()]);cl.addWidget(button('Enter A–K / service declaration',self.category));self.finish()
    def declare(self,key):
        p,y=key;self.edit('Form 1 declaration',f'{p} / {y}: enter independent Form 1 count on the same instance basis.',{'n':('Declared count',line()),'reason':('Source / evidence',line())},lambda d:self.e.set_recon(p,y,d['n'],d['reason']))
    def nil(self,key):
        reason,ok=QInputDialog.getText(self,'Confirm NIL','Evidence for no assurance engagements:')
        if ok:self.e.set_nil(*key,reason);self.refresh()
    def category(self):
        k=self.ct.selected_key();self.edit('Form 1 A–K declaration','Enter independent declared count for the entire review period, on the comparable service instance basis.',{'cat':('Category',combo(list('ABCDEFGHIJK'),k[0] if k else None)),'service':('Service',combo(SERVICES[:-2],k[1] if k else None)),'n':('Count',line()),'reason':('Evidence',line())},lambda d:self.e.set_category(d['cat'],d['service'],d['n'],d['reason']))

class Additional(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Data intake','Additional Information','Confirm complete disclosures from Form 1 or other evidence; tag only affected engagements in the register. Pending is not Not Applicable.');self.t,l=self.table('Mandatory evidence',['Rule','Information','Status','Evidence'],[[k,FACTS[k],*self.e.facts[k]] for k in FACTS],list(FACTS));l.addWidget(button('Confirm selected criterion',lambda:self.act(lambda:self.fact(self.selected(self.t)))));w,l=card('Scope and age','Ordinary full-unit review only in this demo. Special or short-period treatment requires professional validation.');l.addWidget(label(f'Age band: {self.e.age} | Full scope confirmed: {self.e.full_review}'));l.addWidget(button('Confirm age / scope',self.scope));l.addWidget(button('Load supplied synthetic evidence',lambda:self.act(self.fixture),'Gold'));self.layout.addWidget(w);self.finish()
    def fixture(self):
        path,_=QFileDialog.getOpenFileName(self,"Select Expected_Results.json from the test dataset", "", "Synthetic evidence (*.json)")
        if path and self.confirm("Load independently prepared fictional declarations and resolve the three known fixture exceptions? This is for the capstone demo only."):
            from .fixture_evidence import apply_fixture_evidence
            apply_fixture_evidence(self.e,path);self.refresh()
    def fact(self,k):
        st,ev=self.e.facts[k];self.edit('Confirm '+k,FACTS[k],{'status':('Applicability',combo(['Information Pending','Applicable','Not Applicable'],st)),'evidence':('Source / evidence',line(ev))},lambda d:self.e.set_fact(k,d['status'],d['evidence']))
    def scope(self):
        cb=QCheckBox('Ordinary full review scope confirmed');cb.setChecked(self.e.full_review);self.edit('Confirm demo scope','Review period, firm age and financial basis must be checked against the assignment.',{'age':('Age band',combo(['Unconfirmed','1–3 FY','>3 FY'],self.e.age)),'scope':('Scope',cb),'evidence':('Basis / evidence',line())},self.save_scope)
    def save_scope(self,d):
        if not d['evidence'].strip():raise ValueError('Evidence required.')
        self.e.age=d['age'];self.e.full_review=d['scope'];self.e.touch('Demo scope confirmed');self.e.set_fact('R11','Applicable',d['evidence'])

class Sampling(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','Automated Sample Selection','Deterministic local rule engine. Drafts remain provisional until all evidence is resolved.',[button('Generate draft',self.generate,'Gold')]);e=self.e.eligible();target,full,note=self.e.minimum(e);w,l=card('Minimum sample calculation',note);l.addWidget(label(f'Eligible instances: {len(e)} | Countable population: {len({group(r) for r in e})} | Minimum: {target if target is not None else "Pending"}','SectionTitle',True));self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(self.e.seed);l.addWidget(label('Reproducible random seed'));l.addWidget(self.seed);self.layout.addWidget(w);self.table('Rule validation',['Rule','Condition','Result','Evidence / coverage'],self.e.results());self.layout.addWidget(button('Review selected samples',lambda:shell.navigate('approval')));self.finish()
    def generate(self):self.e.generate(self.seed.value());self.refresh()

class Approval(StagePage):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Sampling','Reviewer Approval','Demo approval only. No professional clearance. Every change is revalidated.');rs=[r for r in self.e.eligible() if r['id'] in self.e.selected];w,l=card('Selection summary');l.addWidget(label(f'{len(rs)} instances / {len({group(r) for r in rs})} countable groups | '+('Demo approved' if self.e.approved else 'Draft / not approved'),'SectionTitle',True));self.layout.addWidget(w);self.t,l=self.table('Proposed samples',['UDIN','Client','Partner','Office','Signing FY','Service','Reason'],[[r['udin'],r['client'],r['partner'],r['branch'],r['year'],r['service'],'; '.join(self.e.selected[r['id']])] for r in rs],[r['id'] for r in rs]);l.addWidget(button('Remove selected sample',lambda:self.act(self.remove),'Secondary'));avail=[r for r in self.e.eligible() if r['id'] not in self.e.selected];self.a,al=self.table('Eligible alternatives',['UDIN','Client','Partner','Office','Year','Service'],[[r['udin'],r['client'],r['partner'],r['branch'],r['year'],r['service']] for r in avail],[r['id'] for r in avail]);al.addWidget(button('Add selected alternative',lambda:self.act(self.add)));al.addWidget(button('Replace selected sample with selected alternative',lambda:self.act(self.replace),'Secondary'));self.table('Revalidated criteria',['Rule','Condition','Result','Coverage'],self.e.results());self.layout.addWidget(button('Approve demo selection',lambda:self.act(self.approve),'Gold'));self.table('Selection revision history',['Action','Detail'],[['Generated',f'Seed {h[0]} · {len(h[1])} instances'] if isinstance(h[0],int) else ['Modified',f'{len(h[1])} → {len(h[2])} instances · {h[3]}'] if h[0]=='modified' else ['Selection invalidated',h[-1]] if h[0]=='invalidated' else ['Record correction',h[-1]] for h in self.e.history]);self.finish()
    def reason(self,title):
        r,ok=QInputDialog.getText(self,title,'Justification:');return r if ok else None
    def remove(self):
        k=self.selected(self.t);r=self.reason('Remove sample')
        if r is not None:self.e.modify(remove=k,reason=r);self.refresh()
    def add(self):
        k=self.selected(self.a);r=self.reason('Add sample')
        if r is not None:self.e.modify(add=k,reason=r);self.refresh()
    def replace(self):
        k=self.selected(self.t);a=self.selected(self.a);r=self.reason('Replace sample')
        if r is not None:self.e.modify(add=a,remove=k,reason=r);self.refresh()
    def approve(self):
        r=self.reason('Representative selection rationale')
        if r is not None:
            try:self.e.approve(r)
            finally:self.refresh()

STAGE3={'import':Intake,'mapping':Mapping,'register':Register,'validation':Validation,'status':Status,'additional':Additional,'sampling':Sampling,'approval':Approval}
