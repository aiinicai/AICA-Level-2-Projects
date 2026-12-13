"""Money tools: Currency, Interest, EMI, SIP, GST, Discount."""
from __future__ import annotations

import asyncio
import math
import time

import flet as ft

from core import calc
from core.calc import fmt, parse_num
from core.data import CURRENCIES
from ui import (Pal, SliderField, Stat, bar_chart, card, copyable, donut, dropdown, label, note, num_field, resp,
                seg_value, segmented, table)


class Tool:
    key = ""
    title = ""
    icon = ft.Icons.APPS
    subtitle = ""
    keywords = ""

    def __init__(self, app):
        self.app = app
        self._share = None

    def share_text(self):
        """Plain-text summary for the Share button (None = nothing to share yet)."""
        return None

    @property
    def ind(self):
        return self.app.settings.get("indian_format")

    def build(self) -> list:
        raise NotImplementedError

    def on_show(self):
        pass

    def on_hide(self):
        pass

    def upd(self):
        self.app.page.update()


def _err(stat: Stat, msg):
    stat.set("—", msg)

# =====================================================================
#  CURRENCY
# =====================================================================


class CurrencyTool(Tool):
    key, title, icon = "currency", "Currency", ft.Icons.CURRENCY_EXCHANGE
    subtitle = "Live rates · INR + 20"
    keywords = "currency exchange forex rate dollar usd euro pound dirham rupee inr convert money"

    def _opts(self):
        show_all = self.app.settings.get("show_all_currencies")
        out = []
        for c in self.app.rates.available(show_all):
            name, flag, _ = CURRENCIES.get(c, (c, "", ""))
            out.append((c, f"{c} · {name}"))
        return out

    def build(self):
        s = self.app.settings
        self.amount = num_field("Amount", "1", self.compute)
        self.src = dropdown("From", self._opts(), s.get("cur_from"), self.on_pick, searchable=True)
        self.dst = dropdown("To", self._opts(), s.get("cur_to"), self.on_pick, searchable=True)
        swap = ft.IconButton(ft.Icons.SWAP_VERT, icon_color=Pal.on_accent, bgcolor=Pal.accent,
                             tooltip="Swap", on_click=self.swap)
        self.result = ft.Text("", size=30, weight=ft.FontWeight.BOLD, color=Pal.accent, selectable=True)
        self.rate_line = ft.Text("", size=13, color=Pal.muted)
        self.status_icon = ft.Icon(ft.Icons.CLOUD_DONE, size=16, color=Pal.muted)
        self.status = ft.Text("", size=12, color=Pal.muted, expand=True)
        self.refresh_btn = ft.TextButton("Refresh", icon=ft.Icons.REFRESH, on_click=self.refresh,
                                         style=ft.ButtonStyle(color=Pal.accent))
        self.all_sw = ft.Switch(label="Show all world currencies", value=s.get("show_all_currencies"),
                                on_change=self.toggle_all, active_color=Pal.accent,
                                label_text_style=ft.TextStyle(color=Pal.muted, size=13))
        self.list_col = ft.Column(spacing=0)
        self.compute()
        self.set_status()
        return [
            card(
                ft.Row([self.status_icon, self.status, self.refresh_btn],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                self.amount,
                ft.Row([ft.Column([self.src, self.dst], expand=True, spacing=10), swap],
                       vertical_alignment=ft.CrossAxisAlignment.CENTER),
                copyable(ft.Container(ft.Column([self.result, self.rate_line], spacing=2),
                                      padding=ft.Padding.only(top=4)), lambda: self.result.value),
            ),
            card(self.list_col, title="Amount in all currencies", icon=ft.Icons.LIST_ALT),
            card(self.all_sw,
                 note("Rates are mid-market reference rates fetched each time the app opens "
                      "(ExchangeRate-API, with jsDelivr currency-api and ECB/Frankfurter as backups). "
                      "Banks and card networks add their own margin.")),
        ]

    def set_status(self):
        r = self.app.rates
        if self.app.rates_loading:
            self.status.value, self.status_icon.name = "Updating rates…", ft.Icons.CLOUD_SYNC
        elif r.status == "live":
            self.status.value = f"Live · {r.source} · fetched {time.strftime('%d %b %H:%M', time.localtime(r.fetched_at))}"
            self.status_icon.name = ft.Icons.CLOUD_DONE
        elif r.status == "cached":
            self.status.value = f"Offline · last saved rates from {time.strftime('%d %b %Y %H:%M', time.localtime(r.fetched_at))}"
            self.status_icon.name = ft.Icons.CLOUD_OFF
        else:
            self.status.value = "Offline · approximate built-in rates. Connect to internet and tap Refresh."
            self.status_icon.name = ft.Icons.CLOUD_OFF

    def on_pick(self, e=None):
        self.app.settings.set("cur_from", self.src.value)
        self.app.settings.set("cur_to", self.dst.value)
        self.compute()

    def swap(self, e):
        self.src.value, self.dst.value = self.dst.value, self.src.value
        self.on_pick()

    def toggle_all(self, e):
        self.app.settings.set("show_all_currencies", self.all_sw.value)
        opts = [ft.DropdownOption(key=k, text=t) for k, t in self._opts()]
        self.src.options, self.dst.options = opts, [ft.DropdownOption(key=o.key, text=o.text) for o in opts]
        self.compute()

    def refresh(self, e=None):
        self.app.page.run_task(self.app.refresh_rates)

    def rates_updated(self):
        self.set_status()
        self.compute()

    def compute(self, e=None):
        r = self.app.rates
        amt = parse_num(self.amount.value, None)
        a, b = self.src.value, self.dst.value
        if amt is None or a not in r.rates or b not in r.rates:
            self.result.value, self.rate_line.value = "—", "Enter an amount"
            self.list_col.controls = []
            self.upd()
            return
        res = r.convert(amt, a, b)
        sym = CURRENCIES.get(b, ("", "", ""))[2]
        dec = 0 if b in ("JPY", "KRW") and abs(res) >= 100 else 2
        self.result.value = f"{sym} {fmt(res, dec, self.ind)} {b}".strip()
        one = r.convert(1, a, b)
        inv = r.convert(1, b, a)
        self.rate_line.value = f"1 {a} = {calc.smart(one, self.ind)} {b}   ·   1 {b} = {calc.smart(inv, self.ind)} {a}"
        self._share = (f"{fmt(amt, 2, self.ind, strip=True)} {a} = {fmt(res, dec, self.ind)} {b}\n"
                       f"Rate: 1 {a} = {calc.smart(one, self.ind)} {b} ({self.app.rates.source})")
        rows = []
        for c in self.app.rates.available(self.app.settings.get("show_all_currencies")):
            if c == a:
                continue
            name, flag, sym = CURRENCIES.get(c, (c, "", ""))
            v = r.convert(amt, a, c)
            rows.append(ft.Container(
                ft.Row([
                    ft.Container(ft.Text(sym or c[:1], size=12 if len(sym) > 2 else 14, color=Pal.on_accent,
                                         weight=ft.FontWeight.BOLD), width=34, height=34, border_radius=17,
                                 bgcolor=Pal.accent, alignment=ft.Alignment.CENTER),
                    ft.Column([ft.Text(c, weight=ft.FontWeight.W_600, color=Pal.text, size=14),
                               ft.Text(name, size=11, color=Pal.muted)], spacing=0, expand=True),
                    ft.Text(f"{fmt(v, 2, self.ind)}", size=15, color=Pal.text, selectable=True),
                ]),
                padding=ft.Padding.symmetric(horizontal=6, vertical=7), border=ft.Border.only(bottom=ft.BorderSide(0.5, Pal.border)),
                on_click=lambda e, c=c: self._pick_to(c),
            ))
        self.list_col.controls = rows
        self.upd()

    def share_text(self):
        return self._share

    def _pick_to(self, c):
        self.dst.value = c
        self.on_pick()

# =====================================================================
#  INTEREST (Simple / Compound, goal seek)
# =====================================================================


class InterestTool(Tool):
    key, title, icon = "interest", "Interest", ft.Icons.SAVINGS
    subtitle = "FD · Simple & Compound · Goal seek"
    keywords = "fd fixed deposit simple compound interest maturity rate goal savings bank"

    def build(self):
        self.kind = "ci"
        self.mode = "maturity"
        self.kind_seg = segmented([("si", "Simple"), ("ci", "Compound")], self.kind, self.on_kind)
        self.mode_seg = segmented([("maturity", "Maturity"), ("rate", "Rate"), ("time", "Time"),
                                   ("principal", "Principal")], self.mode, self.on_mode)
        self.p = SliderField("Principal / deposit", "100000", 1000, 10000000, 1000, self.compute, prefix="₹ ")
        self.target = SliderField("Goal / maturity amount", "200000", 10000, 50000000, 10000, self.compute,
                                  prefix="₹ ")
        self.rate = SliderField("Interest rate (% p.a.)", "7.5", 0.5, 20, 0.05, self.compute, suffix="%",
                                decimals=2)
        self.years = SliderField("Years", "5", 0, 40, 1, self.compute, col={"xs": 8, "sm": 4})
        self.months = num_field("Months", "0", self.compute, col={"xs": 4, "sm": 2})
        self.freq = dropdown("Compounding", [(k, k) for k in calc.FREQUENCIES], "Quarterly",
                             self.compute, col={"xs": 12, "sm": 6})
        self.main = Stat("Maturity amount", big=True, col=12)
        self.s1 = Stat("Interest earned")
        self.s2 = Stat("Effective annual yield")
        self.chart = ft.Column()
        self.growth = ft.Column()
        self.inputs = resp(self.p.control, self.target.control, self.rate.control, self.freq,
                           self.years.control, self.months)
        self.apply_visibility()
        self.compute()
        return [
            card(label("Interest type"), self.kind_seg, label("What do you want to find?"), self.mode_seg),
            card(self.inputs, title="Inputs", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control), title="Result", icon=ft.Icons.INSIGHTS),
            card(self.chart, self.growth, title="Year-wise growth", icon=ft.Icons.TRENDING_UP),
            card(note("Indian bank FDs usually compound quarterly. Goal-seek modes solve exactly for the "
                      "rate, time or principal needed to reach your goal amount.")),
        ]

    def on_kind(self, e):
        self.kind = seg_value(e)
        self.apply_visibility()
        self.compute()

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.apply_visibility()
        self.compute()

    def apply_visibility(self):
        m = self.mode
        self.p.visible = m != "principal"
        self.target.visible = m != "maturity"
        self.rate.visible = m != "rate"
        self.years.visible = self.months.visible = m != "time"
        self.freq.visible = self.kind == "ci"
        self.s2.control.visible = self.kind == "ci"

    def compute(self, e=None):
        P = parse_num(self.p.value)
        A = parse_num(self.target.value)
        r = parse_num(self.rate.value)
        t = (parse_num(self.years.value, 0) or 0) + (parse_num(self.months.value, 0) or 0) / 12
        n = calc.FREQUENCIES.get(self.freq.value, 4)
        ci = self.kind == "ci"
        ind = self.ind
        self._share = None
        try:
            if self.mode == "maturity":
                if None in (P, r) or t <= 0:
                    raise ValueError("Enter principal, rate and tenure")
                A = calc.ci_maturity(P, r, t, n) if ci else calc.si_maturity(P, r, t)
                self.main.set(f"₹ {fmt(A, 2, ind)}", calc.words_short(A, ind), "Maturity amount")
            elif self.mode == "rate":
                if None in (P, A) or t <= 0 or P <= 0 or A <= 0:
                    raise ValueError("Enter principal, goal and tenure")
                r = calc.ci_rate(P, A, t, n) if ci else calc.si_rate(P, A, t)
                self.main.set(f"{r:.3f} % p.a.", f"needed to grow ₹{fmt(P, 0, ind)} to ₹{fmt(A, 0, ind)}",
                              "Required interest rate")
            elif self.mode == "time":
                if None in (P, A, r) or P <= 0 or r <= 0 or A <= P:
                    raise ValueError("Goal must exceed principal, rate > 0")
                t = calc.ci_years(P, A, r, n) if ci else calc.si_years(P, A, r)
                y = int(t)
                mo = (t - y) * 12
                self.main.set(f"{y} yr {mo:.1f} mo", f"= {t:.2f} years", "Time required")
            else:
                if None in (A, r) or t <= 0:
                    raise ValueError("Enter goal, rate and tenure")
                P = calc.ci_principal(A, r, t, n) if ci else calc.si_principal(A, r, t)
                self.main.set(f"₹ {fmt(P, 2, ind)}", f"invest today to get ₹{fmt(A, 0, ind)}",
                              "Principal required today")
            self.s1.set(f"₹ {fmt(A - P, 2, ind)}", f"{(A / P - 1) * 100:.2f}% total return")
            if ci:
                self.s2.set(f"{calc.effective_annual_rate(r, n):.3f} %", f"{self.freq.value} compounding")
            rows, bars = [], []
            yrs = int(math.ceil(t))
            step = max(1, yrs // 25)
            for y in list(range(step, yrs + 1, step)) + ([t] if t != int(t) else []):
                yy = min(y, t)
                bal = calc.ci_maturity(P, r, yy, n) if ci else calc.si_maturity(P, r, yy)
                lab = f"{yy:g}" if yy == int(yy) else f"{yy:.1f}"
                rows.append((lab, fmt(bal - P, 0, ind), fmt(bal, 0, ind)))
                bars.append((f"Y{lab}", P, bal - P))
            self.chart.controls = [bar_chart(bars, "Principal", "Interest",
                                             fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            self.growth.controls = [table(["Year", "Interest", "Balance (₹)"], rows)]
            kind = (f"Compound ({self.freq.value})" if ci else "Simple") + " interest"
            yrs_txt = f"{t:.2f}".rstrip("0").rstrip(".")
            self._share = (f"{kind}\nPrincipal: ₹{fmt(P, 0, ind)}\nRate: {r:.2f}% p.a.\nTenure: {yrs_txt} years\n"
                           f"Maturity: ₹{fmt(A, 0, ind)}\nInterest earned: ₹{fmt(A - P, 0, ind)}")
        except (ValueError, ZeroDivisionError, OverflowError) as ex:
            self.main.set("—", str(ex) if isinstance(ex, ValueError) else "Check inputs")
            self.s1.set("—"); self.s2.set("—")
            self.chart.controls = []
            self.growth.controls = []
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  EMI (goal seek)
# =====================================================================


class EmiTool(Tool):
    key, title, icon = "emi", "Loan EMI", ft.Icons.ACCOUNT_BALANCE
    subtitle = "EMI · tenure · rate · loan amount"
    keywords = "emi loan home car personal mortgage tenure amortization repayment instalment"

    def build(self):
        self.mode = "emi"
        self.mode_seg = segmented([("emi", "EMI"), ("tenure", "Tenure"), ("rate", "Rate"),
                                   ("amount", "Loan amt")], self.mode, self.on_mode)
        self.p = SliderField("Loan amount", "2500000", 50000, 20000000, 50000, self.compute, prefix="₹ ")
        self.rate = SliderField("Interest rate (% p.a.)", "8.5", 1, 20, 0.05, self.compute, suffix="%",
                                decimals=2)
        self.years = SliderField("Tenure years", "20", 1, 30, 1, self.compute, col={"xs": 8, "sm": 4})
        self.months = num_field("+ months", "0", self.compute, col={"xs": 4, "sm": 2})
        self.e = SliderField("Monthly EMI you can pay", "25000", 1000, 500000, 500, self.compute, prefix="₹ ")
        self.main = Stat("Monthly EMI", big=True, col=12)
        self.s1 = Stat("Total interest")
        self.s2 = Stat("Total amount payable")
        self.donut = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.chart = ft.Column()
        self.sched = ft.Column()
        self.apply_visibility()
        self.compute()
        return [
            card(label("Solve for (goal seek)"), self.mode_seg),
            card(resp(self.p.control, self.rate.control, self.e.control, self.years.control, self.months),
                 title="Inputs", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control), self.donut,
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(self.chart, self.sched, title="Year-wise repayment", icon=ft.Icons.CALENDAR_MONTH),
            card(note("EMI = P·r·(1+r)ⁿ / ((1+r)ⁿ − 1), r = monthly rate. 'Rate' mode goal-seeks the "
                      "interest rate implied by an EMI offer — useful to check 'no-cost' or flat-rate deals.")),
        ]

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.apply_visibility()
        self.compute()

    def apply_visibility(self):
        m = self.mode
        self.p.visible = m != "amount"
        self.rate.visible = m != "rate"
        self.years.visible = self.months.visible = m != "tenure"
        self.e.visible = m != "emi"

    def compute(self, e=None):
        ind = self.ind
        P = parse_num(self.p.value)
        r = parse_num(self.rate.value)
        E = parse_num(self.e.value)
        n = (parse_num(self.years.value, 0) or 0) * 12 + (parse_num(self.months.value, 0) or 0)
        self._share = None
        try:
            if self.mode == "emi":
                if None in (P, r) or n <= 0:
                    raise ValueError("Enter loan amount, rate and tenure")
                E = calc.emi(P, r, n)
                self.main.set(f"₹ {fmt(E, 0, ind)}", f"for {int(n)} months", "Monthly EMI")
            elif self.mode == "tenure":
                if None in (P, r, E) or E <= 0:
                    raise ValueError("Enter loan amount, rate and EMI")
                n = calc.emi_months(P, E, r)
                if math.isinf(n):
                    raise ValueError(f"EMI too low — must exceed ₹{fmt(P * r / 1200, 0, ind)} (monthly interest)")
                nm = math.ceil(n - 1e-9)
                self.main.set(f"{nm // 12} yr {nm % 12} mo", f"{nm} EMIs (last one smaller)", "Tenure required")
            elif self.mode == "rate":
                if None in (P, E) or n <= 0:
                    raise ValueError("Enter loan amount, EMI and tenure")
                r = calc.emi_rate(P, E, n)
                self.main.set(f"{r:.3f} % p.a.", "effective reducing-balance rate", "Interest rate implied")
            else:
                if None in (r, E) or n <= 0:
                    raise ValueError("Enter EMI, rate and tenure")
                P = calc.emi_principal(E, r, n)
                self.main.set(f"₹ {fmt(P, 0, ind)}", calc.words_short(P, ind), "Loan you can afford")
            rows = calc.amortization_yearly(P, r, n, E)
            total = sum(pp + ii for _, pp, ii, _ in rows)
            interest = total - P
            self.s1.set(f"₹ {fmt(interest, 0, ind)}", calc.words_short(interest, ind))
            self.s2.set(f"₹ {fmt(total, 0, ind)}", calc.words_short(total, ind))
            self.donut.controls = [donut(P, max(interest, 0), "Principal", "Interest",
                                         "Total payable", "₹" + (calc.words_short(total, ind) or fmt(total, 0, ind)))]
            self.chart.controls = [bar_chart([(str(y), pp, ii) for y, pp, ii, _ in rows],
                                             "Principal paid", "Interest paid",
                                             fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            self.sched.controls = [table(["Year", "Principal", "Interest", "Balance"],
                                         [(str(y), fmt(pp, 0, ind), fmt(ii, 0, ind), fmt(b, 0, ind))
                                          for y, pp, ii, b in rows])]
            months_txt = f"{int(math.ceil(n - 1e-9))} months"
            self._share = (f"Loan EMI\nLoan amount: ₹{fmt(P, 0, ind)}\nInterest rate: {r:.2f}% p.a.\n"
                           f"Tenure: {months_txt}\nMonthly EMI: ₹{fmt(E, 0, ind)}\n"
                           f"Total interest: ₹{fmt(interest, 0, ind)}\nTotal payable: ₹{fmt(total, 0, ind)}")
        except (ValueError, ZeroDivisionError, OverflowError) as ex:
            self.main.set("—", str(ex) if isinstance(ex, ValueError) else "Check inputs")
            self.s1.set("—"); self.s2.set("—")
            self.donut.controls = []
            self.chart.controls = []
            self.sched.controls = []
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  SIP / Lumpsum
# =====================================================================


class SipTool(Tool):
    key, title, icon = "sip", "SIP & Goals", ft.Icons.SHOW_CHART
    subtitle = "Mutual fund SIP · step-up · goal"
    keywords = "sip mutual fund investment lumpsum goal step-up wealth returns retirement"

    def build(self):
        self.mode = "fv"
        self.mode_seg = segmented([("fv", "Future value"), ("need", "SIP needed"), ("time", "Time needed")],
                                  self.mode, self.on_mode)
        self.amt = SliderField("Monthly SIP", "10000", 500, 200000, 500, self.compute, prefix="₹ ")
        self.goal = SliderField("Goal amount", "10000000", 100000, 100000000, 100000, self.compute, prefix="₹ ")
        self.rate = SliderField("Expected return (% p.a.)", "12", 1, 30, 0.5, self.compute, suffix="%",
                                decimals=1)
        self.years = SliderField("Years", "15", 1, 40, 1, self.compute)
        self.step = num_field("Annual step-up", "0", self.compute, suffix="%", col={"xs": 6, "sm": 6})
        self.lump = num_field("Lumpsum today", "0", self.compute, prefix="₹ ", col={"xs": 6, "sm": 6})
        self.main = Stat("Future value", big=True, col=12)
        self.s1 = Stat("Total invested")
        self.s2 = Stat("Estimated gains")
        self.donut = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.chart = ft.Column()
        self.apply_visibility()
        self.compute()
        return [
            card(label("Solve for"), self.mode_seg),
            card(resp(self.amt.control, self.goal.control, self.rate.control, self.years.control,
                      self.step, self.lump), title="Inputs", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control), self.donut,
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(self.chart, title="Growth over time", icon=ft.Icons.TRENDING_UP),
            card(note("Assumes investment at the start of each month and a constant return; market-linked "
                      "returns vary. Step-up raises the SIP by that % every 12 months.")),
        ]

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.apply_visibility()
        self.compute()

    def apply_visibility(self):
        self.amt.visible = self.mode != "need"
        self.goal.visible = self.mode != "fv"
        self.years.visible = self.mode != "time"

    def _value_at(self, S, r, y, st, L):
        fv, inv = calc.sip_fv(S, r, y, st)
        return fv + calc.ci_maturity(L, r, y, 12), inv + L

    def compute(self, e=None):
        ind = self.ind
        S, G = parse_num(self.amt.value), parse_num(self.goal.value)
        r, st = parse_num(self.rate.value), parse_num(self.step.value, 0) or 0
        y, L = parse_num(self.years.value), parse_num(self.lump.value, 0) or 0
        self._share = None
        try:
            if r is None:
                raise ValueError("Enter expected return")
            if self.mode == "fv":
                if S is None or not y or y <= 0:
                    raise ValueError("Enter SIP amount and years")
            elif self.mode == "need":
                if G is None or not y or y <= 0:
                    raise ValueError("Enter goal and years")
                rem = G - calc.ci_maturity(L, r, y, 12)
                S = max(0.0, calc.sip_needed(rem, r, y, st)) if rem > 0 else 0.0
            else:
                if S is None or G is None or S <= 0:
                    raise ValueError("Enter SIP and goal")
                y = None
                for m in range(1, 1201):
                    if self._value_at(S, r, m / 12, st, L)[0] >= G:
                        y = m / 12
                        break
                if y is None:
                    raise ValueError("Goal not reachable within 100 years")
            fv, inv = self._value_at(S, r, y, st, L)
            if self.mode == "fv":
                self.main.set(f"₹ {fmt(fv, 0, ind)}", calc.words_short(fv, ind), "Future value")
            elif self.mode == "need":
                self.main.set(f"₹ {fmt(S, 0, ind)} / month", f"to reach ₹{fmt(G, 0, ind)} in {y:g} years",
                              "Monthly SIP needed")
            else:
                yy, mm = int(y), round((y - int(y)) * 12)
                self.main.set(f"{yy} yr {mm} mo", f"to reach ₹{fmt(G, 0, ind)}", "Time needed")
            self.s1.set(f"₹ {fmt(inv, 0, ind)}", calc.words_short(inv, ind))
            self.s2.set(f"₹ {fmt(fv - inv, 0, ind)}", calc.words_short(fv - inv, ind))
            self.donut.controls = [donut(inv, max(fv - inv, 0), "Invested", "Gains",
                                         "Future value", "₹" + (calc.words_short(fv, ind) or fmt(fv, 0, ind)))]
            yrs = int(math.ceil(y))
            stp = max(1, yrs // 30)
            bars = []
            for k in list(range(stp, yrs + 1, stp)):
                kk = min(k, y)
                v, i = self._value_at(S, r, kk, st, L)
                bars.append((f"Y{k}", i, max(v - i, 0)))
            self.chart.controls = [bar_chart(bars, "Invested", "Gains", fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            yrs_txt = f"{y:.2f}".rstrip("0").rstrip(".")
            self._share = (f"SIP plan\nMonthly SIP: ₹{fmt(S, 0, ind)}" + (f" (+{st:g}%/yr step-up)" if st else "") +
                           (f"\nLumpsum: ₹{fmt(L, 0, ind)}" if L else "") +
                           f"\nExpected return: {r:g}% p.a.\nPeriod: {yrs_txt} years\n"
                           f"Total invested: ₹{fmt(inv, 0, ind)}\nFuture value: ₹{fmt(fv, 0, ind)}")
        except (ValueError, ZeroDivisionError, OverflowError) as ex:
            self.main.set("—", str(ex) if isinstance(ex, ValueError) else "Check inputs")
            self.s1.set("—"); self.s2.set("—")
            self.donut.controls = []
            self.chart.controls = []
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  INFLATION
# =====================================================================


class InflationTool(Tool):
    key, title, icon = "inflation", "Inflation", ft.Icons.TRENDING_UP
    subtitle = "Future cost · value of money"
    keywords = "inflation future cost purchasing power price rise value of money cpi"

    def build(self):
        self.mode = "future"
        self.mode_seg = segmented([("future", "Future cost"), ("today", "Today's value")], self.mode, self.on_mode)
        self.amt = SliderField("Cost today", "100000", 1000, 50000000, 1000, self.compute, prefix="₹ ")
        self.rate = SliderField("Inflation rate (% p.a.)", "6", 1, 15, 0.1, self.compute, suffix="%", decimals=1)
        self.years = SliderField("Years", "10", 1, 40, 1, self.compute)
        self.main = Stat("Cost after 10 years", big=True, col=12)
        self.s1 = Stat("Increase")
        self.s2 = Stat("₹100 today will buy")
        self.chart = ft.Column()
        self.compute()
        return [
            card(label("What do you want to know?"), self.mode_seg),
            card(resp(self.amt.control, self.rate.control, self.years.control), title="Inputs", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control), title="Result", icon=ft.Icons.INSIGHTS),
            card(self.chart, title="Year by year", icon=ft.Icons.BAR_CHART),
            card(note("Many financial planners assume about 6% general inflation in India, and 8–10% for "
                      "education and healthcare costs. Use your own estimate for a specific goal.")),
        ]

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.amt.tf.label = "Cost today" if self.mode == "future" else "Amount in the future"
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        A, r, y = parse_num(self.amt.value), parse_num(self.rate.value), parse_num(self.years.value)
        self._share = None
        if None in (A, r, y) or y <= 0:
            self.main.set("—", "Enter amount, rate and years")
            self.s1.set("—"); self.s2.set("—"); self.chart.controls = []
            self.upd()
            return
        yt = f"{y:g}"
        loss = (1 - calc.deflate(1, r, y)) * 100
        self.s2.set(f"₹ {fmt(calc.deflate(100, r, y), 2, ind)} worth", f"in {yt} years — {loss:.1f}% purchasing power lost")
        bars = []
        stp = max(1, int(math.ceil(y)) // 30)
        if self.mode == "future":
            F = calc.inflate(A, r, y)
            self.main.set(f"₹ {fmt(F, 0, ind)}", calc.words_short(F, ind), f"Cost after {yt} years")
            self.s1.set(f"₹ {fmt(F - A, 0, ind)}", f"{(F / A - 1) * 100:.1f}% more than today")
            for k in range(stp, int(math.ceil(y)) + 1, stp):
                v = calc.inflate(A, r, min(k, y))
                bars.append((f"Y{k}", A, v - A))
            self.chart.controls = [bar_chart(bars, "Cost today", "Rise due to inflation",
                                             fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            self._share = (f"Inflation\nCost today: ₹{fmt(A, 0, ind)}\nInflation: {r:g}% p.a.\n"
                           f"Cost after {yt} years: ₹{fmt(F, 0, ind)}")
        else:
            T = calc.deflate(A, r, y)
            self.main.set(f"₹ {fmt(T, 0, ind)}", "in today's money", f"Real value of ₹{fmt(A, 0, ind)} after {yt} years")
            self.s1.set(f"₹ {fmt(A - T, 0, ind)}", "value eroded by inflation", "Loss in value")
            for k in range(stp, int(math.ceil(y)) + 1, stp):
                v = calc.deflate(A, r, min(k, y))
                bars.append((f"Y{k}", v, A - v))
            self.chart.controls = [bar_chart(bars, "Real value", "Lost to inflation",
                                             fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            self._share = (f"Inflation\n₹{fmt(A, 0, ind)} received after {yt} years\nInflation: {r:g}% p.a.\n"
                           f"Worth in today's money: ₹{fmt(T, 0, ind)}")
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  GST
# =====================================================================


class GstTool(Tool):
    key, title, icon = "gst", "GST", ft.Icons.RECEIPT_LONG
    subtitle = "Add / remove GST · CGST/SGST"
    keywords = "gst tax cgst sgst igst invoice bill inclusive exclusive"

    RATES = ["3", "5", "12", "18", "28", "40"]

    def share_text(self):
        return self._share

    def build(self):
        self.mode = "add"
        self.mode_seg = segmented([("add", "Add GST (exclusive)"), ("remove", "Remove GST (inclusive)")],
                                  self.mode, self.on_mode)
        self.amt = num_field("Amount", "1000", self.compute, prefix="₹ ")
        self.rate = num_field("GST rate", "18", self.compute, suffix="%", expand=False)
        self.rate.width = 130
        self.chips = ft.Row([ft.Chip(label=ft.Text(f"{r}%"), on_click=lambda e, r=r: self.pick(r),
                                     bgcolor=Pal.surface2) for r in self.RATES], wrap=True, spacing=6)
        self.main = Stat("Total (incl. GST)", big=True, col=12)
        self.s_base = Stat("Net amount (excl. GST)")
        self.s_tax = Stat("Total GST")
        self.s_c = Stat("CGST")
        self.s_s = Stat("SGST / UTGST")
        self.compute()
        return [
            card(self.mode_seg, self.amt, ft.Row([self.rate, ft.Container(self.chips, expand=True)],
                                                 vertical_alignment=ft.CrossAxisAlignment.CENTER)),
            card(resp(self.main.control, self.s_base.control, self.s_tax.control, self.s_c.control,
                      self.s_s.control), title="Breakup", icon=ft.Icons.INSIGHTS),
            card(note("Intra-state supply: GST is split equally into CGST + SGST. Inter-state supply: the full "
                      "amount is IGST. Check the current rate for your goods/service on the GST portal.")),
        ]

    def pick(self, r):
        self.rate.value = r
        self.compute()

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        a, r = parse_num(self.amt.value), parse_num(self.rate.value)
        if a is None or r is None:
            for s in (self.main, self.s_base, self.s_tax, self.s_c, self.s_s):
                s.set("—")
        else:
            base, tax, gross = calc.gst_add(a, r) if self.mode == "add" else calc.gst_remove(a, r)
            self.main.set(f"₹ {fmt(gross, 2, ind)}")
            self.s_base.set(f"₹ {fmt(base, 2, ind)}")
            self.s_tax.set(f"₹ {fmt(tax, 2, ind)}", f"IGST if inter-state @ {r:g}%")
            self.s_c.set(f"₹ {fmt(tax / 2, 2, ind)}", f"@ {r / 2:g}%")
            self.s_s.set(f"₹ {fmt(tax / 2, 2, ind)}", f"@ {r / 2:g}%")
            self._share = (f"GST @ {r:g}%\nNet amount: ₹{fmt(base, 2, ind)}\nCGST: ₹{fmt(tax / 2, 2, ind)}\n"
                           f"SGST: ₹{fmt(tax / 2, 2, ind)}\nTotal GST: ₹{fmt(tax, 2, ind)}\nTotal: ₹{fmt(gross, 2, ind)}")
        self.upd()

# =====================================================================
#  DISCOUNT
# =====================================================================


class DiscountTool(Tool):
    key, title, icon = "discount", "Discount", ft.Icons.LOCAL_OFFER
    subtitle = "Sale price · extra off · savings"
    keywords = "discount sale offer coupon cashback price off shopping"

    def share_text(self):
        return self._share

    def build(self):
        self.price = num_field("Original price (MRP)", "2499", self.compute, prefix="₹ ")
        self.d1 = num_field("Discount", "40", self.compute, suffix="%", col={"xs": 6})
        self.d2 = num_field("Extra discount", "10", self.compute, suffix="%", col={"xs": 6})
        self.flat = num_field("Flat off / coupon (₹)", "0", self.compute, prefix="₹ ", col={"xs": 6})
        self.cash = num_field("Cashback (₹)", "0", self.compute, prefix="₹ ", col={"xs": 6})
        self.main = Stat("You pay", big=True, col=12)
        self.s1 = Stat("You save")
        self.s2 = Stat("Effective discount")
        self.compute()
        return [
            card(self.price, resp(self.d1, self.d2, self.flat, self.cash)),
            card(resp(self.main.control, self.s1.control, self.s2.control), title="Result", icon=ft.Icons.INSIGHTS),
            card(note("“40% + 10% extra” is not 50% off — the extra discount applies to the already reduced price.")),
        ]

    def compute(self, e=None):
        ind = self.ind
        p = parse_num(self.price.value)
        if p is None or p <= 0:
            self.main.set("—"); self.s1.set("—"); self.s2.set("—")
        else:
            d1, d2 = parse_num(self.d1.value, 0) or 0, parse_num(self.d2.value, 0) or 0
            fl, cb = parse_num(self.flat.value, 0) or 0, parse_num(self.cash.value, 0) or 0
            after = p * (1 - d1 / 100) * (1 - d2 / 100) - fl
            net = max(after - cb, 0)
            self.main.set(f"₹ {fmt(max(after, 0), 2, ind)}",
                          f"net ₹{fmt(net, 2, ind)} after cashback" if cb else None)
            self.s1.set(f"₹ {fmt(p - net, 2, ind)}")
            self.s2.set(f"{(1 - net / p) * 100:.2f} %")
            self._share = (f"Discount\nMRP: ₹{fmt(p, 2, ind)}\nYou pay: ₹{fmt(max(after, 0), 2, ind)}\n"
                           f"You save: ₹{fmt(p - net, 2, ind)} ({(1 - net / p) * 100:.1f}% off)")
        self.upd()
