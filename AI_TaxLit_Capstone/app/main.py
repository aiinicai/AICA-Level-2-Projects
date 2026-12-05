import streamlit as st
from pathlib import Path
import re, csv, io, os
from datetime import date

try:
    from pypdf import PdfReader
except Exception:
    PdfReader = None
try:
    from docx import Document
except Exception:
    Document = None

ROOT = Path(__file__).resolve().parents[1]
DB = ROOT / "data" / "precedent_register.csv"

st.set_page_config(page_title="AI TaxLit", page_icon="⚖️", layout="wide")
st.title("⚖️ AI TaxLit")
st.subheader("Intelligent Income Tax Litigation Research Assistant")
st.caption("AICA Level 2 Capstone | Decision-support prototype for Chartered Accountants")

try:
    from openai import OpenAI
except Exception:
    OpenAI = None

with st.sidebar:
    st.header("Project controls")
    st.info("Use only anonymised or hypothetical documents. Do not upload confidential client information.")
    st.markdown("**Prototype status:** Local document analysis + structured legal workflow")
    st.markdown("**Important:** AI output is a research aid, not a legal opinion.")

def read_upload(upload):
    name = upload.name.lower()
    raw = upload.getvalue()
    if name.endswith(".txt"):
        return raw.decode("utf-8", errors="ignore")
    if name.endswith(".pdf"):
        if PdfReader is None:
            return "PDF extraction unavailable. Install pypdf."
        reader = PdfReader(io.BytesIO(raw))
        return "\n".join(page.extract_text() or "" for page in reader.pages)
    if name.endswith(".docx"):
        if Document is None:
            return "DOCX extraction unavailable. Install python-docx."
        doc = Document(io.BytesIO(raw))
        return "\n".join(p.text for p in doc.paragraphs)
    return "Unsupported file. Upload PDF, DOCX or TXT."

def identify_signals(text):
    t = text.lower()
    rules = [
        ("Section 69A – unexplained money", [r"\b69a\b", "unexplained money", "cash deposit"]),
        ("Section 68 – unexplained cash credit", [r"\b68\b", "cash credit", "unexplained credit"]),
        ("Section 147/148 – reassessment", [r"\b147\b", r"\b148\b", "reassessment", "escaped assessment"]),
        ("Section 143(3) – scrutiny assessment", [r"\b143\s*\(\s*3\s*\)", "scrutiny assessment"]),
        ("Section 270A – under-reporting/misreporting", [r"\b270a\b", "under-reporting", "misreporting"]),
        ("Section 271AAC – penalty", [r"\b271aac\b", "penalty under 271aac"]),
        ("Demonetisation / specified bank notes", ["demonetisation", "demonetization", "specified bank notes", "sbn"]),
    ]
    found = []
    for label, patterns in rules:
        if any(re.search(p, t) for p in patterns):
            found.append(label)
    return found or ["No predefined issue pattern detected – manual review required."]

def extract_amounts(text):
    vals = re.findall(r"(?:₹|rs\.?|inr)\s*[\d,]+(?:\.\d{1,2})?", text, flags=re.I)
    return list(dict.fromkeys(vals))[:20]

def load_precedents():
    if not DB.exists():
        return []
    with DB.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))

def safe_research_hits(issues, records):
    # Only show records explicitly marked as verified; this starter database intentionally has no fabricated cases.
    return [r for r in records if r.get("verification_status", "").lower() == "verified"
            and any(k.strip().lower() in " ".join(issues).lower()
                    for k in r.get("issue_tags", "").split(";") if k.strip())]

tab1, tab2, tab3, tab4 = st.tabs(["Document analysis", "Issue & strategy", "Precedent register", "Drafting workspace"])

with tab1:
    st.markdown("### 1. Upload a case document")
    upload = st.file_uploader("Upload notice, assessment order or submission", type=["pdf", "docx", "txt"])
    pasted = st.text_area("Or paste anonymised text", height=180, placeholder="Paste a short extract from a hypothetical or anonymised case...")
    if upload:
        text = read_upload(upload)
        st.session_state["case_text"] = text
        st.success(f"Loaded: {upload.name}")
    elif pasted.strip():
        text = pasted
        st.session_state["case_text"] = text
    else:
        text = st.session_state.get("case_text", "")
    if text:
        st.markdown("#### Extracted text preview")
        st.text_area("Document text", text[:12000], height=220, disabled=True)
        c1, c2 = st.columns(2)
        c1.metric("Approx. words", f"{len(text.split()):,}")
        c2.metric("Amounts detected", len(extract_amounts(text)))
        st.write("**Detected monetary references:**", ", ".join(extract_amounts(text)) or "None detected")
        st.markdown("#### Optional AI-assisted review")
        st.caption("Requires an OpenAI API key and model configured in your local environment. Do not send confidential client information.")
        consent = st.checkbox("I confirm this text is synthetic or anonymised and may be sent to the configured AI provider.", key="ai_consent")
        if st.button("Run AI-assisted case review", disabled=not consent):
            api_key = os.getenv("OPENAI_API_KEY")
            model = os.getenv("OPENAI_MODEL")
            if not api_key or not model or OpenAI is None:
                st.error("Configure OPENAI_API_KEY and OPENAI_MODEL, and install the openai package, to enable this optional feature.")
            else:
                try:
                    client = OpenAI(api_key=api_key)
                    prompt = ("You assist a Chartered Accountant with preliminary tax-litigation file organisation. "
                              "Use only the supplied text. Do not invent facts, statutes, case names or citations. "
                              "Separate stated facts from inferences; identify missing evidence; flag issues for human verification; "
                              "do not give a final legal opinion. Include a concise chronology, issue list, evidence matrix and research questions.\n\n"
                              + text[:18000])
                    response = client.responses.create(model=model, input=prompt)
                    st.session_state["ai_review"] = response.output_text
                except Exception as exc:
                    st.error(f"AI request failed: {exc}")
        if st.session_state.get("ai_review"):
            st.text_area("AI-assisted review – verify before use", st.session_state["ai_review"], height=360)
    else:
        st.info("Upload a sample file or paste text to begin. Scanned PDFs require OCR before text analysis.")

with tab2:
    st.markdown("### 2. Issue identification and preliminary strategy")
    case_text = st.session_state.get("case_text", "")
    if case_text:
        issues = identify_signals(case_text)
        st.write("**Potential statutory / factual issue signals**")
        for item in issues:
            st.markdown(f"- {item}")
        st.warning("These are keyword-based indicators only. Confirm the applicable law, assessment year, version of the statute and facts independently.")
        st.markdown("**Structured review checklist**")
        checklist = [
            "Confirm assessment year and relevant law applicable to that year",
            "Verify notice jurisdiction, service, limitation and procedural compliance",
            "Reconcile deposits with books, bank statements and cash book",
            "Identify source-wise evidence and supporting confirmations",
            "Check whether the assessment order deals with each material submission",
            "Identify burden of proof and applicable statutory conditions",
            "Research binding jurisdictional and higher-court authorities",
            "Review adverse authorities and distinguish them on facts",
        ]
        for item in checklist:
            st.checkbox(item, key="chk_" + str(abs(hash(item))))
        st.text_area("Professional observations / facts requiring follow-up", height=130)
    else:
        st.info("First load a document in the Document analysis tab.")

with tab3:
    st.markdown("### 3. Judicial precedent register")
    st.caption("Only authorities marked VERIFIED by the project owner are treated as verified. The starter register contains no invented case citations.")
    records = load_precedents()
    if records:
        st.dataframe(records, use_container_width=True)
    else:
        st.warning("No verified precedents are currently loaded. Add authorities only after checking the judgment text, court, date, citation, ratio and subsequent history.")
    st.markdown("**Research capture fields**")
    with st.form("precedent_form"):
        case_name = st.text_input("Case name")
        court = st.text_input("Court / bench")
        citation = st.text_input("Reported / neutral citation")
        year = st.text_input("Year")
        issue_tags = st.text_input("Issue tags (separate with semicolons)")
        ratio = st.text_area("Relevant ratio / proposition")
        source_url = st.text_input("Official / reliable source URL")
        verification = st.selectbox("Verification status", ["Unverified", "Verified"])
        submitted = st.form_submit_button("Prepare precedent record")
        if submitted:
            st.code(f"Case: {case_name}\nCourt: {court}\nCitation: {citation}\nYear: {year}\nTags: {issue_tags}\nStatus: {verification}\nSource: {source_url}\nRatio: {ratio}")
            st.info("Copy this record into data/precedent_register.csv after independently verifying the source.")

with tab4:
    st.markdown("### 4. Drafting workspace")
    st.caption("Drafting starts from user-confirmed facts and issues. Review every legal proposition and citation before use.")
    draft_type = st.selectbox("Choose output", ["Case brief", "Reply to notice", "Grounds of appeal", "Written submission outline", "Hearing note"])
    facts = st.text_area("Confirmed facts (do not include personal/client identifiers)", height=130)
    issue = st.text_area("Issues for determination", height=90)
    evidence = st.text_area("Evidence available / evidence gaps", height=90)
    relief = st.text_area("Relief sought / desired outcome", height=70)
    if st.button("Generate structured drafting outline"):
        outline = f"""# {draft_type}

## 1. Background and procedural history
{facts or "[Insert verified facts]"}

## 2. Issues for consideration
{issue or "[Insert issues after review]"}

## 3. Evidence and documents
{evidence or "[List evidence and identify gaps]"}

## 4. Legal framework
[Insert provisions applicable to the relevant assessment year after verification.]

## 5. Judicial authorities
[Insert verified authorities with court, citation, paragraph number, ratio and source link. Include adverse authorities.]

## 6. Submissions / proposed arguments
[Develop fact-specific arguments. Distinguish legal propositions from factual assertions.]

## 7. Relief
{relief or "[Specify relief sought]"}

## 8. Verification checklist
- Facts checked against source documents
- Statutory version and assessment year confirmed
- Citations and paragraph references independently verified
- Adverse authorities considered
- Limitation and procedural requirements checked
- Final draft approved by the responsible professional
"""
        st.text_area("Draft outline (copy into Word for finalisation)", outline, height=420)
        st.download_button("Download draft outline (.txt)", outline, file_name="AI_TaxLit_draft_outline.txt")

st.divider()
st.caption("AI TaxLit is a prototype for professional assistance. It does not replace legal research, professional judgement or review by the responsible Chartered Accountant.")
