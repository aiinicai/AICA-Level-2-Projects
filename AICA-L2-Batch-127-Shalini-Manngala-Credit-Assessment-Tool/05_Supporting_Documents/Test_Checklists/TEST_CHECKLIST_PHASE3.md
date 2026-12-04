# Phase 3 final review (about 5 minutes)

The update installs, runs all automatic tests, loads the sample data and starts the app by itself.
**Expected: **233 passed**.**
Log in, then check only these:

1. **Dashboard** - now 8 cards, a customer overview with each customer's grade and limit, and small industry and grade tables. Tell me anything that still looks wrong (screenshot of the whole window please).
1b. **Drill-down:** double-click the card "Final credit assessments", then double-click a row in the list - the assessment should open. Also try the "B" row in the grade table and a customer row in the overview.
2. **Credit Assessment** page (left menu). The "Show" box starts on **All customers** and lists 3 assessments:
   - Al Noor Trading - Final, grade **B -> C** (downgraded by red flags), recommended **33,000**, decision "Approve reduced limit".
   - Gulf Steel - Draft, grade A (B if you changed ratings earlier).
   - Sunrise Contracting - Final, grade **E**, recommended **0**, decision Decline.
3. Open **Al Noor** - look through the 5 tabs (Scorecard, Exposure, Red flags, Results, Decision). Everything is read-only because it is Final.
4. Open **Gulf Steel** (Draft). On the Scorecard tab change one rating, look at the Results tab - scores should change. Click **Save draft**.
5. On Gulf Steel, click **Finalise** - the program should immediately list what is missing (scorecard incomplete / decision needed) without asking you to confirm. That is correct.
6. Read `docs\SCORING_METHOD.md` and tell me any weight, threshold or percentage you want different.

Reply with "OK" or list what looks wrong (a screenshot is enough).
