# LifeWallet: Worked Example

Developed by CA Anagha U Bhagath

This example reproduces the numbers on the application's Home screen (see `Screenshots/02_Home_Left_To_Spend.jpg`) so a reviewer can check them by hand. Every figure below is calculated in `src/calc.ts`; the AI is not involved in any of it.

## Inputs (sample data)

| Input | Value (₹) |
|---|---|
| Monthly income (Settings) | 1,20,000 |
| Extra income logged this month | 12,500 |
| Expenses this month | 43,730 |
| Days left in the month | 22 |

## Calculation

| Step | Formula | Result (₹) |
|---|---|---|
| Total available | 1,20,000 + 12,500 | 1,32,500 |
| Left to spend | 1,32,500 − 43,730 | **88,770** |
| Daily allowance | 88,770 ÷ 22, rounded | **4,035** |
| Budget used | 43,730 ÷ 1,32,500 | 33% |

## Bucket split of the spend shown on Home

| Bucket | Target share | Spent (₹) |
|---|---|---|
| Live | 50% | 27,950 |
| Enjoy | 20% | 780 |
| Upgrade | 10% | 0 |
| Grow | 20% | 15,000 |
| **Total** | | **43,730** |

Check: 27,950 + 780 + 0 + 15,000 = 43,730.

## Try it yourself

1. Open https://lifewallet.ai.studio and press **Begin**.
2. Log an expense in plain words, for example `Coffee 320 via UPI`, and watch Left to spend fall by 320.
3. Log an income entry and watch Total available rise by the same amount.
4. Open **Settings** and move a bucket slider, then type an exact percentage in the box beside it.
5. Open **Pockets** to see a Savings Goal and a Budget Cap with progress and ETA.
6. Open **Ask AI**, enter a price under "Can I afford it?" and compare the free buffer shown with your own arithmetic.

## Example inputs for the Ask AI prompts

| Feature | Example input | What the code computes first |
|---|---|---|
| Can I afford it? | Weekend trip, ₹8,500 | Free discretionary buffer, remaining after the purchase, verdict |
| Worth it? | Headphones, ₹14,990, Gadget | Hours of work at the user's hourly value, working days, share of the month |
