"""Historical ratio definitions and source calculations."""
import numpy as np
import pandas as pd


def health(history, profile):
    h = history.tail(12)
    start = history.iloc[max(0, len(history) - len(h) - 1)]
    end = h.iloc[-1]
    total = h.select_dtypes("number").sum()
    days = 30 * len(h)
    average = (start.drop("period").astype(float) + end.drop("period").astype(float)) / 2
    revenue, materials = total.revenue, total.materials
    gross = revenue - materials
    ebitda = gross - total.payroll - total.opex
    ebit = ebitda - total.depreciation
    profit = ebit - total.interest - total.tax
    debtor = ratio(average.receivables * days, revenue)
    creditor = ratio(average.payables * days, materials)
    inventory = ratio(average.inventory * days, materials)
    service = total.interest + total.principal
    assets = end.cash + end.receivables + end.inventory
    current = end.payables + min(end.debt, total.principal)
    wc = end.receivables + end.inventory - end.payables
    rows = [
        ("Gross profit margin", ratio(gross, revenue), "Gross profit / revenue", "%"),
        ("EBITDA margin", ratio(ebitda, revenue), "EBITDA / revenue", "%"),
        ("Operating profit margin", ratio(ebit, revenue), "EBIT / revenue", "%"),
        ("Net profit margin", ratio(profit, revenue), "Profit after tax / revenue", "%"),
        ("ROCE", ratio(ebit * 12 / len(h), average.equity + average.debt), "Annualised EBIT / average debt plus equity", "%"),
        ("ROE", ratio(profit * 12 / len(h), average.equity), "Annualised net profit / average equity", "%"),
        ("Current ratio", ratio(assets, current), "Current assets / payables and estimated current debt", "x"),
        ("Quick ratio", ratio(assets - end.inventory, current), "Liquid current assets / estimated current liabilities", "x"),
        ("Cash ratio", ratio(end.cash, current), "Closing cash / estimated current liabilities", "x"),
        ("Cash runway", ratio(max(0, end.cash), -total.cfo / len(h)), "Available cash / average negative monthly operating cash flow", "months"),
        ("Debtor days", debtor, "Average receivables / revenue × days", "days"),
        ("Creditor days", creditor, "Average payables / materials × days", "days"),
        ("Inventory days", inventory, "Average inventory / materials × days", "days"),
        ("Cash conversion cycle", debtor + inventory - creditor, "Debtor days plus inventory days less creditor days", "days"),
        ("Working capital requirement", wc, "Receivables plus inventory less payables", "INR"),
        ("Debt/equity", ratio(end.debt, end.equity), "Closing debt / closing equity", "x"),
        ("Interest cover", ratio(ebit, total.interest), "EBIT / interest", "x"),
        ("DSCR", ratio(ebitda - total.tax, service), "EBITDA less cash tax / interest plus principal", "x"),
        ("Customer concentration", profile.get("customer", 0) / 100, "Profile input for largest customer", "%"),
        ("Supplier concentration", profile.get("supplier", 0) / 100, "Profile input for largest supplier", "%"),
        ("Revenue volatility", ratio(h.revenue.std(ddof=0), h.revenue.mean()), "Monthly revenue standard deviation / mean", "%"),
        ("Expense concentration", ratio(max(total.materials, total.payroll, total.opex), total.materials + total.payroll + total.opex), "Largest expense category / operating expenses", "%"),
        ("Operating cash flow", total.cfo, "Sum of operating cash flows in assessment period", "INR"),
    ]
    return pd.DataFrame(rows, columns=["Indicator", "Value", "Formula and source", "Unit"])


def ratio(numerator, denominator):
    return numerator / denominator if denominator > 0 else np.nan
