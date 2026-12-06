# User guide

**Install** Python 3.12 (recommended; 3.10-3.13 work; 3.14+ is too new for some libraries). Run `run_app.bat` (Windows) or `./run_app.sh`. The first start installs packages. Browser opens at http://localhost:8501. Scanned-image OCR needs Python < 3.13 (RapidOCR) or Tesseract; text PDFs work everywhere.

**Your own data** (Data & Settings -> Upload my files)
- Trial balance (required): Period, Account Code, Account Name, Debit, Credit [, Business Unit]. YTD or monthly balances are detected.
- Budget: Period, Account Code, Budget Amount [, Business Unit].
- Sub-ledgers workbook: sheets AR_Open_Items, AP_Open_Items, Inventory (+ Customer_Master, Vendor_Master).
- Payment history: needed for the payment-delay model.
- Invoices/bank statements: PDF, PNG or JPG. Policies: PDF, Word, text, markdown (use "THRESHOLD key = value unit" lines to drive agent tests).

**AI engines**: free keyless online service (default), your own OpenAI-compatible key (Groq, OpenRouter, Gemini, OpenAI), or offline analyst. Any failure falls back to offline automatically.

**Reports**: Board Pack & Reports -> Generate; downloads PPTX, DOCX, XLSX.

**Tests**: `pip install -r requirements-dev.txt` then `pytest -q`.
