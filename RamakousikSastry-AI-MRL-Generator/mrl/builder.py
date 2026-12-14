"""Builds the MRL content once, then renders a review copy and a clean copy (.docx)."""
import io
from dataclasses import dataclass, field

from docx import Document
from docx.enum.text import WD_COLOR_INDEX, WD_ALIGN_PARAGRAPH
from docx.shared import Pt, Cm

from . import library as L
from . import ai_helper

AUTHOR, INITIALS = "MRL Generator", "MRL"
HIGHLIGHT = {"ai": WD_COLOR_INDEX.YELLOW,          # wording drafted by AI
             "manual": WD_COLOR_INDEX.PINK,         # exception inserted as given, wording to be finalised
             "noq": WD_COLOR_INDEX.BRIGHT_GREEN}    # CARO drafted without questionnaire


@dataclass
class Engagement:
    company: str
    company_type: str = "Unlisted public company"
    business: str = ""
    framework: str = "Ind AS"            # "Ind AS" or "AS"
    engagement: str = "Statutory audit"  # or "Limited review"
    statements: str = "Standalone"       # or "Consolidated"
    period_end: str = "31 March 2026"
    period_label: str = "year"           # "year" / "quarter" / "half-year"
    board_date: str = "[date]"
    letter_date: str = "[date]"
    auditor: str = "[Name of the Audit Firm]"
    auditor_city: str = "[City]"
    has_audit_committee: bool = True
    caro_applies: bool = False
    ifc_applies: bool = False
    has_uncorrected: bool = False
    specific_matters: list = field(default_factory=list)


@dataclass
class Item:
    label: str
    text: str
    flag: str = None        # None / "ai" / "manual" / "noq"
    comment: str = ""


def _fmt(text, eng):
    refs = L.FRAMEWORK_REFS[eng.framework]
    committee = "the Audit Committee and/or the Board" if eng.has_audit_committee else "the Board"
    return text.format(board_date=eng.board_date, year_end=eng.period_end, committee=committee, **refs)


def build_plan(eng, caro_answers=None, api_key=None, model=ai_helper.DEFAULT_MODEL, log=None):
    """Return (sections, notes). sections = list of (heading, [Item]). AI is called here only once."""
    log = log if log is not None else []
    sections = []
    limited = eng.engagement == "Limited review"

    base = list(L.SECTIONS)
    if limited:
        base[0] = L.LIMITED_REVIEW_SECTION
    for s_no, (heading, paras) in enumerate(base, start=1):
        items = []
        for p_no, p in enumerate(paras, start=1):
            if p == "UNCORRECTED_MISSTATEMENTS":
                if limited:
                    p = L.UNCORRECTED_WITH_REVIEW if eng.has_uncorrected else L.UNCORRECTED_NONE_REVIEW
                else:
                    p = L.UNCORRECTED_WITH if eng.has_uncorrected else L.UNCORRECTED_NONE
            if limited:
                for old_t, new_t in L.LIMITED_REVIEW_SWAPS.get((s_no, p_no), []):
                    assert old_t in p, f"Limited review swap not found in {s_no}.{p_no}"
                    p = p.replace(old_t, new_t)
            items.append(Item(f"{s_no}.{p_no}", _fmt(p, eng)))
        sections.append((heading, items))

    # ---- CARO (statutory audit only) ----
    if eng.caro_applies and not limited:
        items = []
        clauses = [L.CARO_CONSOLIDATED] if eng.statements == "Consolidated" else L.CARO_CLAUSES
        n = len(sections) + 1
        for i, (clause, _h, std, na) in enumerate(clauses, start=1):
            label = f"{n}.{i} [CARO {clause}]"
            if caro_answers is None:
                text = na if clause in L.DEFAULT_NA_WITHOUT_QUESTIONNAIRE and na else std
                items.append(Item(label, text, "noq",
                    "Drafted without a CARO questionnaire. Standard no-exception wording used. "
                    "Confirm with management before issue."))
                continue
            ans = caro_answers.get(clause, {"response": "", "details": ""})
            resp = ans["response"]
            if resp == "Not applicable":
                items.append(Item(label, na or std))
            elif resp == "Exception":
                details = ans["details"]
                try:
                    text = ai_helper.generate(api_key, ai_helper.caro_exception_prompt(clause, std, details), model)
                    items.append(Item(label, text, "ai",
                        f"AI-generated from questionnaire exception: \"{details}\". "
                        "Verify wording, amounts and applicability."))
                except ai_helper.AIError as exc:
                    log.append(f"{clause}: AI not used ({exc}). Exception inserted as given.")
                    items.append(Item(label, f"{std} [Exception reported by management: {details}]", "manual",
                        "Exception taken from the questionnaire without AI drafting. "
                        "Reword the representation to reflect the exception."))
            elif resp == "Agreed":
                items.append(Item(label, std))
            else:  # blank answer
                items.append(Item(label, std, "noq",
                    "No response recorded in the questionnaire for this clause. Standard wording used. "
                    "Confirm with management before issue."))
        sections.append(("Matters relating to the Companies (Auditor's Report) Order, 2020", items))

    # ---- IFC (statutory audit only) ----
    if eng.ifc_applies and not limited:
        n = len(sections) + 1
        heading, paras = L.IFC_SECTION
        sections.append((heading, [Item(f"{n}.{i}", _fmt(p, eng)) for i, p in enumerate(paras, 1)]))

    # ---- Specific matters (AI) ----
    matters = [m.strip() for m in eng.specific_matters if m.strip()]
    if matters:
        n = len(sections) + 1
        items = []
        for i, m in enumerate(matters, start=1):
            try:
                text = ai_helper.generate(api_key, ai_helper.specific_matter_prompt(eng.company, m), model)
                items.append(Item(f"{n}.{i}", text, "ai",
                    f"AI-generated based on input: \"{m}\". Verify wording and applicability."))
            except ai_helper.AIError as exc:
                log.append(f"Specific matter '{m}': AI not used ({exc}).")
                items.append(Item(f"{n}.{i}", f"[Representation to be drafted for: {m}]", "manual",
                    "AI was not available. Draft this representation manually."))
        sections.append(("Other specific representations", items))
    return sections, log


def _intro(eng):
    if eng.engagement == "Limited review":
        return (f"This representation letter is provided in connection with your review of the Statement of "
                f"unaudited {eng.statements.lower()} financial results of {eng.company} (\"the Company\") for the "
                f"{eng.period_label} ended {eng.period_end} (\"the Statement\"), being submitted by the Company "
                f"under Regulation 33 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015, "
                f"as amended, for the purpose of issuing a limited review report in accordance with SRE 2410.")
    return (f"This representation letter is provided in connection with your audit of the {eng.statements.lower()} "
            f"financial statements of {eng.company} (\"the Company\") for the year ended {eng.period_end}, for the "
            f"purpose of expressing an opinion as to whether the financial statements give a true and fair view in "
            f"accordance with the {L.FRAMEWORK_REFS[eng.framework]['framework']} and the Companies Act, 2013.")


def render(eng, sections, review=True):
    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21.0), Cm(29.7)
    for m in ("left_margin", "right_margin"):
        setattr(sec, m, Cm(2.5))
    st = doc.styles["Normal"]
    st.font.name, st.font.size = "Calibri", Pt(11)
    st.paragraph_format.space_after = Pt(6)

    doc.add_paragraph().add_run("[On the letterhead of the Company]").italic = True
    doc.add_paragraph(f"Date: {eng.letter_date}")
    to = doc.add_paragraph()
    to.add_run(f"To\n{eng.auditor}\nChartered Accountants\n{eng.auditor_city}")
    doc.add_paragraph("Dear Sirs,")
    subj = "Limited review" if eng.engagement == "Limited review" else "Audit"
    r = doc.add_paragraph().add_run(f"Sub: {subj} of {eng.company} for the {eng.period_label} ended {eng.period_end}")
    r.bold = True
    doc.add_paragraph(_intro(eng)).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    doc.add_paragraph("We confirm, to the best of our knowledge and belief, having made such inquiries as we "
                      "considered necessary for the purpose of appropriately informing ourselves, that:"
                      ).alignment = WD_ALIGN_PARAGRAPH.JUSTIFY

    for s_no, (heading, items) in enumerate(sections, start=1):
        h = doc.add_paragraph().add_run(f"{s_no}. {heading}")
        h.bold = True
        for it in items:
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            p.paragraph_format.left_indent = Cm(1.0)
            p.paragraph_format.first_line_indent = Cm(-1.0) if len(it.label) < 6 else None
            p.add_run(f"{it.label}\t" if len(it.label) < 6 else f"{it.label} ").bold = len(it.label) >= 6
            run = p.add_run(it.text)
            if review and it.flag:
                run.font.highlight_color = HIGHLIGHT[it.flag]
                doc.add_comment(run, text=it.comment, author=AUTHOR, initials=INITIALS)

    doc.add_paragraph("Yours faithfully,")
    doc.add_paragraph(f"For and on behalf of {eng.company}")
    t = doc.add_table(rows=1, cols=2)
    t.rows[0].cells[0].text = "\n\n\n______________________\nManaging Director / Chief Executive Officer"
    t.rows[0].cells[1].text = "\n\n\n______________________\nChief Financial Officer"

    if eng.has_uncorrected and eng.engagement != "Limited review":
        doc.add_page_break()
        doc.add_paragraph().add_run("Annexure: Summary of Uncorrected Misstatements").bold = True
        cols = ["S. No.", "Particulars", "Effect on profit before tax (₹)",
                "Effect on assets (₹)", "Effect on liabilities / equity (₹)"]
        at = doc.add_table(rows=4, cols=len(cols))
        at.style = "Table Grid"
        for i, c in enumerate(cols):
            at.rows[0].cells[i].text = c
        at.rows[3].cells[1].text = "Total"

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def flagged_summary(sections):
    return [(it.label, it.flag, it.text) for _, items in sections for it in items if it.flag]
