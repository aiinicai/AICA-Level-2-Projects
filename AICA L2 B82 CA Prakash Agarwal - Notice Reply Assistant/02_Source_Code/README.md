# Source code - Notice Reply Assistant

## Run it

```bash
pip install -r requirements.txt
streamlit run app.py
```

Windows: double-click `run_app.bat`.

## Run the tests

```bash
python -m pytest -v
```

## AI keys

Copy `.env.example` to `.env` and fill in `GEMINI_API_KEY`, `ANTHROPIC_API_KEY` and/or `OPENAI_API_KEY` + `OPENAI_BASE_URL`, or paste keys under AI connections in the sidebar. **Never upload `.env` to GitHub** (it is already in `.gitignore`).

## Structure

```
app.py                         Streamlit interface (5 tabs + audit log)
notice_assistant/
  extractor.py                 Reads PDF/DOCX/TXT; extracts GSTIN, PAN, DIN, dates, sections, amounts, issues
  rules.py                     Identifies the notice type from the knowledge base
  deadlines.py                 Reply due date, days left, urgency status
  redactor.py                  MaskBook: per-file detection, manual mask, unmask, consistent tokens, restore
  prompts.py                   System, analysis and drafting prompts
  llm.py                       Gemini / Claude / OpenAI-compatible REST connector, JSON parsing
  skills.py                    Loads drafting skills (skills/*.md) and suggests one per notice type
  drafts.py                    Draft versions, mark final, side-by-side and track-changes compare, save/open cases
  paperbook.py                 Paper Book PDF: cover, index with page numbers, reply, annexures, page stamping
  drafter.py                   AI or offline analysis and draft, review checklist, audit log
  exporter.py                  Markdown draft to Word (.docx), placeholders shown in red
data/notice_rules.json         14 notice types - edit to add more, no code change needed
skills/                        Drafting skills: house style, ASMT-10, DRC-01B/01C, 143(1)(a)
sample_data/                   Dummy notices: GST ASMT-10 (+ attachment), GST DRC-01C, IT 143(1)(a)
tests/                         24 automated tests
saved_cases/                   Created when you save a case (not uploaded to Git)
```

## Adding a notice type

Add an entry to `data/notice_rules.json` with `id`, `law`, `patterns` (text that identifies the form), `title`, `legal_basis`, `reply_form`, `period_days`, `period_unit` (`calendar_days`, `working_days` or `months`), `period_from`, `notes` and `verify`. A date written in the notice itself always prevails over the default period.

## Adding a skill

Drop a Markdown file into `skills/` with a header like:

```
---
name: GST REG-17 reply
applies_to: GST_REG17
---
...your playbook...
```

`applies_to` takes rule ids from `data/notice_rules.json` (comma-separated) or `ALL`. A skill can also be uploaded for a single draft from tab ④.
