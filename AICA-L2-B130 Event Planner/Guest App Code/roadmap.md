# Roadmap

- [x] Data foundation: tables, access rules, sample data, file storage
- [x] Guest side: code gate, Home, Find, Events, Transport, More pages (Updates, Resort map, Getting there, Menu, Info, Feedback)
- [x] Organiser side at /organiser: login, dashboard, announcements, transport, events, menu, info, getting there, feedback, guests upload, settings
- [x] Round 2: logos + home-screen icons, real resort map with animated pin and reset view, four selectable themes, UX polish (hero countdown, skeletons, empty states, toasts, transitions), optional roomPositions in the room file
- [x] Checks at 375px, tablet and desktop; tests for room-file and night rules
- [x] QA round A-N: test end to end, fix failures, reply with a short pass/fail table. Clean up after: no test accounts (user_roles and organiser_allowlist empty), wedding code CHANGE-ME-2026, original sample data and sample pins (205, 211, 214) restored, test rows and files removed. No new features, no publishing.

## Verification limits
- Android/iPhone home-screen installation was not exercised on physical devices (app remains unpublished as requested).
- Offline data was exercised in an already-loaded app. A fresh offline launch is not guaranteed without a service worker; none is registered, as requested.
