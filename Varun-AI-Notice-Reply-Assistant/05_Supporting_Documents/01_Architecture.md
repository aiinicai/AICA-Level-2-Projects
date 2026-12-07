# Architecture

The app is a static web page. There is no server and no database.

| File (in `04_Executable_Files/notice-reply-app`) | Role |
|---|---|
| `index.html`, `style.css` | Screens: upload first, then the query cards, with a details bar for the letter |
| `parser.js` | Built-in notice reader. Splits the text into queries and sub-queries, detects table formats, reads the details (name, PAN, A.Y., date, section, DIN, office) and drafts the starter answers |
| `app.js` | State, cards, tables, attachments, approval checks, research panel, Word and text export, file saving |
| `docx.js` | A small Word (.docx) writer: paragraphs, tables and a zip container, no libraries |
| `demo.js`, `demo2.js` | Two fictitious notices |
| `lib/` | Optional local copy of pdf.js for offline PDF reading |

## Flow
1. **Read.** A text PDF is read with pdf.js in the browser (lines grouped by position, table cells separated by `|`). Pasted text is used as it is. Hindi lines of bilingual notices are skipped.
2. **Parse.** `parser.js` numbers queries from the annexure, handles sub-items (a), (i) and numbered sub-lists, recognises "in the following format" tables, and stops at the closing request. It never invents a query.
3. **Draft.** Each query gets a starter answer built from the query's own words and `[placeholders]`.
4. **Review.** The CA edits answers, adds tables and attachments, sets applicability and status. Checks block approval while problems remain.
5. **Export.** A Word reply in the letter format, a text copy, and a saved work file.

## Data
The state is one JSON object saved in the browser's local storage, and in the saved work file: details, queries (wording, reply, table, attachment names, notes, status). Attached files themselves are not stored.

## Optional services (off unless the user chooses them)
- pdf.js and an Excel-reading library are loaded from a public server if no local copy exists. Only the library is fetched.
- AI reading of scanned notices, and AI web research with an API key.
- Search buttons that open Google or Indian Kanoon with the issue text only.
