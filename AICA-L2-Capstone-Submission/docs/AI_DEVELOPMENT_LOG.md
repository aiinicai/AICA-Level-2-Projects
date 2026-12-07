# How AI was used to build this project

**AI tool:** Claude (Anthropic), used in a chat conversation on 24 November 2026.
**Approach:** The CA stated the business need and supplied the real report format. AI first assessed the risk, then proposed a design, then built and tested the extension.

## 1. Prompt and iteration log

| # | My prompt (plain language) | What AI did | Why it mattered |
|---|---|---|---|
| 1 | "If you develop a chrome extension which sends payment reminder from the pdf I upload with name, mobile number and amount then whatsapp blocks my number?" | Searched WhatsApp's policies and gave a risk assessment. Fully automatic sending through WhatsApp Web can get a number permanently banned. It compared three options: semi-manual (a person presses Send), the official WhatsApp Business API, and full automation. It advised against full automation. | I asked about the risk **before** building. The project's central design rule (the human always presses Send) comes from this step. |
| 2 | "This are all the clients who have interacted before and they are nearly 20-30. Payment reminder will happen biweekly" | Re-assessed using this context. Low volume and existing clients make the semi-manual approach low-risk and enough. It proposed the workflow: upload, review table, one-click chat with the message pre-typed, mark as sent, gap between messages. | The business context (volume, frequency, relationship) decided the design. The paid API was ruled out as unnecessary. |
| 3 | "This is the type of list I will be uploading" (with the real outstanding report PDF) | Inspected the PDF's text positions with pdf.js, then built the extension: Manifest V3 icon and page, PDF/CSV parser, grouping by mobile number, message templates, sent tracking, cooldown, local storage. | Building against the real report format rather than guessing. |

## 2. Testing done by AI during the build
- Parsed the real report: all 29 rows read correctly, including a name with a note, blank mobile numbers and shared numbers; the Grand Total row was ignored.
- Loaded the extension into a real Chrome browser, dropped the PDF, checked the cards, the generated message and the cooldown notice, and checked the browser console for errors.
- Found a layout bug (checkboxes stretched on combined cards) from a screenshot and fixed it.
- Flagged data problems in the report itself: missing mobile numbers, and one number listed against two clients in different groups.

## 3. Testing and use by me
- I installed the extension in Chrome and have used it with my firm's real outstanding report.
- For this submission I created a dummy report (`sample-data/`) with fictitious clients, so no client data is shared. The parser returns the same 10 clients and 9 messages from the PDF and the CSV.

## 4. Responsible AI and human oversight
- **Risk first:** AI was asked about platform-policy risk before any code was written, and the design follows that advice.
- **Human in the loop:** every message is reviewed and sent by a person. The tool never presses Send.
- **Data protection:** the extension processes the report locally. No client data goes to any server or AI service.
- **Verification:** AI could not test the final step (WhatsApp opening a chat) in its own environment and said so. I verified that step myself on my computer.
- **Known limitations:** it needs standard column names and WhatsApp must be signed in.
