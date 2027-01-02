# Staff Work Tracker for a CA Office

**AICA Level 2 Capstone Project** | CA Alpesh Kothari | Batch: AICA-L2-B126-AHMEDABAD

**Video walkthrough:** https://youtu.be/sAncVXTcEBo

## In one line

An office app that tracks work given to staff, follow-ups, billing and attendance. It runs on one office computer and opens by a link on Android phones, iPhones and computers.

## The problem

A CA receives about 10 new works a day from different clients and gives them to staff. Staff do not always report back, and under work pressure the CA forgets to follow up. Work gets delayed, and some completed work is never billed.

## The solution

| Part | What it does |
| --- | --- |
| Add work | Client, contact, nature of work and due date. The staff member is suggested from the nature of work. |
| Follow up now | Lists work that is overdue, not accepted within 4 hours, or not updated for 2 working days. Both limits can be changed. |
| Ask for update | Shows a request on the staff member's screen until they reply. A WhatsApp message can also be opened ready to send. |
| Status and history | In progress, waiting for client, waiting for department, ready to check, completed. Every change is recorded. |
| Billing | Bills linked to the work they were raised for, amount received, TDS, amount pending, and completed work not yet billed. |
| Attendance | Check in with a live photo and check out, leave, half day and holiday, with a monthly summary. Warns when two people use the same phone. |
| Phone alerts | New work, update requests and a daily reminder, through the free ntfy app. Off until the admin switches it on. |
| Excel download | Work register and monthly attendance, as CSV files that open in Excel. |

Nature of work covered: RERA, income tax, audit, GST, MCA, ROF, accounts, admin and misc. More can be added in Settings.

## Screenshots (sample data)

| Work list | Billing |
| --- | --- |
| ![Work list](screenshots/computer-work-list.jpg) | ![Billing](screenshots/computer-billing.jpg) |

| Attendance | Phone: follow up |
| --- | --- |
| ![Attendance](screenshots/computer-attendance.jpg) | ![Follow up on a phone](screenshots/phone-home-follow-up.jpg) |

## How to see it working

Watch the video walkthrough linked at the top. Daily use is explained in [USER-GUIDE.md](USER-GUIDE.md).

## Source code

The source code is not included in this public folder. It can be shown privately to the course examiner on request.

## Testing

Automated tests cover login, permissions, follow-up rules, billing, attendance, photos, phone alerts, backup and restart. The app was also opened on an iPhone and an Android phone on the office Wi-Fi.

## Technology

- Server: Node.js with its built-in SQLite database, no outside packages
- Screens: HTML, CSS and JavaScript
- Data stays on the office computer, with a daily backup
- Check-in photos are deleted after 90 days

## Security

- Each person has their own PIN, stored in scrambled (hashed) form. Five wrong tries lock the login for 15 minutes.
- Staff see only their own work, bills and attendance. Only the admin can reassign work or change settings.
- The link is not encrypted, so the app is for the office network only and should not be opened to the internet.

## Limitations

- Phone alerts need the free ntfy app and internet on the office computer. They contain no client, staff or work names.
- The office computer must be switched on. The tracker can start with Windows, before anyone signs in.
- The check-in photo is checked by the admin, not by face recognition. The same-phone warning can miss a phone whose browser data was cleared.

## Use of AI

The problem, staff roles, work categories and feedback on the screens came from the CA. The code, tests and documents were written with Claude Code, an AI coding tool, from those instructions.

## Data

No client data is included. The screenshots use made-up clients.

## Rights

Copyright 2027 CA Alpesh Kothari. All rights reserved.
