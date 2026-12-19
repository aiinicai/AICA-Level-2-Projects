# Phase 6 test checklist

Use the preview link from PR #5 (it opens after you sign in to Vercel), or the live app once the PR is merged. The preview uses the live database, so anything you create there stays. The demo password is in the README. Use only the accounts on the sign-in screen.

## 1. Clicks always open the page
1. Sign in as Neha Joshi. Click through the sidebar quickly: Dashboard, Users & Roles, Clients & Engagements, Compliance, Settings.
2. Each click should show a thin blue bar at the top of the window and then open the page. No click should do nothing.
3. Open Compliance → Conflicts, click a row, then use the browser's Back button. It should come back to the list.

## 2. The search box at the top
1. As Neha Joshi, type **ather** in the search box. You should see Ather Energy Ltd and engagement ENG-0142. Click ENG-0142: it opens the engagement.
2. Type **kavya** and press Enter. It opens Users & Roles filtered to Kavya Iyer.
3. Sign out, sign in as Aditya Sathe. Type **ENG-01**. You should see only engagements Aditya is on (ENG-0142), not other people. Clicking it opens the Audit Workspace.

## 3. Partners are told when a prospect needs their declaration
1. Sign in as CA Anjali Gokhale. Clients & Engagements → Prospects → **New prospect**. Add a test prospect (any name, service Statutory Audit) and send the requests.
2. Sign out, sign in as CA Rohit Bapat. The dashboard shows a blue banner **"Your independence declaration is needed"** with a **Declare now** button.
3. Click **Declare now**, answer, tick the boxes and submit. Back on the dashboard the banner has gone.
4. (Optional) Do the same for the other partners, then as Anjali use **Convert to client**, or leave the test prospect pending.

## 4. A decided conflict cannot be decided again
1. Sign in as Neha Joshi. Compliance → Conflicts, and open one that is already decided (for example Ketaki's on ENG-0161, approved with safeguards).
2. The decision options are greyed out and no approve form opens.

## 5. Things removed or tidied
1. No "Rotation Report" in any sidebar, no "Coming later" cards on Settings → Integrations, no "Import CAS" button on My holdings, and no bell icon at the top.
2. Links such as "View sync log", Previous / Next on Users & Roles, and "Sync now in Users & Roles" are now buttons.
3. Type a made-up address such as `/abc` after the site name. You get a "Page not found" screen with a **Go to my start page** button.
4. Settings → Integrations → **Sync from Microsoft 365 now**: the message says "1 account" or "N accounts" correctly.

## 6. README
1. Open the README on the PR (Files changed → README.md → View file).
2. Read "Regulatory mapping". Two rows say **Check**: please confirm
   - SQC 1: the annual independence confirmation is paragraph 23 (our questionnaire says 24), and
   - the Code of Ethics: the questionnaires say "Code of Ethics (2019)"; the current edition is the *Code of Ethics 2026*.
   If you want them changed, Compliance → Questionnaires → **Start new version**, edit the reference lines, submit, and approve as the Risk Partner.
3. Check the disclaimer at the bottom, and the demo accounts table.

## 7. Done
If all of the above works, say "merge it" and I will merge PR #5. The live app updates by itself a minute later.
