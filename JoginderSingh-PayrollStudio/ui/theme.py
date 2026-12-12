"""Visual theme: three colour themes (Light, Medium, Dark), CSS and small HTML helpers.

Everything is local: no web fonts, no CDN, no images from the internet. The
theme is applied in three layers:

1. Streamlit's own theme options (``theme.*``) are switched at runtime, so
   tables, inputs, menus and the sidebar follow the chosen theme natively.
2. A CSS layer (CSS variables per theme) styles the studio's own HTML: page
   banner, KPI cards, chips, tabs, expanders and buttons.
3. Plotly charts are recoloured on display (``themed_figure``). The chart
   builders in ``core.charts`` stay light; exports (HTML/PPT/PDF) are always light.

The chosen theme is remembered in the user's app_settings.json.
"""

from __future__ import annotations

import base64
import html
import re
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

import streamlit as st
from streamlit import config as _st_config

from core.config import load_app_settings, save_app_settings

# --------------------------------------------------------------- light constants
# Kept for pages that import them; they describe the Light theme.
NAVY = "#14213D"
TEAL = "#0F766E"
AMBER = "#D97706"
BG = "#F4F6FA"
CARD = "#FFFFFF"
GREEN = "#15803D"
RED = "#B91C1C"
MUTED = "#5B6B82"
BORDER = "#E2E8F0"

# mapping status -> (background, text, emoji, label); pastel chips read well on every theme
STATUS_STYLE: dict[str, tuple[str, str, str, str]] = {
    "template": ("#DCFCE7", "#166534", "🟢", "Template"),
    "auto": ("#DCFCE7", "#166534", "🟢", "Auto"),
    "suggested": ("#FEF3C7", "#92400E", "🟡", "Suggested - confirm"),
    "confirmed": ("#FEF9C3", "#713F12", "🟨", "Suggested - confirmed"),
    "manual": ("#DBEAFE", "#1E40AF", "🔵", "Manual"),
    "new": ("#EDE9FE", "#5B21B6", "🟣", "New field"),
    "missing": ("#F1F5F9", "#475569", "⚪", "Not in file"),
}


@dataclass(frozen=True)
class Theme:
    """One colour theme."""

    key: str
    label: str
    base: str                 # Streamlit base: "light" or "dark"
    bg: str                   # page background
    surface: str              # cards, inputs, charts
    surface2: str             # subtle fills (tab strip, table header)
    text: str
    muted: str
    border: str
    primary: str
    primary2: str             # second stop of the primary gradient
    on_primary: str           # text on primary buttons
    accent: str
    side_bg: str
    side_surface: str
    side_text: str
    side_muted: str
    side_primary: str
    side_border: str
    hero: str                 # CSS background of the page banner
    hero_sub: str
    hero_step: str
    glow: str                 # soft highlight colour in the banner
    shadow: str
    shadow_hover: str
    chart: dict[str, str] = field(default_factory=dict)  # light chart colour -> themed colour


LIGHT = Theme(
    key="light", label="☀️ Light", base="light",
    bg="#F4F6FA", surface="#FFFFFF", surface2="#EEF2F7", text="#14213D", muted="#5B6B82",
    border="#E2E8F0", primary="#0F766E", primary2="#0E9384", on_primary="#FFFFFF", accent="#D97706",
    side_bg="#14213D", side_surface="#1E3058", side_text="#E2E8F0", side_muted="#94A3B8",
    side_primary="#2DD4BF", side_border="#2A3D66",
    hero="linear-gradient(120deg,#14213D 0%,#1D3461 55%,#0F766E 100%)",
    hero_sub="#CBD5E1", hero_step="#5EEAD4", glow="rgba(45,212,191,.28)",
    shadow="0 1px 2px rgba(20,33,61,.05), 0 6px 18px rgba(20,33,61,.06)",
    shadow_hover="0 2px 4px rgba(20,33,61,.06), 0 12px 28px rgba(20,33,61,.12)",
)

# Medium ("Indigo"): a mid-tone between Light and Dark. Soft lavender-grey page,
# deep indigo sidebar, indigo-to-violet accents and a rose highlight that echoes
# the Artemis logo. Charts keep the validated light palette on a near-white panel.
MEDIUM = Theme(
    key="medium", label="🌗 Medium", base="light",
    bg="#E6E9F4", surface="#F8F9FE", surface2="#DCE0F0", text="#1E1B4B", muted="#555A80",
    border="#CDD2E8", primary="#4F46E5", primary2="#7C3AED", on_primary="#FFFFFF", accent="#E11D48",
    side_bg="#1E1B4B", side_surface="#2E2A6E", side_text="#E0E7FF", side_muted="#A5B4FC",
    side_primary="#C4B5FD", side_border="#3A3590",
    hero="linear-gradient(120deg,#1E1B4B 0%,#3730A3 50%,#7C3AED 85%,#BE185D 120%)",
    hero_sub="#E0E7FF", hero_step="#FBCFE8", glow="rgba(244,114,182,.35)",
    shadow="0 1px 2px rgba(30,27,75,.06), 0 6px 18px rgba(30,27,75,.09)",
    shadow_hover="0 2px 4px rgba(30,27,75,.08), 0 12px 28px rgba(30,27,75,.16)",
    chart={"#FFFFFF": "#F8F9FE", "#F5F7FA": "#E6E9F4", "#1E293B": "#1E1B4B", "#E2E8F0": "#DCE0F0"},
)

# Dark: deep navy with teal accent. Chart series min OKLab dE x100:
# normal 21.0, protan 14.1, deutan 17.9, tritan 13.0.
DARK = Theme(
    key="dark", label="🌙 Dark", base="dark",
    bg="#0B1220", surface="#131C2E", surface2="#0F1727", text="#E2E8F0", muted="#94A3B8",
    border="#23304A", primary="#14B8A6", primary2="#2DD4BF", on_primary="#042F2B", accent="#F59E0B",
    side_bg="#070C17", side_surface="#131C2E", side_text="#CBD5E1", side_muted="#7D8BA1",
    side_primary="#2DD4BF", side_border="#1A2438",
    hero="linear-gradient(120deg,#0F172A 0%,#1E293B 50%,#115E59 100%)",
    hero_sub="#A8B5C8", hero_step="#5EEAD4", glow="rgba(45,212,191,.20)",
    shadow="0 1px 2px rgba(0,0,0,.35), 0 6px 18px rgba(0,0,0,.30)",
    shadow_hover="0 2px 4px rgba(0,0,0,.40), 0 12px 28px rgba(0,0,0,.45)",
    chart={
        "#14213D": "#BFDBFE", "#0F766E": "#14B8A6", "#D97706": "#F59E0B", "#7C3AED": "#9D6CF7",
        "#94A3B8": "#5B6B82", "#FFFFFF": "#131C2E", "#1E293B": "#E2E8F0", "#64748B": "#94A3B8",
        "#E2E8F0": "#26334A", "#CBD5E1": "#3A4862", "#F5F7FA": "#0B1220",
        "#FEF3C7": "#3D2E12", "#F59E0B": "#F59E0B", "#92400E": "#FDE68A", "#B91C1C": "#F87171",
    },
)

THEMES: dict[str, Theme] = {t.key: t for t in (LIGHT, MEDIUM, DARK)}
DEFAULT_THEME = "light"
_KEY = "ui_theme"


# ------------------------------------------------------------------ selection

def current_theme() -> Theme:
    """The theme chosen in this session (seeded from the saved setting)."""
    key = st.session_state.get(_KEY)
    if key not in THEMES:
        key = load_app_settings().get("theme", DEFAULT_THEME)
        key = key if key in THEMES else DEFAULT_THEME
        st.session_state[_KEY] = key
    return THEMES[key]


def _save_choice() -> None:
    key = st.session_state.get(_KEY)
    if key in THEMES:
        settings = load_app_settings()
        if settings.get("theme") != key:
            settings["theme"] = key
            save_app_settings(settings)


def theme_chosen() -> bool:
    """True once the user has picked a theme (it is then remembered)."""
    return load_app_settings().get("theme") in THEMES


def theme_picker() -> None:
    """Theme switch (Light / Medium / Dark), remembered between sessions."""
    current_theme()
    st.segmented_control("🎨 Theme", list(THEMES), key=_KEY, required=True, label_visibility="collapsed",
                         format_func=lambda k: THEMES[k].label, on_change=_save_choice)


def version_badge() -> str:
    """Small pill with the program version, shown in the top-right corner of every page."""
    from core import __version__

    return (f'<span class="studio-version" title="Payroll Studio version {html.escape(__version__)}. '
            f'Always use the latest version shared by your administrator.">'
            f'Version {html.escape(__version__)}</span>')


def _manual_pdf() -> bytes:
    from exports.user_manual import manual_pdf  # imported on click only, so pages open fast

    return manual_pdf()


def manual_button() -> None:
    """'User manual' button: downloads the PDF guide with a worked example (built on this computer)."""
    from core import __version__

    st.download_button("User manual", data=_manual_pdf, file_name=f"Payroll Studio User Manual v{__version__}.pdf",
                       mime="application/pdf", on_click="ignore", icon=":material/menu_book:", type="secondary",
                       key="studio_manual",
                       help="Step-by-step guide with a small example from input files to reports (PDF).")


def top_bar() -> None:
    """Bar above every page.

    First row: product name on the left, User manual button at the far right.
    Second row: theme switch and version on the right. Until a theme has been chosen once,
    a short welcome note on the left of that row asks the user to pick one.
    """
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                      key="studio_toprow"):
        st.markdown('<div class="studio-topbar">Artemis Cardiac Care &nbsp;›&nbsp; '
                    '<b>Payroll Consolidation &amp; Analytics Studio</b></div>',
                    unsafe_allow_html=True, width="content")
        with st.container(horizontal=True, vertical_alignment="center", width="content", key="studio_manual_box"):
            manual_button()
    with st.container(horizontal=True, horizontal_alignment="distribute", vertical_alignment="center",
                      key="studio_topbar"):
        if not theme_chosen():
            st.markdown('<div class="studio-welcome">👋 <b>Welcome!</b> Choose a colour theme here '
                        '<span class="studio-arrow">➜</span> before you start. You can change it any time.</div>',
                        unsafe_allow_html=True, width="content")
        with st.container(horizontal=True, vertical_alignment="center", gap="small", width="content",
                          key="studio_theme_box"):
            st.markdown('<div class="studio-theme-lbl">🎨 Theme</div>', unsafe_allow_html=True, width="content")
            theme_picker()
            st.markdown(version_badge(), unsafe_allow_html=True, width="content")


# ----------------------------------------------------------------------- logo

_LOGO_FILE = Path(__file__).resolve().parent / "assets" / "artemis_logo.png"


@lru_cache(maxsize=1)
def _logo_data_uri() -> str:
    """The logo embedded as a data URI (no file server, no internet)."""
    try:
        return "data:image/png;base64," + base64.b64encode(_LOGO_FILE.read_bytes()).decode("ascii")
    except OSError:
        return ""


# --------------------------------------------------------- Streamlit theme

def _native_options(t: Theme) -> dict[str, object]:
    return {
        "theme.base": t.base,
        "theme.primaryColor": t.primary,
        "theme.backgroundColor": t.bg,
        "theme.secondaryBackgroundColor": t.surface2 if t.base == "dark" else t.surface,
        "theme.textColor": t.text,
        "theme.borderColor": t.border,
        "theme.linkColor": t.primary,
        "theme.dataframeBorderColor": t.border,
        "theme.dataframeHeaderBackgroundColor": t.surface2,
        "theme.sidebar.backgroundColor": t.side_bg,
        "theme.sidebar.secondaryBackgroundColor": t.side_surface,
        "theme.sidebar.textColor": t.side_text,
        "theme.sidebar.primaryColor": t.side_primary,
        "theme.sidebar.borderColor": t.side_border,
        "theme.sidebar.linkColor": t.side_primary,
    }


def _apply_native(t: Theme) -> bool:
    """Switch Streamlit's own theme options; True when something changed."""
    changed = False
    for name, value in _native_options(t).items():
        try:
            if _st_config.get_option(name) != value:
                _st_config.set_option(name, value)
                changed = True
        except Exception:  # noqa: BLE001 - an older Streamlit without the option: CSS still applies
            continue
    return changed


# ------------------------------------------------------------------------ CSS

def _css(t: Theme) -> str:
    logo = _logo_data_uri()
    return f"""
<style>
:root {{
  --st-bg:{t.bg}; --st-surface:{t.surface}; --st-surface2:{t.surface2}; --st-text:{t.text};
  --st-muted:{t.muted}; --st-border:{t.border}; --st-primary:{t.primary}; --st-primary2:{t.primary2};
  --st-on-primary:{t.on_primary}; --st-accent:{t.accent}; --st-shadow:{t.shadow};
  --st-shadow-hover:{t.shadow_hover}; --st-side-text:{t.side_text}; --st-side-muted:{t.side_muted};
  --st-side-primary:{t.side_primary}; --st-side-surface:{t.side_surface}; --st-side-border:{t.side_border};
}}
.stApp {{ background:var(--st-bg); }}
/* Streamlit's top strip: no height, background or line, so it never covers or cuts page text when scrolling.
   Its buttons (open the sidebar again) stay visible and clickable. */
header[data-testid="stHeader"] {{ background:transparent !important; border:0 !important; box-shadow:none !important;
  height:0 !important; min-height:0 !important; overflow:visible; pointer-events:none; }}
header[data-testid="stHeader"] * {{ pointer-events:auto; }}
[data-testid="stExpandSidebarButton"] {{ position:fixed !important; top:14px; left:14px; z-index:999999;
  background:{t.side_bg}; color:#fff !important; border-radius:8px; width:34px; height:34px;
  display:flex; align-items:center; justify-content:center; box-shadow:0 4px 12px rgba(0,0,0,.18); }}
[data-testid="stExpandSidebarButton"] * {{ color:#fff !important; }}
[data-testid="stDecoration"] {{ display:none !important; }}
.block-container {{ padding-top:2.2rem; padding-bottom:3rem; max-width:1500px; }}
h1, h2, h3, h4 {{ color:var(--st-text); letter-spacing:-.015em; }}
h3 {{ font-weight:650; }}
::-webkit-scrollbar {{ width:10px; height:10px; }}
::-webkit-scrollbar-thumb {{ background:var(--st-border); border-radius:8px; border:2px solid var(--st-bg); }}
::-webkit-scrollbar-track {{ background:transparent; }}

/* ---------- sidebar */
section[data-testid="stSidebar"] {{ border-right:1px solid var(--st-side-border); }}
section[data-testid="stSidebar"] [data-testid="stSidebarHeader"] {{ margin-bottom:0; position:relative; z-index:5; }}
/* the « (hide sidebar) button sits on the brand block's corner: keep it above the block, always visible */
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] {{ position:relative; z-index:6;
  display:flex !important; visibility:visible !important; opacity:1 !important; }}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button {{
  background:rgba(255,255,255,.14); border:1px solid rgba(255,255,255,.25); border-radius:8px;
  color:#fff !important; }}
section[data-testid="stSidebar"] [data-testid="stSidebarCollapseButton"] button:hover {{
  background:rgba(255,255,255,.28); }}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"] {{ z-index:1; }}
section[data-testid="stSidebar"] [data-testid="stSidebarNav"]::before {{
  content:"Payroll Studio\\A Consolidation & analytics"; white-space:pre; display:block;
  margin:-2.6rem .8rem 1.1rem .8rem; padding:.9rem .7rem .9rem 4.9rem; min-height:4.6rem;
  border-radius:14px; line-height:1.4; font-weight:700; font-size:.86rem; color:#fff;
  background:url("{logo}") no-repeat .7rem 50% / 3.7rem 3.7rem,
             linear-gradient(135deg,{t.side_surface} 0%,{t.side_primary}40 160%);
  border:1px solid var(--st-side-border); box-shadow:0 6px 18px rgba(0,0,0,.18);
  display:flex; align-items:center; }}
section[data-testid="stSidebar"] [data-testid="stNavSectionHeader"] {{
  color:var(--st-side-muted) !important; text-transform:uppercase; letter-spacing:.08em; font-size:.72rem; }}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"] {{
  border-radius:9px; margin:1px 6px; transition:background .15s ease; }}
section[data-testid="stSidebar"] a[data-testid="stSidebarNavLink"]:hover {{ background:var(--st-side-surface); }}
section[data-testid="stSidebar"] a[aria-current="page"] {{
  background:linear-gradient(90deg,{t.side_primary}33,{t.side_primary}12) !important;
  box-shadow:inset 3px 0 0 var(--st-side-primary); }}
section[data-testid="stSidebar"] div[data-testid="stExpander"] details {{
  background:var(--st-side-surface); border:1px solid var(--st-side-border); border-radius:10px; }}
.studio-side-meta {{ font-size:.74rem; color:var(--st-side-muted); margin:.2rem 0 .4rem 0; }}
.studio-side-meta b {{ color:var(--st-side-text); font-weight:600; }}

/* ---------- top bar */
.studio-topbar {{ color:var(--st-muted); font-size:.85rem; }}
.studio-topbar b {{ color:var(--st-text); font-weight:650; }}
.studio-welcome {{ display:inline-block; padding:8px 14px; border-radius:12px; font-size:.9rem; color:var(--st-text);
  background:var(--st-surface); border:1px solid var(--st-primary); box-shadow:0 0 0 4px {t.primary}22;
  animation:studioPulse 2.2s ease-in-out infinite; }}
@keyframes studioPulse {{ 0%,100% {{ box-shadow:0 0 0 3px {t.primary}22; }} 50% {{ box-shadow:0 0 0 7px {t.primary}14; }} }}
.studio-theme-lbl {{ font-weight:650; font-size:.88rem; color:var(--st-text); white-space:nowrap; }}
.studio-version {{ display:inline-block; padding:5px 12px; border-radius:999px; font-size:.8rem; font-weight:700;
  white-space:nowrap; color:var(--st-on-primary); letter-spacing:.02em; cursor:default;
  background:linear-gradient(135deg,var(--st-primary),var(--st-primary2)); box-shadow:var(--st-shadow); }}
.studio-arrow {{ color:var(--st-primary); font-weight:700; }}
.st-key-studio_toprow {{ flex-wrap:wrap; row-gap:.4rem; }}
.st-key-studio_toprow [data-testid="stMarkdownContainer"],
.st-key-studio_topbar [data-testid="stMarkdownContainer"] {{ margin-bottom:0 !important; }}
.st-key-studio_manual_box, div:has(> .st-key-studio_manual_box) {{ margin-left:auto; flex-shrink:0; }}
.st-key-studio_manual button {{ border-radius:999px; font-weight:650; border:1px solid var(--st-primary);
  color:var(--st-primary); background:var(--st-surface); padding:4px 16px; min-height:2.1rem; }}
.st-key-studio_manual button:hover {{ background:var(--st-primary); color:var(--st-on-primary); }}
.st-key-studio_topbar {{ flex-wrap:wrap; row-gap:.5rem; margin-bottom:.4rem; }}
.st-key-studio_theme_box, div:has(> .st-key-studio_theme_box) {{ margin-left:auto; flex-shrink:0; }}
.st-key-studio_theme_box {{ flex-wrap:nowrap !important; }}

/* ---------- page banner */
.studio-hero {{ position:relative; overflow:hidden; background:{t.hero}; color:#fff; border-radius:16px;
  padding:22px 28px; margin-bottom:20px; box-shadow:var(--st-shadow); }}
.studio-hero::before {{ content:""; position:absolute; right:-60px; top:-80px; width:260px; height:260px;
  border-radius:50%; background:radial-gradient(circle,{t.glow} 0%,transparent 70%); }}
.studio-hero::after {{ content:""; position:absolute; right:140px; bottom:-90px; width:180px; height:180px;
  border-radius:50%; background:radial-gradient(circle,rgba(255,255,255,.10) 0%,transparent 70%); }}
.studio-hero h1 {{ color:#fff !important; font-size:1.6rem; margin:0; padding:0; position:relative; }}
.studio-hero p {{ color:{t.hero_sub}; margin:6px 0 0 0; font-size:.95rem; position:relative; max-width:70rem; }}
.studio-step {{ display:inline-block; color:{t.hero_step}; font-weight:700; font-size:.72rem; text-transform:uppercase;
  letter-spacing:.09em; padding:3px 10px; border-radius:999px; background:rgba(255,255,255,.10);
  border:1px solid rgba(255,255,255,.16); margin-bottom:8px; position:relative; }}

/* ---------- cards */
.studio-card {{ position:relative; overflow:hidden; background:var(--st-surface); border:1px solid var(--st-border);
  border-radius:14px; padding:14px 16px 13px 18px; box-shadow:var(--st-shadow); height:100%;
  transition:transform .15s ease, box-shadow .15s ease; }}
.studio-card::before {{ content:""; position:absolute; left:0; top:0; bottom:0; width:4px;
  background:linear-gradient(180deg,var(--st-primary),var(--st-primary2)); }}
.studio-card:hover {{ transform:translateY(-2px); box-shadow:var(--st-shadow-hover); }}
.studio-card .lbl {{ color:var(--st-muted); font-size:.74rem; font-weight:600; text-transform:uppercase; letter-spacing:.06em; }}
.studio-card .val {{ color:var(--st-text); font-size:clamp(1.05rem, 1.55vw, 1.6rem); font-weight:750; line-height:1.3;
  white-space:nowrap; overflow:hidden; text-overflow:ellipsis; margin-top:2px; }}
.studio-card .sub {{ color:var(--st-muted); font-size:.8rem; }}
.studio-insights ul {{ margin:6px 0 0 0; padding-left:1.1rem; color:var(--st-text); }}
.studio-insights li {{ margin:3px 0; font-size:.93rem; }}
.studio-chip {{ display:inline-block; padding:2px 10px; border-radius:999px; font-size:.78rem; font-weight:500;
  margin:2px 4px 2px 0; border:1px solid rgba(0,0,0,.06); }}
.studio-muted {{ color:var(--st-muted); font-size:.8rem; }}

/* ---------- streamlit widgets */
div[data-testid="stExpander"] details {{ background:var(--st-surface); border:1px solid var(--st-border);
  border-radius:12px; box-shadow:var(--st-shadow); }}
div[data-testid="stExpander"] summary:hover {{ color:var(--st-primary); }}
div[data-testid="stMetric"] {{ background:var(--st-surface); border:1px solid var(--st-border); border-radius:14px;
  padding:12px 16px; box-shadow:var(--st-shadow); }}
div[data-testid="stPlotlyChart"] {{ background:var(--st-surface); border:1px solid var(--st-border); border-radius:14px;
  box-shadow:var(--st-shadow); padding:4px; }}
/* Tables: no clipping (the toolbar sits just above the table), toolbar always visible at the top-right */
div[data-testid="stDataFrame"], div[data-testid="stDataEditor"] {{ border-radius:12px; box-shadow:var(--st-shadow);
  margin-top:2.6rem; }}
div[data-testid="stDataFrame"] > div[data-testid="stElementToolbar"],
div[data-testid="stDataEditor"] > div[data-testid="stElementToolbar"] {{
  opacity:1 !important; top:-2.55rem !important; right:0; background:var(--st-surface);
  border:1px solid var(--st-border); border-radius:10px; box-shadow:var(--st-shadow); padding:0 2px; }}
div[data-testid="stElementToolbar"] button:hover {{ color:var(--st-primary); }}
div[data-testid="stForm"] {{ background:var(--st-surface); border:1px solid var(--st-border); border-radius:14px; }}
section[data-testid="stSidebar"] div[data-testid="stForm"] {{ background:transparent; border-color:var(--st-side-border); }}
div[data-testid="stAlert"] {{ border-radius:12px; }}
div[data-testid="stFileUploaderDropzone"] {{ border:2px dashed var(--st-border); border-radius:14px;
  background:var(--st-surface); transition:border-color .15s ease; }}
div[data-testid="stFileUploaderDropzone"]:hover {{ border-color:var(--st-primary); }}

/* buttons */
.stButton > button, .stDownloadButton > button, .stFormSubmitButton > button {{
  font-weight:600; transition:transform .12s ease, box-shadow .12s ease, filter .12s ease; }}
.stButton > button:hover, .stDownloadButton > button:hover, .stFormSubmitButton > button:hover {{
  transform:translateY(-1px); box-shadow:var(--st-shadow); }}
button[kind="primary"], button[data-testid="stBaseButton-primary"],
button[kind="primaryFormSubmit"], button[data-testid="stBaseButton-primaryFormSubmit"] {{
  background:linear-gradient(135deg,var(--st-primary) 0%,var(--st-primary2) 100%) !important;
  color:var(--st-on-primary) !important; border:0 !important; }}
button[kind="primary"] *, button[data-testid="stBaseButton-primary"] *,
button[data-testid="stBaseButton-primaryFormSubmit"] * {{ color:var(--st-on-primary) !important; }}
button[kind="primary"]:hover, button[data-testid="stBaseButton-primary"]:hover {{ filter:brightness(1.06); }}
button[kind="primary"]:disabled, button[data-testid="stBaseButton-primary"]:disabled {{ filter:grayscale(.5) opacity(.55); }}

/* tabs as pills */
div[data-testid="stTabs"] [role="tablist"], div[data-baseweb="tab-list"] {{
  gap:4px; background:var(--st-surface2); padding:4px; border-radius:12px; border:1px solid var(--st-border);
  width:fit-content; max-width:100%; overflow-x:auto; }}
div[data-testid="stTab"], button[data-baseweb="tab"] {{
  border-radius:9px !important; padding:6px 14px !important; height:auto !important; border-bottom:0 !important; }}
div[data-testid="stTab"][aria-selected="true"], button[data-baseweb="tab"][aria-selected="true"] {{
  background:var(--st-surface); box-shadow:var(--st-shadow); }}
div[data-testid="stTab"][aria-selected="true"] p {{ color:var(--st-primary); font-weight:650; }}
div[data-baseweb="tab-highlight"], div[data-baseweb="tab-border"] {{ display:none; }}
</style>
"""


def apply_theme() -> None:
    """Apply the session's theme (call once per run, right after set_page_config)."""
    t = current_theme()
    if _apply_native(t):
        st.rerun()  # the browser receives the new Streamlit theme on the next run
    st.markdown(_css(t), unsafe_allow_html=True)


# --------------------------------------------------------------------- charts

_HEX = re.compile(r"#[0-9A-Fa-f]{6}\b")


def themed_figure(fig):
    """A copy of a Plotly figure recoloured for the current theme (the original stays light)."""
    t = current_theme()
    if not t.chart:
        return fig
    import plotly.io as pio

    cmap = {k.upper(): v for k, v in t.chart.items()}
    raw = _HEX.sub(lambda m: cmap.get(m.group(0).upper(), m.group(0)), fig.to_json())
    out = pio.from_json(raw, skip_invalid=True)
    out.update_layout(title_font_color=t.text, font_color=t.text, legend_font_color=t.text,
                      paper_bgcolor=t.surface, plot_bgcolor=t.surface)
    for tr in out.data:  # heatmap cell labels: let Plotly pick a readable colour per cell
        if tr.type == "heatmap" and getattr(tr, "texttemplate", None):
            tr.textfont.color = None
    return out


# -------------------------------------------------------------------- helpers

def hero(title: str, subtitle: str, step: str = "") -> None:
    """Page header banner."""
    step_html = f'<div class="studio-step">{html.escape(step)}</div>' if step else ""
    st.markdown(
        f'<div class="studio-hero">{step_html}<h1>{html.escape(title)}</h1>'
        f"<p>{html.escape(subtitle)}</p></div>",
        unsafe_allow_html=True,
    )


def card(label: str, value: str, sub: str = "") -> str:
    """HTML for a KPI card."""
    return (
        f'<div class="studio-card"><div class="lbl">{html.escape(label)}</div>'
        f'<div class="val">{html.escape(value)}</div><div class="sub">{html.escape(sub)}</div></div>'
    )


def cards(items: list[tuple[str, str, str]]) -> None:
    """Render a row of KPI cards."""
    cols = st.columns(len(items))
    for col, (lbl, val, sub) in zip(cols, items):
        col.markdown(card(lbl, val, sub), unsafe_allow_html=True)


def status_chip(status: str) -> str:
    """HTML chip for a mapping status."""
    bg, fg, emoji, label = STATUS_STYLE[status]
    return f'<span class="studio-chip" style="background:{bg};color:{fg}">{emoji} {html.escape(label)}</span>'


def legend() -> None:
    """Colour legend for mapping statuses."""
    st.markdown(
        "".join(status_chip(s) for s in ("auto", "suggested", "confirmed", "manual", "new", "missing")),
        unsafe_allow_html=True,
    )


__all__ = [
    "AMBER", "BG", "BORDER", "CARD", "DARK", "GREEN", "LIGHT", "MEDIUM", "MUTED", "NAVY", "RED", "STATUS_STYLE",
    "TEAL", "THEMES", "Theme", "apply_theme", "card", "cards", "current_theme", "hero", "legend", "status_chip",
    "theme_chosen", "theme_picker", "themed_figure", "top_bar",
]
