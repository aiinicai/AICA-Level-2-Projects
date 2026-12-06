# AttendBox

A mobile-first **staff attendance web app** built for employers who need simple, verifiable attendance for office and field staff. Built with React, TypeScript, Vite, Tailwind and Firebase (Google sign-in + Firestore). Originally generated in Google AI Studio and then hardened.

## Features

- **Selfie punch** (IN / OUT) with the device camera
- **GPS geofencing** – punch accepted only within a set radius of an office / site
- **Office Wi-Fi (IP) check** as an alternative to GPS
- **Kiosk mode** – one shared device at the entrance, protected by an admin PIN to exit
- **Shifts and grace time** with automatic late marking
- **Regularisation requests** (missed punch) with admin approve / reject – maker-checker enforced
- **Admin panel** – today's attendance, monthly reports, employees, sites and shifts
- **Hardened Firestore rules** – PINs are stored only as SHA-256 hashes, employees can see only their own data, and punches cannot be edited after creation (see `firestore.rules` and `security_spec.md`)

## Who becomes the admin? (employer first-run)

**No admin e-mail is hard-coded.** After you deploy the app on your own Firebase project:

1. The **employer opens the app first** and signs in with Google.
2. On a brand-new database, that first verified Google account is automatically recorded as the owner/admin (one-time claim, enforced by `firestore.rules`; only one claim can ever succeed).
3. The app shows **First-time setup** – the employer creates the admin Employee Code and PIN.
4. The employer then adds employees, sites and shifts. Employees sign in with Google once, then use their Employee Code + PIN.

> Open the app yourself immediately after deploying, so nobody else claims the admin role first.

## Setup (once per employer)

Prerequisite: [Node.js](https://nodejs.org) 20+.

1. Create a project at the [Firebase console](https://console.firebase.google.com).
2. **Authentication** → Sign-in method → enable **Google**. Under Settings → Authorized domains, add the domain where you will host the app.
3. **Firestore Database** → create a database, then open **Rules** and paste the contents of `firestore.rules` → Publish.
4. **Project settings** → Your apps → add a **Web app** → copy the config values into `firebase-applet-config.json` (replace the `YOUR_...` placeholders; use your database id, `(default)` unless you created a named one).
5. Install and run:

```bash
npm install
npm run dev      # opens on http://localhost:3000
npm run build    # production build in dist/
```

Camera and location need HTTPS (or localhost), so host the `dist/` folder on Firebase Hosting, Netlify, Vercel or similar.

## Project structure

```
App.tsx, index.tsx        App shell and entry point
components/               Login, Kiosk, Camera, EmployeeHome and admin/ screens
services/                 db.ts (Firestore layer), attendance.ts (rules and calculations), utils.ts
hooks/useGpsValidation.ts GPS accuracy and distance validation
firestore.rules           Security rules
firestore.rules.test.ts   Adversarial test payloads for the rules
security_spec.md          Security specification
```

## Notes

- `firebase-applet-config.json` holds public web identifiers, not secrets. Security comes from the Firestore rules, so always publish `firestore.rules`.
- The `GEMINI_API_KEY` in `.env.example` is a leftover from AI Studio; AttendBox does not need it to run.

## Author

Submitted by AMCO (Agarwal Maheswari & Co., Chartered Accountants, Kolkata) for AICA Level 2.
