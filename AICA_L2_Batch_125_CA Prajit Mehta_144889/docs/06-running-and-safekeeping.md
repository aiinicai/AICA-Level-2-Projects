# Paper 06: Running the suite, keys and backups

## 1. What starts when you open the program
The program starts its own private PostgreSQL 16 database, updates its tables, and opens your browser at `http://127.0.0.1:8710/`.
Nothing else needs installing. The first start takes about a minute. Closing the program also stops the database.

On the first start the program makes a **setup code** and opens the sign-up page with it, so nobody has to type it. If that page was closed, choose **Open** from the program's icon near the clock and it opens again. A program started from its source code shows the code in its window instead. It stops anyone else on the network or computer from becoming the first administrator. There is no default password.

**The single EXE** unpacks the program into `%LOCALAPPDATA%\Programs\CA Payroll Suite` on its first run and starts it. A newer EXE unpacks beside the old one and removes the old one. Records are never kept there.

## 2. Where records are kept
At a client's place: `C:\ProgramData\CA Payroll Suite`. From the source folder: `data` inside `ca-payroll-suite`.

| Folder | Contents |
|---|---|
| `database` | All records. PAN, Aadhaar, UAN, ESI, bank, mobile, address and date of birth are encrypted |
| `files` | Documents and photos, encrypted |
| `keys` | The encryption keys and database passwords |
| `licence`, `rules` | Licence and installed rule updates |

Always use the same Windows user. The `keys` folder is closed to other ordinary users.

## 3. The keys folder
- **If `keys` is lost, the encrypted numbers and documents can never be read again, by anyone.**
- Keep a copy of `keys` in a safe place, **separate from the backup of the other folders**. A backup holding both protects nothing.
- If the database exists but the key file is missing, the program stops with a message. It never makes new keys over old data.

**To change the keys:** stop the program, back up everything, then run it once with `--change-keys`:

    "CA Payroll Suite.exe" --change-keys

It re-encrypts every value, Aadhaar number and file. Old keys stay in the key file because older backups need them, so copy the new `keys` folder to your safe place.
If it is interrupted, run it again.

## 4. Backup and restore
**Backup** in the menu (firm administrator) sets a folder. The program then makes one encrypted backup a day while it runs, and reads it back. **Back up now** makes one at once.
Outside the program: `--backup FOLDER` and `--restore FILE`. Steps are in paper 07, sections 5 and 6.

- One file holds the database, documents, licence and rule updates. It is encrypted, and **the `keys` folder is not in it**.
- The program refuses a backup folder that is inside its own records or holds a `keys` folder.
- Restore works only into an empty installation. The whole file is checked before anything is written.
- An automatic test backs up, restores into an empty database, compares the number of rows in every table, opens the protected numbers and checks the change log. The client program is tried the same way.
- **Not tried: a restore on a second computer.**

## 5. Use from other computers
**On your own network, the easy way:** menu, **Phones and network**, **Switch on** (firm administrator). The program opens a second address on port 8711, over HTTPS only, for the addresses of this computer.
- It makes its own certificate, valid for a year, in the `certificate` folder. Browsers warn once because no outside authority signed it. The page shows its fingerprint, to compare.
- The choice is remembered. A new certificate is made when the computer's address changes, and the browsers then warn again.
- Windows asks once to allow the program through the firewall. `PAYROLL_NETWORK_PORT` changes the port.
- Use it only on a network you trust. For daily use by staff, install a proper certificate as below.

**On a server, with your own certificate:**

| Setting | Meaning |
|---|---|
| `PAYROLL_HOST` | The name others type, for example `payroll.yourfirm.in` |
| `PAYROLL_CERTIFICATE`, `PAYROLL_CERTIFICATE_KEY` | HTTPS certificate files. The program refuses to start for others without them |
| `PAYROLL_PORT` | Default 8710 |
| `PAYROLL_LISTEN` | The network address to listen on. Default: all |

A test starts the real program with a made-up certificate and opens it over HTTPS by its name. **NOT TRIED: opening it from a second computer.**

### On a phone
Supervisors and employees use the same address in the phone's browser. **The phone needs one of the two ways above.**
To add an icon: Android Chrome, menu, **Install app**. iPhone Safari, Share, **Add to Home Screen**.
The phone keeps only the program's look and a "No connection" page, never employee details. Nothing can be marked without a connection.

## 6. Using your own PostgreSQL server
Set these three. The owner login must be named `payroll_owner` and may create roles and databases.

    PAYROLL_DATABASE_OWNER_URL       postgresql://payroll_owner:password@server:5432/payroll
    PAYROLL_DATABASE_APP_PASSWORD    a long password, chosen by you
    PAYROLL_DATABASE_VAULT_PASSWORD  a different long password

A test starts the program this way. The server must be PostgreSQL 16 or older, or the backup program cannot read it.

## 7. Before giving the program to a client
- The package has a `Third-party licences` folder, made automatically. Ask a lawyer to check it: nobody has.
- The program has no code-signing certificate, so Windows may warn about an unknown publisher.
