"""Presentation data (fictitious) - run from a COPY of the app folder, it writes into that copy's data folder.

  python tools/make_presentation_data.py fy24 <out folder>   Bharat Steelworks Limited FY 2024-25 (comparatives FY 2023-24, first year in the
                                                              app) completed in the app; Navya demo opened and completed.
  python tools/make_presentation_data.py fy26 <out folder>   the raw files for FY 2025-26 (built live in the presentation) + answer key,
                                                              from Bharat's FY 2024-25 as saved in this app's data folder.

Every figure comes from simulated, balanced journals (tools/generate_sample_data.py), so the trial balance, schedules, equity and
cash flow tie. Dates of the comprehensive kit (FY 2025-26) are moved back one year for FY 2024-25."""
import copy
import json
import re
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT), str(ROOT / "tools")]
import generate_sample_data as G  # noqa: E402

from engine import pycheck  # noqa: E402
from engine.adjust import fix_opposite, opposite_balances  # noqa: E402
from engine.compute import build  # noqa: E402
from engine.config import load_config  # noqa: E402
from engine.loader import normalise_sheet  # noqa: E402
from engine.mapper import Mapper  # noqa: E402
from engine.review import variance_rows  # noqa: E402
from engine.rollforward import roll_forward  # noqa: E402
from engine.template import export_template  # noqa: E402

CFG = load_config()
L = G.L
SPEC = copy.deepcopy(G.SPECS[0])  # Bharat Steelworks Limited
K = SPEC["scale"]
U = L * K  # one "unit" of the simulation for this company size
# FY 2024-25 entries beyond the kit's AJE-01 / RJE-01 (amounts in units; dates in the kit's FY 2025-26 calendar - moved back one year below)
SPEC["extra_adj"] = [
    ("MJE-01", "MJE", "2026-03-31", "7201", "Bonus for March 2026 not yet booked in the ERP", 4, 0, "Management closing entry"),
    ("MJE-01", "MJE", "2026-03-31", "5202", "Bonus for March 2026 not yet booked in the ERP", 0, 4, "Management closing entry"),
    ("AJE-02", "AJE", "2026-03-31", "8001", "Short provision of current tax on audit adjustments", 1.5, 0, "Tax entry - effect of AJE-01 and MJE-01"),
    ("AJE-02", "AJE", "2026-03-31", "5501", "Short provision of current tax on audit adjustments", 0, 1.5, "Tax entry - effect of AJE-01 and MJE-01"),
    ("PYR-01", "PYR", "2025-03-31", "1301", "Security deposit for leased warehouse shown as capital advance last year", 1, 0,
     "Regrouped to match this year's presentation"),
    ("PYR-01", "PYR", "2025-03-31", "1401", "Security deposit for leased warehouse shown as capital advance last year", 0, 1,
     "Regrouped to match this year's presentation"),
]
BOOKED = ("AJE-01", "MJE-01", "AJE-02")  # booked in the ERP after 31 March 2025 -> part of the FY 2025-26 opening balances
# old auditor's presentation in the FY 2023-24 printed statements: debit balances of creditors shown as advances to suppliers
PY_PRINTED_RECLASS = ("5102", "2003", 2)

_YEAR = re.compile(r"\b20(\d\d)(?:-(\d\d)(?:-(\d\d))?)?\b")


def shift_text(s, by=-1):
    """Moves every year in a text: dates 2026-03-31, financial years 2025-26 and plain years 2026."""
    def rep(m):
        y, a, b = int(m.group(1)), m.group(2), m.group(3)
        if not 20 <= y <= 39:
            return m.group(0)
        if b is not None or a is None:
            return f"20{y + by:02d}" + (f"-{a}-{b}" if b is not None else "")
        if int(a) == (y + 1) % 100:  # financial year 2025-26
            return f"20{y + by:02d}-{(int(a) + by) % 100:02d}"
        return f"20{y + by:02d}-{a}"  # year-month
    return _YEAR.sub(rep, s) if isinstance(s, str) else s


def shift_pack(pack, by=-1):
    return {k: v.map(lambda x: shift_text(x, by)) if len(v) else v for k, v in pack.items()}


def gl(c):
    return SPEC["code"](c)


def unit_rows(R, col):
    """{Map ID: amount in reporting units, positive for the row's normal balance} from a TB column."""
    out = {}
    for mid, g in R.tb[R.tb["Map ID"] != ""].groupby("Map ID"):
        out[mid] = round(g[col].sum() * pycheck._sign(mid, CFG) / R.div, R.dec)
    return out


def comments(R, pack):
    """Variance comments for every line that needs one (Review & cast)."""
    out = []
    for v in variance_rows(R, pack, CFG):
        if v["Needs comment"]:
            up = v["Change"] > 0
            out.append({"Line": v["Line"], "Comment": f"{'Increase' if up else 'Decrease'} mainly due to "
                                                      f"{'growth in business volumes and capacity' if up else 'repayments and lower balances'}."})
    return pd.DataFrame(out, columns=["Line", "Comment"])


def no_reasons(pack):
    """A reason for every 'No' answer (the app asks for one before a year can be marked Final)."""
    q = pack["Questionnaire"].copy()
    if "Comment" not in q.columns:
        q["Comment"] = ""
    m = (q["Answer"].astype(str).str.lower() == "no") & (q["Comment"].astype(str).str.strip().isin(["", "nan"]))
    q.loc[m, "Comment"] = "Not applicable - no such items or transactions during the year (checked with management)"
    return q


def mark_reviewed(R, pack):
    ns = pack["Note_Settings"].copy()
    for n in R.notes:
        if (ns["Key"] == n["group"]).any():
            ns.loc[ns["Key"] == n["group"], "Status"] = "Reviewed"
        else:
            ns = pd.concat([ns, pd.DataFrame([{"Key": n["group"], "Face Label": "", "Note Title": "", "Note Text": "", "Status": "Reviewed",
                                               "Reviewer Comment": ""}])], ignore_index=True)
    return ns

ANSWERS = {"Q29": "Yes", "Q30": "Yes", "Q31": "No", "Q32": "No", "Q33": "Yes", "Q34": "No", "Q35": "No"}


def set_answers(pack):
    q = pack["Questionnaire"].copy()
    for k, v in ANSWERS.items():
        if (q["ID"] == k).any():
            q.loc[q["ID"] == k, "Answer"] = v
        else:
            q = pd.concat([q, pd.DataFrame([{"ID": k, "Answer": v}])], ignore_index=True)
    pack["Questionnaire"] = q
    from engine.forms import sync_disclosures
    pack["Disclosures"], _ = sync_disclosures(pack["Disclosures"], pack, CFG)


def set_table(pack, fid, rows):
    d = pack["Disclosures"]
    m = d["Form ID"] == fid
    if not m.any():
        return
    t = json.loads(d.loc[m, "Table"].iloc[0]) if str(d.loc[m, "Table"].iloc[0]).strip() else {"columns": [], "rows": []}
    if not t.get("columns"):
        t["columns"] = next(f["columns"] for f in CFG["forms"]["forms"] if f["id"] == fid)
    t["rows"] = rows
    d.loc[m, "Table"] = json.dumps(t)


def extra_forms(pack, R):
    """Movement notes switched on by the checklist (goodwill, intangibles, investment property, net debt) from this year's figures."""
    f = lambda x: G.fmt(x, R.dec)  # noqa: E731
    v = R["values"]
    tb = R.tb.set_index("GL Code")
    bal = lambda c, col: float(tb.at[gl(c), col]) / R.div if gl(c) in tb.index else 0.0  # noqa: E731
    gw = v["BS_GOODWILL"]
    set_table(pack, "F_GOODWILL_MOVE", [["Opening gross carrying amount", f(gw["PY"]), f(gw["PY"])], ["Additions (business combinations)", "-", "-"],
                                        ["Disposals", "-", "-"], ["Other adjustments", "-", "-"],
                                        ["Closing gross carrying amount", f(gw["CY"]), f(gw["PY"])], ["Opening accumulated impairment", "-", "-"],
                                        ["Impairment for the year", "-", "-"], ["Closing accumulated impairment", "-", "-"],
                                        ["Net carrying amount", f(gw["CY"]), f(gw["PY"])]])
    set_table(pack, "F_IMPAIRMENT_TEST", [["Steel", f(gw["CY"]), "11.50", "5.00", "8.00", "Recoverable amount well above carrying amount"]])
    go, gc = bal("1130", "Final PY"), bal("1130", "Final CY")
    ao, ac = -bal("1131", "Final PY"), -bal("1131", "Final CY")
    sw = lambda a, b: ["-", f(a), "-", "-", f(b)]  # noqa: E731
    set_table(pack, "F_INTANG_MOVE", [["Opening gross carrying amount"] + sw(go, go), ["Additions"] + sw(gc - go, gc - go),
                                      ["Acquisitions through business combinations", "-", "-", "-", "-", "-"],
                                      ["Revaluation increase / (decrease)", "-", "-", "-", "-", "-"], ["Disposals", "-", "-", "-", "-", "-"],
                                      ["Other adjustments", "-", "-", "-", "-", "-"], ["Closing gross carrying amount"] + sw(gc, gc),
                                      ["Opening accumulated amortisation / impairment"] + sw(ao, ao), ["Amortisation for the year"] + sw(ac - ao, ac - ao),
                                      ["Impairment loss / (reversal)", "-", "-", "-", "-", "-"], ["On disposals", "-", "-", "-", "-", "-"],
                                      ["Closing accumulated amortisation / impairment"] + sw(ac, ac), ["Net carrying amount"] + sw(gc - ac, gc - ac)])
    ip = v["BS_INV_PROP"]
    rent = {y: R.sub_value("PL_OI", "Rental income", y) for y in ("CY", "PY")}
    set_table(pack, "F_INV_PROP_MOVE", [["Opening gross carrying amount", f(ip["PY"]), f(ip["PY"])], ["Additions", "-", "-"], ["Disposals", "-", "-"],
                                        ["Closing gross carrying amount", f(ip["CY"]), f(ip["PY"])], ["Opening accumulated depreciation", "-", "-"],
                                        ["Depreciation for the year", "-", "-"], ["On disposals", "-", "-"], ["Closing accumulated depreciation", "-", "-"],
                                        ["Net carrying amount", f(ip["CY"]), f(ip["PY"])], ["Fair value", f(ip["CY"] * 1.38), f(ip["PY"] * 1.31)],
                                        ["Rental income", f(rent["CY"]), f(rent["PY"])], ["Direct operating expenses", "-", "-"]])
    set_table(pack, "F_BIO_MOVE", [["Opening carrying amount", "-", "-"], ["Purchases", "-", "-"],
                                   ["Gain / (loss) from changes in fair value less costs to sell", "-", "-"], ["Sales / held for sale", "-", "-"],
                                   ["Harvest", "-", "-"], ["Other changes", "-", "-"], ["Closing carrying amount", "-", "-"]])
    cfv = {r["code"]: r["CY"] for r in R.cashflow if r.get("code")}
    o = {k: v[k]["PY"] for k in ("BS_NC_BORR", "BS_C_BORR")}
    o["L"] = v["BS_NC_LEASE"]["PY"] + v["BS_C_LEASE"]["PY"]
    c = {k: v[k]["CY"] for k in ("BS_NC_BORR", "BS_C_BORR")}
    c["L"] = v["BS_NC_LEASE"]["CY"] + v["BS_C_LEASE"]["CY"]
    proc, rep_, lpay = cfv.get("CF_BORR_PROC", 0.0) or 0.0, -(cfv.get("CF_BORR_REPAY", 0.0) or 0.0), -(cfv.get("CF_LEASE_PAY", 0.0) or 0.0)
    lint = R.sub_value("PL_FIN", "Interest on lease liabilities", "CY")
    newl = round(c["L"] - o["L"] + lpay - lint, R.dec)
    nc_other = round(c["BS_NC_BORR"] - o["BS_NC_BORR"] - proc, R.dec)
    cur_other = round(c["BS_C_BORR"] - o["BS_C_BORR"] + rep_, R.dec)
    row = lambda name, a, b, l_: [name, f(a), f(b), f(l_), f(a + b + l_)]  # noqa: E731
    set_table(pack, "F_NET_DEBT", [row("Opening balance", o["BS_NC_BORR"], o["BS_C_BORR"], o["L"]), row("Proceeds", proc, 0, 0),
                                   row("Repayments", 0, -rep_, 0), row("Interest expense", 0, 0, lint), row("Interest paid", 0, 0, -lpay),
                                   row("New leases", 0, 0, newl), ["Fair value / exchange changes", "-", "-", "-", "-"],
                                   row("Other non-cash changes (current maturities / cash credit)", nc_other, cur_other, 0),
                                   row("Closing balance", c["BS_NC_BORR"], c["BS_C_BORR"], c["L"])])


# ------------------------------------------------------------------ FY 2024-25 (Bharat) and Navya, completed in the app
def bharat_fy24():
    pack, py, cy, gls = G.build_company(SPEC, CFG)
    pack = shift_pack(pack)
    co = pack["Company"].set_index("Field")["Value"].to_dict()
    sit = next(x for x in CFG["situations"]["situations"] if x["id"] == "existing_first")
    co.update({"Starting Situation": sit["label"], "First Financial Year": "No", "Auditor UDIN": "25120001BXYZAB1234"})
    pack["Company"] = pd.DataFrame({"Field": list(co), "Value": list(co.values())})
    set_answers(pack)
    pack = {k: normalise_sheet(v, k, CFG) for k, v in pack.items()}
    R = build(pack, CFG)
    extra_forms(pack, R)
    pack = {k: normalise_sheet(v, k, CFG) for k, v in pack.items()}
    R = build(pack, CFG)
    # last year's printed figures (FY 2023-24 statements prepared outside the app) = the ERP figures, except the old presentation above
    rep = unit_rows(R, "PY Closing")
    mp = R.tb.set_index("GL Code")["Map ID"]
    a, b, n = PY_PRINTED_RECLASS
    amt = round(n * U / R.div, R.dec)
    rep[mp[gl(a)]] = round(rep[mp[gl(a)]] - amt, R.dec)
    rep[mp[gl(b)]] = round(rep[mp[gl(b)]] + amt, R.dec)
    leaves = {x["id"]: x["row"] for x in CFG["master"]["leaves"]}
    ap = pack["Ageing_Payables"]
    m = (ap["Year"] == "PY") & (ap["Category"].str.contains("Others"))
    ap.loc[m, ap.columns[2]] = ap.loc[m, ap.columns[2]].astype(float) - n * U  # the printed ageing excluded the debit balances
    pack["PY_Reported"] = pd.DataFrame([{"Map ID": k, "Row": leaves.get(k, k), "Amount": v} for k, v in rep.items() if v])
    return pack


def complete_year(S, prior_reported=True, regroup_reason="Regrouped to conform to this year's presentation"):
    """Previous-year decisions, opposite balances, variance comments, review sign-off - as a user would do on the screens."""
    R = S.R
    if prior_reported and len(S.pack["PY_Reported"]):
        res = pycheck.compare(R, S.prior(), S.pack["PY_Reported"], S.cfg)
        dec = pycheck.merge_decisions(res, S.pack["PY_Decisions"])
        pyr = set(S.pack["Adjustments"].loc[S.pack["Adjustments"]["Type"] == "PYR", "GL Code"])
        pyr_rows = set(R.tb[R.tb["GL Code"].isin(pyr)]["Map ID"])
        for i, r in dec.iterrows():
            mid = str(r["Key"]).split(":", 1)[-1]
            regroup = mid in pyr_rows
            dec.at[i, "Decision"] = "Use uploaded TB - regrouping" if regroup else pycheck.ALIGN
            dec.at[i, "Comment"] = regroup_reason if regroup else "Old presentation of debit balances in creditors - aligned to the printed figures"
            dec.at[i, "Decided On"] = S.fy_end_plus(60)
        S.save("PY_Decisions", dec, "Decision", "Previous-year differences decided")
        res = pycheck.compare(S.R, S.prior(), S.pack["PY_Reported"], S.cfg)
        new, msg = pycheck.alignment_entry(S.pack, S.pack["PY_Decisions"], res, S.R, S.cfg)
        if new is not None:
            S.save("Adjustments", new, "PYA", msg)
    mapper = Mapper(S.cfg)
    for sug in opposite_balances(S.R, S.cfg):
        upd = fix_opposite(S.pack, sug, mapper)
        S.save_many(upd, "Reclassify", f"Opposite balance {sug['GL Code']}")
    S.save("Questionnaire", no_reasons(S.pack), "Edit", "Reasons for 'No' answers")
    S.save("Variance_Comments", comments(S.R, S.pack), "Edit", "Variance comments")
    S.save("Note_Settings", mark_reviewed(S.R, S.pack), "Edit", "Notes marked Reviewed")


def phase_fy24():
    from ui.state import STATE as S
    S.fy_end_plus = lambda d: (pd.Timestamp(S.R.company.get("Financial Year End")) + pd.Timedelta(days=d)).date().isoformat()
    for c in S.db.companies():
        S.db.purge_company(c["id"])
    cid, yid = S.create_from_pack(bharat_fy24())
    complete_year(S)
    S.backup("Ready for review", "Manual")
    report("Bharat FY 2024-25", S)
    navya = next((ROOT / "sample_data").glob("*Navya*/Complete Input Pack*.xlsx"))
    S.load_demo(navya)
    R = S.R
    rep = unit_rows(R, "Final PY")
    leaves = {x["id"]: x["row"] for x in CFG["master"]["leaves"]}
    S.save("PY_Reported", pd.DataFrame([{"Map ID": k, "Row": leaves.get(k, k), "Amount": v} for k, v in rep.items() if v]), "Import",
           "Last year's printed figures")
    complete_year(S)
    S.backup("Ready for review", "Manual")
    report("Navya FY 2025-26", S)


def report(name, S):
    st = S.status()
    ck = S.checks()
    from ui.pages.start import todo_items
    print(f"{name}: steps not done {[k for k, v in st.items() if v not in ('done',)]}; checks {len(ck)} "
          f"not OK {int((~ck['Status'].isin(['OK', 'Rounding'])).sum())}; to do {[t[1] for t in todo_items()]}")


# ------------------------------------------------------------------ FY 2025-26 raw files (built live) + answer key
NEW_GLS = [  # code, name (as the ERP exports it), ERP group
    ("4006", "Term Loan - State Bank of India (2025)", "Liabilities"),
    ("2012", "GST Input Tax Credit - IGST", "Assets"),
    ("5206", "Bonus Payable", "Liabilities"),
    ("5208", "Interest Accrued but not due on Borrowings", "Liabilities"),
    ("8003", "Income Tax - Earlier Years", "Expenses"),
]
NY = copy.deepcopy(G.YEARS["CY"])
NY.update(sales_d=7610, sales_e=1745, scrap=118, int_inc=10.4, misc=15, rm_cons=6020, rm_close=505, fg_close=322, stores_close=47,
          tr_close=(1320, 365), tp_close=(236, 770), salaries=712, pf=54, welfare=23, grat_exp=20, grat_paid=12, remeas=-3,
          leave_exp=10, leave_paid=7, emp_dues=56, grat_cur=11, leave_cur=9,
          other={"7501": 398, "7502": 41, "7503": 60, "7504": 17, "7505": 8, "7506": 238, "7507": 33, "7508": 22, "7509": 8, "7510": 12,
                 "7511": 32, "7512": 18},
          additions={"Plant and equipment": 180, "Computers": 10, "Furniture and fixtures": 6}, disposal=("Plant and equipment", 40, 22, 25),
          cap_adv=12, inv_purch=0, fd_net=20, tl_new=0, tl_reclass=170, veh_repay=6, cc_close=205, int_tl=48, int_cc=21, bank_ch=5,
          ctl_close=21, dividend=90, to_gr=120, stat=44, adv_cust=27, prepaid=18, gst=58, adv_sup=21, emp_adv=8)
NY["lease"] = dict(new=150, dep=95, int=38, pay=108, cur=96)
NY["rent"] = 44
NY["full"] = dict(sw_add=12, amort=10, cwip_add=60, mf_buy=60, fvoci=10, ecl=9, warranty=13, warr_used=10, sbp=14, div_inc=18, unbilled=47)
SBI, SBI_CUR, CWIP_CAP = 250, 50, 40  # new term loan, its current maturity (RJE), oldest CWIP capitalised


def phase_fy26(out):
    from ui.state import STATE as S
    co = next(c for c in S.db.companies() if c["name"].startswith("Bharat"))
    y24 = next(y for y in S.db.years(co["id"]) if str(y["fy_end"]).startswith("2025"))
    S.open(co["id"], y24["id"])
    p24, R24 = S.pack, S.R
    # ERP closing FY 2024-25 + entries booked after the year end = FY 2025-26 opening (simulation codes, rupees)
    G.build_company(SPEC, CFG)  # sets the rounding granularity used by the simulation
    opening = {g: v * K for g, v in G.OPENING.items() if g != "3103"}
    opening["1250"] = 400 * L * K
    opening.update({g: v * L * K for g, v in G.FULL_OPENING.items()})
    opening["3103"] = -sum(opening.values())
    py, _, _, _, info_py = G.simulate(opening, G.YEARS["PY"], K, SPEC["feats"])
    cy, _, _, _, info_cy = G.simulate(G.roll_forward(py), G.YEARS["CY"], K, SPEC["feats"])
    adj = p24["Adjustments"]
    booked = dict(cy)
    for _, r in adj[adj["Adj No"].isin(BOOKED)].iterrows():
        c = str(r["GL Code"])[2:6]
        booked[c] = booked.get(c, 0.0) + r["Debit"] - r["Credit"]
    start = G.roll_forward(booked)
    for c, _, _ in NEW_GLS:
        start.setdefault(c, 0.0)
    G.PL_GLS.append("8003")
    G.LINE["8003"] = "PL_TAX_CUR"
    ny, tags, ppe_rows, moves, info_ny = G.simulate(start, NY, K, SPEC["feats"])

    def j(entries, tag=None):
        for k_, v_ in entries.items():
            ny[k_] = ny.get(k_, 0.0) + G.r(v_ * U)
        assert abs(sum(G.r(v_ * U) for v_ in entries.values())) < 1
        if tag:
            tags[tag] = tags.get(tag, 0.0) + sum(G.r(v_ * U) for k_, v_ in entries.items() if k_ in ("1701", "1702", "1703"))
    j({G.BANK: SBI, "4006": -SBI}, "CF_BORR_PROC")
    j({"7301": 14, G.BANK: -14}, "CF_INT_PAID")
    j({"2012": 9, G.BANK: -9})
    j({"1104": CWIP_CAP, "1140": -CWIP_CAP})
    j({"8003": 2, G.BANK: -2}, "CF_TAXPAID")  # earlier years' tax settled on assessment
    for x in ppe_rows:
        if x["Asset Class"] == "Plant and equipment":
            x["Additions"] += G.r(CWIP_CAP * U)
    assert abs(sum(ny.values())) < 1
    # the rolled-forward year exactly as the app creates it, then this year's data on top
    p2, fy2 = roll_forward(p24, R24, S.cfg)
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items() if k in S.cfg["schema"]["sheets"]}
    names = dict(zip(p2["TB"]["GL Code"], p2["TB"]["GL Name"]))
    names.update({gl(c): n for c, n, _ in NEW_GLS})
    groups = dict(zip(p2["TB"]["GL Code"], p2["TB"]["ERP Group"]))
    groups.update({gl(c): g_ for c, _, g_ in NEW_GLS})
    tb = p2["TB"].set_index("GL Code")
    for c in sorted(set(ny) | set(start)):
        code = gl(c)
        o, cl = start.get(c, 0.0), ny.get(c, 0.0)
        if code not in tb.index:
            tb.loc[code] = {"GL Name": names[code], "ERP Group": groups[code], "GL Type": "ERP", "PY Opening": 0.0, "PY Period Dr": 0.0,
                            "PY Period Cr": 0.0, "PY Closing": 0.0}
        tb.loc[code, ["Opening", "Period Dr", "Period Cr", "CY Closing"]] = [o, max(cl - o, 0.0), max(o - cl, 0.0), cl]
    p2["TB"] = tb.reset_index().fillna({"GL Type": "ERP"})
    # opening of every ERP GL = last year's ERP closing + booked entries (checked by the app as well)
    erp = p2["TB"][p2["TB"]["GL Type"] != "Presentation"]
    pl = erp["GL Code"].map(lambda x: str(x)[2:6] in G.PL_GLS)
    bad = erp[~pl & ((erp["Opening"] - erp["PY Closing"]).abs() > 1) & ~erp["GL Code"].isin([gl("3103"), gl("3104")])]
    assert bad.empty, bad[["GL Code", "Opening", "PY Closing"]]
    new = p2["TB"][p2["TB"]["GL Code"].isin([gl(c) for c, _, _ in NEW_GLS])][["GL Code", "GL Name", "ERP Group"]]
    sug = Mapper(S.cfg).suggest(new.assign(**{"CY Closing": 0.0, "PY Closing": 0.0}))
    p2["Mapping"] = Mapper(S.cfg).to_mapping(pd.concat([p2["Mapping"][["GL Code", "Map ID"]], sug[["GL Code", "Map ID"]]], ignore_index=True))
    # FY 2025-26 year-end entries
    u = U
    je = [("MJE-01", "MJE", "", "7201", "Bonus for March 2026 not yet booked in the ERP", 5, 0, "Management closing entry"),
          ("MJE-01", "MJE", "", "5206", "Bonus for March 2026 not yet booked in the ERP", 0, 5, "Management closing entry"),
          ("AJE-01", "AJE", "", "7301", "Interest accrued on the SBI term loan for March 2026", 1.5, 0, "Unrecorded liability - cut-off testing"),
          ("AJE-01", "AJE", "", "5208", "Interest accrued on the SBI term loan for March 2026", 0, 1.5, "Unrecorded liability - cut-off testing"),
          ("AJE-02", "AJE", "", "7513", "Additional expected credit loss on overdue export receivables", 2, 0, "Ind AS 109 - ECL review"),
          ("AJE-02", "AJE", "", "1603", "Additional expected credit loss on overdue export receivables", 0, 2, "Ind AS 109 - ECL review"),
          ("AJE-03", "AJE", "", "8001", "Tax effect of MJE-01, AJE-01 and AJE-02", 0, 2.1, "Tax entry"),
          ("AJE-03", "AJE", "", "5501", "Tax effect of MJE-01, AJE-01 and AJE-02", 2.1, 0, "Tax entry"),
          ("RJE-01", "RJE", "", "4006", "Instalments of the SBI term loan due within 12 months", SBI_CUR, 0, "Presentation - Schedule III"),
          ("RJE-01", "RJE", "", "5002", "Instalments of the SBI term loan due within 12 months", 0, SBI_CUR, "Presentation - Schedule III"),
          ("PYR-01", "PYR", "", "7505", "Rates and taxes shown under miscellaneous expenses last year", 1, 0, "Regrouped to match this year's presentation"),
          ("PYR-01", "PYR", "", "7512", "Rates and taxes shown under miscellaneous expenses last year", 0, 1, "Regrouped to match this year's presentation")]
    rows = [{"Adj No": n, "Type": t, "Date": "2026-03-31" if t != "PYR" else "2025-03-31", "GL Code": gl(c), "Description": d,
             "Debit": G.r(dr * u), "Credit": G.r(cr_ * u), "Reason": rs} for n, t, _, c, d, dr, cr_, rs in je]
    p2["Adjustments"] = normalise_sheet(pd.concat([p2["Adjustments"], pd.DataFrame(rows)], ignore_index=True), "Adjustments", S.cfg)
    # company
    cod = p2["Company"].set_index("Field")["Value"].to_dict()
    cod.update({"Date of Signing": "2026-05-14", "Auditor UDIN": "26120001BXYZAB1234"})
    p2["Company"] = pd.DataFrame({"Field": list(cod), "Value": list(cod.values())})
    # schedules: cash flow inputs, equity movements, PPE, ageing, shareholding
    cf = p2["CF_Inputs"].copy()
    cf["CY"] = cf["Code"].map(lambda c: tags.get(c, 0.0))
    p2["CF_Inputs"] = cf
    em = p2["Equity_Movements"]
    cyem = pd.DataFrame([{"Component": c, "Movement": m, "CY": v, "PY": 0.0} for c, m, v in moves])
    p2["Equity_Movements"] = pd.concat([em, cyem], ignore_index=True).groupby(["Component", "Movement"], as_index=False, sort=False).sum()
    pm = p2["PPE_Movement"]
    pm = pd.concat([pm[pm["Year"] == "PY"], pd.DataFrame([dict(Year="CY", **x) for x in ppe_rows])], ignore_index=True)
    p2["PPE_Movement"] = pm
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items()}
    R = build(p2, S.cfg)
    lv = lambda c: R["values"][c]["CY"] * R.div  # noqa: E731

    def split(total, pcts):
        vals = [G.r(total * q) for q in pcts[:-1]]
        return vals + [total - sum(vals)]
    ar, ap = p2["Ageing_Receivables"], p2["Ageing_Payables"]
    ar = ar[ar["Year"] == "PY"]
    ap = ap[ap["Year"] == "PY"]
    ar = pd.concat([ar, pd.DataFrame([dict(zip(ar.columns, ["CY", "(i) Undisputed trade receivables - considered good"] +
                                               split(lv("BS_TR"), [0.53, 0.36, 0.06, 0.035, 0.01, 0.005])))])], ignore_index=True)
    ap = pd.concat([ap, pd.DataFrame([dict(zip(ap.columns, ["CY", "(i) MSME"] + split(lv("BS_TP_MSME"), [0.82, 0.18, 0, 0, 0]))),
                                      dict(zip(ap.columns, ["CY", "(ii) Others"] + split(lv("BS_TP_OTH"), [0.7, 0.27, 0.02, 0.006, 0.004])))])],
                   ignore_index=True)
    p2["Ageing_Receivables"], p2["Ageing_Payables"] = ar, ap
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items()}
    R = build(p2, S.cfg)
    # note forms: the kit's own calculations on this year's figures (CY = FY 2025-26, PY = FY 2024-25)
    saved = G.YEARS
    G.YEARS = {"PY": G.YEARS["CY"], "CY": NY}
    try:
        p2["Disclosures"] = G.fill_forms(SPEC, R, p2, info_cy, info_ny, start, booked, ny, S.cfg)
    finally:
        G.YEARS = saved
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items()}
    R = build(p2, S.cfg)
    extra_forms(p2, R)
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items()}
    R = build(p2, S.cfg)
    reasons = "higher profit for the year and lower borrowing cost"
    p2["Ratio_Explanations"] = pd.DataFrame([{"Ratio": x["name"], "Explanation": f"{'Increase' if x['variance'] > 0 else 'Decrease'} mainly due to {reasons}."}
                                             for x in R.ratios if x["needs_reason"]], columns=["Ratio", "Explanation"])
    p2["Variance_Comments"] = comments(R, p2)
    p2["Questionnaire"] = no_reasons(p2)
    p2 = {k: normalise_sheet(v, k, S.cfg) for k, v in p2.items()}
    R = build(p2, S.cfg)
    return p2, R, fy2


def write_fy26(out, p2, R):
    out.mkdir(parents=True, exist_ok=True)
    t = p2["TB"]
    t = t[t["GL Type"] != "Presentation"]
    sap = pd.DataFrame([{"Company Code": "1000", "G/L Account": r["GL Code"], "G/L Acct Long Text": r["GL Name"].upper(), "Currency": "INR",
                         "Balance Carryforward": round(r["Opening"], 2), "Debit Rept.Period": round(r["Period Dr"], 2),
                         "Credit Report Per.": round(r["Period Cr"], 2), "Accumulated Balance": round(r["CY Closing"], 2)}
                        for _, r in t.sort_values("GL Code").iterrows()])
    files = {"1 Trial balance FY2025-26 (SAP export).xlsx": None,
             "2 Year-end entries FY2025-26 (AJE RJE MJE PYR tax).xlsx": export_template(p2, CFG, "full", {"jes"}),
             "3 Company, checklist, notes and schedules FY2025-26.xlsx": export_template(p2, CFG, "full", {"company", "notes", "schedules", "texts"})}
    sap.to_excel(out / "1 Trial balance FY2025-26 (SAP export).xlsx", index=False)
    for n, data in files.items():
        if data:
            (out / n).write_bytes(data)
    v = R["values"]
    key = [("Revenue from operations", "PL_REV"), ("Total income", "PL_TI"), ("Profit before tax", "PL_PBT"), ("Total tax expense", "PL_TAX"),
           ("Profit for the year", "PL_PAT"), ("Total comprehensive income", "PL_TCI"), ("Total equity", "BS_EQ_TOTAL"),
           ("Total assets", "BS_TOTAL_ASSETS"), ("Cash and cash equivalents", "BS_CASH")]
    rows = [{"Figure": a, "FY 2025-26": round(v[c]["CY"], 2), "FY 2024-25": round(v[c]["PY"], 2)} for a, c in key if c in v]
    ck = pd.DataFrame(R.checks)
    bad = int((~ck["Status"].isin(["OK", "Rounding"])).sum())
    rows.append({"Figure": "Review & cast", "FY 2025-26": "every check passes (0 warnings, 0 errors)" if not bad else f"{bad} check(s) not OK",
                 "FY 2024-25": ""})
    pd.DataFrame(rows).to_excel(out / "Answer key FY2025-26 (expected results).xlsx", index=False)
    return rows


def main():
    phase, out = sys.argv[1], Path(sys.argv[2])
    if phase == "fy24":
        phase_fy24()
    else:
        p2, R, fy2 = phase_fy26(out)
        bad = [c for c in R.checks if c["Status"] not in ("OK", "Rounding")]
        for c in bad:
            print("   NOT OK:", c["Area"], "|", c["Check"], "|", c["Year"], c["A"], c["B"], c["Status"])
        for i in R.issues:
            if i[0] in ("Error", "Warning"):
                print("   ISSUE:", i)
        for r in write_fy26(out, p2, R):
            print("  ", r)


if __name__ == "__main__":
    main()
