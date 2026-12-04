# Samlaun Billing — Android

## Modes

### 1) On this phone (default) — Option 3
- UI + **local database on the device** (`files/local_db.json`, menu, settings)
- Embedded API at `http://127.0.0.1:8765` (no PC required)
- Optional **Google Sheet sync** via Apps Script (`GAS WebApp URL` + `SYNC_SECRET` in Settings)
- Works offline; sync when the phone has internet

### 2) PC server (classic)
- WebView → PC `http://IP:8000` (PC must be running)

Switch anytime: app menu (⋮) → **Connection mode**.

## How phone mode works

```
Samlaun UI (bundled)  →  localhost:8765  →  LocalDb on phone
                                    ↘ (optional online)
                                 Google Apps Script / Sheet
```

Same login users as seed/PC: Owner, Chartered Accountant, Miraki, Staff.

## Build & run

1. Open `Android app` in Android Studio → Run ▶  
2. First launch uses **On this phone** automatically  
3. Log in and bill offline  
4. Admin → Settings: set `GAS WebApp URL` and `SYNC_SECRET` (same as PC `.env`) to sync  

## Full phone-mode features

- Auth + role tabs (admin / staff / kot)
- Invoice create/edit/cancel, preview totals, printable bill
- KOT create/edit/status → invoice
- Advance receipts, bill payments, manual/auto advance adjust
- Guests lookup/upsert/edit/ledger/checkout
- Menu CRUD (admin), settings, users, references, dashboard
- Print via HTML (Print button / auto-print) for invoices & receipts
- Google Sheet pull every ~20s when `GAS WebApp URL` is set; push from Google Sheet panel

## Sync notes

- Same Apps Script (`Code.gs`) as the PC — set **GAS WebApp URL** + **SYNC_SECRET** in Settings  
- Prefer pull at shift start, push after busy periods  
- One primary writer reduces conflicts  


## Project layout

```
app/src/main/java/com/samlaun/billing/
  SamlaunApp.kt          starts local API
  SetupActivity.kt       phone vs PC mode
  MainActivity.kt        WebView
  Prefs.kt
  local/
    LocalDb.kt           JSON DB on device
    LocalApiServer.kt    /api + static UI
    SheetSync.kt         GAS pull/push
assets/web/              built frontend
assets/seed/             starter DB + menu
```
