# Sample data (all made up)

Every name, institution, account number, policy number, reference and amount in this folder is **fictional**. Don't use these files as real financial, legal or tax records. The layouts are generic and don't copy any real bank's format.

## statements/ — import these into the app
| File | Contents |
|---|---|
| `sample_statement_salary_account.csv` | 23 entries, 2 Jan to 31 Mar 2026. Opening ₹1,25,000.00 (1 Jan 2026), closing ₹1,45,350.00. Every running balance reconciles. |
| `sample_statement_spouse_account.csv` | 1 entry: the ₹25,000 transfer from the salary account on 3 Jan 2026. Opening ₹50,000.00, closing ₹75,000.00. |

The [user manual, section 6](../USER_MANUAL.md#6-try-it-import-the-sample-bank-statements) walks through importing both and matching the transfer.

## documents/ — add these in Documents → Add files...
| File | Contents |
|---|---|
| `bank_statement_synthetic_2page.pdf` | The salary-account statement as a 2-page PDF with one entry deliberately missing (₹7,800 on 5 Feb 2026). The app reads its 22 entries and reports the mismatch at 8 Feb. See the manual, section 6. |
| `gold_invoice_synthetic.pdf` | A made-up jeweller's invoice |
| `ppf_statement_synthetic.pdf` | A made-up PPF account statement |
| `ulip_annual_statement_synthetic.pdf` | A made-up ULIP annual statement |

## reference/ — plain lists for comparing or typing in by hand
The app doesn't import these directly.
- `members.csv`, `accounts.csv`: the made-up family and accounts
- `portfolio_transactions.csv`, `ppf_accounts.csv`, `insurance_ulips.csv`, `cash_ledger.csv`: activity and policies
- `precious_metals.csv`, `properties.csv`, `valuations.csv`: assets and their values

Conventions: dates are YYYY-MM-DD, and amounts are in INR with two decimals.
