SHARDUL HOUSE (DEMO): Payroll Simplified and Employee Services

THIS IS A DEMONSTRATION COPY
All employees, firms, clients, salaries, timings and identity details in it are
fictional. It keeps its data separately from any other copy of the software.

TO TRY IT
1. Right-click the zip file and choose "Extract All".
2. Open the folder and double-click "1 Start Shardul House".
   The first time, it downloads Python and the libraries (a few minutes).
3. Click "This computer is the server" and then Yes. (First time only.)
4. Open Payroll Simplified.    Password: Demo@2026
5. Open Employee Services.      Login name: aarav, meera, rohan, kavya,
                                farhan, priya or vikram
                                Password: Demo@1234 (the same for all)
   These are also shown on the main screen and the sign-in screens.
   Recovery key of Payroll, if the password is changed and forgotten:
   J56VV-MLRBS-6T6VQ-ZRPQN

WHAT IS IN THE DEMO
10 employees of 3 firms, April 2026 to 2 January 2027.
April to November 2026 are locked. See the salary slips, reports and bonus.
December 2026 is open, so that a month can be completed from start to finish:
  Employee times   a correction request and a Sunday worked wait for a decision
  Attendance       times arrive from Employee Services
  Salary           enter incentives if any, then lock the month

TO START THE DEMO AFRESH
Close the software, right-click its icon near the clock and stop the server.
Then delete the folder "Payroll Simplified Demo" (Settings > Password and
backup > Open data folder shows where it is) and start the software again.

A shortcut named "Shardul House Demo", with the logo, appears on the desktop.

TO MAKE THE EXE
Double-click "2 Build EXE". The EXE appears in the folder named EXE.
The EXE needs nothing else to run on another computer. It contains the demo data.

READING THE HANDWRITTEN REGISTER
1. Settings > Register reading: paste the API key from platform.claude.com
   and click "Save and test". The API account needs its own credit.
2. Attendance > Read handwritten register: choose the PDF and turn it upright.
3. Check the Excel sheet against the register, then import it.
Only the picture and employee names are sent. No salary, bank or identity details.

TIMINGS OF PAST MONTHS
Attendance > Import past timings reads the office's working-hours workbook
(Date, Day, In Time, Out Time, Total Time for each employee). Salary and leave
of the old months do not change.

SHORTFALL LEAVE
A running count of extra time (+) and short time (-) in days, separate from
annual leave. When you enter an incentive or a short hours deduction, the
software asks from where the counter should start again.

EMPLOYEE SERVICES
1. On the server computer open Payroll > Employee logins. Add the staff, the
   clients and the areas of work.
   A login name can be changed there at any time; the password stays the same.
2. The Server tab shows the computer name and the connection code.
   Run "3 Allow office computers (server only)" once on the server computer.
3. Copy only "Shardul House Demo.exe" to each employee's computer. Open it and type
   the computer name and the code once.
4. The server program runs as an icon near the clock. In this demo it starts
   when the software is opened, not when Windows starts. Right-click the icon to stop it, for example before deleting
   an old copy of the software.
5. A copy of all data is saved every day in the backup folder, under Daily.

WHERE YOUR DATA IS
Settings > Password and backup > Open data folder.
To move to another computer, make a backup here and choose
"Restore a backup" on the first screen there.

FILES
demo_data/                    the fictional demo data
main.py                       starts the software
payroll/engine.py             all leave, hours, salary and bonus rules
payroll/service.py            monthly work
payroll/database.py           storage
payroll/security.py           password and encryption
payroll/attendance_excel.py   the Excel attendance sheet
payroll/starter.py            loads the past months
payroll/reports.py            the reports
payroll/report_view.py        shows the reports on screen
payroll/slips.py              salary slips in PDF
payroll/register_reader.py    reads the handwritten register
payroll/ui/                   the screens
services/store.py             rules and storage of Employee Services
services/server.py            the server program
services/connection.py        how other computers talk to the server
services/ui/                  employee and office screens
