# LEASE 360 | Discount rates and IBR

**Start here.** For the 50 sample leases, select **Portfolio Demo → Upload Excel → Practice/50 Leases.xlsx**. The historical rates are already there. Do not import the matrix again. To practise importing rates yourself, use a new company and follow section 2.

## 1. Which rate should I use?

This guide covers the lessee, the business renting the asset. The lease liability starts with the present value of qualifying unpaid payments. Discounting answers a simple question. How much are those future payments worth today?

| Question | What to do |
|---|---|
| Can you readily determine the interest rate implicit in the lease? | Choose **Available**. Enter that annual rate, its convention and supporting evidence. A rent escalation percentage is not the implicit rate. |
| You cannot readily determine the implicit rate? | Choose **Unavailable**. Use the lessee's incremental borrowing rate (IBR) at commencement. |
| The facts are unclear? | Keep the assessment under review. Ask finance for support before approving. Never enter zero just to continue. |

IBR estimates what this lessee would pay to borrow a comparable amount for a similar period, with comparable security, in a similar economic environment, to obtain an asset of similar value to the right-of-use asset. Start with documented borrowing evidence. Consider currency, date, term, credit and security. A generic bank rate may need adjustment.

**Example.** For 36 monthly payments of ₹1,00,000 at month-end and 9% nominal annually, the monthly rate is 0.75%. With no escalation or other adjustments the initial liability is about ₹31,44,680.53. Month one interest is ₹23,585.10. After ₹1,00,000 rent, closing liability is ₹30,68,265.63. Advance rent changes the timing.

## 2. Upload the supplied matrix into a new company

1. Click **+ Company**, enter a practice name and click **Create company**. Check the selected company before importing.
2. Select **INR**. Open **Rate matrix** from the sidebar. Check the current currency on that screen.
3. Choose **Practice/IBR Matrix.csv**. This is the rate file. The lease register is uploaded separately.
4. Replace **Standard** in Profile with **Demo800**. This is the historical profile name used even by the 50-row sample.
5. Select **Nominal**. Clear the Excel numeric percentages checkbox for this CSV. The CSV reader always uses percentage points.
6. Click **Import bands** once. Expect **1,240** bands, meaning 124 term rows multiplied by 10 dates. Click **View rates** to check Company rate history.
7. Click **Bulk upload** and select **Practice/50 Leases.xlsx**. Check the company and sample approvals before confirming. For this exercise select **FY 2026–27 → Full year**.
8. Open **Lease register**. Check **L360-0369**. Its model start is 1 April 2019 and term is 97 months. The correct annual rate is **8.53%**. The reporting year does not replace the commencement date.

## 3. How does the app find 8.53%?

The app matches the selected company, currency, profile, commencement date and assessed months against one active band. Include renewal months only if the option belongs in the assessed lease term.

| Months | Matrix row |
|---|---|
| 1–12 | Year 1 |
| 13–24 | Year 2 |
| 49–60 | Year 5 |
| 97–108 | Year 9 |

Find row **9** and the **01-04-2019** column in the sample CSV. Their intersection is 8.53%. The demo uses April 2019 as the model start for certain older contracts. That training assumption does not establish the correct transition treatment for real accounts.

## 4. Prepare your own matrix

Copy IBR Matrix.csv and replace the dates and rates with supported company data. Use one file per currency and comparable risk profile. Example only:

| Year | 01-04-2026 | 01-07-2026 |
|---|---:|---:|
| 1 | 8.20 | 8.10 |
| 2 | 8.35 | 8.25 |
| 3 | 8.50 | 8.40 |

- Use CSV or XLSX. In Excel save with the matrix sheet active. Use values, no merged headings or blank rate cells.
- Start at Year 1 and continue consecutively to the longest required term, up to 124 years. Year means term length, not financial year.
- Dates must increase, be unique and start on the first of a month. Each column ends after three months or just before the next column, whichever comes first. Leave no unintended gaps.
- CSV values 8.20 and 8.20% both mean 8.20%. In XLSX, tick the checkbox for percentage-formatted numbers stored as 0.082. Clear it for a plain number 8.20. Do not mix formats.
- Nominal annual 9% gives 9% ÷ 12 per month. Effective annual 9% gives (1.09 to the power 1/12) minus 1, about 0.7207% monthly. Follow the source convention. The register shows the nominal annual equivalent.
- The supplied historical matrix covers **1 April 2019 through 30 September 2021**. It cannot provide a rate for a 2026 commencement.

## 5. Add just one rate manually

Open **IBR master → Add an IBR band**. A band is one rate for a date range and a range of lease terms. Try this example with a distinct training profile.

| Field | Example |
|---|---|
| Currency code / Comparable risk profile | INR / TrainingOffice |
| Effective from / Valid through | 1 April 2026 / 30 June 2026 |
| Term from / Through | 25 / 36 months |
| Borrowing rate / Annual convention | 8.75 / Nominal |
| Security / Credit / Other adjustment | -25 / 50 / 0 basis points |
| Bank reference and rationale | Training illustration. For real entries identify the source and explain adjustments. |

100 basis points equal one percentage point. The adjusted rate is 8.75% − 0.25% + 0.50% = **9%**. Avoid double counting risks already reflected in the base rate. Attach the optional bank PDF if available. Click **Save IBR band** and check its dates and adjusted rate.

For a 36-month May 2026 lease, choose INR, TrainingOffice and Unavailable if appropriate. Confirm comparability only after checking it. The bundled A01 and A03 PDFs use a different preloaded profile, Standard at 9%. A02 uses its supplied 9% implicit rate. These are fictional presets.

## 6. Fill the rate fields in Blank Lease Upload.xlsx

| Column | IBR example | Readily determinable implicit rate |
|---|---|---|
| start / rateDate | 2026-05 / 2026-05-01 | 2026-05 / 2026-05-01 |
| term / currency | 36 / INR | 36 / INR |
| implicitStatus | Unavailable | Available |
| profile | TrainingOffice | Not needed, leave empty |
| comparable | Yes, after verification | Leave empty |
| implicitRate / inputBasis | Leave empty | 9 / Nominal |
| rateEvidence | Source reference | Evidence for the implicit rate |
| rate / overrideRate | Leave both empty | Leave both empty |

Enter each value in its own column. Also complete id, name, vendor, area, branch and rent. Use Draft for unreviewed records. The exact rateDate must fall in the start month. If omitted the model uses the first day. Enter percentage points such as 9 in the lease register. Overrides need evidence and convention and are imported as drafts. The offline edition does not enforce independent reviewer accounts.

## 7. Fix common problems

| Message or symptom | Next step |
|---|---|
| No unique IBR | Verify company, currency, profile, date and months including selected renewals. Check that exactly one active band covers them. |
| Overlap with existing rates | Stop importing. Check IBR master for an existing band. Retire only an incorrect band with a reason before replacing it. |
| Rate appears 100 times too small or large | Check percentage storage and the checkbox. Verify one cell before importing again. |
| Confirm comparability | Verify the financing assumptions. If unsuitable, obtain a better match. |
| Draft or implicit rate warning | Check implicitStatus, evidence, basis, override and approval status. Do not approve just to clear the warning. |

Updating a matrix does not automatically reprice approved schedules. For a change in lease term, purchase-option assessment or modification, assess the applicable remeasurement rules. A new quarter alone is not a reason to replace the rate.

**Accounting reference.** [MCA Ind AS 116, paragraph 26 and Appendix A](https://www.mca.gov.in/bin/ebook/dms/getdocument?doc=MTk1MDM2ODIw&docCategory=Accounting+Standards&type=open#page=7) and [remeasurement, paragraphs 39–46](https://www.mca.gov.in/bin/ebook/dms/getdocument?doc=NjU2NzY1NzY0&docCategory=Accounting+Standards&type=open#page=10). The quarterly format is a LEASE 360 import convention. Real rate selection requires documented professional judgement.
