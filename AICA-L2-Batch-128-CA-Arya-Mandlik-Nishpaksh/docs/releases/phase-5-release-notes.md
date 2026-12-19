Phase 5 of Nishpaksh: dashboards, reports, certificates and questionnaire changes.

**Dashboards**
- Admin dashboard: firm compliance, active engagements, open conflicts, overdue people and engagements not cleared. Every card opens the matching list
- "Needs action" list with Remind for one person or for everyone ticked; open conflicts by age; engagements not cleared; Run reminders now, Add client, Add person
- Partner dashboard: conflicts awaiting my decision, my engagements with their readiness, and my prospects
- Risk Partner dashboard: escalated conflicts, overdue escalations, questionnaire changes waiting for approval and overrides this month
- Manager dashboard: the teams the manager runs, with reminders

**Certificates**
- Every declaration has a certificate ID (for example CERT-2627-E-0142-05). Declarations filed before this release were numbered in the order they were filed
- Certificate PDF with the person, the answers, the partner review and safeguards, and the SHA-256 fingerprint
- My certificates: every certificate a person holds, its status today, and a download once cleared

**Questionnaire changes (R31)**
- Questionnaires screen with every version (published, retired, draft, waiting for approval)
- "Start new version" opens a copy of the published version to edit: sections, questions, follow-up questions, which answer raises a conflict, and Code of Ethics references. The undertaking and affirmation stay locked
- Submit for approval emails the Risk Partner. The Risk Partner sees the old and new versions side by side, with changed words marked, then approves & publishes or sends it back with a comment
- Publishing retires the old version. If "requires re-declaration" is ticked, everyone affected is asked to declare again on the new version
- A published version can never be edited, so every declaration stays linked to exactly the questions it answered

**Reports & exports**
- Firm compliance register (Excel): annual and engagement status for every person
- Conflict register (Excel): every conflict with its decision and safeguards
- Engagement independence pack (PDF): one engagement's team, declarations, certificate IDs, conflicts, EQCR and overrides
- Peer review export (ZIP): both registers, the audit log and every certificate PDF for the year
- Filters for financial year, partner and client. The Admin and Risk Partner report on the whole firm; other partners on the engagements they lead or review
- Every export is logged under Recent exports. "Download again" rebuilds the file with the same filters, so it shows today's data

**Audit Log and Email Log**
- Audit Log: every change in plain words (who, what, which record, before and after), filtered by person, action, record type, date, client and engagement, with an Excel-ready CSV export
- Each audit entry is now chained to the one before it with a SHA-256 fingerprint. The screen checks the whole chain each time it opens, and the nightly check does too
- Email Log: new filters for person, date range, client and engagement. The export follows the filters

**Other**
- Whole table rows open their record (for example a team member's row on an engagement), and "All engagements", "All prospects", "View all" and similar links are now buttons
- 308 automated tests
- Not in this version: the public certificate check page (removed at Arya's review for the Capstone)

---

How to publish this release on GitHub (after PR #4 is merged):
1. Open https://github.com/sivol3578-cmd/Nishpaksh/releases/new
2. Click "Choose a tag", type `Phase-5`, then click "Create new tag: Phase-5 on publish". Leave the target as `main`.
3. Release title: `Phase 5: Dashboards, reports, certificates and questionnaire changes`
4. Paste everything above the line into the description box.
5. Click "Publish release".
