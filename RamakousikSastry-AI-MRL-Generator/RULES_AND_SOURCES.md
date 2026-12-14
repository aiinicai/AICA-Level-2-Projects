# Rules and Sources

The representation library uses generic wording drafted for this project from the requirements below. It does not reproduce any firm's template. Users should verify the wording against the current pronouncements before use.

| MRL section | Basis |
|---|---|
| 1. Responsibility for financial statements | SA 580 (Written Representations) - management's responsibility for preparation of financial statements; Section 133 and Schedule III of the Companies Act, 2013 |
| 1 (limited review) Responsibility for the Statement | SRE 2410 (Review of Interim Financial Information Performed by the Independent Auditor of the Entity); Ind AS 34 / AS 25; Regulation 33 of the SEBI (LODR) Regulations, 2015 |
| 2. Information provided and completeness | SA 580 - information provided and completeness of transactions |
| 3. Fraud and non-compliance with laws | SA 240 (fraud) and SA 250 (laws and regulations) - written representations |
| 4. Related parties | SA 550; Ind AS 24 / AS 18; Sections 177, 185, 186 and 188 of the Companies Act, 2013 |
| 5. Subsequent events, litigation, contingencies | SA 560 and SA 501; Ind AS 10 / AS 4; Ind AS 37 / AS 29 |
| 6. Going concern, estimates, uncorrected misstatements | SA 570, SA 540 and SA 450 (summary of uncorrected misstatements attached / communicated) |
| 7. CARO 2020 | Companies (Auditor's Report) Order, 2020, paragraph 3, clauses (i) to (xxi), each sub-clause framed as a management representation |
| 8. Internal financial controls | Section 143(3)(i) of the Companies Act, 2013; ICAI Guidance Note on Audit of Internal Financial Controls over Financial Reporting |

## Design rules
1. **Standard text is fixed.** Library wording is never sent to the AI for rewriting.
2. **AI is limited to facts supplied by the user** (CARO exceptions and specific matters). The prompt forbids inventing amounts, dates, names or legal references and requires "[to be confirmed]" for missing facts.
3. **Every non-standard paragraph is highlighted and commented** in the review copy; the clean copy has none.
4. **CARO without questionnaire** uses standard no-exception wording and is flagged green for confirmation.
5. **CARO "Not applicable"** produces a separate not-applicable representation for each sub-clause; nothing is clubbed.
6. **Excluded from the MRL** (they relate to the auditor's own actions): CARO 3(xi)(b) reporting under Section 143(12), 3(xiv)(b) consideration of internal audit reports, 3(xviii) resignation of statutory auditors.
7. **Consolidated financial statements:** only CARO 3(xxi) is included.
8. **Limited reviews:** CARO, IFC and the misstatements annexure are excluded, and audit wording in Sections 2 to 6 switches to review wording.
