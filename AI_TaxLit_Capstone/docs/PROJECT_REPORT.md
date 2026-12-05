# AI TaxLit – Capstone Project Report

## 1. Executive summary
AI TaxLit is an AI-assisted workflow concept and working Streamlit prototype intended to improve the organisation of income-tax litigation work. It supports document intake, text extraction, preliminary issue spotting, evidence mapping, precedent management and structured drafting.

## 2. Problem statement
Tax litigation files commonly contain notices, assessment orders, submissions, annexures, bank records and judicial decisions. A professional must identify material facts, determine applicable statutory provisions, locate relevant authorities, assess favourable and adverse propositions and prepare a fact-specific response. These activities can be time-consuming and fragmented.

## 3. Objectives
- Reduce repetitive document-reading and case-file organisation effort.
- Identify preliminary statutory and factual issue signals.
- Encourage structured evidence reconciliation.
- Create a disciplined repository of verified judicial authorities.
- Assist preparation of consistent first-draft outlines.
- Preserve professional judgement and review as mandatory controls.

## 4. Scope
The prototype also includes an optional LLM-assisted review route through a configurable OpenAI API connection. It is disabled unless credentials and a model are configured and the user expressly confirms that the material is synthetic or anonymised. The core workflow remains usable without this API connection.

Included: PDF/DOCX/TXT intake, text extraction, keyword-based issue spotting, monetary reference detection, checklist, precedent register template and drafting outlines.

Excluded from this prototype: authenticated live legal database search, automatic legal conclusions, automatic filing, OCR for scanned documents, client data hosting, and guaranteed citation validation.

## 5. Methodology
1. Document intake from user-selected anonymised or synthetic material.
2. Text extraction from supported formats.
3. Rule-based identification of possible statutory references and issue keywords.
4. Human confirmation of facts, assessment year and applicable statutory version.
5. Evidence checklist and research question formulation.
6. Manual entry of judicial authorities only after source verification.
7. Generation of a structured drafting outline from user-confirmed inputs.
8. Professional review before any external use.

## 6. Demonstration scenario
A hypothetical individual has bank cash deposits aggregating to Rs. 8,40,000 during the demonetisation period. The assessment order proposes an addition under Section 69A. The taxpayer's possible explanations include recorded cash sales, opening cash balance and redeposited withdrawals. The prototype identifies issue signals and prompts reconciliation with cash book, sales register, stock records, bank statements and earlier-year financial statements. No conclusion is made because source records are not provided.

## 7. Technology stack
- Python – application logic
- Streamlit – user interface
- pypdf – text extraction from text-based PDF
- python-docx – DOCX text extraction
- CSV – simple precedent register
- Optional OpenAI API – LLM-assisted preliminary case review
- Regular expressions – preliminary issue and amount detection

## 8. Responsible AI and professional safeguards
- Use synthetic or anonymised data.
- Do not upload client-confidential information.
- Mark legal authorities as verified only after checking the original/reliable judgment.
- Record court, citation, date, paragraph, ratio and subsequent history.
- Research both favourable and adverse authorities.
- Confirm the statutory version applicable to the assessment year.
- Treat generated text as a draft; professional approval is mandatory.
- Do not treat keyword matches as legal findings.

## 9. Limitations and future enhancements
Future phases may include OCR for scanned records, secure retrieval-augmented generation (RAG), embedding-based search over a curated judgment corpus, source-linked citations, user authentication, role-based access, audit logs, encrypted storage, Word/PDF export and controlled integration with trusted legal databases. Any LLM integration must include source-grounded answers and citation verification.

## 10. Conclusion
AI TaxLit demonstrates how AI and workflow automation can assist a Chartered Accountant in organising litigation material and preparing structured first drafts. Its central design principle is augmentation—not replacement—of professional judgement.
