# Prompts used to build IntimationCheck

This project was designed and built with the help of an AI assistant (Claude). These are the main prompts, in order.

## 1. Finding a project gap

> Look through the folders in the aiinicai/AICA-Level-2-Projects repository and suggest a capstone project idea for a CA that no existing folder already covers.

**Outcome:** a gap check over about 42,000 file names in about 1,057 folders found no project on section 143(1) intimations, refunds or rectification. The nearest work was a TDS demand tool, a tax litigation tracker and practice managers with due-date calendars. Idea chosen: *IntimationCheck, a Refund and Demand Tracker*.

## 2. Writing the specification

> Write a project brief for a tool that compares a filed ITR with the section 143(1) intimation and tracks the refund until it reaches the bank. Include objectives, screens, data fields, status rules with a Rs 10 rounding tolerance, a build plan and five test cases.

**Outcome:** the project brief (objectives, seven screens, five field groups, six statuses, five test cases A to E).

## 3. Building the app

> Build the project in Python with Streamlit. Keep the comparison logic in a separate module with no UI code, write unit tests for test cases A to E, add an Excel working paper export, a client note and a draft rectification request under section 154. Use only fictional data and no PAN.

**Outcome:** `02_Source_Code/` with the core module, Streamlit app, the first 13 unit tests (25 by the end of the project) and seven sample cases (two more cases, F and G, were added to cover "Refund pending" and "Refund received").

## 4. Rule table

> For each of the 18 heads compared, write a rule: the likely reason when the processed figure is adverse, the suggested action (accept, rectification under section 154, respond on the portal, or revised return) and the source the CA should check.

**Outcome:** the `RULES` table in `intimationcheck/core.py`, shown on the Rules screen and exported to Excel.

## 5. Reading the portal documents

> Typing the figures takes too long. Let me upload the ITR-V / ITR JSON and the intimation PDF downloaded from the income-tax website and have the tool compute from them. The PDFs are password-protected, so it should ask for the PAN and date of birth.

**Outcome:** `intimationcheck/importers.py` and the Upload documents screen. PAN and date of birth are held in memory only. A follow-up added a portal helper. A first version drove the browser automatically, but the portal answered "Permission Denied", so the helper now opens the portal in the CA's normal browser and watches the Downloads folder for the files.

> The ITR JSON already has the PAN and date of birth; use them to open the intimation PDF.

**Outcome:** the PAN and date of birth are read from the JSON (in memory only) and used as the PDF password, so nothing needs typing.

## 6. Documentation and submission

> Create everything needed to submit this project to the AICA-Level-2-Projects repository: README, user guide, project report, test evidence, presentation and a video script for a capstone video that shows my face and the technical content.

**Outcome:** the remaining folders of this submission.

## Human review

All AI output was reviewed by the author. The tax computations in the sample cases were checked by hand, and the rule table is flagged for review against the current Act before professional use.
