# Security review

Reviewed 13 December 2026 against the security-review checklist (secrets, input validation, injection, sensitive data, dependencies). The app is a single-user tool that runs on the user's own laptop; authentication, rate limiting and row-level security do not apply.

## Automated checks

| Check | Tool | Result |
|---|---|---|
| Static code scan | bandit 1.x on `pfwage/` and `app.py` | No issues (0 low / 0 medium / 0 high) |
| Known vulnerable packages | pip-audit on `requirements.txt` | No known vulnerabilities |
| Hard-coded secrets | search for key patterns (`sk-…`, `AIza…`, `api_key = "…"`) | None found |
| Logging of data | search for `print` / `logging` in app code | None |
| Security tests | pytest (see Test_Report.md) | Formula injection, key not echoed in errors, HTTPS enforcement, leak check, upload limits all tested |

## Checklist

| Area | Control | Status |
|---|---|---|
| Secrets | API key typed into a password box per session; never written to disk, logs or the working paper; error messages show only the HTTP status. `.gitignore` excludes `.env` and `.streamlit/secrets.toml` | Pass |
| Network exposure | `.streamlit/config.toml` binds to `localhost` only, XSRF protection on, telemetry off, error details hidden from the page | Pass |
| File uploads | `.xlsx`/`.csv` only, 5 MB cap (app and server), 10,000-row cap, every cell validated with row-numbered messages, parser errors replaced by a safe message | Pass |
| Spreadsheet (CSV/Excel) injection | Text starting with `=`, `+`, `-`, `@`, tab or CR is prefixed with `'` and the Excel writer has `strings_to_formulas` off. **A test found this was not working for pandas 3 string columns; fixed and covered by a test** | Pass (fixed) |
| AI calls | Off by default. Cloud endpoints must use HTTPS; plain HTTP only for loopback. Cloud mode requires a confirmation tick. Only aggregates and masked text are sent; a final leak check blocks sending if a real name or identifier is visible | Pass |
| AI output | Rendered as Markdown with HTML disabled (Streamlit default). Unknown or reworded placeholders are flagged | Pass, see residual risk 3 |
| Data at rest | The app writes nothing to disk. The placeholder table lives in memory for the session | Pass |
| Dependencies | Minimum versions set in `requirements.txt` | Pass, see residual risk 4 |

## Residual risks

1. **Data is in memory while the app runs.** Close the browser tab and the terminal window after use.
2. **Masking recall is not perfect.** Names that are not in the register and that the user does not tag (e.g. a third party mentioned in the context box) will be sent. The review screen and the tag table are the safety net. This is why the AI only receives aggregate figures, not employee rows.
3. **Markdown links in AI output** are clickable. Do not click links in an AI draft.
4. **Versions are not pinned.** For a submission, freeze exact versions after a clean install (`pip freeze > requirements-lock.txt`) and re-run pip-audit periodically.
5. **Cloud provider retention.** Even on paid tiers providers keep requests for abuse monitoring (for example 30 days). For real client work use a local model or written client consent (CA Act, Second Schedule, Part I, clause 1; DPDP Act duties from May 2027).
