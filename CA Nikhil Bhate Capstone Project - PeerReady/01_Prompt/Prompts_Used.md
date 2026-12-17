# Prompts used to build PeerReady

PeerReady was built with an AI coding assistant (Claude) in a conversational session, with Google Gemini as the
AI engine inside the app. The prompts are listed in order.

## A. Build prompts (participant → AI assistant)

1. *Idea selection*
   "I have to prepare and submit a capstone project for AI level II of ICAI. Please scan the ICAI DLS portal for previous
   projects and suggest at least 5 unique ideas which are not repeated in the previous submissions. Also make sure the
   complexity and work level expected from capstone level II project is maintained… Make sure the ideas are executable."
   → The assistant reviewed about 490 earlier AICA Level 2 submissions in the public GitHub archive and shortlisted
   ideas with no matching project. *Peer Review Readiness Assessor* was chosen.

2. *Plan*
   "Explain steps, tools to be used and how the base data will also be provided by you as input to the tools for demonstration."

3. *Checklist*
   "Build a self-assessment checklist for a practice unit based on the ICAI Peer Review Guidelines 2022, Form 1 Part B
   (General Controls based on SQC 1) – leadership, independence & ethics, acceptance & continuance, human resources,
   engagement performance, monitoring – plus engagement-file checks from SA 210, 220, 230, 300, 315, 320, 580, 700.
   Paraphrase; do not reproduce the ICAI questionnaire. Keep every numeric limit in a config file with its source and a
   'verify' flag."

4. *Synthetic data*
   "Generate a fictional practice unit (3 partners, 8 staff, 24 assurance engagements of 7 types over 3 years) with a QC
   manual, registers and engagement file indexes with messy file names. Seed realistic gaps (missing policies, late
   independence declarations, engagement letter after fieldwork, EQCR missing on a listed audit, MRL after report date,
   late UDIN, late file assembly, audit-ceiling breach, CPE shortfall) and record every seeded gap in an answer key."

5. *Application*
   "Build a Streamlit app: AI (Gemini via Google AI Studio key) maps the QC manual to requirements with verbatim
   evidence and classifies document names; the user reviews and corrects; a rules engine tests registers and engagement
   files, selects a risk-based reviewer-style sample, scores each SQC 1 element and produces a gap register, remediation
   plan, Word report and Excel workbook. It must run offline without a key and fall back safely if the AI fails."

6. *Testing*
   "Write pytest tests proving the full scan finds every gap in the answer key with no false positives, that human
   overrides and parameter changes flow into the result, and that reports are produced."

7. *Documentation*
   "Prepare the user guide, project report, test evidence, a 7-slide presentation and a 5-minute video script."

8. *More tools, kept simple*
   "Can you go back to the first version and add one or two tech features. Use features which do not need any credit
   consumption … and the project needs to be demonstrated easily in the video while not seeming to be too simple."
   → Chosen: **Action pack** (owner assignment, calendar reminders, draft e-mails, tracker plan) and the **PeerReady
   Tracker PWA** (installable, offline; imports the plan, exports progress that PeerReady reads back). No accounts, keys or
   credits. A cloud version (Supabase, local LLM, Apps Script, n8n) was prototyped and set aside because it needed set-up
   that would slow down the demonstration.

## B. Prompts used inside the app (sent to Gemini when the optional AI engine is on)

**QC manual mapping** (engine/ai.py → `map_manual_ai`)
> You are assisting an ICAI peer reviewer. Read the firm's Quality Control manual and, for EACH requirement, decide whether
> the manual contains a policy that addresses it. Return JSON … status "Present", "Partial" or "Missing" … evidence is a
> SHORT verbatim quote (max 40 words) from the manual … Do not invent text that is not in the manual.

**Document classification** (`classify_ai`)
> Classify each audit working-paper file name into exactly one evidence type. Allowed types: [...]. Use "other" for routine
> working papers … Return JSON object mapping each file name to its type.

**Executive summary** (`ai_summary`)
> Write a concise executive summary (150–220 words…) … Use ONLY the facts and numbers in the JSON. Do not change, round or
> add numbers. Do not give a peer review opinion; state that this is a self-assessment aid. End with the three most important actions.

## C. Claude Skill prompt
See `02_Source_Code/claude_skill/peer-review-readiness/SKILL.md`. It drafts missing QC policies, a partner memo and
file-lapse notes, strictly from the gap register.
