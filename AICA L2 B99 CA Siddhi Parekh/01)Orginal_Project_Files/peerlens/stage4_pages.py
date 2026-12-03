"""Qt views for protected project actions and actual local report exports."""
from pathlib import Path
from .backups import make_backup,restore_backup,owner,is_versioned_backup
from PySide6.QtWidgets import (QFileDialog,QInputDialog,QLineEdit,QMessageBox,QHBoxLayout,QCheckBox)
from .pages import Page,combo
from .widgets import heading,card,label,button,Table
from .vault import save_project,load_project,new_assignment,cloud_warning,verify_audit
from .reporting import REPORT_NAMES,FOCUSED_REPORT_NAMES,export_report,status,ensure_exportable
from .professional import professional
from .focused import enable_focus

class Actions(Page):
    def attempt(self,fn):
        try:fn()
        except (ValueError,OSError,RuntimeError) as exc:self.error(str(exc))
        except Exception:self.error('Operation failed. No confidential diagnostic details were recorded. Check the input or contact the developer.')
    def passphrase(self,confirm=False):
        text,ok=QInputDialog.getText(self,'Encrypted project','Project passphrase (12–256 characters; no recovery):',QLineEdit.EchoMode.Password)
        if not ok:return None
        if confirm:
            text2,ok=QInputDialog.getText(self,'Confirm passphrase','Repeat project passphrase:',QLineEdit.EchoMode.Password)
            if not ok:return None
            if text!=text2:raise ValueError('Passphrases do not match.')
        return text
    def path_ok(self,path):
        if professional(self.s) and cloud_warning(path):raise ValueError('Select a private local, non-synchronised path for professional data.')
        return not cloud_warning(path) or self.confirm('This location may be cloud-synchronised or a network folder. Prefer a private local non-synchronised folder. Continue for synthetic data only?')
    def replace_workspace(self,store,path=None):
        old=self.shell.store;self.shell.store=enable_focus(store);self.shell.project_path=path;old.db.close();self.shell.navigate('dashboard',force=True)

class Reports(Actions):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Output & control','Excel & PDF Reports','Generate local reports using the current review snapshot. Selection output only. Masked, draft or reviewer-finalised provisional selection.')
        w,l=card('Report readiness',status(self.s));e=self.s.engine;c=e.counts();l.addWidget(label(f'{c["raw"]} source rows • {c["groups"]} countable population • {len(e.selected)} selected instances • {c["exceptions"]} unresolved records',wrap=True));l.addWidget(label('Reports are not encrypted by default. Save only in a protected local folder. Full PAN and UDIN are not exported. The selection list includes client names and source-row references. Review before sharing.','Pending',True));self.layout.addWidget(w)
        w,l=card('Export report');self.choice=combo(['Complete report',*(FOCUSED_REPORT_NAMES if getattr(self.s.engine,'focused',False) else REPORT_NAMES)],'Final Sample Selection');l.addWidget(label('Report / worksheet'));l.addWidget(self.choice);self.permission=QCheckBox('I am authorised to export this confidential selection.' if professional(self.s) else 'I confirm this is synthetic data and I am authorised to export it.');l.addWidget(self.permission);r=QHBoxLayout();r.addWidget(button('Export Excel',lambda:self.attempt(lambda:self.export('xlsx'))));r.addWidget(button('Export PDF',lambda:self.attempt(lambda:self.export('pdf')),'Gold'));l.addLayout(r);self.layout.addWidget(w);self.finish()
    def export(self,kind):
        if not self.permission.isChecked():raise ValueError('Confirm the export declaration first.')
        name=self.choice.currentData();only=None if name=='Complete report' else name
        ensure_exportable(self.s,only)
        if not self.s.engine.approved and not self.confirm('This selection is not approved. Export a clearly marked draft?'):return
        path,_=QFileDialog.getSaveFileName(self,'Export masked selection report','PeerLens_'+(only or 'Complete').replace(' ','_')+'.'+kind,('Excel (*.xlsx)' if kind=='xlsx' else 'PDF (*.pdf)'))
        if not path:return
        if Path(path).suffix.lower()!='.'+kind:path+='.'+kind
        if not self.path_ok(path):return
        export_report(self.s,path,kind,only);QMessageBox.information(self,'Report exported','The local masked report was created successfully. Review before sharing.')

class Security(Actions):
    def __init__(self,shell):
        super().__init__(shell);heading(self.layout,'Output & control','Security & Privacy','Offline encrypted vault and assignment controls. Single-reviewer workspace.')
        w,l=card('Assignment storage','Temporary mode by default. Saving writes an authenticated encrypted .peer snapshot. Reopening does not require the original Excel files.')
        l.addWidget(label('Current project: '+(Path(shell.project_path).name if shell.project_path else 'Temporary in-memory workspace'),wrap=True))
        for items in [[('New assignment',self.new),('Open existing project',self.open),('Close assignment',self.close_assignment)],[('Save project',lambda:self.save(False)),('Save project as',lambda:self.save(True)),('Create backup',self.backup)],[('Retrieve older backup',self.restore),('Delete saved project',self.delete)]]:
            r=QHBoxLayout()
            for name,fn in items:r.addWidget(button(name,lambda f=fn:self.attempt(f),'Secondary'))
            l.addLayout(r)
        l.addWidget(label('Create backup before submission and before each Board-directed revision. Retrieve older backup opens a separate working copy; use Save Project As for the revised assignment. Backup names include your non-confidential reference and timestamp.','Muted',True))
        l.addWidget(label('Save requires a project passphrase every time. No application login is required; the passphrase protects the saved project. There is no recovery. Close/new/open replaces the active RAM workspace; save first.','Pending',True));self.layout.addWidget(w)
        w,l=card('Local workspace access');l.addWidget(label('Single reviewer: no application login or automatic application lock. Use Windows lock (Win+L) when away. Encrypted project passphrases remain required. Existing firm-account projects are not migrated. Independent validation is pending.','Muted',True));self.layout.addWidget(w)
        w,l=card('Confidentiality and retention');self.declaration=QCheckBox('I confirm my authority and confidentiality obligations for this assignment.' if professional(self.s) else 'I confirm this assignment is synthetic and used only for authorised capstone testing.');self.declaration.setChecked(getattr(self.s,'confidentiality',False));l.addWidget(self.declaration);self.declaration.toggled.connect(self.declare);r=QHBoxLayout();r.addWidget(label('Review retention reminder (days)'),1);self.retention=combo([('30 days',30),('90 days',90),('180 days',180),('365 days',365)],getattr(self.s,'retention_days',90));r.addWidget(self.retention);r.addWidget(button('Save preference',self.retain,'Secondary'));l.addLayout(r);l.addWidget(label('Reminder only; no automatic destruction. Deletion removes a chosen encrypted file, not all backup copies or forensic remnants. Confirm professional retention obligations independently.','Muted',True));self.layout.addWidget(w)
        w,l=card('Security status');l.addWidget(Table(['Control','Status'],[['Workspace','Professional' if professional(self.s) else 'Training'],['Project encryption','AES-256-GCM + scrypt'],['Client identity','Project HMAC token'],['Audit chain','Verified' if verify_audit(self.s) else 'FAILED'],['Network','No external integrations; Windows network test pending'],['Data handling','RAM / encrypted snapshots; exported reports are plaintext'],['Retention','Reminder and controlled deletion only']],search=False));self.layout.addWidget(w);self.finish()
    def declare(self,v):self.s.confidentiality=v;self.s.log('Confidentiality declaration updated')
    def retain(self):self.s.retention_days=self.retention.currentData();self.s.log('Retention reminder preference updated');self.notify('Retention preference saved to current project.')
    def new(self):
        if not self.confirm('Replace the current workspace? Save it first if needed.'):return
        name,ok=QInputDialog.getText(self,'New assignment','Practice Unit name:')
        if ok:
            if not name.strip():raise ValueError('Enter the Practice Unit name.')
            if professional(self.s):
                s=self.shell.auth.new_workspace();s.db.execute('UPDATE project SET pu_name=?',(name.strip(),));s.db.commit();self.replace_workspace(s)
            else:self.replace_workspace(new_assignment(name))
    def close_assignment(self):
        if self.confirm('Close current assignment and reset to a fresh workspace? Unsaved changes will be lost.'):
            from .store import Store
            if professional(self.s):
                self.replace_workspace(self.shell.auth.new_workspace())
            else:self.replace_workspace(Store())
    def open(self):
        path,_=QFileDialog.getOpenFileName(self,'Open encrypted project',str(self.shell.auth.backup_dir()) if professional(self.s) else '','PeerLens projects (*.peer)')
        if not path or not self.path_ok(path) or not self.confirm('Replace current workspace? Save unsaved changes first.'):return
        pw=self.passphrase()
        if pw is None:return
        s=load_project(path,pw,self.s.project()['mode'])
        if professional(self.s) and s.project()['reviewer_id']!=self.shell.auth.record()['user']:
            s.db.close();raise ValueError('Project belongs to a different local reviewer.')
        s.log('Encrypted project opened');self.replace_workspace(s,None if is_versioned_backup(path) else path)
        from datetime import datetime,timezone
        age=(datetime.now(timezone.utc)-datetime.fromisoformat(s.saved_utc)).days
        if age>=s.retention_days:QMessageBox.information(self.shell,'Retention reminder','Review whether retention of this encrypted project is still necessary. Nothing is automatically deleted.')
    def save(self,as_new,backup=False):
        path=self.shell.project_path if not as_new else None
        if not path:
            path,_=QFileDialog.getSaveFileName(self,'Save encrypted backup' if backup else 'Save encrypted project','PeerLens_Backup.peer' if backup else 'PeerLens_Selection.peer','PeerLens projects (*.peer)')
        if not path:return
        if Path(path).suffix.lower()!='.peer':path+='.peer'
        if not self.path_ok(path):return
        if Path(path).exists() and (as_new or not self.shell.project_path):raise ValueError('Choose a new filename to preserve previous assignments and backups.')
        if Path(path).exists() and not self.confirm('Replace this active project? Create a versioned backup first if needed.'):return
        pw=self.passphrase(True)
        if pw is None:return
        if not getattr(self.s,'confidentiality',False):raise ValueError('Confirm the confidentiality declaration on this screen first.')
        if Path(path).exists():
            previous=load_project(path,pw,self.s.project()['mode'])
            try:
                if professional(self.s):owner(previous,self.shell.auth.record()['user'])
            finally:previous.db.close()
        self.s.log('Encrypted backup requested' if backup else 'Encrypted project save requested');save_project(self.s,path,pw)
        if not backup:self.shell.project_path=path
        self.notify('Encrypted project saved.');QMessageBox.information(self,'Saved','Encrypted project saved successfully. Keep your passphrase safe.');self.refresh()
    def delete(self):
        path,_=QFileDialog.getOpenFileName(self,'Delete encrypted project','','PeerLens projects (*.peer)')
        if not path:return
        if not self.path_ok(path):return
        if self.shell.project_path and Path(path).resolve()==Path(self.shell.project_path).resolve():raise ValueError('Close the active project before deleting its saved file.')
        if not self.confirm('Permanently remove this chosen encrypted file? Ensure retention requirements and backups have been considered.'):return
        pw=self.passphrase()
        if pw is None:return
        verified=load_project(path,pw,self.s.project()['mode'])
        try:
            if professional(self.s):owner(verified,self.shell.auth.record()['user'])
        finally:verified.db.close()
        Path(path).unlink();self.s.log('Reviewer deleted an encrypted project');self.notify('Selected encrypted file removed. Other copies are unaffected.')
    def backup(self):
        if not getattr(self.s,'confidentiality',False):raise ValueError('Confirm the confidentiality declaration first.')
        reason,ok=QInputDialog.getText(self,'Create encrypted backup','Reason / stage (e.g. Submitted selection before PRB scrutiny):')
        if not ok:return
        reference,ok=QInputDialog.getText(self,'Backup reference','Non-confidential assignment code (e.g. PRB-2026-01; no client names):',text='Assignment')
        if not ok:return
        folder=QFileDialog.getExistingDirectory(self,'Backup destination (default: your private backup folder)',str(self.shell.auth.backup_dir()))
        if not folder:return
        if not self.path_ok(folder):return
        pw=self.passphrase(True)
        if pw is None:return
        path=make_backup(self.s,self.shell.auth,pw,reason,folder,reference);QMessageBox.information(self,'Backup created','New encrypted snapshot saved. Earlier versions are retained.\n'+str(path));self.refresh()
    def restore(self):
        path,_=QFileDialog.getOpenFileName(self,'Retrieve historical backup',str(self.shell.auth.backup_dir()),'PeerLens projects (*.peer)')
        if not path or not self.path_ok(path) or not self.confirm('Open a historical backup as a NEW working copy? Save your current work first. The original backup will not be overwritten.'):return
        pw=self.passphrase()
        if pw is None:return
        s=restore_backup(path,pw,self.shell.auth);self.replace_workspace(s,None);QMessageBox.information(self.shell,'Backup restored','The historical selection is available. Use Review & Final Selection to revise samples, or Automated Sampling to rerun. Save As a new project; retain the original backup.')
STAGE4={'reports':Reports,'security':Security}
