# Assumptions & next steps

## Defaults used (questions unanswered)

1. **Spreadsheet** — Connect via `SPREADSHEET_ID`. Can reuse the Telegram bot Sheet; invoice header `Paid / Adjusted` is aliased to `Paid/Adjusted`.
2. **Users** — Stored in the **Users** Google Sheet tab (not SQLite), so one database.
3. **PDFs** — WeasyPrint + Jinja2 inside Docker. On bare Windows without GTK, PDF routes return 503; use Docker for PDFs.
4. **Seed admin** — `admin` / value of `ADMIN_PASSWORD` (default `admin123`).
5. **`Code.gs`** — Left untouched; Telegram bot and web app can share one Sheet.

## Acceptance tests

| # | Status |
|---|---|
| 1 Sample bill 2,048 | **Pass** (`pytest` `test_sample_pos_bill_2048`) |
| 2 FIFO allocation | **Pass** (`test_fifo_acceptance_case_2`) |
| 3 Split payment | **Pass** (unit) — full UI path needs live Sheet |
| 4 Overpayment | **Pass** (unit) |
| 5 Checkout refund | Implemented in `ops.checkout_guest` — manual Sheet check |
| 6 Cancel releases adj | Implemented in `ops.cancel_invoice` — manual Sheet check |
| 7 Menu refresh | Cache + `POST /api/admin/refresh-cache` |
| 8 Concurrent numbers | Process-wide `asyncio.Lock` in `sheet_write_lock` |
| 9 FY reset 1 Apr | **Pass** (`test_fy_reset_april_1`) |
| 10 Commission report | Implemented in `reports._commission` |

Run: `cd backend && pytest -q` → **13 passed**.

## Next steps (optional)

- Point `.env` at your Sheet + service account and run `docker compose up --build`.
- Change admin password immediately.
- If sharing the Telegram Sheet, avoid editing the same invoice row from bot and web at the same second (both use locks, but separately).
- Add real PWA PNG icons under `frontend/public/` if you want richer install icons.
- Guest Statement PDF endpoint can be wired to `/api/guests/{id}/statement.pdf` (HTML print works today from ledger).
