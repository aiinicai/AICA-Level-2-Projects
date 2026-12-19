"""Reproducible SYNTHETIC training corpus for the baseline local classifier.

Every sample is fictional, generated from templates with a fixed random seed. The corpus is
labelled 'synthetic' in the training sample register. Accuracy measured on synthetic data
overstates real-world performance and must not be presented as field accuracy.
"""
from __future__ import annotations

import random

from .categories import CATEGORIES

NAMES = ["Aditi Joshi", "Rohan Mehta", "Kavya Nair", "Imran Shaikh", "Priya Deshpande", "Vikram Rao",
         "Sneha Patil", "Arjun Iyer", "Neha Gupta", "Farhan Ali", "Ananya Bose", "Karan Malhotra"]
FIRMS = ["Orion Polymers Pvt Ltd", "Lotus Hardware Traders", "Bluewave Logistics LLP", "Sunrise Foods Pvt Ltd",
         "Crescent Pharma Distributors", "Evergreen Agro Industries", "Pinnacle Infotech Pvt Ltd",
         "Riverstone Builders", "Zenith Auto Components", "Maple Textiles LLP"]
BANKS = ["Example Co-operative Bank", "Sample National Bank", "Demo Urban Bank", "Fictional Bank of India"]
CITIES = ["Pune", "Mumbai", "Nashik", "Nagpur", "Kolhapur", "Ahmedabad", "Bengaluru", "Indore"]
MONTHS = ["April", "May", "June", "July", "August", "September", "October", "November", "December",
          "January", "February", "March"]
NOISE = ["This document is generated for record purposes.", "Please retain this for your records.",
         "Page 1 of 2", "Computer generated document.", "Contact the office for any clarification.",
         "All amounts are in Indian Rupees.", "E. & O.E.", "Kindly ignore if already complied."]

TEMPLATES: dict[str, list[str]] = {
    "Income Tax Return": [
        "Computation of Total Income for Assessment Year {ay}. Name {name} PAN {pan}. Income from salary {amt}. "
        "Income from other sources {amt2}. Gross total income {amt3}. Deductions under Chapter VI-A {amt4}. Total income {amt}.",
        "Return of income filed in Form ITR-{itr} for AY {ay}. Status individual resident. Tax payable {amt2}. "
        "Advance tax and self assessment tax paid {amt3}. Refund due {amt4}.",
        "Statement of income {name} previous year {fy}. Profits and gains of business or profession {amt}. "
        "Capital gains {amt2}. Tax on total income {amt3}. Interest under section 234B {amt4}.",
    ],
    "ITR acknowledgement": [
        "INDIAN INCOME TAX RETURN ACKNOWLEDGEMENT ITR-V Assessment Year {ay}. Acknowledgement Number {ack}. "
        "Name {name} PAN {pan}. Form number ITR-{itr} filed electronically on {date}. Total income {amt}.",
        "Acknowledgement of e-filed return of income. ITR-V for AY {ay}. Verification completed through Aadhaar OTP "
        "on {date}. Acknowledgement No {ack}. Taxes paid {amt2}.",
        "This is to acknowledge receipt of income tax return for assessment year {ay} filed by {name}. "
        "Acknowledgement number {ack}. e-Verification status verified.",
    ],
    "Income Tax notice": [
        "Intimation u/s 143(1) of the Income-tax Act, 1961 for AY {ay}. Name {name} PAN {pan}. DIN {ack}. "
        "Demand determined {amt2}. Adjustments made under section 143(1)(a).",
        "Notice under section 148A(b) of the Income Tax Act. Office of the Assessing Officer, Ward {ward}, {city}. "
        "Information suggests income has escaped assessment for AY {ay}. Reply by {date}.",
        "Notice u/s 142(1) requiring production of accounts and documents. Income Tax Department. "
        "Assessment year {ay}. You are requested to furnish details by {date}.",
        "Show cause notice under section 274 read with section 270A for penalty proceedings for AY {ay}. "
        "Document Identification Number {ack}.",
    ],
    "GST return": [
        "Form GSTR-3B. GSTIN {gstin}. Legal name {firm}. Return period {month} {year}. Outward taxable supplies {amt}. "
        "Eligible input tax credit {amt2}. Tax payable IGST CGST SGST {amt3}.",
        "GSTR-1 details of outward supplies of goods or services. Tax period {month} {year}. B2B invoices {n}. "
        "Total taxable value {amt}. ARN {ack} filed on {date}.",
        "Annual return GSTR-9 for financial year {fy}. GSTIN {gstin}. Details of outward and inward supplies declared "
        "during the financial year. Input tax credit availed {amt2}.",
    ],
    "GST notice": [
        "Form GST ASMT-10. Notice for intimating discrepancies in the return after scrutiny. GSTIN {gstin}. "
        "Tax period {fy}. Reply in Form ASMT-11 within 30 days.",
        "Form GST DRC-01. Summary of show cause notice under section 73 of the CGST Act. Tax demand {amt} "
        "interest and penalty. Financial year {fy}.",
        "Show cause notice under section 74 of the Central Goods and Services Tax Act for wrongful availment of "
        "input tax credit {amt2}. Proper officer, {city}.",
    ],
    "GST registration certificate": [
        "Form GST REG-06. Registration Certificate. Registration number GSTIN {gstin}. Legal name {firm}. "
        "Constitution of business private limited company. Date of liability {date}. Address of principal place of business {city}.",
        "Certificate of registration under the Goods and Services Tax Act. GSTIN {gstin}. Type of registration regular. "
        "Date of validity from {date}. Approving authority signature.",
    ],
    "Tax invoice": [
        "TAX INVOICE. Invoice No {inv}. Invoice Date {date}. Supplier {firm} GSTIN {gstin}. Billed to {name}. "
        "Place of supply {city}. HSN {hsn}. Taxable value {amt}. CGST 9% SGST 9%. Total invoice value {amt2}.",
        "Tax invoice under section 31 of CGST Act. Bill No {inv} dated {date}. Description of goods quantity rate amount. "
        "SAC {hsn}. IGST 18% {amt3}. Amount in words.",
        "Invoice Number {inv}. {firm}. Buyer {name}. Item details, HSN code {hsn}, taxable amount {amt}, GST {amt3}. "
        "Grand total {amt2}. Payment terms 30 days.",
    ],
    "Credit note": [
        "CREDIT NOTE. Credit Note No {inv}. Date {date}. Issued by {firm} against original invoice {inv2}. "
        "Reason sales return of goods. Taxable value reduced {amt}. GST reversed {amt3}.",
        "Credit note issued under section 34 for discount allowed after supply. Note No {inv}. Original tax invoice {inv2}. "
        "Credit amount {amt2}.",
    ],
    "Debit note": [
        "DEBIT NOTE. Debit Note No {inv}. Date {date}. Issued to {firm} with reference to invoice {inv2}. "
        "Reason price revision upward. Additional taxable value {amt}. Additional GST {amt3}.",
        "Debit note under section 34 of CGST Act for short billing. Note No {inv}. Amount debited {amt2}.",
    ],
    "Bank statement": [
        "Statement of Account. {bank}. Account holder {name}. Account number XXXX{n4}. IFSC SMPL0001234. "
        "Period {date} to {date2}. Opening balance {amt}. Date narration withdrawal deposit balance. Closing balance {amt2}.",
        "Bank statement for the period {month} {year}. Savings account. NEFT credit {amt3}. UPI debit {amt4}. "
        "Cheque clearing. Closing balance {amt2}.",
        "Account statement {bank} branch {city}. Transaction date value date description debit credit balance. "
        "Interest credited {amt4}. Opening balance {amt}.",
    ],
    "Financial statements": [
        "Balance Sheet as at 31st March {year}. {firm}. Equity and liabilities share capital reserves and surplus "
        "{amt}. Non-current assets property plant and equipment {amt2}. Notes to the financial statements.",
        "Statement of Profit and Loss for the year ended 31 March {year}. Revenue from operations {amt}. Other income "
        "{amt3}. Expenses cost of materials consumed employee benefits expense depreciation. Profit before tax {amt2}.",
        "Cash flow statement for the year ended {date}. Cash flows from operating activities {amt}. Investing activities "
        "{amt3}. Financing activities. Significant accounting policies.",
    ],
    "Audit report": [
        "Independent Auditor's Report to the members of {firm}. Report on the audit of the standalone financial "
        "statements. Opinion. Basis for opinion. Key audit matters. For and on behalf of chartered accountants, UDIN {ack}.",
        "Form No. 3CA and 3CD. Tax audit report under section 44AB of the Income-tax Act. Statement of particulars "
        "for previous year {fy}. Name of assessee {firm}.",
        "Form 3CB audit report under section 44AB. We have examined the balance sheet and profit and loss account. "
        "Particulars in Form 3CD are true and correct. Membership number of auditor.",
    ],
    "TDS certificate": [
        "FORM NO. 16. Certificate under section 203 of the Income-tax Act, 1961 for tax deducted at source on salary. "
        "Name of employer {firm}. TAN of deductor. PAN of employee {pan}. Assessment year {ay}. Tax deducted {amt3}.",
        "Form 16A certificate for tax deducted at source other than salary. Deductor {firm}. Section 194J. "
        "Amount paid {amt}. Tax deducted and deposited {amt3}. Quarter Q{q}.",
    ],
    "PAN document": [
        "Permanent Account Number card. Income Tax Department. Name {name}. Father's name. Date of birth. PAN {pan}. Signature.",
        "PAN allotment letter. Your Permanent Account Number has been allotted. Name {name}. PAN {pan}. Date of allotment {date}.",
    ],
    "Agreement": [
        "This Agreement is made and entered into on {date} between {firm} hereinafter called the first party and {name} "
        "hereinafter called the second party. Terms and conditions. Consideration {amt}. In witness whereof the parties have signed.",
        "Lease deed. This deed is made at {city} on {date}. The lessor agrees to let the premises to the lessee for a "
        "period of {n} months at a monthly rent of {amt3}. Security deposit. Witnesses.",
        "Service agreement between {firm} and {name}. Scope of services, fees {amt}, confidentiality, termination, "
        "governing law and jurisdiction of courts at {city}.",
    ],
    "Incorporation document": [
        "Certificate of Incorporation. I hereby certify that {firm} is incorporated on {date} under the Companies Act 2013 "
        "and that the company is limited by shares. Corporate Identity Number CIN. Registrar of Companies {city}.",
        "Memorandum of Association of {firm}. The name of the company. Registered office situated in the State. "
        "Objects to be pursued by the company on its incorporation. Subscribers.",
        "Articles of Association of {firm}. Interpretation. Share capital and variation of rights. Board of directors. "
        "Certificate of incorporation of limited liability partnership LLPIN.",
    ],
    "Correspondence": [
        "Dear Sir, Subject: Submission of documents for {fy}. We refer to our discussion dated {date}. Kindly find "
        "enclosed the requested papers. Yours faithfully, {name}.",
        "Dear Client, We wish to inform you that the due date for compliance is approaching. Please share the pending "
        "information at the earliest. Yours sincerely, {firm}.",
        "To the Manager, {bank}, {city}. Subject: Request for balance confirmation letter. Dear Madam, please issue the "
        "certificate. Thanking you, yours truly.",
    ],
    "Other documents": [
        "Meeting notes. Attendees {name}. Agenda items discussed. Action points to follow up next week.",
        "Office checklist for {month}. Stationery, courier, petty cash register {amt4}, staff attendance.",
        "Internal memo regarding office relocation to {city}. Furniture and IT equipment shifting schedule.",
        "Visiting card list and phone directory of vendors. Name, mobile, email. Updated {date}.",
        "Travel itinerary and hotel booking confirmation for {name}. Check in {date}.",
    ],
}


def _fake_pan(rng, kind="P"):
    letters = "ABCDEFGHIJKLMNOPQRSTUVWXYZ"
    return "ZZZ" + kind + rng.choice(letters) + f"{rng.randint(0, 9999):04d}" + rng.choice(letters)


def _slots(rng) -> dict:
    y = rng.randint(2019, 2025)
    fy = f"{y}-{(y + 1) % 100:02d}"
    ay = f"{y + 1}-{(y + 2) % 100:02d}"
    amt = lambda: f"Rs. {rng.randint(1000, 9_999_999):,}"
    d = lambda: f"{rng.randint(1, 28):02d}/{rng.randint(1, 12):02d}/{rng.randint(y, y + 1)}"
    pan = _fake_pan(rng, rng.choice("PCF"))
    return {
        "name": rng.choice(NAMES), "firm": rng.choice(FIRMS), "bank": rng.choice(BANKS), "city": rng.choice(CITIES),
        "fy": fy, "ay": ay, "year": y + 1, "month": rng.choice(MONTHS), "pan": pan,
        "gstin": f"{rng.randint(1, 37):02d}{pan}1Z{rng.choice('0123456789ABCDEFGH')}",
        "amt": amt(), "amt2": amt(), "amt3": amt(), "amt4": amt(), "date": d(), "date2": d(),
        "inv": f"{rng.choice(['INV', 'SI', 'TI', 'CN', 'DN'])}/{fy}/{rng.randint(1, 999):03d}",
        "inv2": f"INV/{fy}/{rng.randint(1, 999):03d}", "ack": str(rng.randint(10**11, 10**12 - 1)),
        "itr": rng.choice(["1", "2", "3", "4"]), "hsn": str(rng.randint(1000, 9999)), "n": rng.randint(3, 60),
        "n4": rng.randint(1000, 9999), "ward": rng.randint(1, 20), "q": rng.randint(1, 4),
    }


def generate_corpus(per_category: int = 40, seed: int = 20241218) -> list[tuple[str, str]]:
    rng = random.Random(seed)
    out = []
    for cat in CATEGORIES:
        temps = TEMPLATES[cat]
        for i in range(per_category):
            t = temps[i % len(temps)].format(**_slots(rng))
            sentences = [s for s in t.split(". ") if s]
            # vary the sample: drop some sentences, shuffle tail, add noise
            keep = [s for j, s in enumerate(sentences) if j == 0 or rng.random() > 0.25]
            if rng.random() > 0.5:
                head, tail = keep[:1], keep[1:]
                rng.shuffle(tail)
                keep = head + tail
            keep += rng.sample(NOISE, k=rng.randint(0, 2))
            out.append(("SAMPLE SYNTHETIC TRAINING TEXT. " + ". ".join(keep), cat))
    return out
