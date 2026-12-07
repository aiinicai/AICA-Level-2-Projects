# Suggested Capstone Presentation Video Script (approximately 7–9 minutes)

## Before recording
- Record in a quiet office with camera on and face visible.
- Use the same screen for the live application demonstration.
- Keep the hypothetical sample case ready.
- Do not show client names, PAN, addresses, bank account numbers or confidential records.
- Speak naturally; the script is a guide, not something that must be read word for word.

## 0:00–0:45 | Introduction
"Good morning. I am CA Anurag Nema. I am presenting my AICA Level 2 individual capstone project titled AI TaxLit – Intelligent Income Tax Litigation Research Assistant. The objective is to demonstrate how AI-enabled document workflows can support Chartered Accountants in income-tax litigation while preserving professional judgement."

## 0:45–1:45 | Problem and objective
"Litigation work involves reviewing notices, assessment orders, submissions, evidence and judicial precedents. Identifying the material facts, statutory issues and relevant authorities can require considerable time. AI TaxLit is designed to organise these activities into a structured workflow: document intake, issue spotting, evidence mapping, precedent management and drafting assistance."

## 1:45–2:30 | Architecture
"The application is built in Python using Streamlit. It extracts text from text-based PDF, DOCX and TXT documents. A preliminary rule-based layer identifies possible statutory issue signals and monetary references. The system then provides a structured checklist and drafting workspace. A precedent register is included, but authorities are treated as verified only after independent checking."

## 2:30–5:45 | Live demonstration
"Here I am using a hypothetical Section 69A cash-deposit matter. The sample concerns deposits aggregating to Rs. 8,40,000 during the demonetisation period. It is synthetic and does not relate to a real taxpayer."

1. Upload `data/sample_case.txt` in Document analysis.
2. Show extracted text and amount detection.
3. Open Issue & strategy and show the Section 69A and demonetisation signals.
4. Explain why cash book, sales register, stock records, bank statements and earlier-year records need reconciliation.
5. Open Precedent register. Explain that no unverified case citation has been inserted and that the user must validate court, citation, ratio and subsequent history.
6. Open Drafting workspace. Enter confirmed facts and issues and generate a case brief / written submission outline.

## 5:45–6:45 | Responsible AI and limitations
"This is a working prototype and not an autonomous legal decision-maker. Keyword matches are only indicators. The current version does not claim live legal database access, automatic citation verification or OCR of scanned PDFs. Confidential client information must not be uploaded. All facts, statutory provisions and judicial authorities must be verified by the responsible professional."

## 6:45–7:30 | Benefits and future scope
"The proposed benefits are better organisation, repeatable checklists, quicker first-draft preparation and a traceable precedent register. Future enhancements may include secure RAG over a curated judgment corpus, OCR, source-linked citations, controlled exports and access controls."

## 7:30–8:00 | Closing
"AI TaxLit demonstrates the role of AI as a professional assistant. It can support efficiency and consistency, but the final legal analysis, strategy and filing remain the responsibility of the Chartered Accountant. Thank you."

## Recording and submission
ICAI's AICA Level 2 instructions require the video to include both the participant's face and technical content. Upload the recording to YouTube in Unlisted mode or Google Drive with access enabled for anyone with the link, and submit that link through the prescribed Google Form.
