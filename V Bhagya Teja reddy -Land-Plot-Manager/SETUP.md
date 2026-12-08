# Setup Guide – Land & Plot Manager

Time needed: about 15 minutes. Use a **dedicated Gmail account** for the venture, and a Chrome profile signed in to only that account.

## Step 1: Create the Apps Script project
- Go to <https://script.google.com> → **New project**, and rename it `Land & Plot Manager`.
- (Alternative: create a Google Sheet → **Extensions → Apps Script**. That Sheet then becomes the database.)

## Step 2: Add the code
1. Open `Code.gs`, delete the default `myFunction`, and paste the full contents of **Code.gs**.
2. **Files → + → HTML**, name it exactly **`index`** (lowercase; Apps Script adds `.html`), and paste the full contents of **index.html**.
3. *(Optional)* **Project Settings → Time zone → (GMT+05:30) India Standard Time.**
4. Press **Ctrl + S** to save.

## Step 3: Run setup once
1. Select **`setup`** in the function dropdown → **Run**.
2. **Review permissions** → choose the account → **Advanced → Go to … (unsafe) → Allow**. This warning is normal for your own scripts.
3. The **Execution log** shows the owner email, the database Sheet link and the documents folder link.
   - Sheet created: *Land Plot Manager - DATABASE* (tabs: Settings, Lands, Plots, Sales, Receipts, Expenses, Transfers, Documents, Log)
   - Folder created: *Land Plot Manager - Documents*

## Step 4: Deploy as a web app
**Deploy → New deployment → gear icon → Web app**
- **Execute as:** User accessing the web app
- **Who has access:** Anyone with Google account
- **Deploy**, then copy the URL ending in `/exec`.

Open the URL and allow permissions once more (every user authorises for themselves). The header should show **★ Admin**.

## Step 5: First-time settings
- **Settings:** business name, partners (any number), bank accounts in the format `Account name | Partner name or Joint`, thresholds → **Save settings**.
- **Settings → Users & access:** add each partner's Gmail as **Viewer** (or Editor) → **Save users & update sharing**. Each person opens the same `/exec` link with their own Gmail.

## Step 6: Daily use
Lands (with share %) → Expenses (land cost) → Plots (bulk add) → Sales → Receipts → Documents. Dashboard, Partners & Settlement and Reports update automatically.

## Updating the code later
**Deploy → Manage deployments → pencil icon → Version: New version → Deploy.** The URL stays the same. Saving the code alone does not update the live web app.

## Troubleshooting
| Message | Fix |
|---|---|
| No HTML file named index was found | Rename the HTML file to exactly `index` |
| Database not set up – run setup | Run `setup` from the editor (Step 3) |
| ACCESS_DENIED … Execute as | Redeploy with *Execute as: User accessing the web app* |
| No access (for a partner) | Add their exact Gmail under Users & access and save |
| You do not have access to the database Sheet | Click **Save users & update sharing** again; the email must be a Google account |
| Red "DEMO MODE" bar | The file was opened directly, not via the `/exec` URL. Demo mode is intended for previewing |
| Blank page | Apps Script editor → **Executions** shows the actual error |
