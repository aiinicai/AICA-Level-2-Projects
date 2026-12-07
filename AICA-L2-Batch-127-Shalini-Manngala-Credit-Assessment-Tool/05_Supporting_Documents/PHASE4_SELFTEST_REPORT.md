# Phase 4 self-test report (done before handing over)

| What | How | Result |
|---|---|---|
| Report content | 9 tests: Final report equals the frozen result, Draft report is marked and lists open items, a later statement does not change an old Final report, bad format / bad folder give clear errors | Pass |
| Word, PDF, Excel files | Generated for all 4 sample assessments (12 files); Word and PDF pages converted to images and inspected; Excel re-opened and checked (6 sheets) | Pass |
| Comparison and history | 5 tests: improvement, worsening, same-customer rule, history order, previous-assessment lookup; HTML rendered and inspected | Pass |
| Documents | 7 tests: copy-in, original untouched, duplicate refused, same file name never overwrites, tamper/missing detection, edit/remove with reason, expiry rules, summary for active customers only | Pass |
| Expired-document flag | Medium flag appears only when the document had expired at the assessment date; never changes the grade | Pass |
| Screens | 19 screen tests against a stand-in for Qt (documents page, dialogs, report flow, compare dialog, Dashboard cards and drill-down) | Pass |
| Sample companies end to end | `tools/scenario_selftest.py`: 30 checks incl. all reports and comparison | Pass |
| Safety | Tests now use a temporary data folder so they can never touch your real database or documents; code checked on Python 3.11 syntax | Pass |

**Limit:** as before, the stand-in checks logic and wiring but not how screens look. Opening files in Word / your PDF viewer
is done by Windows and can only be confirmed on your laptop.
