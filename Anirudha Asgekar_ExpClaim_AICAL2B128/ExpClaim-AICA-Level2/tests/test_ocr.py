"""End-to-end OCR of a UPI screenshot. Skipped when Tesseract is not installed."""
import io

import pytest
from PIL import Image, ImageDraw, ImageFont

from expclaim.importers import upi

pytestmark = pytest.mark.skipif(not upi.ocr_available(), reason="Tesseract not installed")


def _screenshot() -> bytes:
    img = Image.new("RGB", (900, 620), "white")
    d = ImageDraw.Draw(img)
    font = ImageFont.load_default(size=34)
    for i, t in enumerate(["Payment successful", "₹840.00", "Paid to CAFE MOCHA PUNE", "03 Nov 2026, 1:15 pm",
                           "UPI transaction ID: 631512345672"]):
        d.text((40, 50 + i * 100), t, fill="black", font=font)
    buf = io.BytesIO()
    img.save(buf, "PNG")
    return buf.getvalue()


def test_ocr_reads_upi_reference_and_date():
    text = upi.ocr_image(_screenshot())
    out = upi.parse_upi_text(text)
    assert out["upi_ref"] == "631512345672"
    assert out["amount"] == 84000                     # read even when OCR drops the Rupee sign
    assert out["txn_date"] == "2026-11-03"
    assert out["payee"] and "CAFE MOCHA" in out["payee"].upper()
