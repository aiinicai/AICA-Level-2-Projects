# Uploading RiskPulse to GitHub: step by step

**Size check (measured):** 50 files, 5.9 MB, largest file 5.0 MB (the optional sample HTML), no spaces or special characters in any name. That is far under GitHub's limits (25 MB per file in the browser, 100 files per browser upload, 100 MB per file in git).

## Why some participants find it hard and some easy
Hard cases usually come from: a single file over 25 MB (exe, zip, video); more than 100 files in one browser upload; uploading a **zip** instead of a folder (GitHub then shows one zip and no README); not knowing the fork-then-pull-request workflow; or opening the very large shared repository (hundreds of entries), which loads slowly. Our project avoids the first four. The last one just takes patience.

## Route A: browser upload (recommended; nothing to install)
1. **Prepare.** In your project folder run `python prepare_for_github.py --name AICA-L2-Batch-<your batch>-<Your-Name>-RiskPulse`. It makes a clean copy next to the project (no `__pycache__`), checks the limits, and prints PASS. Use `--lite` to leave out the 5 MB HTML if you want an even lighter upload.
2. **Unzip first.** If you are working from the zip, extract it. Never upload the zip itself.
3. **Fork.** Sign in to GitHub. Open the target repository named in your batch instructions or the Google Form (the guide names `The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2` and `aiinicai/AICA-Level-2-Projects`; use the one you were told). Click **Fork → Create fork**, keeping the defaults.
4. **Upload.** In *your* fork: **Add file → Upload files**. In File Explorer, drag the **prepared folder itself** (not the files inside it) onto the page, using Chrome or Edge. Wait until the whole list appears (50 files, including the `pwa` pocket-app folder). If GitHub complains about the count, upload in two batches.
5. **Commit.** Message: `Add <Your Name> - RiskPulse capstone project`. Leave "Commit directly to the main branch" selected (it is your fork, so it is safe). Click **Commit changes**.
6. **Pull request.** Click **Contribute → Open pull request**. Check the direction: *base repository* = the ICAI repository (base: main); *head repository* = your fork (compare: main). Give it a clear title and a two-line description. Click **Create pull request**.
7. **Check.** Open your folder inside your fork: the README should display, with the problem statement and the tables. Copy that folder's link and your pull-request link for the Google Form.
8. **Your fork must stay public.** ICAI merges the pull request later; you do not do that yourself.

## Route B: if the browser upload misbehaves
Open your fork's page and press the **`.`** key (a full stop). GitHub opens a browser-based editor (github.dev) without installing anything. Drag the prepared folder into its file list, open the **Source Control** icon, type the commit message, and commit. This usually works when the plain uploader fails. Then open the pull request as in step 6.
**Avoid cloning the shared repository to your laptop.** It is very large (it holds many participants' big files and archives), so cloning would take a long time. If you use git commands, do not use `--no-checkout` or sparse tricks; they can produce a commit that deletes other people's files.

## After uploading: what to check
* The folder name follows the others' pattern (batch number and your name).
* `README.md` shows on the folder page; `docs/` and `riskpulse/` are present.
* The Excel workbook `demo_data/northgate_dummy_data.xlsx` is present (the project needs it).
* No real data anywhere. Everything is fictional.
* The video link goes in the **Google Form**, not in GitHub.

## The pocket app is part of your upload (and can also be published)
The `pwa` folder travels with the project, so reviewers can run it. To also publish it as a live web app, follow the GitHub Pages steps in `docs/POCKET_APP.md` in a **separate personal repository** (never in the ICAI repository), with fictional data only.

## What I could and could not test
I measured sizes, file counts, names and paths and tested the preparation script. I cannot sign in to GitHub from here, so I have not tested a real fork or upload, and I cannot confirm whether ICAI needs the pull request merged before marking.
