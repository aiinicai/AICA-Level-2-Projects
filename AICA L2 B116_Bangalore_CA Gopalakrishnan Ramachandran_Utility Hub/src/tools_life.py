"""Everyday life tools: Unit price, Electricity, Trip cost, Timer & Stopwatch, Quick pickers."""
from __future__ import annotations

import asyncio
import random
import time

import flet as ft

from core import calc
from core.calc import fmt, parse_num
from tools_money import Tool
from ui import (Pal, SliderField, Stat, card, copyable, dropdown, label, note, num_field, resp, seg_value,
                segmented, table, text_field)

_rng = random.SystemRandom()

# =====================================================================
#  UNIT PRICE COMPARISON
# =====================================================================

UNITS = {  # unit -> (dimension, factor to base: kg / L / piece)
    "g": ("w", 0.001), "kg": ("w", 1.0), "ml": ("v", 0.001), "L": ("v", 1.0),
    "pcs": ("n", 1.0), "dozen": ("n", 12.0),
}
BASE = {"w": ("kg", "per kg", 1.0), "v": ("L", "per litre", 1.0), "n": ("pc", "per piece", 1.0)}


class UnitPriceTool(Tool):
    key, title, icon = "unitprice", "Unit Price", ft.Icons.SHOPPING_CART
    subtitle = "Which pack is cheaper?"
    keywords = "unit price compare cheaper pack value for money per kg per litre shopping grocery offer"

    def build(self):
        self.items_col = ft.Column(spacing=10)
        self.rows = []
        for name, price, qty, unit in (("Pack A", "120", "500", "g"), ("Pack B", "220", "1", "kg")):
            self.add_item(name, price, qty, unit, update=False)
        self.add_btn = ft.TextButton("Add another item", icon=ft.Icons.ADD, on_click=lambda e: self.add_item(),
                                     style=ft.ButtonStyle(color=Pal.accent))
        self.result = ft.Column(spacing=6)
        self.compute()
        return [
            card(self.items_col, self.add_btn, title="Items to compare", icon=ft.Icons.SHOPPING_CART),
            card(self.result, title="Best value", icon=ft.Icons.EMOJI_EVENTS),
            card(note("Mix units freely within a type (g with kg, ml with litres, pieces with dozens). "
                      "Tip: check the 'unit price' printed on shelf labels and in shopping apps.")),
        ]

    def add_item(self, name=None, price="", qty="", unit="g", update=True):
        if len(self.rows) >= 6:
            self.app.toast("Up to 6 items")
            return
        name = name or f"Pack {chr(65 + len(self.rows))}"
        r = {
            "name": text_field("Item", name, self.compute),
            "price": num_field("Price", price, self.compute, prefix="₹ ", col={"xs": 4}),
            "qty": num_field("Quantity", qty, self.compute, col={"xs": 4}),
            "unit": dropdown("Unit", [(u, u) for u in UNITS], unit, self.compute, col={"xs": 4}),
        }
        r["box"] = ft.Container(ft.Column([
            ft.Row([r["name"], ft.IconButton(ft.Icons.CLOSE, icon_size=18, icon_color=Pal.muted, tooltip="Remove",
                                             on_click=lambda e, r=r: self.remove(r))],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.ResponsiveRow([r["price"], r["qty"], r["unit"]], spacing=8, run_spacing=8)], spacing=8),
            bgcolor=Pal.surface2, border_radius=12, padding=10)
        self.rows.append(r)
        self.items_col.controls = [x["box"] for x in self.rows]
        if update:
            self.compute()

    def remove(self, r):
        if len(self.rows) <= 2:
            self.app.toast("Keep at least two items to compare")
            return
        self.rows.remove(r)
        self.items_col.controls = [x["box"] for x in self.rows]
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        vals, dims = [], set()
        for r in self.rows:
            p, q, u = parse_num(r["price"].value), parse_num(r["qty"].value), r["unit"].value
            if p is None or not q or q <= 0 or u not in UNITS:
                continue
            dim, f = UNITS[u]
            dims.add(dim)
            vals.append((r["name"].value or "Item", p / (q * f), p, q, u))
        self._share = None
        if len(vals) < 2:
            self.result.controls = [ft.Text("Enter price and quantity for at least two items.", color=Pal.muted, size=13)]
        elif len(dims) > 1:
            self.result.controls = [ft.Text("Compare like with like: all weights, all volumes, or all pieces.",
                                            color=Pal.bad, size=13)]
        else:
            dim = dims.pop()
            unit, per, _ = BASE[dim]
            vals.sort(key=lambda v: v[1])
            best = vals[0][1]
            rows = []
            for i, (name, up, p, q, u) in enumerate(vals):
                is_best = i == 0 or abs(up - best) < 1e-9
                diff = (up / best - 1) * 100 if best else 0
                small = f" · ₹{fmt(up / 10, 2, ind)} per 100 {'g' if dim == 'w' else 'ml'}" if dim != "n" else ""
                rows.append(ft.Container(ft.Row([
                    ft.Icon(ft.Icons.CHECK_CIRCLE if is_best else ft.Icons.RADIO_BUTTON_UNCHECKED,
                            color=Pal.accent if is_best else Pal.muted, size=22),
                    ft.Column([ft.Text(name, size=15, weight=ft.FontWeight.W_600, color=Pal.text),
                               ft.Text(f"₹{fmt(p, 2, ind, strip=True)} for {fmt(q, 3, ind, strip=True)} {u}{small}",
                                       size=11.5, color=Pal.muted)], spacing=0, expand=True),
                    ft.Column([ft.Text(f"₹{fmt(up, 2, ind)} {per}", size=15, weight=ft.FontWeight.W_600,
                                       color=Pal.accent if is_best else Pal.text, text_align=ft.TextAlign.RIGHT),
                               ft.Text("Best value" if is_best else f"{diff:.1f}% costlier", size=11.5,
                                       color=Pal.accent if is_best else Pal.muted)],
                              spacing=0, horizontal_alignment=ft.CrossAxisAlignment.END),
                ], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                    bgcolor=Pal.surface2 if is_best else None, border_radius=12, padding=10,
                    border=ft.Border.all(1.5 if is_best else 0.5, Pal.accent if is_best else Pal.border),
                    on_click=lambda e, t=f"₹{fmt(up, 2, ind)} {per}": self._copy(t), ink=True))
            self.result.controls = rows
            self._share = "Unit price comparison\n" + "\n".join(
                f"{n}: ₹{fmt(up, 2, ind)} {per}" + (" ✓ best" if i == 0 else "") for i, (n, up, *_r) in enumerate(vals))
        self.upd()

    def _copy(self, t):
        from ui import copy_text
        copy_text(t)

    def share_text(self):
        return self._share

# =====================================================================
#  ELECTRICITY / APPLIANCE COST
# =====================================================================

APPLIANCES = {  # name -> (watts, typical hours per day)
    "LED bulb (9 W)": (9, 5),
    "LED tube light (20 W)": (20, 6),
    "Ceiling fan": (75, 10),
    "BLDC fan (energy-saving)": (30, 10),
    "AC 1 ton": (1000, 6),
    "AC 1.5 ton": (1500, 6),
    "AC 2 ton": (2000, 6),
    "Refrigerator (average)": (50, 24),
    "Geyser / water heater": (2000, 1),
    "Washing machine": (500, 1),
    "TV (LED)": (100, 4),
    "Laptop": (65, 6),
    "Desktop PC": (200, 4),
    "Wi-Fi router": (10, 24),
    "Iron": (1000, 0.5),
    "Microwave": (1200, 0.3),
    "Induction cooktop": (1800, 1),
    "Mixer / grinder": (500, 0.3),
    "Water pump (1 HP)": (750, 1),
    "Air cooler": (200, 8),
    "EV charging (3.3 kW)": (3300, 2),
    "Custom appliance": (100, 1),
}
DEFAULT_HOME = [("Ceiling fan", 75, 10, 3), ("LED bulb (9 W)", 9, 5, 6), ("Refrigerator (average)", 50, 24, 1),
                ("AC 1.5 ton", 1500, 6, 1), ("TV (LED)", 100, 4, 1)]


class PowerTool(Tool):
    key, title, icon = "power", "Electricity Cost", ft.Icons.ELECTRIC_BOLT
    subtitle = "Appliance units (kWh) & bill"
    keywords = "electricity bill power units kwh appliance ac fan geyser watt energy cost ev charging current"

    def build(self):
        saved = self.app.settings.get("appliances")
        items = saved if isinstance(saved, list) and saved else [list(x) for x in DEFAULT_HOME]
        self.rate = num_field("Rate per unit (kWh)", str(self.app.settings.get("power_rate") or "8"), self.compute,
                              prefix="₹ ", col={"xs": 6})
        self.days = num_field("Days in a month", "30", self.compute, col={"xs": 6})
        self.rows = []
        self.list = ft.Column(spacing=8)
        for it in items:
            self.add_row(*it, update=False)
        self.pick = dropdown("Add appliance", [(k, k) for k in APPLIANCES], None, None, searchable=True)
        add = ft.FilledButton("Add", icon=ft.Icons.ADD, on_click=self.add_from_pick,
                              style=ft.ButtonStyle(bgcolor=Pal.accent, color=Pal.on_accent))
        self.main = Stat("Monthly bill (estimate)", big=True, col=12)
        self.s1 = Stat("Units per month")
        self.s2 = Stat("Yearly cost")
        self.top = Stat("Biggest consumer", col=12)
        self.compute(save=False)
        return [
            card(resp(self.rate, self.days),
                 note("Use your average rate: last bill amount ÷ units used. Actual tariffs are slab-based and "
                      "differ by state."), title="Tariff", icon=ft.Icons.RECEIPT),
            card(self.list, ft.Row([self.pick, add], vertical_alignment=ft.CrossAxisAlignment.CENTER),
                 title="Appliances", icon=ft.Icons.ELECTRICAL_SERVICES),
            card(resp(self.main.control, self.s1.control, self.s2.control, self.top.control),
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(note("Wattage is typical; check the label on your appliance. ACs and fridges cycle on and off, "
                      "so their real use depends on the star rating, inverter and room temperature.")),
        ]

    def add_from_pick(self, e):
        k = self.pick.value
        if not k:
            self.app.toast("Choose an appliance first")
            return
        w, h = APPLIANCES[k]
        self.add_row(k, w, h, 1)

    def add_row(self, name, watts, hours, qty, update=True):
        r = {
            "name": name,
            "w": num_field("Watts", f"{watts:g}", self.compute, col={"xs": 4}),
            "h": num_field("Hours/day", f"{hours:g}", self.compute, col={"xs": 4}),
            "q": num_field("Qty", f"{qty:g}", self.compute, col={"xs": 4}),
            "out": ft.Text("", size=12, color=Pal.muted),
        }
        r["box"] = ft.Container(ft.Column([
            ft.Row([ft.Text(name, size=14, weight=ft.FontWeight.W_600, color=Pal.text, expand=True),
                    r["out"],
                    ft.IconButton(ft.Icons.CLOSE, icon_size=16, icon_color=Pal.muted, tooltip="Remove",
                                  on_click=lambda e, r=r: self.remove(r))],
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            ft.ResponsiveRow([r["w"], r["h"], r["q"]], spacing=8, run_spacing=8)], spacing=6),
            bgcolor=Pal.surface2, border_radius=12, padding=ft.Padding.only(left=12, right=4, top=6, bottom=10))
        self.rows.append(r)
        self.list.controls = [x["box"] for x in self.rows]
        if update:
            self.compute()

    def remove(self, r):
        self.rows.remove(r)
        self.list.controls = [x["box"] for x in self.rows]
        self.compute()

    def compute(self, e=None, save=True):
        ind = self.ind
        rate = parse_num(self.rate.value, 0) or 0
        days = parse_num(self.days.value, 30) or 30
        total_kwh_day, best, items = 0.0, None, []
        for r in self.rows:
            w, h, q = (parse_num(r[k].value, 0) or 0 for k in ("w", "h", "q"))
            kwh = w * h * q / 1000
            total_kwh_day += kwh
            r["out"].value = f"{kwh * days:.1f} units · ₹{fmt(kwh * days * rate, 0, ind)}/mo"
            items.append([r["name"], w, h, q])
            if best is None or kwh > best[1]:
                best = (r["name"], kwh)
        month = total_kwh_day * days
        self.main.set(f"₹ {fmt(month * rate, 0, ind)}", f"{len(self.rows)} appliances at ₹{rate:g}/unit")
        self.s1.set(f"{fmt(month, 1, ind)} units", f"{total_kwh_day:.2f} units a day")
        self.s2.set(f"₹ {fmt(month * rate * 12, 0, ind)}")
        if best and total_kwh_day > 0:
            self.top.set(best[0], f"{best[1] / total_kwh_day * 100:.0f}% of your electricity use")
        else:
            self.top.set("—")
        if save:
            self.app.settings.set("appliances", items)
            self.app.settings.set("power_rate", self.rate.value)
        self._share = (f"Electricity estimate\n{fmt(month, 1, ind)} units a month at ₹{rate:g}/unit\n"
                       f"Monthly bill: ₹{fmt(month * rate, 0, ind)}\nYearly: ₹{fmt(month * rate * 12, 0, ind)}")
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  TRIP / FUEL COST
# =====================================================================

FUELS = {  # key -> (label, efficiency unit, price unit, default efficiency, default price)
    "petrol": ("Petrol", "km/L", "₹/L", "15", "100"),
    "diesel": ("Diesel", "km/L", "₹/L", "18", "90"),
    "cng": ("CNG", "km/kg", "₹/kg", "22", "80"),
    "ev": ("Electric", "km/kWh", "₹/kWh", "7", "10"),
}


class TripTool(Tool):
    key, title, icon = "trip", "Trip Cost", ft.Icons.DIRECTIONS_CAR
    subtitle = "Fuel · tolls · per person"
    keywords = "trip travel fuel petrol diesel cng ev car bike road trip mileage toll cost per km journey"

    def build(self):
        self.fuel = "petrol"
        self.seg = segmented([(k, v[0]) for k, v in FUELS.items()], self.fuel, self.on_fuel)
        c = self.compute
        self.dist = SliderField("One-way distance (km)", "300", 1, 3000, 5, c, suffix="km")
        self.round = ft.Switch(label="Return trip (double the distance)", value=True, on_change=c,
                               active_color=Pal.accent, label_text_style=ft.TextStyle(color=Pal.text, size=13))
        self.eff = num_field("Mileage", "15", c, suffix="km/L", col={"xs": 6})
        self.price = num_field("Fuel price", "100", c, prefix="₹ ", suffix="/L", col={"xs": 6})
        self.toll = num_field("Tolls & parking (total)", "600", c, prefix="₹ ", col={"xs": 6})
        self.other = num_field("Other costs (food, etc.)", "0", c, prefix="₹ ", col={"xs": 6})
        self.people = num_field("People sharing", "4", c, col={"xs": 12})
        self.main = Stat("Total trip cost", big=True, col=12)
        self.s1 = Stat("Fuel needed")
        self.s2 = Stat("Fuel cost")
        self.s3 = Stat("Per person")
        self.s4 = Stat("Cost per km")
        self.compute()
        return [
            card(label("Vehicle runs on"), self.seg),
            card(self.dist.control, self.round, resp(self.eff, self.price, self.toll, self.other, self.people),
                 title="Trip", icon=ft.Icons.ROUTE),
            card(resp(self.main.control, self.s1.control, self.s2.control, self.s3.control, self.s4.control),
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(note("Fuel prices differ by city; change the price to what you pay. Highway mileage is usually "
                      "better than city mileage.")),
        ]

    def on_fuel(self, e):
        self.fuel = seg_value(e)
        _, eu, pu, de, dp = FUELS[self.fuel]
        self.eff.suffix, self.eff.value = eu, de
        self.price.suffix, self.price.value = pu.replace("₹", ""), dp
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        d = parse_num(self.dist.value)
        eff, price = parse_num(self.eff.value), parse_num(self.price.value)
        toll, other = parse_num(self.toll.value, 0) or 0, parse_num(self.other.value, 0) or 0
        ppl = max(1, int(parse_num(self.people.value, 1) or 1))
        _, eu, pu, _, _ = FUELS[self.fuel]
        self._share = None
        if None in (d, eff, price) or eff <= 0:
            self.main.set("—", "Enter distance, mileage and fuel price")
            for s in (self.s1, self.s2, self.s3, self.s4):
                s.set("—")
            self.upd()
            return
        km = d * (2 if self.round.value else 1)
        qty = km / eff
        fuel_cost = qty * price
        total = fuel_cost + toll + other
        unit = eu.split("/")[1]
        self.main.set(f"₹ {fmt(total, 0, ind)}", f"{fmt(km, 0, ind)} km {'return trip' if self.round.value else 'one way'}")
        self.s1.set(f"{fmt(qty, 1, ind)} {unit}")
        self.s2.set(f"₹ {fmt(fuel_cost, 0, ind)}")
        self.s3.set(f"₹ {fmt(total / ppl, 0, ind)}", f"{ppl} {'person' if ppl == 1 else 'people'}")
        self.s4.set(f"₹ {fuel_cost / km:.2f} fuel", f"₹ {total / km:.2f} all-in")
        self._share = (f"Trip cost ({FUELS[self.fuel][0]})\nDistance: {fmt(km, 0, ind)} km\n"
                       f"Fuel: {fmt(qty, 1, ind)} {unit} = ₹{fmt(fuel_cost, 0, ind)}\n"
                       f"Tolls & other: ₹{fmt(toll + other, 0, ind)}\nTotal: ₹{fmt(total, 0, ind)}"
                       f" (₹{fmt(total / ppl, 0, ind)} each for {ppl})")
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  TIMER & STOPWATCH  (state lives in the App so it keeps running when you leave the screen)
# =====================================================================


def _hms(sec, cs=False):
    sec = max(0.0, sec)
    h, rem = divmod(int(sec), 3600)
    m, s = divmod(rem, 60)
    base = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    return base + (f".{int((sec - int(sec)) * 100):02d}" if cs else "")


class TimerTool(Tool):
    key, title, icon = "timer", "Timer & Stopwatch", ft.Icons.TIMER
    subtitle = "Countdown · stopwatch · laps"
    keywords = "timer stopwatch countdown alarm lap clock cooking exercise pomodoro minutes seconds"

    def build(self):
        self.mode = self.app.settings.get("timer_mode") or "timer"
        self.seg = segmented([("timer", "Timer"), ("sw", "Stopwatch")], self.mode, self.on_mode)
        # ---- timer
        t = self.app.timer
        self.ring = ft.ProgressRing(value=1, stroke_width=12, color=Pal.accent, bgcolor=Pal.border,
                                    width=220, height=220)
        self.t_text = ft.Text("", size=44, weight=ft.FontWeight.BOLD, color=Pal.text)
        self.t_sub = ft.Text("", size=13, color=Pal.muted)
        dial = ft.Stack([self.ring, ft.Container(ft.Column([self.t_text, self.t_sub], spacing=2, tight=True,
                                                           horizontal_alignment=ft.CrossAxisAlignment.CENTER),
                                                 width=220, height=220, alignment=ft.Alignment.CENTER)],
                        width=220, height=220)
        self.presets = ft.Row([self._chip(f"{m} min", lambda e, m=m: self.set_duration(m * 60))
                               for m in (1, 3, 5, 10, 15, 25, 30, 60)], wrap=True, spacing=6, run_spacing=6,
                              alignment=ft.MainAxisAlignment.CENTER)
        self.mins = num_field("Minutes", str(int(t["duration"] // 60)), None, col={"xs": 6})
        self.secs = num_field("Seconds", str(int(t["duration"] % 60)), None, col={"xs": 6})
        set_btn = ft.TextButton("Set custom time", icon=ft.Icons.EDIT, on_click=self.set_custom,
                                style=ft.ButtonStyle(color=Pal.accent))
        self.t_start = ft.FilledButton("Start", icon=ft.Icons.PLAY_ARROW, on_click=self.t_toggle,
                                       style=ft.ButtonStyle(bgcolor=Pal.accent, color=Pal.on_accent), height=48)
        t_reset = ft.OutlinedButton("Reset", icon=ft.Icons.RESTART_ALT, on_click=self.t_reset, height=48,
                                    style=ft.ButtonStyle(color=Pal.text))
        t_plus = ft.OutlinedButton("+1 min", icon=ft.Icons.ADD, on_click=self.t_plus, height=48,
                                   style=ft.ButtonStyle(color=Pal.text))
        self.timer_box = ft.Column([
            ft.Container(dial, alignment=ft.Alignment.CENTER, padding=ft.Padding.only(top=6, bottom=6)),
            ft.Row([self.t_start, t_plus, t_reset], alignment=ft.MainAxisAlignment.CENTER, wrap=True, spacing=10),
            self.presets, resp(self.mins, self.secs), set_btn,
            note("Keep the app open: on phones the alert may not sound if the app is closed or in the background."),
        ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        # ---- stopwatch
        self.sw_text = ft.Text("00:00.00", size=52, weight=ft.FontWeight.BOLD, color=Pal.text,
                               font_family="monospace")
        self.sw_start = ft.FilledButton("Start", icon=ft.Icons.PLAY_ARROW, on_click=self.sw_toggle, height=48,
                                        style=ft.ButtonStyle(bgcolor=Pal.accent, color=Pal.on_accent))
        self.sw_lap = ft.OutlinedButton("Lap", icon=ft.Icons.FLAG, on_click=self.sw_add_lap, height=48,
                                        style=ft.ButtonStyle(color=Pal.text))
        sw_reset = ft.OutlinedButton("Reset", icon=ft.Icons.RESTART_ALT, on_click=self.sw_reset, height=48,
                                     style=ft.ButtonStyle(color=Pal.text))
        self.laps = ft.Column(spacing=0)
        self.sw_box = ft.Column([
            ft.Container(copyable(self.sw_text, lambda: self.sw_text.value), alignment=ft.Alignment.CENTER,
                         padding=ft.Padding.symmetric(vertical=24)),
            ft.Row([self.sw_start, self.sw_lap, sw_reset], alignment=ft.MainAxisAlignment.CENTER, wrap=True,
                   spacing=10),
            self.laps,
        ], spacing=12, horizontal_alignment=ft.CrossAxisAlignment.STRETCH)
        self.show()
        return [card(self.seg, self.timer_box, self.sw_box)]

    def _chip(self, text, on_click):
        return ft.Container(ft.Text(text, size=13, color=Pal.text), bgcolor=Pal.surface2, border_radius=16,
                            padding=ft.Padding.symmetric(horizontal=12, vertical=7), on_click=on_click, ink=True)

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.app.settings.set("timer_mode", self.mode)
        self.show()

    def show(self):
        self.timer_box.visible = self.mode == "timer"
        self.sw_box.visible = self.mode == "sw"
        self.render_laps()
        self.tick(full=True)

    # ---------------- timer
    def set_duration(self, sec):
        t = self.app.timer
        t.update(duration=float(sec), remaining=float(sec), end=None, running=False, done=False)
        self.mins.value, self.secs.value = str(int(sec // 60)), str(int(sec % 60))
        self.tick(full=True)

    def set_custom(self, e):
        sec = (parse_num(self.mins.value, 0) or 0) * 60 + (parse_num(self.secs.value, 0) or 0)
        if sec <= 0:
            self.app.toast("Enter minutes and/or seconds")
            return
        self.set_duration(sec)

    def t_toggle(self, e):
        t = self.app.timer
        if t["running"]:
            t["remaining"] = max(0.0, t["end"] - time.time())
            t["running"], t["end"] = False, None
        else:
            if t["remaining"] <= 0:
                t["remaining"] = t["duration"]
            t["end"] = time.time() + t["remaining"]
            t["running"], t["done"] = True, False
        self.tick(full=True)

    def t_reset(self, e):
        t = self.app.timer
        t.update(remaining=t["duration"], end=None, running=False, done=False)
        self.tick(full=True)

    def t_plus(self, e):
        t = self.app.timer
        if t["running"]:
            t["end"] += 60
            t["duration"] += 60
        else:
            t["remaining"] += 60
            t["duration"] = max(t["duration"], t["remaining"])
        self.tick(full=True)

    # ---------------- stopwatch
    def sw_toggle(self, e):
        s = self.app.sw
        if s["running"]:
            s["elapsed"] += time.time() - s["start"]
            s["running"] = False
        else:
            s["start"], s["running"] = time.time(), True
        self.tick(full=True)

    def sw_now(self):
        s = self.app.sw
        return s["elapsed"] + (time.time() - s["start"] if s["running"] else 0.0)

    def sw_add_lap(self, e):
        s = self.app.sw
        if not s["running"] and self.sw_now() == 0:
            return
        s["laps"].append(self.sw_now())
        self.render_laps()
        self.upd()

    def sw_reset(self, e):
        self.app.sw.update(start=0.0, elapsed=0.0, running=False, laps=[])
        self.render_laps()
        self.tick(full=True)

    def render_laps(self):
        laps = self.app.sw["laps"]
        rows, prev = [], 0.0
        for i, t in enumerate(laps, 1):
            rows.append((f"Lap {i}", _hms(t - prev, True), _hms(t, True)))
            prev = t
        self.laps.controls = [table(["", "Lap time", "Total"], list(reversed(rows)))] if rows else []

    # ---------------- refresh (called ~10x a second by the app while this screen is open)
    def tick(self, full=False):
        t = self.app.timer
        rem = max(0.0, t["end"] - time.time()) if t["running"] else t["remaining"]
        self.t_text.value = _hms(rem + (0.999 if t["running"] and rem > 0 else 0))
        self.t_sub.value = ("Time's up!" if t.get("done") else
                            "running" if t["running"] else "paused" if 0 < rem < t["duration"] else
                            f"of {_hms(t['duration'])}")
        self.ring.value = (rem / t["duration"]) if t["duration"] else 0
        self.t_start.content = "Pause" if t["running"] else ("Resume" if 0 < rem < t["duration"] else "Start")
        self.t_start.icon = ft.Icons.PAUSE if t["running"] else ft.Icons.PLAY_ARROW
        s = self.app.sw
        self.sw_text.value = _hms(self.sw_now(), True)
        self.sw_start.content = "Stop" if s["running"] else ("Resume" if s["elapsed"] else "Start")
        self.sw_start.icon = ft.Icons.PAUSE if s["running"] else ft.Icons.PLAY_ARROW
        self.upd()

    def share_text(self):
        if self.mode == "sw" and self.app.sw["laps"]:
            prev, lines = 0.0, ["Stopwatch laps"]
            for i, t in enumerate(self.app.sw["laps"], 1):
                lines.append(f"Lap {i}: {_hms(t - prev, True)} (total {_hms(t, True)})")
                prev = t
            return "\n".join(lines)
        if self.mode == "sw":
            return f"Stopwatch: {_hms(self.sw_now(), True)}"
        return None

# =====================================================================
#  QUICK PICKERS
# =====================================================================

PIPS = {1: [4], 2: [0, 8], 3: [0, 4, 8], 4: [0, 2, 6, 8], 5: [0, 2, 4, 6, 8], 6: [0, 2, 3, 5, 6, 8]}


def die_face(n, size=64):
    cells = []
    for i in range(9):
        cells.append(ft.Container(
            ft.Container(width=size * 0.16, height=size * 0.16, border_radius=size,
                         bgcolor=Pal.on_accent if i in PIPS[n] else None),
            alignment=ft.Alignment.CENTER, width=size / 3.6, height=size / 3.6))
    grid = ft.Column([ft.Row(cells[r * 3:r * 3 + 3], spacing=0, alignment=ft.MainAxisAlignment.CENTER)
                      for r in range(3)], spacing=0, alignment=ft.MainAxisAlignment.CENTER)
    return ft.Container(grid, width=size, height=size, bgcolor=Pal.accent, border_radius=size * 0.2,
                        alignment=ft.Alignment.CENTER)


class PickerTool(Tool):
    key, title, icon = "pickers", "Quick Pickers", ft.Icons.CASINO
    subtitle = "Coin · dice · number · names"
    keywords = "random coin toss flip dice roll number generator pick name lucky draw team shuffle decide"

    def build(self):
        self.mode = "coin"
        self.seg = segmented([("coin", "Coin"), ("dice", "Dice"), ("num", "Number"), ("list", "Names")],
                             self.mode, self.on_mode)
        # coin
        self.coin = ft.Container(ft.Text("?", size=34, weight=ft.FontWeight.BOLD, color=Pal.on_accent),
                                 width=150, height=150, border_radius=75, bgcolor=Pal.accent,
                                 alignment=ft.Alignment.CENTER, border=ft.Border.all(6, Pal.gold))
        self.coin_tally = ft.Text("", size=13, color=Pal.muted, text_align=ft.TextAlign.CENTER)
        self.heads = self.tails = 0
        self.coin_box = ft.Column([
            ft.Container(self.coin, alignment=ft.Alignment.CENTER, padding=10),
            self._go("Toss coin", self.toss), self.coin_tally,
        ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12)
        # dice
        self.n_dice = 2
        self.dice_seg = segmented([(str(i), str(i)) for i in range(1, 7)], "2", self.on_dice_n)
        self.dice_row = ft.Row([die_face(1), die_face(1)], wrap=True, alignment=ft.MainAxisAlignment.CENTER, spacing=12)
        self.dice_total = ft.Text("", size=18, weight=ft.FontWeight.W_600, color=Pal.text, text_align=ft.TextAlign.CENTER)
        self.dice_box = ft.Column([label("Number of dice"), self.dice_seg,
                                   ft.Container(self.dice_row, padding=10), self.dice_total,
                                   self._go("Roll", self.roll)],
                                  horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12)
        # number
        self.lo = num_field("From", "1", None, col={"xs": 4})
        self.hi = num_field("To", "100", None, col={"xs": 4})
        self.cnt = num_field("How many", "1", None, col={"xs": 4})
        self.uniq = ft.Checkbox(label="No repeats", value=True, active_color=Pal.accent, check_color=Pal.on_accent,
                                label_style=ft.TextStyle(color=Pal.text, size=13))
        self.num_out = ft.Text("", size=34, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True,
                               text_align=ft.TextAlign.CENTER)
        self.num_box = ft.Column([resp(self.lo, self.hi, self.cnt), self.uniq,
                                  copyable(ft.Container(self.num_out, alignment=ft.Alignment.CENTER, padding=10),
                                           lambda: self.num_out.value),
                                  self._go("Generate", self.gen_num)],
                                 horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12)
        # names
        self.names = ft.TextField(label="Names or options, one per line",
                                  value=self.app.settings.get("picker_names") or "Amit\nPriya\nRahul\nSneha\nVikram\nAnjali",
                                  multiline=True, min_lines=4, max_lines=10, border=None, filled=True,
                                  fill_color=Pal.surface2, color=Pal.text, label_style=ft.TextStyle(color=Pal.muted),
                                  on_change=lambda e: self.app.settings.set("picker_names", self.names.value))
        self.teams = num_field("Number of teams", "2", None, col={"xs": 12})
        self.list_out = ft.Column(spacing=6)
        self.list_box = ft.Column([
            self.names,
            ft.Row([self._go("Pick one", self.pick_one, expand=True),
                    self._go("Shuffle", self.shuffle, expand=True, outline=True)], spacing=10),
            ft.Row([ft.Container(self.teams, expand=True),
                    self._go("Make teams", self.make_teams, outline=True)], spacing=10,
                   vertical_alignment=ft.CrossAxisAlignment.CENTER),
            self.list_out,
        ], horizontal_alignment=ft.CrossAxisAlignment.STRETCH, spacing=12)
        self.show()
        return [card(self.seg, self.coin_box, self.dice_box, self.num_box, self.list_box),
                card(note("Uses your device's secure random generator, so every result is fair."))]

    def _go(self, text, handler, expand=False, outline=False):
        if outline:
            return ft.OutlinedButton(text, on_click=handler, height=48, expand=expand,
                                     style=ft.ButtonStyle(color=Pal.text))
        return ft.FilledButton(text, on_click=handler, height=48, expand=expand,
                               style=ft.ButtonStyle(bgcolor=Pal.accent, color=Pal.on_accent))

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.show()

    def show(self):
        for k, b in (("coin", self.coin_box), ("dice", self.dice_box), ("num", self.num_box), ("list", self.list_box)):
            b.visible = self.mode == k
        self.upd()

    def _buzz(self):
        self.app.haptic("light")

    async def toss(self, e):
        for i in range(6):
            self.coin.content.value = "H" if i % 2 else "T"
            self.coin.update()
            await asyncio.sleep(0.07)
        heads = _rng.random() < 0.5
        self.heads += heads
        self.tails += not heads
        self.coin.content.value = "Heads" if heads else "Tails"
        self.coin.content.size = 30
        self.coin_tally.value = f"Heads {self.heads}  ·  Tails {self.tails}"
        self._share = f"Coin toss: {'Heads' if heads else 'Tails'}"
        self._buzz()
        self.upd()

    def on_dice_n(self, e):
        self.n_dice = int(seg_value(e))
        self.dice_row.controls = [die_face(1) for _ in range(self.n_dice)]
        self.dice_total.value = ""
        self.upd()

    async def roll(self, e):
        for _ in range(5):
            self.dice_row.controls = [die_face(_rng.randint(1, 6)) for _ in range(self.n_dice)]
            self.dice_row.update()
            await asyncio.sleep(0.07)
        vals = [_rng.randint(1, 6) for _ in range(self.n_dice)]
        self.dice_row.controls = [die_face(v) for v in vals]
        self.dice_total.value = f"Total {sum(vals)}" if len(vals) > 1 else f"You rolled {vals[0]}"
        self._share = f"Dice: {' + '.join(map(str, vals))}" + (f" = {sum(vals)}" if len(vals) > 1 else "")
        self._buzz()
        self.upd()

    def gen_num(self, e):
        lo, hi = parse_num(self.lo.value), parse_num(self.hi.value)
        n = int(parse_num(self.cnt.value, 1) or 1)
        if lo is None or hi is None:
            self.num_out.value = "Enter a range"
        else:
            lo, hi = int(min(lo, hi)), int(max(lo, hi))
            n = max(1, min(n, 100))
            if self.uniq.value and n > hi - lo + 1:
                self.num_out.value = f"Only {hi - lo + 1} different numbers in that range"
            else:
                nums = (_rng.sample(range(lo, hi + 1), n) if self.uniq.value
                        else [_rng.randint(lo, hi) for _ in range(n)])
                self.num_out.value = ", ".join(map(str, nums))
                self.num_out.size = 34 if n == 1 else 22
                self._share = f"Random number{'s' if n > 1 else ''} ({lo}–{hi}): {self.num_out.value}"
                self._buzz()
        self.upd()

    def _names(self):
        raw = (self.names.value or "").replace(",", "\n")
        return [x.strip() for x in raw.splitlines() if x.strip()]

    def _out(self, title, lines):
        self.list_out.controls = [ft.Container(ft.Column(
            [ft.Text(title, size=13, color=Pal.muted)] +
            [ft.Text(l, size=16, color=Pal.text, weight=ft.FontWeight.W_600, selectable=True) for l in lines],
            spacing=4), bgcolor=Pal.surface2, border_radius=12, padding=12,
            on_click=lambda e: self._copy("\n".join(lines)), ink=True, tooltip="Tap to copy")]

    def _copy(self, t):
        from ui import copy_text
        copy_text(t)

    def pick_one(self, e):
        names = self._names()
        if not names:
            self._out("Add some names first", [])
        else:
            w = _rng.choice(names)
            self._out("And the pick is…", [w])
            self._share = f"Picked: {w}"
            self._buzz()
        self.upd()

    def shuffle(self, e):
        names = self._names()
        _rng.shuffle(names)
        self._out("Shuffled order", [f"{i}. {n}" for i, n in enumerate(names, 1)])
        self._share = "Shuffled order\n" + "\n".join(f"{i}. {n}" for i, n in enumerate(names, 1))
        self.upd()

    def make_teams(self, e):
        names = self._names()
        k = int(parse_num(self.teams.value, 2) or 2)
        k = max(2, min(k, max(2, len(names))))
        _rng.shuffle(names)
        teams = [names[i::k] for i in range(k)]
        lines = [f"Team {i + 1}: {', '.join(t)}" for i, t in enumerate(teams)]
        self._out(f"{k} teams", lines)
        self._share = "Teams\n" + "\n".join(lines)
        self.upd()

    def share_text(self):
        return self._share
