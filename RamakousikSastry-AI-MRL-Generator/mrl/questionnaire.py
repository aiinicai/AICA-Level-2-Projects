"""Create and read the Word CARO 2020 questionnaire.

Layout (do not add, delete or merge rows or columns):
  Clause | Representation to be confirmed by management | Management response | Details / exceptions | Reference
Management response must be one of: Agreed, Exception, Not applicable.
"""
from docx import Document
from docx.shared import Pt, Cm
from docx.enum.section import WD_ORIENT

from .library import CARO_CLAUSES, CARO_CONSOLIDATED

HEADERS = ["Clause", "Representation to be confirmed by management",
           "Management response", "Details / exceptions", "Reference"]
VALID = {"agreed": "Agreed", "exception": "Exception",
         "not applicable": "Not applicable", "na": "Not applicable", "n/a": "Not applicable"}


class QuestionnaireError(Exception):
    pass


def create_template(path, filled=None):
    """filled: optional dict clause -> (response, details, reference) for sample files."""
    filled = filled or {}
    doc = Document()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
        setattr(sec, m, Cm(1.5))
    doc.styles["Normal"].font.name = "Calibri"
    doc.styles["Normal"].font.size = Pt(10)

    doc.add_heading("CARO 2020 Questionnaire for Management Representations", level=1)
    doc.add_paragraph("Company: ____________________    Financial year ended: ____________    "
                      "Filled by (audit team): ____________    Responses given by (management): ____________")
    doc.add_paragraph("Instructions: Discuss each representation with management. In 'Management response' enter "
                      "exactly one of: Agreed, Exception, Not applicable. For every Exception, enter the facts "
                      "(amounts, parties, dates) in 'Details / exceptions'. Do not add, delete or merge rows or columns. "
                      "Clause 3(xxi) is answered only for consolidated financial statements.")

    rows = list(CARO_CLAUSES) + [CARO_CONSOLIDATED]
    table = doc.add_table(rows=1, cols=len(HEADERS))
    table.style = "Table Grid"
    for i, h in enumerate(HEADERS):
        cell = table.rows[0].cells[i]
        cell.text = h
        cell.paragraphs[0].runs[0].bold = True
    for clause, _, std, _ in rows:
        r = table.add_row().cells
        resp, det, ref = filled.get(clause, ("", "", ""))
        r[0].text, r[1].text, r[2].text, r[3].text, r[4].text = clause, std, resp, det, ref
    widths = [Cm(2.3), Cm(11.5), Cm(3.0), Cm(6.5), Cm(3.4)]
    for row in table.rows:
        for i, w in enumerate(widths):
            row.cells[i].width = w
    doc.save(path)


def read_questionnaire(file_like):
    """Return dict clause -> {'response', 'details', 'reference'}. Raises QuestionnaireError."""
    try:
        doc = Document(file_like)
    except Exception as exc:
        raise QuestionnaireError(f"The file could not be opened as a Word document ({exc}).")
    target = None
    for t in doc.tables:
        if [c.text.strip() for c in t.rows[0].cells] == HEADERS:
            target = t
            break
    if target is None:
        raise QuestionnaireError("The CARO table was not found or its header row was changed. "
                                 "Use the template provided with the app.")
    expected = [c[0] for c in CARO_CLAUSES] + [CARO_CONSOLIDATED[0]]
    found = [row.cells[0].text.strip() for row in target.rows[1:]]
    if found != expected:
        raise QuestionnaireError("Rows in the CARO table were added, deleted, merged or renumbered. "
                                 "Use the template provided with the app.")
    answers, problems = {}, []
    for row in target.rows[1:]:
        c = [x.text.strip() for x in row.cells]
        raw = c[2].lower().strip(" .")
        if not raw:
            resp = ""
        elif raw in VALID:
            resp = VALID[raw]
        else:
            problems.append(f"{c[0]}: response '{c[2]}' is not Agreed / Exception / Not applicable")
            continue
        if resp == "Exception" and not c[3]:
            problems.append(f"{c[0]}: marked Exception but 'Details / exceptions' is blank")
        answers[c[0]] = {"response": resp, "details": c[3], "reference": c[4]}
    if problems:
        raise QuestionnaireError("Please correct the questionnaire:\n- " + "\n- ".join(problems))
    return answers
