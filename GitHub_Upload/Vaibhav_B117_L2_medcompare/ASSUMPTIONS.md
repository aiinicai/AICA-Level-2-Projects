# Assumptions and decisions

The specification asked for autonomous work with no questions. Every judgement call made along the way is listed here so it can be
reviewed. Items marked **[DOCTOR]** need a clinician's review before real-world use.

## Safety and wording
1. **No diagnosis, ever.** Values are described only as "above range" / "below range" / "different from expected", against the range
   **printed on that same report**. The software never uses its own "normal" ranges to flag a value (the dictionary has plausibility
   limits only, used to catch OCR slips, never to label a result).
2. The disclaimer text is fixed: *"Automated summary for convenience only. Verify against the original report and consult a qualified doctor."*
   It is shown on every screen and dialog, on every Excel sheet (top banner and print footer) and on every PDF page.
3. **[DOCTOR]** `data/critical_values.json` is a **placeholder**: thresholds were written from general reference knowledge, not clinically
   reviewed. A critical alert is raised when the report itself prints a critical flag, or when a value crosses one of these placeholders.
   Every place that shows an alert also says the thresholds are unreviewed.
4. **[DOCTOR]** Severity words ("mild", "moderate", "marked") are purely descriptive distance-beyond-the-limit cut-offs (10 % and 25 %,
   editable in Settings). They are not clinical grades.
5. **[DOCTOR]** The plain-language "what this test measures" lines (`data/glossary.json`) describe the test only; they never interpret a result.
6. A short list of trend words (New abnormal, Worsening, Improving, Normalised, Changed within range, Stable, ...) is computed from the
   distance beyond the nearest limit of each report's own range; a change under the threshold (10 %, editable) is "Stable".

## Reading accuracy
7. **Accuracy over coverage.** A value that cannot be read confidently is shown, highlighted and listed on the Needs Review sheet, never
   silently guessed. Plausibility checks only *suggest* a correction (shown in the notes); the user decides.
8. If OCR cannot read a unit, the dictionary unit is **assumed**, flagged, and confidence is reduced. If a unit is readable but cannot be
   converted to the standard unit (for example mg/dL printed where mg/L is expected) the value is not trended and is flagged.
9. Confidence = base score x penalties (unmapped name, fuzzy name match, OCR repair, missing/guessed unit, ambiguous range, implausible
   value, flag mismatch, incompatible unit). The review threshold is **0.85** (editable).
10. Dates are read **day-first** (Indian convention) unless the text makes it unambiguous. Date priority for ordering: sample collection,
    then reported, then registered, then PDF metadata, then the user is asked. Same-date reports become separate columns in upload order.
11. Reference ranges with several tiers (male/female, age bands, "desirable/borderline/high") are resolved with the patient's sex and age
    when available; when the right tier cannot be chosen the range is marked ambiguous and confidence drops.
12. Qualitative results (Negative, Positive, Trace, "2-3 /hpf") are compared as text. They are flagged "different" only against a
    printed qualitative or numeric reference.
13. Narrative reports (ultrasound, X-ray, ECG ...) are copied as impression text, labelled with their report, and never interpreted or
    compared numerically.
14. Languages: English reports only. Hindi/regional scripts are not supported (OCR models and the dictionary are English).

## Patient identity
15. Name similarity uses RapidFuzz after normalisation (titles, case, initials). **>= 90** with consistent age (allowing for the dates
    between reports) and sex = same person (automatic). **75 to 90** = the user is asked. **< 75** = treated as different people; the user
    chooses "compare anyway" or "split". Different patient IDs/UHIDs force a question. A missing name always forces a question.
16. Nothing is ever merged silently: even a chain A~B~C does not hide an A/C disagreement.
17. When reports are split, each patient group is reviewed and exported separately.

## Privacy
18. **No network.** A runtime socket guard blocks connect/DNS in the app process (and the selftest asserts it is active). There is no
    telemetry, update check, font download or model download: the OCR models are inside the wheel and bundled in the exe.
19. Logs contain no file names, patient names, dates, IDs or values (a filter redacts them; exception messages are dropped, only the
    exception type and code location are kept).
20. Page images created for OCR/preview live in a per-session temp folder that is wiped on exit and by "Start over". A cache of results
    is **off** by default (opt-in in Settings). "Clear all local data" deletes cache, logs, learned name corrections, settings and temp images.
21. Passwords for protected PDFs are used for one open call and never stored. For such files a low-resolution page preview is kept in the
    session temp folder (wiped on exit) so the review screen can still show the page.
22. "Remember my name corrections" saves only *printed name -> canonical test name* pairs (no patient data) in `%APPDATA%\MedCompare`.

## Exports
23. Excel and PDF are both built from **one** `ExportModel`, so values cannot disagree. Excel stores numbers as numbers; blanks (parameter
    not on that report) stay blank, never 0. Change and % change are live formulas with cached values for viewers that do not recalculate.
24. The default file name is `{PatientName}_Report_Summary_{YYYYMMDD}` using the latest report date, reduced to letters (any script),
    digits, space, dot, underscore and hyphen. Existing files are never overwritten silently when exporting through the helper API;
    in the UI the standard Save dialog asks about overwriting.
25. The PDF comparison page is landscape and split into blocks of 8 dates when there are more.
26. PDF fonts: DejaVu Sans (from Matplotlib) is embedded so the micro sign, superscripts and comparison signs always render.

## Packaging
27. One-folder (not one-file) build: faster start-up, fewer antivirus false positives, and the Qt DLLs stay replaceable (LGPL).
28. Unsigned exe: SmartScreen may warn. Code signing needs a purchased certificate and is out of scope; see README.md.
29. Python 3.11 or 3.12 only (3.13+ lacked some wheels when this was built). The dev environment used Python 3.12, installed per-user via
    winget with the user's consent.
30. The project may live in OneDrive. `build_exe.bat` honours `MEDCOMPARE_VENV` and `MEDCOMPARE_OUT` so the virtual environment and the
    PyInstaller work folders can sit outside the synced folder (OneDrive locks and re-uploads thousands of small files).

## Test data
31. No real patient reports were available. All fixtures are **synthetic**, generated by `tests/make_fixtures.py` in three invented lab
    layouts, with scans produced by rasterising and adding skew, noise and 90/180 degree rotation. The parser and the fixtures were written
    by the same author, so the measured accuracy is optimistic for real-world reports (see ACCURACY.md).
