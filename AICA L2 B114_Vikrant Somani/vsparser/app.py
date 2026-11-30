"""Desktop UI (Tkinter - ships with Python on Windows, so no extra install)."""
import os
import sys
import tkinter as tk
from tkinter import filedialog, messagebox, simpledialog, ttk
from tkinter.scrolledtext import ScrolledText

from . import __version__, config, extract_text, tally
from .session import INV_FIELDS, Session
from .utils import money, parse_amount

COLORS = {"error": "#F8CBAD", "warn": "#FFE699", "ok": "#C6E0B4", "new": "#FFFFFF", "approved": "#9BC2E6",
          "info": "#DDEBF7"}
FIELD_TIPS = {"supplier_name": "Name of the seller as printed on the invoice.",
              "supplier_gstin": "Seller's 15-character GSTIN. Red/yellow means it failed the check-digit test.",
              "buyer_name": "Who the invoice is billed to.", "buyer_gstin": "Should match your client's GSTIN, else ITC may be at risk.",
              "invoice_no": "Supplier's invoice number (used to spot duplicates).", "invoice_date": "Type as YYYY-MM-DD, e.g. 2025-10-06.",
              "place_of_supply": "Two-digit state code, e.g. 27 = Maharashtra. Decides CGST+SGST vs IGST.",
              "taxable_value": "Amount before GST.", "cgst": "Central GST amount.", "sgst": "State GST amount (same as CGST).",
              "igst": "Integrated GST - only for inter-state supplies.", "cess": "Cess amount, if any.",
              "round_off": "Round-off shown on the invoice (can be negative).", "total": "Final invoice amount payable."}
FIELD_LABELS = {"supplier_name": "Supplier name", "supplier_gstin": "Supplier GSTIN", "buyer_name": "Buyer name",
                "buyer_gstin": "Buyer GSTIN", "invoice_no": "Invoice no.", "invoice_date": "Invoice date (YYYY-MM-DD)",
                "place_of_supply": "Place of supply (state code)", "taxable_value": "Taxable value", "cgst": "CGST",
                "sgst": "SGST", "igst": "IGST", "cess": "Cess", "round_off": "Round off", "total": "Invoice total"}


class Tip:
    """One-line hover help for any widget."""
    def __init__(self, w, text):
        self.w, self.text, self.tw, self.job = w, text, None, None
        w.bind("<Enter>", self._enter, add="+")
        w.bind("<Leave>", self._leave, add="+")
        w.bind("<ButtonPress>", self._leave, add="+")

    def _enter(self, e):
        self._leave()
        self.job = self.w.after(350, lambda: self._show(e))

    def _show(self, e):
        try:
            self.tw = tk.Toplevel(self.w)
            self.tw.wm_overrideredirect(True)
            self.tw.wm_geometry(f"+{e.x_root + 14}+{e.y_root + 18}")
            tk.Label(self.tw, text=self.text, background="#FFFBD6", relief="solid", borderwidth=1,
                     font=("Segoe UI", 9), padx=6, pady=2, wraplength=420, justify="left").pack()
        except Exception:
            self.tw = None

    def _leave(self, e=None):
        if self.job:
            try:
                self.w.after_cancel(self.job)
            except Exception:
                pass
            self.job = None
        if self.tw:
            try:
                self.tw.destroy()
            except Exception:
                pass
            self.tw = None


def tip(widget, text):
    Tip(widget, text)
    return widget


class WS:
    """Widgets and state of one workspace tab (Invoices or Bank statements)."""
    cur_id = None
    page_no = 0
    img = None


def filterable(cb, get_values):
    def on_key(e):
        if e.keysym in ("Up", "Down", "Return", "Tab", "Escape", "Left", "Right"):
            return
        t, vals = cb.get().lower(), get_values()
        cb["values"] = [v for v in vals if t in v.lower()][:300] if t else vals
    cb.bind("<KeyRelease>", on_key)


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.title(f"VS Invoice & Bank Parser {__version__}")
        self.geometry("1320x820")
        self.minsize(1000, 640)
        try:
            self.state("zoomed")  # Windows: start maximised so no buttons fall off-screen
        except Exception:
            pass
        self.ses = None
        self.W = {"invoice": WS(), "bank": WS()}
        self.kind = "invoice"
        self._build_top()
        self.nb = ttk.Notebook(self)
        self.nb.pack(fill="both", expand=True, padx=6, pady=4)
        self.tab_inv = self._build_workspace("invoice")
        self.tab_bank = self._build_workspace("bank")
        self._build_masters()
        self._build_export()
        self._build_settings()
        self.nb.bind("<<NotebookTabChanged>>", self._tab_changed)
        self.status = tk.StringVar(value="Ready")
        ttk.Label(self, textvariable=self.status, relief="sunken", anchor="w").pack(fill="x", side="bottom")
        clients = config.list_clients()
        self.cmb_client["values"] = clients
        if clients:
            self.cmb_client.set(clients[0])
            self.load_client(clients[0])
        else:
            self.after(300, self.new_client)

    # ================================================================ helpers
    @property
    def ws(self):
        return self.W[self.kind]

    canvas = property(lambda self: self.ws.canvas)
    lbl_page = property(lambda self: self.ws.lbl_page)
    lbl_doc = property(lambda self: self.ws.lbl_doc)
    tv_issues = property(lambda self: self.ws.tv_issues)
    tv_inbox = property(lambda self: self.ws.tv)

    @property
    def cur_id(self):
        return self.ws.cur_id

    @cur_id.setter
    def cur_id(self, v):
        self.ws.cur_id = v

    @property
    def page_no(self):
        return self.ws.page_no

    @page_no.setter
    def page_no(self, v):
        self.ws.page_no = v

    def _tab_changed(self, e=None):
        cur = self.nb.select()
        if cur == str(self.tab_inv):
            self.kind = "invoice"
        elif cur == str(self.tab_bank):
            self.kind = "bank"

    def say(self, msg):
        self.status.set(msg)
        self.update_idletasks()

    def guard(self, fn):
        def run(*a, **k):
            try:
                return fn(*a, **k)
            except Exception as e:
                messagebox.showerror("Error", f"{e}")
                self.say(f"Error: {e}")
        return run

    def need_client(self):
        if not self.ses:
            messagebox.showinfo("Client", "Create or choose a client first.")
            return False
        return True

    def ledger_names(self):
        return [l["name"] for l in self.ses.db.ledgers()] if self.ses else []

    # ================================================================ top bar
    def _build_top(self):
        f = ttk.Frame(self)
        f.pack(fill="x", padx=6, pady=4)
        ttk.Label(f, text="Client:").pack(side="left")
        self.cmb_client = tip(ttk.Combobox(f, state="readonly", width=34), "Pick the client you are working for. Each client has separate files, ledgers and settings.")
        self.cmb_client.pack(side="left", padx=4)
        self.cmb_client.bind("<<ComboboxSelected>>", lambda e: self.load_client(self.cmb_client.get()))
        tip(ttk.Button(f, text="New client…", command=self.guard(self.new_client)), "Add a new client (then fill its GSTIN and year in Settings).").pack(side="left", padx=2)
        tip(ttk.Button(f, text="Rename client…", command=self.guard(self.rename_client)), "Change this client's name in the list (its data moves with it).").pack(side="left", padx=2)
        tip(ttk.Button(f, text="Delete client…", command=self.guard(self.delete_client)), "Permanently remove this client's data from the tool (your original files are not touched).").pack(side="left", padx=2)
        tip(ttk.Button(f, text="Audit log", command=self.guard(self.show_audit)), "See who/what did what, and when, for this client.").pack(side="left", padx=2)
        tip(ttk.Button(f, text="Open data folder", command=self.guard(self.open_folder)), "Open the folder where this client's data is stored.").pack(side="left", padx=2)
        self.lbl_mode = ttk.Label(f, text="")
        self.lbl_mode.pack(side="right")
        tip(self.lbl_mode, "OFF = nothing leaves your computer. Change in Settings.")

    def new_client(self):
        name = simpledialog.askstring("New client", "Client name (becomes the folder name):", parent=self)
        if not name:
            return
        s = config.load_client(name)
        s["name"] = name
        config.save_client(name, s)
        self.cmb_client["values"] = config.list_clients()
        self.cmb_client.set(name)
        self.load_client(name)
        self.nb.select(self.tab_settings)
        messagebox.showinfo("New client", "Enter this client's GSTIN, financial year and Tally details in Settings.")

    def _close_current(self):
        if self.ses:
            try:
                self.ses.db.cx.close()
            except Exception:
                pass
        self.ses = None

    def _reload_clients(self, select=None):
        clients = config.list_clients()
        self.cmb_client["values"] = clients
        pick = select if select in clients else (clients[0] if clients else "")
        if pick:
            self.cmb_client.set(pick)
            self.load_client(pick)
        else:
            self.cmb_client.set("")
            self.clear_review()
            self.refresh_inbox()
            self.new_client()

    def rename_client(self):
        if not self.need_client():
            return
        old = self.ses.client
        new = simpledialog.askstring("Rename client", f"New name for '{old}':", initialvalue=old, parent=self)
        if not new or new.strip() == old:
            return
        self._close_current()
        try:
            name = config.rename_client(old, new.strip())
        except Exception as e:
            self._reload_clients(old)
            raise e
        self._reload_clients(name)
        self.say(f"Renamed '{old}' to '{name}'")

    def delete_client(self):
        if not self.need_client():
            return
        name = self.ses.client
        if not messagebox.askyesno("Delete client", f"Permanently delete '{name}' from this tool?\n\nThis removes its list of files, approvals, "
                                   "learned mappings, settings and audit log. Your original invoice/statement files are NOT touched. "
                                   "This cannot be undone."):
            return
        typed = simpledialog.askstring("Delete client", f"To confirm, type the client name exactly:\n{name}", parent=self)
        if typed != name:
            messagebox.showinfo("Delete client", "Name did not match - nothing was deleted.")
            return
        self._close_current()
        try:
            config.delete_client(name)
        except Exception as e:
            self._reload_clients(name)
            raise e
        self._reload_clients()
        self.say(f"Deleted client '{name}'")

    def open_folder(self):
        if not self.need_client():
            return
        p = self.ses.folder
        if sys.platform.startswith("win"):
            os.startfile(p)
        else:
            messagebox.showinfo("Data folder", p)

    def show_audit(self):
        if not self.need_client():
            return
        import datetime as dt
        w = tk.Toplevel(self)
        w.title("Audit log")
        w.geometry("900x420")
        t = ScrolledText(w)
        t.pack(fill="both", expand=True)
        for a in self.ses.db.audit(500):
            t.insert("end", f"{dt.datetime.fromtimestamp(a['ts']):%Y-%m-%d %H:%M:%S}  {a['action']:<16} {a['detail']}\n")
        t.configure(state="disabled")

    def load_client(self, name):
        self.ses = Session(name)
        self.ses.confirm_send = self.confirm_send
        self.cur_id = None
        self.refresh_all()
        self.say(f"Client '{name}' loaded - data in {self.ses.folder}")

    def refresh_all(self):
        self.refresh_inbox()
        self.refresh_masters()
        self.load_settings_form()
        self.clear_review()
        self.update_mode_label()
        self.load_split_ui()

    def update_mode_label(self):
        g = self.ses.g
        m = g.get("llm_mode", "off")
        lock = " (client locked: no cloud)" if (m == "cloud" and self.ses.s.get("never_cloud")) else ""
        self.lbl_mode.configure(text={"off": "LLM: OFF - fully local", "local": "LLM: local model",
                                      "cloud": "LLM: cloud (masked text only)"}[m] + lock)

    # ---- privacy: show the masked text and ask before anything is sent to a cloud model
    def confirm_send(self, masked, summary):
        w = tk.Toplevel(self)
        w.title("Review what will be sent to the cloud LLM")
        w.geometry("820x560")
        w.transient(self)
        w.grab_set()
        ttk.Label(w, text="Only the text below is sent. Masked items: " + (", ".join(f"{k} x{v}" for k, v in summary.items()) or "none"),
                  wraplength=780).pack(anchor="w", padx=8, pady=6)
        t = ScrolledText(w)
        t.pack(fill="both", expand=True, padx=8)
        t.insert("1.0", masked)
        t.configure(state="disabled")
        res = {"ok": False}
        bar = ttk.Frame(w)
        bar.pack(fill="x", pady=8)
        ttk.Button(bar, text="Send", command=lambda: (res.update(ok=True), w.destroy())).pack(side="right", padx=8)
        ttk.Button(bar, text="Don't send", command=w.destroy).pack(side="right")
        self.wait_window(w)
        return res["ok"]

    # ================================================================ INVOICES / BANK workspaces
    HELP = {"invoice": "1 Add invoices  >  2 Fix red/yellow rows  >  3 Approve  >  4 Export tab",
            "bank": "1 Add bank statements  >  2 Pick a ledger for yellow rows  >  3 Approve  >  4 Export tab"}

    def _build_workspace(self, kind):
        ws = self.W[kind]
        inv = kind == "invoice"
        tab = ttk.Frame(self.nb)
        self.nb.add(tab, text=" Invoices " if inv else " Bank statements ")
        ttk.Label(tab, text=self.HELP[kind], foreground="#1F4E79", font=("Segoe UI", 10, "bold")).pack(anchor="w", padx=6, pady=(4, 0))
        bar = ttk.Frame(tab)
        bar.pack(fill="x", pady=4)
        word = "invoices" if inv else "bank statements"
        buttons = (
            (f"Add {word}…", lambda k=kind: self.add_files(k), f"Pick {word} (PDF, photo/scan, " + ("" if inv else "CSV, Excel, ") + "…); they are read automatically."),
            ("Add folder…", lambda k=kind: self.add_folder(k), f"Pick a whole folder of {word} - every file inside is read."),
            ("Re-read selected", lambda k=kind: self.process_docs(k, selected=True), "Read the highlighted rows again (discards your edits and approval on them)."),
            ("Remove selected", self.remove_selected, "Take the highlighted rows off this list (the files on your disk are not touched)."),
        )
        for txt, cmd, h in buttons:
            tip(ttk.Button(bar, text=txt, command=self.guard(cmd)), h).pack(side="left", padx=3)
        ws.lbl_counts = ttk.Label(bar, text="")
        ws.lbl_counts.pack(side="right")
        tip(ws.lbl_counts, "approved = ready to export | ok = looks fine | warnings = please look | errors = must fix")
        # list
        cols = ("file", "status", "party", "number", "total", "approved") if inv else ("file", "status", "party", "number", "total", "approved")
        ws.tv = ttk.Treeview(tab, columns=cols, show="headings", selectmode="extended", height=5)
        heads = ((("file", 230, "File"), ("status", 70, "Status"), ("party", 240, "Supplier"), ("number", 130, "Invoice no."),
                  ("total", 110, "Total"), ("approved", 70, "Approved")) if inv else
                 (("file", 230, "File"), ("status", 70, "Status"), ("party", 240, "Bank / account"), ("number", 100, "Rows"),
                  ("total", 120, "Closing balance"), ("approved", 70, "Approved")))
        for c, w, t in heads:
            ws.tv.heading(c, text=t)
            ws.tv.column(c, width=w, anchor="e" if c == "total" else "w")
        for k, v in COLORS.items():
            ws.tv.tag_configure(k, background=v)
        ws.tv.pack(fill="x")
        tip(ws.tv, "Double-click a row to open it below. Colours: red = error, yellow = check, green = ok, blue = approved.")
        ws.tv.bind("<Double-1>", lambda e, k=kind: self.guard(self.open_selected)())
        ws.tv.bind("<<TreeviewSelect>>", lambda e, k=kind: self._row_selected(k))
        # review area
        pw = ttk.PanedWindow(tab, orient="horizontal")
        pw.pack(fill="both", expand=True, pady=4)
        left = ttk.Frame(pw)
        pw.add(left, weight=2)
        nav = ttk.Frame(left)
        nav.pack(fill="x")
        tip(ttk.Button(nav, text="◀", width=3, command=lambda k=kind: self.turn_page(-1, k)), "Previous page of the document.").pack(side="left")
        ws.lbl_page = ttk.Label(nav, text="no document")
        ws.lbl_page.pack(side="left", padx=6)
        tip(ttk.Button(nav, text="▶", width=3, command=lambda k=kind: self.turn_page(1, k)), "Next page of the document.").pack(side="left")
        ws.canvas = tk.Canvas(left, width=420, height=400, bg="#777")
        ws.canvas.pack(fill="both", expand=True)
        right = ttk.Frame(pw)
        pw.add(right, weight=3)
        ws.lbl_doc = ttk.Label(right, text="Select a row above to check it", font=("Segoe UI", 11, "bold"))
        ws.lbl_doc.pack(anchor="w", padx=6, pady=2)
        ws.bar = ttk.Frame(right)
        ws.bar.pack(side="bottom", fill="x", padx=6, pady=4)
        ws.tv_issues = ttk.Treeview(right, columns=("lvl", "msg"), show="headings", height=4)
        ws.tv_issues.heading("lvl", text="Level")
        ws.tv_issues.heading("msg", text="Finding (what the tool found)")
        ws.tv_issues.column("lvl", width=60, stretch=False)
        ws.tv_issues.column("msg", width=600)
        for k, v in COLORS.items():
            ws.tv_issues.tag_configure(k, background=v)
        ws.tv_issues.pack(side="bottom", fill="x", padx=6, pady=4)
        tip(ws.tv_issues, "Red = must fix before approving. Yellow = please look. Blue = for your information.")
        panel = ttk.Frame(right)
        panel.pack(fill="both", expand=True)
        if inv:
            self.inv_frame = panel
            self.bank_frame = ttk.Frame(self)  # unused placeholder
            self._build_invoice_panel()
        else:
            self.bank_frame = panel
            self._build_bank_panel()
        if inv:
            self.inv_frame.pack_forget()
        else:
            self.bank_frame.pack_forget()
        return tab

    def _row_selected(self, kind):
        ids = [int(i) for i in self.W[kind].tv.selection()]
        if len(ids) == 1:
            self.kind = kind
            self.load_review(ids[0])

    def refresh_inbox(self):
        for kind in ("invoice", "bank"):
            tv = self.W[kind].tv
            for r in tv.get_children():
                tv.delete(r)
        if not self.ses:
            return
        n = {k: {"ok": 0, "warn": 0, "error": 0, "approved": 0} for k in ("invoice", "bank")}
        for d in self.ses.db.list_docs():
            k = d["kind"]
            if k not in n:
                continue
            x = d["data"] or {}
            if k == "invoice":
                party, num, tot = x.get("supplier_name") or "", x.get("invoice_no") or "", x.get("total")
            else:
                party, num, tot = f"{x.get('bank', '')} {x.get('account_no', '')}", f"{len(x.get('txns', []))}", x.get("closing")
            tag = "approved" if d["approved"] else d["status"]
            if d["approved"]:
                n[k]["approved"] += 1
            elif d["status"] in n[k]:
                n[k][d["status"]] += 1
            self.W[k].tv.insert("", "end", iid=str(d["id"]), tags=(tag,), values=(
                d["name"], d["status"], party, num, money(tot) if tot is not None else "", "yes" if d["approved"] else ""))
        for k in n:
            c = n[k]
            self.W[k].lbl_counts.configure(text=f"approved {c['approved']}  |  ok {c['ok']}  |  warnings {c['warn']}  |  errors {c['error']}")
        cur = self.ws.cur_id
        if cur and self.W[self.kind].tv.exists(str(cur)):
            self.W[self.kind].tv.selection_set(str(cur))

    def selected_ids(self):
        return [int(i) for i in self.ws.tv.selection()]

    def add_files(self, kind):
        if not self.need_client():
            return
        self.kind = kind
        ft = [("Documents", "*.pdf *.png *.jpg *.jpeg *.tif *.tiff" + ("" if kind == "invoice" else " *.csv *.xlsx")), ("All", "*.*")]
        ps = filedialog.askopenfilenames(title="Invoices" if kind == "invoice" else "Bank statements", filetypes=ft)
        if ps:
            ids = self.ses.add_files(ps)
            self.process_docs(kind, ids=ids)

    def add_folder(self, kind):
        if not self.need_client():
            return
        self.kind = kind
        p = filedialog.askdirectory(title="Folder of invoices" if kind == "invoice" else "Folder of bank statements")
        if p:
            ids = self.ses.add_files([p])
            self.process_docs(kind, ids=ids)

    def process_docs(self, kind, ids=None, selected=False):
        if not self.need_client():
            return
        if selected:
            ids = self.selected_ids()
            if not ids:
                messagebox.showinfo("Re-read", "Select one or more rows first.")
                return
            if not messagebox.askyesno("Re-read", "This discards edits and approval on the selected rows. Continue?"):
                return
        ids = ids or []
        if not selected:  # files already read keep their edits and approval
            ids = [i for i in ids if self.ses.db.get_doc(i)["status"] == "new"]
        for k, i in enumerate(ids, 1):
            self.say(f"Reading {k}/{len(ids)} …")
            self.ses.process(i, force_kind=kind)
            self.refresh_inbox()
        self.say(f"Read {len(ids)} file(s)")
        if len(ids) == 1:
            self.load_review(ids[0])

    def open_selected(self):
        ids = self.selected_ids()
        if ids:
            self.load_review(ids[0])

    def remove_selected(self):
        ids = self.selected_ids()
        if ids and messagebox.askyesno("Remove", f"Remove {len(ids)} row(s) from this client's list? (files on disk are untouched)"):
            for i in ids:
                self.ses.db.delete_doc(i)
            self.clear_review(self.kind)
            self.refresh_inbox()

    def _build_invoice_panel(self):
        f = self.inv_frame
        form = ttk.Frame(f)
        form.pack(fill="x", padx=6)
        self.vars, self.entries = {}, {}
        for i, k in enumerate(INV_FIELDS):
            r, c = divmod(i, 2)
            ttk.Label(form, text=FIELD_LABELS[k]).grid(row=r, column=c * 2, sticky="w", padx=4, pady=2)
            v = tk.StringVar()
            e = tk.Entry(form, textvariable=v, width=30)
            e.grid(row=r, column=c * 2 + 1, sticky="we", padx=4, pady=2)
            tip(e, FIELD_TIPS.get(k, "Correct this if it was read wrongly, then press Save & re-check."))
            self.vars[k], self.entries[k] = v, e
        r = len(INV_FIELDS) // 2 + 1
        ttk.Label(form, text="Tally supplier ledger").grid(row=r, column=0, sticky="w", padx=4, pady=4)
        self.cmb_party = tip(ttk.Combobox(form, width=40), "The supplier's ledger in Tally. Start typing to search your Tally ledger list.")
        self.cmb_party.grid(row=r, column=1, columnspan=2, sticky="we", padx=4)
        filterable(self.cmb_party, self.ledger_names)
        tip(ttk.Button(form, text="Suggestions", command=self.guard(self.show_party_suggestions)), "Show the closest matching ledgers from Tally.").grid(row=r, column=3, sticky="w")
        ttk.Label(form, text="Purchase / expense ledger").grid(row=r + 1, column=0, sticky="w", padx=4, pady=2)
        self.cmb_purchase = tip(ttk.Combobox(form, width=40), "Where the expense goes, e.g. Purchases or Freight Inward. Remembered for this supplier next time.")
        self.cmb_purchase.grid(row=r + 1, column=1, columnspan=2, sticky="we", padx=4)
        filterable(self.cmb_purchase, self.ledger_names)
        self.lbl_how = ttk.Label(form, text="")
        self.lbl_how.grid(row=r + 2, column=0, columnspan=4, sticky="w", padx=4)
        ttk.Label(f, text="Line items").pack(anchor="w", padx=6)
        self.tv_lines = ttk.Treeview(f, columns=("desc", "hsn", "qty", "rate", "taxable", "gst"), show="headings", height=3)
        for c, w, t in (("desc", 260, "Description"), ("hsn", 70, "HSN/SAC"), ("qty", 60, "Qty"), ("rate", 80, "Rate"),
                        ("taxable", 100, "Taxable"), ("gst", 60, "GST %")):
            self.tv_lines.heading(c, text=t)
            self.tv_lines.column(c, width=w)
        self.tv_lines.pack(fill="x", padx=6, pady=3)
        bar = self.W["invoice"].bar
        tip(ttk.Button(bar, text="Save & re-check", command=self.guard(self.save_invoice)), "Save your corrections and run all the checks again.").pack(side="left", padx=2)
        self.btn_approve_inv = tip(ttk.Button(bar, text="Approve", command=self.guard(self.toggle_approve)), "Mark this invoice as correct - only approved invoices are exported.")
        self.btn_approve_inv.pack(side="left", padx=2)
        tip(ttk.Button(bar, text="Show what an LLM would see", command=self.guard(self.show_masked)), "Preview the privacy-masked text (PAN, GSTIN, etc. hidden) - only used if you switch the LLM on.").pack(side="left", padx=2)
        tip(ttk.Button(bar, text="Next needing review ▶", command=self.guard(self.next_review)), "Jump to the next invoice that still has errors or warnings.").pack(side="right", padx=2)

    def _build_bank_panel(self):
        f = self.bank_frame
        hd = ttk.Frame(f)
        hd.pack(fill="x", padx=6)
        self.bvars = {}
        for i, (k, t) in enumerate((("bank", "Bank"), ("account_no", "Account no."), ("opening", "Opening balance"),
                                    ("closing", "Closing balance"))):
            ttk.Label(hd, text=t).grid(row=i // 2, column=(i % 2) * 2, sticky="w", padx=4, pady=2)
            v = tk.StringVar()
            tk.Entry(hd, textvariable=v, width=24).grid(row=i // 2, column=(i % 2) * 2 + 1, padx=4)
            self.bvars[k] = v
        ttk.Label(hd, text="Tally bank ledger").grid(row=2, column=0, sticky="w", padx=4, pady=2)
        self.cmb_bank = tip(ttk.Combobox(hd, width=40), "The bank account's ledger in Tally, e.g. ICICI Bank Current A/c.")
        self.cmb_bank.grid(row=2, column=1, columnspan=3, sticky="we", padx=4)
        filterable(self.cmb_bank, self.ledger_names)
        cols = ("n", "date", "narr", "dr", "cr", "bal", "type", "ledger")
        self.tv_bank = ttk.Treeview(f, columns=cols, show="headings", selectmode="extended", height=10)
        for c, w, t in (("n", 35, "#"), ("date", 80, "Date"), ("narr", 270, "Narration"), ("dr", 85, "Debit"), ("cr", 85, "Credit"),
                        ("bal", 95, "Balance"), ("type", 65, "Voucher"), ("ledger", 170, "Tally ledger")):
            self.tv_bank.heading(c, text=t)
            self.tv_bank.column(c, width=w, anchor="e" if c in ("dr", "cr", "bal") else "w")
        self.tv_bank.tag_configure("none", background=COLORS["warn"])
        self.tv_bank.pack(fill="both", expand=True, padx=6, pady=4)
        self.tv_bank.bind("<Double-1>", lambda e: self.guard(self.edit_txn_ledger)())
        tip(self.tv_bank, "Yellow rows have no ledger yet. Select rows (Ctrl/Shift-click) and double-click to choose one.")
        bar = self.W["bank"].bar
        tip(ttk.Button(bar, text="Set ledger for selected rows…", command=self.guard(self.edit_txn_ledger)), "Choose the Tally ledger for the highlighted transactions (it is remembered for next time).").pack(side="left", padx=2)
        tip(ttk.Button(bar, text="Save header & re-check", command=self.guard(self.save_bank)), "Save bank name, account and balances, then re-run the balance checks.").pack(side="left", padx=2)
        self.btn_approve_bank = tip(ttk.Button(bar, text="Approve", command=self.guard(self.toggle_approve)), "Mark this statement as correct - only approved statements are exported.")
        self.btn_approve_bank.pack(side="left", padx=2)
        tip(ttk.Button(bar, text="Next needing review ▶", command=self.guard(self.next_review)), "Jump to the next statement that still has errors or warnings.").pack(side="right", padx=2)

    def clear_review(self, kind=None):
        """Empty the review pane of one tab (or both when kind is None)."""
        for k in ([kind] if kind else ["invoice", "bank"]):
            w = self.W[k]
            (self.inv_frame if k == "invoice" else self.bank_frame).pack_forget()
            w.cur_id = None
            w.lbl_doc.configure(text="Select a row above to check it")
            w.lbl_page.configure(text="no document")
            w.canvas.delete("all")
            for r in w.tv_issues.get_children():
                w.tv_issues.delete(r)

    def load_review(self, doc_id):
        d = self.ses.db.get_doc(doc_id)
        if d["kind"] in self.W:
            self.kind = d["kind"]
        self.cur_id = doc_id
        self.page_no = 0
        self.show_page()
        self.inv_frame.pack_forget()
        self.bank_frame.pack_forget()
        x = d["data"] or {}
        self.lbl_doc.configure(text=f"{d['name']}   [{d['kind']} · {d['status']}{' · APPROVED' if d['approved'] else ''}]")
        if d["kind"] == "invoice":
            self.inv_frame.pack(fill="both", expand=True)
            bad = {i["field"] for i in d["issues"] if i["level"] in ("error", "warn")}
            err = {i["field"] for i in d["issues"] if i["level"] == "error"}
            for k in INV_FIELDS:
                v = x.get(k)
                self.vars[k].set("" if v is None else (f"{v:.2f}" if isinstance(v, float) else str(v)))
                self.entries[k].configure(bg="#F8CBAD" if k in err else "#FFE699" if k in bad else "white")
            self.cmb_party.set(x.get("party_ledger") or "")
            self.cmb_party["values"] = self.ledger_names()
            self.cmb_purchase.set(x.get("purchase_ledger") or "")
            self.cmb_purchase["values"] = self.ledger_names()
            how = x.get("party_how")
            self.lbl_how.configure(text=f"Supplier ledger matched by: {how}" if x.get("party_ledger") else
                                   "No ledger matched yet - pick one (or tick 'create missing ledgers' at export).")
            for r in self.tv_lines.get_children():
                self.tv_lines.delete(r)
            for ln in x.get("lines") or []:
                self.tv_lines.insert("", "end", values=(ln.get("desc"), ln.get("hsn"), ln.get("qty"), ln.get("rate"),
                                                         ln.get("taxable"), ln.get("gst_rate")))
            self.btn_approve_inv.configure(text="Unapprove" if d["approved"] else "Approve")
        elif d["kind"] == "bank":
            self.bank_frame.pack(fill="both", expand=True)
            for k in ("bank", "account_no", "opening", "closing"):
                v = x.get(k)
                self.bvars[k].set("" if v is None else str(v))
            self.cmb_bank.set(x.get("bank_ledger") or "")
            self.cmb_bank["values"] = self.ledger_names()
            self.fill_bank(x)
            self.btn_approve_bank.configure(text="Unapprove" if d["approved"] else "Approve")
        for r in self.tv_issues.get_children():
            self.tv_issues.delete(r)
        for i in sorted(d["issues"], key=lambda i: {"error": 0, "warn": 1, "info": 2}[i["level"]]):
            self.tv_issues.insert("", "end", tags=(i["level"],), values=(i["level"].upper(), i["msg"]))

    def fill_bank(self, x):
        for r in self.tv_bank.get_children():
            self.tv_bank.delete(r)
        for n, t in enumerate(x.get("txns", [])):
            self.tv_bank.insert("", "end", iid=str(n), tags=("" if t.get("ledger") else "none",), values=(
                n + 1, t.get("date"), t.get("narration"), money(t["debit"]) if t.get("debit") else "",
                money(t["credit"]) if t.get("credit") else "", money(t["balance"]) if t.get("balance") is not None else "",
                t.get("vtype"), t.get("ledger")))

    # ---- page viewer
    def show_page(self):
        self.canvas.delete("all")
        d = self.ses.db.get_doc(self.cur_id)
        try:
            from PIL import ImageTk
            n = extract_text.page_count(d["path"], self.ses.s.get("pdf_passwords", []))
            if n == 0:
                self.lbl_page.configure(text="(no preview for this file type)")
                return
            self.page_no = max(0, min(self.page_no, n - 1))
            im = extract_text.render_page(d["path"], self.page_no, 100, self.ses.s.get("pdf_passwords", []))
            w = max(420, self.canvas.winfo_width() or 480)
            im = im.resize((w, int(im.height * w / im.width)))
            self.ws.img = ImageTk.PhotoImage(im)
            self.canvas.create_image(0, 0, anchor="nw", image=self.ws.img)
            self.canvas.configure(scrollregion=(0, 0, im.width, im.height))
            self.lbl_page.configure(text=f"page {self.page_no + 1} / {n}")
        except Exception as e:
            self.lbl_page.configure(text=f"preview unavailable: {e}")

    def turn_page(self, step, kind=None):
        if kind:
            self.kind = kind
        if self.cur_id:
            self.page_no += step
            self.show_page()

    # ---- actions
    def collect_invoice_fields(self):
        return {k: self.vars[k].get().strip() for k in INV_FIELDS}

    def save_invoice(self):
        if not self.cur_id:
            return
        fields = self.collect_invoice_fields()
        d = self.ses.update_invoice(self.cur_id, fields)
        data = d["data"]
        data["party_ledger"] = self.cmb_party.get().strip()
        data["purchase_ledger"] = self.cmb_purchase.get().strip()
        data["party_how"] = "manual" if data["party_ledger"] else None
        self.ses.db.save_doc(self.cur_id, data=data)
        self.refresh_inbox()
        self.load_review(self.cur_id)
        self.say("Saved and re-checked")

    def save_bank(self):
        if not self.cur_id:
            return
        d = self.ses.db.get_doc(self.cur_id)
        st = d["data"]
        st["bank_ledger"] = self.cmb_bank.get().strip()
        self.ses.db.save_doc(self.cur_id, data=st)
        self.ses.update_bank(self.cur_id, {k: self.bvars[k].get().strip() for k in ("bank", "account_no", "opening", "closing")})
        self.refresh_inbox()
        self.load_review(self.cur_id)
        self.say("Saved and re-checked")

    def toggle_approve(self):
        if not self.cur_id:
            return
        d = self.ses.db.get_doc(self.cur_id)
        if d["approved"]:
            self.ses.approve(self.cur_id, False)
        else:
            if d["kind"] == "invoice":
                self.save_invoice()
                d = self.ses.db.get_doc(self.cur_id)
            elif d["kind"] == "bank":
                self.save_bank()
                d = self.ses.db.get_doc(self.cur_id)
            if d["status"] == "error" and not messagebox.askyesno(
                    "Approve with errors?", "This document still has validation ERRORS (see the Checks list). Approve anyway?"):
                return
            self.ses.approve(self.cur_id, True)
        self.refresh_inbox()
        self.load_review(self.cur_id)

    def next_review(self):
        ids = [d["id"] for d in self.ses.db.list_docs(self.kind) if not d["approved"] and d["status"] in ("error", "warn", "ok")]
        ids = sorted(ids, key=lambda i: ({"error": 0, "warn": 1, "ok": 2}[self.ses.db.get_doc(i)["status"]], i))
        if self.cur_id in ids:
            ids.remove(self.cur_id)
        if ids:
            self.load_review(ids[0])
        else:
            messagebox.showinfo("Review", "Nothing left to review.")

    def show_party_suggestions(self):
        d = self.ses.db.get_doc(self.cur_id)
        sug = self.ses.mapper.suggest(self.vars["supplier_name"].get(), self.vars["supplier_gstin"].get(), top=8)
        if not sug:
            messagebox.showinfo("Suggestions", "No similar ledger in the Tally list. Sync ledgers first, or create the party at export.")
            return
        pick = simpledialog.askstring("Suggestions", "Closest ledgers:\n" + "\n".join(f"{n}   ({s:.0%})" for n, s in sug) +
                                      "\n\nType the exact name to use:", initialvalue=sug[0][0], parent=self)
        if pick:
            self.cmb_party.set(pick)

    def show_masked(self):
        masked, summ = self.ses.preview_masked(self.cur_id)
        w = tk.Toplevel(self)
        w.title("What an LLM would see (after masking)")
        w.geometry("760x520")
        ttk.Label(w, text="Masked: " + (", ".join(f"{k} x{v}" for k, v in summ.items()) or "nothing found")).pack(anchor="w", padx=8, pady=4)
        t = ScrolledText(w)
        t.pack(fill="both", expand=True, padx=8, pady=4)
        t.insert("1.0", masked)
        t.configure(state="disabled")

    def edit_txn_ledger(self):
        sel = [int(i) for i in self.tv_bank.selection()]
        if not sel:
            messagebox.showinfo("Ledger", "Select one or more transaction rows first.")
            return
        w = tk.Toplevel(self)
        w.title("Set Tally ledger")
        w.transient(self)
        w.grab_set()
        ttk.Label(w, text=f"{len(sel)} row(s) selected").grid(row=0, column=0, columnspan=2, padx=8, pady=6, sticky="w")
        ttk.Label(w, text="Ledger").grid(row=1, column=0, padx=8, sticky="w")
        cb = ttk.Combobox(w, width=44, values=self.ledger_names())
        cb.grid(row=1, column=1, padx=8, pady=4)
        filterable(cb, self.ledger_names)
        ttk.Label(w, text="Voucher type").grid(row=2, column=0, padx=8, sticky="w")
        vt = ttk.Combobox(w, width=20, values=["", "Payment", "Receipt", "Contra"], state="readonly")
        vt.grid(row=2, column=1, padx=8, sticky="w")
        sim, learn = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        ttk.Checkbutton(w, text="Also apply to similar rows that have no ledger yet", variable=sim).grid(row=3, column=0, columnspan=2, padx=8, sticky="w")
        ttk.Checkbutton(w, text="Remember this mapping for future statements", variable=learn).grid(row=4, column=0, columnspan=2, padx=8, sticky="w")

        def ok():
            if not cb.get().strip():
                return
            n = self.ses.set_txn_ledger(self.cur_id, sel, cb.get().strip(), vt.get() or None, learn.get(), sim.get())
            w.destroy()
            self.refresh_inbox()
            self.load_review(self.cur_id)
            self.say(f"Ledger set on {n} row(s)")
        ttk.Button(w, text="Apply", command=self.guard(ok)).grid(row=5, column=1, sticky="e", padx=8, pady=8)

    # ================================================================ MASTERS
    def _build_masters(self):
        f = ttk.Frame(self.nb)
        self.tab_masters = f
        self.nb.add(f, text=" Tally ledgers & mappings ")
        bar = ttk.Frame(f)
        bar.pack(fill="x", pady=4)
        tip(ttk.Button(bar, text="Sync from Tally Prime", command=self.guard(self.do_sync)), "Fetch your ledger list straight from Tally (Tally must be open with the company loaded).").pack(side="left", padx=3)
        tip(ttk.Button(bar, text="Import ledger list (XML/CSV/XLSX)…", command=self.guard(self.do_import_ledgers)), "No live Tally? Load an exported ledger list file instead.").pack(side="left", padx=3)
        tip(ttk.Button(bar, text="Re-apply mappings to open documents", command=self.guard(self.do_remap)), "Re-match parties and bank rows to ledgers after you changed the list or rules.").pack(side="left", padx=3)
        self.lbl_ledgers = ttk.Label(bar, text="")
        self.lbl_ledgers.pack(side="right")
        pw = ttk.PanedWindow(f, orient="horizontal")
        pw.pack(fill="both", expand=True)
        lf = ttk.Frame(pw)
        pw.add(lf, weight=3)
        sf = ttk.Frame(lf)
        sf.pack(fill="x")
        ttk.Label(sf, text="Search").pack(side="left")
        self.q_ledger = tk.StringVar()
        self.q_ledger.trace_add("write", lambda *a: self.refresh_masters())
        tip(ttk.Entry(sf, textvariable=self.q_ledger), "Type part of a ledger name to filter the list.").pack(side="left", fill="x", expand=True, padx=4)
        self.tv_ledgers = ttk.Treeview(lf, columns=("name", "parent", "gstin"), show="headings")
        for c, w, t in (("name", 280, "Ledger"), ("parent", 150, "Group"), ("gstin", 150, "GSTIN")):
            self.tv_ledgers.heading(c, text=t)
            self.tv_ledgers.column(c, width=w)
        self.tv_ledgers.pack(fill="both", expand=True)
        rf = ttk.Frame(pw)
        pw.add(rf, weight=2)
        ttk.Label(rf, text="Learned mappings and keyword rules").pack(anchor="w")
        self.tv_map = ttk.Treeview(rf, columns=("kind", "key", "ledger"), show="headings")
        for c, w, t in (("kind", 70, "Type"), ("key", 200, "Key (party / narration word)"), ("ledger", 200, "→ Ledger")):
            self.tv_map.heading(c, text=t)
            self.tv_map.column(c, width=w)
        self.tv_map.pack(fill="both", expand=True)
        b2 = ttk.Frame(rf)
        b2.pack(fill="x", pady=4)
        tip(ttk.Button(b2, text="Add keyword rule…", command=self.guard(self.add_rule)), "Teach the tool: if a bank narration contains a word, use this ledger.").pack(side="left", padx=3)
        tip(ttk.Button(b2, text="Delete selected", command=self.guard(self.del_mapping)), "Forget the highlighted mapping or rule.").pack(side="left", padx=3)
        ttk.Label(rf, text="Keyword rule example: 'ZOMATO' → 'Staff Welfare'. Rules apply to bank narrations.",
                  wraplength=380).pack(anchor="w")

    def refresh_masters(self):
        if not self.ses:
            return
        for r in self.tv_ledgers.get_children():
            self.tv_ledgers.delete(r)
        q = self.q_ledger.get().lower()
        rows = self.ses.db.ledgers()
        shown = 0
        for l in rows:
            if q and q not in l["name"].lower() and q not in (l["gstin"] or "").lower() and q not in l["parent"].lower():
                continue
            if shown < 1500:
                self.tv_ledgers.insert("", "end", values=(l["name"], l["parent"], l["gstin"]))
            shown += 1
        self.lbl_ledgers.configure(text=f"{len(rows)} ledgers in master" if rows else "No ledgers yet - sync from Tally or import a list")
        for r in self.tv_map.get_children():
            self.tv_map.delete(r)
        for m in self.ses.db.mappings():
            self.tv_map.insert("", "end", values=(m["kind"], m["key"], m["ledger"]))

    def do_sync(self):
        if not self.need_client():
            return
        s = self.ses.s
        self.say(f"Connecting to Tally at {s['tally_host']}:{s['tally_port']} …")
        try:
            n = self.ses.sync_tally()
        except Exception as e:
            messagebox.showerror("Tally sync failed",
                                 f"{e}\n\nCheck that Tally Prime is open with the company loaded and that\n"
                                 "F1 (Help) > Settings > Connectivity > Client/Server configuration has 'Tally acts as: Server' "
                                 f"on port {s['tally_port']}.\n\nOr use 'Import ledger list' with a list exported from Tally.")
            return
        self.refresh_masters()
        self.say(f"Synced {n} ledgers from Tally")
        if n and messagebox.askyesno("Tally", f"{n} ledgers loaded. Re-apply ledger matching to documents not yet approved?"):
            self.do_remap()

    def do_import_ledgers(self):
        if not self.need_client():
            return
        p = filedialog.askopenfilename(filetypes=[("Ledger list", "*.xml *.csv *.xlsx"), ("All", "*.*")])
        if p:
            n = self.ses.import_ledger_file(p)
            self.refresh_masters()
            self.say(f"Imported {n} ledgers")

    def do_remap(self):
        n = self.ses.remap_all()
        self.refresh_inbox()
        self.say(f"Mappings re-applied to {n} document(s)")

    def add_rule(self):
        kw = simpledialog.askstring("Keyword rule", "When the bank narration contains:", parent=self)
        if not kw:
            return
        led = simpledialog.askstring("Keyword rule", f"post to ledger (exact Tally name):", parent=self)
        if led:
            self.ses.db.set_mapping("rule", kw.strip(), led.strip())
            self.refresh_masters()

    def del_mapping(self):
        for iid in self.tv_map.selection():
            k, key, _ = self.tv_map.item(iid, "values")
            self.ses.db.del_mapping(k, key)
        self.refresh_masters()

    # ================================================================ EXPORT
    def _build_export(self):
        f = ttk.Frame(self.nb)
        self.nb.add(f, text=" Export ")
        self.only_appr = tk.BooleanVar(value=True)
        tip(ttk.Checkbutton(f, text="Only approved documents (recommended)", variable=self.only_appr), "Leave ticked so nothing unchecked reaches your books.").pack(anchor="w", padx=8, pady=6)
        self.create_missing = tk.BooleanVar(value=False)
        tip(ttk.Checkbutton(f, text="Create missing ledgers in Tally (parties, GST, bank-charge ledgers…)",
                            variable=self.create_missing), "Tick if a supplier or GST ledger does not exist in Tally yet - it will be created for you.").pack(anchor="w", padx=8)
        self.to_suspense = tk.BooleanVar(value=False)
        tip(ttk.Checkbutton(f, text="Post bank rows with no ledger to the Suspense ledger (otherwise they are left out and listed)",
                            variable=self.to_suspense), "Tick to push unmapped bank rows to Suspense so the bank balance still ties in Tally.").pack(anchor="w", padx=8)
        sp = ttk.LabelFrame(f, text="Excel only: split long descriptions into columns")
        sp.pack(fill="x", padx=8, pady=6)
        self.split_on = tk.BooleanVar(value=False)
        tip(ttk.Checkbutton(sp, text="Split the description into separate columns", variable=self.split_on),
            "Item descriptions and bank narrations are cut into up to 4 columns of the lengths below.").grid(row=0, column=0, columnspan=8, sticky="w", padx=6, pady=2)
        self.split_w = []
        for n, dflt in enumerate(("12", "15", "20", "25")):
            ttk.Label(sp, text=f"Column {n + 1}: up to").grid(row=1, column=n * 2, sticky="e", padx=(8, 2))
            v = tk.StringVar(value=dflt)
            tip(ttk.Entry(sp, textvariable=v, width=5), f"Characters in column {n + 1}. Leave blank to use fewer columns. The LAST column used takes all remaining text, so nothing is lost.").grid(row=1, column=n * 2 + 1, sticky="w")
            self.split_w.append(v)
        self.split_words = tk.BooleanVar(value=False)
        tip(ttk.Checkbutton(sp, text="Don't cut words in the middle (break at a space)", variable=self.split_words),
            "Off = cut exactly at the character count. On = the cut moves back to the previous space.").grid(row=2, column=0, columnspan=4, sticky="w", padx=6)
        self.split_items, self.split_bank = tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        tip(ttk.Checkbutton(sp, text="Invoice item descriptions", variable=self.split_items), "Applies to the Line Items and GSTR-2B Line-wise sheets.").grid(row=3, column=0, columnspan=3, sticky="w", padx=6)
        tip(ttk.Checkbutton(sp, text="Bank narrations", variable=self.split_bank), "Applies to the Bank Transactions sheet.").grid(row=3, column=3, columnspan=3, sticky="w", padx=6)
        self.split_refs = tk.BooleanVar(value=True)
        tip(ttk.Checkbutton(sp, text="Bank: take cheque no / UTR / IMPS / UPI reference out of the narration into its own column", variable=self.split_refs),
            "Finds cheque numbers (6 digits), NEFT/RTGS UTR (16/22 characters) and IMPS/UPI reference numbers (12 digits) and puts them in one Ref column. The rest of the narration is then split as set above. Works even if splitting is off.").grid(row=4, column=0, columnspan=8, sticky="w", padx=6)
        ttk.Label(sp, text="The last column in use holds everything that is left, so no text is ever dropped.", foreground="#666").grid(row=5, column=0, columnspan=8, sticky="w", padx=6, pady=(0, 4))
        bar = ttk.Frame(f)
        bar.pack(fill="x", padx=8, pady=8)
        tip(ttk.Button(bar, text="Export to Excel…", command=self.guard(self.do_excel)), "Save approved invoices and bank rows as an Excel workbook.").pack(side="left", padx=3)
        tip(ttk.Button(bar, text="Save Tally XML files…", command=self.guard(self.do_tally_files)), "Save files you can import in Tally yourself (Gateway > Import > Data).").pack(side="left", padx=3)
        tip(ttk.Button(bar, text="Post straight to Tally Prime", command=self.guard(self.do_post)), "Send vouchers directly into the open Tally company. Try a test company first.").pack(side="left", padx=3)
        self.log = ScrolledText(f, height=22)
        self.log.pack(fill="both", expand=True, padx=8, pady=4)
        self.log.insert("end", "Tally import order: masters first (if any), then vouchers.\n"
                               "Always try a new client on a TEST company first and compare with Tally's own report.\n")

    def _split_cfg(self):
        refs = self.split_refs.get()
        if not self.split_on.get():
            if not refs:
                return None
            cfg = {"widths": [], "keep_words": False, "items": False, "bank": False, "refs": True}
            self.ses.s["excel_split"] = dict((self.ses.s.get("excel_split") or {}), refs=True)
            self.ses.save_settings()
            return cfg
        widths = []
        for v in self.split_w:
            t = v.get().strip()
            if t:
                if not t.isdigit() or int(t) < 1:
                    raise ValueError(f"Column length '{t}' must be a whole number of 1 or more (or leave it blank).")
                widths.append(int(t))
        widths = widths[:4]
        if not widths:
            return {"widths": [], "keep_words": False, "items": False, "bank": False, "refs": True} if refs else None
        cfg = {"widths": widths, "keep_words": self.split_words.get(), "items": self.split_items.get(), "bank": self.split_bank.get(), "refs": refs}
        self.ses.s["excel_split"] = dict(cfg, on=True)
        self.ses.save_settings()
        return cfg

    def load_split_ui(self):
        c = (self.ses.s.get("excel_split") if self.ses else None) or {}
        self.split_on.set(bool(c.get("on")))
        for v, w in zip(self.split_w, list(c.get("widths") or ["12", "15", "20", "25"]) + [""] * 4):
            v.set(str(w))
        self.split_words.set(bool(c.get("keep_words")))
        self.split_items.set(c.get("items", True))
        self.split_bank.set(c.get("bank", True))
        self.split_refs.set(c.get("refs", True))

    def logw(self, msg):
        self.log.insert("end", msg + "\n")
        self.log.see("end")

    def _tally_out(self):
        self.ses.s["create_missing_ledgers"] = self.create_missing.get()
        self.ses.s["unmapped_to_suspense"] = self.to_suspense.get()
        out = self.ses.build_tally(self.only_appr.get())
        self.logw(f"Built {out['n_vouchers']} voucher(s); new ledgers to create: {len(out['new_ledgers'])}")
        for n, why in out["skipped"]:
            self.logw(f"  SKIPPED  {n}: {why}")
        return out

    def _save_safely(self, path, writer):
        """Run writer(path). On 'Permission denied' (file open in Excel, protected folder, OneDrive lock) retry under a
        time-stamped name in the same folder, then in Documents. Returns the path actually written."""
        import datetime as dt
        try:
            writer(path)
            return path
        except PermissionError:
            stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            root, ext = os.path.splitext(path)
            tries = [f"{root}_{stamp}{ext}",
                     os.path.join(os.path.expanduser("~"), "Documents", os.path.basename(root) + f"_{stamp}{ext}")]
            for alt in tries:
                try:
                    os.makedirs(os.path.dirname(alt), exist_ok=True)
                    writer(alt)
                    self.logw(f"Could not write {path} (Permission denied - it is probably open in Excel, or the folder is "
                              f"protected). Saved instead as: {alt}")
                    return alt
                except PermissionError:
                    continue
            raise PermissionError(f"Windows refused to save '{path}'.\n\n- If the file is open in Excel, close it and try again.\n"
                                  "- Otherwise pick another folder such as Documents or Desktop (not C:\\ or Program Files).")

    def do_excel(self):
        if not self.need_client():
            return
        p = filedialog.asksaveasfilename(defaultextension=".xlsx", filetypes=[("Excel", "*.xlsx")],
                                         initialfile=f"{self.ses.client}_export.xlsx")
        if p:
            names = []
            if self.create_missing.get():
                names = self._tally_out()["new_ledgers"]
            cfg = self._split_cfg()
            p = self._save_safely(p, lambda q: self.ses.export_excel(q, self.only_appr.get(), include_recon=False,
                                                                    new_ledgers=names, split=cfg))
            self.logw(f"Excel saved: {p}" + (f"  (sheet 'Ledgers to create' lists {len(names)} new ledger(s))" if names else
                                             "  (Excel has no Tally ledgers - use 'Save Tally XML files' to get the ledger master file)"))
            if sys.platform.startswith("win"):
                try:
                    os.startfile(p)
                except OSError:
                    pass

    def do_tally_files(self):
        if not self.need_client():
            return
        out = self._tally_out()
        if not out["n_vouchers"]:
            messagebox.showinfo("Tally XML", "Nothing to export. See the log for what was skipped.")
            return
        folder = filedialog.askdirectory(title="Folder to save the XML files in")
        if not folder:
            return
        base = os.path.join(folder, self.ses.client.replace(" ", "_"))
        def put(path, text):
            def w(q):
                with open(q, "w", encoding="utf-8") as f:
                    f.write(text)
            return self._save_safely(path, w)
        if out["masters_xml"]:
            q = put(base + "_1_masters.xml", out["masters_xml"])
            self.logw(f"Saved {q}  (import this FIRST: Gateway of Tally > Import > Data)")
        q = put(base + "_2_vouchers.xml", out["vouchers_xml"])
        self.logw(f"Saved {q}")

    def do_post(self):
        if not self.need_client():
            return
        out = self._tally_out()
        if not out["n_vouchers"]:
            messagebox.showinfo("Tally", "Nothing to post. See the log for what was skipped.")
            return
        s = self.ses.s
        if not messagebox.askyesno("Post to Tally", f"Post {out['n_vouchers']} voucher(s) and {len(out['new_ledgers'])} new ledger(s) to\n"
                                   f"company '{s.get('tally_company') or '(currently open company)'}' at {s['tally_host']}:{s['tally_port']}?\n\n"
                                   "Imported vouchers cannot be bulk-undone from here - try a test company first."):
            return
        res = self.ses.post_to_tally(out)
        for k, v in res.items():
            self.logw(f"{k}: created {v['created']}, altered {v['altered']}, errors {v['errors']}")
            for e in v["line_errors"]:
                self.logw(f"   Tally says: {e}")
        self.refresh_inbox()

    # ================================================================ SETTINGS
    def _build_settings(self):
        self.tab_settings = ttk.Frame(self.nb)
        self.nb.add(self.tab_settings, text=" Settings ")
        fixed = ttk.Frame(self.tab_settings)
        fixed.pack(side="bottom", fill="x")
        tip(ttk.Button(fixed, text="Save settings", command=self.guard(self.save_settings_form)), "Save everything on this page for this client.").pack(side="right", padx=14, pady=6)
        ttk.Label(fixed, text="Scroll down for more options. Press Save settings after any change.").pack(side="left", padx=8)
        canvas = tk.Canvas(self.tab_settings)
        sb = ttk.Scrollbar(self.tab_settings, orient="vertical", command=canvas.yview)
        inner = ttk.Frame(canvas)
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Enter>", lambda e: canvas.bind_all("<MouseWheel>", lambda ev: canvas.yview_scroll(int(-ev.delta / 120), "units")))
        canvas.bind("<Leave>", lambda e: canvas.unbind_all("<MouseWheel>"))
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.sv = {}
        row = [0]

        def section(t):
            ttk.Label(inner, text=t, font=("Segoe UI", 10, "bold")).grid(row=row[0], column=0, columnspan=3, sticky="w", padx=8, pady=(12, 2))
            row[0] += 1

        def field(key, label, src="c", width=36, secret=False, hint=""):
            ttk.Label(inner, text=label).grid(row=row[0], column=0, sticky="w", padx=8, pady=2)
            v = tk.StringVar()
            en = ttk.Entry(inner, textvariable=v, width=width, show="*" if secret else "")
            en.grid(row=row[0], column=1, sticky="w", padx=4)
            tip(en, hint or label)
            if hint:
                ttk.Label(inner, text=hint, foreground="#666").grid(row=row[0], column=2, sticky="w")
            self.sv[(src, key)] = v
            row[0] += 1

        def check(key, label, src="c"):
            v = tk.BooleanVar()
            tip(ttk.Checkbutton(inner, text=label, variable=v), label).grid(row=row[0], column=0, columnspan=3, sticky="w", padx=8)
            self.sv[(src, key)] = v
            row[0] += 1

        section("Client")
        field("name", "Client name (as in Tally)")
        field("gstin", "Client GSTIN", hint="used to tell buyer from supplier and to flag invoices billed to someone else")
        field("fy_start", "Financial year start", hint="YYYY-MM-DD")
        field("fy_end", "Financial year end", hint="YYYY-MM-DD")
        field("pdf_passwords", "PDF passwords", hint="comma-separated; tried on locked statements")
        section("Tally Prime")
        field("tally_host", "Host")
        field("tally_port", "Port", hint="Tally: F1 Help > Settings > Connectivity > Client/Server: act as Server")
        field("tally_company", "Company name (exact)")
        tip(ttk.Button(inner, text="List open companies", command=self.guard(self.list_companies)), "Ask Tally which companies are open, to copy the exact name.").grid(row=row[0], column=1, sticky="w", padx=4)
        row[0] += 1
        field("purchase_ledger", "Default purchase ledger")
        field("cgst_ledger", "CGST input ledger", hint="use {rate} for rate-wise names, e.g. Input CGST @{rate}%")
        field("sgst_ledger", "SGST input ledger")
        field("igst_ledger", "IGST input ledger")
        field("cess_ledger", "Cess input ledger")
        field("roundoff_ledger", "Round-off ledger")
        field("default_bank_ledger", "Default bank ledger", hint="used when a statement's account has no ledger set")
        field("bank_charges_ledger", "Bank charges ledger")
        field("interest_ledger", "Bank interest ledger")
        field("cash_ledger", "Cash ledger")
        field("suspense_ledger", "Suspense ledger")
        field("new_party_group", "Group for new parties", hint="e.g. Sundry Creditors")
        field("voucher_number_mode", "Voucher number", hint="'invoice' = use supplier invoice no.;  'auto' = let Tally number it")
        section("Privacy & optional LLM")
        ttk.Label(inner, text="LLM mode").grid(row=row[0], column=0, sticky="w", padx=8)
        self.sv[("g", "llm_mode")] = tk.StringVar(value="off")
        fr = ttk.Frame(inner)
        fr.grid(row=row[0], column=1, columnspan=2, sticky="w")
        for v, t in (("off", "Off (fully local)"), ("local", "Local model (Ollama)"), ("cloud", "Cloud (masked text)")):
            tip(ttk.Radiobutton(fr, text=t, value=v, variable=self.sv[("g", "llm_mode")]),
                {"off": "Recommended: everything runs on your PC, nothing leaves it.",
                 "local": "Uses a model on your own PC (Ollama) - still private.",
                 "cloud": "Only privacy-masked text is sent, and you approve each send."}[v]).pack(side="left", padx=4)
        row[0] += 1
        field("local_url", "Local server URL", "g")
        field("local_model", "Local model name", "g")
        field("cloud_model", "Cloud model", "g")
        field("api_key", "Cloud API key", "k", secret=True, hint="stored in the Windows credential store when 'keyring' is installed")
        check("preview_before_send", "Always show me the masked text and ask before anything goes to the cloud", "g")
        check("never_cloud", "NEVER send this client's documents to a cloud LLM (client lock)")
        ttk.Label(inner, text="Mask before sending:").grid(row=row[0], column=0, sticky="w", padx=8, pady=(6, 0))
        row[0] += 1
        for k, t in (("gstin", "GSTINs (contain the PAN - recommended)"), ("pan", "PAN"), ("account", "Bank account numbers"),
                     ("aadhaar", "Aadhaar"), ("phone", "Phone numbers"), ("email", "Email addresses"), ("ifsc", "IFSC"),
                     ("upi", "UPI IDs"), ("party_names", "Party names from the Tally ledger list + client name")):
            check("r_" + k, t, "g")
        section("OCR (scanned files only)")
        field("tesseract_cmd", "Tesseract path", "g", width=50, hint="leave blank to auto-detect")


    def load_settings_form(self):
        s, g = self.ses.s, self.ses.g
        for (src, key), var in self.sv.items():
            if src == "c":
                v = s.get(key, "")
                if key == "pdf_passwords":
                    v = ", ".join(v)
                elif key == "never_cloud":
                    v = bool(v)
            elif src == "g":
                v = g["redact"].get(key[2:], False) if key.startswith("r_") else g.get(key, "")
            else:
                v = "********" if config.get_api_key() else ""
            var.set(v)

    def save_settings_form(self):
        s, g = self.ses.s, self.ses.g
        for (src, key), var in self.sv.items():
            v = var.get()
            if src == "c":
                if key == "pdf_passwords":
                    v = [x.strip() for x in v.split(",") if x.strip()]
                elif key == "tally_port":
                    v = int(v or 9000)
                s[key] = v
            elif src == "g":
                if key.startswith("r_"):
                    g["redact"][key[2:]] = bool(v)
                else:
                    g[key] = v
            elif v and v != "********":
                self.say("API key " + config.set_api_key(v.strip()))
        self.ses.save_settings()
        self.update_mode_label()
        self.say("Settings saved")

    def list_companies(self):
        try:
            names = tally.fetch_companies(self.sv[("c", "tally_host")].get(), int(self.sv[("c", "tally_port")].get() or 9000))
        except Exception as e:
            messagebox.showerror("Tally", f"Could not reach Tally: {e}")
            return
        messagebox.showinfo("Open companies", "\n".join(names) or "none found")


def main():
    App().mainloop()


if __name__ == "__main__":
    main()
