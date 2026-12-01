# Showcase video guide (about 5 minutes, camera on)

| Time | Show | Say (in your own words) |
|---|---|---|
| 0:00 | Your face | Name, batch, the audit problem |
| 0:40 | App, sample data | Fictional ledger; no client data used |
| 1:10 | Column mapping, side panel | Works with different exports; thresholds are adjustable |
| 1:40 | Run, headline figures | 3,020 entries tested; why two totals differ (planted unbalanced entries) |
| 2:10 | Flagged entries, open the suspense entry dated 31-Mar | Walk through each reason and the score |
| 3:00 | Tests tab | "Not run" is different from "no exceptions" |
| 3:20 | Benford and Completeness tabs | What they can and cannot show |
| 3:50 | Excel working paper | Conclusions, sample, SHA-256, settings |
| 4:30 | Summary tab | Written by fixed rules; the AI element is the machine-learning test; data stays local |
| 4:50 | Close | Limitations and next step |

## Be ready to explain
- **Why rules first, AI second?** Rules are traceable; the model only points to unusual items.
- **What is Isolation Forest?** It isolates records by random splits; unusual ones need fewer splits.
- **What is a robust z-score?** Distance from the median measured in median absolute deviations,
  so extreme values do not distort the yardstick.
- **Does a flag mean fraud?** No. It is a lead for follow-up.
- **How do you know it works?** Planted exceptions in the sample data, checked by automated tests.
