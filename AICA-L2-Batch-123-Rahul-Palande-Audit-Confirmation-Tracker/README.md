# Audit Confirmation Tracker

**AICA Level 2 · Batch 123 · Capstone project by CA Rahul B Palande (December 2026)**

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
| Load the selection | Import the parties selected for confirmation from a CSV file (template in the app). The tool checks every row and rejects the file if a name, type or amount is wrong. |
| Send the requests | Drafts every request letter in one go, ready to print or send, and marks them as sent. Each letter asks for a direct reply to the auditor and carries the company's authorisation. |
| Dashboard | Requests sent, response rate, value covered, reminders due and open differences, with a status chart. |
| Reminders on autopilot | Overdue requests are flagged. An n8n workflow collects them from the app, sends the reminders and marks them as sent. |
| AI reads the reply | The auditor uploads the scanned reply and an AI vision model reads the party name, confirmed balance, date and remarks into the form: Google AI Studio (Gemini API, dummy data only) or an offline model on the PC (Ollama). Without AI, the auditor types them. |
| Human check | The scan sits next to the fields. Nothing is recorded until the auditor checks and confirms. |
| Name check | If the reply seems to come from a different party, the tool refuses to record it until the auditor confirms it belongs to that party. |
| Compare with the books | The tool works out the difference and flags it. The auditor records the result of the investigation, including whether it indicates a misstatement. |
| Non-responses | The auditor records the alternative procedures performed. |
| Reopen a result | A wrong result can be reopened with a reason. Nothing is deleted: the earlier values and the reason stay in the audit trail. |
| For the file | Audit trail of every action, a printable summary and a CSV control sheet. |
| Work queue and next step | The dashboard groups what needs doing (reminders, differences, reviews, escalations, unchecked contacts) and every item shows its next step. |
| Guide tab | In-tool help: quick start, statuses, working an item, data safety, and SA 505 and SA 230 key requirements in plain words. |

The tool keeps the record. The auditor keeps the judgement: it never decides
whether a difference is acceptable or whether the evidence is enough.

## 3. Alignment with SA 505 and SA 230 (ICAI)

Standards on Auditing apply to the auditor, not to software. The tool cannot
make an audit compliant; it supports each requirement below and records the
evidence. Paragraph references are to the ICAI texts of SA 505 (periods
beginning on or after 1 April 2010) and SA 230 (periods beginning on or after
1 April 2009).

**SA 505, External Confirmations**

| Para | Requirement (summary) | How the tool supports it |
|---|---|---|
| 7(a)-(b) | Decide what to confirm and with whom | The auditor imports the selected parties and book balances. |
| 7(c), A4 | Design requests; replies come directly to the auditor; management's authorisation | Every letter carries the auditor's reply address and an authorisation block for the company to sign. |
| A6 | Test the validity of addresses | "Record contact check" on each party; unchecked contacts are flagged on the letters and in the summary. |
| 7(d), A7 | Send requests and follow-ups | Batch requests, reminders, overdue flags and the n8n reminder workflow, all logged. |
| 8-9 | Management refuses a request | Records management's reasons, the auditor's evaluation and the alternative procedures; an "unreasonable" flag escalates to those charged with governance (SA 260) and the opinion (SA 705). |
| 10-11 | Doubts about reliability of a response | A reply is recorded only after the auditor confirms it came directly from the confirming party; the name check stops replies from the wrong party. |
| 12 | Alternative procedures for each non-response | A non-response can be closed only by recording the alternative procedures. |
| 13 | Positive confirmation was necessary | A flag escalates the item for the effect on the opinion (SA 705). |
| 14 | Investigate exceptions | A difference stays open until the auditor records the cause, the evidence and whether it indicates a misstatement. |
| 15 | Negative confirmations | Not used: the tool sends positive confirmations only. |
| 16 | Evaluate the evidence obtained | The summary supports the auditor's evaluation; it draws no conclusion. |

**SA 230, Audit Documentation**

| Para | Requirement (summary) | How the tool supports it |
|---|---|---|
| 8 | Documentation an experienced auditor can follow | Each party page shows the request, the scan, the figures, the investigation and the conclusion. |
| 9(a) | Identifying characteristics of items tested | Party name, type, book balance, dates and the stored scan. |
| 9(b) | Who performed the work, and when | Every audit trail entry records the date, time and the preparer's name. |
| 9(c) | Who reviewed, when and the extent | Reviewer sign-off per item with name, date and extent; the reviewer must differ from the preparer. |
| 10 | Discussions of significant matters | Refusals, escalations and notes are recorded with the reasons. |
| 14-16 | Assemble the file; no deletion; record later changes | The audit trail cannot be edited or deleted in the tool. A result can be reopened only with a reason, and the earlier values, reviewer and reason stay in the trail. The summary, control sheet and trail are exported for the firm's audit file, which the firm assembles and retains under its own policy. |

## 4. How it uses the AICA Level 2 learning

| Day | Module | Used here |
|---|---|---|
| 1 | AI agents, concepts and prompting | Structured prompts with a role, rules and a fixed output format (see `PROMPTS.md`). Human-in-the-loop design. |
| 1 | Connectors, APIs and data governance (Module 2) | The app calls the Gemini API with the user's own Google AI Studio key, sends only scans the auditor confirms are dummy data, and keeps everything else on the PC. |
| 2 | Computer vision (Module 3) | Inside the tool, a Google AI Studio (Gemini) vision model reads each scanned reply with a structured prompt; the auditor checks the result against the scan. |
| 2 | Communication automation and data visualisation | Request and reminder letters; dashboard with status chart and coverage bars. |
| 2 | Offline LLMs and privacy (Module 5) | For real client data, the same reader can use an offline model on the PC (Ollama). This option was not part of the demo. |
| 3 | Python fundamentals | The whole app is one readable Python file: CSV import with checks, matching, Indian number format, name check, exports. |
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

**AI reader - Google AI Studio (used in the demo):**

1. Sign in at aistudio.google.com and click "Get API key", then create a key.
2. In the app, open Settings. Under "AI reader", choose "Google AI Studio",
   paste the key, keep the model name (or change it if Google has renamed it)
   and click "Save settings".
3. When uploading a scan, tick the box confirming it holds dummy data only.

The key is saved only in `tracker.db` on your PC, never in the project files.
Google's terms for the free tier say not to send sensitive, confidential or
personal information, so this option is for dummy data only.

**Offline model (optional, for real client data):**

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

1. Open **Kesarvan Agro Foods Pvt Ltd**, upload `sample_reply_2_difference.png`
   and let the AI read it (or type the details), then check and record. The reply shows Rs. 11,75,400 against books of Rs. 12,75,400: a difference
   of Rs. 1,00,000 for a payment in transit.
2. Open **Chandan Steel Traders** and upload `sample_reply_1_agrees.png`.
3. Open **Falcon Electricals** and upload `sample_reply_4_difference.png`
   (a reply from another party) to see the name check.
4. Open **Summary for file**, then download the CSV from the dashboard.
5. Reopen the Chandan Steel Traders result with a reason, then open
   **Audit trail** to see the earlier values kept.
6. **Import party list** with the template, or **Draft all requests**.
7. Settings > "Restore demo data" puts everything back (it also clears the
   audit trail, so use it for the demo only).

The demo uses a fixed date of 30 April 2026 so the screens look the same every
time. Clear "Demo date" in Settings to use the real date.

## 7. Safeguards

- Runs only on `127.0.0.1`; it is not reachable from other computers.
- Nothing leaves the PC unless the Google AI Studio reader is switched on,
  and then only a scan the auditor has confirmed is dummy data.
- The API key is stored only on the PC and is never shown back on screen.
- The audit trail cannot be edited or deleted in the tool.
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
- Every screen and error path was tested with 105 automated checks, using
  stand-ins for Google AI Studio and the offline model. Reading accuracy
  depends on the model used, so try the sample replies first.
- Google renames models over time. If the reader reports an error, check the
  model name in Settings against Google's current model list.

## 9. Files

| File | Purpose |
|---|---|
| `app.py` | The application (Flask, SQLite, pages, API, AI readers). |
| `sample_data.csv` | Twelve fictional parties used as demo data. |
| `sample_reply_1..4.png` | Four dummy scanned replies. |
| `n8n_reminder_workflow.json` | Reminder workflow for n8n. |
| `PROMPTS.md` | The prompts used in the tool and the build brief. |
| `requirements.txt`, `run_windows.bat` | Setup and start. |

## 10. Disclaimer

- An educational project built for the ICAI AICA Level 2 course assessment.
  It is not professional advice and not a certified audit tool.
- It supports the auditor's work. It does not perform the audit or replace
  professional judgement, the Standards on Auditing or the firm's methodology.
- All names, addresses and amounts in the demo are fictional.
- AI can misread documents; every AI result is checked by a person before it
  is recorded.
- Do not send client, personal or confidential data to any cloud AI service.
- Not issued, reviewed or endorsed by The Institute of Chartered Accountants
  of India.
- Provided as is, without warranty. Google AI Studio, Gemini, Ollama, n8n and
  Flask are the property of their owners.

## 11. How it was built

Designed by the author from audit experience and built with the help of an AI
coding assistant (Claude), then tested and reviewed by the author - the same
way of working taught in the course.

Reference: Standard on Auditing (SA) 505, External Confirmations, issued by ICAI (effective for audits of financial statements for periods beginning on or after 1 April 2010).
