# Development Report: AI-Assisted Invoice PDF Generator

**Version:** 1.0.0 | **Date:** 1 January 2027

**Participant:** CA Saharsh S. Gupta | **Course:** AICA Level 2, Batch 30

## 1. Problem statement
Small businesses and the professionals who assist them often prepare invoices in spreadsheets or word processors. Tax split, rounding and totals are then prone to manual error. This project turns manually entered details into a calculated, formatted PDF invoice.

## 2. Objectives
- Demonstrate AI-assisted development of a small, useful desktop application.
- Calculate taxable value, GST and totals with exact decimal arithmetic.
- Work offline, with no database, account or paid service.

## 3. Role of AI
AI (Claude) was used while **developing** the project: reviewing requirements, writing code, preparing and running tests, correcting defects and drafting documents. The participant set the requirements, chose the scope and decided the changes listed below.

The finished application contains **no AI model and no AI API**. Its results come from fixed calculations.

## 4. Scope
**Included:** seller, customer and invoice details; multiple items; intra-state, inter-state and no-tax treatment; GST rate per item; live totals; PDF output; reset.

**Optional tick boxes:** logo, amount in words, discount, unit of measure, bank details, signature image.

**Excluded:** saved invoices, customer or item masters, automatic numbering, e-invoicing, e-way bills, returns, email, accounting software integration and full GST compliance checking.

## 5. Technical design
One Python file with four parts:

| Part | Purpose |
|---|---|
| Calculations | Line amounts, totals, Indian number format, amount in words |
| Validation | Checks entries and explains what needs correcting |
| PDF creation | Lays out the invoice using ReportLab |
| Screen | Single Tkinter window |

| Library | Why it is used |
|---|---|
| Tkinter (included with Python) | Windows, boxes and buttons |
| `decimal` (included with Python) | Exact money arithmetic, avoiding binary rounding errors |
| ReportLab (installed separately) | Creates the PDF |
| Pillow (installed with ReportLab) | Reads the logo and signature images |

### Calculation rules
1. Gross = quantity x rate. Discount = gross x discount %. Taxable value = gross - discount.
2. Intra-state: CGST and SGST are each taxable value x half the GST rate.
3. Inter-state: IGST is taxable value x the GST rate.
4. Each amount is rounded per line to the paisa, with half a paisa rounded up.

## 6. Development process
| Stage | What happened |
|---|---|
| Requirements | The participant gave the AI a written brief covering purpose, functions, exclusions and testing, and asked it to review the scope before coding. |
| Scope review | The AI suggested a place-of-supply field, one tax selector per invoice and live totals. It also suggested leaving out six fields and the 12% and 28% rates. |
| Participant decisions | The participant rejected both of those omissions. The six fields became configurable options, and 12% and 28% were kept. |
| Build v0.1.0 | The AI generated the complete Python file. |
| Testing and correction | Tests and screen checks found the defects in section 8, which were corrected. |
| Windows trial | The participant ran v0.1.0 on a Windows PC and reported that everything appeared to work. |
| Release v1.0.0 | Only the version number and file name changed from v0.1.0. The programmatic tests were run again. |

## 7. Representative prompts
Quoted from the participant's messages:

- "Do not start coding immediately. We will first freeze the requirements, then proceed directly to development."
- "include these fields as configurable options" (on the six optional fields)
- "keep these as well" (on the 12% and 28% GST rates)

## 8. Defects found and corrected
| No. | Defect | How it was found | Correction |
|---|---|---|---|
| 1 | The program would not have opened, because Tkinter's font module was not imported | Code review before the first run | Import added |
| 2 | Extremely large amounts squeezed the description column and PDF creation failed | Automated test | Limits set: quantity 9,99,999 and rate 9,99,99,999 |
| 3 | The Amount column was cut off on screen with every option ticked | Screenshot check | Description column now adjusts to the space left |
| 4 | The signature image was not aligned with "Authorised Signatory" | Visual check of the PDF | Signature area rebuilt with right alignment |

## 9. Testing
### 9.1 Programmatic tests by the AI (Linux, Python 3.13 and 3.12)
All passed on v0.1.0 after the corrections above, and again on v1.0.0.

| Area | Checked |
|---|---|
| Calculations | Hand-worked cases for CGST + SGST, IGST, no tax, discount and half-paisa rounding |
| Calculations | 20,000 random items compared with a separate exact-fraction calculation |
| Formatting | Indian digit grouping and amount in words |
| Invalid items | 20 cases, including negative, zero, blank, text, unlisted GST rate and unsupported characters |
| PDF | Expected totals and labels present; unticked options absent; multi-page invoice created |
| Window | Mandatory-field messages, add and remove item, invalid save location, PDF creation and reset |

Window tests used scripted input with the message and save boxes simulated. They do not replace testing on Windows.

### 9.2 Manual tests by the participant (Windows)
The participant ran v0.1.0 on Windows and reported: "all seems to be working". No defects were reported.

An invoice generated during this trial was checked afterwards: 50 units x Rs. 1,000 = Rs. 50,000 taxable; IGST at 18% = Rs. 9,000; total Rs. 59,000. The PDF showed these figures correctly.

Individual manual test cases were not separately logged.

## 10. Assumptions and limitations
- This is an educational project. It does not ensure GST or statutory invoice compliance.
- The user selects the tax treatment and rate. The application does not decide whether they are correct for the supply.
- GSTIN is checked only for 15 letters and digits, not for genuineness. It is optional even when tax is charged.
- The GST list includes 12% and 28%, which were largely withdrawn from 22 September 2025.
- CGST and SGST are rounded separately, so an intra-state total can differ from the IGST total by a paisa per item.
- There is no rounding to the nearest rupee.
- Only characters in the standard PDF font are supported. Amounts show "Rs.", and Hindi text is not accepted.
- Details are not saved after the application closes.
