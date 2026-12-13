# Manufacturing case inputs and outputs

The fictional manufacturing ledger spans 24 months. The last month supplies the opening balance sheet. The latest 12 months calibrate revenue and operating costs. The default forecast uses a 12% annual interest rate, 10% annual depreciation rate, 25% effective tax and an INR 1,000,000 cash reserve.

The stress case adds 95 debtor days. The corrective case removes 30 of those added days.

| Scenario | Projected profit (INR) | Minimum cash (INR) | Reserve gap (INR) |
| --- | ---: | ---: | ---: |
| Base | 6,851,682 | 14,891,176 | 0 |
| Collections crisis | 6,851,682 | -1,175,540 | 2,175,540 |
| Collect 30 days sooner | 6,851,682 | 3,898,160 | 0 |

The crisis scenario first breaches the reserve in month 1. The deterministic reserve is reached at 82.14 additional debtor days from the base case. With 1,000 paths and seed 42, the crisis simulation estimates a 80.0% reserve-breach probability under the configured spreads.
