"""Measurement, time and everyday tools."""
from __future__ import annotations

from datetime import date, datetime, time as dtime, timedelta
from zoneinfo import ZoneInfo

import flet as ft

from core import calc
from core.calc import fmt, parse_num, smart
from core.data import CITIES
from core.units import CATEGORIES, DEFAULT_PAIRS, convert
from tools_money import Tool
from ui import (Pal, Stat, card, copyable, dropdown, label, note, num_field, resp, seg_value,
                segmented, table, text_field)

# =====================================================================
#  UNITS
# =====================================================================


class UnitsTool(Tool):
    key, title, icon = "units", "Unit Converter", ft.Icons.STRAIGHTEN
    subtitle = "Length · area · litre · °C · kg …"
    keywords = "unit convert length area volume weight temperature speed time data fuel pressure energy power angle"

    def __init__(self, app, category="Length", src=None, dst=None):
        super().__init__(app)
        self.cat = category
        self._pair = (src, dst)

    def share_text(self):
        return self._share

    def build(self):
        self.chips = ft.Row(wrap=True, spacing=6, run_spacing=6)
        self.value = num_field("Value", "1", self.compute)
        self.src = dropdown("From", [], None, self.compute)
        self.dst = dropdown("To", [], None, self.compute)
        swap = ft.IconButton(ft.Icons.SWAP_VERT, icon_color=Pal.on_accent, bgcolor=Pal.accent,
                             tooltip="Swap", on_click=self.swap)
        self.result = ft.Text("", size=28, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.formula = ft.Text("", size=12, color=Pal.muted)
        self.all = ft.Column(spacing=0)
        self.set_category(self.cat, initial=True)
        src, dst = self._pair
        units = CATEGORIES[self.cat][1]
        if src in units:
            self.src.value = src
            if dst in units and dst != src:
                self.dst.value = dst
            elif self.dst.value == src:
                self.dst.value = next(u for u in units if u != src)
            self.compute()
        return [
            card(self.chips, title="Category", icon=ft.Icons.CATEGORY),
            card(self.value,
                 ft.Row([ft.Column([self.src, self.dst], expand=True, spacing=10), swap],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                 copyable(ft.Column([self.result, self.formula], spacing=2), lambda: self.result.value)),
            card(self.all, title="All conversions", icon=ft.Icons.LIST_ALT),
        ]

    def _chips(self):
        out = []
        for name, (ic, _) in CATEGORIES.items():
            sel = name == self.cat
            out.append(ft.Container(
                ft.Row([ft.Icon(getattr(ft.Icons, ic), size=16, color=Pal.on_accent if sel else Pal.accent),
                        ft.Text(name, size=13, color=Pal.on_accent if sel else Pal.text)], spacing=6, tight=True),
                bgcolor=Pal.accent if sel else Pal.surface2, border_radius=20,
                border=ft.Border.all(1, Pal.accent if sel else Pal.border),
                padding=ft.Padding.symmetric(horizontal=12, vertical=7), on_click=lambda e, n=name: self.set_category(n),
            ))
        return out

    def set_category(self, name, initial=False):
        self.cat = name
        units = list(CATEGORIES[name][1])
        opts = [ft.DropdownOption(key=u, text=u) for u in units]
        self.src.options = opts
        self.dst.options = [ft.DropdownOption(key=u, text=u) for u in units]
        a, b = DEFAULT_PAIRS[name]
        self.src.value, self.dst.value = a, b
        if name == "Temperature":
            self.value.value = "37"
        elif not initial and not self.value.value:
            self.value.value = "1"
        self.chips.controls = self._chips()
        self.compute()

    def swap(self, e):
        self.src.value, self.dst.value = self.dst.value, self.src.value
        self.compute()

    def compute(self, e=None):
        v = parse_num(self.value.value)
        ind = self.ind
        if v is None or not self.src.value or not self.dst.value:
            self.result.value, self.formula.value, self.all.controls = "—", "Enter a value", []
            self.upd()
            return
        try:
            r = convert(self.cat, v, self.src.value, self.dst.value)
            short = lambda u: u[u.find("(") + 1:u.find(")")] if "(" in u else u
            self.result.value = f"{smart(r, ind)} {short(self.dst.value)}"
            self.formula.value = f"{smart(v, ind)} {self.src.value} = {smart(r, ind)} {self.dst.value}"
            self._share = f"{self.cat} conversion\n{self.formula.value}"
            rows = []
            for u in CATEGORIES[self.cat][1]:
                if u == self.src.value:
                    continue
                try:
                    x = smart(convert(self.cat, v, self.src.value, u), ind)
                except ZeroDivisionError:
                    x = "—"
                rows.append(ft.Container(
                    ft.Row([ft.Text(u, size=13, color=Pal.muted, expand=True),
                            ft.Text(x, size=15, color=Pal.text, weight=ft.FontWeight.W_500, selectable=True)]),
                    padding=ft.Padding.symmetric(horizontal=6, vertical=8),
                    border=ft.Border.only(bottom=ft.BorderSide(0.5, Pal.border)),
                ))
            self.all.controls = rows
        except ZeroDivisionError:
            self.result.value, self.formula.value, self.all.controls = "—", "Value can't be zero here", []
        self.upd()

# =====================================================================
#  WORLD CLOCK
# =====================================================================


def _local_tz():
    return datetime.now().astimezone().tzinfo


def _offset_str(td: timedelta):
    mins = int(td.total_seconds() // 60)
    sign = "+" if mins >= 0 else "−"
    h, m = divmod(abs(mins), 60)
    return f"{sign}{h}:{m:02d}" if m else f"{sign}{h}h"


class ClockTool(Tool):
    key, title, icon = "clock", "World Clock", ft.Icons.PUBLIC
    subtitle = "Live times · time-zone converter"
    keywords = "world clock time zone timezone city meeting planner ist gmt utc"

    def share_text(self):
        src = self.conv_from.value
        lines = [f"Meeting time: {self.conv_date.strftime('%a %d %b %Y')}, {self.fmt_time(self.conv_time)} ({src})"]
        base = datetime.combine(self.conv_date, self.conv_time, tzinfo=ZoneInfo(CITIES[src][0]))
        for c in [x for x in self._cities() if x != src]:
            n = base.astimezone(ZoneInfo(CITIES[c][0]))
            lines.append(f"{c}: {n.strftime('%a %d %b')}, {self.fmt_time(n)}")
        return "\n".join(lines)

    @property
    def h24(self):
        return bool(self.app.settings.get("clock_24h"))

    def fmt_time(self, t, seconds=False):
        if self.h24:
            return t.strftime("%H:%M:%S" if seconds else "%H:%M")
        return t.strftime("%I:%M:%S %p" if seconds else "%I:%M %p").lstrip("0")

    def toggle_24h(self, e):
        self.app.settings.set("clock_24h", e.control.value)
        self.tick(update=False)
        self.convert()

    def build(self):
        self.rows = {}
        self.list = ft.Column(spacing=8)
        all_opts = [(c, f"{c} — {CITIES[c][1]}") for c in sorted(CITIES)]
        self.add_dd = dropdown("Add a city", all_opts, None, None, searchable=True)
        add_btn = ft.FilledButton("Add", icon=ft.Icons.ADD, on_click=self.add_city,
                                  style=ft.ButtonStyle(bgcolor=Pal.accent, color=Pal.on_accent))
        # converter
        now = datetime.now(ZoneInfo(CITIES[self._cities()[0]][0]))
        self.conv_from = dropdown("Time in", all_opts, self._cities()[0], self.convert, searchable=True)
        self.conv_date = now.date()
        self.conv_time = dtime(now.hour, 0)
        self.date_btn = ft.OutlinedButton(self.conv_date.strftime("%a, %d %b %Y"), icon=ft.Icons.EVENT,
                                          on_click=self.pick_date, style=ft.ButtonStyle(color=Pal.text))
        self.time_btn = ft.OutlinedButton(self.fmt_time(self.conv_time), icon=ft.Icons.SCHEDULE,
                                          on_click=self.pick_time, style=ft.ButtonStyle(color=Pal.text))
        now_btn = ft.TextButton("Now", icon=ft.Icons.MY_LOCATION, on_click=self.set_now,
                                style=ft.ButtonStyle(color=Pal.accent))
        self.conv_out = ft.Column(spacing=0)
        self.sw24 = ft.Switch(label="24-hour clock", value=self.h24, on_change=self.toggle_24h,
                              active_color=Pal.accent,
                              label_text_style=ft.TextStyle(color=Pal.text, size=13))
        self.render_list()
        self.convert()
        return [
            card(ft.Row([ft.Icon(ft.Icons.SCHEDULE, size=16, color=Pal.muted),
                         ft.Text("Time format", size=13, color=Pal.muted, expand=True), self.sw24],
                        vertical_alignment=ft.CrossAxisAlignment.CENTER),
                 self.list, ft.Row([self.add_dd, add_btn], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                 title="My cities", icon=ft.Icons.PUBLIC),
            card(self.conv_from, ft.Row([self.date_btn, self.time_btn, now_btn], wrap=True, spacing=8),
                 self.conv_out,
                 note("Shows that moment in every city on your list — handy for planning calls. "
                      "A filled dot marks weekday working hours (9 am–6 pm)."),
                 title="Time converter / meeting planner", icon=ft.Icons.SYNC_ALT),
        ]

    def _cities(self):
        return [c for c in self.app.settings.get("clock_cities") if c in CITIES] or ["New Delhi"]

    def render_list(self):
        self.rows = {}
        ctrls = []
        for c in self._cities():
            t = ft.Text("", size=22, weight=ft.FontWeight.BOLD, color=Pal.accent)
            d = ft.Text("", size=11.5, color=Pal.muted)
            rel = ft.Text("", size=11.5, color=Pal.muted)
            ic = ft.Icon(ft.Icons.LIGHT_MODE, size=20, color=Pal.gold)
            self.rows[c] = (t, d, ic, rel)
            ctrls.append(ft.Container(
                ft.Row([
                    ic,
                    ft.Column([ft.Text(c, size=15, weight=ft.FontWeight.W_600, color=Pal.text,
                                       max_lines=1, overflow=ft.TextOverflow.ELLIPSIS),
                               d], spacing=1, expand=True),
                    ft.Column([t, rel], spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                    ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=Pal.muted, tooltip="Remove",
                                  on_click=lambda e, c=c: self.remove_city(c)),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER, spacing=10),
                bgcolor=Pal.surface2, border_radius=12, padding=ft.Padding.only(left=14, top=8, right=0, bottom=8),
            ))
        self.list.controls = ctrls
        self.tick(update=False)

    def tick(self, update=True):
        local_now = datetime.now().astimezone()
        for c, (t, d, ic, rel) in self.rows.items():
            tz = ZoneInfo(CITIES[c][0])
            n = datetime.now(tz)
            t.value = self.fmt_time(n, seconds=True)
            diff = n.utcoffset() - local_now.utcoffset()
            rel.value = "Local time" if diff == timedelta(0) else f"{_offset_str(diff)} from you"
            day = n.strftime("%a %d %b")
            if n.date() != local_now.date():
                day = "Tomorrow" if n.date() > local_now.date() else "Yesterday"
            d.value = f"{day} · UTC{_offset_str(n.utcoffset())}"
            ic.name = ft.Icons.LIGHT_MODE if 6 <= n.hour < 18 else ft.Icons.DARK_MODE
        if update:
            self.upd()

    def add_city(self, e):
        c = self.add_dd.value
        cities = self._cities()
        if c and c in CITIES and c not in cities:
            cities.append(c)
            self.app.settings.set("clock_cities", cities)
            self.render_list()
            self.convert()

    def remove_city(self, c):
        cities = [x for x in self._cities() if x != c]
        self.app.settings.set("clock_cities", cities)
        self.render_list()
        self.convert()

    def pick_date(self, e):
        def chg(ev):
            v = ev.control.value
            if v:
                self.conv_date = v.date() if isinstance(v, datetime) else v
                self.convert()
        self.app.page.show_dialog(ft.DatePicker(value=datetime.combine(self.conv_date, dtime(12)),
                                                first_date=datetime(1950, 1, 1), last_date=datetime(2100, 12, 31),
                                                on_change=chg))

    def pick_time(self, e):
        def chg(ev):
            if ev.control.value:
                self.conv_time = ev.control.value
                self.convert()
        self.app.page.show_dialog(ft.TimePicker(
            value=self.conv_time, on_change=chg,
            hour_format=ft.TimePickerHourFormat.H24 if self.h24 else ft.TimePickerHourFormat.H12))

    def set_now(self, e):
        n = datetime.now(ZoneInfo(CITIES[self.conv_from.value][0]))
        self.conv_date, self.conv_time = n.date(), dtime(n.hour, n.minute)
        self.convert()

    def convert(self, e=None):
        src = self.conv_from.value
        if src not in CITIES:
            return
        self.date_btn.content = self.conv_date.strftime("%a, %d %b %Y")
        self.time_btn.content = self.fmt_time(self.conv_time)
        base = datetime.combine(self.conv_date, self.conv_time, tzinfo=ZoneInfo(CITIES[src][0]))
        rows = []
        for c in [src] + [x for x in self._cities() if x != src]:
            n = base.astimezone(ZoneInfo(CITIES[c][0]))
            work = 9 <= n.hour < 18 and n.weekday() < 5
            dd = (n.date() - base.date()).days
            shift = "" if dd == 0 else (" (+1 day)" if dd > 0 else " (−1 day)")
            rows.append(ft.Container(
                ft.Row([
                    ft.Container(width=9, height=9, border_radius=5, bgcolor=Pal.accent if work else None,
                                 border=ft.Border.all(1.2, Pal.accent if work else Pal.muted)),
                    ft.Text(c, size=14, color=Pal.text, expand=True,
                            weight=ft.FontWeight.W_600 if c == src else None),
                    ft.Column([ft.Text(self.fmt_time(n), size=15, color=Pal.text,
                                       weight=ft.FontWeight.W_600, text_align=ft.TextAlign.RIGHT),
                               ft.Text(n.strftime("%a %d %b") + shift, size=11, color=Pal.muted)],
                              spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                ]),
                padding=ft.Padding.symmetric(horizontal=6, vertical=8), border=ft.Border.only(bottom=ft.BorderSide(0.5, Pal.border)),
            ))
        self.conv_out.controls = rows
        self.upd()

# =====================================================================
#  PERCENTAGE
# =====================================================================


class PercentTool(Tool):
    key, title, icon = "percent", "Percentage", ft.Icons.PERCENT
    subtitle = "% of · % change · marks"
    keywords = "percent percentage marks change increase decrease growth"

    def build(self):
        self.a1, self.b1 = num_field("X %", "15", self.compute), num_field("of Y", "2400", self.compute)
        self.r1 = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.a2, self.b2 = num_field("X", "450", self.compute), num_field("is what % of Y", "600", self.compute)
        self.r2 = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.a3, self.b3 = num_field("From (old)", "80", self.compute), num_field("To (new)", "100", self.compute)
        self.r3 = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.a4, self.b4 = num_field("Value", "1000", self.compute), num_field("± %", "12", self.compute)
        self.r4 = ft.Text("", size=20, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.compute()
        return [
            card(ft.Row([self.a1, self.b1]), self.r1, title="What is X% of Y?", icon=ft.Icons.PERCENT),
            card(ft.Row([self.a2, self.b2]), self.r2, title="X is what % of Y? (marks, share)", icon=ft.Icons.PIE_CHART),
            card(ft.Row([self.a3, self.b3]), self.r3, title="% increase / decrease", icon=ft.Icons.TRENDING_UP),
            card(ft.Row([self.a4, self.b4]), self.r4, title="Add / subtract a %", icon=ft.Icons.EXPOSURE),
        ]

    def compute(self, e=None):
        ind = self.ind
        p = parse_num
        a, b = p(self.a1.value), p(self.b1.value)
        self.r1.value = f"= {smart(a * b / 100, ind)}" if None not in (a, b) else "—"
        a, b = p(self.a2.value), p(self.b2.value)
        self.r2.value = f"= {a / b * 100:.2f} %" if None not in (a, b) and b else "—"
        a, b = p(self.a3.value), p(self.b3.value)
        if None not in (a, b) and a:
            ch = (b - a) / abs(a) * 100
            self.r3.value = f"{'Increase' if ch >= 0 else 'Decrease'} of {abs(ch):.2f} %  (change {smart(b - a, ind)})"
        else:
            self.r3.value = "—"
        a, b = p(self.a4.value), p(self.b4.value)
        self.r4.value = (f"+{b:g}% = {smart(a * (1 + b / 100), ind)}    −{b:g}% = {smart(a * (1 - b / 100), ind)}"
                         if None not in (a, b) else "—")
        self.upd()

# =====================================================================
#  AGE & DATE
# =====================================================================


class DateTool(Tool):
    key, title, icon = "date", "Age & Dates", ft.Icons.CAKE
    subtitle = "Age · days between · add days"
    keywords = "age birthday date difference days between add days calendar"

    def share_text(self):
        return f"Age / date difference\nFrom {self.d1.strftime('%d %b %Y')} to {self.d2.strftime('%d %b %Y')}: {self.main.value.value}"

    def build(self):
        today = date.today()
        self.d1 = date(1995, 1, 1)
        self.d2 = today
        self.d3 = today
        self.b1 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick(1),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.b2 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick(2),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.b3 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick(3),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.main = Stat("Age / difference", big=True, col=12)
        self.s1 = Stat("Total days")
        self.s2 = Stat("Total weeks · months")
        self.s3 = Stat("Next birthday")
        self.s4 = Stat("Born on")
        self.n = num_field("Add (+) or subtract (−) days", "90", self.compute)
        self.r_add = Stat("Resulting date", col=12)
        self.compute()
        return [
            card(ft.Row([ft.Column([label("Date of birth / start"), self.b1], spacing=4),
                         ft.Column([label("As on / end date"), self.b2], spacing=4)], wrap=True, spacing=16),
                 resp(self.main.control, self.s1.control, self.s2.control, self.s3.control, self.s4.control),
                 title="Age / date difference", icon=ft.Icons.CAKE),
            card(ft.Column([label("From date"), self.b3], spacing=4), self.n, resp(self.r_add.control),
                 title="Add or subtract days", icon=ft.Icons.EDIT_CALENDAR),
        ]

    def pick(self, which):
        cur = {1: self.d1, 2: self.d2, 3: self.d3}[which]

        def chg(ev):
            v = ev.control.value
            if v:
                v = v.date() if isinstance(v, datetime) else v
                setattr(self, f"d{which}", v)
                self.compute()
        self.app.page.show_dialog(ft.DatePicker(value=datetime.combine(cur, dtime(12)),
                                                first_date=datetime(1900, 1, 1), last_date=datetime(2200, 12, 31),
                                                on_change=chg))

    def compute(self, e=None):
        f = "%d %b %Y"
        self.b1.content, self.b2.content, self.b3.content = (self.d1.strftime(f), self.d2.strftime(f),
                                                             self.d3.strftime(f))
        y, m, d, total = calc.date_diff(self.d1, self.d2)
        self.main.set(f"{y} years, {m} months, {d} days")
        self.s1.set(f"{fmt(abs(total), 0, self.ind)} days")
        self.s2.set(f"{abs(total) // 7} weeks {abs(total) % 7} days", f"{y * 12 + m} months {d} days")
        b = self.d1
        try:
            nb = b.replace(year=self.d2.year)
        except ValueError:  # 29 Feb
            nb = date(self.d2.year, 3, 1)
        if nb < self.d2:
            try:
                nb = b.replace(year=self.d2.year + 1)
            except ValueError:
                nb = date(self.d2.year + 1, 3, 1)
        left = (nb - self.d2).days
        self.s3.set("Today — Happy birthday!" if left == 0 else f"in {left} days", nb.strftime("%A, %d %b %Y"))
        self.s4.set(self.d1.strftime("%A"))
        n = parse_num(self.n.value)
        if n is None:
            self.r_add.set("—")
        else:
            try:
                r = self.d3 + timedelta(days=int(n))
                self.r_add.set(r.strftime("%A, %d %B %Y"))
            except OverflowError:
                self.r_add.set("—", "Out of range")
        self.upd()

# =====================================================================
#  BILL SPLIT
# =====================================================================


class SplitTool(Tool):
    key, title, icon = "split", "Bill Split & Tip", ft.Icons.GROUPS
    subtitle = "Share a bill · tip · round up"
    keywords = "bill split tip restaurant share friends dinner"

    def share_text(self):
        return self._share

    def build(self):
        self.bill = num_field("Bill amount", "3450", self.compute, prefix="₹ ")
        self.tip = num_field("Tip / service", "10", self.compute, suffix="%", col={"xs": 6})
        self.tax = num_field("Extra tax / charges", "0", self.compute, suffix="%", col={"xs": 6})
        self.people = num_field("People", "4", self.compute, col={"xs": 12})
        self.main = Stat("Each person pays", big=True, col=12)
        self.s1 = Stat("Tip amount")
        self.s2 = Stat("Grand total")
        self.compute()
        return [card(self.bill, resp(self.tip, self.tax, self.people)),
                card(resp(self.main.control, self.s1.control, self.s2.control), title="Result",
                     icon=ft.Icons.INSIGHTS)]

    def compute(self, e=None):
        ind = self.ind
        b = parse_num(self.bill.value)
        t, x = parse_num(self.tip.value, 0) or 0, parse_num(self.tax.value, 0) or 0
        n = parse_num(self.people.value)
        if not b or not n or n < 1:
            self.main.set("—"); self.s1.set("—"); self.s2.set("—")
        else:
            taxed = b * (1 + x / 100)
            tip = b * t / 100
            total = taxed + tip
            each = total / int(n)
            import math
            self.main.set(f"₹ {fmt(each, 2, ind)}", f"rounded up: ₹{fmt(math.ceil(each), 0, ind)}")
            self.s1.set(f"₹ {fmt(tip, 2, ind)}")
            self.s2.set(f"₹ {fmt(total, 2, ind)}")
            self._share = (f"Bill split\nTotal: ₹{fmt(total, 2, ind)} (incl. tip ₹{fmt(tip, 2, ind)})\n"
                           f"{int(n)} people → ₹{fmt(each, 2, ind)} each")
        self.upd()


# =====================================================================
#  WORKING DAYS
# =====================================================================


class WorkdaysTool(Tool):
    key, title, icon = "workdays", "Working Days", ft.Icons.WORK_HISTORY
    subtitle = "Business days · holidays · deadlines"
    keywords = "working days business days weekdays holidays deadline notice period leave office bank"

    def build(self):
        today = date.today()
        self.d1, self.d2 = today, today + timedelta(days=30)
        self.d3 = today
        self.rule = self.app.settings.get("weekend_rule") or "satsun"
        self.b1 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick("d1"),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.b2 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick("d2"),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.b3 = ft.OutlinedButton(icon=ft.Icons.EVENT, on_click=lambda e: self.pick("d3"),
                                    style=ft.ButtonStyle(color=Pal.text))
        self.rule_dd = dropdown("Weekly off", list(calc.WEEKEND_RULES.items()), self.rule, self.on_rule)
        self.incl = ft.Checkbox(label="Count both start and end dates", value=True, on_change=self.compute,
                                active_color=Pal.accent, check_color=Pal.on_accent,
                                label_style=ft.TextStyle(color=Pal.text, size=13))
        self.main = Stat("Working days", big=True, col=12)
        self.s1 = Stat("Weekly offs")
        self.s2 = Stat("Holidays excluded")
        self.s3 = Stat("Calendar days")
        self.s4 = Stat("Approx. working weeks")
        self.n = num_field("Add (+) or subtract (−) working days", "10", self.compute)
        self.r_add = Stat("Resulting date", col=12)
        self.hol_list = ft.Column(spacing=4)
        add_h = ft.TextButton("Add holiday", icon=ft.Icons.ADD, on_click=lambda e: self.pick("hol"),
                              style=ft.ButtonStyle(color=Pal.accent))
        self.render_holidays(update=False)
        self.compute()
        return [
            card(ft.Row([ft.Column([label("From"), self.b1], spacing=4),
                         ft.Column([label("To"), self.b2], spacing=4)], wrap=True, spacing=16),
                 self.rule_dd, self.incl,
                 resp(self.main.control, self.s1.control, self.s2.control, self.s3.control, self.s4.control),
                 title="Working days between dates", icon=ft.Icons.DATE_RANGE),
            card(ft.Column([label("Start date"), self.b3], spacing=4), self.n, resp(self.r_add.control),
                 note("Useful for notice periods, delivery deadlines and leave planning. The start date itself "
                      "is not counted."),
                 title="Add / subtract working days", icon=ft.Icons.EDIT_CALENDAR),
            card(self.hol_list, add_h,
                 note("Holidays you add are remembered and skipped in both calculations "
                      "(only when they fall on a working day)."),
                 title="My holidays", icon=ft.Icons.BEACH_ACCESS),
        ]

    def holidays(self):
        out = []
        for s in self.app.settings.get("holidays") or []:
            try:
                out.append(date.fromisoformat(s))
            except ValueError:
                pass
        return sorted(set(out))

    def render_holidays(self, update=True):
        hs = self.holidays()
        if not hs:
            self.hol_list.controls = [ft.Text("No holidays added yet.", size=12.5, color=Pal.muted)]
        else:
            self.hol_list.controls = [ft.Container(
                ft.Row([ft.Icon(ft.Icons.EVENT_BUSY, size=16, color=Pal.gold),
                        ft.Text(h.strftime("%a, %d %b %Y"), size=13.5, color=Pal.text, expand=True),
                        ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=Pal.muted, tooltip="Remove",
                                      on_click=lambda e, h=h: self.remove_holiday(h))],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                bgcolor=Pal.surface2, border_radius=10, padding=ft.Padding.only(left=12, right=0, top=2, bottom=2))
                for h in hs]
        if update:
            self.compute()

    def remove_holiday(self, h):
        self.app.settings.set("holidays", [d.isoformat() for d in self.holidays() if d != h])
        self.render_holidays()

    def on_rule(self, e=None):
        self.rule = self.rule_dd.value
        self.app.settings.set("weekend_rule", self.rule)
        self.compute()

    def pick(self, which):
        cur = getattr(self, which) if which != "hol" else date.today()

        def chg(ev):
            v = ev.control.value
            if not v:
                return
            v = v.date() if isinstance(v, datetime) else v
            if which == "hol":
                hs = [d.isoformat() for d in self.holidays()]
                if v.isoformat() not in hs:
                    hs.append(v.isoformat())
                self.app.settings.set("holidays", hs)
                self.render_holidays()
            else:
                setattr(self, which, v)
                self.compute()
        self.app.page.show_dialog(ft.DatePicker(value=datetime.combine(cur, dtime(12)),
                                                first_date=datetime(1950, 1, 1), last_date=datetime(2100, 12, 31),
                                                on_change=chg))

    def compute(self, e=None):
        f = "%d %b %Y"
        self.b1.content, self.b2.content, self.b3.content = (self.d1.strftime(f), self.d2.strftime(f),
                                                             self.d3.strftime(f))
        hs = self.holidays()
        r = calc.working_days(self.d1, self.d2, self.rule, hs, include_end=bool(self.incl.value))
        self.main.set(f"{r['working']} days", calc.WEEKEND_RULES[self.rule] + " off")
        self.s1.set(f"{r['weekend']} days")
        self.s2.set(f"{r['holidays']} days")
        self.s3.set(f"{r['calendar']} days")
        self.s4.set(f"{r['working'] / 5:.1f} weeks", "at 5 working days a week")
        n = parse_num(self.n.value)
        if n is None:
            self.r_add.set("—")
            res = None
        else:
            try:
                res = calc.add_working_days(self.d3, int(n), self.rule, hs)
                self.r_add.set(res.strftime("%A, %d %B %Y"),
                               f"{abs(int(n))} working days {'after' if n >= 0 else 'before'} {self.d3.strftime(f)}")
            except OverflowError:
                res = None
                self.r_add.set("—", "Out of range")
        self._share = (f"Working days ({calc.WEEKEND_RULES[self.rule]} off)\n"
                       f"{self.d1.strftime(f)} to {self.d2.strftime(f)}: {r['working']} working days "
                       f"({r['calendar']} calendar days)")
        self.upd()

    def share_text(self):
        return self._share
