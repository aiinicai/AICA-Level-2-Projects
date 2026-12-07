# AI Notice Reply Assistant: AICA Level 2 Capstone Project

**Participant:** CA Mrinal Varun, Jabalpur, Madhya Pradesh **Course:** AI for Chartered Accountants (AICA), Level 2, Batch L2B113 **Project:** an AI-assisted **Income-tax Notice Reply Drafting Tool**

**Demo video:** https://drive.google.com/file/d/15TdKyE3W3qGplSfUWTlfx4gC8cUN3HtA/view?usp=sharing

## What it does
In practice, a notice such as one under section 142(1) arrives as a PDF with a list of queries. Each query needs a point-wise reply in firm and courteous language, with tables and annexures, in the department's expected letter format. This tool removes the re-typing and the formatting work:

1. **Upload the notice.** A text PDF, or pasted text. The first screen asks only for this.
2. **Every query and sub-query appears as its own card**, in the notice's order, with a **proposed, editable answer**. The starter answer names what the query asks for (for example, bank statements) and contains only `[placeholders]`. It never states a fact about the assessee.
3. **Table area.** Where the notice prints a table format, the columns are pre-filled. Otherwise a table can be inserted, pasted from Excel, or imported from CSV.
4. **Attachments.** Each attachment gets an annexure number, and the enclosure sentence ("enclosed as Annexure 1 at Page No. __ to __ of this reply") is written for you.
5. **Choices per query:** applicable (reply now), not applicable (the reason is asked for), or reply at the next hearing (collected into one closing sentence).
6. **Output.** A Word (.docx) reply in the department's letter format: addressee from the notice, Name / Asst Year / PAN / Date of Hearing, Subject line, replies numbered by the notice's own query numbers (the query text is not repeated), closing paragraph and signatory, plus an annexure index. Files are named `PAN_AssessmentYear_Section_NoticeDate`.
7. **Nothing is approved automatically.** A reply cannot be marked Approved while placeholders, missing annexures or unfilled page numbers remain. Only the reviewing CA approves.

It also offers an optional web-research panel for one issue at a time (only the issue text is sent, after a check that no PAN or name is in it) and an optional AI reading mode for scanned notices.

## How it was built
The application was built through **prompt-driven development with an AI assistant** (Claude by Anthropic). The drafting rules were first written as a master drafting prompt, and the tool was then refined over many iterations, each driven by a request from the CA and tested against fictitious notices (and, privately, against the layout of real notices). The prompts are in `02_Prompt_Files`.

**Technology:** HTML, CSS and JavaScript only (no server, no database, no installation). A built-in rule-based notice reader, a small Word (.docx) writer written for this project, and the browser's local storage. Optional: pdf.js for reading PDFs. **Quality:** 71 automated browser checks pass; see `05_Supporting_Documents/05_Automated_Test_Results.txt`.

## Folder guide
| Folder | Contents |
|---|---|
| `01_Project_Summary` | Project Summary Document (Word) |
| `02_Prompt_Files` | The drafting prompt, and a log of the prompts used to build and refine the app |
| `03_Example_Files` | Two fictitious notices (one as a PDF), a sample Word reply, a sample saved work file, and a worked-example walkthrough |
| `04_Executable_Files` | The application with a one-click launcher (`start_app.bat`) and `00_HOW_TO_RUN.txt` |
| `05_Supporting_Documents` | Architecture, user guide, privacy and data handling, safeguards and limitations, test results |

## Quick start
1. Use Google Chrome or Microsoft Edge. Nothing needs to be installed.
2. Copy `04_Executable_Files` to your computer.
3. Double-click `start_app.bat`.

The browser opens the app. Click **Try with a demo notice**, or **Demo 2: section 142(1) notice (ABCDE)**. To try a PDF, upload `03_Example_Files/Demo2_Dummy_Notice_142_1_ABCDE.pdf`.

*All data in this repository is fictitious sample data (names such as ABCDE, PAN PPPPPXXXXP). No client data is included. The tool runs in the browser, and a notice is not sent anywhere unless the user chooses an optional AI feature.*
