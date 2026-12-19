"""Scores the tool against the answer key. Run:  python evaluate.py
Writes data/evaluation_report.csv and prints a summary for your capstone report."""
import pandas as pd

import checks

df = pd.read_csv("data/journal_entries.csv")
key = pd.read_csv("data/answer_key.csv")
res = checks.run_all(df)  # all flagged, not just top N

flag_by_test = {}
for f in res["flagged"]:
    for t in f["tests_failed"]:
        flag_by_test.setdefault(t, set()).add(f["entry_id"])
all_flagged = {f["entry_id"] for f in res["flagged"]}
planted = set(key.entry_id)

rows = []
for atype, g in key.groupby("anomaly_type"):
    ids = set(g.entry_id)
    caught = ids & flag_by_test.get(atype, set())
    flagged_by_this = flag_by_test.get(atype, set())
    # a flag by this test on an entry planted for a DIFFERENT error type is still a true exception
    # only if that entry was planted at all; otherwise it is a false positive
    fp = flagged_by_this - planted
    rows.append(dict(test=atype, planted=len(ids), caught=len(caught),
                     recall_pct=round(100 * len(caught) / len(ids), 1),
                     flagged=len(flagged_by_this), false_positives=len(fp),
                     precision_pct=round(100 * (len(flagged_by_this) - len(fp)) / max(len(flagged_by_this), 1), 1)))
out = pd.DataFrame(rows)
out.to_csv("data/evaluation_report.csv", index=False)
print(out.to_string(index=False))
tp = len(all_flagged & planted)
print(f"\nOVERALL: entries={res['total_entries']}, planted={len(planted)}, flagged={len(all_flagged)}, "
      f"true hits={tp}, recall={100*tp/len(planted):.1f}%, precision={100*tp/len(all_flagged):.1f}%")
print("\nBenford - vendors with most unusual first-digit pattern (advisory):")
for v in res["benford_vendors"]:
    print("  ", v)
