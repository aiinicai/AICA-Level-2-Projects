SHARE TRACKER - how to use
==========================

Files in this folder
  share_tracker.py        the program (source)
  build_exe.bat           double-click ONCE to create ShareTracker.exe
  Shares 2026-2027.xlsx   your workbook (already updated with the 09-Oct-2026 Geojit purchase)
  Shares 2026-2027.xls    your original file - not changed

First time only
  1. Double-click build_exe.bat. It needs Python installed and internet for a few minutes.
  2. When it says Done, ShareTracker.exe is in this folder.

Every time you buy shares
  1. Save the Geojit PDF contract note in this folder (keep the password on - the program opens it).
  2. Close the Excel file.
  3. Double-click ShareTracker.exe, click "1. Read contract notes in folder".
     First time it asks for the PDF password and offers to remember it (stored encrypted,
     usable only by your Windows login).
  4. Check the table, click "2. Add to Excel".
     The program: saves a backup in the Backups folder, adds the purchase to
     'Purchase details', rebuilds 'Average price' and 'Status as on date', and fetches
     the closing price from NSE.

Dashboard
  After every update the program opens Dashboard.html in your browser (it is saved next to
  the Excel file; works offline). It shows profit/loss on your holdings, a chart per share,
  your holdings and the purchase history. The 'Open dashboard' button shows it any time.
  After changing share_tracker.py you must run build_exe.bat again to rebuild the .exe.
  When you close the dashboard, the Share Tracker window closes by itself a few seconds
  later. The dashboard page and the program talk only inside your own computer (address
  127.0.0.1); nothing goes to the internet. To turn this off, untick 'Close this window
  when I close the dashboard' in the window.

Broker views
  broker_views.json (same folder) holds the buy/hold/sell ratings and target prices shown
  on the dashboard, with dates and links. It is a snapshot from 25-Nov-2026 - the program does
  not go online for it (the only internet use is NSE closing prices). Ask Claude to refresh it
  after each quarter's results. Delete the file to hide the section. Not advice.

What it does with the numbers (same method as your sheet)
  Taxes = net amount payable on the contract note minus the trade value
          (brokerage + STT + GST + exchange + SEBI + stamp duty), shared between shares
          in proportion to trade value.
  A contract note already recorded (number shown in column I) is never added twice.
  Sales are not handled - a note containing a sale is skipped.

Internet use
  Only to nsearchives.nseindia.com for NSE's daily closing-price file (latest trading day).
  If NSE cannot be reached, the program asks you to type the closing price.

Note
  The ISINs in your old Status sheet were both INE002A01018; they are now corrected from the
  contract note (V-Guard INE951I01027, Waaree Energies INE377N01017).
