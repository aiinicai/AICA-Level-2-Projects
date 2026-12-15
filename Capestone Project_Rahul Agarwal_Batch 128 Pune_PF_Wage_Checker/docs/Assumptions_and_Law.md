# Law, assumptions and open points

Checked on 13 December 2026. All figures live in `pfwage/rules.py` so they can be updated without touching the calculations.

## Rules applied

| Rule | Value used | Source |
|---|---|---|
| PF wage ceiling | ₹15,000 up to 16-9-2026; ₹25,000 from 17-9-2026 | S.O. 5109(E) dated 17-9-2026 under s.2(89), Code on Social Security, 2020 (supersedes S.O. 2702(E) of 29-5-2026) |
| Split month | September 2026 split 16/30 and 14/30; each period uses its own ceiling; one ECR | EPFO FAQs on revision of wage ceiling, Q7 and Q9 |
| Newly covered | Wages above ₹15,000 up to ₹25,000 must be enrolled in EPF, EPS and EDLI from 17-9-2026; no application needed | EPFO FAQs Q3, Q6, Q28–Q30 |
| EPS eligibility | Available if wages at joining or on 17-9-2026 do not exceed ₹25,000 | EPFO FAQ Q13 footnote |
| Contribution split | Employee 12%; employer 12% of which EPS 8.33% (capped at the ceiling) and the balance to EPF; EDLI 0.5%; admin 0.5%, minimum ₹500 (₹75 with no contributing member) | EPF Scheme 2026, EPS 2026, EDLI 2026; EPFO FAQ Q13 |
| Age 58 | No EPS share; the full employer 12% goes to EPF | EPS rules |
| Wages | All remuneration incl. basic, DA, retaining allowance; excluding items (a)–(k); if (a)–(i) exceed 50% of all remuneration the excess is added back | s.2(88) Code on Social Security, 2020 (same text as s.2(y) Code on Wages, 2019); EPFO FAQ Q24–Q25 |
| PF contribution base | Code wages, from the EPF Scheme 2026 | G.S.R. 525(E) dated 29-6-2026 |
| Gratuity | 15/26 × last drawn wages × years; part year over 6 months counts; ₹20 lakh cap; permanent vest at 5 years, fixed-term at 1 year | s.53 of the Code; Rule 33, Code on Social Security (Central) Rules 2026 (G.S.R. 344(E), 8-5-2026); Ministry of Labour FAQs |
| Accounting | Increase in gratuity is past service cost: Ind AS 19 immediately; AS 15 vested part immediately | ICAI ASB FAQs on the New Labour Codes |

## Validation against EPFO's own examples

The automated tests reproduce EPFO FAQ Q7 (three September scenarios, to the paisa) and Q13 (October salary bands, whole rupees). See `tests/test_pf.py`.

## Judgement calls and open points

1. **EDLI in EPFO's Q7 scenario B.** For a member contributing on ₹20,000 (above the old ceiling) and enrolled in EPS from 17-9-2026, EPFO's table shows EDLI of ₹100 (0.5% of the full ₹20,000). This tool caps EDLI wages at the ceiling for each period (₹8,000 + ₹9,333.33), giving ₹86.67. All other figures in that scenario match. The difference is ₹13.33. Confirm with the EPFO office or the ECR validation before relying on either figure.
2. **Employer PF in the 50% test.** Exclusion (c) covers the employer's PF contribution, so in principle it sits in the pool, but whether it is also in "all remuneration" is not settled. Default: left out. A switch in the sidebar includes it in both, which raises the add-back.
3. **Start of the Code wage base for PF.** Sources give 29 June or 1 July 2026 as the start of the EPF Scheme 2026, so the first supported wage month is July 2026.
4. **Unknown pay columns** are treated as WAGES (the cautious choice) and flagged in the Pay components tab for review. Special allowance, other allowance and children's education allowance are not in the exclusion list, so they count as wages in full.
5. **Mid-month joiners.** The coverage test uses the wages in the register. For a joiner whose register shows part-month wages, check coverage on the full-month rate.
6. **Higher-wage members.** The employer share is computed on the same wages as the employee share (as in EPFO's scenario B). Some employers restrict their own share to the ceiling; that is not modelled.
7. **Gratuity** is a non-actuarial estimate on the valuation date. It ignores discounting, salary escalation, attrition and the death/disablement exception to the 5-year rule.
8. **Not covered:** ESIC (wage ceiling and the 50% rule also matter there), statutory bonus, minimum wages, remuneration in kind (15% deeming), overtime rules, state rules, and exempted PF trusts.
