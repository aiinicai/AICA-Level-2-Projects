"""Utility Hub — one-stop daily utility app (desktop + Android), built with Flet."""
from __future__ import annotations

import asyncio
import os
import re
import time
import sys
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import flet as ft  # noqa: E402

from core.data import CITIES, CURRENCIES, Rates, Settings  # noqa: E402
from core.calc import fmt  # noqa: E402
from core.units import CATEGORIES  # noqa: E402
from tools_money import (CurrencyTool, DiscountTool, EmiTool, GstTool,  # noqa: E402
                         InflationTool, InterestTool, SipTool, Tool)
from tools_more import (ClockTool, DateTool, PercentTool, SplitTool,  # noqa: E402
                        UnitsTool, WorkdaysTool)
from tools_calc import CalcTool  # noqa: E402
from tools_plan import PrepayTool, RetirementTool, SchemesTool  # noqa: E402
from tools_life import PickerTool, PowerTool, TimerTool, TripTool, UnitPriceTool  # noqa: E402
import ui  # noqa: E402
from ui import CREAM, NAVY, NAVY_DEEP, GOLD_GREY, Pal  # noqa: E402

APP_NAME = "Utility Hub"
VERSION = "1.2.0"

SECTIONS = [
    ("Loans & Interest", [EmiTool, PrepayTool, InterestTool]),
    ("Savings & Planning", [SipTool, SchemesTool, RetirementTool, InflationTool]),
    ("Money & Shopping", [CurrencyTool, GstTool, DiscountTool, UnitPriceTool]),
    ("Home & Travel", [PowerTool, TripTool]),
    ("Measure & Time", [UnitsTool, ClockTool, WorkdaysTool, TimerTool]),
    ("Everyday", [CalcTool, PercentTool, DateTool, SplitTool, PickerTool]),
]
REGISTRY = {cls.key: cls for _, tools in SECTIONS for cls in tools}
MAX_RECENT = 6


class App:
    def __init__(self, page: ft.Page):
        self.page = page
        self.settings = Settings()
        self.rates = Rates()
        self.rates_loading = False
        self.tool = None
        self.tool_factory = None
        self.content_boxes = []
        self.query = ""
        # timer & stopwatch keep running while you use other tools
        self.timer = {"duration": 300.0, "remaining": 300.0, "end": None, "running": False, "done": False}
        self.sw = {"start": 0.0, "elapsed": 0.0, "running": False, "laps": []}
        ui.COPY_HANDLER = self.copy_text

        page.title = APP_NAME
        page.padding = 0
        page.on_view_pop = self.on_view_pop
        page.on_resize = self.on_resize
        page.on_keyboard_event = self.on_key
        try:
            if not page.web and page.platform in (ft.PagePlatform.WINDOWS, ft.PagePlatform.MACOS,
                                                  ft.PagePlatform.LINUX):
                page.window.width, page.window.height = 1000, 820
                page.window.min_width, page.window.min_height = 380, 600
                # App icon on the window and taskbar (Windows needs an .ico file)
                page.window.icon = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets", "UH_Icon.ico")
        except Exception:
            pass
        self.apply_theme()
        self.render()
        page.run_task(self.refresh_rates, False)
        page.run_task(self.clock_loop)

    # ---------------------------------------------------------------- theme
    def apply_theme(self):
        dark = self.settings.get("theme") == "dark"
        t = ui.theme(dark)
        self.page.theme = t
        self.page.dark_theme = t
        self.page.theme_mode = ft.ThemeMode.DARK if dark else ft.ThemeMode.LIGHT
        self.page.bgcolor = Pal.bg

    # ---------------------------------------------------------------- layout helpers
    def content_width(self):
        w = self.page.width or 420
        return max(300, min(820, w - 24))

    def boxed(self, controls, spacing=14):
        box = ft.Container(ft.Column(controls, spacing=spacing, horizontal_alignment=ft.CrossAxisAlignment.STRETCH),
                           width=self.content_width(), padding=ft.Padding.only(top=12, bottom=28))
        self.content_boxes.append(box)
        return box

    def on_resize(self, e=None):
        w = self.content_width()
        for b in self.content_boxes:
            b.width = w
        self.page.update()

    # ---------------------------------------------------------------- favourites & recent
    def favs(self):
        return [k for k in (self.settings.get("favorites") or []) if k in REGISTRY]

    def recents(self):
        return [k for k in (self.settings.get("recent") or []) if k in REGISTRY]

    def is_fav(self, key):
        return key in self.favs()

    def toggle_fav(self, key):
        f = self.favs()
        if key in f:
            f.remove(key)
            self.toast(f"Removed {REGISTRY[key].title} from favourites")
        else:
            f.append(key)
            self.toast(f"Pinned {REGISTRY[key].title} to favourites")
        self.settings.set("favorites", f)
        self.refresh_home()

    def add_recent(self, key):
        r = [k for k in self.recents() if k != key]
        r.insert(0, key)
        self.settings.set("recent", r[:MAX_RECENT])

    # ---------------------------------------------------------------- app bars
    def appbar_home(self):
        return ft.AppBar(
            title=ft.Text(APP_NAME, color=CREAM, weight=ft.FontWeight.W_600, size=19),
            bgcolor=NAVY, color=CREAM, center_title=False,
            leading=ft.Container(ft.Image(src="gr_logo.png", width=34, height=34, border_radius=8),
                                 padding=ft.Padding.only(left=12)),
            leading_width=50,
            actions=[
                ft.IconButton(ft.Icons.LIGHT_MODE if Pal.dark else ft.Icons.DARK_MODE, icon_color=CREAM,
                              tooltip="Toggle theme", on_click=self.toggle_theme),
                ft.IconButton(ft.Icons.SETTINGS_OUTLINED, icon_color=CREAM, tooltip="Settings",
                              on_click=self.open_settings),
            ],
        )

    def appbar_tool(self, tool):
        self.fav_btn = ft.IconButton(
            ft.Icons.STAR if self.is_fav(tool.key) else ft.Icons.STAR_BORDER, icon_color=CREAM,
            tooltip="Pin to favourites", on_click=lambda e: self._fav_from_tool(tool.key))
        actions = [self.fav_btn]
        if type(tool).share_text is not Tool.share_text:
            actions.insert(0, ft.IconButton(ft.Icons.SHARE, icon_color=CREAM, tooltip="Share result",
                                            on_click=self.share_result))
        return ft.AppBar(title=ft.Text(tool.title, color=CREAM, weight=ft.FontWeight.W_600, size=19),
                         bgcolor=NAVY, color=CREAM, center_title=False, actions=actions)

    def _fav_from_tool(self, key):
        self.toggle_fav(key)
        self.fav_btn.icon = ft.Icons.STAR if self.is_fav(key) else ft.Icons.STAR_BORDER
        self.page.update()

    # ---------------------------------------------------------------- views
    def render(self):
        """(Re)build the view stack: home + currently open tool (if any)."""
        self.content_boxes = []
        self.page.views.clear()
        self.page.views.append(self.home_view())
        if self.tool_factory:
            self._push_tool(self.tool_factory)
        self.page.update()

    def home_view(self):
        hero = ft.Container(
            ft.Row([
                ft.Image(src="gr_logo.png", width=64, height=64, border_radius=14),
                ft.Column([
                    ft.Text(APP_NAME, size=24, weight=ft.FontWeight.BOLD, color=CREAM, font_family="serif"),
                    ft.Text("Your one-stop daily calculator & converter", size=12.5, color="#C9CFD9"),
                ], spacing=2, expand=True),
            ], spacing=14, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            gradient=ft.LinearGradient(colors=[NAVY, NAVY_DEEP], begin=ft.Alignment.TOP_LEFT,
                                       end=ft.Alignment.BOTTOM_RIGHT),
            border=ft.Border.all(1, GOLD_GREY), border_radius=18, padding=18,
        )
        self.search = ft.TextField(
            hint_text="Search tools, units, currencies, cities…", value=self.query,
            prefix_icon=ft.Icons.SEARCH, on_change=self.on_search, dense=True,
            border=ui._border(), filled=True, fill_color=Pal.surface, color=Pal.text,
            hint_style=ft.TextStyle(color=Pal.muted), cursor_color=Pal.accent, text_size=15,
            suffix=ft.IconButton(ft.Icons.CLOSE, icon_size=18, icon_color=Pal.muted, tooltip="Clear",
                                 on_click=self.clear_search, style=ft.ButtonStyle(padding=0)),
        )
        self.results = ft.Column(spacing=6)
        self.home_body = ft.Column(spacing=14, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.ticker = ft.Row(wrap=True, spacing=8, run_spacing=8)
        self.ticker_status = ft.Text("", size=11, color=Pal.muted)
        self.update_ticker()
        self.refresh_home(update=False)
        self.on_search(None, update=False)
        return ft.View(
            route="/", appbar=self.appbar_home(), bgcolor=Pal.bg,
            controls=[self.boxed([hero, self.search, self.results, self.home_body])],
            scroll=ft.ScrollMode.AUTO, horizontal_alignment=ft.CrossAxisAlignment.CENTER, padding=0,
        )

    def refresh_home(self, update=True):
        quick = ft.Container(
            ft.Column([ft.Row([ft.Icon(ft.Icons.CURRENCY_RUPEE, size=16, color=Pal.accent),
                               ft.Text("Today's rates", size=13, weight=ft.FontWeight.W_600, color=Pal.text),
                               ft.Container(expand=True), self.ticker_status]),
                       self.ticker], spacing=8),
            bgcolor=Pal.surface, border=ft.Border.all(1, Pal.border), border_radius=16, padding=14,
            on_click=lambda e: self.open_tool(CurrencyTool),
        )
        c = [quick]
        favs = self.favs()
        if favs:
            c.append(self._section_label("FAVOURITES", ft.Icons.STAR))
            c.append(ft.ResponsiveRow([self.tile(REGISTRY[k]) for k in favs], spacing=10, run_spacing=10))
        rec = [k for k in self.recents() if k not in favs][:4]
        if rec:
            c.append(self._section_label("RECENT", ft.Icons.HISTORY))
            c.append(ft.Row([self.chip(REGISTRY[k]) for k in rec], wrap=True, spacing=8, run_spacing=8))
        if not favs:
            c.append(ui.note("Tip: tap the star on any tool to pin it to the top.", ft.Icons.STAR_BORDER))
        for sec, tools in SECTIONS:
            c.append(self._section_label(sec.upper()))
            c.append(ft.ResponsiveRow([self.tile(t) for t in tools], spacing=10, run_spacing=10))
            if sec == "Measure & Time":
                c.append(self.unit_shortcuts())
        c.append(ft.Text(f"{APP_NAME} v{VERSION}", size=11, color=Pal.muted, text_align=ft.TextAlign.CENTER))
        self.home_body.controls = c
        if update:
            self.page.update()

    @staticmethod
    def _section_label(text, icon=None):
        t = ft.Text(text, size=12, weight=ft.FontWeight.W_700, color=Pal.gold)
        return ft.Row([ft.Icon(icon, size=14, color=Pal.gold), t], spacing=6) if icon else t

    def tile(self, cls):
        fav = self.is_fav(cls.key)
        return ft.Container(
            ft.Column([
                ft.Row([
                    ft.Container(ft.Icon(cls.icon, color=Pal.on_accent, size=22), bgcolor=Pal.accent,
                                 border_radius=12, width=42, height=42, alignment=ft.Alignment.CENTER),
                    ft.Container(expand=True),
                    ft.IconButton(ft.Icons.STAR if fav else ft.Icons.STAR_BORDER, icon_size=18,
                                  icon_color=Pal.accent if fav else Pal.muted,
                                  tooltip="Unpin" if fav else "Pin to favourites",
                                  on_click=lambda e, k=cls.key: self.toggle_fav(k),
                                  style=ft.ButtonStyle(padding=0), width=30, height=30),
                ], vertical_alignment=ft.CrossAxisAlignment.START),
                ft.Text(cls.title, size=15, weight=ft.FontWeight.W_600, color=Pal.text),
                ft.Text(cls.subtitle, size=11.5, color=Pal.muted, max_lines=2, overflow=ft.TextOverflow.ELLIPSIS),
            ], spacing=6, tight=True),
            bgcolor=Pal.surface, border=ft.Border.all(1, Pal.border), border_radius=16, padding=14,
            height=140, col={"xs": 6, "sm": 4, "md": 3}, on_click=lambda e, c=cls: self.open_tool(c),
            ink=True,
        )

    def chip(self, cls):
        return ft.Container(
            ft.Row([ft.Icon(cls.icon, size=16, color=Pal.accent),
                    ft.Text(cls.title, size=13, color=Pal.text)], spacing=6, tight=True),
            bgcolor=Pal.surface2, border_radius=20, padding=ft.Padding.symmetric(horizontal=12, vertical=8),
            on_click=lambda e, c=cls: self.open_tool(c), ink=True,
        )

    def unit_shortcuts(self):
        chips = []
        for name, (ic, _) in CATEGORIES.items():
            chips.append(ft.Container(
                ft.Row([ft.Icon(getattr(ft.Icons, ic), size=15, color=Pal.accent),
                        ft.Text(name, size=12.5, color=Pal.text)], spacing=5, tight=True),
                bgcolor=Pal.surface2, border_radius=18, padding=ft.Padding.symmetric(horizontal=11, vertical=6),
                on_click=lambda e, n=name: self.open_tool(lambda app, n=n: UnitsTool(app, n)),
            ))
        return ft.Column([ft.Text("Quick unit conversions", size=12, color=Pal.muted),
                          ft.Row(chips, wrap=True, spacing=6, run_spacing=6)], spacing=6)

    def update_ticker(self):
        r = self.rates
        chips = []
        for c in ("USD", "EUR", "GBP", "AED", "SGD", "JPY"):
            if c in r.rates and "INR" in r.rates:
                v = r.convert(100 if c == "JPY" else 1, c, "INR")
                chips.append(ft.Container(
                    ft.Text(spans=[ft.TextSpan(f"{'100 ' if c == 'JPY' else ''}{c}  ", ft.TextStyle(color=Pal.muted)),
                                   ft.TextSpan(f"₹{fmt(v, 2, self.settings.get('indian_format'))}",
                                               ft.TextStyle(color=Pal.text, weight=ft.FontWeight.W_600))],
                            size=12.5),
                    bgcolor=Pal.surface2, border_radius=10, padding=ft.Padding.symmetric(horizontal=10, vertical=6)))
        self.ticker.controls = chips
        self.ticker_status.value = ("Updating…" if self.rates_loading else
                                    {"live": "● Live", "cached": "Offline · saved", "offline": "Offline · approx."}[r.status])

    # ---------------------------------------------------------------- search
    def search_index(self):
        """Entries: (haystack, title, subtitle, icon, action). Built on demand (cheap)."""
        items = []
        for cls in REGISTRY.values():
            hay = f"{cls.title} {cls.subtitle} {cls.keywords}".lower()
            items.append((hay, cls.title, cls.subtitle, cls.icon, lambda c=cls: self.open_tool(c), 0))
        for cat, (ic, units) in CATEGORIES.items():
            icon = getattr(ft.Icons, ic)
            items.append((f"{cat} converter units".lower(), f"{cat} converter", "Unit Converter", icon,
                          lambda c=cat: self.open_tool(lambda app, c=c: UnitsTool(app, c)), 1))
            for u in units:
                items.append((f"{u} {cat}".lower(), u, f"{cat} converter", icon,
                              lambda c=cat, u=u: self.open_tool(lambda app, c=c, u=u: UnitsTool(app, c, u)), 2))
        for code, (name, _, sym) in CURRENCIES.items():
            if code in self.rates.rates:
                pair = ("USD", "INR") if code == "INR" else (code, "INR")
                v = self.rates.convert(1, *pair)
                items.append((f"{code} {name} currency {sym}".lower(), f"{code} · {name}",
                              f"Currency · 1 {pair[0]} = ₹{fmt(v, 2, self.settings.get('indian_format'))}",
                              ft.Icons.CURRENCY_EXCHANGE, lambda p=pair: self._open_currency(*p), 2))
        for city, (tz, country) in CITIES.items():
            items.append((f"{city} {country} time clock".lower(), f"{city}, {country}", "World Clock",
                          ft.Icons.PUBLIC, lambda c=city: self._open_city(c), 3))
        return items

    def on_search(self, e, update=True):
        self.query = (self.search.value or "").strip()
        q = self.query.lower()
        self.home_body.visible = not q
        self.results.visible = bool(q)
        if q:
            words = q.split()
            hits = []
            for hay, title, sub, icon, act, rank in self.search_index():
                if all(w in hay for w in words):
                    tokens = set(re.split(r"[^a-z0-9²³]+", title.lower()))
                    if q in tokens or title.lower() == q:
                        boost = -1          # exact word / abbreviation, e.g. "kg", "usd", "emi"
                    elif title.lower().startswith(q):
                        boost = 0
                    else:
                        boost = 1
                    sub2 = sub
                    if rank == 3:   # city: show its current time
                        tz = CITIES[title.split(",")[0]][0]
                        now = datetime.now(ZoneInfo(tz))
                        h24 = self.settings.get("clock_24h")
                        sub2 = f"World Clock · now {now.strftime('%H:%M' if h24 else '%I:%M %p').lstrip('0')}"
                    hits.append((boost, rank, title, sub2, icon, act))
            hits.sort(key=lambda h: (h[0], h[1], h[2]))
            rows = [self._result_row(t, s, i, a) for _, _, t, s, i, a in hits[:14]]
            self.results.controls = rows or [ft.Text("No matches. Try “emi”, “kg”, “usd” or “dubai”.",
                                                     size=13, color=Pal.muted)]
        if update:
            self.page.update()

    def _result_row(self, title, sub, icon, action):
        return ft.Container(
            ft.Row([ft.Container(ft.Icon(icon, size=18, color=Pal.on_accent), bgcolor=Pal.accent,
                                 width=34, height=34, border_radius=10, alignment=ft.Alignment.CENTER),
                    ft.Column([ft.Text(title, size=14.5, color=Pal.text, weight=ft.FontWeight.W_600),
                               ft.Text(sub, size=12, color=Pal.muted)], spacing=0, expand=True),
                    ft.Icon(ft.Icons.CHEVRON_RIGHT, color=Pal.muted)],
                   spacing=12, vertical_alignment=ft.CrossAxisAlignment.CENTER),
            bgcolor=Pal.surface, border=ft.Border.all(1, Pal.border), border_radius=12,
            padding=ft.Padding.symmetric(horizontal=12, vertical=8), on_click=lambda e: action(), ink=True,
        )

    def clear_search(self, e=None):
        self.search.value = ""
        self.on_search(None)

    def _open_currency(self, a, b):
        self.settings.set("cur_from", a)
        self.settings.set("cur_to", b)
        self.open_tool(CurrencyTool)

    def _open_city(self, city):
        cities = list(self.settings.get("clock_cities") or [])
        if city not in cities:
            cities.append(city)
            self.settings.set("clock_cities", cities)
        self.open_tool(ClockTool)

    # ---------------------------------------------------------------- navigation
    def open_tool(self, factory):
        self.tool_factory = factory
        self._push_tool(factory)
        self.page.update()

    def _push_tool(self, factory):
        tool = factory(self)
        self.tool = tool
        body = tool.build()
        self.add_recent(tool.key)
        self.page.views.append(ft.View(
            route=f"/{tool.key}", appbar=self.appbar_tool(tool), bgcolor=Pal.bg,
            controls=[self.boxed(body)], scroll=ft.ScrollMode.AUTO,
            horizontal_alignment=ft.CrossAxisAlignment.CENTER, padding=0,
        ))
        tool.on_show()

    def on_view_pop(self, e=None):
        if len(self.page.views) > 1:
            self.page.views.pop()
            if self.tool:
                self.tool.on_hide()
            self.tool = None
            self.tool_factory = None
            self.content_boxes = self.content_boxes[:1]
            self.update_ticker()
            self.refresh_home(update=False)
            self.page.update()

    def on_key(self, e: ft.KeyboardEvent):
        if self.tool is not None and hasattr(self.tool, "on_key"):
            try:
                self.tool.on_key(e)
            except Exception:
                pass

    # ---------------------------------------------------------------- share
    async def share_result(self, e=None):
        tool = self.tool
        text = tool.share_text() if tool else None
        if not text:
            self.toast("Nothing to share yet — fill in the inputs first")
            return
        text = f"{text}\n— via {APP_NAME}"
        mobile = self.page.platform in (ft.PagePlatform.ANDROID, ft.PagePlatform.IOS) and not self.page.web
        try:
            if mobile:
                await ft.Share().share_text(text, subject=f"{APP_NAME} · {tool.title}")
                return
        except Exception:
            pass
        try:
            await ft.Clipboard().set(text)
            self.toast("Result copied — paste it in WhatsApp, email or anywhere")
        except Exception:
            self.toast("Sharing isn't available here")

    # ---------------------------------------------------------------- settings
    def toggle_theme(self, e=None):
        self.settings.set("theme", "light" if self.settings.get("theme") == "dark" else "dark")
        self.apply_theme()
        self.render()

    def open_settings(self, e=None):
        def set_fmt(ev):
            self.settings.set("indian_format", ev.control.value)
            self.render()

        def set_theme(ev):
            self.settings.set("theme", "dark" if ev.control.value else "light")
            self.page.pop_dialog()
            self.apply_theme()
            self.render()

        def clear_recent(ev):
            self.settings.set("recent", [])
            self.refresh_home()
            self.toast("Recent list cleared")

        dlg = ft.AlertDialog(
            title=ft.Text("Settings"),
            content=ft.Column([
                ft.Switch(label="Dark theme", value=self.settings.get("theme") == "dark", on_change=set_theme,
                          active_color=Pal.accent),
                ft.Switch(label="Indian number format (1,00,000)", value=self.settings.get("indian_format"),
                          on_change=set_fmt, active_color=Pal.accent),
                ft.TextButton("Clear recent tools", icon=ft.Icons.HISTORY, on_click=clear_recent),
                ft.Divider(),
                ft.Text(f"{APP_NAME} v{VERSION}", weight=ft.FontWeight.W_600),
                ft.Text("Exchange rates: ExchangeRate-API (open access), with fawazahmed0 currency-api "
                        "(jsDelivr) and Frankfurter/ECB as automatic backups. Last good rates are saved for "
                        "offline use.", size=12),
                ft.Text("Calculations are for guidance only; confirm with your bank or advisor before "
                        "financial decisions.", size=12, color=Pal.muted),
            ], tight=True, spacing=10, width=360),
            actions=[ft.TextButton("Close", on_click=lambda e: self.page.pop_dialog())],
        )
        self.page.show_dialog(dlg)

    def toast(self, msg):
        self.page.show_dialog(ft.SnackBar(ft.Text(msg), duration=2500))

    # ---------------------------------------------------------------- background tasks
    async def refresh_rates(self, user=True):
        if self.rates_loading:
            return
        self.rates_loading = True
        self._rates_changed()
        ok = await asyncio.to_thread(self.rates.refresh)
        self.rates_loading = False
        self._rates_changed()
        if user:
            self.toast("Rates updated" if ok else "Couldn't reach rate servers — using saved rates")

    def _rates_changed(self):
        try:
            self.update_ticker()
            if isinstance(self.tool, CurrencyTool):
                self.tool.rates_updated()
            self.page.update()
        except Exception:
            pass

    async def clock_loop(self):
        """Ticks ~10 times a second: timer alerts, live timer/stopwatch display, world clock."""
        last_sec = 0
        while True:
            await asyncio.sleep(0.1)
            try:
                t = self.timer
                if t["running"] and time.time() >= t["end"]:
                    t.update(running=False, end=None, remaining=0.0, done=True)
                    self.timer_finished()
                if isinstance(self.tool, TimerTool):
                    if t["running"] or self.sw["running"]:
                        self.tool.tick()
                now = int(time.time())
                if now != last_sec:
                    last_sec = now
                    if isinstance(self.tool, ClockTool):
                        self.tool.tick()
            except Exception:
                pass

    def timer_finished(self):
        self.haptic("heavy")
        if isinstance(self.tool, TimerTool):
            self.tool.tick(full=True)
        self.page.show_dialog(ft.AlertDialog(
            icon=ft.Icon(ft.Icons.ALARM, color=Pal.accent, size=40),
            title=ft.Text("Time's up!", text_align=ft.TextAlign.CENTER),
            content=ft.Text(f"Your {int(self.timer['duration'] // 60)} min {int(self.timer['duration'] % 60)} s "
                            "timer has finished.", text_align=ft.TextAlign.CENTER),
            actions=[ft.TextButton("OK", on_click=lambda e: self.page.pop_dialog())],
            actions_alignment=ft.MainAxisAlignment.CENTER,
        ))

    def haptic(self, kind="light"):
        """Vibrate briefly (phones only; silently ignored elsewhere)."""
        async def go():
            try:
                hf = ft.HapticFeedback()
                await (hf.heavy_impact() if kind == "heavy" else hf.light_impact())
            except Exception:
                pass
        self.page.run_task(go)

    # ---------------------------------------------------------------- copy
    def copy_text(self, text):
        self.page.run_task(self._copy, text)

    async def _copy(self, text):
        try:
            await ft.Clipboard().set(text)
            self.toast(f"Copied: {text if len(text) < 40 else text[:37] + '…'}")
        except Exception:
            self.toast("Couldn't copy here — long-press the text to select it")


def main(page: ft.Page):
    App(page)


if __name__ == "__main__":
    ft.run(main, assets_dir="assets")
