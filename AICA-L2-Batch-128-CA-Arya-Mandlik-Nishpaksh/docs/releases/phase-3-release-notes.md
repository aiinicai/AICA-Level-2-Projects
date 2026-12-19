Phase 3 of Nishpaksh: declarations, conflicts and the Audit Workspace.

**Declarations**
- One questionnaire screen for annual, new-joiner, engagement and prospect declarations, with every question type, follow-up questions that appear on "Yes", saved drafts and a progress bar
- The undertaking at the end is locked until every question is answered (R32); each submitted declaration is stored with a tamper-evident hash
- Annual campaign and new-joiner requests (R27); the annual declaration comes first (R5)
- Home, My declarations and a read-only view of each submitted declaration

**Holdings**
- My holdings: add a holding with the NSE company picker, mark it as sold, or upload many at once from the Excel template (checked on the server, with row-by-row errors)
- A holding or a "Yes" answer that touches a client raises a conflict automatically (R6, R7); a change after clearance asks for a re-check (R8)

**Conflicts**
- Conflict review screen: ask a question, add a recommendation, approve with safeguards, disqualify, or verify a divestment proof (R10 to R16)
- Nobody decides their own conflict: a partner's conflict goes to the Risk Partner (or the Managing Partner if the Risk Partner is conflicted)
- Divestment proof upload to private storage
- Conflict Register with Excel export, Conflicts awaiting me, and Overrides

**Audit Workspace**
- A mock Audit Workspace that opens only for people who are cleared on that engagement (R1 to R4), with a Risk Partner override that is logged
- Clearance API for other systems, protected by an API key created in Settings → Integrations (R36)

**Changes from Arya's review**
- The company list no longer shows which companies are audit clients; the match is checked only when the holding is saved
- Holdings cleared with safeguards are no longer counted as flagged on Home
- Messages fade away after 6 seconds; holdings and Conflict Register tables fit the screen

**Other**
- Demo firm now has the annual campaign (39 of 47 submitted) and engagement declarations behind every team screen
- 225 automated tests

---

How to publish this release on GitHub (after PR #2 is merged):
1. Open https://github.com/sivol3578-cmd/Nishpaksh/releases/new
2. Click "Choose a tag", type `Phase-3`, then click "Create new tag: Phase-3 on publish". Leave the target as `main`.
3. Release title: `Phase 3: declarations, conflicts and the Audit Workspace`
4. Paste everything above the line into the description box.
5. Click "Publish release".
