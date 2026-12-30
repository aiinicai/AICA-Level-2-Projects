# Guest app DEMO copy (made-up guests, no database)

This folder is a copy of `Guest App Code` that never connects to the live Lovable database.
It answers every request from `src/lib/demo-bundle.ts`, which holds 12 fictional guests and sample
events, menus, info pages, map pins and a Spa page. Nothing you do here is saved or sent anywhere.

## Run it
Double-click `Start Demo.bat` (the first start takes about 10 seconds).
It opens http://127.0.0.1:8080. When asked for the wedding code, type **DEMO**, then pick any name.
Close the black window to stop it.

Or in PowerShell:

    cd "...\Guest App Demo"
    npm run dev -- --host 127.0.0.1 --port 8080

## Good screens to show
Home, Find (search "Anita"), Events (day by day), Map (pins with your room), More > Menu, Spa, Songbook.
Avoid "My family" and Transport sign-up: they depend on the real database and do nothing here.

## What was changed from the real code
- `src/lib/guest.server.ts` and `src/lib/family.server.ts`: demo guards (search for DEMO).
- `src/lib/demo-bundle.ts`: the fictional data (new file).
- `.env`: placeholder values, not the real project.
- `node_modules` is a shortcut to the one in `Guest App Code` (no second install). Do not delete `Guest App Code\node_modules`.
- Not connected to GitHub or Lovable, so it cannot publish anything.
