"""Google Gemini integration (REST API, no SDK needed).

The AI only re-words facts supplied by the user. Every AI paragraph is highlighted and
commented in the review copy so that the reviewer checks it.
"""
import requests

DEFAULT_MODEL = "gemini-2.5-flash"
URL = "https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent"

SYSTEM = ("You draft paragraphs for a Management Representation Letter given by the management of an Indian "
          "company to its statutory auditor under SA 580. Write in the first person plural ('We', 'The Company'), "
          "formal Indian English. Use ONLY the facts provided; never invent amounts, dates, names or legal "
          "references. If a fact is missing, write [to be confirmed]. Return one paragraph of plain text only, "
          "with no heading, numbering, quotation marks or commentary.")


class AIError(Exception):
    pass


def generate(api_key, prompt, model=DEFAULT_MODEL, timeout=60):
    if not api_key:
        raise AIError("No Gemini API key provided.")
    body = {"system_instruction": {"parts": [{"text": SYSTEM}]},
            "contents": [{"parts": [{"text": prompt}]}],
            "generationConfig": {"temperature": 0.2}}
    try:
        r = requests.post(URL.format(model=model), params={"key": api_key}, json=body, timeout=timeout)
    except requests.RequestException as exc:
        raise AIError(f"Could not reach Gemini: {exc}")
    if r.status_code != 200:
        raise AIError(f"Gemini returned HTTP {r.status_code}: {r.text[:300]}")
    try:
        text = r.json()["candidates"][0]["content"]["parts"][0]["text"]
    except (KeyError, IndexError, ValueError):
        raise AIError("Gemini returned an unexpected response.")
    return " ".join(text.strip().strip('"').split())


def caro_exception_prompt(clause, standard, details):
    return (f"CARO 2020 clause {clause}. The standard representation (applicable when there is no exception) is:\n"
            f"\"{standard}\"\n\nManagement has reported this exception:\n\"{details}\"\n\n"
            "Redraft the representation so that it correctly states management's position including the exception.")


def specific_matter_prompt(company, matter):
    return (f"Company: {company}.\nSpecific matter reported by the audit team:\n\"{matter}\"\n\n"
            "Draft one representation by management to the auditor covering this matter.")
