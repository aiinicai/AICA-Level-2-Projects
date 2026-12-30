# Nihara Wedding Compass

Build a mobile-first, installable web app (PWA: manifest, icons, "Add to Home Screen" works on Android and iPhone; do NOT register an aggressive service worker, keep it simple and cache the last-loaded data in localStorage so pages still show without signal) called "Sean & Karen Wedding" for a family wedding at Nihara Resort and Spa, Kadamakudy, India. Stay: 19 to 22 Dec 2026 (check-out 23 Dec). About 72 guests, all one extended family. Wedding day is 20 Dec 2026.

LOOK AND FEEL: navy #14307f, gold #c9a227, ivory background #f6f3ea, white cards with soft borders, rounded corners. Headings in a serif (Georgia style), body in a clean sans. Calm, elegant, big tap targets, readable for older guests (min 16px body text). Responsive: phone = bottom tab bar; tablet = left side rail; desktop = top menu with cards in columns. No emoji; use lucide icons.

GUEST SIDE (no accounts): 1) Gate page: guests type one shared wedding code. The code lives in a settings table and is checked on the server (edge function or RPC); it must never be shipped in the client bundle. On success remember on the device (token in localStorage), so it is asked once. Use a placeholder code "CHANGE-ME-2026" that the organiser changes. 2) Bottom tabs: Home, Find, Events, Transport, More. More lists: Updates, Resort map, Getting there, Menu, Info, Feedback, and an optional "Join the wedding WhatsApp group" link (hidden if empty).
- Home: newest announcement as a banner; optional "Who are you?" name picker (saved on device) which then shows "Your room: 214, Pool Cottage, 19-22 Dec" and who shares it; tiles to Events, Transport, Getting there, Resort map; today's events.
- Find: search box that matches known name OR official name, partial text, case-insensitive. Results show known name, family, room number, room type, nights (e.g. 19-22). Tapping a result shows room details, who else is in that room, and a "Show on the map" button. Everyone may search everyone (it is one family).
- Events: chips per day 19, 20, 21, 22 Dec; each event has time, title, place, notes (dress code), optional map link; "Add all to my calendar" downloads an .ics file.
- Transport: ONLY for the wedding day, 20 Dec. One switch "I need transport on 20 Dec" (off by default). Switching on asks: who is travelling (pick own name from the guest list, optional) and number of people, and a WhatsApp number (REQUIRED), plus a required checkbox "Yes, this number is correct and on WhatsApp. Updates will be sent here." Then Confirm. After confirming show "You are on the list" with the details, options to change number or switch off, and a feed of transport-only messages from the organisers (newest first). Guests who did not switch it on never see transport messages. Show a "new" badge when unread.
- Updates (in More): all announcements with audience "everyone".
- Resort map: show a map image (placeholder for now; I will upload the real one) with a pin for the guest's room using stored x,y percentages per room in a room_positions table; pinch/zoom; if no position, just show the map.
- Getting there: two cards, "Nihara Resort and Spa" and "Wedding venue". Each has name, address text, an "Open in Google Maps" button (opens the saved Google Maps URL; if only an address is saved, use https://www.google.com/maps/search/?api=1&query=<encoded address>) and a "Copy address" button; plus a free-text "Own vehicle? parking notes" box. All editable by organisers.
- Menu: tabs Breakfast, 20 Dec, 21 Dec (organisers can add more). Each meal has title, time, place, courses (Starters, Main course, Dessert...) each with dishes marked vegetarian or non-vegetarian (small green/red marker) and optional uploaded menu photo or PDF. Breakfast tab says "Included in your stay" with timings. A line "Allergies or special needs? Tell the help desk." (editable).
- Info: editable sections: help desk names and phone numbers (tap to call), check-in/out times, dress code by event, Wi-Fi, facilities, FAQs.
- Feedback: simple form (optional name, message) saved for organisers.

ORGANISER SIDE at /organiser: email + password login. Two organisers (the owner and one helper) with identical rights. Roles must be in a separate user_roles table (never on the profile) and checked with a security-definer function. The first account to sign up becomes admin; the admin can add another email to an allowlist and that person gets the organiser role when they sign up. Organiser pages (also bottom-tab/side-rail responsive): Home dashboard (guest count, number wanting transport, new feedback, quick actions); Announcements (compose with audience "Everyone" or "Transport guests only", edit, delete); Transport (list of people with names, party size, WhatsApp number; send message to all transport guests; CSV export of numbers; remove a person); Events (add/edit/delete, day, time, place, notes, optional map link); Menu (add/edit meals, dishes with veg/non-veg, upload photo/PDF); Info pages and help desk numbers; Getting there (resort + venue name, address, Google Maps URL); Feedback inbox (mark read); Guests: "Upload room file" (see format below, replaces the guest list after a preview showing counts and what changed) and "Fix one guest's room"; Settings: change wedding code, WhatsApp group link, map pin positions (tap the map image to set x,y for a room), manage organisers.

ROOM FILE FORMAT (JSON exported from the planner): {"version":1,"exportedAt":"ISO date","guests":[{"known":"Anu","official":"Anu Menon","family":"Menon","room":"214","roomType":"Pool Cottage","stays":["214","214","214","214"]}]}. stays has 4 entries for the nights of 19, 20, 21, 22 Dec; an empty string means not staying that night; a different room number on a night means they move that night. Show the nights and room changes per night in Find results (e.g. "19-21 in 205, 22 in 211"). Guests table: known_name, official_name, family, room, room_type, stays (4 text values). Not-staying guests are not included in the file.

PRIVACY AND SECURITY: Use Lovable Cloud database with Row Level Security on every table. Guests (anyone who passed the code gate) can only READ guests, events, menus, announcements with audience everyone, info, getting_there, room_positions; they can WRITE only their own transport signup and feedback. Transport-only announcements are readable only by people with a transport signup. WhatsApp numbers must be readable only by organisers. Never store or show IDs, dates of birth, costs or payments. All organiser tables writable only by organisers.

SEED DATA so I can test: 10 clearly fake sample guests in 4 families with rooms 205, 211, 214, 101, a few sample events for each day, sample menus, one sample announcement, placeholder Getting there cards. Mark them as sample data so I can wipe them with one action ("Clear sample data").

Please build the whole thing end to end, keep the UI clean, and make sure it looks right at 375px wide, tablet and desktop widths.

This project was built with [Lovable](https://lovable.dev).

**Live app**: https://nihara-wedding-compass.lovable.app

## Build with Lovable

Continue developing this project in the [Lovable editor](https://lovable.dev/projects/66ef89ec-f97c-4dc8-8c25-de54ae4b30b6).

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
