"""Checks the engine against the planted answer key (docs/ANSWER_KEY.md). Run:  python tests_answer_key.py"""
from riskpulse import engine, loader
from riskpulse.config import Params

book, log = loader.load_path("demo_data/northgate_dummy_data.xlsx")
assert not loader.check_sheets(book)
p = Params()
c1 = engine.run_cycle(book, book["Risks"], book["AuditPlan"], p, 1)
ok = True


def check(name, cond):
    global ok
    print(("PASS " if cond else "FAIL ") + name)
    ok &= bool(cond)


def find_case(cy, *tests):
    return next((c for c in cy.cases if set(tests) <= set(c["tests"])), None)


props = {x["risk_id"]: x for x in c1.reg_proposals}
net, cyber = find_case(c1, "B2", "S2"), find_case(c1, "B11", "S8")
check("C1 24 of 32 tests ran; of the deep tests only D5 (R04 starts High)", sum(t["ran"] for t in c1.tests_run) == 24 and {t["test"] for t in c1.tests_run if t["ran"] and t["depth"] == 3} == {"D5"})
check("C1 twelve cases; exposure 250,700; 21,350 personal records", len(c1.cases) == 12 and round(sum(c["exposure"] for c in c1.cases)) == 250700 and sum(c["records"] for c in c1.cases) == 21350)
check("C1 connected fraud case: 88,400 across R01,R02,R03,R07,R08,R11", net and round(net["exposure"]) == 88400 and net["risks"] == ["R01", "R02", "R03", "R07", "R08", "R11"])
check("C1 cyber evidence joins it: IT admin account without MFA (B10) and new-location login (S7)", {"B10", "S7"} <= set(net["tests"]))
check("C1 contractor-VPN case: 18,400 records, tests B10,B11,B12,B15,S8, risks R11+R12", cyber and cyber["records"] == 18400 and set(cyber["tests"]) == {"B10", "B11", "B12", "B15", "S8"} and cyber["risks"] == ["R11", "R12"])
check("C1 export during leave (2,100 records) flagged by B12 only", any(c["records"] == 2100 and c["tests"] == ["B12"] for c in c1.cases))
check("C1 leaver accounts case (S6) and retention case (850 records) and late-request case", any(c["tests"] == ["S6"] for c in c1.cases) and any(c["records"] == 850 for c in c1.cases) and any(c["tests"] == ["B13"] for c in c1.cases))
check("C1 sales 82,200; inventory 38,600; decoys flagged at shallow depth (18,500; 16,800)", {round(c["exposure"]) for c in c1.cases} >= {82200, 38600, 18500, 16800})
check("C1 baseline exceptions cleared with reasons: CC-14, MFA exception EX-07, DSR-10 extension, legal hold", sorted(f["test"] for f in c1.findings if f["status"] == "cleared") == ["B10", "B13", "B14", "B6"])
check("C1 near misses not flagged: 9,850 PO; INC-05 at 70 hours; only the two unapproved bulk exports", not any("V-022" in k for c in c1.cases for k in c["entities"])
      and not any("INC-05" in f["detail"] for f in c1.findings) and sum(f["test"] == "B12" for f in c1.findings) == 2)
check("C1 register: R01-R05, R07, R08, R11, R12 raised; R10 cooled; R06 no change; R09 not covered",
      all(props[r]["action"] == "Raise" for r in ("R01", "R02", "R03", "R04", "R05", "R07", "R08", "R11", "R12")) and props["R10"]["action"] == "Cool"
      and props["R06"]["action"] == "No change" and props["R09"]["action"] == "Not covered")
check("C1 new likelihoods R11=4 R12=4 (R12 scores 20: sev-3 finding and 21,350 records)", props["R11"]["new_L"] == 4 and props["R12"]["new_L"] == 4 and props["R12"]["new_rating"] == "Critical")

from riskpulse import tests as T
check("Test types: 11 control signals and 21 forensic indicators (32 tests)", sum(v == "Control signal" for v in T.KIND.values()) == 11 and sum(v == "Forensic indicator" for v in T.KIND.values()) == 21 and len(T.KIND) == 32)
check("Fraud case is tagged 'control gap with evidence of misuse' (4 control signals + 5 forensic indicators)", net["pattern"] == "Control gap with evidence of misuse" and net["kinds"]["control"] >= 4 and net["kinds"]["forensic"] >= 5)
check("Cyber contractor case also pairs control signals with forensic indicators", cyber["pattern"] == "Control gap with evidence of misuse")

ids = {x["risk_id"] for x in c1.reg_proposals if x["action"] in ("Raise", "Cool")}
reg2, chg = engine.apply_register(c1.register, c1.reg_proposals, ids, "HIA", p.as_of, 1, c1.tests_run)
ap = engine.propose_audit(book["AuditPlan"], reg2, c1.cases, p)
q = {a["audit_id"]: a["q_to"] for a in ap}
check("Audit: A04, A08, A12 to Q1; A11 to Q2; A06, A10 pushed to Q4; four special reviews added", q["A04"] == "Q1" and q["A08"] == "Q1" and q["A12"] == "Q1" and q["A11"] == "Q2" and q["A06"] == "Q4" and q["A10"] == "Q4" and sum(a["action"] == "Add" for a in ap) == 4)
check("Register change log has 10 entries", len(chg) == 10)
plan2 = engine.apply_audit(book["AuditPlan"], ap, {a["audit_id"] for a in ap if a["action"] in ("Change", "Add")})

c2 = engine.run_cycle(book, reg2, plan2, p, 2)
p2 = {x["risk_id"]: x for x in c2.reg_proposals}
net2, cyber2 = find_case(c2, "B2", "S2"), find_case(c2, "B11", "S8")
live2 = {f["test"] for f in c2.findings if f["status"] == "flagged"}
check("C2 all 32 tests ran", sum(t["ran"] for t in c2.tests_run) == 32)
check("C2 every deep test D1-D9 flagged something", {f"D{i}" for i in range(1, 10)} <= live2)
check("C2 connected fraud case has 13 tests; exposure still 88,400", len(net2["tests"]) == 13 and round(net2["exposure"]) == 88400)
check("C2 contractor case gains D8 (export after anomalous login) and D9 (detected 12 days late)", {"D8", "D9"} <= set(cyber2["tests"]) and cyber2["records"] == 18400)
d7 = [f for f in c2.findings if f["test"] == "D7" and f["status"] == "flagged"]
check("C2 on-leave daytime ERP login by the other employee is NOT flagged: D7 flags only one account", len(d7) == 1 and "sys:d.yardley" in [k for k, _ in d7[0]["entities"]]
      and not any("e.zeller" in f["detail"] for f in c2.findings))
check("C2 leave case: D7 + D8 + B12 on the 2,100-record export", any({"D7", "D8", "B12"} <= set(c["tests"]) and c["records"] == 2100 for c in c2.cases))
check("C2 leaver's account used after leaving (D6) joins the S6 case", any({"D6", "S6"} <= set(c["tests"]) for c in c2.cases))
check("C2 both fraud-side decoys cleared with reasons (delegation DL-01; approved sick leave)", sum(f["status"] == "cleared" and f["test"] in ("S2", "S3") for f in c2.findings) == 2)
check("C2 ten cases; exposure 215,400; records unchanged at 21,350", len(c2.cases) == 10 and round(sum(c["exposure"] for c in c2.cases)) == 215400 and sum(c["records"] for c in c2.cases) == 21350)
check("C2 only R01, R02, R03, R11, R12 raised again (new deep evidence)", {r for r, x in p2.items() if x["action"] == "Raise"} == {"R01", "R02", "R03", "R11", "R12"})
check("C2 R10 not cooled further (already Low)", p2["R10"]["action"] == "No change")
print("exposure:", round(sum(c["exposure"] for c in c1.cases)), "->", round(sum(c["exposure"] for c in c2.cases)), "| cases:", len(c1.cases), "->", len(c2.cases))
assert ok, "answer key mismatch"
print("ALL CHECKS PASSED")
