# IT Asset Inventory

A web application that records IT assets, who has them, where they are, what they cost and how they were repaired.

- **Screens:** React and TailwindCSS (`client/`)
- **Server:** Node.js and Express (`server/`)
- **Database, login and file storage:** Supabase (`supabase/`)

## Try it without any setup

You need [Node.js](https://nodejs.org) 22 or later. In this folder, run:

```
npm install
npm run demo
```

Open http://127.0.0.1:3001 and choose a role. The demo uses fictional data in memory, has no passwords and forgets
everything when it stops. It only accepts connections from your own computer. Never use it for hosting.

> If this folder is inside OneDrive, copy it somewhere else first (for example `C:\Projects`).
> `npm install` creates thousands of small files that OneDrive would try to sync.

## Set up the real application

### 1. Create the database
1. Create a project at [supabase.com](https://supabase.com) and keep the database password safe.
2. Open **SQL Editor** and run the files in `supabase/migrations` one at a time: `001`, `002`, then `003`.
3. For fictional data, see step 6. (`supabase/seed.sql` is a smaller set, for an empty database only.)

### 2. Turn off public sign-up
In **Authentication > Sign In / Providers**, switch off **Allow new users to sign up**. Even with it on, a stranger
could not open the app, because every user also needs a profile created by an Admin.

### 3. Create the first Admin
1. In **Authentication > Users**, choose **Add user > Create new user**. Enter your email and a strong password.
2. Edit the name and email in `supabase/first_admin.sql` and run it in the SQL Editor. It should return one row.

### 4. Add your settings
Copy `.env.example` to `.env` and fill it in.

| Setting | Where to find it |
|---|---|
| `DATABASE_URL` | **Connect > Transaction pooler**. Replace `[YOUR-PASSWORD]`. Symbols such as `@` or `#` in the password must be URL-encoded (`%40`, `%23`). |
| `SUPABASE_URL` | **Project Settings > Data API**, such as `https://abc.supabase.co` |
| `SUPABASE_PUBLISHABLE_KEY` | **Project Settings > API Keys** |
| `SUPABASE_SECRET_KEY` | **Project Settings > API Keys**. Keep this one secret: it bypasses all access rules. |
| `APP_URL` | `http://localhost:5173` on your computer, or the public address once hosted |

### 5. Start it
```
npm install
npm run dev
```
Open http://localhost:5173 and sign in. Then add asset types, locations, vendors and people before adding assets.

### 6. Optional: add dummy data

```powershell
python -m pip install pg8000
python scripts/dummy_data.py
```

This adds 50 fictional assets with people, purchases and repairs. To take them out before entering real data, run `python scripts/dummy_data.py --remove`. The audit log keeps a record of both.

## Put it online (Render)
1. Push this folder to a GitHub repository. Check first that `.env` is **not** in the list of files.
2. In [Render](https://render.com), choose **New > Blueprint** and select the repository. It reads `render.yaml`.
3. Enter the same settings as in `.env`. Set `APP_URL` to the address Render gives you, without a `/` at the end.
4. Open that address and sign in.

Free plans usually sleep when nobody uses them, so the first visit can be slow. Check the current limits and backup
options of Render and Supabase before relying on them for real records.

## Roles

| Action | Admin | IT Staff | Viewer |
|---|:-:|:-:|:-:|
| View everything except Settings, export CSV | Yes | Yes | Yes |
| Add and edit assets, purchases, repairs, people and vendors | Yes | Yes | No |
| Issue, return, transfer, move, upload files, import CSV | Yes | Yes | No |
| Retire or restore assets | Yes | No | No |
| Asset types, locations, users, audit log | Yes | No | No |

## How to do common tasks
- **Add an asset:** Assets > Add asset. The number, such as `LAP-0001`, is created from the type and never changes.
- **Give it to someone:** open the asset > Issue. Use Transfer to pass it on, and Return when it comes back.
- **Record a repair:** open the asset > Log repair. It shows as Under repair until you enter a closing date.
- **Add your own details:** Settings > Asset types > Edit > Add field. The field then appears on the asset form.
- **Add many assets:** Import > Download template. Write dates as `YYYY-MM-DD`. A file is saved completely or not at all.
- **Export:** every section has an Export CSV button. The file holds what you are viewing, with the same filters.
- **Add a user:** Settings > Users > Invite user, then send the link privately. "Password link" resets a password.
- **When someone leaves:** return their assets, then make them inactive in People. If they had a login, also untick
  "Can sign in" in Settings > Users.

## Rules the app enforces
- An asset has one current custodian, and cannot be issued to an inactive person or on a future date.
- A serial number cannot repeat within the same make.
- An asset must be returned and its repairs closed before it is retired. A lost asset keeps its last custodian.
- Assets and history are never deleted. Every change is recorded in an audit log that the app cannot edit.

## Security notes
- The browser uses Supabase only to sign in. All data goes through the Node server, which checks the role each time.
- Row level security is on with no policies, so the publishable key cannot read any table.
- Files are private, checked by content and opened through links that expire after 60 seconds.
- The database connection is encrypted. To also verify the server's identity, download the certificate from
  **Project Settings > Database > SSL Configuration** and put its path in `DATABASE_CA_FILE`.

## Tests
```
npm test
```
The tests run the real SQL files and API against an in-memory Postgres. Supabase login and file storage are replaced by
stand-ins, so check those two by hand after setup.

## Folder guide
```
client/src/pages        one file per screen
client/src/features     asset and settings parts used by the screens
client/src/components   shared building blocks (tables, forms, pop-ups, charts)
server/src/routes       web addresses and who may use them
server/src/services     business rules
server/src/validation   checks on submitted forms
server/tests            tests and the local demo
supabase/migrations     database tables, rules and security
```
