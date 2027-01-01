"""Built-in reply library: GST and income tax grounds, and the Word draft built from them.

Text in [square brackets] is a fact only you know; it is highlighted yellow in the draft.
Law checked up to 31 December 2026. Verify every provision and decision before filing."""
import re
from datetime import date

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_COLOR_INDEX
from docx.shared import Cm, Pt

FIRM = "Sharma A K & Associates, Chartered Accountants"


def ground(title, law, submissions, documents, table=()):
    return dict(title=title, law=law, submissions=submissions, documents=documents, table=table)


# ------------------------------------------------------------ GST
def itc_mismatch(year):
    law = [
        "Section 16(2) of the CGST Act, 2017 allows input tax credit where the registered person holds a tax invoice or "
        "debit note, has received the goods or services, the tax charged has been paid to the Government (clause (c)) "
        "and the return under section 39 has been furnished.",
        "Section 155 places on the person claiming the credit the burden of proving eligibility.",
        "The Supreme Court, by its order dated 24 July 2026 in the Bhandari Scrap Traders batch, has upheld the "
        "constitutional validity of section 16(2)(c). The Noticee therefore relies on proof that the conditions of "
        "section 16(2) are in fact satisfied.",
    ]
    submissions = [
        "A difference between FORM GSTR-3B and the auto-generated statement does not by itself establish that the "
        "credit is ineligible. The invoice-wise reconciliation below explains the difference.",
        "The difference arises from: [timing difference / supplier reported in a later period / wrong GSTIN quoted by "
        "supplier / import or reverse charge credit not shown in the statement / clerical error].",
        "For each invoice the Noticee holds the tax invoice, proof of receipt of goods or services, and proof of "
        "payment of value and tax to the supplier through banking channels.",
    ]
    if year in (2017, 2018):
        law.append("CBIC Circular No. 183/15/2022-GST dated 27.12.2022 prescribes the procedure for differences between "
                   "GSTR-3B and GSTR-2A for FY 2017-18 and 2018-19, on a certificate of the supplier or of the "
                   "supplier's Chartered Accountant or Cost Accountant.")
        submissions.append("The certificates required by Circular 183/15/2022-GST are enclosed for [supplier names].")
    elif year in (2019, 2020, 2021):
        law.append("CBIC Circular No. 193/05/2023-GST dated 17.07.2023 extends the procedure of Circular "
                   "183/15/2022-GST to 01.04.2019 - 31.12.2021, subject to the limit under rule 36(4) then in force.")
        submissions.append("The certificates contemplated by the Circulars are enclosed, and the credit claimed is "
                           "within the rule 36(4) limit of the relevant period: [working].")
    else:
        law.append("From 01.01.2022, section 16(2)(aa) also requires the invoice to be furnished by the supplier in "
                   "GSTR-1 / IFF and communicated to the recipient in GSTR-2B.")
        submissions.append("The invoices appear in GSTR-2B of [months], as shown in the reconciliation. "
                           "[Credit not appearing in GSTR-2B, if any: amount and reversal / re-availment status.]")
    submissions.append("The supplier has discharged the tax, as seen from [GSTR-3B filing status / supplier "
                       "confirmation / certificate]. If the department holds that any supplier has not paid, we request "
                       "the supplier-wise particulars and that recovery be pursued against that supplier; any credit "
                       "reversed under rule 37A will be re-availed when the supplier pays.")
    return ground("Input tax credit: difference between GSTR-3B and GSTR-2B / 2A", law, submissions,
                  ["GSTR-3B and GSTR-2A / 2B for the period", "Invoice-wise ITC reconciliation", "Tax invoices and "
                   "purchase register", "Bank statements showing payment", "Supplier / CA certificates"],
                  ("Supplier GSTIN", "Invoice no. and date", "ITC claimed", "Appearing in 2B/2A", "Explanation"))


def gstr1_3b(year):
    return ground(
        "Outward liability: difference between GSTR-1 and GSTR-3B",
        ["Section 37 governs the statement of outward supplies and section 37(3) permits rectification of errors in a "
         "later period within the time allowed. Section 39 governs the return and payment of tax.",
         "Under section 75(12) self-assessed tax, which includes tax on supplies declared in GSTR-1 but not paid "
         "through GSTR-3B, may be recovered; rule 88C provides an opportunity to explain such a difference "
         "(FORM GST DRC-01B)."],
        ["The difference does not represent unpaid tax. It is explained month-wise below.",
         "The causes are: [supplies reported in GSTR-1 of one month and paid in GSTR-3B of another / credit notes / "
         "amendments / advances already taxed / duplicate or wrong entry in GSTR-1, since amended].",
         "Where tax on a supply was paid in a later month, the liability stands discharged; only interest, if any, "
         "for the period of delay can arise: [working / DRC-03 ARN]."],
        ["Month-wise GSTR-1, GSTR-3B and books reconciliation", "Credit notes and amendment entries",
         "Sales register", "DRC-03, if any amount is paid"],
        ("Month", "Tax as per GSTR-1", "Tax paid in GSTR-3B", "Difference", "Explanation"))


def rcm(year):
    return ground(
        "Tax payable under reverse charge",
        ["Reverse charge applies only to supplies notified under section 9(3) (and the classes notified under section "
         "9(4)). The liability is to be discharged in cash and, where otherwise eligible, the same tax is available "
         "as input tax credit.",
         "Section 31(3)(f) requires a self-invoice for supplies from unregistered persons. CBIC Circular "
         "No. 211/5/2024-GST dated 26.06.2024 clarifies that for such supplies the time limit under section 16(4) "
         "runs from the financial year in which the self-invoice is issued."],
        ["The expense heads picked up in the notice include items that are not notified for reverse charge: "
         "[ledger and nature of each].",
         "Tax on the notified supplies has been paid in cash through GSTR-3B of [months]: [amounts].",
         "Without prejudice, any tax found payable is available as credit to the Noticee, so the position is largely "
         "revenue neutral and shows no intent to evade."],
        ["Expense ledgers with head-wise analysis", "Self-invoices and payment vouchers", "GSTR-3B Table 3.1(d)",
         "Electronic cash ledger"],
        ("Expense head", "Amount", "Notified for RCM?", "Tax paid", "Month of payment"))


def eway(year):
    return ground(
        "Difference between e-way bill data and returns",
        ["Section 68 and rule 138 require an e-way bill for movement of goods. Movement is not always a supply under "
         "section 7, and tax is payable on supply."],
        ["E-way bill value includes movements that are not taxable supplies in the period: [cancelled e-way bills / "
         "sales returns / job work and delivery challans / branch transfers within the same GSTIN / bill-to "
         "ship-to / rejected goods / timing differences at month end].",
         "After these adjustments the turnover agrees with GSTR-1 and GSTR-3B. A demand cannot be raised on the "
         "e-way bill figure alone without identifying an actual supply on which tax was not paid."],
        ["E-way bill report", "Reconciliation with invoices", "Delivery challans, cancellation and return records"],
        ("E-way bill no.", "Value", "Nature of movement", "Invoice / challan", "Reported in"))


def blocked(year):
    return ground(
        "Eligibility of credit under section 17(5)",
        ["Section 17(5) is a list of specified restrictions. Credit on inward supplies used in the course or "
         "furtherance of business is otherwise allowed under section 16(1), and several clauses of section 17(5) "
         "contain their own exceptions."],
        ["The items questioned do not fall within the restriction, or fall within its exception: [item, clause "
         "relied upon by the department, business use and the exception].",
         "Credit, if any, that is restricted was [not availed / already reversed in GSTR-3B of ... ]."],
        ["Invoices and ledger extracts", "Note on business use with photographs or contracts", "GSTR-3B Table 4"],
        ("Invoice", "Nature of supply", "ITC", "Clause cited", "Why eligible"))


def supplier_cancelled(year):
    base = itc_mismatch(year)
    return ground(
        "Credit from a supplier whose registration is cancelled or who has not filed",
        base["law"],
        ["The supplier was registered on the date of each invoice; the cancellation is dated [date] with effect from "
         "[date]. A later or retrospective cancellation does not by itself show that the supply did not take place.",
         "The supply is genuine: goods or services were received and used in business, and value with tax was paid "
         "through banking channels. The evidence listed below is enclosed.",
         "As to payment of tax by the supplier under section 16(2)(c): [GSTR-3B filing status for the month / "
         "supplier or CA certificate / DRC-03].",
         "If the department relies on a statement or report about the supplier, we request a copy of it and, where a "
         "person's statement is relied upon, an opportunity to cross-examine before it is used against the Noticee."],
        ["Supplier registration status on the invoice date", "Tax invoices, e-way bills and transport documents",
         "Goods receipt and stock records", "Bank proof of payment"], base["table"])


def time_barred(year):
    law = ["Section 16(4) bars credit taken after 30 November following the financial year (or the date of the annual "
           "return, if earlier); before FY 2021-22 the date was that of the September return."]
    submissions = ["The date of availment of each invoice in question is shown below: [working]."]
    if year in (2017, 2018, 2019, 2020):
        law.append("Section 16(5), inserted by the Finance (No. 2) Act, 2024 with effect from 01.07.2017, allows credit "
                   "for FY 2017-18 to 2020-21 taken in any return under section 39 filed up to 30.11.2021, "
                   "notwithstanding section 16(4).")
        submissions.append("The credit was taken in GSTR-3B filed on [date], not later than 30.11.2021. It is therefore "
                           "allowable under section 16(5) and the demand on this point does not survive.")
    else:
        submissions.append("The credit was taken within the time allowed: GSTR-3B for [month] filed on [date]. "
                           "[For reverse charge from unregistered persons, state the self-invoice date.]")
    return ground("Time limit for availing credit", law, submissions,
                  ["GSTR-3B acknowledgements", "Purchase register", "Invoices"],
                  ("Invoice and date", "ITC", "GSTR-3B month", "Date filed", "Within time?"))


def turnover(year):
    return ground(
        "Difference between returns and financial statements / Form 26AS",
        ["Tax under section 9 is levied on supplies. A figure in the financial statements or Form 26AS is not by "
         "itself a taxable supply. Sections 35 and 44 govern accounts and the annual return."],
        ["The difference consists of: [non-GST and Schedule III items / exempt supplies / interest and dividend / "
         "sale of securities / supplies of other GSTINs of the same PAN / unbilled revenue and advances / taxed in "
         "another year / discounts and credit notes].",
         "No specific supply has been identified on which tax was chargeable and not paid. The reconciliation below "
         "agrees the two figures."],
        ["Audited financial statements and tax audit report", "GSTR-9 and GSTR-9C", "Turnover reconciliation",
         "Form 26AS"],
        ("Particulars", "Amount", "Taxable?", "Where reported", "Remarks"))


def interest_fee(year):
    return ground(
        "Interest and late fee",
        ["Proviso to section 50(1): interest on tax declared in a belated return is on the portion paid by debit to "
         "the electronic cash ledger (subject to the exception in the proviso).",
         "Section 50(3) read with rule 88B: interest on input tax credit arises only where it is wrongly availed and "
         "utilised. Section 47 governs late fee."],
        ["The computation in the notice does not agree with the correct working: [days of delay, cash component, "
         "rate].",
         "In respect of credit, the balance in the electronic credit ledger did not fall below the disputed amount "
         "during [period]; it was therefore not utilised and no interest arises to that extent.",
         "Interest or late fee correctly payable, if any, [has been paid by DRC-03, ARN ... / will be paid]."],
        ["Interest working", "Electronic cash and credit ledgers", "Return acknowledgements"],
        ("Month", "Due date", "Date paid", "Cash portion", "Interest"))


def general(year):
    return ground(
        "Reply on merits",
        ["The demand must rest on the facts of the transaction and the specific provision alleged to be contravened."],
        ["The facts are: [nature of business and of the transaction].",
         "The allegation is not correct because: [reasons, supported by records].",
         "The computation is not correct because: [figures]."],
        ["Reconciliation statement", "Invoices and ledger extracts"],
        ("Particulars", "As per notice", "As per records", "Difference", "Explanation"))


GST = {  # key: (name shown in the app, builder, issue name in the rules)
    "itc": ("ITC: GSTR-3B vs 2B / 2A", itc_mismatch, "ITC mismatch: GSTR-3B vs GSTR-2B/2A"),
    "gstr1": ("GSTR-1 vs GSTR-3B", gstr1_3b, "GSTR-1 vs GSTR-3B liability mismatch"),
    "rcm": ("Reverse charge", rcm, "Reverse charge (RCM)"),
    "eway": ("E-way bill difference", eway, "E-way bill vs returns"),
    "blocked": ("Blocked credit, section 17(5)", blocked, "Blocked or ineligible ITC"),
    "supplier": ("Cancelled / non-filing supplier", supplier_cancelled, "ITC from cancelled or non-filing suppliers"),
    "time": ("Time-barred credit, section 16(4)", time_barred, "Late reporting or time-barred ITC"),
    "turnover": ("Turnover vs books / 26AS", turnover, "Turnover difference with books or income tax records"),
    "interest": ("Interest or late fee", interest_fee, "Interest or late fee"),
    "general": ("Any other issue", general, "Manual review"),
}


def gst_preliminary(section, stage):
    """Objections common to any demand, taken without prejudice to the merits."""
    out = [
        "The Noticee denies all allegations not specifically admitted. These submissions are without prejudice to one "
        "another.",
        "Principles of natural justice: we request copies of every document and data relied upon. Under section 75(4) "
        "a personal hearing is to be granted where requested or where an adverse decision is contemplated.",
    ]
    if stage == "scn":
        out.append("Under section 75(7) the demand cannot exceed the amount in the notice, nor be confirmed on grounds "
                   "other than those stated in it.")
        out.append("Limitation: [confirm the date of issue and service against the time limit under section " + section +
                   "; delete if within time].")
    if section == "74":
        out.append("Section 74 requires fraud, wilful misstatement or suppression of facts to evade tax. The notice "
                   "must set out the specific act; a difference between returns already on record does not establish it.")
    return out


def gst_penalty(section):
    if section == "74":
        return ("Penalty under section 74 is not attracted, as fraud, wilful misstatement and suppression are absent. "
                "Without prejudice, the case can at the highest fall under section 73.")
    where = "section 74A" if section == "74A" else "section 73(9)"
    return (f"No penalty is payable as no tax is due. Without prejudice, penalty under {where} cannot exceed the "
            "statutory measure, and section 73 / 74A permits closure without penalty on payment of tax and interest "
            "within the prescribed time. In Hindustan Steel Ltd. v. State of Orissa (1972) 83 ITR 26 (SC) it was held "
            "that penalty is not ordinarily imposed for a technical or bona fide breach.")


# ------------------------------------------------------------ income tax (Income-tax Act, 1961)
IT = {
    "142(1)": ground(
        "Compliance with notice under section 142(1)",
        ["Section 142(1) empowers the Assessing Officer to call for a return, accounts, documents or information for "
         "the purpose of assessment."],
        ["The information and documents called for are furnished point-wise below, with an index of enclosures.",
         "Point 1: [query as worded in the notice] - Reply: [answer] - Enclosure [no.].",
         "Point 2: [query] - Reply: [answer] - Enclosure [no.].",
         "Where a document is not yet available, [name it, give the reason and the date by which it will be filed]."],
        ["Computation of income and return acknowledgement", "Financial statements and tax audit report",
         "Bank statements", "Ledgers and supporting evidence for each query"]),
    "143(2)": ground(
        "Response to scrutiny notice under section 143(2)",
        ["A notice under section 143(2) is to be served within three months from the end of the financial year in "
         "which the return was furnished. Faceless proceedings follow section 144B."],
        ["The return was filed on [date] declaring total income of Rs. [amount]; it is correct and complete.",
         "On service: [the notice was served within time / it was served on ... and is barred by limitation].",
         "On the reason for selection, [issue]: [explanation with figures].",
         "We request that a draft of any proposed addition be given with a show cause notice and an opportunity of "
         "hearing by video conference before it is made."],
        ["Return and computation", "Audited financial statements", "Evidence on each issue selected"]),
    "148": ground(
        "Objections and reply in reassessment proceedings",
        ["Section 148A requires an opportunity of being heard, with the information suggesting that income has escaped "
         "assessment, before a notice under section 148. Section 149 limits the time and section 151 requires "
         "approval of the specified authority.",
         "CIT v. Kelvinator of India Ltd. (2010) 320 ITR 561 (SC): a mere change of opinion does not justify "
         "reopening; there must be tangible material."],
        ["Please furnish the information relied upon, the order under section 148A(3) and the approval obtained, if "
         "not already provided.",
         "Limitation: [state the assessment year, date of notice and why it is within or outside section 149].",
         "On the information: [the income is already offered / the transaction is explained / it does not belong to "
         "the assessee], as shown by the enclosures.",
         "[If a return is filed in response: date and acknowledgement number.] These objections are without "
         "prejudice to the merits."],
        ["Original return and earlier assessment order", "Evidence for the transaction in question", "Bank statements"]),
    "156": ground(
        "Demand notice: rectification and stay of recovery",
        ["Section 156 demand is payable within the time under section 220(1). Section 154 permits rectification of a "
         "mistake apparent from the record. Appeal to the Commissioner (Appeals) lies within 30 days under sections "
         "246A and 249(2).",
         "Section 220(6) permits the Assessing Officer not to treat the assessee as in default while the appeal is "
         "pending. CBDT Office Memorandum dated 31.07.2017 refers to payment of 20% of the disputed demand; the "
         "officer's discretion is not confined to it."],
        ["The demand of Rs. [amount] is disputed because: [credit for TDS / advance tax not given / arithmetical "
         "error / addition disputed].",
         "[Rectification under section 154 is sought for ... ] [An appeal has been filed on ..., acknowledgement ...]",
         "We request that recovery be stayed till disposal, considering the prima facie merits, the balance of "
         "convenience and the financial hardship: [particulars]. [20% / amount] has been paid: [challan]."],
        ["Demand notice and order", "Challans and Form 26AS", "Appeal acknowledgement and grounds"]),
    "270A": ground(
        "Reply to penalty notice under sections 270A / 274",
        ["Section 270A levies penalty for under-reporting or misreporting of income; sub-section (6) excludes, among "
         "others, an amount for which the assessee offers a bona fide explanation and discloses all material facts. "
         "Section 274 requires an opportunity of being heard.",
         "CIT v. Reliance Petroproducts (P.) Ltd. (2010) 322 ITR 158 (SC): a claim that is not accepted is not by "
         "itself furnishing of inaccurate particulars (rendered under section 271(1)(c))."],
        ["The notice does not specify whether the charge is under-reporting or misreporting, and which limb of section "
         "270A(9) applies: [confirm from the notice; delete if it does].",
         "The explanation is bona fide and all material facts were disclosed: [explanation].",
         "No penalty is leviable and the proceedings may be dropped. [If an appeal is pending, keep in abeyance.] "
         "[Check eligibility for immunity under section 270AA and its time limit before filing.]"],
        ["Assessment order", "Disclosures made in the return and accounts", "Appeal acknowledgement, if any"]),
    "143(1)": ground(
        "Response to proposed adjustment / intimation under section 143(1)",
        ["Section 143(1)(a) permits only the specified adjustments, and only after intimating the assessee and "
         "considering the response received within 30 days. A debatable issue cannot be settled by adjustment."],
        ["We do not agree with the proposed adjustment of Rs. [amount] under [clause].",
         "[The figure in the return is supported by ... / it is already included under another head / the audit "
         "report item is a disclosure and not a disallowance].",
         "The issue requires examination of facts and is outside section 143(1)(a)."],
        ["Return, computation and tax audit report", "Evidence for the item adjusted"]),
    "139(9)": ground(
        "Response to defective return notice under section 139(9)",
        ["A defect may be rectified within 15 days of intimation, or such further time as the Assessing Officer "
         "allows; otherwise the return is treated as invalid."],
        ["The defect pointed out, [error code and description], has been [corrected and the return re-filed, "
         "acknowledgement ... / is not a defect because ...].",
         "Please treat the return as valid from the original date of filing."],
        ["Corrected return", "Financial statements"]),
    "245": ground(
        "Response to proposed adjustment of refund under section 245",
        ["Section 245 permits a refund to be set off against an outstanding demand only after written intimation to "
         "the assessee."],
        ["We disagree with the adjustment: the demand for assessment year [year] is [already paid, challan ... / "
         "stayed by order dated ... / under rectification / in appeal with 20% paid / not served].",
         "Please release the refund with interest."],
        ["Challans", "Stay or rectification papers", "Form 26AS"]),
    "other": ground(
        "Reply to notice",
        ["The reply is furnished within the time allowed, without prejudice to all rights under the Income-tax Act."],
        ["With reference to the notice: [facts and point-wise reply]."],
        ["Supporting documents"]),
}

IT_NAMES = {key: f"{key}: {value['title']}" if key != "other" else "Any other notice" for key, value in IT.items()}


def it_key(section):
    section = (section or "").upper().replace(" ", "")
    for prefix, key in (("148", "148"), ("142", "142(1)"), ("143(2)", "143(2)"), ("143(1)", "143(1)"),
                        ("139(9)", "139(9)"), ("156", "156"), ("270", "270A"), ("274", "270A"), ("245", "245")):
        if section.startswith(prefix):
            return key
    return "other"


def gst_keys(case):
    wanted = [p["issue"] for p in case.get("points") or []] + list(case.get("issues") or [])
    keys = [key for name in wanted for key, (_, _, issue) in GST.items() if issue == name]
    return list(dict.fromkeys(keys)) or ["general"]


# ------------------------------------------------------------ reading the questions out of a notice
NUMBERED = (r"(?i)^(?:(?:point|issue|query|question|discrepancy)\s*(?:no\.?\s*)?\d{1,2}\s*[:.\-)]"
            r"|\d{1,2}\s*[.)](?!\d)|\([a-z]\)|[a-z]\)|\([ivx]{1,4}\))\s*")
ENDS = (r"(?i)^(you are|please note|note\s*:|yours|if you fail|in case you|place\s*:|date\s*:|signature|name\s*:"
        r"|designation|total\b|tax\s*:|interest\s*:|penalty\s*:)")
BOILERPLATE = (r"(?i)^(you (may|are)|if you|kindly note|the reply (must|should|shall)|failure|in the event)"
               r"|(submit|file|furnish) (your |the )?(response|reply)\b|personal hearing|digitally signed")
ASKS = (r"(?i)explain|furnish|produce|submit|provide|reconcile|show cause|mismatch|differ|excess|short[\s-]?paid"
        r"|disallow|unexplained|details of|copy of|justify|evidence")


def read_queries(text):
    """The points or questions a notice raises, in its own words."""
    found, current = [], []

    def close():
        if current:
            found.append(" ".join(current))
            current.clear()

    for line in (" ".join(raw.split()) for raw in text.splitlines()):
        start = re.match(NUMBERED, line)
        if start:
            close()
            current.append(line[start.end():].strip())
        elif not line or re.match(ENDS, line):
            close()
        elif current:
            current.append(line)
    close()
    if not found:  # no numbering: take the sentences that ask for something
        flat = " ".join(text.split()).replace("Rs. ", "Rs ")
        found = [s for s in re.split(r"(?<=[.?;])\s+(?=[A-Z])", flat) if re.search(ASKS, s)]
    out = [q.strip() for q in found if 15 <= len(q.strip()) <= 700 and not re.search(BOILERPLATE, q.strip())]
    return list(dict.fromkeys(out))[:30]


GST_WORDS = (  # most specific first; the first that fits a point wins
    ("rcm", r"reverse charge|\brcm\b"),
    ("eway", r"e-?way"),
    ("blocked", r"17\s*\(5\)|blocked credit|ineligible (itc|input tax)"),
    ("supplier", r"cancel|non[\s-]?fil|non[\s-]?existent|fake|bogus|not (paid|deposited) (the )?tax"),
    ("time", r"16\s*\(4\)|time[\s-]?bar|beyond the time|time limit"),
    ("itc", r"gstr[\s-]?2[ab]\b|(excess|mismatch|differ).*(\bitc\b|input tax credit)|(\bitc\b|input tax credit).*(excess|mismatch|differ)"),
    ("gstr1", r"gstr[\s-]?1\b"),
    ("turnover", r"26\s?as|financial statement|balance sheet|profit (and|&) loss|gstr[\s-]?9|turnover|income[\s-]tax return"),
    ("interest", r"interest|late fee|delay"),
)


def gst_key(query):
    return next((key for key, words in GST_WORDS if re.search(words, query, re.I | re.S)), "general")


def auto_gst(case, queries):
    """{ground: [points of the notice it answers]}, chosen without asking."""
    chosen = {}
    for query in queries:
        chosen.setdefault(gst_key(query), []).append(query)
    for key in gst_keys(case):  # what the register already identified
        if key != "general":
            chosen.setdefault(key, [])
    return chosen or {"general": []}


def topic(words, title, law, submissions, documents):
    return (words, ground(title, law, submissions, documents))


IT_TOPICS = (  # questions commonly raised in assessment notices
    topic(r"cash (deposit|credit)|deposit(ed|s)? in cash|specified bank notes", "Cash deposits",
          ["Section 68 / 69A can apply where the nature and source of the money are not satisfactorily explained."],
          ["The cash deposits of Rs. [amount] are from [cash sales / realisation from debtors / earlier withdrawals], "
           "recorded in the regular books and offered to tax where they are income.",
           "The cash book shows sufficient balance on each date of deposit."],
          ["Cash book", "Bank statements", "Sales register and GST returns", "Withdrawal trail"]),
    topic(r"unsecured loan|loans? (and|&) advances? (received|taken)|\bsection 68\b|loan confirmation", "Loans and credits",
          ["Under section 68 the assessee has to establish the identity and creditworthiness of the creditor and the "
           "genuineness of the transaction."],
          ["Loans of Rs. [amount] were received through banking channels from [names with PAN].",
           "Confirmations, income tax acknowledgements and bank statements of the lenders are enclosed, which establish "
           "identity, creditworthiness and genuineness.", "[Interest paid and TDS deducted / repayments made.]"],
          ["Confirmations with PAN", "Lenders' ITR acknowledgements and bank statements", "Ledger accounts"]),
    topic(r"share (capital|premium|application)", "Share capital and premium",
          ["Section 68 applies to share capital and premium credited in the books."],
          ["The amounts were received from [subscribers] through banking channels; identity, creditworthiness, "
           "genuineness and the basis of valuation are shown by the enclosures."],
          ["Subscriber details and confirmations", "Valuation report", "Share allotment returns"]),
    topic(r"sundry creditor|trade payable", "Sundry creditors",
          ["A trade liability supported by purchases recorded and accepted is not income merely because it is "
           "outstanding."],
          ["Creditor-wise details with PAN, address and ageing are enclosed. Subsequent payments are shown: [details]."],
          ["Creditor list with ageing", "Confirmations", "Subsequent bank payments"]),
    topic(r"40A\s*\(3\)|cash (payment|expenditure)", "Cash payments",
          ["Section 40A(3) restricts expenditure paid otherwise than by the prescribed banking modes above the limit, "
           "subject to the exceptions in rule 6DD."],
          ["[No payment above the limit was made in cash / the payments fall within rule 6DD clause ...]."],
          ["Cash book", "Vouchers", "Ledger extracts"]),
    topic(r"40A\s*\(2\)|related part(y|ies)|specified person", "Payments to related parties",
          ["Section 40A(2) permits disallowance only of the part that is excessive or unreasonable having regard to "
           "fair market value."],
          ["Payments to [names] are at market rates for actual services or goods: [comparison]."],
          ["Agreements and invoices", "Comparable rates", "Recipients' ITR acknowledgements"]),
    topic(r"purchase", "Purchases",
          ["Purchases recorded in the books and supported by evidence of receipt and payment cannot be disallowed on "
           "suspicion alone."],
          ["Purchases are supported by invoices, transport and stock records and payment through banking channels; "
           "quantities reconcile with sales: [working]."],
          ["Purchase register and invoices", "E-way bills and stock register", "Supplier confirmations and bank proof"]),
    topic(r"26\s?AS|\bAIS\b|\bTIS\b|tds (mismatch|credit)|annual information|mismatch.*(receipt|turnover)|gst.*turnover",
          "Reconciliation with Form 26AS / AIS / GST turnover",
          ["A figure reported by a third party is information, not income by itself; it has to be reconciled with the "
           "books."],
          ["The difference consists of [GST included / advances / income of another year / income of another person / "
           "exempt or capital receipts]. The reconciliation is enclosed."],
          ["Form 26AS, AIS and TIS", "Reconciliation statement", "GST returns"]),
    topic(r"capital gain|immovable property|sale of (land|flat|house|property|shares)|\b50C\b", "Capital gains",
          ["Capital gains are computed under section 48; section 50C applies to land or building where the stamp duty "
           "value exceeds the consideration beyond the permitted margin; exemptions are subject to their conditions."],
          ["The computation is enclosed: consideration Rs. [ ], cost Rs. [ ], exemption claimed under section [ ]."],
          ["Sale and purchase deeds", "Cost and improvement evidence", "Proof of reinvestment"]),
    topic(r"\b43B\b|statutory (dues|liabilit)|provident fund|\bESI\b", "Statutory dues",
          ["Section 43B allows specified sums on actual payment; its proviso covers sums paid by the due date of the "
           "return (not employees' contributions, which follow their own due dates)."],
          ["The dues were paid on [dates], as per the challans enclosed."], ["Challans", "Tax audit report"]),
    topic(r"40\s*\(a\)\s*\(ia\)|without (deducting|deduction of) tds|non[\s-]?deduction", "Tax deduction at source",
          ["Section 40(a)(ia) disallows 30% of the sum where tax deductible was not deducted or paid, subject to its "
           "provisos."],
          ["Tax was deducted and paid [details] / was not deductible because [reason] / the payee has paid the tax, as "
           "certified in Form 26A."], ["TDS returns and challans", "Form 26A", "Ledger extracts"]),
    topic(r"depreciation|fixed assets?|addition to assets", "Fixed assets and depreciation",
          ["Depreciation under section 32 requires ownership and use for the business."],
          ["Additions were bought and put to use on [dates]; invoices and the depreciation chart are enclosed."],
          ["Invoices", "Fixed asset register", "Proof of installation or use"]),
    topic(r"\b14A\b|exempt income", "Expenditure relating to exempt income",
          ["Section 14A read with rule 8D applies to expenditure in relation to income not forming part of total income."],
          ["[No expenditure was incurred for the exempt income / the amount already disallowed is Rs. ...]."],
          ["Investment schedule", "Computation under rule 8D"]),
    topic(r"deduction.*(80[A-Z]{1,3}\b|chapter\s*VI)|\b80[CDGJP]", "Deductions under Chapter VI-A",
          ["A deduction is allowable when the conditions of the relevant section are met."],
          ["The claim of Rs. [amount] under section [ ] satisfies its conditions, as the enclosed proof shows."],
          ["Investment and payment proof", "Certificates and audit reports"]),
    topic(r"expense|expenditure|disallow|\b37\s*\(1\)", "Expenses claimed",
          ["Section 37(1) allows revenue expenditure laid out wholly and exclusively for the business."],
          ["The expenses are for business, recorded in audited books and supported by vouchers: [head-wise note]."],
          ["Ledgers", "Bills and vouchers", "Year-on-year comparison"]),
    topic(r"nature of (business|activit)|copy of (the )?(return|itr|computation|balance sheet|audit)|books of account"
          r"|bank (account|statement)", "Basic details and documents",
          ["The information is furnished in compliance with the notice."],
          ["The details and copies called for are enclosed. Nature of business / source of income: [ ]."],
          ["Return acknowledgement and computation", "Audited financial statements", "Bank statements"]),
)
OTHER_TOPIC = ground("Other query", ["The information is furnished in response to the query raised."],
                     ["[Answer this query with the facts and figures, and name the enclosure.]"],
                     ["Supporting evidence for the query"])


def it_topics(queries):
    """[(topic, [queries])] in the order first raised."""
    chosen = {}
    for query in queries:
        block = next((b for words, b in IT_TOPICS if re.search(words, query, re.I)), OTHER_TOPIC)
        chosen.setdefault(block["title"], (block, []))[1].append(query)
    return list(chosen.values())


UNREAD = "The text of the notice could not be read (scanned or locked). Read it and add its points by hand."

# ------------------------------------------------------------ the Word document
def new_document():
    doc = Document()
    page = doc.sections[0]
    page.page_height, page.page_width = Cm(29.7), Cm(21)
    page.left_margin = page.right_margin = Cm(2.3)
    page.top_margin = page.bottom_margin = Cm(2)
    normal = doc.styles["Normal"]
    normal.font.name, normal.font.size = "Cambria", Pt(11.5)
    normal.paragraph_format.space_after = Pt(6)
    for name, size in (("Heading 1", 13), ("Heading 2", 12)):
        doc.styles[name].font.name, doc.styles[name].font.size = "Cambria", Pt(size)
    return doc


def add(target, text, bold=False, align=None, style=None):
    """A paragraph with every [blank to fill] highlighted."""
    para = target.add_paragraph(style=style)
    for part in re.split(r"(\[[^\]]*\])", text):
        if part:
            run = para.add_run(part)
            run.bold = bold
            if part.startswith("["):
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    if align is not None:
        para.alignment = align
    return para


def grid(doc, rows, header=True):
    table = doc.add_table(rows=len(rows), cols=len(rows[0]))
    table.style, table.alignment = "Table Grid", WD_TABLE_ALIGNMENT.CENTER
    for r, row in enumerate(rows):
        for c, value in enumerate(row):
            cell = table.cell(r, c)
            cell.text = ""
            run = cell.paragraphs[0].add_run(str(value))
            run.font.size, run.bold = Pt(10), header and r == 0
            if str(value).startswith("["):
                run.font.highlight_color = WD_COLOR_INDEX.YELLOW
    doc.add_paragraph()


def numbered(doc, texts, start=1):
    for number, text in enumerate(texts, start):
        para = add(doc, f"{number}.  {text}", align=WD_ALIGN_PARAGRAPH.JUSTIFY)
        para.paragraph_format.left_indent = Cm(0.8)
        para.paragraph_format.first_line_indent = Cm(-0.8)
    return start + len(texts)


def ground_section(doc, index, block, allegation):
    doc.add_heading(f"Ground {index}: {block['title']}", 2)
    if allegation:
        add(doc, "What the notice says", bold=True)
    for text in ([allegation] if isinstance(allegation, str) else allegation):
        quote = doc.add_paragraph()  # the department's words: never highlighted
        quote.add_run(f'"{text}"').italic = True
        quote.paragraph_format.left_indent = Cm(0.8)
    add(doc, "Legal position", bold=True)
    numbered(doc, block["law"])
    add(doc, "Our submissions", bold=True)
    numbered(doc, block["submissions"])
    if block["table"]:
        add(doc, "Reconciliation", bold=True)
        grid(doc, [list(block["table"])] + [[""] * len(block["table"]) for _ in range(3)])


def closing(doc, client, documents, prayers, today, payment="DRC-03", note=""):
    doc.add_heading("Prayer", 1)
    add(doc, "In view of the above, it is respectfully prayed that:")
    numbered(doc, prayers)
    add(doc, "The Noticee craves leave to add to, amend or alter these submissions and to file further evidence.")
    doc.add_heading("List of enclosures", 1)
    grid(doc, [["No.", "Document", "Pages"]] + [[n, d, "[ ]"] for n, d in enumerate(documents, 1)])
    doc.add_heading("Verification", 1)
    add(doc, "I, [name], [designation], verify that the facts stated above are true to the best of my knowledge and "
             "belief and that nothing material has been concealed.")
    add(doc, f"Place: [place]\nDate: [date]\n\nFor {client}\n\n\nAuthorised Signatory\n\nThrough: {FIRM}, "
             "Authorised Representative")
    doc.add_page_break()
    doc.add_heading("Checklist for the reviewing CA (delete this page before filing)", 1)
    numbered(doc, [
        "Fill or delete every yellow item. Delete any submission that does not fit the facts.",
        "Check each section, rule, circular and decision against the current official text.",
        "Do not contest a point that the records do not support; "
        f"consider payment through {payment} instead.",
        "Tie every figure to the notice, the returns and the books.",
        "Confirm the due date and the authorisation (vakalatnama / letter of authority).",
        *([note] if note else []),
        f"Draft prepared from the built-in library; law noted up to 31-12-2026. Generated on {today}.",
    ])


def build_gst(case, chosen, penalty_section, money, day):
    """money formats an amount; day formats an ISO date."""
    year = re.search(r"20\d\d", case.get("period") or "")
    year = int(year.group()) if year else 0
    section, stage = penalty_section, case.get("stage")
    doc = new_document()
    add(doc, "DRAFT FOR CA REVIEW. Not filed.", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT)
    add(doc, "To\nThe Proper Officer\n[designation, circle / division]\n[address]")
    add(doc, f"Subject: Reply in {case['reply_form']} to notice {case.get('ref') or '[reference no.]'} "
             f"for {case.get('period') or '[tax period]'}", bold=True)
    grid(doc, [["Taxpayer", case["client"]], ["GSTIN", case["gstin"]], ["Case ID", case["case_id"]],
               ["Reference no.", case.get("ref") or "[reference no.]"], ["Section", case.get("section") or section],
               ["Tax period", case.get("period") or "[tax period]"],
               ["Notice date", day(case.get("notice_date")) or "[date]"],
               ["Reply due", day(case.get("due_date")) or "[date]"]], header=False)
    add(doc, "Respected Sir / Madam,")
    add(doc, "We submit this reply on behalf of the above taxpayer (the \"Noticee\"). The Noticee is engaged in "
             "[nature of business] at [principal place of business] and has been filing returns under the Act.",
        align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    scrutiny = stage == "scrutiny"  # ASMT-10: nothing is demanded yet
    doc.add_heading("Summary of the " + ("discrepancy" if scrutiny else "demand"), 1)
    points = case.get("points") or []
    rows = [[p["title"], money(p["tax"]), money(p["interest"]), money(p["penalty"])] for p in points]
    rows.append(["Total", money(case.get("tax")), money(case.get("interest")), money(case.get("penalty"))])
    grid(doc, [["Particulars", "Tax", "Interest", "Penalty"]] + rows)
    doc.add_heading("Preliminary submissions", 1)
    numbered(doc, gst_preliminary(section, stage))
    documents = ["Copy of the notice", "Letter of authority"]
    for index, (key, quoted) in enumerate(chosen.items(), 1):
        _, build, issue = GST[key]
        block = build(year)
        titles = [f"{p['title']} (tax {money(p['tax'])})" for p in points if p["issue"] == issue]
        ground_section(doc, index, block, quoted or titles or "[state the allegation as worded in the notice]")
        documents += [d for d in block["documents"] if d not in documents]
    doc.add_heading("Interest and penalty", 1)
    numbered(doc, ["Interest is consequential. As no tax is payable, no interest arises; the computation is also "
                   "disputed: [working, if any].",
                   "This is scrutiny under section 61. No penalty is proposed or arises at this stage."
                   if scrutiny else gst_penalty(section)])
    closing(doc, case["client"], documents, [
        "the explanation be accepted, the Noticee be informed in FORM GST ASMT-12 and no further action be taken;"
        if scrutiny else "the proposed demand of tax, interest and penalty be dropped in full;",
        "a personal hearing be granted before any adverse order is passed;",
        "the documents relied upon be furnished and time be allowed to respond to them; and",
        "a speaking order dealing with each submission be passed."], date.today().strftime("%d-%m-%Y"),
        note="" if any(chosen.values()) else UNREAD)
    return doc


def build_it(item, key, day, queries=()):
    doc = new_document()
    block = IT[key]
    year = item.get("year") or "[assessment year]"
    add(doc, "DRAFT FOR CA REVIEW. Not filed.", bold=True, align=WD_ALIGN_PARAGRAPH.RIGHT)
    add(doc, "To\nThe Assessing Officer\n[designation, ward / circle, or National Faceless Assessment Centre]")
    add(doc, f"Subject: {block['title']} for assessment year {year}", bold=True)
    grid(doc, [["Assessee", item["client"]], ["PAN", item["pan"]], ["Assessment year", year],
               ["Section", item.get("section") or "[section]"], ["DIN", item.get("din") or "[DIN]"],
               ["Date of notice", day(item.get("issued")) or "[date]"],
               ["Reply due", day(item.get("due")) or "[date]"]], header=False)
    add(doc, "Respected Sir / Madam,")
    add(doc, "We refer to the above notice and submit as under on behalf of the assessee. The assessee is "
             "[status and nature of business / source of income].", align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    queries, documents = list(queries), list(block["documents"])
    if key in ("142(1)", "143(2)", "148", "other") and queries:  # answer question by question
        kept = [s for s in block["submissions"] if not re.match(r"Point \d|On the reason|On the information", s)]
        ground_section(doc, 1, dict(block, submissions=kept), [])
        for index, (part, quoted) in enumerate(it_topics(queries), 2):
            ground_section(doc, index, part, quoted)
            documents += [d for d in part["documents"] if d not in documents]
    else:
        ground_section(doc, 1, block, queries or "[state the query or proposal as worded in the notice]")
    closing(doc, item["client"], ["Copy of the notice", "Letter of authority"] + documents, [
        "these submissions and enclosures be taken on record;",
        "no adverse inference be drawn and the proceedings on this issue be dropped;",
        "a show cause notice and a hearing by video conference be granted before any adverse order; and",
        "further time be allowed if any clarification is needed."], date.today().strftime("%d-%m-%Y"), "challan",
            "These paragraphs follow the Income-tax Act, 1961 (AY 2026-27 and earlier). For Tax Year 2026-27 onwards, "
            "use the Income-tax Act, 2025 provisions." + ("" if queries else " " + UNREAD))
    return doc


def adjournment(client, identity, reference, due):
    doc = new_document()
    add(doc, "To\nThe Officer concerned\n[designation and address]")
    add(doc, f"Subject: Request for adjournment - {reference}", bold=True)
    add(doc, f"Assessee / Taxpayer: {client}\n{identity}\nReply due: {due or '[date]'}")
    add(doc, "Respected Sir / Madam,")
    add(doc, "We are collecting and reconciling the records needed for a complete reply, and could not finish in the "
             "time allowed because [reason]. We request that the date be extended to [new date], and that no adverse "
             "order be passed meanwhile.", align=WD_ALIGN_PARAGRAPH.JUSTIFY)
    add(doc, f"For {client}\n\n\nAuthorised Signatory\n\nThrough: {FIRM}")
    return doc
