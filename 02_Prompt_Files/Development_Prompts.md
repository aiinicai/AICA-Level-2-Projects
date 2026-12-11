# CompliDesk AI – Development prompts

CompliDesk AI was built with an AI coding assistant (Claude, by Anthropic) working under the direction of CA SHIVARAJU K R. This file records the prompts used, in order, so the build can be reviewed or repeated.

The runtime prompt used inside the app (optional offline AI polishing of a draft) is in this folder as `Runtime_Prompt_Document_Polish.txt`.

---

## Stage 1 – Understanding the capstone requirement

> I need to do Individual Capstone Project as per ICAI AI Level 2. Check how to prepare this on the ICAI website or anyone who has uploaded on YouTube.

The AICA Level 2 course document (Ver 7.0) was read. Key requirements:
- individual submission within 10 days, for 30 marks;
- a video showing the presenter's face and the screen;
- a GitHub upload by fork and pull request, and a Google Form;
- no client data in AI tools.

## Stage 2 – Choosing the project

Choices given:
- Batch 116;
- area: Companies Act compliances;
- a GitHub account is available.

Three ideas were offered: a compliance calendar and tracker, a Board/AGM document generator, and a director compliance checker.

> Idea 1 + 2 (combined).

## Stage 3 – Core brief: law, compliance engine, privacy

> 1. **Legal accuracy first.** Before writing code, verify each provision against the bare Companies Act, 2013 and the Rules as currently in force. Check for recent amendments:
>    - the DIR-3 KYC change under G.S.R. 943(E);
>    - the ADT-1 amendment of 2025;
>    - MCA fee relaxation circulars for FY 2025-26;
>    - the status of the Corporate Laws (Amendment) Bill, 2026.
>
>    Keep every rule in one rule-book file, with the section or rule against it.
> 2. **Compliance engine.** No network. Compute and track:
>    - AGM (s.96)
>    - AOC-4 (s.137, including the OPC 180-day rule)
>    - MGT-7 / MGT-7A (s.92)
>    - ADT-1 (s.139 read with Rule 4(2))
>    - DPT-3 (Rule 16)
>    - MSME-1
>    - Board-meeting frequency and gaps (s.173(1) and 173(5))
>    - MBP-1 (s.184)
>    - Minutes (s.118)
>    - DIR-8
>    - DIR-3 KYC (three-year cycle)
>    - Directorship limits (s.165)
>    - Section 164(2)(a) disqualification
>
>    Give each item a status (Filed / Filed late / Overdue / Within MCA relaxation / Due within 30 days / Upcoming) and an indicative additional fee under the Registration Offices and Fees Rules. Keep MCA relaxations as editable data, not code.
> 3. **Offline AI only.** Use LM Studio or Ollama on localhost through the OpenAI-compatible API, and refuse any non-local URL. Mask PAN, CIN, e-mail, mobile and Aadhaar-like numbers before prompting, and unmask in the output. If no model is running, fall back to templates. Write strict prompts: never change dates, numbers or sections.
> 4. **Demo data.** Four fictitious companies (private small, public, OPC, and a defaulting company for s.164(2)) and fictitious directors, designed to show every status.
> 5. **Tests.** Automated tests, each tied to a provision.

## Stage 4 – Full feature request and clarifications (10 December 2026)

> Also add features to generate AGM and Board meeting minutes and extracts for auditor appointment and re-appointment, share issues, bank accounts and registrations with authorisation under multiple statutes. Add multiple companies' data with memory of previous works, Board's report generation, multiple-year selection, add/modify/delete directors and change of roles of directors and KMP, and tracking of Board meetings. Finally, add a PWA option too.

Clarifying questions were asked first. The answers:

- **Platform:** an installable app (PWA) for phone and laptop, hosted free on GitHub Pages.
- **Share events:** increase in authorised capital, rights issue, private placement / preferential issue, and bonus issue (allotment and PAS-3 in all of them).
- **Statutes:**
  - bank account;
  - GST, PAN/TAN and income-tax/TDS;
  - PF, ESI and Professional Tax (Karnataka);
  - Shops & Establishments, Udyam, IEC, FSSAI and trade licence.

## Stage 5 – Build brief for the app

> 1. **Verify the law first:**
>    - s.134 with Rule 8 / 8A, including the Companies (Accounts) Second Amendment Rules, 2025 (POSH figures, Maternity Benefit Act statement);
>    - PAS-3 time limits (s.39(4): 30 days; s.42(9): 15 days);
>    - the private company exemptions of 05-06-2015 (s.117(3)(g), s.196(4)-(5));
>    - Rule 14 of the Share Capital Rules for bonus issues;
>    - the s.62(1)(a) offer period;
>    - the Income-tax Act, 2025, in force from 01-04-2026.
> 2. **Compliance engine in JavaScript.** Check it against a fixed set of 97 reference results (annual filings, Board meetings and 22 director findings).
> 3. **Event filings:**
>    - from meetings: ADT-1 for a casual vacancy or EGM, SH-7, MGT-14 (public companies only) and PAS-3;
>    - from director/KMP events: DIR-12, MR-1 (public companies only) and s.161 regularisation.
>
>    Add Board composition (s.149) and KMP (s.203) checks.
> 4. **Agenda library of 28 items.** Each item has a heading, minute, resolution, explanatory statement (s.102) and the filings it triggers. Draft from it:
>    - notices;
>    - minutes (SS-1/SS-2, quorum under s.174/s.103);
>    - certified true copies.
>
>    Choose he/she wording from the person record.
> 5. **Board's report:** full under s.134(3)/Rule 8, abridged under Rule 8A. Fill it automatically from records:
>    - the financial table;
>    - director changes;
>    - Board meetings: state any gap over 120 days, never assume compliance;
>    - the Directors' Responsibility Statement.
> 6. **Directors/KMP register:** add, modify, delete, change role with history, and cessation with reason. Optionally add the matching resolution to a Board meeting agenda.
> 7. **Multi-company and multi-year:**
>    - selectors across all screens;
>    - a works history and work log;
>    - "copy meeting to next year" and "reuse last year's report text".
> 8. **Word and Excel export in the browser** without libraries (OOXML in a ZIP). Store data in IndexedDB. Provide backup and restore.
> 9. **PWA:**
>    - manifest, service worker for offline use, icons;
>    - responsive phone layout with bottom navigation;
>    - a small local server for the laptop;
>    - GitHub Pages steps for the phone.
> 10. **Tests:**
>     - Node tests: reference results, rules, all agenda items, reports, export, privacy;
>     - a browser run at laptop and phone sizes, including the offline reload and all add/modify/delete flows.

## Stage 6 – Review and corrections during the build

- For a company incorporated in November, the app no longer demands four Board meetings in the year of incorporation. In the running year, it flags a breach once more than 120 days have passed since the last meeting.
- Amounts are shown in Indian digit grouping (4,68,800) in the app and in Excel.
- No ADT-1 "Check" line appears for a year in which the AGM itself has not been held.
- The Board's report wrongly asserted that meeting gaps were within limits; it now states any gap over 120 days.
- Fixed the EGM title capitalisation and the Clause V quotation marks.
- Name lists now read "A and B".
- The chairperson is listed first in attendance.
- Directors appointed at the meeting itself are excluded from the quorum strength.
- Agenda buttons wrap below the text on phones.
- Added the default cell style the Excel workbook needs.

## Stage 7 – Documentation, video toolkit and final review

> Prepare the Project Summary Document (declaration, problem, objectives, mapping to AICA L2 modules, architecture, legal basis table, screenshots, DPDP safeguards, tests, installation, limitations). Also prepare a user guide, a video script and the GitHub upload steps.

> Make a 5-minute presentation video for CompliDesk AI (1920×1080, 30 fps, silent). Use real screenshots of the current version of the app with dummy companies only, one section per screen, and the video script shortened to fit 5 minutes as large subtitles in a dark band at the bottom. Keep an empty box marked "Presenter camera" in the bottom-right corner (1378, 596, 518 × 300 on a 1920 × 1080 frame). Also give me the subtitles as an .srt file. Then put the video, the .srt file and the attached Capstone_Video_Recorder.html into a new folder 06_Video_Toolkit with a short How_to_Record.md.

> Don't use real company names in the whole documents, PDF, tools etc. The capstone project should be V2 only.

The demo companies and banks were then renamed to clearly invented names: "Alpha Demo …", "Beta Demo …", "Gamma Demo …", "Delta Demo …", "Demo Bank Limited" and "Sample Bank Limited". Every screenshot, example file and the video were regenerated, and earlier prototype material was removed from the submission.
