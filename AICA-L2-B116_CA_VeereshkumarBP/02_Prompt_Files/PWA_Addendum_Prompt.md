# InvoiceBook Pro (now SHYV Pro Books) — PWA addendum prompt (v2.1.1)

> Used after the main v2.1 prompt, on the same conversation, to make the app installable. The two main files keep working exactly as before when opened by double-click or inside Google Sites.

---

Make InvoiceBook Pro an installable Progressive Web App (PWA) without breaking anything that already works.

**Keep**
- `invoicebook.html` must still work when double-clicked (file://) and when pasted into Google Sites. In those cases skip every PWA step silently.
- No change to `supabase_setup.sql`.

**Add these files, to sit next to `invoicebook.html` on an https host (for example GitHub Pages):**
1. `manifest.webmanifest` — name "InvoiceBook Pro", short name "InvoiceBook", start_url and id `./invoicebook.html`, scope `./`, display standalone, theme colour #1f7a4d, background #f4f7f5, lang en-IN, icons 192, 512 and a 512 maskable, and two shortcuts: New Invoice and Records.
2. `sw.js` — a service worker that:
   - caches only the app shell: the HTML page, manifest, icons and the pinned Supabase library;
   - **never** caches or touches login and database traffic (`/auth/v1/`, `/rest/v1/`, anything on `*.supabase.co`) and never handles POST, PATCH or DELETE — client data must never be stored on the device;
   - serves the page network-first (so updates arrive at once) and falls back to the cached page when offline;
   - deletes old caches when a new version activates.
3. Icons: green rounded square with a white ₹ — 192, 512, 512 maskable and a 180 Apple touch icon.

**In `invoicebook.html`:**
- Add the manifest link, Apple meta tags and service-worker registration only when the page is served over http(s) and is not inside a frame.
- Show an "Install app" button on the login page and in the top bar when the browser offers installation; on iPhone/iPad show a short dialog: Share → Add to Home Screen. Hide it once installed.
- Show a thin banner when the device is offline: data lives only in Supabase, so logging in and saving need a connection.
- If the app starts offline, show "Could not load your books" with a "Try again" button instead of a blank screen.
- Support links such as `invoicebook.html#newinv` and `#records` so the manifest shortcuts open the right screen.
- Still no alert(), confirm() or prompt().

Give me the full updated `invoicebook.html`, `manifest.webmanifest` and `sw.js`, and the hosting steps.
