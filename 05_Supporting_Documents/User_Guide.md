# CompliDesk AI – User guide

## Opening the app

- **Laptop:** double-click `04_Executable_Files\CompliDesk_PWA\Run_CompliDesk_PWA.bat`. Keep the black window open while you work. In Chrome or Edge, click the install icon in the address bar to get a desktop app.
- **Phone:** open your GitHub Pages link. Then:
  - Android: Chrome menu → **Install app**.
  - iPhone: Safari → Share → **Add to Home Screen**.
- On first start the app loads fictitious demo data. When you are ready for real work, go to **Settings → Clear all data**.

## Top bar

- **Company:** choose one client company or all of them.
- **Year:** choose one financial year or all years. Every screen follows this choice.
- **As-on date:** the date statuses are worked out on (today by default).

## Screens

| Screen | What to do |
|---|---|
| **Dashboard** | Tiles: overdue, within MCA relaxation, due in 30 days, non-compliant, fee running, and s.164(2) risk. Tap a tile to filter. **Mark filed / Record AGM / Mark signed** records the date. **Excel** downloads the calendar. |
| **Companies** | Add a company. Each company has these tabs: **Overview**, **Filings by year** (AGM and form dates), **Directors & KMP**, **Meetings**, and **Previous works**. |
| **Directors & KMP** (company tab) | **Appoint director / KMP**: choose an existing person or enter a new name and DIN, then the designation, date, and DIR-2/DIR-8. Each position also has **Change role**, **Cessation**, **Edit** and **Delete**. You can tick a Board meeting to add the matching resolution to its agenda. DIR-12 / MR-1 follow-ups appear automatically. |
| **Directors & KMP** (menu) | One record per person: DIN, KYC date, resident/woman director flags, and other directorships for the s.165 count. |
| **Meetings & minutes** | **New meeting**: company, type (BM/AGM/EGM), then date, chairperson, attendance and notice date. Open a meeting to **Add item** from the agenda library and fill in its details. **Notice & agenda** and **Minutes** create the documents; **Extract** on an item creates its certified true copy. **Copy to next year** rolls the meeting forward. |
| **Document editor** | Edit on the left; the formatted preview is on the right (on a phone, use the Edit/Preview tabs). **Save to works history**, **Word (.docx)**, **Copy**, **Print / PDF**. **Polish with local AI** appears only if AI is enabled in Settings. |
| **Board's report** | Choose the company and year, enter the financial figures, and add narrative only where it differs from the standard wording. **Reuse last year's text** copies last year's inputs. **Generate report** opens it in the editor. |
| **Works history** | All saved documents by company and year (**Open**, **Reuse**, **Word**, **Delete**), plus the work log. |
| **Rule book** | All provisions, the MCA relaxations table (add new circulars here), the agenda library and the statutes list. |
| **Settings** | Install the app, firm name and place, offline AI, **Backup** / **Restore backup**, load the demo data, clear all data. |

## Data and privacy

- Data is kept only in this browser on this device. Take a **Backup** regularly.
- To move data to another device or browser, use **Backup** and then **Restore** there.
- Clearing browser data for the site deletes the CompliDesk data, so take a backup first.

## Setting up the offline AI (optional)

1. Download LM Studio from lmstudio.ai and install it.
2. Search for and download a small instruct model (3B–8B parameters works on 8–16 GB RAM laptops).
3. Open the **Developer** tab and click **Start Server**. The default address is `http://localhost:1234`.
4. In CompliDesk AI, open **Settings**, tick **Enable offline AI**. The address `http://localhost:1234/v1/chat/completions` is already filled in. Click **Test local AI**, then **Save settings**.
5. **Ollama** users: use `http://localhost:11434/v1/chat/completions` and the model name (for example `llama3.2`).

Any address that is not localhost or 127.0.0.1 is refused, by design.

## Good practice

- Always review drafts before sending or filing them. The AI may only reword text; it is instructed never to change dates, numbers or sections, but check anyway.
- Confirm fee figures on the MCA21 fee calculator.
- Add new MCA fee-relaxation circulars in the **Rule book** (FY, form, relaxed-until date, reference); no code change is needed. After an amendment to the Act or Rules, update `js/law.js` and run `node tests/run_tests.js`.
