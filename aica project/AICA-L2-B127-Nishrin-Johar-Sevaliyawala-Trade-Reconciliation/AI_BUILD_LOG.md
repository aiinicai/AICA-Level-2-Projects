# AI Build Log

How AI was used to build this project, and how the result was checked.
This is a summary of the working pattern, not a verbatim transcript.

**Participant:** Nishrin Johar Sevaliyawala | **Batch:** AICA L2 B127 | **Membership no.:** 140060
**AI assistant used:** Claude (Anthropic)

## Division of work

| The participant | The AI assistant |
|---|---|
| Chose the topic and scope: trade reconciliation at an asset manager trading across the GCC | Proposed the architecture: four reconciliations, a matching order, a configuration file |
| Decided: all seven GCC exchanges, Python, synthetic data, a generic firm name | Wrote the Python code, the data generator, the reports and the tests |
| Supplied the operational knowledge (what a break is, why calendars and fills matter, who owns what) | Drafted the report, SOP and presentation text for review |
| Reviewed every design choice and the output; decided what counts as a break | Fixed bugs found by running the code |

## Build steps

1. **Scoping.** Reviewed the capstone requirements and the submission form: project title and description, a video showing the presenter and the technical content, a GitHub project, and a declaration of original work. Agreed the scope above.
2. **Design.** Agreed four reconciliations (trade vs broker, trade vs custodian, positions, cash). Agreed that position and cash breaks are raised only for differences that no trade explains, so one error is not reported four times.
3. **Synthetic data with an answer key.** A generator creates a fictional week of trading, then deliberately corrupts the broker and custodian files and records every corruption in `ground_truth_injected_breaks.csv`. This lets accuracy be measured.
4. **Engine.** Wrote matching (reference, then key, then leftovers), split-fill aggregation at VWAP, duplicate detection by reference and fill number, and break classification with USD value, ageing, severity, owner and SLA.
5. **First run against the answer key.** The engine found 182 of 189 injected errors. Review of the gaps found two causes, neither a matching error:
   - Duplicate confirmations were keyed by the broker's own reference instead of our trade ID, so they did not line up with the answer key. Fixed in the engine.
   - Some injected amount differences were smaller than the USD 1 tolerance, so correctly ignored. Fixed in the generator by making injected differences larger than the tolerance.
6. **Second run.** 189 of 189 found, 0 false alarms.
7. **Tests.** Automated tests were added (now 18, including one per daily sample folder) (answer key, false alarms, split fills, tolerance, pending-not-due, calendars, field completeness, severity rules, input validation). One test initially failed because of a wrong date in the test itself (settlement-day arithmetic). The test was corrected after checking the calendar by hand.
8. **Dashboard and reports.** Reviewed the first dashboard image, found clipped labels and overlapping text, and fixed the layout.
9. **Documents.** Report, SOP and presentation drafted by the AI from the real results in `output/summary.json`, then reviewed by the participant.

## What was checked by the participant

- Market calendars: UAE (ADX, DFM) weekend is Saturday-Sunday; Saudi, Kuwait, Qatar, Bahrain and Oman weekend is Friday-Saturday. Settlement is T+2 business days using each market's own calendar. The Oman holiday on 18 November is illustrative.
- Break classification order, tolerances (1 bp price, USD 1 amount and fee) and severity thresholds (USD 25,000 and 250,000).
- That pending trades not yet due are timing items, not breaks.
- That the benefit estimate (about 21 hours manual effort) is an illustrative assumption: 640 trades at about two minutes each.

## Why the AI-written code can be trusted

Not because the AI said it works. The tool is graded against an answer key it never sees, the tests run automatically, and every rule is in `config/config.json` where a human can read and change it.

## Limits

The AI's output was only as good as the checks. Synthetic data is cleaner than real broker files, so a mapping layer and further testing are needed before production use.
