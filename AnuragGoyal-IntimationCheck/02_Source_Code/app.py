"""
IntimationCheck - Income Tax Refund and Demand Tracker
Streamlit app. Run with:   streamlit run app.py
"""
import pandas as pd
import streamlit as st

from intimationcheck.core import (ADJUSTED, CLOSED, HEADS, HEAD_KEYS, REFUND_PENDING,
                                  SHORT_CREDIT, STATUSES, RULES, HEAD_LABELS, Case,
                                  action_note, client_note, compare, dashboard_counts,
                                  refund_shortfall, status, suggested_actions)
from intimationcheck.importers import (PdfPasswordError, json_passwords, mask_pan, merge, password_candidates,
                                       read_filed, read_intimation, valid_pan)
from intimationcheck.portal_helper import PortalSession, classify
from intimationcheck.sample_cases import sample_cases
from intimationcheck.storage import (cases_from_csv, cases_to_csv, export_workbook,
                                     load_cases, save_cases)

st.set_page_config(page_title="IntimationCheck", page_icon="📑", layout="wide")

STATUS_COLOUR = {
    "Matched": "#2e7d32", "Adjusted, action needed": "#c62828", "Refund pending": "#ef6c00",
    "Refund received": "#1565c0", "Short credit": "#ad1457", "Closed": "#616161",
}


def get_cases():
    if "cases" not in st.session_state:
        st.session_state.cases = load_cases()
    return st.session_state.cases


def persist():
    save_cases(st.session_state.cases)


def badge(s):
    return (f"<span style='background:{STATUS_COLOUR[s]};color:white;padding:2px 8px;"
            f"border-radius:10px;font-size:0.85em'>{s}</span>")


def rupees(x):
    return f"₹ {x:,.0f}"


def pick_case(cases, key):
    refs = [c.ref for c in cases]
    default = refs.index(st.session_state.get("selected", refs[0])) if st.session_state.get("selected") in refs else 0
    ref = st.selectbox("Client", refs, index=default, key=key,
                       format_func=lambda r: f"{r} - {status(next(c for c in cases if c.ref == r))}")
    st.session_state.selected = ref
    return next(c for c in cases if c.ref == ref)


cases = get_cases()

st.sidebar.title("📑 IntimationCheck")
st.sidebar.caption("Income Tax Refund & Demand Tracker\n\nCompares the ITR as filed with the "
                   "section 143(1) intimation and tracks the refund to the bank.")
page = st.sidebar.radio("Screen", ["Dashboard", "Upload documents", "Client list", "Entry",
                                   "Comparison & action note",
                                   "Refund tracker", "Export", "Rules"])
st.sidebar.divider()
if st.sidebar.button("Load 7 fictional sample cases"):
    st.session_state.cases = sample_cases()
    persist()
    st.rerun()
up = st.sidebar.file_uploader("Import clients from CSV", type="csv")
if up is not None and st.sidebar.button("Import CSV"):
    new = cases_from_csv(up)
    existing = {c.ref for c in cases}
    st.session_state.cases += [c for c in new if c.ref not in existing]
    persist()
    st.sidebar.success(f"Imported {len([c for c in new if c.ref not in existing])} case(s)")
    st.rerun()
st.sidebar.caption("No PAN or login is stored. Use a short client reference.")

if not cases and page not in ("Entry", "Rules", "Upload documents"):
    st.title("Welcome to IntimationCheck")
    st.info("No cases yet. Load the sample cases from the sidebar, import a CSV, or add a case on the Entry screen.")
    st.stop()

# ---------------------------------------------------------------- Dashboard
if page == "Dashboard":
    st.title("Dashboard")
    counts = dashboard_counts(cases)
    cols = st.columns(len(STATUSES))
    for col, s in zip(cols, STATUSES):
        col.markdown(f"<div style='border-left:6px solid {STATUS_COLOUR[s]};padding:6px 10px'>"
                     f"<div style='font-size:0.85em'>{s}</div>"
                     f"<div style='font-size:1.8em;font-weight:700'>{counts[s]}</div></div>",
                     unsafe_allow_html=True)
    st.subheader("Cases that need action")
    need = [c for c in cases if status(c) in (ADJUSTED, SHORT_CREDIT, REFUND_PENDING)]
    if not need:
        st.success("Nothing waiting. All cases are matched, received or closed.")
    for c in need:
        acts = suggested_actions(c)
        st.markdown(f"**{c.ref}** · AY {c.assessment_year} · {c.itr_form} &nbsp; {badge(status(c))}<br>"
                    f"<small>Next step: {acts[0] if acts else '-'}</small>", unsafe_allow_html=True)
    st.subheader("Refund position")
    due = sum(max(c.processed['refund'], 0) for c in cases if status(c) != CLOSED)
    got = sum(c.refund_credited or 0 for c in cases if status(c) != CLOSED)
    demand = sum(-min(c.processed['refund'], 0) for c in cases if status(c) != CLOSED)
    m1, m2, m3 = st.columns(3)
    m1.metric("Refunds per intimations", rupees(due))
    m2.metric("Refunds credited", rupees(got))
    m3.metric("Demands raised", rupees(demand))

# ---------------------------------------------------------------- Upload documents
elif page == "Upload documents":
    st.title("Upload documents")
    st.caption("Upload the files downloaded from the e-filing portal. The figures are read for you; "
               "check them, then save the case.")
    with st.container(border=True):
        st.markdown("**Open the password-protected PDFs**")
        st.caption("Not needed if you upload the ITR JSON: the PAN and date of birth are taken from it. "
                   "Portal PDFs open with the PAN in lower case followed by the date of birth as DDMMYYYY. "
                   "The PAN and date of birth are used only in this session to open the files. "
                   "They are not saved to disk. Only a masked PAN (e.g. AAXXXXXX9Z) is kept as the client reference.")
        from datetime import date as _date
        k1, k2, k3 = st.columns(3)
        pan = k1.text_input("PAN", max_chars=10, type="password", key="up_pan").strip().upper()
        dob = k2.date_input("Date of birth / incorporation", value=None, min_value=_date(1900, 1, 1),
                            max_value=_date.today(), format="DD/MM/YYYY", key="up_dob")
        other_pw = k3.text_input("Or type the PDF password", type="password", key="up_pw")
        if pan and not valid_pan(pan):
            st.warning("That does not look like a valid PAN (5 letters, 4 digits, 1 letter).")
    portal = st.session_state.setdefault("portal", PortalSession())
    with st.expander("Get the files from the income-tax portal", expanded=portal.running):
        st.caption("Opens the e-filing portal in a new tab of your normal browser and watches your Downloads "
                   "folder. Log in to the portal as usual (PAN, password, OTP: the app never sees them), then "
                   "download the ITR JSON / ITR-V and the intimation. New files are picked up here automatically. "
                   "Files stay in your Downloads folder.")
        from intimationcheck.portal_helper import default_downloads_folder
        folder = st.text_input("Downloads folder", str(default_downloads_folder()), disabled=portal.running)
        b1, b2, b3 = st.columns(3)
        if b1.button("Open portal and watch downloads", disabled=portal.running):
            portal.start(folder)
            st.rerun()
        if b2.button("Refresh"):
            st.rerun()
        if b3.button("Stop watching", disabled=not portal.running):
            portal.stop()
            st.rerun()
        if portal.error:
            st.error(portal.error)
        st.write(f"**Status:** {portal.status}")
        caught = st.session_state.setdefault("portal_files", [])
        caught += portal.take_files()
        if caught:
            st.write("Files caught: " + ", ".join(n for n, _ in caught))
            if st.button("Clear caught files"):
                st.session_state.portal_files = []
                st.rerun()
    u1, u2 = st.columns(2)
    filed_file = u1.file_uploader("Return as filed: ITR JSON (best) or ITR-V PDF", type=["json", "pdf"])
    int_file = u2.file_uploader("Intimation under section 143(1) (PDF)", type=["pdf"])
    caught = st.session_state.get("portal_files", [])
    if st.button("Read documents", type="primary", disabled=not (filed_file or int_file or caught)):
        pws = password_candidates(pan if valid_pan(pan) else "", dob, other_pw)
        fr = ir = None
        try:
            filed_src = (filed_file.name, filed_file.getvalue()) if filed_file else None
            int_src = int_file.getvalue() if int_file else None
            # PAN and date of birth from the ITR JSON open the intimation PDF without typing them.
            from_json = json_passwords(([filed_src] if filed_src else []) + list(caught))
            if from_json:
                pws = from_json + [p for p in pws if p not in from_json]
                st.toast("Using the PAN and date of birth from the ITR JSON to open the PDF")
            if caught and not (filed_src and int_src):
                c_filed, c_int = classify(caught, pws)
                filed_src = filed_src or c_filed
                int_src = int_src or (c_int[1] if c_int else None)
            if filed_src:
                fr = read_filed(filed_src[0], filed_src[1], pws)
            if int_src:
                ir = read_intimation(int_src, pws)
            if not (fr or ir):
                raise ValueError("No ITR JSON, ITR-V or intimation found among the files.")
            st.session_state.portal_files = []
            st.session_state.upload_result = merge(fr, ir)
            st.session_state.upload_result["sources"] = [x.kind for x in (fr, ir) if x]
            st.session_state.upload_result["pan_masked"] = (mask_pan(pan) if valid_pan(pan)
                                                            else st.session_state.upload_result["pan_masked"])
        except PdfPasswordError as e:
            st.error(str(e))
        except Exception as e:  # unreadable or unexpected file
            st.error(f"Could not read the file: {e}")
        finally:
            # Forget the credentials as soon as the files are read.
            for k in ("up_pan", "up_dob", "up_pw"):
                st.session_state.pop(k, None)
            pws = None
    res = st.session_state.get("upload_result")
    if res:
        st.success("Read from: " + ", ".join({"json": "ITR JSON", "itrv": "ITR-V",
                                               "intimation": "intimation"}[s] for s in res["sources"]))
        for n in res["notes"]:
            st.info(n)
        m1, m2, m3, m4 = st.columns(4)
        ref = m1.text_input("Client reference", res["pan_masked"] or "")
        ay = m2.text_input("Assessment year", res["assessment_year"])
        itr = m3.text_input("ITR form", res["itr_form"] or "ITR-1")
        filed_on = m4.text_input("Date filed", res["date_filed"])
        grid = pd.DataFrame({"Head": [HEAD_LABELS[k] for k in HEAD_KEYS],
                             "As filed": [res["filed"][k] for k in HEAD_KEYS],
                             "As processed": [res["processed"][k] for k in HEAD_KEYS]})
        st.caption("Check the figures and correct any cell before saving. Refund is positive; tax payable is negative.")
        edited = st.data_editor(grid, hide_index=True, disabled=["Head"], width="stretch", height=670)
        if st.button("Save case and compare", type="primary"):
            if not ref.strip():
                st.error("Enter a client reference.")
            else:
                new = Case(ref.strip(), ay.strip(), itr.strip(), filed_on.strip(),
                           {k: float(v) for k, v in zip(HEAD_KEYS, edited["As filed"])},
                           {k: float(v) for k, v in zip(HEAD_KEYS, edited["As processed"])})
                st.session_state.cases = [c for c in cases if c.ref != new.ref] + [new]
                st.session_state.selected = new.ref
                st.session_state.pop("upload_result", None)
                persist()
                st.success(f"Saved {new.ref}: {status(new)}. Open 'Comparison & action note' to review it.")

# ---------------------------------------------------------------- Client list
elif page == "Client list":
    st.title("Client list")
    df = pd.DataFrame([{
        "Client ref": c.ref, "AY": c.assessment_year, "ITR": c.itr_form, "Filed on": c.date_filed,
        "Status": status(c), "Flags": sum(d.flagged for d in compare(c)),
        "Refund as filed": c.filed["refund"], "Refund in intimation": c.processed["refund"],
    } for c in cases])
    st.dataframe(df, hide_index=True, width="stretch")
    with st.expander("Delete a case"):
        ref = st.selectbox("Case to delete", [c.ref for c in cases])
        if st.button("Delete", type="secondary"):
            st.session_state.cases = [c for c in cases if c.ref != ref]
            persist()
            st.rerun()

# ---------------------------------------------------------------- Entry
elif page == "Entry":
    st.title("Entry: as filed vs as processed")
    mode = st.radio("Mode", ["Edit existing case", "New case"], horizontal=True,
                    index=0 if cases else 1)
    if mode == "Edit existing case" and cases:
        case = pick_case(cases, "entry_pick")
    else:
        case = Case(ref="", assessment_year="2025-26")
    with st.form("entry"):
        c1, c2, c3, c4 = st.columns(4)
        ref = c1.text_input("Client reference (no PAN)", case.ref)
        ay = c2.text_input("Assessment year", case.assessment_year)
        forms = ["ITR-1", "ITR-2", "ITR-3", "ITR-4", "ITR-5", "ITR-6", "ITR-7"]
        itr = c3.selectbox("ITR form", forms, index=forms.index(case.itr_form) if case.itr_form in forms else 0)
        filed_on = c4.text_input("Date filed (YYYY-MM-DD)", case.date_filed)
        st.caption("Refund is positive; tax payable is negative.")
        h = st.columns([3, 2, 2])
        h[0].markdown("**Head**")
        h[1].markdown("**As filed (₹)**")
        h[2].markdown("**As processed in intimation (₹)**")
        filed, processed = {}, {}
        group = None
        for key, label, grp, _ in HEADS:
            if grp != group:
                st.markdown(f"*{grp}*")
                group = grp
            r = st.columns([3, 2, 2])
            r[0].write(label)
            filed[key] = r[1].number_input(label, value=float(case.filed[key]), step=100.0,
                                           key=f"f_{key}", label_visibility="collapsed")
            processed[key] = r[2].number_input(label, value=float(case.processed[key]), step=100.0,
                                               key=f"p_{key}", label_visibility="collapsed")
        if st.form_submit_button("Save case", type="primary"):
            if not ref.strip():
                st.error("Enter a client reference.")
            else:
                new = Case(ref.strip(), ay.strip(), itr, filed_on.strip(), filed, processed,
                           case.refund_credited, case.credit_date, case.refund_interest_received,
                           case.closed, case.close_note)
                st.session_state.cases = [c for c in cases if c.ref not in (case.ref, new.ref)] + [new]
                st.session_state.selected = new.ref
                persist()
                st.success(f"Saved {new.ref}: {status(new)}")

# ---------------------------------------------------------------- Comparison
elif page == "Comparison & action note":
    st.title("Comparison")
    case = pick_case(cases, "cmp_pick")
    st.markdown(f"Status: {badge(status(case))}", unsafe_allow_html=True)
    rows = compare(case)
    only = st.toggle("Show flagged heads only", value=True)
    df = pd.DataFrame([{
        "Head": d.label, "As filed": d.filed, "As processed": d.processed, "Difference": d.difference,
        "Flag": ("⚠ adverse" if d.adverse else "✓ favourable") if d.flagged else "",
        "Likely reason": d.reason, "Suggested action": d.action, "Source to check": d.source,
    } for d in rows if d.flagged or not only])
    if df.empty:
        st.success("No differences above ₹10. The intimation matches the return.")
    else:
        st.dataframe(df, hide_index=True, width="stretch", column_config={
            "As filed": st.column_config.NumberColumn(format="%,.0f"),
            "As processed": st.column_config.NumberColumn(format="%,.0f"),
            "Difference": st.column_config.NumberColumn(format="%+,.0f")})
    st.subheader("Suggested next steps")
    for a in suggested_actions(case) or ["None - accept the intimation."]:
        st.markdown(f"- {a}")
    st.subheader("Action note (draft)")
    if any(d.adverse for d in rows):
        ca = st.text_input("Signed by", "[CA name, membership no.]")
        st.text_area("Edit before use", action_note(case, ca), height=380)
    else:
        st.info("No adverse differences, so no rectification request is needed.")
    st.subheader("Close the case")
    note = st.text_input("Closing note", case.close_note)
    cc1, cc2 = st.columns(2)
    if cc1.button("Mark as closed"):
        case.closed, case.close_note = True, note
        persist()
        st.rerun()
    if case.closed and cc2.button("Reopen"):
        case.closed = False
        persist()
        st.rerun()

# ---------------------------------------------------------------- Refund tracker
elif page == "Refund tracker":
    st.title("Refund tracker")
    df = pd.DataFrame([{
        "Client ref": c.ref, "Expected (as filed)": c.filed["refund"],
        "Per intimation": c.processed["refund"],
        "Credited": c.refund_credited, "Credit date": c.credit_date,
        "Interest on refund received": c.refund_interest_received,
        "Short by": refund_shortfall(c) if c.refund_credited is not None else None,
        "Status": status(c),
    } for c in cases if c.filed["refund"] > 0 or c.processed["refund"] > 0])
    st.dataframe(df, hide_index=True, width="stretch")
    st.subheader("Record a bank credit")
    case = pick_case(cases, "ref_pick")
    with st.form("credit"):
        a, b, c_ = st.columns(3)
        amt = a.number_input("Amount credited (₹)", value=float(case.refund_credited or 0), step=100.0)
        dt = b.text_input("Credit date (YYYY-MM-DD)", case.credit_date)
        intr = c_.number_input("Interest on refund received (₹)", value=float(case.refund_interest_received), step=10.0)
        if st.form_submit_button("Save credit", type="primary"):
            case.refund_credited = amt if amt > 0 else None
            case.credit_date, case.refund_interest_received = dt, intr
            persist()
            st.success(f"Saved. Status: {status(case)}")
            st.rerun()

# ---------------------------------------------------------------- Export
elif page == "Export":
    st.title("Export")
    st.download_button("⬇ Excel working paper (all cases)", export_workbook(cases),
                       file_name="IntimationCheck_working_paper.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                       type="primary")
    st.download_button("⬇ All cases as CSV", cases_to_csv(cases), file_name="intimationcheck_cases.csv")
    st.subheader("Client note")
    case = pick_case(cases, "exp_pick")
    note = client_note(case)
    st.text_area("Preview", note, height=320)
    st.download_button("⬇ Client note (.txt)", note, file_name=f"{case.ref}_client_note.txt")
    st.download_button("⬇ Action note draft (.txt)", action_note(case),
                       file_name=f"{case.ref}_rectification_draft.txt")

# ---------------------------------------------------------------- Rules
elif page == "Rules":
    st.title("Rule table")
    st.caption("Status rules: a difference above ₹10 on any head flags the case (rounding to the nearest "
               "ten under sections 288A/288B). Precedence: Closed > Adjusted, action needed > Short credit "
               "> Refund pending > Refund received > Matched.")
    st.dataframe(pd.DataFrame([{"Head": HEAD_LABELS[k], **v} for k, v in RULES.items()]),
                 hide_index=True, width="stretch")
    st.warning("These rules are the author's own design. Review them against the current Income-tax Act "
               "and e-filing portal instructions before relying on them. Section numbers refer to the "
               "Income-tax Act, 1961 (AY 2026-27 and earlier); the Income-tax Act, 2025 renumbers them "
               "for later tax years.")
