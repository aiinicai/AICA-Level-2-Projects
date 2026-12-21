# RC7 user guide — synthetic data only
1. Open the complete CA-Anonymisation folder and double-click CA-Anonymisation.exe. Keep _internal alongside it. No separate Python installation was needed in the second laptop test.
2. Click Select synthetic files and choose fixtures/synthetic_basic.pdf from the extracted source package. Leave optional fields blank and financial mode off for the standard demo.
3. Click Process to local review folder and choose a dedicated output root. Inspect review_001/output_001.pdf and review.json. Compare original and output, check all pages and identifiers; zero residual candidates is not approval. Use Review outputs and Check approval as appropriate.
4. Click Save private vault. Choose a separate private directory outside the output root, save Case_001.vault, enter and confirm a nonempty password. Blank cancels saving. Keep the vault and password separate from shared outputs.
5. Click Restore AI reply. Choose current mapping or Open saved private vault; select the matching vault and enter its password if applicable. Paste a synthetic response containing the exact alias and click Restore pasted reply. Compare the restored name and amounts. Keep restored text confidential.
6. Before switching cases, save the vault if needed, then use New private case (clear mapping). Never mix case mappings.

For offline demonstrations use a simulated AI response. Do not send real client data, vaults or restored text to AI. OCR requires separate local Tesseract; financial mode is experimental.
