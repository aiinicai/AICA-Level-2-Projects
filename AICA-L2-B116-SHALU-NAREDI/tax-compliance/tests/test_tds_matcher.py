from tax_tds.matcher import reconcile


def test_reconcile_missing_26as():
    ledger = [
        {
            "deductor_name": "Bank",
            "deductor_pan": "AAAAA0000A",
            "section": "194A",
            "amount": 1000,
            "quarter": "Q1",
            "rate": 10,
            "gross_amount": 10000,
        }
    ]
    summary, exc = reconcile(ledger, [], [], [])
    assert summary["matched"] == 0
    assert any(e["category"] == "missing_26as_credit" for e in exc)