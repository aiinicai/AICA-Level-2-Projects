# ROC Form Pre-filing Checker

**AICA Level 2 Certificate Course – Capstone Project (Individual)**
**Submitted by:** CA Sanjan De, M.No. 312796

An application that checks Ministry of Corporate Affairs (MCA) e-forms against their supporting
documents **before filing**, lists every mismatch with its legal reference, estimates the filing fee
for delays, and produces a review report — using artificial intelligence only where language must be
understood, and only on **pseudonymised** text, so client confidentiality is preserved.

Forms covered: **CHG-1, CHG-4, PAS-6, MSME Form I, DPT-3**.

---

## Declaration

I, the undersigned participant of the AICA Level 2 Certificate Course, hereby declare that this project
is my original work. I acknowledge and agree that upon submission the project shall become the property
of The Institute of Chartered Accountants of India (ICAI), and I grant full consent to ICAI and AI in ICAI
to publish the project, in whole or in part, on its website or any other platform for knowledge sharing,
reference or any other use deemed appropriate by ICAI.

All companies, banks, people, CINs, PANs and amounts in the demo cases are **fictional**. No client
document or client data is included in this repository.

---

## 1. Problem statement

Every ROC form is a summary of other documents. A CHG-1 restates a deed and a sanction letter; a CHG-4
restates the bank's no-objection letter; a PAS-6 restates the RTA's reconciliation; an MSME Form I
restates the vendor ledger; a DPT-3 restates the borrowings schedule. The professional who certifies
the form is, in substance, certifying that this summary is faithful to its sources.

In practice the source documents arrive as scanned deeds, photocopied bank letters and spreadsheets in
the client's own layout, usually a few days before the due date. Checking them against the form means
reading them line by line, re-adding tables and working out due dates and additional fees from the
instruction kits. Under deadline pressure this review is the step most often shortened, and the errors
that slip through are predictable:

| Form | Typical defects that reach the Registrar |
|---|---|
| CHG-1 | Amount secured or rate of interest not matching the sanction letter; property type in item 7(a) inconsistent with the deed (a mortgage filed as hypothecation of movables); delay beyond 30 days not noticed until the fee is computed on the portal |
| CHG-4 | The NOC's letter date entered instead of the date of full repayment, which changes the delay and the fee; charge amount not matching the original registration |
| PAS-6 | NSDL, CDSL and physical holdings not adding up to the issued capital, or not matching the RTA certificate |
| MSME Form I | An MSE supplier with dues beyond 45 days left out; an amount typed into the "No. of transactions" column; reasons for delay missing |
| DPT-3 | Item 15 rows that do not balance; closing balances that do not agree with the audited borrowings note |

The consequences are real: resubmission and additional fees, observations from the Registrar or the
bank, and avoidable exposure for the certifying professional. Yet most of this work is mechanical
comparison, exactly the kind of work software should do.

Two obstacles have kept it manual. First, rule-based software alone cannot read a deed or a bank's
letter: these are scanned and written in free language, and every bank words them differently. Second,
general-purpose AI tools can read such documents but require uploading the client's deeds and letters
to an external service, which sits uneasily with a Chartered Accountant's duty of confidentiality under
the Code of Ethics. The profession needs a tool that combines exact, explainable checks with AI
reading, without exposing client identity.

## 2. Objectives

1. Read MCA V3 form PDFs exactly — including ticked checkboxes and radio buttons, which are drawn as
   shapes rather than stored as text — and older V2 e-forms whose data sits in form fields.
2. Read supporting documents of any kind — digital PDFs, **scanned** PDFs and images (local OCR), Excel /
   CSV schedules — entirely on the user's computer.
3. Run deterministic, explainable **rule-based checks** (arithmetic, dates, names, amounts, legal time
   limits) that work with **no AI and no internet**.
4. Use AI only for tasks that need **language understanding** (type of charge in a deed, closure date in a
   bank's NOC, classification of a borrowings schedule), and only on **pseudonymised** text, with consent.
5. Keep the professional in control: every finding shows its source and reference, can be accepted or
   overridden with a note, and is exported as a review report.
6. Be easy to extend to further forms without changing the core.

## 3. Solution overview

The ROC Form Pre-filing Checker is a desktop web application that a professional runs on their own
computer. The user selects the form, uploads the form PDF downloaded from the MCA portal together with
its supporting documents, and within a minute receives a review sheet listing every point that needs
attention, each with the evidence and the legal reference behind it.

**How a check runs**

1. **Read the form exactly.** The app reconstructs every field of the MCA V3 PDF, including ticked
   checkboxes and selected radio buttons (which are drawn shapes, not text), table rows, and the
   filing date and SRN. Older V2 e-forms are read from their embedded form fields.
2. **Read the evidence locally.** Digital PDFs are read from their text layer, scanned deeds and letters
   by an OCR engine on the same computer, and Excel workbooks sheet by sheet. Pages that cannot be read
   with confidence are flagged rather than guessed.
3. **Apply the rules.** Deterministic checks re-add every table, compare names, amounts, dates, rates
   and tenors with the documents, confirm the answers to Yes / No questions against the facts, and
   compute the due date and the estimated MCA fee from the instruction kit. These checks need neither
   AI nor internet.
4. **Read the language, privately (optional).** Where meaning has to be understood (the type of charge
   and ranking in a deed, the repayment date in a bank's NOC, the nature of each line in a borrowings
   schedule), the text is first pseudonymised and screened, and only then sent to an AI model, which
   returns facts that Python checks against the form.
5. **Review and report.** The professional accepts or overrides each finding with a note and exports
   the review as a PDF, Word, Excel or JSON report for the file.

**What is checked in each form**

| Form | Rule-based checks | AI-assisted checks (on masked text) |
|---|---|---|
| **CHG-1** Creation / modification of charge | CIN; amount in figures vs words; filing within 30 days (Sec 77) and fee band; creation / modification particulars; 'Others' and consortium details; company, charge holder, amount, date, rate and tenor vs deed and sanction letter | Type of instrument; assets charged vs item 7(a); first / second / pari passu ranking; borrower vs company; total of facilities |
| **CHG-4** Satisfaction of charge | Delay vs the item 4(a) answers and reason; charge ID, creation date and amount vs the original charge; names and date vs the NOC | Date of full repayment (not the letter date); confirmation of full repayment; conditions still pending |
| **PAS-6** Share capital reconciliation | CDSL + NSDL + physical = issued shares; percentages; opening + changes = closing; promoter / director / KMP holdings; physical shares in a private company (Rule 9B); period and 60-day due date; figures vs RTA certificate and previous PAS-6 | Not needed: fully arithmetic |
| **MSME Form I** | Column totals; supplier PANs; amounts in the "No." column; reasons for delay; half-year and due date; invoice-level ageing of the MSE vendor ledger under Sec 15 of the MSMED Act, supplier by supplier; suppliers missing from the form; Udyam numbers | Not needed: fully arithmetic |
| **DPT-3** Return of deposits | Every row of item 15 (flow and ageing); item 18 total; public / private vs CIN; 30 June due date; director loans, customer advances beyond 365 days, share application money; closing balances vs borrowings schedule or trial balance | Classification of each schedule line into the Rule 2(1)(c) categories and reconciliation of category totals with item 15 |

**What sets it apart**

- **Accuracy where it matters.** Arithmetic, dates and amounts are always computed by code on the real
  figures; AI is never asked to calculate or to decide.
- **Confidentiality by design.** Client names, identifiers and amounts never leave the computer; AI is
  optional, consented, screened by a leak guard, and fully visible in a transparency view.
- **Works with real-world documents.** Scanned letters, older e-forms, multi-sheet workings, names
  written without spaces, amounts in lakhs or in words.
- **Explainable findings.** Every point shows what the form says, what the document or rule says, the
  method used and the form field or section concerned, graded as Error, Warning, Info, Pass or Not
  checked.
- **The professional stays in control.** Reviewer decisions and notes are recorded and exported, giving
  a documented trail of the pre-filing review.
- **Practical extras.** Estimated due date and fee (normal, additional and ad valorem, from the
  instruction kits, editable in `rules/fees.yaml`), an "other documents" slot for MRLs and working
  papers, a demo case for every form, and a modular design in which a new form is one self-contained
  folder.

## 4. Responsible use of AI – how client data is protected

```mermaid
flowchart TD
    A[Form PDF + supporting documents] --> B[Read locally on the user's computer:<br/>text layer, form fields,<br/>local OCR for scans, Excel]
    B --> C[Rule-based checks on real values<br/>ALWAYS run - no AI, no internet]
    B --> D{AI switched on<br/>and consent given?}
    D -- No --> N[No AI used - nothing leaves the computer.<br/>AI-assisted checks are shown as 'Not checked']
    D -- Yes --> E[Pseudonymise:<br/>COMPANY_1, LENDER_1, PERSON_1,<br/>ORG_1, AMT_1, PAN_1 ...]
    E --> F{Leak guard:<br/>any PAN, CIN, GSTIN, e-mail,<br/>phone, account no. or<br/>client name left?}
    F -- Yes --> X[Request blocked - nothing sent.<br/>User told what was caught]
    F -- No --> G[AI reads the masked text<br/>and returns facts only, as JSON]
    G --> H[Python compares the facts with the form<br/>on real values, locally]
    C --> R[Review report]
    N --> R
    X --> R
    H --> R
    R --> S[Rule-based findings always included;<br/>AI-assisted findings added only when AI was used.<br/>Reviewer notes, then export to PDF / Word / Excel / JSON]
```

*With AI off, the report is generated entirely by the rule-based checks. With AI on, it contains the
same rule-based findings plus the AI-assisted findings (marked "AI (masked)").*

- **Everything is read on the user's computer.** Scanned pages are read by a local OCR engine (Tesseract
  or RapidOCR); images never leave the machine.
- **AI is optional and off by default.** All rule-based checks run without it. PAS-6 and MSME Form I need
  no AI at all.
- **Pseudonymisation** replaces the company, charge holder, addresses, people (including directors who
  share the company's family name), other companies, CIN / PAN / GSTIN / DIN / IFSC / Udyam numbers,
  e-mails, phone and account numbers, PIN codes and every amount (also amounts in words) with tokens.
  The same entity gets the same token across all documents, so the AI can still compare them. The token
  map stays on the computer and is never exported.
- **Leak guard**: before any request, the outgoing text is scanned again; if anything identifying is found
  the request is blocked and the user is told what was caught.
- **The AI never decides.** It returns facts as JSON; Python makes every pass / fail decision on the real
  figures. Amount comparisons are always done locally.
- **Transparency**: the "AI transparency" tab shows exactly what was sent and what came back; the report
  records which model was used.
- **Consent**: a confirmation is required before text is sent to the Gemini API. A fully offline option
  (Ollama, local model) is also available.

## 5. Technology

| Area | Tools |
|---|---|
| Language / UI | Python 3.10+ (tested on 3.14), Streamlit |
| PDF reading | pdfplumber (text, layout, drawn shapes), pypdf (V2 e-form fields) |
| OCR (local) | Tesseract via pytesseract, or RapidOCR (ONNX); OpenCV clean-up for poor scans |
| Matching | RapidFuzz (fuzzy names), custom Indian amount / date / amount-in-words parsers |
| AI | Google Gemini API (user's own key; newest available Flash model chosen automatically, with retry and fallback) or Ollama (local) |
| Rules | YAML (`rules/fees.yaml`) – editable without code |
| Reports | ReportLab (PDF), python-docx (Word), openpyxl (Excel), JSON |

## 6. Methodology

1. **Form reading.** MCA V3 PDFs are rebuilt into *value boxes* (each typed value with its position),
   *labels* and *marks*. Ticked checkboxes and selected radio buttons are recognised from the geometry of
   the drawn shapes (tick ≈ 5.5 pt, radio dot ≈ 3.6 pt) and linked to the label printed beside them. Each
   form's parser asks for "the box next to *Maximum amount secured by the charge*", "the ticks between item
   7(a) and 7(b)", or "the cells of table row *(ii) Rights*". Older V2 e-forms are read from their form
   fields.
2. **Document reading.** Each page uses its text layer; pages without one are rendered at 300 dpi and read
   by local OCR, with a clean-up pass for poor scans and a confidence score — pages below 70 % are flagged
   for manual review. Excel workbooks are read sheet by sheet.
3. **Normalisation.** Indian amounts ("Rs. 1,30,00,000/-", "12.00 Cr", "Rupees Five Crore Fifty Lakh only"),
   dates in any common format, and company names ("M/s", "Pvt Ltd" / "Private Limited", "&" / "and",
   missing spaces) are normalised before comparison.
4. **Rule-based checks** per form (Section 3), each tied to a form field, section or rule.
5. **Fee engine.** Due dates and fees follow Part IV of each instruction kit (e.g. CHG-1: 30 days; up to
   30 days' delay 3× / 6× normal fee; 31–90 days' delay plus ad valorem fee; not allowed beyond 120 days).
6. **AI step** (optional) as described in Section 4.
7. **Review and report.** The professional records a decision and note against each finding and exports
   the report.

**Validation.** The parsers and checks were developed and tested on real filed forms (CHG-1, CHG-4, PAS-6,
MSME Form I and DPT-3 of several companies, used only on the developer's computer and not included here).
On these real filings the tool surfaced genuine points for review — for example a rate of interest in a
filed CHG-1 that differed from the sanction letter, an amount entered in the "No." column of an MSME
Form I, and a PAS-6 whose changes table did not agree with the issued capital. `tests/run_tests.py`
re-runs all demo cases and the masking checks automatically.

## 7. How to run

### Windows (simplest)
1. Install **Python 3.10 or later** from python.org (tick "Add to PATH").
2. *(Recommended, for scanned documents)* install **Tesseract OCR** – Windows installer from
   <https://github.com/UB-Mannheim/tesseract/wiki> (default path). On Python 3.12 or earlier the
   built-in RapidOCR engine is installed automatically instead.
3. Double-click **`run.bat`**. The first run creates a private Python environment (in
   `%LOCALAPPDATA%\roc-prefiling-checker`, outside the project folder) and installs the requirements; the
   app then opens in the browser at <http://localhost:8501>.

### Other systems
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
pip install -r requirements-ocr.txt      # optional
streamlit run app.py
```

### Try it in two minutes
Choose a form in the sidebar → **Demo** → **Run checks**. Each demo case describes its planted problems.
To see the AI step in the demo without a key, choose **Gemini** in the sidebar and leave the key blank —
a saved response for the fictional case is used.

### Using AI on your own documents
- **Gemini:** get an API key at <https://aistudio.google.com/apikey> and paste it in the sidebar (used for
  the session only, never saved), or copy `.env.example` to `.env` and put the key there (`.env` is excluded
  from Git). Leave the model on **auto** to use the newest available Flash model. A paid-tier key is
  recommended for client work (higher priority, and paid-tier data is not used to improve Google's
  products).
- **Ollama (fully offline):** install from <https://ollama.com>, run `ollama pull qwen2.5:3b`, choose
  Ollama in the sidebar.

### Self-test
```bash
python tests/run_tests.py
```

## 8. Project structure

```
app.py                     Streamlit user interface
core/
  formdoc.py               MCA form reader: value boxes, ticked checkboxes / radio buttons, table rows
  ocr.py                   Text layer, V2 form fields, local OCR with confidence
  tabular.py               Excel / CSV reader (all sheets, compact text)
  normalise.py             Indian amounts, amounts in words, dates, company names
  crosscheck.py            Name / amount / date / rate / tenor search in documents; CIN decoder
  pseudonymise.py          Token vault: entities, identifiers, amounts; unmasking
  leak_guard.py            Final screen before any AI request
  ai_client.py             Off / Gemini / Ollama / saved demo responses; retry and model fallback
  fees.py                  Due dates and fees from rules/fees.yaml
  findings.py              Finding / result model
  report.py                PDF, Word, Excel, JSON export
forms/
  registry.py              Active forms and the Upcoming-forms roadmap
  chg1/ chg4/ pas6/ msme1/ dpt3/
      spec.yaml            Documents (mandatory / optional) and settings for the form
      parser.py            Field extraction
      checks.py            Rule-based checks
      ai_checks.py         Language checks on masked text (CHG-1, CHG-4, DPT-3)
rules/fees.yaml            Fee and due-date rules from the instruction kits
demo/                      Fictional demo cases, their generator and saved AI responses
assets/help/               Short "How this check works" clip per form (recorded from the demo cases)
tests/run_tests.py         Automated self-test
```

Adding a form means adding one folder under `forms/` with these files; the core, the user interface and
the reports need no change.

## 9. Expected outcomes and benefits

- **Fewer defective filings**: mismatches are caught before the form is signed, not after the Registrar or
  the bank points them out.
- **Time saved**: re-adding tables, ageing vendor ledgers, reading scanned deeds and computing fees take
  seconds instead of an hour per form.
- **Better audit trail**: every check, its source and the reviewer's decision are documented in an exported
  report.
- **Confidentiality by design**: AI assistance without exposing client identity, with the AI step optional,
  consented, screened and fully visible.
- **A reusable engine** for other compliance forms (see the roadmap).

## 10. Limitations

- Rates and time limits follow the current instruction kits; the MCA portal computes the final fee, so the
  fee shown is an estimate.
- OCR quality depends on the scan; low-confidence pages are flagged rather than guessed.
- Masking is rule-based. It covers the entities named in the form, common identifiers, amounts, people
  listed under role headings or honorifics and organisations with a legal suffix; any other name can be
  added in "Other names to mask". The leak guard blocks requests that still contain the client's name.
- PAS-6 checks the first class of shares in detail when several classes are reported.
- AI responses depend on the model's availability (free-tier Gemini keys may be rate-limited at busy
  times); rule-based checks are unaffected.

## 11. Roadmap

CHG-9 (debentures), DIR-12, MGT-14, PAS-3, AOC-4, MGT-7 / 7A, ADT-1, INC-22 / INC-20A and LLP Forms 8 / 11;
batch checking of a folder of forms with one combined observation report; direct import of company master
data and index of charges; and extending the engine to GST and income-tax return pre-checks.

---

*This tool is an aid to professional review and does not replace professional judgement.*
