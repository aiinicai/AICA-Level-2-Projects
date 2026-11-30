# Rihla (formerly Location Diary) – Technical Documentation

Version 1 · November 2026 · Prepared for the project owner (FinPro Consultancy)

## 1. Architecture

| Part | Technology (all free) | Role |
|---|---|---|
| Android app | Java, Android 8.0+ (API 26–34), Google Play Services fused location | The **only** source of location data. Foreground service, schedule, offline queue, upload. Shows the same three tabs as the web app inside a WebView. |
| Web app | Single page (HTML + JavaScript), supabase-js from jsDelivr CDN | Configuration, Report, Co-ordinator tabs. Never asks the browser for location (`geolocation` is not used anywhere; the Android WebView has geolocation switched off). |
| Database + login | Supabase free plan (PostgreSQL, Auth, Row Level Security) | Stores settings, devices, raw points, destinations, co-ordinators and the computed timeline. Runs the movement-detection algorithm. |
| Build + hosting | GitHub Actions + GitHub Pages (free for public repositories) | Builds the signed APK on every upload, publishes the web app and the APK download. |
| Place names | OpenStreetMap Nominatim reverse geocoding (free, max 1 request/second) | Turns coordinates into readable names. Called by the web page only for new destinations; coordinates are always kept even if no name is found. |

Data flow: phone GPS → local SQLite queue → `device_submit_points` (HTTPS) → `points` table → `rebuild_day()` → `segments` table → `report_rows` view → Report tab.

## 2. Repository layout

```
.github/workflows/build.yml   build APK + publish web app (GitHub Actions)
android/                      Android source (Gradle project, package om.finpro.locationdiary)
  app/src/main/java/.../MainActivity.java    screens (WebView) + permission steps + JavaScript bridge
  app/src/main/java/.../TrackerService.java  foreground location service, adaptive sampling, upload
  app/src/main/java/.../Schedule.java        tracking-mode rules (pure Java, unit-tested)
  app/src/main/java/.../Store.java           offline queue (SQLite, app-private storage)
  app/src/main/java/.../Api.java             HTTPS calls to the database
  app/src/main/java/.../Prefs.java           device key + settings cache
  app/src/main/java/.../WakeReceiver.java    alarms, phone restart, app update
web/                          index.html, app.js, config.js (generated at build), logo.png
supabase/setup.sql            complete database: tables, security, functions, algorithm
tests/                        automated tests used during development (see TESTING.md)
docs/                         this document and TESTING.md
```

## 3. Tracking modes (Schedule.java)

Days are numbered 0 = Sunday … 6 = Saturday; times use the phone's own time zone (`ZoneId.systemDefault()`), so a change of time zone is picked up automatically.

| Mode | Active when |
|---|---|
| Business Hours (default) | Sunday–Thursday, 08:00 ≤ time < 17:00 |
| Non-Business Hours | exact opposite of Business Hours (Sun–Thu 17:00–08:00, Friday and Saturday all day) |
| All Day | always |
| Custom | selected days; start < end → same day; end ≤ start → runs overnight into the next morning; "ALL DAY" (or start = end) → whole selected days; no day selected → never |

The service finds the next on/off moment by checking minute by minute up to 8 days ahead (<1 ms) and sets an exact alarm for it (`setExactAndAllowWhileIdle`, permission `USE_EXACT_ALARM`). A 15-minute safety alarm also re-checks settings from the server.

Every point carries its **tracking window** (`sess` = "startMillis-endMillis", cut at midnight). The server uses it to tell "tracking was off" (between windows, no row) from "data missing" (inside a window, shown as *No Location Data*).

## 4. Movement-detection algorithm (supabase/setup.sql: `rebuild_day`, `_process_run`)

The timeline of a date is rebuilt from the raw points every time the phone uploads (about every 3 minutes while tracking). Raw points are never changed, so a day can always be rebuilt. Each point stores the distance threshold (D) and minimum halting time (H) that were selected when it was captured, so later setting changes do not rewrite history.

1. **Clean-up**: points with reported accuracy worse than D are ignored; single-point GPS "spikes" (a jump away and straight back within 5 minutes) are removed.
2. **Windows and gaps**: points are grouped by tracking window. Inside a window, a gap of more than **10 minutes** without points becomes a *No Location Data* row, and touching *No Location Data* rows are joined into one. **Exception (phone asleep):** when the phone was at the same spot before and after a gap of up to 60 minutes, Android simply let the still phone sleep, so the gap stays inside the halt; such a halt is labelled "phone asleep at times". Gaps at the start or end of a window are handled the same way; small gaps (≤ 10 min, or ≤ 20 min at the end of a halt) are absorbed so the window is fully accounted for from its start (e.g. 08:00) to its end (e.g. 17:00).
3. **Halts (arrival-anchored stays)**: from each point, the user counts as "still there" while later points stay within the *core radius* R of it (R = D/8, limited to 100–250 m, plus GPS accuracy up to 100 m). Short trips away that last less than H and never go further than D do not end the stay; going further than D, or staying away for H or longer, does.
4. **Actual arrival time**: if the stay lasts at least **H**, it is a **Halt** that starts at its first point, the real arrival (e.g. 08:20), never at the end of the qualification period (08:25). Its end is the last point inside R. Two places closer together than D (e.g. an office and a mall 1.5 km apart) are recorded as separate halts.
5. **Destinations**: each halt is matched to the nearest known destination within D/2 (max 1 km); otherwise a new destination is created with an automatic identifier `LOC-0001`, `LOC-0002`, … This prevents duplicate destinations for small GPS variations. The origin of the first journey of a window is also registered as a destination.
6. **Transit**: everything between two halts is **In Transit** from the previous destination to the next. Inside a transit, places where the user stayed within 100 m for at least 2 minutes (but did not qualify as a halt) are shown as **Short Stop** rows; their time stays inside the timeline.
7. **Live day**: if the user is standing still at the end of the latest data but not yet for H minutes, the row is **Arrived (qualifying)** (pending). An ongoing halt or transit is marked "(now)".
8. **Joins**: halts at the same destination split only by a settings change are joined; a halt that continues past midnight is marked "(cont.)" on the next date.

Tested results (see TESTING.md): the brief's example (leave A at 08:00, arrive B 08:20, stay) produces *In Transit 08:00–08:20 A → B* and *Halt B from 08:20*.

### Assumptions and accuracy limitations

- Location sampling: every 60 s with high accuracy while moving; after 10 minutes standing still the phone switches to balanced power (every 120 s) and returns to high accuracy as soon as it moves more than 200 m. In addition, an exact alarm wakes the phone at least every 10 minutes and takes one fresh high-accuracy reading, even in Android's deep sleep. Points are delivered in batches of up to 3–5 minutes to save battery, so the report is up to about 5 minutes behind real time.
- Arrival and departure times are accurate to about ±1 minute (the sampling interval).
- With the 2 km threshold, places less than about 1 km apart are treated as the same destination, and very slow traffic within 2 km for longer than H can occasionally look like a halt. The 500 m setting gives finer results.
- Indoors, GPS accuracy can drop to 30–100 m; this is handled by the accuracy allowance. Points worse than D are ignored.
- Readable names come from OpenStreetMap and may be general (e.g. the area "Ruwi") when no building name is mapped. The identifier and coordinates are always shown.
- The phone must have Google Play Services (standard on Android phones sold in Oman).

### Exceptional conditions

| Situation | Behaviour |
|---|---|
| No internet | Points are kept in the phone's private database and uploaded automatically later; the same point is never stored twice (unique device + time). |
| Phone off / app killed / GPS off | Inside a tracking window this appears as *No Location Data*; never shown as a halt or transit. The service restarts after a phone restart or app update. |
| Settings changed during the day | The new settings apply from that moment; earlier points keep the settings they were captured with. |
| Time zone change | The phone uses its current zone; each point stores its zone; dates are grouped by the zone of the point. |
| Another phone signs in | It is refused until the owner confirms replacement; the old phone's key then stops working immediately. |
| Supabase free project paused (7 days with no activity) | Cannot happen while the phone checks in every 15 minutes. If it happens, press "Restore" in Supabase; data is kept. |

## 5. Database (supabase/setup.sql)

| Table / view | Purpose | Main columns |
|---|---|---|
| `settings` | one row per user | mode, custom_days, custom_start, custom_end, custom_all_day, distance_m (500/1000/2000, default 2000), halt_min (5/10/15/30, default 5), timezone, updated_at |
| `devices` | registered phones | id, name, secret_hash (SHA-256, never readable by the app), active (only one active per user: unique partial index), registered_at, last_seen_at |
| `points` | raw GPS points (never edited) | captured_at, lat, lon, acc, speed, tz, sess, distance_m, halt_min; unique (device_id, captured_at) |
| `places` | destinations | code (LOC-0001), label, address, lat, lon, coordinator_id |
| `coordinators` | co-ordinator names | name |
| `segments` | computed timeline | day, kind (halt, transit, stop, pending, unavailable), start_at, end_at, place_id, to_place_id, coordinates, continued, ongoing, tz |
| `holidays` | Oman occasions shown in date headings | day, name (2026 dates pre-loaded; add more in Table Editor) |
| `report_rows` (view) | segments joined with names and co-ordinators | used by the Report tab |
| `visited_places` (view) | destinations with at least one halt | used by the Co-ordinator tab |

Functions: `my_settings()`, `register_device(name, replace)`, `device_get_config(device, key)`, `device_submit_points(device, key, points, tz)`, `rebuild_day(user, date)` (internal), `search_visits(text)` (name, identifier, address, co-ordinator, or "lat, lon" within 1 km).

## 6. Security and privacy

- Row Level Security on every table: a signed-in user only ever sees rows with their own `user_id`. Visitors who are not signed in cannot read any table.
- The phone does not hold your password. At registration the database creates a random 256-bit device key; only its SHA-256 hash is stored. Every upload is checked against the hash and against "active device".
- All traffic is HTTPS (Supabase, GitHub Pages). The Android app forbids unencrypted traffic.
- Sign-ups are switched off after the owner's account is created, so nobody else can create an account.
- No analytics, advertising or third-party tracking code. The only outside service that sees anything is OpenStreetMap, which receives the coordinates of a new destination (without any user information) to return its name.
- The phone's offline queue lives in the app's private storage (protected by Android's file-based encryption); app backup is disabled (`allowBackup=false`).
- The GitHub repository is public (needed for free hosting). It contains only program code and the public "publishable" database key, which is designed to be public; it contains no location data, passwords or the signing key (kept in GitHub Secrets).

## 7. Synchronisation

- Phone → database: every new batch of points (about every 3 min while tracking) and every 15 minutes otherwise. Each answer carries the current settings.
- Web → phone: settings changed on the web reach the phone within about 15 minutes (or immediately when the app is opened). Settings changed in the phone's app reach the service immediately.
- Duplicate prevention: unique (device, time) in the database; the phone deletes points from its queue only after the database confirms them.

## 8. Backup and recovery

The Supabase free plan has no automatic backups. Recommended monthly routine (no technical skills needed):

1. Supabase → **Table Editor** → open each of `points`, `places`, `coordinators`, `settings`, `segments` → **Export** → **Export table as CSV**. Keep the files in a private folder.
2. To rebuild after a disaster: create a new Supabase project, run `setup.sql`, import `places`, `coordinators` and `points` CSV files with **Table Editor → Insert → Import data from CSV**, then run `select rebuild_day(user_id, day) …` for the dates needed (or simply let the phone continue — the report for new days rebuilds automatically).
3. Keep the "Private keys" text file safe; it is needed to publish app updates that install over the current app.

## 9. Changing things later

- Distance / halting options: `DISTANCES` and `HALTS` at the top of `web/app.js` and the `check (...)` lists in `setup.sql` (settings table).
- Report columns: `renderReport()` and `rowHtml()` in `web/app.js` — the movement logic is independent of the presentation.
- Colours: the five colour variables at the top of `web/index.html`.
