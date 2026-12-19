"""Developer tool: runs the automated tests and writes the test report (Excel): every scenario with how the app handles it and
the test that proves it, plus the unit, browser and self-test results.
Usage: python tools/make_test_report.py [browser_results.json] [output.xlsx]"""
import io
import json
import sys
import unittest
from datetime import datetime
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

SCENARIOS = [
    # area, scenario, how the app handles it, proving test(s)
    ("Import", "SAP S/4HANA, Tally and other ERP layouts", "Columns recognised automatically (identifiers in config); layouts saved per client", "test_detect_sap_layout; UI: Import current-year SAP trial balance"),
    ("Import", "Old .xls, CSV with ; or tab, cp1252 / UTF-16 text", "File type read from its first bytes; encoding and separator detected", "test_csv_semicolon_cp1252_decimal_comma; test_xls"),
    ("Import", "Heading not on row 1, several sheets, total / sub-total rows", "Heading row guessed; sheet chosen; total rows left out with a message", "test_csv_semicolon_cp1252_decimal_comma"),
    ("Import", "Amounts as text: 1,23,456 · (500) · 500- · 500 Cr · ₹ · decimal comma", "Every format converted; unreadable values listed", "test_amount_formats"),
    ("Import", "GL codes damaged by Excel (1.0E+05), leading zeros", "Codes read as text; damaged codes flagged as errors", "test_damaged_codes_and_duplicates"),
    ("Import", "Duplicate GL codes (several company codes)", "Added together, with the codes named in the message", "test_damaged_codes_and_duplicates"),
    ("Import", "TB does not net to zero / opening + Dr - Cr ≠ closing", "Difference shown; each failing GL listed; import blocked until fixed", "test_engine: arithmetic checks"),
    ("Import", "Wrong, corrupt, empty, PDF, Word or password-protected file", "Plain message, nothing changed", "test_file_kinds; UI: Unreadable file gives a plain message"),
    ("Import", "Macro workbook (.xlsm)", "Values only; macros never run", "test_engine: security"),
    ("Re-import", "Same file imported twice", "Detected from its fingerprint; asks before importing again", "UI: Same file again is detected"),
    ("Re-import", "Updated TB: new, gone, renamed, renumbered GLs", "Report after import; gone GLs set to zero with links kept; one click carries mapping to renumbered GLs", "test_reimport"),
    ("Size", "10,000 - 50,000 GLs", "22,000 GLs: build 2.7 s, Excel 4.9 s; auto-mapping 0.01 ms per GL; grids load rows as you scroll", "test_fast_keyword_matches_original; timing run"),
    ("Text", "&, <, >, quotes, Unicode, long names", "Shown and printed correctly; file names cleaned", "test_file_names"),
    ("Text", "Names starting with = + - @ in Excel", "Written as plain text (no formula)", "test_excel_formula_injection"),
    ("Text", "Pasted text with hidden formatting / scripts", "Cleaned with nh3 allow-list", "test_round_trip_and_sanitise"),
    ("Units", "Change of reporting unit", "All figures recalculate; typed last-year figures offered for conversion", "test_engine: unit tests; company page dialog"),
    ("Units", "Balance sheet off by rounding", "Casting check shows it, or (setting) the largest row absorbs it", "test_short_period_and_rounding"),
    ("Years", "First year (no comparatives)", "Comparative columns removed; first-year wording", "test_engine: first financial year"),
    ("Years", "Period not 12 months", "Period start date; 'Period ended' heading and the non-comparability note", "test_short_period_and_rounding"),
    ("Years", "Roll forward; twice; before Final; last year changed later", "Blocked if the year exists; warning before Final; previous-year check re-syncs", "UI: Roll forward to next year; test_engine: roll forward"),
    ("Versions", "Numbered versions v0.x / v1.0 / v1.x / v2.0", "Automatic and manual; restore moves forward", "test_version_numbers; UI: Save a version and compare"),
    ("Versions", "Final lock and reasoned unlock", "Changes blocked while Final; unlock reason in the audit trail", "test_lock_blocks_changes; UI: Mark Final locks the year"),
    ("Versions", "Compare any two versions", "Figures and inputs, exportable to Excel", "test_compare_versions"),
    ("Versions", "Prove which file was issued", "Fingerprint of every export; Check a file", "test_files_and_fingerprint"),
    ("Backups", "Full backup with password; restore; wrong password", "Encrypted backup; safety copy before restore; plain messages", "test_backup_password_and_restore; UI: Full backup and restore"),
    ("Backups", "Damaged data file", "Health check at start; restore an automatic backup or start fresh (damaged file kept)", "test_damaged_file_detected"),
    ("Deleting", "Company or year deleted by mistake", "Recycle bin with restore", "test_recycle_bin; UI: Recycle bin"),
    ("Deleting", "GL with mapping or adjustments", "Asks first; says what is linked; Undo available", "editors: TB delete"),
    ("Audit", "Every change recorded, before → after", "Sealed chain detects changes made outside the app", "test_audit_seal_detects_tampering"),
    ("Audit", "Undo", "Last changes reversible from the top bar", "UI: Undo reverses the last change"),
    ("Documents", "Edit every element of the full set", "Every title, sentence, label, number, schedule, signature and cover is clickable", "test_every_element_editable; UI: Document Studio"),
    ("Documents", "Report set, reserved pages, attached auditor's report", "Order, reserve / attach, page numbering per report, contents with pages", "test_pdf_numbering_index_attachment; test_word_sections_fields_and_attachment"),
    ("Documents", "Themes, fonts, colours, negatives, zero, logo", "Theme + overrides per company; live preview", "test_theme; UI: Look"),
    ("Documents", "Wording of every fixed sentence", "Config defaults + per-company overrides; label overrides", "test_report_set_and_wording"),
    ("Documents", "File names with version, date and time", "Pattern in settings", "test_file_names; UI: Export"),
    ("Mapping", "Rules without hard-coding", "Fields and operators in config; conditions, priority, scope; test and re-apply", "test_rules_*; UI: Custom mapping rule"),
    ("PC", "Desktop window missing (no WebView2)", "Opens in the browser", "Self-test: Desktop window"),
    ("PC", "Downloads in the desktop window", "Save-as box, last folder remembered, Open file / folder", "Desktop-window test under a virtual display"),
    ("PC", "Output file open in Excel / Word", "Saved as 'name (1)' with a message", "components._free_path"),
    ("PC", "App opened twice / port busy", "Second launch says it is open; next free port used", "Manual check: second launch and busy port"),
    ("PC", "Small laptop screen (1366 × 768)", "Every screen tested at 1366 × 768", "UI: Every screen opens"),
    ("Situations", "New company - first financial year", "No comparatives; period from incorporation ('period ended'); first-year to-dos", "test_r6: new company uses incorporation date"),
    ("Situations", "Existing company - first time in this app", "Asks for last year's TB, printed figures and last year's schedules", "test_r6: existing first time; Home to-do list"),
    ("Situations", "Company already in the app - next year", "Roll forward from the start screen; first-year flags, UDIN and variance comments reset", "test_r6: next year after first year; UI: next-year situation"),
    ("Template", "Updating figures through the pre-filled template", "How-to box on every sheet, Fields sheet, before → after review, nothing changes until accepted", "test_r6: round trip changes nothing; one edit shown"),
    ("Documents", "Long words, wide numbers, narrow columns", "Widths from content, one table size, numbers never wrap, words never split, landscape when wide", "test_r6: every cell fits"),
    ("Review", "Large movements against last year", "Variance review flags them; comments saved, audited, printed in Excel", "test_r6: variance review; UI: review tools"),
    ("Review", "Stale dates, wrong amounts, misspelt fields in texts", "Wording check lists each with a suggestion", "test_r6: wording check"),
    ("Review", "Reviewer comments before issue", "Review notes raised / cleared with supporting files; flagged before Final", "test_r6: review notes; UI: review tools"),
    ("Versions", "What changed between two versions", "Compare + Word changes document", "test_r6: changes document; UI: review tools"),
    ("Safety net", "Unexpected error", "Plain message, nothing half-saved, details in Error report", "Friendly error handlers; UI suite has no unhandled errors"),
]


def run_unit():
    loader = unittest.TestLoader()
    suite = loader.discover(str(ROOT / "tests"))
    rows = []

    class Res(unittest.TextTestResult):
        def addSuccess(self, t):
            super().addSuccess(t)
            rows.append({"Test": t.id().split(".", 1)[-1], "Result": "Pass", "Detail": ""})

        def addFailure(self, t, err):
            super().addFailure(t, err)
            rows.append({"Test": t.id().split(".", 1)[-1], "Result": "Fail", "Detail": str(err[1])[:200]})

        def addError(self, t, err):
            super().addError(t, err)
            rows.append({"Test": t.id().split(".", 1)[-1], "Result": "Fail", "Detail": str(err[1])[:200]})
    unittest.TextTestRunner(stream=io.StringIO(), resultclass=Res).run(suite)
    return pd.DataFrame(rows)


def main():
    ui_json = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("/tmp/ui_suite.json")
    out = Path(sys.argv[2]) if len(sys.argv) > 2 else ROOT / "docs" / "Test report.xlsx"
    unit = run_unit()
    ui = pd.DataFrame(json.loads(ui_json.read_text())) if ui_json.exists() else pd.DataFrame(columns=["Test", "Result", "Detail", "Seconds"])
    from ui.selftest import run_selftest
    st = pd.DataFrame(run_selftest())
    sc = pd.DataFrame(SCENARIOS, columns=["Area", "Scenario", "How the app handles it", "Proved by"])
    sc.insert(0, "#", range(1, len(sc) + 1))
    summary = pd.DataFrame([
        ["Date", datetime.now().strftime("%d-%m-%Y %H:%M")],
        ["Unit tests", f"{(unit['Result'] == 'Pass').sum()} of {len(unit)} pass"],
        ["Browser tests (every main flow, from an empty data folder)", f"{(ui['Result'] == 'Pass').sum()} of {len(ui)} pass"],
        ["Self-test on the build PC", f"{(st['Result'] == 'Pass').sum()} pass, {(st['Result'] == 'Warning').sum()} warning, {(st['Result'] == 'Fail').sum()} fail"],
        ["Scenarios covered", len(sc)],
    ], columns=["Item", "Result"])
    with pd.ExcelWriter(out, engine="openpyxl") as w:
        for name, df, widths in (("Summary", summary, [60, 40]), ("Scenarios", sc, [5, 12, 55, 70, 60]), ("Unit tests", unit, [70, 10, 80]),
                                 ("Browser tests", ui, [70, 10, 90, 10]), ("Self-test", st, [14, 40, 10, 80, 10])):
            df.to_excel(w, sheet_name=name, index=False)
            ws = w.sheets[name]
            for i, wd in enumerate(widths):
                ws.column_dimensions[chr(65 + i)].width = wd
            ws.freeze_panes = "A2"
    print(summary.to_string(index=False))
    print("written", out)


if __name__ == "__main__":
    main()
