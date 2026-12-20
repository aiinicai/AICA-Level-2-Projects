# 05 - Test Evidence

**Project:** Notice Reply Assistant v2.0.0
**Test date:** 20.12.2026 (deadline tests use 19.12.2026 as "today" so results can be repeated)
**Result:** 24 of 24 automated tests passed. Full output: `pytest_results.txt`.
**End-to-end run:** the whole workflow, from two notice files to a finished Paper Book, run in the app (screenshots below).

Run the tests from `02_Source_Code`:  `python -m pytest -v`

All test data is dummy. No real taxpayer data was used.

## A. Automated test cases

| TC | Area | What is tested | Result |
|---|---|---|---|
| 01-03 | Extraction | ASMT-10, DRC-01C and 143(1)(a) samples: law, form, GSTIN/PAN, DIN, reference, dates, period, sections, issues; DRC-01C not confused with DRC-01 | Pass |
| 04-08 | Deadlines | Date in notice preferred; "within seven days"; statutory 30 days under Rule 99; working days, months, overdue; manual override | Pass |
| 09 | Privacy | One-shot masking of GSTIN, e-mail, mobile, name; amounts not masked; exact restore | Pass |
| 10-11 | Offline mode | Offline analysis and draft; nothing sent; review checklist flags placeholders | Pass |
| 12 | AI path | Prompt sent to the AI carries no GSTIN or client name; tokens restored locally | Pass |
| 13 | AI path | JSON parsing, clear errors for bad answers and missing key | Pass |
| 14-17 | Files and data | Word export, PDF reading, knowledge base integrity, Indian number format | Pass |
| **18** | **Masking v2** | Two files scanned one by one get the **same token** for the same GSTIN; manual mask of a name; **unmask** of one GSTIN leaves the other masked; exact restore; removing a manual item; save/reload of the mask list | Pass |
| **19** | **Masking v2** | A masked PAN is not cut out of the middle of an unmasked GSTIN | Pass |
| **20** | **Skills** | Skills load from the folder; the right skill is suggested (DRC-01C → DRC-01B/01C skill, 148A → house style); an uploaded skill is parsed; the skill text reaches the AI's instructions and the audit log shows "Draft (with skill)" | Pass |
| **21** | **Any AI** | OpenAI-compatible engine (OpenAI, Groq, local Ollama ...) sends a correct chat-completions request to the base URL given | Pass |
| **22** | **Drafts** | Versions V1-V3 from three engines; one marked final; word-level track changes; similarity score; case saved to disk and reopened with the final mark intact | Pass |
| **23** | **Paper Book** | Annexure list read from the reply's "Documents enclosed"; image and PDF annexures merged; index page numbers match the actual pages; cover not numbered; every other page numbered; divider page sits at the page the index says; missing upload flagged | Pass |
| **24** | **Paper Book** | A password-protected annexure PDF is refused with a clear message | Pass |

## B. End-to-end run in the app

Case: dummy ASMT-10 notice plus a dummy attachment (supplier list). AI engine: a **local mock AI server** (`mock_ai_server.py`, connected as the OpenAI-compatible engine) so that the whole AI path could be exercised without a personal API key. The mock server logged what it received (`mock_ai_server_log.jsonl`):

| Call | Real GSTIN received? | Client name received? | Tokens received | Skill in instructions? |
|---|---|---|---|---|
| Analyse issues | No | No | GSTIN_1, GSTIN_2, PAN_1, EMAIL_1, MOBILE_1, NAME_1, NAME_2, BANK_1 | No |
| Draft with skill | No | No | same | Yes |

| Screenshot | Step | Observation |
|---|---|---|
| 01_Load_Two_Files | Load | Notice and its attachment selected together |
| 02_Masking_File1_Manual_Mask | Masking, file 1 | 4 items found automatically; client name added by hand as [NAME_1] |
| 03_Masking_File1_Preview | Masking, file 1 | Preview shows tokens highlighted, exactly as the AI receives it |
| 04_Masking_File2_Items | Masking, file 2 | Same GSTIN keeps the same token [GSTIN_1]; proprietor's name and bank account added by hand |
| 05_Masking_File2_Preview | Masking, file 2 | Preview of file 2 |
| 06_All_Files_Confirmed | Masking | Both files confirmed one by one; AI engines unlocked |
| 07_Snapshot | Snapshot | ASMT-10 identified; due 09.01.2027 |
| 08_Issues_AI | Issues | AI analysis; tokens restored to real values on screen |
| 09_Client_Stand | Client's stand | Issue 1 marked Dispute with explanation and documents |
| 10_Generate_With_Skill | Drafts | ASMT-10 skill suggested automatically for the AI engine |
| 11_Versions_Read_Edit | Drafts | V1 (offline) and V2 (AI + skill) listed with engine, skill, model, time, words |
| 12_Compare_Side_by_Side | Compare | Two drafts side by side, with similarity score |
| 13_Compare_Track_Changes | Compare | Word-level changes: red struck-through only in A, green only in B |
| 14_Annexures_Uploaded | Annexures | List read from the final reply; a PDF and an image uploaded |
| 15_Paper_Book_Ready | Paper Book | 9 pages; index shown; placeholder warning; download |
| 16_Audit_Log | Audit | Each AI call with engine, model, characters sent, items masked |

The Paper Book produced in this run is `Sample_Paper_Book_ASMT10.pdf`.

## C. How the AI path was verified

The AI path was verified end to end without a personal API key, using the local test service described in section B. It accepts the same requests as a real AI provider and logged everything it received. This confirmed that masking holds on the wire, that the chosen skill reaches the AI's instructions, and that tokens in the answer are restored correctly. Google Gemini, Anthropic Claude and other OpenAI-compatible services connect through the same code path, needing only a key and a model name; their request formats are covered by the automated tests (TC-12, TC-13, TC-20, TC-21).

Before using the tool on live client matters, run one dummy case with the chosen engine and check that client details come back correctly in the draft, that no case law or circular has been added by the AI, and that the structure of the selected skill has been followed.
