"""Headless UI smoke test of the whole loop (Streamlit AppTest). Run:  python tests_app.py"""
from streamlit.testing.v1 import AppTest

PAGES = ["① Load & register", "② Forensic run", "③ Cases", "④ Alerts", "⑤ Register update", "⑥ Audit programme", "⑦ Reports"]
at = AppTest.from_file("app.py", default_timeout=240).run()
assert not at.exception, at.exception


def btn(prefix):
    return next(b for b in at.button if b.label.startswith(prefix))


def go(p):
    at.sidebar.radio[0].set_value(p).run()
    assert not at.exception, (p, [e.value for e in at.exception])


btn("▶  Load").click().run()
assert at.session_state["book"] is not None and not at.exception, at.exception
print("loaded sheets:", len(at.session_state["book"]))
btn("▶  Run forensic cycle 1").click().run()
assert not at.exception, [e.value for e in at.exception]
cy = at.session_state["cycles"][0]
print("cycle 1 ->", sum(t["ran"] for t in cy.tests_run), "/", len(cy.tests_run), "tests |", len(cy.cases), "cases | page:", at.session_state["page"])
for p in PAGES[1:5]:
    go(p)
    print("page OK:", p)
go(PAGES[4])
btn("Approve all").click().run()
expected = sum(x["action"] in ("Raise", "Cool") for x in cy.reg_proposals)
assert sum(d["status"] == "Approved" for d in at.session_state["reg_dec"].values()) == expected, at.session_state["reg_dec"]
print("approved register changes:", expected)
go(PAGES[5])
btn("Approve all").click().run()
print("approved audit changes:", sum(v == "Approved" for v in at.session_state["aud_dec"].values()))
btn("▶  Apply approved changes and run cycle 2").click().run()
assert not at.exception, [e.value for e in at.exception]
cy2 = at.session_state["cycles"][1]
print("cycle 2 ->", sum(t["ran"] for t in cy2.tests_run), "/", len(cy2.tests_run), "tests |", len(cy2.cases), "cases | cleared:",
      sum(f["status"] == "cleared" for f in cy2.findings), "| page:", at.session_state["page"])
assert sum(t["ran"] for t in cy2.tests_run) == len(cy2.tests_run) == 32
go(PAGES[5])
assert btn("▶  Apply approved changes and run cycle 3").disabled, "Apply should stay off until something is approved"
btn("Approve all").click().run()
assert not btn("▶  Apply approved changes and run cycle 3").disabled, "approving programme changes must switch Apply on"
print("cycle 2: approving programme changes switches the Apply button on")
for p in PAGES[1:6]:
    go(p)
    print("cycle 2 page OK:", p)
go(PAGES[4])
print("proposals now:", [(x["risk_id"], x["action"]) for x in cy2.reg_proposals if x["action"] != "No change"])
go(PAGES[6])
btn("Prepare reports").click().run()
assert not at.exception, [e.value for e in at.exception]
print("reports:", sorted(at.session_state["reports"]))
# --- the loop ends: approving everything each time, cycle 3 has nothing left to approve
at = AppTest.from_file("app.py", default_timeout=240).run()
btn("▶  Load").click().run()
btn("▶  Run forensic cycle 1").click().run()
for n in (1, 2):
    go(PAGES[4]); btn("Approve all").click().run()
    go(PAGES[5]); btn("Approve all").click().run()
    btn(f"▶  Apply approved changes and run cycle {n + 1}").click().run()
assert len(at.session_state["cycles"]) == 3, len(at.session_state["cycles"])
for p in (PAGES[4], PAGES[5]):
    go(p)
    assert any("Settled" in s.value for s in at.success), "settled message missing on " + p
    assert not [b for b in at.button if b.label.startswith("▶  Apply approved")], "Apply must be hidden when settled"
print("cycle 3: 'Settled' message shown on pages 5 and 6, nothing left to approve")
go(PAGES[5]); btn("Go to ⑦ Reports").click().run()
assert at.sidebar.radio[0].value == PAGES[6], "Go to Reports must open page 7"
print("settled: the 'Go to Reports' button opens page 7")
print("UI SMOKE TEST PASSED")
