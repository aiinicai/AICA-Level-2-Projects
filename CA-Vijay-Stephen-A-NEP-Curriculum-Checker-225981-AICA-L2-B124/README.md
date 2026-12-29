# NEP 2020 Curriculum Compliance Checker (UG)

**CA. Vijay Stephen A** | AICA Level 2, Batch 124 | Capstone Project

**\*\*Demo video:\*\***  https://drive.google.com/drive/folders/1VnS6vCVYPAfJQbpcTMa\_bTUcmduZngvg

## Problem

Departments need to know whether an undergraduate curriculum aligns with NEP 2020. Manual review is slow and hard to keep consistent.

## What the app does

Upload a UG curriculum PDF. The app masks college and personal details, reads the courses, compares them with the UGC Curriculum and Credit Framework (2022) and gives a green / yellow / red flash report with suggestions.

## How to run (Windows)

1. Install Python 3.11 or later from python.org (tick "Add Python to PATH").
2. Double-click `run\_app.bat`.
3. The browser opens at http://localhost:8501. Tick "Use the sample curriculum".

Manual commands:

&#x20;   pip install -r requirements.txt
    streamlit run app.py


To make a Windows `.exe`, double-click `build\_exe.bat`.

## Folder guide

|Path|Purpose|
|-|-|
|app.py|Web screen|
|checker/|PDF reading, masking, checks, report, circulars|
|rules/nep\_rules.json|Credit minimums (editable)|
|SKILL.md|Analysis steps written as an AI skill|
|sample\_data/|Fictitious demo curriculum|
|tests/|`python -m unittest discover -s tests`|
|NEP\_Capstone\_Presentation.pptx|Presentation|

## Limits

* Text PDFs only (scanned PDFs need OCR first).
* College layouts differ: confirm the course list on screen.
* Checks that sections are present, not how good they are.
* Masking is pattern-based (PasteGuard-style, not the PasteGuard product).
* Suggestive first-level review, not a statutory certification.

Built with Python, Streamlit and AI assistance (Claude).

