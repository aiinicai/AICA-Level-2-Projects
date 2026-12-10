# Android app (APK) — step-by-step guide

The Android app is a **Trusted Web Activity (TWA)**: a small Android app that opens the hosted SHYV Pro Books full-screen, with its own icon, splash screen and app name. Because it shows the live website:

- **Every update to the website reaches the Android app at once** — no new APK is needed.
- **Website, installed PWA and Android app share one Supabase database**, and live sync pushes a change made on any of them to the others within a second or two.
- Login works the same way on all three: **email + password** or **email code** (mobile code can be switched on later).

Time needed: about 30 minutes. Cost: nil (GitHub Pages and PWABuilder are free; Google Play is not used).

---

## Step 1 — Put the website online (GitHub Pages)

The app must be on its own https address, and Android needs a verification file at the root of that address. The simplest way is a GitHub **user site**.

1. Sign in to github.com. Create a new **public** repository named exactly **`<your-github-username>.github.io`** (for example `veereshkumar-bp.github.io`).
2. Upload everything from the `website` folder **and** these files from `04_Executable_Files`: `shyvprobooks.html`, `manifest.webmanifest`, `sw.js`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `apple-touch-icon.png`.
   - Before uploading, open `shyvprobooks.html` in Notepad and paste your Supabase **Project URL** and **publishable key** into the two lines at the top.
3. Hidden files are often skipped by drag-and-drop, so create them by hand: **Add file → Create new file**:
   - name `.nojekyll`, leave it empty, **Commit**;
   - (the `.well-known/assetlinks.json` file is added in Step 3).
4. **Settings → Pages → Deploy from a branch → main → / (root) → Save.** Wait about a minute.
5. Open `https://<your-github-username>.github.io/` on your phone. It should open SHYV Pro Books and let you log in.

## Step 2 — Make the APK with PWABuilder

1. On a computer, open **pwabuilder.com**, paste `https://<your-github-username>.github.io/shyvprobooks.html` and start the check. The manifest and service worker should be found.
2. Choose **Package for stores → Android → Generate package** (labels may differ slightly).
3. Fill the options:
   | Field | Value |
   |---|---|
   | Package ID | `in.shyvprobooks.app` (any unique reverse-domain name; never change it later) |
   | App name | SHYV Pro Books |
   | Launcher name | SHYV Books |
   | Theme / background colour | #1f7a4d / #f4f7f5 |
   | Signing key | **Create new** — enter your name and a strong password |
4. Download the ZIP. Inside you will find the **signed `.apk`** (for direct install), an `.aab` (for Play Store, not needed now), **`assetlinks.json`**, the **signing key file** and a text file with the key details.
5. **Keep the signing key file and its passwords safe** (not in the GitHub repository). They are needed for any future version of the APK.

## Step 3 — Link the app to the website (removes the address bar)

1. In the GitHub repository: **Add file → Create new file**, type the name **`.well-known/assetlinks.json`** (typing the `/` creates the folder).
2. Paste the full content of the `assetlinks.json` from the PWABuilder ZIP and **Commit**. (A sample showing the shape is in `website/.well-known/assetlinks.json.SAMPLE`.)
3. Check `https://<your-github-username>.github.io/.well-known/assetlinks.json` opens in the browser.

Without this file the app still works, but Android shows a thin browser bar at the top.

## Step 4 — Install on Android phones

1. Send the `.apk` to the phone (WhatsApp to yourself, Google Drive or a USB cable).
2. Tap the file. If asked, allow **Install unknown apps** for that source (Files / Chrome / WhatsApp).
3. Open **SHYV Pro Books** and log in.
4. The app uses Chrome on the phone to run, so keep Chrome installed and up to date.

## Step 5 — Check live sync

1. Log in with the same user on the computer (website) and on the phone (APK).
2. Save an invoice on the phone. Within a couple of seconds the computer shows **"Updated from another device."** and the new invoice appears.
3. The green **Live** badge at the top means live sync is connected.

## Login options

| Option | Status | What to set in Supabase |
|---|---|---|
| Email + password | On | Nothing more |
| Email code | On | **Authentication → Emails → Templates**: in both **Magic link** and **Confirm sign up**, replace the link with the code, e.g. `Your SHYV Pro Books login code is {{ .Token }}`. For regular use set up **custom SMTP** (Authentication → Emails → SMTP settings), because the built-in sender is only for testing. |
| Mobile SMS code | Off — ready to switch on | Pick an SMS provider (Twilio, Vonage, MessageBird or Textlocal) in **Authentication → Sign In / Providers → Phone**. In India, register the sender ID and message template on the TRAI DLT portal through the provider. Add each user's mobile number in Authentication → Users. Then in `shyvprobooks.html` set `const LOGIN_MOBILE_CODE = true;` |
| Mobile WhatsApp code | Off | Twilio only (with WhatsApp approval); set `LOGIN_MOBILE_CODE = true` and `MOBILE_CODE_CHANNEL = "whatsapp"` |
| Two-factor (authenticator app) | Optional, per user | **Authentication → Multi-Factor**: keep TOTP enabled (on by default). Each user turns it on in the app under Settings → Security; an owner can make it compulsory for a set of books. Works the same in the Android app. |

No public sign-up in any option: a code is sent only to emails and mobile numbers that the administrator has already added.

## Updating later

| Change | What to do |
|---|---|
| Any change to screens, rules or reports | Upload the new `shyvprobooks.html` to the GitHub repository. Web, PWA and Android all update on next open. |
| Database change | Run the new `supabase_setup.sql` in Supabase (safe to re-run). |
| New app name, icon or package ID | Build a new APK in PWABuilder **with the same signing key** and reinstall. |

## Data protection

- The APK and the website hold no client data. Everything is in your own Supabase project (choose the Mumbai region), protected by login and Row Level Security.
- The service worker never stores login or database responses on the phone.
- The publishable key inside the public page is designed to be public; security comes from login and Row Level Security. Keep public sign-up switched off.
