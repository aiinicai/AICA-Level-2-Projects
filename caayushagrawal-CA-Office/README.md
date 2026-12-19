# CA Office — Chartered Accountant Firm Management PWA

AICA Level 2 Capstone Project.

CA Office is a Progressive Web App (PWA) for small Indian Chartered Accountant firms. It brings the day-to-day office routine into one installable web app.

Live demo (AI Studio): https://ca-office-1.ai.studio

## Features

- **Attendance** with GPS (office radius check) and camera capture, leave requests and attendance corrections
- **Tasks** — task management for the team
- **Chat** — AES-GCM encrypted in the browser
- **Office / Client master** — client records, compliance, DSC, UDIN and articleship tracking, office configuration
- **Password vault** — AES-GCM encrypted entries
- **Offline mode** — data is cached locally and queued while offline
- **Optional backend** — a Google Apps Script (Google Sheets / Drive) backend script is included in `src/services/appsScriptCode.ts`, with an in-app setup guide

The first registered user becomes the Admin.

## Tech stack

React 19, TypeScript, Vite, Tailwind CSS 4, vite-plugin-pwa, lucide-react, xlsx.

## Project structure

```
src/
  App.tsx, main.tsx, types.ts, index.css
  components/   Navbar, LoginModal, AttendanceView, TasksView,
                ChatView, OfficeView, VaultView, SetupGuideModal
  services/     store.ts (local storage data layer), crypto.ts (PBKDF2 / AES-GCM),
                appsScriptCode.ts (Google Apps Script backend code)
public/         icon.svg, favicon.ico
```

## Run locally

Prerequisite: Node.js

```
npm install
npm run dev
```

Then open http://localhost:3000.

## Notes

- Data is stored in the browser's `localStorage` by default.
- `.env.example` comes from the AI Studio template. The source code in `src/` does not call the Gemini API, so no API key is needed to run the app.
- `bun.lock` is the lockfile from the original export; `npm install` also works.
