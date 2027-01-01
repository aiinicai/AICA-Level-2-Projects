# Notice Desk: GST and Income Tax Notice Handling

AICA Level 2 capstone project by CA Aakash Sharma K.

A Windows desktop tool for a CA office to keep GST and income tax notices in one place
and follow each case from notice to closure.

## What it does
- Keeps GST and income tax notices with dates, demand and position.
- Attended download from the portals: the user enters CAPTCHA or OTP.
- Case stages: documents needed, reply draft, hearing, order, appeal or close.
- Drafts replies, adjournment letters and client emails. Nothing is sent or submitted.
- Diary of due dates.

## How to run
- **Windows program:** download `NoticeDesk.exe` from the release link below and double-click it.
  Download link: https://github.com/ask-ca/AICA-Level-2-Projects/releases/tag/notice-desk-v1.0
- **From source:** double-click `Setup_and_Run.bat` (needs Python).
- Google Chrome is needed for portal downloads.
- To try it with fictitious data, enter `demo` as the master password.

## Built with
Python, customtkinter, Playwright, SQLite. Developed with the help of Claude.
The app itself is rule-based and has no AI inside it.

## Limits
- Portal downloads have not been fully tested on the live portals.
- Read every draft and verify dates and appeal provisions before relying on them.

## Data
No client data is included. Data stays on the user's own computer.
