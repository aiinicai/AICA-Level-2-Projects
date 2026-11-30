"""Creates the fictional company's data workbook (dummy data only):  demo_data/northgate_dummy_data.xlsx

Northgate Manufacturing & Trading Ltd (fictional): makes and trades industrial goods. USD (display label), calendar 2025.
Run:  python make_demo_data.py
PLANTED ITEMS: see docs/ANSWER_KEY.md
"""
import datetime as dt
import random
from pathlib import Path

import pandas as pd

OUT = Path(__file__).parent / "demo_data"
rng = random.Random(7)
D = dt.date


def dtm(d, h, m=0):
    return dt.datetime(d.year, d.month, d.day, h, m)


def workday(d0, d1, avoid=()):
    while True:
        d = d0 + dt.timedelta(days=rng.randint(0, (d1 - d0).days))
        if d.weekday() < 5 and not any(a <= d <= b for a, b in avoid):
            return d


# ---------------------------------------------------------------- people
named = {
    1: ("Elena Marsh", "Finance", "Finance Manager"), 2: ("Dana Whitlock", "Finance", "Finance Officer"),
    3: ("Owen Pryce", "Procurement", "Procurement Manager"), 4: ("Kara Lindsay", "Sales", "Sales Director"),
    5: ("Hilda Frost", "HR", "HR Manager"), 6: ("Ian Calloway", "IT", "IT Administrator"),
    7: ("Joel Brandt", "IT", "IT Administrator"), 8: ("Rosa Quill", "Finance", "AP Officer"),
    9: ("Theo Garrow", "Finance", "AP Officer"), 10: ("Noel Prescott", "Warehouse", "Warehouse Clerk"),
    11: ("Mara Dunmore", "Warehouse", "Warehouse Clerk"), 12: ("Paul Eskew", "Warehouse", "Warehouse Clerk"),
    13: ("Sven Holloway", "Warehouse", "Warehouse Supervisor"), 14: ("Wren Jessop", "Procurement", "Buyer"),
    15: ("Bea Saxby", "Procurement", "Buyer"), 16: ("Cal Winslow", "Sales", "Sales Rep"),
    17: ("Dee Yardley", "Sales", "Sales Rep"), 18: ("Eli Zeller", "Sales", "Sales Rep"),
    44: ("Marcus Hale", "Procurement", "Buyer"), 52: ("Leona Voss", "Production", "Production Operator"),
    61: ("Hanna Reiss", "Production", "Production Supervisor"),
}
FIRST = ["Ada", "Boris", "Carla", "Dmitri", "Elise", "Felix", "Gwen", "Hugo", "Iris", "Jonas", "Kira", "Luca",
         "Mira", "Nils", "Olga", "Pavel", "Quinn", "Rosa", "Sven", "Tara", "Uma", "Viktor", "Wanda", "Xavier",
         "Yara", "Zane", "Anika", "Bruno", "Chloe", "Dario", "Esme", "Fabio", "Greta", "Hana", "Ivo", "Jana",
         "Kofi", "Lena", "Mateo", "Nadia", "Orla", "Piers"]
LAST = ["Alder", "Brandt", "Castell", "Dunmore", "Eskew", "Fairley", "Garrow", "Holloway", "Ingram", "Jessop",
        "Kessler", "Lindqvist", "Marlowe", "Norwood", "Okonkwo", "Pellegrin", "Quarles", "Rowntree", "Saxby",
        "Thorne", "Underhill", "Vasquez", "Winslow", "Yardley", "Zeller", "Ashdown", "Bellamy", "Crowe",
        "Delacroix", "Everett", "Fontaine", "Gallagher", "Hartwell", "Iverson", "Jarvis", "Kingsley", "Lombard",
        "Merrick", "Nash", "Osborne"]
other_ids = [i for i in range(19, 63) if i not in named]
dept_cycle = ["Production"] * 30 + ["Warehouse"] * 3 + ["Admin"] * 3 + ["Finance"] * 2 + ["Sales"] * 2 + ["Quality"] * 4
emps = []
used = set()
for i in range(1, 63):
    if i in named:
        n, dep, job = named[i]
    else:
        while True:
            n = f"{rng.choice(FIRST)} {rng.choice(LAST)}"
            if n not in used and n not in [v[0] for v in named.values()]:
                break
        dep = dept_cycle[len(emps) % len(dept_cycle)] if False else dept_cycle[(i - 19) % len(dept_cycle)]
        job = {"Production": "Production Operator", "Warehouse": "Warehouse Clerk", "Admin": "Admin Assistant",
               "Finance": "Accounts Clerk", "Sales": "Sales Rep", "Quality": "QC Inspector"}[dep]
    used.add(n)
    emps.append(dict(emp_id=f"E-{i:03d}", name=n, dept=dep, job=job, status="Active",
                     hire_date=D(rng.randint(2016, 2024), rng.randint(1, 12), rng.randint(1, 28)),
                     bank_account=f"ACC-{rng.randint(100000, 999999)}"))
emp_df = pd.DataFrame(emps)
SHARED = "ACC-773162"
for eid in ("E-044", "E-052"):
    emp_df.loc[emp_df.emp_id == eid, "bank_account"] = SHARED          # PLANT: two employees, one account
assert emp_df.bank_account.duplicated().sum() == 1

BASE = {"Production": (2200, 2900), "Warehouse": (2000, 2600), "Admin": (1900, 2400), "Finance": (3200, 4500),
        "Sales": (3000, 4200), "Quality": (2400, 3000), "Procurement": (3300, 4300), "IT": (3800, 4800),
        "HR": (3800, 4400)}
pay_base = {}
for r in emp_df.itertuples():
    lo, hi = BASE[r.dept]
    pay_base[r.emp_id] = rng.randrange(lo, hi, 10)
pay_base.update({"E-001": 5600, "E-003": 5200, "E-004": 6400, "E-052": 3100, "E-061": 2800})

# ---------------------------------------------------------------- users and rights
users = [
    ("m.marsh", "E-001", "approve_vendor_change;approve_payment", "vendor_change;payment_approval", ""),
    ("d.whitlock", "E-002", "approve_vendor_change;approve_payment;approve_po", "", ""),
    ("o.pryce", "E-003", "approve_po", "po_approval", ""),
    ("k.lindsay", "E-004", "approve_credit_override", "", ""),
    ("hr.frost", "E-005", "payroll_maintain", "", ""),
    ("it.admin2", "E-006", "system_admin;vendor_maintain", "", ""),
    ("it.admin1", "E-007", "system_admin", "", ""),
    ("ap.officer1", "E-008", "vendor_maintain;create_invoice", "", ""),
    ("ap.officer2", "E-009", "vendor_maintain;approve_payment", "",
     "CC-14: dual approval by Finance Manager; monthly review of vendor and payment report"),
    ("wh.clerk3", "E-010", "receive_goods;issue_goods;post_inventory_adjust", "", ""),
    ("wh.clerk1", "E-011", "receive_goods;issue_goods", "", ""),
    ("wh.clerk2", "E-012", "post_inventory_adjust", "", ""),
    ("wh.sup", "E-013", "approve_inventory_adjust", "", ""),
    ("w.jessop", "E-014", "create_po", "", ""), ("b.saxby", "E-015", "create_po", "", ""),
    ("c.winslow", "E-016", "create_sales_order", "", ""), ("d.yardley", "E-017", "create_sales_order", "", ""),
    ("e.zeller", "E-018", "create_sales_order", "", ""), ("m.hale", "E-044", "create_po", "", ""),
]
user_df = pd.DataFrame(users, columns=["user_id", "emp_id", "rights", "primary_for", "compensating_control"])
U2E = dict(zip(user_df.user_id, user_df.emp_id))
E2U = {v: k for k, v in U2E.items()}

# ---------------------------------------------------------------- leave, delegations, badge, payroll
leave = []
MARSH_LV = [(D(2025, 6, 9), D(2025, 6, 13)), (D(2025, 8, 11), D(2025, 8, 22))]
PRYCE_LV = [(D(2025, 7, 21), D(2025, 8, 1))]
for a, b in MARSH_LV:
    leave.append(("E-001", a, b, "Annual", "E-005"))
leave.append(("E-003", *PRYCE_LV[0], "Annual", "E-005"))
leave.append(("E-061", D(2025, 4, 1), D(2025, 9, 30), "Sick (long term)", "E-005"))   # DECOY: zero attendance but approved
for r in emp_df.itertuples():
    if r.emp_id in ("E-001", "E-002", "E-003", "E-052", "E-061", "E-044"):
        continue
    for _ in range(rng.randint(1, 2)):
        s = workday(D(2025, 1, 6), D(2025, 11, 28))
        leave.append((r.emp_id, s, s + dt.timedelta(days=rng.randint(3, 9)), "Annual", "E-005"))
leave_df = pd.DataFrame(leave, columns=["emp_id", "start", "end", "type", "approved_by"])
leave_df.insert(0, "leave_id", [f"LV-{i:03d}" for i in range(1, len(leave_df) + 1)])
deleg_df = pd.DataFrame([("DL-01", "E-001", "E-002", "vendor_change", D(2025, 6, 9), D(2025, 6, 13),
                          "Written delegation during annual leave")],
                        columns=["deleg_id", "primary_emp", "delegate_emp", "scope", "valid_from", "valid_to", "note"])


def leave_days(eid, y, m):
    first, last = D(y, m, 1), (D(y + (m == 12), m % 12 + 1, 1) - dt.timedelta(days=1))
    n = 0
    for r in leave_df[leave_df.emp_id == eid].itertuples():
        a, b = max(r.start, first), min(r.end, last)
        if a <= b:
            n += (b - a).days + 1
    return n


badge, payroll = [], []
for r in emp_df.itertuples():
    for m in range(1, 13):
        ym = f"2025-{m:02d}"
        days = max(0, min(22, rng.randint(19, 22) - int(leave_days(r.emp_id, 2025, m) * 0.7)))
        if r.emp_id == "E-052":
            days = [18, 17][m - 1] if m <= 2 else 0                       # PLANT: no attendance from March
        if r.emp_id == "E-061":
            days = 0 if 4 <= m <= 9 else days
        badge.append((r.emp_id, ym, days))
        payroll.append((f"PR-{r.emp_id}-{ym}", r.emp_id, ym, pay_base[r.emp_id] + (rng.randint(-40, 40) if r.emp_id not in ("E-052", "E-061") else 0), r.bank_account))
badge_df = pd.DataFrame(badge, columns=["emp_id", "month", "days_present"])
payroll_df = pd.DataFrame(payroll, columns=["pay_id", "emp_id", "month", "net_pay", "bank_account"])

# ---------------------------------------------------------------- vendors
PRE = ["Apex", "Harbor", "Summit", "Meridian", "Cobalt", "Ironwood", "Lakeshore", "Northfield", "Pioneer", "Redwood",
       "Silverline", "Titan", "Union", "Vertex", "Westgate", "Bayview"]
SUF = ["Industrial Components", "Packaging", "Logistics", "Chemicals", "Metals", "Electricals", "Plastics", "Tools",
       "Lubricants", "Fasteners", "Services", "Equipment"]
fixed_v = {31: "Apex Industrial Components", 17: "Harbor Packaging", 24: "Summit Fasteners", 9: "Cobalt Chemicals",
           2: "Meridian Facility Services", 22: "Pioneer Metals"}
vnames = []
for i in range(1, 41):
    if i in fixed_v:
        vnames.append(fixed_v[i])
        continue
    while True:
        n = f"{rng.choice(PRE)} {rng.choice(SUF)}"
        if n not in vnames and n not in fixed_v.values():
            break
    vnames.append(n)
vend = []
for i, n in enumerate(vnames, 1):
    vend.append(dict(vendor_id=f"V-{i:03d}", name=n, bank_account=f"ACC-{rng.randint(100000, 999999)}",
                     phone=f"+000-{rng.randint(1000000, 9999999)}", created_by=rng.choice(["E-008", "E-009"]),
                     created_date=D(rng.randint(2017, 2024), rng.randint(1, 12), rng.randint(1, 28)),
                     category=rng.choice(["Raw materials", "Packaging", "Spare parts", "Services", "Logistics"])))
vend_df = pd.DataFrame(vend)
V = {r.vendor_id: r for r in vend_df.itertuples()}
V31_OLD, V31_NEW = V["V-031"].bank_account, SHARED
V17_OLD, V17_NEW = V["V-017"].bank_account, "ACC-615208"

# vendor bank-detail changes
changes = [
    ("V-024", D(2025, 2, 18), V["V-024"].bank_account, "ACC-338851", "E-008", "E-001", "N"),   # noise: no call-back
    ("V-017", D(2025, 6, 10), V17_OLD, V17_NEW, "E-008", "E-002", "Y"),                         # DECOY: delegate + verified
    ("V-031", D(2025, 8, 12), V31_OLD, V31_NEW, "E-006", "E-002", "N"),                         # PLANT
]
special_v = {"V-024", "V-017", "V-031", "V-009", "V-022", "V-002"}
for vid in rng.sample([f"V-{i:03d}" for i in range(1, 41) if f"V-{i:03d}" not in special_v], 11):
    old = V[vid].bank_account
    new = f"ACC-{rng.randint(100000, 999999)}"
    changes.append((vid, workday(D(2025, 1, 8), D(2025, 11, 20), MARSH_LV), old, new,
                    rng.choice(["E-008", "E-009"]), "E-001", "Y"))
changes.sort(key=lambda c: c[1])
chg_df = pd.DataFrame([(f"CH-{i:03d}", c[0], c[1], "bank_account", c[2], c[3], c[4], c[5], c[6])
                       for i, c in enumerate(changes, 1)],
                      columns=["change_id", "vendor_id", "date", "field", "old_value", "new_value",
                               "changed_by_emp", "approved_by_emp", "callback_verified"])
chg_df["changed_by"] = chg_df.changed_by_emp.map(E2U)
chg_df["approved_by"] = chg_df.approved_by_emp.map(E2U)
chg_df = chg_df.drop(columns=["changed_by_emp", "approved_by_emp"])
for c in changes:                                   # the vendor master shows the CURRENT account
    vend_df.loc[vend_df.vendor_id == c[0], "bank_account"] = c[3]
init_acct = {c[0]: c[2] for c in changes}


def acct_on(vid, d):
    a = init_acct.get(vid, vend_df.loc[vend_df.vendor_id == vid, "bank_account"].iloc[0])
    for c in changes:
        if c[0] == vid and c[1] <= d:
            a = c[3]
    return a


change_dates = {c[0]: c[1] for c in changes}


def on_leave(eid, d):
    return any(a <= d <= b for a, b in (MARSH_LV if eid == "E-001" else PRYCE_LV if eid == "E-003" else []))


# ---------------------------------------------------------------- purchase orders and payments
pos, pays = [], []


def add_po(vid, d, amt, buyer, appr, pay_dates, pay_acct=None, pay_appr=None):
    pos.append(dict(date=d, vendor_id=vid, buyer=E2U[buyer], amount=amt, approved_by=E2U[appr]))
    po_idx = len(pos) - 1
    for pdte in pay_dates:
        pays.append(dict(date=pdte, vendor_id=vid, amount=amt, po_idx=po_idx, acct=pay_acct, appr=pay_appr))


def default_appr(d):
    return "E-002" if on_leave("E-001", d) else "E-001"


for _ in range(120):
    vid = rng.choice([v for v in vend_df.vendor_id if v not in ("V-031", "V-009")])
    d = workday(D(2025, 1, 6), D(2025, 11, 28))
    x = rng.random()
    amt = rng.randrange(400, 6500, 10) if x < 0.75 else rng.randrange(6500, 8900, 10) if x < 0.90 else rng.randrange(10000, 24000, 10)
    if 9000 <= amt < 10000:
        amt -= 1200
    appr = "E-002" if on_leave("E-003", d) else "E-003"
    pdte = d + dt.timedelta(days=rng.randint(20, 45))
    if vid in change_dates and change_dates[vid] <= pdte <= change_dates[vid] + dt.timedelta(days=8):
        pdte = change_dates[vid] + dt.timedelta(days=9)
    if vid == "V-017" and D(2025, 6, 9) <= pdte <= D(2025, 6, 20):
        pdte = D(2025, 6, 23)
    add_po(vid, d, amt, rng.choice(["E-014", "E-015", "E-044"]), appr, [pdte] if pdte <= D(2025, 12, 31) else [])
for m in range(1, 7):                                      # V-031: normal history before the scheme
    d = workday(D(2025, m, 3), D(2025, m, 24))
    add_po("V-031", d, rng.randrange(3000, 5200, 10), rng.choice(["E-014", "E-015"]), "E-003", [d + dt.timedelta(days=30)])
add_po("V-022", D(2025, 5, 14), 9850, "E-015", "E-003", [D(2025, 6, 11)])                   # near miss: ONE PO below limit
add_po("V-009", D(2025, 2, 14), 6200, "E-014", "E-003", [D(2025, 3, 11), D(2025, 3, 19)])    # PLANT: duplicate payment
add_po("V-017", D(2025, 5, 28), 9300, "E-014", "E-003", [D(2025, 6, 12)], V17_NEW, "E-002")  # DECOY payments after verified change
add_po("V-017", D(2025, 5, 30), 9200, "E-014", "E-003", [D(2025, 6, 13)], V17_NEW, "E-002")
scheme = [(D(2025, 7, 22), 9400, D(2025, 8, 13)), (D(2025, 7, 23), 9650, D(2025, 8, 14)),
          (D(2025, 7, 24), 9200, D(2025, 8, 14)), (D(2025, 7, 28), 9800, D(2025, 8, 15)),
          (D(2025, 7, 29), 9600, D(2025, 8, 18)), (D(2025, 8, 1), 9750, D(2025, 8, 19))]
for d, amt, pd_ in scheme:                                                                   # PLANT: the scheme
    add_po("V-031", d, amt, "E-044", "E-002", [pd_], V31_NEW, "E-002")
for m in range(1, 13):                                                                       # retainer, no PO
    d = D(2025, m, 5)
    pays.append(dict(date=d, vendor_id="V-002", amount=2500, po_idx=None, acct=None, appr=None))

po_df = pd.DataFrame(pos).sort_values(["date"]).reset_index()
idx_map = {old: f"PO-25-{i + 1:04d}" for i, old in enumerate(po_df["index"])}
po_df.insert(0, "po_no", [idx_map[i] for i in po_df["index"]])
po_df = po_df.drop(columns=["index"])
prows = []
for p in pays:
    d = p["date"]
    acct = p["acct"] or acct_on(p["vendor_id"], d)
    prows.append(dict(date=d, vendor_id=p["vendor_id"], amount=p["amount"], bank_account=acct,
                      approved_by=E2U[p["appr"]] if p["appr"] else E2U[default_appr(d)],
                      po_no=idx_map[p["po_idx"]] if p["po_idx"] is not None else None))
pay_df = pd.DataFrame(prows).sort_values("date").reset_index(drop=True)
pay_df.insert(0, "pay_id", [f"PAY-25-{i + 1:04d}" for i in range(len(pay_df))])
po_df["date"] = pd.to_datetime(po_df["date"]); pay_df["date"] = pd.to_datetime(pay_df["date"])

# ---------------------------------------------------------------- inventory
adj = []
ITEMS = ["Copper cable", "Control valves", "Electric motors", "Bearings", "Steel sheet", "Resin", "Fasteners", "Gaskets"]
for _ in range(38):
    who = rng.choice(["E-010", "E-011", "E-012", "E-012"])
    d = workday(D(2025, 1, 6), D(2025, 12, 19))
    if D(2025, 10, 8) <= d <= D(2025, 10, 15):
        continue
    val = rng.randrange(100, 2400, 10) if who in ("E-010", "E-011") else rng.randrange(300, 4800, 10)
    who = "E-012" if who == "E-011" else who
    adj.append((dtm(d, rng.randint(9, 16), rng.randint(0, 59)), rng.choice(ITEMS), rng.randint(5, 80), val, E2U[who],
                rng.choice(["Damaged", "Obsolete", "Count difference", "Expired"])))
for d, h, val in [(D(2025, 2, 12), 11, 6100), (D(2025, 5, 20), 14, 5400), (D(2025, 8, 5), 10, 7200)]:
    adj.append((dtm(d, h, 20), rng.choice(ITEMS), 120, val, E2U["E-012"], "Obsolete"))        # legitimate large write-offs
for ts, item, val in [(dtm(D(2025, 10, 11), 23, 10), "Copper cable", 8200), (dtm(D(2025, 10, 12), 22, 40), "Control valves", 7900),
                      (dtm(D(2025, 10, 13), 0, 35), "Electric motors", 7400), (dtm(D(2025, 10, 13), 23, 50), "Bearings", 7600),
                      (dtm(D(2025, 10, 14), 1, 15), "Copper cable", 7500)]:                    # PLANT: night write-offs before count
    adj.append((ts, item, rng.randint(40, 90), val, E2U["E-010"], "Damaged"))
adj_df = pd.DataFrame(sorted(adj), columns=["timestamp", "item", "qty", "value", "posted_by", "reason"])
adj_df.insert(0, "adj_id", [f"ADJ-{i + 1:03d}" for i in range(len(adj_df))])
count_df = pd.DataFrame([("SC-01", D(2025, 3, 14), "Main warehouse"), ("SC-02", D(2025, 6, 13), "Main warehouse"),
                         ("SC-03", D(2025, 10, 15), "Main warehouse"), ("SC-04", D(2025, 12, 12), "Main warehouse")],
                        columns=["count_id", "date", "location"])

# ---------------------------------------------------------------- sales
CUST = ["Delta Retail Group", "Orion Wholesale", "Brightway Stores", "Calder & Sons", "Evergreen Trading", "Falcon Supplies",
        "Granite Builders", "Harvest Foods", "Ivory Interiors", "Juniper Hardware", "Keystone Motors", "Lumen Electric",
        "Maple Distribution", "Nova Packaging", "Oakridge Retail", "Pinnacle Tools", "Quarry Materials", "Riverside Mart",
        "Sterling Auto", "Tidewater Imports", "Upland Farms", "Vista Homeware", "Willow Garden Centre", "Xenon Labs"]
so, cn = [], []
for _ in range(150):
    c = rng.choice([x for x in CUST if x not in ("Delta Retail Group", "Orion Wholesale")] + ["Delta Retail Group", "Orion Wholesale"])
    d = workday(D(2025, 1, 6), D(2025, 12, 19))
    if d.month in (3, 6, 9, 12) and d.day >= 24:
        d -= dt.timedelta(days=10)
    so.append((d, c, rng.randrange(2000, 30000, 10), "N", ""))
legit_ov = rng.sample([c for c in CUST if c not in ("Delta Retail Group", "Orion Wholesale")], 7)
for c in legit_ov:
    so.append((workday(D(2025, 2, 3), D(2025, 11, 14), [(D(2025, 3, 24), D(2025, 4, 2)), (D(2025, 6, 24), D(2025, 7, 2)), (D(2025, 9, 24), D(2025, 10, 2))]),
               c, rng.randrange(12000, 26000, 10), "Y", "E-004"))
so.append((D(2025, 4, 15), "Orion Wholesale", 14000, "Y", "E-004"))                 # near miss: override, tiny credit note
for d, amt in [(D(2025, 6, 27), 22400), (D(2025, 6, 30), 18800), (D(2025, 9, 26), 24100), (D(2025, 9, 29), 16900)]:
    so.append((d, "Delta Retail Group", amt, "Y", "E-004"))                           # PLANT: quarter-end overrides
so_df = pd.DataFrame(sorted(so, key=lambda x: x[0]), columns=["date", "customer", "amount", "credit_limit_override", "approved_by_emp"])
so_df.insert(0, "so_no", [f"SO-{i + 1:04d}" for i in range(len(so_df))])
so_df["approved_by"] = so_df.approved_by_emp.map(lambda e: E2U.get(e, ""))
so_df = so_df.drop(columns=["approved_by_emp"])
SO = so_df.set_index("so_no")
find = lambda cust, d, amt: so_df[(so_df.customer == cust) & (so_df.date == d) & (so_df.amount == amt)].so_no.iloc[0]
cns = []
for d, ref in [(D(2025, 7, 7), find("Delta Retail Group", D(2025, 6, 27), 22400)), (D(2025, 7, 8), find("Delta Retail Group", D(2025, 6, 30), 18800)),
               (D(2025, 10, 6), find("Delta Retail Group", D(2025, 9, 26), 24100)), (D(2025, 10, 8), find("Delta Retail Group", D(2025, 9, 29), 16900))]:
    cns.append((d, SO.loc[ref, "customer"], ref, SO.loc[ref, "amount"]))                # full reversals shortly after quarter start
ref = find("Orion Wholesale", D(2025, 4, 15), 14000)
cns.append((D(2025, 5, 2), "Orion Wholesale", ref, 1200))
for _ in range(9):
    r = so_df[so_df.credit_limit_override == "N"].sample(1, random_state=rng.randint(0, 9999)).iloc[0]
    cns.append((r.date + dt.timedelta(days=rng.randint(5, 40)), r.customer, r.so_no, round(r.amount * rng.uniform(0.02, 0.08))))
cn_df = pd.DataFrame(sorted(cns, key=lambda x: x[0]), columns=["date", "customer", "so_ref", "amount"])
cn_df.insert(0, "cn_no", [f"CN-{i + 1:04d}" for i in range(len(cn_df))])

# ---------------------------------------------------------------- expenses, licences
MERCH = ["Grand Plaza Hotel", "City Taxi Co", "Skyline Airways", "Bistro Verde", "Office World", "Fuel Stop", "Metro Rail"]
exp = []
for _ in range(150):
    e = rng.choice(emp_df.emp_id.tolist())
    exp.append((e, workday(D(2025, 1, 6), D(2025, 12, 19)), rng.randrange(20, 600, 5), rng.choice(MERCH),
                rng.choice(["Travel", "Meals", "Accommodation", "Supplies"]), rng.choice(["E-001", "E-003", "E-004"])))
exp.append(("E-016", D(2025, 4, 9), 420, "Grand Plaza Hotel", "Accommodation", "E-004"))
exp.append(("E-016", D(2025, 4, 9), 420, "Grand Plaza Hotel", "Accommodation", "E-004"))   # PLANT: duplicates (small)
exp.append(("E-018", D(2025, 9, 18), 380, "City Taxi Co", "Travel", "E-004"))
exp.append(("E-018", D(2025, 9, 18), 380, "City Taxi Co", "Travel", "E-004"))
exp_df = pd.DataFrame(sorted(exp, key=lambda x: x[1]), columns=["emp_id", "date", "amount", "merchant", "category", "approved_by"])
exp_df.insert(0, "claim_id", [f"EXP-{i + 1:04d}" for i in range(len(exp_df))])
lic_df = pd.DataFrame([("LIC-01", "Trade licence", "Municipality", D(2026, 11, 30)), ("LIC-02", "Environmental permit", "Environment agency", D(2026, 8, 15)),
                       ("LIC-03", "Fire safety certificate", "Civil defence", D(2026, 3, 20)), ("LIC-04", "ISO 9001 certificate", "Certification body", D(2027, 1, 31)),
                       ("LIC-05", "Boiler inspection", "Inspectorate", D(2026, 6, 30)), ("LIC-06", "Import permit", "Customs", D(2026, 10, 1)),
                       ("LIC-07", "Occupational safety licence", "Labour authority", D(2026, 9, 12))],
                      columns=["licence_id", "name", "authority", "expiry_date"])

# ---------------------------------------------------------------- risk register and audit plan
risks = pd.DataFrame([
    ("R01", "Procurement fraud and conflicted vendors", "Procurement", "Head of Procurement", 3, 4, "PO approval limits; vendor selection policy", D(2025, 10, 15)),
    ("R02", "Vendor master-data tampering", "Finance", "Finance Manager", 3, 4, "Call-back verification of bank changes; dual approval", D(2025, 10, 15)),
    ("R03", "Payroll fraud and ghost employees", "HR", "HR Manager", 2, 4, "HR-payroll reconciliation; attendance records", D(2025, 9, 20)),
    ("R04", "Inventory manipulation and shrinkage", "Operations", "Warehouse Supervisor", 4, 4, "Stock counts; adjustment approval", D(2025, 11, 2)),
    ("R05", "Fictitious sales and credit-limit abuse", "Sales", "Sales Director", 3, 3, "Credit policy; override approval", D(2025, 9, 20)),
    ("R06", "Expense-claim abuse", "Finance", "Finance Manager", 2, 3, "Receipts; manager approval", D(2025, 6, 30)),
    ("R07", "Segregation-of-duties and unauthorised IT access", "IT", "IT Administrator", 3, 4, "Role design; access reviews", D(2025, 9, 20)),
    ("R08", "Treasury and payment control weakness", "Finance", "Finance Manager", 2, 5, "Payment approval matrix; bank reconciliation", D(2025, 10, 15)),
    ("R09", "Production cost and yield variance", "Operations", "Plant Manager", 3, 3, "Standard costing; variance review", D(2025, 6, 30)),
    ("R10", "Regulatory and licence compliance (non-tax)", "Admin", "Company Secretary", 3, 3, "Licence register; renewal reminders", D(2025, 6, 30)),
    ("R11", "Cybersecurity: compromised or misused accounts", "IT", "IT Security Manager", 3, 4, "MFA; access reviews; leaver process; monitoring", D(2025, 9, 20)),
    ("R12", "Personal-data protection and privacy breach", "Legal & Compliance", "Data Protection Officer", 2, 5, "Data-access approvals; retention schedule; breach procedure", D(2025, 9, 20)),
], columns=["risk_id", "risk", "area", "owner", "likelihood", "impact", "key_controls", "last_tested"])
risks["counted"] = ""
plan = pd.DataFrame([
    ("A01", "Procurement and vendor selection review", "R01", "Q3", "Medium", 80),
    ("A02", "Vendor master-data and bank-change controls", "R02", "Q4", "Low", 60),
    ("A03", "Payroll and HR master data", "R03", "Q3", "Medium", 80),
    ("A04", "Inventory and stock-count controls", "R04", "Q2", "High", 120),
    ("A05", "Revenue and credit-control review", "R05", "Q3", "Medium", 80),
    ("A06", "Expense and travel policy", "R06", "Q2", "Low", 40),
    ("A07", "IT access and segregation of duties", "R07", "Q4", "Medium", 80),
    ("A08", "Treasury and payment controls", "R08", "Q3", "Medium", 80),
    ("A09", "Production cost and yield review", "R09", "Q3", "Medium", 100),
    ("A10", "Regulatory and licence compliance", "R10", "Q2", "Medium", 60),
    ("A11", "Cybersecurity: identity, access and authentication", "R11", "Q4", "Medium", 80),
    ("A12", "Data protection and privacy compliance", "R12", "Q3", "Medium", 80),
], columns=["audit_id", "title", "risk_id", "planned_quarter", "priority", "hours"])
plan["base_hours"] = plan["hours"]
plan["status"] = "Planned"


# =============================================================== cyber and data-protection additions
# A separate random generator is used, so everything generated above is exactly as before.
rng2 = random.Random(2025)


def wd2(d0, d1):
    while True:
        d = d0 + dt.timedelta(days=rng2.randint(0, (d1 - d0).days))
        if d.weekday() < 5:
            return d


clerks = emp_df[emp_df.job == "Accounts Clerk"].emp_id.tolist()
reps = [e for e in emp_df[emp_df.job == "Sales Rep"].emp_id if e not in ("E-016", "E-017", "E-018")]
L1, L2, L3 = clerks[0], reps[0], clerks[1]          # L1 used after leaving, L2 orphan account, L3 account already disabled
LEAVERS = {L1: D(2025, 7, 31), L2: D(2025, 9, 15), L3: D(2025, 10, 31)}
emp_df["exit_date"] = pd.NaT
for e, d in LEAVERS.items():
    emp_df.loc[emp_df.emp_id == e, "exit_date"] = pd.Timestamp(d)
    emp_df.loc[emp_df.emp_id == e, "status"] = "Left"
    ym = f"{d:%Y-%m}"
    payroll_df = payroll_df[~((payroll_df.emp_id == e) & (payroll_df.month > ym))]
    badge_df = badge_df[~((badge_df.emp_id == e) & (badge_df.month > ym))]
    leave_df = leave_df[~((leave_df.emp_id == e) & leave_df.start.map(lambda x, d=d: x > d))]
nid = int(leave_df.leave_id.str[3:].astype(int).max()) + 1
extra_leave = pd.DataFrame([(f"LV-{nid:03d}", "E-017", D(2025, 10, 20), D(2025, 10, 31), "Annual", "E-005"),
                            (f"LV-{nid + 1:03d}", "E-018", D(2025, 10, 6), D(2025, 10, 10), "Annual", "E-005")], columns=leave_df.columns)
leave_df = pd.concat([leave_df, extra_leave], ignore_index=True)

dept_of = dict(zip(emp_df.emp_id, emp_df.dept))
acc = []
for r in user_df.itertuples():
    acc.append(dict(account_id=r.user_id, emp_id=r.emp_id, type="Employee", privileged="Y" if "system_admin" in r.rights else "N",
                    mfa_enabled="N" if r.user_id == "it.admin2" else "Y", mfa_exception="", status="Active", created_date=D(2022, 1, 10)))
office = [e for e in emp_df.emp_id if dept_of[e] in ("Finance", "Sales", "Admin", "Procurement") and e not in set(user_df.emp_id) and e not in LEAVERS]
extra_emps = office[:10] + [L1, L2, L3]
for e in extra_emps:
    acc.append(dict(account_id=f"e.{int(e[2:]):03d}", emp_id=e, type="Employee", privileged="N", mfa_enabled="Y", mfa_exception="",
                    status="Disabled" if e == L3 else "Active", created_date=D(2023, 3, 1)))
acc.append(dict(account_id="svc.backup", emp_id="", type="Service", privileged="Y", mfa_enabled="N", status="Active", created_date=D(2021, 6, 1),
                mfa_exception="Service account: IP-restricted, vaulted credential, reviewed quarterly (EX-07)"))       # DECOY: documented exception
acc.append(dict(account_id="svc.erp", emp_id="", type="Service", privileged="N", mfa_enabled="N", mfa_exception="", status="Active", created_date=D(2021, 6, 1)))
acc.append(dict(account_id="vpn.contractor1", emp_id="", type="Contractor", privileged="N", mfa_enabled="N", mfa_exception="", status="Active", created_date=D(2025, 2, 1)))   # PLANT
acc_df = pd.DataFrame(acc)

SYS_BY_DEPT = {"Finance": ["ERP", "Email", "Payroll"], "Sales": ["CRM", "Email", "ERP"], "Admin": ["Email", "FileServer"], "Procurement": ["ERP", "Email"],
               "IT": ["ERP", "Email", "FileServer"], "HR": ["HRIS", "Payroll", "Email"], "Warehouse": ["ERP"]}
leave_by = {e: [(r.start, r.end) for r in leave_df[leave_df.emp_id == e].itertuples()] for e in leave_df.emp_id.unique()}


def gen_events(account, emp, systems, locs, n, end=D(2025, 12, 19)):
    dates, tries = [], 0
    while len(dates) < n and tries < n * 12:
        d = wd2(D(2025, 1, 6), end)
        tries += 1
        if any(a <= d <= b for a, b in leave_by.get(emp, [])):
            continue
        dates.append(d)
    out = []
    for i, d in enumerate(sorted(dates)):
        loc = locs[i] if i < len(locs) else rng2.choice(locs)
        ts = dtm(d, rng2.randint(8, 17), rng2.randint(0, 59))
        sysn = rng2.choice(systems)
        if rng2.random() < 0.05:
            out.append((ts - dt.timedelta(minutes=1), account, sysn, loc, "Fail"))
        out.append((ts, account, sysn, loc, "Success"))
    return out


log = []
for r in acc_df.itertuples():
    if r.type == "Employee":
        dep = dept_of[r.emp_id]
        locs = ["Head office", "Home (domestic)"] + (["Plant"] if dep in ("Warehouse", "Production", "Quality") else [])
        end = (LEAVERS[r.emp_id] - dt.timedelta(days=1)) if r.emp_id in LEAVERS else D(2025, 12, 19)
        n = 22 if r.emp_id in LEAVERS else 60
        log += gen_events(r.account_id, r.emp_id, SYS_BY_DEPT.get(dep, ["ERP", "Email"]), locs, n, end)
    elif r.account_id == "vpn.contractor1":
        log += gen_events(r.account_id, "", ["VPN"], ["Home (domestic)"], 14, D(2025, 9, 24))
    else:
        log += gen_events(r.account_id, "", ["FileServer"] if r.account_id == "svc.backup" else ["ERP"], ["Server room"], 70)
log.append((dtm(D(2025, 8, 12), 2, 14), "it.admin2", "ERP", "Overseas B", "Success"))                    # PLANT: privileged login from a new place, at night
t0 = dtm(D(2025, 9, 27), 3, 10)
for k in range(14):                                                                                         # PLANT: failed-login burst on the contractor VPN
    log.append((t0 + dt.timedelta(seconds=55 * k), "vpn.contractor1", "VPN", "Overseas A", "Fail"))
log.append((dtm(D(2025, 9, 27), 3, 24), "vpn.contractor1", "VPN", "Overseas A", "Success"))               # ...then a successful login
log.append((dtm(D(2025, 10, 23), 1, 50), "d.yardley", "CRM", "Overseas A", "Success"))                    # PLANT: login at night while the owner is on leave
log.append((dtm(D(2025, 10, 8), 10, 15), "e.zeller", "ERP", "Home (domestic)", "Success"))                 # DECOY: on leave, daytime, usual place
log.append((dtm(D(2025, 10, 14), 22, 30), f"e.{int(L1[2:]):03d}", "ERP", "Home (domestic)", "Success"))     # PLANT: leaver's account used after leaving
log_df = pd.DataFrame(sorted(log), columns=["timestamp", "account_id", "system", "location", "result"])
log_df.insert(0, "event_id", [f"EV-{i + 1:05d}" for i in range(len(log_df))])

da = []
for m in range(1, 13):
    da.append((dtm(D(2025, m, 26), 10, 5), "hr.frost", "Payroll", "Payroll register", "Export", 62, f"PAY-{m:02d}"))
for _ in range(10):
    da.append((dtm(wd2(D(2025, 1, 6), D(2025, 12, 19)), rng2.randint(9, 16), rng2.randint(0, 59)), "hr.frost", "HRIS", "Employee records", "View", rng2.randint(1, 40), ""))
for _ in range(18):
    a = rng2.choice(["c.winslow", "d.yardley", "e.zeller"])
    da.append((dtm(wd2(D(2025, 1, 6), D(2025, 10, 3)), rng2.randint(9, 16), rng2.randint(0, 59)), a, "CRM", "Customer records",
               rng2.choice(["View", "View", "Export"]), rng2.randint(20, 400), ""))
da.append((dtm(D(2025, 5, 22), 11, 30), "c.winslow", "CRM", "Customer records", "Export", 5200, "CHG-2231"))        # legitimate bulk export with a ticket
da.append((dtm(D(2025, 9, 27), 3, 41), "vpn.contractor1", "CRM", "Customer records", "Export", 18400, ""))           # PLANT
da.append((dtm(D(2025, 10, 23), 1, 58), "d.yardley", "CRM", "Customer records", "Export", 2100, ""))                # PLANT
da_df = pd.DataFrame(sorted(da), columns=["timestamp", "account_id", "system", "dataset", "action", "records", "ticket"])
da_df.insert(0, "access_id", [f"DA-{i + 1:04d}" for i in range(len(da_df))])

inc_df = pd.DataFrame([
    ("INC-01", dtm(D(2025, 2, 11), 9, 0), "Phishing email, no data lost", "N", 0, None, None, ""),
    ("INC-02", dtm(D(2025, 3, 4), 9, 0), "Misdirected email with customer details", "Y", 40, dtm(D(2025, 3, 6), 15, 0), dtm(D(2025, 3, 7), 10, 0), ""),
    ("INC-03", dtm(D(2025, 4, 15), 13, 0), "Malware on a workstation, no personal data", "N", 0, None, None, ""),
    ("INC-04", dtm(D(2025, 5, 6), 8, 30), "Lost laptop, encrypted disk", "N", 0, None, None, ""),
    ("INC-05", dtm(D(2025, 6, 18), 10, 0), "Misdirected payslip", "Y", 120, dtm(D(2025, 6, 21), 8, 0), dtm(D(2025, 6, 22), 9, 0), ""),   # 70 hours: NEAR MISS
    ("INC-06", dtm(D(2025, 7, 9), 16, 0), "Ransomware attempt blocked", "N", 0, None, None, ""),
    ("INC-07", dtm(D(2025, 7, 30), 11, 0), "USB device found and scanned", "N", 0, None, None, ""),
    ("INC-08", dtm(D(2025, 8, 20), 14, 0), "Contractor opened an HR folder, contained", "Y", 15, dtm(D(2025, 8, 22), 9, 0), dtm(D(2025, 8, 23), 9, 0), ""),
    ("INC-09", dtm(D(2025, 10, 9), 11, 0), "Customer database exported by an external account", "Y", 18400, dtm(D(2025, 10, 16), 14, 0), dtm(D(2025, 10, 21), 10, 0), "vpn.contractor1"),   # PLANT
], columns=["incident_id", "detected_at", "type", "personal_data", "records_affected", "regulator_notified_at", "customers_notified_at", "linked_account"])

dsr_rows = [("DSR-01", D(2025, 1, 14), 12, ""), ("DSR-02", D(2025, 2, 3), 20, ""), ("DSR-03", D(2025, 2, 24), 9, ""), ("DSR-04", D(2025, 3, 18), 25, ""),
            ("DSR-05", D(2025, 4, 9), 14, ""), ("DSR-06", D(2025, 5, 6), 28, ""), ("DSR-07", D(2025, 6, 3), 7, ""), ("DSR-08", D(2025, 7, 8), 22, ""),
            ("DSR-09", D(2025, 8, 12), 41, ""),                                                              # PLANT: late
            ("DSR-10", D(2025, 8, 26), 44, "Extended once under policy: complex request across several systems; requester informed on day 28"),   # DECOY
            ("DSR-11", D(2025, 9, 16), 18, ""), ("DSR-12", D(2025, 9, 30), 38, ""),                         # PLANT: late
            ("DSR-13", D(2025, 10, 21), 16, ""), ("DSR-14", D(2025, 11, 3), None, "")]                      # PLANT: still open and overdue
dsr_df = pd.DataFrame([(i, rec, rng2.choice(["Access", "Erasure", "Correction"]), rec + dt.timedelta(days=30),
                        (rec + dt.timedelta(days=days)) if days else None, note) for i, rec, days, note in dsr_rows],
                      columns=["request_id", "received_date", "request_type", "due_date", "closed_date", "extension_note"])

ret_df = pd.DataFrame([
    ("Customer contact records", "Sales", 7, D(2021, 3, 1), 0, ""), ("Payroll records", "Finance", 7, D(2019, 1, 31), 0, ""),
    ("Former employee HR files", "HR", 7, D(2016, 5, 12), 310, ""),                                         # PLANT
    ("Unsuccessful job applicants", "HR", 1, D(2023, 9, 4), 540, ""),                                       # PLANT
    ("CCTV footage", "Admin", 0.25, D(2025, 12, 10), 0, ""), ("Supplier contact records", "Procurement", 7, D(2020, 6, 1), 0, ""),
    ("Records under litigation hold", "Legal", 7, D(2015, 2, 2), 1200, "Legal hold LH-2025-03 (ongoing dispute), reviewed by counsel"),   # DECOY
], columns=["dataset", "owner", "retention_years", "oldest_record_date", "records_over_retention", "hold_note"])

OUT.mkdir(exist_ok=True)
sheets = {"Risks": risks, "AuditPlan": plan, "Employees": emp_df, "Leave": leave_df, "Delegations": deleg_df,
          "Payroll": payroll_df, "Badge": badge_df, "Users": user_df, "Vendors": vend_df, "VendorChanges": chg_df,
          "POs": po_df, "Payments": pay_df, "InvAdjustments": adj_df, "StockCounts": count_df, "SalesOrders": so_df,
          "CreditNotes": cn_df, "Expenses": exp_df, "Licences": lic_df, "Accounts": acc_df, "AccessLog": log_df, "DataAccess": da_df,
          "Incidents": inc_df, "DSR": dsr_df, "Retention": ret_df}
with pd.ExcelWriter(OUT / "northgate_dummy_data.xlsx", engine="openpyxl") as w:
    for name, df in sheets.items():
        df.to_excel(w, sheet_name=name, index=False)
print({k: len(v) for k, v in sheets.items()})
print("scheme POs total:", sum(a for _, a, _ in scheme))
