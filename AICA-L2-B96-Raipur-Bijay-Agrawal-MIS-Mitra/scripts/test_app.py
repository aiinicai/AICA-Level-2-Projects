"""
End-to-end test: opens the offline build in headless Chrome, loads the demo company and
checks the dashboard against figures computed independently with pandas.

  pip install -r requirements.txt && playwright install chromium
  python scripts/test_app.py
"""
import asyncio, re, sys
from pathlib import Path
import pandas as pd
from playwright.async_api import async_playwright

ROOT = Path(__file__).resolve().parent.parent
APP = ROOT / "dist" / "MIS-Mitra-offline.html"
D = ROOT / "sample-data"

def expected():
    s = pd.read_excel(D / "1_Sales_Register.xlsx", header=5); s = s[s["Particulars"] != "Grand Total"]
    p = pd.read_excel(D / "2_Purchase_Register.xlsx", header=5); p = p[p["Particulars"] != "Grand Total"]
    r = pd.read_excel(D / "3_Bills_Receivable.xlsx", header=5); r = r[r["Party's Name"] != "Grand Total"]
    tb = pd.read_excel(D / "4_Trial_Balance.xlsx", header=5).set_index("Particulars")
    tax = lambda d: d.filter(regex=r"GST .*@").sum().sum()
    S = s["Sales - GST 18%"].sum()
    g = lambda k, c: float(tb.loc[k, c])
    gp = g("Sales Accounts", "Credit") + g("Closing Stock", "Debit") - g("Opening Stock", "Debit") \
        - g("Purchase Accounts", "Debit") - g("Direct Expenses", "Debit")
    np_ = gp + g("Indirect Incomes", "Credit") - g("Indirect Expenses", "Debit")
    od = r["Overdue by days"].fillna(0)
    return {
        "sales_cr": round(S / 1e7, 2), "out_cr": round(tax(s) / 1e7, 2), "itc_cr": round(tax(p) / 1e7, 2),
        "gp_cr": round(gp / 1e7, 2), "np_l": round(np_ / 1e5, 1), "rec_cr": round(r["Pending Amount"].sum() / 1e7, 2),
        "dso": round(r["Pending Amount"].sum() / s["Gross Total"].sum() * 365),
        "over90_l": round(r.loc[od > 90, "Pending Amount"].sum() / 1e5, 1),
    }

async def main():
    exp = expected()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        pg = await b.new_page()
        errors = []
        pg.on("pageerror", lambda e: errors.append(str(e)))
        await pg.goto(APP.as_uri())
        await pg.click("#btnDemo"); await pg.wait_for_timeout(1500)
        text = await pg.inner_text("#report")
        await b.close()
    checks = {
        "sales": f"₹{exp['sales_cr']:.2f} Cr", "gross profit": f"₹{exp['gp_cr']:.2f} Cr",
        "net profit": f"₹{exp['np_l']:.1f} L", "output GST": f"₹{exp['out_cr']:.2f} Cr",
        "ITC": f"ITC ₹{exp['itc_cr']:.2f} Cr", "receivables": f"₹{exp['rec_cr']:.2f} Cr",
        "DSO": f"{exp['dso']} days", "over 90 days": f"₹{exp['over90_l']:.1f} L",
    }
    ok = True
    for name, needle in checks.items():
        hit = needle in text
        ok &= hit
        print(f"{'PASS' if hit else 'FAIL'}  {name:<14} expects {needle}")
    n_ex = len(re.findall(r"Duplicate voucher no\.|GST rate differs|Wrong tax type|No GSTIN – large invoice", text.split("Exceptions to review")[-1]))
    print(f"{'PASS' if n_ex >= 8 else 'FAIL'}  exceptions     found {n_ex} planted issues (expects 8)")
    ok &= n_ex >= 8 and not errors
    if errors: print("JS errors:", errors)
    print("ALL TESTS PASSED" if ok else "SOME TESTS FAILED")
    sys.exit(0 if ok else 1)

asyncio.run(main())
