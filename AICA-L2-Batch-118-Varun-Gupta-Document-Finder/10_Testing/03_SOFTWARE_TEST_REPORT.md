# Software test report

Date: 9 December 2026. Scope: Windows workspace, existing standalone EXE and unchanged Python source. All document interactions used synthetic files.

| Test | Expected | Observed | Status |
| --- | --- | --- | --- |
| EXE packaging and startup | Bundled window opens and closes | Window appeared under the packaged process in the original build smoke check. Binary hash matches the copied release file. | PASS |
| GUI dashboard and controls | Search and results render | Source GUI displayed configuration, real progress, matching files, extracts and export completion. | PASS |
| Generate synthetic inputs | Six files in two folders and three pages or sections per file | Two PDF, two DOCX and two TXT files. PDF page counts, DOCX explicit page breaks and TXT separators were checked. | PASS |
| Representative search | Six checked, three matching, nine extracts | All three counts matched and no errors were reported. | PASS |
| Excel export | Four readable sheets and a document hyperlink | Workbook was created through the GUI and reopened with openpyxl. A hyperlink and the expected extract count were checked. | PASS |
| Malformed PDF | Logged as a per-file error | Isolated test produced one error and zero matches. | PASS |
| Legacy .doc and external application open actions | Word COM and desktop open actions work | Functional Windows COM and Excel viewer launch were outside this run. | NOT VERIFIED |
| Packaged runtime end-to-end | Search and export work on a clean Windows machine | Verification covered packaged startup and a source-GUI functional run. | NOT VERIFIED |

See [test evidence](TEST_EVIDENCE.txt), [synthetic inputs](../05_Example_Inputs/README.md) and [screenshots](../08_Screenshots/README.md). The submission workbook uses relative paths for sharing.
