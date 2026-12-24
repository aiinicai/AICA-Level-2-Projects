# Banking NIM Simulator

PyQt6 desktop application for the **ICAI AI Level 2 capstone**. It shows how a change in the policy rate, CASA share, or mix of earning assets affects net interest income and net interest margin.

## Run in Python IDLE 3.15 on Windows

1. Install the standard **64-bit CPython 3.15** build with Tcl/Tk and IDLE. Open PowerShell in the folder containing `app.py` and `requirements.txt`.
2. Install the project dependencies using the same interpreter that will run IDLE.

   ```powershell
   py -3.15 -m pip install -r requirements.txt
   ```

3. Start IDLE 3.15 with the project entry point open.

   ```powershell
   py -3.15 -m idlelib -e app.py
   ```

4. In the IDLE editor window, choose **Run → Run Module** or press **F5**. The simulator opens in its own window. Close the simulator to return to the IDLE shell.

If the `py` launcher is unavailable, open IDLE 3.15 from the Windows Start menu, then run `import sys; print(sys.executable)` in its shell to find the interpreter. If IDLE reports `pythonw.exe`, use the adjacent `python.exe` for terminal commands. Substitute `& "C:\path\to\python.exe"` for `py -3.15` in both commands.

## Capstone walkthrough

1. Select **Load sample data**. On **Baseline inputs**, check income of ₹80 crore, expense of ₹30 crore, earning assets of ₹1,000 crore, interest-bearing liabilities of ₹600 crore, and CASA of 25%. Baseline NII is **₹50 crore** and NIM is **5.00%**.
2. On **Dashboard**, select **Optimistic** for the +100 bp scenario. The full-year result is **₹90 crore income**, **₹33 crore expense**, **₹57 crore NII**, and **5.70% NIM**. Hover over the charts for each scenario's monthly values.
3. Open **Monthly repricing**. Income responds in month 1. The funding rate stays at **5.00%** for six months, then rises to **6.00%** in month 7. The 5.70% full-year NIM includes both funding rates.
4. On **Scenarios and asset mix**, set the Optimistic policy change to **0 bp** and its CASA share to **35%**. At unchanged total funding of ₹800 crore, interest-bearing liabilities fall to **₹520 crore**. Full-year expense becomes **₹26 crore**, NII becomes **₹54 crore**, and NIM becomes **5.40%**.
5. To isolate an asset-mix shift, restore Optimistic CASA to 25% and keep the policy change at 0 bp. Set Optimistic category balances to **700** for Retail loans and **300** for Corporate loans. The weighted yield rises by **25 bp** and forecast NIM reaches **5.25%**.
6. Select **Export Excel** or **Export PDF** and choose the destination. Both exports include all three scenarios, the baseline, model assumptions, and monthly schedules. The PDF also includes the scenario charts.

## Model and input conventions

- Enter interest amounts for the selected reporting period and average balances for that period. Baseline NII is interest income less interest expense. Rates are annualized by multiplying the period ratio by 12 divided by reporting months. Forecast NIM uses full-year forecast NII divided by earning assets. The monthly table displays annualized monthly NIM.
- The cost of interest-bearing funds uses interest-bearing liabilities as its denominator. The blended cost uses total funding, including CASA. An interest-bearing cost has no value when the applicable balance is zero.
- The amount selector labels the entire analysis. Enter all figures using the selected unit. The application does not convert previously entered numbers when the unit changes.
- Baseline reported ratios are optional reconciliation inputs. The model uses calculated ratios. The asset mix reference shows the weighted category yield alongside the yield implied by actual interest income. A scenario's mix changes the calculated yield by the difference between its weighted category yield and the baseline mix yield.
- The model applies 100% of a single policy shock to assets in month 1 and to interest-bearing funding in month 7. It treats CASA as zero-cost, allows signed forecast rates, and holds total funding and earning assets constant. The scope is net interest profitability.
- For a 100% CASA baseline, enter total funding directly and set interest-bearing liabilities and expense to zero. Enter a starting rate for any scenario that adds interest-bearing liabilities.
- Leave a scenario's CASA blank to inherit the baseline. In the asset grid, leave an individual scenario balance blank to inherit that category's baseline balance. Baseline and scenario category balances must each sum to total earning assets. Commit edits in the asset grid with Enter or Tab.
- Scenario changes are measured against the first scenario. Positive and negative shocks both work. Scenario names are editable.

## Run the checks

```powershell
py -3.15 -m unittest discover -v
```

`nim_model.py` contains the calculation engine, `app.py` the interface, `nim_charts.py` the chart renderer, and `nim_reports.py` the report writers. The tests exercise the engine, workbook export, and a PyQt6 dashboard/PDF smoke test.
