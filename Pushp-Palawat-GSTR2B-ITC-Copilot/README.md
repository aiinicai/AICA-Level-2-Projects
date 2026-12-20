# GSTR-2B Reconciliation & ITC Eligibility Copilot

Reconciles a purchase register against GSTR-2B, screens line items for blocked credit under
Section 17(5) of the CGST Act, and drafts vendor follow-ups. Built with Python and Streamlit.

**Live app:** https://gstr2b-itc-copilot.streamlit.app

## Try it

Open the app, click **Load sample data**, then look through the five tabs. All sample parties,
GSTINs and amounts are dummy data.

## Features

- Excel or CSV upload, including a GSTR-2B workbook with `B2B` and `B2B-CDNR` sheets, with manual column mapping
- Four categories: Exact Match, Value / Tax Mismatch, Missing in GSTR-2B, Missing in Books
- Section 17(5) screen using Gemini, with keyword rules when no key is available
- Vendor email drafts (`.zip`) and audit notes
- Multi-tab Excel working paper

## How matching works

1. Documents pair on GSTIN, document type, invoice number and financial year. Invoice numbers
   ignore case, separators and leading zeros.
2. Leftovers with the same GSTIN, the same amounts (within tolerance) and dates up to 5 days apart
   are shown as *probable matches* for review.
3. A pair is exact only if the date is the same and taxable value and every tax head are within the
   tolerance (₹1 to ₹5).

Line items sharing an invoice number are added together. Identical repeated rows are flagged as duplicates.

## AI and privacy

Code calculates every figure. Gemini receives line descriptions (screening) and category totals
(audit memo). Email rewriting sends neither vendor identity nor amounts. Free-tier API inputs may be
used by Google to improve its products, so use dummy data only on a public deployment.

## Run locally

```powershell
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m streamlit run app.py
```

For Gemini, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and add your key.

Tests: `.venv\Scripts\python -m pytest`. Rebuild the samples: `.venv\Scripts\python scripts\make_sample_data.py`.

## Deploy on Streamlit Community Cloud

1. Sign in at share.streamlit.io with GitHub.
2. Create an app from this repository, branch `main`, file `app.py`.
3. In Advanced settings choose Python 3.12 and paste the contents of the secrets file.
4. Put the live link at the top of this README.

## Limitations

Not covered: IMS actions, many-to-one matching, Section 16(4) time limits, Rule 37 / 42 / 43
reversals, amendments, imports and ISD credit. The rules in `rules/blocked_credits.yaml` need review
by a tax professional. Output supports a review; it is not tax advice.
