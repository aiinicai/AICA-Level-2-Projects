# Project Summary: Journal Entry Testing Tool

**Course:** AICA Level 2, Capstone Project
CA Davis George Roy / 278723 / Batch Number 127 Muscat Chapter (Oman)

## Problem
Auditors must test journal entries for signs of management override and error. Manual sampling
covers a small part of the ledger and is hard to document consistently.

## Solution
A local Python application that reads the whole ledger, runs 19 rule-based, statistical and
machine-learning tests, scores each entry, checks completeness against a trial balance and produces
an Excel working paper with a follow-up sample and reviewer columns.

## Technology
Python, pandas, scikit-learn (Isolation Forest), openpyxl, Streamlit.

## Demonstration result (fictional data)
3,020 entries and 6,040 lines with 20 deliberately planted exceptions. Every planted exception was
detected by its intended test. 50 entries were flagged in total (4 high, 9 medium, 37 low).
This shows the tests work as designed on this data; it is not a measure of accuracy on real ledgers.

## Benefits
- Covers 100% of the lines supplied instead of a sample
- Every flag carries a plain-language reason
- Repeatable and documented: file fingerprint and settings are recorded

## Limitations
See README. Flags need auditor judgement.

## Possible extensions
Tally demo-company import, comparison with the prior period, multi-currency support.
