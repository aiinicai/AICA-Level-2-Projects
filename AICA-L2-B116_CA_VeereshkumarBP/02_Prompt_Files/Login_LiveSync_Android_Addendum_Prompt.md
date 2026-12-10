# InvoiceBook Pro (now SHYV Pro Books) — addendum prompt: login options, live sync and Android app (v2.2)

> Used after the v2.1 prompt and the PWA addendum, in the same conversation. Choices made before running it: email + password and email code now; mobile code ready but switched off; Android app as a wrapper of the live website; APK installed directly (no Play Store).

---

Extend InvoiceBook Pro without breaking anything that already works (double-click, Google Sites, PWA, all books and reports).

**1. Login options**
- Keep email + password.
- Add **email code**: `signInWithOtp({ email, options: { shouldCreateUser: false } })`, then `verifyOtp({ email, token, type: "email" })`. No magic links — codes only, so it works inside the Android app too.
- Add **mobile code** the same way with `phone` in E.164 (+91 default, 10-digit check for India) and `channel` "sms" or "whatsapp", but behind a switch at the top of the file: `LOGIN_MOBILE_CODE = false`, `MOBILE_CODE_CHANNEL = "sms"`, `MOBILE_COUNTRY_CODE = "+91"`.
- Tabs on the login page: Password · Email code · Mobile code (only when switched on). Code box with one-time-code autofill, "Resend" after 60 seconds, and plain messages for unregistered email or number, wrong or expired code, and too many requests.
- Never create users from the login page (no sign-up).

**2. Live sync**
- In the SQL, add invoices, receipts, purchases, vouchers, parties, services, accounts and profiles to the `supabase_realtime` publication, only if the publication exists and only once (safe to re-run).
- In the HTML, after login subscribe to Postgres changes on those tables filtered by `user_id=eq.<my id>`. Show a "Live" badge. When a change comes from another device, refresh the dashboard, records, reports, accounts or parties screen with the toast "Updated from another device". Never refresh a form the user is filling or while a dialog is open. Ignore the echo of the user's own save. Unsubscribe on logout.

**3. Android app**
- Make it a Trusted Web Activity of the hosted PWA (no separate code base), so every website update reaches the app at once.
- Give me the hosting files (index.html that opens invoicebook.html, .nojekyll, a sample .well-known/assetlinks.json) and a step-by-step guide: GitHub user site → PWABuilder → signed APK → assetlinks.json → direct install on phones → how updates work.

Still: no alert(), confirm() or prompt(); escape all user text; give full files.
