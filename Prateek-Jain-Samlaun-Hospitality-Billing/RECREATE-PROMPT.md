# Master prompt — rebuild “Samlaun” F&B billing (PC + Android + Google Sheet)

Copy everything below the line into another LLM to recreate the same application.

---

## Role

You are a senior full-stack engineer. Build **Samlaun**, an offline-capable Food & Beverages billing system for a hospitality property (default brand: **Samlaun Hospitality / Samlaun Food & Beverages**). Deliver a working monorepo: **PC web app**, **Android phone app**, and **Google Apps Script** that share one Google Sheet as the cloud store.

Do not invent a generic POS. Match the product below end-to-end.

---

## Product goal

Staff create kitchen orders (KOT), sales invoices, advances/receipts, allocate payments to bills, manage guests/menu, print thermal bills, and share invoices on WhatsApp.  
**Phones work fully offline** with a local database, then sync to Google Sheet when configured.  
**PCs** run a FastAPI backend + React UI and also sync to the same Sheet.  
Multiple stations (PC + phones) merge with **last-write-wins (LWW)** on `Updated At` (local wins ties).

Timezone: **Asia/Kolkata**. Currency: **INR** with Indian grouping (`₹1,23,456.00`).

---

## Tech stack (required)

| Layer | Stack |
|-------|--------|
| PC backend | Python 3.11+, FastAPI, uvicorn, Pydantic, bcrypt + JWT, Jinja2, WeasyPrint (PDF), httpx |
| PC frontend | React 18, TypeScript, Vite, Tailwind, TanStack Query, React Router, PWA |
| Android | Kotlin, AppCompat, WebView, NanoHTTPD local HTTP server, Gson, FileProvider |
| Cloud | Google Apps Script Web App (`Code.gs`) + Google Sheet tabs |
| Packaging | `install.bat`, `start.bat`, optional PyInstaller portable exe, debug APK |

Repo layout:

```
Samlaun/
  start.bat
  install.bat
  .env.example
  Code.gs
  backend/          # FastAPI app, data/, templates/, web/ (built UI)
  frontend/         # Vite React source
  Android app/      # Gradle project; embed built frontend in assets/web/
  dist/             # portable zip + APK output
```

---

## Users & roles

Seed users (create if missing):

| Username | Role | Password |
|----------|------|----------|
| Owner | admin | Owner@123 |
| Chartered Accountant | admin | CA@123 |
| Miraki | kot | Miraki@123 |
| Staff | staff | Staff@123 |

Role permissions:

- **admin** (also aliases: owner, ca, accountant): everything including Menu, Guests, Settings, Sheet sync panel
- **cashier / staff**: Invoice, Advance, Pending, KOT
- **kot / waiter**: KOT only

Auth: JWT Bearer. Also accept `?access_token=` on print/PDF URLs (browser navigation has no Authorization header).

---

## UI routes & UX

Desktop-style “busy” restaurant UI (not a generic SaaS dashboard). Function keys:

| Key | Screen |
|-----|--------|
| F5 | New Invoice / Sales Invoice list |
| F4 | KOT |
| F6 | Advance (receipts) |
| F7 | Pending invoices |
| F8 | Food Menu (admin) |
| F9 | Guest Details (admin) |
| F10 | Settings |

Each invoice row / after-save actions: **Edit**, **Print**, **WhatsApp**.

Print on PC opens thermal PDF in a new tab (blob URL).  
Print on Android navigates **same WebView** to thermal HTML (pop-ups don’t work).

WhatsApp must share the **invoice PDF** (bill layout), not only plain text.  
On Android: native PDF + FileProvider → installed WhatsApp / WhatsApp Business.  
On PC: Web Share API with PDF file if available; otherwise download PDF + open WhatsApp chat.

---

## Data model (Google Sheet tabs = local JSON collections)

Exact headers matter (sync + formulas).

### Settings
`Key, Value, Note`  
Defaults include: Business Name, Bill Title, Phone, Email, GSTIN, PAN, SAC Code, CGST % (2.5), SGST % (2.5), Invoice Prefix (`SH`), Receipt Prefix (`RC`), Refund Prefix (`RF`), Quick Discount % (`5,10,15,20`), Footer, Address, Drive Folder ID, Station ID, Thermal Printer IP, Thermal Printer Port (9100), Thermal Width, **GAS WebApp URL**, **SYNC_SECRET**.

### Menu
`Item Code, Category, Item Name, Rate, Tax Type, Active, Updated At`  
Tax Type = `GST` or `MRP`. Empty Rate ⇒ MRP item.

### Guests
`Guest ID, Guest Name, Room No, Mobile, Check-in, Check-out, Status, Remarks, Updated At`

### References (commission)
`Reference Name, Commission %, Mobile, Active, Updated At`

### Invoices
`Invoice No, Date, Time, Guest ID, Guest Name, Room No, Total Qty, Sub Total (GST Items), Sub Total (MRP Items), Discount %, Discount Amt, Taxable Value, CGST, SGST, Round Off, Grand Total, Reference, Commission %, Commission Amt, Status, Paid / Adjusted, Balance, Payment Status, Created By, PDF Link, Updated At`

Sheet formulas (reapplied after mirror):

- Paid / Adjusted = SUMIF Adjustments by Invoice No  
- Balance = 0 if Cancelled else Grand Total − Paid/Adjusted  
- Payment Status = Cancelled / Paid / Partly Paid / Pending  

### InvoiceItems
`Invoice No, Date, Guest Name, Item Code, Item Name, Category, Qty, Rate, Amount, Tax Type, Status, Updated At`

### Receipts
`Receipt No, Date, Time, Guest ID, Guest Name, Room No, Type, Cash, Bank, Bank Mode, Total, Remarks, Received By, Adjusted, Unadjusted, Updated At`  
Types include: Advance, Bill Payment, Checkout, Refund.

### Adjustments
`Adj ID, Date, Receipt No, Invoice No, Guest Name, Amount, Method, By, Updated At`

### KOTs / KOTItems
Kitchen order header + lines; statuses (e.g. Open → Preparing → Ready → Delivered / Cancelled); link `Invoice No` when billed.

### Users
`Username, Password, Role, Active, Password Hash, Updated At`  
Keep plain Password for Sheet recovery + bcrypt hash for app login.

Local PC DB file: `backend/data/local_db.json` with the same collections. Android: equivalent JSON under app storage.

Invoice numbering: `PREFIX/FY/0001` with optional station letter `PREFIX/FY/A-0001`. FY resets **1 April** (India).

---

## Billing math (must match exactly)

For each line:

1. Split by Tax Type: **GST items → food_sub**; **MRP items → mrp_sub** (no GST on MRP).
2. Discount (% or flat ₹) applies to **food_sub only**, capped at food_sub.
3. Taxable = food_sub − discount.
4. CGST = round2(taxable × CGST%); SGST = round2(taxable × SGST%).
5. Net = taxable + CGST + SGST + mrp_sub.
6. **Grand Total = round to nearest rupee** (half-up). **Round Off = Grand − Net** (show on bill when ≠ 0).
7. Commission = taxable × commission % (if reference set).
8. After payments: recompute Paid/Adjusted, Balance, Payment Status from Adjustments (FIFO: oldest unadjusted receipt → oldest open invoice).

Money helpers: 2-decimal money + whole-rupee settle. Never leave float junk on prints.

---

## Sync design (critical)

Google Apps Script Web App (`Code.gs`):

- Auth via JSON body `secret` matching Script Property **`SYNC_SECRET`**
- Actions: `ping`, `pull`, `mirror` (merge), `users`
- **Never wipe** a non-empty tab with empty payload
- Merge LWW by primary key + `Updated At`; **local wins ties**
- Child rows (InvoiceItems, KOTItems): per-parent, side with newer max timestamp wins
- After mirror, reapply Invoice/Receipt live formulas
- Push tab order: Settings → Menu → Guests → References → Receipts → Adjustments → Invoices → InvoiceItems → KOTs → KOTItems → Users
- Also run `setup()` to create tabs + QUERY report sheets (Pending Invoices, Final Invoices, Unadjusted Receipts, Payments Register, Cash-Bank Summary, Sales Summary, Commission Report, Item Sales, Guest Ledger)

PC:

- Env: `GAS_WEBAPP_URL`, `GAS_SYNC_SECRET`, `STATION_ID`, JWT secret, etc.
- After writes: async mirror push; background pull ~every 20s
- Skip machine-local settings on merge (Station ID, GAS URL/secret, thermal printer)

Android (local mode):

- Persist dirty flags; **push then pull** every ~20s when GAS URL + SYNC_SECRET set
- Bootstrap: pull before first push if needed

Frontend: admin Google Sheet panel (password unlock) + auto pull every ~20s / on focus.

---

## PC backend API (parity required)

Rough surface (JWT protected except login):

- `POST /api/auth/login`, `GET /api/auth/me`
- Menu, Guests, References CRUD
- KOTs create/update/status
- Invoices preview/create/update/cancel/get + `GET .../pdf?thermal=true` + `GET .../whatsapp`
- Receipts create/list; Adjustments manual/auto
- Settings get/put; Users admin
- `POST /api/sheets/sync`, `POST /api/sheets/pull`
- Reports export (json/xlsx/pdf) as available
- Serve built frontend from `backend/web` in packaged mode

PDF: WeasyPrint from Jinja templates `invoice_thermal.html`, `invoice_a4.html`, `receipt_thermal.html`, etc. Show Round Off line when present.

---

## Android architecture (required)

Two modes in Setup:

1. **Local (default)** — NanoHTTPD on `http://127.0.0.1:8765` serves embedded `assets/web` + `/api/*` implementing the same routes as FastAPI (`ApiRouter` + `LocalBilling` + `LocalDb`).
2. **PC mode** — WebView loads `http://PC-LAN-IP:8000`.

Features:

- Thermal print HTML page with: Send to Wi‑Fi ESC/POS (TCP 9100), System print, Back, Share on WhatsApp (PDF)
- Do **not** auto-fail the page by silently auto-sending to a dead printer; user taps Send
- JS bridge `window.SamlaunAndroid`:
  - `isAndroidApp()`
  - `shareInvoiceWhatsApp(invoiceNo)` → build thermal PDF natively → WhatsApp
  - `shareWhatsAppPdf(base64, filename, phone)` for PC-server PDFs
- FileProvider for PDF share; package queries for WhatsApp + WhatsApp Business
- Clear cache / reopen setup from overflow menu

Build: embed `frontend/dist` into `Android app/app/src/main/assets/web` before APK assemble. Output APK to `dist/Samlaun-app-debug.apk`.

---

## Print & WhatsApp rules

1. **Print must work on PC localhost** — detect Android via `SamlaunAndroid` bridge, **not** by hostname `localhost` (that bug causes 401 on PC).
2. Thermal bill layout: brand, GSTIN/PAN, bill no/date/party/phone, item table, subtotal, discount, CGST/SGST, qty/net, round off, grand total, footer.
3. WhatsApp = **PDF invoice**, not long text bill (text endpoint may remain as fallback only).

---

## How to run

- `install.bat` — create venv, pip install, npm install  
- `start.bat` — start uvicorn `0.0.0.0:8000` + `npm run dev` on 5173, open browser  
- Portable: `dist/Samlaun-Portable/Samlaun.exe`  
- Android: install debug APK; local mode needs no PC  

Vite proxy `/api` → backend 8000 in dev.

---

## Acceptance checklist (ship only when all pass)

1. Login as Owner; create invoice with GST + MRP lines, % discount; grand total is whole rupees; Round Off shown when needed.  
2. Print opens PDF on PC without 401.  
3. Pending → collect payment → status becomes Paid/Partly Paid; Balance updates; Sheet sync reflects same.  
4. KOT → convert/create invoice.  
5. Advance receipt + FIFO allocation to oldest pending bills.  
6. Cancel invoice releases adjustments / sets Cancelled.  
7. Android local: create bill offline, Print thermal page, WhatsApp opens with **PDF**, sync to Sheet when GAS URL+secret set.  
8. Two devices editing different invoices merge without wiping tabs.  
9. Menu/Guests admin-only; Miraki sees KOT only.  
10. FY invoice numbers reset on 1 April.

---

## Implementation order

1. Local JSON store + billing math + FastAPI auth/API  
2. React UI (Invoice, KOT, Advance, Pending, Menu, Guests, Settings)  
3. Jinja thermal/A4 templates + PDF  
4. `Code.gs` setup + mirror/pull + formulas  
5. PC sheet sync + auto pull/push  
6. Android LocalDb/ApiRouter parity + WebView shell  
7. Thermal ESC/POS + WhatsApp PDF share  
8. `install.bat` / `start.bat` / pack APK + portable  

---

## Non-goals / constraints

- Do not require always-on internet for phone billing.  
- Do not use purple SaaS-looking UI; keep practical restaurant counter UI.  
- Do not wipe Google Sheet data on empty sync.  
- Do not share WhatsApp as text-only when PDF is possible.  
- Keep GST/MRP split correct on **all** platforms (PC, Android, Apps Script).

Build the complete working system now.
