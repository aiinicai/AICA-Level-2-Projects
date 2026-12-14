# User Guide - AI-Powered MRL Generator

## 1. One-time setup (Windows)
1. Install Python 3.10 or later from python.org. During installation tick **"Add Python to PATH"**.
2. Open the project folder and double-click **install.bat**. Wait until it says "Installation finished".
3. (Optional) Get a free Gemini API key from Google AI Studio. Without a key the app still works; AI items appear as pink placeholders.

## 2. Start the app
Double-click **run.bat**. The app opens in your browser. Keep the black window open while you use the app; close it to stop.

## 3. Prepare the CARO questionnaire (when CARO applies)
1. In the app sidebar click **CARO questionnaire template (Word)** to download it.
2. Go through each row with management. In **Management response** enter exactly one of:
   - **Agreed** - the standard representation is correct.
   - **Exception** - enter the facts (amounts, parties, dates) in **Details / exceptions**.
   - **Not applicable** - the clause does not apply to the Company.
3. Do not add, delete or merge rows or columns. The app rejects a questionnaire whose structure has been changed.
4. Answer 3(xxi) only for consolidated financial statements.

## 4. Generate the letter
1. **Sidebar:** paste the Gemini API key (optional).
2. **Engagement details:** company name, type, framework (Ind AS / AS), engagement (statutory audit / limited review), standalone or consolidated, period end, Board meeting date, date of letter, audit firm name and city.
3. **Applicability:** tick Audit Committee, CARO 2020, IFC reporting and uncorrected misstatements as relevant. (CARO and IFC are disabled for limited reviews.)
4. **CARO questionnaire:** upload the filled Word file. If none is uploaded, standard no-exception wording is used and flagged green.
5. **Specific matters:** one per line (e.g. pending litigation). Gemini drafts a representation for each.
6. Click **Generate MRL**.

## 5. Review the output
Two Word files are offered:
- **Review copy** - flagged paragraphs are highlighted and carry a Word comment:
  - Yellow: AI-generated wording - check facts, amounts and applicability.
  - Pink: exception inserted as given (AI unavailable) - reword.
  - Green: CARO wording not backed by a questionnaire response - confirm with management.
- **Clean copy** - same text without highlights or comments, for printing on the Company's letterhead and signature.

The screen also lists every flagged item. Make any corrections in the clean copy before it is issued.

## 6. Troubleshooting
| Message | What to do |
|---|---|
| "'python' is not recognized" | Reinstall Python with "Add Python to PATH" ticked |
| "The CARO table was not found..." / "Rows ... were added, deleted..." | Start again from the template in the sidebar |
| "Please correct the questionnaire" | Fix the listed clauses (invalid response, or Exception without details) |
| "AI not used (...)" warning | Check the API key and internet connection; the letter is still generated with pink placeholders |
