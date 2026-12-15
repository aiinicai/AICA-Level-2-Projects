"""PF Wage Ceiling (Rs 25,000) and Labour Code Wage Checker - Streamlit app.

Run on your own computer:  streamlit run app.py   (or double-click run_app.bat)
Everything is calculated locally. The AI assistant is OFF unless you switch it on,
and even then it only receives aggregate figures and masked text.
"""
from __future__ import annotations

import calendar
from datetime import date
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

from pfwage import note as notes
from pfwage import pf, rules
from pfwage.engine import FLAG_TEXT, Settings, analyse, results_frame
from pfwage.exports import docx_bytes, excel_bytes, template_bytes
from pfwage.loader import RegisterError, load_register
from pfwage.privacy import Pseudonymiser
from pfwage.wages import CATEGORIES, DEFAULT_COMPONENT_MAP, WAGES

APP_DIR = Path(__file__).resolve().parent
SAMPLES = {
    "sample_sep": ("Sample - September 2026 (split month)", "Salary_Register_Sep_2026.xlsx", date(2026, 9, 1)),
    "sample_oct": ("Sample - October 2026", "Salary_Register_Oct_2026.xlsx", date(2026, 10, 1)),
}
GOV_LINKS = [
    ("Ministry of Labour & Employment - FAQs on the Labour Codes", "https://labour.gov.in/en/faqs-labour-codes",
     "Wages definition, 50% rule, gratuity ceiling of Rs 20 lakh"),
    ("Ministry of Labour - FAQs on Labour Codes (PDF)", "https://labour.gov.in/sites/default/files/faqs_on_labour_codes.pdf", ""),
    ("S.O. 5109(E) dated 17-9-2026 - wage ceiling Rs 25,000 (PDF, as linked by TaxGuru)",
     "https://www.labour.gov.in/static/uploads/2026/09/2b0f1dbbd3769fc388416186ec145328.pdf",
     "If the link moves, search the notification number on egazette.gov.in"),
    ("Press Information Bureau release on the wage ceiling", "https://www.pib.gov.in/PressReleasePage.aspx?PRID=2314111", ""),
    ("EPFO - main website", "https://www.epfindia.gov.in/", "Circulars, schemes, FAQs"),
    ("EPFO - Employer unified portal (ECR filing)", "https://unifiedportal-emp.epfindia.gov.in/epfo/",
     "Wage-ceiling FAQs are published on the employer portal"),
    ("e-Gazette of India", "https://egazette.gov.in/", "Search S.O. 5109(E), G.S.R. 525(E), G.S.R. 890(E)"),
    ("ICAI ASB - FAQs on accounting implications of the New Labour Codes (PDF)",
     "https://resource.cdn.icai.org/90049asb-faq-nlc.pdf", "Gratuity increase = past service cost"),
    ("Shram Suvidha portal", "https://shramsuvidha.gov.in/", "Labour law registrations and returns"),
    ("ESIC", "https://www.esic.gov.in/", "Not covered by this tool"),
]

st.set_page_config(page_title="PF Wage Ceiling & Labour Code Checker", layout="wide")


# ---------- helpers ----------
def wage_months() -> list[date]:
    months, d = [], rules.FIRST_SUPPORTED_WAGE_MONTH
    while d <= date(2028, 3, 1):
        months.append(d)
        d = date(d.year + (d.month == 12), d.month % 12 + 1, 1)
    return months


def month_end(d: date) -> date:
    return d.replace(day=calendar.monthrange(d.year, d.month)[1])


def load_into_state(name: str, data: bytes, month: date | None = None) -> None:
    try:
        register = load_register(name, data)
    except RegisterError as exc:
        st.session_state.pop("register", None)
        st.session_state["load_error"] = str(exc)
        return
    st.session_state["register"] = register
    st.session_state["file_name"] = name
    st.session_state.pop("load_error", None)
    st.session_state.pop("ai_answer", None)
    st.session_state["pseudo"] = Pseudonymiser()
    st.session_state["component_table"] = pd.DataFrame(
        [{"Pay_Component": c,
          "Treatment": DEFAULT_COMPONENT_MAP.get(c, (WAGES, ""))[0],
          "Why": DEFAULT_COMPONENT_MAP.get(c, (WAGES, "Not a known column - treated as wages in full. Review."))[1]}
         for c in register.component_columns]
    )
    if month:
        st.session_state["wage_month"] = month
        st.session_state["valuation_date"] = month_end(month)


def theme_blue() -> str:
    theme = getattr(getattr(st, "context", None), "theme", None)
    return "#338ced" if getattr(theme, "type", "light") == "dark" else "#257de0"


def money(value) -> str:
    return notes.inr(value)


def tile(value) -> str:
    return notes.inr0(value)


# ---------- sidebar ----------
with st.sidebar:
    st.header("1. Salary register")
    upload = st.file_uploader("Upload .xlsx or .csv (max 5 MB)", type=["xlsx", "csv"])
    if upload is not None and upload.file_id != st.session_state.get("upload_id"):
        st.session_state["upload_id"] = upload.file_id
        load_into_state(upload.name, upload.getvalue())
    st.download_button("Download blank template (.xlsx)", template_bytes(), file_name="Salary_Register_Template.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", width="stretch")
    st.caption("Or try the synthetic data:")
    for key, (label, file_name, month) in SAMPLES.items():
        if st.button(label, key=key, width="stretch"):
            load_into_state(file_name, (APP_DIR / "sample_data" / file_name).read_bytes(), month)

    st.header("2. Settings")
    months = wage_months()
    st.session_state.setdefault("wage_month", date(2026, 10, 1))
    wage_month = st.selectbox("Wage month", months, key="wage_month", format_func=lambda d: d.strftime("%B %Y"))
    st.session_state.setdefault("valuation_date", month_end(wage_month))
    valuation = st.date_input("Gratuity valuation date", key="valuation_date", format="DD-MM-YYYY")
    rounding = st.radio(
        "Rounding", [pf.PAISE_MODE, pf.RUPEE_MODE], horizontal=True,
        format_func=lambda m: "Paise (EPFO FAQ examples)" if m == pf.PAISE_MODE else "Whole rupees (ECR)",
    )
    include_er_pf = st.toggle(
        "Count employer PF in the 50% test", value=False,
        help="Exclusion (c) covers employer PF, but whether it belongs in the test is not settled. Off by default.",
    )

    st.header("3. AI assistant")
    ai_mode = st.radio("AI", ["Off", "Local model", "Cloud API"], index=0,
                       help="Off: nothing leaves this computer. Local: a model running on this computer. "
                            "Cloud: masked aggregate figures go to the provider you choose.")
    st.caption("Runs on this computer. Use synthetic data for the capstone.")


st.title("PF Wage Ceiling & Labour Code Wage Checker")
st.caption(
    "Tests salary structures against the definition of wages in s.2(88) of the Code on Social Security, 2020, "
    "recomputes EPF / EPS / EDLI with the Rs 25,000 ceiling from 17 September 2026 (S.O. 5109(E)), "
    "estimates the gratuity impact and drafts a note for management. Review aid only - not a legal opinion."
)

if st.session_state.get("load_error"):
    st.error(st.session_state["load_error"])
register = st.session_state.get("register")
if register is None:
    st.info("Load a salary register from the sidebar, or click a sample to see the tool working.")
    with st.expander("What columns does the register need?"):
        st.markdown(
            "**Required:** Emp_ID, Employee_Name, Date_of_Joining, Employment_Type (Permanent / Fixed-Term), "
            "PF_Member (Y/N), EPS_Member (Y/N), Basic  \n"
            "**Optional:** Date_of_Birth, Higher_Wage_Contribution (Y/N), Paid_Days_P1 / Paid_Days_P2 "
            "(paid days before / from 17 Sep 2026), PAN, UAN, Mobile, Email, Department, Remarks  \n"
            "**Every other column is treated as a pay component** (e.g. DA, HRA, Conveyance, Special_Allowance, "
            "Overtime, Commission). Download a sample from the sidebar buttons and copy its layout."
        )
    st.stop()

if not register.ok:
    st.error("The register has problems. Fix these and upload again:")
    st.write(pd.DataFrame({"Problem": register.errors}))
    st.stop()
for warning in register.warnings:
    (st.info if warning.startswith(("Read sheet", "Headings recognised", "Left out")) else st.warning)(warning)

tabs = st.tabs(["Overview", "Pay components", "Employees", "Gratuity", "Management note", "Downloads", "Sources & portals"])

# ---------- Pay components (first, because it feeds the calculation) ----------
with tabs[1]:
    st.markdown(
        "Set how each pay column is treated. **WAGES** counts in full. **POOL** is an excluded item (a)-(i) "
        "that counts towards the 50% test. **TERMINAL** is gratuity / retrenchment pay, left out of the test. "
        "**IGNORE** is not remuneration. Special allowance is not in the exclusion list, so it is wages."
    )
    edited = st.data_editor(
        st.session_state["component_table"], hide_index=True, disabled=["Pay_Component", "Why"],
        column_config={"Treatment": st.column_config.SelectboxColumn(options=list(CATEGORIES), required=True)},
        key="component_editor",
    )
component_map = dict(zip(edited["Pay_Component"], edited["Treatment"]))
settings = Settings(
    wage_month=wage_month, valuation_date=valuation, component_map=component_map,
    rounding=rounding, include_employer_pf_in_test=include_er_pf,
)
analysis = analyse(register.records, settings)
summary = analysis.summary
for problem in analysis.errors:
    st.error(problem)
if not analysis.results:
    st.stop()
frame = results_frame(analysis)

# ---------- Overview ----------
with tabs[0]:
    st.subheader(f"{st.session_state.get('file_name', '')} - {summary['wage_month']}")
    c1, c2, c3, c4, c5 = st.columns(5)
    c1.metric("Employees", summary["employees"], help="Employees in the register")
    c2.metric("Newly covered", summary["newly_covered"], help="Wages Rs 15,001-25,000, not enrolled: enrol from 17-9-2026")
    c3.metric("50% add-back", summary["add_back_count"], help="Excluded allowances above half of pay")
    c4.metric("Employer cost / month", tile(summary["employer_cost_new"]),
              delta=tile(summary["employer_cost_change"]), delta_color="inverse",
              help="Change versus pre-Code basic wages with the Rs 15,000 ceiling")
    c5.metric("Gratuity increase", tile(summary["gratuity_increase"]),
              help="Non-actuarial estimate at the valuation date")
    if summary["split_month"]:
        st.info("The ceiling changed during this month. Wages are split into "
                + " and ".join(summary["period_labels"])
                + ", and both go in one ECR (EPFO FAQ Q7, Q9). The return is ordinarily due by 15 October 2026.")

    counts = pd.DataFrame(
        [{"Finding": FLAG_TEXT[f].split(" - ")[0], "Employees": int(frame["Flags"].str.contains(f, regex=False).sum()), "Code": f}
         for f in FLAG_TEXT if f != pf.FLAG_SPLIT]
    )
    counts = counts[counts["Employees"] > 0].sort_values("Employees", ascending=False)
    st.markdown("**Employees by finding**")
    if counts.empty:
        st.success("No findings for this month.")
    else:
        chart = (
            alt.Chart(counts)
            .mark_bar(color=theme_blue(), cornerRadiusEnd=4, size=18)
            .encode(
                x=alt.X("Employees:Q", axis=alt.Axis(tickMinStep=1, grid=True, title="Employees")),
                y=alt.Y("Finding:N", sort="-x", title=None, axis=alt.Axis(labelLimit=420)),
                tooltip=[alt.Tooltip("Finding:N"), alt.Tooltip("Employees:Q")],
            )
            .properties(height=max(120, 34 * len(counts)))
        )
        st.altair_chart(chart, width="stretch")
        st.dataframe(counts[["Finding", "Employees"]], hide_index=True, width="stretch")

    st.markdown("**Remittance for the month (this tool's computation)**")
    st.dataframe(pd.DataFrame([
        {"Item": "Employee share 12%", "Amount": money(summary["employee_share"])},
        {"Item": "EPS 8.33%", "Amount": money(summary["eps"])},
        {"Item": "Employer EPF", "Amount": money(summary["employer_epf"])},
        {"Item": "EDLI 0.5%", "Amount": money(summary["edli"])},
        {"Item": "Administration charges (min Rs 500)", "Amount": money(summary["admin_payable"])},
        {"Item": "Total", "Amount": money(summary["total_remittance"])},
    ]), hide_index=True, width="stretch")

# ---------- Employees ----------
with tabs[2]:
    flag_choice = st.multiselect("Show employees with these findings", list(FLAG_TEXT), format_func=lambda f: f)
    show_names = st.toggle("Show employee names", value=True)
    view = results_frame(analysis, include_names=show_names)
    if flag_choice:
        view = view[view["Flags"].apply(lambda s: any(f in s for f in flag_choice))]
    st.dataframe(view, hide_index=True, width="stretch")
    st.caption("Old_* columns use pre-Code basic wages (Basic + DA + Retaining allowance) with the Rs 15,000 ceiling.")

# ---------- Gratuity ----------
with tabs[3]:
    g = frame[["Emp_ID", "Employee_Name", "Employment_Type", "Service_Years_Counted", "Gratuity_Vested",
               "Old_Basic_Wages", "Code_Wages_s2_88", "Gratuity_Old_Basis", "Gratuity_New_Basis",
               "Gratuity_Increase", "Gratuity_Capped_20L"]]
    a, b, c = st.columns(3)
    a.metric("Old basis", tile(summary["gratuity_old"]))
    b.metric("Code wages basis", tile(summary["gratuity_new"]))
    c.metric("Increase", tile(summary["gratuity_increase"]))
    st.caption(f"Of the increase, {money(summary['gratuity_increase_vested'])} relates to employees who have vested.")
    st.dataframe(g, hide_index=True, width="stretch")
    st.caption("15/26 x monthly wages x years; a part year over six months counts as a year; capped at Rs 20 lakh. "
               "Permanent staff vest after 5 years, fixed-term after 1 year. Ind AS 19: increase is past service "
               "cost, expensed immediately; AS 15: vested part immediately (ICAI ASB FAQs). Use an actuary for the accounts.")

# ---------- Management note ----------
with tabs[4]:
    template = notes.template_note(summary) + [notes.sources_section()]
    pseudo: Pseudonymiser = st.session_state["pseudo"]
    pseudo.add_terms([r.name for r in register.records], "PERSON")

    st.markdown("#### Masking preview (Smart Task Tool)")
    st.caption("Names from the register, PAN, Aadhaar, UAN, phone, e-mail, UPI, IFSC and account numbers are "
               "replaced on this computer. Add anything it missed below - it is masked everywhere.")
    tags = st.data_editor(
        st.session_state.get("custom_tags", pd.DataFrame({"Text to mask": pd.Series(dtype=str),
                                                          "Tag": pd.Series(dtype=str)})),
        num_rows="dynamic", width="stretch", key="tag_editor",
        column_config={"Tag": st.column_config.SelectboxColumn(options=["PERSON", "ORG", "ADDRESS", "TAG"])},
    )
    for _, row in tags.dropna(subset=["Text to mask"]).iterrows():
        tag = row.get("Tag")
        pseudo.add_terms([str(row["Text to mask"])], tag if isinstance(tag, str) and tag else "TAG")
    remarks = [(r.emp_id, r.remarks) for r in register.records if r.remarks]
    if remarks:
        st.dataframe(pd.DataFrame([{"Emp_ID": e, "Original remarks": t, "Masked": pseudo.mask(t)} for e, t in remarks]),
                     hide_index=True, width="stretch")

    if ai_mode == "Off":
        st.markdown("#### Draft note (template - AI is off)")
        st.session_state["note_choice"] = ("template", template)
    else:
        st.markdown(f"#### AI draft - {ai_mode}")
        options = [k for k, v in notes.PROVIDERS.items() if v["local"] == (ai_mode == "Local model")]
        provider = st.selectbox("Provider", options)
        preset = notes.PROVIDERS[provider]
        base_url = st.text_input("Address", value=str(preset["base_url"]), key=f"url_{provider}")
        api_key = st.text_input("API key (kept only for this session)", type="password") if ai_mode == "Cloud API" else ""
        mismatch = notes.key_mismatch_warning(base_url, api_key)
        if mismatch:
            st.warning(mismatch)
        models_key = f"models_{provider}"
        if st.button("Find available models", help="Asks the service which chat models this key can use"):
            try:
                st.session_state[models_key] = notes.list_models(base_url, api_key)
            except notes.AIError as exc:
                st.session_state.pop(models_key, None)
                st.error(str(exc))
        available = st.session_state.get(models_key)
        if available:
            stable = [m for m in available if "flash" in m.lower()
                      and not any(w in m.lower() for w in ("lite", "preview", "exp", "thinking"))]
            pick = (stable or [m for m in available if "flash" in m.lower()] or available)[-1]
            model = st.selectbox(f"Model ({len(available)} available)", available,
                                 index=available.index(pick), key=f"model_{provider}")
        else:
            model = st.text_input("Model name", value=str(preset["model"]), key=f"modeltxt_{provider}",
                                  placeholder="Click 'Find available models', or type the exact model ID")
        context = st.text_area("Anything the note should mention (will be masked before sending)",
                               placeholder="e.g. Client plans to restructure salaries from April; Raka Joshi in HR is the contact.")
        masked_context = pseudo.mask(context)
        messages = notes.build_messages(summary, masked_context)
        with st.expander("Exactly what will be sent", expanded=False):
            st.code(messages[1]["content"], language="json")
            st.caption("The system instructions are in prompts/management_note_prompt.txt. No employee rows are sent.")
        with st.expander("Placeholder table (stays on this computer)"):
            st.dataframe(pd.DataFrame(pseudo.table), hide_index=True, width="stretch")
        leaks = pseudo.leaks(messages[1]["content"])
        consent = True
        if ai_mode == "Cloud API":
            if "googleapis.com" in base_url:
                st.info("Free Gemini keys work, but Google may use free-tier requests to improve its products and "
                        "people may read them. Use a free key only with synthetic data such as the samples. "
                        "For real client data use a paid key, or a local model.")
            consent = st.checkbox("I confirm the data is synthetic (for example the sample registers), OR the client "
                                  "has agreed in writing to this AI use and the key is on a paid tier that does not "
                                  "use the data for training.")
        if leaks:
            st.error("Personal data is still visible in the text to be sent - sending is blocked: " + ", ".join(leaks))
        if st.button("Draft with AI", disabled=bool(leaks) or not consent, type="primary"):
            try:
                with st.spinner("Waiting for the AI..."):
                    answer = notes.call_chat(base_url, api_key, model, messages)
                restored, problems = pseudo.restore(answer)
                st.session_state["ai_answer"] = (restored, problems)
            except notes.AIError as exc:
                st.error(str(exc))
        if "ai_answer" in st.session_state:
            restored, problems = st.session_state["ai_answer"]
            for problem in problems:
                st.warning(problem)
            ai_sections = notes.parse_sections(restored) + [notes.sources_section()]
            use_ai = st.radio("Use in the Word note", ["AI draft", "Template"], horizontal=True) == "AI draft"
            st.session_state["note_choice"] = ("ai", ai_sections) if use_ai else ("template", template)
        else:
            st.session_state["note_choice"] = ("template", template)

    kind, chosen = st.session_state["note_choice"]
    for heading, lines in chosen:
        st.markdown(f"**{heading}**")
        st.markdown("\n".join(lines))

# ---------- Downloads ----------
with tabs[5]:
    kind, chosen = st.session_state.get("note_choice", ("template", notes.template_note(summary)))
    month_tag = wage_month.strftime("%b_%Y")
    st.download_button("Excel working paper (.xlsx)", excel_bytes(analysis, chosen),
                       file_name=f"PF_Wage_Check_{month_tag}.xlsx",
                       mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    drafted = "Drafted with AI from masked figures, reviewed by CA" if kind == "ai" else "Prepared from template"
    st.download_button("Management note (.docx)", docx_bytes(chosen, summary, drafted),
                       file_name=f"PF_Labour_Code_Note_{month_tag}.docx",
                       mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document")
    st.caption("The ECR_Prep sheet in the workbook helps prepare the return. It is not an EPFO upload file.")

# ---------- Sources ----------
with tabs[6]:
    st.markdown("#### Official portals and notifications")
    st.dataframe(pd.DataFrame([{"Portal": n, "Link": u, "Use": w} for n, u, w in GOV_LINKS]),
                 hide_index=True, width="stretch",
                 column_config={"Link": st.column_config.LinkColumn()})
    st.markdown("#### Rules used by this tool")
    st.dataframe(pd.DataFrame([{"Rule": t, "Source": s} for t, s in rules.SOURCES]), hide_index=True,
                 width="stretch")
    st.caption("Ceilings and rates live in pfwage/rules.py so they can be updated when the law changes.")
