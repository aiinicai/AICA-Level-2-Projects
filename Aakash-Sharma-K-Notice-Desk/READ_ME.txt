NOTICE DESK (GST + INCOME TAX) - QUICK GUIDE

Start: double-click Setup_and_Run.bat. It needs Python and Google Chrome.

INCOME TAX  (click the "Income tax" tab at the top of the window)
1. Add client login, or Blank Excel > fill > Import Excel. Then delete the plain Excel.
2. Download notices > choose clients. In Chrome: check the secure access message,
   tick it, press Continue, and enter the OTP if asked. The app fills PAN and password.
3. If a notice is missed, open it in Chrome and press "Download this page".
4. Or use Add PDF notices for files you already have.
5. Mark reply filed / closed yourself; the app does not read this from the portal.
6. Email client creates a draft only. Nothing is sent.

GST  ("GST" tab)
Add client login > Download notices > type each CAPTCHA, press Login.

WHERE DATA IS KEPT
C:\Users\<you>\GSTNoticeDesk (income tax in its IncomeTax folder). Passwords are
encrypted with your master password. Downloaded PDFs are not encrypted.

DEMO (use this for the video)
Top right: More > Show demo (fictitious), then switch between the GST and Income tax tabs.

LIMITS
Income tax download has been tested only on a stand-in page, NOT on the live portal.
Dates, sections and demand are read by rules: check each notice.
Scanned PDFs are not read by the income tax section.
Use portal automation only with client consent; portals may restrict it.
Do not upload the data folder, client Excel or credentials.json to GitHub.

REPLY LIBRARY
Select a case > Draft reply. The app reads the notice, picks the replies for each point and opens a Word draft.
Adjournment makes a letter asking for more time.
Fill or delete every yellow item and check the law before filing. The last page is a checklist: delete it.

NOTICE TO CLOSURE
- Click a case, then "Manage case": documents to ask the client, request email draft,
  reply, hearing dates, order, appeal date, GST pre-deposit and appeal draft.
- "Diary" (top right) lists reply, hearing and appeal dates across cases.
- Check every date and amount; they depend on the date of service and the type of order.

GET CASE DOCUMENTS (Manage case > Get from portal)
- GSTR-3B, 1, 2B, 2A, 9, Form 26AS, AIS and TIS.
- With demo data it makes fictitious files.
- With real logins it opens the portal and files whatever you download under the right
  item. You open each page yourself; it does not click through the portal.
  This part has not been tested on the live portals.

SINGLE FILE PROGRAM (Windows)
- Double-click Build_EXE.bat once. It makes NoticeDesk.exe in "Notice Desk - Final", beside this folder.
- That one file runs on another Windows PC without Python or any other file.
- Google Chrome must be installed there for portal downloads.
- The file holds no client data. Data is kept in that user's home folder.
- The file is not digitally signed, so Windows may show a SmartScreen warning.
