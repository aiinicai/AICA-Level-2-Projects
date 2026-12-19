# Phase 5 test checklist

Use the preview link from PR #4 (it opens after you sign in to Vercel), or the live app once the PR is merged. The demo password is in the README.

## 1. Admin dashboard (sign in as Neha Joshi)
1. You land on the Dashboard. Check the five cards at the top.
2. Click each card in turn. Each should open a list that matches the number on the card, then come back with the browser's Back button:
   - Firm compliance → Annual Campaign
   - Active engagements → Engagements (active only)
   - Open conflicts → Conflict Register
   - Overdue → the "Needs action" list on the dashboard
   - Engagements not cleared → Engagements filtered to "Not cleared"
3. In "Needs action", click **Remind** on one row. A green message confirms it. After the page refreshes the button reads "Reminded today" (one reminder a day at most).
4. Tick two rows and click **Remind selected**.
5. Click a row in "Open conflicts by age" and in "Engagements not cleared". Each opens the right record.

## 2. Partner and Risk Partner dashboards
1. Sign out, sign in as CA Anjali Gokhale. On the right is **Conflicts awaiting my decision** (Aditya Sathe on ENG-0142). Click **Review** to open it. Then check **My engagements** and **My prospects**: the **All engagements** and **All prospects** buttons open the full lists.
2. Sign out, sign in as the Risk Partner (CA Meera Kulkarni). Check escalated conflicts, overdue escalations, questionnaire approvals and overrides this month. Click each.
3. Open any engagement (for example ENG-0142) and click anywhere on a team member's row, such as Kavya Iyer's. It opens her conflict or declaration in a new tab.

## 3. Download a certificate
1. Sign in as CA Rohit Bapat (any account on the sign-in screen works; each has filed an annual declaration).
2. Sidebar → **My certificates**. You see the certificate ID and status of each declaration.
3. Click **Download PDF** on a cleared one. Open the PDF: check the certificate ID at the top (for example CERT-2627-A-0419) and the SHA-256 fingerprint at the bottom.
4. Click the copy icon next to the fingerprint. It copies the fingerprint.
5. There is no "Verify a certificate" page in this version.

## 4. Export the compliance register (Arya's checklist)
1. Sign in as Neha Joshi → Compliance → **Reports** tab.
2. On "Firm compliance register", leave FY 2026-27, all partners, all clients, and click **Generate**. The button shows "Preparing…", then an Excel file downloads.
3. Open it: two sheets, "Annual declarations" (everyone, with status and certificate ID) and "Engagement declarations" (each engagement team).
4. The export now appears under **Recent exports** straight away. Click its download button: the file is built again.
5. Also try: Conflict register (Excel), Engagement independence pack (choose ENG-0142, PDF) and Peer review export (ZIP, takes up to a minute).
6. Sign in as CA Anjali Gokhale → **Reports**. She can only choose her own engagements.

## 5. Change a questionnaire and approve it
1. As Neha Joshi → Compliance → **Questionnaires**. Click **Start new version** on the Engagement declaration.
2. Reword one question (click it, type in the box, Save; typing stays in the box), add a new question, and switch on "Requires re-declaration now" if you want people asked again.
3. Write a note for the Risk Partner and click **Submit for Risk Partner approval**.
4. Sign in as CA Meera Kulkarni → **Questionnaire Approvals** → **Review**. You see old and new side by side, with changed words marked.
5. Try **Send back** with no comment: it asks for one. Then either send it back with a comment, or click **Approve & publish**.
6. As Neha, the Questionnaires list now shows the new version as published and the old one as retired.
   (If you approved with re-declaration, the engagement teams get new declaration requests.)

## 6. Audit Log and Email Log
1. As Neha → Settings → **Audit Log**. The banner says how many entries were checked and that all are intact.
2. Change the filters (Actor, Record type, Date range, Person, Client, Engagement). The list updates.
3. Click **Export**: a CSV downloads with the same filters.
4. Settings → **Email Log**: try the new Person, Date range, Client and Engagement filters, then **Export**.
