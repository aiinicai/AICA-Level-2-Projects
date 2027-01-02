# CollectDesk

**Who must reply: we or the party?**

AICA Level 2 project
Name: CA Akash Khandelwal
Batch and place: AICA-L2-B125-VADODARA (Online: 19, 20 December 2026; Offline: 22, 23, 24 December 2026)
Version: 1.3.1
Date: 4 January 2027

## 1. Description

CollectDesk is a tool to keep track of communication with customers, vendors, banks, departments and other parties. It can be linked with email, and it also reads uploaded emails and exported WhatsApp chats. It brings this communication together in one place and saves the attachments in order, party by party.

It shows what we are still waiting to receive from a party, and which replies we still have to send. It also lists notices and hearings with their dates, prepares reminders, and compares files in Google Drive with the laptop.

This tool tracks communication only. It gives no tax or legal advice.

## 2. Use of AI

| Question | Answer |
|---|---|
| Is there AI inside the tool? | No. It works by fixed rules, and uses no AI model and no AI service |
| Was AI used to develop the tool? | Yes. Claude helped with the prompts and the documents, and the coding assistant Claude Code wrote the program |

## 3. Problem

- Nobody sees at one glance which party is waiting for us, and for whom we are waiting.
- Requests in WhatsApp are read and then forgotten.
- A notice or hearing date is hidden among many emails.
- Attachments are saved by hand, and some are lost.
- A message can be deleted later, and nobody notices.

## 4. Functions

| Function | What it does |
|---|---|
| Who must reply | Shows "We must reply" or "Party must reply", with the days waiting and the reason |
| Urgent list | Notices, summons and court hearings, with date and sentence |
| Reminders | Drafts to follow up or to confirm a receipt. The user copies and sends them |
| Email | Reads a mailbox, or uploaded .eml, ZIP and .mbox files |
| WhatsApp | Reads chats that the user exports from the phone |
| Attachments | Saves files by party, financial year and month |
| Page of a party | Emails, chats, files, dates and call notes of one party together |
| Silent parties | Parties from whom nothing came although something is open |
| Deleted items | Flags emails and WhatsApp messages that were deleted later |
| Drive Check | Compares Google Drive files with the laptop, without changing them |
| Reports | Excel, Word, PDF and CSV, for all parties or one party |

## 5. How it works

1. **Collect:** read the mailbox, uploaded emails and exported chats.
2. **Join:** emails that belong together become one matter.
3. **Judge:** fixed rules look whether a message asks, promises, answers or only says thank you.
4. **Show:** the matter stands on the side that must act.
5. **Decide:** the user confirms or changes it.
6. **Report:** download the result in Excel, Word, PDF or CSV.

## 6. Technology

- Python, HTML, CSS and JavaScript
- Encrypted SQLite database on the user's laptop
- PyInstaller for the Windows program
- Window in Microsoft Edge, reachable only on the same laptop

## 7. How to use it

**To see the demonstration**

1. Extract `CollectDesk 1.3.1 portable.7z` to `C:\`.
2. Open `C:\CollectDesk 1.3.1`.
3. Start `CollectDesk Demonstration.exe`. It holds invented data and connects to nothing.

**For own data**

1. Start `CollectDesk.exe`.
2. Choose a folder under Settings, Folder and emails.
3. Add the parties under People and Groups.
4. Connect a mailbox, or upload emails.
5. Add exported WhatsApp chats.
6. Open the Dashboard.

Requirements: Windows 11 and Microsoft Edge. No administrator rights are needed.

## 8. Safety and privacy

- The mailbox, the chats and Google Drive are only read, never changed.
- The program has no way to send an email or a message.
- The register is encrypted. The email password is kept in the protected storage of Windows.
- Saved attachments and reports are ordinary files and are not encrypted.
- A mailbox is connected only with the permission of its owner.

## 9. Testing

- 934 automatic tests passed and none failed in version 1.3.1. They were written and run by Claude Code on one Windows 11 laptop.
- Two sets of invented data were prepared with planned results:

| Check | First set | Second set |
|---|---|---|
| Emails | 144 | 264 |
| We must reply (emails) | 15 planned, 15 shown | 15 planned, 15 shown |
| Party must reply (emails) | 10 planned, 10 shown | 11 planned, 11 shown |
| Urgent | 5 planned, 5 shown | 3 planned, 3 shown |

- One open dispute in a WhatsApp chat was shown as closed. The user can open it again.
- With 30 new difficult messages, 24 were judged as expected.

## 10. Limits

- WhatsApp chats must be exported on the phone. Live reading is not possible.
- Fixed rules make mistakes, so the user must check every suggestion.
- The urgent list does not replace looking at the official portals.
- Microsoft 365, Outlook.com and .msg files cannot be read.
- Scanned attachments are not read.
- The program is not digitally signed, and was not tested on a second computer.

## 11. Possible improvements

1. One search for emails, chats, notes and files
2. Promises with a date, and a warning when they are not kept
3. List of requested documents for each party
4. Password when the program opens
5. Microsoft 365 mailboxes and Outlook files
6. Working days and holidays
7. Use by a team, with a responsible person

## 12. Files of the project

| File | Contents |
|---|---|
| `CollectDesk 1.3.1 portable.7z` | The Windows program, including a demonstration with invented data |
| `README.md` | This description |

## 13. Contribution

The program was written with the AI coding assistant Claude Code.

