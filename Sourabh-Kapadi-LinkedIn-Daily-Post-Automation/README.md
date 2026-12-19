# LinkedIn Daily Post Automation

Author: Sourabh Kapadi
Program: AICA Level 2 project

## What this project does

An n8n workflow that drafts, checks and publishes one LinkedIn post a day for a mutual fund distributor, with a human approval step on Telegram before anything goes live. The posts are investor education only.

## How it works

The workflow has three parts, all in LinkedIn_daily_post_project.json.

1. Draft at 10 AM. It reads past posts from a Google Sheet, picks the day's topic from a rotating list (Wednesday is an AMFI industry data post and Friday is a post on a current article), and asks an AI model to write the post. Google News headlines are passed in as context.
2. Compliance checks. A code step removes symbols LinkedIn can cut off, blocks posts that contain percentages, return promises, ranking claims, buy or sell recommendations or fund house names, and adds the registration line and the market risk disclaimer. A second AI model then fact checks the draft and can block it. The result is saved to the sheet and sent to Telegram with Approve and Skip buttons.
3. Post at 11 AM. The workflow posts the day's draft to LinkedIn if its status is ready or approved, then marks it as posted. A separate Telegram trigger records the Approve or Skip button taps in the sheet. News posts and tax topics need approval, and blocked drafts are never posted.

## Tools used

n8n, Google Sheets, Groq API for the AI models, Telegram bot, LinkedIn API, Google News RSS.

## How to run it

1. Import LinkedIn_daily_post_project.json into n8n.
2. Create your own credentials in n8n for Google Sheets, Groq (HTTP header auth), Telegram and LinkedIn. No keys or passwords are stored in the JSON file.
3. Point the Google Sheets nodes at your own sheet, which needs the columns date, post, status, reactions and note.
4. Set your firm name and registration number in the Check and add disclosure node, and your Telegram chat ID in the Send to Telegram and Decide nodes.
5. Activate the workflow.
