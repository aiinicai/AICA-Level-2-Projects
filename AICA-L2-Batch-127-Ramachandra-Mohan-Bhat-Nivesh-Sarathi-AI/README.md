# Nivesh Sarathi AI — Your charioteer for smarter investing

**Capstone Project · AICA Level 2 · Batch AICA-L2-B127**  
**CA Ramachandra Mohan Bhat · ICAI Membership No. 206639**

*Nivesh* means investment; *Sarathi* means charioteer — the one who guides the chariot. Nivesh Sarathi AI guides an ordinary investor from eight simple answers to a disciplined, explained and fully reconciled stock portfolio, using the rules of the world's greatest investors and artificial intelligence.

|||
|-|-|
|**Live app**|https://nivesh-sarathi-rb.streamlit.app|
|**Demo video (16 min)**|https://youtu.be/5lu3aJ5xMQ4|
|**Source code**|This folder (development copy that runs the live app: https://github.com/rambhat77777/nivesh-sarathi)|

> Educational prototype. Not investment advice. The offline sample data is synthetic (company names end in "(synthetic)").

---

## Start here

1. **Read the problem** (section 1) and **the solution** (section 2).
2. **Open the live app**, answer the eight questions and press **Build my portfolio**.
3. **Switch to Story slides** to see the analysis as an 11-chapter story, and download a report (PDF, PowerPoint, Word, Excel or HTML).
4. **Check the proof**: run `python test_checks.py` (section 6).

---

## 1. Problem statement

Ramesh, 38, has ₹5 lakh saved and ₹15,000 a month to invest. Every channel and WhatsApp group recommends a different stock. Millions of Indian retail investors face the same five gaps:

|Gap|What goes wrong|
|-|-|
|Selection|5,000+ listed companies, no structured way to separate quality from hype|
|Expertise|Proven frameworks of legendary investors that a layman cannot apply|
|Suitability|Advice that ignores age, goal, horizon and capacity for loss|
|Timing and sizing|Everything invested at once, or in one stock|
|Transparency|No reasons, no track record, risk never shown in rupees|

**In one line:** the retail investor has no affordable, explainable, personalised way to build a disciplined portfolio.

## 2. Solution at a glance

```
 8 answers ─► Suitability gate ─► Universe filter ─► Forensic red-flag gates ─► 9 guru models
                  │ "not yet"          (size,          (Altman Z, Beneish M,       (score 0–100,
                  ▼                     liquidity)       pledge, auditor, cash)     blended by profile)
        Emergency fund / index fund                                                    │
                                                                                       ▼
  Reports (PDF·PPT·Word·Excel·HTML) ◄─ Story mode (11 chapters) ◄─ Dashboard ◄─ Portfolio + plan + risk
```

|Input|Source|Read by|Produces|
|-|-|-|-|
|Eight investor answers|Sidebar form|`profiler.py`|Risk profile, suitability, index-fund core, number of stocks|
|Live prices, statements|Yahoo Finance (NSE)|`live.py`|37 engine columns incl. Piotroski, Altman Z, Beneish M|
|Offline sample|`fundamentals_sample.csv`, `prices_sample.csv`|`data.py`|Same columns, synthetic|
|Market P/E|Calculated from live data|`portfolio.py`|Timing plan (instalments)|

## 3. The app

* **Header and six summary cards:** risk profile · amount invested · likely value at horizon with range · bad-year loss in ₹ · 5-year backtest vs index · portfolio quality score.
* **Portfolio table** with index-fund row, cash row and a **TOTAL** row, plus a reconciliation line: stocks + index fund + cash = amount entered.
* **Charts:** where the money goes, wealth projection (5,000 simulations), backtest vs Nifty.
* **Top 3 picks and deployment plan.**
* **Deep dives:** why each stock (plain English + score under each guru), deployment detail, risk detail, full screener with rejected list, *Ask Sarathi* chatbot.
* **Story slides:** 11 chapters in order — Meet the investor → Reading the market → Screening → Guru panel → Portfolio → Where money goes → When to invest → What you could earn → What you could lose → Proof from history → Action plan.
* **Download report** in five formats.

## 4. The engine

**Gates first, judgement second.**

|Guru model|Rule applied (0–100, partial credit)|
|-|-|
|Benjamin Graham|P/E ≤ 15, P/B ≤ 1.5 (or P/E × P/B ≤ 22.5), current ratio ≥ 2, profit and dividend record|
|Warren Buffett|ROE ≥ 20% avg and ≥ 15% min, low debt, stable margins, FCF record, P/E below own average|
|Peter Lynch|PEG ≤ 0.8 best, EPS growth 15%+, low debt, penalty above 35% growth|
|Joel Greenblatt|Magic Formula rank: earnings yield + return on capital|
|Joseph Piotroski|F-Score / 9|
|William O'Neil|CAN SLIM proxy: EPS growth, 12-month strength vs index, near 52-week high|
|John Neff|(EPS growth + dividend yield) / P/E ≥ 2, low P/E|
|Saurabh Mukherjea|Coffee Can: revenue growth ≥ 10% and ROCE ≥ 15% every year|
|Raamdeo Agrawal|QGLP: quality, growth, longevity, price|

Scores are blended by risk profile (Conservative / Moderate / Aggressive). Portfolio rules: 10% cap per stock, 25% per sector, max 3 stocks per sector, no small caps for Conservative investors, whole shares only. Timing: lump sum staggered over 2, 3 or 6 months depending on market P/E vs long-term average.

## 5. Live data and forensic calculations

`live.py` downloads company information and the annual income statement, balance sheet and cash flow for each NSE stock, then calculates ROE, ROCE, growth, cash conversion, **Piotroski F-Score**, **Altman Z-Score** and **Beneish M-Score** (8-factor model). Results are cached for 6 hours. If Yahoo Finance is unreachable, the app falls back to the offline sample with a warning. Banks and NBFCs are not judged on industrial-only tests.

## 6. Tests and results

`python test_checks.py` runs 18 named checks on the sample data, including **planted errors** the engine must catch:

|Check|Result|
|-|-|
|Ramesh profiled as Moderate (8/12) and suitable|PASS|
|Panic-seller with no emergency fund blocked|PASS|
|NRI shown PIS / NRE-NRO guidance|PASS|
|Planted: earnings manipulator (Beneish −1.0) rejected|PASS|
|Planted: 60% promoter pledge rejected|PASS|
|Planted: distressed company (Altman Z 0.9) rejected|PASS|
|Banks not judged on industrial-only tests|PASS|
|Weights sum to 100%; stock cap 10%; sector cap held (max 17.5%)|PASS|
|Whole shares only|PASS|
|Every rupee reconciled: 3,85,797 + 1,00,000 + 14,203 = 5,00,000|PASS|
|Conservative investor gets no small caps|PASS|
|All 9 guru scores within 0–100; profile weights sum to 100|PASS|
|Expensive market → 6-month staggered plan|PASS|
|Return range ordered; risk shown in rupees|PASS|
|**Total**|**18 / 18 passed**|

Sample funnel: 40 companies → 24 passed all checks → 15-stock portfolio. `python test_engine.py` runs an end-to-end walkthrough, and `python test_report.py` builds all five report formats.

## 7. How it was built — with AI at every step

|#|Step|Done by|Output|Check|
|-|-|-|-|-|
|1|Choose problem|Claude + owner|Capstone options; stock-market topic chosen|Owner decision|
|2|Blueprint|Claude|Requirements: inputs, guru library, engine, outputs, compliance|Owner review|
|3|Prompt pack|Claude (prompt engineering)|Master prompt + 9 step prompts|Reusable in any AI tool|
|4|Build engine|Claude → Python|Profiler, scoring, portfolio, risk, explain modules|`test_engine.py` in Google Colab|
|5|Publish|Owner|GitHub repository + Streamlit Community Cloud|Live link opens|
|6|Debug live errors|Claude|Fixes for missing folders and libraries|App reboots clean|
|7|Live data|Claude → Python|`live.py` with forensic scores|Fallback to sample tested|
|8|Design and brand|Claude|Dashboard, logo, banner|Visual review|
|9|Story and reports|Claude → Python|`report.py`: 11 chapters, 5 formats|`test_report.py`|
|10|Verification|Claude → Python|`test_checks.py` with planted errors|18 / 18 PASS|
|11|Presentation|Claude + owner|Slides, video script, demo video|Owner sign-off|

**Course concepts applied:** prompt engineering · generative AI · grounded LLM explanations (hallucination control) · machine-learning design (walk-forward validation planned) · data analytics and visualisation · automation · responsible AI.

## 8. Limits and boundaries

* Educational decision-support prototype, **not investment advice**. Offering personalised stock advice to the public needs SEBI registration (Research Analyst / Investment Adviser).
* Yahoo Finance gives about 4 years of statements, so "10-year" measures are approximated; the source is unofficial.
* Promoter pledge and auditor data need exchange filings; not available from Yahoo.
* Backtest applies today's selection to past prices (look-ahead bias). Return ranges are simulations, not promises.
* Machine-learning confirmation layer is designed, not yet built.

## 9. How to run

1. **Online:** open https://nivesh-sarathi-rb.streamlit.app — nothing to install.
2. **Locally:** install Python 3, then `pip install -r requirements.txt` and `streamlit run app.py`.
3. **Google Colab:** upload the files, run `!pip install streamlit yfinance -q`, then `!python test_checks.py`.
4. **Offline sample data:** choose *Sample data* under ⚙️ Data & market settings.
5. **AI explanations (optional):** add a free `GEMINI_API_KEY` or `GROQ_API_KEY` in Streamlit *Settings → Secrets*.

## Folder map

|File / folder|Purpose|
|-|-|
|`app.py`|Streamlit dashboard, story slides, report button|
|`profiler.py`|Eight questions → risk profile and suitability gate|
|`live.py`|Live NSE data and forensic scores|
|`data.py`, `make_sample_data.py`|Data loading; synthetic sample generator|
|`scoring.py`|Filters, red-flag gates, 9 guru models|
|`portfolio.py`|Capped weights, rupees, shares, deployment plan|
|`risk.py`|Volatility, VaR, Monte Carlo, backtest|
|`explain.py`|AI explanations and chatbot with rule-based fallback|
|`report.py`|11-chapter story and PDF/PPTX/DOCX/XLSX/HTML reports|
|`test_checks.py`, `test_engine.py`, `test_report.py`|Verification|
|`fundamentals_sample.csv`, `prices_sample.csv`|Synthetic offline data|
|`nivesh_sarathi_logo.png`, `_banner.png`, `_cover.png`|Brand assets|
|`docs/`|Slides, video script, blueprint, prompt pack (PDF)|
|`outputs/`|Sample reports downloaded from the app|

## Tools and AI used

Claude (Anthropic) as build partner — blueprint, prompts, code, debugging, design and reports · Gemini / Groq LLM API for in-app explanations · Python 3 with pandas, NumPy, scikit-learn, matplotlib · Streamlit and Altair · yfinance (Yahoo Finance) for live NSE data · python-pptx, python-docx, reportlab, openpyxl for reports · Google Colab, GitHub and Streamlit Community Cloud.

---

*Nivesh Sarathi AI: from tips to a tested process. Invest like the legends.*
