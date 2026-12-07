# RKP Connect (Client App) — Phase 1

Android app of **R K Poddar & Associates, Chartered Accountants**.
Stack: **Flutter** (Dart), Android first. Flutter supports native Firebase Phone Auth and FCM, which Phase 2 needs.
Package / applicationId: `com.rkp.connect`.

## What is in Phase 1
- Splash (animated logo + "Smart Solutions | Strong Compliance"), about 2.4 s
- Welcome screen on first launch only (remembered with a local flag)
- Public dashboard: wordmark top bar (no bell / profile), hero with Explore Services, Quick Access (4), Popular Services carousel, Useful Tools (5), footer links
- Services & Support: search + category chips, service detail (overview, who it is for, documents, how it works, sticky Request Assistance)
- Resources & Tools: next due date banner, Tax Calculator, GST Calculator, HSN Code Finder, Due Date Calendar, TDS Rate Finder, Interest & Late Fee, EMI / Loan Calculator, Latest Updates
- WhatsApp chat with the office (home card, every service page, Contact Office, Request sheet)
- Share App (home top bar and footer)
- English / Hindi switch (home top bar and welcome screen). Hindi is simple everyday Hindi; tax terms stay in English
- Bottom nav: Home, Services, Resources, Sign In
- Existing Client Sign In / Client Portal in an in-app WebView (`https://client.rkpoddar.com/me/login`, only that host loads inside; other links and file downloads open in the browser; back follows web history)
- Exact brand colours, light theme only, built for 360 dp phones first

"Request Assistance" / "Request" currently opens a sheet that points to Contact Office.
In Phase 2 it becomes: mobile OTP → request form with the service preselected (`lib/screens/request_gate.dart`).

## Files you need to drop in
| What | Where | Then |
|---|---|---|
| `bankgothic.ttf` | `assets/fonts/bankgothic.ttf` | Uncomment the `fonts:` block in `pubspec.yaml` |
| `google-services.json` (Phase 2) | `android/app/google-services.json` | See `android/app/google-services.json.PLACEHOLDER.txt` |

## Editable content (no code change needed)
All in `assets/data/`:
- `services.json` — service catalog copy (placeholder text for the firm to review)
- `due_dates.json` — due date calendar (sample dates, please confirm)
- `hsn_master.json` — official GST portal HSN/SAC list (do not edit by hand; regenerate from HSN_SAC.xlsx)
- `hsn_aliases.json` — Hindi / Hinglish / everyday names → HSN/SAC codes (add more terms here)
- `tds_rates.json` — TDS rates (`*_hi` fields hold the Hindi text)
- `latest_updates.json` — offline fallback for Latest Updates only

- `about.json` — About Us page: replace the `[..]` placeholders (partners, address, hours). Office photo: add `assets/images/office.jpg` and set `"photo"`.
- `doc_checklists.json` — Document Checklist (English + Hindi lists)
- TDS sections follow the Income-tax Act, 2025 (`newSection`) with the old 1961 section kept for search and reference. Rows marked `"verify": true` need the firm's confirmation.

Hindi: data files carry `<field>_hi` values next to the English ones. Fixed screen text is in `lib/app/strings_hi.dart`.

## Tax Calculator years
Two options: **Tax Year 2026-27** (FY 2026-27, Income-tax Act 2025, default) and **AY 2026-27** (FY 2025-26, Income-tax Act 1961).
Budget 2026 made no change to slabs, the ₹12 lakh rebate or surcharge, so both years use the same figures (firm verified 28 Nov 2026).
If a future Budget changes rates, give each year its own slab table in `lib/screens/tools/tax_engine.dart`.

## Due Dates (live, with extensions)
Due dates come from the Google Sheet **"RKP Connect - Due Dates"** (ID in `AppConfig.dueDatesSheetId`, shared *Anyone with the link: Viewer*).
Columns: `show | date | extended_date | category | title | note | title_hindi | note_hindi`. When the government extends a date, type the new date in `extended_date`; the app shows the new date with "Extended from ...". Add rows for new dates. The bundled `due_dates.json` is only the offline fallback.

## Latest Updates (live, no app update needed)
Updates come from the Google Sheet **"RKP Connect - Latest Updates"** in the office Google Drive
(ID in `AppConfig.updatesSheetId`). It must stay shared as *Anyone with the link: Viewer*.
- One row per update. Columns: `show | date | title | details | type | link | title_hindi | details_hindi`
- `show`: write `no` to hide a row. `date`: 2026-11-25 or 25-11-2026. `type`: Firm update / Reminder / Official update. `link` and Hindi columns are optional.
- The app loads the sheet when Latest Updates opens (pull down to refresh) and keeps the last copy for offline use.
- Phase 2 can move this to Firestore; the screen code stays the same.

## Run / build
```bash
flutter pub get
flutter run                      # on a phone or emulator
flutter build apk --release      # build/app/outputs/flutter-apk/app-release.apk
flutter test                     # renders every screen at 360 dp, fails on overflow
```

## Signed AAB for Play Store
1. Create a keystore once (keep it safe, never commit it):
   `keytool -genkey -v -keystore ~/rkp-upload.jks -keyalg RSA -keysize 2048 -validity 10000 -alias upload`
2. Create `android/key.properties`:
   ```
   storePassword=...
   keyPassword=...
   keyAlias=upload
   storeFile=/full/path/to/rkp-upload.jks
   ```
3. In `android/app/build.gradle.kts`, load `key.properties` and add a `release` signingConfig
   (Flutter guide: https://docs.flutter.dev/deployment/android#sign-the-app). Right now release builds use the debug key.
4. `flutter build appbundle --release` → `build/app/outputs/bundle/release/app-release.aab`
5. Add this key's SHA-1 and SHA-256 (and Play App Signing's) to the Firebase Android app for Phone Auth.

## Please verify before launch
- **Tax Calculator** (`lib/screens/tools/tax_engine.dart`): AY 2026-27 figures are from Finance Act 2025 —
  new regime 0-4L nil, 5/10/15/20/25/30% steps of ₹4L, 87A rebate up to ₹60,000 for income up to ₹12L (with marginal relief);
  old regime ₹2.5L / ₹3L / ₹5L exemption, 5/20/30%, 87A up to ₹12,500 for income up to ₹5L; 4% cess.
  Surcharge (above ₹50L) is not included. I could not open incometax.gov.in from the build machine, so please re-check these and the
  slab-page link in `lib/app/config.dart`.
- **Due dates**: statutory days; extensions are not reflected.
- **HSN Finder**: codes come from the GST portal master list (HSN_SAC.xlsx, Nov 2026 copy via the open-source bharat-mcp package, MIT). The Hindi/Hinglish name mapping is ours; please review `hsn_aliases.json`. GST rates are not shown.

## Phase 1 acceptance check (spec section 14)
- Matches image 5 #1 layout: yes (no bell, per spec text; mock shows one)
- No bell / profile / history on public: yes
- Works at 360 dp: yes (automated test renders all screens at 360 dp with no overflow)
- Welcome shows once: yes (`welcomeShown` in local storage)

## Known limits
- WebView downloads open in the system browser rather than downloading inside the app.
- No Firebase yet (Phase 2).
