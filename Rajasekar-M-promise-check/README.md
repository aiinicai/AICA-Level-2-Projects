# Promise Check
**What you were told versus what your health policy says.**

AICA Level 2 Capstone Project (Individual)
Submitted by: CA M Rajasekar, Batch L2B124, Chengalpattu

**Live app:** https://promise-check.ai.studio

## Problem
Health policies are often bought on verbal assurances. The differences usually surface at the time of a claim, after the free-look period has passed.

## What the app does
1. The user records the promises made at the time of sale.
2. The user uploads the policy (text PDF).
3. Personal details are masked in the browser, and the user reviews the text before consenting to send it.
4. Each promise is marked TRUE, FALSE, CONDITIONAL or NOT FOUND, with the clause and page.
5. The app shows the free-look days remaining, answers follow-up questions and drafts a cancellation letter.

## Course learning applied
- Day 1: prompt design, use of an AI API, data confidentiality.
- Day 2: Google AI Studio and system instructions.
- Day 4: full-stack web app and deployment on the web.

## Safeguards
- Quoted clauses are checked in code against the policy text.
- The app has no login and no database.
- The API key is held on the server.

## Built with
Google AI Studio (Build mode), Gemini, PDF text extraction in the browser, published through AI Studio.

## How to try it
Open the live app and select **Try with a sample policy**. The sample is fictitious.

## How to run the code
1. Install Node.js and run `npm install`.
2. Set the environment variable `GEMINI_API_KEY` to your own key.
3. Run `npm run dev`.

## Limitations
- Health policies in English; scanned PDFs are not supported.
- Masking may not catch every personal detail.
- An explanatory tool, not insurance or legal advice.

## Planned enhancements
Policy comparison, investment-linked plans, Tamil and other Indian languages, scanned documents.
