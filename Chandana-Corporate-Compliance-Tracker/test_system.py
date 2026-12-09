"""
test_system.py - Phase 7 automated checks for the Corporate Compliance Intelligence System.

Run from the project folder:   python test_system.py
It uses a TEMPORARY database and fictional data only, so your real compliance.db is untouched.
It makes NO OpenAI calls (no API cost). Each check prints PASS or FAIL; a summary follows.
"""
import json
import os
import re
import sys
import tempfile
from datetime import date
from pathlib import Path

HERE = Path(__file__).parent.resolve()
sys.path.insert(0, str(HERE))
TMP = Path(tempfile.mkdtemp(prefix="cci_test_"))
os.environ["COMPLIANCE_DB_PATH"] = str(TMP / "test.db")   # must be set before importing database

import compliance_engine as engine          # noqa: E402
import compliance_store as cstore           # noqa: E402
import database                              # noqa: E402
import tracker_store as tstore              # noqa: E402
import utils                                 # noqa: E402

RESULTS = []


def check(group, name, condition, detail=""):
    RESULTS.append((group, name, bool(condition), detail))
    print(f"[{'PASS' if condition else 'FAIL'}] {group}: {name}" + (f"  ({detail})" if detail and not condition else ""))


def raises(func, *args, **kwargs):
    try:
        func(*args, **kwargs)
    except ValueError as error:
        return str(error)
    except Exception as error:  # any other exception type is a failure of validation design
        return None
    return None


def field(value, status="Verified"):
    return {"value": value, "ai_value": value, "status": status, "source_document": "fictional.pdf",
            "source_location": "Page 1", "confidence": "High", "extraction_type": "direct", "calculation": None}


def profile(fy="FY 2025-26", **over):
    values = {"company_name": "ABC Manufacturing Private Limited", "company_type": "Private Limited Company",
              "financial_year": fy, "paid_up_share_capital": 300.0, "turnover": 4850.0,
              "total_income": 4888.5, "gst_registration_type": "Regular"}
    values.update(over)
    return {"approved_at": "08-12-2026 10:00", "financial_year": fy,
            "fields": {k: field(v) for k, v in values.items()},
            "assumptions": [], "conflicts": [], "other_information": [], "source_files": []}


FULL_FACTS = {"agm_date": "2026-09-22", "prior_year_turnover_lakh": "4310", "reserves_and_surplus_lakh": "925.9",
              "is_holding_or_subsidiary": "false", "is_section8_or_special_act_company": "false",
              "max_bank_fi_borrowings_during_year_lakh": "1300"}


def outcomes(prof, facts, rules=None):
    ev = engine.evaluate_all(prof, facts, rules)
    return {r["rule_id"]: r for r in ev["results"]}


def run():
    # ---------------------------------------------------------- 1. upload validation
    g = "Upload validation"
    check(g, "PDF accepted", utils.validate_upload("a.pdf", 1000)[0])
    check(g, "DOCX accepted", utils.validate_upload("a.DOCX", 1000)[0])
    check(g, ".exe rejected", not utils.validate_upload("virus.exe", 1000)[0])
    check(g, "double extension 'a.pdf.exe' rejected", not utils.validate_upload("a.pdf.exe", 1000)[0])
    check(g, "empty file rejected", not utils.validate_upload("a.pdf", 0)[0])
    check(g, "oversize file rejected", not utils.validate_upload("a.pdf", 16 * 1024 * 1024, 15)[0])
    check(g, "file without extension rejected", not utils.validate_upload("report", 1000)[0])
    saved = utils.save_upload("../../evil name!.pdf", b"%PDF-1.4 test")
    check(g, "path traversal neutralised (saved inside uploads folder)",
          saved.resolve().parent == utils.UPLOAD_DIR.resolve() and ".." not in saved.name, str(saved))
    try:
        saved.unlink()
    except OSError:
        pass

    g = "Identifier formats"
    check(g, "valid CIN accepted", utils.is_valid_cin("U28999MH2015PTC000001"))
    check(g, "short CIN rejected", not utils.is_valid_cin("U28999MH2015PTC0001"))
    check(g, "CIN with lowercase letters accepted after upper-casing", utils.is_valid_cin("u28999mh2015ptc000001"))
    check(g, "blank CIN rejected", not utils.is_valid_cin(""))
    check(g, "valid PAN accepted", utils.is_valid_pan("AABCA1234F"))
    check(g, "invalid PAN rejected", not utils.is_valid_pan("AABC1234F"))
    check(g, "None PAN rejected", not utils.is_valid_pan(None))

    # ---------------------------------------------------------- 2. document extractor (no AI)
    g = "Document reading"
    import importlib.util
    if importlib.util.find_spec("document_extractor") is None:
        print("[SKIP] Document reading: document_extractor.py not found in this folder")
    else:
        try:
            import document_extractor as de
            missing = de.extract_text(TMP / "does_not_exist.pdf")
            check(g, "missing file returns a warning, does not crash", bool(missing.get("warnings")))
            bad = TMP / "corrupt.pdf"
            bad.write_bytes(b"this is not a pdf")
            out = de.extract_text(bad)
            check(g, "corrupt PDF handled without crash",
                  isinstance(out, dict) and (out.get("warnings") or out.get("total_chars", 0) == 0))
            fake = TMP / "corrupt.docx"
            fake.write_bytes(b"not a docx")
            out = de.extract_text(fake)
            check(g, "corrupt DOCX handled without crash", isinstance(out, dict))
        except ImportError as error:
            check(g, "document_extractor libraries installed (PyMuPDF / python-docx)", False, str(error))

    # ---------------------------------------------------------- 3. database
    g = "Database"
    database.init_db()
    cid = database.add_client("ABC Manufacturing Private Limited", "U28999MH2015PTC000001", "AABCA1234F")
    check(g, "client saved", database.get_client(cid)["client_name"].startswith("ABC"))
    check(g, "duplicate CIN rejected", raises(database.add_client, "Another Co", "U28999MH2015PTC000001") is not None)
    check(g, "blank client name rejected", raises(database.add_client, "   ") is not None)
    cid2 = database.add_client("No CIN Client")
    cid3 = database.add_client("Second No CIN Client")
    check(g, "several clients without CIN allowed", cid2 and cid3)
    check(g, "find by CIN works", database.find_client_by_cin("u28999mh2015ptc000001")["id"] == cid)
    check(g, "client without profile has no current profile", database.get_current_profile(cid2) is None)
    p1 = database.save_approved_profile(cid, profile(), "CA Tester", "first")
    p2 = database.save_approved_profile(cid, profile(turnover=5000.0), "CA Tester", "second")
    current = database.get_current_profile(cid)
    check(g, "newest approved profile is current", current["profile_id"] == p2 and current["fields"]["turnover"]["value"] == 5000.0)
    check(g, "old profile version kept", len(database.list_profiles(cid)) == 2)
    check(g, "approvals logged", len(database.list_approvals(cid)) >= 2)
    # persistence: reconnect and read again
    database.init_db()
    check(g, "data persists across a new connection", database.get_current_profile(cid)["profile_id"] == p2)
    with database.connect() as conn:
        columns = [r["name"].lower() for t in ("clients", "documents", "company_profiles")
                   for r in conn.execute(f"PRAGMA table_info({t})")]
    check(g, "no API key column / secret stored in database", not any("api" in c or "secret" in c for c in columns))

    # ---------------------------------------------------------- 4. rules file
    g = "Rules file"
    rules = engine.load_rules()
    check(g, "rules.json loads", bool(rules["rules"]))
    check(g, "every rule is 'Pending' CA verification in the file",
          all(r["ca_verification_status"] == "Pending" for r in rules["rules"]))
    check(g, "every rule has sources", all(r.get("sources") for r in rules["rules"]))
    check(g, "every rule has a rule_version and legislation", all(r.get("rule_version") and r.get("legislation") for r in rules["rules"]))
    engine_text = (HERE / "compliance_engine.py").read_text(encoding="utf-8")
    check(g, "no legal thresholds hardcoded in engine (no 1000 / 10000 / 5000 / 2500 literals)",
          not re.search(r"\b(1000|10000|5000|2500|4000)\b", engine_text))

    # ---------------------------------------------------------- 5. engine behaviour
    g = "Engine"
    full = outcomes(profile(), FULL_FACTS)
    check(g, "AOC-4 applicable with due date AGM+30", full["CA-AOC4"]["outcome"] == "Applicable" and full["CA-AOC4"]["statutory_due_date"] == "2026-10-22")
    check(g, "small company -> MGT-7A applicable, MGT-7 not", full["CA-MGT7A"]["outcome"] == "Applicable" and full["CA-MGT7"]["outcome"] == "Not applicable")
    check(g, "CARO 'not applicable' is routed to verification, never final", full["CA-CARO2020"]["outcome"] == "Requires further verification")
    # missing data
    none_facts = outcomes(profile(), {})
    check(g, "missing facts -> 'Insufficient information' (never silently 'Not applicable')",
          none_facts["CA-MGT7"]["outcome"] == "Insufficient information" and none_facts["CA-MGT7"]["missing_info"])
    check(g, "missing AGM date -> no invented due date", none_facts["CA-AOC4"]["statutory_due_date"] is None)
    # missing profile values
    no_turnover = outcomes(profile(turnover=None), FULL_FACTS)
    check(g, "missing turnover -> tax audit not decided", no_turnover["IT-44AB"]["outcome"] in ("Insufficient information", "Requires further verification"))
    # invalid facts
    bad_facts = dict(FULL_FACTS, prior_year_turnover_lakh="abc", agm_date="not-a-date")
    try:
        bad = outcomes(profile(), bad_facts)
        check(g, "invalid fact text does not crash the engine", True)
        check(g, "invalid number treated as missing", bad["CA-MGT7"]["outcome"] in ("Insufficient information", "Requires further verification"))
        check(g, "invalid AGM date gives no due date", bad["CA-AOC4"]["statutory_due_date"] is None)
    except Exception as error:
        check(g, "invalid fact text does not crash the engine", False, repr(error))
    # not a small company
    big = outcomes(profile(paid_up_share_capital=1500.0), FULL_FACTS)
    check(g, "paid-up above limit -> MGT-7 applicable, MGT-7A not", big["CA-MGT7"]["outcome"] == "Applicable" and big["CA-MGT7A"]["outcome"] == "Not applicable")
    holding = outcomes(profile(), dict(FULL_FACTS, is_holding_or_subsidiary="true"))
    check(g, "holding/subsidiary company is not 'small'", holding["CA-MGT7"]["outcome"] == "Applicable")
    # one person company
    opc = outcomes(profile(company_type="One Person Company"), FULL_FACTS)
    check(g, "OPC -> MGT-7A applicable", opc["CA-MGT7A"]["outcome"] == "Applicable")
    # public company
    pub = outcomes(profile(company_type="Public Limited Company"), FULL_FACTS)
    check(g, "public company -> MGT-7 applicable", pub["CA-MGT7"]["outcome"] == "Applicable")
    # year gating
    y27 = outcomes(profile(fy="FY 2026-27"), FULL_FACTS)
    check(g, "FY 2026-27 -> Income-tax Act 2025 placeholder requires verification", y27.get("IT-2025-ACT-NOTICE", {}).get("outcome") == "Requires further verification")
    check(g, "FY 2026-27 -> 1961-Act tax-audit rule not shown", "IT-44AB" not in y27)
    y23 = outcomes(profile(fy="FY 2023-24"), FULL_FACTS)
    check(g, "FY outside rule coverage -> 'Requires further verification', not guessed",
          y23["IT-44AB"]["outcome"] == "Requires further verification" if "IT-44AB" in y23 else True)
    # tax audit cash conditions
    mid = outcomes(profile(turnover=500.0), dict(FULL_FACTS))
    check(g, "turnover 1-10 cr without cash facts -> not decided", mid["IT-44AB"]["outcome"] in ("Insufficient information", "Requires further verification"))
    mid_ok = outcomes(profile(turnover=500.0), dict(FULL_FACTS, cash_receipts_within_5pct="true", cash_payments_within_5pct="true"))
    check(g, "turnover 1-10 cr with both cash tests met -> not applicable", mid_ok["IT-44AB"]["outcome"] == "Not applicable")
    # GST
    unreg = outcomes(profile(gst_registration_type="Unregistered"), FULL_FACTS)
    check(g, "no regular GST registration -> GSTR-9 not applicable", unreg["GST-GSTR9"]["outcome"] in ("Not applicable", "Requires further verification"))
    # all four outcome values are within the allowed set
    check(g, "every outcome is one of the four allowed values",
          all(r["outcome"] in engine.OUTCOMES for r in full.values()))
    check(g, "every result lists its inputs and reasons", all(r["reason_lines"] for r in full.values()))
    check(g, "engine is deterministic (same input, same output)",
          json.dumps(engine.evaluate_all(profile(), FULL_FACTS)["results"], sort_keys=True)
          == json.dumps(engine.evaluate_all(profile(), FULL_FACTS)["results"], sort_keys=True))

    # ---------------------------------------------------------- 6. store: facts, assessments, decisions
    g = "Assessment storage"
    cstore.init_store()
    rule_map = cstore.sync_rules(rules)
    cstore.set_rule_verification(rule_map["CA-AOC4"]["db_id"], "CA verified", "CA Tester")
    rule_map = cstore.sync_rules(rules)
    check(g, "re-syncing rules keeps CA verification status", rule_map["CA-AOC4"]["status"] == "CA verified")
    check(g, "rule verification needs a name", raises(cstore.set_rule_verification, rule_map["CA-MGT7"]["db_id"], "CA verified", "") is not None)
    check(g, "facts need the CA's name", raises(cstore.save_facts, cid, "FY 2025-26", {"agm_date": "2026-09-22"}, "") is not None)
    cstore.save_facts(cid, "FY 2025-26", FULL_FACTS, "CA Tester")
    check(g, "facts are kept per financial year", cstore.get_facts(cid, "FY 2025-26") and not cstore.get_facts(cid, "FY 2026-27"))
    check(g, "facts are kept per client", not cstore.get_facts(cid2, "FY 2025-26"))
    cstore.save_facts(cid, "FY 2025-26", {"agm_date": None}, "CA Tester")
    check(g, "blank fact removes stored value", "agm_date" not in cstore.get_facts(cid, "FY 2025-26"))
    cstore.save_facts(cid, "FY 2025-26", {"agm_date": "2026-09-22"}, "CA Tester")
    current = database.get_current_profile(cid)
    ev = engine.evaluate_all(current, cstore.get_facts(cid, "FY 2025-26"), rules)
    cstore.save_assessment(cid, current["profile_id"], ev, rule_map)
    items = cstore.list_assessments(current["profile_id"])
    check(g, "assessment saved for every rule", len(items) == len(ev["results"]))
    check(g, "new assessments await CA review", all(i["ca_status"] == "Pending CA review" for i in items))
    aoc = next(i for i in items if i["rule_id"] == "CA-AOC4")
    check(g, "override without remarks refused", raises(cstore.record_decision, aoc["id"], cid, "Overridden: Not applicable", "CA Tester", "") is not None)
    check(g, "decision without CA name refused", raises(cstore.record_decision, aoc["id"], cid, "Approved", "") is not None)
    check(g, "invalid decision refused", raises(cstore.record_decision, aoc["id"], cid, "Whatever", "CA Tester") is not None)
    cstore.record_decision(aoc["id"], cid, "Approved", "CA Tester")
    cstore.save_assessment(cid, current["profile_id"], ev, rule_map)
    again = next(i for i in cstore.list_assessments(current["profile_id"]) if i["rule_id"] == "CA-AOC4")
    check(g, "CA decision survives re-run when engine result is unchanged", again["ca_status"] == "Approved")
    changed = json.loads(json.dumps(ev))
    for r in changed["results"]:
        if r["rule_id"] == "CA-AOC4":
            r["outcome"] = "Not applicable"
    cstore.save_assessment(cid, current["profile_id"], changed, rule_map)
    reset = next(i for i in cstore.list_assessments(current["profile_id"]) if i["rule_id"] == "CA-AOC4")
    check(g, "CA decision resets when the engine result changes", reset["ca_status"] == "Pending CA review")
    cstore.save_assessment(cid, current["profile_id"], ev, rule_map)

    # ---------------------------------------------------------- 7. tracker
    g = "Tracker"
    tstore.init_tracker()
    items = cstore.list_assessments(current["profile_id"])
    check(g, "nothing tracked before CA approval", tstore.sync_from_assessments(cid, items, "FY 2025-26", "CA Tester")["created"] == 0)
    for i in items:
        if i["rule_id"] in ("CA-AOC4", "IT-44AB", "GST-MONTHLY"):
            cstore.record_decision(i["id"], cid, "Approved", "CA Tester")
        if i["rule_id"] == "CA-MGT7":   # engine says Not applicable; approving it must NOT create tracking
            cstore.record_decision(i["id"], cid, "Approved", "CA Tester")
    items = cstore.list_assessments(current["profile_id"])
    check(g, "sync needs a CA name", raises(tstore.sync_from_assessments, cid, items, "FY 2025-26", "") is not None)
    counts = tstore.sync_from_assessments(cid, items, "FY 2025-26", "CA Tester")
    check(g, "only approved + applicable are tracked", counts["created"] == 3, str(counts))
    check(g, "running sync twice creates no duplicates", tstore.sync_from_assessments(cid, items, "FY 2025-26", "CA Tester")["created"] == 0)
    rows = tstore.list_tracking(cid, today=date(2026, 12, 8))
    status = {r["compliance_name"][:12]: r["display_status"] for r in rows}
    check(g, "past due and not completed -> Overdue", any(r["display_status"] == "Overdue" for r in rows))
    check(g, "no fixed date -> never Overdue", all(r["display_status"] != "Overdue" for r in rows if not r["statutory_due_date"]))
    check(g, "future due date -> not overdue", tstore.display_status({"status": "Not started", "statutory_due_date": "2027-01-01"}, date(2026, 12, 8)) == "Not started")
    tid = rows[0]["id"]
    check(g, "Completed needs a completion date", raises(tstore.update_tracking, tid, "CA Tester", "Completed") is not None)
    check(g, "invalid date refused", raises(tstore.update_tracking, tid, "CA Tester", "In progress", internal_target_date="31-02-2026") is not None)
    check(g, "update needs a name", raises(tstore.update_tracking, tid, "", "In progress") is not None)
    check(g, "invalid status refused", raises(tstore.update_tracking, tid, "CA Tester", "Done") is not None)
    tstore.update_tracking(tid, "CA Tester", "Completed", "Staff A", "2026-09-25", "2026-09-28", "SRN-TEST", "filed")
    after = tstore.list_tracking(cid, today=date(2026, 12, 8))
    check(g, "completed item is no longer overdue", next(r for r in after if r["id"] == tid)["display_status"] == "Completed")
    check(g, "internal target kept separate from statutory date",
          next(r for r in after if r["id"] == tid)["internal_target_date"] == "2026-09-25"
          and next(r for r in after if r["id"] == tid)["statutory_due_date"] != "2026-09-25")
    check(g, "change history recorded", len(tstore.list_history(tid)) >= 2)
    m = tstore.dashboard_metrics(after)
    check(g, "dashboard counts add up", m["completed"] + m["pending"] + m["overdue"] == m["applicable"], str(m))
    aoc_item = next(i for i in items if i["rule_id"] == "CA-AOC4")
    cstore.record_decision(aoc_item["id"], cid, "Overridden: Not applicable", "CA Tester", "test override")
    removed = tstore.sync_from_assessments(cid, cstore.list_assessments(current["profile_id"]), "FY 2025-26", "CA Tester")
    check(g, "tracked item removed when CA overrides to Not applicable", removed["deactivated"] == 1)
    check(g, "removed item no longer on dashboard", len(tstore.list_tracking(cid)) == len(after) - 1)

    # ---------------------------------------------------------- 8. security hygiene
    g = "Security"
    pattern = re.compile(r"sk-[A-Za-z0-9_\-]{20,}")
    leaks = [p.name for p in HERE.glob("*.py") if pattern.search(p.read_text(encoding="utf-8", errors="ignore"))]
    check(g, "no API key typed into any .py file", not leaks, str(leaks))
    gitignore = HERE / ".gitignore"
    check(g, ".gitignore lists .env", gitignore.exists() and ".env" in gitignore.read_text(encoding="utf-8"))
    check(g, ".gitignore lists the database and uploads",
          gitignore.exists() and "compliance.db" in gitignore.read_text(encoding="utf-8") and "uploads" in gitignore.read_text(encoding="utf-8"))
    check(g, "AI disclaimer present in app.py", "indicative only" in (HERE / "app.py").read_text(encoding="utf-8"))
    ai_file = HERE / "ai_extractor.py"
    if ai_file.exists():
        text = ai_file.read_text(encoding="utf-8")
        check(g, "ai_extractor reads key from environment", "OPENAI_API_KEY" in text and "getenv" in text.replace("environ.get", "getenv"))
        check(g, "ai_extractor does not print document text", not re.search(r"print\(.*(text|document)", text))


if __name__ == "__main__":
    try:
        run()
    except Exception as error:   # a crash in the test script itself should be visible, not hidden
        import traceback
        traceback.print_exc()
        print(f"\nTEST SCRIPT STOPPED EARLY: {type(error).__name__}: {error}")
    failed = [r for r in RESULTS if not r[2]]
    print("\n" + "=" * 60)
    print(f"Checks run: {len(RESULTS)}   Passed: {len(RESULTS) - len(failed)}   Failed: {len(failed)}")
    for group, name, _, detail in failed:
        print(f"  FAILED -> {group}: {name} {detail}")
    print("Temporary test database:", TMP)
