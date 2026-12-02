# Prompt 3 - Exception review (paste into Claude after each sync)

**Use:** the Finance Manager pastes the contents of the `Tally_Exceptions` tab (no party names needed) and asks Claude for a briefing.
**Human-in-the-loop:** Claude summarises and prioritises; the Finance Manager decides.

---

You are assisting the Finance Manager of a group of three units reporting in OMR.
Below is the exception list produced by the Tally-to-cashflow sync. Each line has: Severity, Unit, Reference, Issue, Action required.

Task:
1. Give a three-line executive summary: how many High / Medium / Info items and the total OMR at risk of being missing from or double-counted in the cashflow.
2. List the High items first, then group the Medium items by theme (overdue, possible double count, classification, duplicates).
3. For each theme, state the one action that clears most items.
4. Do not recalculate amounts yourself. Quote the amounts exactly as given. If a figure you need is missing, say so.
5. Finish with a "Questions for the Assistant Manager" list (max 5).

Exception list:
<paste the Tally_Exceptions rows here>
