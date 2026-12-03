# Privacy and data handling

Client notices carry PAN and other confidential details. The design keeps them on the user's computer.

| Step | Where the data goes |
|---|---|
| Reading a text PDF or pasted text | Inside the browser only. Not sent anywhere. |
| Drafting, tables, notes, status | Inside the browser. Saved in the browser's local storage on that computer. |
| Attachments | Only the file names are kept. |
| Word, text and work files | Created on the user's computer. |
| PDF and Excel libraries | Fetched from a public server only if no local copy exists. Only the library is fetched. |
| Optional: AI reading, AI web research | Sends what the user chooses to send to an AI service. Not for client notices. |
| Optional: search buttons | Open a search site with the issue text the user typed. |

**Safeguards for the optional features:** the research panel refuses to send an issue text that still contains a PAN, an e-mail address, a long number, or the assessee's name or identifiers. The "Built-in reader only" setting prevents any AI reading.

**For this repository:** all notices, names and PANs are fictitious. No real notice is included.
