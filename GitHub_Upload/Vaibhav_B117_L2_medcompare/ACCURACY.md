# Measured accuracy

All numbers below were measured by `python -m tests.run_eval <folder> text|scan` on the synthetic report set produced by
`python -m tests.make_fixtures` (42 PDFs: 28 text reports, 12 scans, plus a narrative report and a password-protected one that are
scored by other tests). Run date: 2026-12-09, Python 3.12, Windows 11, CPU only.

## Read this first: what these numbers do and do not mean

* **No real patient reports were available.** Every PDF is synthetic, drawn by `tests/make_fixtures.py` in three invented lab layouts
  (A, B, C) with different date formats, units, multi-line names, tiered ranges and a urine panel. Scans are those PDFs rasterised and
  degraded (skew -3 to +3 degrees, noise, one page rotated 90 degrees and one 180 degrees).
* **The parser and the fixtures were written by the same author.** The score therefore measures "does the code read the layouts it was
  designed around", not "how well does it read the reports of lab X". **Expect lower accuracy on real reports**, especially on layouts with
  merged table cells, rotated headers, logos over text, handwritten notes, or non-English text. Treat the review screen as the real safety net.
* The ground truth is the data the generator drew, so there are no labelling errors, but also no real-world surprises.

## Targets vs results

| Metric | Target | Text PDFs | Scans (OCR) | Met? |
|---|---|---|---|---|
| Parameter correct (canonical name, value in standard unit, unit) | text >= 98 %, scans >= 92 % | **344 / 344 = 100.0 %** | **103 / 104 = 99.0 %** | yes / yes |
| Flag correct (high / low / in range / different, from the printed range) | >= 99 % | **344 / 344 = 100.0 %** | **104 / 104 = 100.0 %** | yes |
| Patient name exact | >= 98 % | **28 / 28 = 100 %** | **12 / 12 = 100 %** | yes |
| Report date exact | >= 98 % | **28 / 28 = 100 %** | **12 / 12 = 100 %** | yes |
| Wrong-patient merges | 0 | **0** | | yes (see below) |

Definitions (see `tests/evaluate.py`): a parameter counts as correct only if the canonical name is matched **and** the value
(compared after conversion to the standard unit, tolerance 0.2 %) **and** the unit are right; qualitative results must match as text.
A flag is correct when the computed flag equals the flag implied by the printed range (for qualitative "different" any abnormal flag counts).
Name and date are exact string/date matches per file.

## Failures (all of them)

| File | What went wrong | Was it caught? |
|---|---|---|
| `scan_A_lipid_priya.pdf` (page rotated 90 degrees, noise 6) | OCR read the unit `mg/dL` of **Triglycerides** as `mg/L` (the value 85 itself was read correctly). | **Yes.** `mg/L` cannot be converted to `mg/dL`, so the value is not trended, confidence is 0.50 (< 0.85 threshold), and it appears amber on the review screen and on the Needs Review sheet with the note "Unit mg/L cannot be converted to mg/dL". |

There were **no failures on the 344 text values** and none on names, dates or flags.
Known limitation behind that one failure: an OCR error that turns a unit into *another valid unit* cannot be repaired automatically;
it is only detected because the unit is incompatible with the test. A misread to a *compatible* unit (for example `g/dL` to `g/L`) would convert silently
into a wrong number; plausibility limits (`plausible_min/max` in `data/parameters.json`) may catch some of those and drop confidence, but this was not measured.

## Wrong-patient merges

`tests/test_pipeline_analysis.py::test_wrong_patient_merges_zero` compares every pair of fixture reports belonging to different synthetic people
(different first name and different patient ID): **0** pairs were judged "same". Also tested (`tests/test_patient.py`, `tests/test_ui.py`): names scoring 75 to 90 always raise a question, inconsistent age or sex
raises a question, grouping never merges silently, and the UI never merges without an explicit answer. (A differing patient ID or a missing name also
force a question in the code, but those two rules have no dedicated test yet.) This is a small, synthetic set of 6 invented people; it demonstrates the mechanism, not a statistical guarantee.

## Speed

| Workload | Time |
|---|---|
| Text PDF (1 to 3 pages) | 0.1 to 0.2 s per file |
| Scanned page (300 dpi, deskew + OCR) | 5 to 20 s per page in the run above (measured while the full test suite was running in parallel); 5 to 10 s per page on an otherwise idle machine in earlier runs |
| Packaged exe `--selftest` (text + scan + 3-report comparison + Excel + PDF + window) | 24 s |

The specification's target of 40 s for a 5-page scan was **not measured directly** (all synthetic scans have one page). Extrapolating from the
idle-machine figure gives about 25 to 50 s, which is borderline; on a slower laptop it will exceed 40 s. OCR runs on a background thread with a
progress bar and a Cancel button, so the window stays responsive.

## Other automated checks (184 tests, all passing in the final build)

Unit tests for names, dates, ranges, units, dictionary matching and patient matching; pipeline tests (page-by-page text/scan classification,
every value has page + bbox + confidence, corrupt / empty / non-PDF files, password-protected files, cancel); analysis tests (trend labels,
earliest-to-latest ordering, same-date reports, blanks not zero, range changes); network-guard test; export tests (Excel sheet names, frozen
panes, live formulas, cached values, native charts, PDF page numbers, disclaimer on every page, embedded fonts, landscape + 8-date split,
Excel/PDF value equality); UI tests (drag and drop of one file / several files / a folder, single-file flow, multi-file ordering, Export disabled until
Confirm, Cancel during OCR, a corrupt PDF among good ones, wrong-patient questions); and the packaged exe's own `--selftest`.

## How to reproduce

```bat
python -m tests.make_fixtures C:\temp\fx            rem writes the 42 PDFs and their ground-truth .json files
python -m tests.run_eval C:\temp\fx text
python -m tests.run_eval C:\temp\fx scan
```
