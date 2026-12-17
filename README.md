# PeerReady – Peer Review Readiness Assessor

**ICAI AICA Level 2 – Individual Capstone Project**
Participant: CA Nikhil Sunil Bhate · Membership No. 141885 · Batch AICA-L2-B128 (Pune)

PeerReady helps a Chartered Accountant practice unit find and fix gaps **before** its ICAI peer review.
It reads the firm's Quality Control manual and engagement files with AI. It then tests the firm's registers against a
checklist built on the **Peer Review Guidelines, 2022 – Form 1 Part B (General Controls, based on SQC 1)**
and selects a reviewer-style sample of assurance engagements. It produces a readiness score, a gap register,
a remediation plan and a Word report.

Link for video is: https://drive.google.com/file/d/1FpI2SQrwUHRAEh2c4gRi0i9dZpVQmAQt/view?usp=sharing

|||
|-|-|
|AI|Offline keyword engine by default (no key, no credits); optional Google Gemini (AI Studio key) for QC-manual mapping, document classification and summary drafting; Claude Skill for drafting missing policies|
|Action pack|Every gap gets an owner and a target date; one click exports calendar reminders (.ics), draft e-mails to each partner (.eml) and a plan for the Tracker|
|PeerReady Tracker|Installable **offline PWA** for partners: import the plan, update status and comments, export progress – which PeerReady reads back into a completion dashboard|
|Controls|Human-in-the-loop review of every AI result; AI quotes checked against the source; all numbers rule-based; progress files validated|
|Stack|Python, Streamlit, pandas, python-docx, Plotly; PWA in HTML/CSS/JavaScript (manifest + service worker); config in YAML|
|Data|**Synthetic only** – fictional firm "Ledgerwise \& Co. (SAMPLE)" with seeded gaps and an answer key|
|Tests|26 automated tests; full scan finds all 22 seeded gaps with zero false positives; browser round-trip test app → Tracker → app|

## Run it (Windows)

1. Install Python 3.10+ (tick **Add to PATH**).
2. Open `02\\\\\\\\\\\\\\\_Source\\\\\\\\\\\\\\\_Code` and double-click **`start\\\\\\\\\\\\\\\_app.bat`**. The first run installs the packages.
3. The browser opens at `http://localhost:8501`. Choose **Sample firm (demo)**.
4. Optional: choose **Google Gemini** in the sidebar and paste an AI Studio key (the app works fully without it).
5. Tracker: double-click **`start\\\\\\\\\\\\\\\_tracker.bat`** (opens http://localhost:8600) – or deploy `pwa\\\\\\\\\\\\\\\_tracker` (see `DEPLOY\\\\\\\\\\\\\\\_PWA.md`).

Mac/Linux: `pip install -r requirements.txt \\\\\\\\\\\\\\\&\\\\\\\\\\\\\\\& streamlit run app.py`

## Folder map

|Folder|Contents|
|-|-|
|`01\\\\\\\\\\\\\\\_Prompt`|Prompts used to build the project|
|`02\\\\\\\\\\\\\\\_Source\\\\\\\\\\\\\\\_Code`|App (`app.py`), engine (incl. `actionpack.py`), config, sample data, tests, Claude Skill, `pwa\\\\\\\\\\\\\\\_tracker/` (offline PWA)|
|`03\\\\\\\\\\\\\\\_User\\\\\\\\\\\\\\\_Guide`|User guide (Word)|
|`04\\\\\\\\\\\\\\\_Project\\\\\\\\\\\\\\\_Report`|Project report (Word)|
|`05\\\\\\\\\\\\\\\_Test\\\\\\\\\\\\\\\_Evidence`|Test cases, pytest log, screenshots, sample outputs|
|`06\\\\\\\\\\\\\\\_Presentation`|Presentation deck and video script|

## Important

A self-assessment aid only. It is not a peer review and expresses no opinion. Parameters marked `verify` in
`02\\\\\\\\\\\\\\\_Source\\\\\\\\\\\\\\\_Code/config/rules.yaml` (CPE hours, audit ceilings, UDIN period, file-assembly period, sample size)
must be confirmed from current ICAI and statutory sources before use on a real practice unit.

*Declaration: this project is my original work prepared for the AICA Level 2 Certificate Course. I accept ICAI's terms on
ownership and publication of submitted projects.*

