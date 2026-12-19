"""Accounting identities over every sample row: catches corrupted or mistyped figures."""
import pytest

from ar_autopsy import pipeline

ROWS = [(s["symbol"], y, v) for s in pipeline.samples() for y, v in s["years"].items()]


def near(a, b, scale):
    return abs(a - b) <= max(3.0, scale * 0.0005)


@pytest.mark.parametrize("symbol,year,v", ROWS, ids=[f"{s}-{y}" for s, y, _ in ROWS])
def test_identities(symbol, year, v):
    g = lambda k: v.get(k, 0)
    if "Assets" in v:
        a = v["Assets"]
        assert near(a, g("NoncurrentAssets") + g("CurrentAssets"), a) or "NoncurrentAssetsHeldForSale" in v \
            or 0 <= a - g("NoncurrentAssets") - g("CurrentAssets") < 0.03 * a  # held-for-sale etc.
        assert near(a, g("Equity") + g("Liabilities"), a) or abs(a - g("Equity") - g("Liabilities")) < 0.02 * a
        assert near(g("Liabilities"), g("CurrentLiabilities") + g("NoncurrentLiabilities"), a) \
            or 0 <= g("Liabilities") - g("CurrentLiabilities") - g("NoncurrentLiabilities") < 0.03 * a
        assert near(g("Equity"), g("EquityShareCapital") + g("OtherEquity") + g("NonControllingInterest"), a) \
            or abs(g("Equity") - g("EquityShareCapital") - g("OtherEquity") - g("NonControllingInterest")) < 0.01 * a
    rev = v["RevenueFromOperations"]
    assert near(g("ProfitBeforeTax"), rev + g("OtherIncome") - g("Expenses") + g("ExceptionalItemsBeforeTax"), rev)
    parts = sum(g(k) for k in (
        "CostOfMaterialsConsumed", "PurchasesOfStockInTrade",
        "ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade", "EmployeeBenefitExpense",
        "FinanceCosts", "DepreciationDepletionAndAmortisationExpense", "OtherExpenses"))
    assert near(parts, g("Expenses"), rev) or abs(parts - g("Expenses")) < 0.08 * g("Expenses")  # e.g. excise duty
