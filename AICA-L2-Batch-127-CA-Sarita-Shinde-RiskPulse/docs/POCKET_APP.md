# RiskPulse pocket app: the Day 4 web app

An installable, offline-capable web app (a PWA) for the Audit Committee or the approver: the risk heat map, the connected cases with their network and timeline charts, the register proposals and audit-programme changes to approve, the alerts, and an export of the decisions. It is plain HTML, CSS and JavaScript in the `pwa/` folder, with **no libraries, no cloud database and no network calls**.

**How the pieces fit.** Python (on the laptop) is the back end: it runs the 32 forensic tests and writes `pwa/data/riskpulse_data.js`. The pocket app is the front end: it reads that file, draws the charts, and saves the approver's decisions in the browser on the device. The Streamlit app stays the analysis console.

## What Day 4 covered, and what this app does about it

The course guide (Ver 7.0) describes Day 4 as: the full-stack lifecycle with Lovable or Google AI Studio, an HTML front end connected to a Supabase database, a CFO-dashboard use case, Progressive Web Apps, deployment on the web, local hosting, and Android APK development.

| Day 4 topic | Status | Notes |
|---|---|---|
| Full-stack lifecycle: idea, design, build, deploy | **Built** | Hand-coded HTML/CSS/JavaScript with a Python back end, written with AI assistance (Claude). **Not** built with Lovable or Google AI Studio |
| HTML front end | **Built** | `pwa/index.html`, `style.css`, `app.js`, `render.js` |
| Dashboard use case (the course's example is a CFO dashboard) | **Built** | An Audit Committee dashboard: heat map, cases, register, programme, alerts |
| Progressive Web App | **Built** | `manifest.webmanifest`, icons, and a service worker (`sw.js`): installable and works offline |
| Local hosting of apps | **Built** | `python serve_pwa.py` serves it on this computer only |
| Deployment on the web | **Ready, not done here** | Steps below (GitHub Pages). I cannot publish from the build environment |
| HTML front end connected to Supabase | **Not used, by design** | Supabase is a cloud database; using it would send data off the laptop. Decisions are stored on the device instead. A later step could add Supabase for multi-user sync, with fictional data only |
| Android APK | **Not built** | Needs Android tooling or a packaging service. The PWA installs on Android as an app; packaging it as an APK is an optional extra |

## Run it on your laptop
1. `python export_pwa_data.py` refreshes the data from the engine (the zip already contains current data).
2. `python serve_pwa.py` starts it on this computer and opens `http://localhost:8000`.
3. Or double-click `pwa/index.html`: the app works from a file too, but offline install needs `localhost` or `https`.

## Install it as an app
Open it in Chrome or Edge on `localhost` (or a hosted https address) and use the install icon in the address bar. On a phone, use **Add to Home screen** or **Install app** from the browser menu. After the first load it works with Wi-Fi off.

## Publish it on the web (optional, free, GitHub Pages)
Do this in a **separate personal repository**, not in the ICAI repository, and publish **fictional data only**.
1. On GitHub, create a new public repository, for example `riskpulse-pocket-app`.
2. Click **Add file → Upload files** and drag in the **contents** of the `pwa` folder (`index.html`, `app.js`, `render.js`, `style.css`, `sw.js`, `manifest.webmanifest`, the `icons` and `data` folders), so that `index.html` sits at the top level. Commit.
3. Open **Settings → Pages**, choose **Deploy from a branch**, branch `main`, folder `/ (root)`, and save.
4. After a minute the app appears at `https://<your-username>.github.io/riskpulse-pocket-app/`. Open it on your phone and install it.
5. Put that link in your video and README.

I have not published it myself, so check the link works before you rely on it.

## Refresh the data
* From Python: `python export_pwa_data.py` (or `--currency OMR` for the label).
* From the Streamlit app: page ⑦ → **Prepare reports** → **Pocket app data**, then copy `riskpulse_data.js` into `pwa/data/`.
After changing the data, reload the app twice (the first reload serves the saved copy and refreshes it in the background).

## The look
The header uses `hero.svg`: the same animated banner as the main app, the heat map with a pulse line, red dots coming in (risk) and teal dots going out (control). It is drawn once by `riskpulse/theme.py` (`export_pwa_data.py` refreshes it) and respects the "reduce motion" setting. It is decorative; no real data is shown.

## Tests
`python tests_pwa.py` checks that the data matches a fresh engine run, the manifest and icons, that the service worker caches only files that exist, that the app files name no external address and make no network calls, that the animated banner is valid and identical to the main app's, and that all 45 charts are valid. With Node.js installed it also renders the charts; with `npm install jsdom` it clicks through the app in a simulated browser (15 steps). `python check_offline.py` includes the pocket app in its offline proof.

## Limits, stated plainly
* Decisions are stored on one device: there is no sharing between people.
* The pocket app records decisions; it does not re-run the engine. Re-running needs the Python app.
* Charts were checked as images and the app logic in a simulated browser, but I could not open it in a real browser or on a phone from the build environment. Please open it once and tell me what looks wrong.
* The service worker (offline support) cannot be tested in the simulated browser, so confirm the offline behaviour yourself: load the page once, switch Wi-Fi off, reload.
