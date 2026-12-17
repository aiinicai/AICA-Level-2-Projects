"""Tests for the action pack: owners, calendar (.ics), draft e-mails, tracker plan and progress import."""
import datetime as dt
import email
import io
import json
import sys
import zipfile
from email import policy
from pathlib import Path

import pandas as pd
import pytest
from icalendar import Calendar

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from engine import classify_documents, load_config, load_dataset, map_manual, run_assessment  # noqa: E402
from engine import actionpack as ap  # noqa: E402

DATA = ROOT / "sample_data" / "Demo_Ledgerwise_and_Co"
START = dt.date(2026, 12, 15)


@pytest.fixture(scope="module")
def ctx():
    ck, rules = load_config()
    ds = load_dataset(DATA)
    mm, _ = map_manual(ds.manual_sections, [i for i in ck["firm_items"] if i["test"] == "manual"])
    ty, _ = classify_documents(pd.concat(ds.file_indexes.values()).document.unique())
    res = run_assessment(ds, ck, rules, mm, ty, dt.date(2025, 3, 31))
    plan = ap.build_plan(res["findings"], ds, START)
    return ds, res, plan, ap.plan_id(ds, res, START)


def test_owner_assignment(ctx):
    ds, res, plan, _ = ctx
    assert len(plan) == 15
    row = plan.set_index("id")
    assert row.loc["FIRM-B6.01", "owner"].startswith("CA Anil Verma")          # QC partner
    assert row.loc["FIRM-B2.03", "owner"].startswith("CA Bhavna Iyer")         # independence partner
    eng = ds.register.set_index("eng_id")
    for r in plan[plan.scope != "FIRM"].itertuples():                          # engagement partner
        assert r.owner == ds.profile["partners"][eng.loc[r.scope, "partner"]]
    assert plan.owner_email.str.endswith("@ledgerwise.example").all()


def test_target_dates_by_priority(ctx):
    *_, plan, _ = ctx
    days = {"High": 30, "Medium": 60, "Low": 90}
    assert all(r.target_date == START + dt.timedelta(days=days[r.priority]) for r in plan.itertuples())
    assert list(plan.priority) == sorted(plan.priority, key=["High", "Medium", "Low"].index)


def test_ics_is_valid_calendar(ctx):
    ds, _, plan, pid = ctx
    raw = ap.build_ics(plan, ds.profile["firm_name"], pid)
    assert all(len(l.encode()) <= 75 for l in raw.decode().split("\r\n"))      # RFC 5545 line folding
    cal = Calendar.from_ical(raw)
    ev = [c for c in cal.walk("VEVENT")]
    assert len(ev) == 15 and len({str(e["UID"]) for e in ev}) == 15
    e0 = next(e for e in ev if "B6.01" in str(e["SUMMARY"]))
    assert e0.decoded("DTSTART") == START + dt.timedelta(days=30)
    assert "Add a monitoring policy" in str(e0["SUMMARY"])
    assert [a for a in e0.walk("VALARM")][0]["TRIGGER"].to_ical() == b"-P3D"


def test_draft_emails(ctx):
    ds, _, plan, pid = ctx
    em = ap.build_emails(plan, ds.profile["firm_name"], pid, "qc@ledgerwise.example")
    assert len(em) == plan.owner.nunique() == 3
    for name, raw in em.items():
        m = email.message_from_bytes(raw, policy=policy.default)
        assert m["X-Unsent"] == "1" and m["To"].endswith("@ledgerwise.example")
        owner_rows = plan[plan.owner_email == m["To"]]
        assert f"{len(owner_rows)} peer-review action(s)" in m["Subject"]
        att = [p for p in m.iter_attachments()]
        assert att[0].get_filename() == "PeerReady_actions.ics"
        assert len(Calendar.from_ical(att[0].get_content()).walk("VEVENT")) == len(owner_rows)
        assert m.get_body(("html",)) is not None and m.get_body(("plain",)) is not None


def test_tracker_plan_and_progress_roundtrip(ctx):
    ds, res, plan, pid = ctx
    doc = json.loads(ap.tracker_plan(plan, ds, res, pid))
    assert doc["schema"] == ap.PLAN_SCHEMA and doc["plan_id"] == pid and len(doc["actions"]) == 15
    acts = doc["actions"]
    acts[0]["status"], acts[0]["comment"] = "Done", "Policy approved"
    acts[1]["status"] = "In progress"
    prog = {"schema": ap.PROGRESS_SCHEMA, "plan_id": pid, "exported_at": "2026-12-20T10:00:00", "actions": acts}
    meta, df = ap.read_progress(json.dumps(prog).encode(), pid)
    s = ap.progress_summary(df, today=START)
    assert (s["done"], s["in_progress"], s["open"], s["overdue"]) == (1, 1, 13, 0)
    s_late = ap.progress_summary(df, today=START + dt.timedelta(days=45))     # High items now past due
    assert s_late["overdue"] == int((df.priority == "High").sum()) - 1


@pytest.mark.parametrize("mutate,msg", [
    (lambda d: d.update(schema="other"), "Not a PeerReady"),
    (lambda d: d.update(plan_id="PR-OTHER"), "not the current plan"),
    (lambda d: d["actions"][0].update(status="Closed"), "Unknown status"),
])
def test_progress_validation(ctx, mutate, msg):
    ds, res, plan, pid = ctx
    doc = json.loads(ap.tracker_plan(plan, ds, res, pid))
    prog = {"schema": ap.PROGRESS_SCHEMA, "plan_id": pid, "actions": doc["actions"]}
    mutate(prog)
    with pytest.raises(ValueError, match=msg):
        ap.read_progress(json.dumps(prog).encode(), pid)


def test_pack_zip(ctx):
    ds, res, plan, pid = ctx
    z = zipfile.ZipFile(io.BytesIO(ap.pack_zip(plan, ds, res, pid)))
    names = z.namelist()
    assert "PeerReady_actions_all.ics" in names and "PeerReady_tracker_plan.json" in names and "README.txt" in names
    assert sum(n.startswith("draft_emails/") for n in names) == 3
