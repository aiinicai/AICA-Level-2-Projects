# Prompt for the n8n email step

Paste into Claude (or Gemini) if you want to rebuild or change the workflow. Do not paste passwords.

```
I am a Chartered Accountant. My Streamlit app produces an Excel working paper and a Word memo for a client.
Build an n8n workflow (importable JSON, n8n 2.x) that emails them.

Request from the app: HTTP POST, multipart form. Fields: to, subject, body, ca_confirmed. Files: excel, memo.
Header: X-Workbench-Secret.

Workflow:
1. Webhook node (POST, path foreignasset-send, Header Auth, respond using Respond to Webhook node).
2. IF node: ca_confirmed equals "yes", "to" is exactly one valid email address, both files are present.
3. True branch: Send Email node (SMTP), plain text, both files attached, no n8n attribution line.
4. Reply {"status":"sent"} only after the mail node succeeds; otherwise HTTP 400 {"status":"rejected"}.

Rules: no AI node, no change to figures, no passwords or API keys in the JSON, do not save the data of
successful executions. Then give me numbered set-up steps for a Windows user and a test plan that sends
only to my own address.
```
