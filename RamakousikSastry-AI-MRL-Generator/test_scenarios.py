"""Runs the test scenarios reported in TEST_RESULTS.md. Gemini is replaced by a stub so tests run offline."""
import io
from docx import Document
from mrl import ai_helper, builder
from mrl.builder import Engagement, build_plan, render, flagged_summary
from mrl.questionnaire import read_questionnaire, create_template, QuestionnaireError
from mrl.library import CARO_CLAUSES

results = []
def check(name, cond):
    results.append((name, "PASS" if cond else "FAIL")); print(("PASS" if cond else "FAIL"), "-", name)

def texts(sections): return {it.label: it.text for _, its in sections for it in its}
def has_comments(b): return any("comments" in n for n in __import__("zipfile").ZipFile(io.BytesIO(b)).namelist())

# T1 statutory audit, no CARO/IFC
e = Engagement(company="T1 Ltd"); s, _ = build_plan(e, None)
check("T1 Statutory audit: 6 sections, no flags", len(s) == 6 and not flagged_summary(s))

# T2 CARO without questionnaire -> all CARO green
e = Engagement(company="T2 Ltd", caro_applies=True); s, _ = build_plan(e, None)
caro = s[6][1]
check("T2 CARO without questionnaire: every CARO para flagged green", all(i.flag == "noq" for i in caro))
check("T2 CARO excludes 3(xi)(b), 3(xiv)(b), 3(xviii), 3(xxi)",
      not any(x in i.label for i in caro for x in ["3(xi)(b)", "3(xiv)(b)", "3(xviii)", "3(xxi)"]))

# T3 filled questionnaire with exceptions, no API key -> pink
s, log = build_plan(Engagement(company="T3", caro_applies=True),
                    read_questionnaire("samples/Sample_Filled_CARO_Questionnaire_FICTIONAL.docx"), None)
fl = [f for _, f, _ in flagged_summary(s)]
check("T3 Exceptions without AI key: 2 pink items, no crash", fl.count("manual") == 2)
check("T3 Not applicable: separate line per sub-clause (3(iii)(c) to (f))",
      sum(1 for t in texts(s).values() if t == "The Company has not granted any loans or advances in the nature of loans.") == 4)

# T4 AI stubbed -> yellow + comments in review, none in clean
ai_helper.generate = lambda k, p, m=None: "We confirm the stubbed AI representation."
builder.ai_helper.generate = ai_helper.generate
e = Engagement(company="T4", caro_applies=True, specific_matters=["Pending GST demand"])
s, _ = build_plan(e, read_questionnaire("samples/Sample_Filled_CARO_Questionnaire_FICTIONAL.docx"), "key")
check("T4 AI output: 3 yellow items (2 CARO exceptions + 1 specific matter)",
      [f for _, f, _ in flagged_summary(s)].count("ai") == 3)
rev, cln = render(e, s, True), render(e, s, False)
check("T4 Review copy has Word comments; clean copy has none", has_comments(rev) and not has_comments(cln))

# T5 limited review
e = Engagement(company="T5", engagement="Limited review", period_label="quarter", caro_applies=True,
               ifc_applies=True, has_uncorrected=True)
s, _ = build_plan(e, None); t = texts(s); body = "\n".join(p.text for p in Document(io.BytesIO(render(e, s))).paragraphs)
check("T5 Limited review: no CARO/IFC sections", len(s) == 6)
check("T5 Limited review wording switched (2.2, 2.3, 2.4, 4.3, 6.4)",
      "purpose of the review" in t["2.2"] and "evidence for your review" in t["2.3"] and "during the period" in t["2.4"]
      and "during the period" in t["4.3"] and "communicated to us by you" in t["6.4"])
check("T5 Limited review: no annexure, mentions SRE 2410", "Annexure" not in body and "SRE 2410" in body)

# T6 AS framework + consolidated
e = Engagement(company="T6", framework="AS", statements="Consolidated", caro_applies=True)
s, _ = build_plan(e, None); t = texts(s)
check("T6 AS framework references (AS 18, AS 4, AS 29)", "AS 18" in t["4.2"] and "AS 4" in t["5.1"] and "AS 29" in t["5.2"])
check("T6 Consolidated: CARO has only 3(xxi)", len(s[6][1]) == 1 and "3(xxi)" in s[6][1][0].label)

# T7 tampered questionnaire rejected
d = Document("templates/CARO_2020_Questionnaire_Template.docx"); t0 = d.tables[0]; t0._tbl.remove(t0.rows[5]._tr)
b = io.BytesIO(); d.save(b); b.seek(0)
try: read_questionnaire(b); ok = False
except QuestionnaireError: ok = True
check("T7 Questionnaire with a deleted row is rejected", ok)

# T8 invalid response / exception without details rejected
f = {c: ("Agreed", "", "") for c, *_ in CARO_CLAUSES}; f["3(v)"] = ("Maybe", "", ""); f["3(vi)"] = ("Exception", "", "")
create_template("_t.docx", f)
try: read_questionnaire("_t.docx"); ok = False
except QuestionnaireError as ex: ok = "3(v)" in str(ex) and "3(vi)" in str(ex)
__import__("os").remove("_t.docx")
check("T8 Invalid response and Exception without details are both reported", ok)

print(f"\n{sum(r=='PASS' for _, r in results)} of {len(results)} passed")
