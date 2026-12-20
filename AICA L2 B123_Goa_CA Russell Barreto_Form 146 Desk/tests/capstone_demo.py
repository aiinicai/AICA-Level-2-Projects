"""Capstone demo set (dummy data only, no real client, PAN, ack, ITF or UDIN numbers).

Three Goa clients, nine forms at every stage, and sample files to drop on camera.
Usage: python tests/capstone_demo.py <ready folder>
Builds <ready>/Demo data/form146-demo.db, Filing folders and Sample files to drop (all replaced).
"""
import json
import os
import shutil
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from f146 import jsongen, model, pinmaster, rbi  # noqa: E402
from f146.db import DB  # noqa: E402
from demo_data import sample_record  # noqa: E402
import portal_pdfs as P  # noqa: E402

SPEC = "SPECIMEN - DUMMY DATA FOR DEMONSTRATION ONLY"
CA_PAN, MRN, FRN, LOGIN = "AAAPA1111A", "123456", "123456W", "ARCA123456"
SIGNATORY, SIG_PAN = "DEMO DIRECTOR", "AAAPD2222D"      # dummy person who files the client's 145
DESC = {"146": "Certificate of an accountant for payments to a non-resident, not being a company or to a foreign "
               "company. This form is in compliance with rule 220",
        "145": "Information to be furnished for payments to a non-resident not being a company, or to a foreign "
               "company. This form is in compliance with rule 220"}


def arn_146(path, rec, a, on="2026-12-19"):
    R, A = rec["remitter"], rec["accountant"]
    return P.arn(path, "Form 146", DESC["146"], a, on, R["name"].title(), R["pan"], R["address"],
                 "Chartered Accountant", A["name"], A["mrn"], A.get("udin") or "")


def arn_145(path, rec, a, on="2026-12-19"):
    R = rec["remitter"]
    return P.arn(path, "Form 145 [Part C]", DESC["145"], a, on, R["name"].title(), R["pan"], R["address"],
                 R["status"] or "Company", SIGNATORY, SIG_PAN)


def udin_pdf(path, udin, pan, tds, net, inv):
    return P.udin_page(path, udin, MRN, "DEMO CA", FRN, "DEMO & CO", pan, "19-12-2026", tds, net,
                       f"Form 146, Inv. no. {inv} (dummy)")

CLIENTS = [
    {"code": "DHPL", "name": "DEMO HOTELS PRIVATE LIMITED", "pan": "AAACD1234E", "tan": "PNED12345E",
     "address": "1, Demo Road, Calangute, Calangute S.O, NORTH GOA, Goa, INDIA- 403516",
     "email": "accounts@demohotels.example", "phone": "9800000001", "bank_bsr": "6360001"},
    {"code": "SSSL", "name": "SAMPLE SOFTWARE SERVICES LLP", "pan": "AAAFS2345K", "tan": "PNES23456F",
     "address": "2, Sample Towers, Patto, Panaji H.O, NORTH GOA, Goa, INDIA- 403001",
     "email": "finance@samplesoftware.example", "phone": "9800000002", "bank_bsr": "6360002"},
    {"code": "ERPL", "name": "EXAMPLE RESORTS PRIVATE LIMITED", "pan": "AAACE3456M", "tan": "PNEE34567G",
     "address": "3, Example Beach Road, Colva, Margao H.O, SOUTH GOA, Goa, INDIA- 403601",
     "email": "payables@exampleresorts.example", "phone": "9800000003", "bank_bsr": "6360003"},
]
# (client index, name, country, ISO-ish city/zip, currency, TRC expired?)
REMITTEES = [
    (0, "Example Systems Ltd", "United Kingdom", ("Westminster", "London", "Greater London", "SW1A1AA"), "GBP", True),
    (0, "Sample Cloud Inc", "United States Of America", ("Wilmington", "Wilmington", "DE", "19801"), "USD", False),
    (1, "Specimen GmbH", "Germany", ("Mitte", "Berlin", "Berlin", "10115"), "EUR", False),
    (1, "Mock Analytics Pte Ltd", "Singapore", ("Downtown", "Singapore", "Singapore", "018989"), "SGD", False),
    (2, "Placeholder BV", "Netherlands", ("Centrum", "Amsterdam", "North Holland", "1012AB"), "EUR", False),
    (2, "Demo Booking Ltd", "United Kingdom", ("Holborn", "London", "Greater London", "WC1A1AA"), "GBP", False),
]
DTAA = {"United Kingdom": "India - United Kingdom", "United States Of America": "India - USA",
        "Germany": "India - Germany", "Singapore": "India - Singapore", "Netherlands": "India - Netherlands"}


# v5.1: the sample files are numbered in the order they are dropped in the demo
SAMPLE = {
    "arn_refused": "01 Dummy Form 146 ARN (drop in Import to see it refused).pdf",
    "new1": "02 New client DEMO TRAVELS - filed 146 no. 1 - Northwind Holidays Ltd (drop in Import).json",
    "new2": "03 New client DEMO TRAVELS - filed 146 no. 2 - Bluesky Airways Ltd (drop in Import).pdf",
    "new3": "04 New client DEMO TRAVELS - filed 146 no. 3 - Alpine Coach Tours GmbH (drop in Import).pdf",
    "udin_wrong": "05 Dummy UDIN page - wrong amount.pdf",
    "udin9": "06 Dummy UDIN page for form 9.pdf",
    "f146_6": "07 Dummy Form 146 for form 6 (Filing tab, box 2).pdf",
    "a146_6": "08 Dummy Form 146 ARN for form 6 (Filing tab, box 2).pdf",
    "f145_6": "09 Dummy Form 145 for form 6 (Filing tab, box 3).pdf",
    "a145_6": "10 Dummy Form 145 ARN for form 6 (Filing tab, box 3).pdf",
}
# v5.1: item 28e is free text on the portal; the demo uses realistic natures (dummy forms, typical wording)
NATURES = ["Fees for technical services", "Royalty", "Business profits – no PE in India"]


def ack(n, kind=146):
    """15-digit dummy acknowledgement numbers that start with 9 (not a real series)."""
    return f"9{kind}00000000{n:03d}"


def full_data(d, cid, rid, fx, rate_fx, tds_rate, date, inv):
    """A complete form: every entry a CA would make, filled with dummy values. Amounts tie up."""
    c, r = d.client(cid), d.remittee(rid)
    data = model.defaults_for(c, r)
    sr = sample_record()
    inr = round(fx * rate_fx)
    tax = round(inr * tds_rate / 100)
    net_inr = inr - tax
    data["remittance"].update(country=r["country"], currency=REMITTEES[[x[1] for x in REMITTEES].index(r["name"])][4],
                              amount_foreign=str(fx), amount_inr=str(inr), proposed_date=date, nature="FTS",
                              purpose_code="Other Business Services",
                              sub_code=rbi.subcodes("Other Business Services")[0], grossed_up="No")
    data["taxability_act"] = dict(sr["taxability_act"], reasons="Dummy reasons entered by the CA",
                                  section="Dummy section (CA's entry)", taxable_income=str(inr),
                                  tax_liability=str(round(inr * 0.20)), rate="20")
    data["dtaa_relief"] = dict(sr["dtaa_relief"], dtaa=DTAA[r["country"]], trc_number=r.get("trc_no") or "TRC-DEMO",
                               taxable_income=str(inr), tax_liability=str(tax))
    data["dtaa"]["A"] = dict(sr["dtaa"]["A"], amount=str(inr), rate=str(tds_rate))
    data["tds"].update(amount=str(tax), deducted_per_act="No", rate=str(tds_rate),
                       net_foreign=str(round(fx - fx * tds_rate / 100, 2)).rstrip("0").rstrip("."),
                       net_inr=str(net_inr), date=date)
    data["invoice"] = {"number": inv, "date": "2026-12-01"}
    # v5: "Remittance against" (for the UDIN description and billing). Form 9 is against two invoices.
    invs = [{"number": inv, "date": "2026-12-01"}] + ([{"number": inv + "A", "date": "2026-12-09"}]
                                                       if inv.endswith("09") else [])
    data["against"] = {"kind": "Invoices", "invoices": invs, "other": ""}
    data["cert_date"] = "2026-12-19"
    return data


def issues(d, fid):
    f = d.form(fid)
    rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())
    return [i for i in model.all_issues(rec)]


def mk_pdf(path, lines):
    from reportlab.pdfgen import canvas
    from reportlab.lib.colors import Color
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = canvas.Canvas(path)
    c.saveState()
    c.setFillColor(Color(0.85, 0.1, 0.1, alpha=0.18))
    c.setFont("Helvetica-Bold", 64)
    c.translate(300, 420)
    c.rotate(35)
    c.drawCentredString(0, 0, "SPECIMEN")
    c.restoreState()
    y = 800
    c.setFont("Helvetica-Bold", 10)
    c.drawString(50, y, SPEC)
    y -= 24
    c.setFont("Helvetica", 11)
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()
    return path


def udin_lines(udin, pan, tds, net, signed="19-12-2026", inv="DEMO-INV-09"):
    return ["Unique Document Identification Number (UDIN) - DUMMY", f"UDIN : {udin}", f"MRN/Name : {MRN}/DEMO CA",
            f"Firm Registration No. : {FRN} - Demo & Co", f"PAN of the Assessee/Auditee : {pan}",
            "Document Type : Certificate", "Type of certificate : Form 146", f"Date of Signing of Document : {signed}",
            "Tax Year : 2026-27", f"Document Description : Inv. no. {inv} dummy",
            f"1. Tax deducted at source (INR) {tds}", f"2. Amount remitted after TDS (INR) {net}"]


def touch_files(folder, names, lines):
    os.makedirs(folder, exist_ok=True)
    for n in names:
        mk_pdf(os.path.join(folder, n), lines)


def build(ready):
    base = os.path.join(ready, "Demo data")
    root, samples = os.path.join(base, "Filing folders"), os.path.join(base, "Sample files to drop")
    for p in (root, samples):
        if os.path.isdir(p):
            shutil.rmtree(p)
    os.makedirs(root)
    os.makedirs(samples)
    db_path = os.path.join(base, "form146-demo.db")
    if os.path.exists(db_path):
        os.remove(db_path)
    d = DB(db_path)
    d.add_user("Demo CA", "ca", "1234")
    d.login("Demo CA", "1234")
    d.add_user("Demo Staff", "staff", "5678")
    ca = {"name": "DEMO CA", "pan": CA_PAN, "mrn": MRN, "firm": "Demo & Co", "frn": FRN,
          "address": "2 Demo Lane, Demo Street, Panaji, Goa 403001", "place": "Panaji", "portal_login": LOGIN,
          "download_root": root, "addr_line1": "2 Demo Lane", "addr_line2": "Demo Street", "pin": "403001"}
    pm = pinmaster.find([ready])
    ca.update(pinmaster.lookup("403001", pm)[0] if pm else
              {"post_office": "Panaji H.O", "post_office_cd": "21658", "locality": "Tiswadi", "locality_cd": "96584",
               "district": "NORTH GOA", "district_cd": "125", "state": "Goa", "state_cd": "10"})
    d.save_ca_profile(ca)

    cids = []
    for c in CLIENTS:
        cids.append(d.save_client(dict(c, status="Company" if "LIMITED" in c["name"] else "Firm",
                                       residential_status="Resident", bank_ifsc="HDFC0000001", bank_name="Demo Bank",
                                       bank_branch="Panaji", ad_same="Yes")))
    rids = {}
    for ci, name, ctry, (loc, po, dist, zipc), ccy, expired in REMITTEES:
        rec = {"name": name, "country": ctry, "tin": f"TIN-DEMO-{len(rids) + 1}",
               "address": f"{len(rids) + 10}, Specimen Street, {loc}, {po}, {dist}, Foreign, {ctry} - {zipc}",
               "principal_place_of_business": po, "email": f"billing{len(rids) + 1}@example.invalid",
               "trc_no": f"TRC-DEMO-{len(rids) + 1}", "form41_no": f"F41-DEMO-{len(rids) + 1}",
               "form41_date": "2026-04-05", "dtaa": DTAA[ctry]}
        rec.update({"trc_date": "2025-04-01", "trc_to": "2026-03-31"} if expired else
                   {"trc_date": "2026-04-01", "trc_to": "2027-03-31"})
        rids[name] = d.save_remittee(cids[ci], rec)

    DH, SS, ER = cids
    plan = [  # (client, remittee, fx, rate, tds %, date, invoice)
        (DH, "Example Systems Ltd", 1200, 112, 10, "2026-12-30", "DEMO-INV-01"),
        (ER, "Placeholder BV", 3150, 96, 10, "2026-12-30", "DEMO-INV-02"),
        (SS, "Specimen GmbH", 980, 96, 10, "2026-12-29", "DEMO-INV-03"),
        (DH, "Sample Cloud Inc", 5400, 85, 15, "2026-12-28", "DEMO-INV-04"),
        (SS, "Mock Analytics Pte Ltd", 2500, 64, 10, "2026-12-28", "DEMO-INV-05"),
        (ER, "Demo Booking Ltd", 1800, 112, 10, "2026-12-24", "DEMO-INV-06"),
        (DH, "Sample Cloud Inc", 2200, 85, 15, "2026-12-23", "DEMO-INV-07"),
        (SS, "Specimen GmbH", 1500, 96, 10, "2026-12-22", "DEMO-INV-08"),
        (ER, "Placeholder BV", 6000, 96, 10, "2026-12-30", "DEMO-INV-09"),
    ]
    ids = []
    for n, (cid, rname, fx, rt, tr, date, inv) in enumerate(plan, 1):
        data = full_data(d, cid, rids[rname], fx, rt, tr, date, inv)
        data["dtaa_relief"]["nature"] = NATURES[(n - 1) % len(NATURES)]
        if n == 3:                                     # entered by staff
            d.login("Demo Staff", "5678")
        fid = d.save_form(cid, rids[rname], data)
        if n == 3:
            d.set_status(fid, "Ready for review")
            d.login("Demo CA", "1234")
        ids.append(fid)

    # #1: the two things to fix on camera
    f = d.form(ids[0])
    f["data"]["remittance"]["sub_code"] = ""
    f["data"]["taxability_act"]["tax_liability"] = "15000"     # not income x rate
    d.save_form(f["client_id"], f["remittee_id"], f["data"], ids[0])

    def rec_of(fid):
        f = d.form(fid)
        return model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())

    for i in (4, 5, 6, 7, 8, 9):
        d.set_status(ids[i - 1], "Approved")
    def set_udin(fid, u, when):
        f = d.form(fid)
        f["data"]["udin"] = u
        d.save_form(f["client_id"], f["remittee_id"], f["data"], fid, status=f["status"])
        d.record_filing(fid, udin=u, udin_checked=when)

    for i in (4, 5):
        set_udin(ids[i - 1], f"26123456DEMOAA000{i}", "2026-12-19 10:00:00")
    # #4 and #5 become a batch of two on camera, when both are ticked in Filing, box 1
    # #6 uploaded, waiting for the 146 download
    for i, stage in ((6, "uploaded"), (7, "145"), (8, "done")):
        fid = ids[i - 1]
        rec = rec_of(fid)
        folder = model.folder_name(rec)
        set_udin(fid, f"26123456DEMOAA000{i}", "2026-12-19 10:00:00")
        d.create_batch([fid], "single upload (demo)")
        d.set_status(fid, "Uploaded", "demo")
        d.record_filing(fid, ack_no=ack(i), filed_on="2026-12-19", folder=folder)
        fp = os.path.join(root, folder)
        os.makedirs(fp, exist_ok=True)
        path, _ = jsongen.write(rec, os.path.join(fp, jsongen.file_name(LOGIN)))
        rec = rec_of(fid)                               # now with its UDIN
        if stage in ("145", "done"):
            P.filed_146(os.path.join(fp, f"Form 146 - {ack(i)}.pdf"), rec, ack(i), "2026-12-19")
            arn_146(os.path.join(fp, f"Form 146 ARN - {ack(i)}.pdf"), rec, ack(i))
            d.record_filing(fid, form145_ack=ack(i, 145))
        u = f"26123456DEMOAA000{i}"                     # v5.1: the UDIN page was checked before the upload
        udin_pdf(os.path.join(fp, f"UDIN - {u}.pdf"), u, rec["remitter"]["pan"], rec["tds"]["amount"],
                 model.udin_amounts(rec)[1], d.form(fid)["data"]["invoice"]["number"])
        if stage == "done":
            P.filed_145(os.path.join(fp, f"Form 145 - {ack(i, 145)}.pdf"), rec, ack(i, 145), ack(i), "2026-12-19",
                        SIGNATORY, SIG_PAN)
            arn_145(os.path.join(fp, f"Form 145 ARN - {ack(i, 145)}.pdf"), rec, ack(i, 145))
            d.set_status(fid, "Filed", "demo")
            d.record_filing(fid, done_at="2026-12-19 11:00:00")

    # sample files to drop
    r9 = rec_of(ids[8])
    # v5 demo: form 9 was approved two days ago and still has no UDIN, so "Copy for UDIN portal" first shows the
    # proposed date of remittance (item 22) check.
    d.con.execute("UPDATE forms SET approved_at = ? WHERE id = ?", ("2026-12-17 10:30:00", ids[8]))
    d.con.commit()
    t9, pan9 = r9["tds"]["amount"], r9["remitter"]["pan"]
    n9 = model.udin_amounts(r9)[1]
    udin_pdf(os.path.join(samples, SAMPLE["udin9"]), "26123456DEMOAA0009", pan9, t9, n9, "DEMO-INV-09")
    udin_pdf(os.path.join(samples, SAMPLE["udin_wrong"]), "26123456DEMOAA0099", pan9, t9, "9999",
             "DEMO-INV-09")
    a6, r6 = ack(6), rec_of(ids[5])
    P.filed_146(os.path.join(samples, SAMPLE["f146_6"]), r6, a6, "2026-12-19")
    arn_146(os.path.join(samples, SAMPLE["a146_6"]), r6, a6)
    P.filed_145(os.path.join(samples, SAMPLE["f145_6"]), r6, ack(6, 145), a6, "2026-12-19", SIGNATORY, SIG_PAN)
    arn_145(os.path.join(samples, SAMPLE["a145_6"]), r6, ack(6, 145))
    other = dict(r6, remitter=dict(r6["remitter"], name="DEMO TRAVELS LLP", pan="AAAFD5678K",
                                   address="4, Demo Plaza, Mapusa, Mapusa S.O, NORTH GOA, Goa, INDIA- 403507"))
    arn_146(os.path.join(samples, SAMPLE["arn_refused"]), other, ack(99))
    # A NEW client (not in the demo database) with three earlier filings for three different remittees:
    # the JSON below creates the client and its first remittee, these two PDFs add remittees 2 and 3 to it.
    travels = dict(other["remitter"], status="Firm", residential_status="Resident", tan="PNED45678H",
                   email="accounts@demotravels.example", phone="9800000004")
    for n, (rname, ctry, city, zipc, ccy, fx, rate) in enumerate(
            (("Bluesky Airways Ltd", "United Kingdom", "London", "EC1A1BB", "GBP", 2400, 112),
             ("Alpine Coach Tours GmbH", "Germany", "Munich", "80331", "EUR", 3600, 96)), 2):
        inr_ = fx * rate
        tax = round(inr_ * 0.10)
        rr = dict(r6, remitter=travels,
                  remittee=dict(r6["remittee"], name=rname, country=ctry, tin=f"TIN-DEMO-T{n}",
                                address=f"{n}0, Specimen Avenue, Central, {city}, {city}, Foreign, {ctry} - {zipc}",
                                principal_place_of_business=city, email=f"billing.t{n}@example.invalid"),
                  remittance=dict(r6["remittance"], country=ctry, currency=ccy, amount_foreign=str(fx),
                                  amount_inr=str(inr_), proposed_date=f"2026-11-{10 + n}"),
                  taxability_act=dict(r6["taxability_act"], taxable_income=str(inr_), tax_liability=str(round(inr_ * .2))),
                  dtaa_relief=dict(r6["dtaa_relief"], dtaa=DTAA[ctry], trc_number=f"TRC-DEMO-T{n}",
                                   taxable_income=str(inr_), tax_liability=str(tax)),
                  dtaa=dict(r6["dtaa"], A=dict(r6["dtaa"]["A"], amount=str(inr_))),
                  tds=dict(r6["tds"], amount=str(tax), net_foreign=str(round(fx * .9)), net_inr=str(inr_ - tax),
                           date=f"2026-11-{10 + n}"),
                  accountant=dict(r6["accountant"], udin=f"26123456DEMOTR000{n}", date=f"2026-11-0{n}"))
        P.filed_146(os.path.join(samples, SAMPLE[f"new{n}"]),
                    rr, ack(100 + n), f"2026-11-0{n}")
    sr = sample_record()
    sr["remitter"].update(name="DEMO TRAVELS LLP", pan="AAAFD5678K", address="4, Demo Plaza, Mapusa, Mapusa S.O, "
                          "NORTH GOA, Goa, INDIA- 403507")
    sr["remittee"]["name"] = "Northwind Holidays Ltd"
    sr["remittance"]["sub_code"] = rbi.subcodes("Other Business Services")[0]
    sr["accountant"].update(portal_login=LOGIN, pan=CA_PAN)
    sr["tds"].update(amount="142500", rate="10", net_foreign="13500", net_inr="1282500")   # ties up
    data, _ = jsongen.to_portal(sr)
    with open(os.path.join(samples, SAMPLE["new1"]), "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return d, ids


if __name__ == "__main__":
    ready = os.path.abspath(sys.argv[1])
    d, ids = build(ready)
    from f146 import pipeline, udin
    root = d.ca_profile()["download_root"]
    for n, fid in enumerate(ids, 1):
        f = next(x for x in d.forms() if x['id'] == fid)
        iss = issues(d, fid)
        errs = [i for i in iss if i.get("level") == "error"]
        warns = [i for i in iss if i.get("level") != "error"]
        st, _, _ = pipeline.stage(root, f)
        print(f"#{n} id={fid} {f['client_name'][:22]:22} {f['remittee_name'][:22]:22} status={f['status']:16} "
              f"stage={st:20} errors={len(errs)} warns={len(warns)} done={pipeline.is_done(root, f)}")
        for i in errs + warns:
            print("     ", i.get("level"), i.get("field"), i.get("msg"))
    samples = os.path.join(ready, "Demo data", "Sample files to drop")
    f9 = d.form(ids[8])
    r9 = model.assemble(d.client(f9["client_id"]), d.remittee(f9["remittee_id"]), f9["data"], d.ca_profile())
    for n in (SAMPLE["udin9"], SAMPLE["udin_wrong"]):
        print(n, "->", udin.check(udin.read_page(os.path.join(samples, n)), r9, f9["data"]))
