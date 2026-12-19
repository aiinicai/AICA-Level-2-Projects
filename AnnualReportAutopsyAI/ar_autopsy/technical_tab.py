"""The Technical tab: candlestick chart with zoom, pan, indicators, patterns and live NSE refresh."""
import queue
import threading
import tkinter as tk
import webbrowser
from datetime import datetime, timedelta, timezone
from tkinter import ttk

from . import charts, prices, techchart, technical
from .nse import NSEClient, NSEError

IST = timezone(timedelta(hours=5, minutes=30))
INTERVALS = ("1 min", "5 min", "15 min", "Daily", "Weekly")
TOGGLES = (("SMA 20", "sma20", True), ("SMA 50", "sma50", True), ("SMA 200", "sma200", False),
           ("EMA 20", "ema20", False), ("Bollinger", "bollinger", False), ("Volume", "volume", True),
           ("RSI", "rsi", True), ("MACD", "macd", False), ("Candle patterns", "candles", True),
           ("Chart patterns", "patterns", True), ("Support / trend lines", "levels", True))
LIVE_MS, CLOSED_MS = 30_000, 300_000
NOTE = "Textbook pattern rules on past prices. Patterns often fail; this is not a trading recommendation."


def tradingview_url(symbol: str) -> str:
    return "https://www.tradingview.com/chart/?symbol=NSE%3A" + symbol.replace("&", "_").replace("-", "_")


def fetch(client, symbol: str, full: bool, progress=lambda m: None) -> dict:
    """One round of live data. full=True also loads three years of daily candles and corporate actions."""
    out = {"symbol": symbol, "warnings": []}
    if full:
        out["daily"] = client.ohlc_history(symbol, 3, progress=progress)
        if not out["daily"]:
            raise NSEError(f"NSE returned no price history for {symbol}.")
        try:
            out["events"] = prices.adjustment_events(client.corporate_actions(symbol))
        except NSEError:
            out["events"] = []
            out["warnings"].append("Splits and bonuses could not be loaded, so old candles are unadjusted.")
    for key, call in (("points", lambda: client.intraday(symbol)), ("quote", lambda: client.quote(symbol)),
                      ("open", client.market_open)):
        try:
            out[key] = call()
        except NSEError:
            out[key] = None
            out["warnings"].append({"points": "intraday prices", "quote": "the latest quote",
                                    "open": "market status"}[key].capitalize() + " did not load.")
    return out


def daily_with_today(daily: list, points: list | None, quote: dict | None) -> list:
    """Add (or update) the running day's candle from the live quote."""
    if not daily or not points or not quote or not quote.get("last"):
        return daily
    day = datetime.fromtimestamp(points[-1][0] / 1000, timezone.utc).date().isoformat()
    if day < daily[-1][0]:
        return daily
    last = quote["last"]
    o, h, l = (quote.get(k) or last for k in ("open", "high", "low"))
    old = daily[-1] if day == daily[-1][0] else None
    volume = quote.get("volume") or (old[5] if old else 0)
    today = [day, o, max(h, last), min(l, last), last, volume]
    return (daily[:-1] if old else daily) + [today]


class TechnicalTab:
    def __init__(self, app, nb):
        self.app = app
        self.symbol, self.data, self.a, self.candles, self.geo = None, None, None, [], {}
        self.bars, self.offset, self.drag, self.busy, self.timer = 120, 0, None, False, None
        self.client, self.q = None, queue.Queue()
        px = app.px
        frame = tk.Frame(nb, bg="white")
        nb.add(frame, text="Technical")
        self.frame = frame

        bar = tk.Frame(frame, bg="white")
        bar.pack(fill="x", padx=10, pady=(8, 2))
        self.interval = tk.StringVar(value="Daily")
        box = ttk.Combobox(bar, textvariable=self.interval, values=INTERVALS, width=7, state="readonly")
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self.rebuild(reset=True))
        self.load_button = ttk.Button(bar, text="Load chart", style="Soft.TButton", command=self.load, cursor="hand2")
        self.load_button.pack(side="left", padx=6)
        self.live = tk.BooleanVar(value=False)
        ttk.Checkbutton(bar, text="Live (every 30s)", variable=self.live, command=self.toggle_live,
                        style="Side.TCheckbutton").pack(side="left")
        for text, factor in (("-", 1.4), ("+", 0.7)):
            ttk.Button(bar, text=text, width=2, style="Soft.TButton",
                       command=lambda f=factor: self.zoom(f)).pack(side="right", padx=1)
        ttk.Button(bar, text="Open in TradingView", style="Soft.TButton", cursor="hand2",
                   command=self.open_tradingview).pack(side="right", padx=6)
        self.status = tk.Label(bar, text="Needs an internet connection to NSE.", bg="white", fg=charts.MUTED,
                               font=("Segoe UI", 9), anchor="w")
        self.status.pack(side="left", fill="x", expand=True, padx=8)

        checks = tk.Frame(frame, bg="white")
        checks.pack(fill="x", padx=10)
        self.show_vars = {}
        for i, (label, key, on) in enumerate(TOGGLES):
            var = self.show_vars[key] = tk.BooleanVar(value=on)
            ttk.Checkbutton(checks, text=label, variable=var, command=self.draw,
                            style="Side.TCheckbutton").grid(row=i // 6, column=i % 6, sticky="w", padx=(0, 12))

        body = tk.Frame(frame, bg="white")
        body.pack(fill="both", expand=True)
        side = tk.Frame(body, bg="white", width=px(250))
        side.pack(side="right", fill="y", padx=(0, 8), pady=6)
        side.pack_propagate(False)
        self.side = tk.Text(side, wrap="word", bd=0, bg="#f8fafc", fg=charts.INK, font=("Segoe UI", 9), padx=8, pady=6)
        self.side.pack(fill="both", expand=True)
        self.side.tag_configure("title", font=("Segoe UI", 10, "bold"), foreground=charts.NAVY, spacing1=6)
        self.side.tag_configure(technical.BULL, foreground=charts.GREEN)
        self.side.tag_configure(technical.BEAR, foreground=charts.RED)
        self.side.tag_configure("muted", foreground=charts.MUTED)
        self.canvas = tk.Canvas(body, bg="white", highlightthickness=0, cursor="crosshair")
        self.canvas.pack(side="left", fill="both", expand=True, padx=8, pady=6)
        self.canvas.bind("<Configure>", lambda _e: self.draw())
        self.canvas.bind("<Motion>", self.hover)
        self.canvas.bind("<Leave>", lambda _e: self.canvas.delete("hover"))
        self.canvas.bind("<MouseWheel>", lambda e: self.zoom(0.85 if e.delta > 0 else 1.18))
        self.canvas.bind("<Button-4>", lambda _e: self.zoom(0.85))
        self.canvas.bind("<Button-5>", lambda _e: self.zoom(1.18))
        self.canvas.bind("<ButtonPress-1>", lambda e: setattr(self, "drag", (e.x, self.offset)))
        self.canvas.bind("<B1-Motion>", self.pan)
        self.canvas.bind("<ButtonRelease-1>", lambda _e: setattr(self, "drag", None))
        self.write_side()
        app.after(200, self.poll)

    # ----- data -----
    def set_company(self, result):
        symbol = (result or {}).get("company", {}).get("symbol")
        symbol = None if symbol in (None, "IMPORT") else symbol
        if symbol == self.symbol:
            return
        self.symbol, self.data, self.a, self.candles, self.offset = symbol, None, None, [], 0
        self.live.set(False)
        self.cancel_timer()
        self.status.config(text=f"Press 'Load chart' for {symbol}." if symbol else "Analyse a listed company first.")
        self.write_side()
        self.draw()

    def load(self):
        self.request(full=True)

    def request(self, full):
        if not self.symbol:
            self.status.config(text="Analyse a listed company first.")
            return
        if self.busy:
            return
        self.busy = True
        self.load_button.state(["disabled"])
        symbol = self.symbol
        self.client = self.client or NSEClient()

        def worker():
            try:
                self.q.put(("data", symbol, fetch(self.client, symbol, full or not self.data,
                                                  lambda m: self.q.put(("status", symbol, m)))))
            except Exception as e:  # shown on the tab
                self.q.put(("error", symbol, str(e) or type(e).__name__))

        threading.Thread(target=worker, daemon=True).start()

    def poll(self):
        try:
            while True:
                kind, symbol, payload = self.q.get_nowait()
                if kind != "status":
                    self.busy = False
                    self.load_button.state(["!disabled"])
                if symbol != self.symbol:
                    continue  # the user moved to another company meanwhile
                if kind == "status":
                    self.status.config(text=payload)
                elif kind == "error":
                    self.status.config(text="Could not load: " + payload[:110])
                    self.schedule(CLOSED_MS)
                else:
                    self.receive(payload)
        except queue.Empty:
            pass
        self.app.after(200, self.poll)

    def receive(self, fresh):
        first = self.data is None
        if "daily" not in fresh and self.data:
            fresh = dict(self.data, **{k: v for k, v in fresh.items() if v is not None or k == "warnings"})
        self.data = fresh
        self.rebuild(reset=first)
        is_open = fresh.get("open")
        state = "Market OPEN" if is_open else "Market closed" if is_open is False else "Market status unknown"
        warn = " ".join(fresh["warnings"])
        self.status.config(text=f"{state}. Updated {datetime.now(IST):%H:%M:%S} IST. {warn}".strip())
        self.schedule(LIVE_MS if is_open else CLOSED_MS)

    def toggle_live(self):
        self.cancel_timer()
        if self.live.get():
            self.request(full=not self.data)

    def schedule(self, ms):
        self.cancel_timer()
        if self.live.get():
            self.timer = self.app.after(ms, lambda: self.request(full=not self.data))

    def cancel_timer(self):
        if self.timer:
            self.app.after_cancel(self.timer)
            self.timer = None

    def open_tradingview(self):
        if self.symbol:
            webbrowser.open(tradingview_url(self.symbol))
        else:
            self.status.config(text="Analyse a listed company first.")

    # ----- display -----
    def rebuild(self, reset=False):
        if not self.data:
            return
        interval = self.interval.get()
        if interval in ("Daily", "Weekly"):
            daily = technical.adjust(self.data["daily"], self.data.get("events", []))
            daily = daily_with_today(daily, self.data.get("points"), self.data.get("quote"))
            self.candles = daily if interval == "Daily" else technical.weekly(daily)
        else:
            self.candles = technical.intraday_candles(self.data.get("points") or [], int(interval.split()[0]))
        self.a = technical.analyse(self.candles) if self.candles else None
        if reset:
            self.bars, self.offset = 120, 0
        self.write_side()
        self.draw()

    def write_side(self):
        box = self.side
        box.config(state="normal")
        box.delete("1.0", "end")
        put = lambda text, tag=None: box.insert("end", text + "\n", tag or ())
        if not self.a:
            put("Technical analysis", "title")
            put("Load the chart to see indicator readings and detected patterns.")
        else:
            intraday = self.interval.get() not in ("Daily", "Weekly")
            put(self.a["lean"], "title")
            for name, text, bias in self.a["readings"]:
                put(f"{name}: {text}", bias)
            put("Chart patterns", "title")
            if not self.a["chart_patterns"]:
                put("None detected.", "muted")
            for p in self.a["chart_patterns"]:
                put(f"{p['name']} ({p['bias']})", p["bias"])
                put(p["note"], "muted")
            put("Recent candlestick patterns", "title")
            recent = self.a["candle_patterns"][-8:][::-1]
            if not recent:
                put("None detected.", "muted")
            for m in recent:
                t = self.candles[m["i"]][0]
                put(f"{t[11:] if ' ' in t else t}  {m['name']}", m["bias"])
                put(m["note"], "muted")
            if intraday:
                put("Intraday candles are built from about one NSE price a minute, without volume.", "muted")
        put(NOTE, "muted")
        box.config(state="disabled")

    def zoom(self, factor):
        if self.candles:
            self.bars = int(max(20, min(len(self.candles), self.bars * factor)))
            self.draw()

    def pan(self, event):
        if self.drag and self.geo:
            moved = int((event.x - self.drag[0]) / self.app.scale / max(self.geo["step"], 0.1))
            start, end = techchart.view(len(self.candles), self.bars, self.drag[1] + moved)
            self.offset = len(self.candles) - end
            self.draw()

    def draw(self):
        cv = self.canvas
        cv.delete("all")
        scale = self.app.scale
        w, h = cv.winfo_width() / scale, cv.winfo_height() / scale
        self.geo = {}
        if w < 100 or h < 100:
            return
        s = charts.TkSurface(cv, scale)
        if not self.candles:
            what = "No intraday prices available." if self.data else "No chart loaded."
            s.text(w / 2, h / 2, what, 13, charts.MUTED)
            return
        start, end = techchart.view(len(self.candles), self.bars, self.offset)
        show = {k for k, v in self.show_vars.items() if v.get()}
        self.geo = techchart.draw(s, self.candles, self.a, 1, 1, w - 2, h - 2, start, end, show)

    def hover(self, event):
        cv, g, scale = self.canvas, self.geo, self.app.scale
        cv.delete("hover")
        if not g or self.drag:
            return
        x = event.x / scale
        i = g["start"] + int((x - g["left"]) // g["step"])
        if not g["start"] <= i < g["end"]:
            return
        t, o, h, l, c, v = self.candles[i]
        cx = g["left"] + (i - g["start"] + 0.5) * g["step"]
        cv.create_line(cx * scale, g["top"] * scale, cx * scale, g["bottom"] * scale, fill=charts.SLATE,
                       dash=(3, 3), tags="hover")
        cv.create_line(g["left"] * scale, event.y, g["right"] * scale, event.y, fill=charts.SLATE,
                       dash=(3, 3), tags="hover")
        text = f"{t}   O {o:,.2f}   H {h:,.2f}   L {l:,.2f}   C {c:,.2f}" + (f"   Vol {v:,.0f}" if v else "")
        item = cv.create_text(g["left"] * scale + 4, (g["top"] + 6) * scale, anchor="w", text=text,
                              fill=charts.NAVY, font=("Segoe UI", -round(11 * scale), "bold"), tags="hover")
        bg = cv.create_rectangle(*cv.bbox(item), fill="#eef2ff", outline="", tags="hover")
        cv.tag_lower(bg, item)
