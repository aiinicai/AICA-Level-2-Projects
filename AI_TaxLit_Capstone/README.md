# AI TaxLit – Intelligent Income Tax Litigation Research Assistant

**AICA Level 2 individual capstone project**

## Project purpose
AI TaxLit is a decision-support prototype for Chartered Accountants. It accepts anonymised or hypothetical tax documents, extracts text, flags possible statutory issue patterns, provides a structured litigation review checklist, maintains a verified-precedent register, and creates drafting outlines.

## Features in this prototype
- Optional LLM-assisted case review through the OpenAI API, activated only when the user explicitly confirms that the material is synthetic or anonymised and configures local API credentials.
- Upload PDF, DOCX or TXT files, or paste text.
- Extract text from text-based PDF and Word documents.
- Detect preliminary statutory / issue keywords (including Sections 69A, 68, 147/148, 143(3), 270A and 271AAC).
- Detect monetary references.
- Provide a structured evidence and litigation review checklist.
- Maintain a precedent register with an explicit verification status.
- Prepare structured outlines for case briefs, replies, appeal grounds, written submissions and hearing notes.
- Download the generated outline as a TXT file.

## Important scope limitation
This version is a **working prototype**, not a production legal research engine. It does not independently retrieve current judgments, authenticate citations, determine legal outcomes, or guarantee statutory interpretation. The precedent register is intentionally empty rather than populated with unverified or invented case citations. Only authorities independently checked against reliable source material should be marked VERIFIED.

Scanned PDFs require OCR before analysis. This prototype does not silently claim OCR capability. The issue detector is keyword-based and must be treated as an initial triage aid.

## Installation (Windows)
1. Install Python 3.10 or later.
2. Extract the project ZIP.
3. Open Command Prompt in the project folder.
4. Create and activate a virtual environment:

   `python -m venv .venv`

   `.venv\Scripts\activate`

5. Install dependencies:

   `pip install -r requirements.txt`

6. Start the application:

   `streamlit run app/main.py`

7. Open the local URL shown in the terminal (normally `http://localhost:8501`).

### Optional AI API configuration
Set `OPENAI_API_KEY` and `OPENAI_MODEL` as environment variables before starting the app. The model name is deliberately configurable. The AI review feature is optional; the local issue-spotting and drafting workflow works without it. Review the provider's data terms before enabling any external API call.

## Demonstration
Use the redacted tax litigation documents available in the data folder for demonstrating document analysis, statutory issue identification and litigation review. These documents are provided for educational and demonstration purposes, with confidential information appropriately anonymised.

## Suggested demonstration sequence
1. Open AI TaxLit.
2. Upload a redacted assessment order or demand notice from the data folder.
3. Show extracted text and detected monetary reference.
4. Open Issue & strategy and review the Section 69A / demonetisation indicators.
5. Explain the evidence checklist and the need to reconcile deposits source-wise.
6. Open Precedent register and explain why authorities must be verified before use.
7. Open Drafting workspace and generate a case brief or written submission outline.
8. Explain limitations, confidentiality and human review.

## Data protection
Do not upload confidential, personal, client-related or sensitive information to an AI platform. Use anonymised or synthetic material for the capstone. For any future deployment, obtain appropriate client consent, implement access controls, encryption, retention rules and an approved data-processing arrangement.

## Repository structure
- `app/main.py` – Streamlit application
- `data/ – redacted tax litigation documents, including assessment orders, demand notices, grounds of appeal, statements of facts and written submissions, provided for project  demonstration.
- `data/precedent_register.csv` – empty verified-authority register template
- `docs/` – project report, architecture, methodology and video script
- `tests/` – test plan and sample test results
- `presentation/` – project presentation

## Disclaimer
AI TaxLit is an educational capstone prototype. It is not affiliated with, endorsed by or an official product of ICAI or the Income Tax Department. Final legal research, statutory interpretation and filings must be reviewed and approved by the responsible professional.

Capstone Presentation

AI TaxLit – AICA Level 2 Capstone Project

YouTube Presentation Video:

https://youtu.be/l6_YIsCqW_4

The presentation demonstrates the application workflow, document analysis, tax litigation issue identification, precedent register, AI-assisted research and drafting capabilities, along with project limitations and confidentiality safeguards.

Project Author: CA Anurag Nema
