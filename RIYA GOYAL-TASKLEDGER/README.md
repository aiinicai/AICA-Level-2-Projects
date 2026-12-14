# TaskLedger

**A client work register and billing tracker for CA and GST practices.**

TaskLedger records every task done for every client, date by date, marks each one **Billed** or **Unbilled**, and shows exactly which work is still pending to be invoiced, so that nothing a firm does is ever left un-billed.

It is a Windows desktop application (`TaskLedger.exe`). There is nothing else to install: no Python, no extra software and no internet connection. All data stays on your own computer.

---

## Table of contents

1. [The problem it solves](#the-problem-it-solves)
2. [Features](#features)
3. [Getting started](#getting-started)
4. [A tour of the screens](#a-tour-of-the-screens)
5. [Typical workflow](#typical-workflow)
6. [Reports](#reports)
7. [Data storage and backup](#data-storage-and-backup)
8. [Keyboard shortcuts](#keyboard-shortcuts)
9. [Settings reference](#settings-reference)

---

## The problem it solves

A CA practice rarely works on one large assignment per client. It works on a long chain of small tasks: a UDIN is generated, then a GST amendment is filed, then a GST refund is applied for, then the refund is followed up. Many of these are billed individually.

When these tasks are recorded in diaries, chat messages and scattered spreadsheets, some of them are forgotten at invoicing time. The result is lost revenue, unclear invoices, slow month-end billing and no clear picture of what is pending.

TaskLedger gives the firm one dated record per client, a clear Billed / Unbilled status on every task, and reports that separate pending-to-bill work from billed work.

## Features

**Clients**
- Client Directory listing every client with GSTIN, PAN, contact, notes, number of tasks, pending tasks and pending amount
- Search by name, GSTIN, PAN or contact; sortable columns
- Detail card for the selected client with a work summary and last-work date
- Add, edit and delete clients (GSTIN and PAN are stored in capitals; client names must be unique)

**Tasks**
- Date-wise task register for each client
- Task types with presets (UDIN generated, GST amendment, GST refund applied, GSTR filings, notice reply, ITR, TDS and more), or type your own
- Details, fee, remark, billing status and invoice number on every entry
- Amber rows for Unbilled, green rows for Billed; filter by All / Unbilled / Billed
- Select several rows to mark them Billed (with one invoice number), mark them Unbilled, or delete them

**Reports**
- Client-wise reports (a client's complete history) and period-wise reports (any month or date range, all clients)
- Print, print preview, save as PDF, save as Excel
- Billed and pending-to-bill work kept in separate sections, with totals

**Always at hand**
- A live total of tasks and rupees pending to bill, always visible in the sidebar
- Keeps running quietly in the system tray, with an optional reminder of unbilled work
- Option to start with Windows and a desktop shortcut

**Data safety**
- Everything is saved automatically as you work
- Automatic daily backup, manual backup, and one-click restore with a safety copy

## Getting started

1. Copy `TaskLedger.exe` to your computer (for example to a folder such as `C:\TaskLedger`) and double-click it to start.
2. If Windows shows a blue "Windows protected your PC" message, click **More info** and then **Run anyway**. This message can appear for any application that is not from a large publisher.
3. On the first launch the app asks once whether to **create a desktop shortcut and start automatically when you log in**. Choose Yes if you want it always available. You can change this any time under **Settings & Backup**.
4. Add your first client in **Client Directory**, then start recording tasks.

To exit the app completely, right-click its icon in the system tray (near the clock) and choose **Quit**, or press `Ctrl+Q`. Pressing the window's close button only hides it to the tray, so it keeps running in the background.

## A tour of the screens

The dark sidebar on the left has four pages. At its bottom, a yellow block always shows the **number of tasks and rupee amount pending to bill**.

### 1. Client Directory (opens first)

A table of all clients. Rows for clients with unbilled work are highlighted amber.

| Control | What it does |
|---|---|
| Search box | Filters by name, GSTIN, PAN or contact |
| **+ Add client** | Opens the client form; the new client is selected automatically |
| **Edit** / **Delete** | Edit or delete the selected client (delete also removes their tasks, after confirmation) |
| **Open tasks →** or double-click | Jumps to that client's task list |
| **+ Task entry** | Adds a task for the selected client |

Below the table, a **Selected client** card shows name, GSTIN, PAN, contact, notes and a work summary, for example: *3 task(s), 2 pending (Rs. 6,500.00), last work 05-12-2026*.

### 2. Clients & Tasks

On the left is a list of clients (with a pending badge and the GSTIN under each name). On the right is the selected client's dated task table.

| Button | What it does |
|---|---|
| **+ New entry** | Add a task for this client |
| **Edit** (or double-click a row) | Edit the selected task |
| **Mark billed** | Mark all selected rows as Billed; asks for an invoice number once |
| **Mark unbilled** | Return selected rows to Unbilled |
| **Delete** | Delete selected rows after confirmation |
| **Show** | Filter All / Unbilled / Billed |
| **Report ▾** | Print, preview, PDF or Excel for this client |

A summary line shows total tasks, pending count and amount, and billed count.

### 3. Period Report

Shows entries of **all clients** within a date range.

- Choose a month and year and press **Use month**, or set the **From** and **To** dates directly
- Filter the on-screen table by All / Unbilled / Billed
- **Report ▾** always includes both billed and unbilled entries for the period, in separate sections

### 4. Settings & Backup

Startup options, reminder interval, shortcut creation and all backup and restore controls. See [Settings reference](#settings-reference).

### Entry forms

**Client form:** Client name (required), GSTIN, PAN, Contact, Notes.

**Task form:** Client, Date (calendar picker, defaults to today), Task type, Details (for example UDIN number, ARN, period, refund amount), Fee to bill, Billing status, Invoice no., Remark.

Dates are shown as **DD-MM-YYYY** everywhere.

## Typical workflow

1. **Record** each task on the day it is done (`Ctrl+N`, or *Quick add task…* from the tray icon).
2. **Monitor** pending work from the sidebar total or by hovering over the tray icon.
3. **Invoice** at your billing interval: open **Period Report**, pick the period, and export or print the pending list. Raise invoices from it.
4. **Close the loop:** select those rows in **Clients & Tasks**, press **Mark billed**, and enter the invoice number.
5. **Report** by client or by period whenever you need a statement.

**Example.** Sharma Traders has three tasks in December: a UDIN (Rs. 1,500), a GST amendment (Rs. 2,500) and a GST refund application (Rs. 5,000). At month-end all three appear in the pending list. Invoice INV-214 for Rs. 9,000 is raised, the three rows are marked Billed with that number, they turn green and leave the pending total.

## Reports

Open the **Report ▾** menu on the Clients & Tasks page (one client) or the Period Report page (a date range).

| Option | Result |
|---|---|
| Print… | Standard Windows print dialog |
| Print preview… | On-screen preview before printing |
| Save as PDF… | A4 landscape PDF |
| Save as Excel… | Workbook with four sheets |

**PDF / print layout**

1. Title and subtitle (client GSTIN, or the period and "All clients")
2. Summary box: pending to be billed, billed and total, with counts and amounts
3. **PENDING TO BE BILLED** section (amber), sorted by client then date, with a total
4. **BILLED** section (green), sorted the same way, with a total
5. Generation date and time

**Excel workbook sheets**

| Sheet | Contents |
|---|---|
| Summary | Per client: total tasks, pending count and amount, billed count and amount, with grand totals |
| Pending to Bill | Every unbilled task, ready to invoice from |
| Billed | Every billed task, with invoice numbers |
| All Entries | Everything together |

Each task sheet has a styled header row, filters, a frozen header, coloured status cells and a total row. After saving, the app offers to open the file straight away. If saving fails, the file is probably open in another program; close it and try again.

## Data storage and backup

Your data is saved automatically as you work; there is no Save button to remember.

| Item | Location |
|---|---|
| Your data | `C:\Users\<your name>\AppData\Roaming\TaskLedger` (use **Open data folder** in Settings & Backup to go straight there) |
| Automatic backups | A `backups` folder inside the data folder (the folder can be changed) |

**Backups**
- Automatic: once per day and when you quit the app
- Each backup is a single `.zip` file named `TaskLedger_backup_YYYYMMDD_HHMMSS.zip`
- The latest 30 backups are kept by default; older ones are removed automatically
- **Backup now** and **Save a copy to…** let you create one anywhere, for example on a pen drive or a cloud-synced folder

**Restore**
- Under **Restore from backup…**, choose a backup file
- The app checks that it is a genuine TaskLedger backup
- A safety copy of your current data is saved first, then the data is replaced and all screens refresh

**Moving to a new computer:** on the old computer use **Save a copy to…**, install `TaskLedger.exe` on the new one, then use **Restore from backup…**.

> Tip: also copy your backups to another drive or cloud storage now and then. A backup on the same disk will not help if the disk fails.

## Keyboard shortcuts

| Keys | Action |
|---|---|
| `Ctrl+N` | New task entry |
| `Ctrl+Q` | Quit the app completely (not just hide it) |

## Settings reference

Found under **Settings & Backup**.

| Setting | Default | Meaning |
|---|---|---|
| Start TaskLedger when I log in | Asked on first run | Launches hidden in the tray when you log in to Windows |
| Closing the window keeps the app in the tray | On | The close button hides the window instead of quitting |
| Remind me of unbilled work every | 4 hours (0 = off) | Notification from the tray while work is pending |
| Create desktop shortcut | – | Adds a TaskLedger shortcut to your desktop |
| Automatic daily backup | On | One backup per day plus one on exit |
| Backup folder | `backups` inside the data folder | Where automatic backups are saved |
| Keep latest | 30 | Number of automatic backups retained |

---

*TaskLedger – never let a completed task go un-billed.*
