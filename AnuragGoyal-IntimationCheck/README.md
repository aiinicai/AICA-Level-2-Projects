# IntimationCheck: Income Tax Refund and Demand Tracker

**AICA Level 2 Capstone Project** · Author: **CA Anurag Goyal** · Batch: AICA_L2_B82

**Video demo:** [https://youtu.be/F9B-V3gTtRw](https://youtu.be/F9B-V3gTtRw) (YouTube, unlisted, about 4 minutes: presenter on camera with the app screens)

IntimationCheck compares a client's income-tax return **as filed** with the **intimation under section 143(1)** issued after processing. It flags every difference above ₹10, gives a likely reason and a suggested next step for each one, drafts a rectification note, and tracks each refund until it reaches the bank. All clients appear on one dashboard by status, so no intimation waits unnoticed.

**Upload instead of typing:** upload the ITR JSON (or ITR-V PDF) and the section 143(1) intimation PDF downloaded from the e-filing portal. The app opens the password-protected PDFs with the client's PAN and date of birth (taken straight from the ITR JSON, so nothing needs typing when the JSON is uploaded), reads both columns of the intimation, and fills in all the figures for the CA to check. The PAN and date of birth are used in memory only and never saved; the case is stored under a masked PAN (for example AAXXXXXX9Z). Figures can still be typed in or loaded from a CSV.

**Portal helper:** one click opens the e-filing portal in a new tab of the CA's normal browser and starts watching the Downloads folder. The CA logs in as usual (PAN, password, OTP: the app never sees them) and downloads the ITR JSON / ITR-V and the intimation; each new file is picked up and read automatically.

## The problem

Every filed return gets an intimation. CAs check each one by hand against the filed figures: was a deduction cut, was TDS credit short, was interest added, was the refund set off against an old demand, and did the full refund actually reach the bank? During the season this is hundreds of PDFs, and a missed adjustment means a lost refund or an unanswered demand.

## What it does

| Screen | What it does |
|---|---|
| Dashboard | Count of cases by status, list of cases needing action with the next step, refund and demand totals |
| Upload documents | Upload the ITR JSON / ITR-V PDF and the intimation PDF (or let the portal helper pick them up from Downloads); the PDFs are opened with the PAN + date of birth from the JSON (or typed); figures are read and shown for checking before saving |
| Client list | One row per case: client reference (no PAN), AY, ITR form, date filed, status, number of flags |
| Entry | Two columns side by side: figures as filed and as processed, for 18 heads |
| Comparison & action note | Difference for each head, adverse / favourable flag, likely reason, suggested action, source to check, and an editable draft rectification request under section 154 |
| Refund tracker | Expected refund, refund per intimation, amount credited, credit date, interest received, short credit |
| Export | Excel working paper (summary + one sheet per case + rule table), CSV, client note, action note |
| Rules | The rule table behind every suggestion |

### Status rules

| Status | Rule |
|---|---|
| Matched | Every difference is within ₹10 (rounding under sections 288A/288B) |
| Adjusted, action needed | At least one head differs by more than ₹10 |
| Refund pending | Refund in the intimation, nothing credited yet |
| Refund received | Amount credited equals the intimation refund within ₹10 |
| Short credit | Amount credited is less than the intimation refund by more than ₹10 |
| Closed | The CA marks the case done, with a note |

Precedence: Closed > Adjusted > Short credit > Refund pending > Refund received > Matched.

## Folder structure

```
AnuragGoyal-IntimationCheck/
├── README.md                  ← this file
├── 01_Prompt/                 ← prompts used to design and build the project with AI
├── 02_Source_Code/            ← the app (Python + Streamlit)
│   ├── app.py                 ← Streamlit user interface
│   ├── intimationcheck/       ← core logic, PDF/JSON readers, storage/export, sample cases
│   ├── tests/                 ← 25 unit tests (pytest)
│   ├── sample_data/           ← 7 fictional cases as CSV, plus a fictional ITR JSON, ITR-V and
│   │                            intimation PDF (password aaapz9999z01011980) to try the upload
│   ├── requirements.txt
│   └── run_app.bat            ← one-click start on Windows
├── 03_User_Guide/             ← step-by-step guide for a CA
├── 04_Project_Report/         ← project report
├── 05_Test_Evidence/          ← test log, screenshots, sample Excel working paper and notes
├── 06_Presentation/           ← slide deck for the video
└── 07_Video/                  ← link to the capstone video
```

## How to run

Requires Python 3.10 or later.

```bash
cd 02_Source_Code
pip install -r requirements.txt
streamlit run app.py
```

On Windows you can double-click `02_Source_Code/run_app.bat`. The app opens at http://localhost:8501. Click **Load 7 fictional sample cases** in the sidebar to try it.

Run the tests:

```bash
cd 02_Source_Code
python -m pytest -v tests
```

## Test cases (all fictional)

| Case | What it tests | Expected status | Result |
|---|---|---|---|
| A (CL-A01) | Filed and processed figures identical | Matched | ✅ |
| B (CL-B02) | Chapter VI-A deduction cut from ₹1,50,000 to ₹1,00,000 | Adjusted, action needed | ✅ |
| C (CL-C03) | TDS credit ₹70,000 against ₹80,000 claimed | Adjusted, action needed | ✅ |
| D (CL-D04) | Refund reduced by ₹18,000 set off against an old demand | Adjusted, action needed | ✅ |
| E (CL-E05) | ₹9,200 credited against ₹11,200 intimation refund | Short credit | ✅ |
| F (CL-F06) | Refund in intimation, nothing credited | Refund pending | ✅ |
| G (CL-G07) | ₹11,955 credited against ₹11,960 (within tolerance) | Refund received | ✅ |

## Technology

Python 3 · Streamlit · pandas · openpyxl · pypdf · pdfplumber · pytest. Data is kept in a local JSON file (`02_Source_Code/data/cases.json`) on the CA's own computer. This file is created when the app runs and is not part of the submission.

## Limitations and disclaimer

- The suggested actions are rules of the author's own design. Review them against the current Act and e-filing portal instructions before relying on them.
- Section numbers refer to the **Income-tax Act, 1961**, which governs returns for AY 2026-27 and earlier. The **Income-tax Act, 2025** renumbers sections for later tax years; check the corresponding provisions.
- The portal helper does not log in or click anything in the portal: the CA logs in and downloads the files in their own browser. The portal refuses automated browsers and has no public download API for taxpayers or CAs (its APIs are only for registered e-Return Intermediaries), so the downloads themselves are clicked by the CA.
- The PDF reader was built and tested on fictional PDFs laid out like the portal's documents. If a real intimation uses different wording, some heads may not be read; the app shows what was found and every figure can be corrected before saving.
- All sample data is fictional.

## Future extensions

- Draft the rectification text with AI, after previewing the anonymised figures and taking the user's consent.
- Reminders for response due dates copied from each intimation.
- Bulk upload of a whole season's JSON and intimation files.
- Reading the section 245 set-off notice.
- Official download through the e-Return Intermediary API, if the firm registers as an ERI.
