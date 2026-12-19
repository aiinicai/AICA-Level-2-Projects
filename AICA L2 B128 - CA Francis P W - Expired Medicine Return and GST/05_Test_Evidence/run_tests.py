"""Opens the real app in Chrome and tests it against figures worked out separately.
Run:  python run_tests.py [folder for downloaded files]
Needs: pip install playwright openpyxl python-docx, and Google Chrome."""
import json, pathlib, sys
from decimal import Decimal as D, ROUND_HALF_UP
from playwright.sync_api import sync_playwright
import openpyxl, docx

H = pathlib.Path(__file__).resolve().parent
P = H.parent
T = pathlib.Path(sys.argv[1]) if len(sys.argv) > 1 else H
res = []


def eq(area, name, got, want):
    res.append((area, name, str(want), str(got), got == want))


# Separate calculation of the category 4 sample, in exact decimals (does not use the app's rules)
q = lambda x: x.quantize(D("0.01"), ROUND_HALF_UP)
want = dict(CN=0, FS=0, receive=D(0), pay=D(0), reverse=D(0))
for r in list(openpyxl.load_workbook(P / "03_Sample_Data" / "Sample expiry list.xlsx").active.values)[1:]:
    qty, rate, g1, g2, bought, sup, itc = r[4], r[5], r[6], r[7], r[9], r[10], r[12]
    v = q(D(str(qty)) * D(str(rate)))
    tax = lambda g: q(v * g / 100) if sup == "Example Drug House" else 2 * q(v * g / 200)
    if bought.strftime("%Y-%m-%d") >= "2026-04-01":      # cut-off 30-11-2027: in time on 18-12-2026
        want["CN"] += 1; want["receive"] += v + tax(g1); want["reverse"] += tax(g1) if itc == "Yes" else 0
    else:                                                # cut-off already over
        want["FS"] += 1; want["receive"] += v + tax(g2); want["pay"] += tax(g2); want["reverse"] += tax(g1) if g2 == 0 else 0
want = {k: float(v) if isinstance(v, D) else v for k, v in want.items()}

with sync_playwright() as p:
    b = p.chromium.launch(channel="chrome")
    g = b.new_context(viewport={"width": 1440, "height": 900}, accept_downloads=True).new_page()
    g.set_default_timeout(8000)
    errs = []
    g.on("pageerror", lambda e: errs.append(str(e)))
    g.on("dialog", lambda d: d.accept())
    g.goto((P / "02_App" / "index.html").as_uri())
    ev = g.evaluate

    # ---- dates, time limit, GSTIN, category
    for d, w in [("31-03-2026", "2026-03-31"), ("5/5/26", "2026-05-05"), ("2026-11-30", "2026-11-30"), ("31-Mar-2026", "2026-03-31"), ("02/2028", "2028-02-29"), ("Nov-2026", "2026-11-30"), (46112, "2026-03-31"), ("31-02-2026", ""), ("13/2026", ""), ("abc", "")]:
        eq("Dates", f"Read {d}", ev("d=>Rules.parseDate(d)", d), w)
    for d, a, w in [("2025-03-31", "", "2025-11-30"), ("2025-04-01", "", "2026-11-30"), ("2025-08-10", "", "2026-11-30"), ("2026-05-05", "", "2027-11-30"), ("2025-08-10", "2026-10-15", "2026-10-15"), ("2025-08-10", "2026-12-20", "2026-11-30")]:
        eq("Time limit", f"Bought {d}, annual return {a or 'not given'}", ev("x=>Rules.cutOff(x[0],x[1])", [d, a]), w)
    for s, w in [("29AAAAA0001A1ZX", True), ("29AAAAA0001A1ZW", False), ("29AAAAA0001A1Z", False), ("99AAAAA0001A1ZX", False)]:
        eq("GSTIN", s, ev("s=>Rules.gstinOk(s)", s), w)
    for gst, doc, w in [("none", False, 1), ("none", True, 2), ("composition", False, 3), ("regular", False, 4), ("regular", True, 4)]:
        eq("Category", f"GST: {gst}; doctor: {doc}", ev("q=>Rules.category({gst:q[0],doctor:q[1]})", [gst, doc]), w)

    # ---- routes: value 1,000; GST 12% at purchase; 5% today; return on 18-12-2026
    def work(gst, inv, itc="Yes", now=5, sup="29", doctor=False, ret="2026-12-18", annual=None, route=None):
        return ev("""a=>Rules.work({qty:10,rate:100,gstPurchase:12,gstNow:a.now,invDate:a.inv,itc:a.itc,route:a.route},
          {profile:{gst:a.gst,doctor:a.doctor,state:'29'},supplier:{state:a.sup,annual:a.annual||{}},returnDate:a.ret,settings:{}})""",
                  dict(gst=gst, inv=inv, itc=itc, now=now, sup=sup, doctor=doctor, ret=ret, annual=annual, route=route))
    IN, OUT = "2026-05-05", "2025-08-10"
    row = lambda w: [w["route"], w["CN"]["receive"], w["CN"]["reverse"], w["CN"]["net"], w["FS"]["receive"], w["FS"]["pay"], w["FS"]["net"]]
    flag = lambda w, t: any(t in f for f in w["flags"])
    for n, doc in [("Category 1", False), ("Category 2", True)]:
        eq(n, "In time", row(work("none", IN, doctor=doc)), ["CN", 1120, 0, 1120, 1000, 0, 1000])
        eq(n, "Time over", row(work("none", OUT, doctor=doc)), ["CN", 1000, 0, 1000, 1000, 0, 1000])
    eq("Category 3", "In time", row(work("composition", IN)), ["CN", 1120, 0, 1120, 1000, 10, 990])
    eq("Category 3", "Time over", row(work("composition", OUT)), ["CN", 1000, 0, 1000, 1000, 10, 990])
    w = work("composition", OUT, sup="33", route="FS")
    eq("Category 3", "Supplier in another State: fresh supply blocked", [w["FS"]["allowed"], w["route"]], [False, "CN"])
    eq("Category 4", "In time, credit taken", row(work("regular", IN)), ["CN", 1120, 120, 1000, 1050, 50, 1000])
    eq("Category 4", "Time over, credit taken", row(work("regular", OUT)), ["FS", 1000, 0, 1000, 1050, 50, 1000])
    eq("Category 4", "In time, credit not taken", row(work("regular", IN, itc="No")), ["CN", 1120, 0, 1120, 1050, 50, 1000])
    w = work("regular", OUT, now=0)
    eq("Category 4", "Nil rate today, time over", row(w) + [flag(w, "Nil rate")], ["FS", 1000, 0, 1000, 1000, 0, 880, True])
    eq("Category 4", "Same State: CGST and SGST", work("regular", OUT)["FS"]["tax"], dict(igst=0, cgst=25, sgst=25, total=50))
    eq("Category 4", "Other State: IGST", work("regular", OUT, sup="33")["FS"]["tax"], dict(igst=50, cgst=0, sgst=0, total=50))
    eq("Category 4", "User changes the route", work("regular", IN, route="FS")["route"], "FS")
    eq("Category 4", "Registered doctor is flagged", flag(work("regular", IN, doctor=True), "Doctor registered"), True)
    eq("Time limit", "Return on 30-11-2026 is in time", work("regular", OUT, ret="2026-11-30")["inTime"], True)
    eq("Time limit", "Return on 01-12-2026 is late", work("regular", OUT, ret="2026-12-01")["inTime"], False)
    eq("Time limit", "Earlier annual return ends the time", work("regular", OUT, ret="2026-11-01", annual={"2025-26": "2026-10-15"})["inTime"], False)
    eq("Time limit", "45 days left is urgent", flag(work("regular", OUT, ret="2026-10-16"), "Urgent"), True)
    eq("Time limit", "46 days left is not urgent", flag(work("regular", OUT, ret="2026-10-15"), "Urgent"), False)
    eq("Words", "12,34,567.50", ev("App.words(1234567.5)"), "Rupees Twelve Lakh Thirty Four Thousand Five Hundred Sixty Seven and Fifty Paise Only")

    # ---- data checks
    ok = dict(medicine="A", batch="B", supplier="S", qty=1, rate=1, invNo="1", invDate="2026-05-05", expiry="2026-10-31", gstPurchase=5, gstNow=5, supplierGstin="")
    for k, v, kind, text in [("medicine", "", "errors", "Medicine"), ("batch", "", "errors", "Batch"), ("supplier", "", "errors", "Supplier"), ("qty", 0, "errors", "Quantity"), ("rate", "", "errors", "Rate"), ("invNo", "", "errors", "invoice number"), ("invDate", "", "errors", "invoice date"), ("invDate", "2027-01-01", "errors", "after the return"), ("expiry", "", "errors", "Expiry"), ("gstNow", 40, "errors", "GST today"), ("expiry", "2027-01-31", "warnings", "Not yet expired"), ("gstNow", 7, "warnings", "unusual"), ("supplierGstin", "29AAAAA0001A1Z0", "warnings", "GSTIN")]:
        c = ev("r=>Rules.check(r,'2026-12-18',[r])", {**ok, k: v})
        eq("Data checks", f"{k} = {v!r} gives {kind[:-1]}", any(text in x for x in c[kind]), True)
    eq("Data checks", "Good row passes", ev("r=>Rules.check(r,'2026-12-18',[r])", ok), dict(errors=[], warnings=[]))
    eq("Data checks", "Repeated row is warned", "repeat" in str(ev("r=>Rules.check(r,'2026-12-18',[r,{...r}])", ok)["warnings"]), True)

    # ---- whole app
    def click(t, exact=False):
        g.get_by_role("button", name=t, exact=exact).first.click()

    def dl(t, name):
        with g.expect_download() as d:
            click(t)
        d.value.save_as(T / name)
        return T / name

    def upload(name):
        g.evaluate("App.state.rows.length=0"); click("2. Expiry list")
        g.set_input_files("#up", str(P / "03_Sample_Data" / name)); g.wait_for_selector("h2:has-text('Check the rows')")
    eq("Login", "Nothing opens before login", [g.locator("#nav button").count(), g.get_by_role("button", name="Create login").count()], [0, 1])
    g.fill("#l_user", "Test User"); g.fill("#l_pin", "2580"); g.fill("#l_again", "2581"); click("Create login"); g.wait_for_selector("text=do not match")
    eq("Login", "Two different PINs are refused", g.locator("#nav button").count(), 0)
    g.fill("#l_again", "2580"); g.keyboard.press("Enter"); g.wait_for_selector("h2:has-text('Main Menu')")
    eq("Main Menu", "All eight screens are listed", g.locator(".tile").count(), 8)
    eq("Login", "The PIN is not stored as typed", "2580" in ev("JSON.stringify({...localStorage,...sessionStorage})").replace(ev("JSON.parse(localStorage['expiry-return-assistant-v1-login']).hash"), "").replace(ev("JSON.parse(localStorage['expiry-return-assistant-v1-login']).salt"), ""), False)
    g.locator(".tile").first.click()
    eq("Main Menu", "A menu card opens its screen", g.locator("main h2").inner_text(), "My details")
    click("Sample Category 4")
    eq("Whole app", "Category is shown", "Category 4 - Regular dealer" in g.inner_text("main"), True)
    click("2. Expiry list")
    t = openpyxl.load_workbook(dl("Download blank template", "t_template.xlsx"))
    eq("Files", "Template opens with 13 headings", len([c for c in t.active[1] if c.value]), 13)
    upload("Sample expiry list.xlsx")
    eq("Files", "Excel upload matches the sample data", ev("App.state.rows.length===10&&App.state.rows.every((r,i)=>Object.keys(SAMPLE.rows[i]).every(k=>r[k]===SAMPLE.rows[i][k]))"), True)
    g.locator("input[data-k=batch]").first.fill("PX999"); g.keyboard.press("Tab"); g.wait_for_timeout(60)
    eq("Whole app", "Cursor moves to the next box after typing", [ev("document.activeElement.dataset.k"), ev("App.state.rows[0].batch")], ["expiry", "PX999"])
    g.locator("input[data-k=batch]").first.fill("PX101"); click("4. Compare routes")
    eq("Whole app", "A click straight after typing works", "Credit note route" in g.inner_text("main"), True)
    tot = ev("""()=>{const s=App.state,o={CN:0,FS:0,receive:0,pay:0,reverse:0};s.rows.forEach(r=>{const w=Rules.work(r,{profile:s.profile,supplier:s.suppliers[r.supplier],returnDate:s.profile.returnDate,settings:s.settings});
      o[w.route]++;for(const k of ['receive','pay','reverse'])o[k]+=w.chosen[k]});for(const k in o)o[k]=Rules.r2(o[k]);return o}""")
    eq("Whole app", "Sample totals agree with a separate calculation", tot, want)
    g.screenshot(path=str(T / "t_compare.png"), full_page=True)
    for _ in range(3):
        click("5. Documents"); click("Create claim")
    eq("Whole app", "Three claims; no rows left", [ev("App.state.claims.length"), ev("App.state.rows.filter(r=>!r.claim).length")], [3, 0])
    c0 = ev("App.state.claims[0]")
    g.select_option("#pick", c0["id"]); click("Tax Invoice", True)
    x = docx.Document(dl("Download Word", "t_invoice.docx")); tx = "\n".join(i.text for i in x.paragraphs)
    eq("Files", "Word tax invoice opens", "TAX INVOICE" in tx and "Place of supply: Karnataka (29)" in tx, True)
    ws = openpyxl.load_workbook(dl("Download GST working", "t_working.xlsx")).worksheets[0]
    eq("Files", "GST working opens; total row uses a formula", str(ws.cell(ws.max_row, 10).value), f"=SUM(J5:J{ws.max_row - 1})")
    click("Delivery Challan", True); dl("Download Word", "t_challan.docx")
    click("Covering letter", True); dl("Download Word", "t_letter.docx")
    eq("Whole app", "Letter shows the claim amount", ev("x=>x.toLocaleString('en-IN',{minimumFractionDigits:2})", c0["amount"]) in g.input_value("#letter"), True)
    g.screenshot(path=str(T / "t_docs.png"), full_page=True)
    click("6. Claims"); s = g.locator("input[data-k=settled]").first; s.fill(str(c0["amount"])); s.press("Tab")
    eq("Whole app", "Full settlement changes the status", ev("App.state.claims[0].status"), "Settled")
    before = ev("JSON.stringify(App.state)"); click("Settings and backup"); bk = dl("Download backup", "t_backup.json"); g.reload()
    eq("Whole app", "Data is kept after refresh", ev("JSON.stringify(App.state)") == before, True)
    click("Settings and backup"); click("Erase everything")
    eq("Whole app", "Erase works", ev("App.state.claims.length"), 0)
    click("Settings and backup"); g.set_input_files("#restore", str(bk)); g.wait_for_function("App.state.claims.length===3")
    eq("Whole app", "Restore brings back everything", ev("JSON.stringify(App.state)") == before, True)
    click("6. Claims"); click("Delete", True)
    eq("Whole app", "Deleting a claim returns its rows", ev("App.state.rows.filter(r=>!r.claim).length"), 4)
    held = ev("JSON.stringify(App.state)"); click("Main Menu")
    eq("Main Menu", "Counts match the data", "2 open" in g.locator(".tile").nth(5).inner_text() and "4 row(s)" in g.locator(".tile").nth(1).inner_text(), True)
    click("Settings and backup"); g.fill("#key", "test-key"); g.keyboard.press("Tab"); click("Logout"); g.wait_for_selector("h2:has-text('Login')")
    eq("Login", "Logout closes every screen", [g.locator("#nav button").count(), "Demo Pharma" in g.inner_text("body")], [0, False])
    g.reload()
    eq("Login", "Refresh does not bypass the PIN", g.locator("#l_pin").count(), 1)
    g.fill("#l_pin", "1111"); click("Login", True); g.wait_for_selector("text=PIN is not correct")
    eq("Login", "A wrong PIN is refused", g.locator("#nav button").count(), 0)
    g.fill("#l_pin", "2580"); click("Login", True); g.wait_for_selector("h2:has-text('Main Menu')")
    eq("Login", "Data is the same after login", ev("JSON.stringify(App.state)") == held, True)
    click("Settings and backup")
    eq("Login", "Logout forgets the AI key", g.input_value("#key"), "")
    g.fill("#l_old", "2580"); click("Save login"); g.wait_for_function("!JSON.parse(localStorage['expiry-return-assistant-v1-login']).hash"); click("Logout"); click("Login", True); g.wait_for_selector("h2:has-text('Main Menu')")
    eq("Login", "The PIN can be removed", ev("'hash' in JSON.parse(localStorage['expiry-return-assistant-v1-login'])"), False)

    # ---- vendors: each one has separate records
    st = lambda: ev("JSON.stringify(App.state)")
    others = lambda: ev("JSON.parse(localStorage['expiry-return-assistant-v1-records']||'[]').filter(r=>r.id!==App.state.id).map(r=>r.profile.name)")
    ev("App.state.settings.nearDays=40"); held = st(); click("Main Menu"); click("New vendor")
    eq("Vendors", "New vendor starts with empty records", ev("[App.state.profile.name,App.state.rows.length,App.state.claims.length,Object.keys(App.state.suppliers).length,Object.keys(App.state.next).length]"), ["", 0, 0, 0, 0])
    eq("Vendors", "Rates and limits carry over", ev("App.state.settings.nearDays"), 40)
    eq("Vendors", "The earlier vendor is kept", others(), ["Sample Regular Medicals"])
    g.reload(); click("1. My details"); click("Sample Category 2"); click("5. Documents"); click("Create claim")
    eq("Vendors", "New vendor's claim numbers start at 1", ev("App.state.claims[0].no"), "CLM/26-27/0001")
    second = ev("App.state.profile.name"); click("Old records"); g.screenshot(path=str(T / "t_old.png"), full_page=True)
    eq("Vendors", "Old records lists both vendors", [g.locator("main tbody tr").count(), "Open now" in g.locator("main tbody tr").first.inner_text()], [2, True])
    t2 = g.locator("main tbody tr").nth(1).inner_text()
    eq("Vendors", "Old records shows each company and its claims", all(n in t2 for n in ["Demo Pharma Distributors", "Sample Medical Agencies", "Example Drug House", "row(s) not claimed"]) and t2.count("CLM/") == 2, True)
    click("View / open")
    eq("Vendors", "Old record opens with nothing lost", {**json.loads(st()), "last": ""}, {**json.loads(held), "last": ""})
    eq("Vendors", "The other vendor is kept in turn", others(), [second])
    g.reload(); eq("Vendors", "The opened record stays open after refresh", {**json.loads(st()), "last": ""}, {**json.loads(held), "last": ""})
    click("Settings and backup"); bk2 = dl("Download backup", "t_backup2.json"); click("Erase everything")
    eq("Vendors", "Erase everything removes old records", others(), [])
    click("Settings and backup"); g.set_input_files("#restore", str(bk2)); g.wait_for_function("App.state.claims.length===2")
    eq("Vendors", "Backup and restore cover every vendor", [others(), ev("App.state.profile.name")], [[second], "Sample Regular Medicals"])
    ev("App.state.claims.forEach(c=>c.status='Settled');App.state.rows=App.state.rows.filter(r=>r.claim)"); click("Old records")
    eq("Vendors", "Finished work shows as Completed", "Completed" in g.locator("main tbody tr").first.inner_text() and "In progress" in g.locator("main tbody tr").nth(1).inner_text(), True)
    click("Delete", True)
    eq("Vendors", "Delete removes only the chosen record", [others(), ev("App.state.profile.name")], [[], "Sample Regular Medicals"])
    ev("()=>{const f=Storage.prototype.setItem;window.__f=f;Storage.prototype.setItem=function(){throw new Error('full')}}"); full = st(); click("New vendor"); g.wait_for_selector("text=storage is full")
    eq("Vendors", "Full storage: nothing is lost", st() == full, True)
    ev("()=>{Storage.prototype.setItem=window.__f}")
    click("1. My details"); click("Sample Category 1"); upload("Sample expiry list with mistakes.xlsx")
    eq("Whole app", "Mistakes file: three rows with errors", g.locator("tr.err").count(), 3)
    click("1. My details"); click("Sample Category 1"); ev("App.state.rows[0].medicine='<img src=x>'"); click("3. Check"); click("4. Compare")
    eq("Safety", "Typed text is not run as page code", g.locator("main img").count(), 0)

    # ---- AI help, with a stand-in for the AI service: no real key, no charge
    reply, sent = {}, []
    cors = {"access-control-allow-origin": "*", "access-control-allow-headers": "*"}

    def fake(r):
        if r.request.method == "OPTIONS":
            return r.fulfill(status=204, headers=cors)
        sent.append(json.loads(r.request.post_data))
        r.fulfill(status=200, headers=cors, json=dict(stop_reason="end_turn", content=[dict(type="text", text=reply["t"](sent[-1]))]))
    g.route("https://api.anthropic.com/**", fake)
    body = lambda m: m["messages"][0]["content"]
    click("5. Documents"); click("Create claim"); click("Covering letter", True); letter = g.input_value("#letter"); click("Improve wording")
    eq("AI", "Without a key nothing is sent", len(sent), 0)
    click("Settings and backup"); g.fill("#key", "test-key"); click("5. Documents"); click("Covering letter", True)
    reply["t"] = lambda m: body(m).replace("Rs ", "Rs 9", 1); click("Improve wording"); g.wait_for_selector("text=was not used")
    eq("AI", "A letter with a changed figure is refused", g.input_value("#letter"), letter)
    reply["t"] = lambda m: body(m).replace("Please check", "Kindly check", 1); click("Improve wording"); g.wait_for_selector("text=Wording improved")
    eq("AI", "A letter with the same figures is used", "Kindly check" in g.input_value("#letter"), True)
    eq("AI", "Names are not sent", any(n in json.dumps(m) for m in sent for n in ["Demo Pharma", "Sample Corner"]), False)
    eq("AI", "The key is not saved", "test-key" in ev("JSON.stringify({...localStorage})"), False)
    reply["t"] = lambda m: json.dumps(dict(rows=[dict(medicine="Test Tab", batch="T1", expiry="10/2026", qty="5", rate="20", gstPurchase="5", gstNow="", invNo="", invDate="05-05-2026", supplier="New Supplier", supplierGstin="")]))
    click("2. Expiry list"); g.fill("#paste", "Test Tab T1 10/26 5 nos"); click("Read with AI"); g.wait_for_selector("text=added by AI")
    eq("AI", "A missing invoice number shows as an error", "Purchase invoice number is missing" in g.inner_text("main"), True)
    click("Settings and backup"); g.fill("#l_pin", "4321"); g.fill("#l_again", "4321"); click("Save login"); g.wait_for_function("JSON.parse(localStorage['expiry-return-assistant-v1-login']).hash"); click("Logout"); click("Erase and start again")
    eq("Login", "Forgotten PIN: erase and start again", [ev("App.state.rows.length+App.state.claims.length"), g.get_by_role("button", name="Create login").count()], [0, 1])
    eq("Whole app", "No script errors", errs, [])
    b.close()

bad = [r for r in res if not r[4]]
for r in bad:
    print("FAIL", r)
print(len(res) - len(bad), "passed,", len(bad), "failed;", tot)
(T / "results.json").write_text(json.dumps(res), encoding="utf8")
sys.exit(bool(bad))
