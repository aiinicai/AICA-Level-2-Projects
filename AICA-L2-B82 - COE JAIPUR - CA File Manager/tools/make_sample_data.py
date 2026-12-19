"""Creates a small MESSY demo folder (fictional clients) so you can try the app safely.
   python tools/make_sample_data.py C:/Temp/CAFM_Demo      then add the demo clients via templates/client_master_template.xlsx
"""
import os, sys, shutil, time
import pymupdf, openpyxl
from PIL import Image, ImageDraw

out = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "sample_data", "demo_drive")
os.makedirs(out, exist_ok=True)


def pdf(name, text):
    d = pymupdf.open(); p = d.new_page(); p.insert_text((50, 70), text, fontsize=10); d.save(os.path.join(out, name)); d.close()


pdf("download (1).pdf", "INDIAN INCOME TAX RETURN VERIFICATION FORM  ITR-V\nPAN: AAAPD0001D  Name: Alpha Demo Traders\nAssessment Year 2025-26\nAcknowledgement Number 123456789012345")
shutil.copy(os.path.join(out, "download (1).pdf"), os.path.join(out, "download (1) - Copy.pdf"))
pdf("form26as_alpha.pdf", "Form 26AS Annual Tax Statement\nPAN of Deductee: AAAPD0001D\nFinancial Year 2024-25")
pdf("GSTR3B_Apr25.pdf", "FORM GSTR-3B\nGSTIN 27AAAPD0001D1Z5  Alpha Demo Traders\nFinancial Year 2025-26  Period April")
pdf("bank stmt.pdf", "Statement of Account\nOpening Balance 10,000\nClosing Balance 52,000\nIFSC DEMO0001234\nPAN AAAPD0001D\nFY 2025-26")
pdf("Beta Demo Enterprises balance sheet 2024-25.pdf", "Beta Demo Enterprises Private Limited\nBalance Sheet as at 31st March 2025\nCIN U12345MH2010PTC123456\nPAN AAACD0002D")
pdf("scan0001.pdf", "an unreadable document with no identifiers")
for i, n in enumerate(["Final.xlsx", "Final2.xlsx", "Final_new.xlsx", "Final_latest.xlsx"]):
    wb = openpyxl.Workbook(); ws = wb.active
    for r in range(30):
        ws.append([f"ledger {r}", r * 11, "Alpha Demo Traders sales"])
    ws.append(["revision", i]); wb.save(os.path.join(out, n)); os.utime(os.path.join(out, n), (time.time() - 3000 + i * 600,) * 2)
img = Image.new("RGB", (400, 300), "white"); d = ImageDraw.Draw(img)
for k in range(12):
    d.rectangle([k * 30, k * 20, k * 30 + 60, k * 20 + 80], fill=(k * 20 % 255, 100, 255 - k * 15))
img.save(os.path.join(out, "receipt.png")); img.resize((200, 150)).save(os.path.join(out, "receipt_small.jpg"), quality=55)
open(os.path.join(out, "Tally Backup Alpha Demo Traders 15-04-2025.tbk"), "wb").write(os.urandom(6000))
open(os.path.join(out, "Tally Backup Alpha Demo Traders 30-06-2025.tbk"), "wb").write(os.urandom(6000))
open(os.path.join(out, "invoice.pdf.exe"), "wb").write(b"MZ" + b"\0" * 64)   # inert placeholder for the security checks
print("Demo drive created:", out)
print("Demo clients: Alpha Demo Traders PAN AAAPD0001D GSTIN 27AAAPD0001D1Z5 | Beta Demo Enterprises Private Limited PAN AAACD0002D CIN U12345MH2010PTC123456")
