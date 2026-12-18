# SPARS GST Automation
**Submitted by: CA Dhawal Shah | AICA Level 2**

Automates GST return reminders using n8n, Google Sheets and Gmail.

## Run the workflow

1. Start Docker Desktop and run the following command in a terminal (if n8n is not already running):

   ```bash
   docker run -d --name spars-gst -p 127.0.0.1:5678:5678 -e GENERIC_TIMEZONE=Asia/Kolkata -e TZ=Asia/Kolkata -v spars_gst_data:/home/node/.n8n n8nio/n8n:2.50.15
   ```

   Open http://localhost:5678 and complete the local owner setup.
   For an existing stopped container, use `docker start spars-gst` instead.

2. Create a Google Sheet with the tab name `Sheet1`. Use these exact column headers and a sample test row:

   | Client_Name | Email | Return_Type | Period | Due_Date | Status | Reminder_Sent |
   |---|---|---|---|---|---|---|
   | Demo Client | your own authorized email | GSTR-3B | Test period | YYYY-MM-DD (two days from today) | Pending | No |

   Enter the due date as ISO plain text (e.g. 2026-12-20). Use only a test mailbox that you control.

3. In Google Cloud Console, create/select a project and enable Google Sheets API, Google Drive API, and Gmail API. Configure the OAuth consent screen, add your Google account as a test user if required, and create a Web application OAuth client. Add the exact redirect URL shown in n8n credentials (normally `http://localhost:5678/rest/oauth2-credential/callback`). In n8n, create and connect Google Sheets OAuth2 and Gmail OAuth2 credentials using your own OAuth client ID and secret.

4. In n8n, create a workflow and choose Import from File from the workflow menu. Select `SPARS_GST_Workflow.json`. In both Google Sheets nodes, choose your connected Sheets credential, replace the placeholder document ID with your test spreadsheet ID (or choose By URL and enter its URL), and select `Sheet1`. Select your Gmail credential in the Send a message node. Verify that Update Row matches `row_number` and maps only `Reminder_Sent = Yes`. If n8n refreshes the mapping when you select your Sheet, restore those two values:
   - row_number (Expression): `{{ $('Get row(s) in sheet').item.json.row_number }}`
   - Reminder_Sent (Fixed): `Yes`
   - Remove other empty column mappings to preserve the original data.

5. Keep the workflow unpublished and click Execute. The workflow reads the test row, checks pending status, valid due date (overdue or within three days), and skips rows already marked Yes. An eligible row receives a reminder email, and its Reminder_Sent column becomes Yes. Check the received email and actual Sheet. Execute a second time to verify that the already-reminded row is skipped; no new email should be sent.

## Schedule
The configured schedule is 4:45 PM daily, Asia/Kolkata. Publish only after validating the live test, repeat-reminder protection and scheduling. Keep n8n/Docker running; avoid simultaneous cloud and local workflows sending the same reminders. OAuth test credentials may expire. If email sending succeeds but the sheet update fails, a later retry could still duplicate the email.

## Verification
The original local integration was manually verified on 18 December 2026: all five workflow nodes succeeded, the actual reminder was received, and the sheet's reminder flag changed from No to Yes. This submission reconstructs those working settings with credentials removed and an additional previously-reminded filter. The new filter was checked against eight synthetic cases; the sanitized version requires fresh Google credential setup and a live retest to verify the combined operation. Scheduled execution has not been verified.

Credentials, real customer data, tokens, and the original spreadsheet ID are intentionally excluded.
