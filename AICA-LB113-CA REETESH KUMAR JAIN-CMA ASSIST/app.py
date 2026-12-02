"""
CMA Assist - Project Report, CMA Data and CC Renewal / Enhancement tool
AICA Level 2 Capstone Project (ICAI)

Desktop application (Tkinter). Build a Windows .exe with build_exe.bat.
"""
import json
import os
import subprocess
import sys
import threading
import traceback
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from engine.heads import ALL_HEADS, HEAD_KEYS, blank_statement, derive, fmt
from engine.project import PROJECT_DEFAULTS, PROJECT_FIELDS, run_project
from engine.cc_renewal import CC_DEFAULTS, CC_FIELDS, run_cc, drawing_power
from engine.extractor import extract_file, merge_extractions, write_template
from engine.excel_writer import write_project_excel, write_cc_excel
from engine.word_writer import write_project_report, write_cc_note
from gui_common import ScrollFrame, FieldForm, open_path, safe_name
from gui_itr import ItrTab
from engine.branding import AUTHOR, set_preparer, credit_line

APP_NAME = "CMA Assist"
VERSION = "1.3.2"
SETTINGS_FILE = os.path.join(os.path.expanduser("~"), ".cma_assist_settings.json")
DEFAULT_OUT = os.path.join(os.path.expanduser("~"), "Documents", "CMA_Assist_Output")
NAVY = "#1F3864"


# ------------------------------------------------------------------ helpers
def load_settings():
    try:
        with open(SETTINGS_FILE, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {"ai_enabled": False, "provider": "Anthropic", "model": "", "api_key": "", "out_dir": DEFAULT_OUT}


def save_settings(s):
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump({k: v for k, v in s.items() if not k.startswith("_")}, f, indent=2)
    except OSError:
        pass


# ------------------------------------------------------------------ app
class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"{APP_NAME} v{VERSION} - Project Report, CMA Data & CC Renewal")
        self.geometry("1280x800")
        self.minsize(1000, 640)
        self.settings = load_settings()
        self.settings.setdefault("out_dir", DEFAULT_OUT)
        set_preparer(self.settings.get("preparer_name"), self.settings.get("preparer_mno"),
                     self.settings.get("preparer_firm"))
        self._style()

        top = tk.Frame(self, bg=NAVY)
        top.pack(fill="x")
        tk.Label(top, text=f"  {APP_NAME}", fg="white", bg=NAVY, font=("Segoe UI", 16, "bold")).pack(side="left", pady=6)
        tk.Label(top, text=f"by {AUTHOR['name']}  |  M. No. {AUTHOR['membership_no']}  |  {AUTHOR['batch']}   ",
                 fg="#D9E1F2", bg=NAVY, font=("Segoe UI", 10)).pack(side="right")

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=6, pady=6)
        self._project_tab()
        self._cc_tab()
        self._dp_tab()
        self.itr_tab = ItrTab(self.nb, self)
        self.nb.add(self.itr_tab, text=" 4. ITR / 44AD Financials ")
        self._settings_tab()

        self.status = tk.StringVar(value="Ready. All amounts are in Rs. lakhs.")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w", padding=(6, 2)).pack(fill="x")

    def _style(self):
        st = ttk.Style(self)
        try:
            st.theme_use("vista" if sys.platform.startswith("win") else "clam")
        except tk.TclError:
            st.theme_use("clam")
        st.configure("Accent.TButton", font=("Segoe UI", 10, "bold"))
        st.configure("Treeview", rowheight=22)
        st.configure("TLabelframe.Label", foreground=NAVY, font=("Segoe UI", 9, "bold"))

    # ---------------------------------------------------------------- utils
    def run_bg(self, label, work, done):
        """Run `work` in a thread, then `done(result)` on the UI thread."""
        self.status.set(label + " ...")
        self.config(cursor="watch")

        def runner():
            try:
                res = work()
                self.after(0, lambda: self._finish(done, res, None))
            except Exception as exc:
                tb = traceback.format_exc()
                self.after(0, lambda: self._finish(done, None, (exc, tb)))
        threading.Thread(target=runner, daemon=True).start()

    def _finish(self, done, res, err):
        self.config(cursor="")
        if err:
            self.status.set("Error: " + str(err[0]))
            messagebox.showerror(APP_NAME, f"{err[0]}\n\nDetails:\n{err[1][-800:]}")
            return
        done(res)

    def out_dir(self, sub):
        base = self.settings.get("out_dir") or DEFAULT_OUT
        path = os.path.join(base, sub)
        os.makedirs(path, exist_ok=True)
        return path

    def show_text(self, widget, text):
        widget.configure(state="normal")
        widget.delete("1.0", "end")
        widget.insert("1.0", text)
        widget.configure(state="disabled")

    # ---------------------------------------------------------------- tab 1
    def _project_tab(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text=" 1. Project Report (Term Loan) ")
        pw = ttk.PanedWindow(tab, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ScrollFrame(pw)
        right = ttk.Frame(pw, padding=6)
        pw.add(left, weight=3)
        pw.add(right, weight=2)
        self.pform = FieldForm(left.inner, PROJECT_FIELDS, PROJECT_DEFAULTS)

        bar = ttk.Frame(right)
        bar.pack(fill="x")
        ttk.Button(bar, text="Load inputs...", command=self.p_load).pack(side="left", padx=2)
        ttk.Button(bar, text="Save inputs...", command=self.p_save).pack(side="left", padx=2)
        ttk.Button(bar, text="Reset", command=lambda: self.pform.set(PROJECT_DEFAULTS)).pack(side="left", padx=2)
        ttk.Button(right, text="GENERATE PROJECT REPORT + CMA DATA", style="Accent.TButton",
                   command=self.p_generate).pack(fill="x", pady=8, ipady=6)
        ttk.Label(right, text="Results", foreground=NAVY, font=("Segoe UI", 10, "bold")).pack(anchor="w")
        self.p_out = tk.Text(right, wrap="word", font=("Consolas", 9), state="disabled", height=20)
        self.p_out.pack(fill="both", expand=True)
        self.show_text(self.p_out, "Enter the project details on the left and click GENERATE.\n\n"
                                   "Outputs:\n  - CMA data workbook (.xlsx): Forms II-VI, DSCR, BEP, IRR, "
                                   "repayment & depreciation schedules, ratios, red flags\n"
                                   "  - Project report (.docx) ready for review\n")

    def p_load(self):
        f = filedialog.askopenfilename(filetypes=[("Inputs", "*.json")])
        if f:
            with open(f, encoding="utf-8") as fh:
                self.pform.set(json.load(fh))

    def p_save(self):
        try:
            data = self.pform.get()
        except ValueError as e:
            return messagebox.showerror(APP_NAME, str(e))
        f = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("Inputs", "*.json")],
                                         initialfile=safe_name(data["business_name"]) + "_inputs.json")
        if f:
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(data, fh, indent=2)

    def p_generate(self):
        try:
            inp = self.pform.get()
        except ValueError as e:
            return messagebox.showerror(APP_NAME, str(e))
        settings = dict(self.settings)

        def work():
            r = run_project(inp)
            folder = self.out_dir(safe_name(inp["business_name"]))
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            x = write_project_excel(os.path.join(folder, f"CMA_Data_Project_{stamp}.xlsx"), r)
            w = write_project_report(os.path.join(folder, f"Project_Report_{stamp}.docx"), r, settings)
            return r, folder, x, w, settings.get("_last_error")

        def done(res):
            r, folder, x, w, ai_err = res
            ex = r["extra"]
            lines = [
                f"PROJECT: {r['inputs']['business_name']}",
                f"Project cost      : Rs. {r['project_cost']:.2f} lakhs (incl. WC margin {r['wc_margin']:.2f})",
                f"Term loan         : Rs. {r['term_loan']:.2f} lakhs",
                f"Promoter          : Rs. {r['promoter']:.2f} lakhs",
                f"Average DSCR      : {fmt(r['avg_dscr'], '{:.2f}')}   (min {fmt(r['min_dscr'], '{:.2f}')})",
                f"Project IRR       : {fmt(r['irr'] * 100 if r['irr'] is not None else None, '{:.2f}')}%",
                f"NPV               : Rs. {r['npv']:.2f} lakhs",
                f"Payback           : {fmt(r['payback'], '{:.2f}')} years",
                "", f"{'Year':<12}{'Sales':>10}{'PAT':>10}{'DSCR':>8}{'BEP%':>8}",
            ]
            for y, s, e in zip(r["years"], r["statements"], ex):
                lines.append(f"{y:<12}{s['sales']:>10.2f}{derive(s)['pat']:>10.2f}"
                             f"{fmt(e['dscr'], '{:.2f}'):>8}{fmt(e['bep_pct'], '{:.1f}'):>8}")
            lines += ["", "OBSERVATIONS:"] + [f"[{s}] {m}" for s, m in r["flags"]]
            lines += ["", "Files saved:", "  " + x, "  " + w]
            if ai_err:
                lines += ["", f"Note: AI narrative not used ({ai_err[:120]}); offline text used."]
            self.show_text(self.p_out, "\n".join(lines))
            self.status.set(f"Project report generated in {folder}")
            if messagebox.askyesno(APP_NAME, "Report and CMA workbook generated.\n\nOpen the output folder?"):
                open_path(folder)
        self.run_bg("Generating project report", work, done)

    # ---------------------------------------------------------------- tab 2
    def _cc_tab(self):
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text=" 2. CC Renewal / Enhancement ")
        self.cc_labels, self.cc_stmts, self.cc_extraction = [], [], None

        pw = ttk.PanedWindow(tab, orient="horizontal")
        pw.pack(fill="both", expand=True)
        left = ttk.Frame(pw, padding=4)
        right = ScrollFrame(pw)
        pw.add(left, weight=3)
        pw.add(right, weight=2)

        step1 = ttk.LabelFrame(left, text="Step 1 - Upload audited financial statements (up to 3 years)", padding=6)
        step1.pack(fill="x")
        ttk.Button(step1, text="Upload audit reports (PDF / Excel)...", command=self.cc_upload).pack(side="left", padx=2)
        ttk.Button(step1, text="Blank Excel template", command=self.cc_template).pack(side="left", padx=2)
        ttk.Button(step1, text="Export grid to Excel", command=self.cc_export).pack(side="left", padx=2)
        ttk.Button(step1, text="Load filled template...", command=self.cc_upload).pack(side="left", padx=2)
        self.cc_info = tk.StringVar(value="No files loaded. Upload last 2-3 years' audited reports, "
                                           "or fill the Excel template.")
        ttk.Label(left, textvariable=self.cc_info, foreground="#595959", wraplength=700).pack(anchor="w", pady=2)

        step2 = ttk.LabelFrame(left, text="Step 2 - Review & correct the figures mapped to CMA heads "
                                          "(double-click a value to edit; Rs. lakhs)", padding=4)
        step2.pack(fill="both", expand=True, pady=4)
        bar = ttk.Frame(step2)
        bar.pack(fill="x")
        ttk.Button(bar, text="Rename years", command=self.cc_rename).pack(side="left", padx=2)
        ttk.Button(bar, text="Add year", command=self.cc_add_year).pack(side="left", padx=2)
        ttk.Button(bar, text="Remove last year", command=self.cc_remove_year).pack(side="left", padx=2)
        ttk.Button(bar, text="Unmapped lines / audit remarks", command=self.cc_show_unmapped).pack(side="left", padx=2)
        frame = ttk.Frame(step2)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="headings", selectmode="browse")
        vs = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=vs.set)
        self.tree.pack(side="left", fill="both", expand=True)
        vs.pack(side="right", fill="y")
        self.tree.bind("<Double-1>", self.cc_edit_cell)
        self.tree.tag_configure("check", background="#FCE4D6")
        self.tree.tag_configure("ok", background="#E2EFDA")
        self.tree.tag_configure("section", background="#D9E1F2")

        ttk.Button(left, text="STEP 4 - ASSESS LIMIT & GENERATE CMA + PROPOSAL NOTE", style="Accent.TButton",
                   command=self.cc_generate).pack(fill="x", pady=4, ipady=6)
        self.cc_out = tk.Text(left, wrap="word", font=("Consolas", 9), height=10, state="disabled")
        self.cc_out.pack(fill="both")

        ttk.Label(right.inner, text="Step 3 - Proposal details", foreground=NAVY,
                  font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=6, pady=(4, 0))
        self.ccform = FieldForm(right.inner, CC_FIELDS, CC_DEFAULTS, label_width=30)
        self.cc_refresh()

    def cc_refresh(self):
        cols = ["head"] + [f"y{i}" for i in range(len(self.cc_labels))]
        self.tree.configure(columns=cols)
        self.tree.heading("head", text="CMA head")
        self.tree.column("head", width=280, anchor="w")
        for i, l in enumerate(self.cc_labels):
            self.tree.heading(f"y{i}", text=l)
            self.tree.column(f"y{i}", width=95, anchor="e")
        self.tree.delete(*self.tree.get_children())
        sections = {"sales": "OPERATING STATEMENT", "share_capital": "LIABILITIES", "net_fixed_assets": "ASSETS"}
        for key, label in ALL_HEADS:
            if key in sections:
                self.tree.insert("", "end", iid=f"sec_{key}", values=[sections[key]] + [""] * len(self.cc_labels),
                                 tags=("section",))
            self.tree.insert("", "end", iid=key, values=[label] + [f"{s.get(key, 0):,.2f}" for s in self.cc_stmts])
        if self.cc_stmts:
            ds = [derive(s) for s in self.cc_stmts]
            self.tree.insert("", "end", iid="chk_pat", values=["= Net profit after tax (computed)"] +
                             [f"{d['pat']:,.2f}" for d in ds], tags=("ok",))
            ok = all(abs(d["bs_difference"]) <= 0.5 for d in ds)
            self.tree.insert("", "end", iid="chk_bs", values=["= Balance sheet difference (must be 0)"] +
                             [f"{d['bs_difference']:,.2f}" for d in ds], tags=("ok" if ok else "check",))

    def cc_upload(self):
        files = filedialog.askopenfilenames(title="Select audited financial statements",
                                            filetypes=[("Audit reports", "*.pdf *.xlsx *.xlsm"), ("All", "*.*")])
        if not files:
            return

        settings = dict(self.settings)

        def work():
            results, errors = [], []
            for f in files:
                try:
                    results.append(extract_file(f, settings))
                except Exception as e:
                    errors.append(f"{os.path.basename(f)}: {e}")
            return results, errors

        def done(res):
            results, errors = res
            if errors:
                messagebox.showwarning(APP_NAME, "Some files could not be read:\n\n" + "\n".join(errors))
            if not results:
                return
            m = merge_extractions(results)
            self.cc_extraction = m
            self.cc_labels = m["labels"]
            self.cc_stmts = [dict(s) for s in m["statements"]]
            self.cc_refresh()
            units = ", ".join(sorted(set(u for u in m["units"] if u)))
            q = f"  |  {len(m['qualifications'])} audit remark(s) found" if m["qualifications"] else ""
            if m.get("ocr"):
                q += "  |  SCANNED file(s) read by OCR: " + ", ".join(m["ocr"]) + " - verify every figure"
            self.cc_info.set(f"{len(results)} file(s) read; years: {', '.join(self.cc_labels)}; source unit: "
                             f"{units} (converted to Rs. lakhs); {len(m['unmapped'])} unmapped line(s){q}. "
                             "Check the balance-sheet difference row before proceeding.")
            self.status.set("Extraction complete - please review the figures.")
        self.run_bg("Reading audited reports (scanned PDFs are OCR'd - about 10-30 seconds a page)", work, done)

    def cc_template(self):
        f = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Audited_Financials_Template.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if f:
            write_template(f, ["FY 2022-23", "FY 2023-24", "FY 2024-25"])
            open_path(f)

    def cc_export(self):
        if not self.cc_stmts:
            return messagebox.showinfo(APP_NAME, "Nothing to export yet.")
        f = filedialog.asksaveasfilename(defaultextension=".xlsx", initialfile="Audited_Financials_Mapped.xlsx",
                                         filetypes=[("Excel", "*.xlsx")])
        if f:
            write_template(f, self.cc_labels, self.cc_stmts)
            open_path(f)

    def cc_rename(self):
        if not self.cc_labels:
            return
        s = simpledialog.askstring(APP_NAME, "Year labels (comma separated, oldest first):",
                                   initialvalue=", ".join(self.cc_labels))
        if s:
            labels = [x.strip() for x in s.split(",") if x.strip()]
            if len(labels) == len(self.cc_labels):
                self.cc_labels = labels
                self.cc_refresh()
            else:
                messagebox.showerror(APP_NAME, f"Please give exactly {len(self.cc_labels)} labels.")

    def cc_add_year(self):
        if len(self.cc_labels) >= 3:
            return messagebox.showinfo(APP_NAME, "Up to 3 audited years are supported.")
        s = simpledialog.askstring(APP_NAME, "Label for the new (older) year, e.g. FY 2022-23:")
        if s:
            self.cc_labels.insert(0, s.strip())
            self.cc_stmts.insert(0, blank_statement())
            self.cc_refresh()

    def cc_remove_year(self):
        if self.cc_labels and messagebox.askyesno(APP_NAME, f"Remove {self.cc_labels[-1]}?"):
            self.cc_labels.pop()
            self.cc_stmts.pop()
            self.cc_refresh()

    def cc_show_unmapped(self):
        m = self.cc_extraction or {}
        win = tk.Toplevel(self)
        win.title("Unmapped lines and audit report remarks")
        win.geometry("820x520")
        t = tk.Text(win, wrap="word", font=("Consolas", 9))
        t.pack(fill="both", expand=True)
        txt = "AUDIT REPORT REMARKS (qualification / emphasis of matter):\n"
        txt += "\n".join("  - " + q for q in m.get("qualifications", [])) or "  None found"
        txt += "\n\nLINES NOT MAPPED TO ANY CMA HEAD (add manually in the grid if relevant):\n"
        txt += "\n".join("  " + u for u in m.get("unmapped", [])) or "  None"
        txt += "\n\nLINES MAPPED:\n" + "\n".join(f"  {h:<22} <- {l}" for h, l, *_ in m.get("matched", []))
        t.insert("1.0", txt)

    def cc_edit_cell(self, event):
        row = self.tree.identify_row(event.y)
        col = self.tree.identify_column(event.x)
        if row not in HEAD_KEYS or col in ("#0", "#1"):
            return
        idx = int(col[1:]) - 2
        x, y, w, h = self.tree.bbox(row, col)
        var = tk.StringVar(value=f"{self.cc_stmts[idx].get(row, 0):.2f}")
        e = ttk.Entry(self.tree, textvariable=var, justify="right")
        e.place(x=x, y=y, width=w, height=h)
        e.focus_set()
        e.select_range(0, "end")

        def commit(_=None):
            try:
                self.cc_stmts[idx][row] = float(var.get().replace(",", "") or 0)
            except ValueError:
                pass
            e.destroy()
            self.cc_refresh()
            self.tree.see(row)
        e.bind("<Return>", commit)
        e.bind("<FocusOut>", commit)
        e.bind("<Escape>", lambda _: e.destroy())

    def cc_generate(self):
        if not self.cc_stmts:
            return messagebox.showerror(APP_NAME, "Upload the audited reports (or fill the template) first.")
        ds = [derive(s) for s in self.cc_stmts]
        bad = [l for l, d in zip(self.cc_labels, ds) if abs(d["bs_difference"]) > 0.5]
        if bad and messagebox.askyesno(APP_NAME, "Balance sheet does not tally for: " + ", ".join(bad) +
                                       "\n\nCorrect the grid first? (No = continue anyway)"):
            return
        try:
            inp = self.ccform.get()
        except ValueError as e:
            return messagebox.showerror(APP_NAME, str(e))
        settings = dict(self.settings)
        stmts, labels = [dict(s) for s in self.cc_stmts], list(self.cc_labels)
        extraction = self.cc_extraction
        quals = (extraction or {}).get("qualifications", [])

        def work():
            r = run_cc(stmts, labels, inp, quals)
            folder = self.out_dir(safe_name(inp["borrower_name"]))
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            x = write_cc_excel(os.path.join(folder, f"CMA_Data_CC_Renewal_{stamp}.xlsx"), r, extraction)
            w = write_cc_note(os.path.join(folder, f"CC_Proposal_Note_{stamp}.docx"), r, settings)
            return r, folder, x, w, settings.get("_last_error")

        def done(res):
            r, folder, x, w, ai_err = res
            lines = [
                f"BORROWER: {r['inputs']['borrower_name']}   |   Existing Rs. {r['existing']:.2f}  ->  "
                f"Requested Rs. {r['requested']:.2f} lakhs",
                f"Projected turnover ({r['labels'][-1]}): Rs. {r['statements'][-1]['sales']:.2f} lakhs",
                f"Turnover method eligibility : Rs. {r['turnover']['eligible']:.2f} lakhs",
                f"MPBF (Method II) eligibility: Rs. {r['mpbf']['mpbf']:.2f} lakhs",
                f"Method applied: {r['method_used']}   ==>   RECOMMENDED LIMIT: Rs. {r['recommended']:.2f} lakhs",
            ]
            if r["dp"]["provided"]:
                lines.append(f"Present drawing power: Rs. {r['dp']['total_dp']:.2f} lakhs")
            lines += ["", "OBSERVATIONS:"] + [f"[{s}] {m[:220]}" for s, m in r["flags"]]
            lines += ["", "Files saved:", "  " + x, "  " + w]
            if ai_err:
                lines += ["", f"Note: AI narrative not used ({ai_err[:120]}); offline text used."]
            self.show_text(self.cc_out, "\n".join(lines))
            self.status.set(f"CC proposal generated in {folder}")
            if messagebox.askyesno(APP_NAME, f"Recommended limit: Rs. {r['recommended']:.2f} lakhs\n\n"
                                             "CMA workbook and proposal note generated. Open the output folder?"):
                open_path(folder)
        self.run_bg("Assessing limit and generating CMA", work, done)

    # ---------------------------------------------------------------- tab 3
    def _dp_tab(self):
        tab = ttk.Frame(self.nb, padding=10)
        self.nb.add(tab, text=" 3. Drawing Power ")
        spec = [("Monthly stock & book-debt statement (Rs. lakhs)", [
            ("dp_stock", "Stock (paid + unpaid)", "num"),
            ("dp_creditors", "Sundry creditors for goods", "num"),
            ("dp_debtors_upto_90", "Book debts up to 90 days", "num"),
            ("dp_debtors_above_90", "Book debts above 90 days", "num"),
            ("stock_margin_pct", "Margin on stock %", "num"),
            ("debtor_margin_pct", "Margin on book debts %", "num"),
            ("limit", "Sanctioned limit", "num"),
        ])]
        holder = ttk.Frame(tab)
        holder.pack(side="left", fill="y")
        self.dpform = FieldForm(holder, spec, {**CC_DEFAULTS, "limit": 50}, label_width=32)
        ttk.Button(holder, text="CALCULATE DRAWING POWER", style="Accent.TButton",
                   command=self.dp_calc).pack(fill="x", padx=6, pady=8, ipady=4)
        self.dp_out = tk.Text(tab, wrap="word", font=("Consolas", 10), state="disabled", width=70)
        self.dp_out.pack(side="left", fill="both", expand=True, padx=10)

    def dp_calc(self):
        try:
            v = self.dpform.get()
        except ValueError as e:
            return messagebox.showerror(APP_NAME, str(e))
        d = drawing_power({**CC_DEFAULTS, **v}, v["limit"])
        lines = [
            "DRAWING POWER CALCULATION (Rs. lakhs)", "-" * 52,
            f"{'Stock':<38}{d['stock']:>12.2f}",
            f"{'Less: creditors for goods':<38}{d['creditors']:>12.2f}",
            f"{'Paid stock':<38}{d['paid_stock']:>12.2f}",
            f"{'DP on stock (after margin)':<38}{d['stock_dp']:>12.2f}",
            f"{'Book debts up to 90 days':<38}{d['debtors_eligible']:>12.2f}",
            f"{'DP on book debts (after margin)':<38}{d['debtor_dp']:>12.2f}",
            "-" * 52,
            f"{'TOTAL DRAWING POWER':<38}{d['total_dp']:>12.2f}",
            f"{'Sanctioned limit':<38}{d['sanctioned']:>12.2f}",
            f"{'AVAILABLE FOR DRAWAL':<38}{d['available']:>12.2f}",
            "",
            f"Book debts above 90 days excluded: Rs. {d['debtors_excluded']:.2f} lakhs",
        ]
        if d["total_dp"] < d["sanctioned"]:
            lines.append(f"\nDP is short of the limit by Rs. {d['sanctioned'] - d['total_dp']:.2f} lakhs - drawings "
                         "beyond DP would be irregular.")
        self.show_text(self.dp_out, "\n".join(lines))

    # ---------------------------------------------------------------- tab 4
    def _settings_tab(self):
        tab = ttk.Frame(self.nb, padding=12)
        self.nb.add(tab, text=" Settings & About ")
        lf = ttk.LabelFrame(tab, text="Output", padding=8)
        lf.pack(fill="x")
        self.out_var = tk.StringVar(value=self.settings.get("out_dir", DEFAULT_OUT))
        ttk.Entry(lf, textvariable=self.out_var, width=80).pack(side="left", padx=4)
        ttk.Button(lf, text="Browse...", command=lambda: self.out_var.set(
            filedialog.askdirectory() or self.out_var.get())).pack(side="left")
        ttk.Button(lf, text="Open", command=lambda: open_path(self.out_var.get())).pack(side="left", padx=4)

        lf = ttk.LabelFrame(tab, text="Prepared by (printed on every report)", padding=8)
        lf.pack(fill="x", pady=(8, 0))
        self.prep_name = tk.StringVar(value=self.settings.get("preparer_name") or AUTHOR["name"])
        self.prep_mno = tk.StringVar(value=self.settings.get("preparer_mno") or AUTHOR["membership_no"])
        self.prep_firm = tk.StringVar(value=self.settings.get("preparer_firm", ""))
        for i, (lbl, var, w) in enumerate((("Name", self.prep_name, 40), ("Membership No.", self.prep_mno, 16),
                                           ("Firm name (optional)", self.prep_firm, 40))):
            ttk.Label(lf, text=lbl, width=24).grid(row=i, column=0, sticky="w", pady=2)
            ttk.Entry(lf, textvariable=var, width=w).grid(row=i, column=1, sticky="w", pady=2)

        lf = ttk.LabelFrame(tab, text="AI narrative (optional)", padding=8)
        lf.pack(fill="x", pady=8)
        self.ai_on = tk.BooleanVar(value=self.settings.get("ai_enabled", False))
        ttk.Checkbutton(lf, text="Use AI to draft the executive summary, SWOT and proposal narrative",
                        variable=self.ai_on).grid(row=0, column=0, columnspan=2, sticky="w")
        self.ai_ocr = tk.BooleanVar(value=self.settings.get("ai_ocr", False))
        ttk.Checkbutton(lf, text="Allow AI to read SCANNED audit reports when Windows / Tesseract OCR cannot "
                                 "(page images are sent to the AI service - only with client consent)",
                        variable=self.ai_ocr).grid(row=5, column=0, columnspan=2, sticky="w")
        self.ai_provider = tk.StringVar(value=self.settings.get("provider", "Anthropic"))
        self.ai_model = tk.StringVar(value=self.settings.get("model", ""))
        self.ai_key = tk.StringVar(value=self.settings.get("api_key", ""))
        for i, (lbl, w) in enumerate((
                ("Provider", ttk.Combobox(lf, textvariable=self.ai_provider, values=["Anthropic", "OpenAI"],
                                          state="readonly", width=20)),
                ("Model (blank = default)", ttk.Entry(lf, textvariable=self.ai_model, width=40)),
                ("API key", ttk.Entry(lf, textvariable=self.ai_key, width=60, show="*"))), 1):
            ttk.Label(lf, text=lbl, width=24).grid(row=i, column=0, sticky="w", pady=2)
            w.grid(row=i, column=1, sticky="w", pady=2)
        ttk.Label(lf, foreground="#C00000", wraplength=900, text=(
            "Confidentiality: for the narrative, only computed figures and the business name/activity are sent to "
            "the AI service. Scanned pages are sent only if you tick the second box. Do not enable AI for client "
            "data without the client's consent. "
            "The key is stored on this computer in " + SETTINGS_FILE + ". Without AI, the tool writes the "
            "narrative from built-in templates and works fully offline.")).grid(row=4, column=0, columnspan=2,
                                                                                sticky="w", pady=4)
        ttk.Button(tab, text="Save settings", style="Accent.TButton", command=self.save_settings).pack(anchor="w")

        about = (
            f"{APP_NAME} v{VERSION}\n\n"
            "Capstone project - AI for CA (AICA) Level 2, The Institute of Chartered Accountants of India.\n"
            f"Prepared by {AUTHOR['name']}, Membership No. {AUTHOR['membership_no']}, Batch {AUTHOR['batch']}.\n\n"
            "Module 1  New project report: cost of project & means of finance, 5-10 year projections, CMA Forms "
            "II-VI, term-loan repayment, WDV depreciation, DSCR, break-even, IRR/NPV, payback and red flags.\n"
            "Module 2  CC renewal / enhancement: reads audited reports (PDF incl. scanned via OCR, or Excel), maps them to CMA heads for "
            "review, projects the current and next year, assesses the limit by the Turnover method (Nayak "
            "Committee) and MPBF Method II (Tandon Committee), drawing power, account conduct and audit-report "
            "remarks, and drafts a proposal note.\n"
            "Module 3  Monthly drawing power calculator.\n"
            "Module 4  Provisional financials for Sec. 44AD assessees without books: P&L and balance sheet rebuilt "
            "from the ITR (figures locked), schedules of fixed assets, investments and current assets, capital "
            "account, ITR reconciliation and compilation report; one click to Module 2.\n\n"
            "All outputs are drafts for professional review. Benchmarks and margins are editable because each "
            "bank's lending policy differs.")
        ttk.Label(tab, text=about, wraplength=950, justify="left").pack(anchor="w", pady=14)

    def save_settings(self):
        self.settings.update({"out_dir": self.out_var.get(), "ai_enabled": self.ai_on.get(),
                              "ai_ocr": self.ai_ocr.get(),
                              "provider": self.ai_provider.get(), "model": self.ai_model.get().strip(),
                              "api_key": self.ai_key.get().strip(),
                              "preparer_name": self.prep_name.get().strip(),
                              "preparer_mno": self.prep_mno.get().strip(),
                              "preparer_firm": self.prep_firm.get().strip()})
        set_preparer(self.settings["preparer_name"], self.settings["preparer_mno"], self.settings["preparer_firm"])
        save_settings(self.settings)
        self.status.set("Settings saved.")


if __name__ == "__main__":
    App().mainloop()
