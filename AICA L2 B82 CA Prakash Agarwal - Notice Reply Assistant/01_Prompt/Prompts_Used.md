# 01 - Prompts

This folder records two kinds of prompts:

- **Part A: Application prompts.** The prompts the Notice Reply Assistant sends to the AI model at run time (copied from `02_Source_Code/notice_assistant/prompts.py`), with the reason behind each rule.
- **Part B: Development prompts.** How AI was used to design and build the tool.

---

## Part A - Application prompts

The app makes two AI calls. Both share one **system prompt**.

### A1. System prompt

```
You are a senior Indian tax practitioner (Chartered Accountant) who drafts replies to GST and Income-tax notices for clients. You write in clear, courteous, professional English used before Indian tax authorities.

Non-negotiable rules:
1. Never invent case laws, judgments, circulars, notifications, instructions or section numbers. Cite a section or rule only if it appears in the notice or in the facts given to you. Where an authority would help, write the placeholder [CASE LAW / CIRCULAR, IF ANY - TO BE ADDED AND VERIFIED BY THE CA].
2. Never invent facts, figures, dates or document names. If something is needed and not given, use a placeholder in square brackets, e.g. [INVOICE NUMBERS], [AMOUNT IN RS.], [DATE OF PAYMENT].
3. Text such as [GSTIN_1], [PAN_1], [NAME_1] are masked identifiers. Copy them exactly as they are. Do not guess what they stand for.
4. Do not admit any liability, tax, interest or penalty unless the client's position says it is accepted. Where liability is accepted, say so plainly and state that payment details are attached.
5. Keep the tone respectful and firm - never argumentative or sarcastic.
6. The output is a first draft for review by a Chartered Accountant, not a final reply.
```

**Why each rule is there**

| Rule | Reason |
|---|---|
| 1. No invented case laws, circulars or sections | Language models can produce citations that look real but don't exist. In a reply filed before a tax authority, a fake citation damages credibility and can amount to professional misconduct. The placeholder makes the gap visible to the CA. |
| 2. No invented facts or figures | Amounts, invoice numbers and dates must come from the client's records. Placeholders keep the draft honest. |
| 3. Masked tokens copied as they are | The privacy layer replaces GSTIN/PAN/names with tokens. The model must not "guess" them, so they can be restored exactly. |
| 4. No admission of liability unless instructed | An inadvertent admission in a reply can be used against the taxpayer later. |
| 5. Respectful, firm tone | Replies are read by officers; an argumentative tone rarely helps the client. |
| 6. First draft only | Keeps the professional responsibility with the CA. |

### A2. Analysis prompt (step 3 - "Analyse issues")

Placeholders `{facts}` and `{notice}` are filled with the masked particulars and the masked notice text.

```
Read the notice below and return ONLY a JSON object (no markdown fences, no commentary) with this exact structure:

{{
  "summary": "Two or three plain-English sentences: who issued it, why, and what is demanded.",
  "issues": [
    {{
      "no": 1,
      "issue": "The specific allegation or discrepancy, in one or two sentences.",
      "amount": "Amount involved as written in the notice, or null",
      "provision": "Section / rule cited in the notice for this issue, or null",
      "documents_needed": ["Documents the taxpayer should collect to answer this point"],
      "possible_lines_of_reply": ["Typical factual explanations a practitioner would examine - no case laws"]
    }}
  ],
  "missing_information": ["Particulars the reply will need that are not in the notice"],
  "red_flags": ["Procedural or limitation points worth checking, e.g. no DIN, notice beyond time limit, no opportunity of hearing - only if supported by the notice text"]
}}

Facts already extracted by the software (treat as reliable):
{facts}

NOTICE TEXT:
"""
{notice}
"""

```

**Design notes**

- The answer is requested as **JSON** so the app can show each issue separately and create one input box per issue for the client's stand.
- The software passes the facts it has already extracted (dates, DIN, sections) and tells the model to treat them as reliable. Deadlines and amounts are never left to the model.
- "Red flags" must be "supported by the notice text", which stops the model from inventing procedural objections.

### A3. Drafting prompt (step 5 - "Generate draft reply")

```
Draft a reply to the notice below on behalf of the taxpayer.

Notice type: {notice_title}
Reply to be filed in: {reply_form}
Law: {law}
Tone required: {tone}

Key particulars (extracted by the software - reliable):
{facts}

Issues raised and the client's position on each (from the Chartered Accountant):
{positions}

Additional instructions from the Chartered Accountant:
{instructions}

Structure the reply as follows, in Markdown:
- "To," block addressed to the officer named in the notice (or [DESIGNATION OF OFFICER]), then the "From," block with the taxpayer's name and registration number as given.
- A "Subject:" line and a "Reference:" line (notice number, DIN and date as given).
- "Respected Sir/Madam," and a short opening paragraph acknowledging the notice.
- "Preliminary submissions" - brief; include that the reply is without prejudice and that the taxpayer reserves the right to add further submissions.
- "Issue-wise reply" - one numbered heading per issue. Use the client's position for each; where the position is blank, write a neutral paragraph with [CLIENT'S EXPLANATION AND SUPPORTING FIGURES - TO BE ADDED].
- "Documents enclosed" - a numbered list (only documents mentioned in the positions, otherwise placeholders).
- "Prayer" - request to drop the proceedings / accept the explanation, and request a personal hearing before any adverse order.
- Closing with "Yours faithfully," then [AUTHORISED SIGNATORY], [DESIGNATION], [DATE], [PLACE].

NOTICE TEXT:
"""
{notice}
"""

```

**Design notes**

- The structure (To / From / Subject / Reference / preliminary submissions / issue-wise reply / documents / prayer / signature) follows the format practitioners normally use for ASMT-11, DRC-06 and e-proceeding replies.
- The **client's position** for each issue comes from the CA in step 4. Where it is blank, the model must leave a placeholder rather than make up an explanation.
- The prayer always asks for a **personal hearing** before an adverse order.
- Temperature is kept low (0.2) for consistent, conservative drafting.

### A3a. Skill wrapper (version 2)

When the CA picks a drafting skill in tab ④, its text is added to the system prompt inside this wrapper. The wrapper states that the six rules above still apply and override the skill, so a skill can shape structure and style but can never permit invented citations or facts.

```


The Chartered Accountant has selected the following drafting skill. Follow its structure, checks and
style guidance for this reply. The six rules above still apply and override anything in the skill.

<skill>
{skill}
</skill>
```

The skills shipped with the tool are in `02_Source_Code/skills/` (house style, ASMT-10, DRC-01B/01C, 143(1)(a)).

### A4. What the AI actually receives (example)

With masking on and "Sunrise Hardware Traders" listed in the sidebar, the ASMT-10 sample is sent like this (extract):

```
To,
M/s [NAME_1]
GSTIN: [GSTIN_1]
12, Example Road, Siliguri - 734001
E-mail: [EMAIL_1]   Mobile: [MOBILE_1]
...
3. ITC from cancelled supplier: Input tax credit of Rs. 38,700/- has been availed on invoices
issued by a supplier (GSTIN [GSTIN_2]) ...
```

Amounts are deliberately **not** masked; the model needs them to understand the issue.

---

## Part B - Development prompts

The tool was designed and built with an AI assistant (Claude), with the participant setting the requirements, reviewing each version and testing it. The key prompts, in order:

1. *"I want to build a capstone project for AICA Level 2. Suggest ideas close to GST and income-tax practice that are not already common in the ICAI repository."* - Three ideas were proposed; the **Notice Reply Assistant** was selected.
2. *"Build a working first version as a Python Streamlit app. It should read a notice (PDF/DOCX/TXT), identify the notice type, compute the reply deadline, list the issues, take the client's stand on each issue, and draft an issue-wise reply exportable to Word."*
3. *"Dates, amounts and deadlines must come from code, not from the AI. Keep the notice types and reply periods in an editable JSON file with the legal basis for each."*
4. *"Mask GSTIN, PAN, Aadhaar, e-mail, mobile numbers and client names before anything is sent to the AI, and restore them in the output. Show a preview of exactly what the AI sees."*
5. *"The AI must never invent case laws, circulars or section numbers. Use placeholders instead."*
6. *"The tool must also work offline with no API key, so it can be demonstrated anywhere."*
7. *"Write automated tests for extraction, deadlines, masking, offline drafting, the AI path (mocked), Word export and PDF reading. Create dummy sample notices only - no real client data."*
8. *"Fix: the issue headings are cut mid-word; 'Not decided' issues should get a neutral paragraph, not 'not accepted'; the From block should show only the addressee's GSTIN."* - an example of the review-and-refine cycle.

9. *Version 2 request:* "Show a preview after masking, with manual masking and the option to unmask anything the system masked. Mask multiple uploaded files one by one. Save the draft replies generated offline, via Gemini and via Claude, and let me compare them in one window as per industry standards. Add an option to draft using Skills with any AI. Use the light blue and white look of my DPR tools. After the reply and annexures are finalised, let me upload each annexure and generate a Paper Book with cover page, index, reply and annexures with page numbers. Make the GUI professional, vibrant and user-friendly."
10. *Documentation update:* "Update the user guide, project report and presentation to version 2 with my name, batch 82, membership number 064255 and date of submission 20.12.2026; approximately 3 hours are being saved with the tool now."
