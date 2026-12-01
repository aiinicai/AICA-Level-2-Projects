"""Desktop dashboard (Tkinter - ships with Python, nothing extra to install).

    python app.py      -> opens the "MIS Automation Dashboard" window

Browse for the trial-balance Excel -> Generate -> results appear in the window (KPIs, charts, tables,
checks, actions) -> every output has its own Download button that saves it to your Downloads folder.
"""
from __future__ import annotations

import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import zipfile
from pathlib import Path

import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from tkinter import font as tkfont

from . import summary

NAVY, TEAL, AMBER, LIGHT, GREY = "#12263A", "#0F7B8A", "#E8A33D", "#EAF3F5", "#F4F6F8"
MID, RED, GREEN, INK, WHITE = "#8A97A3", "#C0392B", "#2E8B57", "#1F2933", "#FFFFFF"
IS_WIN = sys.platform.startswith("win")
FONT = "Segoe UI" if IS_WIN else ("Helvetica Neue" if sys.platform == "darwin" else "Helvetica")


# --------------------------------------------------------------------------- helpers
def downloads_dir() -> Path:
    """The user's Downloads folder (MIS_DOWNLOADS_DIR overrides it - used by the tests)."""
    override = os.environ.get("MIS_DOWNLOADS_DIR")
    if override:
        p = Path(override)
        p.mkdir(parents=True, exist_ok=True)
        return p
    if IS_WIN:
        try:  # the real (possibly redirected) Downloads folder
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("Data1", wintypes.DWORD), ("Data2", wintypes.WORD), ("Data3", wintypes.WORD),
                            ("Data4", wintypes.BYTE * 8)]
            guid = GUID(0x374DE290, 0x123F, 0x4565, (wintypes.BYTE * 8)(0x91, 0x64, 0x39, 0xC4, 0x92, 0x5E, 0x46, 0x7B))
            buf = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(guid), 0, None, ctypes.byref(buf)) == 0:
                path = buf.value
                ctypes.windll.ole32.CoTaskMemFree(buf)
                if path and Path(path).exists():
                    return Path(path)
        except Exception:  # noqa: BLE001
            pass
    p = Path.home() / "Downloads"
    return p if p.exists() else Path.home()


def unique_path(folder: Path, name: str) -> Path:
    target = folder / name
    n = 1
    while target.exists():
        target = folder / f"{Path(name).stem} ({n}){Path(name).suffix}"
        n += 1
    return target


def open_path(path: Path) -> None:
    try:
        if IS_WIN:
            os.startfile(str(path))  # type: ignore[attr-defined]  # noqa: S606
        elif sys.platform == "darwin":
            subprocess.Popen(["open", str(path)])
        else:
            subprocess.Popen(["xdg-open", str(path)])
    except Exception as exc:  # noqa: BLE001
        messagebox.showinfo("Open file", f"Could not open the file automatically ({exc}).\nOpen it from: {path}")


def fmt(v: float, d: int = 0) -> str:
    s = f"{abs(v):,.{d}f}"
    return f"({s})" if v < 0 else s


def pct(v, signed: bool = True) -> str:
    if v is None:
        return "-"
    return f"{v * 100:+.1f}%" if signed else f"{v * 100:.1f}%"


def m2(v: float) -> str:
    return f"{'-' if v < 0 else ''}{abs(v) / 1e6:,.2f}m"


# --------------------------------------------------------------------------- application
class MISApp(tk.Tk):
    def __init__(self) -> None:
        super().__init__()
        self.title("MIS Automation Dashboard")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(os.environ.get("MIS_GEOMETRY") or f"{min(1280, sw - 60)}x{min(860, sh - 110)}+20+20")
        self.minsize(900, 560)
        self.configure(bg=GREY)
        self._tmp = Path(tempfile.mkdtemp(prefix="mis_dashboard_"))
        self._q: "queue.Queue" = queue.Queue()
        self._busy = False
        self.result: dict | None = None
        self.file_path = tk.StringVar(value="")
        self.make_ppt = tk.BooleanVar(value=True)
        self.copy_dir = tk.StringVar(value="")
        self.status = tk.StringVar(value="Choose your trial-balance Excel file, then press Generate outputs.")
        self._setup_style()
        self._build()
        self.protocol("WM_DELETE_WINDOW", self.on_exit)
        self._poll_id = self.after(120, self._poll)
        self._thread = None

    # ---- style
    def _setup_style(self) -> None:
        for name in ("TkDefaultFont", "TkTextFont", "TkMenuFont", "TkHeadingFont"):
            try:
                tkfont.nametofont(name).configure(family=FONT, size=10)
            except tk.TclError:
                pass
        self.f_title = tkfont.Font(family=FONT, size=17, weight="bold")
        self.f_h = tkfont.Font(family=FONT, size=12, weight="bold")
        self.f_b = tkfont.Font(family=FONT, size=10, weight="bold")
        self.f_n = tkfont.Font(family=FONT, size=10)
        self.f_s = tkfont.Font(family=FONT, size=9)
        self.f_kpi = tkfont.Font(family=FONT, size=19, weight="bold")
        st = ttk.Style(self)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("TNotebook", background=GREY, borderwidth=0)
        st.configure("TNotebook.Tab", padding=(16, 7), font=self.f_b, background="#DCE5EB", foreground=MID)
        st.map("TNotebook.Tab", background=[("selected", WHITE)], foreground=[("selected", TEAL)])
        st.configure("Treeview", rowheight=24, font=self.f_n, background=WHITE, fieldbackground=WHITE, borderwidth=0)
        st.configure("Treeview.Heading", font=self.f_b, background=NAVY, foreground=WHITE, relief="flat", padding=6)
        st.map("Treeview.Heading", background=[("active", NAVY)])
        st.configure("Horizontal.TProgressbar", troughcolor="#DCE5EB", background=TEAL)
        st.configure("Vertical.TScrollbar", background="#C5D0D8", troughcolor=GREY)

    def _btn(self, parent, text, cmd, kind="primary", **kw) -> tk.Button:
        colors = {"primary": (TEAL, WHITE, "#0C6370"), "amber": (AMBER, NAVY, "#D69328"),
                  "ghost": (WHITE, NAVY, "#E2EAF0"), "dark": (NAVY, WHITE, "#1D3B57")}[kind]
        b = tk.Button(parent, text=text, command=cmd, bg=colors[0], fg=colors[1], activebackground=colors[2],
                      activeforeground=colors[1], font=self.f_b, relief="flat", bd=0, padx=16, pady=7, cursor="hand2", **kw)
        if kind == "ghost":
            b.configure(highlightthickness=1, highlightbackground="#B8C4CF")
        return b

    # ---- layout
    def _build(self) -> None:
        head = tk.Frame(self, bg=NAVY)
        head.pack(fill="x")
        left = tk.Frame(head, bg=NAVY)
        left.pack(side="left", padx=22, pady=12)
        tk.Label(left, text="MIS Automation Dashboard", font=self.f_title, fg=WHITE, bg=NAVY).pack(anchor="w")
        tk.Label(left, text="Trial balance  >  MIS Excel pack  |  Financial statements  |  Management presentation",
                 font=self.f_s, fg="#B9C7D3", bg=NAVY).pack(anchor="w")
        right = tk.Frame(head, bg=NAVY)
        right.pack(side="right", padx=18)
        tk.Button(right, text="Exit", command=self.on_exit, bg=NAVY, fg=WHITE, activebackground="#1D3B57", activeforeground=WHITE,
                  font=self.f_b, relief="flat", highlightthickness=1, highlightbackground="#5D7387", padx=14, pady=5,
                  cursor="hand2").pack(side="right", padx=(8, 0))
        tk.Button(right, text="Save sample TB template", command=self.save_template, bg=NAVY, fg=WHITE, activebackground="#1D3B57",
                  activeforeground=WHITE, font=self.f_b, relief="flat", highlightthickness=1, highlightbackground="#5D7387",
                  padx=14, pady=5, cursor="hand2").pack(side="right")

        # scrollable body
        wrap = tk.Frame(self, bg=GREY)
        wrap.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(wrap, bg=GREY, highlightthickness=0)
        sb = ttk.Scrollbar(wrap, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=sb.set)
        sb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(self.canvas, bg=GREY)
        self._win = self.canvas.create_window((0, 0), window=self.body, anchor="nw")
        self.body.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self._win, width=e.width))
        for seq in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.bind_all(seq, self._wheel)

        self._build_step1()
        self.res = tk.Frame(self.body, bg=GREY)  # results (shown after a successful run)

        # status bar
        bar = tk.Frame(self, bg=NAVY)
        bar.pack(fill="x", side="bottom")
        tk.Label(bar, textvariable=self.status, anchor="w", bg=NAVY, fg=WHITE, font=self.f_s, padx=14, pady=5).pack(fill="x")

    def _wheel(self, e) -> None:
        w = e.widget
        while w is not None:  # let trees/text scroll themselves
            if isinstance(w, (ttk.Treeview, tk.Text)):
                return
            w = getattr(w, "master", None)
        delta = -1 * (e.delta // 120) if getattr(e, "delta", 0) else (-1 if e.num == 4 else 1)
        self.canvas.yview_scroll(delta * 2, "units")

    def _card(self, parent, **kw) -> tk.Frame:
        return tk.Frame(parent, bg=WHITE, highlightthickness=1, highlightbackground="#DBE4EA", **kw)

    def _build_step1(self) -> None:
        card = self._card(self.body)
        card.pack(fill="x", padx=20, pady=(18, 10))
        inner = tk.Frame(card, bg=WHITE)
        inner.pack(fill="x", padx=18, pady=14)
        tk.Label(inner, text="1   Import trial balance and generate", font=self.f_h, fg=NAVY, bg=WHITE).grid(row=0, column=0, columnspan=4, sticky="w")
        tk.Label(inner, text="Trial-balance workbook (.xlsx)", font=self.f_n, bg=WHITE, fg=INK).grid(row=1, column=0, sticky="w", pady=(10, 2))
        e = tk.Entry(inner, textvariable=self.file_path, font=self.f_n, relief="solid", bd=1, state="readonly",
                     readonlybackground=LIGHT)
        e.grid(row=2, column=0, columnspan=3, sticky="ew", ipady=5)
        self._btn(inner, "Browse...", self.browse, "dark").grid(row=2, column=3, padx=(10, 0))
        tk.Label(inner, text="Needs the sheets TB, Budget, Prior_Year, Mapping, Profit_Centers, Config  (use 'Save sample TB template' to see the layout)",
                 font=self.f_s, fg=MID, bg=WHITE).grid(row=3, column=0, columnspan=4, sticky="w", pady=(2, 8))
        tk.Checkbutton(inner, text="Include the management presentation (.pptx)", variable=self.make_ppt, bg=WHITE, font=self.f_n,
                       activebackground=WHITE, anchor="w").grid(row=4, column=0, sticky="w")
        tk.Label(inner, text="Also save copies to folder (optional)", font=self.f_n, bg=WHITE, fg=INK).grid(row=5, column=0, sticky="w", pady=(8, 2))
        tk.Entry(inner, textvariable=self.copy_dir, font=self.f_n, relief="solid", bd=1).grid(row=6, column=0, columnspan=3, sticky="ew", ipady=5)
        self._btn(inner, "Choose folder...", self.choose_copy_dir, "ghost").grid(row=6, column=3, padx=(10, 0))
        row = tk.Frame(inner, bg=WHITE)
        row.grid(row=7, column=0, columnspan=4, sticky="w", pady=(14, 0))
        self.btn_go = self._btn(row, "Generate outputs", lambda: self.start_generation(False), "primary")
        self.btn_go.pack(side="left")
        self.btn_sample = self._btn(row, "Try with built-in sample TB", lambda: self.start_generation(True), "ghost")
        self.btn_sample.pack(side="left", padx=10)
        self.prog = ttk.Progressbar(row, mode="indeterminate", length=170)
        self.msg = tk.Label(inner, text="", bg=WHITE, fg=INK, font=self.f_n, anchor="w", justify="left", wraplength=1100)
        self.msg.grid(row=8, column=0, columnspan=4, sticky="ew", pady=(10, 0))
        inner.columnconfigure(0, weight=1)
        inner.columnconfigure(1, weight=1)
        inner.columnconfigure(2, weight=1)

    # ---- actions: inputs
    def browse(self) -> None:
        p = filedialog.askopenfilename(title="Select the trial-balance Excel file",
                                       filetypes=[("Excel workbook", "*.xlsx"), ("All files", "*.*")])
        if p:
            self.file_path.set(p)
            self.set_message("")
            self.status.set(f"Selected: {p}")

    def choose_copy_dir(self) -> None:
        p = filedialog.askdirectory(title="Folder for extra copies of the outputs")
        if p:
            self.copy_dir.set(p)

    def save_template(self) -> None:
        from . import sample_data
        dest = unique_path(downloads_dir(), "Sample_TB_Template.xlsx")
        try:
            sample_data.write_sample(dest, 2026)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Sample template", f"Could not create the template: {exc}")
            return
        self.status.set(f"Sample template saved to {dest}")
        if messagebox.askyesno("Sample template saved", f"Saved to:\n{dest}\n\nOpen it now?"):
            open_path(dest)

    def set_message(self, text: str, kind: str = "") -> None:
        colors = {"ok": ("#E7F5EE", "#1D5C3A"), "err": ("#FDECEA", "#7F1D14"), "warn": ("#FFF6E5", "#7A5200"), "": (WHITE, INK)}
        bg, fg = colors.get(kind, colors[""])
        self.msg.configure(text=text, bg=bg, fg=fg, padx=10 if text else 0, pady=8 if text else 0)

    # ---- generation (background thread keeps the window responsive)
    def start_generation(self, use_sample: bool) -> None:
        if self._busy:
            return
        if use_sample:
            from . import sample_data
            src = self._tmp / "Sample_TB_Template.xlsx"
            sample_data.write_sample(src, 2026)
            self.file_path.set("(built-in fictitious sample TB)")
            name = "Sample_TB_Template.xlsx (built-in fictitious sample)"
        else:
            if not self.file_path.get() or self.file_path.get().startswith("("):
                self.set_message("Please choose your trial-balance .xlsx file first (Browse...), or try the built-in sample.", "warn")
                return
            src = Path(self.file_path.get())
            name = src.name
        self._busy = True
        self.btn_go.configure(state="disabled")
        self.btn_sample.configure(state="disabled")
        self.prog.pack(side="left", padx=14)
        self.prog.start(12)
        self.set_message("")
        self.status.set("Validating the trial balance and building the reports ...")
        out_dir = self._tmp / f"run_{int(time.time() * 1000)}"
        ppt = self.make_ppt.get()

        q = self._q

        def work() -> None:  # does not touch any Tk object - only the queue
            try:
                res = summary.generate(src, out_dir, make_ppt=ppt, source_name=name)
            except Exception as exc:  # noqa: BLE001
                traceback.print_exc()
                res = {"ok": False, "message": f"Unexpected error: {exc}", "checks": []}
            q.put(res)

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()

    def _poll(self) -> None:
        try:
            while True:
                self._finish(self._q.get_nowait())
        except queue.Empty:
            pass
        self._poll_id = self.after(120, self._poll)

    def _finish(self, res: dict) -> None:
        self._busy = False
        self.prog.stop()
        self.prog.pack_forget()
        self.btn_go.configure(state="normal")
        self.btn_sample.configure(state="normal")
        self.result = res if res.get("ok") else None
        if not res.get("ok"):
            lines = [res.get("message", "Failed")]
            lines += [f"  • {c['name']} — {c.get('detail', '')}" for c in res.get("checks", []) if not c["ok"]]
            self.set_message("\n".join(lines), "err")
            self.status.set("Not generated - see the message above.")
            self.res.pack_forget()
            return
        copied = ""
        if self.copy_dir.get().strip():
            try:
                target = Path(self.copy_dir.get().strip().strip('"')).expanduser()
                target.mkdir(parents=True, exist_ok=True)
                for f in res["files"]:
                    shutil.copy2(f["path"], target / f["name"])
                copied = f"  Copies also saved to: {target}"
            except Exception as exc:  # noqa: BLE001
                copied = f"  (Could not save copies to '{self.copy_dir.get()}': {exc})"
        warn = ("  Warnings: " + "; ".join(res["warnings"])) if res.get("warnings") else ""
        self.set_message(f"Reports generated in {res['seconds']} s from {res['source_name']}.  "
                         f"All {len(res['checks'])} input checks passed.{warn}{copied}", "ok")
        self.status.set("Done. Use the Download buttons to save each output to your Downloads folder.")
        self.render(res)

    # ---- results
    def render(self, res: dict) -> None:
        for w in self.res.winfo_children():
            w.destroy()
        s = res["summary"]
        self.res.pack(fill="both", expand=True, padx=20, pady=(0, 18))

        top = self._card(self.res)
        top.pack(fill="x", pady=(0, 12))
        ti = tk.Frame(top, bg=WHITE)
        ti.pack(fill="x", padx=18, pady=14)
        head = tk.Frame(ti, bg=WHITE)
        head.pack(fill="x")
        tk.Label(head, text=s["company"], font=self.f_title, fg=NAVY, bg=WHITE).pack(side="left")
        self.btn_zip = self._btn(head, "Download all outputs (ZIP)", self.download_all, "amber")
        self.btn_zip.pack(side="right")
        tk.Label(ti, text=f"Reporting period: year to date {s['period']}   |   currency {s['currency']}", font=self.f_s, fg=MID,
                 bg=WHITE, anchor="w").pack(fill="x")
        tk.Label(ti, text="2   Download outputs  (saved in your Downloads folder)", font=self.f_h, fg=TEAL, bg=WHITE,
                 anchor="w").pack(fill="x", pady=(10, 6))
        grid = tk.Frame(ti, bg=WHITE)
        grid.pack(fill="x")
        self.file_buttons = []
        for i, f in enumerate(res["files"]):
            grid.columnconfigure(i, weight=1, uniform="f")
            c = tk.Frame(grid, bg=WHITE, highlightthickness=1, highlightbackground="#DBE4EA")
            c.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            tk.Label(c, text=f["title"], font=self.f_b, fg=NAVY, bg=WHITE, anchor="w").pack(fill="x", padx=12, pady=(10, 0))
            tk.Label(c, text=f["desc"], font=self.f_s, fg=MID, bg=WHITE, anchor="w", justify="left", wraplength=230).pack(fill="x", padx=12)
            tk.Label(c, text=f"{f['name']}  ·  {max(1, round(f['size'] / 1024))} KB", font=self.f_s, fg=MID, bg=WHITE,
                     anchor="w", wraplength=230, justify="left").pack(fill="x", padx=12, pady=(4, 8))
            bt = tk.Frame(c, bg=WHITE)
            bt.pack(fill="x", padx=12, pady=(0, 12))
            b1 = self._btn(bt, "Download", lambda p=f["path"]: self.download(p), "primary")
            b1.pack(side="left")
            b2 = self._btn(bt, "Open", lambda p=f["path"]: open_path(Path(p)), "ghost")
            b2.pack(side="left", padx=(8, 0))
            self.file_buttons.append((f["path"], b1))

        # KPI tiles
        kp = tk.Frame(self.res, bg=GREY)
        kp.pack(fill="x", pady=(0, 12))
        for i, k in enumerate(s["kpis"]):
            kp.columnconfigure(i, weight=1, uniform="k")
            t = tk.Frame(kp, bg=WHITE, highlightthickness=1, highlightbackground="#DBE4EA")
            t.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 8, 0))
            tk.Frame(t, bg=TEAL, height=4).pack(fill="x")
            tk.Label(t, text=k["label"].upper(), font=self.f_s, fg=MID, bg=WHITE, anchor="w").pack(fill="x", padx=12, pady=(8, 0))
            v = m2(k["value"]) if k["fmt"] == "m" else pct(k["value"], False) if k["fmt"] == "pct" else f"{k['value']:.0f}"
            tk.Label(t, text=v, font=self.f_kpi, fg=NAVY, bg=WHITE, anchor="w").pack(fill="x", padx=12)
            sub = tk.Frame(t, bg=WHITE)
            sub.pack(fill="x", padx=12, pady=(0, 10))
            for val, lab in ((k.get("sub_b"), "vs budget"), (k.get("sub_p"), "vs PY")):
                if val is not None:
                    line = tk.Frame(sub, bg=WHITE)
                    line.pack(fill="x")
                    tk.Label(line, text=pct(val), font=self.f_s, fg=GREEN if val >= 0 else RED, bg=WHITE).pack(side="left")
                    tk.Label(line, text=f" {lab}", font=self.f_s, fg=MID, bg=WHITE).pack(side="left")
            if k.get("note"):
                tk.Label(sub, text=k["note"], font=self.f_s, fg=MID, bg=WHITE, anchor="w").pack(fill="x")

        # tabs
        self.nb = ttk.Notebook(self.res)
        self.nb.pack(fill="both", expand=True)
        self._tab_overview(s)
        self._tab_pnl(s)
        self._tab_pc(s)
        self._tab_cash(s)
        self._tab_checks(res)
        self._tab_actions(s)
        self.update_idletasks()
        self.canvas.yview_moveto(0.0)

    def _tree(self, parent, cols, widths, height=10) -> ttk.Treeview:
        fr = tk.Frame(parent, bg=WHITE)
        t = ttk.Treeview(fr, columns=[c for c, _ in cols], show="headings", height=height, selectmode="browse")
        for (cid, label), w in zip(cols, widths):
            t.heading(cid, text=label, anchor="w" if cid == cols[0][0] else "e")
            t.column(cid, width=w, anchor="w" if cid == cols[0][0] else "e", stretch=True)
        t.tag_configure("pos", foreground=GREEN)
        t.tag_configure("neg", foreground=RED)
        t.tag_configure("tot", background=LIGHT, font=self.f_b)
        t.pack(fill="both", expand=True)
        fr.pack(fill="both", expand=True, padx=12, pady=12)
        return t

    def _pane(self, title: str) -> tk.Frame:
        f = tk.Frame(self.nb, bg=WHITE)
        self.nb.add(f, text=title)
        return f

    def _tab_overview(self, s: dict) -> None:
        f = self._pane("Overview")
        row = tk.Frame(f, bg=WHITE)
        row.pack(fill="x", padx=12, pady=12)
        for i, (title, legend) in enumerate((("Revenue by month", [(TEAL, "Actual"), (AMBER, "Budget"), (MID, "Prior year")]),
                                             ("Revenue & EBITDA by profit centre", [(NAVY, "Revenue"), (TEAL, "EBITDA")]))):
            col = tk.Frame(row, bg=WHITE)
            col.grid(row=0, column=i, sticky="nsew", padx=(0 if i == 0 else 16, 0))
            row.columnconfigure(i, weight=1, uniform="c")
            tk.Label(col, text=title, font=self.f_h, fg=TEAL, bg=WHITE, anchor="w").pack(fill="x")
            lg = tk.Frame(col, bg=WHITE)
            lg.pack(fill="x")
            for colr, lab in legend:
                tk.Frame(lg, bg=colr, width=11, height=11).pack(side="left", padx=(0, 4))
                tk.Label(lg, text=lab + "   ", font=self.f_s, fg=MID, bg=WHITE).pack(side="left")
            cv = tk.Canvas(col, width=560, height=250, bg=WHITE, highlightthickness=0)
            cv.pack(fill="x")
            (self._line_chart if i == 0 else self._bar_chart)(cv, s["series"] if i == 0 else s["pcs"])
        tk.Label(f, text="Headlines", font=self.f_h, fg=TEAL, bg=WHITE, anchor="w").pack(fill="x", padx=12)
        for h in s["headlines"]:
            tk.Label(f, text="•  " + h, font=self.f_n, bg=WHITE, fg=INK, anchor="w", justify="left", wraplength=1150).pack(fill="x", padx=18, pady=2)
        tk.Frame(f, bg=WHITE, height=10).pack()

    def _tab_pnl(self, s: dict) -> None:
        f = self._pane("P&L")
        t = self._tree(f, [("l", s["currency"]), ("a", "Actual"), ("b", "Budget"), ("vb", "Fav/(Adv)"), ("vbp", "%"),
                           ("p", "Prior year"), ("vp", "Fav/(Adv)"), ("vpp", "%")], [230, 110, 110, 110, 70, 110, 110, 70], 9)
        for r in s["pnl"]:
            tag = "tot" if r["label"] in ("Gross profit", "EBITDA", "Profit after tax") else ("pos" if r["var_b"] >= 0 else "neg")
            t.insert("", "end", values=(r["label"], fmt(r["actual"]), fmt(r["budget"]), fmt(r["var_b"]), pct(r["var_b_pct"]),
                                        fmt(r["py"]), fmt(r["var_p"]), pct(r["var_p_pct"])), tags=(tag,))
        tk.Label(f, text="Variance = favourable (+) / adverse (-) to profit, for income and cost lines alike.", font=self.f_s, fg=MID,
                 bg=WHITE).pack(anchor="w", padx=14, pady=(0, 10))
        self.tree_pnl = t

    def _tab_pc(self, s: dict) -> None:
        f = self._pane("Profit centres")
        t = self._tree(f, [("n", "Profit centre"), ("r", "Revenue"), ("rb", "vs budget"), ("rp", "vs PY"), ("e", "EBITDA"),
                           ("eb", "EBITDA vs budget"), ("m", "EBITDA margin")], [300, 110, 90, 90, 110, 130, 110], 8)
        for r in s["pcs"]:
            vb = (r["rev"] / r["rev_b"] - 1) if r["rev_b"] else None
            vp = (r["rev"] / r["rev_p"] - 1) if r["rev_p"] else None
            eb = r["ebitda"] - r["ebitda_b"]
            t.insert("", "end", values=(f"{r['name']}  ({r['code']})", fmt(r["rev"]), pct(vb), pct(vp), fmt(r["ebitda"]), fmt(eb),
                                        pct(r["margin"], False)), tags=("pos" if eb >= 0 else "neg",))
        self.tree_pc = t

    def _tab_cash(self, s: dict) -> None:
        f = self._pane("Cash & KPIs")
        row = tk.Frame(f, bg=WHITE)
        row.pack(fill="both", expand=True)
        l = tk.Frame(row, bg=WHITE)
        l.pack(side="left", fill="both", expand=True)
        r = tk.Frame(row, bg=WHITE)
        r.pack(side="left", fill="both", expand=True)
        tk.Label(l, text="Cash flow (indirect)", font=self.f_h, fg=TEAL, bg=WHITE).pack(anchor="w", padx=12, pady=(10, 0))
        t1 = self._tree(l, [("l", s["currency"]), ("v", "Amount")], [260, 120], 12)
        for c in s["cash"]:
            t1.insert("", "end", values=(c["label"], fmt(c["value"])), tags=("tot",) if c["label"] in ("Net cash from operations", "Closing cash") else ())
        tk.Label(r, text="Working capital & leverage", font=self.f_h, fg=TEAL, bg=WHITE).pack(anchor="w", padx=12, pady=(10, 0))
        t2 = self._tree(r, [("l", "Metric"), ("o", "Opening"), ("c", "Closing")], [250, 100, 100], 12)

        def rf(v, k):
            return f"{v:.0f}" if k == "d" else f"{v:.2f}x" if k == "x" else f"{v * 100:.1f}%" if k == "p" else fmt(v)
        for x in s["ratios"]:
            t2.insert("", "end", values=(x["label"], rf(x["open"], x["kind"]), rf(x["close"], x["kind"])))
        self.tree_cash, self.tree_ratio = t1, t2

    def _tab_checks(self, res: dict) -> None:
        f = self._pane("Checks")
        t = self._tree(f, [("c", "Input validation control"), ("r", "Result")], [700, 100], 10)
        for c in res["checks"]:
            t.insert("", "end", values=(c["name"], "PASS" if c["ok"] else "FAIL"), tags=("pos" if c["ok"] else "neg",))
        tk.Label(f, text="The Excel outputs also contain their own Checks sheets (13 in the MIS pack, 16 in the financial statements) "
                         "that recalculate when opened.", font=self.f_s, fg=MID, bg=WHITE).pack(anchor="w", padx=14, pady=(0, 10))
        self.tree_checks = t

    def _tab_actions(self, s: dict) -> None:
        f = self._pane("Actions")
        if not s["actions"]:
            tk.Label(f, text="No material adverse variances.", bg=WHITE, fg=MID).pack(padx=14, pady=14, anchor="w")
            return
        for a in s["actions"]:
            row = tk.Frame(f, bg=WHITE, highlightthickness=1, highlightbackground="#E5EBF0")
            row.pack(fill="x", padx=14, pady=5)
            tk.Label(row, text=a["issue"], font=self.f_b, fg=NAVY, bg=WHITE, anchor="w", justify="left", wraplength=1100).pack(fill="x", padx=10, pady=(8, 0))
            tk.Label(row, text="→  " + a["action"], font=self.f_n, fg=INK, bg=WHITE, anchor="w", justify="left", wraplength=1100).pack(fill="x", padx=10, pady=(0, 8))

    # ---- charts
    def _line_chart(self, cv: tk.Canvas, s: dict) -> None:
        W, H, L, R, T, B = 560, 250, 54, 10, 10, 26
        n = len(s["months"])
        allv = s["rev_actual"] + s["rev_budget"] + s["rev_py"]
        lo, hi = min(allv) * 0.9, max(allv) * 1.04
        x = lambda i: L + (W - L - R) * i / max(1, n - 1)  # noqa: E731
        y = lambda v: T + (H - T - B) * (1 - (v - lo) / (hi - lo))  # noqa: E731
        for k in range(5):
            v = lo + (hi - lo) * k / 4
            cv.create_line(L, y(v), W - R, y(v), fill="#E5EBF0")
            cv.create_text(L - 6, y(v), text=f"{v / 1e6:.2f}m", anchor="e", fill=MID, font=self.f_s)
        for i, m in enumerate(s["months"]):
            cv.create_text(x(i), H - 10, text=m, fill=MID, font=self.f_s)
        for vals, colr, wd, dash in ((s["rev_py"], MID, 2, (4, 3)), (s["rev_budget"], AMBER, 2, None), (s["rev_actual"], TEAL, 3, None)):
            pts = [c for i, v in enumerate(vals) for c in (x(i), y(v))]
            cv.create_line(*pts, fill=colr, width=wd, dash=dash, smooth=False)

    def _bar_chart(self, cv: tk.Canvas, p: list) -> None:
        W, H, L, R, T, B = 560, 250, 54, 10, 10, 34
        hi = max(r["rev"] for r in p) * 1.1 or 1
        y = lambda v: T + (H - T - B) * (1 - max(v, 0) / hi)  # noqa: E731
        gw = (W - L - R) / len(p)
        bw = gw * 0.32
        for k in range(5):
            v = hi * k / 4
            cv.create_line(L, y(v), W - R, y(v), fill="#E5EBF0")
            cv.create_text(L - 6, y(v), text=f"{v / 1e6:.1f}m", anchor="e", fill=MID, font=self.f_s)
        for i, r in enumerate(p):
            gx = L + gw * i + gw * 0.14
            cv.create_rectangle(gx, y(r["rev"]), gx + bw, y(0), fill=NAVY, outline="")
            cv.create_rectangle(gx + bw + 3, y(r["ebitda"]), gx + 2 * bw + 3, y(0), fill=TEAL, outline="")
            cv.create_text(L + gw * i + gw / 2, H - 14, text=r["code"], fill=INK, font=self.f_b)

    # ---- downloads
    def download(self, path: str) -> Path | None:
        try:
            dest = unique_path(downloads_dir(), Path(path).name)
            shutil.copy2(path, dest)
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Download", f"Could not save the file: {exc}")
            return None
        self.status.set(f"Saved to Downloads:  {dest}")
        if messagebox.askyesno("Downloaded", f"Saved to your Downloads folder:\n{dest}\n\nOpen it now?"):
            open_path(dest)
        return dest

    def download_all(self) -> Path | None:
        if not self.result:
            return None
        try:
            dest = unique_path(downloads_dir(), "MIS_Outputs.zip")
            with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as zf:
                for f in self.result["files"]:
                    zf.write(f["path"], f["name"])
        except Exception as exc:  # noqa: BLE001
            messagebox.showerror("Download", f"Could not create the ZIP: {exc}")
            return None
        self.status.set(f"Saved to Downloads:  {dest}")
        messagebox.showinfo("Downloaded", f"All outputs saved as one ZIP in your Downloads folder:\n{dest}")
        return dest

    def on_exit(self) -> None:
        try:
            self.after_cancel(self._poll_id)
        except Exception:  # noqa: BLE001
            pass
        if self._thread is not None:
            self._thread.join(timeout=30)
        shutil.rmtree(self._tmp, ignore_errors=True)
        self.destroy()


def run(demo: bool = False) -> int:
    if IS_WIN:
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)  # crisp text on high-DPI screens
        except Exception:  # noqa: BLE001
            pass
    app = MISApp()
    if IS_WIN:  # tuck the console window away once the app window is up
        try:
            import ctypes
            hwnd = ctypes.windll.kernel32.GetConsoleWindow()
            if hwnd:
                ctypes.windll.user32.ShowWindow(hwnd, 6)
        except Exception:  # noqa: BLE001
            pass
    if demo:
        app.after(400, lambda: app.start_generation(True))
    app.lift()
    app.attributes("-topmost", True)
    app.after(600, lambda: app.attributes("-topmost", False))
    app.mainloop()
    return 0
