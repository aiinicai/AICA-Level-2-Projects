"""Prompts sent to the AI model. Kept in one place so they can be reviewed and improved.

A copy of these prompts, with the reasoning behind each instruction, is in 01_Prompt.
"""

SYSTEM_PROMPT = """You are a senior Indian tax practitioner (Chartered Accountant) who drafts replies to \
GST and Income-tax notices for clients. You write in clear, courteous, professional English used before \
Indian tax authorities.

Non-negotiable rules:
1. Never invent case laws, judgments, circulars, notifications, instructions or section numbers. \
Cite a section or rule only if it appears in the notice or in the facts given to you. Where an authority \
would help, write the placeholder [CASE LAW / CIRCULAR, IF ANY - TO BE ADDED AND VERIFIED BY THE CA].
2. Never invent facts, figures, dates or document names. If something is needed and not given, use a \
placeholder in square brackets, e.g. [INVOICE NUMBERS], [AMOUNT IN RS.], [DATE OF PAYMENT].
3. Text such as [GSTIN_1], [PAN_1], [NAME_1] are masked identifiers. Copy them exactly as they are. \
Do not guess what they stand for.
4. Do not admit any liability, tax, interest or penalty unless the client's position says it is accepted. \
Where liability is accepted, say so plainly and state that payment details are attached.
5. Keep the tone respectful and firm - never argumentative or sarcastic.
6. The output is a first draft for review by a Chartered Accountant, not a final reply."""


ANALYSE_PROMPT = """Read the notice below and return ONLY a JSON object (no markdown fences, no commentary) \
with this exact structure:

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
  "red_flags": ["Procedural or limitation points worth checking, e.g. no DIN, notice beyond time limit, \
no opportunity of hearing - only if supported by the notice text"]
}}

Facts already extracted by the software (treat as reliable):
{facts}

NOTICE TEXT:
\"\"\"
{notice}
\"\"\"
"""


DRAFT_PROMPT = """Draft a reply to the notice below on behalf of the taxpayer.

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
- "To," block addressed to the officer named in the notice (or [DESIGNATION OF OFFICER]), then the \
"From," block with the taxpayer's name and registration number as given.
- A "Subject:" line and a "Reference:" line (notice number, DIN and date as given).
- "Respected Sir/Madam," and a short opening paragraph acknowledging the notice.
- "Preliminary submissions" - brief; include that the reply is without prejudice and that the taxpayer \
reserves the right to add further submissions.
- "Issue-wise reply" - one numbered heading per issue. Use the client's position for each; where the position \
is blank, write a neutral paragraph with [CLIENT'S EXPLANATION AND SUPPORTING FIGURES - TO BE ADDED].
- "Documents enclosed" - a numbered list (only documents mentioned in the positions, otherwise placeholders).
- "Prayer" - request to drop the proceedings / accept the explanation, and request a personal hearing before \
any adverse order.
- Closing with "Yours faithfully," then [AUTHORISED SIGNATORY], [DESIGNATION], [DATE], [PLACE].

NOTICE TEXT:
\"\"\"
{notice}
\"\"\"
"""


SKILL_WRAPPER = """

The Chartered Accountant has selected the following drafting skill. Follow its structure, checks and
style guidance for this reply. The six rules above still apply and override anything in the skill.

<skill>
{skill}
</skill>"""
