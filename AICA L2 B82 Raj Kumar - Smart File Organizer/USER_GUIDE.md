# Standard Operating Procedure (SOP) — Smart File Organizer

> **Who this guide is for:** Anyone using or operating this tool on behalf of the owner.  
> **Safety guarantee:** The tool works **100% offline**. It **never overwrites** files and **never deletes** any file until a human reviews and explicitly confirms it.

---

## Step 1: Open the App (Modern HTML Web UI — Recommended!)
1. Open the folder: `organiser for download files`
2. Launch using **any** option below:
   - **No `.bat` file needed (works even when `.bat` files are blocked):** open Command Prompt / PowerShell in this folder and run:
     ```powershell
     python web_app.py
     ```
     *(Or `python main.py web` — opens the sleek modern HTML dashboard automatically in your browser at `http://127.0.0.1:8765`, 100% offline!)*
   - **Classic Desktop GUI:** double-click **`launch_gui.bat`** (or run `python main.py gui`).
3. You get crisp sidebar tabs for:
   - **Organize & Route**
   - **Search & Collect**
   - **Unmatched Files**
   - **Quarantine Review**
   - **Rules & Settings**
   - **Activity & Stats**

### Privacy Design: Clean Blank Face on Launch
Every time you open the HTML Web Dashboard, **the screen starts completely blank and private**—so no one looking over your shoulder can see which folders, lists, rules, or files you used previously:
- **Source & Target boxes start blank** on open (Python silently keeps all saved folder lists and existing-folder preferences active in memory for smart matching).
- Click **`Show Saved Memory (Hidden)`** *(under Target Folders)* only if you want to inspect, remove (`✕`), or **`Clear Saved List`**.
- Click **`Reveal Saved Rules`** or **`Reveal History`** inside Settings/Activity only when you want to view them.
- Click **`Clear Screen`** (top-right) anytime to wipe visible tables and fields back to blank without deleting backend memory.

---

## Step 2: Pick Folders to Organize
Go to the **Organize & Preview** tab:
1. Under **Source Folders**, click **`+ Add Folder`** and select the messy folder(s) you want to organize (Downloads, Desktop, a client folder, or multiple scattered folders).
   - Click **Remove** or **Clear** if you want to change the list.
2. Under **Target Folders**, you can give a **single folder, multiple paths, or generate a whole list of folders from Excel / text in one click**:
   - Click **`+ Browse`** to add existing target directory path(s).
   - Click **`Create List...`** to open the **one-go multi-folder creator**:
     - Type or paste folder names (one per line or comma-separated, e.g., `Dholka, GST, Audit, Rent Bills`).
     - **OR click `Upload Excel / CSV / TXT...`** to load folder names straight from **Column A** of your Excel (`.xlsx`), `.csv`, or `.txt` file!
     - Click **`Create Folders & Enable Smart Route`** — every folder is physically created inside your Target Path right away, and matching files (exact **or** nearby spelling in filename/content) are routed right into the right folder, further sorted by Financial Year & Date inside it!
   - **Same folder (In-Place Organizing):** If your **Source Folder** and **Target Folder** are the exact same path (e.g., `D:\MyDocs` → `D:\MyDocs`), the tool safely processes loose files sitting directly in `D:\MyDocs` and routes them into their respective subfolders without ever re-moving already-organized files or touching `_Quarantine`/`_Versions_Archive`/`data`.
   - **Target Mode** options:
     - `smart_route` *(recommended with folder lists)* → sends matching files to their named folder; unrelated files go to your default target folder using standard rules.
     - `primary_only` → routes all organized files to the first target folder.
     - `mirror_to_all` → moves to the first target folder **and** mirrors clean copies into every other target folder in your list (with full Undo cleanup).
3. **Folder Structure Steps (Configure in One Go):**
   - Pick your exact nesting order directly from the dropdowns—it shows a **Live Preview** and saves automatically:
     - **Step 1:** `Name (from list)` *(matches your pasted/Excel list, skipped gracefully if unmatched)*
     - **Step 2 (Type 1):** `Financial Year (FY 2026-27)`, `Calendar Year`, `Month`, `Date`, `Document Type`, or `File Extension`
     - **Step 3 (Type 2):** Any second breakdown (e.g., `Document Type (Category)` or `Month`)
     - **Step 4 (Optional):** One extra level if ever needed (e.g., `Date`)
   - Click **`Preset: Name → FY → DocType`** for the instant one-click setup:
     `Target / Dholka / FY 2025-26 / Tax & GST / file.pdf`
4. Keep these checkboxes **ticked** as needed:
   - ☑ **Read document content & classify FY relevance**
   - ☑ **Detect version upgrades & archive older files**
   - ☑ **Prefer already-existing folders in Target (nearby match first)** — automatically detects folders that already exist inside your Target Path and checks them FIRST (exact + fuzzy match) before creating anything new.
   - ☑ **Hold unmatched files & ask me where to put them** — when enabled, any file that does not match an existing or listed folder stays held, and a popup lets you choose:
     - **Single Folder Name** (creates folder & sorts inside it)
     - **Upload Excel List & Re-Match** (creates new folders & re-checks remaining files)
     - **Place Openly in Target Root** (drops files directly at the root so you sort them manually)
     - **Use Standard Rules** or **Leave Untouched**
   - ☐ **Include subfolders (Recursive scan)** — tick only if you want to pull files out of nested subfolders inside your source directory.

---

## Step 3: ALWAYS Preview First (Dry Run)
1. Click **`Preview (Dry Run)`**.
2. **Zero files are moved** during preview—check the table:
   - **`DRY: MOVE`** *(green)* — unique new file, shows exact category, FY, and destination path.
   - **`DRY: UPGRADE`** *(blue)* — newer/edited version of an earlier file (different content); older copy will be safely moved to `_Versions_Archive`.
   - **`DRY: QUARANTINE`** *(amber)* — **exact duplicate** (identical content via SHA-256); will be placed in `_Quarantine` for manual review.
   - **`skip`** *(gray)* — incomplete download (`.crdownload`, `.part`, `.tmp`) or already in place.
3. If everything looks right, move to Step 4.

---

## Step 4: Organize the Files
1. Click **`Organize Now`**.
2. Wait for the bottom status bar to say **`[DONE] Batch ...`**.
3. If any exact duplicates were found, a popup alerts you that they were safely moved to `_Quarantine`.

---

## Step 5: Review Quarantined Duplicates (Do NOT Skip!)
> **Important rule for anyone acting on behalf of the owner:** Never delete duplicates blindly. If unsure, choose **Skip** or **Keep Both Copies** so nothing can be lost.

1. Open the **`Quarantine Review (N)`** tab.
2. Select a row to inspect:
   - **Quarantined Copy** vs **Existing Original**
   - **Category**, **FY**, **Size**, and **Dates/Timestamps**
3. Click **`Open Quarantined File`** and **`Open Original File`** to visually verify if needed.
4. Choose one action and confirm the popup:
   - **`Keep Original & DELETE Duplicate`** — use **only** when you are 100% sure the duplicate is unnecessary.
   - **`Make Duplicate the Original`** — replaces the older/misnamed original with the quarantined copy and deletes the old original.
   - **`Keep Both Copies`** — safest fallback if unsure; moves the quarantined copy cleanly into the target folder with `_1` added to its name.

---

## Step 6: Optional — Continuous Auto-Watch
If the owner wants incoming downloads sorted automatically in the background:
1. Ensure **Source Folder** has `Downloads` listed first.
2. Click **`Start Auto-Watch`** on the **Organize & Preview** tab.
3. The top-right badge turns green: **`● Watcher: Active`**.
4. Leave the app open. Incomplete downloads are ignored until finished.
5. Click **`Stop Auto-Watch`** before closing when done.

---

## Step 7: Teaching New Folder Rules (When Needed)
Go to the **`Categories & Settings`** tab:
1. Under **Custom Keyword → Folder Rules**:
   - Type a filename keyword (e.g., `ClientABC`, `Rent`, `Blog`)
   - Type the target folder name (e.g., `Client ABC`, `Rent Bills`, `Blog Drafts`)
   - Click **`Add Rule`**
2. That rule saves immediately to **`config.json`** and takes highest priority for all future runs.
3. Click **`Save Settings`** after changing FY Start Month (`4` = Indian Apr–Mar, `1` = Calendar Jan–Dec) or Date Folder Depth.

---

## Step 8: Undo a Mistake (Emergency Rollback)
If a batch moved files somewhere you did not expect:
1. Go to the **Organize & Preview** tab.
2. Click **`Undo Last Batch`** and confirm **`Yes`**.
3. Every file moved or quarantined in that batch returns immediately to its original folder.

---

## Step 9: Search & Snatch Specific Files (e.g., "Dholka")
Use the **`Search & Collect`** tab when a folder has hundreds or thousands of files and you want to pull out everything related to one client, town, or topic:
1. Type a keyword (e.g., **`Dholka`**).
2. Keep checked: **Filename**, **Inside Document Content**, and **Nearby / Fuzzy Match** (catches spellings like `Dholaka` even inside `.pdf`/`.docx`/`.txt`/`.csv` documents).
3. Optional filters: **Extensions** (`.pdf,.docx`), **FY Filter** (`FY 2025-26`), or **From / To Date** (`YYYY-MM-DD`).
4. Click **`Search Folders`**. Double-click any result to open and inspect it.
5. Under **Snatch / Collect Matches**, choose your **Destination Path** and tick whichever parameters you want:
   - **Keyword Folder** (`Dholka/`)
   - **Financial Year** (`FY 2025-26/`)
   - **Category** (`Tax & GST/`)
   - **Date Depth** (`none` / `month` / `month_day` / `day_only`)
   - **Timestamp Prefix** (`2026-12-19_143000_file.pdf`)
   - **Copy Only** *(leaves originals untouched)* vs Move *(reversible with `Undo Last Batch`)*
6. Click **`Preview Collect (Dry Run)`** first, then **`Collect Selected / All Matches`**.

---

## Step 10: Quick Handover Checklist
| Situation | What to Click |
| :--- | :--- |
| First time running on a messy folder | `Preview (Dry Run)` → check table → `Organize Now` |
| Duplicate popup appears | Open `Quarantine Review` → inspect → confirm (or choose `Keep Both Copies`) |
| Unsure about a file's duplicate status | Leave it in `_Quarantine` for the owner to review later |
| Accidentally organized the wrong folder | Click `Undo Last Batch` right away |
| Check what happened earlier today | Open `Activity & Stats` tab → review SQLite Audit Trail |

---

## Safety Folders Created Inside Target Directory
- **`_Quarantine/`** — exact duplicates waiting for human review (never auto-deleted)
- **`_Versions_Archive/`** — older versions safely preserved when newer upgrades arrive
- **`data/organizer.db`** — local SQLite index, review queue & undo history (do **not** delete)
- **`data/organizer.log`** — local diagnostic log file
