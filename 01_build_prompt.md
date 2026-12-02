# Prompt 1 - Build prompt (used with Claude to design and build the solution)

**Tool:** Claude (Anthropic, paid plan), with file-analysis, web-search and code-execution tools.
**Role of the human:** Finance Manager - sets the requirement, supplies the anonymised cashflow workbook, reviews every result.
**Role of the AI:** Solution architect and developer; also produced the test data, the tests and the documentation.

---

## Opening prompt (exactly as typed by the participant)

> I have just one day to build my capstone project for my AI in ICAI (Institute of Chartered Accountants of India) Level 2 course. The requirements are as stated in the screenshot.
>
> My idea is to create an app or link or connector that will automatically update the working cashflow excel spreadsheet (maintained by the Assistant manager Finance, and used by me the Finance Manager) based on the payables input into the ERP /Tally software by the accountants. I am attaching the cashflow format for your reference.
>
> When one of the accountants posts an invoice or freelancer payment or admin payment into Tally or any other ERP software, the app / link / connector should recognize the payable and incorporate it into the cashflow based on the due date (standard payment period can be taken as 30 days)
>
> Please can you tell me which tools to use and how to create this. I have a paid version of Claude but please suggest other tools if they are better.

Attached with the prompt: a screenshot of the capstone requirements and the cashflow workbook (anonymised for the build).

## What Claude proposed in response

Claude recommended a read-only architecture: Tally (XML over HTTP) -> Python sync engine -> a feed tab in the existing workbook, with the cashflow picking the feed up through SUMIFS formulas, an exceptions list for anything doubtful, and a scheduler (Windows Task Scheduler, or n8n as the visual alternative). It then inspected the workbook, built the engine, a mock Tally, test data and tests, and drafted the documentation.

## Design principles Claude applied (derived from the brief above; the participant reviewed the results)

1. Tally is read-only for this solution - it must never change accountants' data.
2. Do not break the Assistant Manager's workbook: keep her tabs, formats and formulas; only add what is needed.
3. Treat unknowns as exceptions to review, not as silent assumptions. The 30-day rule is the fallback where Tally holds no credit period.
4. Everything must be testable without a live Tally, and the results must be independently verified.
5. Use only anonymised or fictitious data with the AI tool.

## Follow-up requests made during the build (as typed, lightly trimmed)

Earlier messages that supplied the requirements screenshot and the cashflow file and answered Claude's questions are not itemised here.

1. "can you tell me how to build it on n8n"
2. "now tell me how to demonstrate this as a video"
3. "can you or n8n create a demo company in Tally with relevant information needed to show this project live"
4. "can you give me the manual Tally import file for the 3 companies, as I want to do a manual import"
5. "lets do option 1 using the mock tally"
6. "lets use zapier instead of n8n" - then "then lets go back to n8n" and "you can remove the zapier. pleae update the project summary file"
7. "how do i get free credits in n8n"
8. "Please can you ensure that the workflow is working in n8n, so that I can demonstrate that easily in my video" (after n8n's Execute Command node returned no output on the Windows laptop; Claude proposed and built a local HTTP bridge)
9. "based on todays update, can you also update the files and give me an updated video script"

## Human review checklist (complete and tick before submission)

| Check | Why | Done |
|---|---|---|
| Re-add the open payables by hand from `Tally_Feed` and agree to the Sync Log (sync 1 = OMR 84,797.500 open) | AI arithmetic must be re-performed, not trusted | [ ] |
| Read the `Tally_Exceptions` tab line by line | Confirms the judgement calls (overdue, duplicates, default category) are the ones management would make | [ ] |
| Compare the XML request in `tally_cashflow_sync.py` with Tally's integration documentation and test once on a real company | The one part that could only be tested against a mock Tally | [ ] |
| Decide the policy on Tally invoices vs. the Assistant Manager's manual forecast (see Project Summary, section 7) | Business decision the AI cannot make | [ ] |
