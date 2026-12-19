# IndAS FS Studio

**An offline application that prepares a complete set of standalone Ind AS financial statements (Companies Act, Schedule III Division II) from a trial balance exported from SAP S/4HANA, Tally or any other system.**

AICA Level 2 Capstone Project · Author: **[VIVEK DEVENDRARAJ MEHTA]** · All company data in this project is fictitious.

BATCH: AICA - L2-B128 - PUNE

## Run it (Windows, no coding needed)

1. Install **Python 3.13** from python.org. During the install, tick **"Add python.exe to PATH"**.
2. Open this folder and double-click **`1_Setup_Windows.bat`**. It runs once and installs the libraries into a private `.venv` folder inside this folder only.
3. Double-click **`2_Start_App_Windows.bat`**. The app opens in its own window (`2b_Start_In_Browser.bat` opens it in the browser instead).
4. On the start screen, choose **Open a demo** for a finished example, or follow the presentation data below.

macOS / Linux: `setup_mac_linux.sh`, then `start_mac_linux.sh`. Full guide: [docs/USER_GUIDE.md](docs/USER_GUIDE.md), also on the in-app **Help** page.

## Presentation data (`sample_data/Presentation - Bharat Steelworks Limited/`)

| File | What it is |
|---|---|
| `0 Start point - Bharat FY2024-25 Final and Navya demo.fsbackup` | Restore in **Versions & backups → Backups → Restore**: Bharat Steelworks Limited FY 2024-25 (comparatives FY 2023-24, first year in the app) marked Final, and the Navya demo, every step complete |
| `1 Trial balance FY2025-26 (SAP export).xlsx` | Raw SAP trial balance for the new year, with five new GL accounts |
| `2 Year-end entries FY2025-26 (AJE RJE MJE PYR tax).xlsx` | Audit, reclassification, management, previous-year regrouping and tax entries |
| `3 Company, checklist, notes and schedules FY2025-26.xlsx` | Signing details, checklist answers, note tables, cash-flow and equity inputs, PPE, ageing, comments |
| `Answer key FY2025-26 (expected results).xlsx` | The figures the app should show at the end |
| `HOW TO BUILD FY2025-26.txt` | The steps: roll forward, import the three files, review, export |

## Where AI was used

The application was designed and written with the help of an AI assistant (Claude, by Anthropic), working from the requirements, Schedule III, the ICAI Guidance Note and Big 4 illustrative financial statements. The application itself uses **no AI service and no internet**: mapping uses configurable keyword, fuzzy-name and rule matching, and every result is reviewable and logged.

## What it does

A desktop application (own window, local only) that builds a complete set of financial statements from scratch:

```
Setup:       Company & people
Data:        Import data → Trial balance → Previous-year check
Mapping:     Map TB → Adjustments
Notes:       Checklist & forms → Document Studio → Report set & pages
Finalise:    Review & cast → Export (Excel with live formulas / Word / PDF)
```

| Area | Features |
|---|---|
| **Start & navigation** | Start screen (create / open / demo / restore) with **three starting situations** (new company, first time in this app, next year) that tailor the to-do list, **Close company** without closing the app, Home dashboard with a to-do list, **Next step** button, phased menu with progress, search (Ctrl+K), **Undo**, welcome tour, help with a picture and a **video** on every screen, autosave, plain-language error messages |
| **Trial balance** | Standard TB for both years (opening, period Dr / Cr, closing). Column identifiers for any ERP layout (SAP S/4HANA, Tally, Excel) with auto-detection and saved layouts; Dr +, Cr − sign rule; checks: nets to zero, opening + Dr − Cr = closing, opening = last year's closing, reserves roll-forward; first-financial-year handling |
| **Master import template** | One Excel workbook for every input, tag row for any TB layout, "where it flows" columns, live Validation sheet with links to problem rows, locked formulas; blank / pre-filled / selected sheets; a **How to update this sheet** box on every sheet and a **Fields** sheet; upload review listing every value **before → after**, accept per section |
| **Previous-year check** | Comparatives vs last year's reported statements (last year in the app, or printed figures): reasons per difference (unposted audit entries, renumbered GLs by name similarity, new GLs, mapping changes), decisions with audit trail, one-click PYA alignment, MJE carry-forward of opening differences, automatic regrouping footnote, Ind AS 8 flag |
| **Universal FS Master** | 62 notes and 481 mappable rows, each with statement line, note row, current / non-current, cash-flow section, tax class and SOCIE column covering Schedule III Division II, with guidance, typical GL names, row-level normal balance, flows (statement, note, schedule, cash flow) |
| **Mapping** | Auto-mapping with the order of sources set by you; **custom rules** built from conditions (code, name, ERP group, balance side, amount) with priority, scope, live match count, test for conflicts, **re-apply with before → after**, and "make a rule from ticked GLs"; searchable picker with guidance; bulk mapping; mapping workbook; templates; custom rows |
| **Adjustments** | AJE / RJE / MJE (current year), PYR / PYA (previous year); entry dialog with live balance; split a GL across rows; presentation GLs; opposite-balance detector with one-click reclassification; TB trail |
| **Checklist & forms** | Yes/No checklist with **Ind AS / Schedule III references** and a reason for each *not applicable*, switching 45 Big 4-style note forms; **note builder** (5 steps) to create or edit any note or disclosure; tables with cells typed or linked to the books; ties to the books; schedules |
| **Document Studio** | **Full document - click anything to change it** (wording with bold / italic / underline / bullets, table labels, face lines, note rows, schedules, signatures, cover; a number shows the GLs behind it) · **fields as chips with plain names** (Insert field, type "{", show values) · ratio reasons · outline (drag to reorder) · properties |
| **Report set & pages** | Which reports, their order, **reserved pages or attached signed PDF / Word** (auditor's report, CARO, IFC), page numbering per report (none / continue / restart, 1 · i · I), contents page with page numbers, **themes and look** (fonts, colours, lines, number style, margins, logo, landscape pages), every fixed **wording** |
| **Review** | Casting & tie-outs with drill-down · **variance review** of every line against last year with comments (printed in Excel) · **wording check** (unknown fields, year-end dates from another year, amounts that do not agree) · **review notes** raised, replied and cleared, with supporting files, flagged before Final |
| **Library and changes** | Create, modify, retire or delete mapping rows, face lines, notes and disclosures. Each change asks for its scope (this company, selected companies or all), shows its impact on the statements before it is applied, and applies to the current and later years only - earlier years keep what they were prepared with; a Final year keeps its issued versions and returns to review with a new version. GLs of a retired row move to the row you choose, and a regrouping paragraph is added at the end of the note when previous-year amounts move |
| **Outputs** | Excel with no hard-coded formulas (unit, decimals, dates on a Company sheet; Map ID drives the TB; cell-referenced SUMIFS), live Casting sheet with ✔/✖ banner and PY reconciliation, a working panel beside each statement (note link, change, GLs) outside the print area, Variance review sheet; editable Word (a section per report, contents fields); PDF direct or via Word; **tables laid out from their content** (one text size, numbers never wrap, words never split, wide tables landscape); **file names with version, date and time**; DRAFT watermark and version stamp; **Save as** in the desktop window |
| **Versions & backups** | Numbered versions (v0.x drafts, v1.0 issue, v1.x revisions), **Final lock** with reasoned unlock, restore, **compare any two versions** with a Word **changes document** (struck through / underlined), issued files kept with fingerprints, full / automatic / password backups, **sealed audit trail (before → after)**, recycle bin, roll forward |
| **Difficult cases** | .xls / CSV in any encoding and separator, decimal commas, total rows, duplicates, damaged codes, password-protected or wrong files, 20,000+ GLs, re-import (new / gone / renamed / renumbered GLs), same file twice, periods that are not 12 months, balance-sheet rounding, unit changes, file open in Excel, second copy of the app, busy port, damaged data file |
| **Appearance** | Six app colour schemes (Navy blue default, Indigo, Slate grey, Teal, Burgundy, Dark) and three text sizes; responsive header for small screens |
| **Security** | 100% offline, listens on 127.0.0.1 only, no telemetry, no networking code (tested), formatted text cleaned, Excel formula injection blocked, no macros or executables, pinned PyPI packages scanned with pip-audit; **self-test** on the user's PC |

## Sample data (`sample_data/`)

| Folder | What it is |
|---|---|
| Presentation - Bharat Steelworks Limited | The presentation data above (listed company, ₹2,554 crore revenue, SAP S/4HANA 10-digit codes) |
| Demo - Navya Demo Industries Private Limited | The demo opened from the start screen (₹85 crore, Tally-style Dr / Cr export) |
| Test kit - Bharat Steelworks Limited (comprehensive) | Raw files used by the automated tests (every major note) |
| ERP test kit, Independent ERP test data | Raw SAP S/4HANA and Tally Prime exports of four other fictitious companies, with answer keys |

## Project structure

```
ui/                          User interface (NiceGUI: local web app in a desktop window)
  main.py                    Start (desktop window, or --browser)
  state.py, shell.py, theme.py, components.py, editors.py, dialogs.py, disc_editor.py
  pages/                     start, company, data (import), tbpage, pycheck_page, mapping, adjustments, checklist, studio, layout (report set,
                             look, wording), review (+ export), versions (years, versions, compare, backups, audit, recycle bin), library,
                             other (settings, help)
  doc_editors.py             Click-anything editors for the preview; rules_ui.py (mapping rules); selftest.py; localhost.py (127.0.0.1 only)
engine/
  tb_layout.py               Column identifiers, sign rules, standard TB for both years
  pycheck.py                 Previous-year cross-check, decisions, PYA / MJE entries
  adjust.py                  Split GL, presentation GLs, opposite-balance detector
  flows.py                   Where a mapping row flows (statement, note, schedule, cash flow)
  template.py                Master import template: export and review
  library.py                 Shared library merged into the configuration
  compute.py                 Validation, adjustments, statements, SOCIE, cash flow, schedules, ratios, casting
  rules.py                   Custom mapping rules: fields and operators from config/mapping_rules.json
  db.py                      Numbered versions, Final lock, recycle bin, issued files, sealed audit trail, backups
  diffs.py                   What changed: audit before -> after, version comparison
  docstyle.py, richtext.py   Wording, look and report set per company; bold / italic / underline text
  situations.py              The three starting situations and their to-do checks (config/situations.json)
  review.py, redline.py      Variance review, wording check; Word changes document between versions
  tablefit.py, fields.py     Table column widths from content; plain-name catalogue of {fields}
  mapper.py, forms.py, rollforward.py, report_model.py, excel_writer.py, docx_writer.py, pdf_writer.py, html_render.py
config/                      Layouts, master, forms, TB column identifiers, flows, reclassification rules, texts, help - no hard-coding
  help/                      Detailed help for every screen (Markdown, editable) with pictures and videos (help/media)
  doc_texts.json, doc_themes.json, report_set.json, mapping_rules.json, navigation.json, ui_theme.json, situations.json, fields.json,
  template_help.json
sample_data/                 Presentation data, demo, test kits (raw ERP files, templates, answer keys)
templates/                   Blank master import template, Mapping guide, Blank Input Pack
tests/                       81 automated tests: engine, outputs, security, every mapping row, independent ERP companies against answer keys
tools/                       Browser tests (ui_suite.py, ui_smoke.py, ui_presentation_flow.py), data generators, help media
data/                        Your database (created on first run; never shared)
```

## Technology

Python 3.13 with **NiceGUI** (interface, includes AG Grid Community and Quasar), **pywebview** (desktop window), **pandas**, **openpyxl**, **python-docx**, **ReportLab**, **pypdf**, **docxcompose**, **nh3**, **cryptography**, **xlrd**, **rapidfuzz** - all from PyPI, pinned in `requirements.txt`. Storage: Python's built-in **SQLite**.

## Tests

```
python -m unittest discover -s tests
```

The tests cover:
- both demo companies casting with zero exceptions, built via the master template and via raw ERP files
- the master template round trip (and that a blank template changes nothing)
- TB arithmetic and continuity checks, first-financial-year presentation
- library items flowing into mapping, notes, checklist and outputs
- Excel formulas containing no typed-in categories or divisors
- split GL, opposite-balance reclassification, previous-year cross-check and alignment, cells linked to the books
- security: no networking code, no eval / exec, listening on 127.0.0.1 only
- SAP import with 10-digit codes, and auto-mapping with zero unmapped GLs
- mapping priority
- signed number formats
- roll-forward comparatives
- the database round trip
- validation errors
- output generation
- every table cell fits its column at one text size (no wrapped numbers, no split words)
- template round trip with no false changes, and one edit shown before → after
- the three starting situations, including the year after a first year
- variance review, wording check, changes document and review notes

## Disclaimer

This is an educational tool. Outputs must be reviewed by a qualified professional before issue. It supports standalone statements; consolidation (NCI, equity method) is outside the current scope.
