"""
TDS Lens - Streamlit screens.   Run:  streamlit run app.py
The screens only collect input and show results. Tax logic is in tdslens/engine.py.
"""
import html
import io
from datetime import date

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from tdslens import __version__, assistant, engine as E, law, reports, sample
from tdslens.classifier import NatureClassifier, evaluate, read_csv
from tdslens.engine import EXCEPTIONS, money
from tdslens.search import LawLibrary, quick_answer

st.set_page_config(page_title="TDS Lens", page_icon="🔍", layout="wide", initial_sidebar_state="expanded")

INK, MUTED, GRID = "#1b2559", "#5b6478", "#e6e9f3"
BLUE, ORANGE, AQUA, VIOLET = "#257de0", "#f47230", "#00b894", "#6a4ce2"
STATUS = {"Correct": ("#0a8f3c", "✔"), "No TDS needed": ("#8a93a8", "–"), "Outside scope": ("#8a93a8", "–"), "Late": ("#d98e00", "⏱"),
          "Excess deducted": ("#257de0", "▲"), "Short deducted": ("#e8622a", "▼"), "Not deducted": ("#d3303a", "✖"),
          "Deducted, not deposited": ("#9c1f5a", "✖"), "Manual review": ("#6a4ce2", "?")}

st.markdown("""
<style>
html, body, [class*="css"] {font-family: "Segoe UI", "Noto Sans", Arial, sans-serif;}
.block-container {padding-top: 2.6rem; padding-bottom: 3rem; max-width: 1320px;}
[data-testid="stSidebar"] {background: linear-gradient(180deg,#1b2559 0%,#2b2f86 60%,#4b37b0 100%);}
[data-testid="stSidebar"] * {color: #ffffff;}
[data-testid="stSidebar"] input {color: #1b2559 !important;}
[data-testid="stSidebar"] [data-baseweb="select"] *, [data-testid="stSidebar"] [data-baseweb="input"] button * {color: #1b2559 !important;}
[data-testid="stSidebar"] [data-testid="stExpander"] details {background: rgba(255,255,255,.08); border: 1px solid rgba(255,255,255,.25);}
[data-testid="stSidebarNav"] a:hover, [data-testid="stSidebarNav"] a[aria-current="page"] {background: rgba(255,255,255,.18);}
.hero {background: linear-gradient(110deg,#1b2559 0%,#4b37b0 55%,#257de0 100%); color:#fff; border-radius:18px; padding:34px 38px; margin-bottom:20px;}
.hero h1 {color:#fff; font-size:2.5rem; margin:0; padding:0; line-height:1.15;}
.hero p {font-size:1.1rem; margin:10px 0 0; color:#e8eaff; max-width:60ch;}
.band {background: linear-gradient(100deg,#1b2559,#4b37b0 70%,#6a4ce2); color:#fff; border-radius:14px; padding:16px 24px; margin-bottom:18px;}
.band h2 {color:#fff; margin:0; padding:0; font-size:1.55rem;} .band p {margin:4px 0 0; color:#dfe2ff;}
.tile {border-radius:14px; padding:16px 18px; height:100%; min-height:122px; color:#1b2559; margin-bottom:12px;}
.tile .l {font-size:.92rem; color:#3c4668;} .tile .v {font-size:1.75rem; font-weight:700; line-height:1.25; margin:4px 0;}
.tile .n {font-size:.84rem; color:#4d5675;}
.t-blue{background:#dcebfd}.t-orange{background:#fde5d8}.t-red{background:#fbdcde}.t-aqua{background:#d3f4ec}.t-violet{background:#e6e0fb}.t-yellow{background:#fdeecb}
.step {border-radius:14px; padding:18px; color:#fff; min-height:176px; margin-bottom:12px;}
.step b {font-size:1.1rem; display:block; margin-bottom:6px;} .step span {font-size:.95rem; line-height:1.45;}
.law {background:#fff; border:1px solid #d9ddec; border-radius:12px; padding:14px 18px; margin-bottom:10px; color:#1b2559;}
.law .h {font-weight:700;} .law .p {color:#5b6478; font-size:.86rem; margin-bottom:6px;}
.quick {background:#d3f4ec; border-radius:14px; padding:18px 22px; font-size:1.08rem; color:#0d3b32; margin-bottom:14px;}
.quick small {color:#2b5f54;}
.pill {display:inline-block; border-radius:20px; padding:3px 12px; color:#fff; font-size:.86rem; font-weight:600;}
</style>""", unsafe_allow_html=True)

esc = lambda x: html.escape(str(x))
AUTHOR = "Prepared by CA Viswanathan M, Membership No. 209258, Batch AICA-L2-B124, Chengalpattu"


# ----------------------------------------------------------------- shared
@st.cache_resource(show_spinner="Training the narration reader...")
def model():
    return NatureClassifier()


@st.cache_resource(show_spinner="Opening the Act and the Rules...")
def library():
    return LawLibrary()


@st.cache_data
def accuracy():
    return pd.DataFrame(evaluate())


def band(title, text):
    st.markdown(f'<div class="band"><h2>{title}</h2><p>{text}</p></div>', unsafe_allow_html=True)


def tile(col, label, value, note, tone):
    col.markdown(f'<div class="tile t-{tone}"><div class="l">{label}</div><div class="v">{value}</div><div class="n">{note}</div></div>', unsafe_allow_html=True)


def show(fig, height=340, legend=False):
    fig.update_layout(height=height, margin=dict(l=8, r=24, t=34 if legend else 10, b=8), showlegend=legend, plot_bgcolor="#fff", paper_bgcolor="#fff",
                      font=dict(family="Segoe UI, Noto Sans, Arial", size=13, color=INK), hoverlabel=dict(bgcolor="#fff", font_color=INK),
                      legend=dict(orientation="h", y=1.02, yanchor="bottom", x=0), bargap=.35, bargroupgap=.08, barcornerradius=4)
    fig.update_xaxes(gridcolor=GRID, zeroline=False, automargin=True)
    fig.update_yaxes(gridcolor=GRID, zeroline=False, automargin=True)
    st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})


def rupee_axis(fig, axis, top):
    """Axis labels in lakh style, such as 1,50,000."""
    step = next(x for e in range(1, 12) for x in (10 ** e, 2 * 10 ** e, 5 * 10 ** e) if top / x <= 5) if top > 0 else 1
    v = [i * step for i in range(int(top // step) + 2)]
    getattr(fig, f"update_{axis}axes")(tickvals=v, ticktext=[money(x) for x in v])


def inr(df, cols):
    """Show figures as 12,34,567 but keep them as numbers for sorting."""
    return df.style.format({c: (lambda x: "" if pd.isna(x) else money(x)[1:]) for c in cols if c in df})


def recalc():
    st.session_state.res = E.run(st.session_state.df, st.session_state.profile)


def load(raw, name=None, prof=None):
    df, problems = E.prepare(raw)
    st.session_state.df = E.classify(df, model())
    st.session_state.problems = problems
    p = prof or st.session_state.get("profile") or E.Profile()
    if name:
        p.name = name
    st.session_state.profile = p
    st.session_state.pop("polished", None)
    recalc()


def load_sample():
    load(sample.build(), prof=E.Profile(name=sample.CLIENT, as_on=sample.AS_ON, statements_filed=dict(sample.FILED)))


def need_data():
    if "res" not in st.session_state:
        st.info("No ledger is loaded yet. Load the practice ledger here, or go to **Load ledger** to upload your own.")
        if st.button("Load the practice ledger", type="primary"):
            load_sample(); st.rerun()
        st.stop()
    return st.session_state.res


def llm_cfg():
    return st.session_state.get("llm") or {}


# ----------------------------------------------------------------- pages
def home():
    st.markdown("""<div class="hero"><h1>TDS Lens</h1>
    <p>From 1 April 2026, TDS rates other than salary sit in one section: 393. This app reads a payment ledger, finds where TDS went wrong under the new Act, and shows what it costs to put right.</p><p style="font-size:.95rem; max-width:none">""" + AUTHOR + """</p></div>""", unsafe_allow_html=True)
    c1, c2 = st.columns([1, 3])
    if c1.button("Try the practice ledger", type="primary", width="stretch"):
        load_sample(); st.switch_page(P["dash"])
    c2.caption("The practice ledger is a fictional company with 97 vouchers from April to November 2026. Mistakes are planted in it on purpose.")
    st.subheader("Four steps, one click each")
    for col, (bg, t, x) in zip(st.columns(4), [
        (BLUE, "1. Read", "The app cleans the ledger. It checks dates, amounts and the format of each PAN."),
        (VIOLET, "2. Suggest", "A small AI model reads each narration and suggests the nature of payment. Doubtful ones are sent to you."),
        ("#b8430c", "3. Apply the law", "A rule engine applies section 393 limits, rates and codes. No AI touches the tax figure."),
        ("#007a62", "4. Report", "You get a dashboard, Excel working papers and a Word letter for the client.")]):
        col.markdown(f'<div class="step" style="background:{bg}"><b>{t}</b><span>{x}</span></div>', unsafe_allow_html=True)
    st.subheader("What changed for TDS on 1 April 2026")
    for col, (tone, l, v, n) in zip(st.columns(4), [
        ("blue", "Old sections 193 to 196D", "Section 393", "Residents, non-residents and any person: three tables"),
        ("violet", "Section number in the statement", "4-digit code", "194C is now 1023 or 1024"),
        ("orange", "Form 26Q", "Form 140", "Form 16A is now Form 131"),
        ("aqua", "Section 40(a)(ia)", "Section 35(b)(i)", "30% disallowance continues")]):
        tile(col, l, v, n, tone)
    st.caption("Built from the Income-tax Act, 2025 as amended by the Finance Act, 2026, and the Income-tax Rules, 2026. For professional use with review. Not a substitute for advice on a specific case.")


ALIASES = {"Date": ["voucher date", "vch date", "posting date", "txn date"], "Voucher No": ["voucher", "vch no", "vch no.", "voucher number", "doc no", "ref no"],
           "Party": ["party name", "vendor", "vendor name", "payee", "supplier", "name", "deductee"], "PAN": ["pan no", "pan number", "pan of deductee"],
           "Ledger": ["ledger name", "expense head", "account", "gl", "gl name"], "Narration": ["description", "particulars", "remarks", "details"],
           "Amount": ["taxable value", "taxable amount", "base amount", "gross amount", "amount paid", "debit"], "TDS Deducted": ["tds", "tds amount", "tax deducted"],
           "TDS Deposit Date": ["challan date", "deposit date", "date of deposit"], "Section Quoted": ["section", "section code", "tds section", "payment code"],
           "Declaration": ["declaration type"], "Certificate Rate %": ["ldc rate", "certificate rate", "lower rate"]}


def guess(cols):
    low = {str(c).strip().lower(): c for c in cols}
    return {k: next((low[a] for a in [k.lower()] + v if a in low), None) for k, v in ALIASES.items()}


def load_page():
    band("Load ledger", "Tell the app who is deducting, then upload the payment ledger. Everything stays on this computer.")
    p = st.session_state.get("profile") or E.Profile(name="")
    st.subheader("1. About the deductor")
    a, b, c = st.columns(3)
    name = a.text_input("Client name", p.name)
    ents = ["Company", "Firm / LLP", "Individual / HUF", "Trust / Society / Other"]
    entity = b.selectbox("Type of deductor", ents, ents.index(p.entity))
    as_on = c.date_input("Position as on", p.as_on, format="DD/MM/YYYY", help="Interest is worked out up to this date.")
    a, b, c = st.columns(3)
    t10 = a.toggle("Preceding year turnover above ₹10 crore", p.turnover_above_10cr, help="Needed for TDS on purchase of goods.")
    t1 = p.turnover_above_limit
    if entity == "Individual / HUF":
        t1 = b.toggle("Turnover above ₹1 crore, or profession above ₹50 lakh", t1)
    due = c.date_input("Due date of the income-tax return", p.return_due, format="DD/MM/YYYY", help="Section 263(1). 31 October for companies and audited accounts, 30 November for transfer pricing cases, 31 August for business without audit.")
    with st.expander("Quarterly statements and other settings"):
        filed = {}
        for col, (q, lab, _, _, d) in zip(st.columns(4), law.QUARTERS):
            filed[q] = col.date_input(f"{q} filed on (due {d:%d %b %Y})", p.statements_filed.get(q), format="DD/MM/YYYY", key=f"f{q}", help="Leave blank if not filed.")
        st.caption("A blank date means the statement is not filed. If its due date has passed, a late fee is worked out.")
        a, b = st.columns(2)
        rate = a.number_input("Client's income-tax rate (%)", 0.0, 50.0, float(p.tax_rate), 0.01, help="Used only to show the tax cost of a disallowance.")
        mm = b.radio("Count of months for interest", ["calendar", "elapsed"], ["calendar", "elapsed"].index(p.month_method), horizontal=True,
                     format_func={"calendar": "Each calendar month touched", "elapsed": "Date to date"}.get,
                     help="Calendar counting is the stricter view. 30 April to 8 May is 2 months by calendar and 1 month date to date.")
    prof = E.Profile(name or "Client", entity, t1, t10, as_on, due, rate, mm, filed)

    st.subheader("2. The ledger")
    left, right = st.columns([2, 1])
    up = left.file_uploader("Excel or CSV file", type=["xlsx", "csv"])
    right.download_button("Download blank format", reports.template(), "TDS_Lens_Ledger_Format.xlsx", width="stretch")
    buf = io.BytesIO(); sample.build().to_excel(buf, index=False)
    right.download_button("Download practice ledger", buf.getvalue(), "Practice_Ledger.xlsx", width="stretch")
    if right.button("Use the practice ledger", width="stretch"):
        load_sample(); st.switch_page(P["dash"])
    if up:
        try:
            if up.name.lower().endswith(".csv"):
                try: raw = pd.read_csv(up, dtype=str)
                except UnicodeDecodeError: up.seek(0); raw = pd.read_csv(up, dtype=str, encoding="cp1252")
            else:
                raw = pd.read_excel(up)
        except Exception:
            st.error("This file could not be opened. Save it again as .xlsx or .csv and upload it once more."); return
        g = guess(raw.columns)
        miss = [k for k in E.REQUIRED if not g[k]]
        with st.expander("Match the columns" + (f" (please choose: {', '.join(miss)})" if miss else " (matched automatically)"), expanded=bool(miss)):
            opts = [None] + list(raw.columns); m = {}; cs = st.columns(4)
            for i, k in enumerate(E.INPUT_COLUMNS):
                m[k] = cs[i % 4].selectbox(k + (" *" if k in E.REQUIRED else ""), opts, opts.index(g[k]) if g[k] else 0, format_func=lambda x: "Not in file" if x is None else str(x), key="m" + k)
        st.dataframe(raw.head(5), hide_index=True, width="stretch")
        if st.button("Check this ledger", type="primary", disabled=any(m[k] is None for k in E.REQUIRED)):
            try:
                load(pd.DataFrame({k: raw[v] for k, v in m.items() if v is not None}), prof=prof)
                st.switch_page(P["review"] if st.session_state.res["summary"]["needs_review"] else P["dash"])
            except ValueError as e:
                st.error(str(e))
    elif "df" in st.session_state:
        st.success(f"Loaded: {esc(st.session_state.profile.name)}, {len(st.session_state.df)} lines.")
        if st.button("Apply changed settings", type="primary"):
            st.session_state.profile = prof; recalc(); st.switch_page(P["dash"])
    if st.session_state.get("problems"):
        with st.expander(f"{len(st.session_state.problems)} points noticed while reading the file"):
            for x in st.session_state.problems[:100]:
                st.write("• " + x)


LABEL = {k: n.label for k, n in law.NATURES.items()}
KEY = {v: k for k, v in LABEL.items()}


def review_page():
    res = need_data()
    band("Review desk", "The AI suggests. You decide. Change any category and the tax is worked out again.")
    df = st.session_state.df
    g = df.groupby(["Ledger", "Narration", "Nature"], sort=False).agg(Lines=("Row", "size"), Amount=("Amount", "sum"), Confidence=("Confidence", "first"),
                                                                  Words=("AI Reason", "first"), Party=("Party", "first"), Reviewed=("Reviewed", "all")).reset_index()
    low = g[(g["Confidence"] < E.REVIEW_BELOW) & ~g["Reviewed"]]
    c = st.columns(3)
    tile(c[0], "Different narrations", len(g), f"in {len(df)} ledger lines", "blue")
    tile(c[1], "Suggested with confidence", int((g["Confidence"] >= E.REVIEW_BELOW).sum()), "you can still change them", "aqua")
    tile(c[2], "Waiting for your decision", len(low), f"worth {money(low['Amount'].sum())}", "orange")
    pick = st.radio("Show", ["Waiting for decision", "All narrations"], horizontal=True, index=0 if len(low) else 1)
    view = (low if pick.startswith("Waiting") else g.sort_values("Confidence")).copy()
    if view.empty:
        st.success("Nothing is waiting. Every narration has a category."); return
    view["Category"] = view["Nature"].map(LABEL); view["Confidence"] = (view["Confidence"] * 100).round()
    view["Accept"] = False
    ed = st.data_editor(inr(view[["Party", "Narration", "Amount", "Category", "Accept", "Confidence", "Ledger", "Lines", "Words"]], ["Amount"]), hide_index=True, width="stretch", key=f"ed{pick}{len(low)}{st.session_state.get('rev', 0)}",
                        disabled=["Party", "Ledger", "Narration", "Amount", "Lines", "Confidence", "Words"],
                        column_config={"Category": st.column_config.SelectboxColumn("Category (editable)", options=list(KEY), required=True, width="medium"),
                                       "Confidence": st.column_config.ProgressColumn("Confidence %", min_value=0, max_value=100, format="%d"),
                                       "Words": st.column_config.TextColumn("Words the AI relied on"), "Narration": st.column_config.TextColumn(width="medium"), "Party": st.column_config.TextColumn(width="medium"),
                                       "Amount": st.column_config.NumberColumn("Amount (₹)"),
                                       "Accept": st.column_config.CheckboxColumn("Accept as is", help="Tick to confirm the suggestion without changing it.")})
    if st.button("Save my decisions", type="primary"):
        n = 0
        for i, r in ed.iterrows():
            old = view.loc[i]
            if r["Category"] != old["Category"] or r["Accept"]:
                m = (df["Ledger"] == old["Ledger"]) & (df["Narration"] == old["Narration"]) & (df["Nature"] == old["Nature"])
                df.loc[m, "Nature"] = KEY[r["Category"]]; df.loc[m, "Reviewed"] = True; n += 1
        before = res["summary"]["shortfall"]; recalc(); st.session_state.rev = st.session_state.get("rev", 0) + 1
        after = st.session_state.res["summary"]["shortfall"]
        st.session_state.msg = (f"{n} decision{'s' if n > 1 else ''} saved. Tax not deducted " + (f"moved from {money(before)} to {money(after)}." if after != before else f"stays at {money(after)}.")) if n else "Nothing was changed. Pick a category or tick Accept first."
        st.rerun()
    if st.session_state.get("msg"):
        st.info(st.session_state.pop("msg"))


def dash_page():
    res = need_data(); s, p, L = res["summary"], res["profile"], res["lines"]
    band(f"Dashboard: {esc(p.name)}", f"Tax year 2026-27. Position on {p.as_on:%d %B %Y}. {s['lines']} lines, {s['payees']} payees, payments of {money(s['amount'])}.")
    if s["needs_review"]:
        a, b = st.columns([4, 1])
        a.warning(f"{s['needs_review']} lines worth {money(s['needs_review_amount'])} have an uncertain category. The figures below may change after your review.")
        if b.button("Open review desk", width="stretch"): st.switch_page(P["review"])
    c = st.columns(4)
    tile(c[0], "TDS required", money(s["required"]), f"{money(s['deducted'])} was deducted", "blue")
    tile(c[1], "Not or short deducted", money(s["shortfall"]), "Section 398(1)", "red")
    tile(c[2], "Deducted, not deposited", money(s["not_deposited"]), "Deposit at once", "orange")
    tile(c[3], "Lines handled correctly", f"{s['score']}%", f"{s['correct_lines']} of {s['liable_lines']} lines where TDS applied", "aqua")
    c = st.columns(4)
    tile(c[0], "Interest so far", money(s["interest"]), "Section 398(3)", "yellow")
    tile(c[1], "Late fee", money(s["fee"]), "Section 427", "yellow")
    tile(c[2], "Expense at risk of disallowance", money(s["disallowance"]), f"Avoidable till {p.return_due:%d %b %Y}", "violet")
    tile(c[3], "Wrong section or code quoted", s["code_errors"], f"{s['old_sections']} old sections, {s['code_errors'] - s['old_sections']} wrong codes", "blue")

    a, b = st.columns(2)
    with a:
        st.subheader("TDS required and deducted, by nature")
        g = L.groupby("Nature")[["TDS Required", "TDS Deducted"]].sum(); g = g[g.sum(axis=1) > 0].sort_values("TDS Required")
        f = go.Figure()
        for col, clr, nm in (("TDS Deducted", ORANGE, "Deducted"), ("TDS Required", BLUE, "Required")):
            f.add_bar(y=[LABEL[k] for k in g.index], x=g[col], orientation="h", name=nm, marker_color=clr, customdata=[money(v) for v in g[col]], hovertemplate="%{y}<br>" + nm + ": %{customdata}<extra></extra>")
        f.update_layout(legend_traceorder="reversed"); rupee_axis(f, "x", g.to_numpy().max() if len(g) else 0); show(f, 420, True)
    with b:
        st.subheader("Result of each line")
        v = L["Status"].value_counts(); v = v[[k for k in STATUS if k in v]][::-1]
        f = go.Figure(go.Bar(y=[f"{STATUS[k][1]} {k}" for k in v.index], x=v.values, orientation="h", marker_color=[STATUS[k][0] for k in v.index], text=v.values, textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{x} lines<extra></extra>"))
        f.update_xaxes(visible=False); show(f, 420)
    a, b = st.columns(2)
    with a:
        st.subheader("Payees with the largest gap")
        L2 = L.assign(Gap=L["Shortfall"] + L["Not Deposited"]); g = L2.groupby("Party")["Gap"].sum(); g = g[g > 0].nlargest(8)[::-1]
        if len(g):
            f = go.Figure(go.Bar(y=[k[:34] for k in g.index], x=g.values, orientation="h", marker_color=VIOLET, text=[money(x) for x in g], textposition="outside", cliponaxis=False, hovertemplate="%{y}: %{text}<extra></extra>"))
            f.update_xaxes(visible=False, range=[0, g.max() * 1.25]); show(f, 340)
        else: st.success("No gaps found.")
    with b:
        st.subheader("Gap by month of payment")
        m = L2.groupby(pd.to_datetime(L2["Date"]).dt.to_period("M"))["Gap"].sum()
        f = go.Figure(go.Bar(x=[x.strftime("%b") for x in m.index], y=m.values, marker_color=AQUA, text=[money(x) if x else "" for x in m], textposition="outside", cliponaxis=False, hovertemplate="%{x}: %{text}<extra></extra>"))
        f.update_traces(textfont_size=12, textangle=0, constraintext="none"); rupee_axis(f, "y", m.max() if len(m) else 0); show(f, 340)


def find_page():
    res = need_data(); L = res["lines"]
    band("Findings", "Pick any line to see why the app reached its result, with the section and page.")
    a, b, c = st.columns([2, 2, 2])
    pick = a.selectbox("Result", ["Needs action", "All lines"] + [k for k in STATUS if k in set(L["Status"])])
    sts = EXCEPTIONS if pick == "Needs action" else [] if pick == "All lines" else [pick]
    q = b.text_input("Search payee or narration")
    n = c.selectbox("Nature", ["All"] + sorted({LABEL[k] for k in L["Nature"]}))
    V = L[L["Status"].isin(sts)] if sts else L
    if q: V = V[V["Party"].str.contains(q, case=False, regex=False) | V["Narration"].str.contains(q, case=False, regex=False)]
    if n != "All": V = V[V["Nature"] == KEY[n]]
    if V.empty:
        st.info("No lines match. Remove a filter to see more."); return
    T = pd.DataFrame({"Date": V["Date"], "Party": V["Party"], "Result": [f"{STATUS[x][1]} {x}" for x in V["Status"]], "Amount": V["Amount"], "Rate %": V["Rate %"],
                      "Required": V["TDS Required"], "Deducted": V["TDS Deducted"], "Shortfall": V["Shortfall"], "Code": V["Payment Code"],
                      "Nature": V["Nature"].map(LABEL), "Narration": V["Narration"], "Voucher": V["Voucher No"]})
    T = inr(T, ["Amount", "Required", "Deducted", "Shortfall"]).format({"Rate %": "{:g}"}, subset=["Rate %"])
    cfg = {}
    cfg["Date"] = st.column_config.DateColumn(format="DD MMM YYYY")
    ev = st.dataframe(T, hide_index=True, width="stretch", height=360, on_select="rerun", selection_mode="single-row", column_config=cfg)
    st.caption(f"{len(V)} lines. Tick the box at the left of a line to see its explanation.")
    sel = ev.selection.rows; r = V.iloc[sel[0] if sel and sel[0] < len(V) else 0]
    nat = law.NATURES[r["Nature"]]; col = STATUS[r["Status"]]
    st.subheader(f"{r['Party']}, {r['Date']:%d %b %Y}")
    st.markdown(f'<span class="pill" style="background:{col[0]}">{col[1]} {r["Status"]}</span>', unsafe_allow_html=True)
    a, b = st.columns(2)
    a.markdown(f"""<div class="law"><div class="h">How the tax was worked out</div>
    <div class="p">{esc(nat.label)} | section {esc(nat.ref)}{f' | Act page {nat.page}' if nat.page else ''} | old section {esc(nat.old)} | code {r['Payment Code']}</div>
    {esc(r['Why'])}<br><br>Tax base {money(r['Taxable Base'])} at {r['Rate %']:g}% = <b>{money(r['TDS Required'])}</b>. Deducted: <b>{money(r['TDS Deducted'])}</b>.</div>""", unsafe_allow_html=True)
    x = [f"Shortfall: <b>{money(r['Shortfall'])}</b>"] if r["Shortfall"] else []
    if r["Not Deposited"]: x.append(f"Deducted but not deposited: <b>{money(r['Not Deposited'])}</b>")
    if r["Excess Deducted"]: x.append(f"Excess deducted: <b>{money(r['Excess Deducted'])}</b>")
    if r["Interest 1%"] + r["Interest 1.5%"]: x.append(f"Interest so far: <b>{money(r['Interest 1%'] + r['Interest 1.5%'])}</b>")
    if r["Disallowance 30%"]: x.append(f"Expense at risk: <b>{money(r['Disallowance 30%'])}</b> [s.35(b)(i)]")
    if r["Code Check"]: x.append(esc(r["Code Check"]))
    b.markdown(f"""<div class="law"><div class="h">What it means</div><div class="p">AI suggestion: {LABEL[r['AI Nature']]} ({r['Confidence']:.0%}){', words: ' + esc(r['AI Reason']) if r['AI Reason'] else ''}. {'Decided by you.' if r['Reviewed'] else ''}</div>
    {'<br>'.join(x) or 'No action is needed on this line.'}</div>""", unsafe_allow_html=True)


def cost_page():
    res = need_data(); s, p, I = res["summary"], res["profile"], res["interest"]
    band("Cost of delay", "What the gaps cost today, and what they will cost if nothing is done.")
    open_ = I[I["Type"].isin(["Not / short deducted", "Not deposited"])]
    fixed = I["Interest"].sum() - open_["Interest"].sum()
    def cost(d): return fixed + sum(r["Tax rounded (rule 269)"] * r["Rate %"] / 100 * E.months(r["From"], d, p.month_method) for _, r in open_.iterrows())
    a, b = st.columns([1, 2])
    with a:
        hi = max(date(2027, 10, 31), p.return_due)
        d = st.date_input("If the client pays on", p.as_on, min_value=p.as_on, max_value=max(hi, p.as_on), format="DD/MM/YYYY")
        c = cost(d)
        tile(st, "Interest payable by then", money(c), f"{money(c - s['interest'])} more than on {p.as_on:%d %b %Y}", "orange")
        tile(st, "Tax cost if the return due date is missed", money(s["tax_on_disallowance"]), f"{p.tax_rate:g}% on {money(s['disallowance'])}. Deduction returns in the year the tax is paid.", "violet")
        if s["short_exposure"]:
            tile(st, "Short-deduction cases", money(s["short_exposure"]), "30% exposure if the Department contends it. Courts differed on this under section 40(a)(ia).", "yellow")
    with b:
        st.subheader("Interest if payment is delayed")
        xs = [t.date() for t in pd.date_range(p.as_on, periods=11, freq="ME")]; ys = [cost(t) for t in xs]
        f = go.Figure(go.Scatter(x=[t.strftime("%b %Y") for t in xs], y=ys, mode="lines+markers", line=dict(color=ORANGE, width=3), marker=dict(size=9, line=dict(color="#fff", width=2)),
                                 customdata=[money(y) for y in ys], hovertemplate="Paid by end of %{x}<br>Interest %{customdata}<extra></extra>"))
        rupee_axis(f, "y", max(ys)); f.update_yaxes(rangemode="tozero"); f.update_layout(hovermode="x"); show(f, 360)
    st.subheader("Interest working")
    if len(I): st.dataframe(inr(I.rename(columns={"Tax rounded (rule 269)": "Rounded tax", "Payment Code": "Code", "Voucher No": "Voucher"}), ["Tax", "Rounded tax", "Interest"]), hide_index=True, width="stretch", column_config={k: st.column_config.DateColumn(format="DD MMM YYYY") for k in ("Date", "From", "To")})
    else: st.success("No interest is payable.")
    st.subheader("Quarterly statements")
    F = res["fees"].copy(); F["Filed On"] = [f"{x:%d %b %Y}" if x else "Not filed" for x in F["Filed On"]]
    st.dataframe(inr(F, ["Tax Deductible", "Fee u/s 427"]), hide_index=True, width="stretch", column_config={"Due Date": st.column_config.DateColumn(format="DD MMM YYYY")})


def ask_page():
    band("Ask the Act", "Search the Income-tax Act, 2025 and the Income-tax Rules, 2026 in plain English or by an old section number. Works offline.")
    ex = ["What is the 194C limit now?", "Interest for late deposit of TDS", "Rate when PAN is not given", "Is manpower supply a contract?", "Due date to deposit March TDS"]
    for c, e in zip(st.columns(len(ex)), ex):
        if c.button(e, width="stretch"): st.session_state.q = e
    q = st.text_input("Your question", key="q", placeholder="For example: TDS on partner remuneration")
    if not q: return
    lib = library(); hits, cards, qa = lib.search(q), lib.rate_cards(q), quick_answer(q)
    if qa: st.markdown(f'<div class="quick">{esc(qa[0])}<br><small>{esc(qa[1])}</small></div>', unsafe_allow_html=True)
    if cards: st.dataframe(pd.DataFrame(cards, columns=law.NAV_COLUMNS).drop(columns=["Checked by app"]), hide_index=True, width="stretch")
    if hits and llm_cfg().get("model"):
        if st.button("Write an answer with the connected AI", type="primary"):
            with st.spinner("Reading the passages..."):
                try: st.session_state.ans = (q, assistant.ask(llm_cfg(), q, hits))
                except assistant.LLMError as e: st.error(str(e))
        if st.session_state.get("ans", ("",))[0] == q:
            with st.container(border=True):
                st.write(st.session_state.ans[1]); st.caption("Written by the connected AI from the passages below. Check it against them.")
    if not hits: st.info("Nothing was found. Try other words, or a section number."); return
    st.subheader("Passages from the text")
    for h in hits:
        t = esc(h["text"][:700]) + ("..." if len(h["text"]) > 700 else "")
        st.markdown(f'<div class="law"><div class="h">{h["kind"]} {h["no"]}: {esc(h["title"])}</div><div class="p">Income-tax {"Act, 2025" if h["kind"] == "Section" else "Rules, 2026"}, ICAI edition, page {h["page"]}</div>{t}</div>', unsafe_allow_html=True)


def nav_page():
    band("Old to new", "Type the section you remember. See where it went, with the new code, form and page.")
    q = st.text_input("Old section, payment code or nature", placeholder="194J, 1024, rent...")
    N = pd.DataFrame(law.NAVIGATOR, columns=law.NAV_COLUMNS)
    if q: N = N[N.apply(lambda r: q.lower().replace(" ", "") in " ".join(map(str, r)).lower().replace(" ", ""), axis=1)]
    st.dataframe(N, hide_index=True, width="stretch", height=min(560, 38 + 35 * max(len(N), 1)))
    a, b = st.columns(2)
    a.subheader("Forms"); a.dataframe(pd.DataFrame(law.FORMS, columns=["Old form", "New form", "Purpose"]), hide_index=True, width="stretch")
    b.subheader("Consequences"); b.dataframe(pd.DataFrame(law.COMPLIANCE, columns=["Subject", "Old section", "New section", "Effect"]), hide_index=True, width="stretch")


def rep_page():
    res = need_data(); s, p = res["summary"], res["profile"]
    band("Reports", "Working papers for the file and a letter for the client. Read both before you send them.")
    if s["needs_review"]: st.warning(f"{s['needs_review']} lines still have an uncertain category. Finish the review desk first for a final report.")
    a, b = st.columns(2)
    firm = a.text_input("Firm name for the letter"); mem = b.text_input("Signing member's name")
    facts = "\n".join(reports.facts(res)); st.markdown("**Findings that go into the letter**"); st.markdown("\n".join("- " + x for x in facts.split("\n")))
    text = ""
    if llm_cfg().get("model"):
        if st.button("Improve the wording with the connected AI"):
            try: st.session_state.polished = assistant.polish(llm_cfg(), facts)
            except assistant.LLMError as e: st.error(str(e))
        if st.session_state.get("polished"):
            text = st.text_area("Summary paragraph (edit freely)", st.session_state.polished, height=170)
            st.caption("Only the totals above were sent to the AI. No party names or PANs. Check that every figure is unchanged.")
    safe = "".join(ch for ch in p.name if ch.isalnum() or ch == " ").strip().replace(" ", "_")[:40] or "Client"
    a, b = st.columns(2)
    a.download_button("Download Excel working papers", reports.excel(res), f"TDS_Working_{safe}.xlsx", type="primary", width="stretch")
    b.download_button("Download Word letter", reports.letter(res, firm, mem, text), f"TDS_Letter_{safe}.docx", type="primary", width="stretch")


def how_page():
    band("How it works", "What the AI does, what it does not do, and how far you can rely on it.")
    st.graphviz_chart("""digraph{rankdir=LR; bgcolor="transparent"; node[shape=box style="rounded,filled" fontname="Segoe UI" fontcolor=white color="#ffffff" margin="0.2,0.14"]; edge[color="#5b6478"];
    A[label="Reader\\ncleans the ledger" fillcolor="#1f6fcb"]; B[label="Classifier (AI)\\nsuggests the nature" fillcolor="#6a4ce2"]; C[label="Chartered Accountant\\ndecides doubtful items" fillcolor="#1b2559"];
    D[label="Rule engine\\nsection 393, 397, 398" fillcolor="#b8430c"]; E[label="Reporter\\nExcel and Word" fillcolor="#007a62"]; F[label="Law library\\nAct and Rules" fillcolor="#5b6478"]; A->B->C->D->E; B->D; F->D[style=dashed]}""", width="stretch")
    acc = accuracy(); ok = acc["correct"].sum(); sure = acc[acc["confidence"] >= E.REVIEW_BELOW]
    c = st.columns(3)
    tile(c[0], "Correct on unseen narrations", f"{ok} of {len(acc)}", "a test list kept apart from training", "violet")
    tile(c[1], "Correct when confident", f"{sure['correct'].sum()} of {len(sure)}", "confidence of 50% or more", "aqua")
    tile(c[2], "Training examples", len(read_csv("training_narrations.csv")[0]), "in data/training_narrations.csv", "blue")
    st.caption("Both lists were written for this project. Accuracy on a real client's narrations can be lower, so the review desk matters.")
    with st.expander("See the test list"): st.dataframe(acc, hide_index=True, width="stretch")
    a, b = st.columns(2)
    a.subheader("Safeguards"); a.markdown("- The ledger stays on this computer.\n- The AI never works out tax. The rule engine does.\n- Low-confidence items are held for the Chartered Accountant.\n- Every result shows its reason, section and page.\n- If an online AI is connected, it gets only your question and extracts from the law, or the report totals.")
    b.subheader("Limits"); b.markdown("- Salary and non-resident payments are not computed.\n- Property, cash withdrawal, winnings, virtual assets and some other items are in the finder but not in the engine.\n- Amounts must exclude GST.\n- TDS is taken as deducted on the voucher date.\n- Limits are tested only on the lines in the file.\n- Later notifications and circulars are not included.")
    st.caption(f"TDS Lens {__version__}. Capstone project, AICA Level 2. {AUTHOR}.")


P = {"home": st.Page(home, title="Home", icon=":material/home:", default=True), "load": st.Page(load_page, title="Load ledger", icon=":material/upload_file:", url_path="load"),
     "review": st.Page(review_page, title="Review desk", icon=":material/rule:", url_path="review"), "dash": st.Page(dash_page, title="Dashboard", icon=":material/dashboard:", url_path="dashboard"),
     "find": st.Page(find_page, title="Findings", icon=":material/search:", url_path="findings"), "cost": st.Page(cost_page, title="Cost of delay", icon=":material/schedule:", url_path="cost"),
     "rep": st.Page(rep_page, title="Reports", icon=":material/description:", url_path="reports"), "ask": st.Page(ask_page, title="Ask the Act", icon=":material/menu_book:", url_path="ask"),
     "nav": st.Page(nav_page, title="Old to new", icon=":material/swap_horiz:", url_path="old-to-new"), "how": st.Page(how_page, title="How it works", icon=":material/account_tree:", url_path="how")}
pg = st.navigation({"TDS Lens": [P["home"]], "Health check": [P[k] for k in ("load", "review", "dash", "find", "cost", "rep")], "Law": [P["ask"], P["nav"]], "About": [P["how"]]})
with st.sidebar.expander("Connect an AI (optional)"):
    who = st.selectbox("Service", list(assistant.PRESETS))
    url = st.text_input("Address", assistant.PRESETS[who], key="u" + who)
    mdl = st.text_input("Model name", key="llm_model", help="Copy the exact name from the service or from LM Studio.")
    key = st.text_input("Key", type="password", key="llm_key", help="Not needed for LM Studio. It is kept only until you close the app.")
    st.session_state.llm = {"url": url, "model": mdl, "key": key}
    st.caption("The app works fully without this.")
pg.run()
