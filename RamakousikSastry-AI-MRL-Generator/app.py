"""AI-Powered Management Representation Letter (MRL) Generator - Streamlit app.

Run:  streamlit run app.py
"""
import os
from pathlib import Path

import streamlit as st

from mrl.builder import Engagement, build_plan, render, flagged_summary
from mrl.questionnaire import read_questionnaire, QuestionnaireError
from mrl import ai_helper

ROOT = Path(__file__).parent
TEMPLATE = ROOT / "templates" / "CARO_2020_Questionnaire_Template.docx"

st.set_page_config(page_title="AI MRL Generator", page_icon="📝", layout="wide")
st.title("📝 AI-Powered Management Representation Letter Generator")
st.caption("Drafts an MRL from a standard SA 580 library, CARO 2020 questionnaire responses and AI-assisted "
           "wording for specific matters. All AI text is highlighted for review. "
           "Do not upload confidential client data to public services.")

with st.sidebar:
    st.header("AI settings (Google Gemini)")
    api_key = st.text_input("Gemini API key", type="password",
                            value=os.environ.get("GEMINI_API_KEY", ""),
                            help="Optional. Without a key the letter is still generated; "
                                 "AI items are left as highlighted placeholders.")
    model = st.text_input("Model", value=ai_helper.DEFAULT_MODEL)
    st.divider()
    st.markdown("**Highlight legend (review copy)**\n\n"
                "🟨 Yellow - AI-generated wording\n\n"
                "🟪 Pink - exception inserted as given; reword\n\n"
                "🟩 Green - CARO wording not backed by questionnaire")
    st.download_button("⬇️ CARO questionnaire template (Word)", TEMPLATE.read_bytes(),
                       file_name=TEMPLATE.name)

st.subheader("1. Engagement details")
c1, c2, c3 = st.columns(3)
with c1:
    company = st.text_input("Company name *")
    company_type = st.selectbox("Company type", ["Listed company", "Unlisted public company", "Private company"])
    business = st.text_input("Nature of business")
    framework = st.radio("Accounting framework", ["Ind AS", "AS"], horizontal=True)
with c2:
    engagement = st.radio("Engagement", ["Statutory audit", "Limited review"], horizontal=True)
    statements = st.radio("Financial statements", ["Standalone", "Consolidated"], horizontal=True)
    period_label = "year" if engagement == "Statutory audit" else st.selectbox("Period", ["quarter", "half-year"])
    period_end = st.text_input("Period ended", value="31 March 2026")
with c3:
    board_date = st.text_input("Board meeting date", value="[date]")
    letter_date = st.text_input("Date of letter", value="[date]")
    auditor = st.text_input("Audit firm name", value="[Name of the Audit Firm]")
    auditor_city = st.text_input("Audit firm city", value="[City]")

st.subheader("2. Applicability")
a1, a2, a3, a4 = st.columns(4)
statutory = engagement == "Statutory audit"
has_ac = a1.checkbox("Company has an Audit Committee", value=company_type != "Private company")
caro = a2.checkbox("CARO 2020 applies", disabled=not statutory)
ifc = a3.checkbox("IFC reporting applies", disabled=not statutory)
uncorrected = a4.checkbox("There are uncorrected misstatements")

caro_answers = None
if caro and statutory:
    up = st.file_uploader("Upload the filled-in CARO questionnaire (Word). If none is uploaded, "
                          "standard no-exception wording is used and flagged in green.", type=["docx"])
    if up:
        try:
            caro_answers = read_questionnaire(up)
            exc = sum(1 for a in caro_answers.values() if a["response"] == "Exception")
            st.success(f"Questionnaire read: {len(caro_answers)} clauses, {exc} exception(s).")
        except QuestionnaireError as e:
            st.error(str(e))
            st.stop()

st.subheader("3. Specific matters (AI-drafted)")
matters = st.text_area("One matter per line, e.g. 'Pending GST demand of ₹42 lakh under appeal before "
                       "the Commissioner (Appeals)'", height=110)

if st.button("Generate MRL", type="primary"):
    if not company.strip():
        st.error("Enter the company name.")
        st.stop()
    eng = Engagement(company=company.strip(), company_type=company_type, business=business,
                     framework=framework, engagement=engagement, statements=statements,
                     period_end=period_end, period_label=period_label, board_date=board_date,
                     letter_date=letter_date, auditor=auditor, auditor_city=auditor_city,
                     has_audit_committee=has_ac, caro_applies=caro, ifc_applies=ifc,
                     has_uncorrected=uncorrected, specific_matters=matters.splitlines())
    with st.spinner("Drafting..."):
        sections, log = build_plan(eng, caro_answers, api_key.strip(), model.strip())
        review = render(eng, sections, review=True)
        clean = render(eng, sections, review=False)
    for msg in log:
        st.warning(msg)
    flags = flagged_summary(sections)
    st.success(f"Letter generated with {sum(len(i) for _, i in sections)} representations; "
               f"{len(flags)} flagged for review.")
    safe = "".join(ch for ch in eng.company if ch.isalnum() or ch in " -_").strip().replace(" ", "_")
    d1, d2 = st.columns(2)
    d1.download_button("⬇️ Review copy (highlights + comments)", review, file_name=f"MRL_{safe}_REVIEW.docx")
    d2.download_button("⬇️ Clean copy (for signature)", clean, file_name=f"MRL_{safe}_CLEAN.docx")
    if flags:
        st.markdown("#### Items to review")
        icon = {"ai": "🟨 AI", "manual": "🟪 Manual", "noq": "🟩 No questionnaire"}
        st.table([{"Para": l, "Type": icon[f], "Text": t} for l, f, t in flags])
