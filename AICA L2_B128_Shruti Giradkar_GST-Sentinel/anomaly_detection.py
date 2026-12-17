"""
anomaly_detection.py
Unsupervised machine learning anomaly detection using Scikit-learn IsolationForest
on monthly GST ITC and liability trends, plus vendor exception concentration.
"""

import numpy as np
import pandas as pd
from sklearn.ensemble import IsolationForest


def detect_anomalies(gstr3b: pd.DataFrame, contamination: float = 0.17) -> pd.DataFrame:
    """
    Flag unusual monthly ITC and liability patterns using IsolationForest.
    Returns a copy of gstr3b with engineered features, 'anomaly' (1=normal, -1=unusual),
    and 'anomaly_label'.
    """
    data = gstr3b.copy().sort_values("period").reset_index(drop=True)
    if data.empty or "itc_claimed" not in data.columns:
        return data

    # Engineer supporting ratios for richer anomaly detection
    data["itc_to_liability_ratio"] = np.where(
        data["outward_tax_liability"] > 0,
        (data["itc_claimed"] / data["outward_tax_liability"]).round(3),
        0.0,
    )
    data["mom_itc_change_pct"] = data["itc_claimed"].pct_change().fillna(0.0).round(3)

    if len(data) < 3:
        data["anomaly"] = 1
        data["anomaly_label"] = "Normal (Insufficient History)"
        return data

    features = data[["itc_claimed", "itc_to_liability_ratio"]].fillna(0.0)
    model = IsolationForest(
        contamination=min(max(contamination, 0.05), 0.4),
        random_state=42,
    )
    data["anomaly"] = model.fit_predict(features)
    data["anomaly_label"] = data["anomaly"].map({1: "Normal", -1: "Unusual Movement"})
    return data


def build_vendor_intelligence(purchases: pd.DataFrame, risks_df: pd.DataFrame) -> pd.DataFrame:
    """Summarize supplier-level invoice volume, tax value, and recurring compliance exceptions."""
    if purchases.empty:
        return pd.DataFrame()

    vendor_summary = purchases.groupby(["supplier_gstin", "supplier_name"], as_index=False).agg(
        invoice_count=("invoice_no", "count"),
        total_taxable_value=("taxable_value", "sum"),
        total_itc=("total_tax", "sum"),
    )

    if not risks_df.empty and "party_gstin" in risks_df.columns:
        exc_counts = risks_df.groupby("party_gstin", as_index=False).agg(
            exception_count=("risk_type", "count"),
            amount_under_review=("risk_amount", "sum"),
            max_risk_score=("review_score", "max"),
        )
        vendor_summary = vendor_summary.merge(
            exc_counts,
            left_on="supplier_gstin",
            right_on="party_gstin",
            how="left",
        ).drop(columns=["party_gstin"], errors="ignore")
    else:
        vendor_summary["exception_count"] = 0
        vendor_summary["amount_under_review"] = 0.0
        vendor_summary["max_risk_score"] = 0

    vendor_summary["exception_count"] = vendor_summary["exception_count"].fillna(0).astype(int)
    vendor_summary["amount_under_review"] = vendor_summary["amount_under_review"].fillna(0.0).round(2)
    vendor_summary["max_risk_score"] = vendor_summary["max_risk_score"].fillna(0).astype(int)

    return vendor_summary.sort_values(
        by=["exception_count", "amount_under_review", "total_itc"],
        ascending=[False, False, False],
    ).reset_index(drop=True)
