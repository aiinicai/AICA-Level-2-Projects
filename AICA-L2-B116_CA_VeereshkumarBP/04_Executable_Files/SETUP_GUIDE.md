# Setup guide — SHYV Pro Books

You need a free Supabase account and any modern browser. Nothing has to be installed on your computer; installing it as an app (section 5) and the Android app (`Website_and_Android/Android_APK_Guide.md`) are optional.

## 1. Create the database

1. Go to supabase.com and sign in. Click **New project**.
2. Give it a name (for example `shyvprobooks`), set a database password, and choose the **Mumbai (ap-south-1)** region.
3. When the project is ready, open **SQL Editor → New query**.
4. Open `supabase_setup.sql` in Notepad, copy everything, paste it into the editor and click **Run**.
   - It finishes with "Success. No rows returned".
   - Running it a second time is safe. It also upgrades an older Day-4 database without deleting anything.

## 2. Lock down sign-up and add users

5. **Authentication → Sign In / Providers**: turn **off** "Allow new users to sign up".
6. **Authentication → Users → Add user → Create new user**: enter the email and a password and tick **Auto Confirm User**. Repeat for each person who will use the app.
   - The **first** person who logs in on a new project becomes the **owner** of the main books.
   - Everyone else sees nothing until an owner adds them to a set of books with a role (section 4B). Each user sees only the books and modules they are given.

## 3. Connect the app

7. **Project Settings → API Keys**: copy the **Project URL** and the **publishable key** (`sb_publishable_…`). The legacy *anon* key also works. Never use the secret or service_role key.
8. Open `shyvprobooks.html` in Notepad and replace the two lines at the top:

```js
const SUPABASE_URL = "https://xxxx.supabase.co";
const SUPABASE_ANON_KEY = "sb_publishable_xxxxxxxx";
```

9. Save the file and double-click it. Log in with the user you created.

## 4. First use

10. You land on **My Business**. Choose your profession and GST registration, fill business name and state (both required) and save.
11. **Parties & Services → Services → Load starter list for my profession**, then set your fees.
12. Create your first invoice from **New Invoice**.

## 4A. Login options and live sync

**Email code login** (on by default in the app): in Supabase open **Authentication → Emails → Templates** and, in both **Magic link** and **Confirm sign up**, replace the link with the code, for example:

```
Your SHYV Pro Books login code is {{ .Token }}. It is valid for one hour.
```

For regular use set up **custom SMTP** (Authentication → Emails → SMTP settings); the built-in sender is only for testing.

**Mobile code login** is built in but switched off. To use it: choose an SMS provider in **Authentication → Sign In / Providers → Phone** (Twilio, Vonage, MessageBird or Textlocal; WhatsApp only with Twilio), complete TRAI DLT registration of the sender ID and template through that provider, add each user's mobile number under Authentication → Users, then set `const LOGIN_MOBILE_CODE = true;` at the top of `shyvprobooks.html`.

**Live sync** is switched on by `supabase_setup.sql` (it adds the tables to the `supabase_realtime` publication). Check under **Database → Publications → supabase_realtime**. The green **Live** badge in the app's top bar shows it is connected.

**Android app:** see `Website_and_Android/Android_APK_Guide.md`.

## 4B. Users, roles and client books

**Add a staff member** (owner only):
1. Create the login in Supabase: **Authentication → Users → Add user** (email and password, Auto Confirm; add the mobile number too if mobile code login is used).
2. In the app open **Settings → Users & Access**, enter the email or 10-digit mobile number, choose a role and click **Add**.

| Role | Default access |
|---|---|
| Owner | Everything, including users, locks, year-end and new client books |
| Accountant | Sales, purchases, vouchers, masters and reports — edit; settings — view |
| Billing clerk | Sales — edit; masters — view; reports — view; no purchases or books |
| Auditor (view only) | View everything, change nothing |
| Viewer | Dashboard and reports only |

3. Click **Change** against a user to set each module (Sales, Purchases, Vouchers, Masters, Reports, Settings and users) to **No access**, **View** or **Edit**. The database enforces these rights, not only the screen.
4. **Remove** takes a user out of these books. The last owner cannot be removed.

**Client books** (owners only): **Settings → Client Books → Create books**, then fill My Business for the client (GSTIN, profession, invoice prefix). Switch between books from the dropdown in the top bar. Each set of books has its own invoice series, ledgers, locks, users and year-end.

## 4C. Two-factor login (optional)

1. In Supabase, **Authentication → Multi-Factor** (or *Sign In / Providers → Multi-Factor*): keep **TOTP (App Authenticator)** enabled. It is on by default.
2. Each user: **Settings → Security → Turn on two-factor login**, scan the QR code with Google Authenticator, Microsoft Authenticator or a similar app, and type the 6-digit code.
3. From then on the app asks for the code after the password or email code.
4. To make it compulsory for a set of books, the owner (with their own 2FA on) ticks **Require two-factor login for these books** in **Settings → Users & Access**. Users without 2FA then see only the Security screen for those books until they set it up.
5. If a user loses the phone, an administrator can delete the factor in Supabase (**Authentication → Users → the user → Factors**).

## 4D. Locks, year-end and advanced books

- **Accounts → Settings & Year-end**: lock the whole books or only sales, purchases or manual vouchers up to a date. A reason is compulsory and every change is listed in the lock history.
- **Close year**: after finalising, close the financial year. The profit or loss goes to the capital account (or partners in their ratio, or Surplus for a company) on 1 April of the next year, and the year is locked. **Reopen** needs a reason. New financial years appear automatically — nothing to set up.
- **Analysis**: comparison of 1–5 months, quarters, years or custom ranges; cash flow statement; ratios; budget vs actual.
- **Accounts → Bank Reconciliation** and **Accounts → Fixed Assets** (book and Income-tax depreciation). Confirm the Income-tax depreciation rates for the year before use; they are editable defaults.

## 5. Optional — install it as an app (PWA)

The app can be installed on a phone, tablet or computer and opened from the home screen like any other app. This needs the files to be on an **https** website. GitHub Pages is free:

1. On github.com create a new repository, for example `shyvprobooks` (this is your own repository, not the ICAI submission one).
2. Upload these 7 files together into it: `shyvprobooks.html` (with your URL and key filled in), `manifest.webmanifest`, `sw.js`, `icon-192.png`, `icon-512.png`, `icon-maskable-512.png`, `apple-touch-icon.png`.
3. **Settings → Pages → Build and deployment → Deploy from a branch → main / (root) → Save.** After a minute the site is live.
4. Open `https://<your-github-name>.github.io/shyvprobooks/shyvprobooks.html`.
5. Install:
   - **Chrome / Edge on Windows or Mac:** click **Install app** in the top bar (or the install icon in the address bar).
   - **Android (Chrome):** tap **Install app**, or menu ⋮ → **Install app**.
   - **iPhone / iPad (Safari):** Share → **Add to Home Screen**.

Notes
- The publishable key in a public page is expected by Supabase; your data stays protected by login and Row Level Security. Keep public sign-up switched off.
- The installed app keeps only its own screens on the device. Logging in and all client data always go to your Supabase database, so it needs an internet connection to work.
- After you upload a new `shyvprobooks.html`, the installed app picks it up the next time it is opened online.
- Keep the placeholder URL and key in the copy you submit to ICAI.

## Optional — Google Sites

Insert → Embed → Embed code → paste the whole content of `shyvprobooks.html`. The app works inside the frame; if the browser blocks storage there, login lasts only for that visit.

## Troubleshooting

| Message | What to do |
|---|---|
| Setup needed | The URL or key at the top of the HTML file is still the placeholder |
| Wrong email or password | Check the user in Authentication → Users and that it is confirmed |
| Fill business name and state in My Business first | Complete My Business |
| Books are locked up to DD-MM-YYYY | Change the lock date in Accounts → Settings & Year-end (a reason is needed) |
| You have not been given access to any books | An owner must add your login in Settings → Users & Access |
| No login with this email or mobile number (when adding a user) | Create the login first in Supabase → Authentication → Users |
| These books require two-factor login | Settings → Security → Turn on two-factor login, then log out and log in again |
| The year is closed. Reopen it first | Accounts → Settings & Year-end → Reopen (with a reason) |
| Balance Sheet does not tally | Opening balances do not agree; see the difference row in the Trial Balance |
