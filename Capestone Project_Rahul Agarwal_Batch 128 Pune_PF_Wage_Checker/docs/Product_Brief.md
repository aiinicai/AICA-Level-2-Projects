# Product brief

Prepared with the product-lens diagnostic. Answers marked **open** need your input; they are not filled in on your behalf.

| Question | Answer |
|---|---|
| **Who is it for?** | CAs and CA firms that handle payroll compliance, statutory audit or tax audit for SMEs with 20–500 employees. Secondary user: the client's HR or finance head who receives the note. |
| **What's the pain?** | Two changes in one year: the Code wage definition (50% add-back) feeds PF from the EPF Scheme 2026, and the ceiling jumped to ₹25,000 mid-month on 17-9-2026, with September split across two ceilings. Payroll teams must find newly covered staff, redo the contribution split and explain the cost. **Open:** how many hours this takes per client today in your practice. |
| **Why now?** | S.O. 5109(E) took effect on 17 September 2026; employers are still correcting September and October returns, and year-end gratuity provisions (31 March 2027) must reflect the wider wage base. |
| **10-star version** | Reads Tally/payroll exports directly, tracks every month, prepares a validated ECR text file, covers ESIC and bonus, keeps an audit trail per client, and updates itself when a notification changes a rate. |
| **MVP (this capstone)** | Upload one month's register → wage test, PF/EPS/EDLI with the split month, action flags, gratuity estimate, Excel working paper and Word note. AI optional and masked. |
| **Anti-goal** | Not a payroll system, not an ECR upload tool, not an actuarial valuation, not legal advice. |
| **How do you know it's working?** | Accuracy: reproduces EPFO's FAQ examples exactly (done, in tests). Usefulness: **open** – minutes to review one client register with the tool vs without; number of clients you would run it for. |
| **Unit cost and price** | **Open.** Running cost is near nil with AI off. If offered to other firms, the price and who pays are open questions. |

## Main risks

- **Law changes:** further notifications (e.g. on EDLI or EPS wages) could change the figures; mitigated by keeping rules in `rules.py` with sources.
- **Interpretation:** the employer-PF point in the 50% test and the EDLI difference with EPFO's FAQ are judgement calls, shown openly.
- **Overlap:** payroll software vendors are updating for the ceiling. The tool's edge is the review angle: the 50% test, gratuity impact and a management note in one pass.

## Recommendation

**Go** for the capstone: the topic is new on ICAI's AI portal (no labour-code, PF or gratuity tools listed), timely, and testable against EPFO's own numbers. **Test first** before offering it to clients: run it on two or three anonymised registers in your practice and record the time saved.
