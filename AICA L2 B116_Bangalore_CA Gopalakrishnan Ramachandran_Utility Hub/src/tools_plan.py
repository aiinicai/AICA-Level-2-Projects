"""Planning tools: Loan prepayment, Savings schemes (RD/PPF/EPF/Sukanya), Retirement."""
from __future__ import annotations

import math
from datetime import date

import flet as ft

from core import calc
from core.calc import fmt, parse_num
from tools_money import Tool
from ui import (Pal, SliderField, Stat, bar_chart, card, donut, dropdown, label, note, num_field, resp,
                seg_value, segmented, table)


def _ym(months):
    months = int(math.ceil(months - 1e-9))
    y, m = divmod(months, 12)
    return f"{y} yr {m} mo" if m else f"{y} yr"

# =====================================================================
#  LOAN PREPAYMENT
# =====================================================================


class PrepayTool(Tool):
    key, title, icon = "prepay", "Loan Prepayment", ft.Icons.PAYMENTS
    subtitle = "Part-payment · interest saved"
    keywords = "prepayment part payment prepay foreclose loan home loan emi reduce tenure interest saved extra"

    def build(self):
        self.mode = "tenure"
        self.mode_seg = segmented([("tenure", "Reduce tenure"), ("emi", "Reduce EMI")], self.mode, self.on_mode)
        self.p = SliderField("Outstanding loan amount", "5000000", 100000, 20000000, 50000, self.compute, prefix="₹ ")
        self.rate = SliderField("Interest rate (% p.a.)", "8.5", 1, 20, 0.05, self.compute, suffix="%", decimals=2)
        self.years = SliderField("Remaining tenure (years)", "20", 1, 30, 1, self.compute, col={"xs": 8, "sm": 4})
        self.months = num_field("+ months", "0", self.compute, col={"xs": 4, "sm": 2})
        self.lump = SliderField("One-time prepayment", "500000", 0, 5000000, 10000, self.compute, prefix="₹ ")
        self.after = num_field("Paid after (months from now)", "12", self.compute, col={"xs": 12, "sm": 6})
        self.extra = SliderField("Extra payment every month", "0", 0, 100000, 500, self.compute, prefix="₹ ")
        self.main = Stat("Interest saved", big=True, col=12)
        self.s1 = Stat("Loan ends")
        self.s2 = Stat("Monthly EMI")
        self.donut = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.cmp = ft.Column()
        self.chart = ft.Column()
        self.compute()
        return [
            card(resp(self.p.control, self.rate.control, self.years.control, self.months),
                 title="Your loan today", icon=ft.Icons.ACCOUNT_BALANCE),
            card(resp(self.lump.control, self.after, self.extra.control),
                 label("After a prepayment, the bank either keeps the EMI and shortens the loan, or keeps the "
                       "tenure and lowers the EMI:"), self.mode_seg,
                 title="Prepayments", icon=ft.Icons.PAYMENTS),
            card(resp(self.main.control, self.s1.control, self.s2.control), self.donut,
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(self.cmp, title="Without vs with prepayment", icon=ft.Icons.COMPARE_ARROWS),
            card(self.chart, title="Year-wise payments (with prepayment)", icon=ft.Icons.BAR_CHART),
            card(note("Reducing the tenure usually saves much more interest than reducing the EMI. Most banks "
                      "charge no prepayment penalty on floating-rate home loans; check your loan terms.")),
        ]

    def on_mode(self, e):
        self.mode = seg_value(e)
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        P, r = parse_num(self.p.value), parse_num(self.rate.value)
        n = (parse_num(self.years.value, 0) or 0) * 12 + (parse_num(self.months.value, 0) or 0)
        L = parse_num(self.lump.value, 0) or 0
        k = int(parse_num(self.after.value, 1) or 1)
        X = parse_num(self.extra.value, 0) or 0
        self._share = None
        if None in (P, r) or P <= 0 or n <= 0:
            for s in (self.main, self.s1, self.s2):
                s.set("—")
            self.main.sub.value, self.main.sub.visible = "Enter loan amount, rate and tenure", True
            self.donut.controls, self.cmp.controls, self.chart.controls = [], [], []
            self.upd()
            return
        base = calc.prepayment_plan(P, r, n)
        new = calc.prepayment_plan(P, r, n, lump=L, lump_month=max(1, k), extra_monthly=X, mode=self.mode)
        saved = base["interest"] - new["interest"]
        self.main.set(f"₹ {fmt(saved, 0, ind)}", calc.words_short(saved, ind) or None)
        if self.mode == "tenure":
            cut = base["months"] - new["months"]
            self.s1.set(_ym(new["months"]), f"{_ym(cut)} earlier" if cut > 0 else "no change", "Loan ends in")
            self.s2.set(f"₹ {fmt(new['emi_start'], 0, ind)}", "EMI unchanged", "Monthly EMI")
        else:
            self.s1.set(_ym(new["months"]), "tenure unchanged", "Loan ends in")
            self.s2.set(f"₹ {fmt(new['emi_end'], 0, ind)}",
                        f"down from ₹{fmt(base['emi_start'], 0, ind)}", "EMI after prepayment")
        self.donut.controls = [donut(new["interest"], max(saved, 0), "Interest you pay", "Interest saved",
                                     "Interest saved", "₹" + (calc.words_short(saved, ind) or fmt(saved, 0, ind)))]
        self.cmp.controls = [table(["", "Without", "With prepayment"], [
            ("EMI", f"₹{fmt(base['emi_start'], 0, ind)}",
             f"₹{fmt(new['emi_end'] if self.mode == 'emi' else new['emi_start'], 0, ind)}"),
            ("Tenure", _ym(base["months"]), _ym(new["months"])),
            ("Total interest", f"₹{fmt(base['interest'], 0, ind)}", f"₹{fmt(new['interest'], 0, ind)}"),
            ("Total paid", f"₹{fmt(base['paid'], 0, ind)}", f"₹{fmt(new['paid'], 0, ind)}"),
        ])]
        self.chart.controls = [bar_chart([(str(y), pp, ii) for y, ii, pp, _ in new["yearly"]],
                                         "Principal repaid", "Interest", fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
        parts = []
        if L:
            parts.append(f"₹{fmt(L, 0, ind)} after {k} months")
        if X:
            parts.append(f"₹{fmt(X, 0, ind)} extra every month")
        self._share = (f"Loan prepayment\nLoan: ₹{fmt(P, 0, ind)} @ {r:.2f}% for {_ym(n)}\n"
                       f"Prepayment: {', '.join(parts) or 'none'}\n"
                       f"Interest saved: ₹{fmt(saved, 0, ind)}\nLoan ends in: {_ym(new['months'])}"
                       + (f"\nNew EMI: ₹{fmt(new['emi_end'], 0, ind)}" if self.mode == "emi" else ""))
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  SAVINGS SCHEMES: RD / PPF / EPF / SUKANYA
# =====================================================================


class SchemesTool(Tool):
    key, title, icon = "schemes", "RD · PPF · EPF · SSY", ft.Icons.ACCOUNT_BALANCE_WALLET
    subtitle = "Govt & bank savings schemes"
    keywords = ("rd recurring deposit ppf public provident fund epf provident fund pf sukanya samriddhi ssy "
                "girl child post office savings scheme")

    def build(self):
        self.kind = "rd"
        self.seg = segmented([("rd", "RD"), ("ppf", "PPF"), ("epf", "EPF"), ("ssy", "Sukanya")], self.kind, self.on_kind)
        c = self.compute
        # RD
        self.rd_amt = SliderField("Monthly deposit", "5000", 100, 100000, 100, c, prefix="₹ ")
        self.rd_rate = SliderField("Interest rate (% p.a.)", "6.7", 3, 10, 0.05, c, suffix="%", decimals=2)
        self.rd_months = SliderField("Tenure (months)", "60", 6, 120, 3, c)
        self.rd_box = ft.Column([resp(self.rd_amt.control, self.rd_rate.control, self.rd_months.control),
                                 note("Post Office 5-year RD: 6.7% (Oct–Dec 2026), compounded quarterly. "
                                      "Bank RD rates vary; enter your bank's rate.")])
        # PPF
        self.ppf_amt = SliderField("Yearly deposit", "150000", 500, 150000, 500, c, prefix="₹ ")
        self.ppf_rate = SliderField("Interest rate (% p.a.)", "7.1", 5, 10, 0.05, c, suffix="%", decimals=2)
        self.ppf_years = dropdown("Duration", [("15", "15 years"), ("20", "20 years (1 extension)"),
                                               ("25", "25 years (2 extensions)"), ("30", "30 years"),
                                               ("35", "35 years")], "15", c, col={"xs": 12, "sm": 6})
        self.ppf_box = ft.Column([resp(self.ppf_amt.control, self.ppf_rate.control, self.ppf_years),
                                  note("PPF: 7.1% (Oct–Dec 2026), compounded yearly. Deposit ₹500 to ₹1.5 lakh a "
                                       "year; deposit before 5 April to earn interest for the full year. "
                                       "Matures in 15 years, extendable in 5-year blocks.")])
        # EPF
        self.epf_basic = SliderField("Monthly basic + DA", "30000", 5000, 300000, 1000, c, prefix="₹ ")
        self.epf_rate = SliderField("EPF interest (% p.a.)", "8.25", 5, 10, 0.05, c, suffix="%", decimals=2)
        self.epf_age = num_field("Your age now", "30", c, col={"xs": 6, "sm": 3})
        self.epf_ret = num_field("Retirement age", "58", c, col={"xs": 6, "sm": 3})
        self.epf_bal = num_field("Current EPF balance", "0", c, prefix="₹ ", col={"xs": 12, "sm": 6})
        self.epf_raise = num_field("Yearly salary increase", "5", c, suffix="%", col={"xs": 12, "sm": 6})
        self.epf_box = ft.Column([resp(self.epf_basic.control, self.epf_rate.control, self.epf_age, self.epf_ret,
                                       self.epf_bal, self.epf_raise),
                                  note("You pay 12% of basic + DA. Your employer also pays 12%, but 8.33% of wages "
                                       "up to ₹15,000 (max ₹1,250 a month) goes to the pension scheme (EPS), so the "
                                       "rest reaches EPF. EPF rate: 8.25% (FY 2024-25).")])
        # SSY
        self.ssy_amt = SliderField("Yearly deposit", "150000", 250, 150000, 250, c, prefix="₹ ")
        self.ssy_rate = SliderField("Interest rate (% p.a.)", "8.2", 5, 10, 0.05, c, suffix="%", decimals=2)
        self.ssy_age = SliderField("Girl's age when the account is opened", "1", 0, 10, 1, c)
        self.ssy_box = ft.Column([resp(self.ssy_amt.control, self.ssy_rate.control, self.ssy_age.control),
                                  note("Sukanya Samriddhi: 8.2% (Oct–Dec 2026), compounded yearly. For a girl under "
                                       "10. Deposit ₹250 to ₹1.5 lakh a year for 15 years; the account matures "
                                       "21 years after opening.")])
        self.main = Stat("Maturity amount", big=True, col=12)
        self.s1 = Stat("Total deposited")
        self.s2 = Stat("Interest earned")
        self.donut = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.chart = ft.Column()
        self.show()
        return [
            card(label("Scheme"), self.seg),
            card(self.rd_box, self.ppf_box, self.epf_box, self.ssy_box, title="Inputs", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control), self.donut,
                 title="Result", icon=ft.Icons.INSIGHTS),
            card(self.chart, title="Growth over time", icon=ft.Icons.TRENDING_UP),
            card(note("Government scheme rates are revised every quarter; change the rate above if it has moved. "
                      "Results assume today's rate for the whole period.")),
        ]

    def on_kind(self, e):
        self.kind = seg_value(e)
        self.show()

    def show(self):
        for k, box in (("rd", self.rd_box), ("ppf", self.ppf_box), ("epf", self.epf_box), ("ssy", self.ssy_box)):
            box.visible = self.kind == k
        self.compute()

    def compute(self, e=None):
        ind = self.ind
        k = self.kind
        self._share = None
        try:
            bars = []
            extra = ""
            if k == "rd":
                m, r = parse_num(self.rd_amt.value), parse_num(self.rd_rate.value)
                n = int(parse_num(self.rd_months.value, 0) or 0)
                if None in (m, r) or n <= 0:
                    raise ValueError("Enter deposit, rate and months")
                mat, dep = calc.rd_maturity(m, r, n), m * n
                for yy in range(1, math.ceil(n / 12) + 1):
                    mm = min(yy * 12, n)
                    v = calc.rd_maturity(m, r, mm)
                    bars.append((f"Y{yy}", m * mm, v - m * mm))
                label_txt = f"RD: ₹{fmt(m, 0, ind)}/month for {n} months @ {r:g}%"
            elif k == "ppf":
                a, r = parse_num(self.ppf_amt.value), parse_num(self.ppf_rate.value)
                y = int(self.ppf_years.value or 15)
                if None in (a, r):
                    raise ValueError("Enter deposit and rate")
                mat, dep = calc.annual_deposit_fv(a, r, y)
                for yy in range(1, y + 1):
                    v, d = calc.annual_deposit_fv(a, r, yy)
                    bars.append((f"Y{yy}", d, v - d))
                label_txt = f"PPF: ₹{fmt(a, 0, ind)}/year for {y} years @ {r:g}%"
            elif k == "epf":
                b, r = parse_num(self.epf_basic.value), parse_num(self.epf_rate.value)
                age, ret = parse_num(self.epf_age.value), parse_num(self.epf_ret.value)
                bal0 = parse_num(self.epf_bal.value, 0) or 0
                rz = parse_num(self.epf_raise.value, 0) or 0
                if None in (b, r, age, ret) or ret <= age:
                    raise ValueError("Enter salary, rate and ages (retirement after today)")
                yrs = int(ret - age)
                mat, emp, er = calc.epf_projection(b, yrs, r, rz, bal0)
                dep = emp + er + bal0
                stp = max(1, yrs // 30)
                for yy in range(stp, yrs + 1, stp):
                    v, e1, e2 = calc.epf_projection(b, yy, r, rz, bal0)
                    bars.append((f"{int(age) + yy}", e1 + e2 + bal0, v - e1 - e2 - bal0))
                extra = f"you ₹{fmt(emp, 0, ind)} + employer ₹{fmt(er, 0, ind)}"
                label_txt = f"EPF: basic ₹{fmt(b, 0, ind)}/month, {yrs} years to retirement @ {r:g}%"
            else:
                a, r = parse_num(self.ssy_amt.value), parse_num(self.ssy_rate.value)
                g = int(parse_num(self.ssy_age.value, 0) or 0)
                if None in (a, r):
                    raise ValueError("Enter deposit and rate")
                mat, dep = calc.annual_deposit_fv(a, r, 21, 15)
                for yy in range(1, 22):
                    v, d = calc.annual_deposit_fv(a, r, yy, 15)
                    bars.append((f"Y{yy}", d, v - d))
                extra = f"in {date.today().year + 21} · she will be {g + 21}"
                label_txt = f"Sukanya Samriddhi: ₹{fmt(a, 0, ind)}/year for 15 years @ {r:g}%"
            self.main.set(f"₹ {fmt(mat, 0, ind)}", calc.words_short(mat, ind) + (f" · {extra}" if extra and k == "ssy" else ""))
            self.s1.set(f"₹ {fmt(dep, 0, ind)}", extra if k == "epf" else None,
                        "Total contributed" if k == "epf" else "Total deposited")
            self.s2.set(f"₹ {fmt(mat - dep, 0, ind)}", f"{(mat / dep - 1) * 100:.1f}% of what you put in" if dep else None)
            self.donut.controls = [donut(dep, max(mat - dep, 0), "Deposited", "Interest", "Maturity",
                                         "₹" + (calc.words_short(mat, ind) or fmt(mat, 0, ind)))]
            self.chart.controls = [bar_chart(bars, "Deposited", "Interest", fmt_value=lambda v: "₹" + fmt(v, 0, ind))]
            self._share = f"{label_txt}\nDeposited: ₹{fmt(dep, 0, ind)}\nMaturity: ₹{fmt(mat, 0, ind)}"
        except (ValueError, OverflowError, ZeroDivisionError) as ex:
            self.main.set("—", str(ex) if isinstance(ex, ValueError) else "Check inputs")
            self.s1.set("—"); self.s2.set("—")
            self.donut.controls, self.chart.controls = [], []
        self.upd()

    def share_text(self):
        return self._share

# =====================================================================
#  RETIREMENT
# =====================================================================


class RetirementTool(Tool):
    key, title, icon = "retire", "Retirement Planner", ft.Icons.BEACH_ACCESS
    subtitle = "Corpus needed · monthly SIP"
    keywords = "retirement pension corpus fire plan old age monthly expenses sip needed"

    def build(self):
        c = self.compute
        self.age = num_field("Your age now", "35", c, col={"xs": 4})
        self.ret = num_field("Retire at", "60", c, col={"xs": 4})
        self.life = num_field("Plan till age", "85", c, col={"xs": 4})
        self.exp = SliderField("Monthly expenses today", "50000", 5000, 500000, 1000, c, prefix="₹ ")
        self.infl = SliderField("Inflation (% p.a.)", "6", 2, 12, 0.5, c, suffix="%", decimals=1)
        self.pre = SliderField("Return before retirement", "11", 4, 16, 0.5, c, suffix="%", decimals=1)
        self.post = SliderField("Return after retirement", "7", 3, 12, 0.5, c, suffix="%", decimals=1)
        self.sav = num_field("Retirement savings you already have", "1000000", c, prefix="₹ ", col={"xs": 12, "sm": 6})
        self.step = num_field("Yearly SIP step-up", "0", c, suffix="%", col={"xs": 12, "sm": 6})
        self.main = Stat("Corpus needed at retirement", big=True, col=12)
        self.s1 = Stat("Monthly expenses at retirement")
        self.s2 = Stat("Your savings will grow to")
        self.s3 = Stat("Shortfall")
        self.s4 = Stat("Monthly SIP needed")
        self.donut = ft.Column(horizontal_alignment=ft.CrossAxisAlignment.CENTER)
        self.compute()
        return [
            card(resp(self.age, self.ret, self.life), title="Ages", icon=ft.Icons.PERSON),
            card(resp(self.exp.control, self.infl.control, self.pre.control, self.post.control, self.sav, self.step),
                 title="Money", icon=ft.Icons.TUNE),
            card(resp(self.main.control, self.s1.control, self.s2.control, self.s3.control, self.s4.control),
                 self.donut, title="Your plan", icon=ft.Icons.INSIGHTS),
            card(note("The corpus covers your expenses (rising with inflation) from retirement until the 'plan till' "
                      "age, while the remaining money keeps earning the after-retirement return. EPF, PPF and NPS "
                      "balances count as savings. This is an estimate, not financial advice.")),
        ]

    def compute(self, e=None):
        ind = self.ind
        v = [parse_num(x.value) for x in (self.age, self.ret, self.life, self.exp, self.infl, self.pre, self.post)]
        sav = parse_num(self.sav.value, 0) or 0
        st = parse_num(self.step.value, 0) or 0
        self._share = None
        try:
            if None in v:
                raise ValueError("Fill in all the fields")
            r = calc.retirement_plan(*v, savings=sav, step_up=st)
            self.main.set(f"₹ {fmt(r['corpus'], 0, ind)}", calc.words_short(r["corpus"], ind) +
                          f" · lasts {r['retire_years']:g} years")
            self.s1.set(f"₹ {fmt(r['expense_at_retirement'], 0, ind)}", f"in {r['years']:g} years at {v[4]:g}% inflation")
            self.s2.set(f"₹ {fmt(r['savings_fv'], 0, ind)}", calc.words_short(r["savings_fv"], ind) or None)
            self.s3.set(f"₹ {fmt(r['gap'], 0, ind)}", calc.words_short(r["gap"], ind) or ("On track!" if r["gap"] <= 0 else None))
            self.s4.set(f"₹ {fmt(r['sip'], 0, ind)} / month",
                        f"for {r['years']:g} years at {v[5]:g}%" + (f", +{st:g}%/yr" if st else ""))
            self.donut.controls = [donut(min(r["savings_fv"], r["corpus"]), r["gap"], "From current savings",
                                         "Still to save", "Corpus", "₹" + (calc.words_short(r["corpus"], ind) or ""))]
            self._share = (f"Retirement plan\nAge {v[0]:g} → retire at {v[1]:g}, plan till {v[2]:g}\n"
                           f"Expenses today: ₹{fmt(v[3], 0, ind)}/month\nCorpus needed: ₹{fmt(r['corpus'], 0, ind)}\n"
                           f"Monthly SIP needed: ₹{fmt(r['sip'], 0, ind)}")
        except (ValueError, OverflowError, ZeroDivisionError) as ex:
            self.main.set("—", str(ex) if isinstance(ex, ValueError) else "Check inputs")
            for s in (self.s1, self.s2, self.s3, self.s4):
                s.set("—")
            self.donut.controls = []
        self.upd()

    def share_text(self):
        return self._share
