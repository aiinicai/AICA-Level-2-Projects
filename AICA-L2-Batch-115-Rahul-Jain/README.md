# GSTR-2B → Tally Purchase Vouchers  (AICA Level-2 Capstone)

**Author:** Rahul Jain, Chartered Accountant, Dehradun  ·  **Batch:** L2B115-Dehradun
**Folder:** `AICA-L2-Batch-115-Rahul-Jain`

> A small tool that turns a GSTR-2B / GSTR-2A download from the GST portal into ready-to-post
> **Tally purchase vouchers**, with the checks a careful accountant would do by hand — duplicate
> detection, party-ledger matching, arithmetic tie-out and an approval preview — in minutes instead of hours.

This repository is the **demo edition**: it runs completely offline on sample data, needs no Tally
installation, and writes voucher XML to a folder instead of posting it. (The production version used in
my practice connects to a live Tally; it is kept private.)

---

## 1. The problem

For every client, purchase entries must be booked in Tally and matched with what suppliers have reported
on the GST portal (GSTR-2B). In a typical month that means hundreds of invoices per client:

* typing supplier, invoice number, date, taxable value, CGST / SGST / IGST for each bill,
* choosing the right purchase ledger by GST rate and the right party ledger,
* making sure nothing is booked **twice** and nothing is booked with a wrong total,
* treating supplier credit notes as Debit Notes, and setting aside reverse-charge bills.

It is slow, repetitive and error-prone — but it is **rule-based**, which makes it a good candidate for
automation with a human approval step.

## 2. What the tool does

```mermaid
flowchart LR
    A[GSTR-2B / 2A file<br/>.json .xlsx .xls] --> B[Reader]
    B --> C[Validation<br/>totals, rate ledgers, RCM]
    C --> D[Matching against<br/>Tally masters]
    D --> E[Preview Excel<br/>colour-coded status]
    E --> F{Accountant<br/>approves?}
    F -- yes --> G[Voucher XML<br/>Purchase / Debit Note]
    F -- no --> H[Fix & re-run]
```

| Stage | What happens |
|---|---|
| **Read** | Parses the portal's JSON or Excel (and reconciliation-software 2A `.xls`). Multi-rate invoices are merged into one voucher. |
| **Validate** | Taxable + tax must equal invoice value (within a configurable round-off); every GST rate must have a purchase ledger; date and number must exist; reverse-charge bills are set aside. |
| **Match** | Party ledger found by (1) explicit override, (2) same GSTIN in Tally, (3) exact name, else (4) a **new ledger is proposed**. Same party + same supplier invoice number already in Tally ⇒ **skipped as duplicate**. |
| **Preview** | Everything lands in an Excel sheet with a status and remarks per document, so a person approves before anything is booked. |
| **Build** | One Tally voucher XML per ready document: supplier invoice → *Purchase*, supplier credit note → *Debit Note*, with bill-wise reference and correct Dr/Cr signs. |

## 3. Run it

Python 3.9+ is enough.

```bash
pip install -r requirements.txt
python demo.py                                   # uses samples/ and settings.example.json
python -m unittest discover -s tests             # 5 tests
```

Outputs appear in `out/`: `preview.xlsx` and `vouchers/*.xml`.
A saved console run is in [`docs/sample_run_output.txt`](docs/sample_run_output.txt).

The sample (all names and GSTINs are fictional) deliberately contains one example of each situation:

| Sample document | Situation | Result |
|---|---|---|
| HH/101, HH/102 (two rates), HH/103 | normal, multi-rate, small round-off | Ready |
| DP-2026-77 / -79 | inter-state (IGST); ITC not available | Ready (with note) |
| SIS/88 | supplier not in Tally | Ready, **new ledger proposed** |
| HH/CN/05 | supplier credit note | Ready as **Debit Note** |
| RTS/09 | reverse charge | Skipped |
| DS/310 | 3 % rate, no ledger configured | **Error** |
| NE/56 | invoice value does not tie to taxable + tax | **Error** |
| DS/311 | already booked in Tally | **Skipped as duplicate** |

## 4. Design decisions

* **No AI at run time.** Accounting entries must be reproducible and explainable. The same file always gives the
  same vouchers, there is no per-use cost, and no client data leaves the machine.
* **Human in the loop.** The tool prepares and checks; a person approves. Nothing is posted blindly.
* **Everything configurable.** Ledger names, GST-rate mapping, round-off limit, narration, voucher dates live in
  `settings.example.json`, so one codebase serves many clients.
* **Fail loudly.** Anything the tool cannot be sure about is shown in red with the reason instead of guessed.

## 5. How AI was used (see [`docs/AI_USAGE.pdf`](docs/AI_USAGE.pdf))

The tool was **built with an AI assistant (Claude)** as a pair-programmer, working from my accounting
requirements: parsing the portal formats, Tally's XML structure, edge-case rules and test data. The accountant's
role was to define the rules, review every output against real books, and decide what must *not* be automated.

## 6. Limitations and next steps

* Demo edition reads Tally masters from a JSON snapshot; the production edition reads them live from Tally.
* GSTR-2B has no item / quantity data, so vouchers are in accounting mode. **Next step:** extend the same
  pipeline to scanned supplier bills with stock items (OCR → structured invoice → the same validation,
  matching and approval flow).
* Amended returns (B2BA / CDNRA), ISD and import sections are flagged for manual handling, not automated.

## 7. Layout

```
demo.py                  command-line runner
settings.example.json    all configuration
src/gstr2b_reader.py     portal JSON / Excel / 2A .xls parser
src/pipeline.py          validation, matching, Excel preview, XML writer
src/tally_xml.py         Tally voucher XML builder
samples/                 fictional 2B file and Tally master snapshot
tests/                   unit tests
docs/                    sample output, AI usage note
```

© 2026 Rahul Jain — see [LICENSE](LICENSE). Evaluation use only.
