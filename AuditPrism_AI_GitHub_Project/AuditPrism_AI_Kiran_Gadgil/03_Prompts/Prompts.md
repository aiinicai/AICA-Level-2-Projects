# Prompt file – how AuditPrism AI was built with AI

AuditPrism AI was built by CA Kiran Gadgil in a step-by-step conversation with Claude (Anthropic). The prompts below are the key instructions, in sequence. Prompts from the later rounds are in the author's own words. Early-stage prompts are condensed: the full conversation ran over several days and hundreds of messages.

## Prompting approach (Modules 1 and 2: prompt engineering and agentic work with Claude)

| Technique | How it was used |
|---|---|
| Role and context | The AI was told who the user is (a Chartered Accountant and finance head) and what the tool is for (internal audit under the ICAI Standards on Internal Audit). |
| Hard constraints first | Offline, a single HTML file, no installation, data never leaves the computer, Python only for testing (Google Colab), internal audit only. |
| Plan before build | "Share the plan first; don't build until I say go ahead." Every stage began with a plan that the author approved or changed. |
| Stage-wise decomposition | Stages 0 to 8, each with its own deliverable and test. |
| Ground truth and validation | Synthetic data with planted anomalies and an answer key, so every test could be checked against a known result (SIA 240 para 4.2). |
| Feedback with screenshots | Bugs and wording issues were reported with screenshots and fixed one by one. |
| Grounding in source documents | The ICAI Compendium of SIAs (February 2026) and ICAI's Income-tax Act 2025 mapping were uploaded, and the claims were checked against them. |
| Independent review | A separate AI reviewer, which had not seen the build, checked every standards claim against the compendium text. |

## Stage 0 – Test data

> Create a realistic but fictitious data set for a mid-sized Indian manufacturing company for FY 2025-26: SAP-style GL, trial balance, financial statements, purchase and sales registers, vendor master, ledgers, bank statement, bank book, BRS, balance certificate, confirmations, stock ledger, physical verification, employee master and an MIS presentation. Use mixed formats as a client would send them (txt, xlsx, csv, pdf, pptx, a picture). Plant known anomalies and give me an answer key. Everything fictitious, with a "synthetic data" footer.

## Stage 1 – Files received

> Build the tool as one HTML file that works offline. I should be able to select the client folder; the tool lists every file, fingerprints it, recognises what each document is (GL, TB, purchase register…) and tells me what is missing against a document checklist. Nothing is uploaded anywhere.

## Stage 2 – Data preparation

> Read each format, find the header row, map the columns to standard fields, clean the numbers and dates (Indian number format, trailing minus, Dr/Cr), check control totals, and let me confirm each mapping. Where a table was converted from a picture outside the tool, record who converted it and how.

## Stages 3 to 5 – Reports A, B and C

> Report A: irregularities and fraud risk indicators (duplicates, split purchases, round sums, weekend postings, vendor and employee matches, related parties, round-tripping, missing GRNs, Benford's Law…). Word them as red flags, never as conclusions.
> Report B: reporting integrity: FS vs TB, MIS vs books, cut-off, petty cash, registers vs GL, suspense, stock, BRS, bank certificate, confirmations.
> Report C: analytics: stratification, Pareto, ageing, trends, slow-moving stock, physical verification, sampling.

## Stage 6 – Report D

> Combine all red flags into one risk register with an explainable score, link findings that point to the same party, rate each area, write an executive summary and decide who receives which finding. Restricted matters go only to the Audit Committee.

## Stage 7 – PDF reports and sign-off

> Generate the PDF reports with a DRAFT watermark until the review is complete. The reviewer must be different from the preparer; I should not be able to issue final reports while high-priority red flags are still open.

## Improvement rounds (author's own words, lightly edited for spelling)

> "I think let us limit this to internal audit only and let us not include Statutory Audit and Forensic Tool."

> "Can we make space for Scope of Work (audit engagement letter) from where the Scope of work period of assignment can be derived?"

> "Can it be clear upfront (on the face of the tool or web page) how many standards are covered in this tool?" (the ICAI SIA Compendium, February 2026 was uploaded)

> "Period date box accepts a six-digit year – also it need to be realistic, it cannot exceed beyond the immediate next 12-15 months."

> "We also need to ensure that we are not crossing limits and going to forensics while checking which IDEA tools can be installed."

> "Can we make this tool for multiple users? I mean one auditee, one manager but 5 articles or employees working on the same assignment."

> "Can we add relying on the work of an expert here… Can we take an example of Actuarial Valuation Report for Gratuity Provision?"

> "One more important thing… if we can show the progress based on milestones achieved."

> "I think you are quoting Sections from the old income tax act." (ICAI's Income-tax Act 2025 mapping was uploaded)

> "Are we covering all the Income Tax Act or other compliances? … can we put a disclaimer mentioning which acts are covered?"

> "Will you refer to [the standard on reporting] and ensure that the report is as per the standard."

> "Can you just go through this application again and check for bugs or loopholes."

> "I wanted to check whether I can run the PWA app on my computer itself."

> "Before generating the final report, a reminder for filling in milestone dates."

> "We are not auditing internal controls here… Am I right? … Then please ensure that we are not covering anything related to Internal Controls in the Auditing Standards."

> "Please ensure that the claims we make in the app are holding 100% true as this is going directly to ICAI… there can be some bug, but the app can't claim the standards that are not covered."

> "Previous 3 audit reports (where critical points are highlighted)... may we can add cost audit report or stat audit report or internal audit reports."

> "Register + Excel/PDF imports... reports can be of any type... machine needs to read, learn and incorporate the comments... repeat observations, if any, can be part of the comment too apart from increased score."

> "There needs to be some space for adding comments (there is a possibility that the team needs to add something which needs to be incorporated in the report)... a place for typing important observations."

> "Tool-use memo is really a great idea, but can we rename it?"

> "Please check and ensure that it's as per ICAI guidelines; and it seems online service and online AI can be combined."

## Validation prompt (Python, Google Colab)

> Write a Python validation that opens the built HTML file in a browser, loads the test data, runs all tests and compares the red flags with the answer key; and a Colab notebook that re-computes the isolation-forest anomaly scores with scikit-learn to confirm the JavaScript model.
