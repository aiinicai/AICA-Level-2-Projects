# Project Brief (summary of the prompt Rihla was built from)

Original title: *Personal Movement Tracking Application – Android Mobile Application + Web Application*. The full brief had 23 sections; this is a faithful summary.

## Objective
A complete, private, automated personal movement-tracking solution: an Android app, a web app and a secure central database with synchronisation. It must record locations visited, coordinates, arrival times, duration of stays, transit periods, halt periods and associated co-ordinator names – with **no manual movement data entry**. **The Android app is the only source of location**; the web app must never capture GPS.

## Structure
Exactly three tabs, the same on Android and web: **Configuration**, **Report**, **Co-ordinator**. Settings, co-ordinators and reports synchronise automatically.

## Tracking modes
| Mode | Schedule |
| --- | --- |
| Business Hours (default) | Sunday–Thursday, 8:00 AM–5:00 PM |
| Non-Business Hours | Sunday–Thursday 5:00 PM–8:00 AM; Friday and Saturday all day |
| All Day | 24 hours, 7 days |
| Custom | User-selected weekdays, start and end time (overnight supported) |

Changes apply immediately (no Save button), are kept after restart, and follow the phone's time zone.

## Movement capture
- Distance threshold: **500 m, 1 km, 2 km (default)** – no other options.
- Minimum halting time: **5 (default), 10, 15, 30 minutes** – no other options.
- Every period of active tracking is classified as **Transit** or **Halt**; temporary stops below the halting time keep their time in the timeline; missing GPS must never be shown as a confirmed halt or transit.
- **The arrival time is the real arrival** (e.g. 8:20), not the end of the qualifying period (8:25).
- Every destination keeps its latitude and longitude, with a readable name where available; small GPS variations must not create duplicate destinations.

## Co-ordinator tab
Add, view, edit and remove co-ordinator names and link them to destinations; the link is reused on later visits and shown in reports.

## Report tab
Date-wise headings (no dates omitted), chronological records, clear Transit/Halt distinction, layout to follow the separately supplied format, and a location search across the full history (by name, identifier or coordinates).

## Android requirements
Foreground service and background location (screen off, app minimised, phone locked), clear permission explanations, battery optimisation with adaptive sampling, handling of manufacturer restrictions, secure offline storage with automatic, duplicate-free synchronisation.

## Security and privacy
Single registered tracking phone (with a controlled replacement procedure), secure authentication, encrypted communication, private storage, no third-party sharing, advertising or profiling, backup and recovery.

## Design
Follow the supplied screen layouts and colour theme: minimal, professional, compact, small readable fonts, consistent on Android and web.

## Deliverables
Working Android app (signed APK), web app, database, full source code, deployment configuration, installation and permission guide, device registration instructions, user manual, technical and database documentation, backup/recovery instructions and testing documentation – demonstrated with real movement before acceptance.

## My additions during the project
- Screen layouts drawn in Excel for Configuration, Report and Co-ordinator.
- Only free services (Supabase, GitHub, OpenStreetMap) and instructions for a non-technical person.
- After real-life testing: one halt for a sleeping phone at the same place, joined "No Location Data" rows, a fresh reading every 10 minutes, and renaming of places.
- New name and tagline: **Rihla – Every Happy Stop on Your Journey, Remembered Each Day.**
