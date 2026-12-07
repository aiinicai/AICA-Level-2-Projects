#!/usr/bin/env python3
"""Guardrail checker for AI-drafted notice replies.

Usage: python3 check_draft.py draft_reply.json [--md out.md]

Checks (a human reviewer must still review every reply):
 1. All required fields are present and the status value is valid.
 2. Every amount or percentage in proposed_reply also appears in supporting_evidence.
 3. "enclosed" is used only when an annexure reference exists.
 4. Status "Information required" has a blank reply and at least one open item.
 5. Blank evidence means a blank reply.
"""
import json
import re
import sys

REQUIRED = [
    "notice_query_number", "original_query_wording", "notice_pdf_page_reference",
    "proposed_reply", "supporting_evidence", "annexure_reference",
    "open_items", "suggested_status",
]
STATUSES = {"Ready for review", "Partly supported", "Information required"}
NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def figures(text):
    """Amounts and percentages: numbers >= 100, or any decimal number."""
    out = set()
    for m in NUM.findall(text):
        m = m.rstrip(".,")
        try:
            val = float(m.replace(",", ""))
        except ValueError:
            continue
        if val >= 100 or "." in m:
            out.add(m)
    return out


def check(records):
    problems = []
    for r in records:
        q = r.get("notice_query_number", "?")
        for k in REQUIRED:
            if k not in r:
                problems.append(f"Q{q}: missing field '{k}'")
        if r.get("suggested_status") not in STATUSES:
            problems.append(f"Q{q}: invalid status '{r.get('suggested_status')}'")
        reply = r.get("proposed_reply", "")
        evidence = " ".join(r.get("supporting_evidence", []))
        for f in figures(reply):
            if f not in evidence:
                problems.append(f"Q{q}: figure '{f}' in reply not found in supporting_evidence")
        if "enclosed" in reply.lower() and not r.get("annexure_reference"):
            problems.append(f"Q{q}: reply says 'enclosed' but no annexure reference")
        if r.get("suggested_status") == "Information required":
            if reply.strip():
                problems.append(f"Q{q}: status 'Information required' but reply not blank")
            if not r.get("open_items"):
                problems.append(f"Q{q}: status 'Information required' but no open items")
        if reply.strip() and not r.get("supporting_evidence"):
            problems.append(f"Q{q}: reply drafted with no supporting evidence")
    return problems


def to_markdown(records):
    lines = ["# Draft Reply for Review (AI-assisted; not approved)\n"]
    for r in records:
        lines += [
            f"## Query {r['notice_query_number']} ({r['notice_pdf_page_reference']})",
            f"**Notice wording:** {r['original_query_wording']}\n",
            "**Proposed reply:**\n",
            r["proposed_reply"] or "_[Blank: insufficient evidence]_",
            "",
            "**Supporting evidence:**",
            *([f"- {e}" for e in r["supporting_evidence"]] or ["- None"]),
            "",
            f"**Annexure:** {r['annexure_reference'] or 'None'}",
            "",
            "**Open items:**",
            *([f"- {o}" for o in r["open_items"]] or ["- None"]),
            "",
            f"**Suggested status:** {r['suggested_status']}",
            "\n---\n",
        ]
    return "\n".join(lines)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    with open(sys.argv[1], encoding="utf-8") as fh:
        records = json.load(fh)
    problems = check(records)
    if "--md" in sys.argv:
        out = sys.argv[sys.argv.index("--md") + 1]
        with open(out, "w", encoding="utf-8") as fh:
            fh.write(to_markdown(records))
        print(f"Wrote {out}")
    if problems:
        print("CHECK FAILED:")
        for p in problems:
            print(" -", p)
        sys.exit(1)
    print(f"All checks passed for {len(records)} records. Reviewer approval still required.")


if __name__ == "__main__":
    main()
