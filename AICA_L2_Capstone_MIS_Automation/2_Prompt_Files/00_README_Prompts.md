# Prompt Files - MIS Automation (AICA Level 2 Capstone)

These files are the prompts that describe, step by step, how this project is built with an AI assistant (Claude).
Pasting them in order into an AI coding assistant reproduces the project; `Prompt_00` does it in one go.

| File | Purpose |
|---|---|
| `Prompt_00_Master_Prompt.docx` / `.md` | **One complete prompt** to build a trial-balance-to-MIS automation with a desktop dashboard (fill the bracketed items) |
| `Prompt_01_Project_Brief.md` | Role, goal, constraints and definition of done, plus the capstone requirement |
| `Prompt_02_Data_Design.md` | Fictitious company, profit centres, chart of accounts, sample trial-balance design |
| `Prompt_03_Automation_Build.md` | Python pipeline: loader, validation, engine, auto-install, CLI, launchers |
| `Prompt_04_Excel_MIS_and_FS_Format.md` | Formats of the MIS Excel pack and the IFRS Financial Statements |
| `Prompt_05_PPT_and_Commentary.md` | Management presentation storyline and rule-based commentary logic |
| `Prompt_06_Testing_and_QA.md` | Test strategy, clean-environment test, visual QA |
| `Prompt_07_Runtime_AI_Commentary.md` | Prompt template the tool exports at run time for AI-written narrative |
| `Prompt_08_Dashboard_App.md` | Desktop dashboard (Python window): import TB, view results, download each output |

## Human-in-the-loop controls

* Every number in the outputs is produced by code and reconciled (Excel formulas vs an independent Python
  calculation); the AI does not type numbers into reports.
* The finance user reviews the outputs, the Checks sheets and the test report before use.
* All data is fictitious; no confidential company data is given to any AI tool.
