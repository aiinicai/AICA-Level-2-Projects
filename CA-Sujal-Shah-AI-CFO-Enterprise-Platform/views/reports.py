"""Automated reports: board deck, management report, Excel workbook, with optional AI commentary."""
from __future__ import annotations

import streamlit as st

from cfo_system.ai_engine import SECTIONS, board_commentary, build_context
from cfo_system.board_deck import build_board_deck
from cfo_system.insights import collect_insights
from cfo_system.report_docx import build_management_report
from ui import theme
from ui.common import ai_cfg, show_table


def _excel(world, review) -> bytes:
    import io
    import pandas as pd
    b = io.BytesIO()
    with pd.ExcelWriter(b, engine="xlsxwriter") as xw:
        fm, p = world.fm, world.period
        fm.income_statement(p, "YTD").to_excel(xw, sheet_name="P&L YTD")
        fm.balance_sheet(p).to_excel(xw, sheet_name="Balance sheet", index=False)
        fm.cashflow(fm.period_range_ytd(p)).to_excel(xw, sheet_name="Cash flow")
        if world.bum is not None:
            world.bum.pl_table(p, "YTD", False).to_excel(xw, sheet_name="BU P&L")
            world.bum.kpi_table(p, "YTD", True).to_excel(xw, sheet_name="BU scorecard")
        review.register().to_excel(xw, sheet_name="Risk register")
        review.priorities.to_excel(xw, sheet_name="Actions")
        for n, r in review.reports.items():
            for tn, tb in r.tables.items():
                if isinstance(tb, pd.DataFrame) and len(tb) and len(tb) < 400:
                    tb.to_excel(xw, sheet_name=(n.split()[0] + "-" + tn)[:31])
    return b.getvalue()


def render(world, review):
    theme.hero("Board Pack & Management Report", f"{world.fm.company}  |  Generated from the live model and the agent review", ["PowerPoint", "Word", "Excel"])
    ss = st.session_state
    cfg = ai_cfg()
    st.markdown("Reports are assembled automatically: numbers from the finance engine, findings from the five agents, narrative from the AI (or the offline analyst), policy citations from the knowledge base.")
    use_ai = st.toggle("Draft the narrative sections with the AI provider (otherwise rule-based text)", value=cfg.mode != "offline", key="rep_ai", disabled=cfg.mode == "offline")
    if st.button("Generate board pack and report", type="primary", key="gen_rep"):
        with st.spinner("Writing commentary and assembling the documents ..."):
            com = None
            if use_ai and cfg.mode != "offline":
                from cfo_system.ai_engine import board_commentary, build_context
                try:
                    ins = collect_insights(world.fm, world.period, world.ar_aging, world.ap_aging, world.inv_aging)
                    ctx = build_context(world.fm, world.period, ins, world.ar_aging, world.ap_aging, world.inv_aging)
                    out = board_commentary(ctx, cfg)
                    com = out["sections"]
                    ss["rep_msg"] = f"Commentary source: {out['source']}" + (f" ({out['error']})" if out.get("error") else "")
                except Exception as e:
                    ss["rep_msg"] = f"AI commentary failed ({e}); used rule-based text."
            ss["rep_files"] = {"Board_Pack.pptx": build_board_deck(world, review, com), "Management_Report.docx": build_management_report(world, review, com), "Financial_Workbook.xlsx": _excel(world, review)}
    files = ss.get("rep_files")
    if files:
        if ss.get("rep_msg"):
            st.caption(ss["rep_msg"])
        c = st.columns(3)
        mime = {"pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation", "docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document", "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
        labels = {"Board_Pack.pptx": "Board presentation (14 slides)", "Management_Report.docx": "Management report (Word)", "Financial_Workbook.xlsx": "Financial workbook (Excel)"}
        for col, (n, data) in zip(c, files.items()):
            with col:
                st.markdown(f'<div class="card"><h4>{labels[n]}</h4><div style="color:#6B7A90;font-size:.82rem">{len(data)//1024} KB</div></div>', unsafe_allow_html=True)
                st.download_button(f"Download {n}", data, n, mime[n.split(".")[-1]], key=f"dl_{n}", width="stretch")
    else:
        st.info("Click **Generate** to build the board presentation, the Word management report and the Excel workbook.")
    theme.section("What goes into the board pack")
    st.markdown("Title | Executive summary | Financial highlights | Business-unit performance | Business units vs budget | Cash flow & covenants | Working capital | 13-week cash scenarios | Predictive late-payment risk | Risk register | Payment controls (OCR) | Recommended actions | Policy references & method")
