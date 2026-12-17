"""
risk_engine.py
Configurable priority scoring and unified Risk Register builder.
Includes Rule 88D / FORM GST DRC-01C threshold monitoring (default Rs. 25,00,000).
NOTE: Scores are internal review prioritization indicators, NOT statutory
ratings or probabilities of receiving a GST notice.
"""

import pandas as pd
from gst_rules import (
    DRC01C_THRESHOLD_DEFAULT,
    detect_duplicates,
    detect_missing_itc,
    detect_gstr2b_tax_mismatch,
    reconcile_sales,
    compare_liability,
    detect_drc01c_risk,
    detect_data_inconsistencies,
)

# Configurable illustrative priority scores
RISK_SCORES = {
    "DRC-01C Threshold Breach (Rule 88D)": 95,
    "Potential Duplicate ITC": 90,
    "GSTR-3B Liability Mismatch": 85,
    "GSTR-2B Tax Mismatch": 80,
    "GSTR-1 Taxable Value Mismatch": 80,
    "Missing Invoice in GSTR-1": 75,
    "Missing Invoice in GSTR-2B": 65,
    "Unusual Monthly ITC Movement": 60,
    "Minor Data Inconsistency": 30,
}


def calculate_risk(score: int) -> str:
    """Map numeric review priority score to High / Medium / Low priority band."""
    if score >= 80:
        return "High"
    elif score >= 50:
        return "Medium"
    return "Low"


def build_risk_register(
    sales: pd.DataFrame,
    purchases: pd.DataFrame,
    gstr1: pd.DataFrame,
    gstr2b: pd.DataFrame,
    gstr3b: pd.DataFrame,
    anomalies_df: pd.DataFrame = None,
    source_file: str = "Uploaded Workbook",
    tolerance: float = 1.0,
    drc01c_threshold: float = DRC01C_THRESHOLD_DEFAULT,
) -> pd.DataFrame:
    """
    Run all GST rule checks (including DRC-01C Rs. 25,00,000 excess ITC check)
    and assemble a consolidated, prioritized Risk Register.
    """
    findings = []

    # 0. DRC-01C Threshold Breach (Rule 88D: Monthly GSTR-3B ITC - GSTR-2B ITC > Rs. 25,00,000)
    drc01c_df = detect_drc01c_risk(gstr3b, gstr2b, threshold=drc01c_threshold)
    if not drc01c_df.empty:
        breached = drc01c_df[drc01c_df["drc01c_triggered"]]
        for _, row in breached.iterrows():
            score = RISK_SCORES["DRC-01C Threshold Breach (Rule 88D)"]
            excess = round(float(row["excess_itc"]), 2)
            findings.append({
                "period": row["period"],
                "invoice_no": f"DRC01C-{row['period']}",
                "party_gstin": "SELF-RETURN",
                "party_name": "Monthly ITC Reconciliation (3B vs 2B)",
                "risk_type": "DRC-01C Threshold Breach (Rule 88D)",
                "risk_amount": excess,
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"DRC-01C ALERT for {row['period']}: ITC availed in GSTR-3B (INR {row['itc_availed_3b']:,.2f}) "
                    f"exceeds ITC reflected in GSTR-2B (INR {row['itc_available_2b']:,.2f}) by INR {excess:,.2f}, "
                    f"crossing the INR {drc01c_threshold:,.0f} threshold. GST department may issue FORM GST DRC-01C "
                    f"under Rule 88D. Invoice-level reconciliation pack is ready in the DRC-01C Monitor."
                ),
                "verification_steps": (
                    "1. Open the 'DRC-01C Monitor' tab and download the ready invoice-level reconciliation pack. "
                    "2. Categorise every variance invoice into valid Part B reasons (e.g., QRMP/late supplier filing, prior-period reclaim, IGST imports). "
                    "3. Reverse any ineligible excess ITC before filing GSTR-3B (or prepare DRC-03 payment / DRC-01C Part B reply within 7 days of intimation)."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 1. Duplicate Purchase Invoices (Potential Duplicate ITC)
    dups = detect_duplicates(purchases)
    if not dups.empty:
        grouped = dups.groupby(["supplier_gstin", "invoice_no"], as_index=False).agg(
            period=("period", "first"),
            supplier_name=("supplier_name", "first"),
            count=("invoice_no", "count"),
            total_tax=("total_tax", "first"),
        )
        for _, row in grouped.iterrows():
            score = RISK_SCORES["Potential Duplicate ITC"]
            excess_tax = round(float(row["total_tax"]) * (int(row["count"]) - 1), 2)
            findings.append({
                "period": row["period"],
                "invoice_no": row["invoice_no"],
                "party_gstin": row["supplier_gstin"],
                "party_name": row.get("supplier_name", ""),
                "risk_type": "Potential Duplicate ITC",
                "risk_amount": excess_tax,
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"Purchase invoice {row['invoice_no']} from {row.get('supplier_name', row['supplier_gstin'])} "
                    f"appears {int(row['count'])} times in Purchase Register. Potential duplicate ITC exposure of INR {excess_tax:,.2f}."
                ),
                "verification_steps": (
                    "1. Verify original tax invoice and voucher entries in accounting software. "
                    "2. Confirm whether the duplicate entry was reversed before GSTR-3B ITC claim. "
                    "3. Retain supporting ledger extract for audit trail."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 2. Missing ITC (Books vs GSTR-2B)
    missing_2b = detect_missing_itc(purchases, gstr2b)
    if not missing_2b.empty:
        for _, row in missing_2b.iterrows():
            score = RISK_SCORES["Missing Invoice in GSTR-2B"]
            tax_amt = round(float(row.get("total_tax_books", 0.0)), 2)
            inv_no = row.get("invoice_no_books", row.get("invoice_no", ""))
            findings.append({
                "period": row.get("period_books", ""),
                "invoice_no": inv_no,
                "party_gstin": row.get("supplier_gstin", ""),
                "party_name": row.get("supplier_name_books", ""),
                "risk_type": "Missing Invoice in GSTR-2B",
                "risk_amount": tax_amt,
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"Purchase invoice {inv_no} (tax INR {tax_amt:,.2f}) is recorded in Purchase Register "
                    f"but absent from the uploaded GSTR-2B extract. Exception requires investigation (not automatic proof of ITC ineligibility)."
                ),
                "verification_steps": (
                    "1. Check if supplier filed GSTR-1 after the GSTR-2B cut-off date or is a QRMP filer. "
                    "2. Verify invoice number/GSTIN accuracy on the supplier's tax invoice. "
                    "3. Defer ITC claim until reflected in GSTR-2B per Section 16(2)(aa) & Rule 36(4) and follow up with supplier."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 3. GSTR-2B Tax Mismatch
    tax_mismatch_2b = detect_gstr2b_tax_mismatch(purchases, gstr2b, tolerance=tolerance)
    if not tax_mismatch_2b.empty:
        for _, row in tax_mismatch_2b.iterrows():
            score = RISK_SCORES["GSTR-2B Tax Mismatch"]
            diff = round(float(row["tax_difference"]), 2)
            inv_no = row.get("invoice_no_books", row.get("invoice_no", ""))
            findings.append({
                "period": row.get("period_books", ""),
                "invoice_no": inv_no,
                "party_gstin": row.get("supplier_gstin", ""),
                "party_name": row.get("supplier_name_books", ""),
                "risk_type": "GSTR-2B Tax Mismatch",
                "risk_amount": abs(diff),
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"Tax mismatch for invoice {inv_no}: Books tax is INR {row['total_tax_books']:,.2f} "
                    f"vs GSTR-2B tax INR {row['total_tax_2b']:,.2f} (difference INR {diff:,.2f})."
                ),
                "verification_steps": (
                    "1. Inspect the physical/e-invoice tax breakup (CGST/SGST/IGST) against books. "
                    "2. Check if a credit/debit note was issued by the supplier. "
                    "3. Restrict ITC to the lower eligible figure and request supplier amendment in GSTR-1 if supplier erred."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 4. Sales Register vs GSTR-1 Reconciliation
    sales_exc = reconcile_sales(sales, gstr1, tolerance=tolerance)
    if not sales_exc.empty:
        for _, row in sales_exc.iterrows():
            merge_flag = row["_merge"]
            if merge_flag == "left_only":
                score = RISK_SCORES["Missing Invoice in GSTR-1"]
                inv_no = row.get("invoice_no_books", "")
                tax_amt = round(float(row.get("total_tax_books", 0.0)), 2)
                findings.append({
                    "period": row.get("period_books", ""),
                    "invoice_no": inv_no,
                    "party_gstin": row.get("customer_gstin_books", ""),
                    "party_name": row.get("customer_name_books", ""),
                    "risk_type": "Missing Invoice in GSTR-1",
                    "risk_amount": tax_amt,
                    "review_score": score,
                    "risk_level": calculate_risk(score),
                    "explanation": (
                        f"Sales invoice {inv_no} (taxable value INR {row.get('taxable_value_books', 0):,.2f}, "
                        f"tax INR {tax_amt:,.2f}) is in Sales Register but missing from GSTR-1."
                    ),
                    "verification_steps": (
                        "1. Confirm whether invoice was cancelled or belongs to a different tax period. "
                        "2. Verify e-invoice / e-way bill generation status. "
                        "3. Include the omitted invoice in GSTR-1 before filing to avoid under-reporting outward supplies."
                    ),
                    "source_file": source_file,
                    "status": "Pending",
                })
            elif merge_flag == "right_only":
                score = RISK_SCORES["Missing Invoice in GSTR-1"]
                inv_no = row.get("invoice_no_return", "")
                tax_amt = round(float(row.get("total_tax_return", 0.0)), 2)
                findings.append({
                    "period": row.get("period_return", ""),
                    "invoice_no": inv_no,
                    "party_gstin": row.get("customer_gstin_return", ""),
                    "party_name": row.get("customer_name_return", ""),
                    "risk_type": "Extra Invoice in GSTR-1",
                    "risk_amount": tax_amt,
                    "review_score": score,
                    "risk_level": calculate_risk(score),
                    "explanation": (
                        f"Invoice {inv_no} appears in GSTR-1 (tax INR {tax_amt:,.2f}) but not in Sales Register."
                    ),
                    "verification_steps": (
                        "1. Check if invoice was omitted from accounting books or uploaded in duplicate on GST portal. "
                        "2. Reconcile with billing system and e-invoice portal."
                    ),
                    "source_file": source_file,
                    "status": "Pending",
                })
            else:
                score = RISK_SCORES["GSTR-1 Taxable Value Mismatch"]
                inv_no = row.get("invoice_no_books", row.get("invoice_no_return", ""))
                val_diff = round(float(row["difference"]), 2)
                tax_diff = round(float(row["tax_difference"]), 2)
                findings.append({
                    "period": row.get("period_books", row.get("period_return", "")),
                    "invoice_no": inv_no,
                    "party_gstin": row.get("customer_gstin_books", ""),
                    "party_name": row.get("customer_name_books", ""),
                    "risk_type": "GSTR-1 Taxable Value Mismatch",
                    "risk_amount": abs(val_diff) if abs(val_diff) > tolerance else abs(tax_diff),
                    "review_score": score,
                    "risk_level": calculate_risk(score),
                    "explanation": (
                        f"Value/tax mismatch for sales invoice {inv_no}: Books taxable value INR {row['taxable_value_books']:,.2f} "
                        f"vs GSTR-1 INR {row['taxable_value_return']:,.2f} (value difference INR {val_diff:,.2f}, tax difference INR {tax_diff:,.2f})."
                    ),
                    "verification_steps": (
                        "1. Cross-check original sales invoice copy and customer ledger. "
                        "2. Verify whether any discount or credit note was adjusted directly in GSTR-1. "
                        "3. Correct the GSTR-1 line item prior to filing to match books of account."
                    ),
                    "source_file": source_file,
                    "status": "Pending",
                })

    # 5. Monthly GSTR-1 vs GSTR-3B Liability Comparison
    liab_df = compare_liability(gstr1, gstr3b, tolerance=tolerance)
    if not liab_df.empty:
        liab_exc = liab_df[liab_df["liability_difference"].abs() > tolerance]
        for _, row in liab_exc.iterrows():
            score = RISK_SCORES["GSTR-3B Liability Mismatch"]
            diff = round(float(row["liability_difference"]), 2)
            direction = "understated" if diff > 0 else "overstated"
            findings.append({
                "period": row["period"],
                "invoice_no": f"SUMMARY-{row['period']}",
                "party_gstin": "SELF-RETURN",
                "party_name": "Monthly GSTR-3B Summary",
                "risk_type": "GSTR-3B Liability Mismatch",
                "risk_amount": abs(diff),
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"For period {row['period']}, GSTR-3B outward tax liability (INR {row['outward_tax_liability']:,.2f}) "
                    f"is {direction} by INR {abs(diff):,.2f} compared to GSTR-1 total tax (INR {row['total_tax']:,.2f})."
                ),
                "verification_steps": (
                    "1. Reconcile GSTR-1 auto-populated figures with Table 3.1 of GSTR-3B. "
                    "2. Check for credit/debit notes, advances, or prior-period adjustments. "
                    "3. Correct GSTR-3B liability before filing to prevent Rule 88C intimation and Section 50 interest."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 6. ML Anomaly Findings (Optional)
    if anomalies_df is not None and not anomalies_df.empty and "anomaly" in anomalies_df.columns:
        flagged = anomalies_df[anomalies_df["anomaly"] == -1]
        for _, row in flagged.iterrows():
            score = RISK_SCORES["Unusual Monthly ITC Movement"]
            findings.append({
                "period": row["period"],
                "invoice_no": f"TREND-{row['period']}",
                "party_gstin": "ML-SIGNAL",
                "party_name": "Monthly ITC Trend",
                "risk_type": "Unusual Monthly ITC Movement",
                "risk_amount": round(float(row.get("itc_claimed", 0.0)), 2),
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": (
                    f"Isolation Forest flagged period {row['period']} for unusual monthly ITC movement "
                    f"(ITC claimed: INR {row.get('itc_claimed', 0):,.2f}). Statistical review signal — not proof of a GST error."
                ),
                "verification_steps": (
                    "1. Review major capital goods or bulk raw material purchases in this period. "
                    "2. Verify that all high-value ITC invoices are eligible under Section 16 & not blocked under Section 17(5). "
                    "3. Document business rationale for the spike."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    # 7. Minor Data Inconsistencies
    data_issues = detect_data_inconsistencies(sales, purchases)
    if not data_issues.empty:
        for _, row in data_issues.iterrows():
            score = RISK_SCORES["Minor Data Inconsistency"]
            findings.append({
                "period": row["period"],
                "invoice_no": row["invoice_no"],
                "party_gstin": row["party_gstin"],
                "party_name": row["party_name"],
                "risk_type": "Minor Data Inconsistency",
                "risk_amount": round(float(row["amount"]), 2),
                "review_score": score,
                "risk_level": calculate_risk(score),
                "explanation": row["issue_detail"],
                "verification_steps": (
                    "1. Validate counterparty GSTIN on the official GST portal. "
                    "2. Correct master data in accounting software before generating return JSON."
                ),
                "source_file": source_file,
                "status": "Pending",
            })

    if not findings:
        return pd.DataFrame(columns=[
            "period", "invoice_no", "party_gstin", "party_name", "risk_type",
            "risk_amount", "review_score", "risk_level", "explanation",
            "verification_steps", "source_file", "status",
        ])

    df_out = pd.DataFrame(findings)
    df_out = df_out.sort_values(by=["review_score", "risk_amount"], ascending=[False, False]).reset_index(drop=True)
    return df_out
