# Test Results

Run `python test_scenarios.py` to repeat these tests. Gemini is replaced by a stub, so the tests run offline and give the same result every time.

| # | Scenario | Expected result | Result |
|---|---|---|---|
| T1 | Statutory audit, no CARO or IFC | 6 sections, nothing flagged | PASS |
| T2 | CARO applies, no questionnaire | Every CARO paragraph flagged green | PASS |
| T2 | CARO clause list | 3(xi)(b), 3(xiv)(b), 3(xviii) excluded; 3(xxi) absent for standalone | PASS |
| T3 | Filled questionnaire with 2 exceptions, no API key | 2 pink items; app does not crash | PASS |
| T3 | "Not applicable" answers | Separate line for each sub-clause (e.g. 3(iii)(c) to (f)) | PASS |
| T4 | AI available (stub) | 3 yellow items: 2 CARO exceptions + 1 specific matter | PASS |
| T4 | Review vs clean copy | Comments present in review copy only | PASS |
| T5 | Limited review | No CARO or IFC sections | PASS |
| T5 | Limited review wording | 2.2, 2.3, 2.4, 4.3, 6.4 switched to review wording | PASS |
| T5 | Limited review letter | No annexure; refers to SRE 2410 | PASS |
| T6 | AS framework | References switch to AS 18, AS 4, AS 29 | PASS |
| T6 | Consolidated statements | CARO section contains only 3(xxi) | PASS |
| T7 | Questionnaire with a deleted row | Rejected with an error message | PASS |
| T8 | Invalid response and Exception without details | Both clauses reported in the error | PASS |

**14 of 14 passed** (14 December 2026).

## Additional checks
- The Streamlit app was started and a letter generated through the interface without errors (33 representations for a basic statutory audit).
- The sample review copy was converted to PDF and inspected visually: highlights appear on flagged paragraphs only.

## Not yet tested
- A live call to Google Gemini. The AI wording itself must be checked on first use with a real API key.
