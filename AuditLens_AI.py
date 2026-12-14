"""AuditLens AI — Stage 1: local, deterministic ledger scrutiny."""
import tkinter as tk
from tkinter import ttk, filedialog, messagebox
import pandas as pd
from collections import Counter
import math

COLS=['Date','Voucher Number','Ledger Name','Party Name','Narration','Amount','Payment Mode']
RULES=['Potential duplicate','High value','Round figure','Cash threshold','Missing narration','Sunday','Year-end']
def analyse(df, high=100000, cash=10000):
    if not all(c in df.columns for c in COLS):
        raise ValueError('Required columns: '+', '.join(COLS))
    d=df[COLS].copy().reset_index(drop=True)
    d['Date']=pd.to_datetime(d['Date'],errors='coerce')
    d['Amount']=pd.to_numeric(d['Amount'],errors='coerce')
    if d.empty or d['Date'].isna().any() or d['Amount'].isna().any() or not d['Amount'].map(math.isfinite).all() or (d['Amount']<=0).any():
        raise ValueError('Use nonempty data with valid dates and positive payment amounts.')
    for c in COLS[1:5]+['Payment Mode']:
        d[c]=d[c].fillna('').astype(str).str.strip()
    if (d[['Voucher Number','Ledger Name','Party Name','Payment Mode']]=='').any().any():
        raise ValueError('Voucher, ledger, party and payment mode are required.')
    keys=d[['Date','Party Name','Amount','Payment Mode']].copy()
    for c in ['Party Name','Payment Mode']: keys[c]=keys[c].str.casefold()
    dup=keys.duplicated(keep=False)
    flags=[]; risks=[]; counts=Counter()
    for i,r in d.iterrows():
        a=r['Amount']; dt=r['Date']; f=[]
        checks=[dup[i],a>=high,a>=10000 and a%10000==0,r['Payment Mode'].casefold()=='cash' and a>cash,not r['Narration'],dt.weekday()==6,dt.month==3 and dt.day>=25]
        f=[name for name,yes in zip(RULES,checks) if yes]; counts.update(f)
        flags.append('; '.join(f)); risks.append('High' if any(x in f for x in RULES[:2]+[RULES[3]]) else 'Medium' if 'Missing narration' in f else 'Low' if f else 'Not flagged')
    d['Audit flags']=flags; d['Risk']=risks; d['Review status']='Pending'; d['Auditor remarks']=''
    return d,counts

def export_report(path,d,counts,high,cash):
    flagged=d[d['Audit flags']!='']
    summary=pd.DataFrame([['Transactions',len(d)],['Flagged transactions',len(flagged)],['Flagged value (INR)',flagged.Amount.sum()],['High value threshold',high],['Cash screening threshold',cash]]+[[k,counts[k]] for k in RULES],columns=['Metric','Value'])
    with pd.ExcelWriter(path,engine='openpyxl') as w:
        for name,frame in [('Summary',summary),('Findings',flagged),('All transactions',d)]:
            safe=frame.copy()
            for c in safe.select_dtypes(include='object'):
                safe[c]=safe[c].map(lambda x: "'"+x if isinstance(x,str) and x.startswith(('=','+','-','@')) else x)
            safe.to_excel(w,sheet_name=name,index=False)
            s=w.sheets[name]; s.freeze_panes='A2'; s.auto_filter.ref=s.dimensions
            from openpyxl.styles import Font, PatternFill
            for cell in s[1]: cell.font=Font(bold=True,color='FFFFFF'); cell.fill=PatternFill('solid',fgColor='183653')
            for col in s.columns:
                s.column_dimensions[col[0].column_letter].width=min(65,max(15,max(len(str(c.value or '')) for c in col)+2))

class App:
    def __init__(self,root):
        self.root=root; self.data=None; self.result=None
        root.title('AuditLens AI | Stage 1'); root.geometry('1150x760'); root.minsize(850,600)
        root.configure(bg='#eef3f8'); style=ttk.Style(); style.theme_use('clam'); style.configure('Treeview',rowheight=28); style.configure('Treeview.Heading',background='#183653',foreground='white'); style.configure('TButton',padding=8)
        head=tk.Frame(root,bg='#142b46'); head.pack(fill='x'); tk.Label(head,text='AuditLens AI',font=('Segoe UI',26,'bold'),fg='white',bg='#142b46').pack(anchor='w',padx=22,pady=(12,0)); tk.Label(head,text='Intelligent Ledger Scrutiny | CA Vinayak V. Dhumatkar • M. No. 135292 | ICAI AICA Level 2',fg='#dbeafe',bg='#142b46',font=('Segoe UI',11)).pack(anchor='w',padx=22,pady=(0,14))
        bar=ttk.Frame(root,padding=12); bar.pack(fill='x'); ttk.Button(bar,text='1. Upload Excel',command=self.load).pack(side='left'); self.high=tk.StringVar(value='100000'); self.cash=tk.StringVar(value='10000')
        for label,var in [('High value ≥ ₹',self.high),('Cash > ₹',self.cash)]: ttk.Label(bar,text=label).pack(side='left',padx=(12,3)); ttk.Entry(bar,textvariable=var,width=10).pack(side='left')
        ttk.Button(bar,text='2. Run scrutiny',command=self.run).pack(side='left',padx=10); ttk.Button(bar,text='3. Export report',command=self.export).pack(side='left')
        self.metrics=tk.Label(root,text='No ledger loaded',bg='white',fg='#142b46',font=('Segoe UI',15,'bold'),pady=12); self.metrics.pack(fill='x',padx=14)
        self.chart=tk.Canvas(root,height=165,bg='white',highlightthickness=0); self.chart.pack(fill='x',padx=14,pady=8)
        frame=ttk.Frame(root); frame.pack(fill='both',expand=True,padx=14); columns=('Voucher','Date','Party','Amount','Risk','Flags'); self.tree=ttk.Treeview(frame,columns=columns,show='headings');
        for c,w in zip(columns,[95,100,170,100,85,420]): self.tree.heading(c,text=c); self.tree.column(c,width=w,stretch=False)
        sy=ttk.Scrollbar(frame,orient='vertical',command=self.tree.yview); sx=ttk.Scrollbar(frame,orient='horizontal',command=self.tree.xview); self.tree.configure(yscrollcommand=sy.set,xscrollcommand=sx.set); sy.pack(side='right',fill='y'); sx.pack(side='bottom',fill='x'); self.tree.pack(fill='both',expand=True)
        self.tree.tag_configure('High',background='#fee2e2'); self.tree.tag_configure('Medium',background='#fef3c7'); self.tree.tag_configure('Low',background='#e0f2fe')
        self.status=tk.StringVar(value='Stage 1 • Local rule-based checks only. Gemini and Supabase pending.'); ttk.Label(root,textvariable=self.status,padding=10).pack(fill='x')
    def load(self):
        p=filedialog.askopenfilename(filetypes=[('Excel workbook','*.xlsx')]);
        if not p:return
        try:
            self.data=pd.read_excel(p); self.result=None; self.tree.delete(*self.tree.get_children()); self.chart.delete('all'); self.metrics.config(text=f'{len(self.data)} rows loaded'); self.status.set('Ledger loaded. Run scrutiny to validate and analyse.')
        except Exception as e: messagebox.showerror('Import error',str(e))
    def run(self):
        if self.data is None: return messagebox.showwarning('Upload required','Select an Excel ledger first.')
        self.result=None
        try:
            h,c=float(self.high.get()),float(self.cash.get());
            if not all(math.isfinite(x) and x>0 for x in [h,c]): raise ValueError('Thresholds must be positive numbers.')
            d,counts=analyse(self.data,h,c); self.result=(d,counts,h,c); f=d[d['Audit flags']!='']; self.metrics.config(text=f'Transactions: {len(d)}    |    Flagged: {len(f)}    |    High: {(f.Risk=="High").sum()}    |    Flagged value: ₹{f.Amount.sum():,.2f}')
            self.tree.delete(*self.tree.get_children())
            for _,r in f.iterrows(): self.tree.insert('', 'end',values=(r['Voucher Number'],r.Date.strftime('%Y-%m-%d'),r['Party Name'],f'{r.Amount:,.2f}',r.Risk,r['Audit flags']),tags=(r.Risk,))
            self.chart.delete('all'); maximum=max(1,max(counts.values(),default=0));
            for i,k in enumerate(RULES):
                y=12+i*21; self.chart.create_text(12,y,anchor='w',text=k,fill='#183653'); self.chart.create_rectangle(160,y-7,160+counts[k]/maximum*460,y+7,fill='#258b9a',outline=''); self.chart.create_text(170+counts[k]/maximum*460,y,anchor='w',text=str(counts[k]))
            self.status.set('Scrutiny complete. Rule counts overlap; flagged value counts each row once. Verify all exceptions.')
        except Exception as e: messagebox.showerror('Scrutiny error',str(e))
    def export(self):
        if self.result is None:return messagebox.showwarning('Run scrutiny','Complete scrutiny first.')
        p=filedialog.asksaveasfilename(defaultextension='.xlsx',initialfile='Audit_Report.xlsx',filetypes=[('Excel','*.xlsx')]);
        if p:
            try: export_report(p,*self.result); messagebox.showinfo('Export complete',p)
            except Exception as e: messagebox.showerror('Export error',str(e))
if __name__=='__main__':
    root=tk.Tk(); App(root); root.mainloop()
