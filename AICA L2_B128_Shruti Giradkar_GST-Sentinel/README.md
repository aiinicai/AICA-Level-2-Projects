https://gst-sentinel-demo-cashrutiag.streamlit.app/

# GST Sentinel — AI-Powered Preventive GST Intelligence Platform

> **Detect Early. Analyse Intelligently. Comply Confidently.**

GST Sentinel is a capstone prototype that analyses sales registers, purchase registers, and GST return extracts (GSTR-1, GSTR-2B, GSTR-3B) **before filing** to detect discrepancies, monitor **Rule 88D / FORM GST DRC-01C** excess ITC limits (> Rs. 25,00,000) with a ready invoice-level reconciliation pack, highlight anomalous monthly ITC movements, and provide evidence-grounded compliance explanations.

> **Disclaimer:** This is a capstone prototype built on synthetic data. It is **not** a statutory GST return filing tool. All findings and priority scores must be reviewed against source documents and applicable law by a qualified GST professional.

---

## Key Features
- **DRC-01C (Rule 88D) Monitor & Ready Reconciliation Pack:** Automatically flags any tax period where monthly ITC availed in GSTR-3B exceeds ITC reflected in GSTR-2B by more than **Rs. 25,00,000** (configurable), displays a red executive alert banner, decomposes the exact variance into invoice-level buckets (*Missing in GSTR-2B*, *Tax Mismatch*, *Duplicate Entries*, *Manual 3B Adjustment Variance*) with Part B reason hints, and exports a ready `.xlsx` reconciliation pack.
- **Deterministic GST Rule Engine:** Duplicate purchase detection, Books-vs-GSTR-2B missing ITC & tax mismatch, Sales-vs-GSTR-1 reconciliation, GSTR-1-vs-GSTR-3B monthly liability check, and GSTIN validation.
- **SQLite Audit Trail:** Persists findings, upload history, and reviewer status updates (`Pending`, `Under Review`, `Resolved`, `False Positive`).
- **ML Anomaly Detection:** Scikit-learn `IsolationForest` on monthly ITC trends + vendor exception concentration analytics.
- **Evidence-Grounded AI Assistant (RAG):** Local TF-IDF RAG over curated CGST Act/Rules references (including Rule 88D / DRC-01C), with optional live Gemini LLM synthesis via `GEMINI_API_KEY`.

---

## Quick Start
```bash
# 1. Create & activate virtual environment
python -m venv venv
venv\Scripts\activate        # Windows
# source venv/bin/activate   # macOS / Linux

# 2. Install dependencies
pip install -r requirements.txt

# 3. Launch Streamlit app
streamlit run app.py

# 4. Run automated verification tests
python -m unittest discover -s tests -v
```
