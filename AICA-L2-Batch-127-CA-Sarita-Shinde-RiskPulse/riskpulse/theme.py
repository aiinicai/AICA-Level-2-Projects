"""Look and feel: a blue and teal palette, the heat-map and pulse banner (risk in, control out), and the CSS for the app.

The banner is one SVG built here: the risk heat map with a pulse line, red dots coming in (risk) and teal dots going out (control).
The main app shows it inside the page and the pocket app uses the same file (pwa/hero.svg), so the two always match. It is decorative.
No fonts, images or scripts are loaded from the internet.
"""
NAVY, OCEAN, TEAL, AQUA, MINT = "#0B1F3A", "#0F4C81", "#0E9AA7", "#5EEAD4", "#D8F3EE"
INK, MUTE, LINE, BG = "#0B1F3A", "#52667A", "#D5E6EC", "#F2F8FA"
RISK = {"Low": "#14A38B", "Medium": "#E5A823", "High": "#EE7B30", "Critical": "#D6293E"}
RED = "#FF5A67"

RATING_TXT = {"Low": "#FFFFFF", "Medium": "#3B2A00", "High": "#FFFFFF", "Critical": "#FFFFFF"}
DEPTH_STYLE = {"Baseline": ("#E3F0FA", "#2B6CA3"), "Standard": ("#CFE3F7", "#0F4C81"), "Deep": ("#0F4C81", "#FFFFFF")}


def rating_summary_html(reg) -> str:
    """Four coloured cards: how many risks are Critical, High, Medium and Low."""
    counts = reg.rating.value_counts()
    cards = "".join(f'<div class="rpsum" style="--c:{RISK[r]}"><b>{int(counts.get(r, 0))}</b><span>{r}</span></div>' for r in ("Critical", "High", "Medium", "Low"))
    return f'<div class="rpsums">{cards}</div>'


def register_html(reg) -> str:
    """The risk register as a colour-coded table: ID badge, rating pill, score bar, depth badge."""
    import html
    esc = lambda x: html.escape(str(x))
    rows = []
    for r in reg.itertuples():
        c = RISK.get(r.rating, "#999999")
        d_bg, d_fg = DEPTH_STYLE.get(r.depth_name, ("#EEEEEE", "#333333"))
        lt = r.last_tested.strftime("%d %b %Y") if r.last_tested == r.last_tested else ""
        rows.append(f'<tr style="--c:{c}"><td><span class="rpid">{esc(r.risk_id)}</span></td><td class="rpdesc">{esc(r.risk)}</td><td class="rpown">{esc(r.owner)}</td>'
                    f'<td><span class="rpn">{int(r.likelihood)}</span></td><td><span class="rpn">{int(r.impact)}</span></td>'
                    f'<td><div class="rpbar"><div class="trk"><i style="width:{min(100, r.score / 25 * 100):.0f}%"></i></div><b>{int(r.score)}</b></div></td>'
                    f'<td><span class="rppill" style="color:{RATING_TXT.get(r.rating, "#fff")}">{esc(r.rating)}</span></td>'
                    f'<td><span class="rpdep" style="background:{d_bg};color:{d_fg}">{esc(r.depth_name)}</span></td><td>{esc(r.frequency)}</td><td>{lt}</td></tr>')
    head = "".join(f"<th>{h}</th>" for h in ["Risk", "Description", "Owner", "L", "I", "Score", "Rating", "Depth", "Testing", "Last tested"])
    return f'<div class="rpwrap"><table class="rpreg"><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table></div>'


def hero_svg() -> str:
    """The banner: the RiskPulse heat map with a pulse line through it. Red dots come in from the left (risk in) and
    teal dots go out to the right (control out). Decorative; no real data is shown."""
    W, H, cell, gap, x0, y0 = 1000, 240, 34, 4, 547, 27

    def cx(i):
        return x0 + (i - 1) * (cell + gap) + cell / 2

    def cy(l):
        return y0 + (5 - l) * (cell + gap) + cell / 2
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" preserveAspectRatio="xMidYMid slice" role="img" '
         'aria-label="Risk heat map with a pulse line: risk comes in from the left and control goes out to the right">',
         '<defs><linearGradient id="bg" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="#0B1F3A"/><stop offset="0.55" stop-color="#0F4C81"/><stop offset="1" stop-color="#0E8F9C"/></linearGradient>'
         '<radialGradient id="halo" cx="0.5" cy="0.5" r="0.5"><stop offset="0" stop-color="#5EEAD4" stop-opacity="0.38"/><stop offset="1" stop-color="#5EEAD4" stop-opacity="0"/></radialGradient>'
         '<filter id="glow" x="-200%" y="-200%" width="500%" height="500%"><feGaussianBlur stdDeviation="2.6" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>'
         '<marker id="arw" markerWidth="8" markerHeight="8" refX="6" refY="4" orient="auto"><path d="M0,0 L8,4 L0,8 z" fill="#EAF6F8"/></marker></defs>',
         f'<rect width="{W}" height="{H}" fill="url(#bg)"/>', '<circle cx="640" cy="120" r="190" fill="url(#halo)"/>']
    for l in range(1, 6):                                    # the 5 x 5 heat map, shaded in teal
        for i in range(1, 6):
            op = 0.08 + 0.70 * ((l * i) / 25) ** 1.35
            s.append(f'<rect x="{x0 + (i - 1) * (cell + gap)}" y="{y0 + (5 - l) * (cell + gap)}" width="{cell}" height="{cell}" rx="6" '
                     f'fill="#0E9AA7" fill-opacity="{op:.2f}" stroke="#EAF6F8" stroke-opacity="0.18" stroke-width="1"/>')
    for (i0, l0), (i1, l1) in [((3, 2), (3, 4)), ((4, 3), (4, 5)), ((5, 2), (5, 4)), ((2, 1), (2, 3))]:   # risks moving up
        s.append(f'<circle cx="{cx(i0):.0f}" cy="{cy(l0):.0f}" r="7" fill="none" stroke="#EAF6F8" stroke-opacity="0.55" stroke-width="1.4" stroke-dasharray="3 3"/>')
        s.append(f'<line x1="{cx(i0):.0f}" y1="{cy(l0) - 9:.0f}" x2="{cx(i1):.0f}" y2="{cy(l1) + 11:.0f}" stroke="#EAF6F8" stroke-width="1.6" marker-end="url(#arw)" opacity="0.85"/>')
        s.append(f'<circle cx="{cx(i1):.0f}" cy="{cy(l1):.0f}" r="8.5" fill="#EAF6F8" filter="url(#glow)"/><circle cx="{cx(i1):.0f}" cy="{cy(l1):.0f}" r="3.4" fill="#0E9AA7"/>')
    for i, l in [(1, 2), (2, 4), (3, 1), (1, 4), (4, 1)]:
        s.append(f'<circle cx="{cx(i):.0f}" cy="{cy(l):.0f}" r="5.5" fill="#5EEAD4" fill-opacity="0.85"/>')
    pulse = "M0 120 L596 120 L606 120 L616 96 L628 146 L640 64 L652 134 L662 120 L1000 120"
    s.append(f'<path d="{pulse}" fill="none" stroke="#5EEAD4" stroke-width="7" stroke-linecap="round" stroke-linejoin="round" opacity="0.28" filter="url(#glow)"/>')
    s.append(f'<path d="{pulse}" fill="none" stroke="#5EEAD4" stroke-width="2.6" stroke-linecap="round" stroke-linejoin="round" opacity="0.9"/>')

    def stream(color, start_x, length, dur, begins):
        for b in begins:
            for j, (r, op) in enumerate(((5.4, 1.0), (3.9, 0.55), (2.7, 0.3))):
                d = f"{b + j * 0.13:.2f}s"
                s.append(f'<circle cx="{start_x}" cy="120" r="{r}" fill="{color}" filter="url(#glow)" opacity="0" class="mv">'
                         f'<animateMotion dur="{dur}s" begin="{d}" repeatCount="indefinite" path="M0 0 L{length} 0"/>'
                         f'<animate attributeName="opacity" values="0;{op};{op};0" keyTimes="0;0.1;0.85;1" dur="{dur}s" begin="{d}" repeatCount="indefinite"/></circle>')
    stream(RED, 0, 547, 5.4, (0.0, 1.8, 3.6))              # risk coming in
    stream(AQUA, 733, 267, 3.4, (1.2, 2.9, 4.6))           # control going out
    s.append('<text x="480" y="104" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#FF8A93" letter-spacing="1.5">RISK IN</text>')
    s.append('<text x="868" y="104" text-anchor="middle" font-family="Segoe UI, Arial, sans-serif" font-size="13" font-weight="700" fill="#5EEAD4" letter-spacing="1.5">CONTROL OUT</text>')
    s.append("<style>@media (prefers-reduced-motion: reduce){.mv{display:none}}</style></svg>")
    return "".join(s)


def hero_html(title="RiskPulse", subtitle="Risk-directed forensic analytics", kpis=None, height=236) -> str:
    """The banner for the main app: the animated heat map and pulse, with the title."""
    return f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;height:100%;background:transparent;font-family:"Segoe UI",system-ui,-apple-system,Roboto,Arial,sans-serif}}
.hero{{position:relative;height:{height - 4}px;border-radius:18px;overflow:hidden;box-shadow:0 8px 24px rgba(11,31,58,.22)}}
.hero svg{{position:absolute;inset:0;width:100%;height:100%}}
.shade{{position:absolute;inset:0;background:linear-gradient(90deg,rgba(11,31,58,.9) 0%,rgba(11,31,58,.6) 40%,rgba(11,31,58,0) 62%)}}
.txt{{position:absolute;left:30px;top:24px;color:#fff;max-width:40%}}
.txt h1{{margin:0;font-size:40px;letter-spacing:.4px;font-weight:700}}
.txt h1 i{{font-style:normal;color:#5EEAD4}}
.txt p{{margin:6px 0 0;font-size:15px;opacity:.92;line-height:1.35}}
.legend{{margin-top:14px;font-size:13px;display:flex;gap:18px;flex-wrap:wrap}}
.legend span:before{{content:"";display:inline-block;width:10px;height:10px;border-radius:50%;margin-right:7px;vertical-align:-1px}}
.l1:before{{background:#FF5A67}}.l2:before{{background:#5EEAD4}}
@media (max-width:700px){{.txt h1{{font-size:28px}}.txt p{{font-size:12px}}.txt{{max-width:70%}}}}
</style></head><body><div class="hero">{hero_svg()}<div class="shade"></div>
<div class="txt"><h1>Risk<i>Pulse</i></h1><p>{subtitle}.<br>The register sets the depth.<br>The evidence updates the register.</p>
<div class="legend"><span class="l1">Risk coming in</span><span class="l2">Control going out</span></div></div></div></body></html>"""


CSS = f"""
<style>
.block-container{{padding-top:1rem;max-width:1280px}}
h1,h2,h3,h4{{color:{INK};letter-spacing:.1px}}
[data-testid="stSidebar"]{{background:linear-gradient(180deg,#EAF6F8 0%,#F7FBFC 60%)}}
.rp-brand{{background:linear-gradient(120deg,{NAVY} 0%,{OCEAN} 60%,#0E8F9C 100%);color:#fff;border-radius:14px;padding:14px 16px;margin:2px 0 10px;box-shadow:0 6px 16px rgba(11,31,58,.18)}}
.rp-brand b{{font-size:20px}}.rp-brand b i{{font-style:normal;color:{AQUA}}}.rp-brand span{{display:block;font-size:11.5px;opacity:.88;margin-top:2px}}
.rp-loop{{display:flex;gap:6px;flex-wrap:wrap;margin:8px 0 12px}}
.rp-chip{{padding:8px 15px;border-radius:999px;font-size:15px;font-weight:700;letter-spacing:.2px}}
.rp-done{{background:linear-gradient(90deg,{TEAL},#14A38B);color:#fff;box-shadow:0 2px 6px rgba(14,154,167,.35)}}
.rp-now{{background:linear-gradient(90deg,{NAVY},{OCEAN});color:#fff;box-shadow:0 2px 8px rgba(15,76,129,.4)}}
.rp-todo{{background:#E3EEF2;color:#5B7184}}
[data-testid="stMetric"]{{background:#fff;border:1px solid {LINE};border-left:5px solid {TEAL};border-radius:14px;padding:10px 14px;box-shadow:0 2px 8px rgba(11,31,58,.06)}}
[data-testid="stMetricLabel"] p{{color:{MUTE};font-size:12px;text-transform:uppercase;letter-spacing:.5px}}
[data-testid="stMetricValue"]{{color:{INK};font-weight:700}}
.rp-card{{border-radius:16px;padding:16px 20px;background:#fff;border:1px solid {LINE};box-shadow:0 4px 14px rgba(11,31,58,.07);margin:10px 0}}
.rp-red{{border-left:7px solid #D6293E}}.rp-amber{{border-left:7px solid #E5A823}}
.rp-amt{{font-size:38px;font-weight:700;line-height:1.1;color:{INK}}}
.rp-badge{{display:inline-block;padding:2px 9px;border-radius:7px;font-size:11px;font-weight:700;margin:0 6px 3px 0}}
.stButton>button[kind="primary"]{{background:linear-gradient(90deg,{TEAL},{OCEAN});border:0;color:#fff;border-radius:10px;font-weight:600;box-shadow:0 3px 10px rgba(15,76,129,.28)}}
.stButton>button[kind="primary"]:hover{{filter:brightness(1.08)}}
.stButton>button{{border-radius:10px}}
[data-testid="stStatusWidget"]{{border-radius:12px}}
div[data-testid="stExpander"]{{border-radius:12px;border:1px solid {LINE};background:#fff}}
[data-testid="stSidebar"] [role="radiogroup"]{{gap:10px}}
[data-testid="stSidebar"] [data-testid="stRadioOption"], [data-testid="stSidebar"] label[data-baseweb="radio"]{{background:#FFFFFF;border:2px solid #CFE6EC;border-left:9px solid #0E9AA7;border-radius:14px;padding:13px 16px;margin:0;width:100%;box-sizing:border-box;box-shadow:0 2px 8px rgba(11,31,58,.06);cursor:pointer}}
[data-testid="stSidebar"] [role="radiogroup"] > div:nth-child(2n) [data-testid="stRadioOption"]{{border-left-color:#0F4C81}}
[data-testid="stSidebar"] [role="radiogroup"] > div:nth-child(3n) [data-testid="stRadioOption"]{{border-left-color:#14A38B}}
[data-testid="stSidebar"] [data-testid="stRadioOption"] > div > div:first-child{{display:none}}
[data-testid="stSidebar"] [role="radiogroup"] p{{font-size:21px;font-weight:600;color:#0B1F3A;line-height:1.25;margin:0}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"]{{background:linear-gradient(90deg,#0E9AA7,#0F4C81);border-color:#0F4C81;border-left-color:#5EEAD4;box-shadow:0 4px 12px rgba(15,76,129,.3)}}
[data-testid="stSidebar"] [data-testid="stRadioOption"][data-selected="true"] p{{color:#FFFFFF}}
[data-testid="stSidebar"] [role="radiogroup"] > div{{width:100%}}
[data-testid="stSidebar"] [data-testid="stRadioOption"]{{display:flex}}
[data-testid="stMetricValue"], [data-testid="stMetricValue"] *{{font-size:1.65rem !important;overflow:visible !important;text-overflow:clip !important;white-space:normal !important}}
[data-testid="stMetricLabel"], [data-testid="stMetricLabel"] *{{overflow:visible !important;text-overflow:clip !important;white-space:normal !important}}
.rpsums{{display:flex;gap:14px;margin:6px 0 14px;flex-wrap:wrap}}
.rpsum{{flex:1;min-width:130px;background:#fff;border:2px solid #E1EEF2;border-left:10px solid var(--c);border-radius:14px;padding:12px 18px;box-shadow:0 2px 8px rgba(11,31,58,.06)}}
.rpsum b{{display:block;font-size:34px;line-height:1.05;color:var(--c)}}
.rpsum span{{font-size:14px;font-weight:700;letter-spacing:.6px;text-transform:uppercase;color:#4A6072}}
.rpwrap{{overflow-x:auto;margin-bottom:10px}}
.rpreg{{width:100%;border-collapse:separate;border-spacing:0 7px;font-size:14.5px}}
.rpreg th{{background:#0F4C81;color:#fff;text-align:left;padding:11px 12px;font-size:12.5px;font-weight:700;letter-spacing:.7px;text-transform:uppercase;white-space:nowrap}}
.rpreg th:first-child{{border-radius:12px 0 0 12px}}.rpreg th:last-child{{border-radius:0 12px 12px 0}}
.rpreg td{{background:#fff;padding:10px 12px;border-top:1px solid #DCEAF0;border-bottom:1px solid #DCEAF0;vertical-align:middle}}
.rpreg td:first-child{{border-left:8px solid var(--c);border-radius:12px 0 0 12px}}
.rpreg td:last-child{{border-radius:0 12px 12px 0;border-right:1px solid #DCEAF0}}
.rpreg tr:hover td{{background:#EEF9FA}}
.rpid{{display:inline-block;background:#0B1F3A;color:#fff;border-radius:8px;padding:4px 11px;font-weight:700}}
.rpdesc{{font-weight:700;color:#0B1F3A}}.rpown{{color:#4A6072}}
.rpn{{display:inline-flex;width:30px;height:30px;border-radius:50%;background:#E1F1F5;color:#0F4C81;font-weight:700;align-items:center;justify-content:center}}
.rpbar{{display:flex;align-items:center;gap:10px;font-weight:700;color:#0B1F3A}}
.rpbar .trk{{width:70px;height:11px;border-radius:6px;background:#E4EEF2;overflow:hidden}}
.rpbar .trk i{{display:block;height:100%;border-radius:6px;background:var(--c)}}
.rppill{{display:inline-block;background:var(--c);border-radius:999px;padding:5px 15px;font-weight:700;font-size:13.5px}}
.rpdep{{display:inline-block;border-radius:8px;padding:4px 11px;font-weight:700;font-size:13.5px}}
.stButton>button:disabled{{background:#E3EEF2 !important;color:#7B8CA0 !important;border:1px solid #CFE0E6 !important;box-shadow:none !important;cursor:not-allowed}}
</style>
"""
