# Submission Notes

- **Participant:** Ramakousik Sastry
- **Course:** AICA Level 2
- **Project:** AI-Powered Management Representation Letter (MRL) Generator

## Summary
A Streamlit app that drafts an MRL for statutory audits and limited reviews of Indian companies. Standard representations (SA 580, CARO 2020, IFC) come from a fixed library; Google Gemini drafts only the paragraphs that depend on engagement-specific facts (CARO exceptions and specific matters). Every AI paragraph is highlighted and commented in a review copy, and a clean copy is produced for signature.

## Use of AI
- **In the app:** Google Gemini drafts representations from facts entered by the audit team, under strict instructions not to invent facts. The reviewer remains in control (human-in-the-loop).
- **In development:** Microsoft 365 Copilot was used to help design, code, test and document the project. All representation wording was reviewed and approved by the participant section by section.

## For evaluators
1. Double-click `install.bat`, then `run.bat` (or `pip install -r requirements.txt` and `streamlit run app.py`).
2. Try the fictional sample in `samples/`: upload `Sample_Filled_CARO_Questionnaire_FICTIONAL.docx` with CARO ticked.
3. Sample outputs are in `samples/` (review copy and clean copy).
4. `python test_scenarios.py` runs the 14 test scenarios.

## Data
All sample data is fictional. No client information is included.

## Late submission
The submission deadline was 11 December 2026. This project is submitted after that date.
