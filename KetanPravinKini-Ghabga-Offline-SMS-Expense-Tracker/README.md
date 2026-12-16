# Ghabga – Offline SMS Expense Tracker for Android

**Developed by Ketan Pravin Kini**

Ghabga is a fully **offline** Android app that reads **transactional SMS on the device** and turns them into
categorised transactions, balances, bills, card dues and trip bookings — with no manual entry, no uploads
and no internet permission.

## Download

**[Ghabga-1.9.0.apk](release/Ghabga-1.9.0.apk)** is a ready-to-install build for Android 8.0 or later. It is debug-signed, so allow *Install unknown apps* for your browser or file manager. To try it without granting SMS access, choose **Explore with sample data** on the setup screen.

## Screenshots

All screens below show the built-in sample data (no real accounts).

<table>
<tr>
<td align="center"><img src="docs/screenshots/onboarding.png" width="200"><br><sub>Welcome</sub></td>
<td align="center"><img src="docs/screenshots/home.png" width="200"><br><sub>Home</sub></td>
<td align="center"><img src="docs/screenshots/activity.png" width="200"><br><sub>Activity, auto-categorised</sub></td>
<td align="center"><img src="docs/screenshots/insights.png" width="200"><br><sub>Insights</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/statement.png" width="200"><br><sub>Statement check</sub></td>
<td align="center"><img src="docs/screenshots/statement-findings.png" width="200"><br><sub>Charges, EMIs &amp; reversals found</sub></td>
<td align="center"><img src="docs/screenshots/add.png" width="200"><br><sub>Add, with new category</sub></td>
<td align="center"><img src="docs/screenshots/accounts.png" width="200"><br><sub>Accounts &amp; cards</sub></td>
</tr>
<tr>
<td align="center"><img src="docs/screenshots/bills.png" width="200"><br><sub>Bills &amp; card dues</sub></td>
<td align="center"><img src="docs/screenshots/summary.png" width="200"><br><sub>Weekly summary</sub></td>
<td align="center"><img src="docs/screenshots/home-hindi.png" width="200"><br><sub>हिन्दी (13 languages)</sub></td>
<td align="center"><img src="docs/screenshots/home-dark.png" width="200"><br><sub>Dark theme</sub></td>
</tr>
</table>

## Features

| Area | What it does |
|---|---|
| **SMS auto-tracking** | Detects debits, UPI payments, card swipes, bank transfers (NEFT/IMPS/RTGS), ATM withdrawals, income and refunds. Live via `SMS_RECEIVED`, plus an inbox scan (30–365 days). |
| **Filtering** | Personal senders (plain phone numbers), OTPs and promotional messages are skipped. |
| **Accounts** | Bank accounts, credit cards, wallets (Paytm, Amazon Pay, PhonePe…), meal cards (Pluxee/Sodexo, Zeta) and Cash are **created automatically** from the first SMS that mentions them. Latest balance / available limit is read from the SMS. Merge duplicates, hide accounts, set limits. |
| **Contra & investments** | Self-transfers (matching debit + credit within 3 h), card bill payments, ATM cash (with a Cash-wallet leg) and wallet top-ups are marked **Transfer / Contra**. SIPs, mutual funds, brokers, FD/RD, NPS, PPF, SGB are marked **Investment**. Both are excluded from spending; users can re-classify any entry. |
| **Categories** | 30 built-in categories with icons and colours; create your own from a stock of ~150 grouped icons and a 20-colour palette. Category choices are **remembered per merchant** and can be applied to past transactions. |
| **Manual entry** | Quick add for cash (or any account), with category, payee, note, tags and date. |
| **Missed SMS → learning** | Pick an unrecognised inbox message (or paste one), mark the amount/merchant, and Ghabga learns a template for that sender. Learned patterns are listed and can be deleted. |
| **Budgets** | Overall monthly budget with pacing chart, and per-category caps. |
| **Insights** | Day / week / month / year views of spending, income, investments and contra: donut breakdown, 6-period trend, change vs previous period, top merchants, spend by tag, personalised tips (overspend projection, category share, weekend share, subscriptions, savings rate). |
| **Notes, tags, attachments** | Notes, `#tags` to group spends by trip/event/purpose, receipt photos (copied into private storage), exclude-from-analysis toggle. |
| **Search & splits** | Search by merchant, note, `#tag`, category, account, amount or reference. Split any expense equally or by custom shares and track who has settled. |
| **Card dues & bills** | Credit-card statements (total due, minimum due, due date) and electricity, DTH, piped gas, mobile, broadband/Wi-Fi, water, insurance and EMI bills are tracked from SMS. Bills are auto-marked paid when the payment SMS arrives. |
| **Trips & events** | Train (IRCTC PNR/train/route/class), flights, buses, cabs, movies, hotels and events from booking SMS. Ride OTPs are masked and never stored. |
| **Alerts** | Post-spend "categorise now" prompt (with one-tap "Looks right"), budget warnings at 80% / 100%, bill & card reminders N days before the due date, and next-day trip reminders. Each alert can be turned off. |
| **Statement check** | Upload a bank or credit-card statement (PDF, CSV, Excel .xlsx or HTML-.xls), including password-protected PDFs. It is matched line-by-line with SMS-tracked transactions: missing spends can be added in one tap, and bank charges (GST, forex markup, annual/late fees, minimum-balance), EMIs, interest and reversals are called out with tips. Entries in Ghabga that aren't on the statement are flagged as likely duplicates. The file and password never leave the phone and are not stored. |
| **Duplicate-SMS guard** | E-mandate / AutoPay registrations and pre-debit notices are ignored. The "AutoPay executed" and "card charged" SMS for the same subscription (Netflix, Claude, etc.) are merged into one transaction. |
| **Categories on the fly** | The category picker (add, edit, report, change category) can create a new expense or income category, or rename/re-icon an existing one, without leaving the screen. |
| **Global & languages** | Region-aware currency and number formats (Indian lakh/crore or K/M/B), and SMS/notification parsing for banks in the Gulf, Southeast Asia, UK & Europe, USA & Canada and Africa after user opt-in. UI in English plus 12 languages: Hindi, Marathi, Bengali, Gujarati, Tamil, Telugu, Kannada, Arabic, Spanish, Portuguese, French and German (machine-drafted; native review welcome). |
| **Privacy controls** | Keep or drop raw SMS text, auto-delete it after 30/90/365 days, clear it now, export CSV, delete SMS-imported data, delete everything. |

## Privacy model

* **No `INTERNET` permission.** The app cannot send data anywhere.
* Backups and device-to-device transfer are disabled (`allowBackup=false`, `data_extraction_rules.xml`).
* Personal senders are skipped before their message body is parsed.
* Raw SMS text is optional and expires on the user's schedule.

## Project layout

```
app/src/main/java/com/ghabga/app/
  model/        Pure-Kotlin domain enums + Money (Long paise, Indian digit grouping)
  sms/          SmsParser, Institutions (sender→bank), SmsDates, Categorizer, PatternLearner,
                SmsReceiver (live), InboxScanner (history)
  statement/    StatementReader (PDF via PdfBox-Android, CSV, XLSX, HTML), StatementParser, Reconciler
  i18n/         tr()/trn() lookup over assets/i18n/<lang>.txt
  data/         Room entities/DAOs, Repository (ingest, contra detection, balances, rules), Prefs, SampleData
  notify/       Notification channels, ReminderWorker (WorkManager), notification actions
  ui/           Compose UI: theme, components, Analytics, AppViewModel, navigation, screens/
app/src/test/   Unit tests: SMS parser, regional SMS, statement reader, duplicate SMS, translations, UI rendering
tools/i18n/     Translation sources (<lang>.tsv) and i18n_build.py
branding/       Logo, app icon, favicons, Play Store icon + feature graphic, web manifest
```

Stack: Kotlin 2.0, Jetpack Compose (Material 3), Room, WorkManager, Navigation-Compose. minSdk 26, targetSdk 35.

## Build

```bash
./gradlew :app:assembleDebug          # app/build/outputs/apk/debug/app-debug.apk
./gradlew :app:testDebugUnitTest      # unit tests (114)
./gradlew :app:assembleRelease        # needs a signing config (see below)
```

Requires JDK 17 and the Android SDK (platform 35). `local.properties` must point `sdk.dir` at the SDK.

**Try it without SMS:** on the setup screen choose *Explore with sample data* (or Settings → *Load sample data*).
It runs ~6 months of realistic bank, wallet, meal-card, biller and booking SMS through the real parser.

## Publishing notes

* `READ_SMS` / `RECEIVE_SMS` are restricted permissions on Google Play; the app qualifies under the
  *SMS-based money management* exception and shows an in-app disclosure on the setup screen.
* A privacy policy should state that SMS and statements are processed on-device only.
* Release builds need your own keystore and a `signingConfigs` block (keystores are git-ignored).
* Store assets are in `branding/`: `play-store-icon-512.png`, `play-feature-graphic-1024x500.png`.

## Branding

The mark is a "G" ring whose open end sprouts a leaf (money that grows), in forest green `#1F5A43`
on deep green `#0E3326` with a lime `#B5E36B` accent. Typeface: Outfit (SIL OFL, `branding/Outfit-OFL.txt`).

## Author

Ketan Pravin Kini

## License

Released under the [MIT License](LICENSE). Bundled fonts (Outfit, Fraunces) are under the SIL Open Font License; see their licence files.
