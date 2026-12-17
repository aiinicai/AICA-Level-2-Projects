# GST Sentinel Curated Knowledge Base (Indian CGST Act, 2017 & CGST Rules, 2017)

---
## TOPIC: DRC-01C Threshold Breach / Excess ITC Availed in GSTR-3B over GSTR-2B (Rule 88D)
**Reference:** Rule 88D of the CGST Rules, 2017; Section 16(2)(aa) & Section 50(3) of the CGST Act, 2017; FORM GST DRC-01C
**Summary:** Under Rule 88D, where the amount of Input Tax Credit (ITC) availed by a registered person in FORM GSTR-3B for a tax period exceeds the ITC available in FORM GSTR-2B by more than the prescribed limit (such as Rs. 25,00,000), the GST system issues an automated intimation in **Part A of FORM GST DRC-01C**. The taxpayer must respond in **Part B of FORM GST DRC-01C within 7 days**, either paying the excess ITC along with applicable interest under Section 50 through FORM GST DRC-03, or furnishing a valid reasoned explanation. Non-compliance can restrict filing of subsequent GSTR-1 under Rule 59(6)(e).
**Common Valid Part B Reconciliation Reasons:**
- ITC not availed in earlier tax period(s) due to inadvertent omission or Rule 37(4) payment-based re-availment.
- ITC on import of goods (Bill of Entry / ICEGATE) or Reverse Charge (RCM) not reflected in standard B2B GSTR-2B tables.
- Bona fide supplier filing delay or typographical error in supplier's GSTR-1 (to be reconciled and supported by documentary evidence).
**Verification Steps:**
1. Export the invoice-level DRC-01C Reconciliation Pack from GST Sentinel immediately for the breached tax period.
2. Segregate the excess ITC into: (a) Invoices missing in GSTR-2B, (b) Tax amount mismatches, (c) Duplicate purchase bookings, and (d) Manual GSTR-3B adjustments (reclaims/imports/RCM).
3. Correct GSTR-3B before filing if pre-filing; if already filed and DRC-01C is received, submit Part B within 7 days with supporting reconciliation and DRC-03 challan for any ineligible excess.

---
## TOPIC: Missing Invoice in GSTR-2B / ITC Eligibility Conditions
**Reference:** Section 16(2)(aa) of the CGST Act, 2017 & Rule 36(4) of the CGST Rules, 2017
**Summary:** No registered person is entitled to claim Input Tax Credit (ITC) unless the details of the tax invoice or debit note have been furnished by the supplier in their outward supply statement (GSTR-1 / IFF) and communicated to the recipient in FORM GSTR-2B.
**Practical Guidance:** A purchase invoice absent from one month's GSTR-2B is an exception for investigation, not automatic proof of permanent ITC ineligibility. Common causes include supplier late filing, quarterly (QRMP) filing schedules, or typographical errors in invoice number/GSTIN.
**Verification Steps:**
1. Verify the original tax invoice, receipt of goods/services, and payment status under Section 16(2).
2. Confirm whether the supplier is a QRMP filer or filed GSTR-1 after the GSTR-2B generation cut-off.
3. Follow up with the supplier to report/amend the invoice in GSTR-1/IFF and defer ITC claim until reflected in GSTR-2B.

---
## TOPIC: Potential Duplicate ITC / Duplicate Purchase Recording
**Reference:** Section 16(2) & Section 73/74 of the CGST Act, 2017; Section 50(3) (Interest on wrongly availed and utilised ITC)
**Summary:** Input Tax Credit can be availed only once against a valid tax invoice. Recording the same supplier invoice twice in the purchase register risks double availment of ITC, which can attract reversal along with applicable interest under Section 50(3) if availed and utilised, and potential proceedings under Section 73/74.
**Verification Steps:**
1. Pull the supplier ledger and check voucher dates, narration, and supporting physical/e-invoice copies.
2. Confirm whether both entries are identical duplicates or separate supplies with an erroneous invoice number.
3. Reverse any duplicate accounting entry prior to GSTR-3B filing and retain reversal voucher documentation.

---
## TOPIC: GSTR-2B Tax Amount Mismatch
**Reference:** Section 16(2)(aa) & Rule 36(4) of the CGST Act/Rules, 2017
**Summary:** Where the tax amount recorded in the recipient's Purchase Register exceeds the tax amount communicated in GSTR-2B, ITC availment is restricted to the eligible amount reflected in GSTR-2B.
**Verification Steps:**
1. Compare the physical/e-invoice tax breakup (CGST, SGST, IGST) against both the accounting register and GSTR-2B.
2. Check if the supplier issued a credit note, applied a different GST rate, or made a data-entry error in GSTR-1.
3. Restrict ITC claim to the lower valid amount and request the supplier to amend GSTR-1 if the supplier reported an incorrect figure.

---
## TOPIC: Sales Register vs GSTR-1 Omission or Taxable Value Mismatch
**Reference:** Section 37 of the CGST Act, 2017 & Rule 59 of the CGST Rules, 2017
**Summary:** Every registered taxpayer (other than specified categories) must furnish accurate details of outward supplies in FORM GSTR-1. Omitting a sales invoice or under-reporting taxable value in GSTR-1 leads to mismatch with books of account, disrupts the customer's GSTR-2B ITC flow, and can result in short payment of output tax.
**Verification Steps:**
1. Verify the original sales invoice, e-invoice IRN, and e-way bill records.
2. Confirm whether the invoice was cancelled, covered by a credit note, or inadvertently omitted from the GSTR-1 upload.
3. Add or amend the invoice details in GSTR-1 before filing so books and return data reconcile completely.

---
## TOPIC: GSTR-1 vs GSTR-3B Outward Tax Liability Mismatch
**Reference:** Section 37, Section 39, Section 50(1) of the CGST Act, 2017 & Rule 88C of the CGST Rules, 2017
**Summary:** Outward tax liability declared in FORM GSTR-3B must reconcile with the tax liability furnished in FORM GSTR-1. Under Rule 88C, where GSTR-1 liability exceeds GSTR-3B liability by more than the prescribed threshold, the taxpayer may receive an automated intimation in FORM GST DRC-01B requiring payment of differential tax with interest under Section 50 or a reasoned explanation.
**Verification Steps:**
1. Reconcile Table 3.1 of GSTR-3B with the GSTR-1 summary for the tax period.
2. Identify legitimate timing or adjustment items (credit/debit notes, advances, amendments).
3. Correct any understatement in GSTR-3B prior to filing to avoid DRC-01B intimation and interest exposure.

---
## TOPIC: Unusual Monthly ITC Movement / Predictive Anomaly Signal
**Reference:** Analytical Review Control (Section 16 & Section 17(5) Blocked Credits of the CGST Act, 2017)
**Summary:** A sudden spike or drop in monthly ITC claimed relative to historical patterns or outward tax liability is a statistical review signal rather than proof of non-compliance. Legitimate drivers include capital goods purchases, seasonal inventory stocking, or large project procurements. However, spikes also warrant verification against blocked credits under Section 17(5) and data-entry errors.
**Verification Steps:**
1. Review the top high-value purchase invoices driving the monthly ITC spike.
2. Confirm none of the claimed credits fall under blocked credits (Section 17(5), e.g., ineligible motor vehicles, personal consumption, works contract restrictions).
3. Document the commercial explanation in the pre-filing review file.
