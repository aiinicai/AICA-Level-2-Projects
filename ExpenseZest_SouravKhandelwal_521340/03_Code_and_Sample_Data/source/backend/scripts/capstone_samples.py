"""Produce anonymized sample receipts and the tool's real outputs for the capstone submission.

Run from the backend folder after loading the demo organization:
    .venv\\Scripts\\python scripts\\capstone_samples.py <output folder>

It creates fictitious receipts (PDF and one photo-style PNG), runs them through the same reading,
extraction and prediction code the application uses, and writes the results to sample_outputs.json.
It also records policy-validation and risk results from the demo database. It changes no data.
"""
from __future__ import annotations

import io
import json
import shutil
import sys
import time
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from reportlab.lib.pagesizes import A5  # noqa: E402
from reportlab.pdfgen import canvas  # noqa: E402
from sqlalchemy import select  # noqa: E402

from expensezest.ai import extract, reader, type_model  # noqa: E402
from expensezest.ai.risk import employee_risk, report_risk  # noqa: E402
from expensezest.config import EXPORT_DIR  # noqa: E402
from expensezest.db import SessionLocal  # noqa: E402
from expensezest.models import LineItem, Report, User  # noqa: E402

TODAY = date.today()
D1, D2, D3 = TODAY - timedelta(days=6), TODAY - timedelta(days=12), TODAY - timedelta(days=20)

# Fictitious vendors only. Every receipt is stamped as a sample document.
RECEIPTS = [
    ("01_restaurant.pdf", "Spice Route Kitchen", [
        "Tax Invoice", f"Invoice No: SRK-2611", f"Date: {D1:%d-%b-%Y}", "Table 7  Covers 2",
        "Paneer tikka, dal, rotis", "Sub Total 1,600.00", "CGST 2.5% 40.00", "SGST 2.5% 40.00",
        "Grand Total Rs. 1,680.00"]),
    ("02_cab.pdf", "Metro Cabs Trip Receipt", [
        f"Trip ID: MC88213", f"Date: {D2:%d/%m/%Y}", "Pickup: Airport T2  Drop: Business Park",
        "Distance 18.4 km", "Ride fare 612.00", "Total Paid Rs. 612.00"]),
    ("03_airfare.pdf", "SkyHigh Airways", [
        "E-ticket  PNR QX12AB", f"Booking No: SH-554120", f"Date of issue: {D3:%d %b %Y}",
        "DEL to BOM  Economy", "Departure 07:15  Baggage 15 kg", "Base fare 5,450.00", "Taxes 912.00",
        "Total Amount Payable INR 6,362.00"]),
    ("04_broadband.pdf", "FiberLink Broadband", [
        f"Bill No: FL/2026/88412", f"Bill Date: {D2:%d-%m-%Y}", "Broadband plan 200 Mbps unlimited",
        "Billing cycle monthly", "Amount Due Rs. 1,180.00"]),
    ("05_hotel.pdf", "Harbour View Hotel", [
        f"Folio No: HV-30017", f"Date: {D3:%d-%b-%Y}", "Room charges 2 nights", "Guest folio  Check out",
        "Net Amount 9,440.00"]),
]
PHOTO = ("06_parking_photo.png", "City Centre Parking", [
    f"Receipt No: CCP-7781", f"Date: {D1:%d-%m-%Y}", "Vehicle: 4-wheeler", "Entry 09:12  Exit 18:40",
    "Parking fee", "Total Rs. 240.00"])
STAMP = "SAMPLE DOCUMENT - NOT A REAL RECEIPT"


def make_pdf(path: Path, vendor: str, lines: list[str]) -> None:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=A5)
    c.setFont("Helvetica-Bold", 14)
    c.drawString(36, 540, vendor)
    c.setFont("Helvetica", 10)
    y = 512
    for text in lines + [STAMP]:
        c.drawString(36, y, text)
        y -= 16
    c.save()
    path.write_bytes(buf.getvalue())


def make_png(path: Path, vendor: str, lines: list[str]) -> None:
    img = Image.new("RGB", (620, 420), "white")
    d = ImageDraw.Draw(img)
    try:
        big, small = ImageFont.truetype("arial.ttf", 26), ImageFont.truetype("arial.ttf", 20)
    except OSError:
        big = small = ImageFont.load_default()
    d.text((30, 24), vendor, fill="black", font=big)
    y = 72
    for text in lines + [STAMP]:
        d.text((30, y), text, fill="black", font=small)
        y += 40
    img = img.rotate(1.5, expand=True, fillcolor="white")  # slightly skewed, like a phone photo
    img.save(path)


def analyse(db, path: Path, ctype: str) -> dict:
    t0 = time.perf_counter()
    text = reader.read_text(path, ctype)
    fields = extract.extract_fields(text, base_currency="INR", locale="en-IN")
    preds = type_model.predict(db, type_model.line_text(text, "", fields.get("vendor") or ""))
    return {"file": path.name, "reader": "OCR" if ctype != "application/pdf" else "PDF text layer",
            "extracted_text": text, "fields": fields, "type_predictions": preds,
            "autofilled_type": preds[0]["name"] if preds and preds[0]["confidence"] >= 0.55 else None,
            "seconds": round(time.perf_counter() - t0, 2)}


def main(out: Path) -> None:
    rdir = out / "receipts"
    rdir.mkdir(parents=True, exist_ok=True)
    db = SessionLocal()
    try:
        results = {"generated_on": TODAY.isoformat(), "note": "Fictitious data. Produced by the application's own code.",
                   "receipt_analysis": [], "policy_validation": [], "risk": {}}
        for name, vendor, lines in RECEIPTS:
            make_pdf(rdir / name, vendor, lines)
            results["receipt_analysis"].append(analyse(db, rdir / name, "application/pdf"))
        make_png(rdir / PHOTO[0], PHOTO[1], PHOTO[2])
        results["receipt_analysis"].append(analyse(db, rdir / PHOTO[0], "image/png"))

        # Policy validation as recorded on demo claims: one example per outcome and type
        seen = set()
        for li in db.scalars(select(LineItem).order_by(LineItem.id)).unique():
            key = (li.policy_status, li.expense_type.name if li.expense_type else None)
            if key in seen or li.policy_status not in ("Compliant", "Exception", "Incomplete"):
                continue
            seen.add(key)
            results["policy_validation"].append({
                "claim": f"EXP-{li.report_id:05d}", "expense_type": key[1], "expense_date": str(li.expense_date),
                "amount": str(li.amount), "currency": li.currency, "type_fields": li.extra,
                "policy_status": li.policy_status, "policy_detail": li.policy_detail})
        # Risk: every demo employee, and each report awaiting review
        for u in db.scalars(select(User).order_by(User.username)):
            results["risk"].setdefault("employees", []).append({"employee": u.full_name, **employee_risk(db, u).as_dict()})
        for r in db.scalars(select(Report).where(Report.status.in_(["Pending Manager", "Pending AP"]))).unique():
            results["risk"].setdefault("reports_awaiting_review", []).append(
                {"claim": f"EXP-{r.id:05d}", "title": r.title, **report_risk(db, r).as_dict()})
        (out / "sample_outputs.json").write_text(json.dumps(results, indent=2, default=str), encoding="utf-8")
    finally:
        db.rollback()
        db.close()

    # One exported claim: Excel register and Tally XML
    batches = sorted(p for p in EXPORT_DIR.glob("*") if p.is_dir())
    if batches:
        edir = out / "export_example"
        edir.mkdir(exist_ok=True)
        for f in batches[-1].iterdir():
            shutil.copy2(f, edir / f.name)
    print(f"Samples written to {out}")


if __name__ == "__main__":
    main(Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT.parent / "capstone" / "sample_data")
