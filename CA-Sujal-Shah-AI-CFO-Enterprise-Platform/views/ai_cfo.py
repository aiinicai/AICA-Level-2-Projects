"""AI CFO console: ask questions, investigate risks, inspect the five agents, risk register and the message trace."""
from __future__ import annotations

import html

import numpy as np
import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from ui import theme
from ui.common import ai_cfg, run_review, show_chart, show_table, short

SUGGESTED = ["Which business unit is the least profitable and why?", "Are we at risk of breaching covenants?", "Which customers will pay late next quarter?",
             "Who can approve a payment of OMR 60,000?", "What happens to our cash in a stress scenario?", "Which invoices should we not pay?",
             "Do we have enough provisions for doubtful debts and slow stock?", "Give me a board-ready summary of the key risks."]

ICON = {"Performance Agent": "P", "Liquidity Agent": "L", "Forecast & Scenario Agent": "F", "Risk & Compliance Agent": "R", "Document Intelligence Agent": "D"}


def _agent_cards(res):
    order = ["Performance Agent", "Liquidity Agent", "Forecast & Scenario Agent", "Risk & Compliance Agent", "Document Intelligence Agent"]
    cols = st.columns(5)
    for col, n in zip(cols, order):
        r = res.reports.get(n)
        with col:
            if r is None:
                st.markdown(f'<div class="agent" style="opacity:.45"><div class="n">{n}</div><div class="r">Not needed for this question</div></div>', unsafe_allow_html=True)
                continue
            c = r.counts()
            st.markdown(f'<div class="agent"><div class="n">{html.escape(n)}</div><div class="r">{html.escape(r.role)}</div>'
                        f'<div class="c">{theme.badge(str(c["High"])+" High","High")} {theme.badge(str(c["Medium"])+" Med","Medium")} {theme.badge(str(c["Low"])+" Low","Low")}</div>'
                        f'<div class="c" style="color:#6B7A90">{len(r.tools_used)} tools | {r.seconds:.1f}s | narrative: {r.narrative_source}</div></div>', unsafe_allow_html=True)


def _answer(res):
    src = "AI-written" if res.synthesis_source == "online" else "rule-based analyst (offline)"
    st.markdown(f'<div class="sup"><b>SUPERVISOR</b> coordinated {len(res.reports)} agent(s) in {res.seconds:.1f}s &nbsp;|&nbsp; briefing: {src}</div>', unsafe_allow_html=True)
    st.markdown(res.synthesis)
    if res.policy_hits:
        st.markdown("**Policy sources retrieved (RAG):** " + " ".join(f'<span class="cite">{html.escape(h.chunk.citation)}</span>' for h in res.policy_hits), unsafe_allow_html=True)
    with st.expander("Which agents worked on this and what did they find?"):
        _agent_cards(res)
        for n, r in res.reports.items():
            st.markdown(f"**{n}** - {r.narrative}")


def render(world, review):
    theme.hero("AI CFO", f"{world.fm.company}  |  Five independent agents coordinated by a Supervisor", [f"Mode: {ai_cfg().mode}", "RAG-grounded", "Auditable trace"])
    ss = st.session_state
    t1, t2, t3, t4, t5 = st.tabs(["Ask the AI CFO", "Agent team", "Risk register", "Investigation trace", "Management briefing"])
    with t1:
        st.markdown("Ask in plain English. The Supervisor chooses which agents to involve, they run in parallel, and the answer cites the policy clauses that apply.")
        cols = st.columns(4)
        picked = None
        for i, q in enumerate(SUGGESTED):
            if cols[i % 4].button(q, key=f"sq{i}", width="stretch"):
                picked = q
        typed = st.chat_input("Ask the AI CFO anything about the numbers, risks, policies or documents ...")
        question = typed or picked
        ss.setdefault("chat", [])
        if question:
            with st.spinner("Supervisor is briefing the agents ..."):
                res = run_review(world, question)
            ss["chat"].append({"q": question, "res": res})
            ss["chat"] = ss["chat"][-6:]
        if not ss["chat"]:
            st.info("Try one of the suggested questions above, or type your own.")
        for i, item in enumerate(reversed(ss["chat"])):
            with st.chat_message("user"):
                st.write(item["q"])
            with st.chat_message("assistant"):
                _answer(item["res"])
                if i == 0 and question:
                    pass
        c1, c2 = st.columns([1, 3])
        if c1.button("Investigate all financial risks", type="primary", key="inv_all"):
            with st.spinner("All five agents are investigating ..."):
                res = run_review(world, "Investigate all key financial risks and give a board-ready summary")
            ss["chat"].append({"q": "Investigate all key financial risks and give a board-ready summary", "res": res})
            ss["deep"] = res
            st.rerun()
        c2.caption("Uses the AI provider selected in Data & Settings; falls back automatically to the offline rule-based analyst if the online service is unreachable.")
    res = ss.get("deep") or review
    with t2:
        st.markdown('<div class="sup"><b>SUPERVISOR AGENT</b> &mdash; routes questions, runs specialists in parallel, passes peer reports to the Risk & Compliance Agent, '
                    'cross-checks their findings and writes the final briefing.</div>', unsafe_allow_html=True)
        _agent_cards(res)
        names = list(res.reports)
        sel = st.selectbox("Open an agent's report", names, key="agent_sel")
        r = res.reports[sel]
        st.markdown(f"**Role:** {r.role}")
        st.markdown(f"**Assessment ({r.narrative_source}):** {r.narrative}")
        st.markdown(f"**Tools used:** {', '.join(r.tools_used) or '-'}")
        st.markdown("".join(theme.finding_card(f) for f in sorted(r.findings, key=lambda f: -f.score())), unsafe_allow_html=True)
        for tn, tb in r.tables.items():
            if isinstance(tb, pd.DataFrame) and len(tb):
                with st.expander(tn):
                    show_table(tb, scale=False, raw_cols=tuple(c for c in tb.columns if pd.api.types.is_numeric_dtype(tb[c])), height="auto")
    with t3:
        reg = res.register()
        if len(reg):
            a, b = st.columns([1, 1.5])
            with a:
                z = np.zeros((5, 5)); txt = [["" for _ in range(5)] for _ in range(5)]
                for r_ in reg.itertuples():
                    z[r_._4 - 1][r_._3 - 1] += 1
                fig = go.Figure(go.Heatmap(z=[[(i + 1) * (j + 1) for j in range(5)] for i in range(5)], colorscale=[[0, "#E0F3E9"], [0.4, "#FFF1D6"], [1, "#FBE4E1"]], showscale=False, hoverinfo="skip"))
                xs, ys, tx = [], [], []
                for i in range(5):
                    for j in range(5):
                        if z[i][j]:
                            xs.append(j); ys.append(i); tx.append(str(int(z[i][j])))
                fig.add_scatter(x=xs, y=ys, mode="text", text=tx, textfont=dict(size=20, color=theme.NAVY), hoverinfo="skip")
                fig.update_xaxes(title="Likelihood", tickvals=list(range(5)), ticktext=[1, 2, 3, 4, 5]); fig.update_yaxes(title="Impact", tickvals=list(range(5)), ticktext=[1, 2, 3, 4, 5])
                show_chart(theme.style_fig(fig, 340, "Risk heat map (number of risks)"), "rr_heat")
            with b:
                c = st.columns(3)
                with c[0]: theme.kpi("Red risks", str((reg["Rating"] == "Red").sum()), "report to Board", "bad")
                with c[1]: theme.kpi("Amber risks", str((reg["Rating"] == "Amber").sum()), "monthly CFO review", "warn")
                with c[2]: theme.kpi("Total exposure", short(reg["Exposure"].sum()), "sum of quantified risks")
            show_table(reg, status_col="Rating", scale=False, raw_cols=("Exposure",), height=460)
            st.download_button("Download risk register (CSV)", reg.to_csv().encode("utf-8"), "risk_register.csv", "text/csv")
        else:
            st.success("No risks above the reporting threshold.")
    with t4:
        st.markdown("**Execution plan**")
        show_table(pd.DataFrame(res.plan), scale=False, height="auto")
        if res.cross:
            st.markdown("**Cross-agent reasoning by the Supervisor**")
            for x in res.cross:
                st.markdown(f"- *{' + '.join(x['agents'])}*: {x['insight']}")
        st.markdown("**Message log** (every assignment, tool call, report and synthesis step)")
        show_table(res.bus.table(), scale=False, height=420)
    with t5:
        st.markdown("**Prioritised action plan from all agents**")
        show_table(res.priorities, scale=False, raw_cols=("Exposure",), status_col="Severity", height=420)
        st.markdown("**Supervisor briefing**")
        st.markdown(res.synthesis)
