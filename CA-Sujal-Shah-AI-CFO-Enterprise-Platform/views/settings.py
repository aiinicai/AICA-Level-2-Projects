"""Data sources, AI provider, policies and assumptions."""
from __future__ import annotations

import streamlit as st

from cfo_system.ai_engine import AIConfig, PRESETS, test_connection
from cfo_system.config import FS_LINE_NAMES
from ui import theme
from ui.common import ai_cfg, show_table


def render(world, review):
    theme.hero("Data & Settings", "Load your own data, choose the AI engine and set assumptions", [])
    ss = st.session_state
    t1, t2, t3, t4 = st.tabs(["Data source", "AI engine", "Assumptions", "Account mapping"])
    with t1:
        ss["source"] = st.radio("Data source", ["Sample company", "Upload my files"], horizontal=True, index=0 if ss.get("source", "Sample company") == "Sample company" else 1, key="src_radio")
        if ss["source"] == "Sample company":
            st.success("Using the bundled dataset for Gulf Equipment Trading LLC (fictional): 4 business units, Dec-2024 to Oct-2026 trial balances, budget, sub-ledgers, payment history and 7 sample documents.")
        else:
            ss["company"] = st.text_input("Company name", ss.get("company", "My Company LLC"))
            st.file_uploader("Trial balance (Excel/CSV) - required. Columns: Period, Account Code, Account Name, Debit, Credit [, Business Unit]", type=["xlsx", "xls", "csv"], key="up_tb")
            st.file_uploader("Budget (Excel/CSV) - Period, Account Code, Budget Amount [, Business Unit]", type=["xlsx", "xls", "csv"], key="up_bud")
            st.file_uploader("Sub-ledgers (Excel): AR_Open_Items, AP_Open_Items, Inventory [, Customer_Master, Vendor_Master]", type=["xlsx", "xls"], key="up_sub")
            st.file_uploader("Payment history (Excel) - for the payment-delay model", type=["xlsx", "xls"], key="up_hist")
            st.file_uploader("Invoices / bank statements to OCR (optional)", type=["pdf", "png", "jpg", "jpeg"], accept_multiple_files=True, key="up_docs")
        st.file_uploader("Add your own financial policies to the knowledge base (PDF, Word, text, markdown)", type=["pdf", "docx", "md", "txt"], accept_multiple_files=True, key="up_policies")
        if world is not None:
            st.caption(f"Loaded: {len(world.fm.periods)} monthly trial balances, latest {world.period:%b %Y}; {len(world.kb.docs)} policy documents.")
    with t2:
        modes = ["Free online AI (no key)", "Own API key (Groq / OpenRouter / Gemini / OpenAI)", "Offline analyst (no internet)"]
        ss["ai_mode"] = st.radio("Language-model provider", modes, index=modes.index(ss.get("ai_mode", modes[0])), key="ai_mode_radio")
        if ss["ai_mode"].startswith("Own"):
            pr = st.selectbox("Provider preset", list(PRESETS), key="ai_preset")
            url, model = PRESETS[pr]
            ss["ai_url"] = st.text_input("Endpoint", url, key="ai_url_in"); ss["ai_model"] = st.text_input("Model", model, key="ai_model_in")
            ss["ai_key"] = st.text_input("API key", type="password", key="ai_key_in")
        ss["agent_llm"] = st.toggle("Let each agent write its own AI assessment (5 extra calls per review)", value=ss.get("agent_llm", True))
        if st.button("Test AI connection", key="ai_test"):
            ok, msg = test_connection(ai_cfg())
            (st.success if ok else st.warning)(msg if ok else f"{msg}  - the app will automatically use the offline analyst.")
        st.info("All numbers are computed by Python. Only aggregated figures and policy excerpts (no ledger lines) are sent to a language model, and every AI call falls back to the offline analyst if the service is unreachable.")
    with t3:
        ss["min_cash"] = st.number_input("Minimum cash balance (OMR)", 0, 5_000_000, int(ss.get("min_cash", 300_000)), 50_000)
        fl = st.number_input("Credit facility limit for short-term borrowings (OMR, 0 = drawn + 600k assumed)", 0, 20_000_000, int(ss.get("facility_limit") or 0), 100_000)
        ss["facility_limit"] = fl or None
        u = st.selectbox("Display unit", ["OMR", "OMR '000", "OMR million"], index=1, key="unit_sel")
        ss["U"] = {"OMR": 1.0, "OMR '000": 1000.0, "OMR million": 1e6}[u]
        ss["DEC"] = st.selectbox("Decimals", [0, 1, 2, 3], index=0)
        ss["view"] = st.radio("Presentation", ["Charts & numbers", "Charts only", "Numbers only"], horizontal=True, index=["Charts & numbers", "Charts only", "Numbers only"].index(ss.get("view", "Charts & numbers")))
    with t4:
        if world is None:
            st.info("Load data first.")
        else:
            mp = world.fm.mapping
            show_table(mp.set_index("Code"), scale=False, height=420)
            c = st.columns(3)
            code = c[0].selectbox("Account", list(mp["Code"]), format_func=lambda x: f"{x} - {mp.set_index('Code').loc[x, 'Name']}")
            line = c[1].selectbox("Map to statement line", FS_LINE_NAMES)
            if c[2].button("Apply override"):
                ss.setdefault("map_overrides", {})[code] = line
                st.rerun()
            if ss.get("map_overrides"):
                st.caption(f"Overrides: {ss['map_overrides']}")
