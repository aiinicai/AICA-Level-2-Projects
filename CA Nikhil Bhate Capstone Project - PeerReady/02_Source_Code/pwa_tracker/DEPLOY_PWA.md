# PeerReady Tracker (PWA) – run, install, share

The Tracker is a static, offline web app (HTML, CSS and JavaScript). It needs no server, no account and no API credits.
The plan and progress are kept in the browser storage of the device you use.

## Run on your laptop (for the demo)
Double-click `start_tracker.bat` in `02_Source_Code`. It opens http://localhost:8600.
In Chrome or Edge, click the install icon in the address bar (or ⋯ → **Install app**). It then opens in its own window
like a desktop app, even with Wi-Fi off.

## Put it on a phone (optional, free)
1. Go to app.netlify.com/drop and drag the **pwa_tracker** folder onto the page. It gives you an https link.
   (Any static host works – GitHub Pages too. Sign in to Netlify if you want the link to stay.)
2. Open the link on the phone → Android: menu ⋮ → **Install app**; iPhone: Share → **Add to Home Screen**.
3. Send the partner their **Tracker plan (.json)** (from the e-mail pack or WhatsApp) → Tracker → **Import action plan**.

## Round trip
PeerReady tab 7 → *Tracker plan (.json)* → Tracker → *Import* → update actions → ⋯ → *Export progress* →
PeerReady tab 7 → *Import progress* → completion dashboard.

## What makes it a PWA
- `manifest.webmanifest` – name, icons and standalone display, so it can be installed
- `sw.js` – service worker that caches the app, so it opens with no internet
- Browser storage – plans and progress stay on the device; nothing is uploaded anywhere
