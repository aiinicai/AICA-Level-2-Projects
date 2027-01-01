# Paper 04: Test plan

**Phases 1 to 3 have automatic tests.** Run them with `.venv\Scripts\python.exe scripts\run_tests.py`.

Not covered by the Phase 2 tests:
- Reading of **real** cards, cheques and phone photos. Every sample is a clean, made-up picture.
- The Aadhaar QR signature. It needs a UIDAI certificate; without one the screen says the signature was not checked.
- Hindi and Gujarati text.
- Opening the program from another computer over HTTPS.

## 1. Your section 7 figures
I recalculated these with a separate throwaway script on 25-12-2026. **All agree with your brief**, subject to L2 and L3 in paper 03. This checks the arithmetic, not the law, and is not a test of the application.

| Test | Expected | Recalculated |
|---|---|---|
| PF, wages 40,000, Aug 2026 | 1,800 | Agrees |
| Sep 2026 PF wages / employee | 19,667 / 2,360 | Agrees |
| Oct 2026 employee / EPS / employer EPF | 3,000 / 2,083 / 917 | Agrees |
| 50% rule, Oct 2026 | 21,277 | Agrees (employer PF at 12% only) |
| Overtime, 10 hours | 2,000 | Agrees |
| ESI on 20,000 | 150 / 650 | Agrees |
| New regime: 12,00,000; 12,10,000; 13,00,000; 24,00,000; 51,00,000; 60,00,000 | nil; 10,400; 78,000; 3,12,000; 12,27,200; 15,78,720 | Agrees |
| Old regime: 5,00,000; 10,00,000 | nil; 1,17,000 | Agrees |
| 1,50,000 a month: annual / April | 1,50,800 / 12,567 | Agrees (March becomes 12,563) |
| HRA, Ahmedabad | 2,88,000 | Agrees |
| Gratuity, 10 years 7 months | 1,65,000 | Agrees |
| Leave, 270 days | 13 | Agrees if fractions are dropped; 14 if a half day rounds up |

Gujarat PT (12,000 nil; 12,001 is 200) is a direct slab reading and needs no recalculation.

Added figures: September 2026 EPS 1,638 and employer EPF 722 on wages of 40,000.

## 2. Phase 1: engines
- Every figure above, through the rule packs and not typed constants.
- Rule choice: state over central; day before, on and after a change; two changes in one month; missing rule stops with a clear error.
- 50% rule: exactly 50%, just over, PF capped and uncapped, iteration always settles.
- PF: age 58 inside a month, EPS no, full wages, admin minimum 500.
- ESI: crossing the limit mid-period, disability limit, daily wage 176 and 176.01, rounding up of 112.01.
- Time: joining and leaving mid-month, night shift across month end, split shift, work on weekly off, month end inside a week, no double overtime for the same hour under the daily and weekly rules.
- Tax: each slab edge, each surcharge edge with marginal relief, previous employer, mid-year opening figures, regime lock.
- Bonus set-on and set-off over four years; gratuity at 4y 11m, 5y, exactly 6 months, death, fixed-term one year.
- Property tests with random salaries: payslip always reconciles; tax never falls as income rises; engine never uses float.
- No database or web import in `engine/`; no statutory numbers in code.
- 2,000 employees through the engine, timed.

## 3. Phase 2: access, documents, identity
**Access and masking**
- For each non-Admin role, crawl every page, API reply and export for full made-up numbers: none found. Runs in every later phase too.
- Changing the address, request or report option does not unmask.
- Client A user, and client A administrator, cannot reach client B; repeated with the application filter switched off, to prove row-level security alone holds.
- Reveal needs reason and step-up login, ends after 30 seconds, and logs no full number.
- Lockout, forced password change, compulsory 2FA for Admin, CSRF, cookie flags, no default password.

**Aadhaar**
- Storage OFF: full number absent from database dump, files, logs and temporary folders.
- Storage ON: present only encrypted in the vault. Backup without keys reveals nothing. Key rotation keeps values readable.
- This replaces the 10(H) test that the number is never stored.

**Documents and bank**
- Clear, rotated, blurred and password-protected samples; the password is not stored.
- OCR value does not change the master before approval. Unclear bulk match goes to review.
- Wrong Verhoeff digit rejected; PAN fourth letter other than P rejected.
- Changing the document address does not open another employee's file. Renamed harmful file rejected.
- Enterer or uploader cannot verify bank details. Change resets to Pending.
- Photo has no location data after upload. Supervisor sees photo but no documents.

**Identity (section 12)**
- Leaver's code cannot be reused. Rejoiner keeps Person ID and gets a new Employment ID.
- Same PAN at two clients produces no link and no message.
- UAN keeps leading zeros and 12 digits; change needs reason, document and Admin.
- e-Shram number cannot reach the ECR. New ID type added as data works without code.

## 4. Phase 3: attendance and leave
Built and tested. Not tried: a real biometric device file, a real phone, and installing on a phone over HTTPS.

- Night, split and across-midnight times; a month end inside a week; work on a weekly off; joining, leaving and moving mid-month.
- A lock is refused while any day is unmarked, or a correction, leave or overtime entry is open. The database alone refuses a change in a locked month.
- The person who asks for a correction or leave cannot approve it. The person who recorded attendance or consent cannot approve that overtime.
- Changed attendance cancels an approved overtime entry. Overtime above the quarterly limit warns and is never cut.
- Device punches: repeated punches once only, night shifts, and a missing punch leaves the day unmarked.
- 270 days worked credits 13 days of leave; crediting twice adds nothing; year end carries 30 days plus refused leave.
- With `two_people` on an unmarked day blocks payroll. Locked month refuses edits. Supervisor limited to own location and never sees salary.
- Overtime without consent or approval blocks. Refused leave carries forward without limit.
- Mobile screens at 375 pixels wide (Playwright).

## 5. Phase 4: payroll and payment
- Payroll from saved attendance gives the section 7 figures. A raise, joining, leaving or move inside a month.
- Daily, hourly and piece rate from attendance; work on a weekly off is not paid twice.
- Supplementary run pays only the difference, once. Backdated raise, late entry, and an overpaid person left out.
- Unapproved entries, loans and declarations have no effect. Loan recovery stops at the balance.
- ESI cover continues inside a contribution period. Opening figures are used in TDS. Regime locks.
- Second person on the same page: own password and code, wrong tries lock, same person or two makers refused, each entry approved by the one who did not make it, a user without the right role or password can be made ready there, and people who stopped inside the month are recorded as left (`test_second_person.py`).
- PF and ESI challan: split by account, arrears apart, payments taken off, and the same totals as the returns and the dues.
- ECR has 11 fields; a missing UAN stops the file. ESI file opens and holds text cells.
- A file link fails for another user and after 15 minutes.
- One person (`test_one_person.py`, as delivered): one login goes from the sample files to an approved payroll as administrator, preparer and approver; an old draft with entries uploaded twice is finished; the same file is refused; one press works out and finishes the month although attendance, bank details, PAN and overtime consent are missing; a person without a salary is left out by name; a loan is recovered only as far as the pay allows; the month is run again and the earlier payslips stay unchanged and count nowhere; a paid payroll is not undone; the bank list shows blank boxes and its full version is for an administrator; mistakes can be taken back; bank and ID checks keep the second person; the setting brings the stricter rule back in services and database.
- With `two_people` on: preparer cannot approve, including as administrator and by direct request. Submission recalculates.
- Rule change after approval alters nothing.
- No cheque copy, or not verified: on hold and absent from the file. Bank change after approval: held.
- Ready + hold = net pay. Two simultaneous attempts to pay the same salary: one succeeds.
- Masked value in any filing or bank file: error. Only Admin generates; preview is masked.
- Tally journal balances; second export of a month refused.
- Full payroll for 2,000 employees, including saving, within 60 seconds.
- Saved times are shown in Indian time once, whatever the clock zone of the computer.

## 6. Phase 5
**Settlement.** Due date skips weekly offs and holidays. An exit before 21-11-2025 is refused. Wages 26,000 for 10 years 7 months gives 1,65,000 through the whole program.
- Gratuity and leave stay out of PF, ESI, professional tax and the 50% test. The exemption is shown separately and is not taxed.
- The last month is paid once: settlement first, regular payroll first, and a supplementary run afterwards.
- All loans are recovered, up to the money available. Attendance of the person closes on submission.
- The preparer cannot approve. The leave balance is nil after approval. Death: no five years needed, and payment on hold for the nominee.

**Leave encashment.** Year end and on demand make one waiting amount; it is paid once and taxed.

**Bonus.** Eligibility, minimum and maximum, set-on and set-off carried to the next year through the database. Paid once. A person who left is paid through a supplementary run. Disqualified persons get nothing, with a reason.

**Contract labour.** A bill is refused without PF and ESI proof. Contract workers are absent from payroll and from the licence count. A supervisor marks only the own location. The headcount and licence dates are checked.

**Self-service and privacy.** An employee's upload waits for HR. One employee cannot open another's document by changing the address. Reminders are not repeated within a week.
- A request is tracked to closure, by someone else. Erasure is refused under a legal hold and before the period ends; afterwards nothing personal is left, and the pay figures stay.
- Withdrawing consent removes the photo. Notices show in three languages, and a change makes a new version.

## 7. Phase 6
**Reports.** Header (run by, role, date and time, client) and MASKED or CONFIDENTIAL label on every report, on screen, in Excel and in PDF.
- A full report link fails after 15 minutes and for another user. The full actuarial file does not open without its password.
- Every report and download, for every non-Admin role, is searched for full numbers. A non-Admin cannot unmask by changing the address or form.
- Due dates: PF and ESI, tax for the last month of the year, a state without a rule. Days late, part payment, a wrong payment removed.
- Dues over six months: exactly six months is not "over"; a payment after the year end does not reduce the year-end figure.
- Actuarial data agrees with the gratuity page. The cost trend agrees with the approved payslips.

**Privacy records.** An alert appears on the first view above the limit, and nobody closes their own. A month is reviewed once, after it ends.
- Breach: deadline from the rule pack, late shown, affected people added once, notice on their page, not closed while someone is untold unless a reason is given.
- Another client's Admin sees none of it. No record can be deleted through the application login.

**Backup and restore.** Backup while the program runs; restore into an empty folder with only the keys folder copied; every table has the same rows; numbers, documents and the log chain can be read.
- Refused: a damaged or cut file, another installation's keys, a folder inside the data folder, a restore over existing records.
- The backup file holds no name, salary, number or key that can be read without the keys.

**Security.** Every address in the program is tried by every role, without login and for another client. Forms without the right origin, script in names, stolen or old sessions, guessing of passwords, oversized forms.

**Load.** 2,000 employees within 60 seconds, then 20 people at work at the same time, each opening a page every 8 seconds, one of them on the heaviest pages.

**Screens.** In Microsoft Edge at 375 pixels wide: no page is wider than the screen, nothing is blocked or in error, the app can be installed, and the offline page appears.

**Deployment.** HTTPS start with a certificate, secure cookie, plain HTTP refused. Client program: backup, restore to a new folder, licence texts included.
**Cannot be tried here:** Docker (not installed on this computer), a second computer, a real Windows Server.

## 8. Sign-up, one-time code, network and themes
- A person who signed up can do nothing until a firm administrator accepts them with a role. No other role sees or accepts them, and no other action switches them on. At most 50 wait at one time.
- The waiting message appears only with the right password. Refusing removes the account.
- Login by code alone: only after the user switches it on, never for an administrator even if the database row is changed, each code once, locked after five wrong codes.
- Network: off at first, HTTPS only, other host names refused, remembered, same certificate until the address changes, closed when switched off. Only a firm administrator opens the page.
- Trial licence: used only while no other licence is installed. A client's copy never holds one.
- Themes: all text and background pairs reach 4.5 to 1 in all four. Only a firm administrator can change the theme; it then applies to every page and user.
- Single EXE: unpacks, starts, starts again without unpacking, and leaves nothing running.
**Cannot be tried here:** a real phone, the browser's certificate warning on it, and the Windows firewall question.

## 9. The owner's changes of 26-12-2026
- **Six-digit code:** an administrator without it reaches every page. With the setting on, the old rule applies again. Switching it off needs the password.
- **Forgotten password:** the recovery code works once, sets the new password, ends all sessions and gives a new code. A wrong code counts towards the lock. The answers for a known and an unknown login are the same. A request is seen by administrators only. The link from the icon works once, for 15 minutes, for firm administrators only, and not when switched off.
- **Settings:** other roles are refused, on the screen and in the database.
- **One company:** a licence for one client shows no list of clients, asks for the company once, and refuses a second.
- **Masters:** every template reads back, is accepted by its own check with its sample row, and has instructions. Wrong values are named by row. Each role sees only its own kinds. Uploaded salaries wait for a second person.
- **Licence Maker:** a client gets a one-year key and a Word document; the same document works again on another computer; renewal keeps unused days; keys are made once, a wrong password is refused, the made app holds the public key and no private key, and its licence works in that app only.
- **No window:** the finished program starts without a console, stops when asked, leaves no database running, and a second start opens the running copy.

## Client program trial
Unit tests do not prove that the packed program starts. For each release, extract the ZIP and check: it starts without Python,
the setup code is needed (the program fills it in), two-factor login works, payroll is locked without a licence, a licence for another computer is refused, prior months run, a changed rule file is refused,
a signed one is accepted, a PAN and an Aadhaar picture are read,
a payroll is worked out, a report opens as Excel and PDF, the records are kept after a restart, a missing keys folder stops the program, and no database is left running.
