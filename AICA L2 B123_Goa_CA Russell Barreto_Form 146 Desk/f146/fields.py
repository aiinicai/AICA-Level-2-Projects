"""fields.py - the Form 146 items the CA or staff key in, in portal order (items 17 to 34).
Items 1 to 16 come from the client and remittee masters; the verification block from the CA profile.
kind: text | long | num | money | date | yesno | combo
"""

SECTIONS = [
    ("Remittance (items 17 to 26)", [
        ("17", "Country to which remittance is made", "remittance.country", "combo"),
        ("18", "Currency", "remittance.currency", "combo"),
        ("19a", "Amount payable, foreign currency", "remittance.amount_foreign", "num"),
        ("19b", "Amount payable, Rs", "remittance.amount_inr", "money"),
        ("20a", "Bank IFSC", "remittance.bank.ifsc", "text"),
        ("20b", "Bank name", "remittance.bank.name", "text"),
        ("20c", "Branch", "remittance.bank.branch", "text"),
        ("20d", "BSR code", "remittance.bank.bsr", "text"),
        ("21a", "Bank and authorised dealer the same?", "remittance.authorised_dealer.same_as_bank", "yesno"),
        ("21b", "Authorised dealer name", "remittance.authorised_dealer.name", "text"),
        ("21c", "ITDREIN", "remittance.authorised_dealer.itdrein", "text"),
        ("22", "Proposed date of remittance", "remittance.proposed_date", "date"),
        ("23", "Nature of remittance", "remittance.nature", "combo"),
        ("24", "RBI purpose code (group)", "remittance.purpose_code", "combo"),
        ("25", "RBI purpose sub-code", "remittance.sub_code", "combo"),
        ("26", "Tax grossed up under section 393(10)?", "remittance.grossed_up", "yesno"),
    ]),
    ("Taxability under the Act (item 27)", [
        ("27a", "Chargeable to tax in India?", "taxability_act.chargeable", "yesno"),
        ("27b", "If not, reasons", "taxability_act.reasons", "long"),
        ("27c(i)", "Section", "taxability_act.section", "combo"),
        ("27c(ii)", "Income chargeable (Rs)", "taxability_act.taxable_income", "money"),
        ("27c(iii)", "Tax liability (Rs)", "taxability_act.tax_liability", "money"),
        ("27c(iv)", "Basis of determining income and tax", "taxability_act.basis", "long"),
        ("27c(v)", "Rate (%)", "taxability_act.rate", "num"),
    ]),
    ("Relief under DTAA (item 28)", [
        ("28", "Relief claimed under DTAA?", "dtaa_relief.claimed", "yesno"),
        ("28a", "TRC obtained?", "dtaa_relief.trc_obtained", "yesno"),
        ("28b", "TRC number", "dtaa_relief.trc_number", "text"),
        ("28c", "Relevant DTAA", "dtaa_relief.dtaa", "combo"),
        ("28d", "Article", "dtaa_relief.article", "combo"),
        ("28e", "Nature of payment as per DTAA", "dtaa_relief.nature", "combo"),
        ("28f", "Taxable income as per DTAA (Rs)", "dtaa_relief.taxable_income", "money"),
        ("28g", "Tax liability as per DTAA (Rs)", "dtaa_relief.tax_liability", "money"),
    ]),
    ("Taxability under the DTAA (item 29)", [
        ("29A", "A. Royalty, FTS, interest, dividend: taxable?", "dtaa.A.taxable", "yesno"),
        ("29A(i)", "Article", "dtaa.A.article", "combo"),
        ("29A(ii)", "Amount taxable in India (Rs)", "dtaa.A.amount", "money"),
        ("29A(iii)", "Rate (%)", "dtaa.A.rate", "num"),
        ("29A(b)", "Reasons if not taxable", "dtaa.A.reasons", "long"),
        ("29B", "B. Business income: taxable?", "dtaa.B.taxable", "yesno"),
        ("29B(i)", "Article", "dtaa.B.article", "combo"),
        ("29B(ii)", "Amount taxable in India (Rs)", "dtaa.B.amount", "money"),
        ("29B(iii)", "Rate (%)", "dtaa.B.rate", "num"),
        ("29B(b)", "Reasons if not taxable", "dtaa.B.reasons", "long"),
        ("29C", "C. Capital gains: taxable?", "dtaa.C.taxable", "yesno"),
        ("29C(i)", "Article", "dtaa.C.article", "combo"),
        ("29C(ii)", "Long-term capital gains (Rs)", "dtaa.C.ltcg", "money"),
        ("29C(iii)", "Short-term capital gains (Rs)", "dtaa.C.stcg", "money"),
        ("29C(iv)", "Rate (%)", "dtaa.C.rate", "num"),
        ("29C(v)", "Date of sale", "dtaa.C.cg_details.date_of_sale", "date"),
        ("29C(vi)", "Total sale consideration (Rs)", "dtaa.C.cg_details.total_consideration", "money"),
        ("29C(vii)", "Full value of consideration (s.78/79) (Rs)", "dtaa.C.cg_details.full_value_consideration", "money"),
        ("29C(viii)", "Date of acquisition", "dtaa.C.cg_details.date_of_acquisition", "date"),
        ("29C(b)", "Reasons if not taxable", "dtaa.C.reasons", "long"),
        ("29D", "D. Other remittance: nature", "dtaa.D.nature", "combo"),
        ("29D(a)", "Taxable?", "dtaa.D.taxable", "yesno"),
        ("29D(i)", "Article", "dtaa.D.article", "combo"),
        ("29D(ii)", "Amount taxable in India (Rs)", "dtaa.D.amount", "money"),
        ("29D(iii)", "Rate (%)", "dtaa.D.rate", "num"),
        ("29D(c)", "Reasons if not taxable", "dtaa.D.reasons", "long"),
    ]),
    ("Tax deducted at source (items 30 to 34)", [
        ("30", "TDS amount (Rs)", "tds.amount", "money"),
        ("31", "Tax deducted as per the Act?", "tds.deducted_per_act", "yesno"),
        ("32", "Rate of TDS (%)", "tds.rate", "num"),
        ("33a", "Remittance after TDS, foreign currency", "tds.net_foreign", "num"),
        ("33b", "Remittance after TDS, Rs", "tds.net_inr", "money"),
        ("34", "Date of deduction", "tds.date", "date"),
    ]),
    ("Office use (not filed)", [
        ("", "Remittance against (for UDIN and billing)", "against", "against"),
        ("", "Certificate date", "cert_date", "date"),
        ("", "UDIN", "udin", "text"),
        ("", "Notes", "notes", "long"),
    ]),
]

CLIENT_FORM = [
    ("code", "Client code"), ("name", "1. Name"), ("address", "2. Address"), ("pan", "3. PAN"),
    ("status", "4. Status"), ("residential_status", "5. Residential status"), ("tan", "6. TAN"),
    ("email", "7. Email"), ("phone", "8. Contact number"),
    ("bank_ifsc", "Default bank IFSC"), ("bank_name", "Default bank name"), ("bank_branch", "Default branch"),
    ("bank_bsr", "Default BSR code"), ("ad_same", "Bank and AD same? (Yes/No)"), ("ad_name", "AD name"),
    ("itdrein", "ITDREIN"), ("portal_login", "e-filing login id (PAN)"), ("notes", "Notes"),
]
REMITTEE_FORM = [
    ("name", "9. Name"), ("pan", "10. PAN, if any"), ("tin", "11. TIN in country of residence"),
    ("country", "12. Country of residence"), ("address", "13. Complete address"),
    ("principal_place_of_business", "14. Principal place of business"), ("email", "15. Email"),
    ("phone", "16. Contact number"), ("trc_no", "TRC number"), ("trc_date", "TRC date"),
    ("trc_from", "TRC valid from"), ("trc_to", "TRC valid to"), ("form41_no", "Form 41 number"),
    ("form41_date", "Form 41 date"), ("dtaa", "Relevant DTAA"), ("notes", "Notes"),
]
# v2: remittee fields keyed as dates (shown dd/mm/yyyy, stored yyyy-mm-dd)
REMITTEE_DATES = ("trc_date", "trc_from", "trc_to", "form41_date")
CA_FORM = [
    ("name", "Name"), ("pan", "PAN"), ("mrn", "Membership number"), ("firm", "Firm"), ("frn", "FRN"),
    ("address", "Address"), ("place", "Place"), ("portal_login", "e-filing login id (ARCA...)"),
    ("download_root", "Filing folders location"),
]
# v2: the CA address as the portal's boxes. The codes come from the PIN list (Look up PIN in Settings).
CA_ADDRESS_FORM = [
    ("addr_line1", "Flat / Door / Building"), ("addr_line2", "Road / Street / Block"), ("pin", "PIN code"),
    ("post_office", "Post office"), ("post_office_cd", "Post office code"), ("locality", "Area / Locality"),
    ("locality_cd", "Locality code"), ("district", "District"), ("district_cd", "District code"),
    ("state", "State"), ("state_cd", "State code"),
]


def get(d, path):
    cur = d
    for p in path.split("."):
        if not isinstance(cur, dict):
            return ""
        cur = cur.get(p, "")
    return "" if cur is None else cur


def put(d, path, value):
    parts = path.split(".")
    cur = d
    for p in parts[:-1]:
        cur = cur.setdefault(p, {})
    cur[parts[-1]] = value
