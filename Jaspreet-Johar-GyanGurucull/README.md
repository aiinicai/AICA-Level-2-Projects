# Gyan Gurucull

Taxation coaching platform ("An Initiative by CA J S Johar") for CA Inter, CS Executive and CMA Inter:
doubt-session booking, MCQ practice with paid unlock, subscriptions and an admin dashboard, with a
fully automatic UPI payment-confirmation flow. Available as a website, an Android/iOS app and a Windows desktop app.

## Features
- Doubt sessions: Tue/Wed/Thu slots, Rs 500 per 30 min or Rs 1000 per hour, UPI QR payment, automatic approval,
  GST invoice PDF and Google Meet link by email.
- MCQ module: 5 free MCQs per chapter; Rs 499 per course unlocks everything for 15 days; unlimited shuffled attempts;
  full result email with weak areas after every attempt.
- Admin dashboard: bookings, free subscribers (Excel export), send updates with attachment, MCQ purchases.
- Payment confirmation without human action: HDFC credit alert email is read by n8n and matched to the booking or purchase.

## Architecture
- Frontend and server routes: TanStack Start (React, TypeScript, Tailwind), hosted on Lovable Cloud.
- Database and login: Supabase (Postgres, row-level security).
- Automation: n8n workflows (see docs/AUTOMATION.md).
- Mobile: `mobile/` Capacitor project (Android and iOS) that runs the same live app.
- Desktop: `desktop/` Electron project that builds the Windows EXE.

## Run the website locally
```sh
cp .env.example .env   # fill in your values
npm install
npm run dev
```

## Build the apps
- Windows EXE: `cd desktop && npm install && npm run build:win` (or run the "Build Windows EXE" GitHub Action).
- Android APK: run the "Build Android APK" GitHub Action, or `cd mobile && npm install && npx cap sync android` then open in Android Studio.
- iOS: needs a Mac with Xcode: `cd mobile && npm install && npx cap sync ios && npx cap open ios`. Publishing to the App Store needs an Apple Developer account.

The apps load https://testmcqs.gyangurucull.in, so every feature (MCQs, booking, payment confirmation, emails) behaves exactly as on the website.

## Security
No secrets are stored in this repository. `N8N_WEBHOOK_KEY` and other secrets live in the Lovable Cloud backend and n8n credentials.
