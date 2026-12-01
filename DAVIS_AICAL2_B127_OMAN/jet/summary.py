"""Rule-based written summary of the results. No AI service or internet is used."""
from __future__ import annotations

from .engine import Results


def build_summary(r: Results) -> str:
    counts = r.flagged["risk"].value_counts()
    s = r.ledger.stats
    performed = r.tests[r.tests["status"] == "Performed"]
    lines = ["Overall observations",
             f"{s['entries']:,} journal entries ({s['lines_tested']:,} lines) dated {s['first_date']} to "
             f"{s['last_date']} were tested using {len(performed)} test(s).",
             f"{len(r.flagged):,} entries were flagged: {counts.get('High', 0)} high, "
             f"{counts.get('Medium', 0)} medium and {counts.get('Low', 0)} low risk.", "",
             "Priority areas"]
    top = performed[performed["exceptions"] > 0].assign(impact=lambda d: d["weight"] * d["exceptions"])
    for t in top.sort_values(["weight", "exceptions"], ascending=False).head(6).itertuples():
        lines.append(f"- {t.test}: {int(t.exceptions)} exception(s). {t.rationale}")
    if top.empty:
        lines.append("- No exceptions were raised. Confirm the settings and completeness of the extract.")
    lines += ["", "Suggested follow-up",
              "- Obtain supporting documents and approvals for every high-risk entry.",
              "- Ask preparers for the business reason, and corroborate it independently.",
              "- Work through the Follow_up_Sample sheet and record a conclusion for each item.", "",
              "Limitations"]
    not_run = r.tests[r.tests["status"] != "Performed"]
    for t in not_run.itertuples():
        lines.append(f"- {t.test} was {t.status.lower()}: {t.note}")
    lines += [f"- Data: {w}" for w in r.ledger.warnings]
    lines.append("- Exceptions are indicators only and require professional judgement.")
    return "\n".join(lines)
