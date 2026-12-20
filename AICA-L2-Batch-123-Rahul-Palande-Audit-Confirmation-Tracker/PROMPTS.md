# Prompts used in this project

Each prompt follows the structure taught in the course: a role, the context,
the task, rules and limits, and a fixed output format.

## 1. Reading a scanned reply

Sent by the tool with the scanned image to the AI reader chosen in Settings:

- **Google AI Studio (Gemini API):** used in the demo, for dummy data only.
  The tool refuses to send a scan until the auditor confirms it holds dummy
  data, because Google's free-tier terms say not to send sensitive,
  confidential or personal information. The request also sets
  `store: false`, so Google does not keep it for later retrieval; Google's
  own terms still apply to what is sent.
- **Offline model on the PC (Ollama):** for real client data. Sent with
  temperature 0 and JSON output switched on.

```
You are an audit assistant reading a scanned balance confirmation reply.
Read the letter in the image and return ONLY a JSON object with these keys:
  "party_name": the name of the party that SIGNED / SENT the reply (from the letterhead or signature),
  "confirmed_balance": the balance the party confirms, digits only, no commas or currency (e.g. 1234567.50),
  "balance_date": the date the balance is confirmed as at, as written in the letter,
  "remarks": any difference, dispute or comment the party mentions, in one short sentence ("" if none).
Rules: copy what is written; never guess. If a value is not visible, use "" for it.
```

Why it is written this way:

- **Role and context** tell the model what kind of document it is looking at.
- **Fixed keys** let Python read the answer without guesswork.
- **"Never guess"** and empty values reduce made-up numbers.
- The answer only fills a form. A person confirms it against the scan.

## 2. Polishing a letter (offline text model)

```
Rewrite this audit confirmation letter so it is polite, clear and professional.
Keep every name, amount and date exactly the same. Do not add new facts.
Return only the letter.

<the standard letter produced by the app>
```

The standard letter is always produced by Python from the data, so the facts
never depend on the model. The model only improves the wording, and the screen
reminds the auditor to check names, amounts and dates.

## 3. Build brief (summary of the instructions given to the AI coding assistant)

```
Role: You are a senior Python developer who also understands statutory audit in India.

Context: I am a Chartered Accountant doing ICAI's AICA Level 2 capstone. I want a small
tool for audit teams that tracks balance confirmation requests (SA 505). It must run
fully on my own PC and use dummy data only.

Task: Build a local web app that
  1. shows a dashboard of requests, replies, value covered, reminders due and differences;
  2. drafts request and reminder letters that ask the party to reply directly to the auditor;
  3. lets an offline vision model (Ollama) read a scanned reply, then makes a person
     confirm the fields before anything is recorded;
  4. compares the confirmed balance with the books and flags differences;
  5. records alternative procedures for non-responses;
  6. offers a small JSON API so an n8n workflow can send reminders;
  7. exports a control sheet (CSV) and a printable summary.

Rules: one readable Python file, Flask and SQLite only, no cloud calls, no API keys,
Indian number format, clear error messages when the offline model is not running,
and the tool must never make the audit judgement for the user.

Output: the code, dummy sample data, sample scanned replies, and a README.

Check: test every screen and every error path, and tell me what you could not test.
```
