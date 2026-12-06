# JE Analysis Tool: security notes

Review date: 06-Dec-2026. Automated checks: `python -m pytest tests -q` (tests/test_security.py).

## Design
* Runs only on this computer. The server listens on 127.0.0.1 (loopback), so it cannot be reached
  from the network. It makes no internet or cloud calls.
* Uploaded data is held in memory only and discarded when the tool stops. Nothing is written to disk
  except the Excel workpaper you choose to download, and a technical log
  (%LOCALAPPDATA%\JE_Analysis_Tool\je_analysis_tool.log) that holds no financial data or search terms.

## Issues found and fixed
| # | Issue | Risk | Fix |
|---|---|---|---|
| 1 | Any website open in the browser could upload or replace data (CSRF) | High | A secret token, new for each session, is required on every API call; foreign Origins are refused |
| 2 | DNS rebinding: a malicious site could read loaded financial data | High | Requests are served only when the Host header is 127.0.0.1 or localhost |
| 3 | Any website could shut the tool down | Medium | Covered by fixes 1 and 2 (also applies to the tab-close signal) |
| 4 | Excel formula injection: narration text like `=HYPERLINK(...)` became a live formula or link in the report | High | Report cells are always written as plain text, never as formulas or links |
| 5 | No upload size limit (memory exhaustion) | Low | 750 MB per file (env JE_MAX_UPLOAD_MB) |
| 6 | Malicious Excel files (XML bombs) | Medium | defusedxml added as a required package; openpyxl uses it automatically |
| 7 | Search terms written to the log | Low | Query strings are no longer logged |
| 8 | Missing browser hardening | Low | CSP, X-Frame-Options DENY, nosniff and no-referrer headers added |

Already safe: template downloads cannot reach other files (path traversal), all data shown in the page
is HTML-escaped (XSS), and the browser is launched without a shell (no command injection).

## Remaining risks (accept or manage)
* **Shared Windows servers (Citrix / RDS):** another user logged on to the same server could open the
  tool's page while it is running. Run it on a personal PC, or click Exit when you are done.
* **Unsigned .exe:** Windows SmartScreen shows a warning. A code-signing certificate removes it and
  proves the file has not been tampered with.
* **Downloaded workpapers contain client data:** store them under the engagement's normal
  confidentiality controls.
* **Build supply chain:** packages are installed from PyPI with version ranges. For a controlled
  release, build on a clean PC and keep the built .exe and its SHA-256 hash on record.
