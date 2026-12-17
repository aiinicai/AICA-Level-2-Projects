"""
app.py
GST Sentinel — AI-Powered Preventive GST Intelligence Platform
Streamlit web application with 8 dashboard sections:
Overview, Data Upload, DRC-01C Monitor (Rule 88D), Risk Register,
Vendor Intelligence, Anomaly Trends, AI Assistant (RAG), and Reports.
"""

from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data_processing import validate_workbook, load_gst_data, load_optional_masters
from database import (
    create_database,
    log_upload,
    save_risks,
    get_risks,
    update_risk_status,
    get_upload_history,
)
from gst_rules import (
    DRC01C_THRESHOLD_DEFAULT,
    detect_drc01c_risk,
    build_drc01c_reconciliation,
)
from risk_engine import build_risk_register
from anomaly_detection import detect_anomalies, build_vendor_intelligence
from ai_assistant import generate_gst_guidance
from reports import (
    generate_excel_report,
    generate_drc01c_reconciliation_excel,
    generate_markdown_summary,
)

st.set_page_config(
    page_title="GST Sentinel | Preventive GST Intelligence",
    page_icon="🛡️",
    layout="wide",
)

create_database()

DEMO_DATA_PATH = Path(__file__).parent / "data" / "GST_Sentinel_Synthetic_Dataset.xlsx"


def run_analysis_pipeline(file_obj, file_name: str, drc01c_threshold: float = DRC01C_THRESHOLD_DEFAULT):
    """Validate workbook, execute GST rules + DRC-01C check + ML anomaly detection, and persist to SQLite."""
    val_report = validate_workbook(file_obj)
    if not val_report["is_valid"]:
        st.session_state["validation_report"] = val_report
        st.session_state["data_loaded"] = False
        return False

    sales, purchases, gstr1, gstr2b, gstr3b = load_gst_data(file_obj)
    vendors, customers = load_optional_masters(file_obj)
    anomalies_df = detect_anomalies(gstr3b)
    drc01c_summary_df = detect_drc01c_risk(gstr3b, gstr2b, threshold=drc01c_threshold)
    drc01c_recon_df = build_drc01c_reconciliation(
        purchases=purchases,
        gstr2b=gstr2b,
        gstr3b=gstr3b,
        threshold=drc01c_threshold,
        only_triggered=True,
    )
    risks_df = build_risk_register(
        sales=sales,
        purchases=purchases,
        gstr1=gstr1,
        gstr2b=gstr2b,
        gstr3b=gstr3b,
        anomalies_df=anomalies_df,
        source_file=file_name,
        drc01c_threshold=drc01c_threshold,
    )
    vendor_intel_df = build_vendor_intelligence(purchases, risks_df)

    run_id = log_upload(
        source_file=file_name,
        sales_count=len(sales),
        purchase_count=len(purchases),
        findings_count=len(risks_df),
    )
    save_risks(risks_df, run_id=run_id, source_file=file_name, replace_existing=True)

    st.session_state.update({
        "data_loaded": True,
        "source_file": file_name,
        "drc01c_threshold": float(drc01c_threshold),
        "validation_report": val_report,
        "sales": sales,
        "purchases": purchases,
        "gstr1": gstr1,
        "gstr2b": gstr2b,
        "gstr3b": gstr3b,
        "vendors": vendors,
        "customers": customers,
        "anomalies_df": anomalies_df,
        "drc01c_summary_df": drc01c_summary_df,
        "drc01c_recon_df": drc01c_recon_df,
        "vendor_intel_df": vendor_intel_df,
    })
    return True


# ---------------------------------------------------------
# Sidebar Navigation & Controls
# ---------------------------------------------------------
st.sidebar.title("🛡️ GST SENTINEL")
st.sidebar.caption("Detect Early. Analyse Intelligently. Comply Confidently.")

section = st.sidebar.radio(
    "Navigation",
    [
        "Overview",
        "Data Upload",
        "DRC-01C Monitor",
        "Risk Register",
        "Vendor Intelligence",
        "Anomaly Trends",
        "AI Assistant",
        "Reports",
    ],
)

st.sidebar.markdown("---")
st.sidebar.info(
    "**Capstone Prototype Disclaimer**\n\n"
    "Not a statutory GST filing tool. Risk scores are internal review indicators, "
    "not probabilities of a GST notice. Verify findings against source documents and law."
)

# ---------------------------------------------------------
# Main Header
# ---------------------------------------------------------
st.title("GST SENTINEL — AI-Powered Preventive GST Intelligence Platform")
if st.session_state.get("data_loaded"):
    st.caption(f"Active dataset: **{st.session_state['source_file']}** | SQLite Audit Trail Active")
else:
    st.caption("Upload a GST Excel workbook or load the synthetic demo dataset in **Data Upload** to begin.")

# ---------------------------------------------------------
# SECTION 1: DATA UPLOAD
# ---------------------------------------------------------
if section == "Data Upload":
    st.header("Data Upload & Validation")
    col_u1, col_u2 = st.columns([2, 1])

    with col_u1:
        uploaded_file = st.file_uploader(
            "Upload GST Excel Workbook (.xlsx)",
            type=["xlsx"],
            help="Required sheets: Sales_Register, Purchase_Register, GSTR1, GSTR2B, GSTR3B_Summary",
        )
        if uploaded_file is not None:
            if st.button("Run GST Sentinel Analysis", type="primary"):
                with st.spinner("Validating workbook and running GST rules + DRC-01C check + ML anomaly detection..."):
                    ok = run_analysis_pipeline(uploaded_file, uploaded_file.name)
                if ok:
                    st.success(f"Successfully analysed '{uploaded_file.name}'!")
                else:
                    st.error("Workbook validation failed. See details below.")

    with col_u2:
        st.subheader("Quick ICAI Demo")
        st.write("Load the bundled synthetic workbook for **Pratham Industrial Components Pvt. Ltd.**")
        if DEMO_DATA_PATH.exists():
            if st.button("Load Synthetic Demo Dataset", type="secondary"):
                with st.spinner("Loading synthetic dataset and running analysis..."):
                    ok = run_analysis_pipeline(DEMO_DATA_PATH, DEMO_DATA_PATH.name)
                if ok:
                    st.success("Synthetic demo dataset loaded and analysed!")
        else:
            st.warning("Demo dataset file not found in `data/`.")

    if "validation_report" in st.session_state:
        rep = st.session_state["validation_report"]
        st.subheader("Workbook Validation Summary")
        if rep["is_valid"]:
            st.success("All required worksheets and columns passed validation.")
            st.json(rep["row_counts"])
        else:
            for w in rep["warnings"]:
                st.error(w)

    if st.session_state.get("data_loaded"):
        tab1, tab2, tab3 = st.tabs(["Sales Register Preview", "Purchase Register Preview", "Upload Audit History"])
        with tab1:
            st.dataframe(st.session_state["sales"].head(15), use_container_width=True)
        with tab2:
            st.dataframe(st.session_state["purchases"].head(15), use_container_width=True)
        with tab3:
            st.dataframe(get_upload_history(), use_container_width=True)

# Guard for analysis-dependent pages
elif not st.session_state.get("data_loaded"):
    st.warning("No dataset loaded yet. Go to **Data Upload** to upload an Excel workbook or click **Load Synthetic Demo Dataset**.")
    if DEMO_DATA_PATH.exists() and st.button("Load Synthetic Demo Dataset Now", type="primary"):
        run_analysis_pipeline(DEMO_DATA_PATH, DEMO_DATA_PATH.name)
        st.rerun()

# ---------------------------------------------------------
# SECTION 2: OVERVIEW
# ---------------------------------------------------------
elif section == "Overview":
    st.header("Executive Compliance Overview")
    risks_df = get_risks()
    sales = st.session_state["sales"]
    purchases = st.session_state["purchases"]
    drc01c_summary = st.session_state["drc01c_summary_df"]
    threshold = st.session_state.get("drc01c_threshold", DRC01C_THRESHOLD_DEFAULT)

    # Prominent DRC-01C Alert Banner if any month breaches Rs. 25,00,000
    breached_periods = drc01c_summary[drc01c_summary["drc01c_triggered"]] if not drc01c_summary.empty else pd.DataFrame()
    if not breached_periods.empty:
        breach_list = ", ".join(
            f"{r['period']} (Excess: INR {r['excess_itc']:,.0f})"
            for _, r in breached_periods.iterrows()
        )
        st.error(
            f"🚨 **FORM GST DRC-01C NOTICE RISK (Rule 88D):** Monthly ITC availed in GSTR-3B exceeds GSTR-2B "
            f"by more than **INR {threshold:,.0f}** in period(s): **{breach_list}**. "
            f"Open **DRC-01C Monitor** in the sidebar to inspect and download your ready invoice-level reconciliation pack."
        )

    open_findings = risks_df[risks_df["status"] != "Resolved"] if not risks_df.empty else risks_df
    total_invoices = len(sales) + len(purchases)
    amount_under_review = float(open_findings["risk_amount"].sum()) if not open_findings.empty else 0.0
    high_count = int((open_findings["risk_level"] == "High").sum()) if not open_findings.empty else 0

    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Invoices Analysed", f"{total_invoices:,}")
    k2.metric("Open Findings", f"{len(open_findings):,}")
    k3.metric("High-Priority Findings", f"{high_count:,}")
    k4.metric("Amount Under Review", f"INR {amount_under_review:,.0f}")

    st.markdown("---")
    c1, c2 = st.columns(2)

    with c1:
        st.subheader("Findings by Priority Level")
        if not risks_df.empty:
            lvl_counts = risks_df["risk_level"].value_counts().reset_index()
            lvl_counts.columns = ["Risk Level", "Count"]
            fig = px.pie(
                lvl_counts,
                names="Risk Level",
                values="Count",
                color="Risk Level",
                color_discrete_map={"High": "#C0392B", "Medium": "#F39C12", "Low": "#27AE60"},
                hole=0.45,
            )
            st.plotly_chart(fig, use_container_width=True)
        else:
            st.info("No findings detected.")

    with c2:
        st.subheader("Exposure by Risk Category (INR)")
        if not risks_df.empty:
            cat_df = risks_df.groupby("risk_type", as_index=False)["risk_amount"].sum().sort_values("risk_amount", ascending=True)
            fig2 = px.bar(
                cat_df,
                x="risk_amount",
                y="risk_type",
                orientation="h",
                labels={"risk_amount": "Amount Under Review (INR)", "risk_type": "Category"},
                color_discrete_sequence=["#1B365D"],
            )
            st.plotly_chart(fig2, use_container_width=True)

# ---------------------------------------------------------
# SECTION 3: DRC-01C MONITOR (RULE 88D) & READY RECONCILIATION PACK
# ---------------------------------------------------------
elif section == "DRC-01C Monitor":
    st.header("🚨 FORM GST DRC-01C Monitor (Rule 88D) & Ready Reconciliation")
    st.write(
        "Automatically monitors every tax period to detect if **monthly ITC availed in GSTR-3B** exceeds "
        "**ITC reflected in GSTR-2B** by more than **INR 25,00,000** (configurable), and keeps an "
        "invoice-level **DRC-01C Part B Reconciliation Pack** ready for immediate review or portal response."
    )

    col_t1, col_t2 = st.columns([1, 2])
    with col_t1:
        custom_threshold = st.number_input(
            "DRC-01C Excess ITC Limit (INR)",
            min_value=100000.0,
            max_value=50000000.0,
            value=float(st.session_state.get("drc01c_threshold", DRC01C_THRESHOLD_DEFAULT)),
            step=100000.0,
            format="%.0f",
        )
    with col_t2:
        show_all_periods = st.checkbox("Include all months in reconciliation table (not just breached months)", value=False)

    drc_summary = detect_drc01c_risk(
        st.session_state["gstr3b"],
        st.session_state["gstr2b"],
        threshold=custom_threshold,
    )
    drc_recon = build_drc01c_reconciliation(
        purchases=st.session_state["purchases"],
        gstr2b=st.session_state["gstr2b"],
        gstr3b=st.session_state["gstr3b"],
        threshold=custom_threshold,
        only_triggered=not show_all_periods,
    )

    breached = drc_summary[drc_summary["drc01c_triggered"]]
    if not breached.empty:
        st.error(
            f"**ACTION REQUIRED — {len(breached)} Period(s) Breached the INR {custom_threshold:,.0f} DRC-01C Limit:** "
            + ", ".join(f"{r['period']} (Excess: INR {r['excess_itc']:,.2f})" for _, r in breached.iterrows())
        )
    else:
        st.success(f"All tax periods are within the INR {custom_threshold:,.0f} DRC-01C excess ITC limit.")

    # Visual Chart: Monthly Excess ITC vs Rs. 25,00,000 Threshold
    if not drc_summary.empty:
        fig = go.Figure()
        bar_colors = ["#C0392B" if trig else "#1B365D" for trig in drc_summary["drc01c_triggered"]]
        fig.add_trace(go.Bar(
            x=drc_summary["period"],
            y=drc_summary["excess_itc"],
            name="Excess ITC (GSTR-3B minus GSTR-2B)",
            marker_color=bar_colors,
            text=[f"INR {v:,.0f}" for v in drc_summary["excess_itc"]],
            textposition="outside",
        ))
        fig.add_hline(
            y=custom_threshold,
            line_dash="dash",
            line_color="#C0392B",
            annotation_text=f"DRC-01C Limit: INR {custom_threshold:,.0f}",
            annotation_position="top left",
        )
        fig.update_layout(
            title="Monthly Excess ITC (GSTR-3B Availed vs GSTR-2B Available)",
            xaxis_title="Tax Period",
            yaxis_title="Excess ITC (INR)",
            showlegend=False,
        )
        st.plotly_chart(fig, use_container_width=True)

    st.subheader("1. Monthly GSTR-3B vs GSTR-2B Summary")
    st.dataframe(drc_summary, use_container_width=True, hide_index=True)

    st.subheader("2. Ready Invoice-Level DRC-01C Part B Reconciliation")
    if drc_recon.empty:
        st.info("No reconciliation items to display for the selected filter.")
    else:
        total_explained = float(drc_recon["variance_amount"].sum())
        st.caption(
            f"Showing **{len(drc_recon)} reconciliation line item(s)** accounting for **INR {total_explained:,.2f}** "
            f"in GSTR-3B vs GSTR-2B variance."
        )
        st.dataframe(drc_recon, use_container_width=True, hide_index=True)

    # One-click Download of Standalone DRC-01C Reconciliation Pack
    drc_excel_bytes = generate_drc01c_reconciliation_excel(
        drc01c_summary_df=drc_summary,
        drc01c_recon_df=drc_recon,
        source_file=st.session_state["source_file"],
        threshold=custom_threshold,
    )
    st.download_button(
        label="📥 Download Ready DRC-01C Reconciliation Pack (.xlsx)",
        data=drc_excel_bytes,
        file_name="GST_Sentinel_DRC01C_Reconciliation_Pack.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

# ---------------------------------------------------------
# SECTION 4: RISK REGISTER
# ---------------------------------------------------------
elif section == "Risk Register":
    st.header("Interactive GST Risk Register")
    risks_df = get_risks()

    if risks_df.empty:
        st.success("No exceptions found in the uploaded dataset.")
    else:
        f1, f2, f3 = st.columns(3)
        levels = f1.multiselect("Filter by Priority", ["High", "Medium", "Low"], default=["High", "Medium", "Low"])
        periods = f2.multiselect("Filter by Period", sorted(risks_df["period"].unique()), default=sorted(risks_df["period"].unique()))
        statuses = f3.multiselect("Filter by Status", sorted(risks_df["status"].unique()), default=sorted(risks_df["status"].unique()))

        filtered = risks_df[
            risks_df["risk_level"].isin(levels)
            & risks_df["period"].isin(periods)
            & risks_df["status"].isin(statuses)
        ]

        st.dataframe(
            filtered[[
                "id", "period", "invoice_no", "party_name", "risk_type",
                "risk_amount", "review_score", "risk_level", "status", "explanation",
            ]],
            use_container_width=True,
            hide_index=True,
        )

        st.subheader("Update Reviewer Decision (Saved to SQLite)")
        u1, u2, u3 = st.columns([1, 1, 2])
        selected_id = u1.selectbox("Finding ID", filtered["id"].tolist() if not filtered.empty else risks_df["id"].tolist())
        new_status = u2.selectbox("New Status", ["Pending", "Under Review", "Resolved", "False Positive"])
        notes = u3.text_input("Reviewer Notes", placeholder="e.g., Supplier confirmed filing in next GSTR-1")
        if st.button("Save Review Status", type="primary"):
            update_risk_status(selected_id, new_status, notes)
            st.success(f"Updated Finding #{selected_id} to '{new_status}'.")
            st.rerun()

# ---------------------------------------------------------
# SECTION 5: VENDOR INTELLIGENCE
# ---------------------------------------------------------
elif section == "Vendor Intelligence":
    st.header("Supplier / Vendor Compliance Intelligence")
    vendor_intel = st.session_state["vendor_intel_df"]

    if vendor_intel.empty:
        st.info("No purchase data available.")
    else:
        st.dataframe(vendor_intel, use_container_width=True, hide_index=True)

        flagged_vendors = vendor_intel[vendor_intel["exception_count"] > 0]
        if not flagged_vendors.empty:
            st.subheader("Vendors with Open Compliance Exceptions")
            fig = px.bar(
                flagged_vendors,
                x="supplier_name",
                y="amount_under_review",
                color="exception_count",
                labels={
                    "supplier_name": "Supplier",
                    "amount_under_review": "Amount Under Review (INR)",
                    "exception_count": "Exception Count",
                },
                color_continuous_scale="Reds",
            )
            st.plotly_chart(fig, use_container_width=True)

# ---------------------------------------------------------
# SECTION 6: ANOMALY TRENDS
# ---------------------------------------------------------
elif section == "Anomaly Trends":
    st.header("Monthly ITC & Liability Anomaly Trends (Scikit-learn Isolation Forest)")
    anomalies_df = st.session_state["anomalies_df"]

    st.info(
        "Methodological Note: Isolation Forest flags statistical deviations as review signals — "
        "not confirmed GST errors. With 6 monthly observations, treat anomaly flags as illustrative "
        "triggers for professional review rather than robust predictive claims."
    )

    if not anomalies_df.empty:
        fig = go.Figure()
        fig.add_trace(go.Scatter(
            x=anomalies_df["period"],
            y=anomalies_df["outward_tax_liability"],
            mode="lines+markers",
            name="Outward Tax Liability (GSTR-3B)",
            line=dict(color="#1B365D", width=2.5),
        ))
        fig.add_trace(go.Scatter(
            x=anomalies_df["period"],
            y=anomalies_df["itc_claimed"],
            mode="lines+markers",
            name="ITC Claimed",
            line=dict(color="#2E86C1", width=2.5),
        ))

        flagged = anomalies_df[anomalies_df["anomaly"] == -1]
        if not flagged.empty:
            fig.add_trace(go.Scatter(
                x=flagged["period"],
                y=flagged["itc_claimed"],
                mode="markers",
                name="Flagged Anomaly",
                marker=dict(color="#C0392B", size=14, symbol="diamond"),
            ))

        fig.update_layout(
            xaxis_title="Tax Period",
            yaxis_title="Amount (INR)",
            hovermode="x unified",
        )
        st.plotly_chart(fig, use_container_width=True)
        st.dataframe(anomalies_df, use_container_width=True, hide_index=True)

# ---------------------------------------------------------
# SECTION 7: AI ASSISTANT (RAG)
# ---------------------------------------------------------
elif section == "AI Assistant":
    st.header("Evidence-Grounded GST AI Assistant (RAG)")
    risks_df = get_risks()

    finding_ctx = None
    if not risks_df.empty:
        options = ["None (General GST Compliance Question)"] + [
            f"#{row['id']} | {row['risk_type']} | {row['invoice_no']} ({row['period']})"
            for _, row in risks_df.iterrows()
        ]
        chosen = st.selectbox("Select a Flagged Finding to Investigate (Optional)", options)
        if chosen != options[0]:
            chosen_id = int(chosen.split("|")[0].replace("#", "").strip())
            finding_ctx = risks_df[risks_df["id"] == chosen_id].iloc[0].to_dict()

    user_q = st.text_area(
        "Ask a question about this finding or GST compliance rules:",
        value="Explain this exception, cite the relevant CGST provision, and give me a pre-filing verification checklist.",
        height=90,
    )

    if st.button("Generate Evidence-Grounded Guidance", type="primary"):
        with st.spinner("Retrieving curated GST knowledge base and generating guidance..."):
            res = generate_gst_guidance(user_q, finding_context=finding_ctx)
        st.caption(f"Engine Mode: **{res['mode']}**")
        st.markdown(res["answer"])
        if res["sources"]:
            with st.expander("Retrieved Knowledge Base Sources"):
                for src in res["sources"]:
                    st.write(f"- {src}")

# ---------------------------------------------------------
# SECTION 8: REPORTS
# ---------------------------------------------------------
elif section == "Reports":
    st.header("Downloadable Compliance Reports & Pre-Filing Checklist")
    risks_df = get_risks()
    vendor_intel = st.session_state["vendor_intel_df"]
    anomalies_df = st.session_state["anomalies_df"]
    drc_summary = st.session_state["drc01c_summary_df"]
    drc_recon = st.session_state["drc01c_recon_df"]
    source_file = st.session_state["source_file"]

    col_r1, col_r2, col_r3 = st.columns(3)

    excel_bytes = generate_excel_report(
        risks_df, vendor_intel, anomalies_df, source_file,
        drc01c_summary_df=drc_summary,
        drc01c_recon_df=drc_recon,
    )
    col_r1.download_button(
        label="Download Full Risk Register & DRC-01C Pack (.xlsx)",
        data=excel_bytes,
        file_name="GST_Sentinel_Risk_Register.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        type="primary",
    )

    csv_bytes = risks_df.to_csv(index=False).encode("utf-8")
    col_r2.download_button(
        label="Download Risk Register (.csv)",
        data=csv_bytes,
        file_name="GST_Sentinel_Risk_Register.csv",
        mime="text/csv",
    )

    md_text = generate_markdown_summary(risks_df, source_file)
    col_r3.download_button(
        label="Download Executive Summary (.md)",
        data=md_text.encode("utf-8"),
        file_name="GST_Sentinel_Review_Summary.md",
        mime="text/markdown",
    )

    st.subheader("Executive Review Summary Preview")
    st.markdown(md_text)
