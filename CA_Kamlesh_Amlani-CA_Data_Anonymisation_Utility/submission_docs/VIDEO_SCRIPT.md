# Suggested video demonstration — 4–5 minutes

Show your face and application screen; use synthetic files only. Duration is suggested, not an ICAI requirement verified from the form.

**Opening (30 seconds):** I am CA Kamlesh Amlani. My AICA Level 2 Capstone project is the CA Data Anonymisation Utility, an offline prototype designed to reduce confidential data exposure when Chartered Accountants use AI tools.

**Problem and design (45 seconds):** Tax and audit documents contain personal and financial identifiers. The utility detects selected identifiers, replaces them with aliases, and creates a local review copy. Reversible mapping stays private. This is pseudonymisation, not a guarantee of anonymity. I developed the workflow with AI assistance from ChatGPT and Claude.

**Live demonstration (2 minutes):** Launch RC7. Open fixtures/synthetic_basic.pdf locally and show the fictional identifiers. Select it in the utility, leave optional fields blank and financial mode off, and process into a new local review folder. Open the output PDF. Show full and abbreviated names, PAN, TAN, bank account aliases and unchanged financial amounts. Open review.json and explain review_required and zero residual candidates. If rehearsed successfully, demonstrate restoring a copied alias using the current case mapping in Restore AI reply. Do not display or upload real vaults.

**Testing and limitations (45 seconds):** On Windows, 104 automated tests passed, none failed and three were skipped because of symbolic-link permissions and missing OCR. The synthetic PDF acceptance test succeeded. The portable executable also ran on a second laptop in airplane mode without an accessible Python installation, after correcting a missing compatibility DLL. Manual review remains essential. OCR, wider file coverage and production security validation remain future work.

**Closing (15 seconds):** The objective is responsible AI adoption with local control over confidential information. Thank you.

Private rehearsal may proceed now. Publish only after the final publication candidate is approved; if the PDF notice correction changes the version, use the final version and updated results.
