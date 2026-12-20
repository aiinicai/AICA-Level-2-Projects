import tkinter as tk
from tkinter import ttk,filedialog,messagebox,simpledialog
from pathlib import Path
from core.engine import Mapping,Finance,run_batch,Blocked
from core.vault import save_vault,load_vault,restore_text
from core.review import manifest,approve,verify_approval
from core.preview import preview
from core.reconcile import restore_amount
class App(tk.Tk):
    def __init__(self):
        super().__init__(); self.title('CA Data Anonymisation Utility'); self.geometry('940x780'); self.result=None; self.expected=None; self.files=[]; self.mapping=Mapping(); self.vault_dir=None
        self.configure(bg='#132238'); style=ttk.Style(self);style.theme_use('clam')
        tk.Label(self,text='CA Data Anonymisation Utility',font=('Segoe UI',23,'bold'),bg='#132238',fg='white').pack(pady=(22,4))
        tk.Label(self,text='Developed by CA Kamlesh Amlani  |  OFFLINE • RC7 CAPSTONE TEST BUILD',bg='#132238',fg='#a7c7e7').pack()
        panel=ttk.Frame(self,padding=20);panel.pack(fill='both',expand=True,padx=20,pady=20)
        ttk.Button(panel,text='Select synthetic files',command=self.choose).pack(anchor='w');self.list=tk.Listbox(panel,height=6);self.list.pack(fill='x',pady=8)
        ttk.Label(panel,text='Explicitly approved non-confidential field names (comma separated)').pack(anchor='w');self.fields=ttk.Entry(panel);self.fields.pack(fill='x')
        ttk.Label(panel,text='Manual confidential literals (one per line; memory only)').pack(anchor='w');self.manual=tk.Text(panel,height=4);self.manual.pack(fill='x')
        ttk.Label(panel,text="Optional reconciliation: source:field pairs, e.g. 1:amount,2:amount").pack(anchor="w");self.recon=ttk.Entry(panel);self.recon.pack(fill="x")
        self.mode=tk.BooleanVar();ttk.Checkbutton(panel,text='Financial mode (integer multiplier 2; synthetic testing only)',variable=self.mode).pack(anchor='w',pady=8)
        ttk.Button(panel,text='Process to local review folder',command=self.run).pack(anchor='w');self.status=ttk.Label(panel,text='Awaiting synthetic inputs');self.status.pack(anchor='w',pady=10)
        tools=ttk.Frame(panel);tools.pack(fill='x',pady=8)
        for idx,(label,cmd) in enumerate([('Save private vault',self.save),('Restore AI reply',self.restore),('Review outputs',self.review),('Check approval',self.check_approval),('Compare files',self.compare),('Restore amount',self.amount),('Mapping review',self.mapping_review),('PDF visual',self.visual)]):ttk.Button(tools,text=label,command=cmd).grid(row=idx//4,column=idx%4,sticky='ew',padx=4,pady=3)
        ttk.Button(panel,text="New private case (clear mapping)",command=self.new_case).pack(anchor="w")
        from core.image_gui import open_review
        from core.coverage_gui import office, visual
        ttk.Button(panel,text="Office text reconstruction",command=lambda:office(self)).pack(anchor="w")
        ttk.Button(panel,text="Scanned / hybrid PDF masking",command=lambda:visual(self)).pack(anchor="w")
        ttk.Button(panel,text="Manual image masking / offline OCR",command=lambda:open_review(self)).pack(anchor="w")
    def new_case(self):
        if not messagebox.askyesno("New case","Clear current private mapping and selections? Save vault first if needed."):return
        self.mapping=Mapping();self.result=None;self.expected=None;self.files=[];self.list.delete(0,"end");self.manual.delete("1.0","end");self.fields.delete(0,"end");self.recon.delete(0,"end");self.mode.set(False);self.status.config(text="New private case")
    def adopt_visual(self,result,expected):
        self.result=result; self.expected=expected; self.files=[]
        self.list.delete(0,"end"); self.status.config(text="Visual review required: "+result.name)
    def mapping_review(self):
        from core.engine import load, fields, IDENTITY, AMOUNTS
        candidate=Mapping()
        try:
            for p in map(Path,self.files):
                ext=p.suffix.lower()
                pw=simpledialog.askstring('PDF password','Password if needed',show='*') if ext=='.pdf' else None
                obj=load(p,pw)
                if ext=='.pdf':candidate.discover(obj)
                elif ext in ('.docx','.pptx'):
                    for line in obj:candidate.discover(line)
                else:
                    for k,v in fields(obj,ext):
                        if k in IDENTITY:candidate.add(v,k.upper())
                        if isinstance(v,str) and k not in AMOUNTS:candidate.discover(v)
            for v in self.manual.get('1.0','end').splitlines():candidate.add(v)
        except Exception:messagebox.showerror('Mapping','Inspection blocked');return
        win=tk.Toplevel(self);win.title('Private mapping candidates — local only');win.geometry('850x550')
        ttk.Label(win,text='Edit or add literal candidates, one per line. Automatic discovery still runs.').pack()
        t=tk.Text(win);t.pack(fill='both',expand=True);t.insert('1.0','\n'.join(candidate.values))
        def apply():
            self.manual.delete('1.0','end');self.manual.insert('1.0',t.get('1.0','end-1c'));win.destroy()
        ttk.Button(win,text='Apply candidates',command=apply).pack()
    def visual(self):
        from core.visual import page_view, selected_text
        p=filedialog.askopenfilename(filetypes=[('PDF','*.pdf'),("All files","*.*")])
        if not p:return
        pw=simpledialog.askstring('PDF password','Password if needed',show='*')
        q=filedialog.askopenfilename(title='Optional comparison PDF (Cancel for original only)',filetypes=[('PDF','*.pdf'),("All files","*.*")])
        win=tk.Toplevel(self);win.title('Local PDF visual review');win.geometry('1200x800')
        idx=tk.IntVar(value=1);bar=ttk.Frame(win);bar.pack(fill='x');ttk.Label(bar,text='Page').pack(side='left');ttk.Entry(bar,textvariable=idx,width=5).pack(side='left')
        panes=ttk.Frame(win);panes.pack(fill='both',expand=True);canvases=[]
        for path in [p,q] if q else [p]:
            frame=ttk.Frame(panes);frame.pack(side='left',fill='both',expand=True)
            c=tk.Canvas(frame,bg='gray');c.pack(side='left',fill='both',expand=True);scroll=ttk.Scrollbar(frame,command=c.yview);scroll.pack(side='right',fill='y');c.configure(yscrollcommand=scroll.set);canvases.append(c)
        def show():
            try:
                for c,path,password in zip(canvases,[p,q],[pw,None]):
                    data,n=page_view(path,idx.get()-1,password);c.image=tk.PhotoImage(data=data,format='PPM');c.delete('all');c.create_image(0,0,anchor='nw',image=c.image);c.configure(scrollregion=c.bbox('all'))
            except Exception:messagebox.showerror('Preview','Page cannot be rendered',parent=win)
        start=[];c=canvases[0]
        def down(e):start[:]=[c.canvasx(e.x),c.canvasy(e.y)]
        def up(e):
            if not start:return
            try:
                box=start+[c.canvasx(e.x),c.canvasy(e.y)];v=selected_text(p,idx.get()-1,box,pw)
                if messagebox.askyesno('Private candidate','Add selected text to batch mapping?',parent=win):self.manual.insert('end',v+'\n')
            except Exception:messagebox.showerror('Selection','No selectable text or unsupported selection',parent=win)
        c.bind('<ButtonPress-1>',down);c.bind('<ButtonRelease-1>',up)
        ttk.Button(bar,text='Show page',command=show).pack(side='left');ttk.Label(bar,text='Drag on original to add text candidate; not image redaction').pack(side='left');show()
    def compare(self):
        if not self.result or not self.files:return
        win=tk.Toplevel(self);win.title('Private side-by-side text preview');win.geometry('1100x650')
        ttk.Label(win,text='Local only. Preview is not a substitute for full native document inspection.').pack()
        choice=ttk.Combobox(win,state='readonly',values=[str(i+1) for i in range(len(self.files))]);choice.pack();choice.current(0)
        panes=ttk.Panedwindow(win,orient='horizontal');panes.pack(fill='both',expand=True)
        a=tk.Text(panes,wrap='word');b=tk.Text(panes,wrap='word');panes.add(a);panes.add(b)
        def show():
            i=int(choice.get())-1;p=Path(self.files[i]);q=self.result/f'output_{i+1:03d}{p.suffix.lower()}'
            pw=simpledialog.askstring('PDF password','Password if needed',show='*',parent=win) if p.suffix.lower()=='.pdf' else None
            try:
                for widget,path,password in [(a,p,pw),(b,q,None)]:
                    widget.config(state='normal');widget.delete('1.0','end');widget.insert('1.0',preview(path,password));widget.config(state='disabled')
            except Exception:messagebox.showerror('Preview','Unable to preview; inspect native file',parent=win)
        ttk.Button(win,text='Compare selected input',command=show).pack();show()
    def amount(self):
        value=simpledialog.askstring('Private amount restoration','Exact transformed amount (factor 2 batches only)')
        if value is None:return
        try:messagebox.showinfo('Local result',restore_amount(value,Finance()))
        except Exception:messagebox.showerror('Restoration','Amount cannot be restored exactly')
    def save(self):
        if not self.mapping.values:return
        from core.naming import next_number
        if not self.vault_dir:
            folder=filedialog.askdirectory(title='Choose separate PRIVATE vault folder')
            if not folder:return
            self.vault_dir=Path(folder)
        if self.result and self.vault_dir.resolve().is_relative_to(self.result.parent.resolve()):
            self.vault_dir=None;messagebox.showerror('Private vault','Choose a separate private directory outside the output root');return
        p=filedialog.asksaveasfilename(initialdir=self.vault_dir,initialfile=f'Case_{next_number(self.vault_dir,"Case",".vault"):03d}.vault',defaultextension='.vault',filetypes=[('Private vault','*.vault'),('All files','*.*')])
        if not p:return
        if self.result and Path(p).resolve().is_relative_to(self.result.parent.resolve()):
            messagebox.showerror('Private vault','Choose a separate private directory outside the output root');return
        pw=simpledialog.askstring('Private vault','Password (blank cancels; memory-only mapping remains)',show='*')
        if not pw:return
        if pw!=simpledialog.askstring('Private vault','Confirm password',show='*'):return
        try:save_vault(p,self.mapping,pw);self.vault_dir=Path(p).parent;messagebox.showinfo('Vault','Encrypted vault saved locally')
        except Exception:messagebox.showerror('Vault','Could not save vault; existing files are not overwritten')
    def restore(self):
        from core.restore_files import restore_batch
        choice=tk.Toplevel(self);choice.title('Choose mapping source');choice.transient(self);choice.grab_set()
        selected=tk.StringVar(value='')
        def select(value):selected.set(value);choice.destroy()
        ttk.Button(choice,text='Current case mapping',command=lambda:select('session'),state='normal' if self.mapping.values else 'disabled').pack(fill='x',padx=20,pady=8)
        ttk.Button(choice,text='Open saved private vault',command=lambda:select('vault')).pack(fill='x',padx=20,pady=8)
        ttk.Button(choice,text='Cancel',command=choice.destroy).pack(fill='x',padx=20,pady=8)
        self.wait_window(choice)
        if not selected.get():return
        use_session=selected.get()=='session'
        if use_session:
            values=dict(self.mapping.values)
            if not values:messagebox.showerror('Mapping','No active mapping');return
        else:
            p=filedialog.askopenfilename(initialdir=self.vault_dir or Path.home(),filetypes=[('Private vault','*.vault'),("All files","*.*")])
            if not p:return
            pw=simpledialog.askstring('Private vault','Password',show='*')
            if not pw:return
            try:values=load_vault(p,pw);self.vault_dir=Path(p).parent
            except ValueError:messagebox.showerror('Vault','Authentication failed');return
        win=tk.Toplevel(self);win.title('Private restoration — local only');win.geometry('850x600')
        ttk.Label(win,text='Confirm the mapping belongs to this case. Restored files are confidential.').pack()
        ttk.Label(win,text='Paste AI-generated response here').pack(anchor='w')
        a=tk.Text(win,height=8);a.pack(fill='both',expand=True)
        ttk.Label(win,text='Restored confidential response').pack(anchor='w')
        b=tk.Text(win,height=8);b.pack(fill='both',expand=True)
        from core.vault import unmatched_aliases
        def clear_result(event=None):
            b.delete('1.0','end');a.edit_modified(False)
        a.bind('<<Modified>>',lambda e:clear_result() if a.edit_modified() else None)
        def restore_pasted():
            b.delete('1.0','end');text=a.get('1.0','end-1c')
            unknown=unmatched_aliases(text,values)
            if unknown:
                messagebox.showwarning('Mapping mismatch',f'{len(unknown)} unknown identifier(s). Check case or altered AI text. Restoration blocked.',parent=win);return
            b.insert('1.0',restore_text(text,values))
        ttk.Button(win,text='Restore pasted reply',command=restore_pasted).pack()

        def files(folder=False):
            if folder:
                p=filedialog.askdirectory(title='Select AI response folder (top level only)')
                if not p:return
                paths=sorted(x for x in Path(p).iterdir() if x.is_file())
            else:paths=filedialog.askopenfilenames(title='Select AI response files',filetypes=[('All files','*.*')])
            if not paths:return
            root=filedialog.askdirectory(title='Select PRIVATE restored output folder')
            if not root:return
            if not messagebox.askyesno('Private restoration','Confirm correct case mapping and private output location?'):return
            try:
                result,report=restore_batch(paths,root,values)
                messagebox.showinfo('Review required',str(result)+'\n'+str(report))
            except Exception:messagebox.showerror('Restoration','Restoration blocked')
        ttk.Button(win,text='Select AI response file(s)',command=files).pack()
        ttk.Button(win,text='Select AI response folder',command=lambda:files(True)).pack()
        ttk.Button(win,text='Copy restored text (confidential)',command=lambda:(win.clipboard_clear(),win.clipboard_append(b.get('1.0','end-1c')))).pack()
    def review(self):
        if not self.result:return
        win=tk.Toplevel(self);win.title('Local review — synthetic only');win.geometry('900x600')
        ttk.Label(win,text='Inspect every output in its native viewer before confirming.').pack()
        ttk.Label(win,text=str(self.result)).pack()
        text=tk.Text(win);text.pack(fill='both',expand=True);text.insert('1.0',(self.result/'review.json').read_text());text.config(state='disabled')
        checked=tk.BooleanVar();ttk.Checkbutton(win,text='I inspected every output and accept the remaining limitations',variable=checked).pack()
        def confirm():
            try:approve(self.result,self.expected,checked.get());messagebox.showinfo('Review','Local review recorded; no external release authorised');win.destroy()
            except Exception:messagebox.showerror('Review','Review incomplete, already recorded, or output changed')
        ttk.Button(win,text='Record local review',command=confirm).pack()
    def check_approval(self):
        folder=filedialog.askdirectory(title="Select local review folder")
        if folder: messagebox.showinfo("Local approval", "Output hashes match local record; not permission to disclose" if verify_approval(folder) else "No valid matching local approval record")
    def choose(self):
        paths=filedialog.askopenfilenames(filetypes=[("Supported files","*.pdf *.xlsx *.csv *.txt *.json *.docx *.pptx"),("All files","*.*")]);
        if not paths:return
        self.result=None;self.expected=None;self.files=list(paths);self.list.delete(0,'end')
        for i,p in enumerate(self.files,1):self.list.insert('end',f'Input {i}: {Path(p).name}')
        self.status.config(text=f"{len(self.files)} file(s) selected")
    def run(self):
        if not self.files:return
        out=filedialog.askdirectory();
        if not out:return
        try:
            self.result=None; self.expected=None
            for s in self.manual.get('1.0','end').splitlines():self.mapping.add(s)
            passwords={}
            for i,p in enumerate(self.files,1):
                if Path(p).suffix.lower()==".pdf":
                    pw=simpledialog.askstring("PDF password",f"Input {i}: password (blank if none)",show="*",parent=self)
                    if pw is None:return
                    passwords[Path(p)]=pw or None
            groups=[]
            if self.recon.get().strip():
                groups=[[(int(i),k) for i,k in (pair.strip().split(":",1) for pair in self.recon.get().split(","))]]
            result=run_batch(self.files,out,self.mapping,Finance() if self.mode.get() else None,self.fields.get().split(','), passwords=passwords,reconciliation_groups=groups);self.result=result; self.expected=manifest(result); self.status.config(text='Review required: '+result.name)
        except Blocked as e:messagebox.showerror('Blocked',str(e))
        except Exception:messagebox.showerror('Blocked','Processing failed; no release authorised')
if __name__=='__main__':App().mainloop()
