# Family Tasks – review build

## Run
    pip install -r requirements.txt
    uvicorn app.main:app --host 0.0.0.0 --port 8000
Open http://<computer-ip>:8000 on a phone on the same Wi-Fi.

## Tests
    pip install -r requirements-dev.txt && python -m pytest

## Screens
- Tab order: Family, each member, Achievements. The app opens on the first member.
- Member tab: Morning/Afternoon/Evening, one line per task: name, repeat dropdown, Yes/No, updated-by, note.
  Repeat dropdown: Daily, Alt. days, Weekly, 15 days, Monthly, Quarterly, Once, Custom… (custom = due date + repeat).
  Changing a repeat applies from the day you are viewing; earlier days keep the old schedule (reports stay correct).
  Tap a task name for details, Edit schedule and Remove.
- Achievements tab: members as columns, all measures as rows (completion, points, level, streaks, time of day, badges, fun facts), best-in-family highlighted, day-by-day grid, WhatsApp share.
- Family tab: one line per member (name, age, gender, role) - add, edit, remove.

## Testing week (Step 7)
- 💬 button at the top: a checklist of 15 things each person should try (kept on that phone) and a box to report problems, ideas or confusion. Notes list who wrote them and on which screen; mark them fixed; "Copy all" gives text to send to the developer.
- TESTING_WEEK.md: the 7-day plan, how to report, and when the app is ready to go live.
- Bug sweep fixes: blank task names, task times like "7pm", bad weekday text (could break a day view), dates outside 2000-2100, and a busy database (WAL mode and wait time) are now handled; script injection tried on every screen (none runs); layouts checked at 320 and 360 px width.
- Reports no longer count today's unanswered tasks as missed ("Open today").
- Tests: python -m pytest (needs node for the voice and message tests).

## WhatsApp lists (Step 6)
- 📤 button at the top: Send screen with Today / Tomorrow, English / हिन्दी message, and one card per member (+ a Family group message).
- Each card has the member's WhatsApp number (saved once; 10 digits get 91 added), a message you can preview and edit, and a green button that opens WhatsApp with the message ready. Tap send in WhatsApp. Cards you opened show "sent" for that day.
- Message shows sessions, times, ⭐ must-do, • optional (and ✅/❌ if already answered).
- Daily prompt: at the set time (default 07:00) the parents get a notification "Send today's task lists" that opens the Send screen. Change or turn off in Family > Reminders > Daily prompt.
- WhatsApp does not allow an app to send messages by itself without the paid WhatsApp Business API, so sending is one tap per person.
- Upgrading an old database is automatic (adds phone numbers and the new notification type).

## Voice input (Step 5)
- 🎤 button (bottom left of every member tab): pick a language chip, tap the big mic, say the task. English, Hindi, Marathi, Gujarati, Tamil, Telugu, Bengali, Kannada, Punjabi.
- Example: "Rahul evening 7 pm homework daily must do" or "राहुल शाम 7 बजे होमवर्क रोज़ जरूरी". Hindi typed in English letters also works ("Rahul ke liye shaam 7 baje homework roz").
- It picks out: who, session, time, must/optional, repeat (daily, alternate, weekly + weekdays, 15 days, monthly, quarterly, every N days/weeks/months), today/tomorrow, and a reminder ("10 minutes before"). Everything shows in a card you can fix before Save. Guessed fields are marked.
- Names: Latin names work in any language; Hindi names are matched by sound (राहुल = Rahul). Dad/Papa/पापा, Mom/Mummy/मम्मी also work if the member's role is Father/Mother.
- The mic needs HTTPS (or localhost) and Chrome. Over plain http on your Wi-Fi the box still works: tap the 🎤 on your phone keyboard (Gboard) and speak into it.
- One task per sentence. Speech recognition is done by the phone browser (Google), so it needs internet.
- Parser: app/static/voice.js, tested by tests/voice_cases.json (python -m pytest needs node installed).

## Reports (Step 4)
- Reports tab (after Achievements): choose Whole family or one member, then Past 30 days, This month, Next 30 days, or your own dates (up to 366 days).
- Shows a summary (due, done, missed, done %, planned) and the task list; PDF and Excel buttons download the full report.
- Excel: Summary sheet, All tasks sheet (filterable) and one sheet per member. PDF: summary page, then one section per member.
- Future dates are shown as Planned and never counted as missed. Today's unmarked tasks count as Not marked.
- API: GET /api/reports?kind=past|current|future|custom&member=all|<id>&start=&end=&format=json|pdf|xlsx
- PDF uses a Latin font, so Hindi names do not show in the PDF file. Use the "Print / Save as PDF" button on the Reports screen: the phone browser prints Hindi correctly, and Excel and the screen also show it.

## Reminders (Step 3)
- Family tab > Reminders card: pick which member this phone is, turn on phone notifications, send a test reminder, set family defaults (minutes before, session times for tasks without a time, missed must-do alert on/off, grace minutes, who gets the alert).
- Per task: tap the name > Remind (Off / at time / 5-60 min before / family default). The add-task form has the same choice.
- Banner buttons: Done, Snooze 10 min, Open. The bell lists recent reminders.
- A must-do still not done after the grace time alerts Dad/Mom (not the task owner), once per task per day.
- A background scheduler checks every 20 seconds. Set FAMILYTASKS_NO_SCHEDULER=1 to turn it off (tests do).
- Phone push (app closed) needs HTTPS (the publish step); on iPhone use Add to Home Screen first. Without it, reminders show while the app is open.
- Times use the server's local time, so run the server in India time (set TZ=Asia/Kolkata).
- Optional: VAPID_CONTACT=mailto:you@example.com. FAMILYTASKS_DB sets the database file.

## Step 8: PINs, import, backup, hosting
- PINs (Family tab > PINs): 4-6 digits per person. No PINs = open app. A person's tab needs their PIN or a parent's PIN; family settings, send and import need a parent PIN. 5 wrong tries lock that person for 60 s. Set the parents' PINs first. 🔒 in the header locks this phone.
- Import (Family tab): download the Excel template, fill Tasks (Member, Task, Session, Time, Must do?, Repeat, Weekdays, Every, Unit, Start/End date, Reminder), upload. It shows a preview and what is wrong, then imports only the good rows. Max 2000 rows / 2 MB.
- Backup: automatic daily after 02:00 (14 days + 6 monthly), "Back up now" and download in the Family tab.
- CLI: `python -m app.cli backup | list | restore <name> | reset-pin <name|all>`
- Hosting: HOSTING.md. Android APK: ANDROID.md. Env `ASSETLINKS_JSON` serves /.well-known/assetlinks.json.

## Backup and automatic WhatsApp (v14)
- Backup: every night at 01:00 (settable), last 5 days kept (settable). The backup folder can be changed in the Family tab > Backup (any folder on the computer that runs the app, for example another drive). Offline phone version: see its READ_ME_FIRST.txt.
- Automatic WhatsApp to Dad and Mom at 05:00: see WHATSAPP_AUTO.md (needs a WhatsApp Business account from Meta).

## Left
Testing week on real phones (TESTING_WEEK.md), then publish.
