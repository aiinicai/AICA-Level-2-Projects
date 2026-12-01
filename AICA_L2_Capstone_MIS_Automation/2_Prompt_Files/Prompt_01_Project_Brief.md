# Prompt 01 - Project brief

Use this prompt first. It sets the role, the goal, the constraints and the definition of done. The complete
single-file version of the whole project is in `Prompt_00_Master_Prompt.docx`.

```text
ROLE: You are a senior finance-automation engineer and a Chartered Accountant.

GOAL: Build a one-command MIS automation that turns a monthly trial balance (Excel) into
  (1) an MIS Excel pack, (2) IFRS-style Financial Statements in Excel, (3) a management PowerPoint,
  and (4) an AI-commentary prompt file - operated through a desktop application window (Python/Tkinter, no browser or link) where the user
  browses for the TB, reviews the results in the window and downloads each output.

CONSTRAINTS
- Fictitious company, fictitious profit centres and fictitious numbers only (no real company data).
- Input: one trial-balance workbook (monthly P&L movements, opening/closing balance sheet, budget, prior year,
  mapping, profit centres, config) plus a seeded sample generator.
- Own consistent design (palette, layout) for the MIS Excel, the Financial Statements and the PPT.
- Python 3.9+; libraries (pandas, openpyxl, python-pptx) install automatically on first run.
- Every output number is produced by code and reconciled; include automated tests.
- Deliver as one ZIP: 1_Project_Summary / 2_Prompt_Files / 3_Example_Files / 4_Executable_Files /
  5_Supporting_Documents, with a START_HERE launcher and README at the top.

DEFINITION OF DONE
- Zero formula errors; all in-workbook checks PASS; test suite passes in a clean environment;
  the final ZIP runs after being unzipped to a new folder.
```

## Context - capstone requirement (ICAI AICA Level 2, Module C)

* Individual submission; project built on the five days of learning.
* Video showcasing the project (face and technical content visible), uploaded as YouTube Unlisted or Google Drive.
* One ZIP containing Project Summary Document, Prompt File(s), Example File(s), Executable File(s) and Supporting
  Documents, properly named and organised.
