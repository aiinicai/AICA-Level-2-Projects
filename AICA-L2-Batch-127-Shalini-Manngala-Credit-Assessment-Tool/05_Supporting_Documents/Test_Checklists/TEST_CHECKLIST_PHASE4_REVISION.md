# Review checklist - v0.4.2 (Phase 4 revisions)

Install: save `ICAT_v0.4.2.zip` in Downloads, double-click `C:\ICAT\UPDATE.bat`. The first run may install one new library
(needs internet once). The tests should end with **passed** and the program starts.

## A. Documents (Documents page, customer: Al Noor Trading LLC)
1. Click a document, then **Save copy...** -> choose a folder -> Save. Answer Yes to open it. *Expected: the file opens from your folder.*
2. Click a document, then **Open file**. Edit it in Word and save. *Expected: nothing changes in the application; the stored document is untouched.*
3. Click a document, **Edit details**. Change the **Title** and the **File name**, click **Save details**. *Expected: the list shows the new title and file name.*
4. **Edit details** -> **Replace file...** -> choose a different file -> Yes. *Expected: the File column shows the new file name.*

## B. What the expired-document change means (plain words)
Al Noor's *Trade licence* expired on 2026-08-04. You will see:
1. On the Documents page for Al Noor: a **red notice** at the top saying "1 expired document ... will show a Medium red flag".
2. Credit Assessment -> **New assessment** for Al Noor -> tab **Red flags**: a Medium flag
   *"Document expired: Trade licence (Trade licence) on 2026-08-04."* It never changes the grade by itself; it only reminds the analyst.
3. To clear it: Documents -> select the licence -> Edit details -> enter the renewed expiry date -> Save. The red notice disappears,
   and a new assessment no longer shows the flag. (Assessments already Final keep what they showed when they were finalised.)

## C. Management Reports (new item in the left menu)
1. Open **Management Reports**. The table shows today's exceptions.
2. Create each report (3 buttons). Choose a folder, answer Yes to open: management report (Word and also try PDF),
   presentation (PowerPoint), exceptions report (Excel - try the filter arrows; Word; PDF).
3. Check the numbers agree with the Dashboard.

## D. Dashboard
1. Traffic-light tiles at the top, three doughnut charts, more tiles, three bar charts, customer table with a Status column.
2. Double-click: a doughnut segment, a bar, a tile, a table row. *Expected: the list opens; double-click an item to jump to it.*
3. Resize the window: the page should scroll, nothing cut off.
