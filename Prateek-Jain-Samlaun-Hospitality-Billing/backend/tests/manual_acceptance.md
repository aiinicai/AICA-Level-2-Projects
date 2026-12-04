# Manual acceptance script (§13)

Prerequisites: backend running with a real Sheet, logged in as admin.

1. **Sample bill 2,048** — POS: add GST food totalling 2390 + Water Bottle ×2 @20, 20% discount → Grand 2,048. (Also covered by `pytest`.)
2. **FIFO allocation** — Guest A: Advance 1000, Ad-hoc 500; bills 700, 600, 400; Collect → Adjust advance first / Auto-adjust. Expect RC1→I1 700, RC1→I2 300, RC2→I2 300, RC2→I3 200; I3 partly paid 200.
3. **Split payment** — 2000 bill; Pay Now → Split cash 500 + UPI 1500 → one receipt, bill Paid.
4. **Overpayment** — 800 bill; pay 1000 → Paid + 200 unadjusted.
5. **Checkout refund** — guest with 300 excess → Checkout → Refund cash → RF −300, balance 0.
6. **Cancel** — cancel invoice that had 500 adjusted → Cancelled; 500 back in Unadjusted.
7. **Menu refresh** — change rate in Sheet → Menu → Refresh → POS shows new rate; old invoices unchanged.
8. **Concurrent numbers** — two browsers Save Pending at once → consecutive distinct invoice nos.
9. **FY reset** — with system date 1 Apr (or unit test `test_fy_reset_april_1`) numbering restarts …/0001.
10. **Commission** — reference X at 10% → Commission report = 10% of taxable of X’s active bills.

Automated: `cd backend && pytest -q`
