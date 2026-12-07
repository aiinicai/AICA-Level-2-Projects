# Location Diary – Testing Documentation

## 1. Automated tests run during development (29 Nov 2026)

All automated tests passed: database and movement logic 26/26, tracking schedule 22/22, screens 27/27.

### 1a. Database and movement detection (`tests/sim.py` against PostgreSQL 16 with `setup.sql`)
Simulated journeys in Muscat: Ruwi → Al Khuwair → Qurum → Ghala, one GPS point per minute, uploaded in random-sized batches.

- PASS first phone registers
- PASS second phone is refused while first is active
- PASS defaults: Business Hours, 2 km, 5 min
- PASS wrong device key rejected
- PASS anonymous user cannot read points table
- PASS all 510 points stored once; resent batch ignored
- PASS transit A->B 08:00-08:20
- PASS arrival at B recorded 08:20 (not 08:25)
- PASS temporary stop detected and kept inside the timeline
- PASS 4-minute stay at C is NOT a qualifying halt
- PASS 12:00-12:30 shown as data unavailable
- PASS timeline runs to end of tracking window 17:00
- PASS continuous timeline, no gaps []
- PASS starts with halt at Ruwi from start of tracking
- PASS 7-min stay below 10-min threshold not a halt
- PASS halt at Ghala from actual arrival 09:07
- PASS Ruwi re-uses the same place identifier on another day
- PASS overnight halt marked as continued after midnight
- PASS arrival under qualification shown as pending
- PASS another account sees none of these rows
- PASS controlled replacement registers new phone
- PASS old phone can no longer submit
- PASS device key hash not readable from the app
- PASS coordinate search finds visits near Ghala (3)
- PASS no overlapping rows after a mid-day settings change
FAILURES: 0
- PASS both nearby places recorded as separate halts (arrival at second place 10:00)

### 1b. Tracking schedule (`tests/ScheduleTest.java`, the exact `Schedule.java` used by the app)

- PASS Business: Sunday 08:00 active
- PASS Business: Sunday 07:59 inactive
- PASS Business: Sunday 17:00 inactive
- PASS Business: Thursday 16:59 active
- PASS Business: Friday inactive
- PASS Business: Saturday inactive
- PASS Business: after Thursday, next start Sunday 08:00
- PASS Non-business: evening and early morning
- PASS Non-business: Friday and Saturday all day
- PASS Non-business: Monday noon inactive
- PASS All day: never switches off
- PASS Custom overnight: Monday 21:00 active
- PASS Custom overnight: continues Tuesday 05:59
- PASS Custom overnight: Tuesday 21:00 inactive
- PASS Custom overnight: Monday 19:59 inactive
- PASS Custom ALL DAY on Friday only
- PASS Custom with no day selected: off
- PASS Custom same-day 09:30-13:00
- PASS window 08:00-17:00
- PASS overnight window cut at midnight
- PASS next day window 00:00-08:00
- PASS time parsing
FAILURES: 0

### 1c. Screens (`tests/ui_test.js`, Chromium browser, phone and desktop sizes, simulated database)

- PASS wrong password shows a clear message
- PASS after login the Configuration tab is shown
- PASS Business Hours highlighted by default
- PASS 2 Kilometres highlighted by default
- PASS 5 Minutes highlighted by default
- PASS custom section hidden unless Custom chosen
- PASS exactly 3 distance and 4 halting options
- PASS web shows the registered tracking phone
- PASS Custom shows weekday and time selection
- PASS overnight schedule explained
- PASS each change saved at once, no Save button
- PASS seven dates shown, none omitted (7)
- PASS date heading with Oman occasion: 20-11-2026, Friday (Oman National Day)
- PASS Sunday 22 Nov heading present
- PASS transit 8:00 AM to 8:20 AM shown
- PASS readable names filled in automatically
- PASS co-ordinator shown on halts
- PASS search shows results banner: 3 visits found for "ruwi" on 3 dates. Clear search
- PASS three visited destinations offered (3)
- PASS new co-ordinator saved and listed
- PASS existing co-ordinator reused (no duplicate created)
- PASS association removed without error
- PASS no script errors 
- PASS phone asks before replacing the other registered phone
- PASS device key handed to the phone after confirmation
- PASS settings pushed to the phone immediately
- PASS no script errors on Android flow 
FAILURES: 0

### 1d. Android code
The Android Java code was compiled against stand-in versions of the Android interfaces to catch mistakes. The real build (Android SDK 34) runs on GitHub every time files are uploaded; a green tick on the Actions page means it built successfully.

## 2. Acceptance tests on the real phone (to be done by the owner)

Tick each item. Use the Report tab to check results (the report is up to about 5 minutes behind real time).

| # | Test | How | Expected |
|---|---|---|---|
| 1 | Defaults | Open Configuration | Business Hours, 2 Kilometres, 5 Minutes highlighted |
| 2 | Immediate change | Tap 500 Metres on the phone, then open the web page | Web shows 500 Metres without any Save button |
| 3 | Web → phone | Change halting time on the web; open the phone app | Phone shows the new value |
| 4 | Business Hours switching | Look at the phone notification at 7:59 AM and 8:01 AM on a Sunday | "Paused until Sun 8:00 AM" then "Recording until …" |
| 5 | Custom overnight | Custom, Mon, 8:00 PM – 6:00 AM | Notification shows recording Monday night until Tuesday 6:00 AM |
| 6 | Transit | Drive from one place to another (more than 2 km) | "In Transit" row from the first place to the second, with full travel time |
| 7 | Arrival time | Note the clock when you arrive; stay 10 minutes | "Halt" starts at your real arrival time, not 5 minutes later |
| 8 | Short stop | Stop for 2–4 minutes on the way (e.g. petrol) | "Short Stop" row; time not lost |
| 9 | Coordinates | Tap the small coordinates under a location | Google Maps opens at that spot |
| 10 | Co-ordinator | Co-ordinator tab → choose destination → type a name → Save | Name appears on that destination's halts in the report, also for later visits |
| 11 | Date headings | Report for a range including 20-11-2026 | Heading shows "(Oman National Day)"; every date appears, even empty ones |
| 12 | Search | Search a destination name or LOC number | All visits listed by date |
| 13 | Offline | Switch on Airplane mode for 30 minutes while moving, then switch it off | After a few minutes the missing period appears complete |
| 14 | Screen off | Lock the phone during a journey | Journey recorded normally |
| 15 | Single phone | Install the app on a second phone and sign in | Second phone asks before replacing; if you cancel it records nothing |
| 16 | Web never tracks | Open the web page on a computer | Browser never asks for location permission |
| 17 | Privacy | Open the web address in a private window without signing in | Only the sign-in screen is shown |
