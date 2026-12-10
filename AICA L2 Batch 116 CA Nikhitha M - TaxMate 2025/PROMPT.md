# Prompt used to build TaxMate 2025 in Lovable

The following prompt was given to Lovable (AI app builder). Lovable generated the React application, which was then published at https://tds-tax-calculator.lovable.app/

```
Build a mobile-first Progressive Web App (installable, works offline, responsive on phone and desktop) called "TaxMate 2025" for Indian Chartered Accountants. Use React + Tailwind. No login, no backend, all data in code. Clean professional blue (#0b3d91) design, bottom tab bar with 4 tabs. Add a PWA manifest and service worker so it can be installed with "Add to Home Screen".

CONTEXT: From 1 April 2026 the Income-tax Act, 2025 replaced the Income-tax Act, 1961. Non-salary TDS on residents is now Section 393(1) with a Table; salary TDS is Section 392; TCS is Section 394. Rates/thresholds are unchanged.

TAB 1 – "TDS Finder"
Dropdown of payment types. Inputs change by type. Payee type (Individual/HUF or Others), PAN furnished (Yes/No). Show result card: New section "Section 393(1), Table Sl. No. X", old section, payment code, green "TDS applicable" or red "No TDS – below limit" badge, TDS amount in ₹ (Indian comma format), rate, and the threshold rule in one line. Add quick-example chips: "Rent ₹45,000/month", "Rent ₹60,000/month", "Contract ₹25,000", "Professional fee ₹75,000".
Data (name | Sl. No. | code | old section | rate | threshold rule):
- Rent – land, building, furniture | 2(ii) | 1009 | 194-I(b) | 10% | above ₹50,000 per month or part of month
- Rent – plant, machinery, equipment | 2(ii) | 1008 | 194-I(a) | 2% | above ₹50,000 per month
- Rent by individual/HUF not liable to audit | 2(i) | Form 141 | 194-IB | 2% | above ₹50,000 per month
- Contractor | 6(i) | 1023 Ind/HUF, 1024 others | 194C | 1% Ind/HUF, 2% others | single payment above ₹30,000 OR aggregate in year above ₹1,00,000 (two inputs)
- Professional fees / royalty / non-compete | 6(iii) | 1027 | 194J(b) | 10% | above ₹50,000 in year
- Technical fees / film royalty / call centre | 6(iii) | 1026 | 194J(a) | 2% | above ₹50,000 in year
- Director's fees not salary | 6(iii) | 1028 | 194J | 10% | no threshold
- Commission or brokerage | 1(ii) | 1006 | 194H | 2% | above ₹20,000 in year
- Insurance commission | 1(i) | 1005 | 194D | 2% non-company, 10% company | above ₹20,000
- Interest other than securities, non-bank | 5(iii) | 1022 | 194A | 10% | above ₹10,000
- Bank/co-op/post office interest – others | 5(ii) | 1021 | 194A | 10% | above ₹50,000
- Bank/co-op/post office interest – senior citizen | 5(ii) | 1020 | 194A | 10% | above ₹1,00,000
- Interest on securities | 5(i) | 1019 | 193 | 10% | above ₹10,000
- Dividend | 7 | 1029 | 194 | 10% | above ₹10,000
- Mutual fund income | 4(i) | 1013 | 194K | 10% | above ₹10,000
- Purchase of immovable property | 3(i) | 1011 | 194-IA | 1% on full value | consideration ₹50 lakh or more
- Purchase of goods (buyer turnover > ₹10 cr) | 8(ii) | 1031 | 194Q | 0.1% only on amount exceeding ₹50 lakh per seller per year
- Business perquisite | 8(iv) | 1033 | 194R | 10% | above ₹20,000
- Life insurance payout | 8(i) | 1030 | 194DA | 2% | above ₹1,00,000
- Payments by individual/HUF not otherwise liable | 6(ii) | Form 141 | 194M | 2% | above ₹50 lakh
No PAN: rate = higher of 20% or normal rate (purchase of goods: 5%).

TAB 2 – "Advance Tax"
Inputs: Financial year (FY 2026-27 under Income-tax Act 2025 / FY 2025-26 under Income-tax Act 1961), assessee type, regime and age (only for individual/HUF), estimated total income after deductions, TDS/TCS for the year, presumptive income (Yes/No), business income (Yes/No).
Rates (same for both years):
- Individual/HUF new regime slabs: 0–4L nil, 4–8L 5%, 8–12L 10%, 12–16L 15%, 16–20L 20%, 20–24L 25%, above 24L 30%. Resident individual: if income ≤ ₹12 lakh tax = 0; if above, tax = minimum of slab tax and (income − 12,00,000) (marginal relief).
- Old regime: below 60: 0–2.5L nil, 2.5–5L 5%, 5–10L 20%, above 30%; 60–79: nil up to 3L; 80+: nil up to 5L, 5–10L 20%, above 30%. Individual income ≤ ₹5 lakh: tax = 0.
- Surcharge individual/HUF: above 50L 10%, above 1Cr 15%, above 2Cr 25%, above 5Cr 37% (old regime only; new regime capped at 25%).
- Firm/LLP: 30%, surcharge 12% above ₹1 crore.
- Company turnover ≤ ₹400 cr: 25%; other company: 30%; surcharge 7% above ₹1 cr, 12% above ₹10 cr.
- Company concessional (old 115BAA): 22% + flat 10% surcharge.
- Apply marginal relief on every surcharge threshold: tax + surcharge cannot exceed tax at the threshold plus income above the threshold.
- Health & education cess 4% on tax + surcharge.
Advance tax = total tax − TDS/TCS. Not payable if below ₹10,000, or if individual aged 60+ with no business income.
Instalments table (date, cumulative %, amount for that instalment, cumulative amount): 15 June 15%, 15 September 45%, 15 December 75%, 15 March 100% (FY year / next year). Presumptive: 100% by 15 March.
Show sections: FY 2026-27 → instalments Section 408, interest Section 424 (default) and 425 (deferment) of Income-tax Act 2025. FY 2025-26 → Section 211, 234B and 234C of Income-tax Act 1961.

TAB 3 – "Old → New"
Search box filtering this table (Old | New | What): 192|392|Salary TDS; 193|393(1) Sl.5(i)|Interest on securities; 194|393(1) Sl.7|Dividend; 194A|393(1) Sl.5(ii)/(iii)|Interest; 194C|393(1) Sl.6(i)|Contractor; 194D|393(1) Sl.1(i)|Insurance commission; 194DA|393(1) Sl.8(i)|Life insurance; 194H|393(1) Sl.1(ii)|Commission; 194-I|393(1) Sl.2(ii)|Rent; 194-IA|393(1) Sl.3(i)|Immovable property; 194-IB|393(1) Sl.2(i)|Rent by individual; 194J|393(1) Sl.6(iii)|Professional/technical fees; 194K|393(1) Sl.4(i)|Mutual fund; 194M|393(1) Sl.6(ii)|Payments by individual; 194-O|393(1) Sl.8(v)|E-commerce; 194Q|393(1) Sl.8(ii)|Purchase of goods; 194R|393(1) Sl.8(iv)|Perquisite; 194S|393(1) Sl.8(vi)|VDA; 206C|394|TCS; 207|403|Advance tax liability; 209|405|Computation of advance tax; 211|408|Instalments; 234A|423|Interest late return; 234B|424|Interest default advance tax; 234C|425|Interest deferment.

TAB 4 – "About"
Short explanation of the new Act change, key dates (TDS deposit by 7th of next month, 30 April for March; advance tax dates), and a note: "Rates as per Finance Act 2025, unchanged by Finance Act 2026. Payment codes per Form 140 code lists – verify in TDS utility. For professional reference."

Format all amounts in Indian style (₹1,46,400). Make it fast and work on any phone or desktop browser.
```
