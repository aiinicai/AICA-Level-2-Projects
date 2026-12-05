# Test Plan and Initial Test Results

| ID | Test | Expected result | Initial status |
|---|---|---|---|
| T01 | Start Streamlit app | App opens locally | To be run on participant laptop |
| T02 | Upload sample TXT | Text preview appears | Designed |
| T03 | Upload text-based PDF | Extracted text appears | Designed; depends on PDF text layer |
| T04 | Upload DOCX | Paragraph text appears | Designed |
| T05 | Detect Section 69A phrase | Section 69A issue signal appears | Designed |
| T06 | Detect demonetisation phrase | Demonetisation signal appears | Designed |
| T07 | Detect Rs. 8,40,000 | Amount appears in detected references | Designed |
| T08 | Empty precedent database | App clearly says no verified precedents loaded | Designed |
| T09 | Drafting outline | Structured outline generated | Designed |
| T10 | Unsupported file | Upload control restricts file types | Designed |

## Test evidence to capture before final submission
Take screenshots of: application home page, uploaded sample document, detected issue signals, precedent register empty/verification notice, and generated drafting outline. Add actual execution date, Python version and Streamlit version after running on the submission laptop.

## Acceptance criteria
- No invented case citation is shown as verified.
- The sample case is visibly labelled hypothetical.
- The app displays professional review and confidentiality warnings.
- The workflow can be demonstrated end-to-end on the participant's Windows laptop.
