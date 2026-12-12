"""Dashboard page: Reports & exports - PowerPoint, PDF, Excel and a self-contained HTML dashboard.

Defaults follow the Comparison and Variance bridge pages (what is on screen
there), and the global filters, unit and employee-detail switch apply. All four
files are built from one report model, so they show the same numbers.
"""

from __future__ import annotations

import time

import streamlit as st

from core.analytics.compare import GRAINS, default_pair, period_groups
from core.analytics.dashboard import amount_measures, key_measures
from core.analytics.filters import filter_dimensions
from core.log import get_logger
from core.models import MeasureGroup
from core.report import build_report
from ui.dash import filter_bar, get_result, period_pair
from ui.state import get_ws
from ui.theme import hero

log = get_logger("ui.reports")

_OUT = "_reports"   # built files for the current selection
_META = "_rp_meta"  # title / organisation typed by the user (kept for the session)
MODES = {"drivers": "People and pay drivers", "components": "By component"}
FORMATS = [  # key, label, extension, mime
    ("pptx", "PowerPoint deck", "pptx", "application/vnd.openxmlformats-officedocument.presentationml.presentation"),
    ("pdf", "PDF report", "pdf", "application/pdf"),
    ("xlsx", "Excel workbook", "xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"),
    ("html", "HTML dashboard", "html", "text/html"),
]


def _size(n: int) -> str:
    return f"{n / 1024:,.0f} KB" if n < 1024 * 1024 else f"{n / 1024 / 1024:,.1f} MB"


def _build(rep, formats: list[str]) -> dict[str, bytes]:
    """Build only the chosen formats (keys of FORMATS), in the order of FORMATS."""
    from exports.excel_report import build_excel_report
    from exports.html_report import build_html
    from exports.pdf_report import build_pdf
    from exports.pptx_report import build_pptx
    makers = {"pptx": build_pptx, "pdf": build_pdf, "xlsx": build_excel_report,
              "html": lambda r: build_html(r).encode("utf-8")}
    return {k: makers[k](rep) for k, *_ in FORMATS if k in formats}


def render() -> None:
    """Render the Reports & exports page."""
    ws = get_ws()
    hero("Reports & exports",
         "The comparison on screen as a PowerPoint deck, a PDF report, an Excel workbook or a self-contained "
         "HTML dashboard: choose the formats you need. Built on this computer; nothing is uploaded.", "Dashboard")
    res = get_result(ws)
    if res is None:
        return
    v = filter_bar(res, show_focus=False, show_range=False)
    if v.data.empty:
        st.warning("No rows match the filters.")
        return
    sel_c = st.session_state.get("_sel_cmp", {})
    sel_b = st.session_state.get("_sel_br", {})
    meta = st.session_state.setdefault(_META, {"title": "Payroll comparison", "company": ""})

    st.markdown("#### What to compare")
    c1, c2 = st.columns([1, 3])
    grain = c1.radio("Compare by", GRAINS, index=GRAINS.index(sel_c.get("grain", "Month")), key="rp_grain")
    groups = period_groups(res, grain)
    default = default_pair(groups)
    if sel_c.get("grain") == grain and sel_c.get("a") in groups and sel_c.get("b") in groups:
        default = (sel_c["a"], sel_c["b"])
    with c2:
        la, lb = period_pair(groups, f"rp_{grain}", default)
        if sel_c:
            st.caption(f"Defaults follow the Comparison page ({sel_c.get('a')} vs {sel_c.get('b')}, "
                       f"{str(sel_c.get('grain', '')).lower()}).")

    km = key_measures(res, v.profile)
    amounts = amount_measures(res, km)
    money_ms = [f.id for f in res.measures() if f.group != MeasureGroup.ATTENDANCE]
    dims = filter_dimensions(res, v.profile)
    d1, d2, d3, d4 = st.columns(4)
    dim = None
    if dims:
        dim = d1.selectbox("Change by dimension", dims, format_func=res.label, key="rp_dim",
                           index=dims.index(sel_c["dim"]) if sel_c.get("dim") in dims else 0)
    dm_default = sel_c.get("meas") if sel_c.get("meas") in money_ms else (amounts[0] if amounts else money_ms[0])
    dim_meas = d2.selectbox("Dimension measure", money_ms, index=money_ms.index(dm_default), format_func=res.label,
                            key="rp_dim_meas")
    bm_default = sel_b.get("meas") if sel_b.get("meas") in money_ms else dm_default
    br_meas = d3.selectbox("Bridge measure", money_ms, index=money_ms.index(bm_default), format_func=res.label,
                           key="rp_br_meas")
    br_mode = d4.selectbox("Bridge view", list(MODES), format_func=MODES.get, key="rp_br_mode",
                           index=list(MODES).index(sel_b.get("mode", "drivers")))
    if len(groups[la]) > 1 or len(groups[lb]) > 1:
        st.caption(f"The bridge runs from the last month of {la} to the last month of {lb}: a bridge compares "
                   "two months.")

    st.markdown("#### Title and privacy")
    t1, t2 = st.columns(2)
    meta["title"] = t1.text_input("Report title", meta["title"], max_chars=80, key="rp_title")
    meta["company"] = t2.text_input("Organisation (optional)", meta["company"], max_chars=80, key="rp_company")
    detail = st.checkbox("Include employee detail (joiners, leavers and the 25 largest individual changes, with "
                         "IDs and names)", value=False, disabled=not v.detail, key="rp_detail")
    if not v.detail:
        st.caption("Leadership reports show aggregates only. To include IDs and names, turn on *Show employee "
                   "detail* at the top of the page first. Bank account numbers are never included.")
    detail = bool(detail and v.detail)

    st.markdown("#### Output formats")
    labels = {k: label for k, label, _, _ in FORMATS}
    saved = [k for k in meta.get("formats", list(labels)) if k in labels]
    st.session_state["rp_formats"] = saved                      # the stored choice survives a page switch
    formats = st.multiselect("Choose the report formats to build", list(labels), format_func=labels.get,
                             key="rp_formats", on_change=lambda: meta.__setitem__("formats",
                                                                                   list(st.session_state["rp_formats"])),
                             help="Only the formats you choose are built, so you wait only for those.")
    formats = [k for k in labels if k in formats]             # always in the order PowerPoint, PDF, Excel, HTML

    sig = (f"{res.run_at:%Y%m%d%H%M%S%f}", grain, la, lb, dim, dim_meas, br_meas, br_mode, v.unit,
           tuple(sorted((k, tuple(x)) for k, x in v.filters.dims.items())), detail, meta["title"], meta["company"],
           tuple(formats))
    built = st.session_state.get(_OUT)
    st.write("")
    if la == lb:
        st.info(f"A and B are both {la}. Choose two different periods to build the reports.")
    if not formats:
        st.info("Choose at least one output format.")
    if st.button("Build selected reports", type="primary", disabled=la == lb or not formats):
        t0 = time.time()
        with st.spinner(f"Building {len(formats)} file(s) on this computer..."):
            rep = build_report(res, v.data, v.profile, grain=grain, label_a=la, label_b=lb, dim=dim,
                               dim_measure=dim_meas, bridge_measure=br_meas, bridge_mode=br_mode, unit=v.unit,
                               filters=v.filters, detail=detail, title=meta["title"], company=meta["company"])
            files = _build(rep, formats)
        built = {"sig": sig, "stem": rep.file_stem, "files": files, "secs": time.time() - t0,
                 "closes": rep.bridge.closes if rep.bridge else None, "detail": detail}
        st.session_state[_OUT] = built
        log.info("Reports built (%s, %s, detail=%s) in %.1fs", grain, "+".join(formats), detail, built["secs"])

    if not built:
        st.caption("Choose the periods and the formats, then click the button. Each file takes a second or two.")
        _contents()
        return
    if built["sig"] != sig:
        st.info("The selections or filters changed since the files were built. Build again to refresh them.")
    else:
        st.success(f"Built in {built['secs']:.1f}s"
                   + ("" if built["closes"] is None else " · bridge closes with zero residual" if built["closes"]
                      else " · WARNING: the bridge does not close")
                   + (" · includes employee detail" if built["detail"] else " · aggregates only"))
    cols = st.columns(2) + st.columns(2)
    for col, (key, label, ext, mime) in zip(cols, [f for f in FORMATS if f[0] in built["files"]]):
        data = built["files"][key]
        col.download_button(f"{label} · .{ext} · {_size(len(data))}", data, file_name=f"{built['stem']}.{ext}",
                            mime=mime,
                            key=f"dl_{key}", on_click="ignore", width="stretch",
                            disabled=built["sig"] != sig, icon=":material/download:")
    _contents()


def _contents() -> None:
    with st.expander("What is in each file"):
        st.markdown(
            "- **PowerPoint**: title, summary cards and *what changed*, key measures, variance bridge, change by "
            "dimension, earnings and deductions, monthly trend, data quality and notes. Charts are native and "
            "editable (right-click > Edit Data).\n"
            "- **PDF**: the same content on A4 landscape pages, with a confidentiality footer.\n"
            "- **Excel**: the numbers behind the report in full rupees: Summary, By_Dimension, Components, Bridge "
            "(residual formula), Trend, Data_Quality and About. Change, totals and the residual are live formulas.\n"
            "- **HTML**: one file that opens offline in any browser, with the same interactive charts as the app "
            "(overview of the latest month, comparison, components, bridge, trend, data quality).\n\n"
            "Employee IDs and names appear only when you include employee detail. Bank account numbers never do."
        )
