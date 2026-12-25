# TDS Lens

**An AI-assisted TDS health check under the Income-tax Act, 2025**
AICA Level 2 capstone project by CA Viswanathan M, Membership No. 209258, Batch AICA-L2-B124, Chengalpattu

![Dashboard](docs/screens/03_dashboard.png)

| Link | Address |
|---|---|
| Video (10 minutes) | [paste the YouTube or Drive link] |
| Windows EXE (99 MB) | [paste the Drive link] |

## What it does

From 1 April 2026, TDS rates other than salary sit in section 393. TDS Lens reads a payment ledger, finds where TDS went wrong under the new Act, and shows what it costs to put right.

1. **Read.** Cleans dates, amounts and PAN.
2. **Suggest.** A small offline AI model reads each narration and suggests the nature of payment.
3. **Decide.** The Chartered Accountant settles the doubtful entries.
4. **Apply the law.** A rule engine works out tax, payment code, interest, late fee and disallowance. No AI is used here.
5. **Report.** Dashboard, Excel working papers and a Word letter.

It can also search the Act and the Rules offline, and convert old section numbers to new ones.

## Run it

**EXE:** download and double-click. Windows 10 or 11, 64-bit. No installation. If Windows shows "Windows protected your PC", click *More info*, then *Run anyway*. The EXE has no paid digital signature.

**With Python 3.12 or 3.13:** double-click `run_app.bat`, or:

```
pip install -r requirements.txt
streamlit run app.py
```

**Tests:** `python tests/test_engine.py`

**Build the EXE:** run `run_app.bat` once, then `build_exe.bat`.

## Test results

- 17 of 17 hand-worked tax cases pass.
- The AI model got 57 of 60 unseen narrations right. All three mistakes had low confidence and would go to the reviewer. Both lists were written for this project, so results on real ledgers can be lower.

## Folders

| Path | Content |
|---|---|
| `app.py`, `launcher.py` | Screens and starter |
| `tdslens/` | Law table, rule engine, AI model, search, reports |
| `data/` | Training and test narrations, text of the Act and Rules for search |
| `sample_data/` | Practice ledger, blank format, sample outputs |
| `tests/` | Hand-worked cases |
| `docs/` | Prompt book, report, list of documents, video script, presentation |

## Limits

Salary and payments to non-residents are not computed. Amounts must exclude GST. TDS is taken as deducted on the voucher date. Thresholds are tested only on the entries in the file. Later notifications and circulars are not included. The output needs review by a Chartered Accountant.

All names, PANs and figures in the practice data are fictional. Built with the help of Claude (Anthropic).
