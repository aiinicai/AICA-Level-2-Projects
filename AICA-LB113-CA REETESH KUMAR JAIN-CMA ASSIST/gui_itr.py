"""Module 4 GUI - Provisional financials from ITR (Section 44AD)."""
import json
import os
from datetime import datetime
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog

from engine.heads import derive, fmt
from engine.itr44ad import (GENERAL_DEFAULTS, GENERAL_FIELDS, YEAR_FIELDS, YEAR_DEFAULT, TEMPLATES,
                            FA_COLUMNS, INV_COLUMNS, CA_COLUMNS, CA_CATEGORIES, run_44ad, sample_case,
                            parse_itr_json, fa_row_calc)
from engine.itr_writer import write_44ad_excel, write_44ad_word
from gui_common import FieldForm, ScrollFrame, open_path, safe_name

MAX_YEARS = 3


class YearGrid(ttk.Frame):
    """Rows = ITR fields, columns = years."""

    def __init__(self, parent):
        super().__init__(parent)
        self.n = tk.IntVar(value=2)
        top = ttk.Frame(self)
        top.pack(fill="x", pady=(0, 4))
        ttk.Label(top, text="Number of years:").pack(side="left")
        sp = ttk.Spinbox(top, from_=1, to=MAX_YEARS, textvariable=self.n, width=4, command=self.show_cols,
                         state="readonly")
        sp.pack(side="left", padx=4)
        ttk.Label(top, text="Enter figures in Rs. lakhs, oldest year first. ITR figures are locked in the output.",
                  foreground="#595959").pack(side="left", padx=10)
        canvas = tk.Canvas(self, highlightthickness=0)
        sb = ttk.Scrollbar(self, orient="vertical", command=canvas.yview)
        self.body = ttk.Frame(canvas)
        self.body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=self.body, anchor="nw")
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.body.bind("<Enter>", lambda e: canvas.bind_all(
            "<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
        self.body.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))

        self.vars = [{} for _ in range(MAX_YEARS)]
        self.entries = [{} for _ in range(MAX_YEARS)]
        self.col_widgets = [[] for _ in range(MAX_YEARS)]
        r = 0
        ttk.Label(self.body, text="Particulars", font=("Segoe UI", 9, "bold")).grid(row=r, column=0, sticky="w")
        for j in range(MAX_YEARS):
            lb = ttk.Label(self.body, text=f"Year {j + 1}", font=("Segoe UI", 9, "bold"))
            lb.grid(row=r, column=1 + j, padx=4)
            self.col_widgets[j].append(lb)
        r += 1
        section = None
        for key, label, sec, typ in YEAR_FIELDS:
            if sec != section:
                section = sec
                ttk.Label(self.body, text=sec, foreground="#1F3864", font=("Segoe UI", 9, "bold")).grid(
                    row=r, column=0, sticky="w", pady=(8, 2))
                r += 1
            ttk.Label(self.body, text=label, width=48).grid(row=r, column=0, sticky="w")
            for j in range(MAX_YEARS):
                v = tk.StringVar(value="" if typ == "text" else "0")
                e = tk.Entry(self.body, textvariable=v, width=16, justify="left" if typ == "text" else "right",
                             relief="solid", bd=1, bg="white")
                e.grid(row=r, column=1 + j, padx=4, pady=1)
                self.vars[j][key] = v
                self.entries[j][key] = e
                self.col_widgets[j].append(e)
            r += 1
        self.show_cols()

    def show_cols(self):
        n = int(self.n.get())
        for j in range(MAX_YEARS):
            for w in self.col_widgets[j]:
                (w.grid if j < n else w.grid_remove)()

    def get(self):
        out = []
        for j in range(int(self.n.get())):
            y = {}
            for key, label, _, typ in YEAR_FIELDS:
                val = self.vars[j][key].get().strip()
                if typ == "num":
                    try:
                        y[key] = float(val.replace(",", "")) if val else 0.0
                    except ValueError:
                        raise ValueError(f"Year {j + 1}: '{label}' must be a number.")
                else:
                    y[key] = val
            if not y["fy"]:
                raise ValueError(f"Year {j + 1}: enter the financial year label (e.g. FY 2024-25).")
            out.append(y)
        return out

    def set(self, years):
        self.n.set(max(1, min(MAX_YEARS, len(years))))
        for j in range(MAX_YEARS):
            y = years[j] if j < len(years) else YEAR_DEFAULT
            for key, _, _, typ in YEAR_FIELDS:
                v = y.get(key, YEAR_DEFAULT[key])
                self.vars[j][key].set(f"{v:g}" if isinstance(v, float) else str(v))
        self.show_cols()

    def highlight(self, j, keys):
        """Mark fields the user must fill manually (light yellow until edited)."""
        for k in keys:
            e, v = self.entries[j][k], self.vars[j][k]
            e.configure(bg="#FFF2CC")
            v.trace_add("write", lambda *_a, e=e: e.configure(bg="white"))

    def labels(self):
        return [self.vars[j]["fy"].get().strip() for j in range(int(self.n.get())) if self.vars[j]["fy"].get().strip()]

    def set_year(self, j, values):
        for k, v in values.items():
            if k in self.vars[j]:
                self.vars[j][k].set(f"{v:g}" if isinstance(v, float) else str(v))


class ScheduleTable(ttk.Frame):
    """A simple editable list: Add / Edit / Delete rows through a small form."""

    def __init__(self, parent, columns, choices, note, roll_forward=False):
        super().__init__(parent, padding=6)
        self.columns, self.choices, self.rows = columns, choices, []
        ttk.Label(self, text=note, foreground="#595959", wraplength=1000).pack(anchor="w")
        bar = ttk.Frame(self)
        bar.pack(fill="x", pady=4)
        ttk.Button(bar, text="Add row", command=self.add).pack(side="left", padx=2)
        ttk.Button(bar, text="Edit selected", command=self.edit).pack(side="left", padx=2)
        ttk.Button(bar, text="Delete selected", command=self.delete).pack(side="left", padx=2)
        if roll_forward:
            ttk.Button(bar, text="Copy assets to next year (optional)",
                       command=self.roll).pack(side="left", padx=12)
        self.tree = ttk.Treeview(self, columns=[c for c, _ in columns] + (["dep", "closing"] if roll_forward else []),
                                 show="headings", height=14)
        for c, h in columns:
            self.tree.heading(c, text=h)
            self.tree.column(c, width=150 if c in ("asset", "particulars", "category") else 105,
                             anchor="w" if c in ("year", "asset", "particulars", "category", "kind") else "e")
        if roll_forward:
            self.tree.heading("dep", text="Depreciation")
            self.tree.heading("closing", text="Closing WDV")
            self.tree.column("dep", width=100, anchor="e")
            self.tree.column("closing", width=100, anchor="e")
        self.tree.pack(fill="both", expand=True)
        self.tree.bind("<Double-1>", lambda e: self.edit())
        self.is_fa = roll_forward

    def refresh(self):
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(self.rows):
            vals = [r.get(c, "") for c, _ in self.columns]
            if self.is_fa:
                dep, clo = fa_row_calc(r)
                vals += [f"{dep:,.2f}", f"{clo:,.2f}"]
            self.tree.insert("", "end", iid=str(i), values=vals)

    def _form(self, row=None):
        win = tk.Toplevel(self)
        win.title("Schedule entry")
        win.transient(self.winfo_toplevel())
        win.grab_set()
        vars_ = {}
        for i, (c, h) in enumerate(self.columns):
            ttk.Label(win, text=h, width=24).grid(row=i, column=0, sticky="w", padx=8, pady=3)
            v = tk.StringVar(value=str(row.get(c, "")) if row else "")
            ch = self.choices.get(c)
            if ch:
                opts = ch() if callable(ch) else ch
                w = ttk.Combobox(win, textvariable=v, values=opts, width=30)
                if not v.get() and opts:
                    v.set(opts[-1] if c == "year" else opts[0])
            else:
                w = ttk.Entry(win, textvariable=v, width=33)
            w.grid(row=i, column=1, padx=8, pady=3)
            vars_[c] = v
        result = {}

        def ok():
            for c, _ in self.columns:
                val = vars_[c].get().strip()
                if c in ("year", "asset", "particulars", "category", "kind"):
                    result[c] = val
                else:
                    try:
                        result[c] = float(val.replace(",", "") or 0)
                    except ValueError:
                        messagebox.showerror("CMA Assist", f"'{dict(self.columns)[c]}' must be a number.", parent=win)
                        return
            win.destroy()
        ttk.Button(win, text="OK", command=ok).grid(row=len(self.columns), column=1, sticky="e", padx=8, pady=8)
        win.wait_window()
        return result or None

    def add(self):
        r = self._form()
        if r:
            self.rows.append(r)
            self.refresh()

    def edit(self):
        sel = self.tree.selection()
        if not sel:
            return
        i = int(sel[0])
        r = self._form(self.rows[i])
        if r:
            self.rows[i] = r
            self.refresh()

    def delete(self):
        sel = self.tree.selection()
        if sel:
            del self.rows[int(sel[0])]
            self.refresh()

    def roll(self):
        years = self.choices["year"]()
        sel_years = sorted({r["year"] for r in self.rows}, key=lambda y: years.index(y) if y in years else 99)
        if not sel_years:
            return
        src = sel_years[-1]
        if src not in years or years.index(src) + 1 >= len(years):
            return messagebox.showinfo("CMA Assist", "Add the next year's column in 'B. ITR figures' first.")
        dst = years[years.index(src) + 1]
        for r in [r for r in self.rows if r["year"] == src]:
            _, clo = fa_row_calc(r)
            self.rows.append({"year": dst, "asset": r["asset"], "opening": round(clo, 2), "add_full": 0.0,
                              "add_half": 0.0, "deletions": 0.0, "rate": r["rate"]})
        self.refresh()


class ItrTab(ttk.Frame):
    def __init__(self, parent, app):
        super().__init__(parent)
        self.app = app
        self.result = None
        bar = ttk.Frame(self, padding=(4, 4))
        bar.pack(fill="x")
        for text, cmd in (("Import 44AD figures from ITR JSON...", self.import_json), ("Open case...", self.open_case),
                          ("Save case...", self.save_case), ("Load sample case", self.load_sample),
                          ("Clear all", self.clear)):
            ttk.Button(bar, text=text, command=cmd).pack(side="left", padx=2)
        ttk.Label(bar, text="For assessees under Sec. 44AD without books: rebuild P&L and balance sheet from the ITR",
                  foreground="#595959").pack(side="left", padx=10)

        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=4, pady=4)

        gen = ttk.Frame(self.nb, padding=6)
        self.nb.add(gen, text=" A. General & ratios ")
        sf = ScrollFrame(gen)
        sf.pack(fill="both", expand=True)
        self.gform = FieldForm(sf.inner, GENERAL_FIELDS, GENERAL_DEFAULTS, label_width=44)
        self.gform.vars["activity_type"].trace_add("write", self._apply_template)

        yg = ttk.Frame(self.nb, padding=6)
        self.nb.add(yg, text=" B. ITR figures (year-wise) ")
        self.grid = YearGrid(yg)
        self.grid.pack(fill="both", expand=True)

        years_fn = lambda: self.grid.labels()
        self.fa = ScheduleTable(self.nb, FA_COLUMNS, {"year": years_fn},
                                "Enter assets for the FIRST year with opening WDV, and for later years only new additions "
                                "or deletions - every asset's closing WDV is carried forward automatically as next "
                                "year's opening. Depreciation (WDV, income-tax rates): full rate on opening + additions "
                                "used 180 days or more - deletions, half rate on additions used less than 180 days. If "
                                "no schedule is entered at all, the ITR fixed-asset figure is used.", roll_forward=True)
        self.nb.add(self.fa, text=" C. Fixed assets ")
        self.inv = ScheduleTable(self.nb, INV_COLUMNS, {"year": years_fn, "kind": ["Non-current", "Current"]},
                                 "Investments (FDs, shares, LIC, NSC etc.). Rows here replace the ITR investment "
                                 "figure for that year.")
        self.nb.add(self.inv, text=" D. Investments ")
        self.ca = ScheduleTable(self.nb, CA_COLUMNS, {"year": years_fn, "category": CA_CATEGORIES},
                                "Breakup of current assets. Stock and debtor rows are checked against the ITR "
                                "totals (ITR figures stay locked); debtors over 6 months move to non-current. Loans & "
                                "advances / other current asset rows replace the ITR figure; deposits go to "
                                "non-current assets.")
        self.nb.add(self.ca, text=" E. Current assets ")

        res = ttk.Frame(self.nb, padding=6)
        self.nb.add(res, text=" F. Generate ")
        b = ttk.Frame(res)
        b.pack(fill="x")
        ttk.Button(b, text="GENERATE PROVISIONAL FINANCIALS", style="Accent.TButton",
                   command=self.generate).pack(side="left", ipady=6, ipadx=10)
        ttk.Button(b, text="SEND TO MODULE 2 (CC renewal / CMA)  >>", style="Accent.TButton",
                   command=self.send_to_cc).pack(side="left", ipady=6, ipadx=10, padx=8)
        self.out = tk.Text(res, wrap="word", font=("Consolas", 9), state="disabled")
        self.out.pack(fill="both", expand=True, pady=6)
        self.app.show_text(self.out, "1. Fill A (general & ratios), B (ITR figures) and, if available, the schedules "
                                     "C-E.\n2. Click GENERATE to get the provisional Balance Sheet, P&L, capital "
                                     "account, schedules, ITR reconciliation and compilation report.\n3. Click SEND TO "
                                     "MODULE 2 to assess the CC limit from these figures.\n\nTip: 'Load sample case' "
                                     "fills a dummy 2-year proprietor case.")

    # ---------------------------------------------------------------- data
    def _apply_template(self, *_):
        t = TEMPLATES.get(self.gform.vars["activity_type"].get())
        if t:
            self.gform.set(t)

    def case(self):
        return {"general": self.gform.get(), "years": self.grid.get(),
                "schedules": {"fixed_assets": list(self.fa.rows), "investments": list(self.inv.rows),
                              "current_assets": list(self.ca.rows)}}

    def set_case(self, c):
        g = dict(GENERAL_DEFAULTS)
        g.update(c.get("general", {}))
        at = g.get("activity_type")
        self.gform.vars["activity_type"].set(at)  # triggers template, then overwrite with saved values
        self.gform.set(g)
        self.grid.set(c.get("years") or [dict(YEAR_DEFAULT)])
        sch = c.get("schedules", {})
        self.fa.rows = list(sch.get("fixed_assets", []))
        self.inv.rows = list(sch.get("investments", []))
        self.ca.rows = list(sch.get("current_assets", []))
        for t in (self.fa, self.inv, self.ca):
            t.refresh()

    def load_sample(self):
        self.set_case(sample_case())
        self.app.status.set("Sample 44AD case loaded (dummy data).")

    def clear(self):
        if messagebox.askyesno("CMA Assist", "Clear all Module 4 data?"):
            self.set_case({"general": GENERAL_DEFAULTS, "years": [dict(YEAR_DEFAULT, fy="FY 2024-25")]})

    def save_case(self):
        try:
            c = self.case()
        except ValueError as e:
            return messagebox.showerror("CMA Assist", str(e))
        f = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("44AD case", "*.json")],
                                         initialfile=f"{c['general']['assessee_name']}_44AD_case.json")
        if f:
            with open(f, "w", encoding="utf-8") as fh:
                json.dump(c, fh, indent=2)

    def open_case(self):
        f = filedialog.askopenfilename(filetypes=[("44AD case", "*.json")])
        if f:
            with open(f, encoding="utf-8") as fh:
                self.set_case(json.load(fh))

    def import_json(self):
        f = filedialog.askopenfilename(title="Select ITR-4 JSON downloaded from the income-tax portal",
                                       filetypes=[("ITR JSON", "*.json")])
        if not f:
            return
        try:
            fy, vals, matched = parse_itr_json(f)
        except Exception as e:
            return messagebox.showerror("CMA Assist", f"Could not read the ITR JSON:\n{e}")
        n = int(self.grid.n.get())
        labels = [self.grid.vars[j]["fy"].get().strip() for j in range(MAX_YEARS)]
        if fy in labels[:n]:
            j = labels.index(fy)
        else:
            ans = simpledialog.askinteger("CMA Assist", f"Put {fy or 'this ITR'} into which year column (1-3)?",
                                          minvalue=1, maxvalue=3, initialvalue=min(n + 1, 3) if any(labels[:n]) else 1)
            if not ans:
                return
            j = ans - 1
            if j + 1 > n:
                self.grid.n.set(j + 1)
                self.grid.show_cols()
        keep = ("turnover_digital", "turnover_cash", "net_profit")
        vals = {k: v for k, v in vals.items() if k in keep}
        if not vals:
            return messagebox.showerror("CMA Assist", "No section 44AD turnover / presumptive income found in this "
                                                      "JSON. Please enter the figures manually.")
        if fy:
            vals["fy"] = fy
        self.grid.set_year(j, vals)
        manual = [k for k, _, sec, t in YEAR_FIELDS
                  if t == "num" and (sec == "ITR - financial particulars" or k in ("cc_interest", "tl_interest"))]
        self.grid.highlight(j, manual)
        self.nb.select(1)
        labels_map = {k: lbl for k, lbl, _, _ in YEAR_FIELDS}
        messagebox.showinfo(
            "CMA Assist",
            f"Imported into Year {j + 1} ({fy or 'year not found - enter the FY label'}):\n"
            + "\n".join(f"  - {labels_map[k]}: Rs. {v:,.2f} lakhs" for k, v in vals.items() if k != "fy")
            + "\n\nPlease fill the fields highlighted in YELLOW manually from the ITR financial particulars, "
              "bank statements and the assessee's information:\n"
            + "\n".join(f"  - {labels_map[k]}" for k in manual)
            + "\n\nOptional: opening stock / purchases (if known) and the cross-check figures.")

    # ---------------------------------------------------------------- actions
    def generate(self):
        try:
            case = self.case()
        except ValueError as e:
            return messagebox.showerror("CMA Assist", str(e))

        def work():
            r = run_44ad(case)
            folder = self.app.out_dir(safe_name(case["general"]["assessee_name"]))
            stamp = datetime.now().strftime("%Y%m%d_%H%M")
            x = write_44ad_excel(os.path.join(folder, f"Provisional_Financials_44AD_{stamp}.xlsx"), r)
            w = write_44ad_word(os.path.join(folder, f"Provisional_Financials_44AD_{stamp}.docx"), r)
            return r, folder, x, w

        def done(res):
            r, folder, x, w = res
            self.result = r
            lines = [f"{r['general']['assessee_name']} - provisional financials (Rs. lakhs)", ""]
            lines.append(f"{'':34}" + "".join(f"{l:>14}" for l in r["labels"]))
            rows = [("Turnover", "sales"), ("Gross profit", "gp"), ("Net profit (ITR)", "net_profit"),
                    ("Purchases (derived)", "purchases"), ("Depreciation", "depreciation"),
                    ("Opening capital", "opening_capital"), ("Drawings", "drawings"),
                    ("Closing capital", "closing_capital")]
            for lbl, k in rows:
                lines.append(f"{lbl:34}" + "".join(f"{y[k]:>14,.2f}" for y in r["years"]))
            ds = [derive(s) for s in r["statements"]]
            lines.append(f"{'Total assets':34}" + "".join(f"{d['total_assets']:>14,.2f}" for d in ds))
            lines.append(f"{'Current ratio':34}" + "".join(f"{fmt(d['current_ratio'], '{:.2f}'):>14}" for d in ds))
            lines.append(f"{'Balance sheet difference':34}" + "".join(f"{d['bs_difference']:>14,.2f}" for d in ds))
            lines += ["", "OBSERVATIONS:"] + [f"[{s}] {m}" for s, m in r["flags"]]
            lines += ["", "Files saved:", "  " + x, "  " + w,
                      "", "Next: click SEND TO MODULE 2 to assess the CC limit from these figures."]
            self.app.show_text(self.out, "\n".join(lines))
            self.app.status.set(f"Provisional financials generated in {folder}")
            if messagebox.askyesno("CMA Assist", "Provisional financials generated.\n\nOpen the output folder?"):
                open_path(folder)
        self.app.run_bg("Compiling provisional financials", work, done)

    def send_to_cc(self):
        try:
            self.result = run_44ad(self.case())
        except ValueError as e:
            return messagebox.showerror("CMA Assist", str(e))
        r = self.result
        a = self.app
        a.cc_labels = list(r["labels"])
        a.cc_stmts = [dict(s) for s in r["statements"]]
        a.cc_extraction = {"qualifications": [], "unmapped": [], "matched": [], "units": ["ITR u/s 44AD"], "ocr": []}
        a.cc_refresh()
        g = r["general"]
        draws = [y["drawings"] for y in r["years"] if y["drawings"] > 0]
        a.ccform.set({"borrower_name": g["assessee_name"], "constitution": g["constitution"],
                      "activity": g["activity"], "method": "Auto",
                      "drawings": round(sum(draws) / len(draws), 2) if draws else 0})
        a.cc_info.set(f"Loaded provisional financials compiled from ITR u/s 44AD ({', '.join(r['labels'])}). "
                      "Enter the proposal details on the right and click STEP 4.")
        a.nb.select(1)
        a.status.set("Module 4 figures sent to CC Renewal.")
