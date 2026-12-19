Phase 4 of Nishpaksh: Microsoft 365 sign-in, real email and scheduled jobs.

**Sign in with Microsoft 365**
- "Sign in with Microsoft" on the sign-in screen, for the firm's own Microsoft 365 accounts only (single tenant)
- A first-time Microsoft sign-in is added to Nishpaksh as Staff and gets a new joiner declaration
- Clear messages when an account has left the firm, is not from the firm, or Microsoft sign-in is switched off

**Email from the compliance mailbox**
- Every email in the notification matrix now goes out through Microsoft 365 from the compliance mailbox, with the firm's header and a button that opens the right screen
- Email Log: every email with its status (sent, waiting, failed, not sent), a preview, "Send again" for failed ones and an Excel export
- Demo people (addresses ending .example) cannot receive mail: their emails are either only logged, or one copy goes to an inbox the Admin chooses, marked as a demo copy
- "Send test email" in Settings → Integrations

**Joiners and leavers (R28, R29)**
- Microsoft 365 is checked every 15 minutes, or at once with "Sync now" in Users & Roles
- A new person is added as Staff, gets a welcome email and a new joiner declaration (due in 7 days), and the Admin is told
- A person disabled or removed in Microsoft 365 becomes inactive (records kept), leaves their open engagement teams, and the Engagement Partner and Admin are emailed

**Reminders and escalations (R30)**
- Daily at 9:00 AM IST: reminders 7 and 2 days before the due date, on the due date and every 3 days after
- Escalated to the Engagement Partner after 3 days overdue, and to the Risk Partner and Admin after 10 days
- "Send reminder" for one person and "Run reminders now" on the Annual Campaign screen; never more than one reminder a day

**Admin screens**
- Users & Roles: everyone with role, flags and declaration status; edit role and flags; add a person
- Annual Campaign: progress, people not cleared, launch the campaign, Excel export
- Settings: firm details and compliance mailbox, due dates, the reminder schedule, and every scheduled job with "Run now"
- Integrations: switch Microsoft sign-in, email and the sync on or off

**Also scheduled**
- Quarterly "has anything changed?" email in the first week of each quarter
- Nightly holdings re-match against the client list, and a nightly check that the audit log is still locked

**Other**
- 277 automated tests (Microsoft 365 is simulated in tests)

---

How to publish this release on GitHub (after PR #3 is merged):
1. Open https://github.com/sivol3578-cmd/Nishpaksh/releases/new
2. Click "Choose a tag", type `Phase-4`, then click "Create new tag: Phase-4 on publish". Leave the target as `main`.
3. Release title: `Phase 4: Microsoft 365 sign-in, email and scheduled jobs`
4. Paste everything above the line into the description box.
5. Click "Publish release".
