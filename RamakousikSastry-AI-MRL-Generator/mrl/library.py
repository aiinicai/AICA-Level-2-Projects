"""Standard representation library (generic wording based on SA 580, CARO 2020 and IFC).

Placeholders filled at run time:
  {framework}  -> "Indian Accounting Standards (Ind AS)" / "Accounting Standards (AS)"
  {ras24} {ras10} {ras37} {ras34} -> standard references that switch between Ind AS and AS
  {board_date} {year_end} {committee}
"""

FRAMEWORK_REFS = {
    "Ind AS": {"framework": "Indian Accounting Standards (Ind AS)", "ras24": "Ind AS 24",
               "ras10": "Ind AS 10", "ras37": "Ind AS 37", "ras34": "Ind AS 34"},
    "AS": {"framework": "Accounting Standards (AS)", "ras24": "AS 18",
           "ras10": "AS 4", "ras37": "AS 29", "ras34": "AS 25"},
}

# ---------------- Sections 1 to 6 (always included) ----------------
SECTIONS = [
    ("Responsibility for financial statements", [
        "We have fulfilled our responsibilities, as set out in the terms of the audit engagement, for preparing financial statements that give a true and fair view in accordance with the {framework} specified under Section 133 of the Companies Act, 2013.",
        "The financial statements have been prepared in accordance with the applicable requirements of the Companies Act, 2013, including Schedule III.",
        "We acknowledge our responsibility for designing, implementing and maintaining internal control relevant to preparing financial statements that are free from material misstatement, whether due to fraud or error.",
        "We have maintained proper books of account as required by law, and all transactions have been recorded in them and are reflected in the financial statements.",
        "We acknowledge that the Board of Directors approved the financial statements at its meeting held on {board_date}.",
    ]),
    ("Information provided and completeness of transactions", [
        "We have provided you with all information and access that we are aware of as relevant to preparing the financial statements, such as records, documentation and other matters.",
        "We have provided you with any additional information you requested for the purpose of the audit.",
        "We have given you unrestricted access to persons within the Company from whom you considered it necessary to obtain audit evidence.",
        "We have made available to you all minutes of the meetings of shareholders, the Board of Directors and Board committees held during the year and up to the date of this letter.",
        "All transactions have been recorded in the accounting records and are reflected in the financial statements.",
        "The Company has satisfactory title to all assets. There are no liens or encumbrances on its assets other than those disclosed in the financial statements.",
        "We have recorded or disclosed, as appropriate, all liabilities, both actual and contingent.",
    ]),
    ("Fraud and non-compliance with laws", [
        "We acknowledge our responsibility for designing, implementing and maintaining internal control to prevent and detect fraud.",
        "We have disclosed to you the results of our assessment of the risk that the financial statements may be materially misstated as a result of fraud.",
        "We have disclosed to you all information about fraud or suspected fraud that we are aware of and that affects the Company and involves: (a) management; (b) employees who have significant roles in internal control; or (c) others, where the fraud could have a material effect on the financial statements.",
        "We have disclosed to you all information about allegations of fraud or suspected fraud affecting the Company's financial statements that employees, former employees, analysts, regulators or others have communicated.",
        "We have disclosed to you all known instances of non-compliance or suspected non-compliance with laws and regulations whose effects should be considered when preparing the financial statements.",
        "We have not received any communication from regulatory or government authorities about non-compliance with, or deficiencies in, financial reporting practices that could have a material effect on the financial statements, except as disclosed to you.",
    ]),
    ("Related parties", [
        "We have disclosed to you the identity of the Company's related parties and all related party relationships and transactions we are aware of.",
        "We have accounted for and disclosed related party relationships and transactions as required by {ras24} and the Companies Act, 2013.",
        "All related party transactions during the year were in the ordinary course of business and at arm's length. Where they were not, the approvals required under Section 188 of the Companies Act, 2013 were obtained.",
        "Transactions with related parties covered by Section 177 and Section 188 of the Companies Act, 2013 were approved by {committee}, as applicable.",
        "Loans, guarantees, securities and investments given to or made in related parties comply with Sections 185 and 186 of the Companies Act, 2013, as applicable.",
    ]),
    ("Subsequent events, litigation and contingencies", [
        "All events after the reporting period that require adjustment or disclosure under {ras10} have been adjusted or disclosed.",
        "We have disclosed to you all known actual or possible litigation and claims whose effects should be considered when preparing the financial statements. These have been accounted for and disclosed in line with {ras37}.",
        "We have disclosed to you all guarantees, warranties and other commitments, whether written or oral, under which the Company is contingently liable.",
        "There are no claims, demands or show cause notices from tax or other authorities that should be recorded or disclosed, other than those already disclosed.",
        "There are no unasserted claims or assessments that our legal counsel has advised us are probable of assertion and that need disclosure, other than those already disclosed.",
    ]),
    ("Going concern, estimates and uncorrected misstatements", [
        "We have assessed the Company's ability to continue as a going concern. We are not aware of any events or conditions that may cast significant doubt on that ability, other than those disclosed in the financial statements.",
        "The methods, significant assumptions and data used in making accounting estimates and related disclosures are appropriate for achieving recognition, measurement and disclosure in accordance with the applicable financial reporting framework.",
        "The carrying amounts of assets, including receivables, inventories, investments and property, plant and equipment, are not more than their recoverable amounts. Adequate provision has been made for impairment, doubtful debts and obsolete or slow-moving inventory.",
        "UNCORRECTED_MISSTATEMENTS",
        "The Company has complied with all aspects of contractual agreements that could have a material effect on the financial statements if not complied with, including loan covenants.",
    ]),
]

UNCORRECTED_WITH = ("We believe the effects of uncorrected misstatements are immaterial, individually and in aggregate, "
                    "to the financial statements as a whole. A summary of these items is attached to this letter.")
UNCORRECTED_NONE = "No uncorrected misstatements were identified during the audit."
UNCORRECTED_WITH_REVIEW = ("We believe the effects of uncorrected misstatements are immaterial, individually and in aggregate, "
                           "to the Statement as a whole. These items have been communicated to us by you.")
UNCORRECTED_NONE_REVIEW = "No uncorrected misstatements were identified during the review."

# Wording switched automatically for limited review engagements: (section no., para no.) -> [(audit text, review text)]
LIMITED_REVIEW_SWAPS = {
    (2, 2): [("for the purpose of the audit.", "for the purpose of the review.")],
    (2, 3): [("to obtain audit evidence.", "to obtain evidence for your review.")],
    (2, 4): [("held during the year", "held during the period")],
    (4, 3): [("during the year", "during the period")],
}

# ---------------- Section 8: IFC (only when IFC reporting applies) ----------------
IFC_SECTION = ("Internal financial controls with reference to financial statements", [
    "We acknowledge our responsibility for establishing and maintaining internal financial controls with reference to financial statements based on the internal control criteria established by the Company, considering the essential components of internal control stated in the Guidance Note on Audit of Internal Financial Controls over Financial Reporting issued by the Institute of Chartered Accountants of India.",
    "We have evaluated the design and operating effectiveness of these internal financial controls as at {year_end}. In our assessment, they were adequate and operating effectively as at that date.",
    "We have disclosed to you all deficiencies, significant deficiencies and material weaknesses in the design or operation of internal financial controls that we have identified.",
    "We have disclosed to you any fraud, whether or not material, involving management or other employees who have a significant role in internal financial controls.",
    "We have made available to you all documentation of internal financial controls, including process documentation, risk and control matrices and the results of management's testing.",
    "There have been no changes in internal financial controls after {year_end} that could significantly affect them, other than those disclosed to you.",
])

# ---------------- Section for limited review (replaces Section 1) ----------------
LIMITED_REVIEW_SECTION = ("Responsibility for the Statement of unaudited financial results", [
    "We are responsible for preparing the Statement of unaudited financial results in accordance with the recognition and measurement principles of {ras34}, prescribed under Section 133 of the Companies Act, 2013, and in compliance with Regulation 33 of the SEBI (Listing Obligations and Disclosure Requirements) Regulations, 2015, as amended.",
    "The Statement was approved by the Board of Directors at its meeting held on {board_date}.",
    "The accounting policies and methods of computation applied in the Statement are the same as those applied in the latest annual financial statements, except as disclosed in the Statement.",
    "We have disclosed to you all significant events and transactions that occurred during the period and that are relevant to understanding the changes in the Company's financial position and performance.",
    "The figures for the corresponding periods presented in the Statement have been reclassified or regrouped, wherever necessary, consistently with the current period.",
])

# ---------------- Section 7: CARO 2020, paragraph 3 ----------------
# (clause id, heading, standard wording, not-applicable wording or None)
CARO_CLAUSES = [
    ("3(i)(a)(A)", "Property, plant and equipment and intangible assets", "The Company has maintained proper records showing full particulars, including quantitative details and situation, of its property, plant and equipment.", "The Company does not have any property, plant and equipment."),
    ("3(i)(a)(B)", None, "The Company has maintained proper records showing full particulars of its intangible assets.", "The Company does not have any intangible assets."),
    ("3(i)(b)", None, "The Company's property, plant and equipment have been physically verified by management at reasonable intervals during the year. No material discrepancies were noticed on such verification.", "The Company does not have any property, plant and equipment."),
    ("3(i)(c)", None, "The title deeds of all immovable properties disclosed in the financial statements are held in the name of the Company. This excludes properties where the Company is the lessee and the lease agreements are duly executed in its favour.", "The Company does not hold any immovable property, other than properties where it is the lessee and the lease agreements are duly executed in its favour."),
    ("3(i)(d)", None, "The Company has not revalued its property, plant and equipment (including right-of-use assets) or intangible assets during the year.", None),
    ("3(i)(e)", None, "No proceedings have been initiated, or are pending, against the Company for holding any benami property under the Benami Transactions (Prohibition) Act, 1988 and the rules made under it.", None),
    ("3(ii)(a)", "Inventory and working capital", "Management physically verified the Company's inventory at reasonable intervals during the year. In our opinion, the coverage and procedure of such verification were appropriate. No discrepancies of 10% or more in the aggregate for each class of inventory were noticed.", "The Company does not hold any inventory."),
    ("3(ii)(b)", None, "The Company has been sanctioned working capital limits of more than ₹5 crore in aggregate from banks or financial institutions on the basis of security of current assets. The quarterly returns or statements it filed with them are in agreement with the books of account.", "The Company has not been sanctioned working capital limits of more than ₹5 crore in aggregate from banks or financial institutions on the basis of security of current assets at any point during the year."),
    ("3(iii)(a)", "Investments, guarantees, security, loans and advances", "We have disclosed to you the aggregate amount of loans or advances in the nature of loans, guarantees and security provided during the year, and the balances outstanding at the balance sheet date. These are shown separately for (A) subsidiaries, joint ventures and associates, and (B) other parties.", "The Company has not made any investments, provided any guarantee or security, or granted any loans or advances in the nature of loans during the year."),
    ("3(iii)(b)", None, "The investments made, guarantees provided and security given, and the terms and conditions of all loans and advances in the nature of loans granted, are not prejudicial to the Company's interest.", "The Company has not made any investments, provided any guarantee or security, or granted any loans or advances in the nature of loans during the year."),
    ("3(iii)(c)", None, "For loans and advances in the nature of loans, a schedule of repayment of principal and payment of interest has been stipulated. Repayments and receipts are regular.", "The Company has not granted any loans or advances in the nature of loans."),
    ("3(iii)(d)", None, "No amount of such loans or advances is overdue for more than 90 days.", "The Company has not granted any loans or advances in the nature of loans."),
    ("3(iii)(e)", None, "No loan or advance in the nature of a loan that fell due during the year was renewed or extended. No fresh loans were granted to settle the overdues of existing loans given to the same parties.", "The Company has not granted any loans or advances in the nature of loans."),
    ("3(iii)(f)", None, "The Company has not granted any loans or advances in the nature of loans that are repayable on demand or have no specified terms or period of repayment. This includes loans to promoters and related parties as defined in Section 2(76) of the Companies Act, 2013.", "The Company has not granted any loans or advances in the nature of loans."),
    ("3(iv)", "Sections 185 and 186", "The Company has complied with Sections 185 and 186 of the Companies Act, 2013 for loans granted, investments made, and guarantees and security provided.", "The Company has not granted any loans, made any investments, or provided any guarantees or security covered by Sections 185 and 186 of the Companies Act, 2013."),
    ("3(v)", "Deposits", "The Company has not accepted any deposits or amounts deemed to be deposits within the meaning of Sections 73 to 76 of the Companies Act, 2013 and the rules made under them, or of the directives issued by the Reserve Bank of India. No order has been passed by the Company Law Board, National Company Law Tribunal, Reserve Bank of India or any court or other tribunal.", None),
    ("3(vi)", "Cost records", "The Company has made and maintained the cost accounts and records specified by the Central Government under Section 148(1) of the Companies Act, 2013.", "The Central Government has not specified the maintenance of cost records under Section 148(1) of the Companies Act, 2013 for the Company's activities."),
    ("3(vii)(a)", "Statutory dues", "The Company has regularly deposited undisputed statutory dues with the appropriate authorities. These include Goods and Services Tax, provident fund, employees' state insurance, income tax, sales tax, service tax, customs duty, excise duty, value added tax, cess and other statutory dues. No undisputed amounts were in arrears at the balance sheet date for more than six months from the date they became payable.", None),
    ("3(vii)(b)", None, "There are no statutory dues referred to in clause 3(vii)(a) that have not been deposited because of a dispute.", None),
    ("3(viii)", "Unrecorded income", "There are no transactions that are not recorded in the books of account and that have been surrendered or disclosed as income during the year in tax assessments under the Income Tax Act, 1961.", None),
    ("3(ix)(a)", "Borrowings", "The Company has not defaulted in repaying loans or other borrowings, or in paying interest on them, to any lender.", "The Company does not have any loans or other borrowings from any lender."),
    ("3(ix)(b)", None, "No bank, financial institution or other lender has declared the Company a wilful defaulter.", "The Company does not have any loans or other borrowings from any bank, financial institution or other lender."),
    ("3(ix)(c)", None, "Term loans were applied for the purposes for which they were obtained.", "The Company has not obtained any term loans."),
    ("3(ix)(d)", None, "Funds raised on a short-term basis have not been used for long-term purposes.", "The Company has not raised any funds on a short-term basis."),
    ("3(ix)(e)", None, "The Company has not taken any funds from any entity or person on account of, or to meet the obligations of, its subsidiaries, associates or joint ventures.", "The Company does not have any subsidiaries, associates or joint ventures."),
    ("3(ix)(f)", None, "The Company has not raised loans during the year on the pledge of securities held in its subsidiaries, joint ventures or associate companies.", "The Company does not have any subsidiaries, associates or joint ventures."),
    ("3(x)(a)", "Raising of funds", "The Company has not raised money by way of an initial public offer or further public offer, including debt instruments, during the year.", None),
    ("3(x)(b)", None, "The Company has not made any preferential allotment or private placement of shares or of fully, partially or optionally convertible debentures during the year.", None),
    ("3(xi)(a)", "Fraud and whistle-blower complaints", "No fraud by the Company, and no fraud on the Company, has been noticed or reported during the year.", None),
    ("3(xi)(c)", None, "The Company has not received any whistle-blower complaints during the year.", None),
    ("3(xii)(a)", "Nidhi company", "The Company has complied with the Net Owned Funds to Deposits ratio of 1:20 to meet out its liability.", "The Company is not a Nidhi company."),
    ("3(xii)(b)", None, "The Company has maintained ten per cent unencumbered term deposits as specified in the Nidhi Rules, 2014 to meet out its liability.", "The Company is not a Nidhi company."),
    ("3(xii)(c)", None, "There has been no default in payment of interest on deposits or repayment thereof for any period.", "The Company is not a Nidhi company."),
    ("3(xiii)", "Related party transactions", "All transactions with related parties comply with Sections 177 and 188 of the Companies Act, 2013, where applicable. Their details are disclosed in the financial statements as required by the applicable accounting standards.", "The Company has not entered into any transactions with related parties during the year."),
    ("3(xiv)(a)", "Internal audit", "The Company has an internal audit system commensurate with the size and nature of its business.", "The Company is not required to appoint an internal auditor under Section 138 of the Companies Act, 2013."),
    ("3(xv)", "Non-cash transactions with directors", "The Company has not entered into any non-cash transactions with its directors or persons connected with them.", None),
    ("3(xvi)(a)", "RBI registration and Core Investment Companies", "The Company is not required to be registered under Section 45-IA of the Reserve Bank of India Act, 1934.", None),
    ("3(xvi)(b)", None, "The Company has not conducted any non-banking financial or housing finance activities without a valid Certificate of Registration from the Reserve Bank of India.", None),
    ("3(xvi)(c)", None, "The Company is not a Core Investment Company as defined in the regulations made by the Reserve Bank of India.", None),
    ("3(xvi)(d)", None, "The Group does not have any Core Investment Company as part of the Group.", None),
    ("3(xvii)", "Cash losses", "The Company has not incurred cash losses in the financial year or in the immediately preceding financial year.", None),
    ("3(xix)", "Ability to meet liabilities", "We have considered the financial ratios, the ageing and expected dates of realisation of financial assets and payment of financial liabilities, and our plans. On that basis, no material uncertainty exists, as at the date of this letter, about the Company's ability to meet its liabilities existing at the balance sheet date as and when they fall due within one year from that date.", None),
    ("3(xx)(a)", "Corporate Social Responsibility", "For projects other than ongoing projects, there is no unspent amount that was required to be transferred to a Fund specified in Schedule VII to the Companies Act, 2013 under the second proviso to Section 135(5).", "The provisions of Section 135 of the Companies Act, 2013 do not apply to the Company."),
    ("3(xx)(b)", None, "There is no amount remaining unspent under Section 135(5) for ongoing projects that was required to be transferred to a special account under Section 135(6).", "The provisions of Section 135 of the Companies Act, 2013 do not apply to the Company."),
]

# Default when no questionnaire is uploaded: use not-applicable wording for Nidhi (most companies are not Nidhis).
DEFAULT_NA_WITHOUT_QUESTIONNAIRE = {"3(xii)(a)", "3(xii)(b)", "3(xii)(c)"}

CARO_CONSOLIDATED = ("3(xxi)", "Qualifications in CARO reports of group companies",
    "We have provided you with the CARO reports of all companies included in the consolidated financial statements. The respective auditors have made no qualifications or adverse remarks in those reports.",
    None)
