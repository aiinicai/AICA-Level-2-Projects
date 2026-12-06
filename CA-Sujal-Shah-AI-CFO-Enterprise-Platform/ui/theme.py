"""Premium corporate look: navy & white.  CSS, Plotly template and small HTML components (KPI tiles, badges, cards)."""
from __future__ import annotations

import html

import plotly.graph_objects as go
import plotly.io as pio
import streamlit as st

NAVY, NAVY2, BLUE, SKY, ICE = "#0A2540", "#123A6B", "#1F5FA8", "#6FA8DC", "#EAF1F9"
GOLD, GREEN, AMBER, RED, GREY = "#C9A227", "#1E8E5A", "#D98A00", "#C0392B", "#6B7A90"
SERIES = [NAVY2, "#4C9BE8", GOLD, "#1B998B", "#8E6BBF", "#E07A5F", "#7A8CA5", "#2C3E50"]

pio.templates["cfo_navy"] = go.layout.Template(layout=go.Layout(
    colorway=SERIES, font=dict(family="Inter, Segoe UI, Arial", size=12, color="#1E2A3A"),
    paper_bgcolor="white", plot_bgcolor="white",
    xaxis=dict(gridcolor="#E8EEF5", linecolor="#CBD6E4", zerolinecolor="#CBD6E4"),
    yaxis=dict(gridcolor="#E8EEF5", linecolor="#CBD6E4", zerolinecolor="#CBD6E4"),
    legend=dict(orientation="h", y=-0.2, font=dict(size=11)), hoverlabel=dict(bgcolor=NAVY, font_color="white")))
pio.templates.default = "cfo_navy"

CSS = f"""
<style>
@import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');
html, body, [class*="css"], .stApp {{ font-family: 'Inter','Segoe UI',Arial,sans-serif; }}
.stApp {{ background:#F5F8FC; }}
#MainMenu, footer, [data-testid="stToolbar"], [data-testid="stDecoration"], .stDeployButton {{ visibility:hidden; }}
[data-testid="stSidebarCollapseButton"] {{ display:none !important; }}
header[data-testid="stHeader"] {{ background:transparent; height:2.6rem; }}
[data-testid="stExpandSidebarButton"], [data-testid="stSidebarCollapsedControl"], [data-testid="collapsedControl"] {{ visibility:visible !important; display:flex !important; background:{NAVY}; border-radius:8px; margin:6px; }}
[data-testid="stExpandSidebarButton"] *, [data-testid="stSidebarCollapsedControl"] *, [data-testid="collapsedControl"] * {{ color:#fff !important; fill:#fff !important; }}
.block-container {{ padding-top:1.1rem; padding-bottom:3rem; max-width:1500px; }}
/* sidebar */
section[data-testid="stSidebar"] {{ background:linear-gradient(180deg,{NAVY} 0%, #0D2F57 100%); border-right:0; }}
section[data-testid="stSidebar"] * {{ color:#E8EFF8; }}
section[data-testid="stSidebar"] .stRadio label p {{ font-size:0.92rem; }}
section[data-testid="stSidebar"] [role="radiogroup"] label {{ padding:7px 10px; border-radius:8px; margin-bottom:2px; }}
section[data-testid="stSidebar"] [role="radiogroup"] label:hover {{ background:rgba(255,255,255,0.08); }}
section[data-testid="stSidebar"] hr {{ border-color:rgba(255,255,255,0.15); }}
section[data-testid="stSidebar"] .stSelectbox label, section[data-testid="stSidebar"] .stTextInput label {{ color:#B8C7DB !important; font-size:0.78rem; }}
section[data-testid="stSidebar"] input, section[data-testid="stSidebar"] [data-baseweb="select"] > div {{ background:#0F3260 !important; color:#fff !important; border-color:#2A5A94 !important; }}
.brand {{ padding:6px 4px 14px 4px; border-bottom:1px solid rgba(255,255,255,0.15); margin-bottom:10px; }}
.brand .t1 {{ font-size:1.05rem; font-weight:700; letter-spacing:.2px; color:#fff; }}
.brand .t2 {{ font-size:.72rem; color:{SKY}; letter-spacing:1.4px; text-transform:uppercase; margin-top:2px; }}
/* header band */
.hero {{ background:linear-gradient(100deg,{NAVY} 0%,{NAVY2} 60%,{BLUE} 100%); color:#fff; padding:18px 26px; border-radius:14px; margin-bottom:16px;
        display:flex; justify-content:space-between; align-items:center; box-shadow:0 6px 18px rgba(10,37,64,.18); }}
.hero h1 {{ color:#fff !important; font-size:1.55rem; margin:0; font-weight:700; letter-spacing:.2px; }}
.hero .sub {{ color:#BBD3EE; font-size:.85rem; margin-top:3px; }}
.hero .chip {{ background:rgba(255,255,255,.12); border:1px solid rgba(255,255,255,.25); padding:5px 12px; border-radius:20px; font-size:.78rem; margin-left:8px; color:#fff; }}
h1,h2,h3,h4 {{ color:{NAVY}; }}
.sec {{ color:{NAVY2}; font-size:.78rem; font-weight:700; letter-spacing:1.6px; text-transform:uppercase; margin:20px 0 8px 2px; border-bottom:2px solid {GOLD}; display:inline-block; padding-bottom:3px; }}
/* KPI tiles */
.kpi {{ background:#fff; border-radius:12px; padding:14px 16px 10px 16px; box-shadow:0 2px 10px rgba(10,37,64,.07); border-left:5px solid {NAVY2}; height:132px; position:relative; overflow:hidden; }}
.kpi.good {{ border-left-color:{GREEN}; }} .kpi.bad {{ border-left-color:{RED}; }} .kpi.warn {{ border-left-color:{AMBER}; }}
.kpi .l {{ font-size:.72rem; color:{GREY}; font-weight:600; letter-spacing:.9px; text-transform:uppercase; }}
.kpi .v {{ font-size:1.35rem; font-weight:700; color:{NAVY}; margin-top:2px; line-height:1.15; white-space:nowrap; }}
.kpi .d {{ font-size:.78rem; margin-top:2px; font-weight:600; }}
.kpi .d.g {{ color:{GREEN}; }} .kpi .d.r {{ color:{RED}; }} .kpi .d.n {{ color:{GREY}; }}
.kpi svg {{ position:absolute; right:10px; bottom:6px; opacity:.85; }}
/* cards */
.card {{ background:#fff; border-radius:12px; padding:16px 18px; box-shadow:0 2px 10px rgba(10,37,64,.07); margin-bottom:12px; }}
.card h4 {{ margin:0 0 6px 0; font-size:.95rem; }}
.badge {{ display:inline-block; padding:2px 10px; border-radius:12px; font-size:.72rem; font-weight:700; letter-spacing:.4px; }}
.b-High,.b-Red,.b-BLOCK,.b-BREACH {{ background:#FBE4E1; color:{RED}; }} .b-Medium,.b-Amber,.b-Review {{ background:#FFF1D6; color:#A86B00; }}
.b-Low {{ background:#E3EEFB; color:{BLUE}; }} .b-Info,.b-Green,.b-Clear,.b-OK {{ background:#E0F3E9; color:{GREEN}; }}
.finding {{ background:#fff; border-left:5px solid {GREY}; border-radius:8px; padding:10px 14px; margin-bottom:8px; box-shadow:0 1px 6px rgba(10,37,64,.06); font-size:.9rem; }}
.finding.High {{ border-left-color:{RED}; }} .finding.Medium {{ border-left-color:{AMBER}; }} .finding.Low {{ border-left-color:{BLUE}; }} .finding.Info {{ border-left-color:{GREEN}; }}
.finding .ti {{ font-weight:600; color:{NAVY}; }} .finding .meta {{ color:{GREY}; font-size:.76rem; margin-top:3px; }} .finding .act {{ color:{NAVY2}; font-size:.84rem; margin-top:4px; }}
.agent {{ background:#fff; border-radius:12px; padding:14px 16px; box-shadow:0 2px 10px rgba(10,37,64,.07); border-top:4px solid {NAVY2}; height:100%; }}
.agent .n {{ font-weight:700; color:{NAVY}; font-size:.95rem; }} .agent .r {{ color:{GREY}; font-size:.74rem; min-height:32px; }}
.agent .c {{ font-size:.82rem; margin-top:6px; }}
.sup {{ background:linear-gradient(100deg,{NAVY} 0%,{NAVY2} 100%); color:#fff; border-radius:12px; padding:14px 18px; margin-bottom:14px; }}
.sup b {{ color:{GOLD}; }}
.cite {{ display:inline-block; background:{ICE}; color:{NAVY2}; border:1px solid #CFE0F3; padding:1px 8px; border-radius:10px; font-size:.74rem; margin:1px 3px 1px 0; }}
/* tabs & buttons */
.stTabs [data-baseweb="tab-list"] {{ gap:4px; border-bottom:2px solid #D9E3F0; }}
.stTabs [data-baseweb="tab"] {{ background:transparent; border-radius:8px 8px 0 0; padding:8px 16px; font-weight:600; color:{GREY}; }}
.stTabs [aria-selected="true"] {{ background:#fff; color:{NAVY} !important; border-bottom:3px solid {GOLD}; }}
.stButton > button, .stDownloadButton > button {{ border-radius:8px; font-weight:600; border:1px solid {NAVY2}; }}
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] {{ background:{NAVY2}; color:#fff; border:0; }}
.stButton > button[kind="primary"]:hover {{ background:{NAVY}; }}
div[data-testid="stDataFrame"] {{ border-radius:10px; overflow:hidden; box-shadow:0 1px 6px rgba(10,37,64,.07); }}
div[data-testid="stMetric"] {{ background:#fff; border-radius:10px; padding:10px 14px; box-shadow:0 1px 6px rgba(10,37,64,.07); }}
</style>
"""


def inject():
    st.markdown(CSS, unsafe_allow_html=True)


def hero(title: str, subtitle: str = "", chips: list[str] | None = None):
    c = "".join(f'<span class="chip">{html.escape(x)}</span>' for x in (chips or []))
    st.markdown(f'<div class="hero"><div><h1>{html.escape(title)}</h1><div class="sub">{html.escape(subtitle)}</div></div><div>{c}</div></div>', unsafe_allow_html=True)


def section(text: str):
    st.markdown(f'<div class="sec">{html.escape(text)}</div>', unsafe_allow_html=True)


def spark(values, color=NAVY2, w=70, h=26) -> str:
    v = [x for x in values if x is not None]
    if len(v) < 2:
        return ""
    lo, hi = min(v), max(v)
    rng = (hi - lo) or 1.0
    pts = " ".join(f"{i * (w - 4) / (len(v) - 1) + 2:.1f},{h - 4 - (x - lo) / rng * (h - 8):.1f}" for i, x in enumerate(v))
    return (f'<svg width="{w}" height="{h}" viewBox="0 0 {w} {h}"><polyline points="{pts}" fill="none" stroke="{color}" stroke-width="2" '
            f'stroke-linecap="round" stroke-linejoin="round"/><circle cx="{pts.split()[-1].split(",")[0]}" cy="{pts.split()[-1].split(",")[1]}" r="2.8" fill="{color}"/></svg>')


def kpi(label: str, value: str, delta: str = "", tone: str = "", series=None, note: str = ""):
    """tone: good | bad | warn | '' (neutral).  delta shown coloured by tone."""
    dcls = {"good": "g", "bad": "r"}.get(tone, "n")
    sp = spark(series, {"good": GREEN, "bad": RED, "warn": AMBER}.get(tone, NAVY2)) if series is not None else ""
    st.markdown(f'<div class="kpi {tone}"><div class="l">{html.escape(label)}</div><div class="v">{html.escape(value)}</div>'
                f'<div class="d {dcls}">{html.escape(delta)}</div>{sp}</div>', unsafe_allow_html=True)


def badge(text: str, kind: str | None = None) -> str:
    return f'<span class="badge b-{html.escape(kind or text)}">{html.escape(text)}</span>'


def finding_card(f) -> str:
    cit = "".join(f'<span class="cite">{html.escape(c)}</span>' for c in f.citations)
    act = f'<div class="act">&rarr; {html.escape(f.action)}</div>' if f.action else ""
    own = f" &middot; Owner: {html.escape(f.owner)}" if f.owner else ""
    return (f'<div class="finding {f.severity}"><div><span class="ti">{html.escape(f.title)}</span> {badge(f.severity)}</div>'
            f'<div style="margin-top:3px">{html.escape(f.detail)}</div>{act}<div class="meta">{html.escape(f.agent)}{own} {cit}</div></div>')


def style_fig(fig, height=340, title=""):
    fig.update_layout(template="cfo_navy", height=height, margin=dict(l=8, r=8, t=44 if title else 14, b=8),
                      title=dict(text=title, x=0.01, font=dict(size=14, color=NAVY)))
    return fig
