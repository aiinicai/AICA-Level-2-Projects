# Phase 7: demo video run sheet

Target length: 12 to 15 minutes. Live app: https://nishpaksh-eight.vercel.app. The demo password is in the README.

**Read this first.** The video is recorded on the live app, so each action really happens: an approval stays approved and a new prospect stays created. Rehearse by reading through the steps. Record the steps that change something (marked ⚠) in one take, or the story moves on without you. If a take goes wrong, tell me and I will put the record back as it was.

The live data was checked on 15 Dec 2026 and is ready for this script:
- Aditya's Ather Energy conflict is waiting for review, so his workspace is blocked.
- Kavya's clarification and the Mula Mutha prospect are both still open.
- The questionnaires are on version 2, with the new references.

## Before you record (about 15 minutes)

1. **Send the demo emails to your inbox.** Without this step, emails meant for the demo people are only written to the log.
   - Sign in as **Neha Joshi**, then go to **Settings** (bottom of the sidebar) → **Integrations**.
   - On "Email via Microsoft 365 mailbox", click **Configure**.
   - Choose **Send one copy to a demo inbox**, type your mailbox, and click **Save**.
   - Each email then arrives in your inbox with a note saying who it was for. Switch it back after recording.
2. **Optional new joiner.** For step 3 to show a brand-new person being picked up, add a user in Microsoft 365 before recording:
   - Go to admin.microsoft.com → **Users** → **Active users** → **Add a user**.
   - The new user needs a licence with a mailbox so the welcome email can arrive.
   - Without a spare licence, skip this. Step 3 can then show the existing welcome email in one of the 5 test mailboxes.
3. Open two browser windows: Nishpaksh, and your Outlook on the web.
4. Zoom the browser to 100% and close other tabs and notifications.

## The script

### 1. Context (1 min). No clicks.
- SQC 1 asks every firm to get a written independence confirmation from all personnel at least once a year (paragraph 23).
- The ICAI Code of Ethics 2026 sets out which interests and relationships are threats.
- Most firms run this on Excel and email, and nothing stops a conflicted person from opening the audit file.

### 2. Sign-in (30 s)
1. Open the sign-in page. Point out the demo accounts on the right and the disclaimer under them.
2. Click **Sign in with Microsoft 365** and sign in with your own Microsoft 365 account (Admin). Your dashboard opens.
3. Explain the roles: Admin, Partner (with the Risk Partner, Managing Partner and EQCR flags), Manager and Staff. Each one sees a different menu.

### 3. Admin (2 min). Use your own account, or sign out and use **Neha Joshi**.
1. **Dashboard:** walk through the five cards and the "Needs action" list.
2. **Compliance** → **Annual Campaign**. The campaign is already running for everyone, so show the progress.
3. ⚠ Click **Run reminders now**. A green message confirms it. Show the reminder arriving in Outlook.
4. **Users & Roles** → **Sync from Microsoft 365 now**.
   - The message says how many Microsoft 365 accounts were checked.
   - If you added a new user, they now appear as a new joiner.
5. **Settings** → **Email log**: show the "Welcome to Sahyadri Ledger" email. Then show it in the new person's inbox, or in a test user's inbox.

### 4. Staff conflict from an Excel upload (2 min). Sign in as **Kavya Iyer**.
1. Sidebar → **My holdings** → **Download Excel template**.
2. Fill one row and save the file:
   - Holder: Spouse
   - Company: Indrayani Motors Limited
   - ISIN: INE0IM101013
   - Quantity: 25
   - Date: today
3. ⚠ **Upload Excel** → choose the file. The result shows "1 accepted row". Click **Import 1 holding**.
4. The row shows **Matches audit client: Indrayani Motors Ltd**.
5. In Outlook, show the emails to Kavya, the partner, the Admin and the Risk Partner. With step 1 of the preparation done, they arrive in your inbox.

### 5. Blocking (1 min). Sign in as **Aditya Sathe**.
1. Type **ENG-0142** in the search box at the top and open it.
2. The Audit Workspace says **"You can't open ENG-0142 yet"** and gives the reason: a conflict under review on Ather Energy.

### 6. Engagement controls (1.5 min). Sign in as **CA Anjali Gokhale**.
Record this before step 7: once Aditya is approved, he is no longer greyed out.
1. **Clients & Engagements** → **Engagements** → **New engagement**. Client: **Ather Energy Ltd · PIE** → **Next**.
2. Engagement type: **Accounting Outsourcing**. The Section 144 warning appears and **Next** stays disabled.
3. Change the type to **Limited Review** → **Next**. Engagement Partner: **CA Anjali Gokhale** → **Next**.
4. In the team list, Aditya Sathe is greyed out: "Open conflict on Ather Energy Ltd", Blocked. Tick **Sameer Patwardhan** → **Next**.
5. The EQCR step says it is mandatory for a public interest entity, and **Next** is disabled. Click **CA Rohit Bapat**, and **Next** turns on.
6. Stop here and leave the page. You do not need to create the engagement.

### 7. Partner review (2 min). Use **CA Anjali Gokhale** and **Aditya Sathe**, in two windows if you can.
1. As Anjali, go to **Conflicts awaiting my decision** → **Aditya Sathe**.
2. ⚠ Click **Request clarification**, type a question, then **Send question**.
3. As Aditya, open the conflict from his dashboard, type a reply, then **Send reply**.
4. ⚠ As Anjali, open the conflict again → **Approve with safeguards**.
   - Tick **Recusal from specific audit area** and type "Revenue and receivables".
   - Keep the divestment safeguard ticked, write the justification, then **Approve with safeguards**.
5. As Aditya, open ENG-0142. It says the declaration must be re-confirmed. Click **Re-confirm now**, tick the affirmation, then **Update & resubmit**.
6. Open ENG-0142 again. The workspace now opens.

### 8. Prospect (1 min)
1. ⚠ As **CA Anjali Gokhale**, go to **Prospects** → **New prospect**.
   - Use any fictional name, CIN and PAN, and tick **Statutory Audit**.
   - Click **Save prospect and ask partners**.
2. Sign in as **CA Rohit Bapat**. The dashboard shows **"Your independence declaration is needed"**. Click **Declare now**, answer, tick the boxes, then **Submit declaration**.
3. For the video, say that the other partners do the same. Off camera, declare as **CA Vikram Deshpande** and **CA Meera Kulkarni** too.
4. ⚠ As Anjali, open the prospect → **Convert to client** → **Convert and email…**. Show the firm-wide email.

### 9. Evidence (1 min)
1. As **CA Rohit Bapat**, open **My certificates** → **Download PDF**.
   - Show the certificate ID, the SHA-256 fingerprint at the bottom, and the disclaimer in the footer.
   - There is no public "verify" page. Say the fingerprint lets the firm prove the PDF was not changed.
2. As **Neha Joshi**, go to **Compliance** → **Reports** → **Generate** for the compliance register.
3. Go to **Settings** → **Audit log**.
   - Show the chain check: the log has not been changed.
   - Click **Export**.

### 10. Close (30 s)
Open the README on GitHub and show the "Regulatory mapping" table. Summarise in one sentence: annual and engagement confirmations, automatic conflict checks, and access blocked until cleared, with evidence for every step.

## After recording
- Settings → Integrations → Email → **Configure** → **Keep in the Email Log only** → **Save**.
- Tell me if anything looked wrong, and I will fix it before you submit.
