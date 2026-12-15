# Test report

Run on 13 December 2026, Python 3.13, pytest 9.1, Streamlit 1.68. Re-run any time with `run_tests.bat` (or `python -m pytest --cov=pfwage`).

**Result: 177 passed, 0 failed. Line coverage of the calculation package: 99%.**

## What is tested

| File | Tests | Covers |
|---|---|---|
| `tests/test_pf.py` | 27 | EPFO FAQ Q7 September scenarios A, B and C to the paisa; Q13 October salary bands in whole rupees; the 17-9-2026 split; ₹25,000 vs ₹25,001 boundary; age 58; higher-wage members; paid days for mid-month joiners; bad inputs |
| `tests/test_wages_and_gratuity.py` | 22 | 50% add-back (incl. Taxmann's ₹1,00,000 30/70 example), exactly-50% case, special allowance as wages, terminal items excluded, employer-PF option; gratuity year rounding (6 months vs 6 months 1 day), vesting, fixed-term, ₹20 lakh cap |
| `tests/test_engine_and_loader.py` | 49 | All 20 planted sample cases; summary reconciles to employee rows; admin minimum ₹500 / ₹75; unsupported months; register validation (file type, size, rows, missing columns, bad Y/N, dates, numbers, negatives, duplicates, paid days) |
| `tests/test_privacy_note_exports.py` | 60 | Masking of names, PAN, GSTIN, Aadhaar, UAN, phone, e-mail, UPI, IFSC, account numbers; consistent placeholders; restore and invented-placeholder detection; leak check; AI payload contains no names or IDs; HTTPS enforcement; key never echoed in errors (network mocked); Excel sheets; formula-injection guard; Word note |
| `tests/test_real_registers.py` | 12 | Real-world registers: title rows above the headings, other heading names, register on a later sheet, Gross/Net/deduction columns left out, totals row skipped, Excel row numbers in errors, this app's own working paper refused with a clear message, blank template |
| `tests/test_app.py` | 7 | Headless run of the Streamlit app with both samples; AI off by default; cloud mode blocks sending until the consent box is ticked |

## Coverage

| Module | Coverage |
|---|---|
| engine.py, exports.py, gratuity.py, note.py, pf.py, rules.py, wages.py | 100% |
| loader.py | 98% |
| privacy.py | 98% |
| money.py | 86% (unused input types in the number parser) |
| **Total** | **99%** |

## Bugs the tests found and fixed during the build

1. **Formula injection:** a salary-register name such as `=cmd|...` reached the Excel working paper as text that Excel could treat as a formula, because pandas 3 stores text in a new column type the guard did not check. Fixed; test added.
2. **Account numbers read as UAN:** a 12-digit bank account number after "A/c" was masked as a UAN. Pattern order fixed; test added.
3. **Placeholder numbering:** names were numbered by length rather than order of appearance, so "Raka Joshi and Ms. Punam JJkai" became PERSON_2 and PERSON_1. Now numbered left to right.
4. **Unsupported month crashed the summary** instead of showing a message. Fixed; test added.

## Manual checks

- The app was run in Chrome at 1440×1000 with both samples: no errors on the page; headline tiles, findings chart, masking preview and the cloud-AI payload preview were inspected on screen.
- A known difference with EPFO's FAQ table (EDLI in scenario B, ₹86.67 vs ₹100) is recorded in `docs/Assumptions_and_Law.md` and pinned by a test so any change is deliberate.
