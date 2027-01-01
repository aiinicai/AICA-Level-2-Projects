# Paper 07: Windows Server and Docker

**What was tried:** the program over HTTPS on this computer with a made-up certificate, the backup and restore commands, and the client program on Windows 11.
**What was not tried:** a real Windows Server, a second computer, a bought certificate, the scheduled tasks below, and Docker (it is not installed here).

## 1. Choose the way

| Way | When |
|---|---|
| Client program on one computer | One person or one office computer. Nothing to set up. See `READ ME FIRST.txt` in the package |
| Client program on a Windows Server | Several users, supervisors on phones. Sections 2 to 6 |
| Docker on Linux | Your own server with an IT person. Section 7 |

## 2. Install on a Windows Server
1. Make a Windows user for the program, for example `payroll`, with a long password. **Always start the program as this user**: the keys folder is closed to other ordinary users.
2. Log in as that user. Extract the client package to `C:\CA Payroll Suite`.
3. Open `CA Payroll Suite.exe` once. Create the administrator and install the licence. Then stop it from its icon near the clock.
4. Turn on BitLocker for the disk. Names, salaries and attendance are in the database without field encryption. Only ID numbers, bank details, contact details and birth dates are encrypted one by one.

## 3. HTTPS, for use from other computers and phones
1. Choose a name, for example `payroll.yourfirm.in`, and let your network's DNS point it to the server.
2. Get a certificate for that name. Save the certificate with its chain as `C:\CA Payroll Certificate\server.crt` and the key as `server.key`, both in PEM format. Only the `payroll` user may read the key.
3. As an administrator, open PowerShell and save the settings:

```powershell
[Environment]::SetEnvironmentVariable('PAYROLL_HOST', 'payroll.yourfirm.in', 'Machine')
```

```powershell
[Environment]::SetEnvironmentVariable('PAYROLL_CERTIFICATE', 'C:\CA Payroll Certificate\server.crt', 'Machine')
```

```powershell
[Environment]::SetEnvironmentVariable('PAYROLL_CERTIFICATE_KEY', 'C:\CA Payroll Certificate\server.key', 'Machine')
```

```powershell
[Environment]::SetEnvironmentVariable('PAYROLL_OPEN_BROWSER', '0', 'Machine')
```

4. Open the port for your office network only:

```powershell
New-NetFirewallRule -DisplayName 'CA Payroll Suite' -Direction Inbound -Protocol TCP -LocalPort 8710 -Action Allow -Profile Domain,Private -RemoteAddress LocalSubnet
```

Users open `https://payroll.yourfirm.in:8710/`. Other names and plain HTTP are refused.
**Do not open the port to the internet.** For people outside the office use a VPN.
A certificate ends on a fixed date. Replace the two files before that date and restart the program.

## 4. Start with Windows
In Task Scheduler choose **Create Task**:

| Tab | Setting |
|---|---|
| General | User `payroll`; **Run whether user is logged on or not** |
| Triggers | At startup |
| Actions | Start `C:\CA Payroll Suite\CA Payroll Suite.exe` |
| Settings | Clear "Stop the task if it runs longer than" |

If the server is switched off without warning, the database repairs itself at the next start.

## 5. Backup
In the program, a firm administrator opens **Backup** and types a folder on another disk or a network share. The program then makes one backup a day while it runs, reads it back, and warns if there is none for 7 days.

To make one from Task Scheduler instead, or before an update, run as the same user:

```powershell
& 'C:\CA Payroll Suite\CA Payroll Suite.exe' --backup 'E:\Payroll backups'
```

It works while the program is in use. The end code is 0 if the backup was written and read back.

**The keys folder is not in the backup.** Copy `C:\ProgramData\CA Payroll Suite\keys` once to a different safe place, and again after `--change-keys`. Without it nobody can open a backup.
Keep some backups outside the office. The program's limit on old backups removes only files it named itself, and never goes below three.

## 6. Restore, or move to another computer
1. Install the client program on the new computer. **Do not open it yet.** If you did, rename the folder `C:\ProgramData\CA Payroll Suite`.
2. Make the folder `C:\ProgramData\CA Payroll Suite` and copy your saved `keys` folder into it.
3. Run:

```powershell
& 'C:\CA Payroll Suite\CA Payroll Suite.exe' --restore 'E:\Payroll backups\ca-payroll-20261225-183000.capbackup'
```

4. Start the program. Compare the last approved payroll with a printed one.
5. Enter the same licence key again on the Licence page. (A key tied to one computer needs a new one.) Old records can be opened without it.

The whole backup is checked before anything is written. If anything fails, the new folder is emptied again, except the keys.
Restore works only into an empty installation, so it can never overwrite records.

**Try a restore every three months** on a spare computer. A backup that was never restored proves nothing.

## 7. Docker
`docker-compose.yml` runs the program and PostgreSQL 16 in two containers. **These files have never been run.** Let an IT person try them with made-up data first.

1. Put `server.crt` and `server.key` in the folder `certificates`.
2. Copy `docker.env.example` to `.env` and fill in every value. Use letters and digits only in the passwords.
3. Copy your `public_key.pem` to `src/payroll/licensing/` if it is not there.
4. Start with `docker compose up -d --build`. The setup code is in `docker compose logs app`.

| Volume | Contents |
|---|---|
| `database` | PostgreSQL |
| `records` | Documents, licence, rules |
| `keys` | Encryption keys. Copy it to another place, never beside the backups |
| `./backups` | Type `/backups` on the Backup page |

The database port is not open outside the containers. The containers do not run as root, except PostgreSQL's own start.

## 8. New versions
1. Make a backup.
2. Stop the program. Replace the program folder. Records are in `C:\ProgramData` and stay.
3. Start it. Tables are updated at the start, all or nothing.
4. To go back to the older version, restore the backup. An older program cannot use newer tables.
