# POL-05 Procurement, Accounts Payable & Vendor Management
Owner: CFO | Version 2.1 | Effective 1 February 2026

## 1. Vendor onboarding
No invoice may be paid to a vendor who is not in the approved vendor master. A new vendor requires a trade licence, a VAT registration number where applicable, a signed bank letter and independent verification of bank details by a person who is not in the payment team. Invoices from unregistered vendors, or showing bank details that differ from the master, must be blocked and referred to the Finance Manager.

## 2. Invoice checking (three-way match)
Each invoice is matched to the purchase order and goods receipt. The invoice must show vendor name, VAT registration number, unique invoice number, date, itemised lines and the VAT amount. Duplicate invoice numbers from the same vendor are rejected.
THRESHOLD vat_rate_standard = 5 % | Standard Omani VAT rate applied on taxable supplies.
THRESHOLD invoice_arithmetic_tolerance = 0.5 OMR | Maximum acceptable arithmetic difference on an invoice total.

## 3. Payment terms
Payments are made on due date, not earlier, unless a discount of at least 1% is offered for early settlement. Days payable outstanding (DPO) is targeted at the weighted average vendor terms.
THRESHOLD dpo_target_days = 55 | Target days payable outstanding.
THRESHOLD ap_overdue_ratio_max = 15 % | Overdue payables should not exceed this share of total payables.
