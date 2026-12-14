"""Regenerates the questionnaire template and the fictional sample files."""
from mrl.questionnaire import create_template, read_questionnaire
from mrl.builder import Engagement, build_plan, render
from mrl.library import CARO_CLAUSES

create_template("templates/CARO_2020_Questionnaire_Template.docx")

na = {"3(i)(a)(B)", "3(vi)", "3(ix)(e)", "3(ix)(f)", "3(xii)(a)", "3(xii)(b)", "3(xii)(c)",
      "3(iii)(c)", "3(iii)(d)", "3(iii)(e)", "3(iii)(f)"}
filled = {c: ("Not applicable" if c in na else "Agreed", "", "Discussed with CFO") for c, *_ in CARO_CLAUSES}
filled["3(i)(c)"] = ("Exception", "Freehold land at Hosur, gross carrying value Rs 1.20 crore, held in the name of "
                     "the former promoter Mr A. Example since 2015; transfer pending registration.", "Title deed file")
filled["3(vii)(b)"] = ("Exception", "Income tax demand of Rs 18.40 lakh for AY 2022-23 not deposited; appeal pending "
                       "before CIT(A).", "Tax litigation register")
filled["3(xxi)"] = ("", "", "")
create_template("samples/Sample_Filled_CARO_Questionnaire_FICTIONAL.docx", filled)

ans = read_questionnaire("samples/Sample_Filled_CARO_Questionnaire_FICTIONAL.docx")
eng = Engagement(company="Sunrise Widgets Private Limited (fictional)", company_type="Private company",
                 framework="Ind AS", board_date="20 May 2026", letter_date="20 May 2026",
                 has_audit_committee=False, caro_applies=True, ifc_applies=True, has_uncorrected=True,
                 specific_matters=["Insurance claim of Rs 9 lakh for fire at the warehouse is recognised as receivable"])
sections, log = build_plan(eng, ans, api_key=None)
open("samples/Sample_MRL_REVIEW_copy.docx", "wb").write(render(eng, sections, True))
open("samples/Sample_MRL_CLEAN_copy.docx", "wb").write(render(eng, sections, False))
print("\n".join(log))
