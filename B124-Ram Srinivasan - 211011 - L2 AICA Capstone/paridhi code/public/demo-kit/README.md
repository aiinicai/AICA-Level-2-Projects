# Paridhi — Synthetic Indian CA Statutory Audit Demo Dataset

A rich, realistic, ready-to-upload synthetic dataset for demonstrating **Paridhi (Scope and Fee Guard for Statutory Audit)** across **5 consecutive financial years (FY 2022–23 to FY 2026–27)** and **5 engagement partners** (including **CA Ramasubramaniam Srinivasan**).

## Folder Contents

| Path | Records | Description |
|---|---|---|
| `staff_rates.csv` | 24 rows | Indian CA firm roster including 5 Partners (CA Ramasubramaniam Srinivasan, CA Rajeshwar Nair, CA Meenakshi Iyer, CA Arvind Krishnan, CA Vikramaditya Rao), Managers, Senior Associates, and Articles (₹800–₹7,200/hr). |
| `engagements.csv` | 20 rows | 20 statutory audit engagements evenly distributed across 5 FYs (FY 2022–23 through FY 2026–27 — 4 per FY) and 5 partners (4 per partner). |
| `engagement_letters/*.txt` | 20 files | Individual signed multi-clause engagement letters (`ENG-2026-07_letter.txt` – `ENG-2026-26_letter.txt`) covering clauses `1.1`–`6.1`. |
| `timesheets_week12.csv` | 63 rows | Raw **unclassified** weekly timesheet export spanning all 5 outcomes plus 3 intentional duplicate rows. |
| `attendance_week12.csv` | 144 rows | Full Monday–Saturday attendance log (24 staff × 6 days) for variance reconciliation against logged timesheets. |

## Privacy & Synthetic Data Notice

All company names, CIN/LLPINs, fees, hours, and engagement letter terms are **100% synthetic** and created strictly for product demonstration and academic submission.
