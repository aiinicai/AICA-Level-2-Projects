"""Independent checks run on the RAW FILES (not the generator's memory)."""
import re, pandas as pd, numpy as np, pdfplumber, datetime as dt
import os
A = ("output_small" if os.environ.get("AP_SMALL") else "output") + "/Raw_Data_Set_A/"
ok = lambda c, msg: print(("PASS " if c else "FAIL ") + msg)
num = lambda s: float(str(s).replace(",", "")) if str(s).strip() not in ("", "nan") else 0.0

# --- GL dump (fixed width, pipes, trailing minus)
rows = []
for ln in open(A + "01_SAP_GL_Line_Items_FY2025-26.txt", encoding="utf-8"):
    p = ln.rstrip("\n").split("|")
    if len(p) == 15 and p[1] == "1000":
        a = p[13].strip()
        v = -num(a[:-1]) if a.endswith("-") else num(a)
        rows.append(dict(GL=p[2].strip(), Doc=p[4].strip(), Ty=p[5].strip(), PD=dt.datetime.strptime(p[6], "%d.%m.%Y"),
                         ED=dt.datetime.strptime(p[7], "%d.%m.%Y"), User=p[8].strip(), Ref=p[9].strip(), Vendor=p[10].strip(),
                         Cust=p[11].strip(), Text=p[12].strip(), Amt=v))
gl = pd.DataFrame(rows)
ok(abs(gl.Amt.sum()) < 0.5, f"GL dump parsed: {len(gl)} lines, net {gl.Amt.sum():.2f}")

tb = pd.read_excel(A + "02_Trial_Balance_31-03-2026.xlsx", header=5, dtype={"G/L Account": str})
tb = tb[tb["G/L Account"].notna() & (tb["Account Description"] != "TOTAL")]
ok(abs(tb["Closing Dr"].sum() - tb["Closing Cr"].sum()) < 1, "TB closing Dr = Cr")
mv = gl.groupby("GL").Amt.agg(lambda s: (s[s > 0].sum(), -s[s < 0].sum()))
bad = [g for g, (d, c) in mv.items() if abs(d - tb.set_index("G/L Account").loc[g, "Period Debit"]) > 1 or abs(c - tb.set_index("G/L Account").loc[g, "Period Credit"]) > 1]
ok(not bad, f"GL movements agree with TB period Dr/Cr for every account {bad}")
tbc = (tb.set_index("G/L Account")["Closing Dr"] - tb.set_index("G/L Account")["Closing Cr"])

bs = pd.read_excel(A + "03_Financial_Statements_FY2025-26.xlsx", sheet_name="Balance Sheet", header=4)
ta = bs[bs.Particulars == "TOTAL ASSETS"].iloc[0, 2]; tl = bs[bs.Particulars == "TOTAL EQUITY AND LIABILITIES"].iloc[0, 2]
ok(abs(ta - tl) < 0.05, f"Balance sheet balances: {ta} vs {tl} (Rs lakh)")

# --- Purchase register PDF: rows vs printed grand total; vs GL vendor invoices
prow, grand = [], None
rx = re.compile(r"^(\d+) (\d{2}-\d{2}-\d{4}) (\d{10}) (V\d{4}) .* ([\d,]+\.\d{2}) ([\d,]+\.\d{2}) ([\d,]+\.\d{2})$")
with pdfplumber.open(A + "05_Purchase_Register_FY2025-26.pdf") as pdf:
    for pg in pdf.pages:
        for ln in pg.extract_text().split("\n"):
            mt = rx.match(ln)
            if mt:
                prow.append({2: mt.group(3), 11: mt.group(7)})
            if ln.startswith("GRAND TOTAL"):
                grand = num(ln.split()[-1])
pr = pd.DataFrame(prow)
ok(abs(pr[11].map(num).sum() - grand) < 1, f"Purchase register PDF: {len(pr)} rows extracted, sum = printed grand total {grand:,.2f}")
kr = gl[(gl.Ty == "KR") & (gl.GL == "230100")]
missing = set(kr.Doc) - set(pr[2])
ok(len(missing) == 1, f"Invoices in GL but not in purchase register: {missing}")

# --- Sales register CSV
sr = pd.read_csv(A + "06_Sales_Register_01Apr2025-15Apr2026.csv", sep=";", skiprows=2, dtype=str).dropna(subset=["Bill No"])
sr["D"] = pd.to_datetime(sr["Bill Date"], format="%d-%m-%Y")
fy = sr[sr.D <= "2026-03-31"]
dr = gl[(gl.Ty.isin(["DR", "DG"])) & (gl.GL == "330100")].Amt.sum()
ok(abs(fy["Bill Amount"].map(num).sum() - dr) < 1, "Sales register (FY) agrees with GL debtor postings")
cut = sr[(sr["Voucher Type"] == "Credit Note") & (sr.D > "2026-03-31")]
rev = cut.merge(sr[["Bill No", "D"]], left_on="Against Bill", right_on="Bill No", suffixes=("", "_inv"))
rev = rev[rev.D_inv >= "2026-03-25"]
ok(len(rev) == 3, f"Cut-off: {len(rev)} April credit notes reverse late-March invoices")

# --- journal tests
docs = gl[gl.Amt > 0].groupby("Doc").agg(A=("Amt", "max"), U=("User", "first"), PD=("PD", "first"), ED=("ED", "first"), Ty=("Ty", "first"))
ok((docs.PD.dt.weekday.eq(6) | docs.PD.isin(pd.to_datetime(["2025-08-15", "2025-10-02", "2026-01-26"]))).sum() == 6, "Weekend/holiday postings = 6")
ok((docs.ED > "2026-04-10").sum() == 4, "Post-closing entries (entered after 10-Apr-2026) = 4")
rs = docs[(docs.A % 100000 == 0) & (docs.Ty == "SA")]
print("     round-lakh journals by user:", rs.U.value_counts().to_dict())

# --- vendor master vs employee master
vm = pd.read_excel(A + "07_Vendor_Master.xlsx", dtype=str)
em = pd.read_excel(A + "17_Employee_Master.xlsx", header=4, dtype=str)
ok(set(vm["Bank Acct"]) & set(em["Salary Bank A/c"]) != set(), f"Vendor bank = employee bank: {vm[vm['Bank Acct'].isin(em['Salary Bank A/c'])]['Vendor'].tolist()}")
ok(vm["Bank Acct"].duplicated().sum() == 1, f"Vendors sharing bank account: {vm[vm['Bank Acct'].duplicated(keep=False)]['Vendor'].tolist()}")
ok(vm["Street/House No"].isin(em["Residential Address"]).sum() == 2, f"Vendor address = employee address: {vm[vm['Street/House No'].isin(em['Residential Address'])]['Vendor'].tolist()}")

# --- bank / BRS
bk = pd.read_excel(A + "11_Bank_Book_DCB_CA5021_FY2025-26.xlsx", header=4)
brs = pd.read_excel(A + "12_BRS_DCB_CA5021_31-03-2026.xlsx", header=5)
stc = pd.read_csv(A + "10b_Bank_Statement_DCB_CA5021_FY2025-26.csv")
stc["D"] = pd.to_datetime(stc["Txn Date"], format="%d-%m-%Y")
ok(abs(bk.Balance.iloc[-1] - tbc["340100"]) < 1, "Bank book closing = TB bank balance")
ok(abs(brs["Amount (INR)"].iloc[-1] - stc[stc.D <= "2026-03-31"].Balance.iloc[-1]) < 1, "BRS final = statement balance at 31-Mar")
ok(stc.Description.str.contains("RAJ ENTERPRISES").sum() == 1, "Unknown NEFT debit present in statement only")

# --- inventory
ss = pd.read_excel(A + "15_Stock_Ledger_FY2025-26.xlsx", sheet_name="Stock Summary", header=4)
inv_tb = tbc[["320100", "320200", "320300"]].sum()
ok(abs(inv_tb - ss["Closing Value"].sum() - 320000) < 1, f"TB inventory exceeds stock ledger by {inv_tb - ss['Closing Value'].sum():,.2f}")
pv = pd.read_excel(A + "16_Physical_Verification_Sheets_31-03-2026.xlsx", header=4)
mm = ss.merge(pv, on="Item Code")
mm["diffv"] = (mm["Closing Qty"] - mm["Physical Qty Counted"]) * mm["Std Rate"]
byc = mm.groupby("Item Class").apply(lambda g: g.diffv.sum() / g["Closing Value"].sum() * 100, include_groups=False)
print("     PV shortage % by class:", byc.round(1).to_dict())

# --- sub-ledgers tie to control
cr = pd.read_excel(A + "08_Creditors_Ledger_FY2025-26.xlsx", header=4)
last = cr.groupby("Party Code").tail(1)
cl = (last["Closing Balance"] * np.where(last["Dr/Cr"] == "Cr", 1, -1)).sum()
ok(abs(cl + tbc["230100"]) < 1, "Creditors ledger total = TB trade payables")
db = pd.read_excel(A + "09_Debtors_Ledger_FY2025-26.xlsx", header=4)
last = db.groupby("Party Code").tail(1)
dl = (last["Closing Balance"] * np.where(last["Dr/Cr"] == "Dr", 1, -1)).sum()
ok(abs(dl - tbc["330100"]) < 1, "Debtors ledger total = TB trade receivables")

# --- MIS pptx
from pptx import Presentation
prs = Presentation(A + "04_MIS_Presentation_FY2025-26.pptx")
tbl = [sh.table for sh in prs.slides[2].shapes if sh.has_table][0]
mis_rev = num(tbl.cell(1, 1).text) * 1e5
books = -(tbc["410100"] + tbc["410200"])
print(f"     MIS revenue {mis_rev:,.0f} vs books {books:,.0f}: diff {mis_rev - books:,.0f}")
ch = [sh.chart for sh in prs.slides[3].shapes if sh.has_chart][0]
print("     MIS monthly chart points:", len(list(ch.plots[0].series[0].values)))
