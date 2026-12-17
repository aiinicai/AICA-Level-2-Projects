# Validation (SIA 240 para 4.2: validating the tool's outputs)

The app was validated against synthetic data with **known outcomes**: 38 anomalies were deliberately planted in the data, and an answer key lists each one. A tool can be trusted only if it finds what is known to be there.

| File | What it does |
|---|---|
| `VALIDATION.md` | The scorecard: each planted anomaly, the test that should find it, and the result on the full and the small data sets. |
| `validation.json`, `validation_small.json` | The machine-readable results; the same results are shown inside the app on the Standards page. |
| `validate.py`, `common.py` | Opens the built HTML file in a headless browser (Playwright), loads the data, runs every test and matches the red flags with the answer key. Also runs the alternate-format data (Set B), and reads the five earlier audit reports to check the points found and the repeat observations against the answer key. |
| `test_final_checks.py` | 41 checks of the final build: no network requests during a full run; the standards claims shown in the app and printed in the reports; prior reports, repeat observations, auditor's observations and notes; dates, sign-off, the reminder for blank milestone dates, the unsaved-work warning and a saved session restoring everything. |
| `AuditPrism_ML_Validation.ipynb` | Google Colab notebook: re-computes the isolation-forest anomaly scores with scikit-learn and compares them with the app's JavaScript model. |
| `Data_Generator/` | The Python scripts that create the synthetic data and the answer key (`generate_raw_data.py`, `write_raw_files.py`, `check_raw_files.py`, `make_engagement_letter.py`, `make_prior_reports.py`). The output is the same on every run. |

To re-run (on a computer with Python): `pip install playwright pandas openpyxl` and `playwright install chromium`, then set the paths at the top of `common.py` and `validate.py` and run `python validate.py`. For the small set, set the environment variable `AP_SMALL=1`.

All data is fictitious. No client data was used at any stage.
