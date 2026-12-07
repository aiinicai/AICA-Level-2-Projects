# AB Attendance

Three images are attached: logo.png (wide logo), icon-192.png and icon-512.png. Save them into the public folder with exactly those names (public/logo.png, public/icon-192.png, public/icon-512.png). Also create public/manifest.webmanifest with name "AB Attendance", short_name "AB Attendance", start_url "/", display "standalone", orientation "portrait", background_color "#ffffff", theme_color "#061A4D", and icons icon-192.png (192x192) and icon-512.png (512x512), both image/png.



Build a mobile-first attendance web app for "Aarti Beri & Associates, Chartered Accountants" (5-6 staff). Use React + TypeScript + Tailwind. Do NOT use Supabase, Lovable Cloud, or any other backend or auth provider. All data comes from one n8n webhook. Do not add any feature that is not listed here.



## Branding

- Logo is at /logo.png (wide logo, transparent). Show it at the top of the Login screen and, smaller, in the header of the Home screen. Do not redraw or replace it.

- Colours: navy #061A4D (text, headings, header), green #0E9E68 (Check In button, success), red #C62828 (Check Out button, errors), background white / very light grey. Font: Inter or system font.

- In index.html add <link rel="manifest" href="/manifest.webmanifest">, <meta name="theme-color" content="#061A4D">, <link rel="apple-touch-icon" href="/icon-192.png">, and the title "AB Attendance".



## Design rules (easy to use)

- One thing per screen, large tap targets (min 56px), large text, no menus, no sidebars, no jargon.

- Works on a 360px wide phone. Portrait only.



## Screens

1. **Login**: logo, one field labelled "Employee ID or mobile number", "4-digit PIN" field (numeric keypad, masked), big navy "Log in" button, and under it a text link "New here? Register". After a successful login keep the user logged in (store employeeId, name, token in localStorage) until they tap Log out.

   **Register** (reached from that link): logo, "Full name", "Mobile number" (10 digits), "Create 4-digit PIN", "Confirm PIN", big "Register" button. Employee IDs are NOT typed by the user; the server gives each person an ID (like AB05). On success show a large confirmation card: "You are registered. Your Employee ID is AB05." with a Copy button and the text "Please wait for admin approval. You can log in once you are approved." plus a "Back to login" button. If the server says PENDING_APPROVAL at login, show "Your registration is waiting for admin approval."

2. **Home**: header with small logo and a "Log out" text button. "Good morning/afternoon/evening, {first name}". Live clock and today's date. A status card: "Not checked in yet" / "Checked in at 09:42" / "Day complete: 09:42 to 18:10 (8h 28m)". One huge round button in the middle: green "CHECK IN" when not in, red "CHECK OUT" when in, disabled grey "DONE FOR TODAY" when finished. Under it a small line showing location status ("Location ready" / "Getting location..." / "Please allow location").

3. **History**: reached by a simple "My attendance" link under the button. List of the last 30 days: date, in time, out time, hours, status chip (Present / Late / Half day / Absent). Back arrow to Home.



4. **Admin** (only shown if login returns role:"Admin"; show an "Admin" link on Home for admins only). It has four tabs at the top: **Today**, **Holidays**, **Office**, **Staff**. There are two admins; both see the same screens.

   - **Today (dashboard, opens first)**: a date picker (default today, with previous/next day arrows). Four summary tiles: Present, Late, Absent, Not in yet (for today only). Below, one card per employee showing name, their shift start, check-in time, check-out time, hours, and a coloured status chip: Present (green), Late (amber, show "Late by 22 min"), Half day (orange), Absent (red), Not in yet (grey), Weekly off / Holiday (blue), Worked on holiday (teal, shown when someone checked in on an off day). Tap a card to see the distance from office at check-in. Pull down to refresh and show "Updated at hh:mm". Sort: Late and Absent first.

   - **Holidays** tab: a year selector (default current year) and a list of that year's entries sorted by date, each showing date, weekday, name and a type chip: "Gazetted holiday" (blue), "Office closed" (purple) or "Working day" (green, for a date the admin has turned into a working day), with a "Make working day" button on holiday and closed rows (one tap plus confirm; calls admin_setDayType) and a "Restore holiday" button on a working-day row that was originally a holiday, and a delete icon (confirm dialog). A big "Add" button opens two options:

     - **Add one**: date picker, name, type (Gazetted holiday / Office closed / Working day). Use "Office closed" to tag a single closed day, and "Working day" to make a normally off date (including a Sunday) a working day.

     - **Add list for the year**: one text box where the admin pastes lines like 2027-01-26, Republic Day (one per line; type defaults to Gazetted holiday). Show a preview table first (valid rows in green, invalid or duplicate rows in red with the reason), then a "Save N holidays" button.

     Sundays are the weekly off and are handled by the server, so do not list them, except as a "Working day" when the office opens on a Sunday.

   - Then the two cards below go under the **Office** and **Staff** tabs:

   - **Office location**: shows the saved latitude/longitude, allowed distance in metres and late grace in minutes. A big button "Set office to my current location" (gets GPS, shows the accuracy, asks "Save this as the office location?" and then saves). Plus editable fields for "Allowed distance (m)" and "Late grace (minutes)" and a Save button.

   - **Pending approvals** (at the top of the Staff tab, with a red count badge on the tab when there are any): one card per person who registered, showing name, mobile number, Employee ID and registration time. Each card has a time picker "Shift start time" (required), a role selector (Staff by default, Admin optional) and two buttons, green "Approve" and grey "Reject" (confirm dialog).

   - **Staff timings**: list of all active staff, each row showing name, shift start time (tap to change using a time picker) and a small "Reset phone" button with a confirm dialog. Changes save immediately with a success toast.



## Device and location logic (important)

- On first load generate crypto.randomUUID() and store it in localStorage as ab_device_id. Send it as deviceId with every request.

- Before sending Check In / Check Out, call navigator.geolocation.getCurrentPosition with enableHighAccuracy: true, timeout 15s. Send lat, lng, accuracy. If permission is denied, show a clear message with steps to allow location, and do not send the request.

- Show a loading spinner on the button while waiting. Prevent double taps.



## API (single endpoint)

Base URL: use import.meta.env.VITE_N8N_WEBHOOK_URL if it is set, otherwise this default: https://YOUR-N8N-INSTANCE/webhook/ab-attendance . Every call is POST with JSON body { "op": "...", ... } and header Content-Type: application/json. Response is always JSON { "ok": boolean, "code": string, "message": string, ... }. Show message to the user in a friendly toast or inline box.



- op:"register" body {name, mobile, pin, deviceId} -> {ok, employeeId, message}. Error codes: INVALID_INPUT, MOBILE_EXISTS (show: "This mobile number is already registered. Try logging in, or ask admin to reset your phone.").

- op:"login" body {loginId, pin, deviceId} where loginId is either the Employee ID or the mobile number -> {ok, employeeId, name, role:"Staff"|"Admin", shiftStart, token}. Show the employee's own shift start on Home as "Your shift starts at 09:30". Error codes: INVALID_LOGIN, LOCKED, DEVICE_MISMATCH (show: "This account is linked to another phone. Please contact Aarti Ma'am to reset it."), INACTIVE, PENDING_APPROVAL, REJECTED (show: "Your registration was not approved. Please contact Aarti Ma'am.").

- op:"status" body {employeeId, token, deviceId} -> {ok, state:"NOT_IN"|"IN"|"DONE", inTime, outTime, hours, dayType, holidayName, isOffDay}. If isOffDay is true, show a blue banner on Home ("Today is a holiday: Diwali" / "Office is closed today" / "Weekly off. If you are working today, you can still check in.") and keep the Check In and Check Out buttons fully usable; staff who come to office on an off day mark attendance normally. If the admin has made it a working day, show no banner or a small green "Special working day" note. Call on Home load and after every mark.

- op:"mark" body {employeeId, token, deviceId, action:"IN"|"OUT", lat, lng, accuracy} -> {ok, time, message}. Error codes: OUTSIDE_RADIUS, OFFICE_NOT_SET, ALREADY_IN, NOT_IN_YET, BAD_TOKEN.

- op:"history" body {employeeId, token, deviceId} -> {ok, records:[{date, inTime, outTime, hours, status}]}.

- Admin-only ops, each with {employeeId, token, deviceId} plus:

  - op:"admin_dashboard" + {date:"YYYY-MM-DD"} -> {ok, date, dayType:"WORKING"|"WEEKLY_OFF"|"HOLIDAY"|"OFFICE_CLOSED", isOffDay, holidayName, summary:{present, late, absent, notYet}, rows:[{id, name, shiftStart, inTime, outTime, hours, status, lateByMin, distanceM}]}. Render exactly what is returned; do not compute statuses in the app.

  - op:"admin_listHolidays" + {year} -> {ok, holidays:[{date, name, type:"Gazetted"|"Office closed"|"Working", originalType}]}

  - op:"admin_setDayType" + {date, type:"Working"|"Restore"} -> {ok, message} ("Working" turns that date into a working day; "Restore" puts back the original holiday type)

  - op:"admin_addHolidays" + {items:[{date:"YYYY-MM-DD", name, type}]} -> {ok, added, skipped:[{date, reason}], message}

  - op:"admin_deleteHoliday" + {date} -> {ok, message}

  - op:"admin_getConfig" -> {ok, officeLat, officeLng, radiusM, graceMin}

  - op:"admin_setOffice" + {officeLat, officeLng, radiusM, graceMin} -> {ok, message}

  - op:"admin_listStaff" -> {ok, staff:[{id, name, mobile, shiftStart, hasDevice}]} (approved staff only)

  - op:"admin_listPending" -> {ok, pending:[{id, name, mobile, registeredOn}]}

  - op:"admin_approve" + {targetId, shiftStart:"HH:MM", role:"Staff"|"Admin"} -> {ok, message}

  - op:"admin_reject" + {targetId} -> {ok, message}

  - op:"admin_setShift" + {targetId, shiftStart:"HH:MM"} -> {ok, message}

  - op:"admin_resetDevice" + {targetId} -> {ok, message}

  - Error code NOT_ADMIN -> show "Only admin can do this."

- On BAD_TOKEN or DEVICE_MISMATCH from any call, clear the session and return to Login.

- Times are strings like "09:42" in the office's local time; display them as received. Do not do timezone conversion.

- If the request fails, show "Could not connect. Please try again." with a Retry button. Do not use mock data.



## Output

Keep the code simple and in a few files (pages, one api.ts, one hook for device id and location). No tests, no extra libraries beyond what is needed for routing.

This project was built with [Lovable](https://lovable.dev).

## Build with Lovable


- **Ship faster**: describe what you want to build and Lovable handles the code.
- **Stay in sync**: every change made in Lovable is committed straight to this repository.
- **Full ownership**: this code is yours. Push to `main` on GitHub and your changes sync back into Lovable, ready for your next prompt.

## Development

Prefer working locally? You need Node.js and npm — [install with nvm](https://github.com/nvm-sh/nvm#installing-and-updating).

```sh
git clone <this-repository-url>
cd <repository-name>
npm i
npm run dev
```
