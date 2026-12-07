"""Convert MSME_Compliance_Reference.docx into help_article rows (SQL migration).

Usage: python3 scripts/import_help.py <reference.docx> <out.sql>
Splits on 'Heading 2' sections ("1. Purpose and summary" …), keeps paragraphs, bullet lists and tables
(as Markdown) in document order. Re-run after the reference is revised, then review the diff.
After go-live the Hub's help editor (help_save) is the master; this script is for the first load.
"""
import re, sys, datetime
import docx
from docx.table import Table
from docx.text.paragraph import Paragraph

# help keys used by the web app's context-help links, per section number
HELP_KEYS = {
    1: ["overview"],
    2: ["vendor.classification"],
    3: ["rate.multiplier", "rate.bank_rate", "interest.calc", "interest.run", "action.queue.interest", "due.date"],
    4: ["reports.43BH"],
    5: ["reports", "reports.MSME1", "reports.SEC22", "reports.AGEING"],
    6: ["reports.BRSR"],
    7: ["treds"],
    8: ["vendor.status", "vendor.sap_tag", "vendor.verify"],
    9: ["reports.review"],
    10: ["action.queue", "calendar", "reports.AC_PACK", "reports.INTEREST_REGISTER"],
    11: ["faq"],
    12: ["open.points"],
}
OPEN_POINT_SECTIONS = {7, 12}


def md_escape(s):
    return s.replace("|", "\\|").strip()


def table_md(t):
    rows = [[md_escape(c.text.replace("\n", " ")) for c in r.cells] for r in t.rows]
    if not rows:
        return ""
    w = max(len(r) for r in rows)
    rows = [r + [""] * (w - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * w]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def para_md(p):
    text = p.text.strip()
    if not text:
        return None
    st = p.style.name if p.style is not None else ""
    if st.startswith("List"):
        return "- " + text
    if st == "Code":
        return "```\n" + text + "\n```"
    # short lead-in lines become sub-headings
    if len(text) < 60 and not text.endswith(".") and ":" not in text and st == "Normal":
        return "### " + text
    return text


def iter_blocks(doc):
    for child in doc.element.body.iterchildren():
        tag = child.tag.split("}")[-1]
        if tag == "p":
            yield Paragraph(child, doc)
        elif tag == "tbl":
            yield Table(child, doc)


def main(src, dst):
    doc = docx.Document(src)
    sections, cur = [], None
    for b in iter_blocks(doc):
        if isinstance(b, Paragraph) and b.style is not None and b.style.name == "Heading 2":
            m = re.match(r"\s*(\d+)\.\s*(.+)", b.text)
            cur = {"no": int(m.group(1)), "title": m.group(2).strip(), "parts": []}
            sections.append(cur)
            continue
        if cur is None:
            continue
        if isinstance(b, Table):
            cur["parts"].append(table_md(b))
        else:
            md = para_md(b)
            if md:
                cur["parts"].append(md)

    def q(s):
        return "'" + s.replace("'", "''") + "'"

    today = datetime.date.today().isoformat()
    lines = ["-- MSME Compliance Hub · help content generated from MSME_Compliance_Reference.docx",
             f"-- generated {today} by scripts/import_help.py; existing articles are not overwritten", ""]
    for s in sections:
        body, prev_list = [], False
        for part in s["parts"]:
            is_list = part.startswith("- ")
            if body and not (is_list and prev_list):
                body.append("")
            body.append(part)
            prev_list = is_list
        body.append("")
        body.append("_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the "
                    "statutory auditors, tax advisors and the Company Secretary._")
        keys = HELP_KEYS.get(s["no"], [])
        lines.append(
            "insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ("
            f"{q('s' + str(s['no']))}, {s['no']}, {q(s['title'])}, {q(chr(10).join(body))}, "
            f"array[{', '.join(q(k.split('.')[0]) for k in keys) or ''}]::text[], "
            f"array[{', '.join(q(k) for k in keys)}]::text[], date '2026-11-29', "
            f"{'true' if s['no'] in OPEN_POINT_SECTIONS else 'false'}) on conflict (id) do nothing;")
    lines.append(GLOSSARY)
    open(dst, "w", encoding="utf-8").write("\n".join(lines) + "\n")
    print(f"{len(sections)} sections written to {dst}")


GLOSSARY = r"""insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on) values ('glossary', 13, 'Glossary and how the Hub calculates', $md$
### Terms
- **MSE** – micro or small enterprise with a manufacturing/services Udyam registration; the only suppliers protected by MSMED Act Sec 15–16.
- **MED-PROTECTED** – an enterprise that moved up from micro/small to medium; keeps MSE benefits for 3 years from 1 April of the year of the move.
- **TRADER-PSL** – trader registered on Udyam for priority-sector lending only; outside Sec 15–16.
- **UNVERIFIED** – Udyam number known only from the SAP tag (MSME01/02/03), not yet verified on the portal. Treated as in scope when the tag says micro or small.
- **Acceptance date** – delivery/service date; if a written objection is raised within 15 days, the date the defect is removed.
- **Appointed day** – acceptance date + agreed credit days (15 if none agreed, never more than 45). Interest runs from the next day.
- **Bank rate** – the RBI Marginal Standing Facility rate (repo + 0.25%). MSME interest = 3 × bank rate.
- **Monthly rests** – interest is added to the base each month and itself earns interest after that.

### How the Hub calculates interest
1. For each day of delay the Hub takes the bank rate in force that day from the approved rate master.
2. Interest for the month accrues on the unpaid principal plus interest added at earlier rests.
3. At each monthly rest the month's interest is added to the base.
4. Part months: setting *part_month_basis*. CALENDAR (default) rests on the monthly anniversary of the appointed day and pro-rates by days in that month; DAYS_30 rests every 30 days and pro-rates by 30 (this is the method used in the FAQ examples of the reference).
5. Part payments reduce the principal from the day after payment.

### Data sources
Vendor IDs (SAP BUT0ID), Udyam verification batch, open items, acceptance (GRN/QC), payments, purchases and interest paid are loaded from SAP or Excel under **Data uploads**.
$md$, array['glossary','interest'], array['glossary','interest.method','due.date'], date '2026-11-29') on conflict (id) do nothing;"""

if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
