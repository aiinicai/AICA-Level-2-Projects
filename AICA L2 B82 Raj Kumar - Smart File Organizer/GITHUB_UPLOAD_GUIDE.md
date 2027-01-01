# Step-by-Step Guide: Upload This Project to GitHub

> **Already prepared for you:** A `.gitignore` file has been created so large/private files (`dist/SmartFileOrganizer.exe`, `build/`, `data/organizer.db`, `__pycache__/`) are automatically excluded from Git.

---

## Option A — Using Command Prompt / PowerShell (6 Short Steps)

### Step 1: Open the project folder in Terminal
1. Open File Explorer to:
   `D:\ICAI LEVEL-2\Antigravity Projects\organiser for download files`
2. Click the **address bar** at the top, type **`cmd`**, and press **Enter**.

### Step 2: Start Git
Type and press Enter:
```cmd
git init
```

### Step 3: Stage your project files
Type and press Enter:
```cmd
git add .
```

### Step 4: Save your first commit
Type and press Enter:
```cmd
git commit -m "Initial commit: Smart File Organizer"
```

### Step 5: Connect to your GitHub repository
1. In Chrome, open your **empty GitHub repository**.
2. Copy the **HTTPS URL** shown on screen (example: `https://github.com/YOUR-NAME/YOUR-REPO.git`).
3. Back in Terminal, type (replace the URL with yours) and press Enter:
```cmd
git remote add origin https://github.com/YOUR-NAME/YOUR-REPO.git
```

### Step 6: Upload (Push) to GitHub
Type these two lines one at a time:
```cmd
git branch -M main
git push -u origin main
```
*(If a browser sign-in popup appears, sign in with your GitHub account once.)*

---

## Option B — Easiest No-Command Way (Using Chrome Browser Only)
1. Open your repository on **GitHub** in Chrome.
2. Click **`Add file`** → **`Upload files`**.
3. Drag and drop the source folders (`core`, `modules`, `storage`, `ui`, `tests`) and files (`main.py`, `web_app.py`, `app_gui.py`, `README.md`, `USER_GUIDE.md`, `config.json`, `requirements.txt`, `.gitignore`).
   - *Skip `dist/`, `build/`, and `data/` (upload `dist/SmartFileOrganizer.exe` under **Releases** instead!).*
4. Scroll down and click **`Commit changes`**.

---

## Tip: Sharing `SmartFileOrganizer.exe` on GitHub
Because `SmartFileOrganizer.exe` is **39.76 MB**, do not commit it directly to Git. Instead:
1. Open your GitHub repo in Chrome → click **`Releases`** (right side) → **`Create a new release`**.
2. Tag version: `v1.0.0`, Title: `Smart File Organizer v1.0.0`.
3. Drag **`dist\SmartFileOrganizer.exe`** into the **Attach binaries** box.
4. Click **`Publish release`**. Anyone can now download the `.exe` cleanly from your repo!
