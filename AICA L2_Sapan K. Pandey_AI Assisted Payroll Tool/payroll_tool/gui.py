"""Payroll Tool window (tkinter). Start with Payroll.pyw / PayrollTool.exe."""
import os
import subprocess
import sys
import tkinter as tk
import traceback
from datetime import date
from decimal import Decimal
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from . import app, clients
from .pipeline import ApprovalError

SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".payroll_tool_settings.json")

NAVY, BLUE, BLUE_D, GREEN, GREEN_D = "#14233c", "#1f6feb", "#1858bd", "#1a7f37", "#14662c"
BG, CARD, TEXT, MUTED, LINE = "#f3f5f9", "#ffffff", "#1f2937", "#6b7280", "#dfe3ea"
RED, AMBER = "#b42318", "#b54708"
MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August",
          "September", "October", "November", "December"]
LABELS = {"incentive": "Incentive (not reduced for days)", "bonus": "Bonus (not reduced for days)", "employee_code": "Employee code", "employee_name": "Employee name", "days_worked": "Days worked",
          "basic": "Basic pay", "da": "Dearness allowance", "hra": "HRA", "special_allowance": "Special allowance",
          "conveyance": "Conveyance", "tds": "TDS (taken as given)", "other_deduction_1": "Other deduction 1",
          "other_deduction_2": "Other deduction 2", "other_deduction_3": "Other deduction 3"}


def inr(x):
    """Indian digit grouping, e.g. 1,25,000.00"""
    try:
        d = Decimal(str(x).replace(",", ""))
    except Exception:
        return str(x)
    neg, s = d < 0, f"{abs(d):.2f}"
    whole, frac = s.split(".")
    if len(whole) > 3:
        head, tail, groups = whole[:-3], whole[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return ("-" if neg else "") + whole + "." + frac


def _ensure_libs():
    try:
        import openpyxl, xlrd, reportlab  # noqa: F401,E401
    except ImportError:
        subprocess.check_call([sys.executable, "-m", "pip", "install", "openpyxl", "xlrd", "reportlab"],
                              stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


class MappingDialog(tk.Toplevel):
    def __init__(self, parent, rows, unmapped, fonts, title="Check how your salary sheet will be read", labels=None):
        super().__init__(parent)
        self.title("Confirm your columns")
        self.configure(bg=BG)
        self.transient(parent)
        self.ok = False
        self.resizable(False, False)
        ttk.Label(self, text=title, style="H2.TLabel").pack(
            anchor="w", padx=18, pady=(16, 2))
        ttk.Label(self, text="This is asked only when your column headings are new or have changed.",
                  style="Muted.TLabel").pack(anchor="w", padx=18)
        tv = ttk.Treeview(self, columns=("a", "b"), show="headings", height=min(len(rows), 12))
        tv.heading("a", text="Column in your file")
        tv.heading("b", text="Will be used as")
        tv.column("a", width=240)
        tv.column("b", width=240)
        for h, c in rows:
            tv.insert("", "end", values=(h, (labels or LABELS).get(c, LABELS.get(c, c.replace("_", " ").title()))))
        tv.pack(padx=18, pady=10)
        if unmapped:
            ttk.Label(self, text="Ignored columns: " + ", ".join(unmapped), style="Muted.TLabel",
                      wraplength=480).pack(anchor="w", padx=18)
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=18, pady=14)
        ttk.Button(bar, text="Yes, this is correct", style="Primary.TButton", command=self._yes).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 140}+{parent.winfo_rooty() + 90}")
        self.grab_set()
        self.wait_visibility()

    def _yes(self):
        self.ok = True
        self.destroy()



MLABELS = {"employee_code": "Employee ID", "name": "Employee name", "pan": "PAN", "doj": "Date of joining",
           "dol": "Date of leaving", "designation": "Designation", "dob": "Date of birth", "sex": "Sex", "nationality": "Nationality", "uan": "UAN", "esic_ip": "ESIC IP number", "bank_account": "Bank account",
           "ifsc": "IFSC", "account_holder": "Account holder", "regime": "Tax regime", "basic": "Basic pay",
           "da": "Dearness allowance", "hra": "HRA", "special_allowance": "Special pay", "conveyance": "Conveyance"}


class ClientDialog(tk.Toplevel):
    """Create or edit a client account."""
    def __init__(self, parent, profile, is_new):
        super().__init__(parent)
        self.title("New client" if is_new else "Edit client")
        self.configure(bg=BG)
        self.transient(parent)
        self.result = None
        self.is_new = is_new
        self.v = {k: tk.StringVar(value=profile.get(k, "")) for k in ("code", "company", "address", "output_root")}
        self.v_fmt = tk.StringVar(value="CSV" if profile.get("out_format") == "csv" else "Excel (.xlsx)")
        self.v_lc = tk.BooleanVar(value=profile.get("labour_code_pf") == "1")
        f = ttk.Frame(self, style="Card.TFrame", padding=16)
        f.pack(padx=16, pady=16)
        rows = (("Client code", "code", "short code, e.g. APFT"), ("Company name", "company", "shown on payslips"),
                ("Company address", "address", "optional"), ("Save output in", "output_root", ""))
        for i, (t, k, hint) in enumerate(rows):
            ttk.Label(f, text=t, style="Card.TLabel").grid(row=i, column=0, sticky="w", pady=6, padx=(0, 12))
            e = ttk.Entry(f, textvariable=self.v[k], width=46)
            e.grid(row=i, column=1, sticky="we")
            if k == "code" and not is_new:
                e.config(state="disabled")
            if k == "output_root":
                ttk.Button(f, text="Browse\u2026", command=self._browse).grid(row=i, column=2, padx=(8, 0))
            elif hint:
                ttk.Label(f, text=hint, style="CardMuted.TLabel").grid(row=i, column=2, sticky="w", padx=(8, 0))
        ttk.Label(f, text="Output format", style="Card.TLabel").grid(row=4, column=0, sticky="w", pady=6)
        ttk.Combobox(f, textvariable=self.v_fmt, values=["Excel (.xlsx)", "CSV"], width=16, state="readonly").grid(
            row=4, column=1, sticky="w")
        ttk.Checkbutton(f, text="Apply the 50%-of-gross PF wage rule (Labour Codes). Leave unticked to use basic pay.",
                        variable=self.v_lc, style="Card.TCheckbutton").grid(row=5, column=0, columnspan=3, sticky="w",
                                                                           pady=(8, 0))
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Button(bar, text="Save", style="Primary.TButton", command=self._save).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 100}+{parent.winfo_rooty() + 80}")
        self.grab_set()

    def _browse(self):
        p = filedialog.askdirectory(title="Choose output folder")
        if p:
            self.v["output_root"].set(os.path.normpath(p))

    def _save(self):
        code = self.v["code"].get().strip().upper()
        if not clients.CODE_RE.match(code):
            messagebox.showwarning("Client code", "Use letters, digits, - or _ only (up to 20 characters).", parent=self)
            return
        if self.is_new and code in clients.list_clients():
            messagebox.showwarning("Client code", f"Client {code} already exists.", parent=self)
            return
        if not self.v["output_root"].get().strip():
            messagebox.showwarning("Output folder", "Choose where the output should be saved.", parent=self)
            return
        self.result = {"code": code, "company": self.v["company"].get().strip(), "address": self.v["address"].get().strip(),
                       "output_root": self.v["output_root"].get().strip(),
                       "out_format": "csv" if self.v_fmt.get() == "CSV" else "xlsx",
                       "labour_code_pf": "1" if self.v_lc.get() else "0"}
        self.destroy()


class DeleteDialog(tk.Toplevel):
    """Confirm permanent deletion of a client by typing its code."""
    def __init__(self, parent, code, out_dir):
        super().__init__(parent)
        self.title("Delete client")
        self.configure(bg=BG)
        self.transient(parent)
        self.code = code
        self.result = None
        self.v_code = tk.StringVar()
        self.v_out = tk.BooleanVar(value=False)
        f = ttk.Frame(self, style="Card.TFrame", padding=16)
        f.pack(padx=16, pady=16)
        ttk.Label(f, text=f"Permanently delete client {code}?", style="H2.TLabel").pack(anchor="w")
        ttk.Label(f, text="This removes the client account and its stored employee master. It cannot be undone.",
                  style="Card.TLabel", wraplength=480, justify="left").pack(anchor="w", pady=(8, 8))
        ttk.Checkbutton(f, text=f"Also delete all payroll runs, payslips, ledger and audit history saved in:\n{out_dir}",
                        variable=self.v_out, style="Card.TCheckbutton").pack(anchor="w", pady=(0, 10))
        ttk.Label(f, text=f"To confirm, type the client code ({code}) below:", style="Card.TLabel").pack(anchor="w")
        e = ttk.Entry(f, textvariable=self.v_code, width=22)
        e.pack(anchor="w", pady=(4, 0))
        e.focus_set()
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=16, pady=(0, 14))
        ttk.Button(bar, text="Delete permanently", command=self._ok).pack(side="right")
        ttk.Button(bar, text="Cancel", command=self.destroy).pack(side="right", padx=8)
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 120}+{parent.winfo_rooty() + 90}")
        self.grab_set()

    def _ok(self):
        if self.v_code.get().strip().upper() != self.code:
            messagebox.showwarning("Delete client", "The code you typed does not match.", parent=self)
            return
        self.result = self.v_out.get()
        self.destroy()


class ReportDialog(tk.Toplevel):
    def __init__(self, parent, title, intro, msgs):
        super().__init__(parent)
        self.title(title)
        self.configure(bg=BG)
        self.transient(parent)
        ttk.Label(self, text=intro, style="Muted.TLabel", wraplength=640).pack(anchor="w", padx=16, pady=(14, 8))
        tv = ttk.Treeview(self, columns=("t", "e", "f", "x"), show="headings", height=12)
        for k, t, w in (("t", "Type", 70), ("e", "Employee", 90), ("f", "Field", 110), ("x", "Details", 400)):
            tv.heading(k, text=t)
            tv.column(k, width=w, anchor="w")
        tv.tag_configure("ERROR", foreground=RED)
        tv.tag_configure("WARNING", foreground=AMBER)
        for m in msgs:
            tv.insert("", "end", values=(m.sev.title(), m.emp or "\u2014", m.field, m.text), tags=(m.sev,))
        tv.pack(padx=16, pady=4)
        ttk.Button(self, text="Close", command=self.destroy).pack(anchor="e", padx=16, pady=12)
        self.update_idletasks()
        self.geometry(f"+{parent.winfo_rootx() + 120}+{parent.winfo_rooty() + 80}")
        self.grab_set()



class Window(tk.Tk):
    def __init__(self):
        super().__init__()
        try:  # crisp text on high-DPI Windows screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:
            pass
        self.title("Payroll Tool")
        self.geometry("1100x880")
        self.minsize(1000, 800)
        self.configure(bg=BG)
        self.last = None
        self._style()
        s = app.load_settings(SETTINGS_FILE)
        y, m = date.today().year, date.today().month
        if len(s["month"]) == 7 and s["month"][4] == "-":
            y, m = int(s["month"][:4]), int(s["month"][5:])
        self.v_client = tk.StringVar(value=s.get("client", ""))
        self.v_user = tk.StringVar(value=s.get("user", ""))
        self.v_att = tk.StringVar(value=s.get("input", ""))
        self.v_month = tk.StringVar(value=MONTHS[m - 1])
        self.v_year = tk.StringVar(value=str(y))
        self._header()
        self._client_bar()
        self.main = ttk.Notebook(self)
        self.main.pack(fill="both", expand=True, padx=20, pady=(10, 8))
        self.t_master = ttk.Frame(self.main, style="Card.TFrame", padding=14)
        self.t_month = ttk.Frame(self.main, style="Card.TFrame", padding=14)
        self.main.add(self.t_master, text="  1. Employees  ")
        self.main.add(self.t_month, text="  2. Monthly Payroll  ")
        self._master_tab()
        self._month_tab()
        self.status = tk.StringVar()
        tk.Label(self, textvariable=self.status, anchor="w", bg=NAVY, fg="#cfd8e6", padx=16, pady=6,
                 font=self.f_small).pack(fill="x", side="bottom")
        self.refresh_clients()
        if not clients.list_clients():
            self.set_status("Welcome. Click New Client to create your first client.")

    # ---------------------------------------------------------------- styling
    def _style(self):
        fam = "Segoe UI" if "Segoe UI" in tkfont.families() else tkfont.nametofont("TkDefaultFont").actual("family")
        self.f_base = tkfont.Font(family=fam, size=10)
        self.f_small = tkfont.Font(family=fam, size=9)
        self.f_big = tkfont.Font(family=fam, size=17, weight="bold")
        self.f_bold = tkfont.Font(family=fam, size=10, weight="bold")
        self.f_h2 = tkfont.Font(family=fam, size=12, weight="bold")
        self.f_h1 = tkfont.Font(family=fam, size=16, weight="bold")
        self.f_card_h = tkfont.Font(family=fam, size=11, weight="bold")
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=self.f_base, background=BG, foreground=TEXT)
        st.configure("Bg.TFrame", background=BG)
        st.configure("Card.TFrame", background=CARD, relief="solid", borderwidth=1, bordercolor=LINE)
        st.configure("Card.TLabel", background=CARD)
        st.configure("Card.TCheckbutton", background=CARD)
        st.configure("H2.TLabel", font=self.f_h2, background=BG)
        st.configure("CardH.TLabel", font=self.f_card_h, background=CARD)
        st.configure("Muted.TLabel", foreground=MUTED, background=BG)
        st.configure("CardMuted.TLabel", foreground=MUTED, background=CARD, font=self.f_small)
        st.configure("TEntry", fieldbackground="#ffffff", bordercolor=LINE, padding=5)
        st.configure("TCombobox", fieldbackground="#ffffff", bordercolor=LINE, padding=4)
        st.configure("TButton", padding=(14, 7), background="#e8ecf3", bordercolor=LINE)
        st.map("TButton", background=[("active", "#dbe2ee"), ("disabled", "#eef0f4")],
               foreground=[("disabled", "#9aa3b2")])
        for name, c1, c2 in (("Primary", BLUE, BLUE_D), ("Success", GREEN, GREEN_D)):
            st.configure(f"{name}.TButton", background=c1, foreground="#ffffff", font=self.f_bold, bordercolor=c1)
            st.map(f"{name}.TButton", background=[("active", c2), ("disabled", "#b9c3d3")],
                   foreground=[("disabled", "#eef1f6")])
        st.configure("Treeview", rowheight=26, background="#ffffff", fieldbackground="#ffffff", bordercolor=LINE)
        st.configure("Treeview.Heading", font=self.f_bold, background="#e8ecf3", padding=6)
        st.map("Treeview", background=[("selected", "#d6e4ff")], foreground=[("selected", TEXT)])
        st.configure("TNotebook", background=BG, bordercolor=LINE)
        st.configure("TNotebook.Tab", padding=(18, 8), font=self.f_bold, background="#e8ecf3")
        st.map("TNotebook.Tab", background=[("selected", "#ffffff")])

    def _header(self):
        h = tk.Frame(self, bg=NAVY)
        h.pack(fill="x")
        tk.Label(h, text="Payroll Processing", bg=NAVY, fg="#ffffff", pady=14, padx=20,
                 font=self.f_h1).pack(side="left")
        tk.Label(h, text="EPF  \u00b7  ESIC  \u00b7  TDS", bg=NAVY, fg="#8fb4ff", font=self.f_bold).pack(side="left")
        tk.Label(h, text="Many clients, one month at a time", bg=NAVY, fg="#9fb0c9", padx=20,
                 font=self.f_small).pack(side="right")

    # ---------------------------------------------------------------- client bar
    def _client_bar(self):
        bar = ttk.Frame(self, style="Bg.TFrame")
        bar.pack(fill="x", padx=20, pady=(12, 0))
        ttk.Label(bar, text="Client", style="H2.TLabel").pack(side="left", padx=(0, 8))
        self.cb = ttk.Combobox(bar, textvariable=self.v_client, width=14, state="readonly")
        self.cb.pack(side="left")
        self.cb.bind("<<ComboboxSelected>>", lambda e: self.client_changed())
        ttk.Button(bar, text="New Client", command=self.new_client).pack(side="left", padx=(10, 0))
        ttk.Button(bar, text="Edit Client", command=self.edit_client).pack(side="left", padx=6)
        ttk.Button(bar, text="Delete Client", command=self.delete_client).pack(side="left")
        self.lbl_co = ttk.Label(bar, text="", style="Muted.TLabel")
        self.lbl_co.pack(side="left", padx=10)
        ttk.Button(bar, text="Rate Checks", command=self.rate_checks).pack(side="right")
        ttk.Entry(bar, textvariable=self.v_user, width=20).pack(side="right", padx=(6, 14))
        ttk.Label(bar, text="Prepared by", style="Muted.TLabel").pack(side="right")

    def refresh_clients(self):
        names = clients.list_clients()
        self.cb["values"] = names
        if self.v_client.get() not in names:
            self.v_client.set(names[0] if names else "")
        self.client_changed()

    def profile(self):
        c = self.v_client.get()
        if not c:
            messagebox.showinfo("Client", "Create or choose a client first (New Client).")
            return None
        return clients.load_profile(c)

    def client_changed(self):
        c = self.v_client.get()
        self.last = None
        if hasattr(self, "tv_emp"):
            self.clear_results()
        if not c:
            self.lbl_co.config(text="")
            self.show_master()
            return
        p = clients.load_profile(c)
        self.lbl_co.config(text=p.get("company") or "(no company name yet - click Edit Client)")
        self.show_master()
        self.set_status(f"Client {c} selected.")

    def new_client(self):
        d = ClientDialog(self, clients.new_profile(""), True)
        self.wait_window(d)
        if d.result:
            clients.save_profile(d.result)
            self.v_client.set(d.result["code"])
            self.refresh_clients()
            self.main.select(self.t_master)
            self.set_status(f"Client {d.result['code']} created. Now upload its employee master.")

    def edit_client(self):
        p = self.profile()
        if not p:
            return
        d = ClientDialog(self, p, False)
        self.wait_window(d)
        if d.result:
            clients.save_profile(d.result)
            self.client_changed()

    def delete_client(self):
        p = self.profile()
        if not p:
            return
        d = DeleteDialog(self, p["code"], os.path.join(p["output_root"], p["code"]))
        self.wait_window(d)
        if d.result is None:
            return
        try:
            clients.delete_client(p["code"], delete_output=d.result)
        except Exception as e:
            messagebox.showerror("Delete client", str(e))
            return
        self.v_client.set("")
        self.refresh_clients()
        self.set_status(f"Client {p['code']} deleted.")

    def settings(self):
        p = self.profile()
        if not p:
            return None
        if not self.v_user.get().strip():
            messagebox.showwarning("Prepared by", "Enter your name in 'Prepared by' (top right).")
            return None
        mi = MONTHS.index(self.v_month.get()) + 1
        month = f"{self.v_year.get()}-{mi:02d}"
        s = clients.run_settings(p, month, self.v_user.get().strip())
        s["input"] = self.v_att.get().strip()
        s["master"] = ""
        app.save_settings(SETTINGS_FILE, {"client": p["code"], "user": s["user"], "month": month,
                                          "input": s["input"]})
        return s

    # ---------------------------------------------------------------- employees tab
    def _master_tab(self):
        t = self.t_master
        bar = ttk.Frame(t, style="Card.TFrame")
        bar.pack(fill="x")
        ttk.Button(bar, text="Upload Employee Master", style="Primary.TButton", command=self.upload_master).pack(side="left")
        ttk.Button(bar, text="Download Master Template", command=self.master_template).pack(side="left", padx=8)
        self.lbl_master = ttk.Label(t, text="", style="Card.TLabel", wraplength=980, justify="left")
        self.lbl_master.pack(fill="x", pady=(10, 6))
        cols = [("code", "Employee ID", 90, "w"), ("name", "Name", 150, "w"), ("desg", "Designation", 120, "w"),
                ("dob", "Date of birth", 90, "w"), ("sex", "Sex", 60, "w"), ("nat", "Nationality", 90, "w"), ("pan", "PAN", 100, "w"),
                ("doj", "Joined", 90, "w"), ("basic", "Basic", 90, "e"), ("hra", "HRA", 80, "e"),
                ("sp", "Special pay", 105, "e"), ("uan", "UAN", 110, "w"), ("bank", "Bank account", 120, "w"),
                ("ifsc", "IFSC", 100, "w")]
        self.tv_master = self._tree(t, cols)

    def show_master(self):
        self.tv_master.delete(*self.tv_master.get_children())
        c = self.v_client.get()
        if not c:
            self.lbl_master.config(text="No client yet. Click New Client at the top to start.")
            return
        rows = clients.load_master_rows(c)
        if not rows:
            self.lbl_master.config(text=f"No employees stored for {c} yet.\n\nClick Download Master Template to get a "
                                   "blank sheet (or use your own file), fill in the employees once, then click "
                                   "Upload Employee Master.")
            return
        meta = clients.master_meta(c)
        self.lbl_master.config(text=f"{len(rows)} employees stored for {c}  (uploaded {meta.get('imported_on', '')} "
                               f"from {meta.get('source', '')}). Upload a new file only when employees or salaries change.")
        for r in rows:
            self.tv_master.insert("", "end", values=(
                r["employee_code"], r["name"], r.get("designation", ""), r.get("dob", ""), r.get("sex", ""), r.get("nationality", ""),
                r.get("pan", ""), r.get("doj", ""), inr(r.get("basic") or 0),
                inr(r.get("hra") or 0), inr(r.get("special_allowance") or 0), r.get("uan", ""),
                r.get("bank_account", ""), r.get("ifsc", "")))

    def master_template(self):
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Employee_Master_Template.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if p:
            clients.write_master_template(p)
            self.set_status(f"Template saved: {p}")
            if hasattr(os, "startfile"):
                os.startfile(p)

    def confirm_master_cols(self, rows, unmapped):
        d = MappingDialog(self, rows, unmapped, self.f_base, title="Check how your employee master will be read",
                          labels=MLABELS)
        self.wait_window(d)
        return d.ok

    def upload_master(self):
        p = self.profile()
        if not p:
            return
        f = filedialog.askopenfilename(title="Choose the employee master file",
                                       filetypes=[("Excel or CSV", "*.xlsx *.xls *.csv"), ("All files", "*.*")])
        if not f:
            return
        if clients.load_master_rows(p["code"]) and not messagebox.askyesno(
                "Replace employee master", f"{p['code']} already has employees stored.\n\nThe new file will replace "
                "them (past payroll runs are not changed). Continue?"):
            return
        self.config(cursor="watch")
        try:
            r = clients.import_master(p["code"], f, self.confirm_master_cols)
        except Exception as e:
            messagebox.showerror("Upload failed", f"{e}\n\n{traceback.format_exc()}")
            return
        finally:
            self.config(cursor="")
        st = r["status"]
        if st == "FILE_ERROR":
            messagebox.showerror("Cannot read file", r["error"])
        elif st == "MAPPING_INCOMPLETE":
            messagebox.showwarning("Columns missing", "These required columns were not found: " +
                                   ", ".join(MLABELS.get(m, m) for m in r["missing"]) +
                                   "\n\nColumns found: " + ", ".join(r["headers"]) +
                                   "\n\nRename the headings (Employee ID, Employee Name, Basic Salary) and try again.")
        elif st == "ERRORS":
            ReportDialog(self, "Employee master not saved",
                         "Please correct these problems in your file and upload again. Nothing was saved.", r["messages"])
        elif st == "OK":
            self.show_master()
            warns = [m for m in r["messages"] if m.sev == "WARNING"]
            self.set_status(f"{r['count']} employees saved for {p['code']}.")
            if warns:
                ReportDialog(self, "Employee master saved", f"{r['count']} employees saved. Please note:", warns)

    # ---------------------------------------------------------------- monthly tab
    def _month_tab(self):
        t = self.t_month
        r1 = ttk.Frame(t, style="Card.TFrame")
        r1.pack(fill="x")
        ttk.Label(r1, text="Pay month", style="Card.TLabel").pack(side="left", padx=(0, 10))
        ttk.Combobox(r1, textvariable=self.v_month, values=MONTHS, width=11, state="readonly").pack(side="left")
        ttk.Combobox(r1, textvariable=self.v_year, values=[str(y) for y in range(2022, 2036)], width=6,
                     state="readonly").pack(side="left", padx=(6, 0))
        r2 = ttk.Frame(t, style="Card.TFrame")
        r2.pack(fill="x", pady=(10, 0))
        ttk.Label(r2, text="Attendance file", style="Card.TLabel").pack(side="left", padx=(0, 10))
        ttk.Entry(r2, textvariable=self.v_att).pack(side="left", fill="x", expand=True)
        ttk.Button(r2, text="Browse\u2026", command=self.browse_att).pack(side="left", padx=(8, 0))
        ttk.Button(r2, text="Download Attendance Template", command=self.att_template).pack(side="left", padx=(8, 0))
        ttk.Label(t, text="Needs only Employee ID and Days Worked. Optional: TDS (used exactly as given), advances/recoveries, "
                  "incentives. Salary heads come from the stored master.", style="CardMuted.TLabel").pack(anchor="w", pady=(4, 0))
        bar = ttk.Frame(t, style="Card.TFrame")
        bar.pack(fill="x", pady=12)
        self.b_process = ttk.Button(bar, text="Process Payroll", style="Primary.TButton", command=self.process)
        self.b_process.pack(side="left")
        self.b_approve = ttk.Button(bar, text="Approve", style="Success.TButton", command=self.approve, state="disabled")
        self.b_approve.pack(side="left", padx=(10, 0))
        self.b_slips = ttk.Button(bar, text="Generate Payslips", command=self.payslips)
        self.b_slips.pack(side="left", padx=(10, 0))
        self.b_open = ttk.Button(bar, text="Open Folder", command=self.open_folder, state="disabled")
        self.b_open.pack(side="right")
        self._results(t)

    def browse_att(self):
        cur = self.v_att.get()
        init = os.path.dirname(cur) if cur and os.path.isdir(os.path.dirname(cur)) else None
        f = filedialog.askopenfilename(filetypes=[("Excel or CSV", "*.xlsx *.xls *.csv"), ("All files", "*.*")],
                                       initialdir=init)
        if f:
            self.v_att.set(os.path.normpath(f))

    def att_template(self):
        p = self.profile()
        if not p:
            return
        if not clients.master_path(p["code"]).exists():
            messagebox.showinfo("Attendance template", "Upload the employee master first (tab 1).")
            return
        mi = MONTHS.index(self.v_month.get()) + 1
        month = f"{self.v_year.get()}-{mi:02d}"
        f = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile=f"{p['code']}_Attendance_{month}.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if f:
            clients.write_attendance_template(p["code"], month, f)
            self.v_att.set(os.path.normpath(f))
            self.set_status("Template saved. Fill in the days worked, save it, then click Process Payroll.")
            if hasattr(os, "startfile"):
                os.startfile(f)

    def _results(self, parent):
        self.nb = ttk.Notebook(parent)
        self.nb.pack(fill="both", expand=True)
        self.t_sum = ttk.Frame(self.nb, style="Card.TFrame", padding=12)
        self.nb.add(self.t_sum, text="  Summary  ")
        self.tiles = {}
        grid = ttk.Frame(self.t_sum, style="Card.TFrame")
        grid.pack(fill="x")
        for i, (k, t) in enumerate((("employees", "Employees"), ("gross", "Gross pay"), ("net", "Net pay"),
                                    ("tds", "TDS"), ("epf", "EPF (employee)"), ("esic_e", "ESIC (employee)"),
                                    ("esic_r", "ESIC (employer)"), ("pt", "Professional Tax"))):
            tile = tk.Frame(grid, bg="#f7f9fc", highlightbackground=LINE, highlightthickness=1, padx=14, pady=8)
            tile.grid(row=i // 4, column=i % 4, padx=6, pady=5, sticky="nsew")
            grid.columnconfigure(i % 4, weight=1)
            tk.Label(tile, text=t, bg="#f7f9fc", fg=MUTED, font=self.f_small).pack(anchor="w")
            v = tk.StringVar(value="\u2014")
            tk.Label(tile, textvariable=v, bg="#f7f9fc", fg=TEXT, font=self.f_big).pack(anchor="w")
            self.tiles[k] = v
        self.note = tk.Label(self.t_sum, text="", bg=CARD, fg=TEXT, justify="left", anchor="w", wraplength=900,
                             font=self.f_base)
        self.note.pack(fill="x", pady=(10, 0))
        self.t_emp = ttk.Frame(self.nb)
        self.nb.add(self.t_emp, text="  Employees  ")
        cols = [("code", "Code", 90, "w"), ("name", "Name", 190, "w"), ("days", "Days", 60, "e"),
                ("gross", "Gross", 110, "e"), ("epf", "EPF", 90, "e"), ("esic", "ESIC", 80, "e"),
                ("pt", "Prof. Tax", 80, "e"), ("tds", "TDS", 100, "e"), ("oth", "Other ded.", 90, "e"), ("net", "Net pay", 120, "e")]
        self.tv_emp = self._tree(self.t_emp, cols)
        self.tv_emp.tag_configure("total", font=self.f_bold, background="#eef2f9")
        self.t_msg = ttk.Frame(self.nb)
        self.nb.add(self.t_msg, text="  Messages  ")
        cols = [("type", "Type", 80, "w"), ("code", "Code", 60, "w"), ("emp", "Employee", 90, "w"),
                ("field", "Field", 130, "w"), ("text", "Details", 560, "w")]
        self.tv_msg = self._tree(self.t_msg, cols)
        self.tv_msg.tag_configure("ERROR", foreground=RED)
        self.tv_msg.tag_configure("WARNING", foreground=AMBER)
        self.set_note("Nothing processed yet.\n\nChoose the month and the attendance file, then click Process Payroll.")

    def _tree(self, parent, cols):
        fr = ttk.Frame(parent)
        fr.pack(fill="both", expand=True)
        tv = ttk.Treeview(fr, columns=[c[0] for c in cols], show="headings")
        for key, text, w, anchor in cols:
            tv.heading(key, text=text, anchor=anchor)
            tv.column(key, width=w, anchor=anchor, stretch=(key in ("name", "text")))
        sb = ttk.Scrollbar(fr, orient="vertical", command=tv.yview)
        tv.configure(yscrollcommand=sb.set)
        tv.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        return tv

    def set_note(self, text, color=TEXT):
        self.note.config(text=text, fg=color)

    def set_status(self, text):
        self.status.set("  " + text)
        self.update_idletasks()

    def clear_results(self):
        for k in self.tiles.values():
            k.set("\u2014")
        for tv in (self.tv_emp, self.tv_msg):
            tv.delete(*tv.get_children())
        self.b_approve.config(state="disabled")
        self.b_open.config(state="disabled")
        self.set_note("Nothing processed yet.\n\nChoose the month and the attendance file, then click Process Payroll.")

    # ---------------------------------------------------------------- actions
    def confirm_mapping(self, rows, unmapped):
        d = MappingDialog(self, rows, unmapped, self.f_base, title="Check how your attendance file will be read")
        self.wait_window(d)
        return d.ok

    def process(self):
        s = self.settings()
        if not s:
            return
        p = self.profile()
        if not clients.master_path(p["code"]).exists():
            messagebox.showinfo("Employee master", "Upload the employee master first (tab 1).")
            self.main.select(self.t_master)
            return
        if not s["input"] or not os.path.isfile(s["input"]):
            messagebox.showwarning("Attendance file", "Choose the attendance file for this month.")
            return
        self.b_process.config(state="disabled")
        self.b_approve.config(state="disabled")
        self.clear_results()
        self.set_status("Processing\u2026")
        self.config(cursor="watch")
        try:
            r = clients.prepare(p["code"], s["month"], s["input"], s["user"], self.confirm_mapping)
        except Exception as e:
            self.set_note(f"Something went wrong:\n{e}\n\n{traceback.format_exc()}", RED)
            self.set_status("Failed.")
            return
        finally:
            self.config(cursor="")
            self.b_process.config(state="normal")
        st = r["status"]
        if st == "CANCELLED":
            self.set_note("Cancelled. Nothing was processed.")
            self.set_status("Cancelled.")
            return
        if st in ("FILE_ERROR", "NO_MASTER"):
            self.set_note(r.get("error", "Upload the employee master first."), RED)
            return
        if st == "MAPPING_INCOMPLETE":
            self.set_note("These required columns were not found in the attendance file: " + ", ".join(r["missing"]) +
                          "\n\nColumns found: " + ", ".join(r["headers"]) +
                          "\n\nRename the headings (Employee ID, Days Worked) and try again.", RED)
            self.set_status("Required columns missing.")
            return
        msgs = r["messages"]
        errors = [m for m in msgs if m.sev == "ERROR"]
        warns = [m for m in msgs if m.sev == "WARNING"]
        for m in errors + warns:
            self.tv_msg.insert("", "end", values=(m.sev.title(), m.code, m.emp or "\u2014", m.field, m.text), tags=(m.sev,))
        self.last = r
        self.b_open.config(state="normal")
        if st == "BLOCKED":
            self.nb.select(self.t_msg)
            self.set_note(f"Not processed: {len(errors)} problem(s) must be fixed first. They are listed on the "
                          "Messages tab. Correct your files, then click Process Payroll again.", RED)
            self.set_status(f"Blocked: {len(errors)} problem(s) found.")
            return
        t = r["totals"]
        self.tiles["employees"].set(str(t["employees"]))
        for k, key in (("gross", "gross"), ("net", "net"), ("tds", "tds"), ("epf", "epf_employee"),
                       ("esic_e", "esic_employee"), ("esic_r", "esic_employer"), ("pt", "professional_tax")):
            self.tiles[k].set("\u20b9 " + inr(t[key]))
        tot = [Decimal(0)] * 7
        for row in app.load_register(r["folder"]):
            vals = [row["gross_earnings"], row["epf_employee"], row["esic_employee"], row["professional_tax"], row["tds"],
                    row["other_deductions"], row["net_pay"]]
            tot = [a + Decimal(b) for a, b in zip(tot, vals)]
            self.tv_emp.insert("", "end", values=(row["employee_code"], row["employee_name"], row["paid_days"],
                                                  *[inr(v) for v in vals]))
        self.tv_emp.insert("", "end", tags=("total",), values=("", "TOTAL", "", *[inr(v) for v in tot]))
        self.nb.select(self.t_sum)
        self.set_note(f"Draft payroll for {p['code']}, {s['month']} is ready.  {len(warns)} warning(s) - see the Messages "
                      f"tab.\n\nFiles saved in:\n{r['folder']}\n\nCheck the Employees tab, then click Approve.")
        self.set_status(f"Draft ready for {p['code']} {s['month']}. Review it, then click Approve.")
        self.b_approve.config(state="normal")

    def approve(self):
        s = self.settings()
        if not s:
            return
        who = s["user"]
        if app.needs_self_approval(s):
            if not messagebox.askyesno("Same person", "You prepared this payroll and are now approving it.\n"
                                       "This will be recorded as a self-approval. Continue?"):
                return
            who = f"{s['user']} (self-approval)"
        if not messagebox.askyesno("Approve payroll", f"Client {s['client']}, {s['month']}.\n\nHave you checked the "
                                   "employee figures and the warnings?\n\nApprove this payroll?"):
            return
        try:
            run = app.approve(s, who, True)
        except ApprovalError as e:
            self.set_note(f"Not approved:\n{e}\n\nIf it mentions rate items, click \u201cRate Checks\u201d.", RED)
            self.set_status("Approval refused.")
            return
        except Exception as e:
            self.set_note(f"Something went wrong:\n{e}", RED)
            return
        self.set_note(f"APPROVED: {run['run_id']}\n\nThe month's figures are saved and will be used for next "
                      "month's tax calculation.", GREEN)
        self.set_status(f"Approved {run['run_id']}.")
        self.b_approve.config(state="disabled")

    def payslips(self):
        s = self.settings()
        if not s:
            return
        if not s["company"]:
            if not messagebox.askyesno("Company name", "This client has no company name (Edit Client), so payslips will "
                                       "say \"Company\". Continue anyway?"):
                return
        self.config(cursor="watch")
        self.set_status("Making payslips\u2026")
        try:
            folder, n, combined = app.generate_payslips(s)
        except ValueError as e:
            self.set_note(str(e), RED)
            self.set_status("No approved payroll found.")
            return
        except Exception as e:
            self.set_note(f"Something went wrong:\n{e}\n\n{traceback.format_exc()}", RED)
            self.set_status("Payslips failed.")
            return
        finally:
            self.config(cursor="")
        self.nb.select(self.t_sum)
        self.set_note(f"{n} payslips created for {s['client']}, {s['month']}.\n\nOne PDF per employee, plus one combined "
                      f"PDF ({combined.name}) for printing.\n\nSaved in:\n{folder}", GREEN)
        self.set_status(f"{n} payslips created.")
        if hasattr(os, "startfile"):
            os.startfile(str(folder))

    def rate_checks(self):
        s = self.settings()
        if not s:
            return
        pend = app.pending_rates(s)
        if not pend:
            messagebox.showinfo("Rate checks", "All rate items are marked as checked.")
            return
        win = tk.Toplevel(self)
        win.title("Rate checks")
        win.configure(bg=BG)
        win.transient(self)
        ttk.Label(win, text="Statutory rates to verify", style="H2.TLabel").pack(anchor="w", padx=18, pady=(16, 2))
        ttk.Label(win, style="Muted.TLabel", wraplength=520,
                  text="Tick an item only after checking it against the official source "
                       "(EPFO, ESIC, Income Tax Department).").pack(anchor="w", padx=18)
        ticks = {}
        for i, item in pend:
            v = tk.BooleanVar()
            ttk.Checkbutton(win, text=f"{i}:  {item}", variable=v).pack(anchor="w", padx=22, pady=3)
            ticks[i] = v

        def save():
            for i, v in ticks.items():
                if v.get():
                    app.confirm_rate(s, i, s["user"] or "user")
            win.destroy()
        ttk.Button(win, text="Save", style="Primary.TButton", command=save).pack(anchor="e", padx=18, pady=14)

    def open_folder(self):
        if self.last and os.path.isdir(self.last["folder"]):
            if hasattr(os, "startfile"):
                os.startfile(self.last["folder"])
            else:
                subprocess.Popen(["xdg-open", self.last["folder"]])


def main():
    _ensure_libs()
    Window().mainloop()
