"""
AI-Powered GST ITC Reconciliation Assistant
AICA Level 2 - Capstone Project

What it does
------------
1. Reads the client's Purchase Register and the GSTR-2B download (CSV or Excel).
2. Cleans and normalises GSTINs and invoice numbers (case, spaces, slashes, leading zeros).
3. Matches invoices: exact match first, then fuzzy match on invoice number.
4. Classifies every invoice:
      MATCHED              - present in both, amounts agree (within tolerance)
      AMOUNT_MISMATCH      - present in both, taxable value / tax differs
      MISSING_IN_2B        - in books but vendor has not filed / not reflected -> ITC at risk
      MISSING_IN_BOOKS     - in 2B but not recorded in books -> possible unclaimed ITC
5. Produces a formatted Excel report (Summary + one sheet per status + Vendor follow-up).
6. Uses Google Gemini (optional) to draft polite follow-up emails to each defaulting vendor.
   If no API key is set, a built-in template is used, so the tool always works offline.

How to run
----------
    pip install -r requirements.txt
    python gst_itc_recon.py --books purchase_register.csv --gstr2b gstr2b.csv --out report.xlsx

Optional AI drafting (Gemini API key from Google AI Studio):
    set GEMINI_API_KEY=your_key        (Windows)
    export GEMINI_API_KEY=your_key     (Mac/Linux)
"""

import argparse
import difflib
import json
import os
import re
import sys
import urllib.request
from datetime import datetime

import pandas as pd
from openpyxl import load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

TOLERANCE = 1.0          # rupees; differences up to this are treated as rounding
FUZZY_CUTOFF = 0.85      # similarity needed to treat two invoice numbers as the same
GEMINI_MODEL = "gemini-2.0-flash"

STATUS_COLOURS = {
    "MATCHED": "C6EFCE",
    "AMOUNT_MISMATCH": "FFEB9C",
    "MISSING_IN_2B": "FFC7CE",
    "MISSING_IN_BOOKS": "BDD7EE",
}

REQUIRED = ["GSTIN", "Vendor", "Invoice_No", "Invoice_Date", "Taxable_Value", "IGST", "CGST", "SGST"]


# ---------------------------------------------------------------- loading & cleaning
def load(path):
    if path.lower().endswith((".xlsx", ".xls")):
        df = pd.read_excel(path)
    else:
        df = pd.read_csv(path)
    df.columns = [c.strip().replace(" ", "_") for c in df.columns]
    missing = [c for c in REQUIRED if c not in df.columns]
    if missing:
        sys.exit(f"ERROR: {path} is missing columns: {missing}")
    for c in ["Taxable_Value", "IGST", "CGST", "SGST"]:
        df[c] = pd.to_numeric(df[c], errors="coerce").fillna(0.0)
    df["GSTIN"] = df["GSTIN"].astype(str).str.upper().str.strip()
    df["Invoice_No"] = df["Invoice_No"].astype(str).str.strip()
    df["Inv_Key"] = df["Invoice_No"].apply(normalise_invoice)
    df["Total_Tax"] = df["IGST"] + df["CGST"] + df["SGST"]
    return df


def normalise_invoice(x):
    """'INV/26-27/0045', 'inv-26-27-45' -> 'INV|26|27|45' so formatting differences don't break matching."""
    tokens = re.findall(r"[A-Z]+|\d+", str(x).upper())
    return "|".join(t.lstrip("0") or "0" if t.isdigit() else t for t in tokens)


GSTIN_RE = re.compile(r"^\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]$")


def gstin_valid(g):
    return bool(GSTIN_RE.match(g))


# ---------------------------------------------------------------- reconciliation
def reconcile(books, b2b):
    rows = []
    used_2b = set()

    for i, b in books.iterrows():
        cand = b2b[(b2b["GSTIN"] == b["GSTIN"]) & (~b2b.index.isin(used_2b))]
        match = cand[cand["Inv_Key"] == b["Inv_Key"]]
        how = "Exact"
        if match.empty and not cand.empty:
            # Fuzzy match is accepted only when the taxable value also agrees,
            # so similar-looking numbers (e.g. 0008 vs 0018) are never paired wrongly.
            same_amt = cand[(cand["Taxable_Value"] - b["Taxable_Value"]).abs() <= TOLERANCE]
            best = difflib.get_close_matches(b["Inv_Key"], same_amt["Inv_Key"].tolist(), n=1, cutoff=FUZZY_CUTOFF)
            if best:
                match = same_amt[same_amt["Inv_Key"] == best[0]]
                how = "Fuzzy"
        if match.empty:
            rows.append(make_row(b, None, "MISSING_IN_2B", "-",
                                 "Vendor has not filed GSTR-1 or invoice not uploaded. ITC at risk - follow up."))
            continue
        m = match.iloc[0]
        used_2b.add(match.index[0])
        dv = round(b["Taxable_Value"] - m["Taxable_Value"], 2)
        dt = round(b["Total_Tax"] - m["Total_Tax"], 2)
        if abs(dv) <= TOLERANCE and abs(dt) <= TOLERANCE:
            if b["Invoice_No"] == m["Invoice_No"]:
                note = "OK"
            else:
                how = how if how == "Fuzzy" else "Normalised"
                note = f"Matched despite invoice no. format difference ({m['Invoice_No']})"
            rows.append(make_row(b, m, "MATCHED", how, note))
        else:
            rows.append(make_row(b, m, "AMOUNT_MISMATCH", how,
                                 f"Taxable diff Rs {dv:,.2f}; Tax diff Rs {dt:,.2f}. Verify invoice / ask vendor to amend."))

    for j, m in b2b[~b2b.index.isin(used_2b)].iterrows():
        rows.append(make_row(None, m, "MISSING_IN_BOOKS", "-",
                             "Appears in GSTR-2B but not in books. Check if bill received / not booked - ITC may be unclaimed."))

    out = pd.DataFrame(rows)
    out["GSTIN_Valid"] = out["GSTIN"].apply(lambda g: "Yes" if gstin_valid(g) else "CHECK")
    return out


def make_row(b, m, status, how, remark):
    src = b if b is not None else m
    return {
        "Status": status,
        "Match_Type": how,
        "GSTIN": src["GSTIN"],
        "Vendor": src["Vendor"],
        "Invoice_No_Books": b["Invoice_No"] if b is not None else "",
        "Invoice_No_2B": m["Invoice_No"] if m is not None else "",
        "Invoice_Date": src["Invoice_Date"],
        "Taxable_Books": b["Taxable_Value"] if b is not None else 0.0,
        "Taxable_2B": m["Taxable_Value"] if m is not None else 0.0,
        "Tax_Books": b["Total_Tax"] if b is not None else 0.0,
        "Tax_2B": m["Total_Tax"] if m is not None else 0.0,
        "ITC_at_Risk": (b["Total_Tax"] - (m["Total_Tax"] if m is not None else 0.0)) if b is not None else 0.0,
        "Remarks": remark,
    }


# ---------------------------------------------------------------- AI email drafting
PROMPT = """You are a polite, professional accounts executive at a Chartered Accountant's office in India.
Write a short follow-up email to the vendor below about GST Input Tax Credit issues found while reconciling
our Purchase Register with GSTR-2B for {period}.

Vendor: {vendor}  (GSTIN {gstin})
Issues:
{issues}

Rules:
- Subject line first, starting with "Subject:".
- Under 150 words. Courteous, firm, no threats.
- Ask them to upload / amend the invoices in GSTR-1 (or GSTR-1A) before the next filing due date.
- List invoice numbers and amounts exactly as given. Do not invent any figures.
- Sign off as "Accounts Team, {client}".
"""


def issues_text(g):
    lines = []
    for _, r in g.iterrows():
        if r["Status"] == "MISSING_IN_2B":
            lines.append(f"- Invoice {r['Invoice_No_Books']} dated {r['Invoice_Date']}: taxable Rs {r['Taxable_Books']:,.2f}, "
                         f"GST Rs {r['Tax_Books']:,.2f} - not reflected in our GSTR-2B.")
        else:
            lines.append(f"- Invoice {r['Invoice_No_Books']}: our books show taxable Rs {r['Taxable_Books']:,.2f} / GST Rs {r['Tax_Books']:,.2f}, "
                         f"GSTR-2B shows taxable Rs {r['Taxable_2B']:,.2f} / GST Rs {r['Tax_2B']:,.2f}.")
    return "\n".join(lines)


def call_gemini(prompt, key):
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{GEMINI_MODEL}:generateContent?key={key}"
    body = json.dumps({"contents": [{"parts": [{"text": prompt}]}],
                       "generationConfig": {"temperature": 0.3}}).encode()
    req = urllib.request.Request(url, data=body, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = json.loads(r.read())
    return data["candidates"][0]["content"]["parts"][0]["text"].strip()


def template_email(vendor, period, issues, client):
    return (f"Subject: GST ITC discrepancy - {period} - action required\n\n"
            f"Dear {vendor} team,\n\n"
            f"While reconciling our purchase records with GSTR-2B for {period}, we found the following:\n"
            f"{issues}\n\n"
            "We request you to kindly upload / amend these invoices in your GSTR-1 (or GSTR-1A) before the next "
            "filing due date so that the credit reflects correctly. Please share the filing acknowledgement once done.\n\n"
            f"Thank you for your cooperation.\n\nRegards,\nAccounts Team, {client}")


def draft_emails(recon, period, client):
    key = os.environ.get("GEMINI_API_KEY", "").strip()
    follow = recon[recon["Status"].isin(["MISSING_IN_2B", "AMOUNT_MISMATCH"])]
    emails = []
    for (gstin, vendor), g in follow.groupby(["GSTIN", "Vendor"]):
        issues = issues_text(g)
        source = "Template"
        text = None
        if key:
            try:
                text = call_gemini(PROMPT.format(period=period, vendor=vendor, gstin=gstin, issues=issues, client=client), key)
                source = "Gemini AI"
            except Exception as e:
                print(f"  Gemini call failed for {vendor} ({e}); using template.")
        if text is None:
            text = template_email(vendor, period, issues, client)
        emails.append({"Vendor": vendor, "GSTIN": gstin, "Invoices": len(g),
                       "ITC_at_Risk": round(g["ITC_at_Risk"].clip(lower=0).sum(), 2),
                       "Drafted_By": source, "Email_Draft": text})
    return pd.DataFrame(emails)


# ---------------------------------------------------------------- Excel report
def write_report(recon, emails, path, period, client):
    summary = (recon.groupby("Status")
               .agg(Invoices=("Status", "size"), Tax_Books=("Tax_Books", "sum"), Tax_2B=("Tax_2B", "sum"))
               .reindex(list(STATUS_COLOURS)).fillna(0).reset_index())
    at_risk = recon.loc[recon["Status"] == "MISSING_IN_2B", "Tax_Books"].sum() + \
        recon.loc[recon["Status"] == "AMOUNT_MISMATCH", "ITC_at_Risk"].clip(lower=0).sum()
    unclaimed = recon.loc[recon["Status"] == "MISSING_IN_BOOKS", "Tax_2B"].sum()

    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame({"": [f"GST ITC Reconciliation - {client}", f"Period: {period}",
                           f"Generated: {datetime.now():%d-%b-%Y %H:%M}", "",
                           f"ITC at risk (books > 2B): Rs {at_risk:,.2f}",
                           f"Possible unclaimed ITC (2B > books): Rs {unclaimed:,.2f}", ""]}
                     ).to_excel(xw, sheet_name="Summary", index=False, header=False)
        summary.to_excel(xw, sheet_name="Summary", index=False, startrow=8)
        recon.to_excel(xw, sheet_name="All Invoices", index=False)
        for st in STATUS_COLOURS:
            recon[recon["Status"] == st].to_excel(xw, sheet_name=st.title().replace("_", " ")[:31], index=False)
        emails.to_excel(xw, sheet_name="Vendor Follow-up", index=False)

    wb = load_workbook(path)
    hdr = Font(bold=True, color="FFFFFF")
    hfill = PatternFill("solid", fgColor="1F4E78")
    for ws in wb.worksheets:
        start = 9 if ws.title == "Summary" else 1
        for c in ws[start]:
            if c.value is not None:
                c.font, c.fill = hdr, hfill
        for col in ws.columns:
            letter = get_column_letter(col[0].column)
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            ws.column_dimensions[letter].width = min(max(12, width + 2), 60)
        if ws.title != "Summary":
            ws.freeze_panes = "A2"
        for row in ws.iter_rows(min_row=start + 1):
            st = row[0].value
            if st in STATUS_COLOURS:
                row[0].fill = PatternFill("solid", fgColor=STATUS_COLOURS[st])
            for c in row:
                if isinstance(c.value, float):
                    c.number_format = "#,##0.00"
    ws = wb["Summary"]
    ws["A1"].font = Font(bold=True, size=14)
    ws["A5"].font = Font(bold=True, color="C00000")
    ws["A6"].font = Font(bold=True, color="1F4E78")
    fw = wb["Vendor Follow-up"]
    fw.column_dimensions["F"].width = 90
    for row in fw.iter_rows(min_row=2):
        row[5].alignment = Alignment(wrap_text=True, vertical="top")
    wb.save(path)
    return at_risk, unclaimed


# ---------------------------------------------------------------- main
def main():
    ap = argparse.ArgumentParser(description="AI-powered GST ITC reconciliation (Books vs GSTR-2B)")
    ap.add_argument("--books", required=True, help="Purchase register (CSV/XLSX)")
    ap.add_argument("--gstr2b", required=True, help="GSTR-2B B2B data (CSV/XLSX)")
    ap.add_argument("--out", default="ITC_Reconciliation_Report.xlsx")
    ap.add_argument("--emails", default="Vendor_Followup_Emails.txt")
    ap.add_argument("--period", default="the current return period")
    ap.add_argument("--client", default="Client")
    a = ap.parse_args()

    print("Loading files...")
    books, b2b = load(a.books), load(a.gstr2b)
    print(f"  Books: {len(books)} invoices | GSTR-2B: {len(b2b)} invoices")
    recon = reconcile(books, b2b)
    print("Drafting vendor follow-up emails...")
    emails = draft_emails(recon, a.period, a.client)
    at_risk, unclaimed = write_report(recon, emails, a.out, a.period, a.client)
    with open(a.emails, "w", encoding="utf-8") as f:
        for _, e in emails.iterrows():
            f.write(f"===== {e['Vendor']} ({e['GSTIN']}) - drafted by {e['Drafted_By']} =====\n{e['Email_Draft']}\n\n")

    print("\nRESULT")
    for st, n in recon["Status"].value_counts().reindex(list(STATUS_COLOURS)).fillna(0).astype(int).items():
        print(f"  {st:<18} {n}")
    print(f"  ITC at risk:            Rs {at_risk:,.2f}")
    print(f"  Possible unclaimed ITC: Rs {unclaimed:,.2f}")
    print(f"\nReport: {a.out}\nEmails: {a.emails}")


if __name__ == "__main__":
    main()
