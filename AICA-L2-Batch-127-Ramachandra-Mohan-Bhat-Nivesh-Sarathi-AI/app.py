"""
Nivesh Sarathi AI - Streamlit dashboard (educational prototype).
Run locally:   streamlit run app.py
"""
import base64
import json
import os

import pandas as pd
import streamlit as st

try:
    import altair as alt          # ships with Streamlit
except ImportError:               # fallback to built-in charts
    alt = None

from data import load_sample, FUNDAMENTAL_COLUMNS
from live import fetch_live, market_pe as universe_pe, NSE_LARGE_CAPS
from explain import explain_stock, answer_question
from portfolio import build_portfolio, deployment_plan
from profiler import (Investor, profile_investor, HORIZONS, FALL_REACTIONS,
                      EXPERIENCE, GOALS)
from risk import risk_metrics, monte_carlo, backtest
from scoring import run_screen, GURUS, PROFILE_WEIGHTS
import report

st.set_page_config(page_title="Nivesh Sarathi AI", page_icon="📈", layout="wide")

NAVY, BLUE, SKY, GOLD, GREEN, RED = "#0B1F4B", "#1E40AF", "#38BDF8", "#F59E0B", "#10B981", "#EF4444"
PALETTE = ["#1E40AF", "#2563EB", "#3B82F6", "#60A5FA", "#93C5FD", "#0EA5E9", "#38BDF8",
           "#7DD3FC", "#6366F1", "#818CF8", "#A5B4FC", "#14B8A6", "#5EEAD4"]

# ------------------------------------------------------------------ styling
st.markdown(f"""
<style>
.block-container {{padding-top: 1.2rem; padding-bottom: 1rem; max-width: 1400px;}}
[data-testid="stSidebar"] {{background: linear-gradient(180deg, #EFF6FF 0%, #DBEAFE 100%);}}
[data-testid="stSidebar"] h2 {{color: {NAVY};}}
.stButton > button, [data-testid="stFormSubmitButton"] button {{
    background: linear-gradient(90deg, {BLUE}, #3B82F6); color: white; border: 0;
    font-weight: 600; width: 100%; padding: 0.6rem; border-radius: 10px;}}
.hero {{background-color: {NAVY}; background-size: cover; background-position: center right;
    border-radius: 18px; padding: 30px 32px; min-height: 190px; color: white; margin-bottom: 10px;
    box-shadow: 0 8px 24px rgba(30,64,175,.30); display: flex; align-items: center;}}
.hero .tag2 {{font-size: .92rem; opacity: .85; margin-top: 2px;}}
.hero-row {{display: flex; align-items: center; gap: 22px;}}
.hero .logo {{width: 112px; height: 112px; border-radius: 26px; box-shadow: 0 6px 18px rgba(0,0,0,.35);}}
.hero h1 {{color: white; margin: 0; padding: 0; font-size: 2.3rem; font-weight: 800; letter-spacing: .5px;}}
.hero .ai {{background: {GOLD}; color: {NAVY}; border-radius: 10px; padding: 0 10px; font-size: 1.8rem;}}
.hero .tag {{font-size: 1.2rem; opacity: .97; margin-top: 2px; font-weight: 600;}}
.hero .pill {{display: inline-block; background: rgba(255,255,255,.18); border-radius: 999px;
    padding: 3px 12px; margin: 10px 8px 0 0; font-size: .85rem;}}
.disc {{font-size: .78rem; color: #64748B; margin: -2px 0 12px 4px;}}
.kpis {{display: grid; grid-template-columns: repeat(6, 1fr); gap: 12px; margin-bottom: 14px;}}
.kpi {{background: white; border-radius: 14px; padding: 14px 16px; border-top: 5px solid {BLUE};
    box-shadow: 0 2px 10px rgba(15,23,42,.08);}}
.kpi .lbl {{font-size: .78rem; color: #64748B; text-transform: uppercase; letter-spacing: .6px;}}
.kpi .val {{font-size: 1.55rem; font-weight: 700; color: {NAVY}; margin-top: 2px; line-height: 1.2;}}
.kpi .sub {{font-size: .8rem; color: #475569; margin-top: 2px;}}
.card-title {{font-weight: 700; color: {NAVY}; font-size: 1.05rem; margin: 4px 0 6px 0;
    border-left: 5px solid {BLUE}; padding-left: 10px;}}
.pick {{background: linear-gradient(160deg, #EFF6FF, #FFFFFF); border: 1px solid #BFDBFE;
    border-radius: 14px; padding: 14px; height: 100%;}}
.pick .nm {{font-weight: 700; color: {NAVY}; font-size: .98rem;}}
.pick .sc {{float: right; background: {BLUE}; color: white; border-radius: 999px;
    padding: 2px 10px; font-weight: 700; font-size: .85rem;}}
.pick .meta {{color: #475569; font-size: .8rem; margin: 4px 0 6px 0;}}
.pick ul {{margin: 0; padding-left: 18px; font-size: .85rem; color: #1E293B;}}
.recon {{background: #F0F9FF; border: 1px dashed {SKY}; border-radius: 10px; padding: 8px 12px;
    font-size: .88rem; color: {NAVY}; margin-top: 6px;}}
.plan {{background: #FFFBEB; border: 1px solid #FDE68A; border-radius: 14px; padding: 14px;
    font-size: .88rem; color: #78350F; height: 100%;}}
.slide-head {{background: linear-gradient(120deg, {NAVY}, {BLUE}); color: white;
    border-radius: 16px; padding: 18px 26px; margin: 8px 0 16px 0;}}
.ch-no {{font-size: .8rem; letter-spacing: 1.5px; opacity: .8;}}
.ch-title {{font-size: 2rem; font-weight: 800;}}
.ch-hl {{font-size: 1.2rem; color: #FDE68A; font-weight: 600; margin-top: 2px;}}
.ch-text {{font-size: 1.02rem; line-height: 1.6; color: #1E293B;}}
.ch-text.big {{font-size: 1.2rem;}}
.ch-text li {{margin-bottom: 4px;}}
.stTabs [data-baseweb="tab"] {{font-weight: 600;}}
.stTabs [aria-selected="true"] {{color: {BLUE} !important;}}
</style>
""", unsafe_allow_html=True)

for k in ("GEMINI_API_KEY", "GROQ_API_KEY", "GEMINI_MODEL", "GROQ_MODEL"):
    try:
        if k in st.secrets and not os.getenv(k):
            os.environ[k] = st.secrets[k]
    except Exception:
        pass


def inr(x):
    """Indian digit grouping: 12,34,567."""
    x = int(round(x))
    s, neg = str(abs(x)), x < 0
    if len(s) > 3:
        head, tail = s[:-3], s[-3:]
        parts = []
        while len(head) > 2:
            parts.insert(0, head[-2:])
            head = head[:-2]
        if head:
            parts.insert(0, head)
        s = ",".join(parts) + "," + tail
    return ("-₹" if neg else "₹") + s


def lakh(x):
    return f"₹{x / 1e5:,.1f} L" if abs(x) < 1e7 else f"₹{x / 1e7:,.2f} Cr"


def chart(build, fallback):
    """Draw an Altair chart; if anything fails, use a built-in Streamlit chart."""
    try:
        if alt is None:
            raise RuntimeError
        st.altair_chart(build(), use_container_width=True)
    except Exception:
        fallback()


def strengths(row):
    s = []
    if row["roe_avg10"] >= 18:
        s.append(f"ROE {row['roe_avg10']:.0f}% (10-yr avg)")
    if row["debt_equity"] <= 0.3:
        s.append(f"Low debt (D/E {row['debt_equity']:.2f})")
    if row["eps_cagr5"] >= 15:
        s.append(f"EPS growth {row['eps_cagr5']:.0f}% a year")
    if row["pe"] < row["pe_5y_avg"]:
        s.append(f"P/E {row['pe']:.0f} below 5-yr avg {row['pe_5y_avg']:.0f}")
    if row["piotroski"] >= 7:
        s.append(f"Piotroski {row['piotroski']}/9")
    return s[:3] or ["Balanced scores across guru models"]


LOGO_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 200 200" width="200" height="200">
  <defs>
    <linearGradient id="bg" x1="0" y1="0" x2="1" y2="1">
      <stop offset="0" stop-color="#0B1F4B"/><stop offset="0.6" stop-color="#1E40AF"/><stop offset="1" stop-color="#38BDF8"/>
    </linearGradient>
    <radialGradient id="sun" cx="0.8" cy="0.2" r="0.55">
      <stop offset="0" stop-color="#FDE68A" stop-opacity="0.6"/><stop offset="1" stop-color="#FDE68A" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="0.4" y2="1">
      <stop offset="0" stop-color="#FEF3C7"/><stop offset="0.45" stop-color="#FBBF24"/><stop offset="1" stop-color="#D97706"/>
    </linearGradient>
    <linearGradient id="up" x1="0" y1="1" x2="1" y2="0">
      <stop offset="0" stop-color="#10B981"/><stop offset="1" stop-color="#A7F3D0"/>
    </linearGradient>
  </defs>
  <rect width="200" height="200" rx="46" fill="url(#bg)"/>
  <rect width="200" height="200" rx="46" fill="url(#sun)"/>
  <!-- rising market road -->
  <path d="M16 184 L64 156 L88 166 L170 104" fill="none" stroke="url(#up)" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M156 98 L186 92 L178 122 Z" fill="#A7F3D0"/>
  <!-- horse: flowing mane -->
  <path d="M132 36 C118 40 106 50 100 62 C108 60 106 67 97 77 C106 75 104 83 97 93 C106 91 104 100 101 110 L110 112 C104 82 112 54 132 36 Z" fill="#D97706"/>
  <!-- horse head and arched neck -->
  <path d="M110 112 C104 80 112 52 132 36 L134 15 L142 30 L148 14 L153 31
           C164 38 177 55 186 69 C190 76 188 84 180 86 C172 87 164 84 158 80
           C150 84 146 92 150 100 C152 105 155 109 157 113 Z" fill="url(#gold)"/>
  <circle cx="160" cy="48" r="3.6" fill="#0B1F4B"/>
  <circle cx="181" cy="76" r="2" fill="#92400E"/>
  <path d="M150 100 C146 92 150 84 158 80" fill="none" stroke="#B45309" stroke-width="2"/>
  <!-- chariot wheel, rupee at the hub -->
  <g transform="translate(78 128) scale(0.92)">
    <circle r="46" fill="#0B1F4B" fill-opacity="0.35"/>
    <circle r="46" fill="none" stroke="url(#gold)" stroke-width="9"/>
    <circle r="37" fill="none" stroke="#FDE68A" stroke-width="1.5" stroke-dasharray="3 4"/>
    <g stroke="#FBBF24" stroke-width="4.5" stroke-linecap="round">
      <line x1="0" y1="-40" x2="0" y2="40"/><line x1="-40" y1="0" x2="40" y2="0"/>
      <line x1="-28" y1="-28" x2="28" y2="28"/><line x1="-28" y1="28" x2="28" y2="-28"/>
    </g>
    <circle r="19" fill="url(#gold)" stroke="#0B1F4B" stroke-width="3"/>
    <text y="10" text-anchor="middle" font-family="Segoe UI, Noto Sans, DejaVu Sans, Arial, sans-serif" font-weight="800" font-size="28" fill="#0B1F4B">&#8377;</text>
  </g>
</svg>
"""
BANNER_SVG = """<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1600 480" width="1600" height="480">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="1" y2="0.3">
      <stop offset="0" stop-color="#07122E"/><stop offset="0.45" stop-color="#14307F"/>
      <stop offset="0.8" stop-color="#2563EB"/><stop offset="1" stop-color="#60A5FA"/>
    </linearGradient>
    <radialGradient id="sunglow" cx="0.84" cy="0.78" r="0.42">
      <stop offset="0" stop-color="#FDE68A" stop-opacity="0.95"/><stop offset="0.35" stop-color="#F59E0B" stop-opacity="0.45"/>
      <stop offset="1" stop-color="#F59E0B" stop-opacity="0"/>
    </radialGradient>
    <linearGradient id="gold" x1="0" y1="0" x2="0.3" y2="1">
      <stop offset="0" stop-color="#FEF3C7"/><stop offset="0.5" stop-color="#FBBF24"/><stop offset="1" stop-color="#D97706"/>
    </linearGradient>
    <linearGradient id="line" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#34D399" stop-opacity="0.2"/><stop offset="0.5" stop-color="#34D399"/><stop offset="1" stop-color="#FDE68A"/>
    </linearGradient>
    <linearGradient id="fade" x1="0" y1="0" x2="1" y2="0">
      <stop offset="0" stop-color="#07122E" stop-opacity="0.75"/><stop offset="0.45" stop-color="#07122E" stop-opacity="0.35"/>
      <stop offset="0.7" stop-color="#07122E" stop-opacity="0"/></linearGradient>
    <filter id="glow" x="-20%" y="-20%" width="140%" height="140%"><feGaussianBlur stdDeviation="6" result="b"/>
      <feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>
  </defs>
  <rect width="1600" height="480" fill="url(#sky)"/>
  <rect width="1600" height="480" fill="url(#sunglow)"/>
  <!-- stars -->
  <g fill="#FFFFFF" opacity="0.7">
    <circle cx="120" cy="60" r="1.6"/><circle cx="260" cy="110" r="1.2"/><circle cx="410" cy="40" r="1.8"/>
    <circle cx="560" cy="90" r="1.2"/><circle cx="700" cy="35" r="1.5"/><circle cx="830" cy="80" r="1"/>
    <circle cx="340" cy="170" r="1"/><circle cx="640" cy="150" r="1.3"/><circle cx="960" cy="50" r="1.1"/>
  </g>
  <!-- rising sun -->
  <circle cx="1345" cy="400" r="120" fill="#FDE68A" opacity="0.9"/>
  <circle cx="1345" cy="400" r="95" fill="#FEF3C7"/>
  <!-- skyline -->
  <g fill="#0B1F4B" opacity="0.9">
    <path d="M0 480 V400 H40 V370 H70 V405 H110 V350 H130 V330 H150 V350 H170 V410 H210 V380 H250 V420 H290 V360
             H330 V300 H345 V280 H360 V300 H375 V360 H420 V395 H470 V340 H510 V410 H560 V375 H600 V420 H650 V390
             H690 V330 H720 V310 H750 V330 H780 V400 H830 V370 H870 V415 H920 V385 H960 V425 H1010 V395 H1050
             V350 H1080 V335 H1110 V350 H1140 V410 H1190 V380 H1230 V420 H1600 V480 Z"/>
  </g>
  <!-- candles -->
  <g transform="translate(150 0)">
    <g fill="#10B981"><rect x="820" y="300" width="18" height="60" rx="2"/><rect x="900" y="255" width="18" height="75" rx="2"/>
      <rect x="1020" y="205" width="18" height="70" rx="2"/><rect x="1100" y="150" width="18" height="80" rx="2"/>
      <rect x="1220" y="95" width="18" height="85" rx="2"/></g>
    <g fill="#EF4444"><rect x="860" y="290" width="18" height="40" rx="2"/><rect x="960" y="240" width="18" height="45" rx="2"/>
      <rect x="1160" y="150" width="18" height="40" rx="2"/></g>
    <g stroke="#A7F3D0" stroke-width="2"><line x1="829" y1="288" x2="829" y2="372"/><line x1="909" y1="242" x2="909" y2="342"/>
      <line x1="1029" y1="192" x2="1029" y2="288"/><line x1="1109" y1="136" x2="1109" y2="242"/><line x1="1229" y1="80" x2="1229" y2="192"/></g>
  </g>
  <!-- glowing rising line with arrow -->
  <g transform="translate(150 0)">
  <path d="M600 400 C700 380 760 360 830 330 S 940 300 1000 250 S 1120 200 1170 160 S 1280 110 1330 80"
        fill="none" stroke="url(#line)" stroke-width="7" stroke-linecap="round" filter="url(#glow)"/>
  <path d="M1316 66 L1372 56 L1350 108 Z" fill="#FDE68A" filter="url(#glow)"/>
  </g>
  <!-- floating rupee coins -->
  <g font-family="Segoe UI, Noto Sans, DejaVu Sans, Arial, sans-serif" font-weight="800" text-anchor="middle" fill="#92400E">
    <circle cx="1300" cy="230" r="30" fill="url(#gold)" stroke="#B45309" stroke-width="3"/><text x="1300" y="242" font-size="32">&#8377;</text>
    <circle cx="1380" cy="300" r="22" fill="url(#gold)" stroke="#B45309" stroke-width="3"/><text x="1380" y="309" font-size="24">&#8377;</text>
    <circle cx="1250" cy="300" r="16" fill="url(#gold)" stroke="#B45309" stroke-width="2.5"/><text x="1250" y="307" font-size="18">&#8377;</text>
  </g>
  <!-- large faint chariot wheel watermark -->
  <g transform="translate(1600 470)" opacity="0.13" stroke="#FDE68A" fill="none">
    <circle r="300" stroke-width="26"/><circle r="250" stroke-width="4" stroke-dasharray="10 12"/>
    <g stroke-width="14"><line x1="0" y1="-280" x2="0" y2="280"/><line x1="-280" y1="0" x2="280" y2="0"/>
      <line x1="-198" y1="-198" x2="198" y2="198"/><line x1="-198" y1="198" x2="198" y2="-198"/></g>
    <circle r="70" stroke-width="20"/>
  </g>
  <!-- soft dark fade on the left so text stays readable -->
  <rect width="1600" height="480" fill="url(#fade)"/>
</svg>
"""
LOGO_URI = "data:image/svg+xml;base64," + base64.b64encode(LOGO_SVG.encode()).decode()
BANNER_URI = "data:image/svg+xml;base64," + base64.b64encode(BANNER_SVG.encode()).decode()


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def get_live(tickers):
    """Live NSE data from Yahoo Finance, cached for 6 hours."""
    return fetch_live(list(tickers))


# ------------------------------------------------------------------ sidebar: data settings
with st.sidebar:
    st.markdown(f'<div style="display:flex;align-items:center;gap:10px;margin-bottom:6px">'
                f'<img src="{LOGO_URI}" width="46" style="border-radius:12px">'
                f'<b style="font-size:1.15rem;color:{NAVY}">Nivesh Sarathi AI</b></div>',
                unsafe_allow_html=True)
    with st.expander("⚙️ Data & market settings"):
        source = st.radio("Data source", ["Live NSE data (Yahoo Finance)",
                                          "Sample data (offline demo)"])
        tickers_txt = ", ".join(NSE_LARGE_CAPS)
        if source.startswith("Live"):
            tickers_txt = st.text_area("NSE stocks to analyse (symbols, comma-separated)",
                                       tickers_txt, height=120)
        market_pe_manual = st.number_input("Market P/E today (used for sample data)", 5.0, 60.0, 22.0)
        market_pe_avg = st.number_input("Nifty 50 long-term average P/E", 5.0, 60.0, 20.0)
        use_llm = st.toggle("AI explanations (free Gemini/Groq key)",
                            value=bool(os.getenv("GEMINI_API_KEY") or os.getenv("GROQ_API_KEY")))

# ------------------------------------------------------------------ hero
data_pill = "Live NSE data" if source.startswith("Live") else "Sample data (offline)"
st.markdown(f"""
<div class="hero" style="background-image:url('{BANNER_URI}')"><div class="hero-row">
  <img src="{LOGO_URI}" class="logo">
  <div><h1>Nivesh Sarathi <span class="ai">AI</span></h1>
  <div class="tag">Your charioteer for smarter investing</div>
  <div class="tag2">Invest like the legends. Decide with clarity. Grow with confidence.</div>
  <span class="pill">9 guru models</span><span class="pill">Forensic red-flag gates</span>
  <span class="pill">Explainable AI</span><span class="pill">{data_pill}</span></div>
</div></div>
<div class="disc">⚠️ Educational tool, not investment advice. Investments are subject to market
risk; past performance does not indicate future results.</div>
""", unsafe_allow_html=True)

# ------------------------------------------------------------------ load data
live_note, failed = None, []
if source.startswith("Live"):
    tickers = tuple(t.strip().upper() for t in tickers_txt.split(",") if t.strip())
    try:
        with st.spinner(f"Fetching live data for {len(tickers)} NSE stocks from Yahoo Finance… "
                        "about 1 minute the first time, then cached for 6 hours."):
            fund, prices, idx, failed = get_live(tickers)
        if len(fund) < 8:
            raise RuntimeError(f"only {len(fund)} stocks returned")
        market_pe = universe_pe(fund)
        data_label = "Live NSE data (Yahoo Finance)"
        live_note = (f"Live data: {len(fund)} NSE stocks, prices to "
                     f"{prices.index[-1]:%d %b %Y}. Market P/E (cap-weighted) {market_pe:.1f}. "
                     "Promoter pledge and auditor checks need exchange filings (not in Yahoo).")
    except Exception as e:
        st.warning(f"Live data unavailable ({e}). Showing the offline sample instead.")
        fund, prices, idx = load_sample()
        market_pe = market_pe_manual
        data_label = "Sample data (offline)"
else:
    fund, prices, idx = load_sample()
    market_pe = market_pe_manual
    data_label = "Sample data (offline)"

# ------------------------------------------------------------------ sidebar: Golden Eight
with st.sidebar:
    st.header("🧭 Tell us about you")
    with st.form("investor"):
        age = st.number_input("1. Age", 18, 90, 38)
        lump = st.number_input("2a. Amount to invest now (₹)", 0, 100_000_000, 500_000, step=10_000)
        monthly = st.number_input("2b. Monthly investment (₹)", 0, 10_000_000, 15_000, step=1_000)
        horizon = st.selectbox("3. Investment horizon", list(HORIZONS), index=2)
        goal = st.selectbox("4. Main goal", GOALS)
        fall = st.radio("5. If your portfolio fell 20% in a month, you would...",
                        list(FALL_REACTIONS), index=2)
        efund = st.checkbox("6. I have an emergency fund (6 months of expenses)", value=True)
        exp = st.selectbox("7. Investing experience", list(EXPERIENCE), index=1)
        res = st.selectbox("8. Residency", ["Resident Indian", "NRI"])
        with st.expander("Optional preferences"):
            excl = st.multiselect("Sectors to avoid", sorted(fund["sector"].dropna().unique()))
        submitted = st.form_submit_button("🚀 Build my portfolio")

if live_note:
    st.caption("🟢 " + live_note + (f" Skipped: {', '.join(failed)}." if failed else ""))

if not submitted and "ran" not in st.session_state:
    st.info("👈 Answer the eight questions on the left and press **Build my portfolio**.")
    st.stop()
st.session_state["ran"] = True

# ------------------------------------------------------------------ run the engine
investor = Investor(age, lump, monthly, horizon, goal, fall, efund, exp, res, excl)
prof = profile_investor(investor)

for w in prof.warnings:
    st.warning(w)
if not prof.suitable:
    st.error("Suitability gate: direct stocks are not suitable for you right now.")
    if not st.checkbox("Show the portfolio anyway (educational view)"):
        st.stop()

ranked, rejected = run_screen(fund, prices, idx, prof.risk_profile, excl)
picks, core = build_portfolio(ranked, prof, lump)
equity_amt = lump - core
stock_invested = float(picks["invested"].sum())
cash_left = equity_amt - stock_invested

# Whole-portfolio weights: stocks + index-fund core
total_w = {t: w * (1 - prof.core_index_share) for t, w in zip(picks["ticker"], picks["weight"])}
total_w[idx] = prof.core_index_share
rm = risk_metrics(prices, total_w, idx, lump)
mc, mu, sigma = monte_carlo(prices, total_w, lump, monthly, prof.horizon_years)
curve, yearly, bt = backtest(prices, total_w, idx)
avg_score = float((picks["weight"] * picks["composite"]).sum())
end = mc.iloc[-1]

view, ratio, sched, entry = deployment_plan(picks, equity_amt, monthly, market_pe, market_pe_avg)

# ------------------------------------------------------------------ story + reports
ctx = report.build_context(investor, prof, fund, prices, ranked, rejected, picks, core, rm, mc, bt,
                           curve, yearly, view, ratio, sched, entry, market_pe, market_pe_avg,
                           data_label, PROFILE_WEIGHTS[prof.risk_profile], GURUS)
chapters = report.story(ctx)
story_charts = report.make_charts(ctx)

bar = st.columns([3, 2, 2], gap="medium")
with bar[0]:
    mode = st.radio("View", ["📊 Dashboard", "🎞️ Story slides"], horizontal=True,
                    label_visibility="collapsed")
with bar[1]:
    fmt_label = st.selectbox("Report format", list(report.FORMATS), label_visibility="collapsed")
with bar[2]:
    fmt = report.FORMATS[fmt_label]
    try:
        payload = report.build_report(fmt, ctx, chapters, story_charts)
        st.download_button(f"📥 Download {fmt_label}", payload,
                           file_name=f"Nivesh_Sarathi_report.{fmt}", mime=report.MIME[fmt],
                           use_container_width=True)
    except Exception as e:
        st.error(f"Could not build the {fmt_label}: {e}")


def go(k):
    st.session_state["slide"] = max(0, min(k, len(chapters) - 1))


if mode.startswith("🎞"):
    i = max(0, min(st.session_state.get("slide", 0), len(chapters) - 1))
    c = chapters[i]
    st.progress((i + 1) / len(chapters), text=f"Chapter {i + 1} of {len(chapters)}")
    jump = st.columns(len(chapters))
    for k, col in enumerate(jump):
        col.button(str(k + 1), key=f"jump{k}", on_click=go, args=(k,),
                   type="primary" if k == i else "secondary", use_container_width=True)
    st.markdown(f"""
    <div class="slide-head"><div class="ch-no">CHAPTER {c['no']} OF {len(chapters)}</div>
    <div class="ch-title">{c['title']}</div><div class="ch-hl">{c['headline']}</div></div>
    """, unsafe_allow_html=True)
    bullets = "".join(f"<li>{b}</li>" for b in c["bullets"])
    story_html = f'<div class="ch-text"><p>{c["text"]}</p><ul>{bullets}</ul></div>'
    if c["chart"]:
        a, b = st.columns([5, 6], gap="large")
        a.markdown(story_html, unsafe_allow_html=True)
        b.image(story_charts[c["chart"]], use_container_width=True)
    elif c["table"] is not None:
        st.markdown(story_html, unsafe_allow_html=True)
        st.dataframe(report._display(c["table"]), use_container_width=True, hide_index=True)
    else:
        st.markdown(story_html.replace('class="ch-text"', 'class="ch-text big"'),
                    unsafe_allow_html=True)
    nav = st.columns([1, 4, 1])
    nav[0].button("◀ Previous", on_click=go, args=(i - 1,), disabled=i == 0,
                  use_container_width=True)
    nav[2].button("Next ▶", on_click=go, args=(i + 1,), disabled=i == len(chapters) - 1,
                  use_container_width=True)
    st.stop()

# ------------------------------------------------------------------ KPI strip
kpis = [
    ("Risk profile", prof.risk_profile, f"{prof.horizon_years}-year horizon · {res}"),
    ("Invest now", inr(lump), f"+ {inr(monthly)} every month"),
    (f"Likely value in {prof.horizon_years} yrs", lakh(end['Likely (median)']),
     f"Range {lakh(end['Pessimistic (10th pct)'])} – {lakh(end['Optimistic (90th pct)'])}"),
    ("Bad-year risk (1 in 20)", inr(rm["1-yr VaR 95% (Rs)"]),
     f"Worst historical fall {rm['Max drawdown']:.0%}"),
    ("5-yr backtest CAGR", f"{bt.loc['Portfolio', 'CAGR']:.1%}",
     f"vs index {bt.loc['Index', 'CAGR']:.1%}"),
    ("Portfolio quality", f"{avg_score:.0f}/100", f"{len(picks)} stocks · {len(ranked)} passed screen"),
]
colors = [BLUE, "#2563EB", GREEN, RED, GOLD, "#6366F1"]
st.markdown('<div class="kpis">' + "".join(
    f'<div class="kpi" style="border-top-color:{c}"><div class="lbl">{l}</div>'
    f'<div class="val">{v}</div><div class="sub">{s}</div></div>'
    for (l, v, s), c in zip(kpis, colors)) + "</div>", unsafe_allow_html=True)

# ------------------------------------------------------------------ row 1: table + donut
left, right = st.columns([3, 2], gap="medium")
with left:
    st.markdown('<div class="card-title">Your portfolio — what to buy and how much</div>',
                unsafe_allow_html=True)
    tbl = pd.DataFrame({
        "Company": picks["name"], "Sector": picks["sector"], "Size": picks["cap_bucket"],
        "Score": picks["composite"], "Price ₹": picks["price"], "Shares": picks["shares"],
        "Invested ₹": picks["invested"],
    })
    extra = pd.DataFrame([
        {"Company": "Nifty 50 index fund (core)", "Sector": "Index fund", "Size": "—",
         "Score": None, "Price ₹": None, "Shares": None, "Invested ₹": core},
        {"Company": "Cash left (whole-share rounding)", "Sector": "Cash", "Size": "—",
         "Score": None, "Price ₹": None, "Shares": None, "Invested ₹": cash_left},
    ])
    tbl = pd.concat([tbl, extra], ignore_index=True)
    tbl["% of total"] = tbl["Invested ₹"] / lump if lump else 0
    total = {"Company": "TOTAL", "Sector": "", "Size": "", "Score": None, "Price ₹": None,
             "Shares": tbl["Shares"].sum(), "Invested ₹": tbl["Invested ₹"].sum(),
             "% of total": tbl["% of total"].sum()}
    tbl = pd.concat([tbl, pd.DataFrame([total])], ignore_index=True)
    for col in ("Score", "Price ₹", "Shares", "Invested ₹", "% of total"):
        tbl[col] = pd.to_numeric(tbl[col], errors="coerce")

    def highlight(r):
        if r["Company"] == "TOTAL":
            return [f"background-color:{BLUE}; color:white; font-weight:700"] * len(r)
        if r["Sector"] in ("Index fund", "Cash"):
            return ["background-color:#F0F9FF; font-style:italic"] * len(r)
        return [""] * len(r)

    styled = (tbl.style.apply(highlight, axis=1)
              .bar(subset=["Score"], color="#93C5FD", vmin=0, vmax=100)
              .format({"Score": "{:.0f}", "Price ₹": "{:,.1f}", "Shares": "{:,.0f}",
                       "Invested ₹": lambda v: inr(v), "% of total": "{:.1%}"}, na_rep=""))
    st.dataframe(styled, use_container_width=True, hide_index=True,
                 height=min(38 * (len(tbl) + 1), 560))
    st.markdown(
        f'<div class="recon">✅ <b>Reconciliation:</b> Stocks {inr(stock_invested)} + Index fund '
        f'{inr(core)} + Cash {inr(cash_left)} = <b>{inr(stock_invested + core + cash_left)}</b> '
        f'(amount entered {inr(lump)})</div>', unsafe_allow_html=True)

with right:
    st.markdown('<div class="card-title">Where your money goes</div>', unsafe_allow_html=True)
    alloc = picks.groupby("sector")["invested"].sum()
    alloc["Nifty index fund"] = core
    alloc = alloc.sort_values(ascending=False).reset_index()
    alloc.columns = ["Label", "Amount"]
    alloc["Share"] = alloc["Amount"] / alloc["Amount"].sum()

    def donut():
        base = alt.Chart(alloc).encode(
            theta=alt.Theta("Amount:Q", stack=True),
            color=alt.Color("Label:N", sort=alloc["Label"].tolist(),
                            scale=alt.Scale(range=PALETTE),
                            legend=alt.Legend(title=None, orient="bottom", columns=2, labelFontSize=11,
                                              symbolType="circle", labelLimit=170)),
            tooltip=[alt.Tooltip("Label:N", title="Bucket"),
                     alt.Tooltip("Amount:Q", title="₹", format=",.0f"),
                     alt.Tooltip("Share:Q", title="Share", format=".1%")])
        arc = base.mark_arc(innerRadius=55, outerRadius=100, cornerRadius=3, stroke="white")
        centre = alt.Chart(pd.DataFrame({"t": [lakh(lump)]})).mark_text(
            fontSize=16, fontWeight="bold", color=NAVY).encode(text="t:N")
        return alt.layer(arc, centre).properties(height=340, padding={"top": 10, "bottom": 5})

    chart(donut, lambda: st.bar_chart(alloc.set_index("Label")["Amount"], color=BLUE))
    top_sector = alloc.iloc[0]
    st.caption(f"Largest bucket: {top_sector['Label']} ({top_sector['Share']:.0%}). "
               f"Caps: 10% per stock, 25% per sector.")

# ------------------------------------------------------------------ row 2: projection + backtest
c1, c2 = st.columns(2, gap="medium")
with c1:
    st.markdown(f'<div class="card-title">Wealth projection — {prof.horizon_years} years '
                f'(5,000 simulations)</div>', unsafe_allow_html=True)
    proj = pd.DataFrame({"Year": range(1, len(mc) + 1), "Invested": mc["Amount invested"].values,
                         "Low": mc["Pessimistic (10th pct)"].values,
                         "Likely": mc["Likely (median)"].values,
                         "High": mc["Optimistic (90th pct)"].values})

    def projection():
        lakh_axis = alt.Axis(labelExpr="format(datum.value / 100000, ',.0f') + ' L'",
                             title="Portfolio value (₹ lakh)")
        x = alt.X("Year:O", title="Year", axis=alt.Axis(labelAngle=0))
        band = alt.Chart(proj).mark_area(opacity=0.25, color="#60A5FA").encode(
            x=x, y=alt.Y("Low:Q", axis=lakh_axis), y2="High:Q")
        likely = alt.Chart(proj).mark_line(color=BLUE, strokeWidth=3, point=True).encode(
            x=x, y="Likely:Q",
            tooltip=[alt.Tooltip("Year:O"), alt.Tooltip("Invested:Q", format=",.0f"),
                     alt.Tooltip("Low:Q", title="Pessimistic", format=",.0f"),
                     alt.Tooltip("Likely:Q", format=",.0f"),
                     alt.Tooltip("High:Q", title="Optimistic", format=",.0f")])
        inv = alt.Chart(proj).mark_line(color=GOLD, strokeDash=[6, 4], strokeWidth=2).encode(
            x=x, y="Invested:Q")
        return (band + likely + inv).properties(height=300)

    chart(projection, lambda: st.line_chart(proj.set_index("Year")))
    st.caption("Blue line = likely value · shaded band = pessimistic to optimistic range · "
               "gold dashed = money you put in. Simulated, not promised.")

with c2:
    st.markdown('<div class="card-title">5-year backtest — your portfolio vs Nifty</div>',
                unsafe_allow_html=True)
    wk = curve.resample("W").last().reset_index()
    wk.columns = ["Date", "Your portfolio", "Nifty"]
    long = wk.melt("Date", var_name="Series", value_name="Value")

    def backtest_chart():
        return alt.Chart(long).mark_line(strokeWidth=2.5).encode(
            x=alt.X("Date:T", title=None),
            y=alt.Y("Value:Q", title="Growth of ₹100", scale=alt.Scale(zero=False)),
            color=alt.Color("Series:N", scale=alt.Scale(domain=["Your portfolio", "Nifty"],
                                                        range=[BLUE, GOLD]),
                            legend=alt.Legend(title=None, orient="top-left")),
            tooltip=["Date:T", "Series:N", alt.Tooltip("Value:Q", format=".0f")],
        ).properties(height=300)

    chart(backtest_chart, lambda: st.line_chart(wk.set_index("Date"), color=[BLUE, GOLD]))
    st.caption(f"Portfolio CAGR {bt.loc['Portfolio', 'CAGR']:.1%} vs index "
               f"{bt.loc['Index', 'CAGR']:.1%} · max fall {bt.loc['Portfolio', 'Max drawdown']:.0%}. "
               "Uses today's picks on past prices (look-ahead bias).")

# ------------------------------------------------------------------ row 3: top picks + plan
p_cols = st.columns([1, 1, 1, 1.15], gap="medium")
for col, (_, r) in zip(p_cols[:3], picks.head(3).iterrows()):
    with col:
        items = "".join(f"<li>{s}</li>" for s in strengths(r))
        st.markdown(f"""
        <div class="pick"><span class="sc">{r['composite']:.0f}</span>
        <div class="nm">⭐ {r['name']}</div>
        <div class="meta">{r['sector']} · {r['cap_bucket']} cap · {inr(r['invested'])}
        ({r['shares']:,} shares)</div><ul>{items}</ul></div>""", unsafe_allow_html=True)
with p_cols[3]:
    first = sched.iloc[0]
    st.markdown(f"""
    <div class="plan"><b>🗓️ Deployment plan</b><br>{view}<br><br>
    <b>{len(sched)} instalments</b> of {inr(first['lump_sum_tranche'])} from {first['month']},
    plus SIP {inr(monthly)}/month split across the portfolio.<br>
    Market P/E is <b>{ratio:.2f}×</b> its long-term average.</div>""", unsafe_allow_html=True)

st.write("")

# ------------------------------------------------------------------ deep-dive tabs
tabs = st.tabs(["🔍 Why each stock", "🗓️ Deployment detail", "⚠️ Risk detail", "🧪 Screener",
                "💬 Ask Sarathi"])

with tabs[0]:
    for _, row in picks.iterrows():
        with st.expander(f"{row['name']} — score {row['composite']:.0f}/100"):
            a, b = st.columns([3, 2])
            with a:
                st.markdown(explain_stock(row, prof.risk_profile, use_llm))
            with b:
                g = pd.DataFrame({"Model": [GURUS[k].split(" - ")[0] for k in GURUS],
                                  "Score": [float(row[k]) for k in GURUS]})

                def guru_bars(g=g):
                    return alt.Chart(g).mark_bar(cornerRadiusEnd=4).encode(
                        x=alt.X("Score:Q", scale=alt.Scale(domain=[0, 100])),
                        y=alt.Y("Model:N", sort="-x", title=None),
                        color=alt.condition(alt.datum.Score >= 60, alt.value(BLUE),
                                            alt.value("#BFDBFE")),
                        tooltip=["Model:N", alt.Tooltip("Score:Q", format=".0f")],
                    ).properties(height=240)

                chart(guru_bars, lambda g=g: st.bar_chart(g.set_index("Model"), color=BLUE))

with tabs[1]:
    st.dataframe(sched, use_container_width=True, hide_index=True)
    st.dataframe(entry.drop(columns="weight"), use_container_width=True, hide_index=True)
    st.caption("Fair value = EPS × the lower of the 5-year average P/E and a growth-based P/E.")

with tabs[2]:
    r = st.columns(4)
    r[0].metric("Volatility (yearly)", f"{rm['Annual volatility']:.1%}")
    r[1].metric("Beta vs Nifty", f"{rm['Beta vs index']:.2f}")
    r[2].metric("Sharpe ratio", f"{rm['Sharpe ratio']:.2f}")
    r[3].metric("Max drawdown", f"{rm['Max drawdown']:.1%}")
    st.dataframe(mc.style.format(lambda v: inr(v)), use_container_width=True)
    st.markdown("**Year-by-year backtest return, %**")
    st.dataframe(yearly, use_container_width=True)

with tabs[3]:
    st.markdown(f"Weights for a **{prof.risk_profile}** investor: " + ", ".join(
        f"{k} {v}%" for k, v in PROFILE_WEIGHTS[prof.risk_profile].items() if v))
    st.dataframe(ranked[["name", "sector", "composite"] + list(GURUS)],
                 use_container_width=True, hide_index=True)
    st.markdown("**Rejected by filters and red-flag gates**")
    st.dataframe(rejected, use_container_width=True, hide_index=True)

with tabs[4]:
    q = st.text_input("Ask about your portfolio, e.g. 'What if IT stocks fall 15%?'")
    if q:
        summary = json.dumps({
            "profile": prof.risk_profile, "horizon_years": prof.horizon_years,
            "stocks": picks[["name", "sector", "weight", "composite", "pe", "roe_avg10"]]
            .round(3).to_dict("records"),
            "index_fund_core": core,
            "risk": {k: round(float(v), 3) for k, v in rm.items()},
        })
        st.markdown(answer_question(q, summary))

with st.expander("📘 Data dictionary (fundamentals CSV columns)"):
    st.table(pd.Series(FUNDAMENTAL_COLUMNS, name="Meaning"))
