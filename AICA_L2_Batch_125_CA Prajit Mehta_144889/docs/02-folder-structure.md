# Paper 02: Folder structure

**Built so far:** `engine/`, `licensing/`, `db/` (tables, private database, connections), `services/`, `security/` (encryption, masking), `documents/` (checks, reading) and `web/`.
Tables are in `db/models.py` instead of `models/`, and migrations are in `migrations/` instead of `alembic/`. Login and logs are in `services/`. `outputs/` holds files and PDFs. `backup.py` makes and restores backups. There is no `jobs/`: reminders and expiry warnings are worked out when a page opens, and nothing is emailed. The plan was:

```
ca-payroll-suite/
  CLAUDE.md
  pyproject.toml
  docker-compose.yml
  alembic/                    database migrations
  docs/                       papers, user manual, Windows Server guide
  rulepacks/
    IN.json                   central rules
    GJ.json                   Gujarat rules
    schema.json               format check for any pack
  src/payroll/
    engine/                   PURE calculation: no database, web, file or clock
      rules.py                which rule applies on a date; month splitting
      money.py                Decimal, rounding methods, Indian format
      wages.py                50% rule and iteration
      attendance.py           shifts, midnight, weekly off, paid days
      overtime.py  leave.py  pf.py  esi.py  pt.py  lwf.py
      minimum_wage.py  bonus.py  gratuity.py  settlement.py
      tax/                    slabs, rebate, surcharge, HRA, monthly TDS
      payslip.py              assembles one employee's month
    models/                   SQLAlchemy tables
    services/                 workflows, permission checks, transactions
    security/                 login, 2FA, masking, encryption, vault, audit
    documents/                upload checks, OCR, QR, image masking
    outputs/                  payslip PDF, registers, ECR, ESI, Form 138, bank, Tally XML
    web/                      routes, templates, static files, PWA
    jobs/                     reminders, retention, expiry warnings
    config.py
  tests/
    engine/  services/  web/  security/  screens/  load/
    samples/                  made-up documents only
  scripts/                    backup, restore, demo data, key rotation
```

## Layer rules (checked by an automatic test)
| Layer | May use | Must not use |
|---|---|---|
| `engine` | Python standard library only | Everything else |
| `services` | engine, models, security, documents, outputs | web |
| `outputs` | figures passed in, `security.masking` | direct database queries |
| `web` | services | models or engine directly |

A further test scans `engine/` for number literals that look like statutory rates, so a hard-coded rate fails the build.

## What this computer still needs
Nothing. PostgreSQL and Tesseract come as Python packages and are included in the client program. Commits are made with a Python library, because Git is not installed.
Document reading is in **English only**. Hindi and Gujarati need two more Tesseract data files.
