# Folder Organiser 1.0

**Product Overview: Features, Benefits and Real-Life Use**

A private, preview-first desktop tool that sorts cluttered folders such as Downloads and Documents into clear category folders, without opening, deleting or uploading a single file.

| Item | Details |
|---|---|
| Product | Folder Organiser |
| Version | 1.0 |
| Platform | Windows desktop (Python based; builds to a standalone .exe) |
| Document date | November 2026 |
| Status | Working version, tested on a real work laptop (pilot) and by automated tests |

## Contents

1. [Executive summary](#1-executive-summary)
2. [The problem: why folders get out of control](#2-the-problem-why-folders-get-out-of-control)
3. [What Folder Organiser does](#3-what-folder-organiser-does)
4. [How it works: four simple steps](#4-how-it-works-four-simple-steps)
5. [Feature guide](#5-feature-guide)
6. [Unique selling points (USP)](#6-unique-selling-points-usp)
7. [Benefits and positive points](#7-benefits-and-positive-points)
8. [Real-life use cases](#8-real-life-use-cases)
9. [Pilot results on a real laptop](#9-pilot-results-on-a-real-laptop)
10. [Privacy and safety commitments](#10-privacy-and-safety-commitments)
11. [Comparison with other ways of tidying files](#11-comparison-with-other-ways-of-tidying-files)
12. [Installation and system requirements](#12-installation-and-system-requirements)
13. [Known limits](#13-known-limits)
14. [Roadmap: planned improvements](#14-roadmap-planned-improvements)
15. [Frequently asked questions](#15-frequently-asked-questions)
16. [Conclusion](#16-conclusion)
17. [Appendix: Technical details](#appendix-technical-details)

---

## 1. Executive summary

Most computers have one folder that collects everything: the Downloads folder. Bills, tax returns, ID copies, meeting notes, course videos, installers and many copies of the same file all land there. Over months it becomes hard to find anything, it eats disk space, and sensitive documents sit next to junk with nobody aware of them.

**Folder Organiser** solves this quickly and safely. You choose a folder, the tool reads only the file names, sizes and dates, and it shows you a complete plan of where each item would go. You can change anything in the plan. Only when you approve does it move the files into clear category folders. Every run is logged and can be undone with one click.

> **In one line**
>
> Folder Organiser turns a cluttered folder into an organised one, with a full preview before anything moves, no file contents ever read, nothing deleted, and a one-click undo.

The tool was designed from a real clean-up exercise. In the pilot it organised **1,179 items (about 6.1 GB)** in a work laptop's Downloads folder into **20 category folders**, found **51 extra copies** of files, flagged **245 files with sensitive-looking names**, and lost nothing.

## 2. The problem: why folders get out of control

Clutter builds up because saving a file takes one click, while filing it properly takes thought. The result is familiar:

- **Hard to find files:** a notice, a receipt or a signed letter is somewhere among hundreds of files with names like "document (3).pdf".
- **Many copies of the same file:** every repeat download adds "(1)", "(2)" and so on, wasting space and causing confusion about which version is current.
- **Hidden privacy risk:** copies of Aadhaar, passport, PAN, bank statements, salary slips and recovery codes sit in an open folder, often forgotten.
- **Wasted disk space:** old installers, meeting recordings and course videos can take several gigabytes.
- **Risky manual cleaning:** sorting by hand is slow, and deleting in a hurry can remove something important.

In the pilot, the Downloads folder held 735 PDF files alone, along with spreadsheets, images, videos, installers and 12 subfolders. Sorting this by hand would mean opening and judging each file. Folder Organiser does the first pass automatically and leaves the decisions to the user.

## 3. What Folder Organiser does

Folder Organiser is a desktop application. It works on any folder you choose: Downloads, Documents, Desktop, Pictures, a project folder or a folder on an external drive.

| It does | It does not |
|---|---|
| Read file names, extensions, sizes and dates | Open, read or scan the contents of any file |
| Show a full plan before anything moves | Move anything without your approval |
| Move files into clear category folders | Delete any file |
| Keep a log of every move so it can be undone | Overwrite existing files |
| Flag duplicates, large files and sensitive-looking names | Upload anything or use the internet |
| Move existing subfolders as one unit | Break apart your existing subfolders |

## 4. How it works: four simple steps

| Step | What you do | What the tool does |
|---|---|---|
| 1\. Choose | Click Downloads, Documents, Desktop or Pictures, or browse to any folder | Checks the folder is safe to organise (refuses whole drives and system folders) |
| 2\. Preview | Press "Scan and preview" | Reads names, sizes and dates; suggests a folder, action and confidence for every item |
| 3\. Adjust | Change the folder for any row, or leave items in place | Updates the plan, the summary and the counts instantly |
| 4\. Move | Press "Move files now" and confirm | Moves items, never overwrites, saves a log, checks the result and reports anything unusual |

If you change your mind later, **"Undo a previous run"** reads the log and puts every item back where it was. Folders created by the tool are removed if they are empty.

## 5. Feature guide

The table below lists every feature in version 1.0, what it does, and why it matters in daily use.

| Feature | What it does | Why it matters |
|---|---|---|
| Any-folder selection | One-click buttons for Downloads, Documents, Desktop and Pictures, plus Browse for any other folder | One tool for every cluttered folder, not only Downloads |
| Preview before moving (dry run) | Full table of every item with its planned folder, action, confidence and notes | You stay in control; nothing happens by surprise |
| Smart sorting by name and type | Matches words in the name (invoice, ITR, Aadhaar, lecture, resume) and then the file type | Files land in meaningful folders such as Tax, Bank, Bills or Study, not just PDF or Excel |
| Confidence levels | Each item is High, Medium or Low confidence; vague names like "new.pdf" are marked for review | You know where to look first |
| Duplicate detection | Finds extra copies by same name base and same size; the extra copy goes to a Duplicates folder and the original stays | Frees space and removes confusion, without guessing |
| Manual-check markers | Files with the same size but different names are marked CHECK MANUALLY and listed side by side | Catches likely copies without wrongly calling them duplicates |
| Sensitive-file flag | Names suggesting IDs, bank, tax, salary, passwords or PAN-style numbers are highlighted in red | Makes hidden privacy risks visible so you can secure them |
| Optional review folder for sensitive files | One tick puts all sensitive-looking files into the review folder | Lets you deal with private documents in one place |
| Edit the plan | Change the folder for selected rows, type a new folder name, or leave items in place | The plan fits your own way of working |
| Filters, search and sorting | Show one folder, search by name, sort any column, or show only items that need checking | Large folders stay easy to review |
| Colour coding | Yellow: please check. Red: sensitive-looking. Blue: duplicate. Grey: left in place | Problems stand out at a glance |
| Summary and biggest-items views | Counts and sizes per folder, plus the 20 largest items | Shows exactly where the disk space is going |
| Subfolders moved as one unit | Existing folders are moved whole, never taken apart | Your earlier organisation is respected |
| Companion-folder handling | A saved web page and its "\_files" folder move together | Saved pages keep working after the move |
| Never overwrites | If a name already exists, (1), (2) is added and recorded | No file is ever lost through a name clash |
| Skip list for system files | desktop.ini, Thumbs.db, shortcuts, Office temp files (~$) and unfinished downloads are left alone | Windows and running programs are not disturbed |
| Files in use | Files locked by another program are skipped and reported, not forced | No damage to open documents |
| Unplanned-item check | After moving, reports anything that appeared in the new folders but was not part of the run (for example folders created by security tools) | Full transparency about what is in your folders |
| Move log | Every move is saved as a log file (machine-readable plus an Excel or CSV copy) in the organised folder | A permanent record of what went where |
| One-click undo | Puts every item back to its original place using the log; refuses to undo the same run twice | Complete safety net |
| Export the plan | Saves the full plan to Excel (or CSV) before moving | Share it, review it offline or keep it for records |
| Editable sorting rules | Keywords, folders, file types and sensitive words are in a simple rules file anyone can edit | Adapts to any office, profession or language |
| Rule safety | A broken rules file is detected; the standard rules can be restored with your file kept as a backup | No risk of a typing mistake breaking the tool |
| Numbered folders | Optional 01, 02, 03 numbering keeps folders in a fixed, logical order | Familiar, tidy layout in File Explorer |
| Safe-folder guard | Refuses whole drives, the user profile folder and Windows or Program Files folders | Prevents accidental damage to the system |
| Re-run safely | Running it again merges new files into existing category folders and ignores folders it created | Use it every week without creating a mess |
| Background processing | Scanning, moving and undo run in the background with a progress bar | The window stays responsive on large folders |

## 6. Unique selling points (USP)

Several tools can move files. Folder Organiser stands apart on trust, control and fit for Indian users.

### 6.1 Privacy by design: names only, never contents

The tool never opens a file. It does not read, scan or fingerprint contents, and it has no internet code at all. Sensitive documents stay exactly as private as they were. This was a deliberate design choice from the first pilot.

### 6.2 Preview first, always

Nothing moves until you have seen the full plan and pressed the button. You can change any line. Automatic tools that act first and explain later cannot offer this level of control.

### 6.3 Nothing is ever deleted

The tool only moves files. Deleting is left to the user, after review. Even "likely delete" items such as old installers are only suggested, never removed.

### 6.4 Full undo

Every run is logged and can be reversed in one step. This removes the fear that stops people from tidying their folders.

### 6.5 Transparent, editable rules

The sorting rules are written in plain words in a simple file. Anyone can add their own keywords, such as a client name, a project code or an office file prefix, without programming.

### 6.6 Built for Indian documents

The standard rules already understand common Indian file names: ITR, AIS, Form 16, Form 26Q and 24Q, GST and GSTR, challans, UDIN, Aadhaar, PAN-style numbers and major bank names. Tax and compliance files are grouped correctly from day one.

### 6.7 Honest about uncertainty

Every suggestion carries a confidence level. Vague names are sent for review rather than guessed. Files that may be duplicates but cannot be proven so are marked for a manual check instead of being moved.

### 6.8 Works with corporate security software

Some security and browser-isolation tools create their own folders inside your folders. Folder Organiser detects and reports these after a move and leaves them untouched. This was learned in the real pilot and built into the product.

### 6.9 Works on any folder, offline

Downloads, Documents, Desktop, Pictures, project folders or external drives. No account, no sign-in, no subscription and no internet connection are needed to use it.

## 7. Benefits and positive points

| Benefit | How Folder Organiser delivers it |
|---|---|
| Find files faster | Files are grouped by purpose (Tax, Bank, Bills, Study, Work) instead of one long list |
| Recover disk space | Duplicates, old installers and large videos are grouped and highlighted for review |
| Reduce privacy risk | Sensitive-looking files are flagged so they can be moved to a secure place or removed |
| Work without fear | Preview, no deletion, no overwriting and full undo make mistakes recoverable |
| Save effort | The first sorting pass is automatic; your time goes only on the items that need judgement |
| Keep records | The plan and the move log can be saved to Excel for audits or handover |
| Stay consistent | The same rules give the same folder layout every time, on every computer that uses them |
| Easy for anyone | Plain buttons, colour codes and simple language; no technical knowledge needed |
| Low cost to run | Runs on a normal Windows laptop with no paid services or cloud storage |
| Respects existing work | Existing subfolders and category folders are kept as they are |

## 8. Real-life use cases

### 8.1 Government and PSU officers

Officers download e-office notings, circulars, minutes, tender documents and reports every day. Folder Organiser groups these into Work and Office folders, while personal items such as salary slips, Form 16 and ID copies are separated and flagged. The move log gives a clear record when a laptop is handed over or audited.

### 8.2 Chartered accountants and tax practitioners

During the return-filing season, a practitioner may download hundreds of AIS statements, Form 26AS, challans, acknowledgements and computation files for many clients. The tool gathers them into a Tax and Compliance folder in seconds. Adding client names to the rules file can sort each client's files separately. Sensitive flags help protect client data.

### 8.3 Small business owners and shopkeepers

Invoices, GST returns, bank statements, quotations and supplier bills arrive by email and WhatsApp and pile up in Downloads. Folder Organiser separates bills, tax and banking documents, which makes month-end accounting and GST filing easier.

### 8.4 Students and lifelong learners

Lecture videos, weekly assignments, course certificates and notes from online courses are grouped into a Study and Courses folder. The biggest-items view shows which lecture videos take the most space once a course is complete.

### 8.5 Families and home users

Aadhaar copies, passports, electricity and phone bills, school fee receipts, medical reports and travel tickets are separated into clear folders. Family members can find a document quickly when an office, hospital or bank asks for it.

### 8.6 HR and administration staff

Resumes, appointment letters, leave forms, salary data and employee lists are grouped and flagged as sensitive, which supports careful handling of personal data.

### 8.7 Before a laptop change, handover or exit

Before moving to a new laptop or handing one back, users can organise their folders, review the sensitive list, remove what is not needed and copy the rest in a structured way.

### 8.8 IT support teams

Support staff can tidy a user's folders without opening any document, which respects the user's privacy. The log shows exactly what was moved, and the user can undo it if needed.

## 9. Pilot results on a real laptop

Folder Organiser grew out of a real clean-up of a work laptop's Downloads folder in November 2026. The same step-by-step method (scan, plan, approve, move, verify) is what the tool now does automatically.

| Measure | Result |
|---|---|
| Items in the folder | 1,179 (1,167 files and 12 subfolders) |
| Total size | About 6.1 GB |
| Largest single file type | 735 PDF files |
| Category folders created | 20 |
| Extra copies found (name and size) | 51 |
| Files with sensitive-looking names | 245 |
| Installers found | 12, about 658 MB |
| Large recordings flagged | Several meeting and lecture recordings, the largest about 925 MB each |
| Items marked low confidence | 42 |
| Items moved | 1,178 |
| Items deliberately left in place | 1 (desktop.ini, a Windows system file) |
| Items missing after the move | 0 |
| Unplanned items reported | Small folders created by a security tool inside the new folders; reported and left untouched |

**Lessons from the pilot that were built into the product:** a skip list for system files; detection of folders created by security tools; companion handling for saved web pages; a "check manually" marker for same-size files with different names; and a firm rule that file contents are never read.

The app itself was also tested with 13 automated tests covering sorting, duplicates, moving, name clashes, undo, broken rules files and unsafe folders. Planning for a folder of 1,179 names took under a second on dummy copies of the file names.

## 10. Privacy and safety commitments

1. **Contents are never read.** Only names, extensions, sizes and dates are used.
2. **Nothing is deleted.** Files are only moved. Deleting is always the user's decision.
3. **Nothing is overwritten.** Name clashes get (1), (2) added, and this is recorded.
4. **Nothing leaves the computer.** The tool has no internet code and needs no account.
5. **Nothing moves without approval.** The full plan is shown first and can be changed.
6. **Everything can be undone.** Each run writes a log that restores the original layout.
7. **System areas are protected.** Whole drives, the user profile root and Windows or Program Files folders are refused.
8. **Running programs are respected.** System files, temp files of open documents and unfinished downloads are skipped.

## 11. Comparison with other ways of tidying files

The comparison below is with general approaches, not with named products.

| Point | Manual sorting | Automatic rule tools that move files straight away | Folder Organiser |
|---|---|---|---|
| Time needed | High; every file judged by hand | Low | Low; only flagged items need attention |
| Preview before moving | Not applicable | Often limited | Full plan, editable |
| Risk of losing files | Medium (hasty deletion) | Depends on the tool | Very low: no deletion, no overwrite, undo |
| Reads file contents | Yes (you open them) | Some tools do | Never |
| Duplicate handling | Hard to spot | Varies | Name and size match, plus manual-check markers |
| Sensitive-file awareness | Only if you notice | Rare | Built in |
| Custom rules | In your head | Often needs technical setup | Plain-word rules file |
| Internet or account needed | No | Some tools | No |

## 12. Installation and system requirements

| Requirement | Details |
|---|---|
| Operating system | Windows 10 or 11 (also runs on macOS and Linux with Python) |
| To run from source | Python 3.8 or newer from python.org, then double-click run\_app.bat |
| To create a standalone program | Double-click build\_exe.bat once (needs internet to download the build tool); the program appears as "Folder Organiser.exe" |
| Optional | openpyxl, for Excel exports (CSV is used without it) |
| Disk and memory | Very small; the program reads only file names and sizes |
| Internet | Not needed to use the tool |

Windows may show a SmartScreen or antivirus warning for a new program that is not digitally signed. Signing the program with a code-signing certificate before wider distribution avoids this.

## 13. Known limits

Being clear about limits is part of the product's design:

- **Sorting is based on names.** A file called "scan001.pdf" gives no clue, so it is marked low confidence and left for review. Some files will land in the wrong folder; the preview is where you catch them.
- **Duplicates are found by name and size only.** Renamed or edited copies may be missed, and files of the same size are only marked for a manual check, because contents are never compared.
- **Only the top level of the chosen folder is sorted.** Existing subfolders move as units and are not sorted inside.
- **Large categories may need sub-folders later.** In the pilot, the Tax and Compliance folder held over 400 items.
- **Security-tool folders are reported, not explained.** The tool cannot tell what a third-party tool's folder is for, so it leaves it alone.
- **Version 1.0 has been tested by automated tests and the pilot method,** but should be tried first on a test folder by each new user.

## 14. Roadmap: planned improvements

| Improvement | Purpose | Priority |
|---|---|---|
| Code signing and installer | Remove Windows warnings; easy install and uninstall | High |
| Rule templates | Ready rule sets for students, offices, accountants and home users | High |
| Rule editor inside the app | Add keywords and folders without editing a file | High |
| Hindi and regional languages | Wider reach across India | Medium |
| Sub-folders for large categories | For example, Tax split by year or by type | Medium |
| Scheduled tidy-up | Weekly preview of new files, with a reminder | Medium |
| Watch mode | Sort new downloads as they arrive, with an undo window | Later |
| Optional content-based duplicate check | Exact duplicate proof, off by default and only with explicit consent | Later |
| Side-by-side duplicate compare | Compare names, sizes and dates before deleting | Later |

## 15. Frequently asked questions

**Does the tool read my documents?**

No. It reads only file names, extensions, sizes and dates. It never opens a file.

**Can it delete my files by mistake?**

No. It has no delete function for your files. It only moves them, and every move can be undone.

**What if a file with the same name already exists in the target folder?**

The existing file is never touched. The incoming file gets (1), (2) added to its name, and this is shown in the log.

**What happens to my existing folders?**

They are moved as one unit into a Subfolders folder, or left in place if you choose. Their contents are not rearranged.

**Can I use my own categories?**

Yes. Edit the rules file from the app to add folders and keywords, then scan again.

**Does it need the internet?**

No. It works fully offline and sends nothing anywhere.

**How do I undo a run?**

Press "Undo a previous run" and pick the log file saved in the organised folder.

**Can I run it every week?**

Yes. New files are added to the existing category folders, and the folders it created earlier are left alone.

**What is the folder called ~BROMIUM?**

Some security tools create such folders. Folder Organiser reports them and leaves them untouched. Check with your IT team before deleting them.

## 16. Conclusion

Folder Organiser takes a common daily problem, the cluttered Downloads or Documents folder, and solves it in a way people can trust. It shows the full plan first, never reads or deletes files, keeps a complete log and can undo everything. Its rules understand everyday Indian documents and can be adapted to any office or profession.

The pilot showed that a folder of more than a thousand mixed files can be organised into clear categories with nothing lost, while duplicates, large files and sensitive documents are brought into view for the user to act on. The next steps are code signing, ready-made rule templates and a built-in rule editor, so that the tool can be shared confidently with colleagues and the wider public.


---

## Appendix: Technical details

### How it was built

The tool was built in stages: a names-only study of a real Downloads folder, an agreed SOP (preview first, never delete, never read contents), a pilot clean-up, and then the app. The user set the rules and approved each step; an AI assistant (Claude) did the analysis, wrote the code and tests, and prepared the documents.

### Technology used

| Part | Technology | Job |
|---|---|---|
| Language | Python 3 | Whole application |
| Window | tkinter / ttk (built into Python) | Buttons, preview table, tabs, progress bar |
| File handling | os, shutil | List folders, read sizes and dates, move files |
| Sorting rules | re (regular expressions), json | Keyword matching; editable rules file |
| Background work | threading, queue | Keeps the window responsive |
| Windows integration | ctypes (SHGetKnownFolderPath, DPI awareness) | Finds the real Downloads/Documents folders; sharp text |
| Excel output | openpyxl (optional) | Plan and log as .xlsx; CSV is used without it |
| Testing | unittest, unittest.mock | 13 automated tests |
| Packaging | PyInstaller | Builds a single .exe that runs without Python installed |

**No AI, machine learning or RAG is used inside the tool.** Sorting is rule-based: skip list, then keywords in the name, then file type, then flags for duplicates (name and size), sensitive-looking names and large files. This keeps it private, offline, fast and explainable.

### Architecture

```
app.py               window: buttons, preview table, dialogs, progress
   |
organiser_core.py    engine
   scan      -> names, sizes, dates only
   classify  -> skip list -> keywords -> file type -> flags
   plan      -> preview data
   apply     -> move, never overwrite, add (1), (2) on clash
   log       -> JSON (for undo) + Excel/CSV (for people)
   undo      -> moves everything back
rules.json           editable rules, stored in %APPDATA%\FolderOrganiser
```

### Building the .exe

```
pip install pyinstaller openpyxl
python -m PyInstaller --noconsole --onefile --name "Folder Organiser" app.py
```

PyInstaller packs the app, a copy of the Python interpreter and the Tk window runtime into one file (`dist\Folder Organiser.exe`). When started, it unpacks to a temporary folder and runs from there, so the laptop does not need Python. It must be built on Windows. Unsigned programs may trigger SmartScreen or antivirus warnings; code signing avoids this.

### Project files

| File | Purpose |
|---|---|
| app.py | The window |
| organiser_core.py | The engine: scan, plan, move, undo, rules |
| run_app.bat | Starts the app (needs Python) |
| build_exe.bat | Builds Folder Organiser.exe |
| requirements.txt | Optional library: openpyxl |
| README.txt | Quick guide |
| tests\test_core.py, tests\test_gui_smoke.py | Automated tests |
