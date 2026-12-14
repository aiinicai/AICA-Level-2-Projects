import os, uuid, threading, tkinter as tk
from tkinter import ttk, messagebox, simpledialog, filedialog
from unittest.mock import patch
from AuditLens_AI_V2 import AIApp

class FinalApp(AIApp):
    def __init__(self, root):
        super().__init__(root)
        self.client=None; self.filename=None; self.cloud_busy=False
        root.title('AuditLens AI | Version 3.0')
        bar=ttk.Frame(root,padding=8); bar.pack(fill='x',before=self.metrics)
        for label,fn in [('Configure Gemini key',self.key),('Connect to Supabase',self.connect),('Save Audit to Cloud',self.save_cloud),('View Previous Audits',self.history),('Disconnect',self.disconnect)]:
            ttk.Button(bar,text=label,command=fn).pack(side='left',padx=3)
        self.status.set('Version 3.0 | Fictional data only | Cloud disconnected')
    def key(self):
        if self.busy:return
        k=simpledialog.askstring('Gemini','Enter Gemini API key (session only):',show='*',parent=self.root)
        if k and k.strip():os.environ['GEMINI_API_KEY']=k.strip(); self.status.set('Gemini key configured for this session.')
    def load(self):
        if self.busy or self.cloud_busy:return
        p=filedialog.askopenfilename(filetypes=[('Excel workbook','*.xlsx')])
        if not p:return
        with patch('tkinter.filedialog.askopenfilename',return_value=p):
            super().load()
        if self.result is None:self.filename=os.path.basename(p)
    def run(self):
        if not self.cloud_busy:super().run()
    def generate(self):
        if not self.cloud_busy:super().generate()
    def job(self,fn,done):
        if self.cloud_busy or self.busy:return
        self.cloud_busy=True; self.status.set('Cloud operation in progress...')
        def work():
            try: value=fn(); error=None
            except Exception as e: value=None; error=type(e).__name__+' (check credentials, network and database policies)'
            self.root.after(0,finish,value,error)
        def finish(value,error):
            self.cloud_busy=False
            if error:self.status.set('Cloud operation failed. Local report remains available.'); messagebox.showerror('Supabase',error)
            else:done(value)
        threading.Thread(target=work,daemon=True).start()
    def connect(self):
        if self.cloud_busy or self.busy:return
        url=simpledialog.askstring('Supabase','Project URL:',initialvalue=os.getenv('SUPABASE_URL',''),parent=self.root)
        if not url:return
        key=simpledialog.askstring('Supabase','Publishable key (not secret key):',initialvalue=os.getenv('SUPABASE_KEY',''),show='*',parent=self.root)
        if not key:return
        if not key.startswith('sb_publishable_'):return messagebox.showerror('Key','Use the publishable key.')
        from urllib.parse import urlparse
        u=urlparse(url.strip())
        if u.scheme!='https' or not u.hostname or not u.hostname.endswith('.supabase.co') or u.username or u.password or u.port or u.path not in ('','/') or u.query or u.fragment:return messagebox.showerror('URL','Use the HTTPS Supabase project URL.')
        email=simpledialog.askstring('Supabase','Authentication user email:',parent=self.root)
        if not email:return
        pw=simpledialog.askstring('Supabase','Authentication user password:',show='*',parent=self.root)
        if not pw:return
        def work():
            from supabase import create_client
            c=create_client(url.strip(),key.strip()); c.auth.sign_in_with_password({'email':email,'password':pw}); c.table('audit_sessions').select('id').limit(1).execute(); return c
        def done(c):self.client=c; self.status.set('Supabase connected and authenticated.'); messagebox.showinfo('Supabase','Login and database read successful.')
        self.job(work,done)
    def disconnect(self):
        if self.cloud_busy or self.busy:return
        self.client=None; self.status.set('Cloud disconnected locally.')
    def save_cloud(self):
        if self.cloud_busy or self.busy:return
        if not self.client:return messagebox.showwarning('Supabase','Connect first.')
        if self.result is None or not self.ai_text:return messagebox.showwarning('Audit','Run scrutiny and generate AI observations first.')
        if not messagebox.askyesno('Consent','Save fictional demonstration file name, flagged party names, voucher details, amounts and AI observations to Supabase?'):return
        d=self.result[0]; f=d[d['Audit flags']!='']; sid=str(uuid.uuid4()); c=self.client
        session=dict(id=sid,file_name=self.filename or 'Demo ledger',total_transactions=len(d),flagged_transactions=len(f),high_risk_transactions=int((f.Risk=='High').sum()),flagged_value=float(f.Amount.sum()),auditor_name='CA Vinayak V. Dhumatkar')
        findings=[dict(session_id=sid,voucher_number=r['Voucher Number'],transaction_date=r.Date.strftime('%Y-%m-%d'),party_name=r['Party Name'],amount=float(r.Amount),risk_level=r.Risk,audit_exception=r['Audit flags'],review_status=r['Review status'],auditor_remarks=r['Auditor remarks']) for _,r in f.iterrows()]
        ai=dict(session_id=sid,gemini_model=self.ai_model,ai_observations=self.ai_text)
        def work():
            try:
                c.table('audit_sessions').insert(session).execute()
                if findings:c.table('audit_findings').insert(findings).execute()
                c.table('audit_ai_observations').insert(ai).execute()
            except Exception:
                try:c.table('audit_sessions').delete().eq('id',sid).execute()
                except Exception:pass
                raise
            return sid
        def done(s):self.status.set('Audit saved to Supabase.'); messagebox.showinfo('Cloud saved','Session ID: '+s+'\nFindings: '+str(len(findings)))
        self.job(work,done)
    def history(self):
        if not self.client:return messagebox.showwarning('Supabase','Connect first.')
        c=self.client
        def work():return c.table('audit_sessions').select('*').order('created_at',desc=True).limit(50).execute().data
        def done(rows):
            win=tk.Toplevel(self.root); win.title('Previous audit sessions'); win.geometry('900x450')
            tree=ttk.Treeview(win,columns=('Date','File','Total','Flagged','High','Value'),show='headings'); tree.pack(fill='both',expand=True)
            for col in tree['columns']:tree.heading(col,text=col); tree.column(col,width=130)
            for r in rows:tree.insert('', 'end',iid=r['id'],values=(r['created_at'][:10],r['file_name'],r['total_transactions'],r['flagged_transactions'],r['high_risk_transactions'],r['flagged_value']))
            def detail():
                sel=tree.selection()
                if not sel:return
                sid=sel[0]
                def fetch():return (c.table('audit_findings').select('*').eq('session_id',sid).order('id').execute().data,c.table('audit_ai_observations').select('*').eq('session_id',sid).execute().data)
                def show(data):
                    w=tk.Toplevel(self.root); w.title('Saved audit details'); w.geometry('900x650'); t=tk.Text(w,wrap='word'); t.pack(fill='both',expand=True)
                    for r in data[0]:t.insert('end',f"{r['voucher_number']} | {r['party_name']} | {r['amount']} | {r['risk_level']} | {r['audit_exception']}\n")
                    for r in data[1]:t.insert('end','\nAI model: '+r['gemini_model']+'\n'+r['ai_observations'])
                    t.config(state='disabled'); self.status.set('Saved audit retrieved.')
                self.job(fetch,show)
            ttk.Button(win,text='View selected audit',command=detail).pack(); self.status.set('Cloud history retrieved.')
        self.job(work,done)
if __name__=='__main__':
    root=tk.Tk(); FinalApp(root); root.mainloop()
