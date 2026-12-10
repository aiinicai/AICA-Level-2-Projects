# TaxMate 2025 – New-Act TDS Section Finder and Advance Tax Calculator

**AICA Level 2 Capstone Project**
CA Nikhitha M · Membership No. 290286 · Batch 116, Bengaluru

**Live app:** https://tds-tax-calculator.lovable.app/
Opens on any Android phone, iPhone, laptop or desktop. Use *Add to Home Screen* to install it like an app.

---

## 1. Problem

The Income-tax Act, 2025 replaced the Income-tax Act, 1961 from 1 April 2026.

- TDS sections 193 to 194T are now one section, **Section 393**, set out as a table with serial numbers.
- Salary TDS is **Section 392**; TCS (earlier 206C) is **Section 394**.
- Advance tax instalments are **Section 408**; interest is under **Sections 424 and 425** (earlier 234B and 234C).

Rates and thresholds are largely unchanged, but the section numbers used in daily practice (194C, 194-I, 194J …) no longer apply. A typical client question – *"I pay rent of ₹45,000 a month. Which section, what rate?"* – is still answered as "194-I". Under the new Act it is **Section 393(1), Table Sl. No. 2(ii)**, and no TDS is deductible because the threshold is ₹50,000 per month.

A wrong section in a challan, a TDS return or advice to a client is a compliance risk.

## 2. Solution

TaxMate 2025 is a Progressive Web App that answers such questions in one step.

| Feature | What it does |
|---|---|
| **TDS finder** | For 20 payment types: new section and table Sl. No., old 1961 section, payment code, rate, threshold and TDS amount; no-PAN rate |
| **Advance tax** | FY 2025-26 and FY 2026-27 for individuals (new and old regime, by age), HUFs, firms/LLPs and companies; rebate and marginal relief, surcharge with marginal relief, cess, TDS credit; instalment schedule with dates and the correct interest sections |
| **Old → New converter** | Search an old section (194C, 206C, 234B …) to see the section under the 2025 Act |
| **About / due dates** | Background, TDS deposit and advance tax dates, reference notes |

## 3. Tools and AICA Level 2 learnings used

| Tool / concept | Use in this project | Course day |
|---|---|---|
| Prompt engineering | A structured prompt holding the full TDS table, slab rates, surcharge, cess and advance tax rules (see `PROMPT.md`) | Day 1 |
| Claude (AI assistant) | Research of the new-Act section mapping and rates; drafting and checking the prompt; offline build in `app/` | Days 1–2 |
| Lovable (AI app builder) | Generated the React + Tailwind application from the prompt | Day 4 |
| Progressive Web App and deployment | One-click publish to a public link; installable on any device | Day 4 |
| PWABuilder | Android APK can be generated from the live link | Day 4 |
| GitHub | Project files, fork and pull request | Day 3 onward |

Data safety: no login, no server and no database. All calculations run in the user's own browser, so no client data is stored or sent anywhere.

## 4. Folder contents

| File | Description |
|---|---|
| `README.md` | This document |
| `PROMPT.md` | The prompt given to Lovable to build the app |
| `app/index.html` | A single-file offline version of TaxMate (open in any browser, no internet needed) |
| `screenshots/` | Screens from the app |

## 5. How to use

**Online:** open https://tds-tax-calculator.lovable.app/ on any phone or computer.
**Install:** Android (Chrome) – menu → *Add to Home screen*; iPhone (Safari) – Share → *Add to Home Screen*.
**Offline:** download `app/index.html` and open it in a browser.

### Sample results

| Input | Result |
|---|---|
| Rent – building, ₹45,000 per month | No TDS – below ₹50,000 per month |
| Rent – building, ₹60,000 per month | Sec 393(1) Sl. No. 2(ii) · old 194-I(b) · 10% · ₹6,000 |
| Contractor ₹25,000, payee individual | Sec 393(1) Sl. No. 6(i) · old 194C · 1% (2% for others) |
| Advance tax FY 2026-27, individual, new regime, income ₹18,00,000, TDS ₹20,000 | Total tax ₹1,66,400 · advance tax ₹1,46,400 · 15 June instalment ₹21,960 |
| Old → New: 234B | Section 424 |

## 6. Basis of rates

- TDS rates and thresholds: Finance Act 2025, continued for FY 2026-27 (Finance Act 2026 made no change to TDS rates or thresholds).
- Slab rates: unchanged for FY 2026-27 in Budget 2026.
- Four-digit payment codes are taken from published Form 140 code lists; verify them in the TDS utility before filing.
- Special-rate income (capital gains etc.) is outside the advance tax calculator.

## 7. Planned extensions

- TCS under Section 394
- Interest calculator under Sections 423 to 425
- Due-date reminders

## 8. Disclaimer

For professional reference. Confirm with the bare Act and notifications before advising a client.

## 9. Declaration

The project idea, tax content and review are my own. The application was built with AI tools as taught in AICA Level 2 (Lovable for the live app; Claude for research, the prompt and the offline version).
