# Paper 03: Rule status, legal questions and conflicts

Research date: 25-12-2026.

**Owner's decision, 25-12-2026: build with the proposed defaults below.** They remain open to change; each is a rule or setting.

**Update, later on 25-12-2026.** You asked me to follow the ESIC and Income Tax sites, and to add earlier Gujarat rates.

- **ESI and overtime (L5): changed.** Overtime now counts for the contribution, but not for the Rs 21,000 cover test. ESIC says this on its [Wages page](https://esic.gov.in/wages) and in its [FAQ](https://esic.gov.in/attachments/files/faq.pdf). Both were written under the old ESI Act. Some commentary says the Code excludes overtime from both. It is one dated rule, `esi.overtime_in_contribution`.
- **Income tax.** The site refuses automated reading, so I used search extracts limited to official sites, not the full pages.

| Value | Found on official sites |
|---|---|
| No PAN: 20% or the slab rate, whichever is higher | Yes, [s.397(2)(b)](https://www.incometaxindia.gov.in/w/section-397-6) |
| s.123 limit 1,50,000 | Yes, [s.123](https://www.incometaxindia.gov.in/w/section-123-96) |
| s.126: 25,000, or 50,000 for a senior citizen; check-up 5,000 | Yes, [s.126](https://wm.incometaxindia.gov.in/w/section-126-92). Now loaded |
| Old regime: nil up to 2,50,000, and 5,00,000 from age 80 | Yes, [Finance Act 2026](https://www.incometaxindia.gov.in/documents/d/guest/finance-act-2026-pdf-1) |
| Old regime: nil up to 3,00,000 from age 60; 5%, 20% and 30% bands | **Only for the year before** |
| Surcharge 10, 15, 25, 37%; new regime at most 25% | **Only for the year before** |
| Rounding of tax to Rs 1 | **Not found** |

- **December 2025 to March 2026** use the Income-tax Act 1961 values for that year. HRA at 50% then covers four cities, not eight. Form names for that year are a Phase 4 matter.
- **Gujarat minimum wages** now run from 01-04-2025 (C7).
- **Earliest month:** December 2025. The labour codes began on 21-11-2025; earlier months follow the old laws, which are not built.

## 1. Limits of this research
**No value below has been checked against the Gazette. Every rule will load as `NOT VERIFIED`.**
labour.gov.in refused automated reading (error 403) and India Code returned no text. What follows rests on search summaries and professional commentary. Only you, or someone you name, can set a rule to "verified".

Status words: **Agrees** = commentary matches your brief. **Conflict** = sources differ. **Not checked** = no useful source found, or not searched.

## 2. Decisions needed before Phase 1
These change calculated figures. My proposed default applies if you simply approve.

| No. | Question | Why it matters | Proposed default |
|---|---|---|---|
| L1 | **September 2026, 50% rule and PF split together.** Test wages once for the whole month, or separately for each part? | Your example (10,000 / 20,000 / 10,000, PF at ceiling) gives PF 2,140 if tested once, 2,151 if tested by part | Whole month, because the Ministry FAQ is reported to test the 50% monthly |
| L2 | **Employer PF in the 50% test:** 12% only, or also EDLI and admin charges? | Your test figure of 21,277 needs 12% only. At 13% it would be 21,390 | 12% only |
| L3 | **Fraction of leave.** 270 / 20 = 13.5. Your test expects 13. Does the law round a half day up? | The Factories Act 1948 s.79 counted half a day or more as a full day. I could not read OSH Code s.32 to see whether that was kept. If it was, the answer is 14 | 13, as you specify, with rounding held as a rule |
| L4 | **Overtime inside the 50% test, and overtime rate.** Is the ordinary rate based on wages before or after the add-back? | Overtime raises wages, which could raise the overtime rate, which is circular | Rate uses wages before overtime; no loop |
| L5 | **ESI: does overtime count** for contribution and for the Rs 21,000 test? | It was counted for contribution but not coverage earlier. One commentary now excludes it from both | **Decided:** follow ESIC. In the contribution, out of the cover test |
| L6 | **ESI coverage test:** on gross, or on "wages" after the 50% rule? | A person on gross 30,000 may be covered under the new definition | Code "wages" |
| L7 | **EPS from 17-09-2026** for members earning 15,001 to 25,000 who were outside EPS | Moves up to 2,083 a month between EPS and EPF. Commentary warns against automatic conversion | Never convert automatically; list them for your decision |
| L8 | **Deductions above 50% of wages.** You ask for a warning. Does Code on Wages s.18 make it a hard limit, with the excess carried forward? | If so, a warning alone permits a breach | Warning, as you specify, plus a recorded acknowledgement by the approver |

**Added for Phase 3, 25-12-2026.** All rest on commentary, not the Gazette.

| No. | Question | What I found | Default used |
|---|---|---|---|
| L9 | On which day does the week start for the 48-hour test? | Not confirmed. The Factories Act 1948 used Saturday midnight, so Sunday | Sunday; a client setting |
| L10 | May compensatory off replace overtime pay? | One commentary says the employer cannot offer it instead of double pay ([Section 27](https://www.taxclue.in/blog/section-27-28-osh-code-2020-extra-wages-for-overtime-and-night-shifts/)) | **Off.** If you switch it on for a client, the worker must choose it, and time off is given at the overtime multiple |
| L11 | Work on a weekly off: is a substitute holiday also due? | Section 26(3) gives one within the month or the next two, where an exemption removes the weekly holiday ([Section 26](https://www.taxclue.in/blog/section-26-osh-code-2020-weekly-and-compensatory-holidays/)) | The hours count for overtime. A substitute day is given by hand, with a reason |
| L12 | Who is outside overtime (managers, supervisors above a wage limit)? | Not found | Everyone is included until HR marks a person, with a reason |
| L13 | When is earned leave credited, and what counts towards 180 days? | Lay-off, maternity and leave days reportedly count but earn nothing ([Section 32](https://www.taxclue.in/blog/section-32-osh-code-2020-annual-leave-with-wages/)) | Credited once 180 days are reached, then as days are worked. Paid leave counts towards the 180 |
| L14 | Refused leave carried from last year: is it used up first or last? | Not found | Last, so the unlimited part is kept longest |
| L15 | Leave of a person who joined after 1 January, or who left | A joiner reportedly qualifies after one-fourth of the days left in the year; a person who leaves is reportedly paid for leave due even below 180 days ([Section 32](https://www.taxclue.in/blog/section-32-osh-code-2020-annual-leave-with-wages/)) | Both followed. They are values in the central rule pack |

**Added for Phase 4, 25-12-2026.**

| No. | Question | What I found | Default used |
|---|---|---|---|
| L16 | Is an incentive "wages" for PF, ESI and the 50% test? | Not found | Chosen for each entry; "wages" is offered first, which is the more cautious choice for PF |
| L17 | Shift allowance | Not found | Treated like special allowance (client setting) |
| L18 | Pay for work on a paid holiday when the hours are not overtime | Not found | Monthly paid: nothing extra beyond overtime. Daily and hourly paid: holiday pay plus the ordinary hours worked |
| L19 | PF on arrears: which month and which return? | Not found | Worked out for the month the arrears belong to, in a separate supplementary file |
| L20 | TDS on arrears and other supplementary pay | Commentary not searched | The whole extra tax for the year is deducted when the arrears are paid. Relief is entered as an approved amount |
| L21 | Is there a limit on fines? | Not searched. The Code on Wages may set one | No limit is applied. The approver decides each fine |
| L22 | ESI zero-wage reason codes | **Conflict.** An [older template](https://www.scribd.com/document/61512359/MC-Template1) and [another guide](https://www.laabam.one/downloads/india-payroll/README-india-payroll-filing.txt) differ on codes 7 and above. Both give 0 none, 1 on leave, 2 left service | Only 0, 1 and 2 are used. Check them against the template on the ESIC portal |
| L23 | Minimum wage for "highly skilled" work | No Gujarat rate loaded | Compared with the skilled rate, with a warning |

**Added for Phase 5, 25-12-2026.** All from commentary or search summaries unless an official page is named.

| No. | Question | What I found | Default used |
|---|---|---|---|
| L24 | Exits before 21-11-2025 | The Codes start on that date | **Refused** by the program. Settle them outside it under the earlier Acts |
| L25 | Does service before 21-11-2025 count in full for gratuity under the Code? | **Not confirmed.** The [Ministry FAQ](https://labour.gov.in/sites/default/files/faqs_on_labour_codes.pdf), read in summary, applies the Code to exits from that date, on wages last drawn. [One guide](https://employmentlaw.lkslaw.com/gratuity-guide-2025) says the 1972 Act ran on until the central rules were notified | All service from joining counts, on the wages of the Code |
| L26 | Two working days or 30 days for gratuity? | The settlement rule says two working days; [section 53 commentary](https://employmentlaw.lkslaw.com/gratuity-guide-2025) allows 30 days, then simple interest | Gratuity is paid with the settlement in two working days. The 30-day date is shown. Interest is not worked out |
| L27 | Does leave encashment count in the 50% test, PF or ESI? | A government FAQ reportedly says it is not part of the allowances. The rest is open | Outside wages altogether |
| L28 | In which month does bonus enter the 50% test? | The [FAQ of 16-03-2026](https://bombaychamber.com/wp-content/uploads/2026/03/a4ccf4c6d97c4f1f36a6d83f8c64213d.pdf) counts statutory bonus. The month is not stated | The month in which it is paid. This can raise PF in that month |
| L29 | Leave encashment exemption | Income-tax Act 2025 s.19: least of Rs 25 lakh for life, the amount received, 10 months' average salary, and leave at up to 30 days a year ([department tutorial](https://incometaxindia.gov.in/tutorials/77.taxability-of-retirement-benefits.pdf)). The section itself could not be opened | Followed. "Salary" is Basic + DA. In service it is fully taxable. The tax exemption for heirs after death is not worked out separately |
| L30 | Bonus ceiling, and which establishments | 20 or more persons ([Taxmann](https://www.taxmann.com/post/blog/bonus-under-code-on-wages-2019-allocable-surplus-set-on-set-off/)). The same page says the wage ceiling was not prescribed at 20-07-2026; your brief gives 21,000 | 21,000. A warning below 20 employees |
| L31 | Minimum bonus | 8.33% or Rs 100, whichever is higher, reduced in proportion if not all working days were worked (same page) | Wages earned already reflect absence. Rs 100 is the floor |
| L32 | Days counted for the 30-day bonus test | Not found | Days worked and paid leave |
| L33 | An accounting year that starts before 21-11-2025 | Not found | The suite uses the Code for a year that **ends** on or after 21-11-2025. Earlier months are typed in |
| L34 | Contract labour licence | Needed from 50 contract workers; valid five years for a stated headcount ([KS&K](https://ksandk.com/labour-employment/contract-labour-licensing-osh-code/), [LKS](https://employmentlaw.lkslaw.com/contract-labour)) | At 50 a missing licence blocks the bill. An ended licence or too many workers needs the approver's confirmation |
| L35 | Core activity bar for contract labour | Reported in section 57, with exceptions | Not checked by the program |
| L36 | Time limits for data requests | Grievance: up to 90 days ([PIB](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf)). None found for other requests. Rights reportedly start on 13-05-2027 | 90 days for every request |
| L37 | Is employment a lawful ground without consent? | Section 7(i) not confirmed (see A6) | Payroll records use "employment and law". Consent is asked only for photos and for reminders |
| L38 | Retention periods | Not found (see A7) | 8 years after leaving for every data type. **Please give your own figures** |
| L39 | Gratuity of a person who died | Payable to the nominee | The payment is held, so that it is paid to the nominee by another mode |

**Added for Phase 6, 25-12-2026.** From search summaries of commentary; the official texts were not opened.

| No. | Question | What I found | Default used |
|---|---|---|---|
| L40 | PF and ESI due date | 15th of the next month: PF from [paragraph 28(3) of the 2026 Scheme](https://www.zoho.com/in/payroll/academy/taxes-and-compliance/epf-scheme-2026-guide.html), ESI from [regulation 31](https://treelife.in/compliance/esi-returns-and-challan-filing/). Guides differ on a 15th that is a holiday | 15th, with no extension for a holiday |
| L41 | Due date for tax deducted from salary | **Not found** for the Income-tax Rules 2026. Under the earlier rules: 7th of the next month, and 30 April for March | The earlier dates |
| L42 | Gujarat professional tax due date | **Conflict.** Monthly by the 15th in [one table](https://www.keka.com/compliance/forms/gujarat-professional-tax); [another](https://cleartax.in/s/professional-tax-gujarat) gives a quarterly payment for some employers and reverses the size test | 15th of the next month for every employer |
| L43 | Gujarat welfare fund due date | **Conflict** (section 3): 15th or last day of July and January | 15th, the earlier date |
| L44 | When is the employee's PF and ESI share deductible? | From tax year 2026-27 the test is reportedly the return due date, not the fund's date ([calcguru](https://calcguru.in/section-36-1-va-employee-contribution-disallowance/), section 29(1)(e)). Some articles still call it a proposal | The report shows both dates' facts: fund due date, date paid and days late. It does not say what is disallowed |
| L45 | Time limits after a data breach | First notice to the Board and to each affected person without delay, full report within 72 hours ([rule 7](https://www.taxmann.com/post/blog/personal-data-breach-intimation-rule-7-dpdp)). In force from 13-05-2027 | 72 hours from when the breach was found. The suite records the dates; it sends nothing to the Board |
| L46 | Dues to report under CARO clause (vii) | Undisputed dues unpaid at the year end for [more than six months from the date payable](https://www.taxclue.in/blog/caro-2020-clause-3-vii-viii-in-practice-statutory-dues-arrears-disputed-dues-and-income-surrendered-in-assessments/) | Counted in months from the due date. The suite does not know which dues are disputed |

**File formats.** None of these has been uploaded to a government portal or imported into Tally.

| File | Source | Status |
|---|---|---|
| PF ECR | 11 fields separated by `#~#`, agreed by [several](https://www.payrolltool.in/blog/pf-ecr-file-format) [guides](https://saachihrms.com/blog/pf-ecr-filing-guide-india) | No EPFO document seen |
| ESI contribution | Six columns, text cells, old Excel format: [Pocket HRMS](https://docs.pockethrms.com/report-generation/esi-return-file) | Check the heading row against the portal's own template |
| Form 138 | [Protean](https://tinpan.proteantech.in/downloads/e-tds/eTDS-download-regular.html) lists Q1 to Q3 format version 1.2. The Q4 format was still "expected to be released soon". Salary code 1002 for non-government employees | **Data workbook only**, for entry in the official utility. It is not a file for upload |
| Form 138 before April 2026 | The earlier Act applied | Refused by the program |
| Tally XML | [Tally sample XML](https://help.tallysolutions.com/sample-xml/): a debit has "deemed positive" Yes and a negative amount | Cost centre tags were not on that page |

## 3. Rule values: status and source

| Rule | Your value | Status | Notes |
|---|---|---|---|
| PF ceiling from 17-09-2026 | 25,000; S.O. 5109(E) | Agrees | [BDO](https://www.bdo.in/en-gb/insights/alerts-updates/alert-new-epf-ceiling-hiked), [CAclubindia](https://www.caclubindia.com/articles/epf-wage-ceiling-increased-to-rs-25-000-from-rs-15-000-new-rules-from-17th-september-2026-56352.asp) |
| September split 16 + 14 days, one ECR | Yes | **Conflict** | Most guides split by days, but methods differ. No EPFO circular found. [Neeyamo](https://www.neeyamo.com/blog/how-indian-payroll-teams-must-adapt-epf-wage-ceiling-hike), [Key4Comply](https://www.key4comply.com/blogposts/epfo-wage-ceiling-increased-to-%E2%82%B925000-complete-faqs-compliance-guide/) |
| PF admin 0.5%, minimum 500 | Yes | **Conflict** | Reported as an old-scheme rate with no notification found under the Code. [asiaref](https://asiaref.dev/in/social-contributions) |
| EDLI 0.5% | Yes | Agrees | Reported as S.O. 3581(E) of 01-07-2026. Same source |
| 50% test: overtime, employer PF, bonus in; gratuity, ESI out | Yes | Agrees | Summary of the [Ministry FAQ 16-03-2026](https://www.labour.gov.in/static/uploads/2026/03/a4ccf4c6d97c4f1f36a6d83f8c64213d.pdf). A later [FAQ compilation as on 25-10-2026](https://www.labour.gov.in/static/uploads/2026/11/da640b1558a315e81e22ce5ac12f463f.pdf) exists and should be read before we rely on the March one |
| Special allowance is wages | Default yes | **Conflict** | Search summaries suggest the FAQ treats allowances generally as excluded, up to 50%. This would oppose your default |
| Overtime limit, Gujarat | 125, warning | **Conflict** | See section 4 |
| ESI limit 21,000 / 25,000 | Yes | Agrees | **New:** reported as re-notified by S.O. 6339(E) of 20-11-2026, effective 21-11-2026. [United Consultancy](https://unitedconsultancy.com/esi-wage-ceiling-and-exempted-employee-notifications-effective-21-november-2026/) |
| ESI nil employee share up to 176 | Yes | Agrees | Reported as S.O. 6338(E), same date. Average daily wage taken as monthly / 26; employer share still due |
| ESI rounding up, each share | Yes | Agrees | One commentary only, citing Rule 19 of the 2026 Central Rules. [Casomu](https://casomu.com/learning/esi-applicability-wage-ceiling/) |
| Gujarat professional tax | Nil to 12,000; 200 above | Agrees | [HRTailor](https://hrtailor.com/compliance/gujarat-labour-law-compliance/) |
| Gujarat LWF | 6 + 12, June and December | **Conflict** on due date | Amounts agree. Payment due is given as 15 July / 15 January by one source and 31 July / 31 January by another |
| Gujarat minimum wage | Six rates given | Agrees | Reported under a circular of 05-10-2026. [HRTailor](https://hrtailor.com/gujarat-minimum-wage/), [J Mehta](https://jmehta.in/minimum-wages-update-gujarat-oct-2026-to-mar-2027/) |
| Leave: 1 per 20, after 180 days, carry 30 | Yes | Agrees | Fraction rule unknown (L3). One day per 15 for adolescents and below-ground miners is also reported. [TaxClue](https://www.taxclue.in/blog/section-32-osh-code-2020-annual-leave-with-wages/) |
| Bonus 21,000 / 7,000 | Yes | Agrees | Reported as two central notifications of 25-08-2026. Whether they bind Gujarat's state-sphere establishments needs checking. [Labour Law India](https://labourlawindia.com/bonus-under-the-code-on-wages/) |
| Gratuity limit 20 lakh | Yes | Agrees | Summary of the October FAQ compilation |
| New regime rebate 60,000 to 12 lakh; s.156, s.202 | Yes | Agrees | [ClearTax](https://cleartax.in/s/section-156-income-tax-act-2025) |
| HRA 50% in eight cities, Rule 279 | Yes | Agrees | [Taxmann](https://www.taxmann.com/post/blog/hra-exemption-calculation-income-tax-act-2025) |
| Forms 122, 123, 124, 130, 138 | Yes | Agrees | [TaxGuru](https://taxguru.in/income-tax/payroll-tds-true-tax-year-2026-27-forms-122-124-proof-review-monthly-catch.html), [TDSMAN](https://blog.tdsman.com/2026/06/new-tds-tcs-forms-it-act-2025-mapping-with-old-forms/). Rule for Form 124 cited as both 204 and 205 |
| No-PAN rate, s.397 | 20% | Agrees | See the update above. No tax is deducted when income is below the basic exemption |
| s.123, s.126 limits; old-regime age slabs; surcharge bands | See the update above | Partly | Two items seen only for the year before |
| PF rates 12% and 8.33%; bonus 8.33% to 20% | Yes | Not checked individually | |

## 4. Conflicts for your decision

**C1. Gujarat overtime limit, 125 or 144 hours a quarter.** Both may be right for different establishments:
- 125: reported from the Gujarat OSH Rules 2025, and in a Lexology review of October 2026.
- 144: reported for shops under the Gujarat Shops and Establishments Act as amended, with a 10-hour day, from 16-12-2025.

Proposed: factory 125, shop 144, both as warnings. **Your brief says use 125, so I will load 125 for all until you decide.**

**C2. Daily overtime trigger for shops: 8 or 10 hours.** The same amendment reportedly pays overtime only beyond 10 hours a day. Your rule says 8. This changes pay, not only a warning. Default: 8.

**C3. Are Gujarat's rules in force?** One source says all four Codes' Gujarat rules are final; another says the OSH rules are not yet in force. Default: treat as in force.

**C4. Minimum wage, special employments.** Six employments (bricks, zari, garments, salt, tobacco and bidi, agriculture) reportedly have a daily special allowance of 158.50 instead of 72.50. Do any of your clients fall here?

**C5. Zone II unskilled contract workers.** One table gives 518.50 against 513.50 for others.

**C7. Gujarat minimum wages before October 2026.** Basic rates are 452, 462, 474 (Zone I) and 441, 452, 462 (Zone II) for unskilled, semi-skilled and skilled work.

| From | Daily allowance | Source |
|---|---|---|
| 01-04-2025 | 45.50 | Commentary on the notification of 29-03-2025 |
| 01-10-2025 | 48.50 | Labour Commissioner [circular of 30-09-2025](https://unitedconsultancy.com/wp-content/uploads/2025/10/DA-Revised-Gujarat_from-01-10-2025-to-31-03-2026-English.pdf). The English copy gives 48.50 and 131.00 but is unclear on which work gets which |
| 01-04-2026 | 60.50 | [Table](https://rajconjnd.com/gujarat-minimum-wages-april-2026/) citing circular 142 to 164 of 01-04-2026 |

Work with its own rate (C4, and agarbatti) is now **blocked** until its rates are added, so the general rate is never used for it by mistake.

**C6. Special allowance.** See section 3. Your default is the more cautious one for PF, but it raises PF cost for clients.

## 5. Aadhaar and DPDP: for your legal review

| No. | Question | What I found |
|---|---|---|
| A1 | **May a private employer store the full Aadhaar number?** | Doubtful. Aadhaar Act s.8A(4)(b) is reported to bar an offline verification-seeking entity from collecting, using or storing the number for any purpose ([Indian Kanoon](https://indiankanoon.org/doc/136284296/)). Whether an employer reading a QR code is such an entity needs your view. **Advice: keep storage OFF for all clients until you have a written opinion** |
| A2 | Does Social Security Code s.142 (Aadhaar for benefits) give the employer a basis to hold it? | Commentary says the duty falls on the employee, not the employer ([comment](https://indconlawphil.wordpress.com/2021/10/28/guest-post-the-legality-of-aadhaar-seeding-for-social-security-purposes/)) |
| A3 | Must we register with UIDAI before reading the Aadhaar QR code? | One source reports a registration requirement. Not confirmed. If so, the QR feature waits |
| A4 | Is reading the number by OCR, even briefly, "collection"? | Open. An alternative is to accept only masked Aadhaar |
| A5 | When do DPDP duties start? | Rules reported notified 13-11-2025 (G.S.R. 846(E)); consent managers from 13-11-2026; **main duties from 13-05-2027**. A proposal to shorten this was reported but not found notified ([MirvoLegal](https://www.mirvolegal.com/insights/dpdp-rules-2025-compliance-timeline/)) |
| A6 | What is the lawful ground for payroll data: consent or employment purpose? | If it is employment purpose, asking for consent could mislead, since consent can be withdrawn |
| A7 | Retention period for each data type | Needs your figures by law (PF, ESI, tax, wages) |
| A8 | Who reports a breach: the firm or the client? | Depends on the client agreement |

## 6. Gaps and contradictions in the brief

| No. | Point | Proposed answer |
|---|---|---|
| **B1** | "HR" uploads and approves in sections 10 to 12, but section 6 has no HR role | **Built.** An **HR user** role: employee master and documents, masked, no salary |
| **B2** | **Section 12 is cut off** at "Track UAN KYC separately for Aadhaar, PAN and bank: Not". Anything after that did not reach me, including any tests and phases for section 12 | Please send the rest. Until then I use: not submitted, pending, verified, rejected |
| B3 | Admin must verify bank details, and a different Admin if an Admin entered them. A client with one Admin would be stuck | The firm administrator is the second person |
| B4 | The person entering a new account number must type it, though non-Admins may never see it | They type it; after saving, only the masked value is ever sent back |
| B5 | Review screen shows the image beside the value read, but the image contains the full number | Non-Admins get a masked image from the server. The Admin sees the full cheque or PAN image after a reveal |
| B6 | HR must compare date of birth, but masking shows the year only | Server reports "matches" or "differs"; an Admin resolves a difference |
| B7 | Audit log needs old and new values, but never full numbers | Masked values in the log; encrypted value in history |
| B8 | Preparer, approver and Admin for a payment file: must the generating Admin be a third person? | No. The Admin may be the approver but not the preparer |
| B9 | An employee's own payslip and Form 130: masked PAN or full? | Payslip masked. Form 130 data is an Admin file; the official certificate comes from TRACES and shows the full PAN, so delivery needs your decision |
| B10 | With Aadhaar storage OFF, duplicates cannot be detected safely | Warn on same last four digits, name and year of birth |
| B11 | The bank-copy condition may delay wages past the 7th | Daily list of holds from the 1st, and payment by another lawful mode as you describe |
| B12 | Client administrator is a new role in section 11 | Can manage users and reveal data for named clients only; cannot change statutory rules |

## 7. Official documents to download
If you save these PDFs in `docs/sources/`, I can check the rules against them:
1. Code on Wages; Social Security Code; OSH Code (sections 25 to 27 and 32 first).
2. Ministry FAQs of 16-03-2026 and the compilation as on 25-10-2026.
3. S.O. 5109(E); S.O. 3581(E); S.O. 6338(E) and 6339(E); any EPFO circular on September 2026.
4. Gujarat rules under the four Codes, and the Shops Act amendment.
5. Gujarat minimum wage circular of 05-10-2026; professional tax and LWF notifications.
6. Income-tax Act 2025 (sections 123, 126, 156, 202, 392, 397) and Income-tax Rules 2026 (Rules 204, 205, 279).
7. Aadhaar Act as amended; UIDAI offline verification regulations; DPDP Act and Rules.

## Choices made while building Phase 4 (please check)
| Point | What the suite does |
|---|---|
| NCP days in the ECR | Unpaid days, rounded to whole days |
| Tally narration | Employee codes are listed up to 60, then "and N more" |
| Tally cost centres | One voucher for each cost centre. The centre is in the narration, because the cost centre tags are not confirmed with Tally |
| Supplementary ECR | Holds only the difference in wages and contribution, with no NCP days |
| Regime | Fixed for the tax year once the first payroll is submitted |
| Person who prepared a batch | Cannot make its bank file either, even as an Admin |
| Overpaid in a supplementary run | Left out and listed. Recover it as a deduction in a later month |
| Form 138 and Form 130 | Data in Excel only. The return and certificate are made in the department's own utility |
| Due and paid page | Worked out from approved payrolls. The portal's own challan is final |
| PF and ESI challan page | The same figures by account. A/c 22 (EDLI administration) is left out, because no source for a charge has been loaded: NOT VERIFIED. Interest and damages are not worked out |

## Choices made while building Phase 5 (please check)
| Point | What the suite does |
|---|---|
| Leaving before 21-11-2025 | Not settled in the suite. The earlier Acts applied, and their rules are not in the pack |
| Settlement and the month's payroll | The settlement pays the last month's wages if the regular payroll has not. The person is then left out of the regular payroll |
| Death | The settlement goes on hold in Payments, so that the nominee is paid in another way |
| Leave encashed in service | Becomes a pay entry that a second person approves. It is refused if there is no approved salary |
| Gratuity liability | What would be payable if everyone left on the date. It is not an actuarial valuation |
| Bonus of a year partly outside the suite | The preparer types the earlier months, average wages and days |
| Contract attendance | Closes for the month once a bill is entered, unless the bill is rejected |
| Contractor's licence | Needed for the whole month when 50 or more workers were engaged on one day. Below that, only a warning |
| Challan copies | Only the first page is kept, as a picture. An Admin or approver can open it, and each opening is logged. Ask for the challan, not the member list |
| Reminders to employees | A note on the employee's own page. No SMS or email is sent. Not repeated within seven days |
| Reply to a data request | 90 days |
| Keeping period | 8 years after the last day of service, until you set another. Nothing is erased automatically |
| Erasure | Removes name, contact, family, ID numbers, bank details, documents and photo. Pay figures, returns, tax declarations and logs stay under the Person ID |
| Photo | The employee's own upload counts as consent. Withdrawing consent removes the photo |
| Old backups | An erased person is still in backups made earlier. Delete old backups on a schedule |

## Choices made while building Phase 6 (please check)
| Point | What the suite does |
|---|---|
| Due and paid dates | The due date comes from the rule pack. The paid date is what your staff type under Statutory files. The program does not read challans |
| CARO ageing | Amounts unpaid for more than six months after the due date, at the end of the financial year. The auditor decides what is disputed |
| Data for the actuary | Date of birth shows the year only, unless an Admin makes the full report |
| Papers ending | HR may open this one report. All other payroll and privacy reports keep their earlier rights |
| Unusual number of openings | A limit for each client, set by the Admin. The alert shows on the pages of that client. Nobody can close an alert about their own access |
| Monthly review | After the month ends. It should be done by an Admin who did not open the details, but one Admin alone is not blocked from it |
| Breach | The clock starts when the breach became known. The program reminds; it sends nothing to the Board or to employees |
| Scheduled and emailed reports | Not built. If added later, they are always masked |
| Backup | Once a day while the program runs. The keys are never inside |
| Full reports | Two only: pay register and data for the actuary |
