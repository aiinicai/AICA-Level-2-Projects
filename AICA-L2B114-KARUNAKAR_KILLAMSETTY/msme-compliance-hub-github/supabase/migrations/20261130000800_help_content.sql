-- MSME Compliance Hub · help content generated from MSME_Compliance_Reference.docx
-- generated 2026-11-29 by scripts/import_help.py; existing articles are not overwritten

insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s1', 1, 'Purpose and summary', 'A buyer company must pay registered micro and small (MSE) manufacturing and service suppliers within the agreed credit period (maximum 45 days; 15 days if nothing is agreed in writing), or pay compound interest at 3 × the RBI bank rate and lose the tax deduction until payment. This reference consolidates every obligation that flows from purchases from MSMEs, how to classify vendors, how to disclose them in the annual report, and worked FAQs.

Scope: a listed, non-CPSE company with turnover above ₹250 crore; each group company applies the same rules to its own purchases.

| # | Compliance | Law | Applies to | Frequency / trigger |
|---|---|---|---|---|
| 1 | Pay within agreed credit (≤ 45 days) | MSMED Act Sec 15 | Micro & small (mfg/services) | Every invoice |
| 2 | Interest at 3 × bank rate, compounded monthly | MSMED Act Sec 16 | Same | On late payment |
| 3 | Interest not tax-deductible | MSMED Act Sec 23 | Same | Tax computation |
| 4 | Deduction only on payment if paid late | Sec 43B(h) IT Act 1961 → Sec 37(2)(g) IT Act 2025 | Same | Year-end |
| 5 | Form MSME-1 return to MCA | Companies Act Sec 405 order | Dues > 45 days | Half-yearly (30 Apr, 31 Oct) |
| 6 | Sec 22 note + Schedule III split and ageing | MSMED Act Sec 22, Schedule III | MSE dues | Annual accounts |
| 7 | Tax audit reporting | Form 3CD clauses 22, 26 | MSE dues | Annual |
| 8 | BRSR MSME and payables indicators | SEBI LODR Reg 34(2)(f) | Listed top 1,000 | Annual report |
| 9 | Onboard on a TReDS platform | MSMED Act Sec 9 notification S.O. 4845(E) | Companies > ₹250 cr turnover | One-time, ongoing |
| 10 | Settle MSME invoices via TReDS | MSMED Act Sec 15A (2026) | CPSEs now; others if notified | Watch notifications |

Medium enterprises and traders registered "for PSL only" are outside items 1–7, subject to the exceptions in sections 2 and 8.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['overview']::text[], array['overview']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s2', 2, 'MSME classification and Udyam', 'An enterprise is an MSME only if it manufactures goods or renders services and holds Udyam registration; classification uses investment and turnover together.

Limits from 1 April 2025 (both tests must be met):

| Category | Investment in plant & machinery / equipment | Turnover |
|---|---|---|
| Micro | ≤ ₹2.5 crore | ≤ ₹10 crore |
| Small | ≤ ₹25 crore | ≤ ₹100 crore |
| Medium | ≤ ₹125 crore | ≤ ₹500 crore |

### Key rules

- Udyam registration is permanent, self-declared and free; classification is refreshed annually from ITR and GST data linked to PAN.
- Reclassification timing: a change takes effect from 1 April of the year following the change (Notification S.O. 2119(E), 26 June 2020).
- Upward move (micro/small → medium): the enterprise keeps all non-tax benefits of its earlier category, including delayed-payment protection, for 3 years (S.O. 4926(E), 18 October 2022).
- Missing latest classification year: the last classification shown continues until the portal reclassifies, suspends or cancels the registration.
- Retail and wholesale traders: may register since the Office Memorandum of 2 July 2021, but only for priority sector lending. The certificate prints "Trading – For availing benefits of PSL ONLY". They are not "suppliers" for Sec 15–16.
- Medium enterprises: registered MSMEs, but Chapter V (Sec 15–24) protects only micro and small suppliers.
- Registration timing: Silpi Industries (2021) and Mahakali Foods (2023) held that benefits apply only to supplies after registration; NBCC (India) Ltd v. State of West Bengal, 2025 INSC 54 doubted this and referred the question to a three-judge bench (pending).

Who is a "supplier" under Sec 2(n): a micro or small enterprise that has filed its Udyam registration, engaged in manufacture or services. Only a supplier can invoke Sec 15–19.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['vendor']::text[], array['vendor.classification']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s3', 3, 'MSMED Act payment obligations', 'Interest starts the day after the agreed due date, not after day 45; 45 days is only the ceiling on what can be agreed.

### Sec 15 – when to pay

| Situation | Pay by | Interest runs from |
|---|---|---|
| Written agreement ≤ 45 days (e.g. 30) | Agreed date | Day after agreed date (day 31) |
| No written agreement | 15 days from acceptance | "Appointed day" – day after the 15 days (Sec 2(b)) |
| Agreement > 45 days (e.g. 90) | 45 days from acceptance (excess is void) | Day after day 45 |

Acceptance (Sec 2(a)): the day goods are delivered or services rendered. If the buyer objects in writing within 15 days, acceptance is the day the supplier removes the defect. No objection within 15 days = deemed acceptance on delivery.

Sec 16 – interest: compound interest with monthly rests at 3 × the RBI bank rate, notwithstanding any contract. Bank rate = MSF = repo + 0.25%. From the October 2026 MPC: repo 5.50%, bank rate 5.75%, so the MSME rate is 17.25% p.a. (about 18.7% effective). Use the rate in force for each period.

```
I = P\left[\left(1+\frac{3 \times BR}{12}\right)^{m}-1\right]
```

P = principal overdue, BR = bank rate, m = months of delay (pro-rate part months).

### Sec 17–19 – recovery and disputes

- Sec 17: buyer is liable for principal plus Sec 16 interest.
- Sec 18: supplier may refer the dispute to the Micro and Small Enterprises Facilitation Council (MSEFC) – conciliation, then arbitration. Since 15 October 2025 new cases are filed on the MSME ODR portal (odr.msme.gov.in). The 2026 amendment sets 90 days for mediation and 90 days for the award after pleadings; jurisdiction follows the supplier''s location.
- Sec 19: to challenge an award, the buyer must first deposit 75% of the amount.
- Sec 23: Sec 16 interest is never deductible for income tax.
- Sec 24: Sec 15–23 override any other law.

Penalties (MSMED Amendment Act 2026, new Sec 27/27A): a buyer contravening Sec 22 is warned first, then ₹10,000–₹50,000, then a fine of ₹50,000–₹1 lakh for repeat contraventions; minimums rise 10% every three years. Commencement to be confirmed from the Gazette.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['rate', 'rate', 'interest', 'interest', 'action', 'due']::text[], array['rate.multiplier', 'rate.bank_rate', 'interest.calc', 'interest.run', 'action.queue.interest', 'due.date']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s4', 4, 'Income-tax consequences', 'Any amount owed to a micro or small supplier that is unpaid beyond the Sec 15 date at year-end is deductible only in the year it is actually paid.

- Provision: Sec 43B(h) of the Income-tax Act, 1961 (from AY 2024-25), carried into Sec 37(2)(g) of the Income-tax Act, 2025 from 1 April 2026 with the same substance.
- Scope: expenditure payable to micro and small enterprises "referred to in Sec 15" – so traders (PSL only) and medium enterprises are outside.
- No ITR-date relief: unlike other 43B items, payment before the return due date does not save the deduction; it must be paid within the Sec 15 time limit.
- Capital creditors: not a revenue deduction, so 43B(h) has no direct effect; depreciation is unaffected.
- Interest under Sec 16: never deductible (MSMED Sec 23).
- Medium enterprise within the 3-year protection window: the 2022 notification covers non-tax benefits only, so tax treatment is unsettled – pay within 45 days to avoid the question.

Reporting: Form 3CD clause 22 (interest under MSMED Sec 16 not allowable) and clause 26 (sums covered by 43B, including 43B(h)). Under the 2025 Act, check the corresponding clauses of the revised tax audit form.

Example: Invoice ₹5,00,000 accepted 20 February 2026, PO credit 30 days (due 22 March 2026), paid 15 April 2026. Not paid by the Sec 15 date → ₹5,00,000 disallowed in FY 2025-26, allowed in FY 2026-27. Sec 16 interest from 23 March to 15 April is also payable and not deductible.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['reports']::text[], array['reports.43BH']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s5', 5, 'Companies Act and financial statement disclosures', 'A company must file Form MSME-1 for any half-year in which an MSE payment stays pending beyond 45 days, and disclose MSE dues three ways in its annual accounts.

Form MSME-1 – Specified Companies (Furnishing of information about payment to MSE suppliers) Order, 2019, as amended 15 July 2024

| Item | Requirement |
|---|---|
| Who files | Companies with any MSE payment pending > 45 days from acceptance |
| Periods and due dates | April–September by 31 October; October–March by 30 April |
| Per supplier | Name, PAN; paid within 45 days (via TReDS / other mode, count and ₹); paid after 45 days; outstanding ≤ 45 days; outstanding > 45 days; reason for delay |
| Penalty for not filing | Sec 405(4): up to ₹20,000 plus ₹1,000 per day of default, capped at ₹3 lakh (company and officers) |

### Annual accounts (Ind AS, Schedule III Division II)

- Face of balance sheet / trade payables note: "Total outstanding dues of micro enterprises and small enterprises" separately from all other trade payables.
- Ageing schedule from the due date of payment: unbilled, not due, < 1 year, 1–2 years, 2–3 years, > 3 years, split into undisputed and disputed, MSME and others.
- MSMED Act Sec 22 note: (i) principal and interest unpaid at year-end; (ii) interest paid under Sec 16 with amounts paid after the appointed day; (iii) interest due for delay on amounts paid late; (iv) interest accrued and unpaid at year-end; (v) further interest remaining due in later years until paid (for the Sec 23 disallowance).
- Capital creditors: MSE dues within other financial liabilities are added to the Sec 22 principal and usually disclosed in a footnote.
- Deferred tax: a 43B(h) disallowance is a timing difference, so a deferred tax asset is recognised under Ind AS 12.

Practice point: the "MSME" rows of the Schedule III ageing are normally restricted to micro and small enterprises so they agree with the Sec 22 note; agree the policy with the statutory auditors.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['reports', 'reports', 'reports', 'reports']::text[], array['reports', 'reports.MSME1', 'reports.SEC22', 'reports.AGEING']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s6', 6, 'BRSR disclosure requirements', 'Listed companies in the top 1,000 by market capitalisation report four MSME- and supplier-linked BRSR indicators, and all four are BRSR Core metrics that need independent assessment or assurance once the company falls within the glide path.

Legal basis: SEBI LODR Reg 34(2)(f); BRSR format and BRSR Core under SEBI circular of 12 July 2023, as amended in December 2024 and March 2025.

| BRSR indicator | What is reported | BRSR Core attribute | Example FY 2025-26 | FY 2024-25 |
|---|---|---|---|---|
| P1, Essential Q8 | Days of accounts payable = (Accounts payable × 365) ÷ Cost of goods/services procured | Fairness in engaging with customers and suppliers | 35 days | 35 days |
| P1, Essential Q9 | Openness of business: purchases from trading houses % of total; number of trading houses; top-10 share | Openness of business | 16.30%; 1,689 houses; top 10 = 53% | 7%; 266; 82% |
| P8, Essential Q4 | % of input material (by value) sourced directly from MSMEs/small producers, and from within India | Enabling inclusive development | MSMEs 79.20%; India 97.36% | 27.39%; 95.46% |
| P8, Essential Q5 | Wages in rural, semi-urban, urban, metro locations as % of wage cost | Enabling inclusive development | Rural 40.16% | Semi-urban 51% |

### How BRSR differs from the MSMED Act disclosures

- Population: BRSR "MSMEs" includes medium enterprises and "small producers" (farmers, artisans, self-help groups); the Sec 22 note covers only micro and small.
- Measure: BRSR is a share of annual purchase value; Sec 22 and Schedule III are year-end balances.
- Traders: BRSR counts "directly sourced" inputs, so traders registered for PSL only and "trading houses" need a consistent policy – the 1,689 trading houses in P1 Q9 should not also be counted as MSME producers in P8 Q4 unless they have a valid manufacturing/services Udyam.
- Evidence: keep a vendor-wise working showing Udyam number, category and purchase value for the MSME percentage.

### Assurance and value chain

- BRSR Core assessment or assurance follows the glide path: top 150 (FY 2023-24), top 250 (FY 2024-25), top 500 (FY 2025-26), top 1,000 (FY 2026-27). Since March 2025 companies may choose an Industry Standards Forum "assessment" or "assurance".
- Check the company''s market-cap rank each year to confirm whether assessment or assurance is due; every top-1,000 company is in scope from FY 2026-27.
- Value-chain disclosures (partners ≥ 2% of purchases or sales) are voluntary for the top 250 from FY 2025-26.

Review flags in the example: MSME sourcing jumped from 27.39% to 79.20% and trading houses from 266 to 1,689; both need a documented basis before assurance.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['reports']::text[], array['reports.BRSR']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s7', 7, 'TReDS and the MSMED (Amendment) Act, 2026', 'A non-CPSE company with turnover above ₹250 crore today only has to be onboarded on a TReDS platform; routing MSME invoice settlement through TReDS is mandatory for CPSEs from 30 June 2026 and can be extended to other companies by notification.

What TReDS is: an RBI-authorised electronic platform where an MSME sells a buyer-accepted invoice to a bank or NBFC without recourse. Platforms: RXIL, M1xchange, Invoicemart, C2treds, DTX.

### How it works

- Buyer, MSME seller and financiers onboard (KYC, board resolution, DSC, NACH mandate).
- MSME (or buyer) uploads the invoice as a "factoring unit".
- Buyer accepts the amount and due date – an irrevocable obligation.
- Financiers bid; the MSME picks a rate (priced on the buyer''s credit).
- Financier pays the MSME, usually T+1.
- On the due date the platform debits the buyer via NACH and pays the financier.

### Obligations timeline

| Date | Instrument | Requirement |
|---|---|---|
| Nov 2018 | MSMED Sec 9 notification | Companies > ₹500 cr turnover and all CPSEs to onboard |
| 7 Nov 2024 | S.O. 4845(E) | Threshold cut to > ₹250 cr; onboard by 31 March 2025 |
| 30 Jun 2026 | Budget 2026-27 / PIB | CPSEs to settle MSME invoices via TReDS; disclose and obtain auditor certificate |
| Aug 2026 | MSMED (Amendment) Act, 2026 – Sec 15A | CPSEs must route MSME invoice settlement through TReDS; government may extend to other notified entities; notified entities disclose TReDS invoices |

A CPSE is a company in which the Central Government and/or other CPSEs hold more than 50% of the equity. A privately promoted company is not a CPSE.

### If Sec 15A is extended to private companies

- Settle all deductions, debit notes and quality claims before accepting on TReDS; acceptance cannot be withdrawn.
- Speed up GRN, quality inspection and MIRO so the 45-day clock is met.
- SAP: flag TReDS vendors, integrate upload/acceptance, exclude TReDS items from F110, reconcile NACH debits daily.
- Liabilities stay trade payables if paid on the original due date; check Ind AS 7/107 supplier-finance disclosures.
- Expect a disclosure schedule and an auditor''s certificate, as for CPSEs.
- Unregistered vendors cannot be routed; the rules will say how to treat them.
- Paying on the TReDS due date within 45 days also satisfies Sec 15 and 43B(h).

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['treds']::text[], array['treds']::text[], date '2026-11-29', true) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s8', 8, 'Vendor classification and Udyam verification', 'A vendor gets MSE treatment only if its Udyam certificate shows micro or small (or a recent upward move to medium) and its major activity is manufacturing or services, not "Trading – PSL only".

### vendor classification · 4 questions, 5 outcomes

Work down the questions in order; the first "yes" (or the first "no" on registration) decides the SAP tag.

### Treatment matrix

| Udyam shows | What the vendor supplies | SAP tag | Sec 15–16 / 43B(h) / MSME-1 / Sec 22 | Risk |
|---|---|---|---|---|
| Micro/Small, Manufacturing or Services | Anything | MSE – eligible | All apply | – |
| Medium, moved up from micro/small within 3 years | Anything | Medium – protected till (date) | Sec 15–16 apply; tax and reporting unsettled – pay ≤ 45 days | Medium |
| Medium (no recent upward move) | Anything | Non-MSE | None | Negligible |
| Trading – PSL only, trading NIC (45/46/47) | Goods for resale | Trader – PSL only | None | Negligible |
| Trading – PSL only, services NIC | Goods | Trader – PSL only | None | Low |
| Trading – PSL only, services NIC | Services (labour, transport, technical, booking) | Trader – PSL only, flagged | None on the certificate; pay ≤ 45 days and ask vendor to correct Udyam | Grey |
| Services/Manufacturing, trading NIC | Anything | MSE – eligible | All apply (trading argument only as a dispute defence) | Medium if ignored |
| No Udyam registration | Anything | Non-MSE | None until registered (supplies after registration are covered) | Low |
| Registration suspended or cancelled | Anything | Non-MSE from that date | None from that date | Low |

### Verifying a vendor

- Collect the Udyam number at onboarding (19 characters, UDYAM-XX-00-0000000).
- Verify on udyamregistration.gov.in/Udyam_Verify.aspx (CAPTCHA protected); save a PDF or screenshot with the date.
- Record: enterprise type by classification year, major activity, "PSL only" flag, NIC codes, date of registration.
- Re-verify every April and before high-value contracts.
- For scale, licensed APIs (Gridlines, IDfy, Cashfree, Decentro, HyperVerge, Attestr, AuthBridge) return the same fields; there is no free official API. Check data-protection terms (DPDP Act) before contracting.

### Worked checks done on 28 November 2026

| Udyam no. | Name | Type (latest year) | Major activity | NIC code | Conclusion |
|---|---|---|---|---|---|
| UDYAM-WB-09-0034537 | Air Voice Communication, Jalpaiguri | Micro (2025-26; 2026-27 not shown) | Trading – PSL only | 79900 reservation services | Non-MSE; services code mismatch to follow up |
| UDYAM-AS-03-0041485 | M/S Sunrise Enterprises, Guwahati | Micro (2026-27) | Trading – PSL only | 74909 professional/technical services | Non-MSE; services code mismatch to follow up |

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['vendor', 'vendor', 'vendor']::text[], array['vendor.status', 'vendor.sap_tag', 'vendor.verify']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s9', 9, 'Annual report disclosures: illustrative example and review points', 'In this illustrative example from a listed company''s FY 2025-26 accounts, standalone dues to micro and small enterprises rose 2.2× to ₹8,525.85 lakh at 31 March 2026, of which ₹549.82 lakh of trade payables were past due, while only ₹3.87 lakh of interest was shown as due. All amounts are ₹ lakh.

Standalone – Note 24 trade payables (p.196) and Note 25.2 (p.197)

| Particulars | 31 Mar 2026 | 31 Mar 2025 |
|---|---|---|
| Trade payables – micro and small enterprises | 8,148.50 | 3,536.88 |
| Trade payables – others | 16,777.45 | 14,765.53 |
| Capital creditors – micro and small (Note 25.2) | 377.35 | 415.75 |
| MSE trade payables: not due | 7,598.68 | 2,589.84 |
| MSE trade payables: overdue < 1 year | 522.70 | 947.04 |
| MSE trade payables: overdue 1–2 years | 27.12 | – |
| MSE disputed | – | – |

### Standalone – Note 49, Sec 22 disclosure (p.221)

| Particulars | FY 2025-26 | FY 2024-25 |
|---|---|---|
| Principal unpaid at year-end | 8,525.85 | 3,952.63 |
| Interest due on the above | 3.87 | 2.82 |
| Interest paid under Sec 16 | – | 4.70 |
| Amount paid beyond the appointed day | 1,277.81 | 329.58 |
| Interest due for delay (paid late) | – | – |
| Interest accrued and unpaid at year-end | 19.66 | 8.39 |
| Further interest due in later years (Sec 23) | – | – |

The principal ties: 8,148.50 + 377.35 = 8,525.85. Basis stated: suppliers identified from "intimation received from the suppliers".

Consolidated – Notes 23 and 24.2 (pp.267–268): MSE trade payables 12,969.00 (5,495.80); overdue < 1 year 840.58, 1–2 years 28.52; MSE capital creditors 1,766.27 (956.59). No separate Sec 22 table at group level.

### Review points for FY 2026-27

- ☐ Interest looks understated: 549.82 overdue and 27.12 overdue over a year imply interest of several lakh at 17.25%, against 3.87 shown. Reconcile the ageing''s "due date" with Sec 15 dates and document any withheld amounts.
- ☐ Fill the "interest due for delay" line: 1,277.81 was paid late but the line shows nil.
- ☐ Fill the Sec 23 line: 19.66 accrued and unpaid interest should normally appear as further interest remaining due.
- ☐ 43B(h): about ₹5.5 crore potentially disallowed for FY 2025-26; agree to Form 3CD and the deferred tax asset.
- ☐ MSME-1: reconcile the October 2025–March 2026 return (due 30 April 2026) with the overdue ageing.
- ☐ Supplier population: exclude PSL-only traders and medium enterprises (outside the 3-year window); chase vendors who have not declared status.
- ☐ BRSR consistency: support the 79.20% MSME sourcing figure and the jump to 1,689 trading houses.
- ☐ Drafting: correct "to the extend" and "recieved" in Note 49.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['reports']::text[], array['reports.review']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s10', 10, 'Controls, SOP and compliance calendar', 'The cheapest control is to pay every MSE and every grey-area vendor within 45 days of acceptance: it removes interest, tax disallowance and MSME-1 exposure regardless of classification disputes.

### Standard operating procedure

- Onboarding: collect Udyam certificate and a signed MSME declaration (category, activity, undertaking to report changes); verify on the portal; tag the SAP vendor master.
- Purchase order: state credit terms in writing, never above 45 days; record the MSE tag on the PO.
- Goods receipt and inspection: post GRN on delivery; raise any objection in writing within 15 days, or acceptance is deemed.
- Invoice booking (MIRO): payment terms in SAP = PO terms; due date computed from acceptance date, not invoice date.
- Payment run (F110): prioritise MSE items; daily report of MSE items due within 7 days.
- Exceptions: any MSE item past due → approval with reason; compute Sec 16 interest monthly and accrue it.
- Period-end: MSE ageing, interest accrual, 43B(h) schedule, deferred tax, MSME-1 data, Sec 22 note.
- Governance: quarterly MSE overdue report to the Audit Committee.

### SAP vendor master fields

| Field | Values |
|---|---|
| MSME status | MSE – eligible / Medium – protected till / Medium / Trader – PSL only / Not registered |
| Udyam number | UDYAM-XX-00-0000000 |
| Category and classification year | Micro/Small/Medium; e.g. 2026-27 |
| Major activity, NIC codes | Manufacturing/Services/Trading; codes |
| Verification date and evidence | Date; attachment link |
| Mismatch flag | Yes/No (trading flag vs services NIC) |

### Annual compliance calendar

| When | Action | Owner |
|---|---|---|
| April (first two weeks) | Re-verify Udyam for all MSME vendors; update tags and 3-year windows | Procurement / Vendor master |
| 30 April | File MSME-1 for October–March | Secretarial |
| May | Year-end Sec 22 note, Schedule III ageing, 43B(h) and deferred tax | Finance & Accounts |
| May–June | BRSR MSME sourcing %, accounts payable days, trading-house data | Sustainability / Finance |
| Before tax audit (Sept–Oct) | Form 3CD clauses 22 and 26 | Taxation |
| 31 October | File MSME-1 for April–September | Secretarial |
| Every MPC meeting (6 per year) | Update bank rate table for Sec 16 interest | Treasury |
| Quarterly | MSE overdue report to Audit Committee | CFO |
| Ongoing | Watch Sec 15A notifications on TReDS settlement | Secretarial / Treasury |

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['action', 'calendar', 'reports', 'reports']::text[], array['action.queue', 'calendar', 'reports.AC_PACK', 'reports.INTEREST_REGISTER']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s11', 11, 'FAQs with scenarios', 'Interest examples use 16.5% p.a. (3 × bank rate of 5.50%, in force before the October 2026 MPC) compounded monthly, with part months pro-rated; from October 2026 use 17.25%.

### A. Payment timelines and interest

- We agreed 30 days. Does interest start after 30 or 45 days? After 30. Goods accepted 1 April 2026, due 1 May, paid 20 June: interest on ₹10,00,000 runs 2 May–20 June (50 days) ≈ ₹23,043.
- The PO has no credit terms. What applies? 15 days. Same invoice: appointed day 17 April, interest to 20 June (65 days) ≈ ₹30,044. Always write the credit period into the PO.
- The vendor signed a 90-day credit clause. Are we protected? No. Anything beyond 45 days is void. Accepted 1 July, paid 29 September (day 90): interest runs 16 August–29 September (45 days) ≈ ₹20,720 on ₹10 lakh, and 43B(h) applies.
- Goods were defective. When does the clock start? Delivered 5 August, written objection 12 August, defect removed 25 August: acceptance is 25 August. With no written objection within 15 days, acceptance is deemed on 5 August.
- The vendor never asks for interest. Can we ignore it? No. Sec 16 applies notwithstanding any agreement; the supplier can claim it later before the MSEFC, and the interest must still be disclosed under Sec 22. A waiver letter does not remove the statutory liability.
- The bank rate changed while a bill was overdue. Which rate? Each period at the rate then in force: 16.5% up to the October 2026 change, 17.25% after it.
- We paid part of an overdue invoice. How is interest computed? On the outstanding balance for each period; the paid portion stops accruing from its payment date.
- Is interest on GST and on the TDS portion? Practice is to compute on the amount payable to the supplier: invoice value including GST, less TDS deducted and deposited in time. Confirm the policy with tax advisors.
- Retention money is released after the defect-liability period. Is that late payment? Grey area. Retention payable under a written contract is commonly treated as due on the contractual release date, but MSEFCs have read Sec 15 strictly. Keep retention terms explicit and pay promptly on release.

### B. Vendor status

- The certificate says Micro but "Trading – PSL only". Does Sec 15 apply? No. Example: Air Voice Communication (UDYAM-WB-09-0034537). Tag as Trader – PSL only.
- PSL-only trader, but its NIC code is a service and it does provide services to us. Certificate governs, so no MSE reporting; but pay within 45 days and ask it to correct the major activity. Once corrected to Services, it becomes an MSE for later supplies. Example: Sunrise Enterprises (UDYAM-AS-03-0041485, NIC 74909).
- A vendor moved from Small (2024-25) to Medium (2025-26). It keeps delayed-payment protection for 3 years from the upward change (to 31 March 2028). Pay within 45 days; tax treatment is unsettled.
- A vendor moved from Medium to Small during the year. The new status applies from 1 April of the following year; MSE treatment starts then.
- The latest classification year is missing on the portal. The last classification shown continues; get a self-declaration and ask the vendor to update Udyam.
- An unregistered vendor registers on Udyam mid-contract. Supplies after registration are covered. Whether earlier supplies are covered is before a three-judge Supreme Court bench (NBCC v. State of West Bengal); treat registration date as the cut-off until decided.
- The vendor gave us an Udyam number but no declaration. Verify on the portal; the certificate is sufficient evidence. Note 49 relies on supplier intimation, so verification also protects completeness.
- Transporters, labour contractors, consultants – are they MSEs? Yes if registered as micro or small for services. Freight and contract-labour bills are within Sec 15 like goods.

### C. Tax and reporting

- How much is disallowed under 43B(h) at year-end? Expenses owed to MSEs and unpaid beyond the Sec 15 date at 31 March. Example: overdue MSE trade payables of ₹549.82 lakh at 31 March 2026 (if all expense items) are disallowed for FY 2025-26 and deductible in FY 2026-27 when paid.
- We paid an overdue MSE bill on 10 April, before filing the return. Is the deduction saved? No. Unlike other 43B items, 43B(h) allows the deduction only in the year of payment.
- Do capital creditors attract 43B(h)? No deduction is claimed for capital purchases, so no disallowance; they still count for Sec 15–16, Sec 22 and MSME-1.
- When must we file MSME-1? For each half-year in which any MSE payment was pending beyond 45 days from acceptance: by 30 April and 31 October.
- Should medium enterprises appear in the Schedule III "MSME" ageing row? Normally no; keep the row consistent with Sec 22 (micro and small). Agree with auditors.
- Why does the BRSR MSME % differ from Sec 22? BRSR measures purchase value from MSMEs (including medium) and small producers; Sec 22 measures year-end dues to micro and small only. Example: purchases ₹1,000 crore, of which ₹600 crore from Udyam-registered micro/small/medium manufacturers and service providers and ₹50 crore from farmer groups → BRSR = 65%.
- How is BRSR accounts payable days computed? (Accounts payable × 365) ÷ cost of goods/services procured. Example: payables ₹250 crore, procurement ₹2,600 crore → 35 days.

### D. Disputes and TReDS

- A vendor files on the MSME ODR portal. What then? Online mediation (90 days), then MSEFC arbitration; the award must issue within 90 days of pleadings. To challenge it in court, the buyer must deposit 75% of the award first.
- Our PO says disputes go to Kolkata arbitration. Does that bind the MSE? No. Sec 18 overrides the arbitration clause, and the 2026 amendment gives jurisdiction based on the supplier''s location.
- If we pay through TReDS, are we compliant? Yes, if the TReDS due date is within the Sec 15 limit; the financier''s early payment to the vendor does not change our due date.
- Can we refuse to accept an invoice on TReDS? Yes before acceptance (for quality or quantity issues, raised in writing within 15 days); after acceptance the obligation is irrevocable.

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['faq']::text[], array['faq']::text[], date '2026-11-29', false) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on, open_point) values ('s12', 12, 'Open points, disclaimer and sources', '### Open points to confirm

- Commencement date of the MSMED (Amendment) Act, 2026 (Sec 15A, Sec 27/27A) and any notification extending TReDS settlement beyond CPSEs.
- Whether the 2026 substitution of Sec 7 changes the treatment of traders.
- Official text of the Ministry of MSME OMs of 2 July 2021, 3 September 2021 and 28 June 2024 on traders (the DC-MSME site could not be fetched).
- Outcome of the three-judge bench reference in NBCC (India) Ltd v. State of West Bengal (Civil Appeal 3705/2024).
- Tax treatment of medium enterprises within the 3-year non-tax-benefit window.
- The company''s market-cap rank for BRSR Core assessment/assurance each year.
- Current RBI bank rate after the December 2026 MPC.

Disclaimer: prepared from public sources for internal reference; not legal or tax advice. Confirm positions with the statutory auditors, tax advisors and the Company Secretary.

### Sources

- Udyam verification portal
- Udyam portal – S.O. 4926(E), 18 Oct 2022
- Taxmann – non-tax benefits for 3 years on upward change
- ICAI CA Journal – MSME liquidity reforms
- SCC Online – MSMED (Amendment) Act, 2026
- Angel One – TReDS mandate for CPSEs
- Taxmann – TReDS onboarding above ₹250 crore
- KPMG – MCA amends MSME-1 order (2024)
- Supreme Court – NBCC (India) Ltd v. State of West Bengal, 2025 INSC 54
- LiveLaw – Dalapathi Constructions v. State of AP
- Advocate Manish Jha – traders and the MSMED Act
- SEBI circular on BRSR Core, 12 July 2023
- SCC Online – RBI repo rate 5.50% (Oct 2026)

_Source: MSME Compliance Reference (29 Nov 2026). Not legal or tax advice – confirm with the statutory auditors, tax advisors and the Company Secretary._', array['open']::text[], array['open.points']::text[], date '2026-11-29', true) on conflict (id) do nothing;
insert into public.help_article (id, section_no, title, body_md, tags, help_keys, reviewed_on) values ('glossary', 13, 'Glossary and how the Hub calculates', $md$
### Terms
- **MSE** – micro or small enterprise with a manufacturing/services Udyam registration; the only suppliers protected by MSMED Act Sec 15–16.
- **MED-PROTECTED** – an enterprise that moved up from micro/small to medium; keeps MSE benefits for 3 years from 1 April of the year of the move.
- **TRADER-PSL** – trader registered on Udyam for priority-sector lending only; outside Sec 15–16.
- **UNVERIFIED** – Udyam number known only from the SAP tag (MSME01/02/03), not yet verified on the portal. Treated as in scope when the tag says micro or small.
- **Acceptance date** – delivery/service date; if a written objection is raised within 15 days, the date the defect is removed.
- **Appointed day** – acceptance date + agreed credit days (15 if none agreed, never more than 45). Interest runs from the next day.
- **Bank rate** – the RBI Marginal Standing Facility rate (repo + 0.25%). MSME interest = 3 × bank rate.
- **Monthly rests** – interest is added to the base each month and itself earns interest after that.

### How the Hub calculates interest
1. For each day of delay the Hub takes the bank rate in force that day from the approved rate master.
2. Interest for the month accrues on the unpaid principal plus interest added at earlier rests.
3. At each monthly rest the month's interest is added to the base.
4. Part months: setting *part_month_basis*. CALENDAR (default) rests on the monthly anniversary of the appointed day and pro-rates by days in that month; DAYS_30 rests every 30 days and pro-rates by 30 (this is the method used in the FAQ examples of the reference).
5. Part payments reduce the principal from the day after payment.

### Data sources
Vendor IDs (SAP BUT0ID), Udyam verification batch, open items, acceptance (GRN/QC), payments, purchases and interest paid are loaded from SAP or Excel under **Data uploads**.
$md$, array['glossary','interest'], array['glossary','interest.method','due.date'], date '2026-11-29') on conflict (id) do nothing;
