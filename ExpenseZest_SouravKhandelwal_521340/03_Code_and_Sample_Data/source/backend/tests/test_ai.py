from datetime import date

from expensezest.ai import extract, type_model
from expensezest.models import ExpenseType


def test_extract_fields_from_typical_receipts():
    text = ("Hotel Grand Residency\nTax Invoice\nInvoice No: HGR/2026/0042\nDate: 12-Oct-2026\n"
            "Room charges 2 nights 6000.00\nCGST 360.00\nSGST 360.00\nGrand Total Rs. 6,720.00")
    f = extract.extract_fields(text, base_currency="INR", locale="en-IN")
    assert f["amount"] == "6720.00"
    assert f["invoice_date"] == "2026-10-12"
    assert f["invoice_number"] == "HGR/2026/0042"
    assert f["currency"] == "INR"
    assert f["vendor"] == "Hotel Grand Residency"


def test_extract_us_dates_and_dollars():
    f = extract.extract_fields("Delta Air Lines\nConfirmation PNR: GH7KQ2\nDate 10/02/2026\nTotal $412.30",
                               base_currency="INR", locale="en-US")
    assert f["currency"] == "USD" and f["amount"] == "412.30"
    assert f["invoice_date"] == "2026-10-02"


def test_amount_ignores_tax_lines_and_years():
    f = extract.find_amount("Subtotal 800.00\nGST 144.00\nYear 2026\nAmount Due\n944.00")
    assert str(f) == "944.00"


def test_type_fields_from_text():
    fields = [{"key": "bandwidth_mbps", "type": "number"},
              {"key": "vehicle_type", "type": "select", "options": ["2-wheeler", "4-wheeler"]}]
    out = extract.extract_type_fields("Fibre plan 300 Mbps. Parking for 4-wheeler", fields)
    assert out == {"bandwidth_mbps": "300", "vehicle_type": "4-wheeler"}


def test_keyword_prediction_before_learning(db):
    preds = type_model.predict(db, "Uber trip from airport, driver Ramesh, 18 km")
    assert preds and preds[0]["name"] == "Cab/Taxi" and preds[0]["source"] in ("keywords", "model")


def test_model_learns_from_confirmed_lines(db, monkeypatch, tmp_path):
    monkeypatch.setattr(type_model, "MODEL_PATH", tmp_path / "m.joblib")
    type_model._cache.clear()
    types = {t.name: t.id for t in db.query(ExpenseType)}
    # an organization-specific vendor that keywords cannot know
    rows = [(f"Zephyr Hospitality folio {i} room night", types["Lodging"]) for i in range(8)] + \
           [(f"Quickbite cafeteria token {i} thali", types["Meals"]) for i in range(8)]
    monkeypatch.setattr(type_model, "training_rows", lambda _db: rows)
    run = type_model.train(db)
    assert run.status == "ok" and run.samples == 16
    preds = type_model.predict(db, "Zephyr Hospitality folio 99")
    assert preds[0]["name"] == "Lodging" and preds[0]["source"] == "model"
    db.rollback()
    type_model._cache.clear()
