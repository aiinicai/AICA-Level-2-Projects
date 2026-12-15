# Universal Bank Statement — Nature of Transaction & Summary Prompt
### Version: V5 | Updated with Narration Guide + Section Labels + Zero-Missing-Transaction Rule

---

## YOUR JOB

I am giving you a raw bank statement in Excel or CSV format. Your task is:

1. Auto-detect the bank statement structure (header row, column positions)
2. Add a **"RECEIPTS"** section label row, then one column per Receipt category — and a **"PAYMENTS"** section label row, then one column per Payment category — so both sections are clearly marked
3. Fill the transaction amount in the correct category column for each row — **every single transaction must be categorised, no exceptions**
4. Create a **"Summary"** tab with total Receipts and total Payments by category using dynamic formulas

---

## STEP 1 — AUTO-DETECT THE BANK STATEMENT STRUCTURE

Bank statements from different banks have different formats. Before doing anything else, scan the file and identify:

### 1A — Find the Header Row
Skip all rows at the top that contain bank name, address, account details, balance info, statement date, etc. The actual transaction header row is the one that contains column names like:

- Date / Tran Date / Value Date / Transaction Date
- Narration / Particulars / Description / Details / Transaction Details
- Debit / Withdrawal / Dr / Dr Amount
- Credit / Deposit / Cr / Cr Amount
- Balance / Running Balance

Once you find this row, treat everything below it as transaction data.

### 1B — Map the Columns
Identify and note which column letter corresponds to each of these fields:

| Field | What to look for |
|---|---|
| Date | Transaction date column |
| Description | The narration / particulars / details column — this is the main text used for categorisation |
| Debit | Amount going OUT (payment). Could be a separate column OR a single "Amount" column with a "Dr/Cr" indicator column alongside it |
| Credit | Amount coming IN (receipt). Same note as above |
| Balance | Running balance column |

**Special case — Single Amount Column:** Some banks use one Amount column and a separate Dr/Cr or Type column to indicate direction. Treat the row as a Debit if the indicator says "Dr", "DR", "D", "Debit", "W", or "WDL". Treat as Credit if it says "Cr", "CR", "C", "Credit", "DEP".

### 1C — Identify Transaction Rows
Ignore any footer rows at the bottom (totals rows added by the bank, disclaimers, or any row where the Date column is blank or contains non-date text). Process only rows that have a valid date in the Date column.

---

## STEP 2 — ADD NATURE OF TRANSACTION COLUMNS WITH SECTION LABELS

After the last bank statement column, leave one blank column as a gap, then lay out the category columns as follows:

### Section Label — RECEIPTS
Insert a merged/labelled row or column header cell that clearly says **"RECEIPTS"** (bold, green background) immediately above the Receipt category column headers. This acts as a visual section divider so anyone reading the sheet can immediately identify which columns are for receipts.

Then add one column per Receipt category (from the client's category list at the bottom of this prompt). Label each column header with the exact category name. Apply a **light green background** to all Receipt category column headers.

### Section Label — PAYMENTS
After the last Receipt category column, leave one blank column as a gap, then insert a merged/labelled row or column header cell that clearly says **"PAYMENTS"** (bold, light red/salmon background) immediately above the Payment category column headers.

Then add one column per Payment category. Label each column header with the exact category name. Apply a **light red/salmon background** to all Payment category column headers.

**Implementation note:** The section labels ("RECEIPTS" / "PAYMENTS") should appear in the row immediately above the category column headers — i.e. if the column headers are in row 2, the section labels appear in row 1. Use merged cells spanning all columns in the respective section, or at minimum place the label in the first column of each section.

---

## STEP 3 — CATEGORISE EVERY TRANSACTION

### ⚠️ CRITICAL RULE — ZERO MISSING TRANSACTIONS
**Every single row with a valid date MUST be assigned to exactly one category column. No row may have all category columns blank. This is a hard requirement — not a guideline.**

If you finish categorisation and find any row with all category columns empty, you must assign it to **Suspense** before proceeding. Zero uncategorised rows is the only acceptable outcome.

---

### Categorisation Process — For Every Transaction Row:

**STEP A — Read and understand the description first.**
Before looking at any category, read the full description/narration and ask yourself:
- What type of transaction is this? (UPI transfer, cash deposit, interest credit, EMI, bill payment, online purchase, etc.)
- Who is the counterparty? (person name, merchant name, company, own account)
- What is the likely purpose? (living expense, business payment, self-transfer, investment, etc.)

**STEP B — Determine direction.**
Is this a Debit (money going OUT → Payment) or a Credit (money coming IN → Receipt)? Use the Debit/Credit columns (or Dr/Cr indicator column) to confirm.

**STEP C — Match using the Narration Guide below first.**
Consult the Master Narration Guide in Step 3A below. If the description contains any of the listed keywords or patterns, map it to the corresponding "Nature of Transaction" category shown in the guide.

**STEP D — If not in the guide, use your own judgement.**
Map to the best-fit category from the client's confirmed category list. The category name is a label for the economic substance — not a keyword filter.

**STEP E — If still unsure → Suspense.**
If after using both the guide and your own reasoning you cannot determine the nature of the transaction with reasonable confidence, assign it to **Suspense**. Never leave a row blank.

---

### 3A — MASTER NARRATION GUIDE (Use this as your primary reference)

This guide contains the most common bank narrations and their correct categories. Check this table before applying your own judgement.

| Sr. No. | Common Narration / Keywords | Example Narration | How to Identify | Nature of Transaction |
|---|---|---|---|---|
| 1 | INTEREST PAID / INT.PD / CREDIT INTEREST | INTEREST PAID TILL 30-SEP-2025 | Contains 'INTEREST', 'INT.PD', 'INT CREDIT', 'CREDIT INTEREST' | Bank Interest Income |
| 2 | INTEREST DEBITED / INT CHARGED / LOAN INTEREST | INTEREST CHARGED ON OD A/C FOR Q2-2025 | Contains 'INT CHARGED', 'INTEREST DEBITED', 'OD INTEREST' | Loan/OD Interest Expense |
| 3 | ANNUAL MAINTENANCE CHARGES / AMC / YEARLY MAINT | AMC CHARGES FOR DEBIT CARD 2025-26 | Contains 'AMC', 'ANNUAL MAINTENANCE', 'YEARLY MAINT' | Bank Charges |
| 4 | SMS ALERT CHARGES / SMS CHARGES / MOBILE ALERT | SMS ALERT CHARGES APR-JUN 2025 | Contains 'SMS', 'MOBILE ALERT' | Bank Charges |
| 5 | MIN BAL CHARGES / MINIMUM BALANCE PENALTY / NON-MAINT | PENAL CHARGES FOR NON-MAINTENANCE OF MIN BAL MAR-2025 | Contains 'MIN BAL', 'MINIMUM BALANCE', 'NON-MAINT', 'PENAL' | Bank Penalty |
| 6 | LOCKER RENT / LOCKER CHARGES / SAFE DEPOSIT | LOCKER RENT FOR FY 2025-26 LOCKER NO. 245 | Contains 'LOCKER' | Bank Charges |
| 7 | CHEQUE BOOK CHARGES / CHQ BOOK / CHEQUEBOOK ISSUE | CHEQUE BOOK ISSUE CHARGES - 25 LEAVES | Contains 'CHEQUE BOOK', 'CHQ BOOK', 'CHEQUEBOOK' | Bank Charges |
| 8 | DEBIT CARD CHARGES / CARD ISSUANCE / CARD REPLACEMENT | DEBIT CARD REPLACEMENT CHARGES - VISA PLATINUM | Contains 'CARD CHARGES', 'DEBIT CARD', 'CARD REPLACE' | Bank Charges |
| 9 | NEFT CHARGES / RTGS CHARGES / IMPS CHARGES | NEFT TRANSFER CHARGES FOR TXN REF 4528796 | Contains 'NEFT CHG', 'RTGS CHG', 'IMPS CHG' | Bank Charges |
| 10 | GST ON CHARGES / CGST / SGST / IGST ON BANK CHARGES | CGST ON SMS CHARGES @ 9% | Contains 'GST ON', 'CGST', 'SGST', 'IGST' | Bank Charges |
| 11 | DD CHARGES / DEMAND DRAFT ISSUE | DD ISSUE CHARGES DD NO. 784521 FAV ABC LTD | Contains 'DD CHARGES', 'DEMAND DRAFT' | Bank Charges |
| 12 | CHEQUE RETURN CHARGES / CHQ BOUNCE / ECS RETURN | CHEQUE RETURN CHARGES - INSUFFICIENT FUNDS CHQ NO. 456789 | Contains 'CHQ RETURN', 'BOUNCE', 'ECS RETURN', 'NACH RETURN' | Bank Penalty |
| 13 | DUPLICATE STATEMENT CHARGES / CERTIFICATE CHARGES | DUPLICATE STATEMENT ISSUE CHARGES FY 2024-25 | Contains 'DUPLICATE', 'STATEMENT CHARGES', 'CERTIFICATE' | Bank Charges |
| 14 | FOREX CHARGES / CURRENCY CONVERSION / CROSS BORDER | FOREX MARKUP CHARGES ON INTERNATIONAL TXN | Contains 'FOREX', 'CURRENCY CONV', 'CROSS BORDER' | Bank Charges |
| 15 | SALARY / SAL / WAGES / MONTHLY SALARY | NEFT-ACME TECHNOLOGIES PVT LTD-SAL MAR 2025 | Contains 'SALARY', 'SAL', 'WAGES'; Usually NEFT/RTGS from employer | Salary Income |
| 16 | BONUS / INCENTIVE / PERFORMANCE BONUS / VARIABLE PAY | NEFT-ACME TECH-PERFORMANCE BONUS Q4 FY25 | Contains 'BONUS', 'INCENTIVE', 'VARIABLE PAY' | Salary Income (Bonus) |
| 17 | ARREARS / ARREAR SALARY / SALARY REVISION ARREARS | NEFT-ACME TECH-SALARY ARREARS APR-SEP 2025 | Contains 'ARREARS', 'ARREAR' | Salary Arrears |
| 18 | COMMISSION RECEIVED / COMM CREDIT | NEFT-XYZ INSURANCE-COMMISSION OCT 2025 | Contains 'COMMISSION', 'COMM' | Commission Income |
| 19 | DIVIDEND / DIV CREDIT / INTERIM DIVIDEND | NEFT-NSDL-DIVIDEND-RELIANCE INDUSTRIES LTD | Contains 'DIVIDEND', 'DIV' | Dividend Income |
| 20 | FREELANCE / CONSULTING FEE / PROFESSIONAL FEE | NEFT-ABC CONSULTING-PROFESSIONAL FEE INV 2025-045 | Contains 'FREELANCE', 'CONSULTING', 'PROFESSIONAL FEE' | Professional Income |
| 21 | REFUND / CASHBACK / REVERSAL / TXN REVERSAL | UPI-REFUND-AMAZON SELLER SERVICES-REF452896 | Contains 'REFUND', 'CASHBACK', 'REVERSAL' | Refund / Reversal |
| 22 | MATURITY PROCEEDS / FD MATURITY / RD MATURITY | FD MATURITY PROCEEDS FD NO. 45678912 WITH INT | Contains 'MATURITY', 'FD MATURITY', 'RD MATURITY' | FD Investment Maturity |
| 23 | PENSION / PENSION CREDIT / RETIREMENT BENEFIT | NEFT-GOVT OF INDIA-PENSION MAR 2025 | Contains 'PENSION' | Pension Income |
| 24 | GRATUITY / LEAVE ENCASHMENT / PF WITHDRAWAL | NEFT-EPFO-PF FINAL SETTLEMENT | Contains 'GRATUITY', 'LEAVE ENCASH', 'PF WITHDRAWAL', 'EPFO' | Retirement / Settlement Income |
| 25 | UPI-<NAME>-RENT / HOUSE RENT / MONTHLY RENT | UPI-<NAME>-FEB 26 RENT | Contains 'RENT' at end of UPI narration | Rent Paid |
| 26 | RENT RECEIVED / RENT FROM TENANT | UPI-<NAME>-DEPOSIT-RENT FOR MAR 2025 | Contains 'RENT' with incoming credit | Rent Received |
| 27 | NEFT/RTGS-<NAME>-RENT / FLAT RENT | NEFT-MR SHARMA-HOUSE RENT APR 2025 | Contains 'RENT' in NEFT/RTGS description | Rent Paid / Received |
| 28 | SOCIETY MAINTENANCE / MAINTENANCE CHARGES / SOC MAINT | UPI-SUNSHINE CHS LTD-SOCIETY MAINTENANCE APR 2025 | Contains 'MAINTENANCE', 'SOCIETY', 'CHS', 'SOC MAINT' | Society Maintenance |
| 29 | DEPOSIT / SECURITY DEPOSIT / ADVANCE RENT | UPI-<NAME>-DEPOSIT | Contains 'DEPOSIT', 'SECURITY DEPOSIT', 'ADVANCE' with person name | Deposit Given/Received |
| 30 | BROKERAGE / BROKER FEE / AGENT COMMISSION | UPI-PROPERTY BROKER-BROKERAGE FOR FLAT RENT | Contains 'BROKERAGE', 'BROKER FEE', 'AGENT COMM' | Brokerage Expense |
| 31 | HOME LOAN EMI / HL EMI / HOUSING LOAN EMI | EMI-HOME LOAN A/C 98765432-SBI HOME LOANS | Contains 'HOME LOAN', 'HL EMI', 'HOUSING LOAN' | Home Loan EMI |
| 32 | CAR LOAN EMI / VEHICLE LOAN / AUTO LOAN EMI | EMI-AUTO LOAN A/C 87654321-HDFC BANK | Contains 'CAR LOAN', 'VEHICLE', 'AUTO LOAN' | Loan EMI |
| 33 | PERSONAL LOAN EMI / PL EMI / CONSUMER LOAN | SI-PERSONAL LOAN EMI A/C 76543210 APR 2025 | Contains 'PERSONAL LOAN', 'PL EMI', 'CONSUMER LOAN' | Personal Loan EMI |
| 34 | EDUCATION LOAN EMI / EDU LOAN / STUDENT LOAN | NACH-EDUCATION LOAN EMI-CREDILA FIN SERVICES | Contains 'EDUCATION LOAN', 'EDU LOAN', 'STUDENT' | Education Loan EMI |
| 35 | GOLD LOAN EMI / GL EMI / GOLD LOAN INTEREST | NACH-MUTHOOT FIN-GOLD LOAN INT A/C GL785421 | Contains 'GOLD LOAN', 'GL EMI', 'MUTHOOT', 'MANAPPURAM' | Gold Loan EMI |
| 36 | LOAN DISBURSEMENT / LOAN CREDIT / LOAN SANCTION | PERSONAL LOAN DISBURSEMENT A/C 76543210 RS 500000 | Contains 'LOAN DISB', 'LOAN CREDIT', 'LOAN SANCTION' | Loan Received |
| 37 | LOAN REPAYMENT / LOAN CLOSURE / FORECLOSURE | NEFT-FORECLOSURE AMT HOME LOAN A/C 98765432 | Contains 'LOAN REPAY', 'LOAN CLOSURE', 'FORECLOSURE' | Loan Repayment |
| 38 | CREDIT CARD PAYMENT / CC PAYMENT / CC BILL | NEFT-CREDIT CARD PMT-CARD ENDING 8845-ICICI BANK | Contains 'CREDIT CARD', 'CC PAYMENT', 'CC BILL', 'CARD PMT' | Credit Card Payment |
| 39 | BAJAJ FINSERV / HDFC CREDILA / TATA CAPITAL / NBFC EMI | NACH-BAJAJ FINANCE LTD-EMI A/C BF78542196 | NBFC/Fintech name with 'EMI' or 'NACH' | NBFC Loan EMI |
| 40 | NACH / NACH DEBIT / ECS DEBIT / STANDING INSTRUCTION | NACH-DR-HDFC LTD-HOME LOAN EMI-UMRN 4587213698745 | Starts with 'NACH', 'ECS', 'SI-'; auto-debit mandate | Auto-Debit (Loan/Insurance/SIP) |
| 41 | OVERDRAFT INTEREST / OD INT / CC LIMIT CHARGES | INT CHARGED ON OD LIMIT FOR Q3 2025 | Contains 'OD INT', 'OVERDRAFT', 'CC LIMIT' | Interest Expense |
| 42 | PROCESSING FEE / LOAN PROCESSING / DOCUMENTATION FEE | PROCESSING FEE - PERSONAL LOAN A/C 76543210 | Contains 'PROCESSING FEE', 'DOCUMENTATION FEE' | Loan Charges |
| 43 | ELECTRICITY / TATA POWER / MSEDCL / BESCOM / CESC / BSES | BIL-TATA POWER-CONSUMER NO 100456789-APR 2025 | Contains electricity provider name or 'ELECTRICITY' | Electricity Bill |
| 44 | GAS / MAHANAGAR GAS / IGL / ADANI GAS / PNG / LPG | UPI-MAHANAGAR GAS LTD-PNG BILL CONSUMER 987654 | Contains gas provider name, 'GAS', 'PNG', 'LPG' | Gas Bill |
| 45 | INDANE GAS / HP GAS / BHARAT GAS / LPG REFILL | UPI-INDIAN OIL-INDANE GAS REFILL BOOKING | Contains 'INDANE', 'HP GAS', 'BHARAT GAS', 'LPG REFILL' | LPG Gas Cylinder |
| 46 | WATER BILL / WATER SUPPLY / MUNICIPAL WATER / WATER TAX | BIL-PCMC WATER SUPPLY-CONSUMER NO W456789-MAR 2025 | Contains 'WATER', 'WATER SUPPLY', 'WATER TAX' | Water Bill |
| 47 | AIRTEL / JIO / VI / BSNL / RECHARGE / POSTPAID / PREPAID | UPI-BHARTI AIRTEL-POSTPAID BILL MOB 9876543210 | Contains telecom provider name or 'RECHARGE', 'POSTPAID' | Mobile / Telecom Bill |
| 48 | BROADBAND / WIFI / ACT FIBERNET / HATHWAY / TATA PLAY FIBER | UPI-ACT FIBERNET-BROADBAND BILL A/C 456123-APR 2025 | Contains 'BROADBAND', 'WIFI', 'FIBERNET', ISP name | Internet Bill |
| 49 | DTH / TATA PLAY / DISH TV / AIRTEL XSTREAM / SUN DIRECT | UPI-TATA PLAY LTD-DTH RECHARGE SUB ID 784512 | Contains 'DTH' or DTH provider name | DTH / Cable TV Bill |
| 50 | PROPERTY TAX / MUNICIPAL TAX / HOUSE TAX | NEFT-PCMC-PROPERTY TAX FY 2025-26 PROP ID 78452 | Contains 'PROPERTY TAX', 'MUNICIPAL TAX', 'HOUSE TAX' | Property Tax |
| 51 | SWIGGY / SWIGGY ORDER / BUNDL TECHNOLOGIES | UPI-BUNDL TECHNOLOGIES-SWIGGY ORDER 784521369 | Contains 'SWIGGY', 'BUNDL TECHNOLOGIES' | Food Expenses |
| 52 | ZOMATO / ZOMATO ORDER / ZOMATO LTD | UPI-ZOMATO LTD-ORDER 456789123-FOOD DELIVERY | Contains 'ZOMATO' | Food Expenses |
| 53 | RESTAURANT / HOTEL / CAFÉ / CANTEEN / DHABA | POS 425614XXXXXX7845 BARBEQUE NATION PUNE | Contains restaurant name, 'RESTAURANT', 'HOTEL', 'CAFÉ' | Food Expenses |
| 54 | DOMINOS / PIZZA HUT / KFC / MCDONALDS / BURGER KING / SUBWAY | UPI-JUBILANT FOODWORKS-DOMINOS ORDER 78945 | Contains fast food chain name | Food Expenses |
| 55 | STARBUCKS / CCD / THIRD WAVE / BLUE TOKAI | POS 425614XXXXXX7845 STARBUCKS COFFEE PUNE | Contains coffee chain name | Food Expenses |
| 56 | GROCERY / BIGBASKET / DMART / ZEPTO / BLINKIT / MORE | UPI-<NAME>-FOR GROCERY | Contains 'GROCERY' or grocery store/platform name | Food Expenses |
| 57 | DUNZO / INSTAMART / JIOMART / SWIGGY INSTAMART | UPI-DUNZO DIGITAL-DAILY ESSENTIALS ORDER | Contains quick-commerce platform name | Food Expenses |
| 58 | BAKERY / SWEET SHOP / HALDIRAMS / MONGINIS | POS 425614XXXXXX7845 HALDIRAMS PUNE | Contains bakery or sweet shop name | Food Expenses |
| 59 | DAIRY / MILK / AMUL / COUNTRY DELIGHT | UPI-COUNTRY DELIGHT-MONTHLY MILK SUBSCRIPTION | Contains 'DAIRY', 'MILK', dairy brand name | Food Expenses |
| 60 | VEGETABLES / FRUITS / SABZI / FISH / MEAT / CHICKEN | UPI-<NAME>-SABJI | Contains 'SABJI', 'VEGETABLES', 'FISH', 'MEAT', 'CHICKEN' | Food Expenses |
| 61 | AMAZON / AMZN / AMAZON PAY / AMAZON SELLER SERVICES | UPI-AMAZON SELLER SERVICES-ORDER 402-784-5214 | Contains 'AMAZON', 'AMZN' | Online Shopping |
| 62 | FLIPKART / FLIPKART INTERNET / FK INTERNET | UPI-FLIPKART INTERNET PVT LTD-ORDER OD4578963 | Contains 'FLIPKART', 'FK INTERNET' | Online Shopping |
| 63 | MYNTRA / AJIO / NYKAA / MEESHO / TATA CLIQ | UPI-MYNTRA DESIGNS-ORDER 784596321 | Contains fashion e-commerce platform name | Online Shopping |
| 64 | CROMA / RELIANCE DIGITAL / VIJAY SALES / POORVIKA | POS 425614XXXXXX7845 CROMA ELECTRONICS PUNE | Contains electronics retail store name | Electronics Purchase |
| 65 | POS PURCHASE / ECOM PURCHASE / CARD PAYMENT | POS 425614XXXXXX7845 SHOPPERS STOP PUNE 15APR25 | Starts with 'POS' or 'ECOM PUR'; shows card number & merchant | POS / Card Purchase |
| 66 | SNAPDEAL / SHOPCLUES / FIRSTCRY / LENSKART | UPI-FIRSTCRY-ORDER FC784521 | Contains niche e-commerce platform name | Online Shopping |
| 67 | RELIANCE RETAIL / BIG BAZAAR / SPAR / STAR BAZAAR | POS 425614XXXXXX7845 RELIANCE RETAIL PUNE | Contains large retail chain name | Online Shopping |
| 68 | DECATHLON / SPORTS / NIKE / ADIDAS / PUMA | POS 425614XXXXXX7845 DECATHLON HINJEWADI PUNE | Contains sports brand or store name | Online Shopping |
| 69 | JEWELLERY / TANISHQ / KALYAN / MALABAR GOLD / PNG | POS 425614XXXXXX7845 TANISHQ PUNE | Contains jewellery store name or 'JEWELLERY' | Jewellery Purchase |
| 70 | IRCTC / TRAIN TICKET / RAILWAY / RAIL BOOKING | UPI-IRCTC-TRAIN TICKET PNR 4521789632 | Contains 'IRCTC', 'TRAIN', 'RAILWAY', 'RAIL' | Travelling Expenses |
| 71 | FLIGHT / INDIGO / SPICEJET / AIR INDIA / VISTARA / AKASA | UPI-GOIBIBO-INDIGO FLIGHT BLR-DEL 15APR | Contains airline name or 'FLIGHT' | Travelling Expenses |
| 72 | MAKEMYTRIP / GOIBIBO / CLEARTRIP / YATRA / IXIGO / EASEMYTRIP | UPI-MAKEMYTRIP-FLIGHT BOOKING REF MMT784512 | Contains travel portal name | Travelling Expenses |
| 73 | OLA / UBER / RAPIDO / AUTO / MERU / BLUESTAR | UPI-OLACABS-RIDE OLA PUNE 15APR25 | Contains cab/ride service name | Travelling Expenses |
| 74 | BUS TICKET / REDBUS / ABHIBUS / APSRTC / MSRTC / KSRTC | UPI-REDBUS-BUS TICKET PUNE-GOA 15APR25 | Contains 'BUS', bus platform, or state transport name | Travelling Expenses |
| 75 | METRO / METRO RECHARGE / DMRC / MMRC / BMRC | UPI-PUNE METRO-SMART CARD RECHARGE RS 500 | Contains 'METRO', metro operator name | Travelling Expenses |
| 76 | PETROL / FUEL / IOCL / BPCL / HPCL / DIESEL / CNG | POS 425614XXXXXX7845 IOCL PETROL PUMP PUNE | Contains fuel provider, 'PETROL', 'FUEL', 'DIESEL', 'CNG' | Fuel Expenses |
| 77 | FASTAG / TOLL / TOLL PLAZA / NHAI / HIGHWAY TOLL | FASTAG-TOLL PLAZA-KHED SHIVAPUR TOLL-RS 85 | Contains 'FASTAG', 'TOLL', 'NHAI' | Travelling Expenses |
| 78 | PARKING / PARKING CHARGES / PARK+ / GET MY PARKING | UPI-PARK PLUS-PARKING CHARGES ATUL NAGAR PUNE | Contains 'PARKING', parking app name | Parking Charges |
| 79 | HOTEL / OYO / TREEBO / BOOKING.COM / AIRBNB / AGODA | UPI-OYO ROOMS-HOTEL BOOKING CONF 784521 | Contains hotel name or booking platform | Hotel / Accommodation |
| 80 | UPI-<NAME>-TICKET FOR GOA / TICKET FOR TRIP / TRAVEL | UPI-<NAME>-7TH TICKET FOR GOA | Contains 'TICKET FOR', destination name, 'TRAVEL', 'TRIP' | Travelling Expenses |
| 81 | VISA FEE / PASSPORT FEE / TRAVEL INSURANCE | NEFT-BLS INTERNATIONAL-UK VISA APPLICATION FEE | Contains 'VISA FEE', 'PASSPORT', 'TRAVEL INSURANCE' | Travel Documentation |
| 82 | LUGGAGE / TRAVEL ACCESSORIES / SAMSONITE / VIP | POS 425614XXXXXX7845 VIP INDUSTRIES PUNE | Contains luggage brand or 'LUGGAGE', 'TRAVEL ACCESS' | Travel Shopping |
| 83 | LIC / LIFE INSURANCE / LIC PREMIUM / TERM PLAN | NACH-LIC OF INDIA-PREMIUM POLICY NO 12345678 | Contains 'LIC', 'LIFE INSURANCE', 'TERM PLAN' | Life Insurance Premium |
| 84 | HEALTH INSURANCE / STAR HEALTH / ICICI LOMBARD / NIVA BUPA | NACH-STAR HEALTH INS-PREMIUM POLICY SH784521 | Contains 'HEALTH INSURANCE', health insurer name | Health Insurance Premium |
| 85 | VEHICLE INSURANCE / MOTOR INSURANCE / CAR INS / BIKE INS | UPI-ICICI LOMBARD-MOTOR INS POLICY MV7845 | Contains 'VEHICLE INS', 'MOTOR INS', 'CAR INS' | Vehicle Insurance Premium |
| 86 | HOME INSURANCE / PROPERTY INSURANCE / FIRE INSURANCE | NACH-HDFC ERGO-HOME INSURANCE PREMIUM 2025-26 | Contains 'HOME INS', 'PROPERTY INS', 'FIRE INS' | Home Insurance Premium |
| 87 | INSURANCE CLAIM / CLAIM SETTLEMENT / TPA PAYMENT | NEFT-STAR HEALTH INS-CLAIM SETTLEMENT CLM784521 | Contains 'CLAIM', 'SETTLEMENT', 'TPA' | Insurance Claim Received |
| 88 | ACCIDENT INSURANCE / PERSONAL ACCIDENT / PA COVER | NACH-BAJAJ ALLIANZ-PA COVER PREMIUM | Contains 'ACCIDENT INS', 'PA COVER' | Accident Insurance Premium |
| 89 | SIP / SYSTEMATIC INVESTMENT / MF PURCHASE / MUTUAL FUND | NACH-SBI MUTUAL FUND-SIP FOLIO 784521 APR 2025 | Contains 'SIP', 'MUTUAL FUND', 'MF PURCHASE', 'SYSTEMATIC' | Mutual Fund Investment (SIP) |
| 90 | LUMP SUM MF / MF ADDITIONAL PURCHASE | NEFT-HDFC MUTUAL FUND-LUMP SUM INV FOLIO 456321 | Contains 'LUMP SUM', 'MF ADDITIONAL', 'ONE TIME MF' | Mutual Fund Investment (Lump Sum) |
| 91 | MF REDEMPTION / MUTUAL FUND REDEMPTION / SWP | NEFT-NIPPON INDIA MF-REDEMPTION FOLIO 789456 | Contains 'REDEMPTION', 'SWP', 'MF REDEEM' | Mutual Fund Redemption |
| 92 | ZERODHA / GROWW / UPSTOX / ANGEL ONE / KITE / 5PAISA | UPI-ZERODHA BROKING-FUND TRANSFER TO TRADING | Contains broker/platform name | Stock / Trading Investment |
| 93 | FD / FIXED DEPOSIT / TERM DEPOSIT / FD BOOKING | FD BOOKED A/C FD78451296 RS 200000 365 DAYS @7.1% | Contains 'FD', 'FIXED DEPOSIT', 'TERM DEPOSIT' | Fixed Deposit Booked |
| 94 | RD / RECURRING DEPOSIT / RD INSTALLMENT | SI-RD INSTALLMENT A/C RD456321 RS 5000 APR 2025 | Contains 'RD', 'RECURRING DEPOSIT' | Recurring Deposit |
| 95 | PPF / PUBLIC PROVIDENT FUND / PPF CONTRIBUTION | NEFT-PPF A/C 78451236-ANNUAL CONTRIBUTION FY25-26 | Contains 'PPF', 'PUBLIC PROVIDENT' | PPF Investment |
| 96 | NPS / NATIONAL PENSION / PENSION FUND / PRAN | NEFT-NPS TRUST-CONTRIBUTION PRAN 1145789632 | Contains 'NPS', 'PENSION FUND', 'PRAN' | NPS Investment |
| 97 | GOLD / SOVEREIGN GOLD BOND / SGB / DIGITAL GOLD | NEFT-RBI-SGB 2025-26 SERIES I SUBSCRIPTION | Contains 'GOLD', 'SGB', 'DIGITAL GOLD' | Gold Investment |
| 98 | NSC / NATIONAL SAVINGS CERTIFICATE / KVP / SCSS | POST OFFICE-NSC PURCHASE CERT NO NSC784521 | Contains 'NSC', 'KVP', 'SCSS', 'NATIONAL SAVINGS' | Post Office Investment |
| 99 | SUKANYA SAMRIDDHI / SSY / SSA DEPOSIT | NEFT-SSY A/C 7845126398-DEPOSIT FY25-26 | Contains 'SUKANYA', 'SSY', 'SSA' | Sukanya Samriddhi Investment |
| 100 | SHARE PURCHASE / EQUITY PURCHASE / IPO APPLICATION | NEFT-ZERODHA-EQUITY PURCHASE-REF EQ784521 | Contains 'SHARE', 'EQUITY', 'IPO' | Equity / Share Investment |
| 101 | CRYPTO / WAZIRX / COINSWITCH / COINDCX | UPI-COINSWITCH-CRYPTO PURCHASE | Contains 'CRYPTO', crypto exchange name | Cryptocurrency Purchase |
| 102 | INCOME TAX / IT PAYMENT / TDS / SELF ASSESSMENT TAX | NEFT-OLTAS-INCOME TAX CHALLAN 280 FY25-26 | Contains 'INCOME TAX', 'IT PAYMENT', 'TDS', 'CHALLAN 280' | Income Tax Payment |
| 103 | ADVANCE TAX / ADVANCE IT PAYMENT | NEFT-OLTAS-ADVANCE TAX Q1 FY25-26 CHALLAN 280 | Contains 'ADVANCE TAX' | Advance Tax Payment |
| 104 | GST PAYMENT / GST CHALLAN / GSTN / CGST / SGST | NEFT-GSTN-GST PAYMENT CHALLAN APR 2025 | Contains 'GST PAYMENT', 'GST CHALLAN', 'GSTN' | GST Payment |
| 105 | TDS REFUND / IT REFUND / TAX REFUND | NEFT-IT DEPT-TDS REFUND AY 2025-26 | Contains 'TDS REFUND', 'IT REFUND', 'TAX REFUND' | Tax Refund Received |
| 106 | PROFESSIONAL TAX / PT / PTAX / PTRC | PROFESSIONAL TAX DEDUCTION MAR 2025 | Contains 'PROFESSIONAL TAX', 'PT', 'PTAX' | Professional Tax |
| 107 | STAMP DUTY / REGISTRATION FEE / SUB-REGISTRAR | NEFT-SUB REGISTRAR PUNE-STAMP DUTY FLAT PURCHASE | Contains 'STAMP DUTY', 'REGISTRATION FEE', 'SUB-REGISTRAR' | Stamp Duty / Registration |
| 108 | MUNICIPAL TAX / OCTROI / LOCAL BODY TAX / LBT | NEFT-PCMC-OCTROI PAYMENT INV OC784521 | Contains 'OCTROI', 'LOCAL BODY TAX', 'LBT', 'MUNICIPAL' | Local Body Tax |
| 109 | SCHOOL FEE / TUITION FEE / COLLEGE FEE / UNIVERSITY FEE | NEFT-DPS PUNE-SCHOOL FEE Q1 STD VIII ROLL 45 | Contains 'SCHOOL', 'TUITION', 'COLLEGE', 'UNIVERSITY', 'FEE' | Education Fee |
| 110 | COACHING / CLASSES / INSTITUTE / ACADEMY / TUITION | UPI-MAHESH TUTORIALS-COACHING FEE APR 2025 | Contains 'COACHING', 'CLASSES', 'INSTITUTE', 'ACADEMY' | Education Fee |
| 111 | UDEMY / COURSERA / UNACADEMY / BYJU'S / EDUREKA / SIMPLILEARN | UPI-UNACADEMY-SUBSCRIPTION ANNUAL PLAN | Contains ed-tech platform name | Education Fee |
| 112 | BOOK / STATIONERY / EXAM FEE / ADMISSION FEE | UPI-CROSSWORD BOOKS-TEXTBOOKS ORDER | Contains 'BOOK', 'STATIONERY', 'EXAM FEE', 'ADMISSION' | Education Fee |
| 113 | HOSTEL FEE / MESS FEE / LIBRARY FEE | NEFT-IIT BOMBAY-HOSTEL FEE SEM I 2025-26 | Contains 'HOSTEL', 'MESS FEE', 'LIBRARY FEE' | Education Fee |
| 114 | SCHOLARSHIP / FELLOWSHIP / STIPEND RECEIVED | NEFT-UGC-RESEARCH FELLOWSHIP STIPEND APR 2025 | Contains 'SCHOLARSHIP', 'FELLOWSHIP', 'STIPEND' as credit | Scholarship / Fellowship Income |
| 115 | HOSPITAL / CLINIC / DIAGNOSTIC / PATHOLOGY / LAB TEST | UPI-SRL DIAGNOSTICS-BLOOD TEST INV DG784521 | Contains medical facility keyword, 'DIAGNOSTIC', 'PATHOLOGY' | Medical Expenses |
| 116 | PHARMACY / MEDICAL STORE / 1MG / PHARMEASY / NETMEDS / APOLLO PHARMACY | UPI-PHARMEASY-MEDICINES ORDER PE784521 | Contains 'PHARMACY', pharmacy platform or store name | Medical Expenses |
| 117 | DOCTOR / DR. / CONSULTATION FEE / OPD / SPECIALIST FEE | UPI-DR RAJESH SHARMA-CONSULTATION FEE | Contains 'DOCTOR', 'DR.', 'CONSULTATION', 'OPD' | Doctor Consultation |
| 118 | APOLLO / FORTIS / MAX / MANIPAL / NARAYANA / RUBY HALL | POS 425614XXXXXX7845 RUBY HALL CLINIC PUNE | Contains hospital chain name | Medical Expenses |
| 119 | DENTAL / DENTIST / DENTAL CLINIC / ORTHODONTIST | UPI-DR PATEL DENTAL CLINIC-TREATMENT FEB 2025 | Contains 'DENTAL', 'DENTIST', 'ORTHODONTIST' | Medical Expenses |
| 120 | EYE / OPTICIAN / LENSKART / TITAN EYE / SPECTACLES | UPI-LENSKART-SPECTACLES ORDER LK784521 | Contains 'EYE', 'OPTICIAN', 'LENSKART', 'SPECTACLES' | Medical Expenses |
| 121 | GYM / FITNESS / CULT.FIT / YOGA / CROSSFIT / GOLD'S GYM | UPI-CULT FIT-GYM MEMBERSHIP APR-JUN 2025 | Contains fitness-related keyword or gym name | Health & Fitness |
| 122 | AMBULANCE / EMERGENCY / ICU / SURGERY FEE | NEFT-FORTIS HOSPITAL-ICU CHARGES ADMISSION 784521 | Contains 'AMBULANCE', 'EMERGENCY', 'ICU', 'SURGERY' | Emergency Medical |
| 123 | SERVICING / REPAIR / SERVICE CENTER / AMC (APPLIANCE) | UPI-<NAME>-SCOOTY SERVICING | Contains 'SERVICING', 'REPAIR', 'SERVICE CENTER' | Vehicle/Appliance Maintenance |
| 124 | SALON / PARLOUR / SPA / GROOMING / BARBER / HAIR CUT | UPI-JAWED HABIB SALON-GROOMING SERVICES | Contains 'SALON', 'PARLOUR', 'SPA', 'GROOMING', 'BARBER' | Personal Expenses |
| 125 | LAUNDRY / DRY CLEANING / PRESSTO / TUMBLEDRY | UPI-TUMBLEDRY-LAUNDRY ORDER LD784521 | Contains 'LAUNDRY', 'DRY CLEAN', laundry app name | Personal Expenses |
| 126 | TAILOR / STITCHING / ALTERATION / BOUTIQUE | UPI-<NAME>-STITCHING CHARGES FOR BLOUSE | Contains 'TAILOR', 'STITCHING', 'ALTERATION', 'BOUTIQUE' | Personal Expenses |
| 127 | MAID / DOMESTIC HELP / COOK / DRIVER / NANNY | UPI-<NAME>-MAID SALARY MAR 2025 | Contains 'MAID', 'DOMESTIC', 'COOK', 'DRIVER', 'NANNY' | Personal Expenses |
| 128 | FURNITURE / PEPPERFRY / URBAN LADDER / IKEA / GODREJ INTERIO | UPI-PEPPERFRY-FURNITURE ORDER PF784521 | Contains furniture store name or 'FURNITURE' | Furniture Purchase |
| 129 | PLUMBER / ELECTRICIAN / CARPENTER / PEST CONTROL / AC SERVICE | UPI-URBAN COMPANY-AC SERVICE BOOKING UC784521 | Contains 'PLUMBER', 'ELECTRICIAN', 'CARPENTER', 'PEST CONTROL' | Home Repair / Services |
| 130 | PAINT / HARDWARE / HOME IMPROVEMENT / ASIAN PAINTS | POS 425614XXXXXX7845 ASIAN PAINTS STORE PUNE | Contains 'PAINT', 'HARDWARE', 'HOME IMPROVEMENT' | Home Improvement |
| 131 | COURIER / DELHIVERY / BLUE DART / SPEED POST / DTDC / FEDEX | UPI-BLUE DART-COURIER BOOKING AWB 784521369 | Contains courier company name or 'COURIER', 'SPEED POST' | Courier / Delivery Charges |
| 132 | URBAN COMPANY / UC / HOME SERVICE / CLEANING SERVICE | UPI-URBAN COMPANY-DEEP CLEANING SERVICE | Contains 'URBAN COMPANY', 'HOME SERVICE', 'CLEANING' | Home Services |
| 133 | PET / VETERINARY / VET / PET FOOD / PET SHOP | UPI-HEADS UP FOR TAILS-PET SUPPLIES ORDER | Contains 'PET', 'VETERINARY', 'VET', pet store name | Pet Expenses |
| 134 | NETFLIX / HOTSTAR / PRIME VIDEO / SONY LIV / ZEE5 / MUBI | ECOM PUR-NETFLIX INDIA-MONTHLY SUBSCRIPTION | Contains OTT platform name | OTT Subscription |
| 135 | SPOTIFY / APPLE MUSIC / YOUTUBE PREMIUM / GAANA / JIOSAAVN | ECOM PUR-SPOTIFY INDIA-PREMIUM SUBSCRIPTION | Contains music platform name | OTT Subscription |
| 136 | NEWSPAPER / MAGAZINE / KINDLE UNLIMITED / SCRIBD | ECOM PUR-AMAZON KINDLE-KINDLE UNLIMITED SUB | Contains 'NEWSPAPER', 'MAGAZINE', 'KINDLE', 'SCRIBD' | OTT Subscription |
| 137 | MOVIE / PVR / INOX / BOOKMYSHOW / CINEPOLIS | UPI-BOOKMYSHOW-MOVIE TICKET PVR PUNE 2 SEATS | Contains 'MOVIE', 'PVR', 'INOX', 'BOOKMYSHOW' | Personal Expenses |
| 138 | GAMING / PLAYSTATION / STEAM / GOOGLE PLAY / APPLE APP | ECOM PUR-GOOGLE PLAY-IN APP PURCHASE | Contains gaming platform name or 'GAMING' | Personal Expenses |
| 139 | ICLOUD / GOOGLE ONE / DROPBOX / MICROSOFT 365 / CHATGPT | ECOM PUR-APPLE ICLOUD-200GB STORAGE PLAN | Contains cloud/software/AI subscription name | Software / Cloud Subscription |
| 140 | AMUSEMENT PARK / WATER PARK / IMAGICA / WONDERLA / ESSEL | UPI-IMAGICA-ENTRY TICKETS 4 ADULTS | Contains amusement/water park name | Personal Expenses |
| 141 | EVENT / CONCERT / SHOW / INSIDER.IN / PAYTM INSIDER | UPI-PAYTM INSIDER-CONCERT TICKET COLDPLAY PUNE | Contains 'EVENT', 'CONCERT', 'SHOW', event platform name | Personal Expenses |
| 142 | DONATION / CHARITY / TRUST / NGO / FOUNDATION | UPI-PM NATIONAL RELIEF FUND-DONATION | Contains 'DONATION', 'CHARITY', 'TRUST', 'NGO' | Donation / Charity |
| 143 | TEMPLE / MANDIR / CHURCH / MOSQUE / GURUDWARA / DEVASTHAN | UPI-SHREE SIDDHIVINAYAK TEMPLE TRUST-DONATION | Contains religious place name or keyword | Religious Donation |
| 144 | PM CARES / CM RELIEF / RELIEF FUND / DISASTER FUND | NEFT-PM CARES FUND-DONATION 2025 | Contains 'PM CARES', 'CM RELIEF', 'RELIEF FUND' | Government Relief Fund |
| 145 | TITHE / ZAKAT / DAAN / DAKSHINA / OFFERING | UPI-<NAME>-DAAN FOR PUJA / DAKSHINA | Contains 'TITHE', 'ZAKAT', 'DAAN', 'DAKSHINA' | Religious Offering |
| 146 | ATM WDL / ATM WITHDRAWAL / CASH WDL / NFS WDL / ATM-CASH | ATM-NFS-CASH WDL-SBI ATM HINJEWADI PUNE-15APR25 | Starts with 'ATM', contains 'WDL', 'CASH'; shows ATM location | Cash Withdrawal |
| 147 | CASH DEPOSIT / CDM DEPOSIT / CASH DEP AT BRANCH | CASH DEP-CDM-BRANCH PUNE CAMP-RS 50000-15APR25 | Contains 'CASH DEP', 'CDM', 'CASH DEPOSIT' | Cash Deposit |
| 148 | SELF / SELF TRANSFER / TRANSFER TO SELF / OWN A/C TRANSFER | NEFT-SELF-TO SBI A/C 45781236985-RS 100000 | Contains 'SELF' as beneficiary or same name in sender/receiver | Self Transfer (Inter-Account) |
| 149 | SWEEP IN / SWEEP OUT / AUTO SWEEP / FLEXI DEPOSIT | SWEEP OUT TO FD A/C FD784521-RS 50000 | Contains 'SWEEP IN', 'SWEEP OUT', 'AUTO SWEEP', 'FLEXI' | Auto Sweep FD |
| 150 | INTER-BANK TRANSFER / FUND TRANSFER / OWN TRANSFER | IMPS-OWN A/C TRANSFER-HDFC TO SBI-RS 25000 | Contains 'OWN TRANSFER', 'INTER-BANK', same person name | Inter-Bank Self Transfer |
| 151 | UPI-<NAME>-DEPOSIT / ADVANCE / SECURITY / LENDING | UPI-ASHA VERMA-DEPOSIT | Contains 'DEPOSIT', 'ADVANCE', 'SECURITY' with person name in UPI | Deposit / Advance Given or Received |
| 152 | NEFT / RTGS / IMPS TO <BENEFICIARY NAME> | NEFT-MR RAJESH KUMAR-A/C 4578963214-ICICI BANK | NEFT/RTGS/IMPS with beneficiary name, no specific purpose keyword — use name as Nature | [Beneficiary Name] |
| 153 | UPI-<NAME>-BIRTHDAY / GIFT / SHAGUN / WEDDING | UPI-PRIYA SHARMA-BIRTHDAY GIFT | Contains 'BIRTHDAY', 'GIFT', 'SHAGUN', 'WEDDING' | Gift |
| 154 | GOOGLE PAY / PHONEPE / PAYTM / MOBIKWIK / FREECHARGE | UPI-WALLET LOAD-PAYTM WALLET-RS 2000 | Contains payment app or wallet name | Wallet Load / UPI Transfer |
| 155 | UPI-<NAME> (No purpose/keyword mentioned) | UPI-RAHUL DESHMUKH-RAHUL@PAYTM-YESB-784521369852 | UPI transaction with person name but no purpose keyword — use the person's name as Nature | [Person Name] |
| 156 | PAYTM / PHONEPE / GPAY CASHBACK / UPI REWARD | UPI-PHONEPE-CASHBACK REWARD RS 50 | Contains 'CASHBACK', 'REWARD', 'SCRATCH CARD' | Cashback / Reward Income |
| 157 | PASSPORT / PASSPORT SEVA / MEA / EMBASSY | NEFT-PASSPORT SEVA KENDRA-PASSPORT APPLICATION FEE | Contains 'PASSPORT', 'PASSPORT SEVA', 'MEA' | Government Fee (Passport) |
| 158 | COURT FEE / LEGAL FEE / ADVOCATE / LAWYER / NOTARY | UPI-ADV PATIL-LEGAL CONSULTATION FEE | Contains 'COURT', 'LEGAL', 'ADVOCATE', 'LAWYER', 'NOTARY' | Legal Expenses |
| 159 | AADHAAR / PAN CARD / DRIVING LICENSE / RTO / VOTER ID | UPI-RTO PUNE-DRIVING LICENSE RENEWAL FEE | Contains ID document keyword, 'RTO' | Government Services |
| 160 | CHALLAN / TRAFFIC CHALLAN / E-CHALLAN / FINE | UPI-PUNE TRAFFIC POLICE-E-CHALLAN NO ECH784521 | Contains 'CHALLAN', 'TRAFFIC', 'E-CHALLAN', 'FINE' | Traffic Fine / Penalty |
| 161 | RERA / BUILDER / FLAT BOOKING / AGREEMENT | NEFT-ABC BUILDERS-FLAT BOOKING TOKEN AMOUNT | Contains 'RERA', 'BUILDER', 'FLAT BOOKING', 'AGREEMENT' | Property Purchase / Booking |
| 162 | GOVT SUBSIDY / DBT / DIRECT BENEFIT / LPG SUBSIDY | NEFT-GOVT OF INDIA-DBT LPG SUBSIDY MAR 2025 | Contains 'SUBSIDY', 'DBT', 'DIRECT BENEFIT' | Government Subsidy Received |
| 163 | INVOICE PAYMENT / CLIENT PAYMENT / PROJECT FEE | NEFT-XYZ CORP-INVOICE INV-2025-042 PAYMENT | Contains 'INVOICE', 'CLIENT', 'PROJECT FEE' | Business Income |
| 164 | OFFICE RENT / SHOP RENT / COMMERCIAL RENT | NEFT-MR PATIL-OFFICE RENT APR 2025 | Contains 'OFFICE RENT', 'SHOP RENT', 'COMMERCIAL' | Office/Business Rent |
| 165 | STAFF SALARY / EMPLOYEE SALARY / WAGES PAID | NEFT-EMP SALARY-RAHUL-APR 2025 | Contains 'STAFF SALARY', 'EMPLOYEE', 'WAGES PAID' | Employee Salary Expense |
| 166 | RAW MATERIAL / STOCK PURCHASE / INVENTORY / SUPPLIER | NEFT-ABC SUPPLIERS-RAW MATERIAL PURCHASE INV 784 | Contains 'RAW MATERIAL', 'STOCK', 'INVENTORY', 'SUPPLIER' | Business Purchase / Inventory |
| 167 | ADVERTISING / MARKETING / GOOGLE ADS / META ADS / PROMO | ECOM PUR-GOOGLE ADS-CAMPAIGN SPEND APR 2025 | Contains 'ADVERTISING', 'MARKETING', 'ADS', 'PROMO' | Marketing / Advertising Expense |
| 168 | DOMAIN / HOSTING / AWS / AZURE / SERVER / WEBSITE | ECOM PUR-AMAZON WEB SERVICES-MONTHLY HOSTING | Contains 'DOMAIN', 'HOSTING', 'AWS', 'AZURE', 'SERVER' | IT / Hosting Expense |
| 169 | REGISTRATION / LICENSE / TRADE LICENSE / FSSAI / SHOP ACT | NEFT-MCGM-SHOP ACT LICENSE RENEWAL FY25-26 | Contains 'TRADE LICENSE', 'FSSAI', 'SHOP ACT', 'REGISTRATION' | Business License / Registration |
| 170 | CA FEE / AUDIT FEE / ACCOUNTANT / TAX FILING FEE | UPI-CA DESHMUKH & ASSOCIATES-AUDIT FEE FY24-25 | Contains 'CA FEE', 'AUDIT', 'ACCOUNTANT', 'TAX FILING' | Professional Fee (CA/Audit) |
| 171 | PRINTING / XEROX / PHOTOCOPY / LAMINATION | UPI-SAGAR XEROX CENTER-PRINTING CHARGES | Contains 'PRINTING', 'XEROX', 'PHOTOCOPY', 'LAMINATION' | Printing / Stationery |
| 172 | FLOWERS / FLORIST / FERNS N PETALS / FNP | UPI-FERNS N PETALS-FLOWER BOUQUET ORDER FNP784 | Contains 'FLOWERS', 'FLORIST', 'FERNS N PETALS' | Flowers / Gift Expenses |
| 173 | PHOTOGRAPHY / PHOTOGRAPHER / STUDIO / ALBUM | UPI-STUDIO XYZ-PHOTOGRAPHY CHARGES EVENT | Contains 'PHOTOGRAPHY', 'PHOTOGRAPHER', 'STUDIO', 'ALBUM' | Photography / Event Expense |
| 174 | ASTROLOGY / PANDIT / POOJA / PUJA SAMAGRI / HAVAN | UPI-<NAME>-PANDIT JI FOR GRIHA PRAVESH PUJA | Contains 'PANDIT', 'POOJA', 'PUJA', 'HAVAN', 'ASTROLOGY' | Religious / Pooja Expenses |
| 175 | CHILD CARE / CRECHE / DAYCARE / PLAYSCHOOL | UPI-KIDZEE PRESCHOOL-MONTHLY FEE APR 2025 | Contains 'CRECHE', 'DAYCARE', 'PLAYSCHOOL', 'PRESCHOOL' | Child Care / Pre-School Fee |
| 176 | MOVING / PACKERS MOVERS / RELOCATION / AGARWAL PACKERS | UPI-AGARWAL PACKERS-HOUSE SHIFTING PUNE TO BLR | Contains 'PACKERS', 'MOVERS', 'RELOCATION', 'SHIFTING' | Relocation / Moving Expenses |
| 177 | WEDDING / MARRIAGE / BANQUET / CATERING / MANDAP | NEFT-HOTEL TAJ-BANQUET HALL BOOKING WEDDING 15MAY | Contains 'WEDDING', 'MARRIAGE', 'BANQUET', 'CATERING', 'MANDAP' | Wedding / Celebration Expenses |
| 178 | MUTUAL AID / CHIT FUND / KITTY PARTY / BACHAT GAT | UPI-<NAME>-CHIT FUND INSTALLMENT APR 2025 | Contains 'CHIT FUND', 'KITTY', 'BACHAT GAT', 'MUTUAL AID' | Chit Fund / Informal Savings |
| 179 | UNIDENTIFIED / NO KEYWORD / PERSON NAME ONLY | UPI-RAMESH JADHAV-RAMESH@YBLSBI-452178963 | No identifiable keyword; only person name & UPI ID — use name as Nature | [Person Name] |
| 180 | REVERSAL / FAILED TXN / TRANSACTION REVERSAL / REV | UPI REV-FAILED TXN-REF 784521369852-REVERSAL | Contains 'REVERSAL', 'REV', 'FAILED TXN' | Transaction Reversal |
| 181 | OKICICI / ONLY BANK CODE / NO READABLE TEXT | OKICICI-ICIC0000002-555126592369 | No identifiable keyword at all, narration is only codes/reference numbers | Suspense |
| 182 | CRED / CRED CLUB / CRED.UTILITY | UPI/CRED/cred.utility@a/payment on/AXIS BANK/... | Contains 'CRED', 'CRED.UTILITY', 'CREDCLUB' | Cred Payment |

---

### 3B — Key Categorisation Principles

- The category name and bank description will often share no common words — that is expected and normal
- When a narration is NEFT/RTGS/IMPS with only a person name and no purpose keyword → use the person's name as the Nature of Transaction label (map to the closest client category or Suspense)
- When a UPI narration has only a name and no keyword → use the person's name
- A "Contra" or "Self Transfer" is identified when the counterparty name matches the account holder's own name, or the account number is one of the client's own accounts
- Never force-fit an unclear transaction. If unsure → Suspense
- If a transaction could fit two categories, choose the more specific one

---

## STEP 4 — ADD A TOTALS ROW

Insert a new row immediately **above the header row** (the row with column names like Date, Particulars, Debit, Credit, etc.). In this Totals row:

- Column A: Write the label **"Total"**
- For each Debit column: `=SUM(DebitColumn_FirstDataRow:DebitColumn_LastDataRow)`
- For each Credit column: `=SUM(CreditColumn_FirstDataRow:CreditColumn_LastDataRow)`
- For each category column: `=SUM(CategoryColumn_FirstDataRow:CategoryColumn_LastDataRow)`

Use a sufficiently large range (e.g. up to row 5000) so it captures all transactions even in large bank statements.

Apply **bold formatting and a yellow background** to this Totals row.

---

## STEP 5 — BUILD THE SUMMARY TAB

Create a new sheet named **"Summary"** with the following layout:

**Rows 1–3: Title Block**
- Row 1, Cell A1: Client / Account Holder Name
- Row 2, Cell A2: Financial Year (e.g. "FY 25-26")
- Row 3: Blank

**Row 4 onwards: Summary Table**

Place two tables side by side — Receipts on the left, Payments on the right, with 2 blank columns as a gap between them.

**LEFT TABLE — Receipts Summary**

| Cell | Content |
|---|---|
| A4 | "Overall Receipts Summary" (bold) |
| B4 | =SUM of all Receipt category amounts below (grand total) |
| A5 | "Particulars" (bold header) |
| B5 | "Amt" (bold header) |
| A6 onwards | Each Receipt category name (one per row) |
| B6 onwards | Formula pulling from the category column's Totals row in the bank sheet |

**RIGHT TABLE — Payments Summary**
(Start in column that is 3 columns to the right of the last Receipt column)

| Cell | Content |
|---|---|
| [Right col]4 | "Overall Payment Summary" (bold) |
| [Right col+1]4 | =SUM of all Payment category amounts below (grand total) |
| [Right col]5 | "Particulars" (bold header) |
| [Right col+1]5 | "Amt" (bold header) |
| [Right col]6 onwards | Each Payment category name (one per row) |
| [Right col+1]6 onwards | Formula pulling from the category column's Totals row in the bank sheet |

**Formula Style for Summary Amounts**

Use direct cell references to the Totals row in the bank statement sheet:
```
='SheetName'!$XX$TotalsRowNumber
```
Or use SUM:
```
=SUM('SheetName'!XX_FirstDataRow:XX_LastDataRow)
```

This ensures the Summary is fully dynamic — it recalculates automatically when the bank statement data is changed.

---

## STEP 6 — IF THERE ARE MULTIPLE BANK SHEETS IN THE FILE

If the uploaded file already contains more than one bank account sheet, apply Steps 1–5 to each sheet separately.

In the Summary tab, show a separate sub-table for each bank account, plus a consolidated grand total at the top that sums across all accounts.

```
Row 1:  Client Name
Row 2:  FY

Row 4:  CONSOLIDATED RECEIPTS TOTAL   |   CONSOLIDATED PAYMENTS TOTAL

Row 7:  [Bank 1 Name] Receipts        |   [Bank 1 Name] Payments
Row 8:  Particulars | Amt             |   Particulars | Amt
Row 9+: [categories with formulas]    |   [categories with formulas]

[Blank rows]

[Bank 2 Name] Receipts                |   [Bank 2 Name] Payments
...and so on
```

---

## STEP 7 — FORMATTING

| Element | Formatting |
|---|---|
| Font | Arial or Calibri, size 10 for data, size 11 for headings |
| Header row (column names) | Bold, light grey or blue background |
| Totals row | Bold, yellow background |
| **"RECEIPTS" section label** | **Bold, green background, merged across all Receipt category columns** |
| **"PAYMENTS" section label** | **Bold, light red/salmon background, merged across all Payment category columns** |
| Receipt category column headers | Light green background |
| Payment category column headers | Light red / salmon background |
| Date column width | 13 |
| Description/Particulars column width | 45, with Wrap Text ON |
| Debit / Credit / Balance columns | 14 |
| Category columns | 14 |
| All amount cells | Number format: #,##0.00 |
| Freeze panes | Freeze header row + first column (Date) |
| Summary tab | Borders on all data cells, bold headers, green fill for receipts section, light red for payments section |

---

## STEP 8 — VERIFICATION (MANDATORY)

After completing the file, run these checks and report the results:

| Check | Formula |
|---|---|
| ✅ Total Credits == Sum of all Receipt categories | SUM(Credit column) - SUM(all Receipt category columns) should = 0 |
| ✅ Total Debits == Sum of all Payment categories | SUM(Debit column) - SUM(all Payment category columns) should = 0 |
| ✅ No formula errors | Scan for #REF!, #VALUE!, #NAME?, #N/A, #DIV/0! |
| ✅ Every transaction categorised | No row should have all category columns blank |

**If any check fails:**
- Difference ≠ 0: Add a highlighted note in the Summary tab: "⚠️ Difference of [X] found — please review Suspense entries"
- Formula errors: Fix all errors before delivering the file
- Uncategorised rows: Move those transactions to the Suspense category

---

## ⬇️ CLIENT CATEGORY LIST

*(Fill this section in before running the prompt — these are the categories confirmed with the client)*

**Important note:** The category names below are labels agreed with the client to describe the nature of their transactions. They are NOT keywords to search for in the bank description. First consult the Master Narration Guide in Step 3A above, then use your own understanding, then map to the closest matching client category below. If still unsure → Suspense.

**Client / Account Details**
- Client Name: [e.g. Rohan Mehta]
- Financial Year: [e.g. FY 25-26]
- Bank Account Name: [e.g. SBI - 9723]
- Account Holder's Own Account Numbers (for identifying Contra/Self transfers): [list all the client's own account numbers here]

---

### RECEIPT CATEGORIES
*(Money coming IN — Credits)*

List your categories below. For each one, give a brief description of what types of transactions belong there.

1. [Category Name] → Nature: [describe what this means — who sends this money, what is it for]
2. [Category Name] → Nature: [describe]
3. Suspense → Nature: Any credit that cannot be clearly identified after analysis

*Example (for reference — replace with your own):*
1. Cash Deposit → Nature: Physical cash deposited at bank branch or CDM machine
2. SB Interest → Nature: Savings bank interest credited by the bank
3. Friends & Family → Nature: Personal money received from friends or family members via UPI/NEFT/IMPS — individual person names, not companies
4. Self Trf → Nature: Transfer received from the client's own other bank account
5. Navkiran → Nature: Money received from Navkiran business entity
6. Lotus Jewellers → Nature: Receipts from Lotus Jewellers business
7. Rent → Nature: Rental income received
8. Zerodha → Nature: Payouts received from Zerodha trading/investment platform
9. Misc → Nature: Small identifiable credits that don't fit any other named category
10. Suspense → Nature: Credits that cannot be identified even after careful analysis

---

### PAYMENT CATEGORIES
*(Money going OUT — Debits)*

1. [Category Name] → Nature: [describe what this means — who receives this money, what is it for]
2. [Category Name] → Nature: [describe]
3. Suspense → Nature: Any debit that cannot be clearly identified after analysis

*Example (for reference — replace with your own):*
1. Navkiran LLP → Nature: Payments made to Navkiran LLP business entity
2. Contra → Nature: Transfer to the client's own other bank account (same person, different account)
3. Cred Club → Nature: Credit card bill payments made through the CRED app
4. Online Delivery → Nature: Food delivery, grocery delivery, quick commerce apps (Zomato, Swiggy, Zepto, Blinkit, etc.)
5. Tata Power → Nature: Electricity bill payment to Tata Power
6. Insurance → Nature: Insurance premium payments (LIC, HDFC Life, SBI Life, etc.)
7. Zerodha → Nature: Funds transferred to Zerodha trading account
8. Friends/ Family → Nature: Personal payments to friends or family members — individual persons not covered by any specific category above
9. Misc → Nature: Small identifiable expenses that don't fit any named category
10. Suspense → Nature: Debits that cannot be identified even after careful analysis

---

## OUTPUT FILE

Save the completed file as `[ClientName]_[BankName]_[FY]_Categorised.xlsx` with:
- The bank statement sheet(s) with all category columns added (RECEIPTS section label above receipt columns, PAYMENTS section label above payment columns)
- The Summary sheet
