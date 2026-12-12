"""Self-contained HTML dashboard: one file that opens in any browser with no internet.

Plotly's JavaScript is embedded inline from the locally installed ``plotly``
package (no CDN, no external fonts, no external requests). The charts are the
same Plotly figures as on screen (``core/charts.py``), so hover, zoom and the
legend work as in the app.
"""

from __future__ import annotations

import html
from typing import Iterable

import pandas as pd
import plotly.offline as po

from core import charts
from core.charts import AMBER, BG, GRID, INK, MUTED, NAVY, TEAL
from core.fmt import inr, money, pct
from core.log import get_logger
from core.report import Report

log = get_logger("export.html")

_CSS = f"""
:root {{ --navy:{NAVY}; --teal:{TEAL}; --amber:{AMBER}; --bg:{BG}; --ink:{INK}; --muted:{MUTED}; --grid:{GRID}; }}
* {{ box-sizing:border-box; }}
html {{ -webkit-text-size-adjust:100%; }}
body {{ margin:0; background:var(--bg); color:var(--ink);
       font:14px/1.5 "Segoe UI", Inter, -apple-system, Helvetica, Arial, sans-serif; }}
header {{ background:var(--navy); color:#fff; padding:28px 32px 22px; }}
header h1 {{ margin:0 0 4px; font-size:26px; font-weight:700; letter-spacing:-.01em; }}
header .sub {{ color:#CBD5E1; font-size:15px; }}
header .meta {{ color:#94A3B8; font-size:12px; margin-top:8px; }}
nav {{ position:sticky; top:0; z-index:5; background:#fff; border-bottom:1px solid var(--grid);
      padding:8px 32px; display:flex; gap:18px; flex-wrap:wrap; font-size:13px; }}
nav a {{ color:var(--navy); text-decoration:none; font-weight:600; }}
nav a:hover {{ color:var(--teal); }}
main {{ max-width:1320px; margin:0 auto; padding:20px 32px 40px; }}
section {{ margin:26px 0 8px; }}
h2 {{ color:var(--navy); font-size:19px; margin:0 0 4px; }}
.lead {{ color:var(--muted); margin:0 0 14px; font-size:13px; }}
.cards {{ display:grid; grid-template-columns:repeat(auto-fit, minmax(190px, 1fr)); gap:12px; }}
.card {{ background:#fff; border:1px solid var(--grid); border-top:3px solid var(--teal); border-radius:10px;
        padding:12px 14px; min-width:0; }}
.card .lbl {{ color:var(--muted); font-size:12px; }}
.card .val {{ color:var(--navy); font-size:22px; font-weight:700; white-space:nowrap; overflow:hidden;
             text-overflow:ellipsis; }}
.card .s {{ color:var(--muted); font-size:12px; }}
.panel {{ background:#fff; border:1px solid var(--grid); border-radius:10px; padding:10px 12px; margin:12px 0;
         overflow:hidden; }}
.grid2 {{ display:grid; grid-template-columns:3fr 2fr; gap:14px; align-items:start; }}
.insights ul {{ margin:6px 0 0; padding-left:20px; }}
.insights li {{ margin:3px 0; }}
.tbl {{ overflow-x:auto; }}
table {{ border-collapse:collapse; width:100%; font-size:13px; font-variant-numeric:tabular-nums; }}
th {{ background:var(--navy); color:#fff; text-align:left; font-weight:600; padding:7px 9px; white-space:nowrap; }}
td {{ padding:6px 9px; border-bottom:1px solid var(--grid); }}
tr:nth-child(even) td {{ background:#FAFBFC; }}
td.n, th.n {{ text-align:right; white-space:nowrap; }}
tr.total td {{ font-weight:700; background:var(--bg); border-top:1.5px solid var(--navy); }}
.na {{ color:#94A3B8; font-style:italic; }}
.ok {{ color:#15803D; font-weight:700; }} .bad {{ color:#B91C1C; font-weight:700; }}
details {{ margin:8px 0; }} summary {{ cursor:pointer; color:var(--navy); font-weight:600; }}
.notes li {{ color:var(--ink); margin:3px 0; }}
footer {{ color:var(--muted); font-size:12px; text-align:center; padding:18px; border-top:1px solid var(--grid); }}
@media (max-width: 1100px) {{ .grid2 {{ grid-template-columns:1fr; }} }}
@media (max-width: 700px) {{ main {{ padding:16px; }} header {{ padding:20px 16px; }} nav {{ padding:8px 16px; }} }}
@media print {{ nav {{ display:none; }} body {{ background:#fff; }} section {{ break-inside:avoid; }}
  .panel {{ break-inside:avoid; }} }}
"""


def _e(x) -> str:
    return html.escape(str(x))


def _fig(fig, div_id: str) -> str:
    return fig.to_html(full_html=False, include_plotlyjs=False, div_id=f"fig-{div_id}", config=charts.CONFIG,
                       default_width="100%")


def _table(df: pd.DataFrame, num_cols: Iterable[str] = (), total_last: bool = False) -> str:
    num = set(num_cols)
    head = "".join(f'<th class="{"n" if c in num else ""}">{_e(c)}</th>' for c in df.columns)
    body = []
    for i, (_, r) in enumerate(df.iterrows()):
        cls = ' class="total"' if total_last and i == len(df) - 1 else ""
        cells = []
        for c in df.columns:
            v = r[c]
            txt = "" if v is None or (isinstance(v, float) and pd.isna(v)) else str(v)
            klass = "n" if c in num else ""
            if txt == "not in file":
                klass += " na"
            cells.append(f'<td class="{klass.strip()}">{_e(txt)}</td>')
        body.append(f"<tr{cls}>{''.join(cells)}</tr>")
    return f'<div class="tbl"><table><thead><tr>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'


def _cards(items: list[tuple[str, str, str]]) -> str:
    return '<div class="cards">' + "".join(
        f'<div class="card"><div class="lbl">{_e(a)}</div><div class="val" title="{_e(b)}">{_e(b)}</div>'
        f'<div class="s">{_e(c)}</div></div>' for a, b, c in items) + "</div>"


def _bullets(lines: list[str], title: str = "What changed") -> str:
    if not lines:
        return ""
    return (f'<div class="panel insights"><b style="color:{NAVY}">{_e(title)}</b><ul>'
            + "".join(f"<li>{_e(x)}</li>" for x in lines) + "</ul></div>")


def _kpi_cards(rep: Report) -> list[tuple[str, str, str]]:
    out = []
    for k in rep.kpis[:6]:
        if k.is_count:
            val = "" if pd.isna(k.value) else f"{int(k.value):,}"
            sub = "" if pd.isna(k.delta) else f"{int(k.delta):+,} vs previous month"
        else:
            val = money(k.value, rep.unit)
            sub = "" if pd.isna(k.delta) else \
                f"{'+' if k.delta >= 0 else '-'}{money(abs(k.delta), rep.unit)} ({pct(k.change)}) vs previous month"
        out.append((k.label, val or "-", sub or "no earlier month"))
    return out


def build_html(rep: Report) -> str:
    u = rep.unit
    sections: list[tuple[str, str, str]] = []  # (id, nav label, html)

    # overview of the latest month of B
    ov = [f'<h2>Overview: {_e(rep.focus_label)}</h2><p class="lead">The latest month of {_e(rep.label_b)}, '
          f"against the month before it in the data.</p>", _cards(_kpi_cards(rep)),
          _bullets(rep.focus_insights, f"{rep.focus_label} in brief")]
    sections.append(("overview", "Overview", "".join(ov)))

    # comparison
    rows = []
    for _, r in rep.key_rows.iterrows():
        rows.append({"Measure": r["Measure"], "Basis": r["Basis"],
                     f"A · {rep.label_a}": rep.value(r["A"], r["kind"]),
                     f"B · {rep.label_b}": rep.value(r["B"], r["kind"]),
                     "Change": rep.value(r["Change"], r["kind"], signed=True), "Change %": rep.percent(r["Change %"])})
    kt = pd.DataFrame(rows)
    cmp_html = [f"<h2>Comparison: {_e(rep.subtitle)}</h2>"
                f'<p class="lead">{_e(rep.unit_note)} Amounts are period totals; headcount and rates are monthly '
                f"averages, never added across months.</p>", _cards(rep.cards), _bullets(rep.insights),
                f'<div class="panel">{_table(kt, list(kt.columns[2:]))}</div>']
    if rep.per_head is not None and len(rep.per_head):
        ph = pd.DataFrame({"Per head per month (Rs)": rep.per_head["Measure"],
                           rep.label_a: rep.per_head["A"].map(lambda v: inr(v)),
                           rep.label_b: rep.per_head["B"].map(lambda v: inr(v)),
                           "Change": rep.per_head["Change"].map(lambda v: ("+" if v > 0 else "") + inr(v)),
                           "Change %": rep.per_head["Change %"].map(rep.percent)})
        cmp_html.append(f'<div class="panel">{_table(ph, list(ph.columns[1:]))}</div>')
    for n in rep.comparison.notes:
        cmp_html.append(f'<p class="lead">{_e(n)}</p>')
    if len(rep.by_dim):
        d = rep.by_dim
        extra = [f"{rep.label_a}: {money(a)} · {rep.label_b}: {money(b)}" for a, b in zip(d["A"], d["B"])]
        fig = charts.change_bars(d["Value"].astype(str), d["Change"], u,
                                 f"Change in {rep.dim_measure_label} by {rep.dim_label}", extra)
        tb = pd.DataFrame({rep.dim_label: d["Value"].astype(str), rep.label_a: d["A"].map(rep.amount),
                           rep.label_b: d["B"].map(rep.amount),
                           "Change": d["Change"].map(lambda v: rep.amount(v, signed=True)),
                           "Change %": d["Change %"].map(rep.percent)})
        cmp_html.append(f'<div class="grid2"><div class="panel">{_fig(fig, "dim")}</div>'
                        f'<div class="panel">{_table(tb, list(tb.columns[1:]))}</div></div>')
    sections.append(("comparison", "Comparison", "".join(cmp_html)))

    # components
    if len(rep.components):
        parts = [f"<h2>Components: {_e(rep.subtitle)}</h2><p class=\"lead\">* one-time / variable component. "
                 "A component not in a period's files shows no bar and 'not in file'.</p>"]
        for grp in ("Earnings", "Deductions"):
            sub = rep.components[rep.components["Group"] == grp]
            if sub.empty:
                continue
            names = [f"{c} *" if ot else c for c, ot in zip(sub["Component"], sub["One-time"])]
            fig = charts.paired_bars(names, sub["A"], sub["B"], rep.label_a, rep.label_b, u, grp)
            tb = pd.DataFrame({"Component": names, rep.label_a: sub["A"].map(rep.amount),
                               rep.label_b: sub["B"].map(rep.amount),
                               "Change": sub["Change"].map(lambda v: rep.amount(v, signed=True)),
                               "Change %": sub["Change %"].map(rep.percent)})
            parts.append(f'<div class="grid2"><div class="panel">{_fig(fig, "cmp_" + grp.lower())}</div>'
                         f'<div class="panel">{_table(tb, list(tb.columns[1:]))}</div></div>')
        sections.append(("components", "Components", "".join(parts)))

    # bridge
    br = rep.bridge
    if br is not None:
        la, lb = rep.bridge_title.split(" to ")[0], rep.bridge_title.split(" to ")[-1]
        fig = charts.bridge_waterfall(la, br.start, [(s.label, s.amount) for s in br.steps], lb, br.end, u,
                                      f"{br.measure_label}: {rep.bridge_title}")
        t = br.table()
        t["Amount"] = [f"{v:,.2f}" if t["Step"].iloc[i] == "Residual" else
                       rep.amount(v, signed=0 < i < len(t) - 2) for i, v in enumerate(t["Amount"])]
        t["People"] = t["People"].map(lambda x: "" if pd.isna(x) else f"{int(x):,}")
        status = ('<span class="ok">Closes: residual 0</span>' if br.closes else
                  '<span class="bad">Does not close - check the data</span>')
        sections.append(("bridge", "Variance bridge",
                         f"<h2>Variance bridge: {_e(br.measure_label)}, {_e(rep.bridge_title)}</h2>"
                         f'<p class="lead">{status} · {_e(rep.unit_note)} {_e(rep.bridge_note)}</p>'
                         f'<div class="panel">{_fig(fig, "bridge")}</div>'
                         f'<div class="panel">{_table(t, ["Amount", "People"], total_last=True)}</div>'))

    # trend
    if len(rep.trend):
        tr = rep.trend
        periods = list(tr.index)
        parts = ['<h2>Trend by month</h2><p class="lead">Gaps = the column was not in that month\'s file.</p>']
        series = {m: tr[m].to_numpy() for m in rep.trend_money[:4]}
        if series:
            parts.append(f'<div class="panel">{_fig(charts.amount_trend(periods, series, u, "Monthly amounts"), "tr_amt")}</div>')
        hc = charts.line_trend(periods, tr["Headcount"].to_numpy(), "Headcount", "Headcount (distinct IDs)")
        jl = charts.joiners_leavers(periods, tr["Joiners"].fillna(0), tr["Leavers"].fillna(0),
                                    "Joiners and leavers")
        parts.append(f'<div class="grid2"><div class="panel">{_fig(hc, "tr_hc")}</div>'
                     f'<div class="panel">{_fig(jl, "tr_jl")}</div></div>')
        tt = pd.DataFrame({"Month": periods, "Headcount": [f"{int(x):,}" for x in tr["Headcount"]],
                           "Joiners": ["" if pd.isna(x) else f"{int(x):,}" for x in tr["Joiners"]],
                           "Leavers": ["" if pd.isna(x) else f"{int(x):,}" for x in tr["Leavers"]]})
        for c in tr.columns[3:]:
            tt[c] = [rep.amount(x) if c in rep.trend_money else ("not in file" if pd.isna(x) else f"{x:,.1f}")
                     for x in tr[c]]
        parts.append(f"<details><summary>Table view</summary><div class=\"panel\">"
                     f"{_table(tt, list(tt.columns[1:]))}</div></details>")
        sections.append(("trend", "Trend", "".join(parts)))

    # quality and notes
    q = rep.quality
    qcards = [("Rows consolidated", f"{int(q['rows']):,}", ""),
              ("Errors", f"{int(q['errors']):,}", f"{int(q['warnings']):,} warning(s), {int(q['info']):,} info"),
              ("Rows without errors", f"{q['clean_share'] * 100:.1f}%" if pd.notna(q["clean_share"]) else "-", ""),
              ("Fields in every month", f"{int(q['fields_every_month']):,} of {int(q['fields']):,}", ""),
              ("Reconciliation", "OK" if q["recon_ok"] else "Differences", "rows and totals vs source")]
    notes = rep.notes + ["Bank account numbers are never included.",
                         "This file includes employee IDs and names because employee detail was switched on."
                         if rep.detail else "This file shows aggregates only (employee detail was off)."]
    sections.append(("quality", "Data quality",
                     '<h2>Data quality and notes</h2>' + _cards(qcards)
                     + '<div class="panel notes"><ul>' + "".join(f"<li>{_e(n)}</li>" for n in notes)
                     + "</ul></div>"))

    if rep.detail_tables:
        parts = ['<h2>Employee detail</h2><p class="lead">Amounts in Rs. Shown because employee detail was on.</p>']
        for name, t in rep.detail_tables.items():
            t = t.copy()
            nums = []
            for c in t.columns:
                if pd.api.types.is_float_dtype(t[c]):
                    nums.append(c)
                    t[c] = t[c].map(lambda v, c=c: ("+" if c == "Change" and v > 0 else "") + inr(v))
            parts.append(f"<details open><summary>{_e(name)} ({len(t):,})</summary><div class=\"panel\">"
                         f"{_table(t.fillna(''), nums)}</div></details>")
        sections.append(("detail", "Employee detail", "".join(parts)))

    nav = "".join(f'<a href="#{sid}">{_e(lbl)}</a>' for sid, lbl, _ in sections)
    body = "".join(f'<section id="{sid}">{h}</section>' for sid, _, h in sections)
    who = f"{rep.company} · " if rep.company else ""
    doc = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{_e(rep.title)} - {_e(rep.subtitle)}</title>
<style>{_CSS}</style>
<script>{po.get_plotlyjs()}</script>
</head><body>
<header><h1>{_e(rep.title)}</h1>
<div class="sub">{_e(who)}{_e(rep.subtitle)} ({_e(rep.grain.lower())})</div>
<div class="meta">Filters: {_e(rep.filters_text)} · {_e(rep.unit_note)} · data run {rep.run_at:%d-%b-%Y %H:%M} ·
generated {rep.generated_at:%d-%b-%Y %H:%M} · works offline</div></header>
<nav>{nav}</nav>
<main>{body}</main>
<footer>Confidential · generated offline by Payroll Consolidation &amp; Analytics Studio ·
{"contains employee detail" if rep.detail else "aggregates only"}</footer>
</body></html>"""
    log.info("HTML dashboard built: %d bytes", len(doc))
    return doc
