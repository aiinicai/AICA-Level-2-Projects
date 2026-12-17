"""
gst_rules.py
Deterministic GST compliance and reconciliation rule engine.
Checks duplicate purchases, Books-vs-GSTR-2B missing ITC & tax mismatches,
Sales-vs-GSTR-1 omissions & taxable value differences, GSTR-1-vs-GSTR-3B
monthly liability differences, DRC-01C (Rule 88D) excess ITC threshold breaches
(default Rs. 25,00,000) with ready reconciliation pack, and GSTIN/data validity.
"""

import numpy as np
import pandas as pd
from data_processing import is_valid_gstin

DRC01C_THRESHOLD_DEFAULT = 2500000.0  # Rs. 25,00,000 monthly excess ITC limit


def detect_duplicates(purchases: pd.DataFrame) -> pd.DataFrame:
    """Detect duplicate purchase entries by normalized supplier GSTIN and invoice number."""
    if purchases.empty:
        return purchases.copy()
    key_col = "invoice_no_norm" if "invoice_no_norm" in purchases.columns else "invoice_no"
    return purchases[
        purchases.duplicated(subset=["supplier_gstin", key_col], keep=False)
    ].copy()


def detect_missing_itc(purchases: pd.DataFrame, gstr2b: pd.DataFrame) -> pd.DataFrame:
    """Identify purchase invoices present in books but absent from the uploaded GSTR-2B extract."""
    if purchases.empty:
        return pd.DataFrame()
    key_col = "invoice_no_norm" if "invoice_no_norm" in purchases.columns else "invoice_no"
    dedup_purchases = purchases.drop_duplicates(subset=["supplier_gstin", key_col], keep="first")
    result = dedup_purchases.merge(
        gstr2b,
        on=["supplier_gstin", key_col],
        how="left",
        suffixes=("_books", "_2b"),
        indicator=True,
    )
    return result[result["_merge"] == "left_only"].copy()


def detect_gstr2b_tax_mismatch(
    purchases: pd.DataFrame,
    gstr2b: pd.DataFrame,
    tolerance: float = 1.0,
) -> pd.DataFrame:
    """Detect tax amount differences between Purchase Register and GSTR-2B for matched invoices."""
    if purchases.empty or gstr2b.empty:
        return pd.DataFrame()
    key_col = "invoice_no_norm" if "invoice_no_norm" in purchases.columns else "invoice_no"
    dedup_purchases = purchases.drop_duplicates(subset=["supplier_gstin", key_col], keep="first")
    merged = dedup_purchases.merge(
        gstr2b,
        on=["supplier_gstin", key_col],
        how="inner",
        suffixes=("_books", "_2b"),
    )
    merged["tax_difference"] = (merged["total_tax_books"] - merged["total_tax_2b"]).round(2)
    return merged[merged["tax_difference"].abs() > tolerance].copy()


def reconcile_sales(
    sales: pd.DataFrame,
    gstr1: pd.DataFrame,
    tolerance: float = 1.0,
) -> pd.DataFrame:
    """Compare Sales Register with GSTR-1 for omissions and taxable value / tax differences."""
    if sales.empty and gstr1.empty:
        return pd.DataFrame()
    key_col = "invoice_no_norm" if "invoice_no_norm" in sales.columns else "invoice_no"
    result = sales.merge(
        gstr1,
        on=key_col,
        how="outer",
        suffixes=("_books", "_return"),
        indicator=True,
    )
    result["difference"] = (
        result["taxable_value_books"].fillna(0.0) - result["taxable_value_return"].fillna(0.0)
    ).round(2)
    result["tax_difference"] = (
        result["total_tax_books"].fillna(0.0) - result["total_tax_return"].fillna(0.0)
    ).round(2)

    exceptions = result[
        (result["_merge"] != "both")
        | (result["difference"].abs() > tolerance)
        | (result["tax_difference"].abs() > tolerance)
    ].copy()
    return exceptions


def compare_liability(
    gstr1: pd.DataFrame,
    gstr3b: pd.DataFrame,
    tolerance: float = 1.0,
) -> pd.DataFrame:
    """Compare monthly GSTR-1 outward tax totals with GSTR-3B outward tax liability."""
    if gstr1.empty or gstr3b.empty:
        return pd.DataFrame()
    monthly = gstr1.groupby("period", as_index=False)["total_tax"].sum()
    result = monthly.merge(gstr3b, on="period", how="outer")
    result["total_tax"] = result["total_tax"].fillna(0.0)
    result["outward_tax_liability"] = result["outward_tax_liability"].fillna(0.0)
    result["liability_difference"] = (
        result["total_tax"] - result["outward_tax_liability"]
    ).round(2)
    return result


def detect_drc01c_risk(
    gstr3b: pd.DataFrame,
    gstr2b: pd.DataFrame,
    threshold: float = DRC01C_THRESHOLD_DEFAULT,
) -> pd.DataFrame:
    """
    Rule 88D / FORM GST DRC-01C Monitor:
    Compare monthly ITC availed in GSTR-3B against ITC reflected in GSTR-2B.
    Flags any period where (itc_claimed - gstr2b_itc) > threshold (default Rs. 25,00,000).
    """
    if gstr3b.empty:
        return pd.DataFrame(columns=[
            "period", "itc_availed_3b", "itc_available_2b", "excess_itc",
            "excess_pct", "threshold_limit", "drc01c_triggered", "drc01c_status",
        ])

    monthly_3b = (
        gstr3b.groupby("period", as_index=False)["itc_claimed"]
        .sum()
        .rename(columns={"itc_claimed": "itc_availed_3b"})
    )
    if gstr2b.empty:
        monthly_2b = pd.DataFrame(columns=["period", "itc_available_2b"])
    else:
        monthly_2b = (
            gstr2b.groupby("period", as_index=False)["total_tax"]
            .sum()
            .rename(columns={"total_tax": "itc_available_2b"})
        )

    summary = monthly_3b.merge(monthly_2b, on="period", how="outer").fillna(0.0)
    summary["itc_availed_3b"] = summary["itc_availed_3b"].round(2)
    summary["itc_available_2b"] = summary["itc_available_2b"].round(2)
    summary["excess_itc"] = (summary["itc_availed_3b"] - summary["itc_available_2b"]).round(2)
    summary["excess_pct"] = np.where(
        summary["itc_available_2b"] > 0,
        ((summary["excess_itc"] / summary["itc_available_2b"]) * 100.0).round(2),
        np.where(summary["excess_itc"] > 0, 100.0, 0.0),
    )
    summary["threshold_limit"] = float(threshold)
    summary["drc01c_triggered"] = summary["excess_itc"] > float(threshold)
    summary["drc01c_status"] = np.where(
        summary["drc01c_triggered"],
        "DRC-01C ALERT (Limit Breached)",
        np.where(summary["excess_itc"] > 0, "Within Limit (Monitor)", "Matched / Excess in 2B"),
    )
    return summary.sort_values("period").reset_index(drop=True)


def build_drc01c_reconciliation(
    purchases: pd.DataFrame,
    gstr2b: pd.DataFrame,
    gstr3b: pd.DataFrame,
    threshold: float = DRC01C_THRESHOLD_DEFAULT,
    only_triggered: bool = True,
    tolerance: float = 1.0,
) -> pd.DataFrame:
    """
    Build a ready-to-use invoice-level DRC-01C Part B Reconciliation table explaining
    the exact monthly gap between GSTR-3B ITC availed and GSTR-2B ITC available.
    Decomposes variance into:
      1. Invoices in Purchase Register missing from GSTR-2B
      2. Tax mismatches where Books ITC > GSTR-2B ITC
      3. Duplicate Purchase Register entries inflating ITC
      4. Residual / Manual GSTR-3B vs Purchase Register variance (e.g., prior-period reclaim or manual entry)
    """
    summary = detect_drc01c_risk(gstr3b, gstr2b, threshold=threshold)
    if summary.empty:
        return pd.DataFrame()

    target_periods = (
        summary.loc[summary["drc01c_triggered"], "period"].tolist()
        if only_triggered
        else summary["period"].tolist()
    )
    if not target_periods:
        return pd.DataFrame(columns=[
            "period", "reconciliation_bucket", "invoice_no", "supplier_gstin",
            "supplier_name", "books_itc", "gstr2b_itc", "variance_amount",
            "drc01c_part_b_reason_hint", "recommended_action",
        ])

    rows = []

    # 1. Missing in GSTR-2B
    missing_2b = detect_missing_itc(purchases, gstr2b)
    if not missing_2b.empty:
        m_sub = missing_2b[missing_2b["period_books"].isin(target_periods)]
        for _, r in m_sub.iterrows():
            amt = round(float(r.get("total_tax_books", 0.0)), 2)
            rows.append({
                "period": r.get("period_books", ""),
                "reconciliation_bucket": "Invoice Missing in GSTR-2B",
                "invoice_no": r.get("invoice_no_books", r.get("invoice_no", "")),
                "supplier_gstin": r.get("supplier_gstin", ""),
                "supplier_name": r.get("supplier_name_books", ""),
                "books_itc": amt,
                "gstr2b_itc": 0.0,
                "variance_amount": amt,
                "drc01c_part_b_reason_hint": "Supplier non-filing / QRMP timing / B2B-to-B2C error (Verify eligibility under Sec 16(2)(aa))",
                "recommended_action": "Obtain supplier GSTR-1 filing proof or reverse ITC via DRC-03 / next GSTR-3B if not reflected.",
            })

    # 2. Tax Mismatch (Books > GSTR-2B or Books < GSTR-2B)
    tax_mm = detect_gstr2b_tax_mismatch(purchases, gstr2b, tolerance=tolerance)
    if not tax_mm.empty:
        t_sub = tax_mm[tax_mm["period_books"].isin(target_periods)]
        for _, r in t_sub.iterrows():
            b_tax = round(float(r.get("total_tax_books", 0.0)), 2)
            g_tax = round(float(r.get("total_tax_2b", 0.0)), 2)
            diff = round(b_tax - g_tax, 2)
            rows.append({
                "period": r.get("period_books", ""),
                "reconciliation_bucket": "GSTR-2B Tax Amount Mismatch",
                "invoice_no": r.get("invoice_no_books", r.get("invoice_no", "")),
                "supplier_gstin": r.get("supplier_gstin", ""),
                "supplier_name": r.get("supplier_name_books", ""),
                "books_itc": b_tax,
                "gstr2b_itc": g_tax,
                "variance_amount": diff,
                "drc01c_part_b_reason_hint": "Invoice tax amount mismatch between books and supplier GSTR-1",
                "recommended_action": "Verify original tax invoice; restrict ITC to eligible GSTR-2B amount or seek supplier amendment.",
            })

    # 3. Duplicate Purchase Entries
    dups = detect_duplicates(purchases)
    if not dups.empty:
        d_sub = dups[dups["period"].isin(target_periods)]
        if not d_sub.empty:
            grouped = d_sub.groupby(["period", "supplier_gstin", "invoice_no"], as_index=False).agg(
                supplier_name=("supplier_name", "first"),
                count=("invoice_no", "count"),
                total_tax=("total_tax", "first"),
            )
            for _, r in grouped.iterrows():
                extra_amt = round(float(r["total_tax"]) * (int(r["count"]) - 1), 2)
                rows.append({
                    "period": r["period"],
                    "reconciliation_bucket": "Duplicate Purchase Entry in Books",
                    "invoice_no": r["invoice_no"],
                    "supplier_gstin": r["supplier_gstin"],
                    "supplier_name": r.get("supplier_name", ""),
                    "books_itc": round(float(r["total_tax"]) * int(r["count"]), 2),
                    "gstr2b_itc": round(float(r["total_tax"]), 2),
                    "variance_amount": extra_amt,
                    "drc01c_part_b_reason_hint": "Inadvertent duplicate booking — Ineligible excess ITC",
                    "recommended_action": "Reverse duplicate ITC immediately (or pay via DRC-03 with Sec 50(3) interest if utilised).",
                })

    recon_df = pd.DataFrame(rows)

    # 4. Residual / Manual GSTR-3B Adjustment Variance per period so reconciliation ties to 100% of excess_itc
    residual_rows = []
    for period in target_periods:
        total_excess = float(summary.loc[summary["period"] == period, "excess_itc"].iloc[0])
        explained = (
            float(recon_df.loc[recon_df["period"] == period, "variance_amount"].sum())
            if not recon_df.empty
            else 0.0
        )
        residual = round(total_excess - explained, 2)
        if abs(residual) > tolerance:
            residual_rows.append({
                "period": period,
                "reconciliation_bucket": "Unexplained / Manual GSTR-3B Adjustment Variance",
                "invoice_no": f"3B-ADJ-{period}",
                "supplier_gstin": "RETURN-LEVEL",
                "supplier_name": "GSTR-3B Table 4 vs Purchase Register",
                "books_itc": round(total_excess - residual, 2),
                "gstr2b_itc": 0.0,
                "variance_amount": residual,
                "drc01c_part_b_reason_hint": "Prior-period ITC reclaimed / Import IGST (ICEGATE) / RCM / Clerical entry in GSTR-3B",
                "recommended_action": "Attach Bill of Entry / prior-period Table 4B(2) reclaim working or reverse excess via DRC-03.",
            })

    if residual_rows:
        recon_df = pd.concat([recon_df, pd.DataFrame(residual_rows)], ignore_index=True)

    if recon_df.empty:
        return pd.DataFrame(columns=[
            "period", "reconciliation_bucket", "invoice_no", "supplier_gstin",
            "supplier_name", "books_itc", "gstr2b_itc", "variance_amount",
            "drc01c_part_b_reason_hint", "recommended_action",
        ])

    return recon_df.sort_values(by=["period", "variance_amount"], ascending=[True, False]).reset_index(drop=True)


def detect_data_inconsistencies(sales: pd.DataFrame, purchases: pd.DataFrame) -> pd.DataFrame:
    """Identify minor data inconsistencies such as invalid GSTIN format."""
    issues = []
    for label, df, gstin_col, name_col in [
        ("Sales_Register", sales, "customer_gstin", "customer_name"),
        ("Purchase_Register", purchases, "supplier_gstin", "supplier_name"),
    ]:
        if df.empty or gstin_col not in df.columns:
            continue
        for _, row in df.iterrows():
            gstin_val = str(row.get(gstin_col, ""))
            if not is_valid_gstin(gstin_val):
                issues.append({
                    "source_sheet": label,
                    "period": row.get("period", ""),
                    "invoice_no": row.get("invoice_no", ""),
                    "party_gstin": gstin_val,
                    "party_name": row.get(name_col, ""),
                    "issue_detail": f"Invalid GSTIN format '{gstin_val}' in {label}.",
                    "amount": float(row.get("total_tax", 0.0)),
                })
    return pd.DataFrame(issues)
