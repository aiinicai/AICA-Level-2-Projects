# Audit Confirmation Tracker

**AICA Level 2 capstone project - CA Rahul B Palande - Batch 123 (December 2026)**

A small web app, running fully on the auditor's own PC, that tracks balance
confirmation requests during an audit: who was asked, who replied, whether the
reply agrees with the books, and who needs a reminder.

> All data in this project is dummy data. Every name, address and amount is
> fictional; any resemblance to a real business is a coincidence. Email
> addresses use the reserved `.example` domain, so they cannot reach anyone. No client data was used
> to build or test it, and none should be loaded into it.

## 1. The problem

External confirmations (SA 505) are simple in idea and messy in practice.
On a typical audit, the list of debtors, creditors and banks sits in one Excel
file, the replies arrive as scans in someone's inbox, reminders depend on
memory, and differences are followed up late. The partner asks "how many have
replied, and how much value is covered?" and nobody can answer quickly.

## 2. What the tool does

| Step | What happens |
|---|---|
| Dashboard | Shows requests sent, response rate, value covered, reminders due and open differences, with a status chart. |
| Request and reminder letters | Drafts the letter for each party. The letter asks the party to reply directly to the auditor. Optional: an offline model (Ollama) can polish the wording. |
| Read the scanned reply | The auditor types the party name, confirmed balance, date and remarks from the scan, or pastes what an AI vision tool read from it. The demo uses Google AI Studio on dummy scans (prompt in `PROMPTS.md`). Optional: an offline model on the PC (Ollama) can fill the fields itself. |
| Human check | The auditor sees the scan next to the fields and must confirm. Nothing is recorded before that, whoever or whatever read the scan. |
| Name check | If the reply seems to come from a different party, the tool stops and records it only after the auditor confirms it belongs to that party. |
| Compare with the books | The tool works out the difference and flags it. The auditor records the result of the investigation, including whether it indicates a misstatement. |
| Non-responses | The auditor records the alternative procedures performed. |
| Reminders on autopilot | An n8n workflow collects overdue items from the app, sends the reminders and marks them as sent. |
| For the file | A printable summary and a CSV control sheet. Every action is kept in an audit trail. |

The tool keeps the record. The auditor keeps the judgement: it never decides
whether a difference is acceptable or whether the evidence is enough.

## 3. Alignment with SA 505, External Confirmations (ICAI)

| SA 505 | How the tool supports it |
|---|---|
| Para 7 - auditor keeps control of requests, replies come directly to the auditor, follow-ups sent when needed | Letters carry the auditor's own reply address and ask the party not to reply to the company; reminders are tracked and logged. |
| Para A4 - management's authorisation to the confirming party | Every letter carries an authorisation block for the company to sign. |
| Para 12 - alternative audit procedures for each non-response | A non-response can be closed only by recording the alternative procedures performed. |
| Para 14 - investigate exceptions | A difference stays open until the auditor records the cause, the evidence and whether it indicates a misstatement. |
| Para 16 - evaluate the results | The summary supports the auditor's evaluation; it does not draw a conclusion. |

The tool records the work. Every audit judgement stays with the auditor.

## 4. How it uses the AICA Level 2 learning

| Day | Module | Used here |
|---|---|---|
| 1 | AI agents, concepts and prompting | Structured prompts with a role, rules and a fixed output format (see `PROMPTS.md`). Human-in-the-loop design. |
| 1 | Connectors, data confidentiality | Design choice: everything stays on the PC; dummy data only. |
| 2 | Computer vision (Module 3) | Google AI Studio reads the dummy scanned replies with a structured prompt; the auditor checks the result in the tool. |
| 2 | Communication automation and data visualisation | Request and reminder letters; dashboard with status chart and coverage bars. |
| 2 | Offline LLMs and privacy (Module 5) | The app runs only on the PC and calls no cloud service. Hooks for an offline model (Ollama) are built in as an option for real client data; they were not part of the demo. |
| 3 | Python fundamentals | The whole app is one readable Python file: matching, Indian number format, name check, CSV export. |
| 4 | Full-stack web app | Flask back end, SQLite database, HTML and CSS front end, JSON API. |
| 5 | AI-driven workflow automation | `n8n_reminder_workflow.json` sends reminders through the app's API. |

Not used, on purpose: Android APK (Day 4) and an MCP server (Day 5). The JSON
API is the place where either could connect later; they were left out to keep
the project small and easy to review.

## 5. How to run it

You need Python 3.9 or later.

**Windows:** double-click `run_windows.bat`.

**Any system:**

```
pip install -r requirements.txt
python app.py
```

The browser opens at http://127.0.0.1:5000. The app creates `tracker.db` and
an `uploads` folder next to `app.py` on first run.

**Offline model (optional, not needed for the demo):**

1. Install Ollama from ollama.com.
2. Download one vision model and one text model, for example
   `ollama pull llama3.2-vision` and `ollama pull llama3.2`.
3. In the app, open Settings, enter the model names and click "Test connection".

Any vision model in Ollama can be used. Without Ollama the app works fully:
the auditor types the details from the scan, or pastes them from an AI tool.

**n8n (optional):** import `n8n_reminder_workflow.json`, put your own test
email address and SMTP account in the "Send reminder email" node, and click
"Execute workflow". The workflow sends every reminder to your test address,
not to the parties. n8n must run on the same PC as the app. If n8n runs in
Docker, change `127.0.0.1` to `host.docker.internal` in the two HTTP nodes.

## 6. Try it in two minutes

1. Open **Kesarvan Agro Foods Pvt Ltd** and upload `sample_reply_2_difference.png`.
   Type the details from the scan (or paste them from Google AI Studio, see
   `PROMPTS.md`) and record the reply. The reply shows Rs. 11,75,400 against books of Rs. 12,75,400: a difference
   of Rs. 1,00,000 for a payment in transit.
2. Open **Chandan Steel Traders** and upload `sample_reply_1_agrees.png`.
3. Open **Falcon Electricals** and upload `sample_reply_4_difference.png`
   (a reply from another party) to see the name check.
4. Open **Summary for file**, then download the CSV from the dashboard.
5. Settings > "Restore demo data" puts everything back.

The demo uses a fixed date of 30 April 2026 so the screens look the same every
time. Clear "Demo date" in Settings to use the real date.

## 7. Safeguards

- Runs only on `127.0.0.1`; it is not reachable from other computers.
- No cloud AI, no API keys, no tracking.
- AI output is never recorded without a person confirming it.
- Uploads are limited to image files up to 8 MB.

## 8. Limits (honest notes)

- AI vision tools can misread numbers, more so on poor scans or
  handwriting. That is why the human check is compulsory.
- The optional offline-model feature (Ollama) was tested only against a
  stand-in, not a real model.
- Only dummy data may be given to a cloud AI tool such as Google AI Studio.
  Real client replies must be typed in, or read by an offline model.
- Scans must be images (PNG, JPG, WEBP). PDF replies are not read.
- Single user, no login. It is a learning project, not a firm-wide system.
- Every screen and error path was tested with automated checks, using a
  stand-in for the offline model. Reading accuracy depends on the model you
  install, so try the sample replies with your own model first.

## 9. Files

| File | Purpose |
|---|---|
| `app.py` | The application (Flask, SQLite, pages, API). |
| `sample_data.csv` | Twelve fictional parties used as demo data. |
| `sample_reply_1..4.png` | Four dummy scanned replies. |
| `n8n_reminder_workflow.json` | Reminder workflow for n8n. |
| `PROMPTS.md` | The prompts used in the tool and the build brief. |
| `requirements.txt`, `run_windows.bat` | Setup and start. |

## 10. How it was built

Designed by the author from audit experience and built with the help of an AI
coding assistant (Claude), then tested and reviewed by the author - the same
way of working taught in the course.

Reference: Standard on Auditing (SA) 505, External Confirmations, issued by ICAI (effective for audits of financial statements for periods beginning on or after 1 April 2010).
