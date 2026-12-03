# Notice Reply Workbench (web app)

Upload a notice, and every query and sub-query appears as its own card with an
editable proposed answer, a table area and space for attachments. It runs in
the browser: no server, no database, no install.

## Run it
- **On your computer:** open `index.html` in Chrome, Edge or Firefox.
- **On the web (GitHub Pages):** push this folder to a GitHub repository, then
  Settings > Pages > Deploy from a branch > choose the branch and the `/webapp`
  folder. The app is then served at `https://<your-username>.github.io/<repo>/`.

## How it works
1. **Upload the notice** (text PDF, photos of the pages, or a text file), or
   paste its text. "Try with a demo notice" loads a fictitious 36-item
   exemption-circle notice.
2. **Each query and sub-query gets a card** (62 in the demo), in the notice's
   order, with its numbering and notice page:
   - the query wording (sub-queries also show the main query they belong to);
   - a **proposed answer** you can edit. It contains only courteous framing and
     `[placeholders]`: no facts, figures or citations are invented;
   - a **table**. Where the notice gives a table format, its columns are
     pre-filled. Otherwise use "Insert table". Add rows and columns, paste from
     Excel, or import a CSV or Excel file;
   - **attachments**. Attach a document or type its name; it gets the next
     annexure number (editable), and the enclosure sentence is written into the
     answer ("... is enclosed as Annexure 3 at Page No. __ to __ of this
     reply"). Remove the attachment and the sentence is taken out;
   - **reviewer notes** that stay out of the reply;
   - a **status**: Draft, Information required or Approved.
3. **Export:** "Copy full reply", "Save as Word (.doc)" (answers, real tables and
   an index of annexures) or "Save work (.json)". Saved work can be loaded again.

## Checks
- Approval is blocked while `[placeholders]` remain, while the answer says
  "enclosed" with no attachment, while an attachment has no annexure number, and
  while the answer refers to a table that has not been inserted.
- Editing an approved answer returns it to Draft.
- Filter by status or "With placeholders"; jump to any query; collapse all.

## Reading the notice
- **Built-in reader (default for text notices):** works offline and cannot
  invent or drop queries. It finds numbered queries, lettered and numbered
  sub-queries, and table headings. Tested on the fictitious demo and on a real
  36-item exemption-circle notice (62 queries found, matching a manual count).
  Table headings that wrap onto two lines may need correcting; each card says
  to check them against the notice.
- **AI reading:** for photos of pages, or by choice ("Reading engine"). Inside
  claude.ai it uses Claude directly; elsewhere paste an API key, or use "Copy
  the prompt" with any AI tool and paste its JSON answer back.
- Scanned PDFs have no readable text: use photos with AI reading, or paste text.
  The PDF reader and Excel import load small libraries from a CDN, so they need
  an internet connection (everything else works offline).

## Files
| File | Purpose |
|---|---|
| `index.html`, `style.css` | Page and styling (phone friendly, light and dark) |
| `parser.js` | Notice reader and starter-answer templates |
| `app.js` | Cards, tables, attachments, checks, export |
| `demo.js` | Fictitious demo notice text |

## Safeguards
- It drafts for review. Facts, figures and legal authorities must be verified by
  the Chartered Accountant, and only the reviewer approves an answer.
- Attached files are not uploaded anywhere; only their names are kept in the
  browser, so keep the originals to compile the annexures.
- Saved work lives in this browser on this device; use "Save work (.json)" to
  move it.
- Do not commit a real notice or reply to a public repository, and do not load
  real client data on a shared device. API keys are kept only if you tick
  "Remember", and only in this browser. The demo data is fictitious.

## Demo notices
- **Demo 1**: fictitious 36-item notice for an education society (62 queries, with tables).
- **Demo 2**: fictitious bilingual-style section 142(1) notice. Assessee `ABCDE`, PAN `PPPPPXXXXP`, DIN `...0000000001(1)`. Also available as a PDF in `sample_data/Dummy_Notice_142_1_ABCDE.pdf` for testing PDF upload (it has an English text layer only).
