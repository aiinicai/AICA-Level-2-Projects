"""Fake demo dataset (no real client data): five forms at different filing stages."""
import os
from f146 import model
from f146.db import DB


def build(db_path, root):
    d = DB(db_path)
    d.add_user("Demo CA", "ca", "1234"); d.login("Demo CA", "1234")
    d.save_ca_profile({"name": "DEMO CA", "pan": "AAAPA1111A", "mrn": "123456", "firm": "Demo & Co", "frn": "123456W",
                       "address": "2 Demo Lane, Panaji, Goa 403001", "place": "Panaji", "portal_login": "ARCA123456",
                       "addr_line1": "2 Demo Lane", "addr_line2": "Demo Street", "pin": "403001", "post_office": "Panaji H.O", "post_office_cd": "21658", "locality": "Tiswadi", "locality_cd": "96584", "district": "NORTH GOA", "district_cd": "125", "state": "Goa", "state_cd": "10",
                       "download_root": root})
    cid = d.save_client({"code": "DHPL", "name": "DEMO HOTELS PRIVATE LIMITED", "pan": "AAACD1234E",
                         "address": "1 Demo Road, Panaji, Goa 403001", "status": "Company", "residential_status": "Resident",
                         "bank_ifsc": "HDFC0000001", "bank_name": "Demo Bank", "bank_branch": "Panaji",
                         "bank_bsr": "6360001", "ad_same": "Yes"})
    rems = [("Example Systems Ltd", "United Kingdom", "GBP", 1200), ("Sample Cloud Inc", "United States Of America", "USD", 5400),
            ("Specimen GmbH", "Germany", "EUR", 980), ("Mock Analytics Pte Ltd", "Singapore", "SGD", 2500),
            ("Placeholder BV", "Netherlands", "EUR", 3150)]
    ids = []
    for name, ctry, ccy, amt in rems:
        rid = d.save_remittee(cid, {"name": name, "country": ctry, "address": "1, Sample Street, Sample Area, Sample PO, Sample District, Foreign, " + ctry + " - 10001", "tin": "T1"})
        data = model.defaults_for(d.client(cid), d.remittee(rid))
        data["remittance"].update(currency=ccy, amount_foreign=str(amt), amount_inr=str(amt * 95), proposed_date="2026-12-30")
        ids.append(d.save_form(cid, rid, data))
    # stages: 0 Draft, 1 Approved, 2 Uploaded, 3 146 downloaded + 145 filed, 4 complete
    for i, fid in enumerate(ids[1:], 1):
        d.set_status(fid, "Approved")
    for i, fid in enumerate(ids[2:], 2):
        d.set_status(fid, "Uploaded", "demo")
        f = d.form(fid)
        rec = model.assemble(d.client(f["client_id"]), d.remittee(f["remittee_id"]), f["data"], d.ca_profile())
        folder = model.folder_name(rec)
        d.record_filing(fid, ack_no=f"51600000002122{i}", filed_on="2026-12-14", folder=folder)
        os.makedirs(os.path.join(root, folder), exist_ok=True)
        if i >= 3:
            for n in ("Form 146 - x.pdf", "Form 146 ARN - x.pdf"):
                open(os.path.join(root, folder, n), "wb").close()
            d.record_filing(fid, form145_ack=f"51700000002122{i}")
        if i >= 4:
            for n in ("Form 145 - x.pdf", "Form 145 ARN - x.pdf", "UDIN - x.pdf"):
                open(os.path.join(root, folder, n), "wb").close()
    return d, ids


DUMMY_UDIN = "26123456DEMOAB1234"


def mk_pdf(path, lines):
    from reportlab.pdfgen import canvas
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    c = canvas.Canvas(path)
    y = 800
    for line in lines:
        c.drawString(50, y, line)
        y -= 18
    c.save()
    return path


def udin_page_lines(udin=DUMMY_UDIN, pan="AAACD1234E", tds="11400", net="501600", signed="19-12-2026"):
    return ["Unique Document Identification Number (UDIN) - DUMMY", f"UDIN : {udin}", "MRN/Name : 123456/DEMO CA",
            "Firm Registration No. : 123456W - Demo & Co", f"PAN of the Assessee/Auditee : {pan}",
            "Document Type : Certificate", "Type of certificate : Form 146", f"Date of Signing of Document : {signed}",
            "Tax Year : 2026-27", "Document Description : Inv. no. DEMO-1 dummy",
            f"1. Tax deducted at source (INR) {tds}", f"2. Amount remitted after TDS (INR) {net}"]   # v5: INR only


def add_v2(d, ids, root, samples):
    """v2 demo: TRC dates (one expired), TDS on the Approved form, a batch, and dummy sample files to drop."""
    rems = d.remittees(1)
    d.save_remittee(1, {"trc_no": "TRC-DEMO-1", "trc_date": "2025-04-01", "trc_to": "2026-03-31",
                        "form41_no": "F41-DEMO-1", "form41_date": "2025-04-05", "dtaa": "India - United Kingdom"},
                    next(r["id"] for r in rems if r["name"] == "Example Systems Ltd"))
    d.save_remittee(1, {"trc_no": "TRC-DEMO-2", "trc_date": "2026-04-01", "trc_to": "2027-03-31"},
                    next(r["id"] for r in rems if r["name"] == "Sample Cloud Inc"))
    f = d.form(ids[1])            # Sample Cloud Inc, Approved: TDS filled so the UDIN page can be checked
    f["data"]["tds"].update(amount="11400", deducted_per_act="Yes", rate="2.2", net_foreign="5280",
                            net_inr="501600", date="2026-12-30")
    f["data"]["invoice"] = {"number": "DEMO-1", "date": "2026-12-01"}
    from f146 import rbi
    f["data"]["remittance"].update(nature="FTS", purpose_code="Other Business Services",
                                   sub_code=rbi.subcodes("Other Business Services")[0], grossed_up="No")
    sr = sample_record()       # dummy CA entries (the app never fills these itself)
    f["data"]["taxability_act"] = dict(sr["taxability_act"], taxable_income="513000", tax_liability="102600")
    f["data"]["dtaa_relief"] = dict(sr["dtaa_relief"], dtaa="India - USA", taxable_income="513000", tax_liability="51300")
    f["data"]["dtaa"]["A"] = dict(sr["dtaa"]["A"], amount="513000")
    d.save_form(f["client_id"], f["remittee_id"], f["data"], ids[1], status="Approved")
    bid = d.create_batch(ids[2:], "batch of 3 (demo)")
    d.record_filing(ids[4], udin="26123456DEMOCD5678", udin_checked="2026-12-10 10:00:00")   # the complete one
    os.makedirs(samples, exist_ok=True)
    mk_pdf(os.path.join(samples, "Dummy UDIN page for form 2.pdf"), udin_page_lines(net="501600"))
    mk_pdf(os.path.join(samples, "Dummy UDIN page - wrong amount.pdf"), udin_page_lines(net="9999"))
    mk_pdf(os.path.join(samples, "Dummy Form 146 ARN (drop in Import to see it refused).pdf"),
           ["Acknowledgement Receipt of Income Tax Forms", "Form No. : Form 146", "Acknowledgement Number 516000000021222"])
    mk_pdf(os.path.join(samples, "Dummy Form 145 for form 3 (Filing tab, box 3).pdf"),
           ["FORM NO. 145 PART C", "Form 146 Acknowledgement Receipt Number 516000000021222",
            "Acknowledgement Number 517000000021222"])
    import json
    from f146 import jsongen
    rec = sample_record()
    rec["remitter"].update(name="DEMO TRAVELS LLP", pan="AAAFD5678K")
    rec["remittee"]["name"] = "Example Booking Ltd"
    rec["accountant"]["portal_login"] = "ARCA123456"
    data, _ = jsongen.to_portal(rec)
    with open(os.path.join(samples, "Dummy Form 146 JSON (drop in Import).json"), "w", encoding="utf-8") as fh:
        json.dump(data, fh)
    return bid


def sample_record():
    """One complete dummy Form 146 record in the internal shape (no real client data), for test_jsongen."""
    return {
        "label": "demo",
        "remitter": {"name": "DEMO HOTELS PRIVATE LIMITED", "address": "1 Demo Road, Panaji, Goa 403001",
                     "pan": "AAACD1234E", "status": "Company", "residential_status": "Resident",
                     "tan": "PNED12345E", "email": "accounts@demohotels.example", "phone": "9800000000"},
        "remittee": {"name": "Example Systems Ltd", "pan": "", "tin": "GB000000000", "country": "United Kingdom",
                     "address": "1, Sample Street, Westminster, London, Greater London, Foreign, United Kingdom - SW1A1AA", "principal_place_of_business": "London",
                     "email": "billing@example.invalid", "phone": ""},
        "remittance": {"country": "United Kingdom", "currency": "GBP", "amount_foreign": "15000",
                       "amount_inr": "1425000",
                       "bank": {"ifsc": "HDFC0000001", "name": "Demo Bank", "branch": "Panaji", "bsr": "6360001"},
                       "authorised_dealer": {"same_as_bank": "Yes", "name": "Demo Bank", "itdrein": ""},
                       "proposed_date": "2026-11-20", "nature": "FTS", "purpose_code": "Other Business Services",
                       "sub_code": "", "grossed_up": "No"},
        "taxability_act": {"chargeable": "Yes", "reasons": "Dummy reasons entered by the CA", "section": "Dummy section",
                           "taxable_income": "1425000", "tax_liability": "285000", "basis": "Dummy basis",
                           "rate": "20"},
        "dtaa_relief": {"claimed": "Yes", "trc_obtained": "Yes", "trc_number": "TRC-DUMMY-1",
                        "dtaa": "India - United Kingdom", "article": "13", "nature": "Dummy nature",
                        "taxable_income": "1425000", "tax_liability": "142500"},
        "dtaa": {"A": {"taxable": "Yes", "article": "13", "amount": "1425000", "rate": "10", "reasons": "Dummy"},
                 "B": {"taxable": "", "article": "", "amount": "", "rate": "", "reasons": ""},
                 "C": {"taxable": "", "article": "", "ltcg": "", "stcg": "", "rate": "", "reasons": "",
                       "cg_details": {"date_of_sale": "", "total_consideration": "", "full_value_consideration": "",
                                      "date_of_acquisition": ""}},
                 "D": {"nature": "", "taxable": "", "article": "", "amount": "", "rate": "", "reasons": ""}},
        "tds": {"amount": "13500", "deducted_per_act": "Yes", "rate": "10", "net_foreign": "1500",
                "net_inr": "142500", "date": "2026-11-20"},
        "accountant": {"name": "DEMO CA", "pan": "AAAPA1111A", "mrn": "123456", "firm": "Demo & Co",
                       "frn": "123456W", "address": "2 Demo Lane, Panaji, Goa 403001", "place": "Panaji", "udin": "",
                       "addr_line1": "2 Demo Lane", "addr_line2": "Demo Street", "pin": "403001", "post_office": "Panaji H.O", "post_office_cd": "21658", "locality": "Tiswadi", "locality_cd": "96584", "district": "NORTH GOA", "district_cd": "125", "state": "Goa", "state_cd": "10",
                       "date": "2026-11-19"},
    }
