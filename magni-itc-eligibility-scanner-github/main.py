"""
Magni ITC Eligibility Scanner - Sample Invoice Scanner & ITC Preview.

Reads sample GST invoice PDFs in ./data/, extracts key invoice fields
(GSTINs, dates, amounts, and purchase descriptions), and previews the
applicable CGST Input Tax Credit (ITC) eligibility check.
Pass --launch to open the installed desktop application.
"""
import os
import re
import sys
import subprocess

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
CLIENT_EXE = os.path.join(os.path.dirname(BASE_DIR), "Magni ITC Eligibility Scanner.exe")

GSTIN_RE = re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")
DATE_RE = re.compile(
    r"\b(?:\d{1,2}/\d{1,2}/\d{2,4}|\d{1,2}-\d{1,2}-\d{2,4}|\d{1,2}\.\d{1,2}\.\d{2,4}|\d{4}-\d{2}-\d{2}|\d{1,2}\s+[A-Za-z]{3,9}\s+\d{4})\b"
)
TOTAL_RE = re.compile(r"(?:grand\s*total|invoice\s*total|total\s*amount|total)\s*[:\-]?\s*(?:rs\.?|inr|₹)?\s*([\d,]+\.\d{2}|[\d,]+)", re.I)

ITC_RULES = [
    ("food_catering", re.compile(r"\b(canteen|catering|food|meal|lunch|dinner|snacks)\b", re.I),
     "BLOCKED u/s 17(5)(b)(i) unless obligatory under law (e.g. Factories Act)"),
    ("motor_vehicle", re.compile(r"\b(car|suv|motor\s*vehicle|cab|taxi|rent-a-cab)\b", re.I),
     "RESTRICTED u/s 17(5)(a)/(b) unless used for permitted taxable transport/training/resale"),
    ("construction", re.compile(r"\b(renovation|works\s*contract|civil\s*work|building|interior)\b", re.I),
     "BLOCKED u/s 17(5)(c)/(d) for immovable property (except plant & machinery)"),
    ("gift_sample", re.compile(r"\b(gift|hamper|free\s*sample|diwali)\b", re.I),
     "BLOCKED u/s 17(5)(h) for gifts and free samples"),
    ("capital_goods", re.compile(r"\b(laptop|computer|machinery|server|equipment)\b", re.I),
     "ELIGIBLE u/s 16(1) (verify no income-tax depreciation claimed on GST u/s 16(3))"),
]


def extract_pdf_text(pdf_path):
    """Extract embedded text from a PDF using pypdfium2 or PyMuPDF if available."""
    try:
        import pypdfium2 as pdfium
        doc = pdfium.PdfDocument(pdf_path)
        return "\n".join(page.get_textpage().get_text_range() for page in doc).strip()
    except ImportError:
        pass

    try:
        import pymupdf
        doc = pymupdf.open(pdf_path)
        return "\n".join(page.get_text() for page in doc).strip()
    except ImportError:
        raise RuntimeError("Install pypdfium2 or pymupdf (see requirements.txt) to read PDFs.")


def assess_itc_preview(text):
    """Return a concise CGST ITC eligibility note based on extracted invoice text."""
    hits = [note for _, rx, note in ITC_RULES if rx.search(text)]
    if hits:
        return hits[0]
    if re.search(r"\b(igst|cgst|sgst)\b", text, re.I):
        return "ELIGIBLE u/s 16(1)-(2) subject to GSTR-2B reflection & business use"
    return "NO TAX / CHECK DOCUMENT (verify tax invoice & GSTIN u/s 16(2), Rule 36)"


def preview_data_pdfs():
    if not os.path.isdir(DATA_DIR):
        print(f"Data folder not found: {DATA_DIR}")
        return
    pdfs = sorted(f for f in os.listdir(DATA_DIR) if f.lower().endswith(".pdf"))
    if not pdfs:
        print(f"No PDF files found in {DATA_DIR}")
        return

    print(f"Magni ITC Eligibility Scanner — Scanning {len(pdfs)} sample invoice(s) in ./data/\n")
    for name in pdfs:
        path = os.path.join(DATA_DIR, name)
        text = extract_pdf_text(path)
        print(f"=== {name} ===")
        if not text:
            print("  Type            : Scanned/image PDF (no embedded text)")
            print("  OCR / Action    : Handled via Tesseract OCR in the full desktop client\n")
            continue

        gstins = sorted(set(GSTIN_RE.findall(text.upper())))
        dates = sorted(set(DATE_RE.findall(text)))
        totals = TOTAL_RE.findall(text)
        itc_note = assess_itc_preview(text)
        print(f"  GSTINs detected : {', '.join(gstins) if gstins else 'None'}")
        print(f"  Dates detected  : {', '.join(dates[:4]) if dates else 'None'}")
        print(f"  Total detected  : {totals[-1] if totals else 'Not matched'}")
        print(f"  ITC Assessment  : {itc_note}\n")


def main():
    if "--launch" in sys.argv:
        if os.path.isfile(CLIENT_EXE):
            subprocess.Popen([CLIENT_EXE], cwd=os.path.dirname(CLIENT_EXE))
            print(f"Launched {CLIENT_EXE}")
            return
        print(f"Client executable not found at: {CLIENT_EXE}")
        sys.exit(1)
    preview_data_pdfs()


if __name__ == "__main__":
    main()
