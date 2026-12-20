"""Streamlit UI for the GSTR-2B reconciliation and ITC eligibility copilot."""
import hashlib
import io
import zipfile
from pathlib import Path

import pandas as pd
import streamlit as st

from core import emails as mail
from core import export, loader, reconcile, screener
from core.llm import DEFAULT_MODEL, make_llm

SAMPLES = Path(__file__).parent / "sample_data"

st.set_page_config(page_title="GSTR-2B Reconciliation Copilot", layout="wide")


def secret(name: str, default: str = "") -> str:
    try:
        return st.secrets.get(name, default)
    except FileNotFoundError:
        return default


llm = make_llm(secret("GEMINI_API_KEY"), secret("GEMINI_MODEL", DEFAULT_MODEL))


def rupees(value: float) -> str:
    """Whole rupees, so the figure fits in a metric card."""
    return "₹" + mail.inr(round(value))[:-3]


def read_input(label: str, source: str, upload, sample: str):
    """Return (rows, issues) for an uploaded or sample file, with a column-mapping panel."""
    if upload is not None:
        data, name = upload.getvalue(), upload.name
    elif st.session_state.get("use_sample"):
        data, name = (SAMPLES / sample).read_bytes(), sample
    else:
        return None
    table = loader.read_file(data, name)
    auto = loader.auto_map(table)
    columns = [None] + [c for c in table.columns if c != "_source_row"]
    missing = any(not auto[f] for f in loader.REQUIRED)
    with st.expander(f"{label}: column mapping ({name})", expanded=missing):
        grid = st.columns(4)
        mapping = {}
        for i, field in enumerate(loader.FIELDS):
            mapping[field] = grid[i % 4].selectbox(
                field + (" *" if field in loader.REQUIRED else ""), columns,
                index=columns.index(auto[field]), key=f"{source}-{name}-{field}",
                format_func=lambda c: c or "(not in file)")
    return loader.standardise(table, mapping, source)


def screening_table(books: pd.DataFrame, verdicts: dict) -> pd.DataFrame:
    rows = []
    for r in books.to_dict("records"):
        if not r["description"]:
            continue
        v = verdicts[r["description"]]
        tax = round(r["igst"] + r["cgst"] + r["sgst"] + r["cess"], 2)
        rows.append([r["source_row"], r["vendor_name"], r["invoice_no"], r["description"],
                     r["taxable"], tax, v["status"], v["clause"], v["reason"], v["source"]])
    return pd.DataFrame(rows, columns=["Row", "Vendor", "Invoice", "Description", "Taxable", "Tax",
                                       "Status", "Clause", "Reason", "Source"])


with st.sidebar:
    st.header("Files")
    books_file = st.file_uploader("Purchase Register (Books)", type=["xlsx", "csv"])
    gstr_file = st.file_uploader("GSTR-2B", type=["xlsx", "csv"])
    if st.button("Load sample data", width="stretch"):
        st.session_state["use_sample"] = True
    tolerance = st.slider("Matching tolerance (₹)", 1.0, 5.0, 1.0, 0.5)
    company = st.text_input("Sign emails as", "Accounts Team")
    st.caption("Gemini: connected" if llm else "Gemini: no API key, using rules and templates")
    st.caption("Public demo: use dummy data only. With a key set, line descriptions and totals go to Gemini.")

st.title("GSTR-2B Reconciliation & ITC Eligibility Copilot")

try:
    books_input = read_input("Purchase Register", "Books", books_file, "purchase_register.xlsx")
    gstr_input = read_input("GSTR-2B", "GSTR-2B", gstr_file, "gstr2b.xlsx")
except loader.LoadError as error:
    st.error(str(error))
    st.stop()

if books_input is None or gstr_input is None:
    st.info("Upload both files in the sidebar, or click **Load sample data**.")
    st.stop()

(books, books_issues), (gstr, gstr_issues) = books_input, gstr_input
issues = books_issues + gstr_issues
results = reconcile.reconcile(books, gstr, tolerance)
summary = reconcile.summarise(results)

# AI output belongs to one set of inputs; drop it when the data or settings change.
fingerprint = hashlib.sha256(
    (books.to_csv() + gstr.to_csv() + f"{tolerance}|{company}").encode()).hexdigest()
if st.session_state.get("fingerprint") != fingerprint:
    for key in ("verdicts", "screen_warning", "memo", "memo_warning", "polished", "overrides"):
        st.session_state.pop(key, None)
    st.session_state["fingerprint"] = fingerprint

descriptions = list(books["description"])
verdicts = st.session_state.get("verdicts") or screener.screen(descriptions)[0]
screening = screening_table(books, verdicts)
for row_number, status in st.session_state.get("overrides", {}).items():
    mask = screening["Row"] == row_number
    screening.loc[mask, "Status"] = status
    screening.loc[mask, "Source"] = "Reviewer"

overview, detail, blocked, vendor, download = st.tabs(
    ["Overview", "Reconciliation", "Blocked Credits", "Vendor Emails", "Export"])

with overview:
    cards = st.columns(4)
    for card, row in zip(cards, summary.to_dict("records")):
        card.metric(row["Category"], row["Documents"])
    money = st.columns(3)
    money[0].metric("ITC at risk", rupees(summary["ITC at risk"].sum()))
    money[1].metric("Blocked ITC, 17(5)",
                    rupees(screening.loc[screening["Status"] == "blocked", "Tax"].sum()))
    money[2].metric("17(5) review",
                    rupees(screening.loc[screening["Status"] == "needs_review", "Tax"].sum()))
    st.dataframe(summary, hide_index=True, width="stretch")
    st.caption(f"{len(books)} book rows and {len(gstr)} GSTR-2B rows read.")
    if issues:
        with st.expander(f"{len(issues)} data issue(s) to check"):
            st.dataframe(pd.DataFrame(issues), hide_index=True, width="stretch")

with detail:
    bucket = st.radio("Category", reconcile.BUCKETS, horizontal=True)
    shown = results[results["bucket"] == bucket]
    columns = {key: label for label, key in export.COLUMNS}
    st.dataframe(shown[list(columns)].rename(columns=columns), hide_index=True, width="stretch")

with blocked:
    st.caption("Suggestions only. Change a status to record the reviewer's decision.")
    if llm and st.button("Screen descriptions with Gemini"):
        with st.spinner("Screening..."):
            found, warning = screener.screen(descriptions, llm)
        st.session_state.update(verdicts=found, screen_warning=warning)
        st.rerun()
    if st.session_state.get("screen_warning"):
        st.warning(st.session_state["screen_warning"])
    if screening.empty:
        st.info("The purchase register has no description column, so there is nothing to screen.")
    else:
        only = st.checkbox("Show flagged lines only", value=True)
        view = screening[screening["Status"] != "eligible"] if only else screening
        edited = st.data_editor(
            view, hide_index=True, width="stretch", key=f"editor-{only}-{st.session_state.get('edit_count', 0)}",
            disabled=[c for c in view.columns if c != "Status"],
            column_config={"Status": st.column_config.SelectboxColumn(
                options=screener.STATUSES, required=True)})
        changed = edited[edited["Status"] != view["Status"]]
        if len(changed):
            overrides = st.session_state.get("overrides", {})
            overrides.update(zip(changed["Row"], changed["Status"]))
            st.session_state["overrides"] = overrides
            st.session_state["edit_count"] = st.session_state.get("edit_count", 0) + 1
            st.rerun()

with vendor:
    drafts = mail.build_emails(results, company)
    if not drafts:
        st.success("No vendor follow-ups needed.")
    else:
        polished = st.session_state.setdefault("polished", {})
        drafts = [polished.get(d["gstin"], d) for d in drafts]
        choice = st.selectbox("Vendor", range(len(drafts)),
                              format_func=lambda i: f"{drafts[i]['vendor']} ({drafts[i]['gstin']})")
        draft = drafts[choice]
        if llm and st.button("Rewrite this email with Gemini"):
            try:
                with st.spinner("Writing..."):
                    polished[draft["gstin"]] = mail.polish_email(draft, llm)
                st.rerun()
            except Exception as error:
                st.warning(f"Gemini was unavailable ({type(error).__name__}). The template is kept.")
        st.text_input("To", draft["to"], key=f"to-{draft['gstin']}")
        st.text_input("Subject", draft["subject"], key=f"subject-{draft['gstin']}")
        body = mail.render(draft)
        st.code(body, language=None, wrap_lines=True)
        archive = io.BytesIO()
        with zipfile.ZipFile(archive, "w") as bundle:
            for d in drafts:
                bundle.writestr(f"{d['gstin'] or 'no-gstin'}.txt",
                                f"To: {d['to']}\nSubject: {d['subject']}\n\n{mail.render(d)}")
        st.download_button(f"Download all {len(drafts)} emails (.zip)", archive.getvalue(),
                           "vendor_follow_ups.zip", "application/zip")
        st.caption("The app never sends email. Review each draft before sending.")

with download:
    summary_rows = summary.to_dict("records")
    memo = st.session_state.get("memo") or mail.default_memo(summary_rows)
    st.subheader("Audit memo")
    if llm and st.button("Write memo with Gemini"):
        with st.spinner("Writing..."):
            memo, warning = mail.write_memo(summary_rows, llm)
        st.session_state.update(memo=memo, memo_warning=warning)
    if st.session_state.get("memo_warning"):
        st.warning(st.session_state["memo_warning"])
    st.text(memo)
    st.download_button(
        "Download working paper (.xlsx)",
        export.build_workbook(results, summary, screening, issues, tolerance, memo),
        "gstr2b_reconciliation.xlsx",
        "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", type="primary")
    st.caption("For review support only; not tax advice.")
