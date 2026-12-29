"""NEP 2020 Curriculum Compliance Checker (UG). Run:  streamlit run app.py"""
import hashlib
from pathlib import Path

import pandas as pd
import streamlit as st

from checker.analyse import GREEN, RED, YELLOW, analyse, elective_alternatives, load_rules, looks_postgraduate, pre_nep_year
from checker.circulars import PAGES, fetch_latest
from checker.extract import course_blocks, parse_courses, read_pdf
from checker.redact import mask
from checker.report import build_pdf

st.set_page_config(page_title="NEP 2020 Curriculum Checker", page_icon="🎓", layout="wide")
rules = load_rules()
SAMPLE = Path(__file__).parent / "sample_data" / "sample_ug_curriculum.pdf"
COLOURS = {GREEN: "background-color:#C6EFCE;color:#000", YELLOW: "background-color:#FFEB9C;color:#000",
           RED: "background-color:#FFC7CE;color:#000"}

st.title("🎓 NEP 2020 Curriculum Checker")
st.caption("Upload a UG curriculum PDF and get a flash report: green = compliant, yellow = partly, red = not.")

with st.sidebar:
    st.header("1. Details")
    department = st.text_input("Department", "B.Com")
    degree = st.selectbox("UG programme", list(rules["degrees"]))
    hide = st.text_input("Extra words to mask (college name, place)", help="Separate with commas")
    st.header("2. Input")
    upload = st.file_uploader("Curriculum PDF", type="pdf")
    demo = st.checkbox("Use the sample curriculum (demo)")

check_tab, circular_tab, about_tab = st.tabs(["Compliance check", "Latest UGC circulars", "Criteria used"])

with circular_tab:
    st.write("Reads the public UGC notice pages. Your curriculum is not sent anywhere.")
    if st.button("Fetch latest circulars"):
        with st.spinner("Reading UGC pages..."):
            items, errors = fetch_latest()
        if items:
            st.dataframe(pd.DataFrame(items), column_config={"Link": st.column_config.LinkColumn()},
                         hide_index=True, width="stretch")
        else:
            st.info("No matching circulars could be read. Please open the pages below.")
        if errors:
            st.warning("Could not reach: " + "; ".join(errors))
    for page in PAGES:
        st.markdown(f"- {page}")

with about_tab:
    st.write(rules["source"])
    spec = rules["degrees"][degree]
    st.table(pd.DataFrame([{"Component": k, "Minimum credits": v} for k, v in spec["categories"].items()]
                          + [{"Component": "TOTAL", "Minimum credits": spec["total"]}]))
    st.write("Each course is checked for learning objectives/outcomes, credits, title and study materials. "
             "The title and study-material checks are good-practice checks. To change any number, edit "
             "`rules/nep_rules.json`.")

with check_tab:
    source = upload or (SAMPLE if demo else None)
    if source is None:
        st.info("Upload a curriculum PDF in the left panel, or tick the sample curriculum.")
        st.stop()
    try:
        raw_text, tables = read_pdf(source)
    except Exception:
        st.error("This PDF could not be opened. It may be damaged or password protected.")
        st.stop()
    if len(raw_text.strip()) < 100:
        st.error("No readable text found. This looks like a scanned PDF. Please use a text PDF "
                 "(saved from Word) or run OCR on it first.")
        st.stop()

    # PasteGuard step: mask before anything is displayed or analysed
    extra = hide.split(",")
    text, counts = mask(raw_text, extra)
    tables = [[[mask(cell or "", extra)[0] for cell in row] for row in table] for table in tables]
    st.success("Masked before processing: "
               + (", ".join(f"{v} {k.lower()}" for k, v in counts.items()) or "nothing detected"))
    if looks_postgraduate(text):
        st.warning("This looks like a Postgraduate curriculum. These rules are for UG only.")

    old_year = pre_nep_year(text)
    if old_year:
        st.warning(f"This syllabus appears to be dated {old_year}, before NEP 2020. Gaps are expected. "
                   "Please check whether the department has a newer NEP-based curriculum.")

    courses = parse_courses(text, tables, rules["category_keywords"])
    st.subheader("Step 1: Confirm the courses read from the PDF")
    st.write("Correct any wrong category or credits. For elective choices, untick the options a student does not take.")
    if not courses:
        st.warning("No course table was detected. Add the courses in the table below.")
    frame = pd.DataFrame(courses, columns=["Code", "Title", "Category", "Credits"])
    second = elective_alternatives(frame["Code"])
    frame.insert(0, "Count", ~frame["Code"].isin(second))
    if second:
        st.info(f"Elective choices found. {', '.join(sorted(second))} are unticked so that only one "
                "stream is counted. Change the ticks if needed.")
    unknown = int(((frame["Category"] == "Unclassified") & frame["Count"]).sum())
    as_major = unknown and st.checkbox(
        f"{unknown} course(s) have no category stated in the PDF. Treat them as Major (please confirm with the department)")
    if as_major:
        frame.loc[frame["Category"] == "Unclassified", "Category"] = "Major"
    file_id = hashlib.md5((raw_text + hide).encode()).hexdigest()
    edited = st.data_editor(
        frame, num_rows="dynamic", hide_index=True, width="stretch", key=f"courses-{file_id}-{bool(as_major)}",
        column_config={"Category": st.column_config.SelectboxColumn(
            options=list(rules["category_keywords"]) + ["Unclassified"]),
            "Credits": st.column_config.NumberColumn(min_value=0, max_value=30)})

    used = [{"Code": str(r["Code"]).strip(), "Title": str(r["Title"] or "").strip(),
             "Category": r["Category"] or "Unclassified",
             "Credits": 0.0 if pd.isna(r["Credits"]) else float(r["Credits"])}
            for r in edited.to_dict("records")
            if r["Count"] is True and pd.notna(r["Code"]) and str(r["Code"]).strip()]
    if not used:
        st.stop()

    result = analyse(used, course_blocks(text, [c["Code"] for c in used]), text, degree, rules)

    st.subheader("Step 2: Flash report")
    a, b, c, d = st.columns(4)
    a.metric("Alignment score", f"{result['score']} / 100")
    b.metric("🟢 Compliant", result["tally"][GREEN])
    c.metric("🟡 Partly", result["tally"][YELLOW])
    d.metric("🔴 Non-compliant", result["tally"][RED])

    programme = pd.DataFrame(result["programme"])
    st.markdown("**Programme level**")
    st.dataframe(programme.style.map(COLOURS.get, subset=["Status"]), hide_index=True, width="stretch")

    detail = pd.DataFrame(result["courses"]).rename(
        columns={"Credits_status": "Credit check", "Title_status": "Title check"})
    marks = ["Objectives / Outcomes", "Credit check", "Title check", "Study materials", "Overall"]
    st.markdown("**Course level**")
    st.dataframe(detail.style.map(COLOURS.get, subset=marks).format({"Credits": "{:g}"}),
                 hide_index=True, width="stretch")

    st.subheader("Step 3: Share with the department")
    left, right = st.columns(2)
    safe_department = mask(department, extra)[0]
    notes = []
    if old_year:
        notes.append(f"the syllabus appears to be dated {old_year}, before NEP 2020.")
    if as_major:
        notes.append(f"{unknown} course(s) with no stated category were treated as Major by the reviewer.")
    left.download_button("⬇️ Flash report (PDF)", build_pdf(result, safe_department, notes),
                         "NEP_flash_report.pdf", "application/pdf", type="primary")
    right.download_button("⬇️ Course findings (CSV)", detail.to_csv(index=False).encode("utf-8-sig"),
                          "NEP_course_findings.csv", "text/csv")
    st.caption("Suggestive first-level review only. The Board of Studies takes the final view.")
