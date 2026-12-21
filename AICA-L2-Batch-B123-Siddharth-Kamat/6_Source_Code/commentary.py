"""
commentary.py - plain-English commentary written from the numbers.

No AI service is called. Each sentence is built by rules from the engine's
figures, so the same figures always give the same words, offline.
The dashboard, the deck and the email all read from this file, so they tell the same story.
"""
from __future__ import annotations

import html

from engine import fy_label, last_month_text, month_names, period_text, remaining_text


class Fmt:
    def __init__(self, cfg):
        parts = str(cfg.get("display_unit", "")).split()
        self.prefix = parts[0] if len(parts) > 1 else ""
        self.suffix = " ".join(parts[1:]) if len(parts) > 1 else (parts[0] if parts else "")

    def m(self, x, signed=False):
        s = f"{abs(x):,.1f}"
        sign = ("-" if x < 0 else ("+" if signed and x > 0 else ""))
        core = f"{self.prefix} {s} {self.suffix}".strip() if self.prefix else f"{s} {self.suffix}".strip()
        return f"{sign}{core}" if not self.prefix else (f"{sign}{core}" if sign else core)

    def n(self, x):
        return f"{x:,.1f}"

    @staticmethod
    def d(x, dp=1):
        """'up 9.7%' or 'down 9.7%'"""
        if x is None:
            return "n/a"
        return f"{'up' if x >= 0 else 'down'} {abs(x)*100:.{dp}f}%"

    @staticmethod
    def p(x, signed=True, dp=1):
        if x is None:
            return "n/a"
        return f"{x*100:+.{dp}f}%" if signed else f"{x*100:.{dp}f}%"


def _vs_last_year_tail(oi):
    """', which is 9.8% more than the same months last year' (empty when last year has nothing to compare)."""
    py_rest = oi["py_full"] - oi["ytd_py"]
    need = oi["target"] - oi["ytd"]
    if py_rest <= 0 or need <= 0:
        return ""
    d = need / py_rest - 1
    return f", which is {abs(d) * 100:.1f}% {'more' if d >= 0 else 'less'} than the same months last year"


def period_label(cfg):
    return period_text(cfg)


def _join(names):
    names = [str(n) for n in names]
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def _plural(n, one, many=None):
    return f"{n} {one}" if n == 1 else f"{n} {many or one + 's'}"


def story(res) -> dict:
    """Plain-English commentary. Starts with what is going well, then what needs a look."""
    cfg, h = res["config"], res["headline"]
    f = Fmt(cfg)
    oi, tns = h["oi"], h["tns"]
    seg, sc, reg = res["segments"], res["scorecard"], res["regions"]
    sales, ar, kc = res["sales"], res["at_risk"], res["key_client"]
    ch = res["channels"]
    period = period_label(cfg)
    out = {"period": period}
    band = float(cfg.get("attention_band", 0.05))
    done = h.get("months_left", 1) == 0          # the whole year is posted, so there is nothing left to forecast
    tgt_word = "finished" if done else "is set to land"

    # ---- headline ------------------------------------------------------------------
    gap = oi["landing_vs_target"]
    way = "up" if (oi["growth"] or 0) >= 0 else "down"
    if oi["target"] and done:
        pct = abs(oi["landing_pct_target"] - 1) * 100
        end = (f"That is {f.m(abs(gap))} ({pct:.1f}%) {'short of' if gap < 0 else 'ahead of'} the {f.m(oi['target'])} target.")
    elif oi["target"]:
        pct = abs(oi["landing_pct_target"] - 1) * 100
        rest = remaining_text(cfg) or "the rest of the year"
        end = (f"If {rest} follows last year's pattern, we finish near {f.m(oi['landing'])}, "
               f"which is {f.m(abs(gap))} ({pct:.1f}%) {'short of' if gap < 0 else 'ahead of'} the {f.m(oi['target'])} target. "
               f"Hitting the target needs {f.m(oi['needed_per_month'])} a month for the last {h['months_left']} "
               f"{'month' if h['months_left'] == 1 else 'months'}{_vs_last_year_tail(oi)}.")
    else:
        end = "No order-intake target is set."
    vs = "on last year" if done else "on the same months last year"
    out["headline"] = f"Orders for {'the full year ' + fy_label(cfg) if done else period} are {f.m(oi['ytd'])}, {way} {abs(oi['growth'] or 0)*100:.1f}% {vs}. {end}"

    bullets = []

    def add(tone, title, text):
        bullets.append({"tone": tone, "title": title, "text": text})

    # ---- scorecard: how many are on track -----------------------------------------------
    if len(sc):
        rated = sc[sc["status"] != "No target"]
        on = rated[rated["status"] == "On track"]
        near = rated[rated["status"] == "Needs attention"]
        off = rated[rated["status"] == "Off track"]
        txt = (f"Of {len(rated)} product categories, {len(on)} are on track, {len(near)} need attention "
               f"(within {band*100:.0f}% of target) and {len(off)} are off track.")
        if len(on):
            txt += f" On track: {_join(on['Category'])}."
        if len(off):
            txt += f" Off track: {_join(off['Category'])}."
        add("good" if len(off) == 0 else "info", "Scorecard", txt)

    # ---- billing ----------------------------------------------------------------------
    gap_t = tns["landing_vs_target"]
    add("good" if gap_t >= 0 else "warn", "Billing",
        (f"Invoiced sales for the year are {f.m(tns['ytd'])}, {f.d(tns['growth'])} on last year, "
         if done else f"Invoiced sales are {f.m(tns['ytd'])}, {f.d(tns['growth'])} on last year, and should land near {f.m(tns['landing'])}, ") +
        f"{f.m(abs(gap_t))} {'below' if gap_t < 0 else 'above'} target.")

    # ---- segments ---------------------------------------------------------------------
    if len(seg):
        ok = seg[seg["status"] == "On track"]
        nr = seg[seg["status"] == "Needs attention"]
        bad = seg[seg["status"] == "Off track"]
        parts = []
        if len(ok):
            parts.append(f"{_join(ok['Segment'])} {'is' if len(ok) == 1 else 'are'} ahead of target")
        if len(nr):
            parts.append(f"{_join(nr['Segment'])} {'is' if len(nr) == 1 else 'are'} within {band*100:.0f}% of it")
        if len(bad):
            worst = bad.sort_values("oi_gap")
            parts.append(f"{_join(worst['Segment'])} {'is' if len(bad) == 1 else 'are'} clearly short, "
                         f"by {f.m(abs(worst['oi_gap'].sum()))} on orders")
        text = "; ".join(parts)
        add("good" if not len(bad) else "info", "Segments", text[0].upper() + text[1:] + ".")

    # ---- category hot spots -----------------------------------------------------------------
    if len(sc):
        s2 = sc.sort_values("oi_gap")
        best, worst = s2.iloc[-1], s2.iloc[0]
        if best["oi_gap"] > 0:
            add("good", "Strongest category",
                f"{best['Category']} ({best['Segment']}) is the standout: orders are {f.d(best['oi_growth'])} on last year "
                f"and it {'finished' if done else 'should land'} {f.m(best['oi_gap'])} above target.")
        if worst["oi_gap"] < 0:
            add("bad", "Weakest category",
                f"{worst['Category']} ({worst['Segment']}) needs the most help. Orders are {f.d(worst['oi_growth'])} on last year "
                f"and it {tgt_word} {f.m(abs(worst['oi_gap']))} below target.")

    # ---- regions ------------------------------------------------------------------------------
    if len(reg):
        growing = reg[reg["oi_change"] > 0].sort_values("oi_growth", ascending=False)
        wr = reg.sort_values("oi_change").iloc[0]
        txt = ""
        if len(growing):
            lo, hi = growing["oi_growth"].min() * 100, growing["oi_growth"].max() * 100
            rng = f"{hi:.0f}%" if round(lo) == round(hi) else f"{lo:.0f}% to {hi:.0f}%"
            txt = f"{_join(growing['Region'])} {'is' if len(growing) == 1 else 'are'} up {rng} on last year. "
        if wr["oi_change"] < 0:
            mv = res["movers"]
            cells = mv[(mv["Region"] == wr["Region"])].head(2)
            where = _join(cells["Category"]) if len(cells) else ""
            txt += (f"{wr['Region']} is the exception: down {f.m(abs(wr['oi_change']))} ({abs(wr['oi_growth'])*100:.0f}%)"
                    + (f", mostly in {where}." if where else "."))
            add("warn", "Regions", txt.strip())
        else:
            add("good", "Regions", (txt or "Every region is at or above last year.").strip())

    # ---- channels -------------------------------------------------------------------------------
    if len(ch) >= 2:
        up = ch.sort_values("oi_growth", ascending=False).iloc[0]
        dn = ch.sort_values("oi_growth").iloc[0]
        if dn["oi_growth"] is not None and dn["oi_growth"] < 0:
            add("warn", "Channels",
                f"{up['Channel']} is up {f.p(up['oi_growth'], signed=False)}. The {dn['Channel']} channel is down "
                f"{f.p(abs(dn['oi_growth']), signed=False)}, which is {f.m(abs(dn['oi_change']))} less than last year.")
        else:
            add("good", "Channels", f"Every channel is at or above last year, and {up['Channel']} leads at {f.p(up['oi_growth'])}.")

    # ---- key client ---------------------------------------------------------------------------------
    if kc.get("found") and (kc["oi_share"] >= 0.15 or (kc["oi_growth"] or 0) > 0.5):
        rest = kc["oi_rest_growth"]
        add("warn", "Key client",
            f"{kc['name']} now makes up {kc['oi_share']*100:.1f}% of orders, up from {kc['oi_share_py']*100:.1f}% last year, "
            f"and its own orders are {f.d(kc['oi_growth'], 0)}. Without it, the rest of the business is {f.d(rest)} on last year.")

    # ---- at risk -----------------------------------------------------------------------------------------
    if len(ar):
        lost = -ar["orders_lost"].sum()
        names = ", ".join(f"{r['Group']} ({r['status'].lower()})" for _, r in ar.head(3).iterrows())
        add("bad", "At-risk customers",
            f"{_plural(len(ar), 'customer group has', 'customer groups have')} gone quiet. Orders from "
            f"{'it are' if len(ar) == 1 else 'them are'} {f.m(lost)} lower than last year: {names}.")

    # ---- sales team ---------------------------------------------------------------------------------------
    if len(sales):
        rated = sales[sales["pace"] != "No target"]
        if len(rated):
            ahead = rated[rated["pace"] == "Ahead of pace"]
            near = rated[rated["pace"] == "Near pace"]
            behind = rated[rated["pace"] == "Behind pace"].sort_values("achieved_pct")
            if done:
                txt = (f"Over the full year, {len(ahead)} of {len(rated)} sales people reached their target, "
                       f"{len(near)} came close and {len(behind)} finished behind.")
                if len(behind):
                    low = behind.iloc[0]
                    txt += f" {low['Sales Person']} finished furthest back at {low['achieved_pct']*100:.0f}% of target."
            else:
                txt = (f"The expected pace by now is {oi['elapsed']*100:.0f}% of the yearly target. "
                       f"{len(ahead)} of {len(rated)} sales people are ahead of it, {len(near)} close to it and {len(behind)} behind.")
                if len(behind):
                    low = behind.iloc[0]
                    txt += (f" {low['Sales Person']} is furthest back at {low['achieved_pct']*100:.0f}% "
                            f"and needs {f.m(low['needed_per_month'])} a month from here.")
            add("good" if not len(behind) else "info", "Sales team", txt)

    # ---- what it takes ---------------------------------------------------------------------------------------
    if done and h.get("open_order_book"):
        months = h["open_order_book"] / tns["avg_month"] if tns["avg_month"] else 0
        add("info", "Going into next year",
            f"The open order book is {f.m(h['open_order_book'])}, about {months:.1f} months of invoicing at this year's average of "
            f"{f.m(tns['avg_month'])} a month, so the new year starts with work already booked.")
    elif tns["target"] and h["months_left"] > 0:
        add("info", "What it takes",
            f"To hit the billing target we need to invoice {f.m(tns['still_to_go'])} more, which is {f.m(tns['needed_per_month'])} a month "
            f"for {remaining_text(cfg)}{_vs_last_year_tail(tns)}. The open order book of {f.m(h['open_order_book'])} covers "
            f"{((h['order_book_cover'] or 0)*100):.0f}% of it, so {f.m(h['must_book_and_bill'])} still has to be won and invoiced.")
    out["bullets"] = bullets

    # ---- suggested focus -------------------------------------------------------------------------------------------
    actions = []
    if len(sc):
        off = sc[sc["status"] == "Off track"].sort_values("oi_gap")
        for _, r in off.head(2).iterrows():
            actions.append(f"Agree a recovery plan for {r['Category']} ({r['Segment']}), which is {f.m(abs(r['oi_gap']))} short.")
        near = sc[sc["status"] == "Needs attention"].sort_values("oi_gap")
        if len(near):
            actions.append(f"Keep a close eye on {_join(near['Category'])}: each is within {band*100:.0f}% of target and could go either way.")
    if len(ar):
        for _, r in ar.head(2).iterrows():
            actions.append(f"Senior call on {r['Group']} ({r['status'].lower()}, {f.m(abs(r['orders_lost']))} below last year). Owner: {r['owner']}.")
    if len(reg) and reg.sort_values("oi_change").iloc[0]["oi_change"] < 0:
        wr = reg.sort_values("oi_change").iloc[0]
        actions.append(f"Go through the {wr['Region']} plan with the regional owner.")
    if len(sales):
        for _, r in sales[sales["pace"] == "Behind pace"].sort_values("achieved_pct").head(1).iterrows():
            actions.append(f"Pipeline review with {r['Sales Person']} ({r['achieved_pct']*100:.0f}% of the yearly target)." if done else
                           f"Pipeline review with {r['Sales Person']} ({r['achieved_pct']*100:.0f}% of target against {oi['elapsed']*100:.0f}% expected).")
    if kc.get("found") and kc["oi_share"] >= 0.15:
        actions.append(f"Widen the customer base so {kc['name']} is not carrying {kc['oi_share']*100:.0f}% of orders.")
    out["actions"] = actions[:7]

    basis = "last year's monthly pattern" if cfg["forecast_method"] == "seasonality" else "a straight-line run rate"
    if done:
        out["caveat"] = (f"Figures come from the ERP extract for the full year {fy_label(cfg)}. "
                         "Targets are the yearly targets in the settings file.")
        return out
    out["caveat"] = (f"Figures come from the ERP extract posted up to {last_month_text(cfg)}. "
                     f"The full-year landing uses {basis}. It is an estimate, not a forecast.")
    return out


# ---------------------------------------------------------------------------- email
