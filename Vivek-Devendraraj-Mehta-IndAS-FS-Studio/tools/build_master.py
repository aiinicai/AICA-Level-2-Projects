"""Builds config/fs_master.json - the Universal FS Master (single source of truth for mapping, guide and note rows).
Edit the tables below (or the JSON directly) and re-run:  python tools/build_master.py"""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
G, D = "Gross", "Accumulated depreciation"

# (section, note title, line code, [rows]); row = (label, detail, keywords "|" separated, typical GL names, description)
PPE_CLASSES = [("Freehold land", "freehold land|land", False), ("Leasehold improvements", "leasehold improvement", True),
               ("Buildings", "building|factory shed|office premises", True), ("Plant and equipment", "plant|machinery|equipment - plant", True),
               ("Furniture and fixtures", "furniture|fixture", True), ("Vehicles", "vehicle|motor car|truck", True),
               ("Office equipment", "office equipment", True), ("Computers", "computer|laptop|server|it hardware", True),
               ("Leasehold land", "leasehold land", True), ("Electrical installations", "electrical installation", True),
               ("Laboratory equipment", "laboratory|lab equipment", True), ("Bearer plants", "bearer plant", True)]


def ppe_rows():
    rows = []
    for name, kw, dep in PPE_CLASSES:
        rows.append((f"{name}", G, kw, f"{name} - gross block / at cost", f"Cost of {name.lower()} (gross block)."))
        if dep:
            rows.append((f"{name}", D, "accumulated depreciation " + name.split()[0].lower() + "|acc dep " + name.split()[0].lower(),
                         f"{name} - accumulated depreciation", f"Accumulated depreciation on {name.lower()} (credit balance)."))
    return rows


NOTES = [
    ("A Assets", "Property, plant and equipment", "BS_PPE", ppe_rows()),
    ("A Assets", "Capital work-in-progress", "BS_CWIP", [("Capital work-in-progress", "", "capital work in progress|capital work-in-progress|capital work|cwip|assets under construction", "CWIP - plant expansion", "Assets under construction not yet capitalised.")]),
    ("A Assets", "Investment property", "BS_INV_PROP", [("Investment property - buildings", G, "investment property", "Investment property - commercial complex", "Property held to earn rentals or capital appreciation (Ind AS 40)."),
                                                       ("Investment property - buildings", D, "accumulated depreciation investment property", "Inv. property - accumulated depreciation", "Accumulated depreciation on investment property.")]),
    ("A Assets", "Goodwill", "BS_GOODWILL", [("Goodwill", "", "goodwill", "Goodwill on business acquisition", "Goodwill arising on business combination (Ind AS 103).")]),
    ("A Assets", "Other intangible assets", "BS_INTANG", [("Computer software", G, "software|erp licence", "Computer software - gross", "Cost of acquired software."),
                                                        ("Computer software", D, "accumulated amortisation software|amortisation software", "Software - accumulated amortisation", "Accumulated amortisation on software."),
                                                        ("Trademarks and licences", G, "trademark|brand|licence|patent", "Trademarks - gross", "Cost of trademarks, brands and licences."),
                                                        ("Trademarks and licences", D, "accumulated amortisation trademark", "Trademarks - accumulated amortisation", "Accumulated amortisation on trademarks.")]),
    ("A Assets", "Intangible assets under development", "BS_INTANG_DEV", [("Intangible assets under development", "", "intangible under development|software under development", "ERP implementation in progress", "Development cost of intangibles not yet ready for use.")]),
    ("A Assets", "Biological assets other than bearer plants", "BS_BIO", [("Biological assets", "", "biological|livestock|plantation produce", "Livestock", "Living animals or plants (Ind AS 41).")]),
    ("A Assets", "Right-of-use assets", "BS_ROU", [("Right-of-use assets - buildings", G, "right of use|right-of-use|rou", "ROU asset - office premises", "Lease assets recognised under Ind AS 116 (net of depreciation if single GL)."),
                                                 ("Right-of-use assets - buildings", D, "accumulated depreciation rou|accumulated depreciation right", "ROU - accumulated depreciation", "Accumulated depreciation on ROU assets.")]),
    ("A Assets", "Investments - non-current", "BS_NC_INV", [("Investment in subsidiaries (at cost)", "", "investment in subsidiar", "Investment in XYZ Subsidiary Pvt Ltd", "Equity investment in subsidiaries measured at cost (Ind AS 27)."),
                                                          ("Investment in associates and joint ventures (at cost)", "", "investment in associate|investment in joint venture", "Investment in ABC Associates Ltd", "Investments in associates / JVs at cost."),
                                                          ("Equity instruments at FVOCI", "", "fvoci|equity shares quoted|investment in equity", "Equity shares - quoted (FVOCI)", "Strategic equity investments designated at FVOCI."),
                                                          ("Investment in government securities (at amortised cost)", "", "government securit|g-sec|treasury", "Government securities", "Debt securities held to collect cash flows."),
                                                          ("Bonds and debentures (at amortised cost)", "", "bond|debentures invest|ncd invest", "Investment in NCDs", "Bonds / debentures held at amortised cost.")]),
    ("A Assets", "Trade receivables - non-current", "BS_NC_TR", [("Unsecured, considered good (non-current)", "", "trade receivable non-current|retention receivable", "Retention money receivable", "Receivables due after 12 months.")]),
    ("A Assets", "Loans - non-current", "BS_NC_LOANS", [("Loans to related parties (non-current)", "", "loan to subsidiar|loan to related|inter corporate loan non-current", "Loan to subsidiary", "Loans given to related parties, repayable after 12 months."),
                                                     ("Loans to employees (non-current)", "", "housing loan to employee|employee loan non-current", "Employee housing loans", "Long-term employee loans.")]),
    ("A Assets", "Other financial assets - non-current", "BS_NC_OFA", [("Security deposits", "", "security deposit|rent deposit|electricity deposit", "Security deposit - premises", "Refundable deposits paid."),
                                                                      ("Bank deposits with more than 12 months maturity", "", "fixed deposit more than 12|long term deposit|fd > 12", "FD > 12 months", "Bank deposits maturing after 12 months.")]),
    ("A Assets", "Deferred tax assets (net)", "BS_DTA", [("Deferred tax assets (net)", "", "deferred tax asset", "Deferred tax asset", "Net deferred tax asset.")]),
    ("A Assets", "Income tax assets (net) - non-current", "BS_NC_TAXA", [("Advance income tax (net of provision) - non-current", "", "income tax refund due|tax paid under protest", "Income tax refundable", "Taxes paid in excess, recoverable after 12 months.")]),
    ("A Assets", "Other non-current assets", "BS_NC_OA", [("Capital advances", "", "capital advance", "Capital advances to suppliers", "Advances paid for capital goods."),
                                                         ("Balances with government authorities (non-current)", "", "deposit with government|paid under protest", "GST paid under protest", "Statutory amounts recoverable after 12 months."),
                                                         ("Prepaid expenses (non-current)", "", "prepaid non-current|long term prepaid", "Prepaid lease premium", "Prepayments beyond 12 months.")]),
    ("A Assets", "Inventories", "BS_INV", [("Raw materials", "", "raw material", "Raw material stock", "Materials to be consumed in production."),
                                           ("Work-in-progress", "", "work in progress|work-in-progress|wip", "WIP stock", "Partly finished goods."),
                                           ("Finished goods", "", "finished good", "FG stock", "Goods ready for sale."),
                                           ("Stock-in-trade", "", "stock in trade|traded goods", "Traded goods", "Goods purchased for resale."),
                                           ("Stores and spares", "", "stores|spares|consumables stock", "Stores and spares", "Stores, spares and consumables."),
                                           ("Goods-in-transit", "", "goods in transit|git", "Material in transit", "Inventory in transit at year end.")]),
    ("A Assets", "Investments - current", "BS_C_INV", [("Investments in mutual funds (at FVTPL)", "", "mutual fund|liquid fund", "Liquid MF units", "Units of mutual funds measured at FVTPL."),
                                                      ("Commercial papers and treasury bills", "", "commercial paper|treasury bill|t-bill", "Treasury bills", "Short-term money market instruments.")]),
    ("A Assets", "Trade receivables", "BS_TR", [("Unsecured, considered good", "", "debtor|receivable|customer", "Sundry debtors - domestic", "Amounts due from customers for goods / services."),
                                               ("Credit impaired", "", "doubtful debt|credit impaired", "Doubtful debtors", "Receivables that are credit impaired."),
                                               ("Less: Allowance for expected credit loss", "", "allowance for expected credit loss|provision for doubtful debts|ecl allowance", "Provision for doubtful debts (credit)", "Loss allowance - credit balance, reduces receivables.")]),
    ("A Assets", "Cash and cash equivalents", "BS_CASH", [("Cash on hand", "", "cash on hand|cash in hand|petty cash", "Petty cash", "Cash held physically."),
                                                         ("Balances with banks in current accounts", "", "bank|current account", "HDFC Bank current account", "Bank current / cash credit debit balances."),
                                                         ("Deposits with original maturity of up to 3 months", "", "fd up to 3 months|deposit 3 months|sweep", "FD < 3 months", "Highly liquid deposits (cash equivalents)."),
                                                         ("Cheques on hand", "", "cheques on hand|cheque in hand", "Cheques in hand", "Cheques received not yet deposited.")]),
    ("A Assets", "Bank balances other than cash and cash equivalents", "BS_BANK", [("Deposits with original maturity of more than 3 months but less than 12 months", "", "fixed deposit|term deposit", "FD 3-12 months", "Bank deposits maturing in 3-12 months."),
                                                                                  ("Earmarked balances - unpaid dividend accounts", "", "unpaid dividend account|dividend bank", "Unpaid dividend bank account", "Bank balances earmarked for unpaid dividends."),
                                                                                  ("Margin money deposits", "", "margin money", "Margin money FD", "Deposits held as margin for guarantees / LCs.")]),
    ("A Assets", "Loans - current", "BS_C_LOANS", [("Loans to related parties (current)", "", "inter corporate deposit|loan to related party current", "ICD to group company", "Loans to related parties due within 12 months."),
                                                  ("Loans to employees (current)", "", "loan to employee|staff loan", "Staff loans", "Loans to employees due within 12 months.")]),
    ("A Assets", "Other financial assets - current", "BS_C_OFA", [("Interest accrued on fixed deposits", "", "interest accrued on dep|interest receivable", "Interest accrued on FD", "Interest earned but not received."),
                                                                 ("Advances to employees", "", "advances to employee|employee advance|staff advance|imprest", "Travel advance", "Recoverable advances to staff."),
                                                                 ("Security deposits (current)", "", "security deposit current|tender deposit|emd", "EMD - tenders", "Deposits recoverable within 12 months."),
                                                                 ("Derivative assets", "", "derivative asset|forward contract receivable", "Forward contract MTM", "Fair value of derivatives (asset)."),
                                                                 ("Other receivables", "", "other receivable|claims receivable|insurance claim", "Insurance claim receivable", "Other contractual receivables.")]),
    ("A Assets", "Contract assets", "BS_CONTRACT_ASSETS", [("Unbilled revenue", "", "unbilled revenue|contract asset|accrued revenue", "Unbilled revenue", "Right to consideration for work done, not yet billed (Ind AS 115).")]),
    ("A Assets", "Current tax assets (net)", "BS_C_TAXA", [("Advance income tax (net of provision)", "", "advance tax|tds receivable|income tax refund", "Advance tax paid", "Tax paid in advance net of provision.")]),
    ("A Assets", "Other current assets", "BS_C_OA", [("Prepaid expenses", "", "prepaid", "Prepaid insurance", "Expenses paid in advance."),
                                                    ("Balances with government authorities", "", "gst input|input tax|cenvat|gst credit|government authorit", "GST input credit", "GST / customs / other taxes recoverable."),
                                                    ("Advances to suppliers", "", "advances to supplier|advance to supplier|vendor advance|supplier advance", "Advance to suppliers", "Advances paid for goods / services."),
                                                    ("Export incentives receivable", "", "export incentive receivable|rodtep|duty drawback receivable", "RoDTEP receivable", "Export benefits receivable."),
                                                    ("Other current assets", "", "other current asset", "Others", "Other non-financial current assets.")]),
    ("A Assets", "Assets classified as held for sale", "BS_HFS", [("Assets classified as held for sale", "", "held for sale", "Land held for sale", "Assets to be recovered through sale (Ind AS 105).")]),
    ("B Equity and liabilities", "Equity share capital", "BS_ESC", [("Issued, subscribed and fully paid-up equity shares", "", "share capital|equity share", "Equity share capital", "Paid-up equity share capital.")]),
    ("B Equity and liabilities", "Other equity", "BS_OE", [("Securities premium", "", "securities premium|share premium", "Securities premium", "Premium on issue of shares."),
                                                         ("General reserve", "", "general reserve", "General reserve", "Free reserve transferred from profits."),
                                                         ("Capital redemption reserve", "", "capital redemption reserve|crr", "CRR", "Reserve created on buy-back / redemption."),
                                                         ("Share options outstanding account", "", "share options outstanding|esop reserve|share based payment reserve", "ESOP reserve", "Equity-settled share-based payment reserve."),
                                                         ("Retained earnings", "", "retained earning|surplus|profit and loss account|p&l account", "Surplus in P&L (opening)", "Accumulated profits (opening balance; current profit is added automatically)."),
                                                         ("Other comprehensive income", "", "oci reserve|other comprehensive income reserve|remeasurement reserve|fvoci reserve", "OCI reserve (opening)", "Accumulated OCI (opening; current OCI is added automatically).")]),
    ("B Equity and liabilities", "Borrowings - non-current", "BS_NC_BORR", [("Term loans from banks (secured)", "", "term loan", "Term loan - SBI", "Long-term bank loans (excluding current maturities)."),
                                                                          ("Non-convertible debentures (secured)", "", "debenture|ncd", "8.5% NCDs", "Debentures issued."),
                                                                          ("Vehicle loans (secured)", "", "vehicle loan", "Vehicle loan - HDFC", "Hire purchase / vehicle loans."),
                                                                          ("Loans from related parties (unsecured)", "", "loan from director|loan from related|loan from holding", "Loan from holding company", "Unsecured loans from related parties."),
                                                                          ("Redeemable preference shares (liability)", "", "redeemable preference", "Redeemable preference shares", "Preference shares classified as financial liability.")]),
    ("B Equity and liabilities", "Lease liabilities", "BS_NC_LEASE", [("Lease liabilities - non-current", "", "lease liability|lease liabilities", "Lease liability - long term", "Present value of lease payments due after 12 months.")]),
    ("B Equity and liabilities", "Lease liabilities", "BS_C_LEASE", [("Lease liabilities - current", "", "lease liability - current|lease liability current|current lease liabilit", "Lease liability - current portion", "Lease payments due within 12 months.")]),
    ("B Equity and liabilities", "Trade payables - non-current (MSME)", "BS_NC_TP_MSME", [("Micro and small enterprises (non-current)", "", "msme retention|msme non-current", "Retention payable - MSME", "MSME payables due after 12 months.")]),
    ("B Equity and liabilities", "Trade payables - non-current (others)", "BS_NC_TP_OTH", [("Others (non-current)", "", "retention payable|creditors non-current", "Retention money payable", "Other trade payables due after 12 months.")]),
    ("B Equity and liabilities", "Other financial liabilities - non-current", "BS_NC_OFL", [("Security deposits received (non-current)", "", "security deposit received|dealer deposit", "Dealer deposits", "Deposits received, repayable after 12 months.")]),
    ("B Equity and liabilities", "Provisions - non-current", "BS_NC_PROV", [("Provision for gratuity", "", "gratuity", "Provision for gratuity", "Defined benefit obligation (non-current portion)."),
                                                                          ("Provision for compensated absences", "", "leave encashment|compensated absence", "Provision for leave encashment", "Leave liability (non-current portion)."),
                                                                          ("Provision for warranty", "", "warranty", "Warranty provision", "Expected warranty costs (non-current)."),
                                                                          ("Provision for decommissioning", "", "decommissioning|restoration|asset retirement", "Site restoration provision", "Asset retirement obligation.")]),
    ("B Equity and liabilities", "Contract liabilities - non-current", "BS_NC_CONTRACT_LIAB", [("Deferred revenue (non-current)", "", "deferred revenue non-current|long term advance from customer", "AMC income received in advance (long term)", "Consideration received for obligations beyond 12 months.")]),
    ("B Equity and liabilities", "Deferred tax liabilities (net)", "BS_DTL", [("Deferred tax liabilities (net)", "", "deferred tax liab", "Deferred tax liability", "Net deferred tax liability.")]),
    ("B Equity and liabilities", "Other non-current liabilities", "BS_NC_OL", [("Deferred government grant (non-current)", "", "government grant|deferred grant", "Capital subsidy - deferred", "Grant related to assets, recognised over useful life.")]),
    ("B Equity and liabilities", "Borrowings - current", "BS_C_BORR", [("Cash credit from banks (secured)", "", "cash credit|overdraft|working capital loan|packing credit|wcdl", "Cash credit - SBI", "Working capital facilities repayable on demand."),
                                                                      ("Current maturities of long-term borrowings", "", "current maturit", "Current maturity of term loan", "Instalments of long-term loans due within 12 months."),
                                                                      ("Commercial paper", "", "commercial paper issued|cp issued", "Commercial paper", "Short-term money market borrowing."),
                                                                      ("Loans from related parties (current)", "", "short term loan from related|loan from director current", "Short-term loan from director", "Unsecured loans repayable within 12 months.")]),
    ("B Equity and liabilities", "Trade payables", "BS_TP_MSME", [("Micro and small enterprises", "", "msme|micro|small enterprise|creditors - msme", "Sundry creditors - MSME", "Dues to MSME suppliers (MSMED Act).")]),
    ("B Equity and liabilities", "Trade payables", "BS_TP_OTH", [("Others", "", "creditor|trade payable|payable to supplier|vendor", "Sundry creditors - others", "Dues to other suppliers."),
                                                                ("Acceptances", "", "acceptance|bills payable", "Bills payable", "Bills accepted / LC acceptances.")]),
    ("B Equity and liabilities", "Other financial liabilities - current", "BS_C_OFL", [("Interest accrued but not due on borrowings", "", "interest accrued", "Interest accrued on term loan", "Interest accrued, payable later."),
                                                                                     ("Employee benefits payable", "", "salary payable|wages payable|bonus payable|employee benefit payable", "Salary payable", "Salaries, wages and bonus payable."),
                                                                                     ("Payables for capital goods", "", "capital creditor|payable for capital", "Creditors for capital goods", "Dues for purchase of PPE."),
                                                                                     ("Unpaid dividends", "", "unpaid dividend", "Unclaimed dividend", "Dividends declared but unclaimed."),
                                                                                     ("Security deposits received", "", "security deposit received current|deposit from customer", "Customer deposits", "Deposits repayable within 12 months."),
                                                                                     ("Derivative liabilities", "", "derivative liabilit|forward contract payable", "Forward contract MTM (liability)", "Fair value of derivatives (liability)."),
                                                                                     ("Other payables", "", "other payable|expenses payable|accrued expenses", "Expenses payable", "Accrued expenses and other contractual payables.")]),
    ("B Equity and liabilities", "Other current liabilities", "BS_C_OL", [("Statutory dues payable", "", "statutory|tds payable|gst payable|pf payable|esi payable|professional tax", "TDS payable", "Taxes and statutory dues payable."),
                                                                         ("Deferred government grant (current)", "", "government grant current|grant current", "Grant - current portion", "Grant to be recognised within 12 months."),
                                                                         ("Other current liabilities", "", "other current liabilit", "Other liabilities", "Other non-financial liabilities.")]),
    ("B Equity and liabilities", "Provisions - current", "BS_C_PROV", [("Provision for gratuity (current)", "", "gratuity - current|gratuity current|current gratuity", "Gratuity - current portion", "Gratuity payable within 12 months."),
                                                                      ("Provision for compensated absences (current)", "", "leave encashment - current|compensated absences - current", "Leave encashment - current", "Leave liability due within 12 months."),
                                                                      ("Provision for warranty (current)", "", "warranty current|warranty - current", "Warranty provision - current", "Warranty costs expected within 12 months."),
                                                                      ("Provision for litigation and claims", "", "provision for litigation|provision for claims|legal claims provision", "Provision for legal claims", "Provision for disputed claims (Ind AS 37).")]),
    ("B Equity and liabilities", "Contract liabilities - current", "BS_CONTRACT_LIAB", [("Advances from customers", "", "advance from customer|advances from customer|customer advance", "Advance from customers", "Consideration received before supply."),
                                                                                     ("Deferred revenue", "", "deferred revenue|income received in advance|unearned revenue", "AMC income received in advance", "Unearned revenue.")]),
    ("B Equity and liabilities", "Current tax liabilities (net)", "BS_CTL", [("Provision for income tax (net of advance tax)", "", "provision for income tax|income tax payable|provision for tax", "Provision for tax", "Income tax payable net of advance tax.")]),
    ("B Equity and liabilities", "Liabilities directly associated with assets held for sale", "BS_HFS_LIAB", [("Liabilities directly associated with assets held for sale", "", "liabilities held for sale", "Liabilities of disposal group", "Liabilities of a disposal group held for sale.")]),
    ("C Income", "Revenue from operations", "PL_REV", [("Sale of products", "", "sales|sale of product|revenue from sale", "Sales - domestic", "Revenue from sale of goods (Ind AS 115)."),
                                                      ("Sale of services", "", "sale of service|service income|consultancy income|job work income", "Service income", "Revenue from services."),
                                                      ("Other operating revenue - sale of scrap", "", "scrap sale|sale of scrap|scrap", "Scrap sales", "Sale of scrap generated in operations."),
                                                      ("Other operating revenue - export incentives", "", "export incentive|rodtep income|duty drawback", "RoDTEP / drawback income", "Export benefits.")]),
    ("C Income", "Other income", "PL_OI", [("Interest income on bank deposits", "", "interest income|interest on fixed|interest on fd|interest on deposit", "Interest on FD", "Interest earned on bank deposits."),
                                           ("Interest income on financial assets at amortised cost", "", "interest on loan given|interest on icd|interest on bonds", "Interest on ICDs", "Interest on loans and bonds."),
                                           ("Dividend income", "", "dividend income|dividend received", "Dividend from subsidiary", "Dividends received."),
                                           ("Rental income", "", "rental income|rent income|income from investment property", "Rent received", "Rent from investment property."),
                                           ("Net gain on investments at FVTPL", "", "gain on mutual fund|fair value gain|gain on investment", "Gain on MF", "Realised / unrealised gains on FVTPL investments."),
                                           ("Profit on sale of property, plant and equipment", "", "profit on sale|gain on sale of asset|gain on sale of fixed", "Profit on sale of fixed assets", "Gain on disposal of PPE."),
                                           ("Net gain on foreign currency transactions", "", "foreign exchange gain|exchange gain|forex gain", "Exchange gain", "Net exchange gain."),
                                           ("Liabilities no longer required written back", "", "written back|liabilities written back", "Sundry balances written back", "Old liabilities written back."),
                                           ("Miscellaneous income", "", "other income|miscellaneous income|misc income", "Misc income", "Other non-operating income.")]),
    ("D Expenses", "Cost of materials consumed", "PL_COMC", [("Raw materials consumed", "", "raw material consum|material consumed|consumption of raw", "Raw material consumed", "Opening + purchases - closing raw materials."),
                                                            ("Packing materials consumed", "", "packing material consum", "Packing material consumed", "Packing materials consumed.")]),
    ("D Expenses", "Purchases of stock-in-trade", "PL_PURCH", [("Purchases of stock-in-trade", "", "purchase of stock|purchase of traded|purchases - traded", "Purchase of traded goods", "Goods bought for resale.")]),
    ("D Expenses", "Changes in inventories of finished goods, work-in-progress and stock-in-trade", "PL_CHINV",
     [("Finished goods", "", "change in inventory - finished|changes in inventory - finished|changes in inventor", "Change in FG", "Opening less closing finished goods."),
      ("Work-in-progress", "", "change in inventory - wip|changes in inventory - work", "Change in WIP", "Opening less closing WIP."),
      ("Stock-in-trade", "", "change in inventory - stock in trade", "Change in traded goods", "Opening less closing stock-in-trade.")]),
    ("D Expenses", "Employee benefits expense", "PL_EMP", [("Salaries, wages and bonus", "", "salar|wage|bonus|leave encashment expense", "Salaries", "Salaries, wages, bonus, leave."),
                                                          ("Contribution to provident and other funds", "", "provident|esi |esic|contribution to|superannuation", "PF contribution", "Employer contributions."),
                                                          ("Gratuity", "", "gratuity expense", "Gratuity expense", "Service and interest cost on gratuity."),
                                                          ("Share-based payment expense", "", "share based|esop expense|share-based|stock option expense|employee stock option", "ESOP cost", "Equity-settled share-based payments (Ind AS 102)."),
                                                          ("Staff welfare expenses", "", "staff welfare|canteen", "Staff welfare", "Staff welfare and canteen.")]),
    ("D Expenses", "Finance costs", "PL_FIN", [("Interest on borrowings", "", "interest on|interest expense|interest on cash credit|interest on debenture", "Interest on term loan", "Interest on loans and debentures."),
                                               ("Interest on lease liabilities", "", "interest on lease liabilit|interest on lease", "Interest on lease liability", "Unwinding of lease liability (Ind AS 116)."),
                                               ("Other borrowing costs", "", "bank charge|processing fee|loan charge|guarantee commission", "Bank charges", "Processing fees and other borrowing costs."),
                                               ("Interest on income tax", "", "interest on income tax|interest on tax", "Interest u/s 234", "Interest on delayed tax payments.")]),
    ("D Expenses", "Depreciation and amortisation expense", "PL_DEP", [("Depreciation on property, plant and equipment", "", "depreciation", "Depreciation", "Depreciation on PPE."),
                                                                      ("Depreciation on right-of-use assets", "", "depreciation on right|depreciation on rou", "ROU depreciation", "Depreciation on ROU assets."),
                                                                      ("Depreciation on investment property", "", "depreciation on investment property", "Inv. property depreciation", "Depreciation on investment property."),
                                                                      ("Amortisation of intangible assets", "", "amortisation|amortization", "Amortisation of software", "Amortisation of intangibles.")]),
    ("D Expenses", "Other expenses", "PL_OTH", [(lab, "", kw, ex, ex) for lab, kw, ex in [
        ("Power and fuel", "power|fuel|electricity", "Electricity charges"), ("Stores and spares consumed", "stores consumed|spares consumed", "Stores consumed"),
        ("Rent", "rent", "Rent - short-term leases"), ("Repairs and maintenance - buildings", "repairs to building|repairs - building", "Repairs - building"),
        ("Repairs and maintenance - machinery", "repairs to machinery|repairs - machinery|repairs to", "Repairs - machinery"),
        ("Repairs and maintenance - others", "repair|maintenance", "Repairs - others"), ("Insurance", "insurance", "Insurance premium"),
        ("Rates and taxes", "rates and taxes|rates & taxes", "Rates and taxes"), ("Freight and forwarding", "freight|forwarding|carriage", "Freight outward"),
        ("Advertisement and sales promotion", "advertis|sales promotion|marketing", "Advertisement"), ("Commission on sales", "commission", "Sales commission"),
        ("Legal and professional fees", "legal|professional|consultancy", "Legal fees"), ("Payment to auditors", "audit fee|auditor", "Statutory audit fee"),
        ("Corporate social responsibility expenditure", "csr|corporate social", "CSR expenditure"), ("Travelling and conveyance", "travel|conveyance", "Travelling"),
        ("Communication expenses", "communication|telephone|internet", "Telephone"), ("Printing and stationery", "printing|stationery", "Stationery"),
        ("Provision for expected credit loss", "bad debt|expected credit loss|provision for doubtful debts expense|ecl expense", "Provision for doubtful debts"),
        ("Warranty expenses", "warranty expense", "Warranty cost"), ("Net loss on foreign currency transactions", "foreign exchange loss|exchange loss|forex loss", "Exchange loss"),
        ("Loss on sale of property, plant and equipment", "loss on sale", "Loss on sale of assets"), ("Donations", "donation", "Donations"),
        ("Miscellaneous expenses", "miscellaneous|misc exp|sundry", "Misc expenses")]]),
    ("D Expenses", "Exceptional items", "PL_EXC", [("Exceptional items", "", "exceptional|voluntary retirement", "VRS compensation", "Material items disclosed separately.")]),
    ("E Tax and OCI", "Tax expense", "PL_TAX_CUR", [("Current tax", "", "current tax|income tax expense", "Current tax", "Tax on taxable income for the year."),
                                                   ("Tax relating to earlier years", "", "earlier year tax|tax of earlier years|short provision", "Tax - earlier years", "Adjustments of prior-year tax.")]),
    ("E Tax and OCI", "Tax expense", "PL_TAX_DEF", [("Deferred tax", "", "deferred tax expense|deferred tax charge|deferred tax credit", "Deferred tax", "Movement in deferred tax.")]),
    ("E Tax and OCI", "Other comprehensive income", "PL_OCI_A", [("Remeasurement gains/(losses) on defined benefit plans", "", "remeasurement|actuarial", "Actuarial loss on gratuity", "Actuarial gains / losses (OCI, not reclassified)."),
                                                                ("Fair value changes on equity instruments through OCI", "", "fair value through oci|fvoci gain|fvoci|oci - fair value|fair value change on fvoci", "FVOCI gain", "Fair value changes on FVOCI equity.")]),
    ("E Tax and OCI", "Other comprehensive income", "PL_OCI_A_TAX", [("Income tax relating to items that will not be reclassified", "", "tax on oci|income tax relating to oci|deferred tax on oci", "Tax on OCI", "Tax effect on OCI items.")]),
    ("E Tax and OCI", "Other comprehensive income", "PL_OCI_B", [("Effective portion of cash flow hedges", "", "cash flow hedge|hedge reserve movement", "Cash flow hedge", "Hedging gains / losses (reclassifiable).")]),
    ("E Tax and OCI", "Other comprehensive income", "PL_OCI_B_TAX", [("Income tax relating to items that will be reclassified", "", "tax on hedge|tax on cash flow hedge", "Tax on hedge OCI", "Tax effect on reclassifiable OCI.")]),
]


def R(label, kw, ex, desc, detail=""):
    return (label, detail, kw, ex, desc)


def GD(label, kw, ex):
    return [(label, G, kw, f"{ex} - gross", f"Cost of {label.lower()}."),
            (label, D, "accumulated amortisation " + kw.split("|")[0], f"{ex} - accumulated amortisation", f"Accumulated amortisation on {label.lower()}.")]


# Additional scenarios appended to the note of the same face line (keeps numbering stable for existing rows)
EXTRA = {
    "BS_CWIP": [R("Capital goods in transit", "capital goods in transit|machinery in transit", "Machinery in transit", "Capital items in transit at year end.")],
    "BS_INV_PROP": [R("Investment property - land", "investment property land|land held for capital appreciation", "Land held as investment", "Land held for capital appreciation.", G)],
    "BS_INTANG": GD("Customer relationships", "customer relationship", "Customer contracts acquired") + GD("Technical know-how", "technical know|know-how", "Technical know-how")
                 + GD("Mining rights", "mining right", "Mining rights") + GD("Non-compete and other intangibles", "non-compete|non compete", "Non-compete fee"),
    "BS_NC_INV": [R("Investment in preference shares", "preference shares invest|investment in preference", "Preference shares of XYZ Ltd", "Investment in preference shares."),
                  R("Investment in partnership firms / LLPs", "investment in partnership|investment in llp|capital in firm", "Capital in ABC LLP", "Capital in partnership firms / LLPs."),
                  R("Investment in mutual funds (non-current)", "mutual fund non-current|long term mutual fund", "Debt MF - long term", "Mutual funds held beyond 12 months."),
                  R("Tax-free bonds", "tax free bond|tax-free bond", "Tax-free bonds - NHAI", "Tax-free bonds at amortised cost."),
                  R("Less: Provision for impairment of investments", "impairment of investment|diminution in value", "Provision for diminution", "Impairment allowance (credit balance).")],
    "BS_NC_TR": [R("Credit impaired (non-current)", "credit impaired non-current", "Doubtful retention", "Non-current receivables that are credit impaired.")],
    "BS_NC_LOANS": [R("Inter-corporate deposits (non-current)", "inter corporate deposit non-current|icd long term", "ICD - 3 years", "ICDs repayable after 12 months."),
                    R("Less: Allowance for doubtful loans (non-current)", "allowance for doubtful loans|provision for doubtful loans", "Provision for doubtful loans", "Loss allowance on loans (credit).")],
    "BS_NC_OFA": [R("Lease receivables (non-current)", "lease receivable", "Finance lease receivable", "Net investment in finance leases (lessor)."),
                  R("Derivative assets (non-current)", "derivative asset non-current|long term derivative", "Interest rate swap - asset", "Non-current derivative assets."),
                  R("Margin money deposits (non-current)", "margin money non-current|margin money > 12", "Margin money - long term", "Margin money beyond 12 months.")],
    "BS_NC_OA": [R("Advances to suppliers (non-current)", "advance to supplier non-current|long term advance to vendor", "Long term advance", "Non-capital advances beyond 12 months.")],
    "BS_INV": [R("Packing materials", "packing material stock|packing materials inventory", "Packing material stock", "Packing materials on hand."),
               R("Scrap", "scrap stock|scrap inventory", "Scrap stock", "Scrap at net realisable value."),
               R("Less: Provision for slow-moving and obsolete inventory", "obsolete|slow moving|slow-moving", "Provision for obsolete stock", "Write-down allowance (credit).")],
    "BS_C_INV": [R("Investments in bonds and debentures (current)", "bonds current|debentures current invest", "NCDs maturing in 6 months", "Debt instruments due within 12 months."),
                 R("Investments in equity instruments (FVTPL)", "equity fvtpl|trading equity|shares held for trading", "Listed shares - trading", "Equity held for trading.")],
    "BS_TR": [R("Unsecured, considered good - related parties", "receivable from related|debtors - related|due from subsidiary", "Debtors - group companies", "Trade dues from related parties."),
              R("Secured, considered good", "secured debtor|secured receivable", "Debtors against LC", "Receivables backed by security."),
              R("Significant increase in credit risk", "significant increase in credit risk|sicr", "Debtors - SICR", "Receivables with significant increase in credit risk.")],
    "BS_CASH": [R("Balances with banks in EEFC accounts", "eefc", "EEFC account - USD", "Exchange earners' foreign currency accounts."),
                R("Stamps on hand", "stamps", "Stamps on hand", "Stamp papers on hand.")],
    "BS_BANK": [R("Balances held as security against borrowings", "lien|deposit under lien|security against borrowing", "FD under lien", "Deposits pledged against facilities.")],
    "BS_C_LOANS": [R("Less: Allowance for doubtful loans (current)", "allowance for doubtful loans current", "Provision for doubtful loans - current", "Loss allowance on current loans (credit).")],
    "BS_C_OFA": [R("Lease receivables (current)", "lease receivable current", "Finance lease receivable - current", "Lease receivable within 12 months."),
                 R("Receivable from related parties", "receivable from related party|due from related", "Due from holding company", "Non-trade receivables from related parties."),
                 R("Insurance claims receivable", "insurance claim receivable|claim lodged", "Insurance claim lodged", "Insurance claims admitted / receivable.")],
    "BS_CONTRACT_ASSETS": [R("Retention money (contract assets)", "retention money contract|retention receivable contract", "Retention - project", "Retention not yet unconditional.")],
    "BS_C_OA": [R("Gratuity fund - surplus of plan assets", "gratuity fund surplus|plan asset", "Gratuity fund surplus", "Net defined benefit asset."),
                R("Right to recover returned goods", "right to recover|returnable goods", "Right of return asset", "Asset for expected returns (Ind AS 115)."),
                R("Contract fulfilment costs", "contract fulfilment|contract cost asset", "Costs to fulfil contract", "Capitalised costs to obtain / fulfil contracts.")],
    "BS_ESC": [R("Add: Shares forfeited (amount originally paid up)", "shares forfeited|forfeited shares", "Forfeited shares", "Amount paid on forfeited shares."),
               R("Less: Calls unpaid", "calls unpaid|calls in arrears", "Calls in arrears", "Unpaid calls (deduction).")],
    "BS_OE": [R("Share application money pending allotment", "share application money|application money pending", "Share application money", "Money received pending allotment."),
              R("Money received against share warrants", "share warrant", "Warrants money", "Money received against warrants."),
              R("Equity component of compound financial instruments", "equity component|compound financial", "Equity component - CCDs", "Equity portion of compound instruments."),
              R("Revaluation surplus", "revaluation surplus|revaluation reserve", "Revaluation reserve", "Surplus on revaluation of PPE."),
              R("Debenture redemption reserve", "debenture redemption reserve|drr", "DRR", "Reserve for redemption of debentures."),
              R("Capital reserve", "capital reserve", "Capital reserve", "Capital reserve."),
              R("Statutory reserves", "statutory reserve|special reserve", "Special reserve u/s 36(1)(viii)", "Reserves required by statute."),
              R("Less: Treasury shares", "treasury share|esop trust shares", "Shares held by ESOP trust", "Own shares held (deduction)."),
              R("Foreign currency translation reserve", "translation reserve|fctr", "FCTR", "Translation of foreign operations.")],
    "BS_NC_BORR": [R("External commercial borrowings (secured)", "external commercial|ecb", "ECB - USD loan", "Foreign currency loans."),
                   R("Loans from financial institutions (secured)", "loan from financial institution|loan from nbfc|loan from fi", "Loan from NBFC", "Term loans from FIs / NBFCs."),
                   R("Deferred payment liabilities", "deferred payment|deferred sales tax loan", "Sales tax deferral loan", "Deferred credits / deferred tax loans."),
                   R("Liability component of compound financial instruments", "liability component|ccd liability", "Liability component - CCDs", "Debt portion of compound instruments."),
                   R("Unsecured loans from banks", "unsecured loan from bank|unsecured term loan", "Unsecured term loan", "Unsecured bank loans.")],
    "BS_C_BORR": [R("Packing credit / export credit", "packing credit|export credit|pcfc", "PCFC - USD", "Pre/post shipment credit."),
                  R("Bills discounted", "bills discounted|invoice discounting", "Bills discounted with bank", "Receivables discounted with recourse.")],
    "BS_NC_OFL": [R("Derivative liabilities (non-current)", "derivative liability non-current|swap liability", "IRS liability", "Non-current derivative liabilities."),
                  R("Financial guarantee obligations", "financial guarantee", "Corporate guarantee obligation", "Financial guarantee contracts (Ind AS 109)."),
                  R("Retention money payable (financial)", "retention money payable non-current", "Retention payable - long term", "Retention payable after 12 months.")],
    "BS_NC_PROV": [R("Provision for long-term service awards", "long service|service award", "Long service award", "Other long-term employee benefits."),
                   R("Provision for onerous contracts", "onerous contract", "Onerous contract provision", "Unavoidable costs exceeding benefits.")],
    "BS_NC_CONTRACT_LIAB": [R("Advances from customers (non-current)", "advance from customer non-current|long term customer advance", "Long term customer advance", "Advances to be settled after 12 months.")],
    "BS_NC_OL": [R("Deferred lease income", "deferred lease income|lease equalisation", "Lease equalisation reserve", "Operating lease income straight-lining (lessor)."),
                 R("Other non-current liabilities", "other non-current liabilit|other long term liabilit", "Other long-term liabilities", "Other non-financial liabilities beyond 12 months.")],
    "BS_TP_OTH": [R("Others - related parties", "creditors - related|payable to related|due to holding", "Creditors - group companies", "Trade dues to related parties.")],
    "BS_C_OFL": [R("Book overdraft", "book overdraft|cheques issued not presented", "Book overdraft", "Cheques issued in excess of bank balance."),
                 R("Unclaimed matured deposits", "unclaimed deposit|matured deposit", "Unclaimed deposits", "Matured deposits not claimed."),
                 R("Payable to related parties", "payable to related party|due to related", "Due to holding company", "Non-trade payables to related parties."),
                 R("Liability for expenses - accrued", "accrued expense|provision for expenses|outstanding expenses", "Outstanding expenses", "Accrued expenses.")],
    "BS_C_OL": [R("Advance received against sale of assets", "advance against sale of asset|advance for sale of land", "Advance for sale of land", "Advance received on asset disposal."),
                R("Unspent CSR liability", "unspent csr|csr payable", "Unspent CSR account", "Unspent CSR amount payable (Section 135)."),
                R("Income received in advance (non-contract)", "rent received in advance|income received in advance other", "Rent received in advance", "Other income received in advance.")],
    "BS_C_PROV": [R("Provision for bonus", "provision for bonus|bonus provision", "Provision for bonus", "Statutory bonus payable."),
                  R("Provision for expected sales returns", "sales return provision|expected returns", "Provision for returns", "Refund liability for expected returns."),
                  R("Provision for onerous contracts (current)", "onerous contract current", "Onerous contract - current", "Onerous contracts within 12 months.")],
    "BS_CONTRACT_LIAB": [R("Customer loyalty and refund liabilities", "loyalty|refund liabilit", "Loyalty points liability", "Deferred revenue for loyalty / refunds.")],
    "BS_DTA": [R("MAT credit entitlement", "mat credit", "MAT credit", "Minimum alternate tax credit available.")],
    "PL_REV": [R("Sale of power", "sale of power|power sales|electricity sales", "Sale of electricity", "Revenue from sale of power."),
               R("Job work income", "job work income|conversion income", "Job work charges received", "Conversion / job work revenue."),
               R("Commission income (operating)", "commission income|commission received", "Commission received", "Agency commission."),
               R("Royalty income", "royalty income|royalty received", "Royalty received", "Royalty from licensing."),
               R("Government grants (operating)", "production linked incentive|pli income|operating grant", "PLI incentive", "Operating grants / incentives."),
               R("Less: Sales returns, discounts and rebates", "sales return|discount allowed|rebate", "Sales returns", "Deductions from revenue (debit).")],
    "PL_OI": [R("Interest on income tax refund", "interest on income tax refund|interest on refund", "Interest u/s 244A", "Interest received on tax refunds."),
              R("Gain on termination of leases", "gain on termination of lease|lease termination gain", "Lease termination gain", "Gain on lease modification / termination."),
              R("Provisions no longer required written back", "provision written back|provisions no longer required", "Provision written back", "Reversal of excess provisions."),
              R("Insurance claims received", "insurance claim received|insurance claims", "Insurance claim income", "Insurance claims settled."),
              R("Government grant income", "government grant income|grant income|subsidy income", "Capital subsidy released", "Grant income recognised."),
              R("Bad debts recovered", "bad debts recovered|recovery of bad", "Bad debts recovered", "Recovery of amounts written off.")],
    "PL_COMC": [R("Purchases of raw materials (periodic system)", "purchase of raw material|raw material purchase", "Purchases - RM", "Purchases when consumption is derived periodically.")],
    "PL_EMP": [R("Directors' remuneration", "directors remuneration|director remuneration|managerial remuneration", "MD remuneration", "Remuneration to whole-time directors."),
               R("Compensated absences", "compensated absences expense|leave salary", "Leave salary", "Leave encashment cost.")],
    "PL_FIN": [R("Interest on debentures", "interest on debenture|interest on ncd", "Interest on NCDs", "Interest on debentures."),
               R("Exchange differences regarded as borrowing costs", "exchange difference borrowing|exchange loss on borrowing", "Exchange loss on ECB", "Ind AS 23 exchange differences."),
               R("Unwinding of discount on provisions", "unwinding|discount on provision", "Unwinding - decommissioning", "Time value of provisions."),
               R("Interest on MSME dues", "interest on msme", "Interest to MSME suppliers", "Interest under MSMED Act.")],
    "PL_OTH": [(lab, "", kw, ex, ex) for lab, kw, ex in [
        ("Packing materials consumed", "packing material consumed|packing expense", "Packing expenses"),
        ("Sub-contracting and job work charges", "sub-contract|subcontract|job work charges paid|job work expense", "Job work charges"),
        ("Royalty", "royalty expense|royalty paid", "Royalty paid"), ("Security charges", "security charge|security services", "Security services"),
        ("Housekeeping and cleaning", "housekeeping|cleaning", "Housekeeping"), ("Water charges", "water charges|water", "Water charges"),
        ("Recruitment and training", "recruitment|training", "Training"), ("Directors' sitting fees", "sitting fee", "Sitting fees"),
        ("Research and development expenses", "research|r&d", "R&D expenses"), ("Bad debts written off", "bad debts written off|bad debt written", "Bad debts written off"),
        ("Impairment of non-financial assets", "impairment loss|impairment of asset", "Impairment loss"),
        ("Fair value loss on investments at FVTPL", "fair value loss|loss on mutual fund", "MTM loss"), ("Loss on sale of investments", "loss on sale of investment", "Loss on investments"),
        ("Brokerage and discount", "brokerage", "Brokerage"), ("Membership and subscription", "membership|subscription", "Subscriptions"),
        ("Postage and courier", "postage|courier", "Courier"), ("Vehicle running expenses", "vehicle running|fuel for vehicle|vehicle expense", "Vehicle running"),
        ("Software and IT expenses", "software expense|it expense|cloud subscription", "Software subscription"), ("Office expenses", "office expense", "Office expenses"),
        ("Hire charges", "hire charge|equipment hire", "Crane hire"), ("Testing and inspection", "testing|inspection", "Testing fees"),
        ("Fees, licences and regulatory charges", "licence fee|license fee|regulatory fee|filing fee", "ROC fees"),
        ("Penalties and fines", "penalt|fine paid", "Penalty"), ("Inventory written off", "inventory written off|stock written off", "Stock written off"),
        ("Lease rentals - short-term and low-value", "short-term lease|low value lease|lease rent", "Short-term lease rent")]],
    "PL_EXC": [R("Impairment (exceptional)", "exceptional impairment", "Impairment of plant (exceptional)", "Exceptional impairment loss."),
               R("Profit / (loss) on sale of business undertaking", "sale of undertaking|slump sale", "Slump sale gain", "Gain / loss on sale of a business.")],
    "PL_OCI_B": [R("Exchange differences on translation of foreign operations", "translation of foreign|exchange difference on translation", "FCTR movement", "Translation differences (reclassifiable)."),
                 R("Debt instruments through OCI", "debt instruments through oci|fvoci debt", "FVOCI debt gain", "Fair value changes on FVOCI debt.")],
}


EITHER_LINES = ("PL_CHINV", "PL_OCI", "PL_EXC", "BS_OE")


def row_normal(line, label, detail, nature):
    """Row-level normal balance: contra rows (accumulated depreciation, 'Less:' allowances) are the opposite side;
    rows that can be either side (inventory change, OCI items, reserves) are 'Either'."""
    side = "Dr" if nature == "debit" else "Cr"
    if line.startswith(EITHER_LINES):
        return "Either"
    if detail == "Accumulated depreciation" or label.lower().startswith("less"):
        return "Cr" if side == "Dr" else "Dr"
    return side


def main():
    lay = json.load(open(ROOT / "config/layouts/schedule3_div2_indas.json"))
    nature = {it["code"]: it["nature"] for s in lay["statements"].values() for it in s["items"] if it["type"] == "line"}
    face = {it["code"]: it["label"] for s in lay["statements"].values() for it in s["items"] if it["type"] == "line"}
    leaves, notes, nid, seen = [], [], 0, {}
    for sec, title, line, rows in NOTES:
        assert line in nature, line
        rows = list(rows) + EXTRA.get(line, [])
        key = title
        if key not in seen:
            nid += 1
            seen[key] = f"N{nid:02d}"
            notes.append({"note_id": seen[key], "section": sec, "title": title})
        n = seen[key]
        rcount = sum(1 for x in leaves if x["note_id"] == n)
        row_no, last_label = rcount, None
        for label, detail, kw, ex, desc in rows:
            if label != last_label:
                row_no += 1
            last_label = label
            suffix = ".G" if detail == G else ".D" if detail == D else ""
            mid = f"{n}.{row_no:02d}{suffix}"
            dlab = {G: "Gross", D: "Acc. depreciation"}.get(detail, "")
            leaves.append({"id": mid, "section": sec, "note_id": n, "note": title, "line_code": line, "face_line": face[line],
                           "row": label, "detail": detail, "normal": row_normal(line, label, detail, nature[line]),
                           "label": f"{mid} · {label}" + (f" › {dlab}" if dlab else "") + f"  ·  {title}",
                           "keywords": kw, "examples": ex, "description": desc})
    ids = [x["id"] for x in leaves]
    assert len(ids) == len(set(ids)), "duplicate ids"
    json.dump({"version": "1.0", "notes": notes, "leaves": leaves}, open(ROOT / "config/fs_master.json", "w"), indent=1, ensure_ascii=False)
    print(f"{len(notes)} notes, {len(leaves)} mappable rows")


if __name__ == "__main__":
    main()
