# Example files

| File | What it shows |
|---|---|
| `sample_tally_request_UnitA.xml` | The XML request the sync posts to Tally (HTTP, port 9000) |
| `sample_tally_response_UnitA.xml` | What Tally returns (mock, in Tally's XML structure): purchase, journal and payment vouchers with bill allocations |
| `tally_export_example.csv` | CSV fallback layout (one row per bill allocation) |
| `Example_Output_Cashflow_after_sync.xlsx` | The anonymised cashflow after two syncs. New tabs: Tally_Summary, Tally_Feed, Tally_Exceptions, Tally_Sync_Log. Unit (Categorywise) rows Trade Payables, Freelancers and Admin Costs now include the Tally feed. Press "Enable Editing" in Excel so the formulas calculate. |
| `demo_console_output.txt` | Console output of `run_demo.py`: sync 1, three new vouchers, sync 2, before/after table, verification |
| `verification_report.md` | Independent tie-out: 7 tests, all passed |
| `unit_test_results.txt` | 15 unit tests |

All names and amounts are fictitious / anonymised. Amounts are in OMR.
