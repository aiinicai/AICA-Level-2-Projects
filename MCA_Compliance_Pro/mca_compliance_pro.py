"""
MCA Compliance Pro
Offline-first desktop MVP for CA firms.
Python 3.10+ | Tkinter | SQLite | Optional local Ollama AI
"""
from __future__ import annotations
import os, sys, sqlite3, shutil, csv, subprocess, json, urllib.request, urllib.error
from datetime import date, datetime, timedelta
from pathlib import Path
import tkinter as tk
from tkinter import ttk, messagebox, filedialog

APP_NAME = "MCA Compliance Pro"
APP_DIR = Path(os.environ.get("LOCALAPPDATA", Path.home())) / "MCACompliancePro"
DB_PATH = APP_DIR / "mca_compliance.db"
DOC_DIR = APP_DIR / "documents"
BACKUP_DIR = APP_DIR / "backups"
for folder in (APP_DIR, DOC_DIR, BACKUP_DIR):
    folder.mkdir(parents=True, exist_ok=True)

STATUSES = ("Pending", "In Progress", "Filed", "Not Applicable")
STARTER_TYPES = [
    "AOC-4", "MGT-7", "MGT-7A", "ADT-1", "DIR-3 KYC", "DPT-3",
    "MSME-1", "PAS-6", "INC-20A", "CHG-1", "CHG-4", "Board Meeting",
    "Annual General Meeting", "Statutory Registers", "Other"
]

def db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    return conn

def init_db():
    with db() as con:
        con.executescript("""
        CREATE TABLE IF NOT EXISTS companies(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL, cin TEXT UNIQUE, pan TEXT, category TEXT,
            financial_year TEXT, registered_office TEXT, contact_person TEXT,
            email TEXT, phone TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS compliances(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            compliance_type TEXT NOT NULL, description TEXT, period TEXT,
            due_date TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'Pending',
            filing_date TEXT, srn TEXT, remarks TEXT, created_at TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS documents(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            company_id INTEGER NOT NULL REFERENCES companies(id) ON DELETE CASCADE,
            compliance_id INTEGER REFERENCES compliances(id) ON DELETE SET NULL,
            title TEXT NOT NULL, file_path TEXT NOT NULL, added_at TEXT NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_compliance_due ON compliances(due_date);
        CREATE INDEX IF NOT EXISTS idx_compliance_company ON compliances(company_id);
        """)
    # Migrate old DBs safely if additional fields are introduced later.
    return True

def today_iso():
    return date.today().isoformat()

def safe_date(value):
    try:
        return date.fromisoformat(value)
    except Exception:
        return None

class ComplianceApp(tk.Tk):
    def __init__(self):
        super().__init__()
        init_db()
        self.title(f"{APP_NAME} | Corporate Compliance for CA Firms")
        self.geometry("1220x760")
        self.minsize(1000, 650)
        self.configure(bg="#eef2f7")
        self.style = ttk.Style(self)
        try: self.style.theme_use("clam")
        except tk.TclError: pass
        self.style.configure("Treeview", rowheight=27, font=("Segoe UI", 9))
        self.style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        self.style.configure("TButton", padding=6)
        self.style.configure("Title.TLabel", font=("Segoe UI", 19, "bold"), foreground="#17365d")
        self.style.configure("Sub.TLabel", font=("Segoe UI", 9), foreground="#526477")
        self.build_header()
        self.tabs = ttk.Notebook(self)
        self.tabs.pack(fill="both", expand=True, padx=14, pady=(0, 12))
        self.build_dashboard()
        self.build_companies()
        self.build_compliances()
        self.build_documents()
        self.build_ai()
        self.refresh_all()

    def build_header(self):
        header = tk.Frame(self, bg="#17365d", height=76)
        header.pack(fill="x")
        header.pack_propagate(False)
        tk.Label(header, text="MCA Compliance Pro", bg="#17365d", fg="white",
                 font=("Segoe UI", 21, "bold")).pack(side="left", padx=22, pady=12)
        tk.Label(header, text="AI-POWERED CORPORATE COMPLIANCE MANAGEMENT",
                 bg="#17365d", fg="#c9d9ec", font=("Segoe UI", 9, "bold")).pack(side="left", pady=23)
        tk.Label(header, text="OFFLINE-FIRST  |  CA FIRM EDITION", bg="#17365d",
                 fg="#f5c76b", font=("Segoe UI", 9, "bold")).pack(side="right", padx=22)

    def page(self, title, subtitle):
        frame = ttk.Frame(self.tabs, padding=14)
        self.tabs.add(frame, text=title)
        ttk.Label(frame, text=title, style="Title.TLabel").pack(anchor="w")
        ttk.Label(frame, text=subtitle, style="Sub.TLabel").pack(anchor="w", pady=(2, 12))
        return frame

    def build_dashboard(self):
        self.dash = self.page("Dashboard", "Live overview of client entities and statutory obligations.")
        self.kpi_frame = ttk.Frame(self.dash)
        self.kpi_frame.pack(fill="x", pady=(0, 14))
        self.kpis = {}
        for key, label in [("companies","Companies"),("total","Total obligations"),
                           ("pending","Pending / In progress"),("overdue","Overdue"),("filed","Filed")]:
            card = tk.Frame(self.kpi_frame, bg="white", highlightbackground="#d8e1ec", highlightthickness=1)
            card.pack(side="left", fill="x", expand=True, padx=4)
            tk.Label(card, text=label, bg="white", fg="#607086", font=("Segoe UI", 9)).pack(anchor="w", padx=12, pady=(10,0))
            val = tk.Label(card, text="0", bg="white", fg="#17365d", font=("Segoe UI", 22, "bold"))
            val.pack(anchor="w", padx=12, pady=(0,10))
            self.kpis[key] = val
        ttk.Label(self.dash, text="Upcoming deadlines (next 30 days)", font=("Segoe UI", 11, "bold")).pack(anchor="w", pady=(4,6))
        self.upcoming = self.make_tree(self.dash, ("company","type","period","due","status"), ("Company","Compliance","Period","Due date","Status"), height=12)
        ttk.Button(self.dash, text="Refresh dashboard", command=self.refresh_all).pack(anchor="e", pady=8)

    def make_tree(self, parent, columns, headings, height=12):
        wrap = ttk.Frame(parent)
        wrap.pack(fill="both", expand=True)
        tree = ttk.Treeview(wrap, columns=columns, show="headings", height=height)
        for col, heading in zip(columns, headings):
            tree.heading(col, text=heading)
            tree.column(col, width=160, anchor="w")
        vs = ttk.Scrollbar(wrap, orient="vertical", command=tree.yview)
        hs = ttk.Scrollbar(wrap, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=vs.set, xscrollcommand=hs.set)
        tree.grid(row=0, column=0, sticky="nsew")
        vs.grid(row=0, column=1, sticky="ns")
        hs.grid(row=1, column=0, sticky="ew")
        wrap.rowconfigure(0, weight=1); wrap.columnconfigure(0, weight=1)
        tree.tag_configure("overdue", foreground="#b42318")
        tree.tag_configure("filed", foreground="#16803c")
        return tree

    def build_companies(self):
        p = self.page("Company Master", "Create and maintain client entity records. CIN is unique when provided.")
        form = ttk.LabelFrame(p, text="Company details", padding=10); form.pack(fill="x", pady=(0,10))
        self.company_vars = {k: tk.StringVar() for k in ["name","cin","pan","category","fy","office","contact","email","phone"]}
        fields = [("Company name","name"),("CIN","cin"),("PAN","pan"),("Company type","category"),
                  ("Financial year","fy"),("Registered office","office"),("Contact person","contact"),
                  ("Email","email"),("Phone","phone")]
        for i,(label,key) in enumerate(fields):
            r,c = divmod(i,3)
            cell = ttk.Frame(form); cell.grid(row=r, column=c, sticky="ew", padx=6, pady=4)
            ttk.Label(cell,text=label).pack(anchor="w")
            ttk.Entry(cell,textvariable=self.company_vars[key],width=34).pack(fill="x")
            form.columnconfigure(c, weight=1)
        actions = ttk.Frame(form); actions.grid(row=3,column=0,columnspan=3,sticky="e",pady=(8,0))
        ttk.Button(actions,text="Save company",command=self.save_company).pack(side="left",padx=4)
        ttk.Button(actions,text="Clear form",command=self.clear_company).pack(side="left",padx=4)
        ttk.Button(actions,text="Delete selected",command=self.delete_company).pack(side="left",padx=4)
        ttk.Label(p,text="Registered companies (select a row to edit)").pack(anchor="w",pady=(2,5))
        self.company_tree = self.make_tree(p,("id","name","cin","pan","category","fy","email"),
            ("ID","Company name","CIN","PAN","Type","Financial year","Email"),height=12)
        self.company_tree.bind("<<TreeviewSelect>>",self.select_company)

    def clear_company(self):
        for v in self.company_vars.values(): v.set("")
        self.selected_company_id = None

    def select_company(self, _=None):
        sel=self.company_tree.selection()
        if not sel: return
        vals=self.company_tree.item(sel[0],"values")
        self.selected_company_id=int(vals[0])
        with db() as con: row=con.execute("SELECT * FROM companies WHERE id=?",(self.selected_company_id,)).fetchone()
        if row:
            mapping={"name":"name","cin":"cin","pan":"pan","category":"category","fy":"financial_year",
                     "office":"registered_office","contact":"contact_person","email":"email","phone":"phone"}
            for k,col in mapping.items(): self.company_vars[k].set(row[col] or "")

    def save_company(self):
        v={k:x.get().strip() for k,x in self.company_vars.items()}
        if not v["name"]:
            messagebox.showwarning("Required","Company name is mandatory."); return
        try:
            with db() as con:
                if getattr(self,"selected_company_id",None):
                    con.execute("""UPDATE companies SET name=?,cin=?,pan=?,category=?,financial_year=?,
                    registered_office=?,contact_person=?,email=?,phone=? WHERE id=?""",
                    (v["name"],v["cin"] or None,v["pan"],v["category"],v["fy"],v["office"],v["contact"],
                     v["email"],v["phone"],self.selected_company_id))
                else:
                    con.execute("""INSERT INTO companies(name,cin,pan,category,financial_year,registered_office,
                    contact_person,email,phone,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    (v["name"],v["cin"] or None,v["pan"],v["category"],v["fy"],v["office"],v["contact"],
                     v["email"],v["phone"],datetime.now().isoformat(timespec="seconds")))
            self.clear_company(); self.refresh_all()
            messagebox.showinfo("Saved","Company record saved successfully.")
        except sqlite3.IntegrityError:
            messagebox.showerror("Duplicate CIN","This CIN already exists. Check the company master.")

    def delete_company(self):
        sel=self.company_tree.selection()
        if not sel: messagebox.showwarning("Select","Select a company first."); return
        cid=int(self.company_tree.item(sel[0],"values")[0])
        if messagebox.askyesno("Confirm","Delete this company and its compliance/document records?"):
            with db() as con: con.execute("DELETE FROM companies WHERE id=?",(cid,))
            self.clear_company(); self.refresh_all()

    def build_compliances(self):
        p=self.page("Compliance Tracker","Record statutory and event-based obligations with verified due dates.")
        form=ttk.LabelFrame(p,text="Add / update compliance",padding=10); form.pack(fill="x",pady=(0,10))
        self.comp_vars={k:tk.StringVar() for k in ["company","type","period","due","status","filing","srn","description","remarks"]}
        ttk.Label(form,text="Company").grid(row=0,column=0,sticky="w",padx=5)
        self.company_combo=ttk.Combobox(form,textvariable=self.comp_vars["company"],state="readonly",width=32)
        self.company_combo.grid(row=1,column=0,padx=5,pady=3,sticky="ew")
        ttk.Label(form,text="Compliance type").grid(row=0,column=1,sticky="w",padx=5)
        self.type_combo=ttk.Combobox(form,textvariable=self.comp_vars["type"],values=STARTER_TYPES,width=24)
        self.type_combo.grid(row=1,column=1,padx=5,pady=3,sticky="ew")
        for col,(label,key) in enumerate([("Period / FY","period"),("Due date (YYYY-MM-DD)","due"),
                                           ("Status","status"),("Filing date (optional)","filing"),
                                           ("SRN / acknowledgement","srn")],start=2):
            ttk.Label(form,text=label).grid(row=0,column=col,sticky="w",padx=5)
            widget=ttk.Combobox(form,textvariable=self.comp_vars[key],values=STATUSES,state="readonly",width=18) if key=="status" else ttk.Entry(form,textvariable=self.comp_vars[key],width=20)
            widget.grid(row=1,column=col,padx=5,pady=3,sticky="ew")
        ttk.Label(form,text="Description").grid(row=2,column=0,sticky="w",padx=5,pady=(8,0))
        ttk.Entry(form,textvariable=self.comp_vars["description"],width=40).grid(row=3,column=0,columnspan=2,padx=5,sticky="ew")
        ttk.Label(form,text="Remarks").grid(row=2,column=2,sticky="w",padx=5,pady=(8,0))
        ttk.Entry(form,textvariable=self.comp_vars["remarks"],width=50).grid(row=3,column=2,columnspan=3,padx=5,sticky="ew")
        ttk.Button(form,text="Save obligation",command=self.save_compliance).grid(row=3,column=5,padx=6)
        ttk.Button(form,text="Clear",command=self.clear_compliance).grid(row=3,column=6,padx=4)
        ttk.Button(form,text="Mark filed",command=lambda:self.set_status("Filed")).grid(row=3,column=7,padx=4)
        ttk.Button(form,text="Delete selected",command=self.delete_compliance).grid(row=3,column=8,padx=4)
        ttk.Label(p,text="Obligations (red = overdue, green = filed)").pack(anchor="w",pady=(3,5))
        self.comp_tree=self.make_tree(p,("id","company","type","period","due","status","filing","srn"),
            ("ID","Company","Compliance","Period","Due date","Status","Filing date","SRN"),height=13)
        self.comp_tree.bind("<<TreeviewSelect>>",self.select_compliance)

    def clear_compliance(self):
        for v in self.comp_vars.values(): v.set("")
        self.comp_vars["status"].set("Pending")
        self.selected_compliance_id=None

    def selected_company_id_from_combo(self):
        value=self.comp_vars["company"].get()
        if not value: return None
        try: return int(value.split(" | ",1)[0])
        except Exception: return None

    def save_compliance(self):
        cid=self.selected_company_id_from_combo()
        v={k:x.get().strip() for k,x in self.comp_vars.items()}
        if not cid: messagebox.showwarning("Required","Please select a company."); return
        if not v["type"] or not safe_date(v["due"]):
            messagebox.showwarning("Invalid details","Compliance type and valid due date (YYYY-MM-DD) are required."); return
        if v["status"] not in STATUSES: v["status"]="Pending"
        try:
            with db() as con:
                args=(cid,v["type"],v["description"],v["period"],v["due"],v["status"],
                      v["filing"] or None,v["srn"],v["remarks"])
                if getattr(self,"selected_compliance_id",None):
                    con.execute("""UPDATE compliances SET company_id=?,compliance_type=?,description=?,period=?,
                    due_date=?,status=?,filing_date=?,srn=?,remarks=? WHERE id=?""",args+(self.selected_compliance_id,))
                else:
                    con.execute("""INSERT INTO compliances(company_id,compliance_type,description,period,due_date,
                    status,filing_date,srn,remarks,created_at) VALUES(?,?,?,?,?,?,?,?,?,?)""",
                    args+(datetime.now().isoformat(timespec="seconds"),))
            self.clear_compliance(); self.refresh_all()
            messagebox.showinfo("Saved","Compliance obligation saved.")
        except Exception as e: messagebox.showerror("Database error",str(e))

    def select_compliance(self,_=None):
        sel=self.comp_tree.selection()
        if not sel:return
        vals=self.comp_tree.item(sel[0],"values"); self.selected_compliance_id=int(vals[0])
        with db() as con: row=con.execute("""SELECT c.*,co.name FROM compliances c JOIN companies co ON co.id=c.company_id WHERE c.id=?""",(self.selected_compliance_id,)).fetchone()
        if row:
            self.comp_vars["company"].set(f'{row["company_id"]} | {row["name"]}')
            mapping={"type":"compliance_type","period":"period","due":"due_date","status":"status",
                     "filing":"filing_date","srn":"srn","description":"description","remarks":"remarks"}
            for k,col in mapping.items(): self.comp_vars[k].set(row[col] or "")

    def set_status(self,status):
        if not getattr(self,"selected_compliance_id",None):
            messagebox.showwarning("Select","Select an obligation first."); return
        filing=self.comp_vars["filing"].get().strip() or (today_iso() if status=="Filed" else None)
        with db() as con: con.execute("UPDATE compliances SET status=?,filing_date=? WHERE id=?",
                                      (status,filing,self.selected_compliance_id))
        self.refresh_all()

    def delete_compliance(self):
        if not getattr(self,"selected_compliance_id",None):
            messagebox.showwarning("Select","Select an obligation first."); return
        if messagebox.askyesno("Confirm","Delete selected compliance obligation?"):
            with db() as con: con.execute("DELETE FROM compliances WHERE id=?",(self.selected_compliance_id,))
            self.clear_compliance(); self.refresh_all()

    def build_documents(self):
        p=self.page("Document Vault","Copy supporting files into the application's local document store and link them to a company.")
        bar=ttk.Frame(p);bar.pack(fill="x",pady=(0,10))
        ttk.Button(bar,text="Attach document",command=self.attach_document).pack(side="left",padx=3)
        ttk.Button(bar,text="Open selected",command=self.open_document).pack(side="left",padx=3)
        ttk.Button(bar,text="Delete record",command=self.delete_document).pack(side="left",padx=3)
        self.doc_tree=self.make_tree(p,("id","company","compliance","title","path","added"),
            ("ID","Company","Compliance ID","Document title","Stored file","Added on"),height=20)

    def attach_document(self):
        path=filedialog.askopenfilename(title="Choose supporting document")
        if not path:return
        with db() as con: companies=con.execute("SELECT id,name FROM companies ORDER BY name").fetchall()
        if not companies: messagebox.showwarning("No company","Add a company first."); return
        picker=tk.Toplevel(self);picker.title("Link document");picker.geometry("430x210");picker.transient(self);picker.grab_set()
        ttk.Label(picker,text="Select company").pack(anchor="w",padx=14,pady=(14,3))
        choices=[f'{r["id"]} | {r["name"]}' for r in companies]
        cv=tk.StringVar(value=choices[0]); ttk.Combobox(picker,textvariable=cv,values=choices,state="readonly",width=48).pack(padx=14,fill="x")
        ttk.Label(picker,text="Document title").pack(anchor="w",padx=14,pady=(10,3))
        tv=tk.StringVar(value=Path(path).name); ttk.Entry(picker,textvariable=tv,width=50).pack(padx=14,fill="x")
        def save():
            try:
                cid=int(cv.get().split(" | ",1)[0]); dest=DOC_DIR/f"{datetime.now():%Y%m%d_%H%M%S}_{Path(path).name}"
                shutil.copy2(path,dest)
                with db() as con: con.execute("INSERT INTO documents(company_id,title,file_path,added_at) VALUES(?,?,?,?)",
                    (cid,tv.get().strip() or Path(path).name,str(dest),datetime.now().isoformat(timespec="seconds")))
                picker.destroy();self.refresh_all();messagebox.showinfo("Attached","Document copied to local vault.")
            except Exception as e: messagebox.showerror("Error",str(e))
        ttk.Button(picker,text="Save document",command=save).pack(pady=14)

    def open_document(self):
        sel=self.doc_tree.selection()
        if not sel: messagebox.showwarning("Select","Select a document.");return
        path=self.doc_tree.item(sel[0],"values")[4]
        if os.path.exists(path):
            try: os.startfile(path)
            except Exception: subprocess.Popen(["xdg-open",path])
        else: messagebox.showerror("Missing file","Stored document could not be found.")

    def delete_document(self):
        sel=self.doc_tree.selection()
        if not sel: messagebox.showwarning("Select","Select a document.");return
        did=int(self.doc_tree.item(sel[0],"values")[0])
        if messagebox.askyesno("Confirm","Delete document record and stored copy?"):
            with db() as con: row=con.execute("SELECT file_path FROM documents WHERE id=?",(did,)).fetchone();con.execute("DELETE FROM documents WHERE id=?",(did,))
            if row and os.path.exists(row["file_path"]):
                try: os.remove(row["file_path"])
                except OSError: pass
            self.refresh_all()

    def build_ai(self):
        p=self.page("Offline AI Assistant","Optional local AI through Ollama. No prompt or document is sent to a cloud service.")
        ttk.Label(p,text="Ask about a compliance concept, filing process or checklist. Verify legal answers against current MCA law and notifications.",
                  wraplength=1000).pack(anchor="w",pady=(0,8))
        settings=ttk.Frame(p);settings.pack(fill="x",pady=5)
        self.ai_model=tk.StringVar(value="llama3.2:3b")
        ttk.Label(settings,text="Local model name:").pack(side="left")
        ttk.Entry(settings,textvariable=self.ai_model,width=25).pack(side="left",padx=8)
        ttk.Label(settings,text="Ollama endpoint: http://localhost:11434").pack(side="left",padx=10)
        self.ai_question=tk.Text(p,height=5,wrap="word",font=("Segoe UI",10));self.ai_question.pack(fill="x",pady=5)
        ttk.Button(p,text="Ask local AI",command=self.ask_ai).pack(anchor="w",pady=5)
        self.ai_answer=tk.Text(p,height=18,wrap="word",font=("Segoe UI",10),state="disabled")
        self.ai_answer.pack(fill="both",expand=True,pady=5)
        ttk.Label(p,text="If Ollama is not installed/running, the assistant will show setup guidance.").pack(anchor="w")

    def ask_ai(self):
        question=self.ai_question.get("1.0","end").strip()
        if not question: messagebox.showwarning("Question required","Enter a question.");return
        prompt=("You are an educational assistant for Indian corporate law and MCA compliance. "
                "Give a cautious, structured explanation. State that forms, due dates and applicability "
                "must be verified against the latest Companies Act, rules, MCA notifications and facts. "
                "Do not invent statutory deadlines. User question: "+question)
        self.ai_answer.configure(state="normal");self.ai_answer.delete("1.0","end");self.ai_answer.insert("end","Connecting to local Ollama model...\n");self.ai_answer.configure(state="disabled")
        self.update_idletasks()
        try:
            payload=json.dumps({"model":self.ai_model.get().strip() or "llama3.2:3b","prompt":prompt,"stream":False}).encode()
            req=urllib.request.Request("http://localhost:11434/api/generate",data=payload,headers={"Content-Type":"application/json"})
            with urllib.request.urlopen(req,timeout=180) as response: result=json.loads(response.read().decode())
            answer=result.get("response","No response returned.")
        except Exception as e:
            answer=("Local AI is not available. To enable it:\n"
                    "1. Install Ollama for Windows from https://ollama.com/download\n"
                    "2. Open Command Prompt and run: ollama pull llama3.2:3b\n"
                    "3. Ensure Ollama is running, then retry.\n\n"
                    f"Technical detail: {e}")
        self.ai_answer.configure(state="normal");self.ai_answer.delete("1.0","end");self.ai_answer.insert("end",answer);self.ai_answer.configure(state="disabled")

    def refresh_all(self):
        self.refresh_companies();self.refresh_compliances();self.refresh_documents();self.refresh_dashboard()

    def refresh_companies(self):
        if not hasattr(self,"company_tree"):return
        for x in self.company_tree.get_children():self.company_tree.delete(x)
        with db() as con: rows=con.execute("SELECT * FROM companies ORDER BY name").fetchall()
        for r in rows:self.company_tree.insert("", "end", values=(r["id"],r["name"],r["cin"] or "",r["pan"] or "",r["category"] or "",r["financial_year"] or "",r["email"] or ""))
        if hasattr(self,"company_combo"):
            self.company_combo["values"]=[f'{r["id"]} | {r["name"]}' for r in rows]

    def refresh_compliances(self):
        if not hasattr(self,"comp_tree"):return
        for x in self.comp_tree.get_children():self.comp_tree.delete(x)
        with db() as con:
            rows=con.execute("""SELECT c.*,co.name FROM compliances c JOIN companies co ON co.id=c.company_id
            ORDER BY c.due_date""").fetchall()
        for r in rows:
            tag="filed" if r["status"]=="Filed" else ("overdue" if r["due_date"]<today_iso() and r["status"]!="Filed" else "")
            self.comp_tree.insert("","end",values=(r["id"],r["name"],r["compliance_type"],r["period"] or "",r["due_date"],r["status"],r["filing_date"] or "",r["srn"] or ""),tags=(tag,))

    def refresh_documents(self):
        if not hasattr(self,"doc_tree"):return
        for x in self.doc_tree.get_children():self.doc_tree.delete(x)
        with db() as con:
            rows=con.execute("""SELECT d.*,c.name FROM documents d JOIN companies c ON c.id=d.company_id ORDER BY d.added_at DESC""").fetchall()
        for r in rows:self.doc_tree.insert("","end",values=(r["id"],r["name"],r["compliance_id"] or "",r["title"],r["file_path"],r["added_at"]))

    def refresh_dashboard(self):
        if not hasattr(self,"kpis"):return
        with db() as con:
            companies=con.execute("SELECT COUNT(*) n FROM companies").fetchone()["n"]
            total=con.execute("SELECT COUNT(*) n FROM compliances").fetchone()["n"]
            pending=con.execute("SELECT COUNT(*) n FROM compliances WHERE status IN ('Pending','In Progress')").fetchone()["n"]
            filed=con.execute("SELECT COUNT(*) n FROM compliances WHERE status='Filed'").fetchone()["n"]
            overdue=con.execute("SELECT COUNT(*) n FROM compliances WHERE due_date<? AND status!='Filed'",(today_iso(),)).fetchone()["n"]
            rows=con.execute("""SELECT c.*,co.name FROM compliances c JOIN companies co ON co.id=c.company_id
            WHERE c.due_date BETWEEN ? AND ? AND c.status!='Filed' ORDER BY c.due_date""",
            (today_iso(),(date.today()+timedelta(days=30)).isoformat())).fetchall()
        for key,val in [("companies",companies),("total",total),("pending",pending),("overdue",overdue),("filed",filed)]:
            self.kpis[key].configure(text=str(val))
        for x in self.upcoming.get_children():self.upcoming.delete(x)
        for r in rows:self.upcoming.insert("","end",values=(r["name"],r["compliance_type"],r["period"] or "",r["due_date"],r["status"]))

    def export_csv(self):
        path=filedialog.asksaveasfilename(defaultextension=".csv",filetypes=[("CSV","*.csv")],initialfile="MCA_Compliance_Report.csv")
        if not path:return
        with db() as con:
            rows=con.execute("""SELECT co.name AS company,co.cin,c.compliance_type,c.description,c.period,
            c.due_date,c.status,c.filing_date,c.srn,c.remarks FROM compliances c
            JOIN companies co ON co.id=c.company_id ORDER BY co.name,c.due_date""").fetchall()
        with open(path,"w",newline="",encoding="utf-8-sig") as f:
            writer=csv.writer(f);writer.writerow(rows[0].keys() if rows else
                ["company","cin","compliance_type","description","period","due_date","status","filing_date","srn","remarks"])
            for r in rows:writer.writerow(list(r))
        messagebox.showinfo("Export complete",f"Report exported to:\n{path}")

    def backup_db(self):
        target=BACKUP_DIR/f"mca_backup_{datetime.now():%Y%m%d_%H%M%S}.db"
        shutil.copy2(DB_PATH,target)
        messagebox.showinfo("Backup complete",f"Database backup created:\n{target}")

if __name__=="__main__":
    app=ComplianceApp()
    menubar=tk.Menu(app)
    filemenu=tk.Menu(menubar,tearoff=0)
    filemenu.add_command(label="Export compliance CSV",command=app.export_csv)
    filemenu.add_command(label="Backup database",command=app.backup_db)
    filemenu.add_separator();filemenu.add_command(label="Exit",command=app.destroy)
    menubar.add_cascade(label="File",menu=filemenu);app.config(menu=menubar)
    app.mainloop()
