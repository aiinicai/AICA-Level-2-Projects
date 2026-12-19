# DocVault AI – Demonstration Video: Recording Guide and Script

**Target length:** 6 min 30 s (ICAI asks for 5–7 minutes) · **Presenter:** CA Saurabh Subhash Desai (on camera)

This guide is for the participant to record their own video. It is a script and a set of instructions, not a
recording. Every on-screen step below is a real action in the application.

---

## Part A – Which app to record with

**Recommended: OBS Studio**, free and open source, from https://obsproject.com. It records your screen and your
webcam together in one video, with your face in a corner. That is exactly what the ICAI form needs. It works offline
and has no time limit or watermark.

Alternatives:

| App | Verdict |
|---|---|
| Zoom or Microsoft Teams (start a meeting alone, share screen, record locally) | Easy and acceptable. The webcam appears as a thumbnail, with lower video quality. |
| Microsoft Clipchamp (Microsoft Store, "Screen and camera" recorder) | Simple. Check the time limit of your version (often 30 min, which is fine). It runs inside a browser window. |
| Xbox Game Bar (Win + G) | **Not suitable.** It records only one app window, without the webcam and without Explorer or dialogs. |
| Loom and other cloud recorders | Avoid. They upload to a cloud service by default, which conflicts with the project's local-only message. |

### OBS Studio set-up (about 10 minutes, once)

1. Install OBS Studio and open it. If the Auto-Configuration Wizard appears, choose **Optimise just for recording**.
2. **Settings → Video:** Base and Output resolution = your screen resolution (this laptop is **1600 × 900**; use
   1920 × 1080 if your screen is Full HD). Common FPS = **30**.
3. **Settings → Output:** Recording Quality = *High Quality, Medium File Size*. Recording Format = **mp4**, or
   *mkv* followed by **File → Remux Recordings** to mp4 afterwards; mkv survives a crash. Note the Recording Path.
4. **Settings → Audio:** Mic/Auxiliary Audio = your microphone. Set Desktop Audio to *Disabled*, so notification
   sounds are not recorded.
5. In the **Sources** box, click **+**:
   * **Display Capture** → choose your main monitor.
   * **Video Capture Device** → choose your webcam. Drag its corners to make it about 240 × 180 and place it in the
     **bottom-left corner**. That covers the empty lower part of DocVault's sidebar, not the content.
   * Make sure the webcam source is **above** Display Capture in the list, so it stays on top.
6. Optional: right-click the webcam source → **Filters → Crop/Pad** to trim the edges, or **Transform → Edit
   Transform** to position it precisely.
7. Do a 20-second test recording. Check your voice level (the mic meter should peak in the yellow, not the red) and
   that your face is visible and well lit.

**Recording controls:** **Start Recording** and **Stop Recording** buttons in OBS. You can set hotkeys in
**Settings → Hotkeys**, for example Ctrl + Shift + R, so OBS doesn't need to be on screen. Hide the OBS window
behind DocVault while recording, because OBS records the screen, not its own window.

---

## Part B – Preparation checklist (before pressing Record)

**Privacy**
- [ ] Close e-mail, WhatsApp, browsers and any window showing real client files.
- [ ] Turn on **Focus assist → Alarms only** (Windows Settings → System → Focus assist) to block pop-ups.
- [ ] Optional: Taskbar settings → *Automatically hide the taskbar*.

**Clean demo session**
- [ ] Double-click **`scripts\start_demo_session.bat`**. Answer **Y** if it asks to delete the previous demo
      session. DocVault then starts with an empty data folder, `D:\DocVaultDemo`, so none of your real audits or
      folders appear.
- [ ] Wait for the main window to appear. The first start trains the baseline model, which takes a few seconds.
      **Maximise** the window.
- [ ] Check the header pills read **OCR available · Classifier v1 · Monitoring stopped · Offline / local**.
- [ ] Optional: keep `docs/SYSTEM_ARCHITECTURE.md` open in a viewer that renders Mermaid (GitHub, VS Code with a
      Mermaid preview), or open `docs/PROJECT_SUMMARY.pdf` on the Architecture page, for scene 4.

**Rehearse once.** Run the whole flow below without recording. Then close DocVault (tray icon → **Exit**, then
**Exit Without Backup**), run `start_demo_session.bat` again, answer **Y**, and record for real. Rehearsal makes
the timing comfortable.

**Delivery tips**
- Look at the webcam during the introduction and conclusion, and at the screen while demonstrating.
- Move the mouse slowly and pause for about a second after each click so viewers can follow.
- Read the "Say" text naturally. You don't need to memorise it, and small changes in wording are fine.
- If you make a mistake, pause for 3 seconds and repeat the sentence; you can cut it later in Clipchamp or the
  Windows Photos editor. Or simply carry on, since small slips are normal.

---

## Part C – Script and shot list

Times are cumulative targets. **Say** is the narration. **Do** is what to click.

### Scene 1 – Introduction (0:00–0:25)
**Show:** DocVault Dashboard (empty) with your webcam in the corner.

**Say:**
> "Good day. I am CA Saurabh Subhash Desai, from AICA Level 2. This is my
> individual capstone project: **DocVault AI – an Intelligent Document Audit, Organisation and Continuous Monitoring
> System**."

### Scene 2 – Problem statement (0:25–1:00)
**Do:** Stay on the Dashboard and point to the sidebar.

**Say:**
> "In every CA office, client folders grow into thousands of files: returns, notices, certificates, invoices, bank
> statements and scans. Names are inconsistent, copies sit in Downloads, scanned papers are not searchable, and
> nobody knows what changed last week. AI could help, but client documents are confidential, so we can't upload
> them to cloud AI tools.
>
> DocVault solves this **entirely offline**, following four steps: **Audit, Correct, Continuously Control and
> Learn**."

### Scene 3 – Architecture in one breath (1:00–1:25)
**Do:** Point to the header pills: *OCR available, Classifier v1, Offline / local*. Optionally switch for a few
seconds to the architecture diagram.

**Say:**
> "It is a Python desktop application with a PySide6 interface, a local SQLite database with full-text search, a
> scikit-learn classifier and Tesseract OCR, all running on this computer. There is no API key, no cloud and no
> internet requirement. Long tasks run in the background with progress and cancel."

### Scene 4 – Demonstration data (1:25–1:45)
**Do:** Click **Demonstration Mode…** → **Generate / Reset Sample Data**. Wait for the green status line, then
click **Go to Audit**.

**Say:**
> "For this demo I use 35 synthetic documents for four fictional clients. Each one is watermarked
> *Sample – Educational Purpose Only*, and they sit in a sandbox folder. No real client data is used."

### Scene 5 – Audit (1:45–2:50)
**Do:**
1. The source folder is already filled in. Point to the blue **Audit Mode is read-only** banner.
2. Click **Start Audit**. The progress bar runs for about one second.
3. In **Audit findings**, scroll slowly. Use the **Finding** filter to show *Exact duplicate*, then *Corrupt*, then
   back to *All*.
4. Click **Document Register** in the sidebar and select **scan0001.png**. The details panel shows the category
   *Tax invoice*, client *Sahyadri Agro Traders LLP*, FY *2024-25* and a masked GSTIN.

**Say:**
> "Audit Mode is strictly read-only: nothing in the source is renamed, moved or deleted. Every file is hashed with
> SHA-256, its text is extracted, and it is classified.
>
> In about a second we have 35 files, 3 exact duplicates found by content, not by name, and 28 findings: a corrupt
> PDF, a password-protected file, an empty file, an unsupported Tally file, an invoice dated outside its financial
> year, and a document missing from the client's expected-document checklist.
>
> This one is a scanned image. Local OCR read it, identified the client and the financial year, and classified it
> as a tax invoice. Identifiers like the GSTIN are masked on screen."

### Scene 6 – Organisation (2:50–3:55)
**Do:**
1. Click **Organise**. The source and destination are already filled in. Point to **Hierarchy: Option A – Client /
   Financial Year / Document Type**, the naming template, and **Copy Mode**.
2. Click **Generate Preview**. Scroll down to show a few rows, including one with **UNKNOWN_CLIENT** or
   **REVIEW_REQUIRED**.
3. Click **Approve & Execute…**, read the confirmation briefly, and click **Approve and execute**. Wait for the
   result.
4. Optional: right-click a completed row → **Open destination location** to show the neat folders in Explorer for
   three seconds, then return.

**Say:**
> "Organisation always starts with a preview. Nothing is written until I approve. The structure is Client, then
> Financial Year, then Document Type, with consistent file names.
>
> Where information is missing, DocVault writes *REVIEW_REQUIRED* or *UNKNOWN_CLIENT*. It never invents a client
> or a year.
>
> I approve. Copy Mode is the default, so the originals stay untouched. Each copy is verified by hash before it is
> finalised, existing files are never overwritten, and the whole plan can be undone."

### Scene 7 – Continuous monitoring (3:55–5:00)
**Do:**
1. Click **Continuous Monitor**. Point to the yellow disclosure banner.
2. Click **Register Folder…** → **Browse…** → select `D:\DocVaultDemo\samples\DemoRepository`. Display name: *Demo
   repository*. Leave mode as *Audit-only monitoring*. Click **OK**.
3. Click **Start Monitoring**. The status shows *Running* and the register shows *Integrity baseline established*.
4. Click **Dashboard → Demonstration Mode… → Simulate File Changes**, then **Close**.
5. Return to **Continuous Monitor**. Within a few seconds the live register shows **Modified file**, **New file**
   and **Renamed file**.
6. Open the **Modification alerts** tab, select the alert, right-click → **Acknowledge selected…**, type *Reviewed
   – expected client update*, and click **OK**.

**Say:**
> "Now continuous control. I register the folder. DocVault records a baseline of every file's hash.
>
> I'll simulate three changes: a bank statement is edited, a new invoice arrives, and a letter is renamed.
>
> All three are detected within seconds. The modified file keeps its previous hash in its version history, the
> renamed file keeps its identity, and the new invoice is classified automatically.
>
> Two honest points, which the banner also states. Monitoring works only while DocVault is running, including
> minimised to the tray; changes made while it is closed are found by reconciliation at the next start. And a
> detected change is an observation, not proof that someone acted wrongly. I review and acknowledge it with a
> note."

### Scene 8 – Local AI and learning (5:00–5:40)
**Do:**
1. Click **Document Register**, right-click **misc document final (1).docx** → **Correct classification…** →
   choose **Correspondence** → OK.
2. Click **Learning Centre** → **Train Candidate Model**. Wait a few seconds, then click the new **v2** row to show
   its evaluation panel. Don't activate it.

**Say:**
> "Classification combines clear rules with a local machine-learning model. Low-confidence results go to a review
> queue. When I correct one, the correction becomes a training example, but the model does not change on its own.
>
> I retrain manually. The candidate model is tested against the current model on the same data, and it becomes
> active only if I approve. I can always roll back. The scores are not calibrated probabilities, and since the
> baseline was trained on synthetic data, real-world accuracy still has to be measured."

### Scene 9 – Security, reports and backup (5:40–6:10)
**Do:**
1. Click **Reports** → select **Audit Summary** → **Export PDF** → double-click the file in the recent list to
   open it for three seconds, then close it.
2. Click **Backup and Restore** → enter a password twice (for example `Demo-Backup-2024`) → **Create Backup Now**.
3. Click **Settings** → **Verify Activity-Log Chain** → show the OK message.

**Say:**
> "Professional PDF, Excel and CSV reports come with their limitations stated, and spreadsheet exports are
> protected against formula injection. Backups are encrypted with AES-256 using my password. The activity log is
> hash-chained, so later tampering can be detected. It is tamper-evident, not tamper-proof."

### Scene 10 – Learning outcomes and conclusion (6:10–6:35)
**Do:** Return to the **Dashboard**, which now shows real figures and charts. Look at the camera.

**Say:**
> "This project applied what AICA Level 2 teaches: prompt engineering and AI-assisted development, Python
> automation, OCR, machine learning with human oversight, data extraction, database design and cybersecurity
> controls.
>
> Its limits are that monitoring needs the app running, the database is not encrypted at rest, and classification
> accuracy on real documents is still to be measured.
>
> DocVault AI shows how a Chartered Accountant can audit, correct, continuously control and learn from a document
> repository, without a single document leaving the office. Thank you."

**Stop recording.**

---

## Part D – After recording

1. Watch the whole video once. Check your voice, your face, and that no real data or notification appeared.
2. If needed, trim the start and end (Clipchamp or the Windows Photos video editor). Keep it between 5 and 7
   minutes.
3. Upload it where ICAI specifies (for example YouTube as **Unlisted**, or Google Drive with "Anyone with the link
   can view"), and paste the link into `docs/ICAI_SUBMISSION_FORM.txt` under *Demonstration Video URL*.
4. To close DocVault: right-click the tray icon → **Exit**. With monitoring on, closing the window only minimises it
   to the tray.

## Part E – If something goes wrong

| Problem | Fix |
|---|---|
| Header shows *OCR unavailable* | Tesseract is not installed or not detected. Settings → Offline OCR → **Re-detect OCR**, or skip the scan0001 example. |
| Windows SmartScreen warning on first launch | **More info → Run anyway**. The EXE is not code-signed. |
| Monitoring events don't appear | Wait 5 seconds and check status *Running*, or click **Run Reconciliation**. It finds the same changes. |
| You want to restart cleanly | Tray icon → **Exit**, run `scripts\start_demo_session.bat` again, and answer **Y**. |
| An error dialog appears | It is recorded in the Exception Centre. Pause the recording, restart a clean session and continue from that scene. |

## Part F – Cue card (print or keep on a second screen)

| Time | Scene | Key clicks |
|---|---|---|
| 0:00 | Intro | Face, name, membership, title |
| 0:25 | Problem | Dashboard, sidebar |
| 1:00 | Architecture | Header pills |
| 1:25 | Demo data | Demonstration Mode… → Generate / Reset → Go to Audit |
| 1:45 | Audit | Start Audit → filter findings → Register → scan0001.png |
| 2:50 | Organise | Generate Preview → UNKNOWN_CLIENT row → Approve & Execute… |
| 3:55 | Monitor | Register Folder… → Start Monitoring → Simulate File Changes → alerts → Acknowledge |
| 5:00 | Learning | Correct classification… → Learning Centre → Train Candidate Model → v2 |
| 5:40 | Security | Export PDF → Create Backup Now → Verify Activity-Log Chain |
| 6:10 | Close | Dashboard → camera → "Thank you" |
