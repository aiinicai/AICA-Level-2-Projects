# Source code

| Path | Contents |
|---|---|
| `src/index.html`, `src/style.css` | Page layout and styles |
| `src/*.js` | Application code: `app.js` (engagement, files, session), `stage2*.js` (data preparation), `stage3*.js`–`stage5.js` (Reports A, B, C), `stage6.js` (Report D), `stage7.js` (PDF reports, sign-off), `stage8.js` (additional tests: GST, GSTR-2B, MSME, gaps, near-duplicates, price variance, duplicate payments), `standards.js` (standards table, test references, disclaimers, run log, date pickers), `letter.js` (engagement letter), `expert.js` (expert reports), `milestones.js` (progress, management responses), `ml.js` (isolation forest), `team.js` (encrypted work packs) |
| `config/*.json` | Document types, field mappings and thresholds: changing these needs no code change |
| `lib/` | Bundled open-source libraries: SheetJS 0.18.5 (Apache-2.0), JSZip 3.10.1 (MIT), pdf.js 3.11.174 (Apache-2.0), jsPDF 2.5.1 (MIT), jsPDF-AutoTable 3.8.2 (MIT) |
| `build.py` | Checks the source and builds the single offline file `build/AuditPrism_AI.html` |

## Build

```
python build.py
```

Before building, `build.py` checks that every SIA or QSIA number cited exists in the February 2026 compendium, that no Standard on Auditing is cited, that no test or note cites a standard the tool marks as not addressed, and that no forensic or conclusive wording is used. The build stops if any check fails. Validation results are bundled if `tests/validation.json` is present (see `06_Validation`).
