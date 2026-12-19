# Phase 7: submission checklist (DEVELOPMENT_PLAN §11)

| Item | Status |
|---|---|
| `.env.local` and secrets git-ignored; `.env.example` holds placeholders only | Done. `.env.example` is the only env file in the repo. |
| Secret scan on the full git history | Done 15 Dec 2026: gitleaks found no leaks on main or on any branch. |
| Disclaimer on the sign-in page, footer, PDF footer and README | Done. Checked again on the live sign-in page after the Phase 6 merge. |
| Demo accounts listed in README (demo passwords only, never Microsoft 365 passwords) | Done |
| Live URL works; Supabase project active | Done 15 Dec 2026: Phase 6 build is live, sign-in page loads, no runtime errors in the last 24 hours. |
| Regulatory references checked | Done: SQC 1 paragraph 23 and ICAI Code of Ethics 2026 (your decision). Live questionnaires are on version 2. |
| Demo video recorded | **You**: use phase-7-video-run-sheet.md |
| Project uploaded to ICAI's GitHub | **You**: steps below |
| Entra client secret rotated after grading | **You, after results**: steps below |

## Upload the project to ICAI's GitHub

If ICAI gives you a repository link:
1. Go to https://github.com/sivol3578-cmd/Nishpaksh → green **Code** button → **Download ZIP**.
2. Unzip it. It holds the code only. Secrets were never committed, and `.env.local` is not in the repository.
3. Upload the folder the way ICAI asks.
   - If it is a GitHub repository: open it → **Add file** → **Upload files** → drag in the unzipped files → **Commit changes**.
   - If they ask for a link instead, send the repository link and add their reviewer under Settings → Collaborators.

Tell me which way ICAI asks and I can give exact steps.

## After grading: rotate the Entra client secret
1. Go to entra.microsoft.com → **App registrations** → the Nishpaksh app → **Certificates & secrets** → **New client secret** → **Add**. Copy the **Value** straight away; it is shown only once.
2. In Vercel, go to the nishpaksh project → **Settings** → **Environment Variables** → `ENTRA_CLIENT_SECRET` → **Edit**. Paste the new value and save it for Production and Preview.
3. Go to **Deployments** → the latest → **⋯** → **Redeploy**.
4. Back in Entra, delete the old secret.

Keep the Supabase project active until the results are out. On the free plan, Supabase pauses a project after a week with no activity. Signing in once a week keeps it active.
