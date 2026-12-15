# Bank Statement Categoriser

A Windows desktop app that reads bank statements, sorts every transaction into
receipt and payment heads, and writes an Excel workbook with live formulas.
Built for Indian bank statements and accounting practice.

**Author:** Deven Sheth

## What it does

- Reads PDF, Excel (`.xlsx`, `.xls`) and CSV statements, including
  password-protected PDFs and workbooks with several worksheets.
- Reads scanned PDFs with the OCR engine built into Windows 10/11. Java,
  Ghostscript and Tesseract are not needed.
- Checks each row against the running balance and highlights rows that do not
  agree.
- Categorises with a 182-row narration guide
  ([docs/categorisation_guide.md](docs/categorisation_guide.md)) plus rules
  learned for each client. Anything it cannot identify goes to **Suspense**, so
  no row is left uncategorised.
- Builds the list of heads from the client's own transactions, or uses a fixed
  list that you type.
- Treats a transfer as Contra only when the other side is the client's own
  account, not just because the client's name appears in the narration.
- Keeps savings interest, FD/TD interest and other interest apart, and puts
  reversed entries in their own column.
- Writes one sheet per bank account, plus Summary and Verification sheets.
- Never changes the original statement files.

## Run it

You need Windows 10/11 and Python 3.10 or newer.

```
pip install -r requirements.txt
python bank_statement_categoriser.py
```

You can also open `bank_statement_categoriser.py` in IDLE and press F5. If a
library is missing, the app installs it on the first run.

## Use it

1. **Files:** add or drag in the statements and enter the client's name when asked.
2. **Client & Categories:** check the own account numbers, name variations and heads.
3. **Process:** every transaction gets a head.
4. **Review:** correct Suspense and low-confidence rows. A correction can be
   applied to similar narrations and remembered for that client.
5. **Export:** check the verification panel and save the workbook.

The **PDF to Excel** page converts a PDF statement without categorising it.

## Privacy

- Statements are processed on your own computer.
- AI suggestions are off by default and need your own Anthropic API key. When
  you use them, only the narrations of Suspense rows are sent, with digits
  masked and the client's name replaced, along with the list of head names and
  descriptions. Other people's names in a narration can still be sent.
  Suggestions are never applied without your approval.
- Client profiles, settings and the log are saved next to the script. They can
  hold client data, so `.gitignore` excludes them, along with statements and
  output workbooks. Do not commit real client files.

## Tests

The sample statements in `tests/` are invented.

```
python tests/run_headless_test.py
python tests/gui_smoke_test.py
```

`tests/make_test_data.py` recreates the samples (needs `requirements-dev.txt`).

## Build a single .exe

```
pip install pyinstaller
pyinstaller --onefile --windowed --name "Bank Statement Categoriser" --collect-all customtkinter --collect-all tkinterdnd2 --collect-all winrt --collect-all pypdfium2 --collect-all pypdfium2_raw --collect-data pdfminer --collect-all anthropic --collect-all pydantic --collect-all pydantic_core --collect-all jiter --hidden-import xlrd bank_statement_categoriser.py
```

The `.exe` keeps its profiles, settings and log in
`%LOCALAPPDATA%\Bank Statement Categoriser`.

## Note

Automatic categories are a starting point. Review the Suspense rows and the
balance-check warnings before relying on a workbook.
