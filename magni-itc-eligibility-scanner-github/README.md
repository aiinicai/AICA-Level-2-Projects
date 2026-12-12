# Magni ITC Eligibility Scanner

**Author:** Gurpreet Kaur

## What This Project Does
Magni ITC Eligibility Scanner is an offline GST invoice scanner and purchase-level Input Tax Credit (ITC) eligibility checker built for Indian GST compliance. It reads digital and scanned PDF/image invoices to extract invoice numbers, dates, supplier names, GSTINs, and tax amounts. Based on CGST Act rules (Sections 16 and 17, including blocked credits u/s 17(5)), it determines ITC eligibility and exports reports and accounting journal entries.

## Tools & Languages Used
- **Language:** Python 3
- **PDF & OCR:** `pypdfium2`, `Pillow`, `pytesseract`, Tesseract OCR
- **Reports & Voice Dictation:** `reportlab`, `python-docx`, `uharfbuzz`, `faster-whisper`, `sounddevice`
- **Desktop GUI & Packaging:** `tkinter`, PyInstaller

## How to Run It
1. Install the required packages:
   ```bash
   pip install -r requirements.txt
   ```
2. Run the sample PDF scanner on the invoices in `data/`:
   ```bash
   python main.py
   ```
3. To launch the installed desktop application (if `Magni ITC Eligibility Scanner.exe` is in the parent folder):
   ```bash
   python main.py --launch
   ```

## Documentation
- See [SOP.md](SOP.md) for the step-by-step Standard Operating Procedure with workflow diagrams and sample invoice walkthroughs.
