## PPM demo v0.3.1 (Windows)

An offline, encrypted family portfolio manager. This is a **demo build**: it opens a demo vault with a made-up family. Please use synthetic data only.

**New in v0.3.1:**
- **Lost your recovery key sheet?** If you still know your PIN, make a new key on **Home → Security**.
- **Choose the idle lock time** (1 to 15 minutes) on **Home → Security**.

**New in v0.3:**
- **Member and Financial-year choice at the top:** every screen follows it. "All members" shows the whole family.
- **New Home:** a dashboard with cards and charts you can click to filter and double-click to open, down to the transactions and the source statement. Home also holds To do, Upcoming (was Calendar), Family members, Backup and Security.
- **Export this page...** on every screen: PDF, Excel, Word, JSON or CSV. Asks for your PIN; never includes passwords.
- **Planning:** goals with the monthly saving needed, an insurance check, missing nominees and documents, and an emergency file (PDF, large print, optional password) for your family.
- **New or replacement PC:** restore a backup straight from the first screen with your recovery key.
- **Installer:** `Install-PPM.ps1` checks every file, installs for your Windows user without admin rights, runs a self-test and adds a Start-menu entry. `Uninstall-PPM.ps1` removes the program and leaves your data.
- Faster with very large histories (tested with 200,000 transactions: the window is ready in under half a second).
- Exchange rates moved to a button on Accounts.

**Download:** `PPM-Windows-v0.3.1-demo.zip` (about 77 MB). Extract it, then run `Install-PPM.ps1` (see README_FIRST.txt inside), or run `ppm\ppm.exe` directly. No Python or internet needed.

**Check the download (optional):**
```powershell
Get-FileHash .\PPM-Windows-v0.3.1-demo.zip -Algorithm SHA256
```
It must match `SHA256SUMS.txt`:
`f0b9cff4caaa7816e98d68ad0e159467d5db941e6710ca8f3bac28bcf27f53b0`

**First run:** Windows may show "Windows protected your PC" because the app isn't code-signed yet. Click **More info → Run anyway**.

**Requirements:** Windows 10 or 11, 64-bit, about 250 MB of disk space.

See **USER_MANUAL.md** in the repository for step-by-step instructions and a walk-through using the sample data.
