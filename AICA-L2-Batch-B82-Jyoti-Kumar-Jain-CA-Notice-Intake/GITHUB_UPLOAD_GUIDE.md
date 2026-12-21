# How to upload this project to GitHub (ICAI AICA Level 2 submission)

ICAI collects capstone projects in one shared repository. You do **not** upload there directly. You make
your own copy (**fork**), put your project folder in it, and send a **Pull Request (PR)** asking ICAI to add it.

* Repository named in the Google Form: <https://github.com/The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2>
* ICAI's upload manual names `aiinicai/AICA-Level-2-Projects`. Use the repository **named in your Google
  Form**; the steps are the same for both.
* Deadline: within **10 days of batch completion** (the form link expires after that).

---

## Step 0. Before you upload: checklist

- [ ] Rename the project folder to the ICAI style, e.g. **`AICA-L2-Batch-<BatchNo>-Jyoti-Kumar-Jain-CA-Notice-Intake`**
      (other participants use `AICA-L2-Batch-B121-Name`).
- [ ] Delete these if they exist inside the folder (they are large or private, and `.gitignore` skips them
      only when you use Git): `.venv_build`, `.venv`, `build`, `dist`, `CA_Notice_Data`, any `*.sqlite3`.
- [ ] No real client data, no Gmail App Password, no API key, no database password. (This package has none:
      the sample data is fictional and every secret is entered inside the app at run time.)
- [ ] `README.md` opens with the project title and your name.
- [ ] Record the demo video and upload it to YouTube as **Unlisted** (or Google Drive, "Anyone with the link").

The folder has about 230 files. The GitHub website accepts **at most 100 files per upload**, so
**Method 1 (GitHub Desktop)** is the easiest. Method 2 is the command line. Method 3 is website-only.

---

## Step 1. Create a GitHub account and fork the ICAI repository (all methods)

1. Sign up / sign in at <https://github.com> (use your registered e-mail). Turn on two-factor login when GitHub asks.
2. Open the ICAI repository link above.
3. Click **Fork** (top right) → keep the name → **Create fork**.
   You now have `https://github.com/<your-username>/Capstone-Project---AICA-Level-2`.

> Never type your GitHub password into any script or file. GitHub Desktop and Git sign in through the browser.

---

## Method 1 (recommended). GitHub Desktop – no commands, no file limit

1. Install **GitHub Desktop** from <https://desktop.github.com> and sign in (it opens the browser to authorise).
2. **File → Clone repository → GitHub.com tab** → choose `<your-username>/Capstone-Project---AICA-Level-2`
   → choose a local path, e.g. `D:\GitHub` → **Clone**.
   (The ICAI repository contains other participants' videos, so the download may take a while.)
3. In File Explorer, **copy your whole project folder** into `D:\GitHub\Capstone-Project---AICA-Level-2\`.
4. Back in GitHub Desktop the files appear under **Changes**. Check that no `CA_Notice_Data`, `dist`,
   `.venv_build` or `.sqlite3` files are listed.
5. Bottom left, **Summary**: `Add Jyoti Kumar Jain - CA Office Notice Intake capstone project` → **Commit to main**.
6. Click **Push origin** (top bar).
7. Go to Step 2 (Pull Request).

## Method 2. Git command line

Install Git for Windows from <https://git-scm.com> (default options). Then in PowerShell:

```powershell
cd D:\GitHub
# download only the folder list, not everyone's videos
git clone --filter=blob:none --sparse https://github.com/<your-username>/Capstone-Project---AICA-Level-2.git
cd Capstone-Project---AICA-Level-2

git sparse-checkout add "AICA-L2-Batch-<BatchNo>-Jyoti-Kumar-Jain-CA-Notice-Intake"

# copy your project folder in (change the source path and folder name)
robocopy "D:\CA_Office_Notice_Intake\GitHub_Capstone\CA_Notice_Intake_Capstone" `
         ".\AICA-L2-Batch-<BatchNo>-Jyoti-Kumar-Jain-CA-Notice-Intake" /E /XD .venv .venv_build build dist CA_Notice_Data __pycache__

git add "AICA-L2-Batch-<BatchNo>-Jyoti-Kumar-Jain-CA-Notice-Intake"
git status                       # check the list: no data, no secrets
git commit -m "Add Jyoti Kumar Jain - CA Office Notice Intake capstone project"
git push
```

The first `git push` opens a browser window to sign in to GitHub (Git Credential Manager). Approve it there.
Then go to Step 2.

## Method 3. Website only (no software)

1. Open your fork on github.com → **Add file → Upload files**.
2. Drag the **project folder itself** (not its contents) from File Explorer onto the page; Chrome and Edge
   keep the sub-folders. If GitHub refuses because there are more than 100 files, upload in parts:
   * first upload the top-level files (README.md, guides, CLAUDE.md, requirements.txt, manage.py ...) into a
     new folder by typing `AICA-L2-Batch-<BatchNo>-Jyoti-Kumar-Jain-CA-Notice-Intake/` in the path box;
   * then open that folder on GitHub and use **Add file → Upload files** again for `apps`, then `templates`
     and `static`, then the remaining folders (`docs`, `prompts`, `exe_build`, `sample_data`, `tests`,
     `scripts`, `ca_notice`).
3. After each upload, write the commit message `Add <Your Name> - <Project Name> project folder`, keep
   **Commit directly to the main branch**, click **Commit changes**.

*(Shortcut if the batches are too tedious: zip the folder and upload the single `.zip` together with
`README.md`. Reviewers can still read the README, but the code is not browsable online, so Methods 1–2 are better.)*

---

## Step 2. Open the Pull Request

1. Open your fork on github.com. A yellow bar says *"This branch is 1 commit ahead"*. Click
   **Contribute → Open pull request**.
2. Check: **base repository** = `The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2`, base `main`;
   **head repository** = your fork, `main`.
3. Title: `AICA L2 Batch <BatchNo> - Jyoti Kumar Jain - CA Office Notice Intake and Task Dashboard`
4. Description: paste the short description from `SUBMISSION_FORM_ANSWERS.md`.
5. Click **Create pull request**. ICAI reviews and merges it; your folder then appears in their repository.

## Step 3. Fill in the Google Form

* **GitHub link** – give the link to your folder. Before the merge use your fork:
  `https://github.com/<your-username>/Capstone-Project---AICA-Level-2/tree/main/<your-folder-name>`
  (after the merge the same path under `The-Institute-of-CA-of-India` also works). You may also paste the PR link.
* **Video link** – YouTube *Unlisted* link (check it opens in a private/incognito window).
* Title, description and the other answers – see `SUBMISSION_FORM_ANSWERS.md`.
* Tick the declaration and submit. A copy of your answers comes by e-mail.

## If you change something later

Edit the files in your local copy, commit and push again (Method 1/2), or upload the changed file on the
website (Method 3). An open PR picks up new commits automatically.
