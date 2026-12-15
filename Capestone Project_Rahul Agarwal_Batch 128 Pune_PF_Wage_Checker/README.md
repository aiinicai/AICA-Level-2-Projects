# PF Wage Ceiling (₹25,000) & Labour Code Wage Checker

An AICA Level 2 capstone project. A CA uploads a client's monthly salary register and the tool:

1. **Tests every salary structure against the new definition of "wages"** (s.2(88), Code on Social Security, 2020). If excluded allowances such as HRA, conveyance, overtime and commission exceed 50% of pay, the excess is added back to wages.
2. **Recomputes EPF, EPS, EDLI and administration charges** with the ₹25,000 wage ceiling from 17 September 2026 (S.O. 5109(E)). September 2026 is split into 1–16 Sep at ₹15,000 and 17–30 Sep at ₹25,000, the way EPFO's FAQs do it.
3. **Finds the people who need action:** newly covered employees (₹15,001–₹25,000), PF members who should be in EPS, unenrolled staff within the old ceiling, members aged 58+, excluded employees.
4. **Estimates the gratuity impact** of the wider wage base (15/26 × wages × years, part year over 6 months counts, ₹20 lakh cap, fixed-term staff after 1 year).
5. **Drafts a note for management** as a Word file, and produces an Excel working paper.

Everything runs **on your own computer**. The AI assistant is **off by default**. If you switch it on, it receives only aggregate figures and masked text, never employee rows.

> Review aid only, not a legal opinion. Use **synthetic data** for the capstone: the AICA course rules say no client data in AI tools.

---

## Quick start (Windows)

1. Install **Python 3.11 or later** from python.org and tick **"Add python.exe to PATH"**.
2. Double-click **`run_app.bat`**. A black window opens. The first run downloads the packages the app needs (internet, about 2–3 minutes, stored outside OneDrive in `%LOCALAPPDATA%\PF_Wage_Checker_venv`). Your browser then opens `http://localhost:8501`. Keep the black window open while you use the app; closing it stops the app.
3. Click **"Sample – September 2026"** or **"Sample – October 2026"** in the sidebar, or upload your own register.

To run the automated tests: double-click **`run_tests.bat`**.

Mac/Linux: `python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/streamlit run app.py`

## Using the app

| Tab | What it shows |
|---|---|
| **Overview** | Headline counts, employer cost change, gratuity increase, findings chart, remittance for the month |
| **Pay components** | How each pay column is treated: WAGES, POOL (excluded items a–i, counted in the 50% test), TERMINAL (gratuity / retrenchment), IGNORE. Change it here and everything recalculates |
| **Employees** | Row-by-row results with flags and "what to do". Names can be hidden |
| **Gratuity** | Old basis vs Code-wages basis, vesting, ₹20 lakh cap |
| **Management note** | Masking preview, custom tags, template note (AI off) or AI draft (AI on) |
| **Downloads** | Excel working paper and Word note |
| **Sources & portals** | Government links and the rules used |

**Sidebar settings:** wage month (July 2026 onward), gratuity valuation date, rounding (paise like EPFO's FAQ examples, or whole rupees like the ECR), and whether to count the employer's PF contribution in the 50% test (off by default; the point is not settled).

## The salary register

| Column | Required | Notes |
|---|---|---|
| Emp_ID, Employee_Name | Yes | Emp_ID must be unique |
| Date_of_Joining | Yes | DD-MM-YYYY |
| Employment_Type | Yes | Permanent or Fixed-Term |
| PF_Member, EPS_Member | Yes | Y / N, as at the start of the month |
| Basic | Yes | Monthly wages earned |
| Date_of_Birth | No | Needed for the age-58 EPS rule |
| Higher_Wage_Contribution | No | Y if PF is paid on wages above the ceiling |
| Paid_Days_P1, Paid_Days_P2 | No | Split months only: paid days before / from 17 Sep 2026 (mid-month joiners) |
| PAN, UAN, Mobile, Email, Department, Remarks | No | Identifiers are masked before any AI use |
| Any other column | — | Treated as a pay component (DA, HRA, Conveyance, LTA, Special_Allowance, Overtime, Commission, Statutory_Bonus …) |

Limits: .xlsx or .csv, up to 5 MB and 10,000 rows.

Real registers are fine as they are: the app finds the heading row even under a title, checks every sheet, and recognises common headings (Employee Code, Name, DOJ, PF Applicable, Basic Salary, House Rent Allowance …). Gross, Net Pay, PF/ESI/PT/TDS deductions, day counts and bank details are left out automatically so they are not counted as pay, and a totals row is skipped. If Employment_Type is missing everyone is treated as Permanent; if EPS_Member is missing it follows PF_Member (both with a warning). The sidebar has a **Download blank template** button.

## Sample data (all synthetic)

`sample_data/Salary_Register_Sep_2026.xlsx` and `Salary_Register_Oct_2026.xlsx` (plus .csv copies) contain 20 made-up employees, each planted to test one rule. The `Test_Case` column says which. Regenerate them with `python sample_data/make_sample_data.py`.

| Emp | Tests | Expected |
|---|---|---|
| E001 Raka Joshi | 50% rule | Add-back ₹1,000; wages ₹10,000 |
| E002 Punam JJkai | Above ceiling, 22 years' service | Capped at ₹25,000; gratuity up ₹1.9 lakh |
| E003 | EPFO FAQ Q7 scenario A | Sep remittance ₹2,333.34 |
| E004 | Scenario B (higher-wage member, EPS from 17-9) | Employer EPF ₹1,622.53 |
| E005 | Scenario C (member capped, then ₹20,000) | Sep remittance ₹4,333.34 |
| E006 | ₹40,000, not in EPS | EPF on ₹25,000; EPS nil |
| E007 | Aged 59 | No EPS; 12% to EPF |
| E008 | Fixed-term, 1 yr 7 m | Gratuity vested, 2 years counted |
| E009 | 4 yrs 8 m | 5 years counted, not vested |
| E010 | Not enrolled at ₹12,000 | Past-default flag |
| E011, E013 | Wages ₹40,000; ₹25,001 | Excluded |
| E012 | Exactly ₹25,000 | Newly covered |
| E014, E015 | Commission / overtime | Add-back ₹3,000 / ₹500 |
| E016 | 31 years, ₹1.9 lakh wages | Gratuity at ₹20 lakh cap |
| E017 | Joined 20-9-2026 | All September wages in period 2 |
| E018 | Basic + DA ₹16,000 | Capped under old rules |
| E019 | Excluded items exactly 50% | No add-back |
| E020 | Remarks with phone, e-mail, PAN | Shown masked |

## Privacy and the AI switch ("Smart Task Tool")

- **AI off (default):** nothing leaves the computer. The note comes from a fixed template.
- **Local model:** LM Studio (taught on Day 2 of AICA Level 2) or Ollama on the same laptop, via `http://localhost`.
- **Cloud API:** OpenAI or Google Gemini. A free Gemini key is fine for the synthetic samples; for real client data use a paid key (Google may use free-tier requests to improve its products) or a local model. Click **Find available models** after entering the key and pick a model from the list; model IDs change often, so the app does not guess one. If a call fails, the message shows the provider's own reason and what to check. HTTPS is enforced. You must tick a confirmation that the data is synthetic, or that the client has agreed in writing and the key is on a paid tier. The key is typed in a password box for the session only and is never saved or logged.
- **What is sent:** only aggregate figures (counts and totals) plus any context you type, after masking. The full payload is shown in "Exactly what will be sent".
- **Masking:** employee names from the register, PAN, GSTIN, Aadhaar, UAN, phone, e-mail, UPI ID, IFSC and bank account numbers become `PERSON_1`, `PAN_1`, `PHONE_1` and so on, numbered in order of appearance. The same person always gets the same placeholder. Add anything it missed in the **Text to mask / Tag** table; it is then masked everywhere. A final check blocks sending if any real value is still visible.
- **Restoring:** placeholders in the AI's answer are replaced with real values locally. Placeholders the AI invented or reworded ("Person 1") are flagged for you to check.
- The system prompt is in `prompts/management_note_prompt.txt`.

## Official portals and sources

| Portal | Link |
|---|---|
| Ministry of Labour – FAQs on the Labour Codes | https://labour.gov.in/en/faqs-labour-codes |
| Ministry of Labour – FAQs (PDF) | https://labour.gov.in/sites/default/files/faqs_on_labour_codes.pdf |
| S.O. 5109(E), 17-9-2026 – ₹25,000 ceiling (PDF, as linked by TaxGuru) | https://www.labour.gov.in/static/uploads/2026/09/2b0f1dbbd3769fc388416186ec145328.pdf |
| PIB release on the ceiling | https://www.pib.gov.in/PressReleasePage.aspx?PRID=2314111 |
| EPFO | https://www.epfindia.gov.in/ |
| EPFO employer unified portal (ECR; wage-ceiling FAQs are published here) | https://unifiedportal-emp.epfindia.gov.in/epfo/ |
| e-Gazette (search S.O. 5109(E), G.S.R. 525(E), G.S.R. 890(E)) | https://egazette.gov.in/ |
| ICAI ASB – FAQs on accounting for the New Labour Codes (PDF) | https://resource.cdn.icai.org/90049asb-faq-nlc.pdf |
| Shram Suvidha | https://shramsuvidha.gov.in/ |
| ESIC (not covered by this tool) | https://www.esic.gov.in/ |

Links were checked through web search on 13 December 2026. Government sites move documents, so if a PDF link breaks, search the notification number on e-Gazette. The full list of rules and their sources is in `docs/Assumptions_and_Law.md`.

## Project structure

```
PF_Wage_Checker/
├── app.py                     Streamlit app
├── run_app.bat / run_tests.bat
├── requirements.txt / requirements-dev.txt
├── .streamlit/config.toml     localhost only, 5 MB uploads, no telemetry, no error details
├── pfwage/
│   ├── rules.py               ceilings, rates, dates, sources (edit here when the law changes)
│   ├── wages.py               s.2(88) wages and the 50% add-back
│   ├── pf.py                  EPF / EPS / EDLI / admin, split months, flags
│   ├── gratuity.py            s.53 gratuity estimate
│   ├── loader.py              register validation
│   ├── engine.py              runs everything, summary, results table
│   ├── privacy.py             masking and restoring (Smart Task Tool)
│   ├── note.py                template note, AI call, prompt
│   └── exports.py             Excel working paper, Word note
├── prompts/management_note_prompt.txt
├── sample_data/               synthetic registers and their generator
├── tests/                     177 automated tests
└── docs/                      law and assumptions, security review, test report, product brief
```

## Limitations

- Supports wage months from **July 2026** (EPF Scheme 2026 adopts the Code's wage definition).
- Gratuity is a **non-actuarial** estimate; the accounts need an actuarial valuation (AS 15 / Ind AS 19).
- ESIC, bonus, minimum wages, remuneration in kind and state-specific rules are not covered.
- The ECR sheet is a preparation aid, **not** an EPFO upload file.
- See `docs/Assumptions_and_Law.md` for the judgement calls and one known difference from EPFO's FAQ table.
