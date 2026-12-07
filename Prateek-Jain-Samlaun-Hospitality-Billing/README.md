# Samlaun Food & Beverages – Billing Web App

Production web app for **Samlaun Hospitality Pvt Ltd** to bill room-service and restaurant orders, manage guest advances, allocate payments, and print GST tax invoices.

- **Frontend:** React 18 + Vite + TypeScript + Tailwind + shadcn/ui (PWA)
- **Backend:** Python FastAPI + Google Sheets (via Service Account)
- **PDFs:** WeasyPrint → Google Drive

---

## Quick start (Docker – recommended)

### 1. Prerequisites

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) installed and running
- A Google account
- About 20 minutes for Google Cloud setup (one-time)

### 2. Create a Google Sheet

1. Open [Google Sheets](https://sheets.google.com) → **Blank** spreadsheet.
2. Name it e.g. `Samlaun Billing`.
3. Copy the **Sheet ID** from the URL:
   `https://docs.google.com/spreadsheets/d/`**`THIS_IS_THE_ID`**`/edit`
4. You can reuse the same Sheet that powers the Telegram bot (`Code.gs`) if you already have one.

### 3. Create a Google Cloud Service Account

1. Go to [Google Cloud Console](https://console.cloud.google.com/).
2. Create a project (or pick an existing one) → enable billing if prompted (Sheets API is free within quota).
3. **APIs & Services → Library** → enable:
   - **Google Sheets API**
   - **Google Drive API**
4. **APIs & Services → Credentials → Create Credentials → Service account**.
5. Name it `samlaun-billing` → Create → Skip optional roles → Done.
6. Open the service account → **Keys → Add key → Create new key → JSON** → download the file.
7. Rename the downloaded file to `service-account.json` and place it in this project folder (same level as `docker-compose.yml`).
8. Open the JSON and copy the `client_email` (looks like `samlaun-billing@….iam.gserviceaccount.com`).

### 4. Share the Sheet (and Drive folder) with the service account

1. Open your Google Sheet → **Share**.
2. Paste the `client_email` → role **Editor** → Share (uncheck “Notify”).
3. Optionally create a Drive folder for PDFs, share it the same way (Editor), and copy its folder ID from the URL:
   `https://drive.google.com/drive/folders/`**`FOLDER_ID`**

### 5. Configure environment

```bash
copy .env.example .env
```

Edit `.env`:

| Variable | What to put |
|---|---|
| `SPREADSHEET_ID` | Sheet ID from step 2 |
| `GOOGLE_SERVICE_ACCOUNT_JSON` | `./service-account.json` |
| `DRIVE_FOLDER_ID` | Folder ID from step 4 (optional; bootstrap can create one) |
| `JWT_SECRET` | Any long random string |
| `ADMIN_PASSWORD` | Change from `admin123` |

### 6. Start the app

```bash
docker compose up --build
```

- App: http://localhost  
- API docs: http://localhost:8000/docs  
- Login: username `admin`, password from `.env`

On first start the backend **bootstraps** missing tabs, seeds Settings + Menu, and creates a default admin user.

### 7. Edit menu / rates in Google Sheets

Open the Sheet → **Menu** tab. Change a rate or set `Active` to `No`.  
In the app: **Menu → Refresh from Sheet** (or wait ≤ 60 seconds).

---

## Local development (without Docker)

### Backend

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# macOS/Linux:
# source .venv/bin/activate
pip install -r requirements.txt
copy ..\.env.example ..\.env   # then edit
uvicorn app.main:app --reload --port 8000
```

> WeasyPrint needs system libraries (Pango/Cairo). On Windows, prefer Docker for PDF generation, or install GTK3.

### Frontend

```bash
cd frontend
npm install
npm run dev
```

Open http://localhost:5173 (proxies `/api` to the backend).

### Tests

```bash
cd backend
pytest -q
```

---

## Default roles

| Role | Can do |
|---|---|
| `admin` | Everything + cancel invoices, settings, users, menu write |
| `cashier` | Bills, payments, checkout, receipts, reports |
| `waiter` | New bills, view guests/menu (no cancel / settings) |

---

## Project layout

```
Samlaun/
├── backend/          FastAPI app
├── frontend/         React + Vite PWA
├── nginx/            SPA reverse-proxy config (used by frontend image)
├── docker-compose.yml
├── .env.example
├── service-account.json   (you add this – never commit)
├── Code.gs           Legacy Telegram bot (optional, untouched)
└── README.md
```

---

## Safety notes

- Never commit `service-account.json` or `.env`.
- Change `ADMIN_PASSWORD` and `JWT_SECRET` before real use.
- Invoice numbers and money writes are locked so two staff never get the same number.
- Saved invoices are never edited; cancel + re-bill for corrections (GST audit trail).
