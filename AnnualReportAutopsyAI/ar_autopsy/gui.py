"""Windows desktop interface (Tkinter)."""
import os
import copy
import queue
import sys
import threading
import time
import tkinter as tk
import webbrowser
from datetime import date
from tkinter import filedialog, messagebox, ttk

from . import APP_NAME, CREDIT, __version__, ai, charts, config, pipeline, prices, report, valuation
from .technical_tab import TechnicalTab
from .charts import AMBER, BLUE, GREEN, INK, MUTED, NAVY, RED
from .nse import NSEClient

NSE_PAGE = config.NSE_HOSTS[0] + "/companies-listing/corporate-filings-annual-reports"
BG, SIDE, LINE, GOLD = "#f1f5f9", "#ffffff", "#e2e8f0", "#fbbf24"
FONT = "Segoe UI"
SEVERITY_BG = {"HIGH": "#fee2e2", "MEDIUM": "#fef3c7", "LOW": "#e0f2fe"}


KEY_NOTES = {
    "claude": "Key from the Claude Console. Figures and matching report pages are sent to Anthropic.",
    "gemini": "Key from Google AI Studio. On the free tier Google may use and human-review what is sent, "
              "so do not use it for confidential files.",
}


class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.scale = max(1.0, self.winfo_fpixels("1i") / 96)
        self.title(f"{APP_NAME} {__version__} - {CREDIT}")
        w = min(int(1320 * self.scale), self.winfo_screenwidth() - 40)
        h = min(int(840 * self.scale), self.winfo_screenheight() - 80)
        self.geometry(f"{w}x{h}")
        self.minsize(min(int(1040 * self.scale), w), min(int(640 * self.scale), h))
        self.configure(bg=BG)
        self.q: queue.Queue = queue.Queue()
        self.result = None
        self.pages: list[str] = []
        self.summary = ""
        self.busy = False
        self.client = None
        self.generation, self.started = 0, time.monotonic()
        self.price_range = None
        self._style()
        self._build()
        self.after(100, self._poll)

    def px(self, n):
        return int(n * self.scale)

    # ------------------------------------------------------------------ look
    def _style(self):
        st = ttk.Style(self)
        st.theme_use("clam")
        st.configure(".", font=(FONT, 10), background=BG, foreground=INK)
        st.configure("Side.TFrame", background=SIDE)
        st.configure("Side.TLabel", background=SIDE, foreground=MUTED, font=(FONT, 9, "bold"))
        st.configure("Side.TCheckbutton", background=SIDE)
        st.map("Side.TCheckbutton", background=[("active", SIDE)])
        for name, bg, fg, hover in (("Accent", BLUE, "white", "#1d4ed8"), ("Soft", "#eef2ff", NAVY, "#dbe4ff")):
            st.configure(f"{name}.TButton", background=bg, foreground=fg, borderwidth=0, focusthickness=0,
                         padding=(10, 7), font=(FONT, 10, "bold" if name == "Accent" else "normal"))
            st.map(f"{name}.TButton", background=[("disabled", "#cbd5e1"), ("active", hover)],
                   foreground=[("disabled", "#64748b")])
        st.configure("TEntry", fieldbackground="white", bordercolor=LINE, lightcolor=LINE, padding=5)
        st.configure("TCombobox", fieldbackground="white", bordercolor=LINE, padding=4)
        st.configure("TSpinbox", fieldbackground="white", bordercolor=LINE, padding=4, arrowsize=12)
        st.configure("TNotebook", background=BG, borderwidth=0, tabmargins=(0, 0, 0, 0))
        st.configure("TNotebook.Tab", padding=(18, 8), background="#e2e8f0", foreground=MUTED, borderwidth=0,
                     font=(FONT, 10, "bold"))
        st.map("TNotebook.Tab", background=[("selected", "white")], foreground=[("selected", BLUE)],
               padding=[("selected", (18, 8))], expand=[("selected", (0, 0, 0, 0))])
        st.configure("Treeview", background="white", fieldbackground="white", rowheight=self.px(28),
                     borderwidth=0, font=(FONT, 10))
        st.configure("Treeview.Heading", background=NAVY, foreground="white", font=(FONT, 10, "bold"),
                     borderwidth=0, padding=(6, 6))
        st.map("Treeview.Heading", background=[("active", NAVY)])

    # ------------------------------------------------------------------ layout
    def _build(self):
        self._header()
        foot = tk.Frame(self, bg=NAVY)
        foot.pack(side="bottom", fill="x")
        self.status = tk.Label(foot, text="Ready. Without an API key all analysis stays on this PC; with one, "
                                          "analysis data and matching report pages go to the AI provider you pick.",
                               bg=NAVY, fg="#cbd5e1", font=(FONT, 9), anchor="w", padx=12, pady=5)
        self.status.pack(side="left", fill="x", expand=True)
        tk.Label(foot, text=CREDIT, bg=NAVY, fg=GOLD, font=(FONT, 9, "bold"), padx=12).pack(side="right")

        body = tk.Frame(self, bg=BG)
        body.pack(fill="both", expand=True)
        self._sidebar(body)
        main = tk.Frame(body, bg=BG)
        main.pack(side="left", fill="both", expand=True, padx=12, pady=10)
        self.headline = tk.Label(main, text="Enter a company, or load a sample dataset.", bg=BG, fg=NAVY,
                                 font=(FONT, 15, "bold"), anchor="w")
        self.headline.pack(fill="x")
        self.cards = tk.Canvas(main, height=self.px(104), bg=BG, highlightthickness=0)
        self.cards.pack(fill="x", pady=(6, 8))
        self.cards.bind("<Configure>", lambda _e: self.draw_cards())
        self.nb = nb = ttk.Notebook(main)
        nb.pack(fill="both", expand=True)
        self.analysis_box = self._text_tab(nb, "Dashboard")
        self._verdict_tab(nb)
        self._chart_tab(nb)
        self._price_tab(nb)
        self.technical = TechnicalTab(self, nb)
        fin = tk.Frame(nb, bg="white")
        nb.add(fin, text="Financials")
        self.fin_tree = self._tree(fin, ("Metric",), (240,))
        flags = tk.Frame(nb, bg="white")
        nb.add(flags, text="Red flags")
        self.flag_tree = self._tree(flags, ("Severity", "Flag", "Detail"), (90, 320, 760))
        for level, colour in SEVERITY_BG.items():
            self.flag_tree.tag_configure(level, background=colour)
        self.text_box = self._text_tab(nb, "Annual report")
        self._ask_tab(nb)

    def _header(self):
        head = tk.Canvas(self, height=self.px(72), bg=NAVY, highlightthickness=0)
        head.pack(side="top", fill="x")

        def paint(event):
            head.delete("all")
            s = charts.TkSurface(head, self.scale)
            w = event.width / self.scale
            s.circle(36, 36, 20, BLUE)
            for i, height in enumerate((10, 17, 24)):
                s.rect(26 + i * 8, 47 - height, 31 + i * 8, 47, "white")
            s.text(68, 27, APP_NAME, 24, "white", "start", True)
            s.text(68, 52, "Forensic screening of NSE-listed companies from their own filings", 12, "#94a3b8", "start")
            s.text(w - 20, 28, "Conceptualised and Developed by", 12, "#cbd5e1", "end")
            s.text(w - 20, 50, "CA Randal Rodrigues", 19, GOLD, "end", True)
            s.rect(0, 69, w, 72, BLUE)

        head.bind("<Configure>", paint)

    def _sidebar(self, parent):
        side = ttk.Frame(parent, style="Side.TFrame", padding=14, width=self.px(268))
        side.pack(side="left", fill="y")
        side.pack_propagate(False)

        def label(text, top=12):
            ttk.Label(side, text=text, style="Side.TLabel").pack(anchor="w", pady=(top, 3))

        label("COMPANY NAME / SYMBOL / CIN / ISIN", 0)
        self.query = ttk.Entry(side)
        self.query.pack(fill="x")
        self.query.bind("<Return>", lambda _e: self.search())
        self.query.focus()
        row = ttk.Frame(side, style="Side.TFrame")
        row.pack(fill="x", pady=(10, 4))
        ttk.Label(row, text="NUMBER OF YEARS", style="Side.TLabel").pack(side="left")
        self.years = tk.IntVar(value=5)
        ttk.Spinbox(row, from_=2, to=10, width=4, textvariable=self.years).pack(side="right")
        self.with_pdf = tk.BooleanVar(value=True)
        ttk.Checkbutton(side, text="Analyse annual report PDF", variable=self.with_pdf,
                        style="Side.TCheckbutton").pack(anchor="w", pady=4)

        def button(text, command, style="Soft", track=True, pad=3):
            b = ttk.Button(side, text=text, command=command, style=f"{style}.TButton", cursor="hand2")
            b.pack(fill="x", pady=pad)
            if track:
                self.buttons.append(b)
            return b

        self.buttons: list = []
        button("Run autopsy", self.search, "Accent", pad=(6, 3))
        label("SAMPLE DATASETS (OFFLINE)")
        self.sample = ttk.Combobox(side, state="readonly", values=[s["symbol"] for s in pipeline.samples()])
        self.sample.pack(fill="x")
        button("Load sample", self.load_sample)
        label("YOUR OWN FILES")
        button("Import XBRL / PDF...", self.import_files)
        button("Open NSE filings page", lambda: webbrowser.open(NSE_PAGE), track=False)
        label("REPORTS")
        button("Export HTML, PDF, Word, Excel", self.export)
        label("AI API KEY (OPTIONAL)")
        labels = [p[0] for p in ai.PROVIDERS.values()]
        self.keys = {name: next((os.environ[v] for v in p[3] if os.environ.get(v)), "")
                     for name, p in ai.PROVIDERS.items()}
        start = next((n for n, k in self.keys.items() if k), "claude")
        self.provider_box = ttk.Combobox(side, values=labels, state="readonly")
        self.provider_box.set(ai.PROVIDERS[start][0])
        self.provider_box.pack(fill="x", pady=(0, 4))
        self.provider_box.bind("<<ComboboxSelected>>", lambda _e: self.switch_provider())
        self.provider = start
        self.key = ttk.Entry(side, show="*")
        self.key.pack(fill="x")
        self.key.insert(0, self.keys[start])
        self.key_note = tk.Label(side, bg="white", fg=charts.MUTED, font=(FONT, 8), anchor="w", justify="left",
                                 wraplength=self.px(245), text=KEY_NOTES[start])
        self.key_note.pack(fill="x", pady=(3, 0))

    def switch_provider(self):
        """Each provider keeps its own key, so a key is never sent to the other company."""
        self.keys[self.provider] = self.key.get().strip()
        self.provider = next(n for n, p in ai.PROVIDERS.items() if p[0] == self.provider_box.get())
        self.key.delete(0, "end")
        self.key.insert(0, self.keys[self.provider])
        self.key_note.config(text=KEY_NOTES[self.provider])

    def _scrolled(self, parent, widget):
        bar = ttk.Scrollbar(parent, orient="vertical", command=widget.yview)
        widget.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        widget.pack(side="left", fill="both", expand=True)
        return widget

    def _textbox(self, parent):
        box = tk.Text(parent, wrap="word", state="disabled", font=(FONT, 11), bg="white", fg=INK,
                      relief="flat", padx=18, pady=14, spacing1=2, spacing3=2)
        box.tag_configure("title", font=(FONT, 13, "bold"), foreground=NAVY, spacing1=10, spacing3=4)
        box.tag_configure("high", foreground=RED)
        box.tag_configure("medium", foreground="#b45309")
        box.tag_configure("low", foreground=BLUE)
        box.tag_configure("muted", foreground=MUTED, font=(FONT, 9))
        return self._scrolled(parent, box)

    def _text_tab(self, nb, title):
        frame = tk.Frame(nb, bg="white")
        nb.add(frame, text=title)
        return self._textbox(frame)

    def _verdict_tab(self, nb):
        frame = tk.Frame(nb, bg="white")
        nb.add(frame, text="Verdict")
        self.verdict_canvas = tk.Canvas(frame, height=self.px(214), bg="white", highlightthickness=0)
        self.verdict_canvas.pack(fill="x", padx=8, pady=(8, 0))
        self.verdict_canvas.bind("<Configure>", lambda _e: self.draw_verdict())
        holder = tk.Frame(frame, bg="white")
        holder.pack(fill="both", expand=True)
        self.verdict_box = self._textbox(holder)

    def draw_verdict(self):
        cv = self.verdict_canvas
        cv.delete("all")
        width = cv.winfo_width() / self.scale
        v = self.result.get("verdict") if self.result else None
        if width < 100 or not v:
            return
        s = charts.TkSurface(cv, self.scale)
        badge = min(280, width * 0.32)
        charts.badge(s, v, 4, 6, badge, 200)
        parts = [(n, v["pillars"].get(n, {}).get("score")) for n in valuation.WEIGHTS]
        charts.draw(s, {"title": "Scorecard (out of 100)", "kind": "scores", "parts": parts, "note": ""},
                    badge + 14, 6, width - badge - 20, 200)

    def _verdict_text(self):
        v = self.result.get("verdict")
        if not v:
            return self._write(self.verdict_box, [])
        out = [(ai.verdict_line(v) + "\n", "title")]
        if v["score"] is not None:
            out.append((v["why"] + "\n", None))
        out += [(x + "\n", "medium") for x in v["limits"]]
        if v["for"]:
            out += [("In favour\n", "title")] + [(f"+  {x}\n", None) for x in v["for"]]
        if v["against"]:
            out += [("Against\n", "title")] + [(f"-  {x}\n", "high") for x in v["against"]]
        for label, value in valuation.lines(self.result):
            out.append((f"{label}: {value}\n", None) if value else (label.capitalize() + "\n", "title"))
        out.append(("\n" + v["caveat"], "muted"))
        self._write(self.verdict_box, out)

    def _chart_tab(self, nb):
        frame = tk.Frame(nb, bg=BG)
        nb.add(frame, text="Charts")
        self.canvas = self._scrolled(frame, tk.Canvas(frame, bg=BG, highlightthickness=0, yscrollincrement=20))
        self.canvas.bind("<Configure>", lambda _e: self.draw())
        for event, step in (("<MouseWheel>", None), ("<Button-4>", -3), ("<Button-5>", 3)):
            self.canvas.bind(event, lambda e, st=step: self.canvas.yview_scroll(
                st if st is not None else (-3 if e.delta > 0 else 3), "units"))

    def _price_tab(self, nb):
        frame = tk.Frame(nb, bg="white")
        nb.add(frame, text="Share price")
        bar = tk.Frame(frame, bg="white")
        bar.pack(fill="x", padx=12, pady=(10, 4))
        self.range_buttons = {}
        for label, value in (("1Y", 1), ("3Y", 3), ("5Y", 5), ("All", None)):
            b = ttk.Button(bar, text=label, width=4, style="Soft.TButton",
                           command=lambda v=value: self.set_range(v), cursor="hand2")
            b.pack(side="left", padx=2)
            self.range_buttons[value] = b
        self.adjusted = tk.BooleanVar(value=True)
        ttk.Checkbutton(bar, text="Adjust for splits and bonuses", variable=self.adjusted,
                        command=self.draw_price, style="Side.TCheckbutton").pack(side="left", padx=12)
        b = ttk.Button(bar, text="Refresh from NSE", style="Soft.TButton", command=self.refresh_price)
        b.pack(side="right")
        self.buttons.append(b)
        self.price_info = tk.Label(frame, text="Run an analysis to see the share price.", bg="white", fg=INK,
                                   font=(FONT, 10), anchor="w", justify="left")
        self.price_info.pack(fill="x", padx=14)
        self.price_info.bind("<Configure>", lambda e: self.price_info.config(wraplength=e.width - 10))
        self.price_canvas = tk.Canvas(frame, bg="white", highlightthickness=0)
        self.price_canvas.pack(fill="both", expand=True, padx=8, pady=8)
        self.price_canvas.bind("<Configure>", lambda _e: self.draw_price())
        self.price_canvas.bind("<Motion>", self.hover)
        self.price_canvas.bind("<Leave>", lambda _e: self.price_canvas.delete("hover"))

    def _ask_tab(self, nb):
        ask = tk.Frame(nb, bg="white")
        nb.add(ask, text="Ask AI")
        row = tk.Frame(ask, bg="white")
        row.pack(fill="x", padx=12, pady=10)
        self.question = ttk.Entry(row, font=(FONT, 11))
        self.question.pack(side="left", fill="x", expand=True)
        self.question.bind("<Return>", lambda _e: self.ask())
        b = ttk.Button(row, text="Ask", command=self.ask, style="Accent.TButton")
        b.pack(side="left", padx=(8, 0))
        self.buttons.append(b)
        holder = tk.Frame(ask, bg="white")
        holder.pack(fill="both", expand=True)
        self.answers = self._textbox(holder)

    def _tree(self, parent, cols, widths):
        tree = ttk.Treeview(parent, columns=cols, show="headings")
        ys = ttk.Scrollbar(parent, orient="vertical", command=tree.yview)
        xs = ttk.Scrollbar(parent, orient="horizontal", command=tree.xview)
        tree.configure(yscrollcommand=ys.set, xscrollcommand=xs.set)
        ys.pack(side="right", fill="y")
        xs.pack(side="bottom", fill="x")
        tree.pack(fill="both", expand=True)
        for c, w in zip(cols, widths):
            tree.heading(c, text=c)
            tree.column(c, width=self.px(w), stretch=False)
        tree.tag_configure("odd", background="#f8fafc")
        return tree

    @staticmethod
    def _write(box, chunks, append=False):
        """chunks = [(text, tag or None), ...]"""
        box.configure(state="normal")
        if not append:
            box.delete("1.0", "end")
        for text, tag in chunks:
            box.insert("end", text, (tag,) if tag else ())
        box.configure(state="disabled")
        box.see("end" if append else "1.0")

    # ------------------------------------------------------------------ background work
    def _run(self, job, done):
        if self.busy:
            return
        self.busy = True
        self.started = time.monotonic()
        for b in self.buttons:
            b.state(["disabled"])

        def worker():
            try:
                self.q.put(("done", done, job(lambda m: self.q.put(("status", m)))))
            except Exception as e:  # shown to the user; nothing is silently swallowed
                self.q.put(("error", str(e) or type(e).__name__))

        threading.Thread(target=worker, daemon=True).start()

    def _poll(self):
        try:
            while True:
                msg = self.q.get_nowait()
                if msg[0] == "later":
                    _, generation, kind, payload = msg
                    if generation == self.generation:  # otherwise the user has moved on
                        self._later(kind, payload)
                    continue
                if msg[0] == "status":
                    self.status.config(text=msg[1])
                    continue
                self.busy = False
                for b in self.buttons:
                    b.state(["!disabled"])
                if msg[0] == "error":
                    self.status.config(text="Stopped: " + msg[1])
                    messagebox.showerror(APP_NAME, msg[1])
                else:
                    msg[1](msg[2])
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _nse(self):
        self.client = self.client or NSEClient()
        return self.client

    def _years(self) -> int:
        try:
            value = self.years.get()
        except tk.TclError:
            value = 5
        value = min(10, max(2, value))
        self.years.set(value)
        return value

    # ------------------------------------------------------------------ actions
    def search(self):
        query = self.query.get()
        self._run(lambda p: (p("Looking up the company..."), pipeline.find_companies(query, self._nse()))[1],
                  self._choose)

    def _choose(self, hits):
        if len(hits) == 1 and hits[0].get("score", 1.0) >= 0.9:
            return self._analyse(hits[0])
        win = tk.Toplevel(self)
        win.title("Which company?")
        win.transient(self)
        box = tk.Listbox(win, width=70, height=min(10, len(hits)), font=(FONT, 11))
        box.pack(padx=12, pady=12)
        for h in hits:
            box.insert("end", f"{h['symbol']}  -  {h['name']}")
        box.selection_set(0)

        def pick(_e=None):
            if box.curselection():
                chosen = hits[box.curselection()[0]]
                win.destroy()
                self._analyse(chosen)

        box.bind("<Double-Button-1>", pick)
        ttk.Button(win, text="Analyse", command=pick, style="Accent.TButton").pack(pady=(0, 12))

    def _analyse(self, company):
        years, pdf, key, who = self._years(), self.with_pdf.get(), self.key.get().strip(), self.provider
        client = self._nse()

        def job(p):
            result, pages = pipeline.run(company, client, years, False, p)
            return result, pages, (ai.offline_summary(result), "offline")

        self._run(job, lambda payload: self.show_then_finish(payload, client if pdf else None, key, who))

    def load_sample(self):
        symbol, key, years, who = self.sample.get(), self.key.get().strip(), self._years(), self.provider
        if not symbol:
            return messagebox.showinfo(APP_NAME, "Pick a sample dataset first.")

        def job(p):
            result, pages = pipeline.run_sample(symbol, years)
            return result, pages, (ai.offline_summary(result), "offline")

        self._run(job, lambda payload: self.show_then_finish(payload, None, key, who))

    def import_files(self):
        paths = filedialog.askopenfilenames(
            title="XBRL results and/or annual report (one company)",
            filetypes=[("Filings", "*.xml *.pdf *.zip"), ("All files", "*.*")])
        if not paths:
            return
        key, years, who = self.key.get().strip(), self._years(), self.provider

        def job(p):
            result, pages = pipeline.run_files(list(paths), self.query.get().strip(), p, years)
            return result, pages, (ai.offline_summary(result), "offline")

        self._run(job, lambda payload: self.show_then_finish(payload, None, key, who))

    def refresh_price(self):
        if not self.result:
            return messagebox.showinfo(APP_NAME, "Run an analysis first.")
        result, years, client = self.result, self._years(), self._nse()
        if result["company"].get("symbol") in (None, "", "IMPORT"):
            return messagebox.showinfo(APP_NAME, "These imported files have no NSE symbol.")

        def job(p):
            copy = dict(result, notes=[], prices=None)
            pipeline.load_prices(copy, client, years, p)
            if not copy["prices"]:
                raise RuntimeError(" ".join(copy["notes"]))
            valuation.evaluate(copy, copy["prices"])
            return copy

        def done(copy):
            for k in ("prices", "valuation", "growth", "dupont", "verdict"):
                result[k] = copy[k]
            result["notes"] += copy["notes"]
            self.summary = ai.offline_summary(result)
            self._dashboard()
            self._verdict_text()
            self.draw_verdict()
            self.draw_cards()
            self.draw()
            self.draw_price()
            self.status.config(text="Share price updated from NSE.")

        self._run(job, done)

    def show_then_finish(self, payload, report_client, key, who):
        """Show the figures at once; read the annual report and ask the AI in the background."""
        self.generation += 1
        generation = self.generation
        self.show(payload)
        result, pages = payload[0], payload[1]
        first = time.monotonic() - self.started
        if not report_client and not key:
            self.status.config(text=f"Done in {first:.0f} s. Analysis engine: offline.")
            return
        work = copy.deepcopy(result)
        if report_client and result.get("verdict"):
            result["verdict"]["pending"] = True
            result["verdict"]["limits"].insert(0, "PROVISIONAL: the annual report is still being read, "
                                                  "so the score and signal can change.")
            self._verdict_text()
            self.draw_verdict()
            self.draw_cards()
        waiting = "Reading the annual report" if report_client else "Waiting for the AI"
        self.status.config(text=f"Figures ready in {first:.0f} s. {waiting}...")

        def worker():
            try:
                tell = lambda m: self.q.put(("later", generation, "status", m))
                found = pipeline.add_report(work, report_client, tell) if report_client else pages
                if key:
                    tell("Waiting for the AI to write the analysis...")
                self.q.put(("later", generation, "done", (work, found, ai.summarise(work, found, key, who))))
            except Exception as e:  # shown in the status bar and the notes
                self.q.put(("later", generation, "error", str(e) or type(e).__name__))

        threading.Thread(target=worker, daemon=True).start()

    def _later(self, kind, payload):
        if kind == "status":
            self.status.config(text=payload)
        elif kind == "error":
            self.result["notes"].append(f"Annual report / AI step failed: {payload}")
            self._dashboard()
            self.status.config(text="The second step failed: " + payload[:120])
        else:
            tab = self.nb.select()
            answers = self.answers.get("1.0", "end-1c")
            self.show(payload)
            if answers.strip():  # keep questions asked while the report was loading
                self._write(self.answers, [(answers + "\n", None)])
            self.nb.select(tab)
            self.status.config(text=f"Done in {time.monotonic() - self.started:.0f} s. "
                                    f"Analysis engine: {payload[2][1]}.")

    def show(self, payload):
        self.result, self.pages, (self.summary, engine) = payload
        r, c = self.result, self.result["company"]
        self.headline.config(text=f"{c.get('name')} ({c.get('symbol')})   CIN {c.get('cin') or 'n/a'}   |   "
                                  + ("consolidated" if c.get("consolidated") else "standalone"))
        self._dashboard()
        self.flag_tree.delete(*self.flag_tree.get_children())
        for f in r["flags"]:
            level = f["severity"].upper()
            self.flag_tree.insert("", "end", values=(level, f["title"], f["detail"]), tags=(level,))
        rows = report.table_rows(r)
        self.fin_tree.delete(*self.fin_tree.get_children())
        if rows:
            self.fin_tree.configure(columns=rows[0])
            for i, name in enumerate(rows[0]):
                self.fin_tree.heading(name, text=name, anchor="w" if i == 0 else "e")
                self.fin_tree.column(name, width=self.px(250 if i == 0 else 110), anchor="w" if i == 0 else "e",
                                     stretch=False)
            for i, row in enumerate(rows[1:]):
                self.fin_tree.insert("", "end", values=row, tags=("odd",) if i % 2 else ())
        t = r["text"]
        if t:
            out = [(f"{t['pages']} pages read.\n", "muted")]
            for f in t["audit_findings"]:
                out += [(f"{f['severity'].upper()}: {f['title']} (page {f['page']})\n", "title"), (f["excerpt"] + "\n", None)]
            for k, v in t["topics"].items():
                out += [(f"{k} - page {v['page']}, {v['mentions']} mentions\n", "title"), (v["excerpt"] + "\n", None)]
        else:
            out = [("No annual report PDF was analysed. See the notes on the Dashboard tab.", None)]
        self._write(self.text_box, out)
        self._write(self.answers, [])
        self.price_range = None
        self.technical.set_company(self.result)
        self._verdict_text()
        self.draw_verdict()
        self.draw_cards()
        self.canvas.yview_moveto(0)
        self.draw()
        self.draw_price()
        self.status.config(text=f"Done. Analysis engine: {engine}.")

    def _dashboard(self):
        r = self.result
        tags = {"[HIGH]": "high", "[MEDIUM]": "medium", "[LOW]": "low"}
        out = [("Notes to read first\n", "title")] if r["notes"] else []
        out += [(f"- {n}\n", None) for n in r["notes"][:2]]
        out.append(("Analysis\n", "title"))
        for line in self.summary.split("\n"):
            tag = next((t for mark, t in tags.items() if mark in line), None)
            if line in ("Red flags:", "Strengths:"):
                tag = "title"
            out.append((line + "\n", tag))
        if r["notes"][2:]:
            out.append(("Other notes\n", "title"))
            out += [(f"- {n}\n", None) for n in r["notes"][2:]]
        out.append(("\n" + report.DISCLAIMER, "muted"))
        self._write(self.analysis_box, out)

    # ------------------------------------------------------------------ drawing
    def draw_cards(self):
        cv = self.cards
        cv.delete("all")
        width = cv.winfo_width() / self.scale
        if width < 100:
            return
        s = charts.TkSurface(cv, self.scale)
        r = self.result
        y = r["years"][-1] if r and r["years"] and r["metrics"] else None
        m = r["metrics"][y] if y else {}
        prev = r["metrics"].get(y - 1, {}) if y else {}
        cards = [("REVENUE", "Revenue", "Rs {:,.0f} cr", "growth"), ("NET PROFIT", "Net profit", "Rs {:,.0f} cr", "growth"),
                 ("EBITDA MARGIN", "EBITDA margin", "{:.1%}", "points"), ("RETURN ON EQUITY", "ROE", "{:.1%}", "points"),
                 ("DEBT / EQUITY", "Debt / equity", "{:.2f}x", "lower")]
        gauge_w, call_w, gap = 130, 150, 8
        cw = (width - gauge_w - call_w - gap * (len(cards) + 1)) / len(cards)
        for i, (title, key, pattern, mode) in enumerate(cards):
            x = i * (cw + gap)
            s.rect(x, 0, x + cw, 100, "white", LINE)
            s.rect(x, 0, x + 4, 100, BLUE)
            s.text(x + 12, 20, title, 9, MUTED, "start", True)
            value, before = m.get(key), prev.get(key)
            text = "-" if value is None else pattern.format(value)
            s.text(x + 14, 50, text, max(12, min(22, int((cw - 22) / max(1, len(text)) * 1.7))), NAVY, "start", True)
            if value is None or before is None or (mode == "growth" and before <= 0):
                s.text(x + 14, 78, f"FY{y}" if y else "", 11, MUTED, "start")
                continue
            if mode == "growth":
                delta, shown, good = value / before - 1, f"{value / before - 1:+.1%}", value >= before
            else:
                delta = value - before
                shown = f"{delta * 100:+.1f} pts" if mode == "points" else f"{delta:+.2f}x"
                good = delta >= 0 if mode == "points" else delta <= 0
            s.text(x + 14, 78, f"{shown} vs FY{str(y - 1)[2:]}", 11, GREEN if good else RED, "start", True)
        charts.badge(s, r.get("verdict") if r else None, width - call_w, 0, call_w - 1, 100)
        gx = width - call_w - gap - gauge_w
        s.rect(gx, 0, gx + gauge_w, 100, "white", LINE)
        s.text(gx + gauge_w / 2, 13, "AUTOPSY SCORE", 10, MUTED, "middle", True)
        charts.gauge(s, r["score"] if r else None, r["grade"] if r else None, gx + gauge_w / 2, 76, 48)

    def draw(self):
        cv = self.canvas
        cv.delete("all")
        width = cv.winfo_width() / self.scale
        if not self.result or width < 100:
            return
        specs = charts.specs(self.result)
        cols = 2 if width >= 860 else 1
        gap, height = 10, 310
        cw = (width - gap * (cols + 1)) / cols
        s = charts.TkSurface(cv, self.scale)
        for i, spec in enumerate(specs):
            row, col = divmod(i, cols)
            charts.draw(s, spec, gap + col * (cw + gap), gap + row * (height + gap), cw, height)
        rows = (len(specs) + cols - 1) // cols
        cv.configure(scrollregion=(0, 0, self.px(width), self.px(gap + rows * (height + gap))))

    def set_range(self, years):
        self.price_range = years
        self.draw_price()

    def draw_price(self):
        cv = self.price_canvas
        cv.delete("all")
        for value, b in self.range_buttons.items():
            b.configure(style="Accent.TButton" if value == self.price_range else "Soft.TButton")
        self._price = None
        data = self.result.get("prices") if self.result else None
        if not data:
            self.price_info.config(text="No share price loaded. Press 'Refresh from NSE' after an analysis."
                                   if self.result else "Run an analysis to see the share price.")
            return
        spec = charts.price_spec(data, self.price_range, self.adjusted.get())
        if not spec:
            self.price_info.config(text="Not enough price data for this range.")
            return
        note = ""
        if data["adjustments"]:
            note = "\n" + ("Adjusted for: " if self.adjusted.get() else "NOT adjusted for: ") + "; ".join(data["adjustments"])
        self.price_info.config(text=prices.describe(data, spec["points"]) + note)
        w, h = cv.winfo_width() / self.scale, cv.winfo_height() / self.scale
        if w < 100 or h < 80:
            return
        charts.draw(charts.TkSurface(cv, self.scale), spec, 1, 1, w - 3, h - 3)
        self._price = (spec, w - 3, h - 3)

    def hover(self, event):
        cv = self.price_canvas
        cv.delete("hover")
        if not getattr(self, "_price", None):
            return
        spec, w, h = self._price
        px, py, _ticks, (left, right, top, bottom) = charts.price_geometry(spec, 1, 1, w, h)
        x = event.x / self.scale
        if not left <= x <= right:
            return
        i = min(range(len(spec["points"])), key=lambda k: abs(px(k) - x))
        day, value = spec["points"][i]
        s = charts.TkSurface(cv, self.scale)
        before = set(cv.find_all())
        s.line([(px(i), top), (px(i), bottom)], MUTED, 1, True)
        s.circle(px(i), py(value), 4, AMBER)
        bx = min(max(px(i) - 80, left), right - 160)
        s.rect(bx, top, bx + 160, top + 26, NAVY)
        s.text(bx + 80, top + 13, f"{date.fromisoformat(day):%d %b %Y}   Rs {value:,.2f}", 11, "white")
        for item in set(cv.find_all()) - before:
            cv.addtag_withtag("hover", item)

    def ask(self):
        question = self.question.get().strip()
        if not question:
            return
        if not self.result:
            return messagebox.showinfo(APP_NAME, "Run an analysis first.")
        result, pages, key, who = self.result, self.pages, self.key.get().strip(), self.provider

        def done(text):
            self._write(self.answers, [(f"Q: {question}\n", "title"), (text + "\n", None)], append=True)
            self.status.config(text="Ready.")
            self.question.delete(0, "end")

        self._run(lambda p: (p("Thinking..."), ai.answer(result, question, pages, key, who))[1], done)

    def export(self):
        if not self.result:
            return messagebox.showinfo(APP_NAME, "Run an analysis first.")
        config.REPORT_DIR.mkdir(parents=True, exist_ok=True)
        folder = filedialog.askdirectory(initialdir=config.REPORT_DIR, title="Save reports to")
        if not folder:
            return
        result, summary = self.result, self.summary

        def done(files):
            self.status.config(text=f"Saved {len(files)} reports to {folder}")
            webbrowser.open(files[0].resolve().as_uri())

        self._run(lambda p: report.export_all(result, summary, folder), done)


def main():
    if sys.platform == "win32":  # crisp text on high-DPI screens
        try:
            import ctypes

            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (OSError, AttributeError):
            pass
    App().mainloop()
