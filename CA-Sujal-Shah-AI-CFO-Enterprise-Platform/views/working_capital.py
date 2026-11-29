"""Receivable, payable and inventory ageing."""
from __future__ import annotations

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from cfo_system.aging import BUCKETS, INV_BUCKETS
from ui import theme
from ui.common import M, money, show_chart, show_table, short, want_charts, want_numbers

PAL = ["#1E8E5A", "#6FA8DC", "#D98A00", "#E07A5F", "#C0392B", "#7B241C"]


def _block(ag, title, key, party_label, world):
    k = ag["kpi"]
    c = st.columns(4)
    with c[0]: theme.kpi(f"Total {title.lower()}", short(k["total"]), f"{k['parties']} {party_label}s | {k['items']} items")
    with c[1]: theme.kpi("Overdue", short(k["overdue"]), f"{k['overdue_pct']:.1f}% of total", "bad" if k["overdue_pct"] > 30 else "warn")
    with c[2]: theme.kpi("Over 90 days", short(k["over90"]), f"{k['over90_pct']:.1f}% of total", "bad" if k["over90_pct"] > 10 else "good")
    with c[3]: theme.kpi("Top 5 concentration", f"{k['top5_pct']:.0f}%", f"Largest: {k['top1_name'][:22]}")
    a, b = st.columns([1, 1.4])
    s = ag["summary"]
    with a:
        if want_charts():
            fig = go.Figure(go.Bar(x=s.index, y=s["Amount"], marker_color=PAL[:len(s)], text=[f"{x:.0f}%" for x in s["% of total"]], textposition="outside"))
            show_chart(theme.style_fig(fig, 320, f"{title} by days past due"), f"{key}_b")
        if want_numbers():
            show_table(s, raw_cols=("% of total",))
    with b:
        party = ag["by_party"].head(12)
        if want_charts():
            fig = go.Figure()
            for i, bk in enumerate(BUCKETS):
                fig.add_bar(y=party.index, x=party[bk], name=bk, orientation="h", marker_color=PAL[i])
            fig.update_layout(barmode="stack"); fig.update_yaxes(autorange="reversed")
            show_chart(theme.style_fig(fig, 380, f"Top {party_label}s by exposure"), f"{key}_p")
    if want_numbers():
        with st.expander(f"All {party_label}s - detail"):
            show_table(ag["by_party"], pct_cols=(), raw_cols=("% overdue", "Max days past due", "% of total", "Cumulative %"), height=420)
        with st.expander("Oldest items"):
            show_table(ag["items"].head(20)[[c for c in ["Party", "Document No", "Due Date", "Amount", "Days past due", "Bucket"] if c in ag["items"].columns]].set_index("Party"), raw_cols=("Days past due",), height="auto")


def render(world, review):
    theme.hero("Working Capital & Ageing", f"{world.fm.company}  |  Receivables, payables and inventory as at {world.period:%d %B %Y}", ["Reconciled to trial balance"])
    t1, t2, t3, t4 = st.tabs(["Receivables", "Payables", "Inventory", "Provisions"])
    with t1:
        if world.ar_aging:
            _block(world.ar_aging, "Receivables", "ar", "customer", world)
            tab = review.reports["Liquidity Agent"].tables.get("Credit-limit utilisation")
            if tab is not None:
                theme.section("Credit-limit utilisation")
                show_table(tab, raw_cols=("Max days past due", "Utilisation %"), colour_cols=(), height="auto")
        else:
            st.info("Upload the AR sub-ledger to see receivable ageing.")
        if world.bum is not None:
            theme.section("Receivables and stock by business unit")
            show_table(world.bum.working_capital_by_bu(world.period), raw_cols=("DSO (days)",))
    with t2:
        if world.ap_aging:
            _block(world.ap_aging, "Payables", "ap", "vendor", world)
        else:
            st.info("Upload the AP sub-ledger to see payable ageing.")
    with t3:
        iv = world.inv_aging
        if iv:
            k = iv["kpi"]
            c = st.columns(4)
            with c[0]: theme.kpi("Inventory (gross)", short(k["total"]), f"{k['items']} items")
            with c[1]: theme.kpi("Over 180 days", short(k["over180"]), f"{k['over180_pct']:.1f}% of stock", "bad" if k["over180_pct"] > 25 else "good")
            with c[2]: theme.kpi("Over 365 days", short(k["over365"]), "Review for disposal", "warn")
            with c[3]: theme.kpi("Slow-moving items", str(k["slow_items"]), "No movement > 180 days")
            a, b = st.columns([1, 1.2])
            with a:
                s = iv["summary"]
                fig = go.Figure(go.Bar(x=s.index, y=s["Amount"], marker_color=PAL[:4], text=[f"{x:.0f}%" for x in s["% of total"]], textposition="outside"))
                show_chart(theme.style_fig(fig, 320, "Stock by days since last movement"), "inv_b")
            with b:
                show_table(iv["by_category"], raw_cols=("% over 180 days",))
            with st.expander("Slow-moving items (>180 days)"):
                show_table(iv["slow"][["Item Code", "Description", "Category", "Value", "Days since movement"]].head(30).set_index("Item Code"), raw_cols=("Days since movement",), height=380)
        else:
            st.info("Upload the inventory listing to see stock ageing.")
    with t4:
        r = review.reports["Risk & Compliance Agent"]
        a, b = st.columns(2)
        with a:
            if "ECL adequacy test" in r.tables:
                st.markdown("**Expected credit loss - policy matrix test**")
                show_table(r.tables["ECL adequacy test"].set_index("Bucket"), raw_cols=("Policy rate %",))
                st.metric("Required vs booked", f"{money(r.metrics['ecl_required']/1000)}k vs {money(r.metrics['ecl_booked']/1000)}k")
        with b:
            if "Inventory provision test" in r.tables:
                st.markdown("**Slow-moving stock - policy matrix test**")
                show_table(r.tables["Inventory provision test"].set_index("Bucket"), raw_cols=("Policy rate %",))
                st.metric("Required vs booked", f"{money(r.metrics['inv_prov_required']/1000)}k vs {money(r.metrics['inv_prov_booked']/1000)}k")
