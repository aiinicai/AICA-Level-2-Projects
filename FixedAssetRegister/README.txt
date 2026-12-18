FIXED ASSET REGISTER - office LAN edition

INSTALL (only on the main computer, which holds the data)
1. Extract the zip to a normal folder, for example D:\FixedAssetRegister
   (not inside Program Files, and not inside a Google Drive / OneDrive synced folder).
2. Double-click INSTALL.bat. If Windows says "protected your PC", click More info > Run anyway.
   Python (if missing) and the libraries are downloaded automatically.
3. Click Yes on the firewall prompt.
4. Chrome opens. Create the admin user name and password.

DAILY USE
- Desktop icon "Fixed Asset Register" starts it. No command window stays open.
- To stop the server: Start menu > Stop Fixed Asset Register.

OTHER COMPUTERS (LAN / Wi-Fi)
- Nothing to install. Open Chrome and type the address shown under the title on the
  Clients page, for example http://192.168.1.10:8765
- The main computer must be on and the server running.
- Its Wi-Fi/LAN network must be marked "Private" in Windows network settings.
- If the address changes after a router restart, ask your network person to fix the
  main computer's IP address.
- Use this on your own office network only. Do not forward the port to the internet;
  the connection is not encrypted.

USERS
- Clients page > Users. Admin: everything. Staff: add and edit. View only: read and print.

MOVING DATA FROM THE OLD HTML REGISTER
- Open the old HTML, open the client, click "Save client file" (.json).
- Here: Clients page > Import client file.

PURCHASE INVOICES
- Open an asset > "Purchase invoice & documents" > choose the type and the file.
- The register shows View or Missing against each asset. Filter "Purchase invoice not attached"
  lists what is pending. The yearly report has an optional "Purchase invoice index".

DATA AND BACKUP
- Everything is in the "data" folder on the main computer:
    data\far.db          client records and users
    data\attachments\    invoices and other documents
    data\backups\        automatic daily copy of far.db (last 30 days)
- The daily copy is on the same disk and does not include attachments. Once a week use
  "Download backup" (admin) and keep the zip on another disk.
- To restore a backup zip: stop the server, delete far.db-wal and far.db-shm if present,
  then copy far.db and the attachments folder from the zip into "data".
- Updating to a newer version: replace the program files, keep the "data" folder.

CHANGING THE PORT
- Edit config.json, then run INSTALL.bat again (it updates the firewall rule).

FORGOT THE ADMIN PASSWORD
- Stop the server, open a Command Prompt in this folder and run:
    .venv\Scripts\python.exe reset_password.py
