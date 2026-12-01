# Journal Entry Testing Tool

A Python application that tests a general ledger for unusual journal entries and produces an
Excel working paper. It supports the auditor's journal entry testing under SA 240 / ISA 240
(management override of controls). It does not replace professional judgement.

## Quick start

1. Install Python 3.10 or later (on Windows, tick **Add Python to PATH**).
2. Windows: double-click `run_windows.bat`. macOS / Linux: run `sh run_mac_linux.sh`.
3. The browser opens. Keep **Use sample data** selected and click **Run journal entry tests**.

Manual start:

```
pip install -r requirements.txt
streamlit run app.py
```

Command line (no screen):

```
python -m jet.cli sample_data/sample_ledger.csv --trial-balance sample_data/sample_trial_balance.csv --out working_paper.xlsx
```

Exit code 0 = completed, 1 = a test failed (results incomplete), 2 = input problem.

## Input file

`.csv` or `.xlsx`, headings in the first row, one row per journal line.

| Field | Required | Notes |
|---|---|---|
| Entry / voucher number | Yes | Must be unique per entry. If numbers restart by voucher type or year, prefix them first. |
| Posting date | Yes | YYYY-MM-DD is safest. Ambiguous dates stop the run until you choose DMY or MDY. |
| Account code | Yes | |
| Debit and Credit, or Amount | Yes | Amount: positive = debit, or use a Dr/Cr column. Decimal point must be `.` |
| Entry date and time | No | Needed for off-hours and backdating tests |
| Prepared by / Approved by | No | Needed for user and approval tests |
| Narration, Source, Account name | No | |

A test whose data is missing is shown as **Not run** with the reason. It is never shown as passed.

## Tests

| Code | Test | Weight | Why it matters |
|---|---|---|---|
| T01 | Unbalanced entry | 6 | Entries that do not balance suggest an incomplete extract or a control failure. |
| T02 | Mixed posting dates | 2 | One entry number across several dates may indicate reuse or later alteration. |
| T03 | Possible duplicate entry | 4 | Repeated entries can mean double recording or duplicate payment. |
| T04 | Weekend entry | 2 | Entries outside normal working days may bypass review. |
| T05 | Holiday entry | 2 | Entries on holidays may bypass review. |
| T06 | Off-hours entry | 2 | Entries outside business hours may bypass review. |
| T07 | Backdated or post-dated | 3 | A large gap between dates may indicate period manipulation. |
| T08 | Round-sum amount | 1 | Round sums are often estimates or fabricated figures. |
| T09 | Just below approval limit | 3 | Amounts just under a limit may be structured to avoid approval. |
| T10 | Self-approved entry | 5 | Breaches segregation of duties. |
| T11 | No approval above limit | 4 | Material entries without approval evidence a control gap. |
| T12 | Weak or missing description | 2 | Entries without a business explanation are harder to support. |
| T13 | Sensitive keyword | 2 | Words linked to overrides, plugs or unusual transactions. |
| T14 | Infrequent user | 3 | Users who rarely post (for example senior management) merit attention. |
| T15 | Unusual account combination | 1 | A debit/credit pairing seen once is outside the normal pattern. |
| T16 | Seldom-used account | 2 | Dormant or unusual accounts can be used to conceal items. |
| T17 | Large period-end entry | 2 | Period-end manual entries carry higher risk of earnings management. |
| T18 | Amount outlier for account | 3 | Amounts far from an account's normal range (robust statistics). |
| T19 | Machine-learning anomaly | 1 | Isolation Forest highlights unusual combinations of features. A prompt for judgement, not evidence. |

**Risk score** = sum of the weights of the tests an entry fails. High is 6 or more, Medium is 3 to 5,
Low is 1 or 2. Weights are in `jet/rules.py`; score bands are settings. These are design
judgements, so adapt them to the engagement and document why.

Also included: Benford first-digit analysis, trial balance completeness check (opening +
movement = closing), and a follow-up sample (all high, top medium, random unflagged with a fixed seed).

## Settings

The side panel covers the common settings. **Save these settings** writes a JSON file you can
edit and load again; it also holds the others (score bands, generic narrations, sample sizes, ML share).
Amount settings are in currency units and the defaults suit INR: **review them for every client**.
For OMR use 3 decimals, set the thresholds, and choose Friday and Saturday as the weekend if applicable.

## Reliability design

- Amounts are held as whole paise / baisa / cents, so balancing checks have no rounding error.
- Unreadable rows stop the run. If you choose to exclude them, whole entries are removed and listed.
- A failing test is marked ERROR and the working paper is marked INCOMPLETE.
- The working paper records the file's SHA-256 fingerprint, run time, version and every setting.
- Ledger text is written to Excel as text, never as a formula.
- Same file and settings give the same flags, including the machine-learning test and random sample
  (with the same library versions).

## Where AI is used

**Machine learning (offline):** Isolation Forest flags the most unusual 1% of entries. It carries
the lowest weight. It always flags that share, even in a clean ledger.

Everything else, including the written summary, is deterministic rules and statistics.
No data is sent to any external service and no API key is needed.

## Confidentiality

Testing runs locally and the app listens only on this computer. Internet is needed only to install libraries. For the ICAI project use **only the
sample or dummy data**. Never upload client data to GitHub.

## Limitations

- Flags are leads for follow-up, not proof of error or fraud. Unflagged entries are not assured.
- It cannot detect entries missing from the extract unless you supply a trial balance.
- One currency per run. Holidays must be supplied by you.
- Date and time are used as written; no time zone conversion.
- Limits: 2,000,000 rows (memory permitting), 300 MB upload; very large Excel sheets are truncated at Excel's row limit.

## Run the automated tests

```
pip install -r requirements-dev.txt
python -m pytest
```

## Folder guide

| Path | Contents |
|---|---|
| `app.py` | Screen |
| `jet/` | Loader, tests, scoring, report, summary, command line |
| `sample_data/` | Fictional ledger, trial balance and answer key |
| `make_sample_data.py` | Regenerates the sample data |
| `tests/` | Automated tests |
