# Prompt log – how the app was built with Claude Code

The app was built in December 2026 by giving Claude Code one **master prompt** and then short follow-up
prompts, one phase at a time. Each phase started only after the previous one was tested and approved.
Prompts are reproduced in substance; client names, real data and passwords that came up during the work
are left out.

| File | What it is |
|---|---|
| `01_Master_Prompt_v3.md` | The master prompt: scope, architecture, standing rules (saved as `CLAUDE.md`), kickoff prompt (C2), phase prompts (C3) and the questions for the CA |
| `../CLAUDE.md` | Standing rules Claude Code reads before every task |
| `../docs/OPEN_QUESTIONS.md` | Questions raised by Claude Code and the answers given (end of file) |
| `../docs/PHASE*_REPORT.md` | What each phase delivered and how it was tested |

## Method

1. **Plan before code** – the kickoff prompt (C2) asked only for design documents (SRS, architecture, ERD,
   permissions, screens, security, pipeline, open questions) and to stop.
2. **Answer the open questions** – e.g. which e-mail domains count as genuine notices, Case ID format
   (proceeding prefix + running number from 101), who may verify notices, task buffer days, English-only OCR.
3. **One phase at a time** – Phase 1 core → Phase 2 vault and folder intake → Phase 3 Gmail and AI. Each
   phase ends with tests, a report in `docs/`, and the CA's approval.
4. **Small change requests in plain language** while using the app (below).

## Chronological prompts

| # | Stage | Prompt (in substance) | Result |
|---|---|---|---|
| 1 | Kickoff | *"Read CLAUDE.md. Do not write application code yet. In docs/ produce SRS, ARCHITECTURE, ERD, PERMISSIONS, SCREENS, SECURITY, PIPELINE, OPEN_QUESTIONS. Then stop and wait for my answers."* | 8 design documents |
| 2 | Answers | Answers to the open questions (domains, roles, Case ID, verifiers, buffers, Windows 11, 4 Gmail IDs) and "go ahead with Phase 1" | Phase 1 plan fixed |
| 3 | Phase 1 | Phase 1 prompt from the master file (auth, audit, masters with Excel upload, cases, notices, tasks, workflow, dashboards, synthetic seed, tests) | Core app, 73 tests |
| 4 | Install help | *"Give me the command to install the requirements"*, *"Do I install in the software folder or C drive?"* | Step-by-step Windows install |
| 5 | Masters | *"The various types of proceeding are as below: SR-01 Search and seizure … AP-01 Appeal before CIT(A) …"* (28 codes) | Proceeding and task-type import files |
| 6 | Computax | *"This is the master report generated from Computax used in our office. Can we use it for the assessee template? First explain what other details we may capture."* → *"Capture e-mail, Computax code, AO code, business name, firm/partner/director names, mobile, residential status, TAN, GSTIN, CIN."* | Converter script; Aadhaar, bank, DOB, address, income deliberately not stored |
| 7 | Case template | *"Prepare an Excel template for cases also, including drop-downs as per the app."* | Case import template with drop-downs |
| 8 | Case import | *"Go through the case import template and give an import option; in case detail give a button for adding a new assessee; in other screens give buttons on the right-hand side to jump to other pages."* | Cases → Import cases, quick-links panel |
| 9 | Quick actions | Inline assignment, status change and highlighted missing fields in task tables | Faster daily use |
| 10 | Phase 2 | *"Now let us move to Phase 2."* (vault, Incoming folder, OCR, Verification Inbox) | 117 tests |
| 11 | Folders | *"Keep Incoming Notices, vault and staging inside the app folder, changeable by the admin."* | Admin → Initial setup page |
| 12 | Auto tasks | Every recorded notice must create a task from templates, with an allotment window | Task templates by section |
| 13 | Phase 3 | *"Approve Phase 3; Gmail integration should be editable from the Admin screen."* | Gmail intake (read-only IMAP, encrypted App Password), AI suggestions, questionnaire tracker, 161 tests |
| 14 | Capstone | *"Prepare all the working with one or two data in a separate folder for uploading in GitHub. Do not use app password. Give an installation guide and a setup file which will generate an exe. Save the prompt and other md files. Explain the procedure for uploading in GitHub."* | This repository: SQLite demo mode, `seed_sample`, `exe_build/`, guides |

## Prompting lessons

* **Give rules once, in a file** (`CLAUDE.md`): scope, what must never be read, Indian date format,
  no real data in tests. The AI follows them in every later task.
* **Ask for documents and questions first.** The open-questions step caught many decisions (Case ID format,
  verifiers, gate rules) before any code existed.
* **Approve phase by phase** and insist on tests and a written report for each phase.
* **Keep secrets out of prompts and code.** Passwords and API keys are typed into the running app, encrypted,
  and never sent in chat or committed.
* **Use synthetic data** for demos and tests; real client files stay on the office PC.
