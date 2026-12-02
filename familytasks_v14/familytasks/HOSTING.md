# Hosting Family Tasks online (HTTPS)

Phone reminders, the microphone and the Android app all need an https:// address.
Run ONE copy of the server only (the reminder scheduler lives inside it).

## What you need
- A small always-on server with a **persistent disk** (SQLite lives on it).
- Time zone India: `TZ=Asia/Kolkata`.
- Environment variables:
  - `FAMILYTASKS_DB=/data/familytasks.db`
  - `FAMILYTASKS_BACKUP_DIR=/data/backups`
  - `VAPID_CONTACT=mailto:you@example.com`
  - `ASSETLINKS_JSON=` (only for the Android app, see ANDROID.md)

## Option A: Render.com (easiest, about $7/month because a disk needs a paid plan)
1. Put this folder on GitHub (private repo).
2. Render > New > Web Service > pick the repo > Runtime **Docker**.
3. Plan: Starter. Add a **Disk**: mount path `/data`, 1 GB.
4. Add the environment variables above. Deploy.
5. You get `https://yourname.onrender.com`. Open it on every phone.

## Option B: Fly.io
1. Install flyctl, run `fly launch` in this folder (accept the Dockerfile, do not add a database).
2. `fly volumes create data --size 1`
3. In fly.toml add: `[mounts] source="data" destination="/data"` and `[env] TZ="Asia/Kolkata"`.
4. `fly deploy`. Keep one machine: `fly scale count 1`.

## Option C: Your own VPS
`docker build -t familytasks . && docker run -d --restart=always -p 8000:8000 -v /srv/ft:/data familytasks`
then put Caddy or nginx in front for HTTPS.

## After it is live
1. Open the address, add the family, then **parents set their PINs first** (Family tab > PINs).
2. Download the Excel template (Family tab > Import), fill in your tasks, import.
3. Family tab > Backup > "Back up now" once and download it. Daily automatic backups run at 01:00 (last 5 days are kept; time, days and folder can be changed in the Family tab).
4. Backups on the same disk do not protect against losing the disk: download one now and then.
5. Restore (from the server shell): `python -m app.cli list` then `python -m app.cli restore <name>`. Forgot a PIN and no parent can reset it: `python -m app.cli reset-pin <name>`.

## Hindi in PDFs
The Docker image installs Noto fonts, but the PDF code uses DejaVu (no Hindi). Excel and the screen already show Hindi. Adding a Devanagari font to the PDF is a small follow-up if you want it.
