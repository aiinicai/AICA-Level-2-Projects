# Notice Reply Assistant
### AI-assisted first drafts of replies to GST and Income-tax notices

**AICA Level 2 Capstone Project**
**Participant:** CA Prakash Agarwal, Siliguri | **Batch:** 82 | **ICAI Membership No.:** 064255 | **Date of submission:** 20.12.2026

---

## The problem

Notices are now a weekly routine in practice: ASMT-10 scrutiny letters, DRC-01C and DRC-01B system intimations, 143(1)(a) proposed adjustments, REG-17 cancellation notices and more. Each one means:

- reading the notice carefully to find the form, the provision, the period and the DIN,
- working out the reply deadline (7 days, 30 days, 7 working days, 3 months, or a date written in the notice),
- picking out each allegation and the amount involved,
- and then writing a structured, issue-wise reply from scratch.

Deadlines get missed when a short-fuse intimation such as DRC-01C (7 days) is mixed in with routine work. Drafting time goes into the same opening paragraphs, reference lines and prayer clauses over and over.

## The solution (version 2)

The Notice Reply Assistant takes a notice (and any attachments) and works through five tabs:

| Tab | What happens |
|---|---|
| ① Notice & Masking | Upload one or more files. **Each file is masked and confirmed one by one.** Identifiers found automatically (GSTIN, PAN, Aadhaar, e-mail, mobile) can be **unmasked**; anything missed (names, addresses, bank accounts) can be **masked by hand**. A **preview** shows exactly what an AI engine will receive. The same item keeps the same token in every file. AI engines stay locked until every file is confirmed. |
| ② Snapshot & Issues | Law, form, legal basis, reply form, DIN, reference, period, sections and the **reply due date with urgency flag** (from code, never from AI); issues analysed offline or by any AI engine. |
| ③ Client's Stand | Dispute / Partly accept / Accept / Not decided for each issue, with explanation and documents. |
| ④ Drafts & Compare | Drafts from **Offline, Google Gemini, Anthropic Claude or any OpenAI-compatible AI** (OpenAI, Groq, OpenRouter, local Ollama), each optionally guided by a **Skill**, a practitioner playbook (house style, ASMT-10, DRC-01B/01C, 143(1)(a), or the CA's own uploaded .md). Every draft is kept as a **version**; versions can be read and edited, compared **side by side** or as **track changes**, and one is marked **final**. Cases can be saved on the computer and reopened. |
| ⑤ Annexures & Paper Book | The annexure list is read from the final reply; each annexure is uploaded (PDF/JPG/PNG); the **Paper Book** is generated as one PDF with **cover page, index with page numbers, reply and annexures**, each annexure behind its own divider page, and every page numbered. |

### Responsible AI built in

- **Masking you control**, file by file, with preview, unmask and manual mask; masking is applied before every AI call and reversed only on the CA's computer.
- **No invented law.** The AI is told never to cite a case law, circular or section that is not in the notice; skills cannot override this.
- **Facts from code, language from AI.** Dates, deadlines, amounts and identifiers never come from the AI.
- **Audit log** of every AI call (engine, model, characters sent, items masked; never the key).
- **Human in the loop.** Review checklist, placeholders in red, explicit "mark as final" before a Paper Book is built.
- **Works offline** with no key or internet.

## Folder map

| Folder | Contents |
|---|---|
| `01_Prompt` | The prompts the app sends to the AI, with the reasoning behind each rule, and the prompts used to build the tool |
| `02_Source_Code` | The Streamlit app, the `notice_assistant` package, the notice-type knowledge base (`data/notice_rules.json`), the `skills` library, dummy sample notices and automated tests |
| `03_User_Guide` | Step-by-step user guide with screenshots (Word and PDF) |
| `04_Project_Report` | Project report (Word and PDF) |
| `05_Test_Evidence` | 24 automated test cases with results, 16 screenshots of a full run, a sample Paper Book, and the mock AI server used to test the AI path |
| `06_Presentation` | Presentation deck, 13 slides with speaker notes (PDF and PowerPoint) |

## Quick start

```bash
cd 02_Source_Code
pip install -r requirements.txt
streamlit run app.py
```

On Windows, double-click `run_app.bat`. The app opens in the browser at `http://localhost:8501`.

To use AI, copy `.env.example` to `.env` and add a Google Gemini key (free tier available at aistudio.google.com), an Anthropic Claude key, or any OpenAI-compatible service, or paste keys into **AI connections** in the sidebar. Without a key, the Offline engine is always available.

## Technology

Python 3.10+, Streamlit (interface), pypdf (PDF reading and Paper Book assembly), reportlab (Paper Book pages), python-docx (Word in and out), requests (AI APIs over REST, no vendor SDK), pytest (tests). AI engines: Google Gemini, Anthropic Claude, or any OpenAI-compatible service.

## Limitations

- Scanned (image-only) PDFs need OCR first; the app warns when little text is found.
- Annexures must be PDF, JPG or PNG; Word annexures should be saved as PDF first.
- Saved cases are stored unmasked on the computer where the app runs (folder `saved_cases`, excluded from Git).
- The knowledge base maps Income-tax Act, 1961 provisions. Notices issued under the Income-tax Act, 2025 are flagged for manual verification of section references.
- "Working days" are counted excluding Sundays only, which gives the earlier, safer date. Holidays are not considered.
- The deadline is counted from the notice date. Where service was later, the user can override the due date.

## Future scope

OCR for scanned notices, Income-tax Act 2025 section mapping, a notice register with reminders across clients, a library of the firm's own past replies for the AI to follow, and a direct GST portal / e-filing upload format.

---
*All sample notices in this project are dummy documents. Names, GSTINs, PANs and DINs are fictitious.*
