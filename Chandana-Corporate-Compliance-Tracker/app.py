"""
app.py - Corporate Compliance Tracker (Streamlit user interface)

Pages: Dashboard (dashboard_page.py), Client Registration, AI Document Extraction,
Company Profile, Compliance Applicability (compliance_page.py), Compliance Tracker (tracker_page.py).
Data is stored in SQLite (database.py, compliance_store.py, tracker_store.py).
"""
import os
from datetime import datetime

import pandas as pd
import streamlit as st
from dotenv import load_dotenv

import compliance_page
import dashboard_page
import tracker_page
import database
from ai_extractor import FIELD_DEFINITIONS, MONETARY_FIELDS, extract_company_data
from document_extractor import extract_text
from utils import file_sha256, is_valid_cin, is_valid_pan, save_upload, validate_upload

load_dotenv()
try:
    MAX_UPLOAD_MB = int(os.getenv("MAX_UPLOAD_MB", "15"))
except ValueError:
    MAX_UPLOAD_MB = 15

LIST_FIELDS = {"additional_places_of_business", "principal_products_services", "hsn_sac_codes"}
STATUS_OPTIONS = ["Pending CA review", "Verified", "Not available"]

# DEMONSTRATION ONLY: summary figures given in the project brief (INR lakh for money).
# Used to flag differences between the document and the brief. Not a data source.
DEMO_BRIEF_SUMMARY = {
    "company_name": "ABC Manufacturing Private Limited",
    "cin": "U28999MH2015PTC000001",
    "pan": "AABCA1234F",
    "date_of_incorporation": "12-06-2015",
    "company_type": "Private Limited Company",
    "financial_year": "FY 2025-26",
    "paid_up_share_capital": 300.0,
    "turnover": 4850.0,
    "net_worth": 1225.9,
    "total_borrowings": 1220.0,
    "total_income": 4888.5,
    "employee_strength": 186,
    "gst_registration_type": "Regular",
    "gst_state": "Maharashtra",
}

PAGES = [
    "Dashboard",
    "Client Registration",
    "AI Document Extraction",
    "Company Profile",
    "Compliance Applicability",
    "Compliance Tracker",
]

PAGE_INFO = {
    "Dashboard": "Totals of clients and compliances (completed, pending, overdue, "
                 "needing verification) with Plotly charts, all calculated from the database.",
    "Client Registration": "Register corporate clients of the CA firm.",
    "AI Document Extraction": "Upload PDF or DOCX files, extract company details with AI, "
                              "then review, correct and approve them.",
    "Company Profile": "View the CA-approved profile of each client.",
    "Compliance Applicability": "Run the rule-based engine on the approved profile; "
                                "the CA reviews and approves each result.",
    "Compliance Tracker": "Track status, due dates, staff and remarks for each compliance.",
}

st.set_page_config(page_title="Corporate Compliance Tracker",
                   page_icon="📋", layout="wide")

try:
    database.init_db()
except Exception as error:
    st.error(f"Could not open the database ({type(error).__name__}).")
    st.stop()


# ---------------------------------------------------------------- helpers
def label_of(key: str) -> str:
    return key.replace("_", " ").title()


def value_to_text(value) -> str:
    """Convert an extracted value to text for the editable table."""
    if value is None:
        return ""
    if isinstance(value, list):
        return "; ".join(str(v) for v in value)
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    return str(value)


def parse_value(key: str, text):
    """Convert edited text back to the right data type. Raises ValueError if invalid."""
    text = "" if text is None or pd.isna(text) else str(text).strip()
    if not text:
        return None
    if key in MONETARY_FIELDS:
        return float(text.replace(",", ""))
    if key == "employee_strength":
        return int(float(text.replace(",", "")))
    if key in LIST_FIELDS:
        return [part.strip() for part in text.split(";") if part.strip()]
    return text


def fields_to_dataframe(data: dict) -> pd.DataFrame:
    rows = []
    for key in FIELD_DEFINITIONS:
        f = data["fields"][key]
        has_value = f["value"] not in (None, "", [])
        rows.append({
            "Key": key,
            "Field": label_of(key),
            "Value": value_to_text(f["value"]),
            "Unit": "INR lakh" if key in MONETARY_FIELDS else "",
            "Source document": f["source_document"] or "",
            "Source location": f["source_location"] or "",
            "AI confidence": f["confidence"],
            "Type": f["extraction_type"],
            "Basis of calculation": f["calculation"] or "",
            "Status": "Pending CA review" if has_value else "Not available",
        })
    return pd.DataFrame(rows)


def build_approved_profile(edited: pd.DataFrame, original: pd.DataFrame, data: dict):
    """Validate the CA's review and build the approved profile. Returns (profile, errors)."""
    errors, fields = [], {}
    original = original.set_index("Key")
    for _, row in edited.iterrows():
        key = row["Key"]
        try:
            final_value = parse_value(key, row["Value"])
            ai_value = parse_value(key, original.loc[key, "Value"])
        except ValueError:
            errors.append(f"{label_of(key)}: the value is not a valid number.")
            continue
        status = row["Status"]
        if final_value is not None and status == "Pending CA review":
            errors.append(f"{label_of(key)}: please mark it Verified (or clear the value).")
        if final_value is not None and status == "Not available":
            errors.append(f"{label_of(key)}: has a value but is marked Not available.")
        source = data["fields"][key]
        fields[key] = {
            "value": final_value,
            "ai_value": ai_value,
            "status": "Corrected" if final_value != ai_value else status,
            "source_document": source["source_document"],
            "source_location": source["source_location"],
            "confidence": source["confidence"],
            "extraction_type": source["extraction_type"],
            "calculation": source["calculation"],
        }
    profile = {
        "fields": fields,
        "assumptions": data["assumptions"],
        "conflicts": data["conflicts"],
        "other_information": data["other_information"],
        "approved_at": datetime.now().strftime("%d-%m-%Y %H:%M"),
    }
    return profile, errors


def compare_with_brief(edited: pd.DataFrame) -> pd.DataFrame:
    """DEMO ONLY: flag differences between the reviewed table and the project brief."""
    def norm(text):
        return str(text).replace("–", "-").strip().casefold()

    rows = []
    for _, row in edited.iterrows():
        key = row["Key"]
        if key not in DEMO_BRIEF_SUMMARY:
            continue
        expected = DEMO_BRIEF_SUMMARY[key]
        try:
            found = parse_value(key, row["Value"])
        except ValueError:
            found = None
        if found is None:
            result = "Not found in document"
        elif isinstance(expected, (int, float)):
            result = "Matches" if abs(float(found) - float(expected)) < 0.01 else "DIFFERS - verify"
        else:
            result = "Matches" if norm(found) == norm(expected) else "DIFFERS - verify"
        rows.append({"Field": label_of(key), "Brief says": str(expected),
                     "Document / reviewed value": value_to_text(found), "Result": result})
    return pd.DataFrame(rows)


# ---------------------------------------------------------------- pages
def page_extraction():
    st.write(f"Upload client documents (PDF or DOCX, up to {MAX_UPLOAD_MB} MB each).")
    uploaded_files = st.file_uploader("Company documents", type=["pdf", "docx"],
                                      accept_multiple_files=True)

    if st.button("Run AI extraction", type="primary", disabled=not uploaded_files):
        documents, file_names, document_ids = [], [], []
        for uploaded in uploaded_files:
            ok, message = validate_upload(uploaded.name, uploaded.size, MAX_UPLOAD_MB)
            if not ok:
                st.error(f"{uploaded.name}: {message}")
                continue
            saved_path = save_upload(uploaded.name, uploaded.getvalue())
            document = extract_text(saved_path)
            document["file_name"] = uploaded.name  # show the original name as the source
            for warning in document["warnings"]:
                st.warning(f"{uploaded.name}: {warning}")
            if document["units"]:
                document_ids.append(database.add_document(
                    file_name=uploaded.name, stored_name=saved_path.name,
                    file_type=document["file_type"], file_size_bytes=uploaded.size,
                    sha256=file_sha256(uploaded.getvalue()), page_count=len(document["units"])))
                documents.append(document)
                file_names.append(uploaded.name)
        if documents:
            with st.spinner("Reading documents with AI. This can take up to a minute..."):
                result = extract_company_data(documents)
            if result["ok"]:
                st.session_state["extraction"] = {
                    "data": result["data"], "warnings": result["warnings"],
                    "files": file_names, "document_ids": document_ids,
                }
                st.session_state["original_df"] = fields_to_dataframe(result["data"])
                st.session_state.pop("review_editor", None)
                st.success("Extraction complete. Please review every field below.")
            else:
                st.error(result["error"])

    extraction = st.session_state.get("extraction")
    if not extraction:
        return

    data = extraction["data"]
    st.subheader("Review extracted information")
    st.caption("Edit the Value column to correct anything. Set Status to Verified once you have "
               "checked a field against the source page. AI confidence is only an indication, "
               "not proof of accuracy. Money values are in INR lakh (1 crore = 100 lakh). "
               "Separate list items with a semicolon.")

    for warning in extraction["warnings"]:
        st.warning(warning)

    edited = st.data_editor(
        st.session_state["original_df"],
        key="review_editor",
        hide_index=True,
        disabled=["Key", "Field", "Unit", "Source document", "Source location",
                  "AI confidence", "Type", "Basis of calculation"],
        column_config={
            "Key": None,  # hidden helper column
            "Status": st.column_config.SelectboxColumn("Status", options=STATUS_OPTIONS,
                                                       required=True),
        },
    )

    with st.expander("Compare with the summary in the project brief (demonstration only)"):
        comparison = compare_with_brief(edited)
        st.dataframe(comparison, hide_index=True)

    if data["conflicts"]:
        st.error("Conflicting information found across the documents. Please resolve it.")
        st.json(data["conflicts"])
    else:
        st.info("No conflicting values were reported by the AI. This is not a guarantee.")

    with st.expander(f"Assumptions identified ({len(data['assumptions'])})"):
        if data["assumptions"]:
            st.dataframe(pd.DataFrame(data["assumptions"]), hide_index=True)
        else:
            st.write("None reported.")

    with st.expander(f"Other relevant corporate information ({len(data['other_information'])})"):
        if data["other_information"]:
            st.dataframe(pd.DataFrame(data["other_information"]), hide_index=True)
        else:
            st.write("None reported.")

    st.subheader("Approve")
    NEW_CLIENT = "➕ Create a new client from the extracted details"
    clients = database.list_clients()
    options = {NEW_CLIENT: None}
    for c in clients:
        options[f"{c['client_name']} [ID {c['id']}]"] = c["id"]
    labels = list(options)

    # Pre-select an existing client if the extracted CIN is already registered
    default_index = 0
    raw_cin = edited.loc[edited["Key"] == "cin", "Value"].iloc[0]
    cin_text = "" if pd.isna(raw_cin) else str(raw_cin).strip()
    existing = database.find_client_by_cin(cin_text) if cin_text else None
    if existing:
        for position, label in enumerate(labels):
            if options[label] == existing["id"]:
                default_index = position

    selected = st.selectbox("Save this profile for client", labels, index=default_index)
    approver = st.text_input("Name of the reviewing CA *")
    remarks = st.text_input("Approval remarks (optional)")
    confirmed = st.checkbox("I have reviewed the extracted information against the source "
                            "documents and accept professional responsibility for it.")

    if st.button("Approve and save client profile", disabled=not confirmed):
        if not approver.strip():
            st.error("Please enter the name of the reviewing CA.")
            return
        profile, errors = build_approved_profile(edited, st.session_state["original_df"], data)
        if errors:
            for error in errors:
                st.error(error)
            return
        profile["source_files"] = extraction["files"]
        try:
            client_id = options[selected]
            if client_id is None:  # create the client from the approved profile
                name = profile["fields"]["company_name"]["value"]
                cin = profile["fields"]["cin"]["value"]
                pan = profile["fields"]["pan"]["value"]
                if not name:
                    st.error("The company name is empty, so a client cannot be created.")
                    return
                found = database.find_client_by_cin(cin) if cin else None
                client_id = found["id"] if found else database.add_client(name, cin, pan)
            profile_id = database.save_approved_profile(
                client_id, profile, approver, remarks, extraction.get("document_ids"))
        except ValueError as error:
            st.error(str(error))
            return
        except Exception as error:
            st.error(f"The profile could not be saved ({type(error).__name__}).")
            return
        client = database.get_client(client_id)
        st.success(f"Profile #{profile_id} approved and saved for {client['client_name']}. "
                   "It is stored permanently in the database.")


def page_clients():
    st.subheader("Register a new client")
    with st.form("client_form"):
        name = st.text_input("Client (company) name *")
        col1, col2 = st.columns(2)
        cin = col1.text_input("CIN")
        pan = col2.text_input("PAN")
        contact = col1.text_input("Contact person")
        email = col2.text_input("Email")
        notes = st.text_area("Notes")
        submitted = st.form_submit_button("Register client")

    if submitted:
        problems = []
        if not name.strip():
            problems.append("Client name is required.")
        if cin.strip() and not is_valid_cin(cin):
            problems.append("CIN is not in the standard 21-character format.")
        if pan.strip() and not is_valid_pan(pan):
            problems.append("PAN is not in the standard format (AAAAA9999A).")
        if problems:
            for problem in problems:
                st.error(problem)
        else:
            try:
                client_id = database.add_client(name, cin, pan, contact, email, notes)
                st.success(f"Client registered (ID {client_id}).")
            except ValueError as error:
                st.error(str(error))

    st.subheader("Registered clients")
    clients = database.list_clients()
    if not clients:
        st.info("No clients registered yet.")
        return
    table = pd.DataFrame(clients)
    table["Approved profile"] = table["profiles"].apply(lambda n: "Yes" if n else "No")
    st.dataframe(table[["id", "client_name", "cin", "pan", "contact_person", "email",
                        "Approved profile", "created_at"]]
                 .rename(columns={"id": "ID", "client_name": "Client", "cin": "CIN", "pan": "PAN",
                                  "contact_person": "Contact", "email": "Email",
                                  "created_at": "Registered on"}),
                 hide_index=True)


def page_profile():
    clients = database.list_clients()
    if not clients:
        st.warning("No clients registered yet. Register a client or run AI Document Extraction.")
        return
    labels = {f"{c['client_name']} [ID {c['id']}]": c["id"] for c in clients}
    client_id = labels[st.selectbox("Client", list(labels))]

    profile = database.get_current_profile(client_id)
    if not profile:
        st.warning("This client has no approved profile yet. Use AI Document Extraction.")
        return

    col1, col2, col3 = st.columns(3)
    col1.metric("Financial year", profile["financial_year"] or "-")
    col2.metric("Approved by", profile["approved_by"])
    col3.metric("Approved on", profile["approved_at"])

    rows = []
    for key, f in profile["fields"].items():
        unit = " (INR lakh)" if key in MONETARY_FIELDS and f["value"] is not None else ""
        rows.append({
            "Field": label_of(key),
            "Approved value": value_to_text(f["value"]) + unit,
            "Review status": f["status"],
            "Type": f["extraction_type"],
            "Source": f"{f['source_document'] or ''} - {f['source_location'] or ''}".strip(" -"),
        })
    st.dataframe(pd.DataFrame(rows), hide_index=True)

    with st.expander(f"Assumptions ({len(profile['assumptions'])})"):
        if profile["assumptions"]:
            st.dataframe(pd.DataFrame(profile["assumptions"]), hide_index=True)
        else:
            st.write("None recorded.")
    with st.expander(f"Other corporate information ({len(profile['other_information'])})"):
        if profile["other_information"]:
            st.dataframe(pd.DataFrame(profile["other_information"]), hide_index=True)
        else:
            st.write("None recorded.")
    with st.expander("Source documents"):
        documents = database.list_documents(client_id)
        if documents:
            st.dataframe(pd.DataFrame(documents), hide_index=True)
        else:
            st.write("No documents linked.")
    with st.expander("Approval history and profile versions"):
        st.dataframe(pd.DataFrame(database.list_approvals(client_id)), hide_index=True)
        st.dataframe(pd.DataFrame(database.list_profiles(client_id)), hide_index=True)


# ---------------------------------------------------------------- layout
st.sidebar.title("📋 Corporate Compliance Tracker")
st.sidebar.caption("AI-powered compliance management for CA firms")
page = st.sidebar.radio("Navigate", PAGES)
st.sidebar.divider()
st.sidebar.warning("AI outputs are indicative only and require verification by a qualified "
                   "Chartered Accountant. This tool does not give final legal conclusions.")
st.sidebar.caption("Demo data is fictional. Not for actual statutory filings.")

st.title(page)
st.info(PAGE_INFO[page])

if page == "AI Document Extraction":
    page_extraction()
elif page == "Client Registration":
    page_clients()
elif page == "Company Profile":
    page_profile()
elif page == "Compliance Applicability":
    compliance_page.page_compliance()
elif page == "Compliance Tracker":
    tracker_page.page_tracker()
else:
    dashboard_page.page_dashboard()