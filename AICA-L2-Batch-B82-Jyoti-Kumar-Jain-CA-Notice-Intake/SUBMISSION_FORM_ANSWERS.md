# Google Form – ready answers (AICA Level-2 Capstone Project Submission on GitHub)

Fill your personal fields yourself; they are **not** stored in this repository.

| Form field | Answer |
|---|---|
| Email | your e-mail |
| Name | Jyoti Kumar Jain |
| Batch no. | *(number only, from your batch details)* |
| Membership number | *(yours)* |
| Phone number | *(yours)* |
| Registered e-mail ID | *(yours)* |
| Title of your project | **CA Office Notice Intake and Task Dashboard** |
| Description | see below |
| Video link | YouTube *Unlisted* link to your recording |
| GitHub link | link to your folder (see `GITHUB_UPLOAD_GUIDE.md`, Step 3) |
| Declaration | tick |

## Description (paste into the form)

> A LAN web application for CA offices that collects income-tax notices from a watched folder (and,
> optionally, read-only Gmail), reads them with text extraction and OCR, identifies the assessee, PAN, AY,
> section, DIN, dates, reply deadline and questionnaire items, and files them in a structured document vault
> after a partner verifies them. Each notice becomes a case with tasks, owners, statutory and internal
> deadlines and a 19-stage review workflow, shown on office, partner and staff dashboards. Optional AI
> (Gemini or local Ollama) gives masked, schema-checked suggestions; seized material and working papers are
> never read. Built with Claude Code using Python, Django and PostgreSQL; includes Excel bulk uploads, an
> append-only audit trail, 161 automated tests, synthetic sample data and a one-click Windows .exe build.

## Short description (for the Pull Request)

> CA Office Notice Intake and Task Dashboard – turns incoming income-tax notices into verified, filed and
> tracked tasks with deadlines. Django + PostgreSQL/SQLite, OCR, optional masked AI, Windows .exe demo.
> Synthetic data only; no passwords or keys included.

## Video outline (5–8 minutes, face visible as the form asks)

1. **Introduction (30 s)** – name, batch, project title.
2. **Problem (1 min)** – notices arrive in many places, deadlines are tracked in Excel, files are scattered.
3. **How it was built with AI (1 min)** – the master prompt in `prompts/`, `CLAUDE.md` rules, phase-wise
   approval with Claude Code; what you decided and what the AI wrote.
4. **Live demo (3–4 min)** using the .exe:
   * log in → dashboard (overdue / due soon / unassigned);
   * drop `Sample_Notice_143(2)_ZZZPZ1111Z.pdf` into *Incoming Notices* → Verification Inbox shows PAN,
     AY, section, DIN, dates and questions → **Approve and file** → case and tasks created;
   * task workflow: assign, move to Senior Review, Partner Review;
   * Excel bulk upload of assessees with preview;
   * audit log.
5. **Safety and confidentiality (45 s)** – rule-first extraction, AI masked and optional, No-Read Zones,
   human approval before filing, roles and audit trail.
6. **Close (30 s)** – what is next (daily e-mail digests, registers, backup) and the GitHub link.

Upload to YouTube → *Visibility: Unlisted* → copy the link → test it in an incognito window.
