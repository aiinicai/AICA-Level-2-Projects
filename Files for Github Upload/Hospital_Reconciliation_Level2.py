"""
Healthcare Hospital – Offline AI-Assisted UPI & Card Reconciliation
====================================================================
Single-click / batch workflow. No patient or transaction data is sent outside
of the hospital system.

Place the four daily source reports in one date folder and run this script
(or your existing .bat file). It creates Automated_Gpay_Card_Reconciliation.xlsx.

LEVEL-2 COMPONENTS (all offline and review-controlled)
1. Fuzzy reference matching: suggests likely matches after exact matching fails.
   It NEVER auto-posts or auto-matches a fuzzy result.
2. Local supervised ML classifier: predicts an exception category only when a
   historical, human-labelled CSV is available. It reports confidence.
3. Unsupervised anomaly detection: flags unusual transaction amounts for review.

Optional historical training file (same parent folder as this script):
    historical_exception_labels.csv
Required columns: Exception Category
Optional useful columns: System Remark, Staff Remark, Status, Mode, Payment Type,
                         Amount, Amount Difference, Match Basis

The script creates Historical_Exception_Labels_Template.csv if no training file
exists. Copy prior reviewed exceptions into that file, label them, and save it
as historical_exception_labels.csv. Do not use patient identifiers in it.
"""
import os
import re
import sys
import csv
import glob
import logging
import traceback
import subprocess
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd
from openpyxl import Workbook
from openpyxl.styles import Font, PatternFill, Alignment
from openpyxl.utils import get_column_letter
from openpyxl.formatting.rule import CellIsRule, FormulaRule
from openpyxl.comments import Comment
from openpyxl.worksheet.table import Table, TableStyleInfo

# Optional packages. Install the requirements file for the full Level-2 feature set.
try:
    from rapidfuzz import process, fuzz
    FUZZY_ENGINE = "RapidFuzz"
except ImportError:
    from difflib import SequenceMatcher
    process = fuzz = None
    FUZZY_ENGINE = "difflib fallback"

try:
    from sklearn.pipeline import Pipeline
    from sklearn.feature_extraction.text import TfidfVectorizer
    from sklearn.linear_model import LogisticRegression
    from sklearn.ensemble import IsolationForest
    SKLEARN_AVAILABLE = True
except ImportError:
    SKLEARN_AVAILABLE = False

# ----------------------------- Configuration -----------------------------
FUZZY_THRESHOLD = 90                 # Suggested match only at / above this score
ANOMALY_MIN_RECORDS = 20             # Minimum population for reliable detection
ANOMALY_CONTAMINATION = 0.02          # Expected unusual observations
ML_MIN_LABELLED_ROWS = 12             # Do not train on too little labelled data
ML_MIN_CLASSES = 2
OUTPUT_NAME = "Automated_Gpay_Card_Reconciliation.xlsx"
TRAINING_FILE = "historical_exception_labels.csv"
TEMPLATE_FILE = "Historical_Exception_Labels_Template.csv"
LOG_FILE = "reconciliation_run_log.txt"

# ----------------------------- General helpers -----------------------------
def clean_key(value):
    """Normalise IDs without converting meaningful leading zeroes to numbers."""
    if pd.isna(value):
        return ""
    text = str(value).strip()
    text = re.sub(r"\.0$", "", text)  # Excel may represent text ID as 123.0
    if text.lower() in {"nan", "none", "nat", "null"}:
        return ""
    return text.replace("'", "").replace(" ", "").strip()


def money(value):
    if pd.isna(value) or str(value).strip() == "":
        return 0.0
    try:
        return float(str(value).replace(",", "").replace("₹", "").strip())
    except (TypeError, ValueError):
        return 0.0


def normalise_text(value):
    """Normalise text only for fuzzy comparison; original IDs remain untouched."""
    return re.sub(r"[^A-Z0-9]", "", clean_key(value).upper())


def setup_logger(parent):
    log_path = os.path.join(parent, LOG_FILE)
    logger = logging.getLogger("hospital_reconciliation")
    logger.handlers.clear()
    logger.setLevel(logging.INFO)
    handler = logging.FileHandler(log_path, encoding="utf-8")
    handler.setFormatter(logging.Formatter("%(asctime)s | %(levelname)s | %(message)s"))
    logger.addHandler(handler)
    return logger


def validate_columns(df, required, report_name):
    missing = [column for column in required if column not in df.columns]
    if missing:
        raise ValueError(
            f"{report_name} format validation failed. Missing required column(s): "
            + ", ".join(missing)
            + ". Check whether the export format/header has changed."
        )


def detect_excel_header(path, required_columns, max_rows=30, sheet_name=0):
    """Find row containing all (or most) required headers, avoiding fixed row dependence."""
    preview = pd.read_excel(path, header=None, nrows=max_rows, dtype=str, sheet_name=sheet_name)
    expected = {str(x).strip().upper() for x in required_columns}
    best_row, best_score = None, -1
    for index, row in preview.iterrows():
        values = {str(x).strip().upper() for x in row.dropna().tolist()}
        score = len(expected & values)
        if score > best_score:
            best_row, best_score = index, score
    # A high threshold avoids silently treating a data row as headers.
    required_score = max(2, min(len(expected), max(2, len(expected) // 2)))
    if best_score < required_score:
        raise ValueError(f"Could not locate the header row in {os.path.basename(path)}.")
    return best_row


def read_excel_detected(path, required_columns, report_name, engine=None):
    header = detect_excel_header(path, required_columns)
    try:
        df = pd.read_excel(path, header=header, dtype=str, engine=engine)
    except ImportError as exc:
        raise RuntimeError(
            f"Cannot read {report_name}. Install the required Excel reader, or export the file as .xlsx. Details: {exc}"
        ) from exc
    df.columns = [str(c).strip() for c in df.columns]
    validate_columns(df, required_columns, report_name)
    return df


def load_bank(path):
    required = ["Description", "Transaction Amount(INR)", "Cr/Dr"]
    if path.lower().endswith(".xls"):
        try:
            return read_excel_detected(path, required, "Bank statement", engine="xlrd")
        except Exception:
            # Retains compatibility where xlrd is unavailable but LibreOffice exists locally.
            outdir = os.path.join(os.path.dirname(path), "_converted")
            os.makedirs(outdir, exist_ok=True)
            try:
                subprocess.run(
                    ["libreoffice", "--headless", "--convert-to", "xlsx", "--outdir", outdir, path],
                    check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
                )
                converted = os.path.join(outdir, Path(path).stem + ".xlsx")
                return read_excel_detected(converted, required, "Converted bank statement")
            except (FileNotFoundError, subprocess.CalledProcessError) as exc:
                raise RuntimeError(
                    "Unable to read .xls bank statement. Install xlrd, or save the bank report as .xlsx."
                ) from exc
    return read_excel_detected(path, required, "Bank statement")


def index_rows(df, key_column):
    index = {}
    for _, row in df.iterrows():
        key = clean_key(row.get(key_column, ""))
        if key:
            index.setdefault(key, []).append(row)
    return index


def fuzzy_suggestion(value, candidate_keys, threshold=FUZZY_THRESHOLD):
    """Return (original candidate key, similarity score), or ('', ''). Review only."""
    query = normalise_text(value)
    candidates = [key for key in candidate_keys if normalise_text(key)]
    if not query or not candidates:
        return "", ""
    if process is not None:
        normalised_map = {normalise_text(key): key for key in candidates}
        result = process.extractOne(query, list(normalised_map.keys()), scorer=fuzz.ratio)
        if result and result[1] >= threshold:
            return normalised_map[result[0]], round(float(result[1]), 1)
    else:
        best_key, best_score = "", 0.0
        for key in candidates:
            score = SequenceMatcher(None, query, normalise_text(key)).ratio() * 100
            if score > best_score:
                best_key, best_score = key, score
        if best_score >= threshold:
            return best_key, round(best_score, 1)
    return "", ""


# ---------------------- Offline ML classification layer ----------------------
def create_training_template(parent):
    path = os.path.join(parent, TEMPLATE_FILE)
    if os.path.exists(path):
        return
    examples = pd.DataFrame(columns=[
        "Exception Category", "System Remark", "Staff Remark", "Status",
        "Mode", "Payment Type", "Amount", "Amount Difference", "Match Basis",
    ])
    examples.to_csv(path, index=False, encoding="utf-8-sig")


def exception_feature_text(row):
    fields = ["System Remark", "Staff Remark", "Status", "Mode", "Payment Type", "Match Basis"]
    words = []
    for field in fields:
        value = row.get(field, "")
        if pd.notna(value) and str(value).strip():
            words.append(f"{field.replace(' ', '_')}={str(value).strip()}")
    amount_diff = money(row.get("Amount Difference", 0))
    if amount_diff:
        words.append("amount_difference")
        if abs(amount_diff) <= 1:
            words.append("rounding_difference")
    return " ".join(words)


def train_exception_classifier(parent, logger):
    """Train only from real, human-labelled historical data. Never invent training labels."""
    path = os.path.join(parent, TRAINING_FILE)
    if not SKLEARN_AVAILABLE or not os.path.exists(path):
        return None, "ML unavailable – no sklearn or no labelled historical file"
    try:
        train = pd.read_csv(path, dtype=str, encoding_errors="replace").fillna("")
        if "Exception Category" not in train.columns:
            return None, "ML unavailable – training file lacks 'Exception Category'"
        train = train[train["Exception Category"].astype(str).str.strip() != ""].copy()
        train["_features"] = train.apply(exception_feature_text, axis=1)
        train = train[train["_features"].str.strip() != ""]
        classes = train["Exception Category"].nunique()
        if len(train) < ML_MIN_LABELLED_ROWS or classes < ML_MIN_CLASSES:
            return None, f"ML awaiting labels – need {ML_MIN_LABELLED_ROWS}+ rows and {ML_MIN_CLASSES}+ categories"
        model = Pipeline([
            ("tfidf", TfidfVectorizer(ngram_range=(1, 2), min_df=1, sublinear_tf=True)),
            ("classifier", LogisticRegression(max_iter=2000, class_weight="balanced", random_state=42)),
        ])
        model.fit(train["_features"], train["Exception Category"])
        note = f"Local ML model trained on {len(train)} reviewed exceptions across {classes} categories"
        logger.info(note)
        return model, note
    except Exception as exc:
        logger.warning("Local ML classifier unavailable: %s", exc)
        return None, f"ML unavailable – training file error: {exc}"


def predict_exception(model, record):
    if model is None:
        return "", ""
    try:
        features = exception_feature_text(record)
        if not features:
            return "", ""
        probabilities = model.predict_proba([features])[0]
        idx = int(np.argmax(probabilities))
        return str(model.classes_[idx]), round(float(probabilities[idx]) * 100, 1)
    except Exception:
        return "", ""


def rule_based_category(status, remark, amount_difference):
    """Transparent fallback. It is explicitly rules, not represented as ML."""
    text = (str(status) + " " + str(remark)).lower()
    diff = abs(money(amount_difference))
    if "wrong mode" in text:
        return "Wrong payment mode"
    if "duplicate" in text:
        return "Duplicate reference"
    if "amount difference" in text and diff <= 1:
        return "Rounding difference"
    if "amount difference" in text:
        return "Amount difference"
    if "fuzzy" in text or "probable" in text:
        return "Reference typo / truncated reference"
    if "not found" in text:
        return "Missing or timing difference"
    return "Manual review required"


# ------------------------- Anomaly detection layer --------------------------
def add_anomaly_flags(df, amount_column, date_column=None):
    """Adds a local IsolationForest amount anomaly flag; never blocks matching."""
    result = df.copy()
    result["Anomaly Flag"] = "Not assessed"
    result["Anomaly Score"] = ""
    if not SKLEARN_AVAILABLE or len(result) < ANOMALY_MIN_RECORDS:
        result["Anomaly Flag"] = "Insufficient data / sklearn unavailable"
        return result
    values = result[amount_column].map(money).to_numpy().reshape(-1, 1)
    # Constant amounts cannot be meaningfully isolated.
    if len(np.unique(values)) < 3:
        result["Anomaly Flag"] = "Insufficient amount variation"
        return result
    try:
        model = IsolationForest(contamination=ANOMALY_CONTAMINATION, random_state=42)
        labels = model.fit_predict(values)
        scores = model.decision_function(values)
        result["Anomaly Flag"] = np.where(labels == -1, "Review – unusual amount", "Normal range")
        result["Anomaly Score"] = np.round(scores, 4)
    except Exception:
        result["Anomaly Flag"] = "Not assessed"
    return result


# -------------------------- Workbook output helpers --------------------------
def write_sheet(wb, name, df, empty_headers=None):
    ws = wb.create_sheet(name)
    if df is None or len(df.columns) == 0:
        headers = empty_headers or ["No Data"]
        ws.append(headers)
    else:
        ws.append(list(df.columns))
        for rec in df.itertuples(index=False, name=None):
            values = []
            for value in rec:
                if pd.isna(value):
                    values.append(None)
                elif isinstance(value, np.integer):
                    values.append(int(value))
                elif isinstance(value, np.floating):
                    values.append(float(value))
                else:
                    values.append(value)
            ws.append(values)
    ws.freeze_panes = "A2"
    ws.auto_filter.ref = ws.dimensions
    ws.row_dimensions[1].height = 30
    for cell in ws[1]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="1F4E78")
        cell.alignment = Alignment(wrap_text=True, vertical="center")
    for column in ws.columns:
        letter = get_column_letter(column[0].column)
        max_length = max([len(str(x.value)) if x.value is not None else 0 for x in column[:300]] + [10])
        ws.column_dimensions[letter].width = min(max(max_length + 2, 12), 38)
    if ws.max_row > 1:
        try:
            table = Table(displayName="T_" + re.sub(r"[^A-Za-z0-9]", "", name)[:20],
                          ref=f"A1:{get_column_letter(ws.max_column)}{ws.max_row}")
            table.tableStyleInfo = TableStyleInfo(name="TableStyleMedium2", showRowStripes=True, showColumnStripes=False)
            ws.add_table(table)
        except ValueError:
            pass
    return ws


def style_workbook(wb):
    for ws in wb.worksheets:
        ws.sheet_view.showGridLines = False
        for row in ws.iter_rows():
            for cell in row:
                if cell.value is not None:
                    cell.alignment = Alignment(vertical="center", wrap_text=False)
        headers = {str(ws.cell(1, c).value).strip().lower(): c for c in range(1, ws.max_column + 1)}
        if "status" in headers and ws.max_row > 1:
            col = get_column_letter(headers["status"])
            rng = f"{col}2:{col}{ws.max_row}"
            ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Matched"'], fill=PatternFill("solid", fgColor="C6EFCE")))
            ws.conditional_formatting.add(rng, CellIsRule(operator="equal", formula=['"Probable Match - Review"'], fill=PatternFill("solid", fgColor="FFF2CC")))


# ------------------------- Reconciliation processing -------------------------
def build_reconciliation(soft_path, pos_path, upi_path, bank_path, out_path, parent, logger):
    # Input loading and schema controls
    soft = read_excel_detected(soft_path, ["RECEIPT NO", "MODE", "Mode No", "RRN", "Amount"], "Hospital software report")
    soft = soft.dropna(subset=["RECEIPT NO"]).copy()
    for c in ["MODE", "Mode No", "RRN", "Amount", "RECEIPT DATE", "RECEIPT NO"]:
        if c in soft:
            soft[c] = soft[c].fillna("").astype(str).str.strip()
    soft["ModeKey"] = soft["Mode No"].map(clean_key)
    soft["RRNKey"] = soft["RRN"].map(clean_key)
    soft["AmountNum"] = soft["Amount"].map(money)

    trans = pd.read_csv(upi_path, dtype=str, keep_default_na=False, encoding_errors="replace")
    trans.columns = [str(c).strip() for c in trans.columns]
    validate_columns(trans, ["Cloud Ref ID", "RRN", "Amount", "Payment Mode", "Txn Status"], "Pine Labs transaction report")
    for c in ["Cloud Ref ID", "RRN", "Amount", "Payment Mode", "Txn Status", "Customer Payment Mode ID", "Date", "Transaction ID"]:
        if c in trans:
            trans[c] = trans[c].fillna("").astype(str).str.strip()
    if "Customer Payment Mode ID" not in trans:
        trans["Customer Payment Mode ID"] = ""
    trans["CloudKey"] = trans["Cloud Ref ID"].map(clean_key)
    trans["RRNKey"] = trans["RRN"].map(clean_key)
    trans["CloudKeyValid"] = trans["CloudKey"].map(lambda x: "" if x in ("", "0") else x)
    trans["AmountNum"] = trans["Amount"].map(money)
    trans["ModeUpper"] = trans["Payment Mode"].str.upper()
    trans["StatusLower"] = trans["Txn Status"].str.lower()
    upi_success = trans[(trans["ModeUpper"] == "UPI") & (trans["StatusLower"] == "success")].copy()
    card_success = trans[(trans["ModeUpper"] == "CARD") & (trans["StatusLower"] == "success")].copy()

    bank = load_bank(bank_path)
    bank = bank.dropna(subset=["Description"]).copy()
    bank["Description"] = bank["Description"].fillna("").astype(str).str.strip()
    bank["Bank UPI No"] = bank["Description"].str.extract(r"UPI/([^/]+)", expand=False).fillna("").map(clean_key)
    bank["Bank Amount Num"] = bank["Transaction Amount(INR)"].map(money)
    bank["CrDr"] = bank["Cr/Dr"].fillna("").astype(str).str.upper().str.strip()
    bank_upi = bank[(bank["Bank UPI No"] != "") & (bank["CrDr"] == "CR")].copy()

    upi_idx = index_rows(upi_success, "CloudKeyValid")
    upi_rrn_idx = index_rows(upi_success, "RRNKey")
    card_idx = index_rows(card_success, "CloudKeyValid")
    bank_idx = index_rows(bank_upi, "Bank UPI No")

    # UPI: four deterministic priorities, followed only by a REVIEW-ONLY fuzzy suggestion.
    upi_soft = soft[soft["MODE"].str.upper().isin(["POS QR CODE", "UPI/GPAY"])].copy()
    match_indexes = [
        ("Mode No", upi_idx, "Mode No → Cloud Ref ID"),
        ("Mode No", upi_rrn_idx, "Mode No → Pine Labs RRN"),
        ("RRN", upi_idx, "Software RRN → Cloud Ref ID"),
        ("RRN", upi_rrn_idx, "Software RRN → Pine Labs RRN"),
    ]
    upi_records = []
    all_fuzzy_candidates = list(set(upi_idx) | set(upi_rrn_idx) | set(bank_idx))
    for _, row in upi_soft.iterrows():
        mode_no, rrn, amount = clean_key(row.get("Mode No", "")), clean_key(row.get("RRN", "")), money(row.get("Amount", 0))
        status, remark, account_type, found_key, match_amount, basis = "Not Found", "No matching reference in Pine Labs UPI or bank statement", "Not Found", "", None, ""
        selected_rows = []
        for software_field, lookup, label in match_indexes:
            candidate = mode_no if software_field == "Mode No" else rrn
            if candidate and candidate != "0" and lookup.get(candidate):
                selected_rows, basis = lookup[candidate], label
                break
        if selected_rows:
            if len(selected_rows) > 1:
                status, remark = "Duplicate Reference", f"Multiple Pine Labs UPI rows found using {basis}"
            else:
                transaction = selected_rows[0]
                found_key = clean_key(transaction.get("CloudKeyValid", "")) if "Cloud" in basis else clean_key(transaction.get("RRNKey", ""))
                match_amount, account_type = money(transaction.get("AmountNum", 0)), "New Pos Report"
                status = "Matched" if abs(amount - match_amount) < 0.005 else "Amount Difference"
                remark = f"{basis} matched" if status == "Matched" else f"{basis} matched but transaction amount differs"
        else:
            bank_key = mode_no if mode_no in bank_idx else (rrn if rrn in bank_idx else "")
            if bank_key:
                selected_rows = bank_idx[bank_key]
                if len(selected_rows) > 1:
                    status, remark = "Duplicate Reference", "Multiple bank UPI credits have the same UPI reference"
                else:
                    found_key, match_amount, account_type = bank_key, money(selected_rows[0].get("Bank Amount Num", 0)), "ICICI Bank Saving AC"
                    status = "Matched" if abs(amount - match_amount) < 0.005 else "Amount Difference"
                    remark = "Matched with direct UPI bank credit" if status == "Matched" else "Bank UPI reference matched but amount differs"
            else:
                card_key = mode_no if mode_no in card_idx else (rrn if rrn in card_idx else "")
                if card_key:
                    status, remark = "Wrong Mode - Card", "Software receipt is classified as UPI but Pine Labs shows CARD"

        suggested_ref, score = ("", "")
        if status == "Not Found":
            # Try mode number first, then RRN. Suggested only; staff evidence is mandatory.
            suggested_ref, score = fuzzy_suggestion(mode_no or rrn, all_fuzzy_candidates)
            if suggested_ref:
                status = "Probable Match - Review"
                remark = f"No exact match. Fuzzy reference suggestion: {suggested_ref} ({score}% similarity). Verify against source evidence before correction."

        upi_records.append({
            "RECEIPT NO": row.get("RECEIPT NO", ""), "Payment Type": row.get("Payment Type", ""),
            "Patient Type": row.get("Patient Type", ""), "UHID": row.get("UHID", ""), "PATIENT NAME": row.get("PATIENT NAME", ""),
            "Payer": row.get("Payer", ""), "RRN": rrn, "RECEIPT DATE": row.get("RECEIPT DATE", ""),
            "MODE": row.get("MODE", ""), "Mode No": mode_no, "Amount": amount, "User": row.get("User", ""),
            "Accounts Types": account_type, "Matched Reference": found_key, "Matched Amount": match_amount if match_amount is not None else "",
            "Amt Diff": round(amount - match_amount, 2) if match_amount is not None else "", "Match Basis": basis,
            "Fuzzy Suggested Reference": suggested_ref, "Fuzzy Similarity %": score, "Status": status, "System Remark": remark,
        })
    upi_df = pd.DataFrame(upi_records)
    upi_df = add_anomaly_flags(upi_df, "Amount")

    # Card reconciliation (aggregate by last four card digits, as in the original process)
    card_map = {}
    for key, rows in card_idx.items():
        if len(rows) == 1:
            suffix = clean_key(rows[0].get("Customer Payment Mode ID", ""))[-4:]
            card_map[key] = suffix.zfill(4) if suffix else ""
    card_soft = soft[soft["MODE"].str.upper() == "CARD"].copy()
    card_rows = []
    for _, row in card_soft.iterrows():
        key = clean_key(row.get("Mode No", ""))
        if len(key) == 4 and key.isdigit():
            card_no, mapping = key.zfill(4), "Card suffix directly available in Mode No"
        elif key in card_map:
            card_no, mapping = card_map[key], "Mapped from Pine Labs Cloud Ref ID"
        else:
            card_no, mapping = "", "Card number not found in Pine Labs report"
        card_rows.append({"RECEIPT NO": row.get("RECEIPT NO", ""), "RRN": clean_key(row.get("RRN", "")), "MODE": row.get("MODE", ""),
                          "Mode No": key, "Card No": card_no, "Amount": money(row.get("Amount", 0)), "Mapping Remark": mapping})
    card_soft_df = pd.DataFrame(card_rows)
    card_soft_df = add_anomaly_flags(card_soft_df, "Amount")

    pos_raw = read_excel_detected(pos_path, ["Card Number", "Transaction Type", "Transaction Amount"], "ICICI POS report")
    pos_raw["Card No"] = pos_raw["Card Number"].fillna("").astype(str).str[-4:]
    pos_purch = pos_raw[pos_raw["Transaction Type"].fillna("").astype(str).str.upper().eq("PURCHASE")].copy()
    pos_purch["Transaction Amount Num"] = pos_purch["Transaction Amount"].map(money)
    soft_sum = card_soft_df.groupby("Card No", dropna=False)["Amount"].sum().to_dict()
    pos_sum = pos_purch.groupby("Card No", dropna=False)["Transaction Amount Num"].sum().to_dict()
    card_compare = []
    for key in sorted(set(soft_sum) | set(pos_sum)):
        if not key:
            continue
        sa, pa = money(soft_sum.get(key, 0)), money(pos_sum.get(key, 0))
        diff = round(sa - pa, 2)
        status = "Matched" if abs(diff) < 0.005 else ("Software Only" if pa == 0 else ("POS Only" if sa == 0 else "Amount Difference"))
        card_compare.append({"Card No": key, "Software Amount": sa, "POS Amount": pa, "Amt Diff": diff, "Status": status,
                             "System Remark": "Card-wise totals agree" if status == "Matched" else "Review card-wise amount difference"})
    card_compare_df = pd.DataFrame(card_compare)

    # Exceptions and local ML/rule suggestions
    classifier, ml_note = train_exception_classifier(parent, logger)
    exceptions = []
    for _, row in upi_df.iterrows():
        if row["Status"] != "Matched":
            record = {"Reconciliation": "UPI", "Receipt No": row["RECEIPT NO"], "Reference": row["Mode No"], "RRN": row["RRN"],
                      "Mode": row["MODE"], "Payment Type": row["Payment Type"], "Amount": row["Amount"], "Amount Difference": row["Amt Diff"],
                      "Status": row["Status"], "Match Basis": row["Match Basis"], "System Remark": row["System Remark"], "Staff Remark": ""}
            prediction, confidence = predict_exception(classifier, record)
            record["Suggested Exception Category"] = prediction or rule_based_category(record["Status"], record["System Remark"], record["Amount Difference"])
            record["Suggestion Method"] = "Local ML" if prediction else "Transparent rule fallback"
            record["ML Confidence %"] = confidence if prediction else ""
            record["Fuzzy Suggested Reference"] = row["Fuzzy Suggested Reference"]
            record["Fuzzy Similarity %"] = row["Fuzzy Similarity %"]
            record["Anomaly Flag"] = row["Anomaly Flag"]
            exceptions.append(record)
    for _, row in card_compare_df.iterrows():
        if row["Status"] != "Matched":
            record = {"Reconciliation": "Card", "Receipt No": "", "Reference": row["Card No"], "RRN": "", "Mode": "CARD", "Payment Type": "",
                      "Amount": row["Software Amount"] - row["POS Amount"], "Amount Difference": row["Amt Diff"], "Status": row["Status"],
                      "Match Basis": "Card suffix aggregate", "System Remark": row["System Remark"], "Staff Remark": ""}
            prediction, confidence = predict_exception(classifier, record)
            record["Suggested Exception Category"] = prediction or rule_based_category(record["Status"], record["System Remark"], record["Amount Difference"])
            record["Suggestion Method"] = "Local ML" if prediction else "Transparent rule fallback"
            record["ML Confidence %"] = confidence if prediction else ""
            record["Fuzzy Suggested Reference"] = ""; record["Fuzzy Similarity %"] = ""; record["Anomaly Flag"] = ""
            exceptions.append(record)
    for _, row in card_soft_df[card_soft_df["Card No"] == ""].iterrows():
        exceptions.append({"Reconciliation": "Card Mapping", "Receipt No": row["RECEIPT NO"], "Reference": row["Mode No"], "RRN": row["RRN"], "Mode": "CARD", "Payment Type": "",
                           "Amount": row["Amount"], "Amount Difference": "", "Status": "Card No Not Found", "Match Basis": "", "System Remark": row["Mapping Remark"], "Staff Remark": "",
                           "Suggested Exception Category": "Card reference unavailable", "Suggestion Method": "Transparent rule fallback", "ML Confidence %": "",
                           "Fuzzy Suggested Reference": "", "Fuzzy Similarity %": "", "Anomaly Flag": row["Anomaly Flag"]})
    exceptions_df = pd.DataFrame(exceptions)

    # Workbook
    wb = Workbook()
    wb.remove(wb.active)
    software_cols = [c for c in ["RECEIPT NO", "Payment Type", "Patient Type", "UHID", "PATIENT NAME", "Payer", "RRN", "RECEIPT DATE", "MODE", "Mode No", "Amount", "User"] if c in soft.columns]
    write_sheet(wb, "Software Data", soft[software_cols])
    write_sheet(wb, "Gpay Software Data", upi_df)
    write_sheet(wb, "All transactions report", trans)
    write_sheet(wb, "ICICI Bank Saving AC", bank)
    write_sheet(wb, "Card Software Data", card_soft_df)
    write_sheet(wb, "Card Pos Report", pos_purch.drop(columns=["Transaction Amount Num"], errors="ignore"))
    write_sheet(wb, "Card Reco", card_compare_df, ["Card No", "Software Amount", "POS Amount", "Amt Diff", "Status", "System Remark"])
    ex_ws = write_sheet(wb, "Exceptions", exceptions_df, ["Reconciliation", "Receipt No", "Reference", "Status"])
    if ex_ws.max_column:
        ex_ws["N1"].comment = Comment("AI/ML suggestions are review aids only. Staff must verify source evidence before any correction or posting.", "Hospital Reconciliation")

    # Dashboard is deliberately the operational interface; no UI is required.
    dash = wb.create_sheet("Dashboard", 0)
    dash.merge_cells("A1:B1")
    dash["A1"] = "HEALTHCARE HOSPITAL – DAILY UPI & CARD RECONCILIATION"
    dash["A1"].font = Font(size=14, bold=True, color="FFFFFF")
    dash["A1"].fill = PatternFill("solid", fgColor="1F4E78")
    dash["A2"], dash["B2"] = "Metric", "Value"
    for cell in dash[2]:
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = PatternFill("solid", fgColor="365F91")
    metrics = [
        ("Run timestamp", datetime.now().strftime("%d-%b-%Y %H:%M:%S")),
        ("UPI software receipts", len(upi_df)), ("UPI matched", int((upi_df["Status"] == "Matched").sum())),
        ("UPI exceptions", int((upi_df["Status"] != "Matched").sum())), ("UPI probable fuzzy matches – review", int((upi_df["Status"] == "Probable Match - Review").sum())),
        ("UPI unusual amount flags", int((upi_df["Anomaly Flag"] == "Review – unusual amount").sum())), ("UPI software amount", round(upi_df["Amount"].sum(), 2)),
        ("Card software receipts", len(card_soft_df)), ("Card POS purchase transactions", len(pos_purch)),
        ("Card total difference", round(card_soft_df["Amount"].sum() - pos_purch["Transaction Amount Num"].sum(), 2)),
        ("Open exception rows", len(exceptions_df)), ("Fuzzy engine", FUZZY_ENGINE), ("ML status", ml_note),
        ("Data privacy", "All matching, ML and anomaly checks run locally; no external API used."),
    ]
    for r, (label, value) in enumerate(metrics, 3):
        dash.cell(r, 1, label); dash.cell(r, 2, value)
        dash.cell(r, 1).fill = PatternFill("solid", fgColor="E7E6E6")
        dash.cell(r, 2).fill = PatternFill("solid", fgColor="E7E6E6")
    instructions_row = len(metrics) + 5
    dash.cell(instructions_row, 1, "Daily controlled process")
    dash.cell(instructions_row, 1).font = Font(bold=True, color="FFFFFF")
    dash.cell(instructions_row, 1).fill = PatternFill("solid", fgColor="1F4E78")
    instructions = [
        "1. Save the four authorised raw source reports in one daily date folder.",
        "2. Double-click the approved run file. No manual data entry is required.",
        "3. Review Exceptions and all 'Probable Match - Review' / anomaly flags.",
        "4. Verify source evidence before correcting or posting any item.",
        "5. Add reviewed historical exception labels to historical_exception_labels.csv to improve the local ML model.",
    ]
    for i, instruction in enumerate(instructions, instructions_row + 1):
        dash.cell(i, 1, instruction)
    dash.column_dimensions["A"].width, dash.column_dimensions["B"].width = 52, 78
    dash.freeze_panes = "A3"

    style_workbook(wb)
    try:
        wb.calculation.fullCalcOnLoad = True
        wb.calculation.forceFullCalc = True
        wb.calculation.calcMode = "auto"
    except AttributeError:
        pass
    wb.save(out_path)

    return {
        "upi_count": len(upi_df), "upi_matched": int((upi_df["Status"] == "Matched").sum()),
        "upi_exceptions": int((upi_df["Status"] != "Matched").sum()), "fuzzy_review": int((upi_df["Status"] == "Probable Match - Review").sum()),
        "anomalies": int((upi_df["Anomaly Flag"] == "Review – unusual amount").sum()),
        "card_count": len(card_soft_df), "card_pos_count": len(pos_purch),
        "card_diff": round(card_soft_df["Amount"].sum() - pos_purch["Transaction Amount Num"].sum(), 2),
        "exception_rows": len(exceptions_df), "ml_note": ml_note,
    }


# ----------------------------- Folder selection -----------------------------
def locate_daily_folder(parent):
    tests = [
        lambda n: n.lower().startswith("cashcollection_modewise") and n.lower().endswith(".xlsx"),
        lambda n: "icici_pos_cd" in n.lower() and n.lower().endswith(".xlsx"),
        lambda n: "all transactions" in n.lower() and n.lower().endswith(".csv"),
        lambda n: "optransactionhistory" in n.lower() and n.lower().endswith((".xls", ".xlsx")),
    ]
    candidates = []
    folders = [parent] + [os.path.join(parent, x) for x in os.listdir(parent) if os.path.isdir(os.path.join(parent, x)) and not x.startswith("_")]
    for folder in folders:
        names = os.listdir(folder)
        if all(any(test(name) for name in names) for test in tests):
            candidates.append(folder)
    if not candidates:
        raise FileNotFoundError("No daily folder contains all four required original reports.")
    return max(candidates, key=os.path.getmtime)


def choose(folder, test):
    matches = [name for name in os.listdir(folder) if test(name)]
    if not matches:
        raise FileNotFoundError("Required report not found in " + folder)
    if len(matches) > 1:
        # Most recently modified matching file is selected and recorded in the audit log.
        matches.sort(key=lambda name: os.path.getmtime(os.path.join(folder, name)), reverse=True)
    return os.path.join(folder, matches[0])


def main():
    parent = os.path.dirname(os.path.abspath(__file__))
    logger = setup_logger(parent)
    create_training_template(parent)
    try:
        folder = os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else locate_daily_folder(parent)
        software = choose(folder, lambda n: n.lower().startswith("cashcollection_modewise") and n.lower().endswith(".xlsx"))
        pos = choose(folder, lambda n: "icici_pos_cd" in n.lower() and n.lower().endswith(".xlsx"))
        upi = choose(folder, lambda n: "all transactions" in n.lower() and n.lower().endswith(".csv"))
        bank = choose(folder, lambda n: "optransactionhistory" in n.lower() and n.lower().endswith((".xls", ".xlsx")))
        output = os.path.join(folder, OUTPUT_NAME)
        logger.info("START | folder=%s | software=%s | pos=%s | upi=%s | bank=%s", folder, os.path.basename(software), os.path.basename(pos), os.path.basename(upi), os.path.basename(bank))
        stats = build_reconciliation(software, pos, upi, bank, output, parent, logger)
        logger.info("SUCCESS | output=%s | UPI=%s matched=%s exceptions=%s fuzzy_review=%s anomalies=%s | card_difference=%s | exception_rows=%s", output, stats["upi_count"], stats["upi_matched"], stats["upi_exceptions"], stats["fuzzy_review"], stats["anomalies"], stats["card_diff"], stats["exception_rows"])
        print("\n" + "=" * 65)
        print("RECONCILIATION COMPLETED SUCCESSFULLY")
        print("=" * 65)
        print("Output:", output)
        print(f"UPI: {stats['upi_matched']} matched out of {stats['upi_count']} | {stats['upi_exceptions']} exceptions")
        print(f"Fuzzy suggestions requiring evidence review: {stats['fuzzy_review']}")
        print(f"Unusual amount flags: {stats['anomalies']}")
        print(f"Card: {stats['card_count']} software receipts / {stats['card_pos_count']} POS purchases | Difference: ₹{stats['card_diff']:,.2f}")
        print("ML status:", stats["ml_note"])
        print("Audit log:", os.path.join(parent, LOG_FILE))
        print("=" * 65)
    except Exception as exc:
        logger.exception("FAILED | %s", exc)
        print("\nRECONCILIATION FAILED – no output should be relied upon.")
        print("Reason:", exc)
        print("See audit log:", os.path.join(parent, LOG_FILE))
    finally:
        input("\nPress Enter to close...")


if __name__ == "__main__":
    main()
