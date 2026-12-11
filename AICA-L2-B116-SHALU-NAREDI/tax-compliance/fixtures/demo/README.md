# Synthetic multi-client demo files

All records and identifiers in these files are fictional. The PDF files are
clearly marked as synthetic and are not official certificates or tax notices.
Use these files only with a demo environment, not with live tax filings.
The files are not loaded by database seeding or used in automated application
tests; upload them manually only when demonstrating the workflows.

The Docker API startup runs `scripts/seed.py`, which creates the following
clients and associated MSME vendors in the seeded **Demo CA Firm**:

- Acme Industries Pvt Ltd
- Bharat Components Pvt Ltd
- Narmada Textiles Pvt Ltd

The seed is idempotent. Rebuild/restart the API after updating the repository
to add the two new clients to an existing local database:

```powershell
docker compose -f .\infra\compose.yml up -d --build api
```

For the hybrid setup, run `python scripts\seed.py`. To regenerate the sample
files without sending them through the application, run:

```powershell
python scripts/generate_demo_samples.py
```

| Client folder | Aged payables | Optional Udyam text sheet | GST notice | TDS / 26AS / AIS / TIS |
|---|---|---|---|---|
| `acme-industries` | `aged_payables.csv` (copied from the existing 18-row sample) | `synthetic_udyam_information_sheet.pdf` | `synthetic_gst_notice.pdf` | `tds_ledger.csv`, `form_26as.csv`, `ais.csv`, `tis.csv` |
| `bharat-components` | `aged_payables.csv` | `synthetic_udyam_information_sheet.pdf` | `synthetic_gst_notice.pdf` | `tds_ledger.csv`, `form_26as.csv`, `ais.csv`, `tis.csv` |
| `narmada-textiles` | `aged_payables.csv` | `synthetic_udyam_information_sheet.pdf` | `synthetic_gst_notice.pdf` | `tds_ledger.csv`, `form_26as.csv`, `ais.csv`, `tis.csv` |

## Manual demo sequence

1. Sign in with the local demo account shown in the root README.
2. Open **MSME 43B(h)**, select a client, upload that folder's payables CSV,
   and start the analysis. The certificate-like PDF is only a parser
   demonstration sheet and must not be presented as an official certificate.
3. Open **GST Matters**, select the same client, create a matter, and upload
   that folder's synthetic notice PDF. Ingest it, then request a draft reply.
4. Open **TDS / AIS Recon**, select the same client, and upload the matching
   ledger and Form 26AS files. AIS and TIS are optional; upload them to show
   the current summary behavior. Start reconciliation and view the summary,
   exceptions, and workbook export.
5. Change the client selector and repeat with another folder to compare
   client-specific results.

The app does not load or attach these files automatically. Keep each upload
with its matching selected client. TIS is currently counted in the summary;
it is not fully reconciled into exceptions. All analysis and draft content
requires professional review.
