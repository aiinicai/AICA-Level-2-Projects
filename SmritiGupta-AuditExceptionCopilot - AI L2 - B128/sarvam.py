"""Talks to Sarvam AI to draft the audit observation (and a Hindi version).

Safety design:
  * Sarvam only receives the facts of ONE flagged entry. Vendor names are replaced by vendor IDs
    unless MASK_VENDOR=false. No PAN / bank details are ever sent.
  * After drafting, we check that the amount in the draft matches the real amount.
  * If there is no API key or the call fails, a built-in template is used so the workflow never stops.
"""
import json
import os
import re

import requests
from dotenv import load_dotenv

load_dotenv()

BASE = "https://api.sarvam.ai"
MODEL = os.getenv("SARVAM_MODEL", "sarvam-105b")  # check docs.sarvam.ai for the current model name
TRANSLATE_MODEL = os.getenv("SARVAM_TRANSLATE_MODEL", "mayura:v1")
MASK_VENDOR = os.getenv("MASK_VENDOR", "true").lower() != "false"

SYSTEM_PROMPT = """You are an internal audit assistant helping a Chartered Accountant.
Use ONLY the facts supplied. Do not invent amounts, dates, names or conclusions.
Do not conclude that fraud has occurred; describe the exception neutrally.
Write the observation in exactly this format, each heading on its own line:
Condition: (what was found, with entry id, date, vendor id and amount)
Criteria: (the control or rule expected)
Cause: To be determined by management.
Effect: (possible risk, in one sentence, worded as 'may'/'could')
Recommendation: (one or two practical actions)
Keep it under 120 words. Plain professional English."""


def _key():
    return os.getenv("SARVAM_API_KEY", "").strip()


def _facts(entry: dict) -> dict:
    f = {
        "entry_id": entry["entry_id"],
        "posting_date": entry["posting_date"],
        "document_date": entry["doc_date"],
        "vendor": entry["vendor_id"] if MASK_VENDOR else f'{entry["vendor_id"]} {entry["vendor_name"]}',
        "account": entry["account"],
        "amount_rs": entry["amount"],
        "created_by": entry["created_by"],
        "approved_by": entry["approved_by"],
        "exceptions_found": entry["reasons"],
        "control_expected": entry["criteria"],
    }
    return f


def _template(entry: dict) -> str:
    return (
        f"Condition: Entry {entry['entry_id']} dated {entry['posting_date']} for vendor {entry['vendor_id']} "
        f"of Rs {entry['amount']:,.2f} was flagged: {'; '.join(entry['reasons'])}.\n"
        f"Criteria: {' '.join(entry['criteria'])}\n"
        "Cause: To be determined by management.\n"
        "Effect: This may indicate a control weakness or an error in processing.\n"
        "Recommendation: Obtain supporting documents and confirm authorisation; correct or recover if required."
    )


def _amount_ok(text: str, amount: float) -> bool:
    """True if the real amount appears in the draft (in any common formatting)."""
    nums = re.findall(r"\d[\d,]*\.?\d*", text)
    cleaned = {n.replace(",", "").rstrip(".") for n in nums}
    candidates = {f"{amount:.2f}", f"{amount:.0f}", f"{amount:g}", f"{amount:.1f}"}
    return bool(cleaned & candidates)


def draft_observation(entry: dict) -> dict:
    """Returns {'text':..., 'source': 'sarvam'|'template', 'amount_check': bool, 'note': str}"""
    if not _key():
        return {"text": _template(entry), "source": "template", "amount_check": True,
                "note": "No SARVAM_API_KEY set - used built-in template"}
    try:
        text = ""
        for _attempt in range(3):  # the model sometimes spends its whole budget "thinking" and returns nothing
            r = requests.post(
                f"{BASE}/v1/chat/completions",
                headers={"api-subscription-key": _key(), "Content-Type": "application/json"},
                json={"model": MODEL, "temperature": 0.2, "max_tokens": 6000,
                      "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                                   {"role": "user", "content": json.dumps(_facts(entry), indent=1)}]},
                timeout=240)
            r.raise_for_status()
            text = (r.json()["choices"][0]["message"].get("content") or "").strip()
            if text:
                break
        if not text:
            raise ValueError("empty reply from model after 3 tries")
        text = re.sub(r"<think>.*?</think>", "", text, flags=re.S).strip()  # some models add reasoning tags
        ok = _amount_ok(text, entry["amount"])
        if not ok:
            return {"text": _template(entry), "source": "template", "amount_check": False,
                    "note": "Sarvam draft failed the amount cross-check - template used instead"}
        return {"text": text, "source": "sarvam", "amount_check": True, "note": ""}
    except Exception as e:  # network error, bad key, wrong model name...
        return {"text": _template(entry), "source": "template", "amount_check": True,
                "note": f"Sarvam call failed ({type(e).__name__}: {str(e)[:120]}) - template used"}


def translate(text: str, target="hi-IN") -> dict:
    if not _key():
        return {"text": "", "note": "No SARVAM_API_KEY set - translation skipped"}
    try:
        r = requests.post(
            f"{BASE}/translate",
            headers={"api-subscription-key": _key(), "Content-Type": "application/json"},
            json={"input": text[:1000], "source_language_code": "en-IN", "target_language_code": target,
                  "model": TRANSLATE_MODEL, "mode": "formal"},
            timeout=60)
        r.raise_for_status()
        return {"text": r.json().get("translated_text", ""), "note": ""}
    except Exception as e:
        return {"text": "", "note": f"Translation failed ({type(e).__name__}: {str(e)[:120]})"}

