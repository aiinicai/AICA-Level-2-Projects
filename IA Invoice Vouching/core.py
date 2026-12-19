"""Invoice Vouching Tool - core logic (no GUI, no network, no AI).
Only the standard library plus openpyxl and msoffcrypto-tool are used."""
import os, json, sqlite3, hashlib, secrets, hmac, datetime as dt, re, io

APP_NAME = "Invoice Vouching Tool"
ROLES = ["Super Admin", "Auditor", "Assistant"]
MAX_FAILS = 5

NATURES = ['Manpower supply (contract labour)', 'Goods – raw / packing material', 'Goods – consumables / spares', 'Capital goods / asset', 'Services – contract / job work', 'Professional / technical fees', 'Repair & maintenance', 'Rent / hire', 'Freight & forwarding expense', 'AMC / subscription / insurance', 'Insurance', 'Import / foreign vendor', 'Advance payment to vendor', 'Journal entry / provision', 'Printing & stationery expenses', 'Employee reimbursement', 'Advertisement & marketing expense', 'CSR / sponsorship / conference', 'Electricity', 'Food & canteen expense', 'Laundry expenses', 'Office expenses', 'Postage & courier charges', 'Rates & taxes expense', 'Royalty expenses', 'Security charges', 'Software subscription charges', 'Staff transportation expenses', 'Waste disposal charges', 'Website & IT expenses', 'Other expenses']

# (key, group, label, why)
CHECKS = [
 ("m_item", "Match", "Item / description agrees (PR-PO-GRN-Invoice)", "Paying for goods or services that were not ordered or received is a loss."),
 ("m_qty", "Match", "Quantity agrees: PO, GRN accepted, invoice", "Invoice quantity above GRN quantity means paying for goods not received."),
 ("m_rate", "Match", "Rate agrees: PO rate = invoice rate", "A rate above the PO rate is an overpayment."),
 ("m_gst", "Match", "GST rate and HSN/SAC correct", "Wrong rate gives wrong tax cost or credit."),
 ("m_calc", "Match", "Invoice arithmetic correct", "Arithmetical errors flow into payment and ledger."),
 ("g_gstin", "Vendor", "Vendor GSTIN agrees with master and invoice", "A wrong GSTIN puts input credit at risk."),
 ("g_status", "Vendor", "GSTIN active on invoice date; legal name agrees", "Credit risk if the registration was cancelled before the invoice date."),
 ("g_filing", "Vendor", "Vendor return filing regular (first-time vendors)", "If the supplier does not file, credit may be reversed."),
 ("g_irn", "Vendor", "E-invoice: IRN and QR present where vendor is enabled", "Invoice without IRN is not valid where e-invoicing applies."),
 ("d_docs", "Documents", "Required supporting documents received", "Documents prove the transaction is genuine."),
 ("d_stamp", "Documents", "Security / inward stamp and gate entry", "Shows when and whether goods entered the premises."),
 ("d_lr", "Documents", "Consignment note / delivery challan agrees", "Links the invoice to the physical movement."),
 ("d_eway", "Documents", "E-way bill available where required", "Goods moved without e-way bill expose the company to penalty."),
 ("a_po", "Approval", "PO approved before invoice date", "A PO approved after the invoice is a regularisation, not a control."),
 ("a_level", "Approval", "Approval level as per delegation of authority", "Approvers must have authority for the value."),
 ("t_tds", "Tax", "TDS section, rate and amount correct", "Short deduction makes the company liable."),
 ("t_rcm", "Tax", "GST under reverse charge identified and followed up", "RCM must be paid in cash and credit taken later."),
 ("t_itc", "Tax", "ITC eligibility (blocked credits)", "Some items carry blocked credit."),
 ("l_gl", "Ledger", "GL account is correct", "A wrong GL account misstates the accounts."),
 ("l_cap", "Ledger", "Capital vs revenue treatment correct", "Wrong treatment misstates profit and depreciation."),
 ("l_prepaid", "Ledger", "Prepaid expense booked and spread correctly", "Expense for a future period belongs in prepaid."),
 ("l_freight", "Ledger", "Freight charged as per PO / agreement", "Freight is often billed above agreement."),
 ("o_benefit", "Other", "Government benefit / incentive passed on", "Concessions must reach the company."),
 ("o_attend", "Other", "Attendee list for entertainment / food / party", "Without the list the spend cannot be justified."),
 ("o_credit", "Other", "Credit note receivable from vendor", "A pending credit note means cost is overstated."),
 ("a_terms", "Advance", "Advance is as per PO / agreement terms and approved", "Advances are paid only on agreed terms; otherwise the money is at risk."),
 ("a_adjust", "Advance", "Advance adjusted against supply; ageing reviewed", "Old unadjusted advances may never be recovered."),
 ("j_support", "Journal", "Journal supported by calculation, approval and documents", "A journal without support can hide errors or manipulation."),
 ("x_proforma", "Other", "Booked on proforma: tax invoice obtained / awaited", "A proforma is not a tax invoice, so credit cannot be taken on it."),
 ("x_unclear", "Other", "Nature of expense is clear (query raised where unclear)", "An unclear nature leads to wrong GL, tax and TDS treatment."),
]
STATUS = ["Not checked", "OK", "Issue", "Not applicable", "Pending"]

# observation templates for exceptions (condition, criteria, cause, effect, recommendation)
OBS = {
 "m_item": ("Item invoiced does not agree with PO/GRN.", "Invoice must agree with PO and GRN.", "Weak matching before payment.", "Payment for items not ordered or received.", "Recover or reverse; strengthen matching before booking."),
 "m_qty": ("Invoice quantity differs from GRN / PO quantity.", "Pay only for quantity ordered and received.", "Invoice booked without GRN check.", "Excess payment.", "Recover excess; book on GRN quantity."),
 "m_rate": ("Invoice rate differs from PO rate.", "Rate must agree with the PO.", "No rate check at booking.", "Overpayment.", "Recover the difference; obtain revised PO if rate change was agreed."),
 "m_gst": ("GST rate or HSN is not correct.", "Rate as per notification for the HSN/SAC.", "Vendor billing error not noticed.", "Wrong credit or cost.", "Get invoice corrected."),
 "m_calc": ("Arithmetical error in invoice.", "Invoice totals must be correct.", "Not verified at booking.", "Wrong liability.", "Get corrected invoice or credit note."),
 "g_gstin": ("Vendor GSTIN differs from master / invoice.", "GSTIN must match the vendor master.", "Master not updated or invoice error.", "Input credit may be denied.", "Correct master or obtain corrected invoice."),
 "g_status": ("Vendor GSTIN inactive/cancelled or name differs from GST legal name.", "Supplier should be registered on invoice date.", "Vendor status not verified.", "Risk of denial of input credit.", "Verify status and dates; assess credit risk."),
 "g_filing": ("Vendor has not filed returns on time.", "Supplier must file returns for credit to be safe.", "No vendor-compliance review.", "Credit may be reversed with interest.", "Hold credit / payment until filing is confirmed."),
 "g_irn": ("Invoice without IRN/QR from an e-invoice enabled vendor.", "Invoice is valid only with IRN (Rule 48).", "Not verified at booking.", "Input credit at risk.", "Obtain a valid e-invoice."),
 "d_docs": ("Required supporting documents are not available.", "Documents as per invoice type checklist.", "Documents not collected before booking.", "Transaction cannot be shown to be genuine.", "Obtain documents before payment."),
 "d_stamp": ("Security/inward stamp or gate entry missing.", "Goods must be logged at the gate.", "Gate procedure not followed.", "No proof of receipt date.", "Enforce stamping."),
 "d_lr": ("Consignment note / challan does not agree.", "Transport documents must support the invoice.", "Not cross-checked.", "Receipt not proved.", "Obtain correct documents."),
 "d_eway": ("E-way bill not available or not valid.", "E-way bill needed above the prescribed value.", "Vendor non-compliance.", "Penalty on goods in movement.", "Obtain details; counsel vendor."),
 "a_po": ("PO approved after invoice date.", "PO must be approved before the invoice.", "Post-facto purchase orders.", "Weak purchase control.", "Stop retrospective POs."),
 "a_level": ("Approval is below the level required for the value.", "Delegation of authority.", "Approval bypassed.", "Unauthorised commitment.", "Obtain ratification; enforce DoA."),
 "t_tds": ("TDS not deducted or deducted incorrectly.", "Deduct at the section rate on the amount.", "Wrong section or threshold missed.", "Disallowance and interest.", "Deduct and deposit with interest."),
 "t_rcm": ("RCM not identified or payment not followed up.", "GST under reverse charge payable by recipient.", "Not flagged at booking.", "Interest, penalty, credit delay.", "Pay RCM and track credit."),
 "t_itc": ("Credit claimed on a blocked / ineligible item.", "Section 17(5) restrictions.", "Not reviewed at booking.", "Excess credit with interest.", "Reverse the credit."),
 "l_gl": ("Expense booked to wrong GL account.", "Nature of expense decides the account.", "Posting error.", "Misclassified accounts.", "Reclassify by journal."),
 "l_cap": ("Capital item expensed or repair capitalised.", "Items of enduring benefit are capital.", "No capitalisation review.", "Profit and depreciation misstated.", "Reclassify."),
 "l_prepaid": ("Prepaid expense not booked or spread incorrectly.", "Expense belongs to the period of benefit.", "No prepaid schedule.", "Profit misstated.", "Book prepaid and amortise."),
 "l_freight": ("Freight differs from PO/agreement.", "Freight as per agreed terms.", "Not compared.", "Excess freight.", "Recover difference."),
 "o_benefit": ("Government benefit not passed on.", "Benefit must reach the company.", "Not followed up.", "Lost saving.", "Raise query with the department."),
 "o_attend": ("Attendee list not provided for entertainment / food spend.", "Spend must be supported by an attendee list.", "Bills accepted without list.", "Personal spend may pass as business.", "Obtain the list; review credit."),
 "o_credit": ("Credit note due from vendor is pending.", "Credit note should follow rejection or rate difference.", "No follow-up.", "Cost overstated.", "Follow up and book the credit note."),
}

OBS.update({
 "a_terms": ("Advance paid without terms in PO / agreement or without approval.", "Advance only as agreed and approved.", "Advance requested informally.", "Cash at risk.", "Obtain approval; secure with guarantee where needed."),
 "a_adjust": ("Advance not adjusted against supply within the expected time.", "Advances should be adjusted promptly.", "No advance ageing review.", "Possible loss; interest cost.", "Obtain supply or refund; review ageing monthly."),
 "j_support": ("Journal entry lacks adequate support or approval.", "Every journal needs calculation, approval and documents.", "Weak journal control.", "Misstatement risk.", "Obtain support; restrict journal posting."),
 "x_proforma": ("Booking made on a proforma invoice.", "Book on a valid tax invoice.", "Booked to meet cut-off.", "Credit cannot be taken until tax invoice is received.", "Obtain tax invoice and rebook."),
 "x_unclear": ("Nature of the expense could not be established.", "Each posting must have a clear nature.", "Insufficient description in invoice.", "Wrong GL, tax and TDS treatment.", "Seek clarification from the user department."),
 "tds_diff": ("TDS booked differs from TDS expected at the selected section rate.", "TDS at the applicable rate on the amount excluding GST.", "Wrong section or rate applied.", "Short deduction attracts interest and disallowance.", "Recompute, deduct short amount and deposit with interest."),
 "tds_section": ("TDS section not selected although TDS is applicable.", "Section and rate must be recorded.", "Not reviewed at vouching.", "Cannot confirm correct deduction.", "Select the section and recompute."),
 "po_after_inv": ("PO is dated after the invoice date.", "PO must precede the invoice.", "Post-facto PO.", "Weak purchase control.", "Stop retrospective POs."),
 "po_appr_after_inv": ("PO approved after the invoice date.", "PO must be approved before the supply.", "Retrospective approval.", "Unauthorised commitment.", "Enforce approval before supply."),
 "date_seq": ("Dates of PR, PO, challan, gate entry and GRN are not in logical order.", "PR, PO, challan, gate entry, GRN should follow in sequence.", "Back-dating or process gaps.", "Reliability of documents is doubtful.", "Examine reasons; strengthen controls."),
 "gstin_mismatch": ("GSTIN on invoice differs from the vendor master.", "GSTIN must match the master.", "Invoice error or master not updated.", "Input credit may be denied.", "Correct master or obtain corrected invoice."),
 "name_mismatch": ("Vendor name differs from the legal name on the GST portal.", "Legal name should match the registration.", "Trade name used in Zoho.", "Credit risk and verification difficulty.", "Update master with legal name."),
 "gst_cancelled": ("Vendor GST registration is cancelled or suspended.", "Supplier should be registered on the invoice date.", "Status not monitored.", "Risk of denial of input credit.", "Check effective date vs invoice date; assess credit."),
 "gst_cancel_before": ("Invoice dated after the effective date of cancellation of the vendor's GST registration.", "Valid tax invoice requires an active registration.", "Vendor status not monitored.", "Input credit is at high risk.", "Do not claim credit; recover or hold payment."),
 "late_filer": ("Vendor filed GST returns more than one month late.", "Supplier should file returns on time.", "No vendor compliance review.", "Credit may be reversed with interest.", "Hold credit until filing is confirmed."),
 "einv_no_irn": ("Vendor is e-invoice enabled but this invoice has no IRN/QR.", "Invoice without IRN is not valid for enabled suppliers.", "Not checked at booking.", "Input credit is at risk.", "Obtain a valid e-invoice."),
 "irn_basis": ("Vendor's billing in the GL exceeds the e-invoice limit but the invoice has no IRN.", "E-invoice is mandatory above the turnover limit.", "Turnover not tracked.", "Credit at risk; vendor non-compliance.", "Confirm applicability and obtain IRN."),
 "irn_mixed": ("The same vendor gave invoices both with and without IRN/QR.", "Treatment should be consistent.", "Vendor compliance gaps.", "Credit risk on non-IRN invoices.", "Obtain confirmation from vendor."),
 "rcm_pending": ("Reverse-charge GST payment is not yet recorded.", "RCM must be paid in cash before credit is taken.", "Follow-up not done.", "Interest and delayed credit.", "Pay RCM and record month, amount and Zoho document."),
 "gl_not_listed": ("GL account used is not in the approved GL list.", "Postings only to listed accounts.", "Wrong or new account used.", "Misclassification.", "Reclassify or add the account after review."),
 "gl_capital": ("Nature and GL type differ (capital vs revenue).", "Capital items go to asset accounts; routine expense to revenue.", "Wrong GL selected.", "Profit and depreciation misstated.", "Reclassify by journal."),
 "qty_diff": ("Invoice quantity differs from PO/GRN quantity.", "Pay for quantity ordered and received.", "Invoice booked without matching.", "Excess payment.", "Recover the excess."),
 "rate_diff": ("Invoice rate differs from PO rate.", "Rate must agree with PO.", "No rate check.", "Overpayment.", "Recover the difference."),
 "doc_missing": ("Required supporting documents not received.", "Documents as per invoice type.", "Documents not collected.", "Transaction cannot be proved genuine.", "Obtain the documents before payment."),
 "eway_missing": ("E-way bill not available where required.", "E-way bill needed above the limit for movement of goods.", "Vendor non-compliance.", "Penalty on goods in movement.", "Obtain details; counsel vendor."),
 "freight_diff": ("Freight billed differs from freight as per PO / agreement.", "Freight as agreed.", "Not compared.", "Excess freight.", "Recover the difference."),
 "rgp_overdue": ("Material sent for repair has not returned by the expected date.", "RGP items should return in time.", "No tracking.", "Asset or material may be lost.", "Follow up with vendor; close RGP."),
 "cn_open": ("Credit note due from the vendor is still pending.", "Credit note should follow rejection or rate difference.", "No follow-up.", "Cost overstated.", "Follow up and book the credit note."),
 "advance_age": ("Advance is outstanding beyond the allowed number of days.", "Advances should be adjusted within the set period.", "No ageing review.", "Possible loss.", "Obtain supply or refund."),
 "unclear_open": ("Query on unclear nature of expense is still unanswered.", "Query should be answered and closed.", "No follow-up.", "Wrong accounting.", "Follow up with the department."),
 "approval_missing": ("Approval details are not recorded.", "Approval must be evidenced.", "Not obtained or not seen.", "Unauthorised spend.", "Obtain approval."),
})

# ---------------------------------------------------------------- helpers
def now(): return dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")

def pdate(v):
    """Parse many date formats into datetime.date; return None if not possible."""
    if v is None or v == "": return None
    if isinstance(v, dt.datetime): return v.date()
    if isinstance(v, dt.date): return v
    s = str(v).strip()
    for f in ("%Y-%m-%d", "%d-%m-%Y", "%d/%m/%Y", "%d-%b-%Y", "%d %b %Y", "%Y/%m/%d", "%d.%m.%Y", "%d-%m-%y", "%d/%m/%y"):
        try: return dt.datetime.strptime(s, f).date()
        except ValueError: pass
    return None

def num(v):
    if v is None or v == "": return 0.0
    if isinstance(v, (int, float)): return float(v)
    try: return float(str(v).replace(",", "").replace("₹", "").strip())
    except ValueError: return 0.0

def inr(x):
    x = round(float(x or 0), 2); neg = x < 0; x = abs(x)
    whole, frac = divmod(round(x * 100), 100)
    s = str(whole)
    if len(s) > 3:
        h = s[-3:]; r = s[:-3]; parts = []
        while len(r) > 2: parts.insert(0, r[-2:]); r = r[:-2]
        if r: parts.insert(0, r)
        s = ",".join(parts + [h])
    return ("-" if neg else "") + s + "." + "%02d" % frac

def norm_inv(s): return re.sub(r"[^A-Z0-9]", "", str(s or "").upper())

# ---------------------------------------------------------------- passwords
def hash_pw(pw, salt=None):
    salt = salt or secrets.token_hex(16)
    h = hashlib.pbkdf2_hmac("sha256", pw.encode(), bytes.fromhex(salt), 200_000).hex()
    return salt, h

def check_pw(pw, salt, h):
    return hmac.compare_digest(hash_pw(pw, salt)[1], h)

def pw_ok(pw):
    return len(pw) >= 8 and any(c.isdigit() for c in pw) and any(c.isalpha() for c in pw)

# ---------------------------------------------------------------- companies
def list_companies(root):
    out = []
    if not os.path.isdir(root): return out
    for n in sorted(os.listdir(root)):
        p = os.path.join(root, n, "company.json")
        if os.path.isfile(p):
            try: out.append((n, json.load(open(p, encoding="utf-8"))))
            except Exception: pass
    return out

def create_company(root, name, gstin="", pan="", fy="2026-27"):
    safe = re.sub(r"[^A-Za-z0-9 _.-]", "", name).strip()
    if not safe: raise ValueError("Company name is required.")
    folder = os.path.join(root, safe)
    if os.path.exists(os.path.join(folder, "company.json")): raise ValueError("Company already exists.")
    os.makedirs(os.path.join(folder, "Templates"), exist_ok=True)
    os.makedirs(os.path.join(folder, "Reports"), exist_ok=True)
    os.makedirs(os.path.join(folder, "Evidence"), exist_ok=True)
    os.makedirs(os.path.join(folder, "Exports"), exist_ok=True)
    json.dump({"name": name, "gstin": gstin, "pan": pan, "fy": fy, "created": now()},
              open(os.path.join(folder, "company.json"), "w", encoding="utf-8"), indent=1)
    Company(folder).close()
    make_templates(os.path.join(folder, "Templates"))
    return folder

def make_templates(folder):
    from openpyxl import Workbook
    T = {"Zoho GL.xlsx": ["date", "account_name", "transaction_details", "transaction_id", "reference_transaction_id",
          "transaction_type", "reference_number", "entity_number", "debit", "credit", "contact_name", "description"],
         "Vendor Master.xlsx": ["vendor_name", "gstin", "pan", "msme (Yes/No)", "tds_section", "payment_terms_days"],
         "PO GRN.xlsx": ["po_no", "po_date", "po_approved_date", "approver", "grn_no", "grn_date", "vendor_name"],
         "GL Codes.xlsx": ["gl_account", "type (Revenue/Capital)", "remarks"],
         "Departments.xlsx": ["department", "contact"]}
    for fn, cols in T.items():
        p = os.path.join(folder, fn)
        if not os.path.exists(p):
            wb = Workbook(); ws = wb.active; ws.append(cols); wb.save(p)

# ---------------------------------------------------------------- database
DEFAULT_SETTINGS = {
    "split_days": "7", "split_threshold": "50000", "itc_days": "180", "msme_days": "45", "irn_threshold": "50000000",
    "rate_dev_pct": "5", "advance_days": "90", "wage_due_day": "7", "pf_due_day": "15", "esic_due_day": "15", "pt_due_day": "30",
    "departments": "Accounts\nProcurement\nStores\nHR\nAdmin\nIT\nProduction\nQuality\nMaintenance\nFinance\nLegal",
    "natures": "",
    "eway_inter": "50000", "tesseract_path": "",
    "eway_states": "27|Maharashtra|100000\n19|West Bengal|50000",
    "tds_table": "393(1) Sl.6(i)-1%|Contractor / sub-contractor - individual or HUF|1|Section 393(1), Table Sl. No. 6(i)|30000|100000\n393(1) Sl.6(i)-2%|Contractor / sub-contractor - company, firm and others|2|Section 393(1), Table Sl. No. 6(i)|30000|100000\n"
                 "393(1) Sl.6(ii)|Contract / professional / commission paid by individual or HUF not covered elsewhere|2|Section 393(1), Table Sl. No. 6(ii)||5000000\n"
                 "393(1) Sl.6(iii)-Tech 2%|Technical services, call centre, film royalty|2|Section 393(1), Table Sl. No. 6(iii)|50000|\n393(1) Sl.6(iii)-Prof 10%|Professional services fees and royalty|10|Section 393(1), Table Sl. No. 6(iii)|50000|\n"
                 "393(1) Sl.6(iii)-Dir 10%|Director's fees / commission (not salary)|10|Section 393(1), Table Sl. No. 6(iii)|0|\n"
                 "393(1) Sl.2(ii)-P&M 2%|Rent - plant, machinery, equipment|2|Section 393(1), Table Sl. No. 2(ii)|50000|\n393(1) Sl.2(ii)-Bldg 10%|Rent - land, building, furniture, fittings|10|Section 393(1), Table Sl. No. 2(ii)|50000|\n"
                 "393(1) Sl.2(i)-Ind 2%|Rent paid by individual / HUF who is not a specified person|2|Section 393(1), Table Sl. No. 2(i)|50000|\n"
                 "393(1) Sl.1(ii)|Commission / brokerage (not insurance)|2|Section 393(1), Table Sl. No. 1(ii)||20000\n393(1) Sl.5(iii)|Interest other than on securities (non-bank)|10|Section 393(1), Table Sl. No. 5(iii)||10000\n"
                 "393(1) Sl.8(ii)|Purchase of goods (on value above limit)|0.1|Section 393(1), Table Sl. No. 8(ii)||5000000\n393(1) Sl.8(iv)|Business benefit / perquisite|10|Section 393(1), Table Sl. No. 8(iv)||20000\n"
                 "None|TDS not applicable|0|||",
}

# Old (Income-tax Act 1961) labels that may still sit in a vendor master, in saved vouchers or in an older Admin table, mapped to the Income-tax Act 2025 code.
TDS_ALIAS = {"194c1": "393(1) Sl.6(i)-1%", "194c2": "393(1) Sl.6(i)-2%", "194c": "393(1) Sl.6(i)-2%", "194m": "393(1) Sl.6(ii)", "194jfts": "393(1) Sl.6(iii)-Tech 2%", "194jprof": "393(1) Sl.6(iii)-Prof 10%",
             "194j": "393(1) Sl.6(iii)-Prof 10%", "194jdir": "393(1) Sl.6(iii)-Dir 10%", "194jroy": "393(1) Sl.6(iii)-Prof 10%", "194ipm": "393(1) Sl.2(ii)-P&M 2%", "194ilb": "393(1) Sl.2(ii)-Bldg 10%",
             "194i": "393(1) Sl.2(ii)-Bldg 10%", "194h": "393(1) Sl.1(ii)", "194a": "393(1) Sl.5(iii)", "194q": "393(1) Sl.8(ii)", "194r": "393(1) Sl.8(iv)"}
def tds_code(x):
    """Return the Income-tax Act 2025 code for a TDS label, translating an old 194-series label if one is found."""
    t = str(x or "").strip()
    k = re.sub(r"[^a-z0-9]", "", t.lower())
    return TDS_ALIAS.get(k, t)

class Company:
    def __init__(self, folder):
        self.folder = folder
        self.profile = json.load(open(os.path.join(folder, "company.json"), encoding="utf-8"))
        self.db = sqlite3.connect(os.path.join(folder, "vouching.db"))
        self.db.row_factory = sqlite3.Row
        self.user = None
        self._schema()

    def close(self): self.db.close()

    def _schema(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS users(username TEXT PRIMARY KEY, salt TEXT, hash TEXT, role TEXT,
            must_change INTEGER DEFAULT 1, fails INTEGER DEFAULT 0, locked INTEGER DEFAULT 0);
        CREATE TABLE IF NOT EXISTS docs(txn_id TEXT PRIMARY KEY, date TEXT, doc_type TEXT, vendor TEXT, invoice_no TEXT,
            po_ref TEXT, amount REAL, tax REAL, tds REAL, paid REAL, last_pay TEXT, first_pay TEXT, account TEXT, batch TEXT);
        CREATE TABLE IF NOT EXISTS vendors(name TEXT PRIMARY KEY, gstin TEXT, pan TEXT, msme TEXT, tds_section TEXT, terms INTEGER);
        CREATE TABLE IF NOT EXISTS vouching(txn_id TEXT PRIMARY KEY, status TEXT, nature TEXT, doc_status TEXT,
            data TEXT, updated_by TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS followups(id INTEGER PRIMARY KEY AUTOINCREMENT, txn_id TEXT, kind TEXT, detail TEXT,
            due TEXT, status TEXT, closed_detail TEXT, created_by TEXT, created_at TEXT);
        CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT, user TEXT, action TEXT, detail TEXT);
        CREATE TABLE IF NOT EXISTS settings(k TEXT PRIMARY KEY, v TEXT);
        CREATE TABLE IF NOT EXISTS manpower(txn_id TEXT PRIMARY KEY, data TEXT, updated_by TEXT, updated_at TEXT);
        CREATE TABLE IF NOT EXISTS glcodes(account TEXT PRIMARY KEY, gtype TEXT, remarks TEXT);
        CREATE TABLE IF NOT EXISTS doa(id INTEGER PRIMARY KEY AUTOINCREMENT, lo REAL, hi REAL, level TEXT);
        """)
        cols = [r[1] for r in self.db.execute("PRAGMA table_info(followups)")]
        if "data" not in cols: self.db.execute("ALTER TABLE followups ADD COLUMN data TEXT")
        self.db.commit()
        if not self.db.execute("SELECT 1 FROM users").fetchone():
            salt, h = hash_pw("Admin@1234")
            self.db.execute("INSERT INTO users VALUES('admin',?,?,?,1,0,0)", (salt, h, "Super Admin"))
            self.db.commit()
        for k, v in DEFAULT_SETTINGS.items():
            self.db.execute("INSERT OR IGNORE INTO settings VALUES(?,?)", (k, v))
        self.db.commit()

    def setting(self, k, default=None):
        r = self.db.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
        return r["v"] if r else (DEFAULT_SETTINGS.get(k) if default is None else default)
    def set_setting(self, k, v):
        self.db.execute("INSERT OR REPLACE INTO settings VALUES(?,?)", (k, str(v))); self.db.commit()

    def log(self, action, detail=""):
        self.db.execute("INSERT INTO audit(ts,user,action,detail) VALUES(?,?,?,?)",
                        (now(), self.user["username"] if self.user else "-", action, detail)); self.db.commit()

    # ---- users
    def login(self, username, pw):
        r = self.db.execute("SELECT * FROM users WHERE username=?", (username.strip(),)).fetchone()
        if not r: return None, "Wrong user name or password."
        if r["locked"]: return None, "Account locked. Ask the Super Admin to reset it."
        if not check_pw(pw, r["salt"], r["hash"]):
            f = r["fails"] + 1
            self.db.execute("UPDATE users SET fails=?, locked=? WHERE username=?", (f, 1 if f >= MAX_FAILS else 0, r["username"]))
            self.db.commit()
            return None, "Wrong user name or password." + (" Account locked." if f >= MAX_FAILS else " (%d attempts left)" % (MAX_FAILS - f))
        self.db.execute("UPDATE users SET fails=0 WHERE username=?", (r["username"],)); self.db.commit()
        self.user = dict(r); self.log("login"); return self.user, ""

    def change_password(self, username, new):
        if not pw_ok(new): raise ValueError("Password needs 8+ characters with letters and digits.")
        salt, h = hash_pw(new)
        self.db.execute("UPDATE users SET salt=?,hash=?,must_change=0,fails=0,locked=0 WHERE username=?", (salt, h, username))
        self.db.commit(); self.log("password changed", username)

    def add_user(self, username, role, temp_pw):
        if self.user["role"] != "Super Admin": raise PermissionError("Only Super Admin can add users.")
        if role not in ROLES: raise ValueError("Bad role.")
        if not re.fullmatch(r"[A-Za-z0-9_.-]{3,30}", username): raise ValueError("User name: 3-30 letters/digits.")
        if not pw_ok(temp_pw): raise ValueError("Temporary password needs 8+ characters with letters and digits.")
        salt, h = hash_pw(temp_pw)
        self.db.execute("INSERT INTO users VALUES(?,?,?,?,1,0,0)", (username, salt, h, role)); self.db.commit()
        self.log("user added", "%s (%s)" % (username, role))

    def reset_user(self, username, temp_pw):
        if self.user["role"] != "Super Admin": raise PermissionError("Only Super Admin can reset.")
        if not pw_ok(temp_pw): raise ValueError("Temporary password needs 8+ characters with letters and digits.")
        salt, h = hash_pw(temp_pw)
        self.db.execute("UPDATE users SET salt=?,hash=?,must_change=1,fails=0,locked=0 WHERE username=?", (salt, h, username))
        self.db.commit(); self.log("user reset", username)

    def users(self): return [dict(r) for r in self.db.execute("SELECT username,role,locked,must_change FROM users ORDER BY username")]

    # ---- import
    def import_gl(self, path, batch=None):
        """Read a Zoho GL dump (xlsx). Group lines by transaction_id into documents."""
        from openpyxl import load_workbook
        wb = load_workbook(path, read_only=True, data_only=True); ws = wb.active
        rows = ws.iter_rows(values_only=True)
        head = None
        for _ in range(15):  # real exports may start with blank or title rows: find the header row
            try: row = next(rows)
            except StopIteration: break
            h = [str(x or "").strip().lower().replace(" ", "_") for x in row]
            if "transaction_id" in h and "date" in h: head = h; break
        if head is None: raise ValueError("Header row (date, transaction_id, transaction_type ...) not found in the first 15 rows.")
        need = ["date", "transaction_id", "transaction_type"]
        for n in need:
            if n not in head: raise ValueError("Column '%s' not found in the GL file. Found: %s" % (n, ", ".join(h for h in head if h)))
        ix = {h: i for i, h in enumerate(head) if h}
        g = lambda r, k: (r[ix[k]] if k in ix and ix[k] < len(r) else None)
        bills, pays = {}, []
        for r in rows:
            tid = g(r, "transaction_id")
            if tid in (None, ""): continue
            tid = str(tid).split(".")[0]
            if tid.lower() == "transaction_id": continue  # repeated header row inside the data
            typ = str(g(r, "transaction_type") or "").strip().lower()
            acct = str(g(r, "account_name") or ""); deb = num(g(r, "debit")); cr = num(g(r, "credit"))
            d = pdate(g(r, "date")); vend = str(g(r, "contact_name") or "").strip(); ent = str(g(r, "entity_number") or "").strip()
            ref = str(g(r, "reference_number") or "").strip()
            if typ in ("vendor_payment", "vendor_payment_refund", "payment"):
                if "payable" in acct.lower() and deb > 0:
                    pays.append((vend, norm_inv(ent), d, deb))
                continue
            b = bills.setdefault(tid, {"date": d, "type": typ or "other", "vendor": vend, "inv": ent, "po": ref,
                                       "ap_cr": 0.0, "ap_dr": 0.0, "dr": 0.0, "cr": 0.0, "tax": 0.0, "tds": 0.0, "acct": ""})
            b["dr"] += deb; b["cr"] += cr
            la = acct.lower()
            if "payable" in la and "tds" not in la and "tax" not in la and "gst" not in la: b["ap_cr"] += cr; b["ap_dr"] += deb  # trade payable only; a "TDS Payable" account is not the vendor balance
            if any(w in la for w in ("gst", "igst", "cgst", "sgst", "input tax")): b["tax"] += (cr if typ == "vendor_credit" else deb)  # a credit note reverses input tax, so its GST lines are credits
            if "tds" in la: b["tds"] += cr
            if not b["vendor"] and vend: b["vendor"] = vend
            if not b["inv"] and ent: b["inv"] = ent
            if not b["po"] and ref: b["po"] = ref
            if deb > 0 and "payable" not in la and "tds" not in la and not any(w in la for w in ("gst", "igst", "cgst", "sgst", "input tax", "round", "bank", "cash")):
                if not b["acct"]: b["acct"] = acct
        wb.close()
        paymap = {}
        for v, inv, d, amt in pays:
            paymap.setdefault((v, inv), []).append((d, amt))
        n = 0
        for tid, b in bills.items():
            amt = (b["ap_cr"] + b["tds"]) if b["ap_cr"] > 0 else max(b["dr"], b["cr"])  # AP is booked net of TDS: add it back for invoice value
            dtype = {"bill": "Bill", "vendor_credit": "Credit note", "journal": "Journal", "expense": "Expense"}.get(b["type"], b["type"].title() or "Other")
            plist = paymap.get((b["vendor"], norm_inv(b["inv"])), [])
            paid = sum(a for _, a in plist); dates = sorted(d for d, _ in plist if d)
            if not plist:  # this file has no payment for the bill: keep what an earlier import found
                o = self.db.execute("SELECT * FROM docs WHERE txn_id=?", (tid,)).fetchone()
                if o and (o["paid"] or 0) > 0:
                    paid = o["paid"]; dates = [d for d in (pdate(o["first_pay"]), pdate(o["last_pay"])) if d]
            self.db.execute("INSERT OR REPLACE INTO docs VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (tid, b["date"].isoformat() if b["date"] else "", dtype, b["vendor"], b["inv"], b["po"], round(amt, 2),
                 round(b["tax"], 2), round(b["tds"], 2), round(paid, 2),
                 dates[-1].isoformat() if dates else "", dates[0].isoformat() if dates else "", b["acct"], batch or os.path.basename(path)))
            n += 1
        seen = {(b["vendor"], norm_inv(b["inv"])) for b in bills.values()}
        for (v, inv), pl in paymap.items():  # payments in this file for bills imported earlier from another file
            if (v, inv) in seen: continue
            ds = sorted(d for d, _ in pl if d)
            for o in self.db.execute("SELECT txn_id, invoice_no FROM docs WHERE vendor=?", (v,)).fetchall():
                if norm_inv(o["invoice_no"]) == inv:
                    self.db.execute("UPDATE docs SET paid=?, last_pay=?, first_pay=? WHERE txn_id=?",
                        (round(sum(a for _, a in pl), 2), ds[-1].isoformat() if ds else "", ds[0].isoformat() if ds else "", o["txn_id"]))
        self.db.commit(); self.log("GL imported", "%s: %d documents" % (os.path.basename(path), n)); return n

    def import_vendors(self, path):
        from openpyxl import load_workbook
        ws = load_workbook(path, data_only=True).active
        rows = list(ws.iter_rows(values_only=True)); head = [str(h or "").lower() for h in rows[0]]
        def col(*names):
            for i, h in enumerate(head):
                if any(n in h for n in names): return i
            return None
        c = {"n": col("vendor_name", "name"), "g": col("gstin"), "p": col("pan"), "m": col("msme"), "t": col("tds"), "d": col("terms", "days")}
        if c["n"] is None: raise ValueError("Vendor name column not found.")
        k = 0
        for r in rows[1:]:
            if not r[c["n"]]: continue
            v = lambda key: (r[c[key]] if c[key] is not None else "")
            self.db.execute("INSERT OR REPLACE INTO vendors VALUES(?,?,?,?,?,?)",
                (str(r[c["n"]]).strip(), str(v("g") or "").strip().upper(), str(v("p") or "").strip().upper(),
                 "Yes" if str(v("m") or "").strip().lower().startswith("y") else "No", tds_code(v("t")), int(num(v("d")))))
            k += 1
        self.db.commit(); self.log("vendors imported", str(k)); return k

    def vendor(self, name):
        r = self.db.execute("SELECT * FROM vendors WHERE name=?", (name,)).fetchone(); return dict(r) if r else {}

    # ---- search
    def search(self, text="", only_pending=False, limit=300, vendor=""):
        t = "%" + text.strip() + "%"
        q = """SELECT d.*, COALESCE(v.status,'Not vouched') AS vstatus FROM docs d LEFT JOIN vouching v ON v.txn_id=d.txn_id
               WHERE (d.vendor LIKE ? OR d.invoice_no LIKE ? OR d.txn_id LIKE ? OR d.po_ref LIKE ? OR CAST(d.amount AS TEXT) LIKE ?)"""
        args = [t, t, t, t, t]
        if only_pending: q += " AND COALESCE(v.status,'Not vouched') <> 'Completed'"
        if vendor: q += " AND d.vendor LIKE ?"; args.append("%" + vendor.strip() + "%")
        q += " ORDER BY d.date DESC, d.txn_id LIMIT ?"
        return [dict(r) for r in self.db.execute(q, args + [limit])]

    def doc(self, txn):
        r = self.db.execute("SELECT * FROM docs WHERE txn_id=?", (txn,)).fetchone(); return dict(r) if r else None

    def possible_duplicates(self, d):
        rows = self.db.execute("""SELECT txn_id,date,invoice_no,amount FROM docs WHERE txn_id<>? AND vendor=? AND
            (UPPER(REPLACE(REPLACE(invoice_no,'-',''),'/',''))=? OR (amount=? AND date=?))""",
            (d["txn_id"], d["vendor"], norm_inv(d["invoice_no"]), d["amount"], d["date"])).fetchall()
        return [dict(r) for r in rows]

    # ---- vouching
    def get_vouching(self, txn):
        r = self.db.execute("SELECT * FROM vouching WHERE txn_id=?", (txn,)).fetchone()
        if not r: return {"status": "Not vouched", "nature": "", "doc_status": "Received", "data": {}}
        x = dict(r); x["data"] = json.loads(x["data"] or "{}"); return x

    def save_vouching(self, txn, nature, doc_status, data, complete=False):
        if self.user["role"] == "Assistant":
            old = self.db.execute("SELECT status FROM vouching WHERE txn_id=?", (txn,)).fetchone()
            if old and old["status"] == "Completed": raise PermissionError("Completed vouching can be changed only by Auditor / Super Admin.")
        status = "Completed" if complete else "In progress"
        if doc_status == "Not received" and not complete: status = "Pending documents"
        self.db.execute("INSERT OR REPLACE INTO vouching VALUES(?,?,?,?,?,?,?)",
            (txn, status, nature, doc_status, json.dumps(data), self.user["username"], now()))
        self.db.commit(); self.log("vouching saved", "%s -> %s" % (txn, status)); return status

    def next_pending(self, after=None):
        rows = self.search("", True, 5000)
        if not rows: return None
        if after:
            ids = [r["txn_id"] for r in rows]
            if after in ids and ids.index(after) + 1 < len(ids): return ids[ids.index(after) + 1]
        return rows[0]["txn_id"] if rows[0]["txn_id"] != after else (rows[1]["txn_id"] if len(rows) > 1 else None)

    # ---- follow-ups
    def add_followup(self, txn, kind, detail, due, data=None):
        self.db.execute("INSERT INTO followups(txn_id,kind,detail,due,status,created_by,created_at,data) VALUES(?,?,?,?,?,?,?,?)",
                        (txn, kind, detail, due, "Open", self.user["username"], now(), json.dumps(data or {}))); self.db.commit()
        self.log("follow-up added", "%s %s" % (txn, kind))

    def close_followup(self, fid, closed):
        if isinstance(closed, dict): closed = json.dumps(closed)
        self.db.execute("UPDATE followups SET status='Closed', closed_detail=? WHERE id=?", (closed, fid)); self.db.commit()
        self.log("follow-up closed", str(fid))

    def followups(self, only_open=True):
        q = "SELECT f.*, d.vendor, d.invoice_no, d.amount FROM followups f LEFT JOIN docs d ON d.txn_id=f.txn_id"
        if only_open: q += " WHERE f.status='Open'"
        out = []
        for r in self.db.execute(q + " ORDER BY f.id"):
            x = dict(r)
            for k in ("data", "closed_detail"):
                try: x[k + "_j"] = json.loads(x[k]) if x[k] and str(x[k]).startswith("{") else {}
                except ValueError: x[k + "_j"] = {}
            x["overdue"] = bool(x["status"] == "Open" and pdate(x["due"]) and pdate(x["due"]) < dt.date.today())
            out.append(x)
        return out

    # ---- export / import of vouching files (for sharing between laptops)
    def export_vouching(self, path):
        data = {"company": self.profile["name"], "exported": now(), "by": self.user["username"],
                "vouching": [dict(r) for r in self.db.execute("SELECT * FROM vouching")],
                "followups": [dict(r) for r in self.db.execute("SELECT * FROM followups")],
                "manpower": [dict(r) for r in self.db.execute("SELECT * FROM manpower")]}
        json.dump(data, open(path, "w", encoding="utf-8"), indent=1); self.log("exported", path); return len(data["vouching"])

    def import_vouching(self, path):
        data = json.load(open(path, encoding="utf-8"))
        if data.get("company") != self.profile["name"]: raise ValueError("This file belongs to company '%s'." % data.get("company"))
        n = 0
        for v in data["vouching"]:
            cur = self.db.execute("SELECT updated_at FROM vouching WHERE txn_id=?", (v["txn_id"],)).fetchone()
            if not cur or cur["updated_at"] < v["updated_at"]:
                self.db.execute("INSERT OR REPLACE INTO vouching VALUES(?,?,?,?,?,?,?)",
                    (v["txn_id"], v["status"], v["nature"], v["doc_status"], v["data"], v["updated_by"], v["updated_at"])); n += 1
        for f in data.get("followups", []):
            if not self.db.execute("SELECT 1 FROM followups WHERE txn_id=? AND kind=? AND created_at=?", (f["txn_id"], f["kind"], f["created_at"])).fetchone():
                self.db.execute("INSERT INTO followups(txn_id,kind,detail,due,status,closed_detail,created_by,created_at,data) VALUES(?,?,?,?,?,?,?,?,?)",
                    (f["txn_id"], f["kind"], f["detail"], f["due"], f["status"], f["closed_detail"], f["created_by"], f["created_at"], f.get("data")))
            else:
                self.db.execute("UPDATE followups SET status=?, closed_detail=? WHERE txn_id=? AND kind=? AND created_at=? AND status='Open' AND ?='Closed'",
                    (f["status"], f["closed_detail"], f["txn_id"], f["kind"], f["created_at"], f["status"]))
        for m in data.get("manpower", []):
            cur = self.db.execute("SELECT updated_at FROM manpower WHERE txn_id=?", (m["txn_id"],)).fetchone()
            if not cur or cur["updated_at"] < m["updated_at"]:
                self.db.execute("INSERT OR REPLACE INTO manpower VALUES(?,?,?,?)", (m["txn_id"], m["data"], m["updated_by"], m["updated_at"]))
        self.db.commit(); self.log("imported", "%s: %d updated" % (path, n)); return n

    # ---- lists and master data
    def natures(self):
        t = (self.setting("natures") or "").strip()
        return [x.strip() for x in t.splitlines() if x.strip()] if t else list(NATURES)

    def departments(self): return [x.strip() for x in (self.setting("departments") or "").splitlines() if x.strip()]

    def tds_table(self):
        def parse(text):
            out = []
            for ln in (text or "").splitlines():
                p = [x.strip() for x in ln.split("|")]
                if len(p) >= 3 and p[0]:
                    try: out.append({"code": p[0], "label": p[1], "rate": float(p[2]), "ref": p[3] if len(p) > 3 else "",
                                     "single": num(p[4]) if len(p) > 4 and p[4] else 0.0, "annual": num(p[5]) if len(p) > 5 and p[5] else 0.0})
                    except ValueError: pass
            return out
        rows = parse(self.setting("tds_table")); dflt = {r["code"]: r for r in parse(DEFAULT_SETTINGS["tds_table"])}
        if any(re.sub(r"[^a-z0-9]", "", r["code"].lower()) in TDS_ALIAS for r in rows):   # a table saved earlier with 1961-Act labels: replace each by its 2025 row
            new, seen = [], set()
            for r in rows:
                nc = tds_code(r["code"]); r2 = dflt.get(nc) if nc != r["code"] else r
                if r2 and r2["code"] not in seen: new.append(r2); seen.add(r2["code"])
            rows = new
        return rows

    def vendor_names(self):
        a = [r[0] for r in self.db.execute("SELECT DISTINCT vendor FROM docs WHERE vendor<>'' ORDER BY vendor")]
        b = [r[0] for r in self.db.execute("SELECT name FROM vendors")]
        return sorted(set(a) | set(b), key=str.lower)

    def vendor_profile(self, name, txn=None):
        v = self.vendor(name) or {}
        rows = self.db.execute("SELECT txn_id,date,amount,doc_type FROM docs WHERE vendor=? ORDER BY date,txn_id", (name,)).fetchall()
        bills = [r for r in rows if r["doc_type"] == "Bill"]
        v["bills"] = len(bills); v["billed_total"] = round(sum(r["amount"] for r in bills), 2)
        v["first_time"] = bool(txn and rows and rows[0]["txn_id"] == txn)
        v["vouched_before"] = self.db.execute("SELECT COUNT(*) FROM vouching v JOIN docs d ON d.txn_id=v.txn_id WHERE d.vendor=? AND v.status='Completed' AND d.txn_id<>?", (name, txn or "")).fetchone()[0]
        return v

    def _first_sheet_rows(self, path):
        from openpyxl import load_workbook
        wb = load_workbook(path, data_only=True); ws = wb.active
        rows = [list(r) for r in ws.iter_rows(values_only=True)]
        wb.close(); return [r for r in rows if any(c not in (None, "") for c in r)]

    def import_glcodes(self, path):
        rows = self._first_sheet_rows(path)
        if len(rows) < 2: raise ValueError("The GL list is empty.")
        head = [str(h or "").lower() for h in rows[0]]
        acc = next((i for i, h in enumerate(head) if "account" in h or "gl" in h or "name" in h or "ledger" in h), 0)
        typ = next((i for i, h in enumerate(head) if "type" in h or "capital" in h or "nature" in h or "class" in h), None)
        k = 0
        for r in rows[1:]:
            a = str(r[acc] or "").strip()
            if not a: continue
            t = str(r[typ] or "").strip() if typ is not None and typ < len(r) else ""
            self.db.execute("INSERT OR REPLACE INTO glcodes VALUES(?,?,?)", (a, t, ""))
            k += 1
        self.db.commit(); self.log("GL list imported", str(k)); return k

    def glcode(self, account):
        r = self.db.execute("SELECT * FROM glcodes WHERE LOWER(account)=LOWER(?)", (account or "",)).fetchone(); return dict(r) if r else None

    def glcount(self): return self.db.execute("SELECT COUNT(*) FROM glcodes").fetchone()[0]

    def import_doa(self, path):
        rows = self._first_sheet_rows(path)
        if len(rows) < 2: raise ValueError("The DoA file is empty.")
        self.db.execute("DELETE FROM doa"); k = 0
        for r in rows[1:]:
            if len(r) < 3 or r[2] in (None, ""): continue
            lo = num(r[0]); hi = num(r[1]) if r[1] not in (None, "") else 1e15
            self.db.execute("INSERT INTO doa(lo,hi,level) VALUES(?,?,?)", (lo, hi, str(r[2]).strip())); k += 1
        self.db.commit(); self.log("DoA imported", str(k)); return k

    def doa_levels(self):
        return [r[0] for r in self.db.execute("SELECT level FROM doa GROUP BY level ORDER BY MIN(lo)")]

    def fy_cumulative(self, vendor, upto):
        """Vendor's bills (excluding GST) from 1 April of the financial year up to and including the given date."""
        d = pdate(upto)
        if not d: return 0.0
        y = d.year if d.month >= 4 else d.year - 1; lo = dt.date(y, 4, 1).isoformat()
        r = self.db.execute("SELECT COALESCE(SUM(amount-tax),0) FROM docs WHERE vendor=? AND doc_type='Bill' AND date>=? AND date<=?", (vendor, lo, d.isoformat())).fetchone()
        return round(r[0], 2)

    def doa_level(self, amount):
        if not self.db.execute("SELECT 1 FROM doa").fetchone(): return None
        r = self.db.execute("SELECT level FROM doa WHERE ?>=lo AND ?<=hi ORDER BY lo DESC LIMIT 1", (amount, amount)).fetchone()
        return r["level"] if r else "Above the highest band in the DoA"

    # ---- RCM go-back-and-update, advances
    def rcm_list(self):
        out = []
        for r in self.db.execute("SELECT v.txn_id, v.data, d.vendor, d.invoice_no, d.date, d.amount, d.tax FROM vouching v JOIN docs d ON d.txn_id=v.txn_id"):
            x = json.loads(r["data"] or "{}"); rc = x.get("rcm") or {}
            if rc.get("applicable") == "Yes":
                out.append(dict(txn=r["txn_id"], vendor=r["vendor"], inv=r["invoice_no"], date=r["date"], amount=r["amount"],
                                rcm_amount=rc.get("amount", ""), paid_month=rc.get("paid_month", ""), paid_amount=rc.get("paid_amount", ""),
                                self_inv=rc.get("self_inv", ""), zoho_doc=rc.get("zoho_doc", ""),
                                done=bool(rc.get("paid_month") and rc.get("paid_amount"))))
        return out

    def rcm_update(self, txn, fields):
        v = self.get_vouching(txn)
        if not v["data"].get("rcm", {}).get("applicable"): raise ValueError("This voucher is not marked as RCM.")
        rc = v["data"]["rcm"]
        for k in ("amount", "paid_month", "paid_amount", "self_inv", "zoho_doc"):
            if k in fields: rc[k] = str(fields[k]).strip()
        self.db.execute("UPDATE vouching SET data=?, updated_by=?, updated_at=? WHERE txn_id=?", (json.dumps(v["data"]), self.user["username"], now(), txn))
        self.db.commit(); self.log("RCM updated", txn)

    def advances(self):
        out = []; today = dt.date.today(); lim = int(self.setting("advance_days"))
        for r in self.db.execute("SELECT v.txn_id, v.nature, v.data, d.vendor, d.invoice_no, d.date, d.amount FROM vouching v JOIN docs d ON d.txn_id=v.txn_id"):
            x = json.loads(r["data"] or "{}"); a = x.get("adv") or {}
            if (r["nature"] or "").lower().startswith("advance") or (x.get("app") or {}).get("advance"):
                adj = num(a.get("adjusted_amount")); d0 = pdate(r["date"]); out_amt = round(r["amount"] - adj, 2)
                age = (today - d0).days if d0 else None
                out.append(dict(txn=r["txn_id"], vendor=r["vendor"], inv=r["invoice_no"], date=r["date"], amount=r["amount"], adjusted=adj,
                                outstanding=out_amt, adjusted_on=a.get("adjusted_on", ""), age=age,
                                bucket=("-" if out_amt <= 0.5 or age is None else "0-30" if age <= 30 else "31-60" if age <= 60 else "61-90" if age <= 90 else "Above 90"),
                                over=bool(out_amt > 0.5 and age is not None and age > lim)))
        return out

    # ---- evidence (photos / PDFs kept with the voucher)
    def ev_dir(self, txn):
        if not re.fullmatch(r"[A-Za-z0-9_-]{1,40}", str(txn)): raise ValueError("Bad voucher id.")
        p = os.path.join(self.folder, "Evidence", str(txn)); os.makedirs(p, exist_ok=True); return p

    def ev_list(self, txn):
        p = self.ev_dir(txn); out = []
        for n in sorted(os.listdir(p)):
            tag, _, orig = n.partition("__")
            out.append({"file": n, "tag": tag if orig else "Other", "name": orig or n, "size": os.path.getsize(os.path.join(p, n))})
        return out

    def ev_save(self, txn, tag, name, content):
        ext = os.path.splitext(name)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".pdf", ".gif", ".webp", ".xlsx", ".csv"): raise ValueError("Only photos, PDF, Excel and CSV files can be attached.")
        if len(content) > 25 * 1024 * 1024: raise ValueError("File is larger than 25 MB.")
        tag = re.sub(r"[^A-Za-z0-9 ]", "", tag or "Other").strip()[:30] or "Other"
        base = re.sub(r"[^A-Za-z0-9 ._-]", "_", os.path.basename(name))[:80]
        fn = "%s__%s" % (tag, base); p = os.path.join(self.ev_dir(txn), fn); k = 1
        while os.path.exists(p): fn = "%s__%d_%s" % (tag, k, base); p = os.path.join(self.ev_dir(txn), fn); k += 1
        open(p, "wb").write(content); self.log("evidence added", "%s %s" % (txn, fn)); return fn

    def ev_path(self, txn, fn):
        p = os.path.join(self.ev_dir(txn), os.path.basename(fn))
        if not os.path.isfile(p): raise ValueError("File not found.")
        return p

    def ev_delete(self, txn, fn):
        os.remove(self.ev_path(txn, fn)); self.log("evidence deleted", "%s %s" % (txn, fn))

    # ---- manpower data
    def get_mp(self, txn):
        r = self.db.execute("SELECT data FROM manpower WHERE txn_id=?", (txn,)).fetchone(); return json.loads(r["data"]) if r else {}

    def save_mp(self, txn, data):
        if self.user["role"] == "Assistant":
            old = self.db.execute("SELECT status FROM vouching WHERE txn_id=?", (txn,)).fetchone()
            if old and old["status"] == "Completed": raise PermissionError("Completed vouching can be changed only by Auditor / Super Admin.")
        self.db.execute("INSERT OR REPLACE INTO manpower VALUES(?,?,?,?)", (txn, json.dumps(data), self.user["username"], now()))
        self.db.commit(); self.log("manpower saved", txn)

    def coverage_month(self):
        r = self.db.execute("""SELECT SUBSTR(d.date,1,7) m, COUNT(*) n, SUM(CASE WHEN v.status='Completed' THEN 1 ELSE 0 END) done,
            SUM(CASE WHEN v.status='Pending documents' THEN 1 ELSE 0 END) pend, SUM(d.amount) amt
            FROM docs d LEFT JOIN vouching v ON v.txn_id=d.txn_id GROUP BY m ORDER BY m""").fetchall()
        return [dict(x) for x in r]

    # ---- analytics used by reports
    def coverage(self):
        r = self.db.execute("""SELECT d.doc_type t, COUNT(*) n, SUM(CASE WHEN v.status='Completed' THEN 1 ELSE 0 END) done,
            SUM(CASE WHEN v.status='Pending documents' THEN 1 ELSE 0 END) pend, SUM(d.amount) amt,
            SUM(CASE WHEN v.status='Completed' THEN d.amount ELSE 0 END) damt
            FROM docs d LEFT JOIN vouching v ON v.txn_id=d.txn_id GROUP BY d.doc_type""").fetchall()
        return [dict(x) for x in r]

    def exceptions(self):
        out = []
        for r in self.db.execute("SELECT v.*, d.vendor, d.invoice_no, d.date ddate, d.amount FROM vouching v JOIN docs d ON d.txn_id=v.txn_id"):
            data = json.loads(r["data"] or "{}")
            for key, val in (data.get("checks") or {}).items():
                if val.get("status") == "Issue" and key in OBS:
                    c = OBS[key]
                    out.append(dict(txn=r["txn_id"], vendor=r["vendor"], inv=r["invoice_no"], date=r["ddate"], amount=r["amount"],
                        check=next(l for k, g, l, w in CHECKS if k == key), remark=val.get("remark", ""),
                        condition=c[0], criteria=c[1], cause=c[2], effect=c[3], rec=c[4]))
        return out

    def duplicates(self):
        out, seen = [], {}
        for r in self.db.execute("SELECT * FROM docs WHERE doc_type IN ('Bill','Expense') ORDER BY date"):
            k1 = (r["vendor"], norm_inv(r["invoice_no"]))
            k2 = (r["vendor"], r["amount"], r["date"])
            for k, why in ((k1, "Same vendor and invoice number"), (k2, "Same vendor, amount and date")):
                if k[1] in ("", None): continue
                if k in seen:
                    o = seen[k]; out.append(dict(a=o["txn_id"], b=r["txn_id"], vendor=r["vendor"], inv_a=o["invoice_no"], inv_b=r["invoice_no"],
                        amount=r["amount"], date_a=o["date"], date_b=r["date"], why=why))
                else: seen[k] = r
        return out

    def split_invoices(self):
        days = int(self.setting("split_days")); thr = float(self.setting("split_threshold")); out = []
        rows = self.db.execute("SELECT * FROM docs WHERE doc_type='Bill' AND amount<? ORDER BY vendor,date", (thr,)).fetchall()
        by = {}
        for r in rows: by.setdefault(r["vendor"], []).append(r)
        for v, lst in by.items():
            for i, a in enumerate(lst):
                da = pdate(a["date"]); grp = [a]
                for b in lst[i + 1:]:
                    db_ = pdate(b["date"])
                    if da and db_ and 0 <= (db_ - da).days <= days: grp.append(b)
                tot = sum(x["amount"] for x in grp)
                if len(grp) > 1 and tot >= thr:
                    out.append(dict(vendor=v, n=len(grp), total=tot, docs=", ".join(x["invoice_no"] or x["txn_id"] for x in grp), first=a["date"]))
                    break
        return out

    def timing(self):
        """ITC 180-day and MSME payment-time tests from payment dates found in the GL."""
        itc = int(self.setting("itc_days")); out = []
        for r in self.db.execute("SELECT * FROM docs WHERE doc_type='Bill'"):
            bd = pdate(r["date"]); lp = pdate(r["last_pay"]); ven = self.vendor(r["vendor"])
            today = dt.date.today()
            if r["amount"] <= 0 or not bd: continue
            unpaid = round(r["amount"] - r["paid"] - r["tds"], 2)
            full_paid = unpaid <= 1
            age = ((lp if full_paid and lp else today) - bd).days
            if age > itc and r["tax"] > 0:
                out.append(dict(test="ITC 180 days", txn=r["txn_id"], vendor=r["vendor"], inv=r["invoice_no"], date=r["date"], amount=r["amount"],
                    days=age, note=("Paid after %d days" % age) if full_paid else "Unpaid after %d days" % age, tax=r["tax"]))
            if ven.get("msme") == "Yes":
                lim = 45 if not ven.get("terms") else min(45, ven["terms"])
                if age > lim:
                    out.append(dict(test="MSME %d days" % lim, txn=r["txn_id"], vendor=r["vendor"], inv=r["invoice_no"], date=r["date"], amount=r["amount"],
                        days=age, note="Payment overdue beyond %d days" % lim, tax=r["tax"]))
        return out

    def po_after_invoice(self):
        out = []
        for r in self.db.execute("SELECT v.*, d.vendor, d.invoice_no, d.date ddate FROM vouching v JOIN docs d ON d.txn_id=v.txn_id"):
            x = json.loads(r["data"] or "{}"); inv = pdate(r["ddate"]); po = pdate(x.get("po_date")); ap = pdate(x.get("po_appr_date"))
            if inv and po and po > inv: out.append((r["txn_id"], r["vendor"], r["invoice_no"], r["ddate"], x.get("po_no", ""), x.get("po_date"), "PO dated after invoice"))
            if inv and ap and ap > inv: out.append((r["txn_id"], r["vendor"], r["invoice_no"], r["ddate"], x.get("po_no", ""), x.get("po_appr_date"), "PO approved after invoice"))
        return out

    def missing_numbers(self, pattern, lo, hi):
        """Find gaps in a numeric series. pattern is a regex applied to invoice_no or txn_id with one number group."""
        rx = re.compile(pattern); have = set()
        for r in self.db.execute("SELECT invoice_no, txn_id FROM docs"):
            for s in (r["invoice_no"], r["txn_id"]):
                m = rx.search(str(s or ""))
                if m:
                    try: have.add(int(m.group(1)))
                    except (ValueError, IndexError): pass
        return [n for n in range(lo, hi + 1) if n not in have], len(have)

    def rate_vs_last(self):
        out = []; tol = float(self.setting("rate_dev_pct"))
        by = {}
        for r in self.db.execute("SELECT v.txn_id,v.data,d.vendor,d.invoice_no,d.date FROM vouching v JOIN docs d ON d.txn_id=v.txn_id ORDER BY d.date"):
            x = json.loads(r["data"] or "{}"); mt = x.get("match") or {}; item = (mt.get("item_name") or x.get("item_name") or "").strip().lower(); rate = num(mt.get("item_rate") or x.get("item_rate"))
            if item and rate:
                last = by.get((r["vendor"], item))
                if last and abs(rate - last[0]) * 100 / last[0] > tol:
                    out.append(dict(vendor=r["vendor"], item=item, inv=r["invoice_no"], rate=rate, last=last[0], last_inv=last[1], pct=round((rate - last[0]) * 100 / last[0], 1)))
                by[(r["vendor"], item)] = (rate, r["invoice_no"])
        return out

# ---------------------------------------------------------------- Excel (locked) export
def _style_sheet(ws, header_row=1, widths=None):
    from openpyxl.styles import Font, PatternFill, Alignment
    for c in ws[header_row]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="0E6E86")
        c.alignment = Alignment(wrap_text=True, vertical="top")
    ws.freeze_panes = ws.cell(row=header_row + 1, column=1)
    for i, col in enumerate(ws.columns, 1):
        w = max((len(str(c.value)) if c.value is not None else 0) for c in col)
        ws.column_dimensions[col[0].column_letter].width = min(max(12, w + 2), 60)
    for row in ws.iter_rows(min_row=header_row + 1):
        for c in row: c.alignment = Alignment(wrap_text=True, vertical="top")

def write_locked_workbook(path, sheets, title="", password=None):
    """sheets: list of (name, header list, rows). With a password: sheets protected and file encrypted. Without: plain workbook."""
    from openpyxl import Workbook
    wb = Workbook(); wb.remove(wb.active)
    for name, head, rows in sheets:
        ws = wb.create_sheet(name[:31]); ws.append(head)
        for r in rows: ws.append(list(r))
        if not rows: ws.append(["No items found"] + [""] * (len(head) - 1))
        _style_sheet(ws)
        if password:
            ws.protection.sheet = True; ws.protection.password = password
            ws.protection.formatColumns = False; ws.protection.formatRows = False
    if password: wb.security.lockStructure = True
    buf = io.BytesIO(); wb.save(buf); buf.seek(0)
    if not password:
        open(path, "wb").write(buf.getvalue()); return path
    out = io.BytesIO()
    from msoffcrypto.format.ooxml import OOXMLFile
    of = OOXMLFile(buf); of.encrypt(password, out)
    open(path, "wb").write(out.getvalue()); return path

REPORTS = [
 ("coverage", "Coverage: posted vs vouched vs pending"),
 ("exceptions", "Exceptions (condition, criteria, cause, effect, recommendation)"),
 ("duplicates", "Possible duplicate invoices"),
 ("split", "Possible split invoices"),
 ("timing", "ITC 180 days and MSME payment timing"),
 ("po_after", "PO dated / approved after invoice"),
 ("rate", "Rate vs last purchase"),
 ("followups", "Open follow-ups (RCM, credit notes, RGP, department queries)"),
 ("pending", "Pending documents list"),
]

def build_report(co, keys, outfolder, extra=None, password=None):
    sheets = []
    for k in keys:
        if k == "coverage":
            rows = [(r["t"], r["n"], r["done"], r["pend"], r["n"] - r["done"] - r["pend"], round(r["amt"] or 0, 2), round(r["damt"] or 0, 2)) for r in co.coverage()]
            tot = ["Total"] + [sum(x[i] for x in rows) for i in range(1, 7)] if rows else []
            if rows: rows.append(tuple(tot))
            sheets.append(("Coverage", ["Document type", "Posted", "Vouched", "Pending (documents not received)", "Not yet vouched", "Posted value", "Vouched value"], rows))
        elif k == "exceptions":
            sheets.append(("Exceptions", ["Zoho ID", "Vendor", "Invoice no.", "Date", "Amount", "Check", "Condition", "Criteria", "Cause", "Effect", "Recommendation", "Assistant remark", "Auditee response"],
                [(e["txn"], e["vendor"], e["inv"], e["date"], e["amount"], e["check"], e["condition"], e["criteria"], e["cause"], e["effect"], e["rec"], e["remark"], "") for e in co.exceptions()]))
        elif k == "duplicates":
            sheets.append(("Duplicates", ["Vendor", "Document A", "Invoice A", "Date A", "Document B", "Invoice B", "Date B", "Amount", "Why flagged"],
                [(d["vendor"], d["a"], d["inv_a"], d["date_a"], d["b"], d["inv_b"], d["date_b"], d["amount"], d["why"]) for d in co.duplicates()]))
        elif k == "split":
            sheets.append(("Split invoices", ["Vendor", "Invoices", "Combined value", "Number", "First date"],
                [(s["vendor"], s["docs"], s["total"], s["n"], s["first"]) for s in co.split_invoices()]))
        elif k == "timing":
            sheets.append(("ITC and MSME timing", ["Test", "Zoho ID", "Vendor", "Invoice no.", "Date", "Amount", "GST in bill", "Days", "Note"],
                [(t["test"], t["txn"], t["vendor"], t["inv"], t["date"], t["amount"], t["tax"], t["days"], t["note"]) for t in co.timing()]))
        elif k == "po_after":
            sheets.append(("PO date", ["Zoho ID", "Vendor", "Invoice no.", "Invoice date", "PO no.", "PO date", "Finding"], co.po_after_invoice()))
        elif k == "rate":
            sheets.append(("Rate vs last", ["Vendor", "Item", "Invoice no.", "Rate", "Last rate", "Last invoice", "Change %"],
                [(r["vendor"], r["item"], r["inv"], r["rate"], r["last"], r["last_inv"], r["pct"]) for r in co.rate_vs_last()]))
        elif k == "followups":
            sheets.append(("Follow-ups", ["Zoho ID", "Vendor", "Invoice no.", "Type", "Detail", "Follow up on", "Status"],
                [(f["txn_id"], f["vendor"], f["invoice_no"], f["kind"], f["detail"], f["due"], f["status"]) for f in co.followups()]))
        elif k == "pending":
            sheets.append(("Pending documents", ["Zoho ID", "Vendor", "Invoice no.", "Date", "Amount"],
                [(r["txn_id"], r["vendor"], r["invoice_no"], r["date"], r["amount"]) for r in co.search("", True, 100000) if r["vstatus"] == "Pending documents"]))
        elif k == "missing" and extra:
            gaps, found = co.missing_numbers(extra["pattern"], extra["lo"], extra["hi"])
            sheets.append(("Missing numbers", ["Series", "Range", "Found", "Missing number"], [(extra["pattern"], "%d-%d" % (extra["lo"], extra["hi"]), found, g) for g in gaps]))
    if not sheets: raise ValueError("Select at least one report.")
    fn = os.path.join(outfolder, "Report_%s_%s.xlsx" % (co.profile["name"].replace(" ", "_"), dt.datetime.now().strftime("%Y%m%d_%H%M%S")))
    os.makedirs(outfolder, exist_ok=True)
    write_locked_workbook(fn, sheets, password=password); co.log("report", fn); return fn
