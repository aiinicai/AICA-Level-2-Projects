"""End-to-end database tests for MSME Compliance Hub.

python3 -I supabase/tests/run_tests.py <pg_bin_dir> [<but0id.xlsx> <udyam_batch.xlsx>]
Boots a throwaway PostgreSQL, applies shim + migrations + seed, then checks the business rules.
"""
import datetime as dt, json, os, sys, uuid
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pgtest import PG, apply_all

FAILS = []


def check(name, cond, detail=""):
    print(("PASS " if cond else "FAIL ") + name + (f"  [{detail}]" if detail else ""))
    if not cond:
        FAILS.append(name)


def q1(cur, sql, args=None):
    cur.execute(sql, args)
    return cur.fetchone()[0]


def as_user(cur, uid):
    cur.execute("reset role")
    cur.execute("select set_config('request.jwt.claims', %s, false)", (json.dumps({"sub": str(uid), "role": "authenticated"}),))
    cur.execute("set role authenticated")


def as_system(cur):
    cur.execute("reset role")
    cur.execute("select set_config('request.jwt.claims', '', false)")


def xlsx_rows(path):
    import openpyxl
    wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
    ws = wb.worksheets[0]
    it = ws.iter_rows(values_only=True)
    hdr = [str(h) if h is not None else f"col{i}" for i, h in enumerate(next(it))]
    out = []
    for r in it:
        if all(v is None for v in r):
            continue
        out.append({h: (v.isoformat()[:10] if isinstance(v, (dt.date, dt.datetime)) else v) for h, v in zip(hdr, r)})
    return out


def main():
    pg = PG(sys.argv[1])
    try:
        conn = pg.connect()
        apply_all(conn)
        cur = conn.cursor()
        # company-domain rule: blocks other domains, then relaxed for the test users below
        try:
            cur.execute("insert into auth.users (id, email) values (gen_random_uuid(), 'someone@gmail.com')")
            check("non-company e-mail blocked", False)
        except Exception as e:
            check("non-company e-mail blocked", "company e-mail" in str(e))
        cur.execute("insert into auth.users (id, email) values (gen_random_uuid(), 'ok.user@starcement.co.in')")
        cur.execute("delete from auth.users where email = 'ok.user@starcement.co.in'")
        cur.execute("delete from app_user where email = 'ok.user@starcement.co.in'")
        cur.execute("update app_setting set value = '[]' where key = 'allowed_email_domains'")

        # ── 1. interest engine against the reference FAQ examples (DAYS_30) ──
        for ap, end, exp in [("2026-05-01", "2026-06-20", 23043), ("2026-04-16", "2026-06-20", 30044), ("2026-07-15", "2026-08-29", 20720)]:
            # FAQ uses 16.5% throughout; force that by using dates before the Oct-2026 change
            v = q1(cur, "select round(sum(interest)) from app.interest_engine(1000000, %s, %s, '[]', 'DAYS_30')", (ap, end))
            check(f"FAQ interest {ap}->{end} = {exp}", int(v) == exp, f"got {v}")
        v = q1(cur, "select round(sum(interest),2) from app.interest_engine(1000000, '2026-09-20', '2026-11-29', '[{\"date\":\"2026-10-20\",\"amount\":400000}]', 'CALENDAR')")
        check("rate change + part payment slices", abs(float(v) - 25555.10) < 1, f"got {v}")
        n = q1(cur, "select count(distinct annual_rate) from app.interest_engine(1000000, '2026-09-20', '2026-11-29', '[]', 'CALENDAR')")
        check("two rates used across 7-Oct-2026", n == 2)
        v = q1(cur, "select count(*) from app.interest_engine(1000000, '2026-09-20', '2026-09-20', '[]')")
        check("no interest on the appointed day itself", v == 0)

        # ── 2. bootstrap users (first sign-up becomes ADMIN) ──
        admin, approver, ap, plant_u = (uuid.uuid4() for _ in range(4))
        cur.execute("insert into auth.users (id, email) values (%s, 'kk@starcement.example')", (str(admin),))
        check("first user is active ADMIN", q1(cur, "select role || active::text from app_user where id = %s", (str(admin),)) == "ADMINtrue")
        cur.execute("insert into company values ('1000','Star Cement Ltd',null,null)")
        cur.execute("insert into plant (plant_code, company_code, name) values ('P100','1000','Lumshnong'),('P200','1000','Guwahati')")
        as_user(cur, admin)
        for uid, email, role, plants in [(approver, "cfo@x.example", "APPROVER", None), (ap, "ap@x.example", "AP", None),
                                         (plant_u, "plant@x.example", "PLANT", ["P200"])]:
            cur.execute("select user_upsert(%s, %s, %s, null, %s, true)", (email, role.title(), role, plants))
        as_system(cur)
        for uid, email in [(approver, "cfo@x.example"), (ap, "ap@x.example"), (plant_u, "plant@x.example")]:
            cur.execute("insert into auth.users (id, email) values (%s, %s)", (str(uid), email))
        check("pre-created users linked on sign-up", q1(cur, "select count(*) from app_user where id in (%s,%s,%s)", (str(approver), str(ap), str(plant_u))) == 3)

        # ── 3. vendor feeds: real files if given, else a small sample ──
        as_user(cur, admin)
        if len(sys.argv) >= 4:
            ids, batch = xlsx_rows(sys.argv[2]), xlsx_rows(sys.argv[3])
        else:
            ids = [{"udyam_number": "UDYAM-AS-03-0001587", "Business Partner": "51000004", "Identification Type": "MSME02",
                    "Valid To": "2026-03-31"}]
            batch = []
        t0 = dt.datetime.now()
        tot = {"row_count": 0, "error_count": 0}
        for i in range(0, len(ids), 2000):
            r = q1(cur, "select import_feed('VENDOR_IDS', %s::jsonb, 'but0id.xlsx')", (json.dumps(ids[i:i + 2000], default=str),))
            tot["row_count"] += r["row_count"]; tot["error_count"] += r["error_count"]
        print("   VENDOR_IDS", tot, "in", (dt.datetime.now() - t0).seconds, "s")
        check("BUT0ID feed loads", tot["row_count"] == len(ids) and tot["error_count"] <= len(ids) * 0.01, str(tot))
        if batch:
            t0 = dt.datetime.now(); tot = {"row_count": 0, "error_count": 0}
            for i in range(0, len(batch), 2000):
                r = q1(cur, "select import_feed('UDYAM_BATCH', %s::jsonb, 'udyam.xlsx')", (json.dumps(batch[i:i + 2000], default=str),))
                tot["row_count"] += r["row_count"]; tot["error_count"] += r["error_count"]
            print("   UDYAM_BATCH", tot, "in", (dt.datetime.now() - t0).seconds, "s")
            check("Udyam batch loads", tot["row_count"] == len(batch) and tot["error_count"] <= len(batch) * 0.01, str(tot))
            st = q1(cur, "select status from app.derive_status('UDYAM-AS-03-0001587', '2026-11-29')")
            check("Premier Cryogenics (Small 2026-27) = MSE", st == "MSE", st)
            st = q1(cur, "select status from app.derive_status('UDYAM-WB-09-0034537', '2026-11-29')")
            check("Air Voice Communication (trading) = TRADER-PSL", st == "TRADER-PSL", st)
            cur.execute("select derived_status, count(*) from vendor group by 1 order by 2 desc")
            print("   vendor status mix:", cur.fetchall())
            cur.execute("""select udyam_no, protected_till from vendor where derived_status = 'MED-PROTECTED' limit 1""")
            row = cur.fetchone()
            check("some vendors MED-PROTECTED with a protected_till date", row is not None and row[1] is not None, str(row))
            mm = q1(cur, "select count(*) from vendor_v where sap_mismatch")
            print("   SAP tag vs Udyam mismatches:", mm)

        # ── 4. invoices for a known MSE vendor, a trader and a medium ──
        as_system(cur)
        cur.execute("insert into vendor_bp (bp_number, udyam_no, vendor_name) values ('T1','UDYAM-WB-09-0034537','Air Voice') on conflict (bp_number) do update set udyam_no=excluded.udyam_no")
        cur.execute("insert into vendor (udyam_no, enterprise_name, psl_only) values ('UDYAM-WB-09-0034537','AIR VOICE COMMUNICATION', true) on conflict (udyam_no) do update set psl_only = true")
        cur.execute("""insert into vendor (udyam_no, enterprise_name, registration_date) values ('UDYAM-WB-10-0016725','TEST SMALL CO','2021-03-27')
                       on conflict (udyam_no) do nothing""")
        cur.execute("insert into udyam_classification values ('UDYAM-WB-10-0016725','2026-27','Small','2026-04-22','TEST') on conflict do nothing")
        cur.execute("insert into vendor_bp (bp_number, udyam_no, vendor_name) values ('S1','UDYAM-WB-10-0016725','Test Small') on conflict (bp_number) do update set udyam_no=excluded.udyam_no")
        as_user(cur, ap)
        items = [
            # MSE, 30 days credit, accepted 1-Sep, paid in part → overdue
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000001", "Line Item": "1", "BP Number": "S1", "Plant": "P100",
             "Invoice Date": "28/08/2026", "Delivery Date": "01/09/2026", "Gross Amount": "1,18,000.00", "TDS Amount": "2000", "Agreed Credit Days": "30",
             "Doc Type": "re", "Purch Org": "1000", "Purch Group": "P01"},
            # MSE, no credit days → 15, due soon
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000002", "BP Number": "S1", "Plant": "P200",
             "Invoice Date": "2026-11-20", "Delivery Date": "2026-11-20", "Gross Amount": 50000},
            # MSE, 90 days agreed → capped 45, paid late
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000003", "BP Number": "S1", "Plant": "P100",
             "Invoice Date": "2026-07-01", "Delivery Date": "2026-07-01", "Gross Amount": 1000000, "Agreed Credit Days": 90, "GL Type": "Capital"},
            # trader → out of scope
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000004", "BP Number": "T1", "Plant": "P100",
             "Invoice Date": "2026-06-01", "Gross Amount": 25000},
            # objection within 15 days, defect cleared later
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000005", "BP Number": "S1", "Plant": "P200",
             "Invoice Date": "2026-08-05", "Delivery Date": "2026-08-05", "Gross Amount": 200000, "Agreed Credit Days": 30},
            # bad row
            {"Company Code": "1000", "Fiscal Year": "2026", "Doc No": "5100000006", "BP Number": "S1", "Invoice Date": "31/02/2026x", "Gross Amount": 10},
        ]
        r = q1(cur, "select import_feed('OPEN_ITEMS', %s::jsonb, 'open.xlsx')", (json.dumps(items),))
        check("open items: 5 ok, 1 error", r["row_count"] == 6 and r["error_count"] == 1, json.dumps(r)[:200])
        r = q1(cur, "select import_feed('ACCEPTANCE', %s::jsonb, 'acc.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000005", "objection_date": "2026-08-12", "defect_cleared_date": "2026-08-25"}]),))
        check("acceptance feed", r["error_count"] == 0, json.dumps(r))
        r = q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'pay.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000001", "line_item": "1", "clearing_doc": "1500000001", "clearing_date": "2026-10-15", "amount": "50,000.00", "doc_type": "ZP"},
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000003", "clearing_doc": "1500000002", "clearing_date": "2026-09-29", "amount": 1000000}]),))
        check("payments feed", r["error_count"] == 0, json.dumps(r))
        # payment posted before its invoice -> error; after loading the invoice, retry fixes it
        rp = q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'early.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000030", "clearing_doc": "P30/2026", "clearing_date": "2026-11-01", "amount": 100}]),))
        q1(cur, "select import_feed('OPEN_ITEMS', %s::jsonb, 'late.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000030", "bp_number": "S1", "plant": "P100", "invoice_date": "2026-10-01", "gross_amount": 100}]),))
        rr = q1(cur, "select retry_import_errors(%s)", (rp["batch_id"],))
        check("retry of failed upload rows", rp["error_count"] == 1 and rr["fixed"] == 1 and rr["still_failing"] == 0, json.dumps(rr))
        cur.execute("select doc_type, purch_org, purch_group from invoice_v where doc_no = '5100000001'")
        check("buyer fields stored", cur.fetchone() == ("RE", "1000", "P01"))
        r2 = q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'cm.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000005", "clearing_doc": "CM1/2026", "clearing_date": "2026-11-20", "amount": 200000, "mode": "DEBIT_NOTE", "doc_type": "RE"}]),))
        check("credit memo loaded", r2["error_count"] == 0)
        r3 = q1(cur, "select import_feed('OPEN_ITEMS', %s::jsonb, 'rev.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000009", "bp_number": "S1", "plant": "P100",
             "invoice_date": "2026-06-01", "gross_amount": 5000, "reversed": "X"}]),))
        r4 = q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'ret.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000002", "clearing_doc": "RT1/2026", "clearing_date": "2026-11-21", "amount": 2500, "mode": "RETENTION", "doc_type": "RT"}]),))
        check("reversed invoice + retention loaded", r3["error_count"] == 0 and r4["error_count"] == 0, json.dumps(r4)[:200])
        check("payment doc type stored", q1(cur, "select doc_type from payment_allocation where clearing_doc = '1500000001'") == "ZP")

        as_system(cur)
        check("upload requested a background refresh", q1(cur, "select value from app_setting where key='refresh_requested_at'") is not None)
        cur.execute("select app.run_requested_refresh()")
        check("background refresh clears the request", q1(cur, "select value from app_setting where key='refresh_requested_at'") is None)
        cur.execute("delete from notification")
        res = q1(cur, "select refresh_all('2026-11-29')")
        print("   refresh_all:", res)
        cur.execute("select doc_no, status, acceptance_date, credit_days, appointed_day, net_payable, outstanding, days_overdue, interest_to_date from invoice order by doc_no")
        inv = {r[0]: r for r in cur.fetchall()}
        check("credit days capped at 45 and paid late", inv["5100000003"][3] == 45 and inv["5100000003"][1] == "PAID_LATE", str(inv["5100000003"]))
        check("no credit days → 15, due soon", inv["5100000002"][3] == 15 and inv["5100000002"][1] == "DUE_SOON", str(inv["5100000002"]))
        check("trader invoice out of scope", inv["5100000004"][1] == "OUT_OF_SCOPE")
        check("reversed invoice cancelled", q1(cur, "select status from invoice where doc_no='5100000009'") == "CANCELLED")
        check("retention reduces payable, not a payment", q1(cur, "select retention_amount::text || '/' || outstanding::text from invoice where doc_no='5100000002'") == "2500.00/47500.00")
        check("full credit memo after due date = no interest, not paid late",
              inv["5100000005"][1] == "PAID_ON_TIME" and float(inv["5100000005"][8]) == 0, str(inv["5100000005"]))
        check("objection within 15 days moves acceptance to 25-Aug", str(inv["5100000005"][2]) == "2026-08-25", str(inv["5100000005"][2]))
        check("net payable = gross − TDS", float(inv["5100000001"][5]) == 116000.0)
        check("partly paid item overdue with interest", inv["5100000001"][1] == "OVERDUE" and inv["5100000001"][8] > 0, str(inv["5100000001"]))
        # 90-day example from FAQ, but at the CALENDAR basis and the real rate (5.50% bank rate in Aug–Sep 2026 = 16.5%)
        v = q1(cur, "select interest_to_date from invoice where doc_no = '5100000003'")
        exp = q1(cur, "select round(sum(interest),2) from app.interest_engine(1000000, '2026-08-15', '2026-09-29', '[]', 'CALENDAR')")
        check("paid-late interest cached", abs(float(v) - float(exp)) < 0.01, f"{v} vs {exp}")
        tasks = q1(cur, "select count(*) from action_task where status <> 'CLOSED'")
        check("tasks opened for due/overdue items", tasks == 2, str(tasks))   # doc 5 is settled by a credit memo
        check("digest notification created", q1(cur, "select count(*) from notification where subject like 'MSME daily digest%'") == 2)
        check("overdue task owned by buyer group", q1(cur, "select owner_group from action_task t join invoice i on i.id=t.invoice_id where i.doc_no='5100000001'") == "PG-P01")
        check("task without purchasing group stays with plant AP", q1(cur, "select owner_group from action_task t join invoice i on i.id=t.invoice_id where i.doc_no='5100000002'") == "AP-P200")
        as_user(cur, admin)
        cur.execute("select user_upsert(p_email => 'buyer@x.example', p_full_name => 'Buyer', p_role => 'PLANT', p_purch_groups => array['p01'])")
        as_system(cur)
        cur.execute("insert into auth.users (id, email) values (gen_random_uuid(), 'buyer@x.example')")
        cur.execute("delete from notification")
        q1(cur, "select refresh_all('2026-11-29')")
        check("buyer gets escalation + own digest", q1(cur, "select count(*) from notification n join app_user u on u.id = n.user_id where u.email='buyer@x.example'") >= 4)
        check("escalation level 3 for 59-day overdue", q1(cur, "select escalation_level from action_task t join invoice i on i.id=t.invoice_id where i.doc_no='5100000001'") == 3)

        # ── 5. RLS: plant user sees only P200 ──
        as_user(cur, plant_u)
        n = q1(cur, "select count(*) from invoice_v")
        check("PLANT user sees only own plant invoices", n == 2, str(n))
        n = q1(cur, "select count(*) from action_task_v")
        check("PLANT user sees only own plant tasks", n == 1, str(n))
        # unit scope: same user switched from plant list to unit GGU-TEST (P200 only)
        as_system(cur)
        check("guess_unit from SAP plant name", q1(cur, "select app.guess_unit('1010','D101','BANDERDEWA(AP) CPW SCL-GGU')") == "SCL-GGU"
              and q1(cur, "select app.guess_unit('1017','D801','SILCHAR CPW SCNEL-CGU')") == "SCNEL-CGU")
        cur.execute("select plant_set_unit(array['P200'], 'ggu-test')")
        cur.execute("update app_user set plants = null, units = array['GGU-TEST'] where id = %s", (str(plant_u),))
        as_user(cur, plant_u)
        n = q1(cur, "select count(*) from invoice_v")
        check("unit-scoped user sees only that unit's invoices", n == 2, str(n))
        as_system(cur)
        cur.execute("update app_user set plants = array['P200'], units = null where id = %s", (str(plant_u),))
        as_user(cur, plant_u)
        try:
            cur.execute("select save_rate('2027-01-01', 5.25)")
            check("PLANT user cannot add rates", False)
        except Exception as e:
            conn.rollback() if not conn.autocommit else None
            check("PLANT user cannot add rates", "Not allowed" in str(e))
        try:
            cur.execute("update invoice set outstanding = 0")
            check("direct table writes blocked", False)
        except Exception as e:
            check("direct table writes blocked", "permission denied" in str(e))

        # ── 6. maker-checker on rates and interest runs ──
        as_user(cur, admin)
        rid = q1(cur, "select save_rate('2027-02-06', 5.25, 0.25, null, 3, 'test')")
        try:
            cur.execute("select approve_rate(%s, true)", (rid,)); check("ADMIN cannot approve", False)
        except Exception as e:
            check("ADMIN cannot approve", "APPROVER" in str(e))
        as_user(cur, approver)
        cur.execute("select approve_rate(%s, false, 'test reject')", (rid,))
        check("approver rejects rate", q1(cur, "select status from rate_master where id=%s", (rid,)) == "REJECTED")

        as_user(cur, ap)
        run = q1(cur, "select create_interest_run('MONTH_END','1000','2026-11-01','2026-11-30')")
        tot = q1(cur, "select totals from interest_run where id=%s", (run,))
        print("   November run totals:", tot)
        check("interest run has the overdue items", tot["items"] >= 1 and float(tot["interest_period"]) > 0)
        cur.execute("select submit_interest_run(%s)", (run,))
        as_user(cur, approver)
        cur.execute("select decide_interest_run(%s, true, 'ok')", (run,))
        check("run frozen and rates locked", q1(cur, "select status from interest_run where id=%s", (run,)) == "FROZEN"
              and q1(cur, "select bool_or(locked) from rate_master") is True)

        # ── 7. reports, dashboard, help, explain ──
        as_user(cur, ap)
        for code, p in [("AGEING", {"company_code": "1000", "as_on": "2026-11-29"}), ("SEC22", {"company_code": "1000", "fy_end": "2027-03-31"}),
                        ("MSME1", {"company_code": "1000", "half": "2026-H2"}), ("43BH", {"company_code": "1000", "fy_end": "2027-03-31"}),
                        ("BRSR", {"company_code": "1000", "fy": "2026-27", "accounts_payable": 250, "procurement_cost": 2600}),
                        ("INTEREST_REGISTER", {"company_code": "1000", "from": "2026-04-01", "to": "2026-11-29"}),
                        ("AC_PACK", {"company_code": "1000", "quarter_end": "2026-12-31"})]:
            r = q1(cur, "select report_run(%s, %s::jsonb)", (code, json.dumps(p)))
            check(f"report {code} runs", r is not None and "rows" in r, json.dumps(r.get("summary") if r else None, default=str)[:160])
        r = q1(cur, "select report_run('MSME1', '{\"company_code\":\"1000\",\"half\":\"2026-H2\"}')")
        check("MSME-1 H2 lists the 116k item pending > 45 days", any(x["doc_no"] == "5100000001" for x in r["rows"]))
        d = q1(cur, "select dashboard_summary('1000', null, '2026-11-29')")
        check("dashboard summary", d["overdue"]["count"] >= 1 and len(d["ageing"]) == 5 and len(d["trend"]) == 6, json.dumps(d["overdue"]))
        cur.execute("select id, title from search_help('appointed day interest', 5)")
        hits = cur.fetchall()
        check("help search finds articles", len(hits) > 0, str(hits[:3]))
        cur.execute("select count(*) from search_help('43B(h)', 5)")
        check("help search fallback for 43B(h)", cur.fetchone()[0] > 0)
        r = q1(cur, "select report_run('SAP_TAG', '{\"as_on\":\"2026-11-29\"}')")
        check("SAP tag correction report", r is not None and "rows" in r, json.dumps(r["summary"])[:300])
        if batch:
            st = q1(cur, "select app.expected_sap_type(status, class) from app.derive_status('UDYAM-WB-09-0034537', '2026-11-29')")
            check("micro/small trader expects MSME05", st == "MSME05", st)
        check("name normalisation", q1(cur, "select app.norm_name('M/S. Premier Cryogenics Pvt. Ltd.')") == "PREMIER CRYOGENICS")
        check("same name in different form is not a mismatch", q1(cur, "select app.name_mismatch('PREMIER CRYOGENICS LTD', 'M/S PREMIER CRYOGENICS LIMITED')") is False)
        check("different name is a mismatch", q1(cur, "select app.name_mismatch('SHREE GANESH TRADERS', 'PREMIER CRYOGENICS LIMITED')") is True)
        check("PAN inside GSTIN checked", q1(cur, "select app.pan_gstin_issue('AAACP1234C', '18AAACP9999C1Z5')") == "PAN differs from PAN in GSTIN"
              and q1(cur, "select app.pan_gstin_issue('AAACP1234C', '18AAACP1234C1Z5')") is None)
        as_user(cur, admin)
        rv = q1(cur, "select import_feed('VENDOR_IDS', %s::jsonb, 'ids.xlsx')", (json.dumps([
            {"udyam_number": "UDYAM-WB-10-0016725", "Business Partner": "S1", "Identification Type": "MSME02", "Vendor Name": "Totally Different Name", "PAN": "abcde1234f", "GSTIN": "19ABCDE9999F1Z5"}]),))
        dq2 = q1(cur, "select data_quality_issues()")
        check("vendor feed with name/PAN/GSTIN + mismatch counts", rv["error_count"] == 0 and dq2["counts"]["name_mismatch"] >= 1 and dq2["counts"]["pan_gstin"] >= 1, json.dumps(dq2["counts"]))
        check("dashboard shows name / PAN-GSTIN counts", "name_mismatch" in q1(cur, "select dashboard_summary()")["data_quality"])
        as_user(cur, ap)
        e = q1(cur, "select vendor_status_explain('UDYAM-WB-09-0034537')")
        check("status explain gives a reason", e["status"] == "TRADER-PSL" and "trading" in e["reason"].lower(), e["reason"])
        w = q1(cur, "select calc_interest_whatif(1000000, '2026-05-01', '2026-06-20')")
        check("what-if calculator", w["total"] > 0 and w["basis"] == "CALENDAR", str(w["total"]))
        tl = q1(cur, "select invoice_timeline((select id from invoice where doc_no='5100000005'))")
        check("timeline has acceptance + appointed day", {"Accepted", "Appointed day (due)"} <= {x["event"] for x in tl["events"]})
        dq = q1(cur, "select data_quality_issues()")
        check("data quality counts", "counts" in dq, json.dumps(dq["counts"]))
        sid = q1(cur, "select chat_log(null, 'user', 'Which items are overdue?', null, null, null)")
        check("chat log creates session", sid is not None)
        tid = q1(cur, "select id from action_task where status <> 'CLOSED' limit 1")
        cur.execute("select task_update(%s, 'IN_PROGRESS', 'QC_HOLD', null, 'Waiting for QC report')", (tid,))
        check("task comment saved", q1(cur, "select count(*) from task_comment where task_id=%s", (tid,)) == 1)
        as_user(cur, approver)
        sid = q1(cur, "select report_freeze('SEC22', '{\"company_code\":\"1000\",\"fy_end\":\"2027-03-31\"}')")
        check("approver freezes report", q1(cur, "select status from report_snapshot where id=%s", (sid,)) == "FROZEN")
        cur.execute("select password_changed()")
        check("me() carries must_change_password", "must_change_password" in q1(cur, "select me()"))
        # advance (open down payment) dated before the due date; clearing still pending in SAP
        as_user(cur, ap)
        q1(cur, "select import_feed('OPEN_ITEMS', %s::jsonb, 'adv-inv.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000020", "bp_number": "S1", "plant": "P100",
             "invoice_date": "2026-04-30", "delivery_date": "2026-04-30", "gross_amount": 6405172.20, "agreed_credit_days": 30}]),))
        q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'adv.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000020", "clearing_doc": "DP:150000080/2026", "clearing_date": "2026-04-08", "amount": 6405172.20, "mode": "ADVANCE", "doc_type": "KZ"}]),))
        as_system(cur)
        q1(cur, "select refresh_all('2026-11-29')")
        check("invoice paid by advance = paid on time, no interest",
              q1(cur, "select status || '/' || interest_to_date::text from invoice where doc_no='5100000020'") == "PAID_ON_TIME/0.00")
        as_user(cur, ap)
        q1(cur, "select import_feed('PAYMENTS', %s::jsonb, 'clr.xlsx')", (json.dumps([
            {"company_code": "1000", "fiscal_year": "2026", "doc_no": "5100000020", "clearing_doc": "1500009999/2026-11-30", "clearing_date": "2026-04-08", "amount": 6405172.20, "mode": "MANUAL", "doc_type": "KZ"}]),))
        as_system(cur)
        check("advance replaced by the clearing, not counted twice",
              q1(cur, "select count(*) filter (where mode='ADVANCE')::text || '/' || count(*)::text from payment_allocation a join invoice i on i.id=a.invoice_id where i.doc_no='5100000020'") == "0/1")
        check("audit trail written", q1(cur, "select count(*) from audit_log where table_name='rate_master'") >= 2)
    finally:
        pg.stop()
    print("\n%d failure(s)" % len(FAILS) + (": " + ", ".join(FAILS) if FAILS else ""))
    sys.exit(1 if FAILS else 0)


if __name__ == "__main__":
    main()
