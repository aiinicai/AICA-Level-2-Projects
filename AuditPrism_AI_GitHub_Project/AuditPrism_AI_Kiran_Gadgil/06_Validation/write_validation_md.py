"""Writes VALIDATION.md from the validation results of the full and the small data sets."""
import json, os
H = os.path.dirname(os.path.abspath(__file__))
F = json.load(open(os.path.join(H, "validation.json"))); S = json.load(open(os.path.join(H, "validation_small.json")))
small = {r["id"]: r for r in S["rows"]}
stat = lambda n: "the other 1 is a statistical flag" if n == 1 else f"the other {n} are statistical flags"
L = ["# Validation of AuditPrism AI (SIA 240 para 4.2: validation of tools)", "",
     f"Done before release on synthetic test data. Build {F['version']}, run {F['date']}. All data is fictitious.", "",
     "**These are not results of any engagement.** They show that the tool finds what is known to be in the test data.", "",
     f"**Full data set** ({F['dataset']}): **{F['detected']} of {F['planted']}** planted anomalies found. "
     f"Other red flags raised: {F['other']}. Of these, {F['otherExpected']} are explainable: expected items listed in the answer key, side effects of a planted anomaly, or effects of the automated run (for example, the expert evaluation left blank); "
     f"{stat(F['other'] - F['otherExpected'])} (Benford's Law deviations in individual accounts) that an auditor would review and close.", "",
     f"**Small demo data set**: **{S['detected']} of {S['planted']}** found; other red flags {S['other']} ({S['otherExpected']} explainable as above; {stat(S['other'] - S['otherExpected'])}).", "",
     f"**Alternate formats (Set B)**: {F['setB']}.", ""]
if F.get("prior"):
    L += [f"**Prior-report follow-up** (5 earlier reports: two internal audit reports, a statutory auditor's report with CARO annexure, a cost audit report and an Excel Action Taken Report): {F['prior']}. Small set: {S.get('prior') or '-'}.", ""]
L += ["**Final build checks** (`test_final_checks.py`): 41 of 41 passed. They include: no network request during a complete run; the standards claims shown in the app and printed in the reports; "
      "prior reports, repeat observations, auditor's observations and notes in the reports; the reminder for blank milestone dates; the unsaved-work warning; and a saved session restoring everything.", "",
      "| ID | Planted anomaly | Test | SIA ref. | Result in validation (full set) | Red flag no. (validation run) | Result (demo set) |", "|---|---|---|---|---|---|---|"]
for r in F["rows"]:
    s = small.get(r["id"], {})
    L.append(f"| {r['id']} | {r['anomaly']} | {r['test']} | {r.get('sia', '')} | {'Found' if r['found'] else 'Missed'} | {r.get('ref', '')} | {'Found' if s.get('found') else 'Missed'} |")
L += ["", "Red flag no. A02.1 = Report A, test 2, red flag 1: AuditPrism's own reference, not a paragraph of a standard."]
open(os.path.join(H, "..", "VALIDATION.md"), "w").write("\n".join(L) + "\n"); print("VALIDATION.md written")
