"""
ai_extractor.py - Sends document text to the OpenAI API and returns
structured company information with source references.

The AI only READS the documents. It does not decide legal applicability.
Every field is returned as "Pending CA review" until a CA approves it.
Document text is never written to logs by this module.
"""
import json
import os
import re

from dotenv import load_dotenv
from openai import OpenAI, OpenAIError

load_dotenv()

MAX_CHARS = 150_000  # safety limit on the amount of text sent in one call

# Field key -> description shown to the AI
FIELD_DEFINITIONS = {
    "company_name": "Company name",
    "cin": "Corporate Identity Number (CIN)",
    "pan": "PAN of the company",
    "date_of_incorporation": "Date of incorporation (format DD-MM-YYYY)",
    "company_type": "Company type (e.g. Private Limited Company)",
    "registered_office_address": "Registered office address",
    "financial_year": "Financial year covered by the financial statements (e.g. FY 2025-26)",
    "paid_up_share_capital": "Paid-up share capital, as at the end of the financial year",
    "turnover": "Turnover / revenue from operations for the financial year",
    "net_worth": "Net worth at the end of the financial year",
    "total_borrowings": "Total borrowings at the end of the financial year",
    "total_income": "Total income for the financial year",
    "employee_strength": "Number of employees",
    "gstin": "GSTIN",
    "gst_registration_type": "GST registration type (Regular, Composition, etc.)",
    "gst_registration_date": "GST registration date (format DD-MM-YYYY)",
    "gst_state": "State of GST registration",
    "principal_place_of_business": "Principal place of business (as per GST registration)",
    "additional_places_of_business": "Additional places of business (list of addresses)",
    "nature_of_business_activity": "Nature of business activity",
    "principal_products_services": "Principal products or services",
    "hsn_sac_codes": "HSN / SAC codes (list)",
}

# These fields are returned as plain numbers in INR lakh
MONETARY_FIELDS = {
    "paid_up_share_capital", "turnover", "net_worth", "total_borrowings", "total_income",
}

VALID_CONFIDENCE = {"High", "Medium", "Low"}
VALID_TYPES = {"direct", "calculated"}


def _build_system_prompt() -> str:
    field_lines = "\n".join(f'- "{key}": {desc}' for key, desc in FIELD_DEFINITIONS.items())
    monetary = ", ".join(sorted(MONETARY_FIELDS))
    return f"""You are an assistant that extracts company information from Indian corporate documents for a Chartered Accountant. Return ONLY one valid JSON object.

STRICT RULES
1. Never invent or guess information. If a value is not in the documents, set "value" to null.
2. Use only the supplied text. The text is divided into sections marked like === [file name | Page N] ===. Use those markers for source_document and source_location (for example "Page 7, Balance Sheet").
3. For monetary fields ({monetary}) give "value" as a plain number in INR LAKH (1 crore = 100 lakh). Put the wording as it appears in the document in "original_text".
4. "extraction_type" must be "direct" if the document states the value, or "calculated" if you derived it. For calculated values, explain the formula and the figures used in "calculation". If the document itself defines the calculation (for example a ratio definition), use that definition and say so. Otherwise use: total borrowings = long-term borrowings + short-term borrowings + current maturities of long-term borrowings; total income = revenue from operations + other income; net worth = shareholders' funds.
5. "confidence" must be "High", "Medium" or "Low". This is only an indication and is not proof of accuracy.
6. If the same field appears with different values in different places, put your best value in the field and describe the difference in "conflicts".
7. Put anything the document itself marks as an assumption, or anything you assumed, in "assumptions". Do not hide assumptions inside field values.
8. For list fields (additional_places_of_business, hsn_sac_codes, principal_products_services) "value" may be a JSON list of strings.
9. Identifiers marked dummy or fictional should still be extracted exactly as written.

OUTPUT FORMAT
{{
  "fields": {{
    "<field_key>": {{
      "value": <string | number | list | null>,
      "original_text": <string | null>,
      "source_document": <string | null>,
      "source_location": <string | null>,
      "confidence": "High" | "Medium" | "Low",
      "extraction_type": "direct" | "calculated",
      "calculation": <string | null>
    }}
  }},
  "assumptions": [ {{"item": "...", "detail": "...", "source_location": "..."}} ],
  "conflicts": [ {{"field": "...", "values": [{{"value": "...", "source_location": "..."}}], "note": "..."}} ],
  "other_information": [ {{"item": "...", "value": "...", "source_location": "..."}} ]
}}

"fields" must contain exactly these keys:
{field_lines}

"other_information" is for other relevant corporate facts such as directors, shareholding, statutory auditor, tax regime, MSME status, export activity, and applicability statements made in the documents (for example CSR, tax audit, internal financial controls)."""


def _build_user_text(documents: list) -> str:
    parts, total = [], 0
    for doc in documents:
        for unit in doc["units"]:
            block = f"=== [{doc['file_name']} | {unit['label']}] ===\n{unit['text']}\n"
            total += len(block)
            if total > MAX_CHARS:
                parts.append("[TEXT TRUNCATED: document too long]")
                return "\n".join(parts)
            parts.append(block)
    return "\n".join(parts)


def _normalise(raw: dict) -> dict:
    """Make sure every expected field exists and add verification status."""
    raw_fields = raw.get("fields", {}) if isinstance(raw, dict) else {}
    fields = {}
    for key in FIELD_DEFINITIONS:
        item = raw_fields.get(key) or {}
        confidence = item.get("confidence")
        ext_type = item.get("extraction_type")
        fields[key] = {
            "value": item.get("value"),
            "original_text": item.get("original_text"),
            "source_document": item.get("source_document"),
            "source_location": item.get("source_location"),
            "confidence": confidence if confidence in VALID_CONFIDENCE else "Low",
            "extraction_type": ext_type if ext_type in VALID_TYPES else "direct",
            "calculation": item.get("calculation"),
            "verification_status": "Pending CA review",
        }
    return {
        "fields": fields,
        "assumptions": raw.get("assumptions") or [],
        "conflicts": raw.get("conflicts") or [],
        "other_information": raw.get("other_information") or [],
    }


def check_formats(data: dict) -> list:
    """Deterministic checks of identifier formats (Python, not AI)."""
    f = data["fields"]
    warnings = []

    def val(key):
        v = f[key]["value"]
        return str(v).strip().upper() if v else None

    cin, pan, gstin = val("cin"), val("pan"), val("gstin")
    if cin and not re.fullmatch(r"[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}", cin):
        warnings.append("CIN does not match the standard 21-character CIN format.")
    if pan and not re.fullmatch(r"[A-Z]{5}\d{4}[A-Z]", pan):
        warnings.append("PAN does not match the standard format (AAAAA9999A).")
    if gstin and not re.fullmatch(r"\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]", gstin):
        warnings.append("GSTIN does not match the standard 15-character GSTIN format.")
    if pan and gstin and len(gstin) == 15 and gstin[2:12] != pan:
        warnings.append("Characters 3-12 of the GSTIN do not match the PAN.")
    if not data["fields"]["company_name"]["value"]:
        warnings.append("Company name was not found.")
    return warnings


def extract_company_data(documents: list) -> dict:
    """
    Main function. `documents` is a list of results from
    document_extractor.extract_text().
    Returns {"ok": bool, "data": dict or None, "warnings": list, "error": str or None}
    """
    api_key = os.getenv("OPENAI_API_KEY", "").strip()
    model = os.getenv("OPENAI_MODEL", "").strip()
    if not api_key or api_key.startswith("paste-your"):
        return {"ok": False, "data": None, "warnings": [],
                "error": "OPENAI_API_KEY is not set. Add it to the .env file."}
    if not model:
        return {"ok": False, "data": None, "warnings": [],
                "error": "OPENAI_MODEL is not set. Add it to the .env file."}
    if not any(doc.get("units") for doc in documents):
        return {"ok": False, "data": None, "warnings": [],
                "error": "No readable text was found in the documents."}

    try:
        client = OpenAI(api_key=api_key, timeout=180)
        response = client.chat.completions.create(
            model=model,
            response_format={"type": "json_object"},
            messages=[
                {"role": "system", "content": _build_system_prompt()},
                {"role": "user", "content": _build_user_text(documents)},
            ],
        )
        content = response.choices[0].message.content
        data = _normalise(json.loads(content))
    except json.JSONDecodeError:
        return {"ok": False, "data": None, "warnings": [],
                "error": "The AI did not return valid JSON. Please try again."}
    except OpenAIError as error:  # we deliberately do not print document text
        return {"ok": False, "data": None, "warnings": [],
                "error": f"OpenAI request failed ({type(error).__name__}). "
                         "Check your API key, credits and model name."}
    except Exception as error:
        return {"ok": False, "data": None, "warnings": [],
                "error": f"Unexpected error ({type(error).__name__})."}

    return {"ok": True, "data": data, "warnings": check_formats(data), "error": None}