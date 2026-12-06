# NiftyThetaAI Flashy Multi-Index

Modern dark-themed desktop dashboard for **Nifty, BankNifty and Sensex**.

## Features

* Flashy gradient UI
* Live data fetch for NIFTY / BANKNIFTY / SENSEX
* Metric cards (Spot, VIX, PCR, ATM IV)
* Simple regime analysis in plain language
* One-click launcher

## Run

Double-click **Run\_Flashy.bat**

Or:

```bash
pip install -r requirements.txt
python flashy\\\\\\\_app.py
```

Data source: NSE public endpoints (may be blocked sometimes). Manual override not included in this flashy version — fetch first then analyze.



1\. Range-Bound Score (higher = better for selling options)

| Condition | Points Added |

| --- | --- |

| India VIX < 13 | +30 |

| India VIX between 13 and 16 | +15 |

| India VIX > 16 | 0 (adds to trending instead) |

| PCR between 1.05 and 1.40 | +25 |

| PCR between 0.90 and 1.50 (but outside 1.05–1.40) | +10 |

| PCR < 0.90 or > 1.50 | 0 (adds to trending) |

| ATM IV < 15% | +20 |

| ATM IV > 20% | 0 (adds to trending) |

| Put OI Change much higher than Call OI Change (ratio > 0.3) | +15 |

| Call OI Change much higher than Put OI Change (ratio < -0.3) | 0 (adds to trending) |

| Opening Range < 50 points | +10 |

| Opening Range > 100 points | 0 (adds to trending) |



2\. Final Decision Logic



Range probability is calculated from the total score.

Then the app decides:



| Range Probability | Result Shown | Advice |

| --- | --- | --- |

| ≥ 65% | Market is likely to stay in a range | Good day to sell options (Short Straddle/Strangle) |

| 45% – 64% | Market is mixed / unclear | Okay for small position only |

| < 45% | Market is likely to trend or be volatile | Avoid selling options today |





3\. Simple Language Output

The app converts the above into plain English with a short reason (mainly based on VIX and PCR).

These are the only rules used. No machine learning — pure rule-based scoring.

