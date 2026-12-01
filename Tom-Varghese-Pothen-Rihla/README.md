# Rihla – Every Happy Stop on Your Journey, Remembered Each Day

**Author:** Tom Varghese Pothen (GitHub: Location-Dairy)
**Course:** AICA Level 2 – Capstone Project, December 2026
**Built with:** an AI assistant (Claude), from my own brief and Excel screen designs. No coding by hand.

---

## 1. The problem

Keeping a diary is a classic New Year resolution that is rarely followed. Months later we cannot answer simple questions such as *"Where did I go on 12 August?"* or *"When did I last visit that client, and for how long?"*

## 2. The solution

**Rihla** (Arabic رحلة, "a journey" – also the name of Ibn Battuta's famous travel record) is a private diary of *where I went*, kept automatically:

1. **Android phone app** – records my location during the hours I choose (Business Hours, Non-Business Hours, All Day or Custom), even with the screen off. Works offline and uploads later.
2. **Private database (Supabase, free)** – turns the raw points into a clean timeline: **Halts** (places where I stayed at least the minimum halting time, from my real arrival time), **In Transit** journeys, short stops and periods with no data.
3. **Web app (GitHub Pages, free)** – three tabs, on the phone and on any computer:
   - **Configuration** – recording mode, distance threshold (500 m / 1 km / 2 km), minimum halting time (5 / 10 / 15 / 30 min). Every tap applies at once.
   - **Report** – one heading per date (with Oman holidays), my own report columns, search across all dates.
   - **Co-ordinator** – link a person to a place once; the name appears on every visit. Places can be renamed.

Only the phone ever records location. The data is private to my login (row-level security); nothing is shared or sold.

## 3. How I built it

| Step | What I did |
| --- | --- |
| 1 | Gave the AI my simple idea in plain English. |
| 2 | The AI turned it into a detailed 23-section brief (see `PROJECT-BRIEF.md`). |
| 3 | I reviewed it and added my own rules: four recording modes, distance and halting options, a Co-ordinator tab, one phone only. |
| 4 | I uploaded my screen designs drawn in Excel (`design/Screen-Layouts.xlsx`). |
| 5 | The AI delivered the complete project, a private signing key and a step-by-step User Guide. |
| 6 | I followed the guide: free Supabase database, free GitHub account; GitHub builds the Android app and publishes the web page automatically. |
| 7 | I tested it in real life. My first night produced a 20-row report (`screenshots/7-real-night-before-fix.png`); the AI found the cause (Android lets a still phone sleep) and we fixed it, then renamed the app Rihla. |

The whole journey took three days (28–30 November 2026).

## 4. Folder contents

| Folder | Contents |
| --- | --- |
| `source/android` | Android app (Java): background location service, schedule, offline queue, upload |
| `source/web` | Web app (HTML + JavaScript): Configuration, Report and Co-ordinator tabs |
| `source/supabase/setup.sql` | Complete database: tables, security, movement-detection logic |
| `source/tests` | Automated tests (database scenarios, schedule rules, screens) |
| `source/docs` | `TECHNICAL.md` (architecture, algorithm, limitations) and `TESTING.md` |
| `source/GitHub-build-file.txt` | The GitHub Actions file that builds the APK and publishes the web page |
| `design` | My original Excel screen layouts |
| `screenshots` | App screens (sample data) and my real first-night report (home coordinates blurred) |
| `documents` | Presentation and User Guide (PDF) |
| `PROJECT-BRIEF.md` | Summary of the brief (prompt) the app was built from |

## 5. Testing

- 28 database scenarios (transit and halt detection, real arrival times, short stops, phone off, phone asleep overnight, settings changes, privacy, device replacement) – all passed.
- 22 schedule checks (all four modes, overnight Custom windows) – all passed.
- 29 screen checks in a browser – all passed.
- Real-life testing on my own phone in Muscat.

## 6. Known limitations and next steps

- Location is not yet as accurate as I want: add 25 m and 50 m distance options, ignore weak GPS readings, compare with a written log for two weeks.
- Planned features: monthly diary download (PDF/Excel), a note or photo per place, an evening summary, a map of the day's route.

## 7. Privacy note

No passwords, keys or location data are included in this folder. The web settings file (`source/web/config.js`) is empty on purpose; it is filled in privately by the build.
