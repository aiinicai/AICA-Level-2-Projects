"""Streamlit entry point for the BusinessTwin AI capstone."""
import streamlit as st
from dotenv import load_dotenv

st.set_page_config(page_title="BusinessTwin AI", page_icon="assets/logo.png", layout="wide")
with st.spinner("Loading BusinessTwin AI…", show_time=True):
    from business_twin import pages, workflow
    from business_twin.data import Store

    load_dotenv()
    store = Store()
    profiles = store.profiles()

st.markdown("""
<style>
.block-container {max-width: 1220px; padding-top: 3rem;}
[data-testid=stMetric] {border: 1px solid #DCE4EB; background: #FFFFFF; border-radius: 10px; padding: 16px;}
[data-testid=stSidebar] {border-right: 1px solid #DCE4EB;}
[data-testid=stMetricLabel], [data-testid=stCaptionContainer] {color:#526276;}
[data-testid=stMetricValue], [data-testid=stNumberInput] {font-variant-numeric: tabular-nums;}
h1, h2, h3 {color:#112640; letter-spacing:-.025em;}
h1 {font-size:clamp(1.75rem, 3.5vw, 2rem);}
h2 {font-size:1.375rem;}
h3 {font-size:1.125rem;}
</style>
""", unsafe_allow_html=True)

with st.sidebar:
    st.image("assets/logo.png", width=53)
    st.markdown("## BusinessTwin AI")
    st.caption("Simulate Before You Decide.")
    active = {key: profile for key, profile in profiles.items() if not profile.get("archived")}
    if "activate_business" in st.session_state:
        st.session_state["active_business"] = st.session_state.pop("activate_business")
    key = st.selectbox("Active business", [None, *active],
                       format_func=lambda value: active[value]["name"] if value else "Fictional sample workspace",
                       key="active_business")
    industry = st.selectbox("Sample business", list(pages.SAMPLES)) if key is None else None
    unit = st.radio("Currency display", list(pages.UNITS), horizontal=True, index=1)
    modules = {
        "Home": workflow.home, "Executive Dashboard": pages.dashboard, "Business Profiles": pages.profiles,
        "Financial Data Import": pages.data_import, "Financial Health Check": pages.health_page,
        "Digital Twin": pages.twin, "Industry & Competitor Benchmarks": pages.benchmarks,
        "Scenario Simulator": pages.scenarios,
        "Monte Carlo Simulation": pages.monte_carlo, "Reverse Stress Testing": pages.reverse_stress,
        "Decision Optimiser": pages.optimiser, "AI Virtual CFO": pages.cfo,
        "Reports": pages.reports, "Settings and Help": pages.help_page,
    }
    st.button("Home", width="stretch", on_click=lambda: st.session_state.update(module="Home"))
    with st.expander("Analysis tools", expanded=st.session_state.get("module", "Home") != "Home"):
        route = st.radio("Module", list(modules), label_visibility="collapsed", key="module")

if route != "Home":
    st.title(route)
context = pages.Context(store, profiles, key, industry, unit)
try:
    modules[route](context)
except ValueError as error:
    st.error(str(error))
