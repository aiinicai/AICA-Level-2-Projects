# Log of prompts used to build and refine the app

The tool was built with an AI assistant (Claude by Anthropic) through a series of requests from the CA. This log lists them in order. Entries marked "(summary)" are paraphrased; the rest are close to the exact words used.

| # | Request from the CA | What changed in the tool |
|---|---|---|
| 1 | A drafting-assistant brief for a point-wise reply to an Indian income-tax notice: inputs, five instructions, output fields (`01_Drafting_Prompt_system_prompt.md`) (summary) | The master drafting prompt, JSON output schema and a guardrail checker script |
| 2 | "You were with me in the course, suggest any project", then chose the first idea | Notice-reply drafting assistant chosen as the capstone project |
| 3 | "Can we make it in format that it shows each question of notice and give a proposed editable answer in the window itself for each query separately" | Query-by-query card layout with editable answers |
| 4 | "Does it have option to upload notices" | Notice upload added to the design |
| 5 | A screen specification: query number and page, attachments with annexure numbers, proposed reply with an enclosure sentence, review status Draft / Information required / Approved (summary) | Cards, annexure numbering, enclosure sentence, status and approval guard |
| 6 | "Will it run on desktop or laptop" | Browser-based design, no installation |
| 7 | Uploaded a sample notice and a sample reply | Real notice layout used to build and test the reader; reply format studied |
| 8 | "prepare a web based app on this" | Static web app |
| 9 | "Not this way. I want this to work as: 1) ask to upload a notice; 2) show each query or sub-query with proposed editable answer and space to insert table or use the table format given in the query; 3) space for attachment" | Rebuilt as an upload-first app with a built-in notice reader, table area and attachments |
| 10 | Reply format must follow the sample letter; do not reproduce the query; use the serial number of the query and "In response to Query No. ..., the assessee would like to submit that" | Letter format output |
| 11 | Letterhead taken from the notice; option for applicable / not applicable (ask for reason); option to reply later (one sentence listing those queries); ending paragraph as in the sample | Addressee, applicability choices, next-hearing sentence, closing paragraph |
| 12 | Option for "details submitted" or "details enclosed at page no. __ to __"; Save as Word not working; tables not coming properly | Enclosure option, real .docx writer, table headings editor |
| 13 | Questions on data secrecy: does the notice stay on my computer | Local-only design confirmed; offline option for the PDF library |
| 14 | Saved files named PAN_Assessment year_Section_notice date | File naming for .json, .docx and .txt |
| 15 | Officer name must not be the first line; "Kind Attn" officer name, optional, above the subject | Kind Attn line |
| 16 | Replies should address the specific query (for example, if bank statements are asked, the reply mentions them) | Query-specific starter answers; "Redraft from query" |
| 17 | The two buttons are not working; a web-search button that sends only the specific issue | Button feedback and undo; research panel with a privacy check |
| 18 | A dummy notice from a real one with names changed to ABCDE and PAN to PPPPPXXXXP, readable by the app | Demo 2 notice, a PDF and reader fixes for bilingual notices |
| 19 | Make the project comply with the repository upload guide and add the brief shown in another project | This submission folder |

Each change was tested before it was accepted; the results are in `05_Supporting_Documents/05_Automated_Test_Results.txt`.
