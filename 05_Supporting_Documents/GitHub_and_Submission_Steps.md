# Submission steps – AICA Level 2 Capstone (Batch 116)

**Deadline: 11 December 2026.** This is the batch announcement: 10 days from batch completion. The form link expires after that, and a submission cannot be edited later.

The Google Form asks for: e-mail, name, batch number (116), membership number, phone, registered e-mail, project title, project description, video link and GitHub link, plus the declaration. Ready-to-paste title and description are in `Form_Answers.md`.

## 1. Check the app (15 minutes)

1. Unzip the folder on your laptop.
2. Double-click `04_Executable_Files\CompliDesk_PWA\Run_CompliDesk_PWA.bat`. Python must be installed (it runs only the small local web server). The app opens at http://localhost:8765 with the demo data.
3. Sign the declaration page of the Project Summary Document (optional: print, sign and scan).

## 2. Record the video

Follow `06_Video_Toolkit\How_to_Record.md`: open `Capstone_Video_Recorder.html` in Chrome or Edge, choose the 5-minute presentation video, and read the subtitles aloud while your webcam fills the "Presenter camera" box. Upload the saved video to YouTube as **Unlisted** and copy the link.

## 3. GitHub: upload the project (fork, then pull request)

The ICAI course document names two possible repositories. Confirm on the batch WhatsApp group which one is current:

- `The-Institute-of-CA-of-India/Capstone-Project---AICA-Level-2`
- `aiinicai/AICA-Level-2-Projects`

Steps:

1. Log in to GitHub, open the repository and click **Fork → Create fork**.
2. In your fork, click **Add file → Upload files**. Drag the whole folder `AICA-L2-B116-CA-Shivaraju-KR-CompliDesk-AI` from File Explorer; Chrome keeps the sub-folders.
3. Commit message: `Add AICA L2 B116 - CA Shivaraju K R - CompliDesk AI`, then click **Commit changes**.
4. Click **Contribute → Open pull request → Create pull request**.
   - Title: `Add AICA Level 2 Project - CA Shivaraju K R (Batch 116)`
5. Copy the pull request link for the form. If the form wants the project link instead, use the folder link in your fork.

> GitHub's web upload allows up to 100 files per batch, and up to 25 MB per file. The folder has 63 files, so one batch is enough. The presentation video (about 8 MB) uploads normally. Your recorded video does not go to GitHub; it goes to YouTube or Google Drive.

## 4. Optional, recommended: put the PWA online for your phone (GitHub Pages, free)

This gives a link like `https://<your-github-username>.github.io/complidesk-ai/`. It works on any phone or laptop and can be installed from the browser. GitHub Pages only serves the program files. Client data stays in each device's own browser.

1. On GitHub, click **+ → New repository**. Name it `complidesk-ai`, set it to **Public**, and click **Create repository**.
2. Click **uploading an existing file**. Open `04_Executable_Files\CompliDesk_PWA`, select everything **inside** it (`index.html`, `manifest.webmanifest`, `sw.js`, and the `css`, `js`, `icons` and `tests` folders), drag them in, and click **Commit changes**.
3. Go to **Settings → Pages**. Under *Build and deployment*, set **Source: Deploy from a branch**, **Branch: main**, folder **/(root)**, then **Save**.
4. Wait 1–2 minutes and refresh the Pages screen. It shows *"Your site is live at …"*. Open that link.
5. On the phone:
   - **Android (Chrome):** menu ⋮ → **Install app** / **Add to Home screen**.
   - **iPhone (Safari):** Share → **Add to Home Screen**.

   After the first visit it works offline.
6. You can mention this link in the project description and show it in the video.

## 5. Fill the Google Form before the deadline

Form: `https://forms.gle/cucnBGn34bVHFaxt9`

- Batch number: **116** (numbers only)
- Title and description: copy from `Form_Answers.md`
- Video link: the YouTube unlisted link
- GitHub link: the pull request link, or your fork's folder link
- Tick the declaration and submit. Take a screenshot of the confirmation.

## Final checks

- [ ] The video shows your face and the app, and opens for anyone with the link.
- [ ] The GitHub link opens and shows the folder.
- [ ] No client data is anywhere in the folder; only fictitious demo data is included.
- [ ] Submitted on or before **11 December 2026**.
