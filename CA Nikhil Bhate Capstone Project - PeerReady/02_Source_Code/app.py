"""
PeerReady – Peer Review Readiness Assessor
ICAI AICA Level 2 capstone project.

Run:  streamlit run app.py      (or double-click start_app.bat on Windows)
"""
from __future__ import annotations

import datetime as dt
import io
import tempfile
import zipfile
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

from engine import (DOC_TYPE_LABELS, ai_summary, classify_documents, describe, load_config, load_dataset, map_manual,
                    remediation_plan, run_assessment, template_summary)
from engine import actionpack as ap
from engine.assess import findings_frame
from engine.report import build_excel, build_word_report

HERE = Path(__file__).parent
SAMPLE = HERE / "sample_data" / "Demo_Ledgerwise_and_Co"

st.set_page_config(page_title="PeerReady – Peer Review Readiness", page_icon="✅", layout="wide")
st.markdown("""<style>
.block-container{padding-top:1.2rem}
div[data-testid="stMetricValue"]{font-size:1.6rem}
.small{font-size:.85rem;color:#555}
</style>""", unsafe_allow_html=True)

checklist, rules = load_config()
ss = st.session_state


# --------------------------------------------------------------------------
# Sidebar
# --------------------------------------------------------------------------
def zip_folder(folder: Path) -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for p in folder.rglob("*"):
            if p.is_file():
                z.write(p, p.relative_to(folder.parent))
    return buf.getvalue()


with st.sidebar:
    st.title("✅ PeerReady")
    st.caption("Peer Review Readiness Assessor · ICAI Peer Review Guidelines 2022 · SQC 1")
    src = st.radio("Practice-unit data", ["Sample firm (demo)", "Upload firm data (.zip)"])
    folder = SAMPLE
    if src.startswith("Upload"):
        up = st.file_uploader("Zip with the same structure as the sample", type="zip")
        if up:
            tmp = Path(tempfile.mkdtemp())
            zipfile.ZipFile(up).extractall(tmp)
            hit = next(tmp.rglob("firm_profile.yaml"), None)
            folder = hit.parent if hit else None
            if not hit:
                st.error("firm_profile.yaml not found in the zip.")
        else:
            folder = None
    st.download_button("⬇ Sample data (zip)", zip_folder(SAMPLE), "PeerReady_sample_data.zip")

    st.divider()
    st.subheader("AI engine")
    prov = st.radio("Engine", ["Offline (keyword engine)", "Google Gemini (AI Studio key)"],
                    help="Offline needs no key, no internet and no credits.")
    ai = {"provider": "offline"}
    if prov.startswith("Google"):
        key = st.text_input("Gemini API key", type="password")
        gm = st.text_input("Model", "gemini-2.5-flash")
        if key:
            ai = {"provider": "gemini", "api_key": key, "model": gm}
        else:
            st.caption("No key entered – offline engine in use.")
    st.caption("🔒 Offline keeps everything on this computer. Gemini sends text to Google.")

    st.divider()
    st.subheader("Assessment settings")
    rp_end = pd.to_datetime(rules["review_period"]["end"]).date()
    as_of = st.date_input("Assessment as of", rp_end)
    mode = st.radio("Engagement coverage", ["Reviewer-style sample", "All engagements (full scan)"])
    size = st.number_input("Sample size", 1, 50, rules["sampling"]["sample_size"],
                           help="Set from the Peer Review Board's current sample selection criteria.")
    if not checklist.get("validated_by_reviewer"):
        st.warning("Checklist not yet validated by a peer reviewer (config/checklist.yaml).", icon="⚠️")

if folder is None:
    st.info("Upload a firm-data zip, or switch to the sample firm in the sidebar.")
    st.stop()

ds = load_dataset(folder)
key = f"{folder}"
if ss.get("key") != key:
    ss.clear()
    ss["key"] = key

manual_items = [i for i in checklist["firm_items"] if i["test"] == "manual"]
all_docs = pd.concat(ds.file_indexes.values()).document.unique() if ds.file_indexes else []

# Default (offline) results so the app always shows something
if "manual_map" not in ss:
    ss["manual_map"], _ = map_manual(ds.manual_sections, manual_items)
if "doc_types" not in ss:
    ss["doc_types"], _ = classify_documents(all_docs)
if "decl" not in ss:
    ss["decl"] = {k: v.get("answer") for k, v in (ds.profile.get("declarations") or {}).items()}

st.title(ds.profile.get("firm_name", "Practice unit"))
st.caption(f"FRN {ds.profile.get('frn','')} · Review period {rules['review_period']['start']} → "
           f"{rules['review_period']['end']} · Engine: {describe(ai)}")

tabs = st.tabs(["1 · Firm data", "2 · QC manual (AI)", "3 · Engagement files (AI)",
                "4 · Declarations", "5 · Results", "6 · Report", "7 · Action pack"])

# --------------------------------------------------------------------------
with tabs[0]:
    c = st.columns(4)
    c[0].metric("Partners", len(ds.profile.get("partners", {})))
    c[1].metric("Staff", len(ds.staff))
    c[2].metric("Assurance engagements", len(ds.register))
    c[3].metric("QC manual sections", len(ds.manual_sections))
    st.subheader("Engagement register")
    st.dataframe(ds.register, hide_index=True, use_container_width=True)
    st.subheader("Staff register")
    st.dataframe(ds.staff, hide_index=True, use_container_width=True)

# --------------------------------------------------------------------------
with tabs[1]:
    st.markdown("The AI reads the QC manual and maps it to each policy requirement, quoting the evidence. "
                "**Review and correct the status column before scoring** – you remain the decision-maker.")
    if st.button("🤖 Analyse QC manual", type="primary"):
        with st.spinner("Reading the manual…"):
            res, warn = map_manual(ds.manual_sections, manual_items, ai)
        ss["manual_map"] = res
        if warn:
            st.warning(warn)
    q = {i["id"]: i["question"] for i in manual_items}
    mdf = pd.DataFrame(ss["manual_map"])
    mdf.insert(1, "requirement", mdf.id.map(q))
    edited = st.data_editor(
        mdf, hide_index=True, use_container_width=True, key="mm_edit",
        column_config={"status": st.column_config.SelectboxColumn("status", options=["Present", "Partial", "Missing"]),
                       "evidence": st.column_config.TextColumn(width="large")},
        disabled=["id", "requirement", "section", "evidence", "method"])
    ss["manual_map"] = edited.drop(columns="requirement").to_dict("records")
    with st.expander("View QC manual text"):
        for h, b in ds.manual_sections:
            st.markdown(f"**{h}**  \n{b}")

# --------------------------------------------------------------------------
with tabs[2]:
    st.markdown("File names in each engagement file are messy. The AI classifies each document into a standard "
                "evidence type (engagement letter, materiality, EQCR …). Correct any row before scoring.")
    if st.button("🤖 Classify engagement documents", type="primary"):
        with st.spinner("Classifying documents…"):
            res, warn = classify_documents(all_docs, ai)
        ss["doc_types"] = res
        if warn:
            st.warning(warn)
    eng = st.selectbox("Engagement", list(ds.file_indexes),
                       format_func=lambda e: f"{e} – {ds.register.set_index('eng_id').loc[e, 'client']}")
    idx = ds.file_indexes[eng].copy()
    idx.insert(1, "evidence_type", idx.document.map(ss["doc_types"]))
    ed = st.data_editor(idx, hide_index=True, use_container_width=True, key=f"doc_{eng}",
                        column_config={"evidence_type": st.column_config.SelectboxColumn(
                            "evidence_type", options=list(DOC_TYPE_LABELS))},
                        disabled=[c for c in idx.columns if c != "evidence_type"])
    for n, t in zip(ed.document, ed.evidence_type):
        ss["doc_types"][n] = t

# --------------------------------------------------------------------------
with tabs[3]:
    st.markdown("Items that cannot be tested from documents are answered by the practice unit.")
    for it in [i for i in checklist["firm_items"] if i["test"] == "declaration"]:
        cur = ss["decl"].get(it["id"]) or "No"
        ss["decl"][it["id"]] = st.radio(f"**{it['id']}** – {it['question']}", ["Yes", "No"],
                                        index=0 if cur == "Yes" else 1, horizontal=True, key=f"d_{it['id']}")

# --------------------------------------------------------------------------
result = run_assessment(ds, checklist, rules, ss["manual_map"], ss["doc_types"], as_of, ss["decl"],
                        mode="all" if mode.startswith("All") else "sample", sample_size=int(size))
sc = result["scores"]
fdf = findings_frame(result["findings"])
gaps = fdf[fdf.status.isin(["Gap", "Partial"])]

with tabs[4]:
    col = {"green": "#1e7b34", "amber": "#d08a00", "red": "#b01e1e"}[sc["colour"]]
    a, b = st.columns([1, 2])
    with a:
        g = go.Figure(go.Indicator(mode="gauge+number", value=sc["overall"],
                                   number={"suffix": "/100"}, title={"text": sc["band"]},
                                   gauge={"axis": {"range": [0, 100]}, "bar": {"color": col},
                                          "steps": [{"range": [0, 65], "color": "#f6d5d5"},
                                                    {"range": [65, 85], "color": "#fbe9c6"},
                                                    {"range": [85, 100], "color": "#d6eedb"}]}))
        g.update_layout(height=260, margin=dict(t=40, b=0, l=35, r=45))
        st.plotly_chart(g, use_container_width=True)
        m = st.columns(2)
        m[0].metric("Gaps", len(gaps))
        m[1].metric("High severity", int((gaps.severity == "high").sum()))
    with b:
        el = pd.DataFrame([{"element": f"{k} {sc['names'][k]}", "score": v} for k, v in sc["elements"].items()])
        bar = go.Figure(go.Bar(x=el.score, y=el.element, orientation="h", text=el.score,
                               marker_color=["#1e7b34" if v >= 85 else "#d08a00" if v >= 65 else "#b01e1e" for v in el.score]))
        bar.update_layout(height=300, xaxis_range=[0, 100], margin=dict(t=10, b=10, l=10, r=10),
                          yaxis=dict(autorange="reversed"))
        st.plotly_chart(bar, use_container_width=True)

    st.subheader("Engagements selected for review")
    reg = ds.register.set_index("eng_id")
    st.dataframe(pd.DataFrame([{"engagement": e, "client": reg.loc[e, "client"], "type": reg.loc[e, "engagement_type"],
                                "partner": reg.loc[e, "partner"], "reason": result["sample_reasons"][e]}
                               for e in result["sample"]]), hide_index=True, use_container_width=True)

    st.subheader("Gap register")
    sev = st.multiselect("Severity", ["high", "medium", "low"], ["high", "medium", "low"])
    st.dataframe(gaps[gaps.severity.isin(sev)][["scope", "check_id", "severity", "status", "question", "evidence", "recommendation"]],
                 hide_index=True, use_container_width=True)
    with st.expander("All checks (including passes)"):
        st.dataframe(fdf, hide_index=True, use_container_width=True)
    st.subheader("Remediation plan")
    st.dataframe(remediation_plan(result["findings"], as_of), hide_index=True, use_container_width=True)

# --------------------------------------------------------------------------
with tabs[5]:
    order = sorted(((sc["names"][k], v) for k, v in sc["elements"].items()), key=lambda kv: kv[1])
    top = [f.recommendation for f in result["findings"] if f.status == "Gap" and f.severity == "high"]
    default = template_summary(ds.profile.get("firm_name"), sc["overall"], sc["band"], order, len(gaps),
                               int((gaps.severity == "high").sum()), top)
    if st.button("🤖 Draft executive summary with AI", disabled=ai["provider"] == "offline"):
        payload = dict(firm=ds.profile.get("firm_name"), overall=sc["overall"], band=sc["band"],
                       element_scores={sc["names"][k]: v for k, v in sc["elements"].items()},
                       gaps=gaps[["scope", "check_id", "severity", "evidence"]].to_dict("records"))
        try:
            ss["summary"] = ai_summary(payload, ai)
        except Exception as e:
            st.warning(f"AI call failed ({e.__class__.__name__}); template summary kept.")
    if ai["provider"] == "offline":
        st.caption("Choose Local LLM or Gemini in the sidebar to let AI draft the summary; the template below is used offline.")
    summary = st.text_area("Executive summary (edit freely)", ss.get("summary", default), height=200)
    c1, c2 = st.columns(2)
    c1.download_button("⬇ Readiness report (Word)", build_word_report(ds, result, checklist, rules, summary),
                       "PeerReady_Readiness_Report.docx", type="primary")
    c2.download_button("⬇ Gap register & plan (Excel)", build_excel(ds, result), "PeerReady_Gap_Register.xlsx")
    st.markdown('<p class="small">Self-assessment aid only – not a peer review opinion. Parameters marked '
                '"verify" in config/rules.yaml must be confirmed from ICAI / statutory sources before use.</p>',
                unsafe_allow_html=True)

# --------------------------------------------------------------------------
with tabs[6]:
    st.markdown("Turn the remediation plan into **calendar reminders, draft e-mails to each partner and a phone "
                "tracker** – no cloud account, no API key, no credits.")
    c = st.columns([1, 1, 2])
    start = c[0].date_input("Plan start date", dt.date.today(), help="Targets: High +30, Medium +60, Low +90 days")
    sender = c[1].text_input("Sender e-mail (optional)", "")
    plan = ap.build_plan(result["findings"], ds, start)
    if plan.empty:
        st.success("No gaps – nothing to plan.")
        st.stop()
    partners = list(ds.profile.get("partners", {}).values())
    emails = {ds.profile["partners"][k]: v for k, v in (ds.profile.get("partner_emails") or {}).items()}
    st.subheader("1 · Review owners and dates")
    st.caption("Owners are assigned automatically: firm-level gaps → QC partner (independence items → independence "
               "partner); engagement-file gaps → that engagement's partner. Change any row before exporting.")
    ed = st.data_editor(
        plan[["priority", "scope", "check_id", "action", "owner", "target_date"]], hide_index=True,
        use_container_width=True, key=f"plan_{start}",
        column_config={"owner": st.column_config.SelectboxColumn("owner", options=partners, required=True),
                       "target_date": st.column_config.DateColumn("target_date", required=True),
                       "action": st.column_config.TextColumn(width="large")},
        disabled=["priority", "scope", "check_id"])
    plan["owner"], plan["target_date"], plan["action"] = ed["owner"], ed["target_date"], ed["action"]
    plan["owner_email"] = plan.owner.map(emails).fillna("")
    by = plan.groupby("owner").agg(actions=("id", "count"), high=("priority", lambda x: int((x == "High").sum())),
                                   first_due=("target_date", "min")).reset_index()
    st.dataframe(by, hide_index=True, use_container_width=True)

    pid = ap.plan_id(ds, result, start)
    firm = ds.profile.get("firm_name", "")
    st.subheader("2 · Export")
    d = st.columns(4)
    d[0].download_button("📅 Calendar (.ics)", ap.build_ics(plan, firm, pid), "PeerReady_actions.ics", "text/calendar",
                         help="Double-click to add all actions to Outlook / Google / Apple Calendar with 3-day reminders")
    em = ap.build_emails(plan, firm, pid, sender)
    zbuf = io.BytesIO()
    with zipfile.ZipFile(zbuf, "w") as z:
        for n, b in em.items():
            z.writestr(n, b)
    d[1].download_button(f"✉ {len(em)} draft e-mails (.zip)", zbuf.getvalue(), "PeerReady_draft_emails.zip",
                         help="One .eml per partner – opens in Outlook as a draft with their calendar attached")
    d[2].download_button("📱 Tracker plan (.json)", ap.tracker_plan(plan, ds, result, pid), "PeerReady_tracker_plan.json",
                         "application/json", help="Import into the PeerReady Tracker app")
    d[3].download_button("📦 Complete action pack", ap.pack_zip(plan, ds, result, pid, sender),
                         f"PeerReady_Action_Pack_{pid}.zip", type="primary")
    st.caption(f"Plan reference **{pid}** · Tracker: double-click `start_tracker.bat` (opens http://localhost:8600) "
               "or use the hosted link – then *Import plan*.")

    st.subheader("3 · Import progress from the Tracker")
    up = st.file_uploader("Progress file exported from the Tracker (PeerReady_progress_….json)", type="json")
    if up:
        try:
            meta, prog = ap.read_progress(up.getvalue(), pid)
            sm = ap.progress_summary(prog)
            m = st.columns(5)
            m[0].metric("Done", f"{sm['done']}/{sm['total']}", f"{sm['pct_done']}%")
            m[1].metric("In progress", sm["in_progress"])
            m[2].metric("Open", sm["open"])
            m[3].metric("Overdue", sm["overdue"])
            m[4].metric("High still open", sm["high_open"])
            g1, g2 = st.columns([1, 2])
            pie = go.Figure(go.Pie(labels=["Done", "In progress", "Open"], values=[sm["done"], sm["in_progress"], sm["open"]],
                                   hole=.55, marker_colors=["#15803d", "#d08a00", "#94a3b8"], sort=False))
            pie.update_layout(height=260, margin=dict(t=10, b=10, l=10, r=10), showlegend=True)
            g1.plotly_chart(pie, use_container_width=True, config={"displayModeBar": False})
            po = prog.groupby("owner").apply(lambda x: pd.Series({"done": int((x.status == "Done").sum()), "total": len(x)}),
                                             include_groups=False).reset_index()
            bar = go.Figure([go.Bar(name="Done", y=po.owner, x=po.done, orientation="h", marker_color="#15803d"),
                             go.Bar(name="Remaining", y=po.owner, x=po.total - po.done, orientation="h", marker_color="#cbd5e1")])
            bar.update_layout(barmode="stack", height=260, margin=dict(t=10, b=10, l=10, r=10))
            g2.plotly_chart(bar, use_container_width=True, config={"displayModeBar": False})
            st.dataframe(prog[["priority", "scope", "check_id", "action", "owner", "target_date", "status", "comment", "updated_at"]]
                         if "updated_at" in prog else prog, hide_index=True, use_container_width=True)
            st.caption(f"Progress exported {meta.get('exported_at', '')} from the Tracker for plan {meta.get('plan_id')}.")
        except ValueError as e:
            st.error(str(e))
