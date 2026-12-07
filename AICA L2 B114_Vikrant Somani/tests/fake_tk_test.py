"""Headless smoke test of the Tkinter UI code: a stub tkinter records calls so we catch typos / wrong calls."""
import os, sys, types
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["HOME"] = "/tmp/vs_test_home"          # populated by run_core.py

class Any:
    def __init__(self, *a, **k): self._items = {}
    def __getattr__(self, n):
        if n.startswith("__"): raise AttributeError(n)
        if n in ("get_children", "selection"): return lambda *a, **k: ()
        if n in ("winfo_width", "winfo_height"): return lambda: 520
        if n == "get": return lambda *a, **k: ""
        return Any()
    def __call__(self, *a, **k): return Any()
    def __setitem__(self, k, v): self._items[k] = v
    def __getitem__(self, k): return self._items.get(k, ())
    def __iter__(self): return iter(())
class Var:
    def __init__(self, master=None, value=None, **k): self.v = value if value is not None else ""
    def get(self): return self.v
    def set(self, v): self.v = v
    def trace_add(self, *a): pass
class Tk(Any):
    def __init__(self, *a, **k): pass
    def mainloop(self): pass
tk = types.ModuleType("tkinter"); ttk = types.ModuleType("tkinter.ttk")
for n in ("Frame Label Button Entry Combobox Treeview Notebook Scrollbar PanedWindow Checkbutton Radiobutton").split(): setattr(ttk, n, Any)
for n in ("Canvas Toplevel Entry").split(): setattr(tk, n, Any)
tk.Tk, tk.StringVar, tk.BooleanVar = Tk, Var, Var
fd, mb, sd, st = (types.ModuleType(x) for x in ("filedialog", "messagebox", "simpledialog", "scrolledtext"))
fd.askopenfilenames = lambda **k: (); fd.askopenfilename = lambda **k: "/home/claude/vs_parser/tests/samples/gstr2b.json"
fd.askdirectory = lambda **k: "/tmp"; fd.asksaveasfilename = lambda **k: "/tmp/gui_out.xlsx"
mb.showinfo = mb.showerror = lambda *a, **k: print("   [msgbox]", a[:2]); mb.askyesno = lambda *a, **k: True
sd.askstring = lambda *a, **k: k.get("initialvalue") or "X"
st.ScrolledText = Any
tk.ttk, tk.filedialog, tk.messagebox, tk.simpledialog, tk.scrolledtext = ttk, fd, mb, sd, st
for name, m in (("tkinter", tk), ("tkinter.ttk", ttk), ("tkinter.filedialog", fd), ("tkinter.messagebox", mb),
                ("tkinter.simpledialog", sd), ("tkinter.scrolledtext", st)): sys.modules[name] = m

from vsparser import app
a = app.App()
print("client loaded:", a.ses.client, "| docs:", len(a.ses.db.list_docs()))
docs = a.ses.db.list_docs()
a.refresh_inbox(); a.refresh_masters(); a.update_mode_label()
for d in docs:
    a.load_review(d["id"])
inv = next(d for d in docs if d["kind"] == "invoice"); bank = next(d for d in docs if d["kind"] == "bank")
a.load_review(inv["id"]); a.vars["invoice_no"].set("ZZ-1"); a.save_invoice(); print("invoice saved ->", a.ses.db.get_doc(inv["id"])["data"]["invoice_no"])
a.toggle_approve(); print("approved:", a.ses.db.get_doc(inv["id"])["approved"]); a.toggle_approve()
a.show_party_suggestions(); a.show_masked()
a.load_review(bank["id"]); a.save_bank()
a.tv_bank.selection = lambda: ("0", "1"); a.cmb_bank.set("HDFC Bank A/c")
a.edit_txn_ledger()
a.toggle_approve(); print("bank approved:", a.ses.db.get_doc(bank["id"])["approved"])
a.next_review(); a.do_remap(); a.load_2b(); a.run_recon(); a.do_excel(); a.show_audit()
a.save_settings_form(); a.load_settings_form()
a.process_docs(only_new=True)
print("GUI smoke test finished without exceptions")
