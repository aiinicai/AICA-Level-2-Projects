"""
===============================================================================
 MCA SECRETARIAL & BOARD RESOLUTION GENERATOR  —  Version 1.0
 AI-Powered Drafting | Privacy-First Architecture | ROC Compliance Assistance
 Developed by CA Himansu Sekhar Pati
 ICAI AI in Practice - AICA Level II Capstone Project
 (Independent project. Not an official ICAI product and not endorsed by ICAI.)
===============================================================================

HOW TO RUN
    pip install -r requirements.txt
    streamlit run mca_resolution_generator_v3.py
  or double-click "Start MCA Tool (Windows).bat".

ZERO-DATA-LEAKAGE DESIGN
    Steps 1-3 work only with the corporate event, company classification and
    anonymous templates containing {{PLACEHOLDERS}}. Only this anonymous
    information can ever be sent to an AI service.
    Step 4 collects company and transaction details on this computer.
    Step 5 fills the placeholders locally. Company data is never sent to AI,
    never written to disk, and is cleared when the session ends.

FILE MAP
    PART 1  Settings, utilities, Indian number formatting, amount in words
    PART 2  AI connection: Google Gemini (default), Sarvam AI, Claude, OpenAI or Ollama
    PART 3  Privacy guard
    PART 4  Corporate event library: the five supported events
    PART 5  Compliance roadmap engine
    PART 6  Document library and anonymous templates
    PART 7  Placeholder registry, local filling, derived values
    PART 8  Word document builder
    PART 9  User interface (six-step workflow)

IMPORTANT
    The statutory rules in PART 4 are maintained locally for assistance only.
    Verify sections, forms, time limits and exemptions against the current
    Companies Act, 2013, Rules, Secretarial Standards and MCA notifications.
"""

# =============================================================================
# PART 1  Settings and utilities
# =============================================================================
from __future__ import annotations

import sys
from pathlib import Path


def _start_if_double_clicked():
    """Double-clicking runs plain Python; start the Streamlit server instead."""
    try:
        from streamlit import runtime
    except ImportError:
        print("Streamlit is not installed. Open Command Prompt in this folder and run:\n"
              "    pip install -r requirements.txt")
        input("\nPress Enter to close...")
        sys.exit(1)
    if runtime.exists():
        return
    import subprocess
    import time as _t
    import webbrowser
    print("Starting MCA Secretarial & Board Resolution Generator...")
    print("Keep this window open while you work. Close it to stop the app.")
    proc = subprocess.Popen([sys.executable, "-m", "streamlit", "run", str(Path(__file__).resolve()),
                             "--server.headless", "true", "--server.port", "8501",
                             "--browser.gatherUsageStats", "false"])
    _t.sleep(4)
    webbrowser.open("http://localhost:8501")
    try:
        proc.wait()
    except KeyboardInterrupt:
        proc.terminate()
    sys.exit(0)


if __name__ == "__main__":
    _start_if_double_clicked()

import copy
import hashlib
import io
import json
import re
import zipfile
from datetime import date, datetime, time, timedelta

import pandas as pd
import streamlit as st
from docx import Document
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Inches, Pt, RGBColor

APP_TITLE = "MCA Secretarial & Board Resolution Generator"
APP_VERSION = "v3.0"
APP_TAGLINE = "AI-Powered Drafting (Gemini / Sarvam AI) | Privacy-First Architecture | ROC Compliance Assistance"
APP_AUTHOR = "Developed by CA Himansu Sekhar Pati"
APP_PROJECT = "ICAI AI in Practice — AICA Level II Capstone Project"

STEPS = [
    ("1", "Corporate event", "Select what the company intends to do"),
    ("2", "Compliance roadmap", "Approvals, forms and deadlines"),
    ("3", "Document templates", "Anonymous drafts with placeholders"),
    ("4", "Company details", "Entered locally, used once"),
    ("5", "Preview and review", "Filled documents, readiness check"),
    ("6", "Download", "Word, combined file and ZIP"),
]

TOKEN_RE = re.compile(r"\{\{\s*([A-Z][A-Z0-9_]*)\s*\}\}")
CIN_RE = re.compile(r"^[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}$")
CIN_ANY_RE = re.compile(r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b", re.I)
DIN_RE = re.compile(r"^\d{8}$")
PAN_RE = re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")
EMAIL_RE = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")
MOBILE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
EIGHT_DIGIT_RE = re.compile(r"(?<![\d,])\d{8}(?![\d,])")


def inr(value, decimals: bool = False) -> str:
    """Indian digit grouping: 2500000 -> 25,00,000."""
    try:
        n = float(str(value).replace(",", ""))
    except (TypeError, ValueError):
        return str(value)
    neg, n = n < 0, abs(n)
    whole = int(round(n)) if not decimals else int(n)
    s = str(whole)
    if len(s) > 3:
        head, tail, groups = s[:-3], s[-3:], []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        s = ",".join(groups) + "," + tail
    if decimals:
        s += f"{n - int(n):.2f}"[1:]
    return ("-" if neg else "") + s


_ONES = ["", "One", "Two", "Three", "Four", "Five", "Six", "Seven", "Eight", "Nine", "Ten",
         "Eleven", "Twelve", "Thirteen", "Fourteen", "Fifteen", "Sixteen", "Seventeen",
         "Eighteen", "Nineteen"]
_TENS = ["", "", "Twenty", "Thirty", "Forty", "Fifty", "Sixty", "Seventy", "Eighty", "Ninety"]


def _two(n: int) -> str:
    if n < 20:
        return _ONES[n]
    return _TENS[n // 10] + ("-" + _ONES[n % 10] if n % 10 else "")


def _three(n: int) -> str:
    h, r = divmod(n, 100)
    parts = []
    if h:
        parts.append(_ONES[h] + " Hundred")
    if r:
        parts.append(_two(r))
    return " ".join(parts)


def words_indian(n: int) -> str:
    """Integer to words in the Indian system: 2500000 -> Twenty-Five Lakh."""
    if n == 0:
        return "Zero"
    parts = []
    crore, n = divmod(n, 10_000_000)
    lakh, n = divmod(n, 100_000)
    thousand, n = divmod(n, 1000)
    if crore:
        parts.append((words_indian(crore) if crore > 99 else _two(crore)) + " Crore")
    if lakh:
        parts.append(_two(lakh) + " Lakh")
    if thousand:
        parts.append(_two(thousand) + " Thousand")
    if n:
        parts.append(_three(n))
    return " ".join(p for p in parts if p)


def rupees_in_words(value) -> str:
    """2500000.50 -> 'Twenty-Five Lakh and Paise Fifty'."""
    try:
        amt = round(float(str(value).replace(",", "")), 2)
    except (TypeError, ValueError):
        return ""
    rupees, paise = int(amt), int(round((amt - int(amt)) * 100))
    text = words_indian(rupees)
    if paise:
        text += f" and Paise {_two(paise)}"
    return text


def ordinal_date(d: date) -> str:
    n = d.day
    suf = "th" if 11 <= n % 100 <= 13 else {1: "st", 2: "nd", 3: "rd"}.get(n % 10, "th")
    return f"{n}{suf} {d.strftime('%B, %Y')}"


def fmt_time(t: time) -> str:
    s = datetime.combine(date.today(), t).strftime("%I:%M %p").lstrip("0")
    return s.replace("AM", "A.M.").replace("PM", "P.M.")


def slug(text: str, n: int = 40) -> str:
    return re.sub(r"[^A-Za-z0-9]+", "_", text).strip("_")[:n] or "Document"


def sig_of(obj) -> str:
    return hashlib.md5(json.dumps(obj, sort_keys=True, default=str).encode()).hexdigest()


def lines(text: str) -> list[str]:
    return [l.strip() for l in (text or "").splitlines() if l.strip()]


# =============================================================================
# PART 2  AI connection (configured from the sidebar)
# =============================================================================
# The provider, model and API key are chosen in the sidebar. The key is kept
# only in this session's memory; it is never written to disk.
# Optional libraries:  pip install anthropic / openai / google-genai / requests
#
# To change the default models, edit AI_DEFAULT_MODELS.

# -----------------------------------------------------------------------------
# >>> GEMINI API KEY <<<
# Easiest option: paste your Gemini key in the app's sidebar (AI configuration).
# Alternatively paste it between the quotes below. Remove it again before you
# share or submit this file, because anyone with the file could use your key.
# Get a free key at https://aistudio.google.com  ->  Get API key.
GEMINI_API_KEY = ""
GEMINI_DEFAULT_MODEL = "gemini-3.5-flash"

# >>> SARVAM AI API KEY <<<  (Indian LLM, https://dashboard.sarvam.ai -> API keys)
# Same rule: prefer the sidebar; if you paste it here, remove it before sharing.
SARVAM_API_KEY = ""
SARVAM_DEFAULT_MODEL = "sarvam-105b"
SARVAM_URL = "https://api.sarvam.ai/v1/chat/completions"
# -----------------------------------------------------------------------------

AI_PROVIDERS = ["Off — local templates only", "Gemini API", "Sarvam AI API", "Claude API", "OpenAI API", "Local model (Ollama)"]
AI_DEFAULT_MODELS = {"Claude API": "claude-sonnet-5-5", "Gemini API": GEMINI_DEFAULT_MODEL, "Sarvam AI API": SARVAM_DEFAULT_MODEL, "OpenAI API": "gpt-4.1-mini",
                     "Local model (Ollama)": "llama3.1"}


KEY_ENV = {"Claude API": ["ANTHROPIC_API_KEY"], "Gemini API": ["GEMINI_API_KEY", "GOOGLE_API_KEY"],
           "Sarvam AI API": ["SARVAM_API_KEY"], "OpenAI API": ["OPENAI_API_KEY"]}


def ai_settings() -> dict:
    return {"provider": st.session_state.get("p_ai_provider", AI_PROVIDERS[0]),
            "model": st.session_state.get("p_ai_model", ""),
            "key": st.session_state.get("ai_api_key", ""),
            "url": st.session_state.get("p_ai_url", "http://localhost:11434")}


def ai_enabled() -> bool:
    s = ai_settings()
    if s["provider"] == AI_PROVIDERS[0]:
        return False
    if s["provider"] in KEY_ENV and not s["key"]:
        import os
        if s["provider"] == "Gemini API" and GEMINI_API_KEY.strip():
            return True
        if s["provider"] == "Sarvam AI API" and SARVAM_API_KEY.strip():
            return True
        return any(os.getenv(e) for e in KEY_ENV[s["provider"]])
    return True


def _raw_ai_call(system_prompt: str, user_prompt: str, max_tokens: int = 4000) -> str:
    import os
    s = ai_settings()
    provider, model = s["provider"], (s["model"] or AI_DEFAULT_MODELS.get(s["provider"], ""))

    if provider == "Claude API":
        try:
            import anthropic
        except ImportError as e:
            raise RuntimeError("Run:  pip install anthropic") from e
        client = anthropic.Anthropic(api_key=s["key"] or os.getenv("ANTHROPIC_API_KEY"))
        msg = client.messages.create(model=model, max_tokens=max_tokens, system=system_prompt,
                                     messages=[{"role": "user", "content": user_prompt}])
        return "".join(b.text for b in msg.content if getattr(b, "type", "") == "text")

    if provider == "Gemini API":
        try:
            from google import genai
            from google.genai import types
        except ImportError as e:
            raise RuntimeError("Run:  pip install google-genai") from e
        key = s["key"] or GEMINI_API_KEY.strip() or os.getenv("GEMINI_API_KEY") or os.getenv("GOOGLE_API_KEY")
        if not key:
            raise RuntimeError("Paste your Gemini API key in the sidebar (AI configuration).")
        client = genai.Client(api_key=key)
        resp = client.models.generate_content(
            model=model, contents=user_prompt,
            config=types.GenerateContentConfig(system_instruction=system_prompt,
                                               response_mime_type="application/json",
                                               max_output_tokens=max_tokens * 2))
        return resp.text or ""

    if provider == "Sarvam AI API":
        try:
            import requests
        except ImportError as e:
            raise RuntimeError("Run:  pip install requests") from e
        key = s["key"] or SARVAM_API_KEY.strip() or os.getenv("SARVAM_API_KEY")
        if not key:
            raise RuntimeError("Paste your Sarvam AI API key in the sidebar (AI configuration).")
        r = requests.post(SARVAM_URL, timeout=300,
                          headers={"api-subscription-key": key, "Content-Type": "application/json"},
                          json={"model": model, "max_tokens": max_tokens * 3,
                                "messages": [{"role": "system", "content": system_prompt},
                                             {"role": "user", "content": user_prompt}]})
        if r.status_code != 200:
            raise RuntimeError(f"Sarvam AI returned {r.status_code}: {r.text[:300]}")
        text = r.json()["choices"][0]["message"].get("content") or ""
        return re.sub(r"<think>.*?</think>", "", text, flags=re.S)

    if provider == "OpenAI API":
        try:
            from openai import OpenAI
        except ImportError as e:
            raise RuntimeError("Run:  pip install openai") from e
        client = OpenAI(api_key=s["key"] or os.getenv("OPENAI_API_KEY"))
        resp = client.chat.completions.create(
            model=model, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system_prompt},
                      {"role": "user", "content": user_prompt}])
        return resp.choices[0].message.content or ""

    if provider == "Local model (Ollama)":
        try:
            import requests
        except ImportError as e:
            raise RuntimeError("Run:  pip install requests") from e
        r = requests.post(s["url"].rstrip("/") + "/api/chat", timeout=300, json={
            "model": model, "stream": False, "format": "json",
            "messages": [{"role": "system", "content": system_prompt},
                         {"role": "user", "content": user_prompt}]})
        r.raise_for_status()
        return r.json()["message"]["content"]

    raise RuntimeError("AI is switched off. Choose a provider in the sidebar.")


def call_ai_json(system_prompt: str, user_prompt: str, purpose: str) -> dict:
    """Privacy-checked AI call. Returns parsed JSON. Logs exactly what was sent."""
    problems = privacy_problems(system_prompt + "\n" + user_prompt)
    if problems:
        raise PermissionError("Blocked before sending: the request contains " + "; ".join(problems) + ".")
    st.session_state.setdefault("ai_log", []).append({
        "time": datetime.now().strftime("%H:%M:%S"), "purpose": purpose,
        "provider": ai_settings()["provider"], "sent": user_prompt})
    reply = _raw_ai_call(system_prompt, user_prompt)
    m = re.search(r"\{.*\}", reply or "", re.S)
    if not m:
        raise ValueError("The AI reply was not in the expected JSON format. Try again.")
    return json.loads(m.group(0))


# =============================================================================
# PART 3  Privacy guard
# =============================================================================
IDENTIFYING_TOKENS = {"COMPANY_NAME", "CIN", "REGISTERED_OFFICE", "COMPANY_EMAIL", "ACCOUNT_NUMBER",
                      "LEAVE_OF_ABSENCE", "ALLOTTEE_DETAILS", "PROPOSED_ALLOTTEES", "SHAREHOLDER_DETAILS",
                      "NEW_REGISTERED_OFFICE", "PROPOSED_COMPANY_NAME", "MEMBERS_PRESENT"}
IDENTIFYING_SUFFIXES = ("_NAME", "_DIN", "_ADDRESS", "_PRESENT", "_ABSENT", "_SIGNATORIES", "_USERS",
                        "_FRN", "_MEMBERSHIP_NO", "_SRN")
GENERIC_WORDS = {"director", "managing director", "chairman", "company secretary", "whole-time director",
                 "additional director", "independent director", "member", "members", "nil", "none"}


def session_identifiers() -> list[str]:
    """Company and person values entered locally in this session (names, CIN, DIN, addresses)."""
    vals = []

    def add(v):
        for line in str(v or "").splitlines():
            for piece in [line] + line.split(","):
                piece = piece.strip(" .;:-")
                if len(piece) >= 4 and piece.lower() not in GENERIC_WORDS:
                    vals.append(piece)

    for k, v in list(st.session_state.items()):
        if not isinstance(k, str) or not isinstance(v, str):
            continue
        if k.startswith("p_f_"):
            tok = k[4:]
            if tok in IDENTIFYING_TOKENS or tok.endswith(IDENTIFYING_SUFFIXES):
                add(v)
        elif k.startswith("p_sig_") and (k.endswith("_name") or k.endswith("_id")):
            add(v)
        elif k == "p_auth_people":
            add(v)
    name = str(st.session_state.get("p_f_COMPANY_NAME", "")).strip()
    for suf in ["private limited", "pvt. ltd.", "pvt ltd", "limited", "ltd."]:
        if name.lower().endswith(suf):
            core = name[: -len(suf)].strip(" ,.")
            if len(core) >= 4:
                vals.append(core)
            break
    return vals


def privacy_problems(text: str) -> list[str]:
    problems = []
    low = text.lower()
    if any(v.lower() in low for v in session_identifiers()):
        problems.append("company or person details entered in this session")
    for rx, what in [(CIN_ANY_RE, "a CIN"), (PAN_RE, "a PAN"), (EMAIL_RE, "an email address"),
                     (MOBILE_RE, "a mobile number"), (EIGHT_DIGIT_RE, "an 8-digit number (looks like a DIN)")]:
        if rx.search(text):
            problems.append(what)
    return problems


# =============================================================================
# PART 4  Corporate event library (local statutory rules)
# =============================================================================
# Each event lists its legal basis, approvals, forms, registers, documents and
# anonymous resolution text. Placeholders {{LIKE_THIS}} are filled in Step 5.
# "cond" on a form: "all", "public" (not for private companies), "private".
# Verify every entry against current law before relying on it.

def F(form, purpose, days, basis="board", cond="all"):
    return {"form": form, "purpose": purpose, "days": days, "basis": basis, "cond": cond}


def Q(key, text, kind="yesno", options=None, default=None, help=""):
    return {"key": key, "text": text, "kind": kind, "options": options or ["No", "Yes"],
            "default": default if default is not None else (options[0] if options else "No"), "help": help}


AUTH = ("FURTHER RESOLVED THAT {{AUTHORISATION_PHRASE}} to sign "
        "and submit all such forms, returns and documents, file the necessary e-form(s) with the Registrar "
        "of Companies and do all such acts, deeds, matters and things as may be necessary to give effect "
        "to this resolution.")
AUTH_GENERAL = ("FURTHER RESOLVED THAT {{AUTHORISATION_PHRASE}} to "
                "do all such acts, deeds, matters and things as may be necessary to give effect to this resolution.")
CTC_LINE = ("FURTHER RESOLVED THAT a certified true copy of this resolution, signed by any Director of the "
            "Company, be furnished to the concerned authorities, who may rely upon it.")
MGT14_PUB = "Filing of Board resolution under Section 179(3) / Rule 8 (not required for private companies)"
PVT_EXEMPT_117 = ("Private companies: Board resolutions under Section 179(3) need not be filed in MGT-14 "
                  "(Section 117(3)(g) exemption, Notification dated 5 June 2015).")
NOT_BY_CIRCULATION = ("Matters under Section 179(3) must be decided at a duly convened Board meeting, "
                      "not by circular resolution.")

EVENTS: dict[str, dict] = {}


def event(key, cat, label, **kw):
    base = dict(key=key, cat=cat, label=label, title=kw.pop("title", label), sections=[], rules=["Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
                board=True, members=None, meeting="", unanimous="", prior=[], exemptions=[], notes=[],
                forms=[], registers=[], attachments=[], post=[], questions=[], adjust=None, fields=[],
                br="", mr="", es="", note="", docs=[], moa="", aoa="", consent="", letter="", decl="")
    base.update(kw)
    if base["members"]:
        base["rules"] = base["rules"] + ["Secretarial Standard on General Meetings (SS-2)"]
    EVENTS[key] = base


# --------------------------------------------------------------------- helpers
def _add(rm, key, *items):
    for it in items:
        if it and it not in rm[key]:
            rm[key].append(it)


def _form(rm, form, purpose, days, basis="board"):
    if not any(f["form"] == form and f["purpose"] == purpose for f in rm["forms"]):
        rm["forms"].append({"form": form, "purpose": purpose, "days": days, "basis": basis})


def _need_members(rm, kind, meeting="EGM"):
    rm["members_required"] = True
    if rm["resolution_type"] != "Special resolution":
        rm["resolution_type"] = kind
    if not rm["meeting"] or rm["meeting"] == "Not required":
        rm["meeting"] = meeting


# ====================================================== The five corporate events
DIR_ATTACH = ["Consent to act as director in Form DIR-2", "Declaration of non-disqualification in Form DIR-8",
              "Disclosure of interest in Form MBP-1", "Proof of DIN and identity"]


def _adjust_additional(rm, ctx):
    if ctx["answers"].get("aoa_permits") == "No":
        _add(rm, "prior", "The Articles of Association must authorise the Board to appoint additional directors (Section 161(1)). Alter the Articles by special resolution first (Section 14).")
        _add(rm, "extra_docs", "altered_aoa")



APPOINT_ROUTES = ["By the Board as an Additional Director (Section 161(1))",
                  "By the members at a general meeting (Section 152)"]


def _adjust_appoint(rm, ctx):
    a = ctx["answers"]
    if a.get("route", APPOINT_ROUTES[0]) == APPOINT_ROUTES[1]:
        _need_members(rm, "Ordinary resolution", "AGM or EGM")
        rm["sections"] = ["Section 152 — appointment of directors",
                          "Section 160 — right of persons other than retiring directors to stand for directorship",
                          "Section 164 — disqualifications"]
        for f in rm["forms"]:
            f["basis"] = "members"
        if ctx["private"]:
            _add(rm, "exemptions", "Private companies: Section 160 (notice and deposit for candidature) does not apply (Notification dated 5 June 2015).")
        rm["notes"] = [n for n in rm["notes"] if "additional director holds office" not in n]
    else:
        _adjust_additional(rm, ctx)


event("appoint_director", "Directors", "Appointment of Directors",
      title="Appointment of director",
      sections=["Section 161(1) — appointment of additional director", "Section 164 — disqualifications"],
      rules=["Companies (Appointment and Qualification of Directors) Rules, 2014",
             "Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
      prior=["The appointee must hold a valid DIN with active KYC (DIR-3 KYC)."],
      notes=["An additional director holds office up to the date of the next AGM or the last date on which it should have been held, whichever is earlier."],
      forms=[F("DIR-12", "Particulars of appointment of director", 30, "board")],
      registers=["Register of directors and key managerial personnel (Section 170)"],
      attachments=DIR_ATTACH + ["Certified true copy of the resolution"],
      post=["Issue the letter of appointment", "File DIR-12 within 30 days of appointment", "Update the register of directors and KMP"],
      questions=[Q("route", "How is the director being appointed?", "select", APPOINT_ROUTES),
                 Q("aoa_permits", "Do the Articles of Association authorise the Board to appoint additional directors?", default="Yes",
                   help="Relevant only for appointment by the Board as an additional director.")],
      adjust=_adjust_appoint, br_board_only=True,
      fields=[("APPOINTEE_NAME", "Name of the proposed director", "text"), ("APPOINTEE_DIN", "DIN of the proposed director", "din"),
              ("APPOINTEE_DESIGNATION", "Category / designation", "select:Director|Non-Executive Director|Executive Director|Independent Director"),
              ("ROTATION_STATUS", "Liability to retire by rotation", "select:liable to retire by rotation|not liable to retire by rotation")],
      br=("RESOLVED THAT pursuant to Section 161(1) and other applicable provisions, if any, of the Companies Act, 2013 read with the "
          "rules made thereunder and the Articles of Association of the Company, {{APPOINTEE_NAME}} (DIN: {{APPOINTEE_DIN}}), who has "
          "consented to act as a director and is not disqualified under Section 164, be and is hereby appointed as an Additional "
          "Director of the Company with effect from {{BOARD_MEETING_DATE}}, to hold office up to the date of the next Annual "
          "General Meeting.\n" + AUTH),
      mr=("RESOLVED THAT pursuant to Section 152 and other applicable provisions, if any, of the Companies Act, 2013 read with the "
          "Companies (Appointment and Qualification of Directors) Rules, 2014, {{APPOINTEE_NAME}} (DIN: {{APPOINTEE_DIN}}), who "
          "has consented to act as a director and is not disqualified under Section 164, be and is hereby appointed as a "
          "{{APPOINTEE_DESIGNATION}} of the Company, {{ROTATION_STATUS}}.\n" + AUTH),
      es=("{{APPOINTEE_NAME}} (DIN: {{APPOINTEE_DIN}}) is proposed to be appointed as a {{APPOINTEE_DESIGNATION}} of the Company. "
          "The appointee has given consent in Form DIR-2 and a declaration in Form DIR-8 that he / she is not disqualified. "
          "The Board considers that the Company will benefit from the appointee's experience."),
      docs=["consent_letter", "appointment_letter", "declarations"], consent="director", letter="director", decl="director")

def _adjust_resign(rm, ctx):
    if ctx["answers"].get("below_minimum") == "Yes":
        _add(rm, "notes", "The number of directors will fall below the minimum under Section 149(1) (3 for public, 2 for private, 1 for OPC). Appoint a director promptly.")


event("resign_director", "Directors", "Resignation of Directors",
      title="Resignation of director",
      sections=["Section 168 — resignation of director"],
      rules=["Rules 15 and 16, Companies (Appointment and Qualification of Directors) Rules, 2014",
             "Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
      notes=["The resignation takes effect from the date the notice is received by the Company or the date specified by the director, whichever is later (Section 168(2))."],
      forms=[F("DIR-12", "Particulars of cessation of director (filed by the Company)", 30, "event"),
             F("DIR-11", "Notice of resignation (optional, by the director)", 30, "event")],
      registers=["Register of directors and key managerial personnel (Section 170)"],
      attachments=["Resignation letter", "Proof of dispatch of resignation"],
      post=["File DIR-12 within 30 days of receipt of resignation", "Disclose the resignation in the Board's report",
            "Inform banks and other authorities where the director was a signatory"],
      questions=[Q("below_minimum", "Will the number of directors fall below the statutory minimum?")],
      adjust=_adjust_resign,
      fields=[("RESIGNING_DIRECTOR_NAME", "Name of the director resigning", "text"), ("RESIGNING_DIRECTOR_DIN", "DIN", "din"),
              ("RESIGNATION_LETTER_DATE", "Date of the resignation letter", "date"),
              ("RESIGNATION_EFFECTIVE_DATE", "Effective date of resignation", "date")],
      br=("RESOLVED THAT the Board takes note of the resignation of {{RESIGNING_DIRECTOR_NAME}} (DIN: {{RESIGNING_DIRECTOR_DIN}}) "
          "from the directorship of the Company vide letter dated {{RESIGNATION_LETTER_DATE}}, with effect from "
          "{{RESIGNATION_EFFECTIVE_DATE}}, and places on record its appreciation of the services rendered during the tenure.\n" + AUTH))


def _adjust_capital(rm, ctx):
    if ctx["answers"].get("aoa_authorises") == "No":
        _add(rm, "prior", "The Articles of Association do not authorise the increase. Alter the Articles by special resolution under Section 14 at the same meeting, before the capital resolution.")
        _add(rm, "sections", "Section 14 — alteration of Articles")
        _form(rm, "MGT-14", "Filing of special resolution for alteration of Articles (Section 14)", 30, "members")
        _add(rm, "extra_docs", "altered_aoa")
        rm["resolution_type"] = "Ordinary resolution (capital) + Special resolution (Articles)"


event("increase_capital", "Share Capital", "Increase in Authorised Capital of the Company",
      title="Increase in authorised share capital",
      sections=["Section 61(1)(a) — alteration of share capital", "Section 64 — notice to Registrar", "Section 13 — alteration of Memorandum"],
      rules=["Companies (Share Capital and Debentures) Rules, 2014", "Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
      members="Ordinary resolution", meeting="EGM",
      notes=["An ordinary resolution suffices unless the Articles require a special resolution.",
             "Stamp duty and ROC fees are payable on the increase (state-specific stamp duty)."],
      forms=[F("SH-7", "Notice of alteration of share capital (Section 64)", 30, "members")],
      attachments=["Certified true copy of the members' resolution", "Notice of the general meeting with explanatory statement",
                   "Altered Memorandum of Association"],
      post=["File SH-7 within 30 days of the members' resolution", "Pay the applicable stamp duty and fees",
            "Replace Clause V in all copies of the Memorandum (Section 15)"],
      questions=[Q("aoa_authorises", "Do the Articles of Association authorise the increase of authorised share capital?", default="Yes")],
      adjust=_adjust_capital,
      fields=[("EXISTING_AUTHORISED_CAPITAL", "Existing authorised capital (Rs.)", "money"),
              ("PROPOSED_AUTHORISED_CAPITAL", "Proposed authorised capital (Rs.)", "money"),
              ("FACE_VALUE_PER_SHARE", "Face value per equity share (Rs.)", "money")],
      mr=("RESOLVED THAT pursuant to Sections 13, 61 and 64 and other applicable provisions, if any, of the Companies Act, 2013 and "
          "the rules made thereunder, the Authorised Share Capital of the Company be and is hereby increased from "
          "Rs. {{EXISTING_AUTHORISED_CAPITAL}}/- (Rupees {{EXISTING_AUTHORISED_CAPITAL_IN_WORDS}} Only) divided into "
          "{{EXISTING_NUMBER_OF_SHARES}} equity shares of Rs. {{FACE_VALUE_PER_SHARE}}/- each to Rs. {{PROPOSED_AUTHORISED_CAPITAL}}/- "
          "(Rupees {{PROPOSED_AUTHORISED_CAPITAL_IN_WORDS}} Only) divided into {{PROPOSED_NUMBER_OF_SHARES}} equity shares of "
          "Rs. {{FACE_VALUE_PER_SHARE}}/- each, by the creation of {{ADDITIONAL_NUMBER_OF_SHARES}} new equity shares of "
          "Rs. {{FACE_VALUE_PER_SHARE}}/- each ranking pari passu in all respects with the existing equity shares.\n"
          "FURTHER RESOLVED THAT Clause V of the Memorandum of Association of the Company be and is hereby substituted by the following:\n"
          "\"V. The Authorised Share Capital of the Company is Rs. {{PROPOSED_AUTHORISED_CAPITAL}}/- (Rupees "
          "{{PROPOSED_AUTHORISED_CAPITAL_IN_WORDS}} Only) divided into {{PROPOSED_NUMBER_OF_SHARES}} equity shares of "
          "Rs. {{FACE_VALUE_PER_SHARE}}/- each.\"\n" + AUTH),
      es=("The present Authorised Share Capital of the Company is Rs. {{EXISTING_AUTHORISED_CAPITAL}}/-. To accommodate future "
          "issue of shares, the Board proposes to increase it to Rs. {{PROPOSED_AUTHORISED_CAPITAL}}/- and to alter Clause V of "
          "the Memorandum of Association accordingly. The approval of the members is required under Sections 13 and 61 of the "
          "Companies Act, 2013."),
      docs=["altered_moa"],
      moa=("V. The Authorised Share Capital of the Company is Rs. {{PROPOSED_AUTHORISED_CAPITAL}}/- (Rupees "
           "{{PROPOSED_AUTHORISED_CAPITAL_IN_WORDS}} Only) divided into {{PROPOSED_NUMBER_OF_SHARES}} equity shares of "
           "Rs. {{FACE_VALUE_PER_SHARE}}/- each, with power to increase or reduce the capital and to divide the shares into "
           "several classes in accordance with the provisions of the Companies Act, 2013."),
      moa_title="Altered Capital Clause (Clause V) of the Memorandum of Association")

ALLOT_FIELDS = [("NUMBER_OF_SHARES", "Number of equity shares", "int"),
                ("FACE_VALUE_PER_SHARE", "Face value per share (Rs.)", "money"),
                ("ISSUE_PRICE_PER_SHARE", "Issue price per share (Rs.)", "money")]



def _adjust_rights(rm, ctx):
    a = ctx["answers"]
    if a.get("capital_ok") == "No":
        _add(rm, "prior", "The authorised capital is not sufficient. Increase it first (Section 61, members' resolution and SH-7) before allotment.")
    if a.get("unsubscribed") == "Yes":
        _add(rm, "notes", "Unsubscribed shares may be disposed of by the Board in a manner not disadvantageous to the shareholders and the Company (Section 62(1)(a)(iii)).")
    if ctx["listed"]:
        _add(rm, "notes", "Listed company: rights issues are also governed by the SEBI (ICDR) Regulations, 2018.")


event("rights_allotment", "Share Capital", "Allotment of Shares on Rights Issue",
      title="Allotment of equity shares on rights basis",
      sections=["Section 62(1)(a) — further issue of shares to existing shareholders", "Section 39 — allotment of securities",
                "Section 56(4) — delivery of share certificates", "Section 179(3)(c) — issue of securities"],
      rules=["Rule 12, Companies (Prospectus and Allotment of Securities) Rules, 2014",
             "Companies (Share Capital and Debentures) Rules, 2014",
             "Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
      notes=["The rights offer must remain open for not less than 15 days and not more than 30 days (Section 62(1)(a)(i)).",
             "Private companies may keep a shorter period if 90% of the members consent in writing or electronically (Notification dated 13 June 2017).",
             "The letter of offer must be dispatched at least three days before the offer opens (Section 62(2)).",
             "The right of renunciation applies unless the Articles provide otherwise.", NOT_BY_CIRCULATION],
      exemptions=[PVT_EXEMPT_117],
      forms=[F("PAS-3", "Return of allotment", 15, "board"), F("MGT-14", MGT14_PUB, 30, "board", "public")],
      registers=["Register of members in Form MGT-1 (Section 88)", "Register of share certificates"],
      attachments=["List of allottees", "Copy of the letter of offer", "Certified true copy of the Board resolution for allotment",
                   "Proof of receipt of application money"],
      post=["File PAS-3 within 15 days of allotment", "Issue share certificates in Form SH-1 within two months of allotment",
            "Credit shares in demat form where required (Rule 9B for private companies other than small companies)",
            "Update the register of members"],
      questions=[Q("capital_ok", "Is the authorised capital sufficient for this allotment?", default="Yes"),
                 Q("unsubscribed", "Were any shares not taken up by the shareholders or renouncees?")],
      adjust=_adjust_rights,
      fields=[("RIGHTS_RATIO", "Rights entitlement ratio (e.g. 1 equity share for every 2 held)", "text"),
              ("RECORD_DATE", "Record date for entitlement", "date"),
              ("OFFER_OPENING_DATE", "Offer opening date", "date"), ("OFFER_CLOSING_DATE", "Offer closing date", "date")]
             + ALLOT_FIELDS +
             [("ALLOTTEE_DETAILS", "Allottees and number of shares (one per line)", "multiline")],
      br=("RESOLVED THAT pursuant to Sections 39 and 62(1)(a) and other applicable provisions, if any, of the Companies Act, 2013 read "
          "with the rules made thereunder, and in terms of the letter of offer for the rights issue in the ratio of {{RIGHTS_RATIO}} to "
          "the equity shareholders as on the record date {{RECORD_DATE}}, which remained open from {{OFFER_OPENING_DATE}} to "
          "{{OFFER_CLOSING_DATE}}, {{NUMBER_OF_SHARES}} equity shares of Rs. {{FACE_VALUE_PER_SHARE}}/- each at an issue price of "
          "Rs. {{ISSUE_PRICE_PER_SHARE}}/- per share (including a premium of Rs. {{PREMIUM_PER_SHARE}}/- per share), aggregating "
          "Rs. {{TOTAL_ISSUE_AMOUNT}}/- (Rupees {{TOTAL_ISSUE_AMOUNT_IN_WORDS}} Only), fully paid up, be and are hereby allotted to the "
          "following persons:\n{{ALLOTTEE_DETAILS}}\n"
          "FURTHER RESOLVED THAT the said shares shall rank pari passu in all respects with the existing equity shares of the Company.\n"
          "FURTHER RESOLVED THAT the share certificates be signed by two Directors, or by a Director and the Company Secretary, in "
          "accordance with Rule 5(3) of the Companies (Share Capital and Debentures) Rules, 2014.\n"
          "FURTHER RESOLVED THAT {{AUTHORISATION_PHRASE}} to file the return of allotment in Form PAS-3 with the Registrar of "
          "Companies, update the register of members and do all such acts as may be necessary to give effect to this resolution."))

def _adjust_objects(rm, ctx):
    if ctx["answers"].get("public_money") == "Yes":
        _add(rm, "prior", "The company has raised money from the public through a prospectus with unutilised money: pass the special resolution by postal ballot, publish the details in newspapers and give dissenting shareholders an exit opportunity (Section 13(8)).")
    _add(rm, "notes", "Check whether the resolution must be passed through postal ballot (Section 110 read with Rule 22).")
    if ctx["sec8"]:
        _add(rm, "prior", "Section 8 company: prior approval of the Central Government is required to alter the Memorandum (Section 8(4)).")


event("change_objects", "Company Structure", "Change in Object Clause of the Company",
      title="Alteration of the object clause of the Memorandum of Association",
      sections=["Section 13(1) and (9) — alteration of Memorandum", "Section 4(1)(c) — objects"],
      rules=["Rule 32, Companies (Incorporation) Rules, 2014", "Secretarial Standard on Meetings of the Board of Directors (SS-1)"],
      members="Special resolution", meeting="EGM",
      forms=[F("MGT-14", "Filing of special resolution for alteration of objects (Section 117)", 30, "members")],
      attachments=["Certified true copy of the special resolution", "Notice with explanatory statement", "Altered Memorandum of Association"],
      post=["File MGT-14 within 30 days with the altered Memorandum", "The alteration takes effect on registration by the Registrar (Section 13(9))",
            "Update GST / other registrations if the business activity changes"],
      questions=[Q("public_money", "Has the company raised money from the public through a prospectus with any amount still unutilised?")],
      adjust=_adjust_objects,
      fields=[("EXISTING_OBJECT_CLAUSE", "Existing object clause", "multiline"),
              ("PROPOSED_OBJECT_CLAUSE", "Proposed object clause", "multiline"),
              ("REASON_FOR_ALTERATION", "Reason for alteration", "multiline")],
      mr=("RESOLVED THAT pursuant to Section 13 and other applicable provisions, if any, of the Companies Act, 2013 read with the rules "
          "made thereunder, and subject to the approval of the Registrar of Companies, the object clause of the Memorandum of "
          "Association of the Company be and is hereby altered by substituting the existing clause with the following:\n"
          "\"{{PROPOSED_OBJECT_CLAUSE}}\"\n" + AUTH),
      es=("The Company proposes to alter its object clause for the following reasons: {{REASON_FOR_ALTERATION}} The existing object "
          "clause reads: \"{{EXISTING_OBJECT_CLAUSE}}\". Alteration of the Memorandum requires the approval of the members by a special "
          "resolution under Section 13 of the Companies Act, 2013. A copy of the existing and altered Memorandum is available for inspection."),
      docs=["altered_moa"], moa="III. The objects to be pursued by the Company on its incorporation are:\n{{PROPOSED_OBJECT_CLAUSE}}",
      moa_title="Altered Object Clause (Clause III) of the Memorandum of Association")


EVENT_CATEGORIES: dict[str, list[str]] = {}
for _k, _e in EVENTS.items():
    EVENT_CATEGORIES.setdefault(_e["cat"], []).append(_k)

CLASSIFICATIONS = ["Private Limited Company", "Public Limited Company", "Listed Company", "One Person Company",
                   "Section 8 Company", "Small Company", "Government Company"]


# =============================================================================
# PART 5  Compliance roadmap engine
# =============================================================================
def make_ctx(classes: list[str], answers: dict) -> dict:
    c = set(classes)
    opc = "One Person Company" in c
    public = "Public Limited Company" in c or "Listed Company" in c
    return {"classes": c, "answers": answers, "opc": opc, "public": public,
            "private": ("Private Limited Company" in c or opc) and not public,
            "listed": "Listed Company" in c, "small": "Small Company" in c,
            "sec8": "Section 8 Company" in c, "govt": "Government Company" in c}


def classification_errors(classes: list[str]) -> list[str]:
    c, errs = set(classes), []
    if not ({"Private Limited Company", "Public Limited Company", "One Person Company"} & c or "Listed Company" in c):
        errs.append("Select Private, Public or One Person Company.")
    if "Private Limited Company" in c and ("Public Limited Company" in c or "Listed Company" in c):
        errs.append("A company cannot be both private and public / listed.")
    if "One Person Company" in c and ({"Public Limited Company", "Listed Company"} & c):
        errs.append("A One Person Company is a private company; it cannot be public or listed.")
    if "Small Company" in c and ({"Public Limited Company", "Listed Company", "Section 8 Company"} & c):
        errs.append("A small company must be a private company that is not a Section 8 company (Section 2(85)).")
    return errs


GENERAL_QUESTIONS_BOARD = [Q("short_notice_board", "Is the Board meeting proposed at shorter notice (less than 7 days)?")]
GENERAL_QUESTIONS_MEMBERS = [Q("short_notice_members", "Is the general meeting proposed at shorter notice (less than 21 clear days)?")]


def build_roadmap(ev: dict, classes: list[str], answers: dict) -> dict:
    ctx = make_ctx(classes, answers)
    rm = {
        "event": ev["key"], "title": ev["title"],
        "sections": list(ev["sections"]), "rules": list(ev["rules"]),
        "board_required": ev["board"], "members_required": bool(ev["members"]),
        "resolution_type": ev["members"] or "Not required",
        "meeting": ev["meeting"] or ("Not required" if not ev["members"] else "EGM"),
        "unanimous": ev["unanimous"] or "Not required (simple majority of directors present)",
        "prior": list(ev["prior"]), "exemptions": [x for x in ev["exemptions"] if x != PVT_EXEMPT_117 or ctx["private"]],
        "notes": list(ev["notes"]),
        "forms": [{k: v for k, v in f.items() if k != "cond"} for f in ev["forms"]
                  if f["cond"] == "all" or (f["cond"] == "public" and not ctx["private"]) or (f["cond"] == "private" and ctx["private"])],
        "registers": list(ev["registers"]), "attachments": list(ev["attachments"]), "post": list(ev["post"]),
        "extra_docs": list(ev["docs"]),
    }
    if ev["adjust"]:
        ev["adjust"](rm, ctx)

    a = answers
    if rm["board_required"] and a.get("short_notice_board") == "Yes":
        _add(rm, "notes", "Board meeting at shorter notice (urgent business): at least one independent director, if any, must be present; "
                          "otherwise decisions are final only on ratification by at least one independent director (proviso to Section 173(3)).")
    if rm["members_required"] and a.get("short_notice_members") == "Yes":
        _add(rm, "notes", "Shorter notice: for an AGM, consent of at least 95% of the members entitled to vote; for any other general "
                          "meeting, consent of a majority in number of members holding at least 95% of the paid-up voting share capital (Section 101(1)).")
        _add(rm, "extra_docs", "shorter_consent")
    if ctx["listed"]:
        _add(rm, "notes", "Listed company: make the disclosures required under the SEBI (LODR) Regulations, 2015 (prior intimation and outcome of the meeting).")
        if rm["members_required"]:
            _add(rm, "notes", "E-voting is mandatory (Section 108 read with Rule 20).")
    if ctx["opc"]:
        _add(rm, "notes", "One Person Company: a resolution may be passed by entry in the minute book signed and dated by the member (Section 122(3)); "
                          "with one director, Board resolutions may be entered in the minute book (Section 173(5) / Section 122(4)).")
    if ctx["small"]:
        _add(rm, "notes", "Small company: at least one Board meeting in each half of the calendar year with a gap of not less than 90 days (Section 173(5)).")
    if ctx["sec8"]:
        _add(rm, "notes", "Section 8 company: check the licence conditions and the exemptions available to Section 8 companies.")
    if ctx["govt"]:
        _add(rm, "notes", "Government company: check the exemptions under the Notification dated 5 June 2015 and the directions of the administrative ministry.")

    _add(rm, "registers", "Minutes books of Board and general meetings (Section 118)")
    if rm["board_required"]:
        _add(rm, "post", "Circulate draft Board minutes to all directors within 15 days of the meeting (SS-1)",
             "Sign the Board minutes within 30 days of the meeting (SS-1)")
    if rm["members_required"]:
        _add(rm, "post", "Sign the general meeting minutes within 30 days of the meeting (SS-2)")
    _add(rm, "post", "Update all applicable statutory registers", "File all e-forms within the due dates in the ROC checklist")
    return rm


def roadmap_questions(ev: dict, rm: dict) -> list[dict]:
    qs = list(ev["questions"])
    if rm["board_required"]:
        qs += GENERAL_QUESTIONS_BOARD
    if rm["members_required"]:
        qs += GENERAL_QUESTIONS_MEMBERS
    return qs


ROADMAP_LIST_FIELDS = [("sections", "Applicable sections of the Companies Act, 2013"),
                       ("rules", "Applicable Rules and Secretarial Standards"),
                       ("prior", "Prior approvals and conditions"), ("exemptions", "Applicable exemptions"),
                       ("notes", "Points to note"), ("registers", "Statutory registers to be updated"),
                       ("attachments", "Supporting documents and attachments"), ("post", "Post-resolution compliance")]
RESOLUTION_TYPES = ["Not required", "Ordinary resolution", "Special resolution",
                    "Ordinary resolution (capital) + Special resolution (Articles)"]
MEETING_TYPES = ["Not required", "EGM", "AGM", "AGM or EGM"]


# =============================================================================
# PART 6  Document library and anonymous templates
# =============================================================================
# Template markup (kept simple so users can edit it):
#   # Title            centred, bold, upper case
#   ## Heading         bold heading
#   !! Paragraph       bold, upper case, justified (meeting identification paragraph)
#   ~~ Text            centred
#   >> Text            right aligned
#   - Item             bullet
#   | a | b |          table row (first row is the header)
#   @@SIG Name|Designation|ID    signature (one line per signatory)
#   ---PAGE---         page break
#   **bold** inside any line
DOC_LIBRARY = {
    "board_notice":      {"title": "Board Meeting Notice", "group": "Board meeting", "header": True},
    "board_agenda":      {"title": "Board Meeting Agenda", "group": "Board meeting", "header": True},
    "notes_agenda":      {"title": "Notes to Agenda", "group": "Board meeting", "header": True},
    "board_resolution":  {"title": "Board Resolution", "group": "Board meeting", "header": True},
    "board_attendance":  {"title": "Board Meeting Attendance Sheet", "group": "Board meeting", "header": True},
    "board_minutes":     {"title": "Board Meeting Minutes", "group": "Board meeting", "header": True, "draft": "board"},
    "ctc_board":         {"title": "Certified True Copy of Board Resolution", "group": "Board meeting", "header": True, "draft": "board"},
    "gm_notice":         {"title": "AGM/EGM Notice", "group": "General meeting", "header": True},
    "explanatory":       {"title": "Explanatory Statement under Section 102", "group": "General meeting", "header": True},
    "shorter_consent":   {"title": "Shorter Notice Consent", "group": "General meeting", "header": False},
    "members_resolution": {"title": "Members' Resolution", "group": "General meeting", "header": True},
    "gm_attendance":     {"title": "AGM/EGM Attendance Sheet", "group": "General meeting", "header": True},
    "proxy_form":        {"title": "Proxy Form (MGT-11)", "group": "General meeting", "header": True},
    "gm_minutes":        {"title": "AGM/EGM Minutes", "group": "General meeting", "header": True, "draft": "members"},
    "ctc_members":       {"title": "Certified True Copy of Members' Resolution", "group": "General meeting", "header": True, "draft": "members"},
    "altered_moa":       {"title": "Altered MOA", "group": "Charter documents", "header": True},
    "altered_aoa":       {"title": "Altered AOA", "group": "Charter documents", "header": True},
    "consent_letter":    {"title": "Consent Letter", "group": "Letters and declarations", "header": False},
    "appointment_letter": {"title": "Appointment Letter", "group": "Letters and declarations", "header": True},
    "declarations":      {"title": "Declarations", "group": "Letters and declarations", "header": False},
    "roc_checklist":     {"title": "ROC Compliance Checklist", "group": "Checklists", "header": True},
    "post_checklist":    {"title": "Post-Meeting Action Checklist", "group": "Checklists", "header": True},
}


def doc_title(key: str, rm: dict | None = None) -> str:
    if key.startswith("custom_"):
        return st.session_state.get("custom_docs", {}).get(key, "Custom document")
    t = DOC_LIBRARY[key]["title"]
    if key == "members_resolution" and rm:
        t = "Special Resolution" if "Special" in rm["resolution_type"] and "Ordinary" not in rm["resolution_type"] else "Ordinary Resolution"
        if "+" in rm["resolution_type"]:
            t = "Ordinary and Special Resolutions"
    if key == "ctc_members" and rm:
        t = "Certified True Copy of " + doc_title("members_resolution", rm)
    if key == "gm_notice" and rm:
        t = ("AGM" if rm["meeting"] == "AGM" else "EGM" if rm["meeting"] == "EGM" else "AGM/EGM") + " Notice"
    if key == "gm_minutes" and rm:
        t = ("AGM" if rm["meeting"] == "AGM" else "EGM" if rm["meeting"] == "EGM" else "AGM/EGM") + " Minutes"
    if key == "altered_moa":
        ev = EVENTS.get(st.session_state.get("p_event", ""), {})
        t = ev.get("moa_title") or "Altered MOA"
    return t


def recommended_docs(ev: dict, rm: dict) -> list[str]:
    docs = []
    if rm["board_required"]:
        docs += ["board_notice", "board_agenda", "notes_agenda", "board_resolution", "board_attendance", "board_minutes", "ctc_board"]
    if rm["members_required"]:
        docs += ["gm_notice"]
        if ev["es"] and not (ev["key"] == "dividend" or rm["meeting"] == "AGM" and ev["key"] in ("appoint_auditor", "convene_agm")):
            docs += ["explanatory"]
        if "shorter_consent" in rm["extra_docs"]:
            docs += ["shorter_consent"]
        docs += ["members_resolution", "gm_attendance", "proxy_form", "gm_minutes", "ctc_members"]
    for d in ["altered_moa", "altered_aoa", "consent_letter", "appointment_letter", "declarations"]:
        if d in rm["extra_docs"]:
            if d == "altered_moa" and ev["key"] == "change_ro" and not rm["members_required"]:
                continue
            docs.append(d)
    docs += ["roc_checklist", "post_checklist"]
    return docs


# ---------------------------------------------------------------- items
def _lc(t: str) -> str:
    """Lower-case a title but keep {{PLACEHOLDERS}} intact."""
    return re.sub(r"\{\{[a-z0-9_]+\}\}", lambda m: m.group(0).upper(), t.lower())


def _kind(rm) -> str:
    return "Special Resolution" if rm["resolution_type"].startswith("Special") else "Ordinary Resolution"


def board_items(ev: dict, rm: dict) -> list[tuple[str, str]]:
    """(title, resolution text) for each Board item of the event."""
    items = []
    title = ev["title"]
    br = "" if (rm["members_required"] and ev.get("br_board_only")) else ev["br"]
    if br:
        items.append((title, br))
    elif rm["members_required"]:
        items.append((title, f"RESOLVED THAT the proposal for {_lc(title)} be and is hereby approved and recommended to the members "
                             f"for their approval by way of {'a Special' if _kind(rm).startswith('Special') else 'an Ordinary'} Resolution, "
                             "and the draft resolution and explanatory statement placed before the Board be and are hereby approved."))
    if rm["members_required"]:
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        if ev["key"] not in ("convene_agm", "convene_egm"):
            items.append((f"Convening of {mtg}",
                          f"RESOLVED THAT pursuant to Sections {'96' if rm['meeting'] == 'AGM' else '100'}, 101 and 102 and other applicable "
                          "provisions, if any, of the Companies Act, 2013, the {{MEMBERS_MEETING_NUMBER}} " + mtg + " of the members of "
                          "the Company be held on {{MEMBERS_MEETING_DATE}} at {{MEMBERS_MEETING_TIME}} at {{MEMBERS_MEETING_VENUE}} to "
                          f"transact the business relating to {_lc(title)}, and the draft notice along with the explanatory statement "
                          "placed before the Board be and is hereby approved.\n"
                          "FURTHER RESOLVED THAT any Director or the Company Secretary of the Company be and is hereby authorised to sign and "
                          "issue the notice to the members, directors and auditors and do all acts necessary for convening the meeting."))
    return items


def members_items(ev: dict, rm: dict) -> list[tuple[str, str, str]]:
    """(title, resolution kind, text) for the general meeting."""
    if not rm["members_required"]:
        return []
    items = []
    if ev["key"] == "increase_capital" and "altered_aoa" in rm["extra_docs"]:
        items.append(("Alteration of Articles of Association", "Special Resolution",
                      "RESOLVED THAT pursuant to Section 14 and other applicable provisions, if any, of the Companies Act, 2013, the Articles "
                      "of Association of the Company be and are hereby altered as follows:\n\"{{AOA_ALTERATION_TEXT}}\"\n" + AUTH))
        kind = "Ordinary Resolution"
    else:
        kind = _kind(rm)
    items.append((ev["title"], kind, ev["mr"] or "{{MEMBERS_RESOLUTION_TEXT}}"))
    return items


def _sig_for_company():
    return "For {{COMPANY_NAME}}\n{{SIGNATURE_BLOCK}}\nDate: {{SIGNING_DATE}}\nPlace: {{SIGNING_PLACE}}"


def _header_block():
    return ""


def local_template(key: str, ev: dict, rm: dict) -> str:
    """Anonymous template for one document, using only placeholders."""
    bitems, mitems = board_items(ev, rm), members_items(ev, rm)
    title = ev["title"]
    T = []
    add = T.append

    if key == "board_notice":
        add("# Notice of Meeting of the Board of Directors")
        add(">> Date: {{BOARD_NOTICE_DATE}}")
        add("To,\nAll the Directors of {{COMPANY_NAME}}")
        add("Dear Sir / Madam,")
        add("NOTICE is hereby given, pursuant to Section 173(3) of the Companies Act, 2013 and Secretarial Standard-1, that the "
            "{{BOARD_MEETING_SERIAL_NO}} Meeting of the Board of Directors of {{COMPANY_NAME}} will be held on "
            "{{BOARD_MEETING_DATE}} at {{BOARD_MEETING_TIME}} at {{BOARD_MEETING_VENUE}} ({{BOARD_MEETING_MODE}} mode) to "
            "transact the business set out in the agenda enclosed with this notice.")
        add("Directors who wish to participate through video conferencing or other audio-visual means are requested to inform the "
            "Company in advance, so that the necessary arrangements can be made.")
        add("You are requested to make it convenient to attend the meeting.")
        add("By order of the Board")
        add(_sig_for_company())
        add("Enclosures: Agenda and notes to agenda")

    elif key == "board_agenda":
        add("# Agenda")
        add("~~ for the {{BOARD_MEETING_SERIAL_NO}} Meeting of the Board of Directors to be held on {{BOARD_MEETING_DATE}} at {{BOARD_MEETING_TIME}} at {{BOARD_MEETING_VENUE}}")
        add("| Item No. | Particulars |")
        rows = ["To elect the Chairman of the meeting", "To grant leave of absence, if any",
                "To confirm the minutes of the previous meeting of the Board"]
        rows += [f"To consider and approve: {t}" for t, _ in bitems]
        rows += ["Any other business with the permission of the Chairman", "Vote of thanks"]
        for i, r in enumerate(rows, 1):
            add(f"| {i} | {r} |")
        add(_sig_for_company())

    elif key == "notes_agenda":
        add("# Notes to Agenda")
        add("~~ {{BOARD_MEETING_SERIAL_NO}} Meeting of the Board of Directors held on {{BOARD_MEETING_DATE}}")
        for i, (t, txt) in enumerate(bitems, 4):
            add(f"## Item No. {i}: {t}")
            add(ev["note"] or (f"The proposal relating to {_lc(t)} is placed before the Board for its consideration. "
                               f"Applicable provisions: {'; '.join(rm['sections'][:3])}."))
            add("The Board may consider and, if thought fit, pass the following resolution, with or without modification(s):")
            add(txt)
        add("None of the Directors is concerned or interested in the above items, except to the extent disclosed, if any.")

    elif key == "board_resolution":
        add("{{BOARD_EXTRACT_HEADING}}")
        for t, txt in bitems:
            add(f"## {t}")
            add(txt)
        add(_sig_for_company())

    elif key == "ctc_board":
        add("# Certified True Copy")
        add("{{BOARD_EXTRACT_HEADING}}")
        for t, txt in bitems:
            add(f"## {t}")
            add(txt)
        add("Certified to be a true copy")
        add(_sig_for_company())

    elif key == "board_attendance":
        add("# Attendance Sheet")
        add("~~ {{BOARD_MEETING_SERIAL_NO}} Meeting of the Board of Directors held on {{BOARD_MEETING_DATE}} at {{BOARD_MEETING_TIME}} at {{BOARD_MEETING_VENUE}}")
        add("{{BOARD_ATTENDANCE_TABLE}}")
        add("Leave of absence: {{LEAVE_OF_ABSENCE}}")
        add("@@SIG {{CHAIRMAN_NAME}}|Chairman of the Meeting|")

    elif key == "board_minutes":
        add("# Minutes of the {{BOARD_MEETING_SERIAL_NO}} Meeting of the Board of Directors")
        add("!! Minutes of the meeting of the Board of Directors of {{COMPANY_NAME}} held on {{BOARD_MEETING_DATE}} at {{BOARD_MEETING_TIME}} at {{BOARD_MEETING_VENUE}} ({{BOARD_MEETING_MODE}} mode)")
        add("## Present")
        add("{{DIRECTORS_PRESENT}}")
        add("## Absent")
        add("{{DIRECTORS_ABSENT}}")
        add("## Leave of absence")
        add("{{LEAVE_OF_ABSENCE}}")
        add("## 1. Chairman")
        add("{{CHAIRMAN_NAME}} took the chair and welcomed the directors. The Chairman confirmed that the requisite quorum was present "
            "throughout the meeting and called the meeting to order.")
        add("## 2. Leave of absence")
        add("Leave of absence was granted to the directors who could not attend the meeting, as recorded above.")
        add("## 3. Confirmation of minutes")
        add("The minutes of the previous meeting of the Board, as circulated, were taken as read and confirmed.")
        for i, (t, txt) in enumerate(bitems, 4):
            add(f"## {i}. {t}")
            add(f"The Chairman placed before the Board the proposal relating to {_lc(t)}. After discussion, the Board passed the following resolution:")
            add(txt)
            add("Voting: {{BOARD_VOTING_DETAILS}}")
        add(f"## {len(bitems) + 4}. Vote of thanks")
        add("There being no other business, the meeting concluded with a vote of thanks to the Chair.")
        add("@@SIG {{CHAIRMAN_NAME}}|Chairman|")
        add("Date of entry: {{SIGNING_DATE}}")
        add("Place: {{SIGNING_PLACE}}")

    elif key == "gm_notice":
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        add(f"# Notice of {mtg}")
        add(f"NOTICE is hereby given that the {{{{MEMBERS_MEETING_NUMBER}}}} {mtg} of the members of {{{{COMPANY_NAME}}}} will be held on "
            "{{MEMBERS_MEETING_DATE}} at {{MEMBERS_MEETING_TIME}} at {{MEMBERS_MEETING_VENUE}} ({{MEMBERS_MEETING_MODE}} mode) to "
            "transact the following business:")
        add("## Special business" if rm["meeting"] != "AGM" or ev["key"] not in ("convene_agm", "appoint_auditor", "dividend") else "## Ordinary business")
        for i, (t, kind, txt) in enumerate(mitems, 1):
            add(f"**Item No. {i}: {t}**")
            add(f"To consider and, if thought fit, to pass, with or without modification(s), the following resolution as an "
                f"{'Ordinary' if kind.startswith('Ordinary') else 'Special'} Resolution:" if kind.startswith("Ordinary")
                else "To consider and, if thought fit, to pass, with or without modification(s), the following resolution as a Special Resolution:")
            add(txt)
        add("By order of the Board")
        add(_sig_for_company())
        add("## Notes")
        add("1. A member entitled to attend and vote at the meeting is entitled to appoint a proxy to attend and vote instead of himself / "
            "herself, and the proxy need not be a member. The instrument appointing the proxy, duly completed, must be deposited at the "
            "registered office of the Company not less than 48 hours before the commencement of the meeting (Section 105).")
        add("2. A person can act as proxy on behalf of not more than fifty members and holding in aggregate not more than ten percent of the total share capital of the Company carrying voting rights.")
        add("3. The explanatory statement pursuant to Section 102 of the Companies Act, 2013, setting out the material facts, is annexed.")
        add("4. Corporate members intending to send their authorised representatives are requested to send a certified copy of the Board resolution under Section 113.")
        add("5. Relevant documents referred to in the notice are open for inspection at the registered office during business hours.")

    elif key == "explanatory":
        add("# Explanatory Statement pursuant to Section 102 of the Companies Act, 2013")
        for i, (t, kind, _) in enumerate(mitems, 1):
            add(f"## Item No. {i}: {t}")
            if t == ev["title"]:
                add(ev["es"])
            else:
                add("The proposed alteration of the Articles is required to enable the business set out in the next item. {{AOA_ALTERATION_REASON}}")
            add("None of the Directors or Key Managerial Personnel of the Company or their relatives is, in any way, concerned or "
                "interested, financially or otherwise, in the resolution, except to the extent of their shareholding, if any.")
            add(f"The Board recommends the resolution set out at Item No. {i} for the approval of the members as "
                f"{'an Ordinary' if kind.startswith('Ordinary') else 'a Special'} Resolution.")
        add("By order of the Board")
        add(_sig_for_company())

    elif key == "shorter_consent":
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        add("# Consent for Shorter Notice")
        add("To,\nThe Board of Directors,\n{{COMPANY_NAME}}\n{{REGISTERED_OFFICE}}")
        add(f"I / We, ______________________, being a member / members of {{{{COMPANY_NAME}}}} holding ________ equity shares, hereby give "
            f"consent pursuant to Section 101(1) of the Companies Act, 2013 to the holding of the {mtg} of the Company on "
            "{{MEMBERS_MEETING_DATE}} at {{MEMBERS_MEETING_TIME}} at shorter notice than that specified in the Act.")
        add("@@SIG ______________________|Member|Folio / DP ID: __________")
        add("Date: ______________")

    elif key == "members_resolution":
        add("{{MEMBERS_EXTRACT_HEADING}}")
        for t, kind, txt in mitems:
            add(f"## {t} ({kind})")
            add(txt)
        add(_sig_for_company())

    elif key == "ctc_members":
        add("# Certified True Copy")
        add("{{MEMBERS_EXTRACT_HEADING}}")
        for t, kind, txt in mitems:
            add(f"## {t} ({kind})")
            add(txt)
        add("Certified to be a true copy")
        add(_sig_for_company())

    elif key == "gm_attendance":
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        add("# Attendance Sheet")
        add(f"~~ {{{{MEMBERS_MEETING_NUMBER}}}} {mtg} held on {{{{MEMBERS_MEETING_DATE}}}} at {{{{MEMBERS_MEETING_TIME}}}} at {{{{MEMBERS_MEETING_VENUE}}}}")
        add("{{MEMBERS_ATTENDANCE_TABLE}}")
        add("Quorum: {{QUORUM_DETAILS}}")
        add("@@SIG {{MEMBERS_CHAIRMAN_NAME}}|Chairman of the Meeting|")

    elif key == "proxy_form":
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        add("# Form No. MGT-11 — Proxy Form")
        add("~~ [Pursuant to Section 105(6) of the Companies Act, 2013 and Rule 19(3) of the Companies (Management and Administration) Rules, 2014]")
        add("| Particulars | Details |")
        add("| CIN | {{CIN}} |")
        add("| Name of the company | {{COMPANY_NAME}} |")
        add("| Registered office | {{REGISTERED_OFFICE}} |")
        add("| Name of the member(s) | |")
        add("| Registered address | |")
        add("| E-mail ID | |")
        add("| Folio No. / Client ID / DP ID | |")
        add(f"I / We, being the member(s) holding ______ shares of the above named company, hereby appoint: (1) Name ____________, "
            f"Address ____________, E-mail ____________, or failing him / her; (2) Name ____________, Address ____________, E-mail "
            f"____________, as my / our proxy to attend and vote (on a poll) for me / us and on my / our behalf at the "
            f"{{{{MEMBERS_MEETING_NUMBER}}}} {mtg} of the Company to be held on {{{{MEMBERS_MEETING_DATE}}}} at {{{{MEMBERS_MEETING_TIME}}}} "
            "at {{MEMBERS_MEETING_VENUE}} and at any adjournment thereof in respect of the following resolutions:")
        add("| Item No. | Resolution | For | Against |")
        for i, (t, kind, _) in enumerate(mitems, 1):
            add(f"| {i} | {t} ({kind}) | | |")
        add("Signed this ______ day of __________, 20____")
        add("@@SIG ______________________|Signature of shareholder|Affix revenue stamp")
        add("@@SIG ______________________|Signature of proxy holder(s)|")
        add("Note: This form, to be effective, should be duly completed and deposited at the registered office of the Company not less than 48 hours before the commencement of the meeting.")

    elif key == "gm_minutes":
        mtg = "Annual General Meeting" if rm["meeting"] == "AGM" else "{{MEMBERS_MEETING_TYPE}}"
        add(f"# Minutes of the {{{{MEMBERS_MEETING_NUMBER}}}} {mtg}")
        add(f"!! Minutes of the {{{{MEMBERS_MEETING_NUMBER}}}} {mtg} of the members of {{{{COMPANY_NAME}}}} held on {{{{MEMBERS_MEETING_DATE}}}} at {{{{MEMBERS_MEETING_TIME}}}} at {{{{MEMBERS_MEETING_VENUE}}}} ({{{{MEMBERS_MEETING_MODE}}}} mode)")
        add("## Present")
        add("{{MEMBERS_PRESENT}}")
        add("## 1. Chairman and quorum")
        add("{{MEMBERS_CHAIRMAN_NAME}} took the chair. Quorum: {{QUORUM_DETAILS}}. The Chairman declared the meeting open.")
        add("## 2. Notice")
        add("With the consent of the members present, the notice convening the meeting and the explanatory statement were taken as read.")
        for i, (t, kind, txt) in enumerate(mitems, 3):
            add(f"## {i}. {t} ({kind})")
            add(f"The following resolution was proposed as {'an Ordinary' if kind.startswith('Ordinary') else 'a Special'} Resolution:")
            add(txt)
            add("Voting: {{MEMBERS_VOTING_DETAILS}}")
        add(f"## {len(mitems) + 3}. Vote of thanks")
        add("There being no other business, the meeting concluded with a vote of thanks to the Chair.")
        add("@@SIG {{MEMBERS_CHAIRMAN_NAME}}|Chairman|")
        add("Date of entry: {{SIGNING_DATE}}")
        add("Place: {{SIGNING_PLACE}}")

    elif key == "altered_moa":
        add("# " + (ev.get("moa_title") or "Altered Memorandum of Association"))
        add("~~ (Altered pursuant to the resolution passed by the members on {{MEMBERS_MEETING_DATE}})")
        add(ev["moa"] or "{{ALTERED_MOA_TEXT}}")
        add(_sig_for_company())

    elif key == "altered_aoa":
        add("# Altered Articles of Association")
        add("~~ (Altered pursuant to the special resolution passed by the members on {{MEMBERS_MEETING_DATE}})")
        add(ev["aoa"] or "{{AOA_ALTERATION_TEXT}}")
        add(_sig_for_company())

    elif key == "consent_letter":
        kind = ev["consent"] or "director"
        add("To,\nThe Board of Directors,\n{{COMPANY_NAME}}\n{{REGISTERED_OFFICE}}")
        if kind == "auditor":
            add("# Consent and Certificate of Eligibility")
            add("~~ [Sections 139(1) and 141 of the Companies Act, 2013 read with Rule 4 of the Companies (Audit and Auditors) Rules, 2014]")
            add("We, {{AUDITOR_FIRM_NAME}}, Chartered Accountants (Firm Registration No. {{AUDITOR_FRN}}), hereby give our consent to "
                "act as the Statutory Auditors of the Company and certify that:")
            add("- we are eligible for appointment and are not disqualified under the Companies Act, 2013, the Chartered Accountants Act, 1949 and the rules made thereunder;")
            add("- the appointment, if made, will be in accordance with the conditions prescribed under Rule 4;")
            add("- the appointment, if made, will be within the limits laid down by or under the authority of the Act;")
            add("- the list of proceedings against the firm or any partner pending with respect to professional matters of conduct, as disclosed, is true and correct.")
            add("@@SIG For {{AUDITOR_FIRM_NAME}}|Partner|FRN: {{AUDITOR_FRN}}")
        elif kind == "internal_auditor":
            add("# Consent to act as Internal Auditor")
            add("I / We, {{INTERNAL_AUDITOR_NAME}}, {{INTERNAL_AUDITOR_QUALIFICATION}}, hereby give my / our consent to act as the Internal "
                "Auditor of the Company for {{AUDIT_PERIOD}} under Section 138 of the Companies Act, 2013.")
            add("@@SIG {{INTERNAL_AUDITOR_NAME}}|Internal Auditor|")
        elif kind == "cs":
            add("# Consent to act as Company Secretary")
            add("I, {{APPOINTEE_NAME}}, a member of the Institute of Company Secretaries of India (Membership No. {{CS_MEMBERSHIP_NO}}), "
                "hereby give my consent to act as the Company Secretary and Key Managerial Personnel of the Company with effect from "
                "{{APPOINTMENT_START_DATE}}, and confirm that I hold a valid membership of the Institute.")
            add("@@SIG {{APPOINTEE_NAME}}|Company Secretary|Membership No. {{CS_MEMBERSHIP_NO}}")
        else:
            add("# Consent to act as Director")
            add("~~ [Section 152(5) of the Companies Act, 2013 and Rule 8 of the Companies (Appointment and Qualification of Directors) Rules, 2014 — Form DIR-2]")
            add("I, {{APPOINTEE_NAME}}, holding Director Identification Number {{APPOINTEE_DIN}}, hereby give my consent to act as a "
                "Director of {{COMPANY_NAME}} and certify that I am not disqualified to become a director under the Companies Act, 2013. "
                "The particulars required in Form DIR-2 are attached.")
            add("@@SIG {{APPOINTEE_NAME}}|Proposed Director|DIN: {{APPOINTEE_DIN}}")
        add("Date: {{SIGNING_DATE}}")
        add("Place: {{SIGNING_PLACE}}")

    elif key == "appointment_letter":
        kind = ev["letter"] or "director"
        add(">> Date: {{SIGNING_DATE}}")
        if kind == "auditor":
            add("To,\n{{AUDITOR_FIRM_NAME}}\nChartered Accountants")
            add("## Subject: Appointment as Statutory Auditors")
            add("We are pleased to inform you that you have been appointed as the Statutory Auditors of the Company, pursuant to "
                "Section 139 of the Companies Act, 2013, by resolution passed on {{BOARD_MEETING_DATE}}, on the terms set out in the "
                "resolution. A certified true copy of the resolution is enclosed. Kindly confirm your acceptance.")
        elif kind == "internal_auditor":
            add("To,\n{{INTERNAL_AUDITOR_NAME}}")
            add("## Subject: Appointment as Internal Auditor")
            add("We are pleased to inform you that the Board of Directors, at its meeting held on {{BOARD_MEETING_DATE}}, has appointed "
                "you as the Internal Auditor of the Company for {{AUDIT_PERIOD}} under Section 138 of the Companies Act, 2013, with the "
                "following scope: {{INTERNAL_AUDIT_SCOPE}} Remuneration: {{AUDITOR_REMUNERATION}}.")
        elif kind == "cs":
            add("To,\n{{APPOINTEE_NAME}}")
            add("## Subject: Appointment as Company Secretary")
            add("We are pleased to inform you that the Board of Directors, at its meeting held on {{BOARD_MEETING_DATE}}, has appointed "
                "you as the Company Secretary and Key Managerial Personnel of the Company with effect from {{APPOINTMENT_START_DATE}} on "
                "the following terms: {{REMUNERATION_DETAILS}}")
        elif kind == "md":
            add("To,\n{{APPOINTEE_NAME}}")
            add("## Subject: Appointment as Managing Director")
            add("We are pleased to inform you that the Board of Directors, at its meeting held on {{BOARD_MEETING_DATE}}, has appointed "
                "you as the Managing Director of the Company for {{TENURE_YEARS}} years with effect from {{APPOINTMENT_START_DATE}}, "
                "subject to the approvals required under the Companies Act, 2013, on the following terms: {{REMUNERATION_DETAILS}}")
        else:
            add("To,\n{{APPOINTEE_NAME}}\nDIN: {{APPOINTEE_DIN}}")
            add("## Subject: Letter of appointment as Director")
            add("We are pleased to inform you that you have been appointed as a Director of the Company by resolution passed on "
                "{{BOARD_MEETING_DATE}}. Your appointment is subject to the provisions of the Companies Act, 2013 and the Articles of "
                "Association of the Company. You are requested to give the disclosure of interest in Form MBP-1 and the declaration in "
                "Form DIR-8, and to confirm your acceptance by signing a copy of this letter.")
        add(_sig_for_company())

    elif key == "declarations":
        kind = ev["decl"] or "director"
        add("To,\nThe Board of Directors,\n{{COMPANY_NAME}}\n{{REGISTERED_OFFICE}}")
        if kind == "mbp1":
            add("# Notice of Interest by Director")
            add("~~ [Form MBP-1 — Section 184(1) of the Companies Act, 2013 and Rule 9(1) of the Companies (Meetings of Board and its Powers) Rules, 2014]")
            add("I, ______________________, a Director of the Company, hereby give notice of my interest or concern in the following companies, bodies corporate, firms or other associations of individuals:")
            add("| Sr. No. | Name of the entity | Nature of interest or concern / change | Shareholding | Date of interest arising / change |")
            add("| 1 | | | | |")
            add("| 2 | | | | |")
            add("@@SIG ______________________|Director|DIN: __________")
        else:
            add("# Declarations by the Appointee")
            add("I, {{APPOINTEE_NAME}} (DIN: {{APPOINTEE_DIN}}), hereby declare that:")
            add("- I am not disqualified from being appointed as a director under Section 164 of the Companies Act, 2013 (Form DIR-8 is attached);")
            add("- I shall disclose my interest in other entities in Form MBP-1 under Section 184(1) at the first meeting of the Board in which I participate as a director;")
            add("- I do not hold directorships in excess of the limits under Section 165;")
            add("- I am not debarred from holding the office of director by virtue of any order of SEBI or any other authority.")
            add("@@SIG {{APPOINTEE_NAME}}|Appointee|DIN: {{APPOINTEE_DIN}}")
        add("Date: {{SIGNING_DATE}}")
        add("Place: {{SIGNING_PLACE}}")

    elif key == "roc_checklist":
        add("# ROC Compliance Checklist")
        add(f"~~ {title}")
        add("{{ROC_TABLE}}")
        add("## Supporting documents and attachments")
        for x in rm["attachments"]:
            add(f"- {x}")
        if rm["prior"]:
            add("## Prior approvals and conditions")
            for x in rm["prior"]:
                add(f"- {x}")
        add("## Statutory references")
        for x in rm["sections"] + rm["rules"]:
            add(f"- {x}")

    elif key == "post_checklist":
        add("# Post-Meeting Action Checklist")
        add(f"~~ {title}")
        add("{{POST_TABLE}}")
        add("## Statutory registers to be updated")
        for x in rm["registers"]:
            add(f"- {x}")

    elif key.startswith("custom_"):
        add("# " + doc_title(key))
        add("{{CUSTOM_DOCUMENT_TEXT}}")
        add(_sig_for_company())

    return "\n".join(T)


# =============================================================================
# PART 7  Placeholder registry, local filling and derived values
# =============================================================================
MODES = "select:Physical|Virtual|Hybrid"
STANDARD_FIELDS = {
    # A. Company details
    "COMPANY_NAME": ("A", "Company name", "text"),
    "CIN": ("A", "CIN", "cin"),
    "REGISTERED_OFFICE": ("A", "Registered office address", "multiline"),
    "DATE_OF_INCORPORATION": ("A", "Date of incorporation", "date"),
    "EXISTING_AUTHORISED_CAPITAL": ("A", "Existing authorised share capital (Rs.)", "money"),
    "EXISTING_PAIDUP_CAPITAL": ("A", "Existing paid-up share capital (Rs.)", "money"),
    "COMPANY_EMAIL": ("A", "Company email", "email"),
    # B. Board meeting
    "BOARD_MEETING_SERIAL_NO": ("B", "Meeting serial number (e.g. 5th / 05/2026-27)", "text"),
    "BOARD_NOTICE_DATE": ("B", "Notice date", "date"),
    "BOARD_MEETING_DATE": ("B", "Meeting date", "date"),
    "BOARD_MEETING_TIME": ("B", "Meeting time", "time"),
    "BOARD_MEETING_VENUE": ("B", "Meeting venue", "text"),
    "BOARD_MEETING_MODE": ("B", "Mode of meeting", MODES),
    "DEEMED_MEETING_VENUE": ("B", "Deemed venue (for virtual / hybrid meetings)", "text"),
    "CHAIRMAN_NAME": ("B", "Chairman of the Board meeting", "text"),
    "DIRECTORS_PRESENT": ("B", "Directors present (one per line: Name, Designation, DIN, Mode)", "multiline"),
    "DIRECTORS_ABSENT": ("B", "Directors absent (one per line, or Nil)", "multiline"),
    "LEAVE_OF_ABSENCE": ("B", "Leave of absence granted to (or Nil)", "multiline"),
    "BOARD_VOTING_DETAILS": ("B", "Voting details", "text"),
    # C. Members' meeting
    "MEMBERS_MEETING_TYPE": ("C", "Type of general meeting", "select:Extra-Ordinary General Meeting|Annual General Meeting"),
    "MEMBERS_MEETING_NUMBER": ("C", "AGM / EGM number (e.g. 1st / 7th)", "text"),
    "MEMBERS_NOTICE_DATE": ("C", "Notice date", "date"),
    "MEMBERS_MEETING_DATE": ("C", "Meeting date", "date"),
    "MEMBERS_MEETING_TIME": ("C", "Meeting time", "time"),
    "MEMBERS_MEETING_VENUE": ("C", "Meeting venue", "text"),
    "MEMBERS_MEETING_MODE": ("C", "Mode of meeting", MODES),
    "MEMBERS_CHAIRMAN_NAME": ("C", "Chairman of the general meeting", "text"),
    "MEMBERS_PRESENT": ("C", "Members present (one per line: Name, Folio / DP ID, Shares, In person / Proxy)", "multiline"),
    "QUORUM_DETAILS": ("C", "Quorum details", "text"),
    "MEMBERS_VOTING_DETAILS": ("C", "Voting details", "text"),
    # D. Signatory
    "SIGNING_DATE": ("D", "Signing date", "date"),
    "SIGNING_PLACE": ("D", "Signing place", "text"),
    # E. Other transaction details
    "AOA_ALTERATION_TEXT": ("E", "Text of the alteration to the Articles", "multiline"),
    "AOA_ALTERATION_REASON": ("E", "Reason for altering the Articles", "multiline"),
    "CUSTOM_DOCUMENT_TEXT": ("E", "Text of the custom document", "multiline"),
    "MEMBERS_RESOLUTION_TEXT": ("E", "Text of the members' resolution", "multiline"),
    "ALTERED_MOA_TEXT": ("E", "Text of the altered Memorandum clause", "multiline"),
}
GROUP_TITLES = {"A": "A. Company details", "B": "B. Board meeting details", "C": "C. Members' meeting details",
                "D": "D. Signatory details", "E": "E. Transaction-specific details"}
FIELD_DEFAULTS = {"BOARD_MEETING_VENUE": "Registered Office of the Company", "BOARD_MEETING_MODE": "Physical",
                  "MEMBERS_MEETING_VENUE": "Registered Office of the Company", "MEMBERS_MEETING_MODE": "Physical",
                  "BOARD_VOTING_DETAILS": "The resolution was passed unanimously.",
                  "MEMBERS_VOTING_DETAILS": "The resolution was passed with the requisite majority on a show of hands.",
                  "LEAVE_OF_ABSENCE": "Nil", "DIRECTORS_ABSENT": "Nil"}

DERIVED = {"AUTHORISATION_PHRASE", "BOARD_EXTRACT_HEADING", "MEMBERS_EXTRACT_HEADING", "SIGNATURE_BLOCK", "BOARD_ATTENDANCE_TABLE",
           "MEMBERS_ATTENDANCE_TABLE", "ROC_TABLE", "POST_TABLE", "EXISTING_NUMBER_OF_SHARES", "PROPOSED_NUMBER_OF_SHARES",
           "ADDITIONAL_NUMBER_OF_SHARES", "PREMIUM_PER_SHARE", "TOTAL_ISSUE_AMOUNT"}


def is_derived(tok: str) -> bool:
    return tok in DERIVED or tok.endswith("_IN_WORDS")


def _event_field_specs() -> dict:
    specs = {}
    for ev in EVENTS.values():
        for tok, label, typ in ev["fields"]:
            specs.setdefault(tok, ("E", label, typ))
        for extra in ev.get("extra_fields_if", {}).values():
            for tok, label, typ in extra:
                specs.setdefault(tok, ("E", label, typ))
    return specs


EVENT_FIELD_SPECS = _event_field_specs()


def field_spec(tok: str) -> tuple[str, str, str]:
    if tok in STANDARD_FIELDS:
        return STANDARD_FIELDS[tok]
    ev = EVENTS.get(st.session_state.get("p_event", ""), {})
    for t, label, typ in ev.get("fields", []):
        if t == tok:
            return ("E", label, typ)
    if tok in EVENT_FIELD_SPECS:
        return EVENT_FIELD_SPECS[tok]
    label = tok.replace("_", " ").capitalize()
    if tok.endswith("_DATE"):
        return ("E", label, "date")
    if tok.endswith("_TIME"):
        return ("E", label, "time")
    if tok.endswith("_DIN"):
        return ("E", label, "din")
    if tok.endswith(("_AMOUNT", "_CAPITAL", "_VALUE", "_PRICE", "_LIMIT")):
        return ("E", label + " (Rs.)", "money")
    if tok.endswith(("_TEXT", "_DETAILS", "_CLAUSE", "_ADDRESS", "_DESCRIPTION", "_ITEMS")):
        return ("E", label, "multiline")
    return ("E", label, "text")


def raw(tok: str):
    return st.session_state.get("p_f_" + tok)


def has(tok: str) -> bool:
    v = raw(tok)
    return v is not None and str(v).strip() != ""


def fmt_value(tok: str):
    """Formatted value for a user field, or None if missing."""
    v = raw(tok)
    if v is None or (isinstance(v, str) and not v.strip()):
        return None
    typ = field_spec(tok)[2]
    if isinstance(v, datetime):
        v = v.date()
    if isinstance(v, date):
        return ordinal_date(v)
    if isinstance(v, time):
        return fmt_time(v)
    if typ == "money":
        try:
            f = float(v)
            return inr(f, decimals=not float(f).is_integer())
        except (TypeError, ValueError):
            return str(v)
    if typ == "int":
        try:
            return inr(int(float(v)))
        except (TypeError, ValueError):
            return str(v)
    return str(v).strip()


def _num(tok):
    try:
        return float(raw(tok))
    except (TypeError, ValueError):
        return None


def _heading(kind: str) -> str:
    if kind == "board":
        mode = raw("BOARD_MEETING_MODE") or "Physical"
        venue = str(raw("BOARD_MEETING_VENUE") or "").strip().lower()
        at_ro = venue in ("", "registered office", "registered office of the company", "the registered office of the company")
        base = "!! EXTRACT OF RESOLUTIONS PASSED AT THE MEETING OF THE BOARD OF DIRECTORS OF {{COMPANY_NAME}} "
        when = "ON {{BOARD_MEETING_DATE}} AT {{BOARD_MEETING_TIME}}"
        if mode == "Virtual":
            return base + "HELD THROUGH VIDEO CONFERENCING OR OTHER AUDIO-VISUAL MEANS " + when + \
                   ", WITH THE DEEMED VENUE OF THE MEETING BEING {{DEEMED_MEETING_VENUE}}."
        if mode == "Hybrid":
            place = "ITS REGISTERED OFFICE AT {{REGISTERED_OFFICE}}" if at_ro else "{{BOARD_MEETING_VENUE}}"
            return base + f"HELD AT {place} AND THROUGH VIDEO CONFERENCING OR OTHER AUDIO-VISUAL MEANS " + when + "."
        place = "ITS REGISTERED OFFICE AT {{REGISTERED_OFFICE}}" if at_ro else "{{BOARD_MEETING_VENUE}}"
        return base + f"HELD AT {place} " + when + "."
    mode = raw("MEMBERS_MEETING_MODE") or "Physical"
    venue = str(raw("MEMBERS_MEETING_VENUE") or "").strip().lower()
    at_ro = venue in ("", "registered office", "registered office of the company", "the registered office of the company")
    base = "!! EXTRACT OF RESOLUTIONS PASSED AT THE {{MEMBERS_MEETING_TYPE}} OF THE MEMBERS OF {{COMPANY_NAME}} "
    when = "ON {{MEMBERS_MEETING_DATE}} AT {{MEMBERS_MEETING_TIME}}"
    if mode == "Virtual":
        return base + "HELD THROUGH VIDEO CONFERENCING OR OTHER AUDIO-VISUAL MEANS " + when + \
               ", WITH THE DEEMED VENUE OF THE MEETING BEING {{DEEMED_MEETING_VENUE}}."
    place = "ITS REGISTERED OFFICE AT {{REGISTERED_OFFICE}}" if at_ro else "{{MEMBERS_MEETING_VENUE}}"
    if mode == "Hybrid":
        return base + f"HELD AT {place} AND THROUGH VIDEO CONFERENCING OR OTHER AUDIO-VISUAL MEANS " + when + "."
    return base + f"HELD AT {place} " + when + "."


def signatories() -> list[dict]:
    n = int(st.session_state.get("p_sig_count", 1) or 1)
    out = []
    for i in range(1, n + 1):
        out.append({"name": str(st.session_state.get(f"p_sig_{i}_name", "") or "").strip(),
                    "desig": str(st.session_state.get(f"p_sig_{i}_desig", "") or "").strip(),
                    "id": str(st.session_state.get(f"p_sig_{i}_id", "") or "").strip()})
    return out


AUTH_MODES = ["Any Director of the Company (severally)", "Selected director(s) — severally", "Selected directors — jointly"]


def auth_people() -> list[dict]:
    """Authorised persons entered in Step 4 (one per line: Name, DIN / membership no., Designation)."""
    out = []
    for line in lines(st.session_state.get("p_auth_people", "")):
        parts = [p.strip() for p in line.split(",")]
        out.append({"name": parts[0], "id": parts[1] if len(parts) > 1 else "",
                    "desig": parts[2] if len(parts) > 2 and parts[2] else "Director"})
    return out


def _auth_phrase() -> str:
    mode = st.session_state.get("p_auth_mode", AUTH_MODES[0])
    if mode == AUTH_MODES[0]:
        return "any Director of the Company be and is hereby severally authorised"
    people = auth_people()
    if not people:
        return "{{AUTHORISED_PERSONS}}"
    def one(p):
        idl = ""
        if p["id"]:
            idl = f" ({'Membership No.' if 'secretary' in p['desig'].lower() else 'DIN'}: {p['id']})"
        return f"{p['name']}{idl}, {p['desig']}"
    names = [one(p) for p in people]
    if len(names) == 1:
        return f"{names[0]}, be and is hereby authorised"
    joined = ", ".join(names[:-1]) + ", and " + names[-1]
    how = "jointly" if mode == AUTH_MODES[2] else "severally"
    return f"{joined}, be and are hereby {how} authorised"


def _sig_block() -> str:
    sigs = signatories()
    if not sigs or any(not s["name"] for s in sigs):
        return "{{SIGNATORY_DETAILS}}"
    rows = []
    for s in sigs:
        idlabel = ""
        if s["id"]:
            idlabel = ("Membership No.: " if "secretary" in s["desig"].lower() else "DIN: ") + s["id"]
        rows.append(f"@@SIG {s['name']}|{s['desig'] or 'Director'}|{idlabel}")
    return "\n".join(rows)


def _attendance(tok: str, cols: list[str]) -> str:
    if not has(tok):
        return "{{" + tok + "}}"
    out = ["| Sr. No. | " + " | ".join(cols) + " | Signature |"]
    for i, line in enumerate(lines(raw(tok)), 1):
        parts = [p.strip() for p in line.split(",")]
        parts = (parts + [""] * len(cols))[: len(cols)]
        out.append(f"| {i} | " + " | ".join(parts) + " | |")
    return "\n".join(out)


def _base_date(basis: str):
    if basis == "members" and isinstance(raw("MEMBERS_MEETING_DATE"), date):
        return raw("MEMBERS_MEETING_DATE"), "the general meeting"
    if isinstance(raw("BOARD_MEETING_DATE"), date):
        return raw("BOARD_MEETING_DATE"), "the Board meeting"
    return None, "the meeting"


def roc_rows(rm: dict) -> list[dict]:
    out = []
    for f in rm.get("forms", []):
        try:
            days = int(f.get("days") or 0)
        except (TypeError, ValueError):
            days = 0
        basis = f.get("basis", "board")
        d, ref = _base_date(basis)
        if basis == "event":
            due = (f"Within {days} days of the event" + (f" (by {(d + timedelta(days=days)).strftime('%d-%m-%Y')} if the event is on the meeting date)" if d and days else "")) \
                if days else "Before / along with the event"
        elif days and d:
            due = f"{(d + timedelta(days=days)).strftime('%d-%m-%Y')} (within {days} days of {ref})"
        elif days:
            due = f"Within {days} days of {ref}"
        else:
            due = "As prescribed"
        out.append({"form": f.get("form", ""), "purpose": f.get("purpose", ""), "due": due})
    return out


def _roc_table(rm: dict) -> str:
    rows = roc_rows(rm)
    if not rows:
        return "No e-form filing with the Registrar of Companies is required for this event, based on the roadmap."
    t = ["| Sr. No. | Form | Purpose | Due date | Status |"]
    for i, r in enumerate(rows, 1):
        t.append(f"| {i} | {r['form']} | {r['purpose']} | {r['due']} | Pending |")
    return "\n".join(t)


def _post_table(rm: dict) -> str:
    t = ["| Sr. No. | Action | Status |"]
    for i, x in enumerate(rm.get("post", []), 1):
        t.append(f"| {i} | {x} | Pending |")
    return "\n".join(t)


def derived_value(tok: str, rm: dict):
    if tok == "AUTHORISATION_PHRASE":
        return _auth_phrase()
    if tok == "BOARD_EXTRACT_HEADING":
        return _heading("board")
    if tok == "MEMBERS_EXTRACT_HEADING":
        return _heading("members")
    if tok == "SIGNATURE_BLOCK":
        return _sig_block()
    if tok == "BOARD_ATTENDANCE_TABLE":
        return _attendance("DIRECTORS_PRESENT", ["Name", "Designation", "DIN", "Mode of attendance"])
    if tok == "MEMBERS_ATTENDANCE_TABLE":
        return _attendance("MEMBERS_PRESENT", ["Name", "Folio / DP ID", "Shares held", "In person / Proxy"])
    if tok == "ROC_TABLE":
        return _roc_table(rm)
    if tok == "POST_TABLE":
        return _post_table(rm)
    fv = _num("FACE_VALUE_PER_SHARE")
    if tok in ("EXISTING_NUMBER_OF_SHARES", "PROPOSED_NUMBER_OF_SHARES", "ADDITIONAL_NUMBER_OF_SHARES"):
        ex, pr = _num("EXISTING_AUTHORISED_CAPITAL"), _num("PROPOSED_AUTHORISED_CAPITAL")
        if not fv:
            return "{{FACE_VALUE_PER_SHARE}}"
        if tok == "EXISTING_NUMBER_OF_SHARES":
            return inr(int(ex / fv)) if ex is not None else "{{EXISTING_AUTHORISED_CAPITAL}}"
        if tok == "PROPOSED_NUMBER_OF_SHARES":
            return inr(int(pr / fv)) if pr is not None else "{{PROPOSED_AUTHORISED_CAPITAL}}"
        if ex is None or pr is None:
            return "{{EXISTING_AUTHORISED_CAPITAL}} {{PROPOSED_AUTHORISED_CAPITAL}}"
        return inr(int((pr - ex) / fv))
    if tok == "PREMIUM_PER_SHARE":
        ip = _num("ISSUE_PRICE_PER_SHARE")
        if ip is None or fv is None:
            return "{{ISSUE_PRICE_PER_SHARE}}" if ip is None else "{{FACE_VALUE_PER_SHARE}}"
        return inr(ip - fv, decimals=not float(ip - fv).is_integer())
    if tok == "TOTAL_ISSUE_AMOUNT":
        n, ip = _num("NUMBER_OF_SHARES"), _num("ISSUE_PRICE_PER_SHARE")
        if n is None or ip is None:
            return "{{NUMBER_OF_SHARES}}" if n is None else "{{ISSUE_PRICE_PER_SHARE}}"
        return inr(n * ip)
    if tok.endswith("_IN_WORDS"):
        base = tok[: -len("_IN_WORDS")]
        if base == "TOTAL_ISSUE_AMOUNT":
            n, ip = _num("NUMBER_OF_SHARES"), _num("ISSUE_PRICE_PER_SHARE")
            return rupees_in_words(n * ip) if n is not None and ip is not None else "{{NUMBER_OF_SHARES}}"
        v = _num(base)
        return rupees_in_words(v) if v is not None else "{{" + base + "}}"
    return None


def fill_text(text: str, rm: dict) -> str:
    """Replace placeholders with locally entered values (several passes for derived values)."""
    def rep(m):
        tok = m.group(1)
        if is_derived(tok):
            v = derived_value(tok, rm)
        else:
            v = fmt_value(tok)
        return m.group(0) if v is None else str(v)

    out = text
    for _ in range(4):
        new = TOKEN_RE.sub(rep, out)
        if new == out:
            break
        out = new
    out = out.replace("A.M..", "A.M.").replace("P.M..", "P.M.")
    return "\n".join("!! " + l[3:].upper() if l.startswith("!! ") else l for l in out.split("\n"))


def tokens_needed(texts: list[str]) -> list[str]:
    """User-entered tokens needed by these texts (derived values replaced by their inputs)."""
    found: list[str] = []

    def push(t):
        if t not in found:
            found.append(t)

    rm = st.session_state.get("roadmap") or {}
    for text in texts:
        for tok in TOKEN_RE.findall(text):
            if not is_derived(tok):
                push(tok)
                continue
            if tok in ("BOARD_EXTRACT_HEADING", "MEMBERS_EXTRACT_HEADING", "BOARD_ATTENDANCE_TABLE", "MEMBERS_ATTENDANCE_TABLE"):
                for t2 in TOKEN_RE.findall(derived_value(tok, rm) or ""):
                    push(t2)
                if tok.startswith("BOARD"):
                    push("BOARD_MEETING_MODE")
                    push("BOARD_MEETING_VENUE")
                    if tok == "BOARD_ATTENDANCE_TABLE":
                        push("DIRECTORS_PRESENT")
                if tok.startswith("MEMBERS"):
                    push("MEMBERS_MEETING_MODE")
                    push("MEMBERS_MEETING_VENUE")
                    if tok == "MEMBERS_ATTENDANCE_TABLE":
                        push("MEMBERS_PRESENT")
            elif tok in ("ROC_TABLE", "POST_TABLE"):
                if rm.get("board_required", True):
                    push("BOARD_MEETING_DATE")
                if rm.get("members_required"):
                    push("MEMBERS_MEETING_DATE")
            elif tok in ("SIGNATURE_BLOCK", "AUTHORISATION_PHRASE"):
                push(tok)
            elif tok in ("EXISTING_NUMBER_OF_SHARES", "PROPOSED_NUMBER_OF_SHARES", "ADDITIONAL_NUMBER_OF_SHARES"):
                for t2 in ("EXISTING_AUTHORISED_CAPITAL", "PROPOSED_AUTHORISED_CAPITAL", "FACE_VALUE_PER_SHARE"):
                    push(t2)
            elif tok in ("PREMIUM_PER_SHARE", "TOTAL_ISSUE_AMOUNT", "TOTAL_ISSUE_AMOUNT_IN_WORDS"):
                for t2 in ("NUMBER_OF_SHARES", "ISSUE_PRICE_PER_SHARE", "FACE_VALUE_PER_SHARE"):
                    push(t2)
            elif tok.endswith("_IN_WORDS"):
                push(tok[: -len("_IN_WORDS")])
    return found


def unresolved(text: str) -> list[str]:
    return sorted(set(TOKEN_RE.findall(text)))


def missing_label(tok: str) -> str:
    if tok == "SIGNATORY_DETAILS":
        return "Signatory details (section D)"
    if tok == "AUTHORISED_PERSONS":
        return "Director(s) authorised by the resolution (section D)"
    g, label, _ = field_spec(tok)
    return f"{label} ({GROUP_TITLES.get(g, g)[:2].strip('. ')})"


# =============================================================================
# PART 8  Word document builder
# =============================================================================
DEFAULT_FMT = {"font_size": 11.5, "line_spacing": 1.15, "margin_top": 2.54, "margin_bottom": 2.54,
               "margin_left": 2.54, "margin_right": 2.54, "letterhead": False, "letterhead_top_in": 1.5,
               "sig_align": "Left"}


def current_fmt() -> dict:
    f = dict(DEFAULT_FMT)
    for k in f:
        v = st.session_state.get("p_fmt_" + k)
        if v is not None:
            f[k] = v
    return f


def _add_field(run, instr: str):
    for tag, text in (("begin", None), (None, instr), ("end", None)):
        if tag:
            el = OxmlElement("w:fldChar")
            el.set(qn("w:fldCharType"), tag)
            run._r.append(el)
        else:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = text
            run._r.append(it)


def _page_numbers(section, with_total=True):
    p = section.footer.paragraphs[0] if section.footer.paragraphs else section.footer.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("Page ")
    r.font.size = Pt(9)
    r = p.add_run()
    r.font.size = Pt(9)
    _add_field(r, "PAGE")
    if with_total:
        r = p.add_run(" of ")
        r.font.size = Pt(9)
        r = p.add_run()
        r.font.size = Pt(9)
        _add_field(r, "NUMPAGES")


def _setup(doc, fmt):
    for s in doc.sections:
        s.page_width, s.page_height = Cm(21.0), Cm(29.7)
        s.orientation = WD_ORIENT.PORTRAIT
        s.top_margin = Inches(float(fmt["letterhead_top_in"])) if fmt["letterhead"] else Cm(float(fmt["margin_top"]))
        s.bottom_margin = Cm(float(fmt["margin_bottom"]))
        s.left_margin = Cm(float(fmt["margin_left"]))
        s.right_margin = Cm(float(fmt["margin_right"]))
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Times New Roman")
    normal.font.size = Pt(float(fmt["font_size"]))
    normal.paragraph_format.line_spacing = float(fmt["line_spacing"])
    normal.paragraph_format.space_after = Pt(6)


def _runs(p, text, size=None, bold=False, upper=False):
    parts = re.split(r"(\*\*[^*]+\*\*)", text)
    for part in parts:
        if not part:
            continue
        b = bold
        if part.startswith("**") and part.endswith("**"):
            part, b = part[2:-2], True
        r = p.add_run(part.upper() if upper else part)
        r.bold = b
        if size:
            r.font.size = Pt(size)


def _para(doc, text, align=WD_ALIGN_PARAGRAPH.JUSTIFY, bold=False, upper=False, size=None,
          space_after=6, keep_next=False, style=None):
    p = doc.add_paragraph(style=style) if style else doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_after = Pt(space_after)
    if keep_next:
        p.paragraph_format.keep_with_next = True
    _runs(p, text, size=size, bold=bold, upper=upper)
    return p


def _no_borders(table):
    tbl = table._tbl
    tblPr = tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tblPr.append(borders)


def _cant_split(row):
    trPr = row._tr.get_or_add_trPr()
    el = OxmlElement("w:cantSplit")
    trPr.append(el)


def _table(doc, rows, fmt):
    rows = [r for r in rows if not re.fullmatch(r"\|?\s*:?-{2,}.*", r.strip())]
    cells = [[c.strip() for c in r.strip().strip("|").split("|")] for r in rows]
    ncol = max(len(r) for r in cells)
    t = doc.add_table(rows=len(cells), cols=ncol)
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    size = max(8.0, float(fmt["font_size"]) - 1)
    usable = 21.0 - float(fmt["margin_left"]) - float(fmt["margin_right"])
    def _w(j):
        col = [r[j] if j < len(r) else "" for r in cells]
        longest_word = max((len(w) for c in col for w in c.split()), default=4)
        return max(longest_word * 1.5 + 3, min(40, max(len(c) for c in col)))
    weights = [_w(j) for j in range(ncol)]
    widths = [usable * w / sum(weights) for w in weights]
    t.autofit = False
    for j, col in enumerate(t.columns):
        col.width = Cm(widths[j])
    grid = t._tbl.tblGrid
    for j, gc in enumerate(grid.findall(qn("w:gridCol"))):
        gc.set(qn("w:w"), str(int(widths[j] * 567)))
    for i, row in enumerate(cells):
        for j in range(ncol):
            t.cell(i, j).width = Cm(widths[j])
    for i, row in enumerate(cells):
        _cant_split(t.rows[i])
        for j in range(ncol):
            cell = t.cell(i, j)
            cell.paragraphs[0].paragraph_format.space_after = Pt(2)
            cell.paragraphs[0].alignment = WD_ALIGN_PARAGRAPH.LEFT
            _runs(cell.paragraphs[0], row[j] if j < len(row) else "", size=size, bold=(i == 0))
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _signatures(doc, sigs, fmt):
    per_row = min(3, len(sigs))
    nrows = (len(sigs) + per_row - 1) // per_row
    t = doc.add_table(rows=nrows, cols=per_row)
    _no_borders(t)
    if len(sigs) == 1:
        t.alignment = WD_TABLE_ALIGNMENT.RIGHT if fmt["sig_align"] == "Right" else WD_TABLE_ALIGNMENT.LEFT
        t.autofit = False
        t.columns[0].width = Cm(8)
        t.cell(0, 0).width = Cm(8)
    for idx, s in enumerate(sigs):
        name, desig, ident = (s.split("|") + ["", "", ""])[:3]
        cell = t.cell(idx // per_row, idx % per_row)
        _cant_split(t.rows[idx // per_row])
        p = cell.paragraphs[0]
        p.paragraph_format.space_before = Pt(30)
        p.paragraph_format.keep_with_next = True
        _runs(p, "______________________")
        for txt, b in ((name, True), (desig, False), (ident, False)):
            if txt.strip():
                q = cell.add_paragraph()
                q.paragraph_format.space_after = Pt(0)
                q.paragraph_format.keep_with_next = True
                _runs(q, txt.strip(), bold=b)
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def _company_header(doc, company):
    if not company.get("name"):
        return
    _para(doc, company["name"], align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, upper=True, size=14, space_after=0)
    if company.get("cin"):
        _para(doc, f"CIN: {company['cin']}", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, space_after=0)
    if company.get("ro"):
        _para(doc, f"Registered Office: {company['ro']}", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, space_after=0)
    if company.get("email"):
        _para(doc, f"Email: {company['email']}", align=WD_ALIGN_PARAGRAPH.CENTER, size=10, space_after=0)
    p = doc.add_paragraph()
    pPr = p._p.get_or_add_pPr()
    bdr = OxmlElement("w:pBdr")
    bottom = OxmlElement("w:bottom")
    for k, v in (("w:val", "single"), ("w:sz", "8"), ("w:space", "1"), ("w:color", "1F4E79")):
        bottom.set(qn(k), v)
    bdr.append(bottom)
    pPr.append(bdr)
    p.paragraph_format.space_after = Pt(10)


def render_doc(doc, text: str, fmt: dict, company: dict, header: bool, draft: bool):
    if header and not fmt["letterhead"]:
        _company_header(doc, company)
    if draft:
        p = _para(doc, "DRAFT — to be finalised only after the meeting has been held, the resolution passed and the "
                       "proceedings verified.", align=WD_ALIGN_PARAGRAPH.CENTER, size=9)
        for r in p.runs:
            r.italic = True
            r.font.color.rgb = RGBColor(0xC0, 0x39, 0x2B)
    buf_rows, buf_sigs = [], []
    all_lines = text.split("\n")

    def flush():
        if buf_rows:
            _table(doc, list(buf_rows), fmt)
            buf_rows.clear()
        if buf_sigs:
            _signatures(doc, list(buf_sigs), fmt)
            buf_sigs.clear()

    for i, line in enumerate(all_lines):
        s = line.rstrip()
        if s.strip().startswith("|"):
            if buf_sigs:
                flush()
            buf_rows.append(s)
            continue
        if s.startswith("@@SIG"):
            if buf_rows:
                flush()
            buf_sigs.append(s[5:].strip())
            continue
        flush()
        if not s.strip():
            continue
        nxt = next((l for l in all_lines[i + 1:] if l.strip()), "")
        keep = nxt.startswith("@@SIG") or (nxt.startswith("{{SIGNATURE") ) or s.startswith("For ") and len(s) < 120
        if s.strip() == "---PAGE---":
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        elif s.startswith("# "):
            _para(doc, s[2:], align=WD_ALIGN_PARAGRAPH.CENTER, bold=True, upper=True,
                  size=float(fmt["font_size"]) + 1.5, space_after=8, keep_next=True)
        elif s.startswith("## "):
            _para(doc, s[3:], align=WD_ALIGN_PARAGRAPH.LEFT, bold=True, space_after=4, keep_next=True)
        elif s.startswith("!! "):
            _para(doc, s[3:], bold=True, upper=True, space_after=10)
        elif s.startswith("~~ "):
            _para(doc, s[3:], align=WD_ALIGN_PARAGRAPH.CENTER, space_after=8)
        elif s.startswith(">> "):
            _para(doc, s[3:], align=WD_ALIGN_PARAGRAPH.RIGHT)
        elif s.startswith("- "):
            _para(doc, s[2:], style="List Bullet", space_after=2)
        else:
            _para(doc, s, keep_next=keep)
    flush()


def build_docx(items: list[dict], fmt: dict, company: dict) -> bytes:
    """items: [{'text':..., 'header': bool, 'draft': bool}] rendered in order, one per page group."""
    doc = Document()
    _setup(doc, fmt)
    long_doc = len(items) > 1 or any(len(it["text"]) > 2600 or "---PAGE---" in it["text"] for it in items)
    for n, it in enumerate(items):
        if n:
            doc.add_paragraph().add_run().add_break(WD_BREAK.PAGE)
        render_doc(doc, it["text"], fmt, company, it["header"], it["draft"])
    if long_doc:
        _page_numbers(doc.sections[0], with_total=len(items) == 1)
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


# =============================================================================
# PART 9  User interface (six-step workflow)
# =============================================================================
st.set_page_config(page_title=APP_TITLE, page_icon="📘", layout="wide", initial_sidebar_state="expanded")

# Keep every entered value while moving between steps (Streamlit otherwise
# discards the state of widgets that are not on the current screen).
for _k in list(st.session_state.keys()):
    if isinstance(_k, str) and _k.startswith("p_"):
        st.session_state[_k] = st.session_state[_k]


def init(key, value):
    if key not in st.session_state:
        st.session_state[key] = value


init("step", 1)
init("p_event", list(EVENTS)[0])
init("p_classes", ["Private Limited Company"])
init("p_instructions", "")
init("p_ai_provider", "Gemini API")
init("p_ai_model", "")
init("p_ai_url", "http://localhost:11434")
init("ai_api_key", "")
init("approved_sig", None)
init("rm_custom", None)
init("rm_custom_for", None)
init("tpl_source", {})
init("tpl_for", {})
init("final_auto", {})
init("custom_docs", {})
init("docs_for", None)
init("ai_review", None)
init("flash", [])
for k, v in DEFAULT_FMT.items():
    init("p_fmt_" + k, v)

# ------------------------------------------------------------------ styling
st.markdown("""
<style>
.stApp { background: #F4F7FB; }
#MainMenu, footer, header [data-testid="stToolbar"] { visibility: hidden; }
.block-container { padding-top: 1.2rem; max-width: 1250px; }
h1, h2, h3, h4 { color: #0B2E59; font-family: 'Segoe UI', Roboto, sans-serif; }
.brand { background: linear-gradient(120deg, #0B2E59 0%, #1F5FA8 70%, #2F80D1 100%); border-radius: 18px;
         padding: 22px 28px; color: #fff; box-shadow: 0 6px 22px rgba(11,46,89,.18); margin-bottom: 14px; }
.brand h1 { color: #fff; font-size: 1.75rem; margin: 0 0 4px 0; font-weight: 700; letter-spacing: .2px; }
.brand .tag { font-size: .98rem; opacity: .92; margin-bottom: 8px; }
.brand .by { font-size: .85rem; opacity: .85; }
.stepper { display: flex; gap: 6px; margin: 6px 0 18px 0; }
.stp { flex: 1; background: #fff; border-radius: 12px; padding: 10px 12px; border: 1px solid #DCE6F2;
       box-shadow: 0 1px 4px rgba(16,42,84,.05); }
.stp .n { display: inline-flex; width: 26px; height: 26px; border-radius: 50%; align-items: center; justify-content: center;
          font-weight: 700; font-size: .85rem; margin-right: 8px; background: #E4ECF7; color: #1F5FA8; }
.stp .t { font-weight: 600; font-size: .88rem; color: #0B2E59; }
.stp .s { font-size: .74rem; color: #5B6B82; margin-top: 3px; }
.stp.done { border-color: #9CC3EE; } .stp.done .n { background: #1F9D55; color: #fff; }
.stp.cur { border: 2px solid #1F5FA8; background: #F0F6FF; } .stp.cur .n { background: #1F5FA8; color: #fff; }
div[data-testid="stVerticalBlockBorderWrapper"] { background: #fff; border-radius: 14px !important;
       border: 1px solid #DCE6F2 !important; box-shadow: 0 2px 10px rgba(16,42,84,.06); }
.stButton > button, .stDownloadButton > button { border-radius: 10px; padding: .55rem 1.2rem; font-weight: 600;
       min-height: 2.8rem; border: 1px solid #1F5FA8; color: #1F5FA8; background: #fff; }
.stButton > button[kind="primary"], .stDownloadButton > button[kind="primary"] { background: #1F5FA8; color: #fff; }
.stButton > button:hover { border-color: #0B2E59; color: #0B2E59; }
.stButton > button[kind="primary"]:hover { background: #0B2E59; color: #fff; }
.stTextInput input, .stNumberInput input, .stDateInput input, .stTimeInput input, textarea { border-radius: 8px !important; }
.pill { display: inline-block; padding: 3px 10px; border-radius: 999px; font-size: .78rem; margin: 2px 4px 2px 0;
        background: #E8F0FB; color: #1F4E8C; border: 1px solid #C9DAF1; }
.pill.ok { background: #E7F6EC; color: #17713D; border-color: #BFE5CC; }
.pill.warn { background: #FFF4E0; color: #8A5A00; border-color: #F3D9A4; }
.kpi { background: #F7FAFE; border: 1px solid #DCE6F2; border-radius: 12px; padding: 10px 14px; height: 100%; }
.kpi .l { font-size: .75rem; color: #5B6B82; text-transform: uppercase; letter-spacing: .4px; }
.kpi .v { font-size: 1.02rem; font-weight: 700; color: #0B2E59; margin-top: 2px; }
.privacy { background: #EEF6FF; border-left: 4px solid #1F5FA8; padding: 10px 14px; border-radius: 8px;
           font-size: .9rem; color: #1D3557; margin: 4px 0 10px 0; }
section[data-testid="stSidebar"] { background: #FFFFFF; border-right: 1px solid #DCE6F2; }
.sb-brand { font-weight: 700; color: #0B2E59; font-size: 1.02rem; line-height: 1.3; }
.sb-small { font-size: .78rem; color: #5B6B82; }
</style>
""", unsafe_allow_html=True)


def static_title(k: str) -> str:
    """Fixed label for selection widgets (labels must not change between reruns)."""
    if k.startswith("custom_"):
        return st.session_state.get("custom_docs", {}).get(k, "Custom document")
    return DOC_LIBRARY[k]["title"]


def kpi(col, label, value):
    col.markdown(f'<div class="kpi"><div class="l">{label}</div><div class="v">{value}</div></div>', unsafe_allow_html=True)


def pills(items, cls=""):
    return " ".join(f'<span class="pill {cls}">{x}</span>' for x in items)


# ------------------------------------------------------------------ state helpers
def current_event() -> dict:
    return EVENTS[st.session_state.p_event]


def answers() -> dict:
    ev = current_event()
    out = {}
    for q in ev["questions"] + GENERAL_QUESTIONS_BOARD + GENERAL_QUESTIONS_MEMBERS:
        out[q["key"]] = st.session_state.get(f"p_q_{ev['key']}_{q['key']}", q["default"])
    return out


def base_inputs_sig() -> str:
    return sig_of({"e": st.session_state.p_event, "c": sorted(st.session_state.p_classes), "a": answers()})


def current_roadmap() -> dict:
    ev = current_event()
    if st.session_state.rm_custom and st.session_state.rm_custom_for == base_inputs_sig():
        return st.session_state.rm_custom
    return build_roadmap(ev, st.session_state.p_classes, answers())


def roadmap_approved() -> bool:
    return st.session_state.approved_sig is not None and st.session_state.approved_sig == sig_of(current_roadmap())


def selected_docs() -> list[str]:
    return list(st.session_state.get("p_docs", []))


def templates_ready() -> bool:
    return bool(selected_docs()) and all(st.session_state.get("p_tpl_" + d) for d in selected_docs())


def can_reach(n: int) -> bool:
    if n <= 1:
        return True
    if n == 2:
        return not classification_errors(st.session_state.p_classes) and not privacy_problems(st.session_state.p_instructions)
    if n == 3:
        return can_reach(2) and roadmap_approved()
    return can_reach(3) and templates_ready()


def go(n: int):
    if can_reach(n):
        st.session_state.step = n


def flash(msg, kind="success"):
    st.session_state.flash.append((kind, msg))


# ------------------------------------------------------------------ AI prompts (anonymous)
REVIEW_SYSTEM = """You are an Indian corporate secretarial compliance specialist (Companies Act, 2013, Rules, SS-1, SS-2).
You review an anonymous compliance roadmap for a corporate event. You are never given company details.
Give supplementary points only: missed sections, rules, conditions, exemptions, forms, time limits or practical cautions.
Be precise; if unsure, say "verify". Reply with JSON only:
{"additional_points": ["..."], "possible_gaps": ["..."], "questions_to_consider": ["..."]}"""

DOC_SYSTEM = """You are a senior Indian company secretarial drafter (Companies Act, 2013, Secretarial Standards SS-1 and SS-2).
You draft ANONYMOUS document templates. You are never told which company they are for.
Rules:
1. Every company-, person-, date-, amount- or meeting-specific detail must be a placeholder in double braces, UPPER_SNAKE_CASE.
   Use these standard placeholders where relevant: {{COMPANY_NAME}}, {{CIN}}, {{REGISTERED_OFFICE}}, {{BOARD_MEETING_SERIAL_NO}},
   {{BOARD_NOTICE_DATE}}, {{BOARD_MEETING_DATE}}, {{BOARD_MEETING_TIME}}, {{BOARD_MEETING_VENUE}}, {{BOARD_MEETING_MODE}},
   {{CHAIRMAN_NAME}}, {{DIRECTORS_PRESENT}}, {{DIRECTORS_ABSENT}}, {{LEAVE_OF_ABSENCE}}, {{BOARD_VOTING_DETAILS}},
   {{MEMBERS_MEETING_TYPE}}, {{MEMBERS_MEETING_NUMBER}}, {{MEMBERS_NOTICE_DATE}}, {{MEMBERS_MEETING_DATE}}, {{MEMBERS_MEETING_TIME}},
   {{MEMBERS_MEETING_VENUE}}, {{MEMBERS_MEETING_MODE}}, {{MEMBERS_CHAIRMAN_NAME}}, {{MEMBERS_PRESENT}}, {{QUORUM_DETAILS}},
   {{MEMBERS_VOTING_DETAILS}}, {{SIGNING_DATE}}, {{SIGNING_PLACE}}.
   Resolution extracts must start with {{BOARD_EXTRACT_HEADING}} or {{MEMBERS_EXTRACT_HEADING}} on its own line.
   Company signatures: a line "For {{COMPANY_NAME}}" followed by a line {{SIGNATURE_BLOCK}}.
   Authorisation clauses: "FURTHER RESOLVED THAT {{AUTHORISATION_PHRASE}} to ..." (the app fills in who is authorised).
   Amounts in words: {{X_IN_WORDS}} where X is the amount placeholder.
   Keep all transaction placeholders given to you; create new ones only if essential.
2. Never invent a real name, number, date or amount.
3. Use this markup: "# Title", "## Heading", "~~ centred line", ">> right-aligned line", "- bullet", table rows "| a | b |",
   one paragraph per line. Do not use any other markdown.
4. Formal Indian secretarial style ("RESOLVED THAT pursuant to ...", "FURTHER RESOLVED THAT ...").
Reply with JSON only: {"text": "the full document template"}"""


def roadmap_summary(rm: dict) -> dict:
    return {k: rm[k] for k in ("sections", "rules", "board_required", "members_required", "resolution_type", "meeting",
                               "unanimous", "prior", "exemptions", "notes", "forms", "registers")}


def ai_review_roadmap():
    ev, rm = current_event(), current_roadmap()
    qa = {q["text"]: answers().get(q["key"]) for q in roadmap_questions(ev, rm)}
    prompt = json.dumps({"corporate_event": ev["label"], "company_classification": st.session_state.p_classes,
                         "answers": qa, "roadmap": roadmap_summary(rm),
                         "additional_instructions": st.session_state.p_instructions}, indent=1)
    try:
        st.session_state.ai_review = call_ai_json(REVIEW_SYSTEM, prompt, "Roadmap review")
    except Exception as e:  # noqa: BLE001
        flash(f"AI review failed: {e}", "error")


def ai_generate_docs(keys: list[str]):
    ev, rm = current_event(), current_roadmap()
    fields = [t for t, _, _ in ev["fields"]]
    done = 0
    for k in keys:
        prompt = json.dumps({
            "document": doc_title(k, rm), "corporate_event": ev["label"],
            "company_classification": st.session_state.p_classes, "roadmap": roadmap_summary(rm),
            "transaction_placeholders": fields,
            "additional_instructions": st.session_state.p_instructions,
            "reference_template_to_improve": st.session_state.get("p_tpl_" + k) or local_template(k, ev, rm),
        }, indent=1)
        try:
            data = call_ai_json(DOC_SYSTEM, prompt, f"Template: {doc_title(k, rm)}")
            text = str(data.get("text", "")).strip()
            if not text:
                raise ValueError("empty reply")
            st.session_state["p_tpl_" + k] = text
            st.session_state.tpl_source[k] = "AI"
            st.session_state.tpl_for[k] = sig_of(rm)
            done += 1
        except Exception as e:  # noqa: BLE001
            flash(f"{doc_title(k, rm)}: AI generation failed ({e}). The local template was kept.", "error")
            break
    if done:
        flash(f"{done} template(s) generated with AI. Review them before proceeding.")


def regenerate_local(keys: list[str]):
    ev, rm = current_event(), current_roadmap()
    for k in keys:
        st.session_state["p_tpl_" + k] = local_template(k, ev, rm)
        st.session_state.tpl_source[k] = "Local template"
        st.session_state.tpl_for[k] = sig_of(rm)


# ------------------------------------------------------------------ sample data and Excel
SAMPLE = {
    "COMPANY_NAME": "Sample Auto Traders Private Limited", "CIN": "U45200OR2019PTC031234",
    "REGISTERED_OFFICE": "Plot No. 12, Unit 4, Bhubaneswar, Odisha - 751001", "DATE_OF_INCORPORATION": date(2019, 6, 14),
    "EXISTING_AUTHORISED_CAPITAL": 1000000.0, "EXISTING_PAIDUP_CAPITAL": 500000.0, "COMPANY_EMAIL": "compliance@sampleauto.example",
    "BOARD_MEETING_SERIAL_NO": "5th", "BOARD_MEETING_VENUE": "Registered Office of the Company", "BOARD_MEETING_MODE": "Physical",
    "DEEMED_MEETING_VENUE": "Registered Office of the Company", "CHAIRMAN_NAME": "Rakesh Kumar",
    "DIRECTORS_PRESENT": "Rakesh Kumar, Managing Director, 01234567, In person\nSunita Kumari, Director, 01234568, In person",
    "DIRECTORS_ABSENT": "Nil", "LEAVE_OF_ABSENCE": "Nil", "BOARD_VOTING_DETAILS": "The resolution was passed unanimously.",
    "MEMBERS_MEETING_NUMBER": "1st", "MEMBERS_MEETING_VENUE": "Registered Office of the Company", "MEMBERS_MEETING_MODE": "Physical",
    "MEMBERS_CHAIRMAN_NAME": "Rakesh Kumar",
    "MEMBERS_PRESENT": "Rakesh Kumar, Folio 001, 30000, In person\nSunita Kumari, Folio 002, 20000, In person",
    "QUORUM_DETAILS": "Two members personally present; quorum present as per Section 103.",
    "MEMBERS_VOTING_DETAILS": "The resolution was passed unanimously on a show of hands.", "SIGNING_PLACE": "Bhubaneswar",
    "APPOINTEE_NAME": "Anita Rath", "APPOINTEE_DIN": "09876543", "RESIGNING_DIRECTOR_NAME": "Sunita Kumari",
    "RESIGNING_DIRECTOR_DIN": "01234568", "PROPOSED_AUTHORISED_CAPITAL": 2500000.0, "FACE_VALUE_PER_SHARE": 10.0,
    "RIGHTS_RATIO": "1 equity share for every 1 equity share held", "NUMBER_OF_SHARES": 50000.0, "ISSUE_PRICE_PER_SHARE": 10.0,
    "ALLOTTEE_DETAILS": "Rakesh Kumar - 30,000 equity shares\nSunita Kumari - 20,000 equity shares",
    "EXISTING_OBJECT_CLAUSE": "To carry on the business of trading in automobiles and spare parts.",
    "PROPOSED_OBJECT_CLAUSE": "To carry on the business of trading, servicing and dealership of automobiles, electric vehicles, charging equipment and spare parts.",
    "REASON_FOR_ALTERATION": "The Company proposes to expand into electric vehicles and charging infrastructure.",
    "AOA_ALTERATION_TEXT": "The Company may increase its authorised share capital by an ordinary resolution.",
    "AOA_ALTERATION_REASON": "The existing Articles do not contain an enabling provision.",
}


def sample_value(tok: str):
    if tok in SAMPLE:
        return SAMPLE[tok]
    today = date.today()
    dates = {"BOARD_NOTICE_DATE": today + timedelta(days=1), "BOARD_MEETING_DATE": today + timedelta(days=8),
             "MEMBERS_NOTICE_DATE": today + timedelta(days=9), "MEMBERS_MEETING_DATE": today + timedelta(days=31),
             "SIGNING_DATE": today + timedelta(days=8), "RECORD_DATE": today - timedelta(days=30),
             "OFFER_OPENING_DATE": today - timedelta(days=25), "OFFER_CLOSING_DATE": today - timedelta(days=5),
             "RESIGNATION_LETTER_DATE": today, "RESIGNATION_EFFECTIVE_DATE": today}
    if tok in dates:
        return dates[tok]
    typ = field_spec(tok)[2]
    if typ == "time":
        return time(11, 0)
    if typ == "date":
        return today
    if typ in ("money", "int"):
        return 100000.0
    if typ.startswith("select:"):
        return typ[7:].split("|")[0]
    if typ == "din":
        return "01234569"
    return "Sample " + field_spec(tok)[1].lower()


def fill_sample(toks: list[str]):
    rm = current_roadmap()
    for tok in toks:
        if tok in ("SIGNATURE_BLOCK", "AUTHORISATION_PHRASE"):
            continue
        st.session_state["p_f_" + tok] = sample_value(tok)
    if "MEMBERS_MEETING_TYPE" in toks:
        st.session_state["p_f_MEMBERS_MEETING_TYPE"] = "Annual General Meeting" if rm["meeting"] == "AGM" else "Extra-Ordinary General Meeting"
    st.session_state.p_sig_count = 1
    st.session_state.p_sig_1_name = "Rakesh Kumar"
    st.session_state.p_sig_1_desig = "Managing Director"
    st.session_state.p_sig_1_id = "01234567"
    flash("Sample dummy company data filled. Replace it with real details before final use.")


def excel_template(toks: list[str]) -> bytes:
    rows = []
    for tok in toks:
        if tok in ("SIGNATURE_BLOCK", "AUTHORISATION_PHRASE"):
            continue
        g, label, typ = field_spec(tok)
        v = raw(tok)
        rows.append({"Section": GROUP_TITLES[g], "Field key": tok, "Field": label,
                     "Value": v if v not in (None, "") else "",
                     "Format": {"date": "DD-MM-YYYY", "time": "HH:MM (24 hour)", "money": "number", "int": "number"}.get(typ, typ.replace("select:", "one of: ").replace("|", " / "))})
    for i in range(1, 5):
        for suf, lab in (("NAME", "name"), ("DESIGNATION", "designation"), ("ID", "DIN / membership no.")):
            k = {"NAME": "name", "DESIGNATION": "desig", "ID": "id"}[suf]
            rows.append({"Section": GROUP_TITLES["D"], "Field key": f"SIGNATORY_{i}_{suf}", "Field": f"Signatory {i} {lab}",
                         "Value": st.session_state.get(f"p_sig_{i}_{k}", ""), "Format": "text (leave blank if not needed)"})
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as xw:
        pd.DataFrame(rows).to_excel(xw, sheet_name="Company Profile", index=False)
        ws = xw.sheets["Company Profile"]
        for col, w in zip("ABCDE", (30, 34, 52, 50, 30)):
            ws.column_dimensions[col].width = w
    return buf.getvalue()


def import_excel():
    up = st.session_state.get("xl_upload")
    if up is None:
        flash("Choose an Excel file first.", "error")
        return
    try:
        df = pd.read_excel(up, sheet_name=0, dtype=object)
    except Exception as e:  # noqa: BLE001
        flash(f"Could not read the Excel file: {e}", "error")
        return
    n, sig_max = 0, 0
    for _, r in df.iterrows():
        key, val = str(r.get("Field key", "")).strip(), r.get("Value")
        if not key or val is None or (isinstance(val, float) and pd.isna(val)) or str(val).strip() == "":
            continue
        m = re.fullmatch(r"SIGNATORY_(\d)_(NAME|DESIGNATION|ID)", key)
        if m:
            i = int(m.group(1))
            st.session_state[f"p_sig_{i}_" + {"NAME": "name", "DESIGNATION": "desig", "ID": "id"}[m.group(2)]] = str(val).strip()
            sig_max = max(sig_max, i)
            n += 1
            continue
        typ = field_spec(key)[2]
        try:
            if typ == "date":
                val = pd.to_datetime(val, dayfirst=True).date()
            elif typ == "time":
                val = val if isinstance(val, time) else datetime.strptime(str(val).strip()[:5], "%H:%M").time()
            elif typ in ("money", "int"):
                val = float(str(val).replace(",", ""))
            elif typ.startswith("select:") and str(val) not in typ[7:].split("|"):
                continue
            else:
                val = str(val).strip()
        except (ValueError, TypeError):
            continue
        st.session_state["p_f_" + key] = val
        n += 1
    if sig_max:
        st.session_state.p_sig_count = sig_max
    flash(f"Imported {n} value(s) from Excel into this session only. Nothing was stored or sent anywhere.")


# ------------------------------------------------------------------ MCA master data (V3 portal "AllMDSData" Excel)
def _smart_title(text: str) -> str:
    """'PLOT NO 1970/8961, SATYA VIHAR' -> 'Plot No 1970/8961, Satya Vihar' (keeps codes such as LLP, OPC, PIN)."""
    keep = {"LLP", "OPC", "PVT", "LTD", "PIN", "II", "III", "IV", "NH", "SH", "HUF"}
    out = []
    for w in str(text).split(" "):
        core = re.sub(r"[^A-Za-z]", "", w)
        if not core or any(ch.isdigit() for ch in w) or core.upper() in keep:
            out.append(w.upper() if core.upper() in keep else w)
        else:
            out.append(w[:1].upper() + w[1:].lower() if w.isupper() or w.islower() else w)
    return " ".join(out)


def _mca_money(v):
    try:
        return float(str(v).replace(",", "").replace("Rs.", "").replace("Rs", "").strip())
    except (TypeError, ValueError):
        return None


def _mca_date(v):
    if v is None or str(v).strip() in ("", "-", "nan"):
        return None
    try:
        return pd.to_datetime(v, dayfirst=True).date()
    except (TypeError, ValueError):
        return None


def parse_mca_master_data(file) -> dict:
    """Read the company master data Excel downloaded from the MCA portal."""
    sheets = pd.read_excel(file, sheet_name=None, header=None, dtype=object)
    info = {}
    directors = []
    for name, df in sheets.items():
        df = df.dropna(how="all")
        # label / value sheets (MasterData)
        if df.shape[1] >= 2:
            for _, r in df.iterrows():
                label, val = r.iloc[0], r.iloc[1]
                if isinstance(label, str) and label.strip() and not (isinstance(val, float) and pd.isna(val)):
                    info.setdefault(label.strip().lower(), val)
        # director sheet: find the header row containing DIN and Name
        for i in range(min(len(df), 10)):
            row = [str(x).strip().lower() for x in df.iloc[i].tolist()]
            if any(c.startswith("din") for c in row) and "name" in row:
                cols = {c: j for j, c in enumerate(row)}
                din_j = next(j for c, j in cols.items() if c.startswith("din"))
                for _, r in df.iloc[i + 1:].iterrows():
                    nm = r.iloc[cols["name"]]
                    if not isinstance(nm, str) or not nm.strip():
                        continue
                    get = lambda key: next((r.iloc[j] for c, j in cols.items() if c.startswith(key)), None)
                    ceased = str(get("cessation") or "-").strip()
                    ident = str(r.iloc[din_j] or "").strip()
                    if ident.endswith(".0"):
                        ident = ident[:-2]
                    if ident.isdigit():
                        ident = ident.zfill(8)          # Excel drops leading zeros of DIN
                    elif PAN_RE.fullmatch(ident.upper()):
                        ident = ""                      # KMP without DIN: PAN is not used in documents
                    directors.append({"name": _smart_title(nm.strip()), "din": ident,
                                      "designation": _smart_title(str(get("designation") or "Director")),
                                      "signatory": str(get("signatory") or "").strip().lower().startswith("y"),
                                      "active": ceased in ("", "-", "nan", "None")})
                break

    def find(*keys):
        for k in keys:
            for label, v in info.items():
                if label.startswith(k):
                    return v
        return None

    fields = {}
    if find("cin"):
        fields["CIN"] = str(find("cin")).strip().upper()
    if find("company name"):
        fields["COMPANY_NAME"] = _smart_title(str(find("company name")).strip())
    if find("registered address"):
        fields["REGISTERED_OFFICE"] = _smart_title(str(find("registered address")).strip())
    if _mca_date(find("date of incorporation")):
        fields["DATE_OF_INCORPORATION"] = _mca_date(find("date of incorporation"))
    if find("email"):
        fields["COMPANY_EMAIL"] = str(find("email")).strip().lower()
    if _mca_money(find("authorised capital")) is not None:
        fields["EXISTING_AUTHORISED_CAPITAL"] = _mca_money(find("authorised capital"))
    if _mca_money(find("paid up capital", "paid-up capital")) is not None:
        fields["EXISTING_PAIDUP_CAPITAL"] = _mca_money(find("paid up capital", "paid-up capital"))

    cls = str(find("class of company") or "").lower()
    listed = str(find("listed") or "").lower().startswith("y")
    small = str(find("small company") or "").lower().startswith("y")
    sub = str(find("subcategory") or "").lower()
    cat = str(find("category of company") or "").lower()
    classes = []
    if "one person" in cls:
        classes.append("One Person Company")
    elif "public" in cls:
        classes.append("Public Limited Company")
    elif "private" in cls:
        classes.append("Private Limited Company")
    if listed:
        classes.append("Listed Company")
    if small:
        classes.append("Small Company")
    if "government" in sub and "non-government" not in sub:
        classes.append("Government Company")
    if "section 8" in cat or "section 8" in sub or "licensed" in cat:
        classes.append("Section 8 Company")
    return {"fields": fields, "directors": [d for d in directors if d["active"]], "classes": classes,
            "roc": str(find("roc name", "roc (name") or "")}


def import_mca():
    up = st.session_state.get("mca_upload")
    if up is None:
        flash("Choose the MCA master data Excel file first.", "error")
        return
    try:
        data = parse_mca_master_data(up)
    except Exception as e:  # noqa: BLE001
        flash(f"Could not read the MCA file: {e}", "error")
        return
    if not data["fields"]:
        flash("This does not look like an MCA master data file (no CIN or company name found).", "error")
        return
    for tok, v in data["fields"].items():
        st.session_state["p_f_" + tok] = v
    dirs = data["directors"]
    st.session_state.mca_directors = dirs
    st.session_state.mca_classes = data["classes"]
    if dirs:
        st.session_state["p_f_DIRECTORS_PRESENT"] = "\n".join(
            f"{d['name']}, {d['designation']}, {d['din']}, In person" for d in dirs)
        st.session_state["p_f_CHAIRMAN_NAME"] = dirs[0]["name"]
        st.session_state["p_f_MEMBERS_CHAIRMAN_NAME"] = dirs[0]["name"]
        sig = next((d for d in dirs if d["signatory"]), dirs[0])
        st.session_state.p_sig_mode = "Single signatory"
        st.session_state.p_sig_count = 1
        st.session_state.p_sig_1_name, st.session_state.p_sig_1_desig, st.session_state.p_sig_1_id = sig["name"], sig["designation"], sig["din"]
    flash(f"Imported from MCA master data: {len(data['fields'])} company details and {len(dirs)} active director(s). "
          "Read on this computer only; nothing was stored or sent anywhere.")


def apply_mca_classification():
    st.session_state.p_classes = list(st.session_state.get("mca_classes", []))
    st.session_state.approved_sig = None
    st.session_state.step = 2
    flash("Company classification updated from MCA data. Please review and approve the roadmap again.", "warning")


def pick_mca_director(prefix: str):
    """Fill NAME and DIN fields for a person token from the imported MCA director list."""
    name = st.session_state.get(f"mca_pick_{prefix}")
    d = next((x for x in st.session_state.get("mca_directors", []) if x["name"] == name), None)
    if d:
        st.session_state[f"p_f_{prefix}_NAME"] = d["name"]
        if f"p_f_{prefix}_DIN" in st.session_state or prefix:
            st.session_state[f"p_f_{prefix}_DIN"] = d["din"]


def director_options() -> list[dict]:
    """Directors known in this session: MCA import plus 'Directors present'."""
    out, seen = [], set()
    for d in st.session_state.get("mca_directors", []):
        out.append({"name": d["name"], "din": d["din"], "desig": d["designation"]})
        seen.add(d["name"].lower())
    for line in lines(st.session_state.get("p_f_DIRECTORS_PRESENT", "")):
        parts = [p.strip() for p in line.split(",")]
        if parts[0] and parts[0].lower() not in seen:
            out.append({"name": parts[0], "desig": parts[1] if len(parts) > 1 else "Director",
                        "din": parts[2] if len(parts) > 2 else ""})
            seen.add(parts[0].lower())
    return out


def pick_signatory(i: int):
    name = st.session_state.get(f"sigpick_{i}")
    d = next((x for x in director_options() if x["name"] == name), None)
    if d:
        st.session_state[f"p_sig_{i}_name"], st.session_state[f"p_sig_{i}_desig"], st.session_state[f"p_sig_{i}_id"] = d["name"], d["desig"], d["din"]


def pick_authorised():
    names = st.session_state.get("authpick", [])
    opts = {d["name"]: d for d in director_options()}
    st.session_state.p_auth_people = "\n".join(f"{n}, {opts[n]['din']}, {opts[n]['desig']}" for n in names if n in opts)


def reset_session(keep_company: bool):
    keep_tokens = {t for t, (g, _, _) in STANDARD_FIELDS.items() if g == "A"} | {"SIGNING_PLACE"}
    for k in list(st.session_state.keys()):
        if not isinstance(k, str):
            continue
        if k.startswith("p_fmt_") or k.startswith("p_ai_") or k == "ai_api_key":
            continue
        if keep_company and (k.startswith("p_sig_") or (k.startswith("p_f_") and k[4:] in keep_tokens)):
            continue
        if k.startswith("p_") or k in ("approved_sig", "rm_custom", "rm_custom_for", "tpl_source", "tpl_for", "final_auto",
                                       "custom_docs", "docs_for", "ai_review", "roadmap", "mca_classes", "authpick") or \
                (not keep_company and k == "mca_directors"):
            del st.session_state[k]
    st.session_state.step = 1
    flash("Started a new corporate event." + (" The company profile was retained." if keep_company else " All company information was cleared."))


# ------------------------------------------------------------------ field widgets
def field_widget(tok: str, container=None):
    c = container or st
    g, label, typ = field_spec(tok)
    key = "p_f_" + tok
    if typ == "date":
        init(key, None)
        c.date_input(label, key=key, format="DD/MM/YYYY")
    elif typ == "time":
        init(key, None)
        c.time_input(label, key=key, step=900)
    elif typ in ("money", "int"):
        init(key, None)
        c.number_input(label, key=key, min_value=0.0, step=1000.0 if typ == "money" else 1.0,
                       format="%.2f" if typ == "money" else "%.0f")
        v = raw(tok)
        if typ == "money" and v:
            c.caption(f"Rs. {inr(v, decimals=not float(v).is_integer())} — Rupees {rupees_in_words(v)} Only")
    elif typ.startswith("select:"):
        opts = typ[7:].split("|")
        default = FIELD_DEFAULTS.get(tok, opts[0])
        if tok == "MEMBERS_MEETING_TYPE":
            default = "Annual General Meeting" if current_roadmap()["meeting"] == "AGM" else opts[0]
        init(key, default)
        if st.session_state[key] not in opts:
            st.session_state[key] = opts[0]
        c.selectbox(label, opts, key=key)
    elif typ == "multiline":
        init(key, FIELD_DEFAULTS.get(tok, ""))
        c.text_area(label, key=key, height=90)
    else:
        init(key, FIELD_DEFAULTS.get(tok, ""))
        c.text_input(label, key=key)
        v = str(raw(tok) or "").strip()
        if v and typ == "cin" and not CIN_RE.fullmatch(v.upper()):
            c.error("CIN should be 21 characters, e.g. U45200OR2019PTC031234.")
        if v and typ == "din" and not DIN_RE.fullmatch(v):
            c.error("DIN should be 8 digits.")
        if v and typ == "email" and not EMAIL_RE.fullmatch(v):
            c.error("Enter a valid email address.")


def nav_buttons(back: int | None, nxt: int | None, next_label="Next", next_help=None):
    st.write("")
    c1, _, c3 = st.columns([1, 3, 1])
    if back:
        c1.button("← Back", on_click=go, args=(back,), use_container_width=True, key=f"back_{back}")
    if nxt:
        ok = can_reach(nxt)
        c3.button(f"{next_label} →", on_click=go, args=(nxt,), type="primary", disabled=not ok,
                  use_container_width=True, key=f"next_{nxt}", help=None if ok else next_help)


# ------------------------------------------------------------------ header, stepper, sidebar
st.markdown(f"""<div class="brand"><h1>📘 {APP_TITLE} <span style="font-size:.9rem;opacity:.8">{APP_VERSION}</span></h1><div class="tag">{APP_TAGLINE}</div>
<div class="by">{APP_AUTHOR} &nbsp;·&nbsp; {APP_PROJECT}</div></div>""", unsafe_allow_html=True)

cur = st.session_state.step
html = '<div class="stepper">'
for n, (num, t, s) in enumerate(STEPS, 1):
    cls = "cur" if n == cur else ("done" if n < cur and can_reach(n + 1) else "")
    mark = "✓" if cls == "done" else num
    html += f'<div class="stp {cls}"><span class="n">{mark}</span><span class="t">{t}</span><div class="s">{s}</div></div>'
st.markdown(html + "</div>", unsafe_allow_html=True)

with st.sidebar:
    st.markdown(f'<div class="sb-brand">📘 {APP_TITLE}</div><div class="sb-small">{APP_AUTHOR}</div>', unsafe_allow_html=True)
    st.divider()
    st.markdown("**Workflow**")
    for n, (num, t, _) in enumerate(STEPS, 1):
        icon = "🔵" if n == cur else ("✅" if n < cur else ("⚪" if can_reach(n) else "🔒"))
        st.button(f"{icon}  {num}. {t}", key=f"nav_{n}", on_click=go, args=(n,), disabled=not can_reach(n),
                  use_container_width=True)
    st.divider()
    st.markdown("**🤖 AI configuration — Gemini / Sarvam AI**")
    st.selectbox("AI provider", AI_PROVIDERS, key="p_ai_provider",
                 help="Gemini is the default. Choose 'Off' to use only the built-in rules and templates.")
    prov = st.session_state.p_ai_provider
    if prov != AI_PROVIDERS[0]:
        st.text_input("Model", key="p_ai_model", placeholder=AI_DEFAULT_MODELS.get(prov, ""))
        if prov in KEY_ENV:
            st.text_input("API key", key="ai_api_key", type="password",
                          help="Kept only in this session's memory, never saved. You can also set the environment variable "
                               + " / ".join(KEY_ENV[prov]) + ".")
            if prov == "Gemini API":
                st.caption("Get a free key at aistudio.google.com → Get API key, then paste it above.")
                if not ai_enabled():
                    st.warning("Gemini is selected but no API key is entered yet.")
            if prov == "Sarvam AI API":
                st.caption("Indian LLM by Sarvam AI. Get a key at dashboard.sarvam.ai → API keys, then paste it above.")
                if not ai_enabled():
                    st.warning("Sarvam AI is selected but no API key is entered yet.")
        else:
            st.text_input("Ollama URL", key="p_ai_url")
        if st.button("Test connection", use_container_width=True):
            try:
                call_ai_json('Reply with JSON only: {"ok": true}', "Connection test. No data.", "Connection test")
                st.success("Connected.")
            except Exception as e:  # noqa: BLE001
                st.error(f"Not connected: {e}")
    if ai_enabled():
        st.success(f"AI on: {prov} ({st.session_state.p_ai_model or AI_DEFAULT_MODELS.get(prov, '')})")
    else:
        st.caption("AI is **off** — the app uses its built-in statutory rules and templates.")
    st.markdown('<div class="privacy">🔒 <b>Zero data leakage.</b> Only the event, classification and anonymous templates can '
                'go to AI. Company details stay on this computer and are never stored.</div>', unsafe_allow_html=True)
    log = st.session_state.get("ai_log", [])
    with st.expander(f"Data sent to AI ({len(log)})"):
        if not log:
            st.caption("Nothing has been sent.")
        for item in reversed(log[-10:]):
            st.caption(f"{item['time']} · {item['purpose']} · {item['provider']}")
            st.code(item["sent"][:3000], language="json")
    st.caption(f"{APP_PROJECT}. Independent project; not an official ICAI product.")

for kind, msg in st.session_state.flash:
    getattr(st, kind if kind in ("success", "error", "warning", "info") else "info")(msg)
st.session_state.flash = []

ev = current_event()

# ================================================================== STEP 1
if cur == 1:
    st.subheader("Step 1 · Select the corporate event")
    st.markdown('<div class="privacy">Tell the application what the company intends to do. No company details are needed at this stage.</div>',
                unsafe_allow_html=True)
    with st.container(border=True):
        c1, c2 = st.columns([3, 2])
        c1.selectbox("Corporate event", list(EVENTS), key="p_event",
                     format_func=lambda k: f"{EVENTS[k]['cat']}  ›  {EVENTS[k]['label']}")
        c2.multiselect("Company classification (select all that apply)", CLASSIFICATIONS, key="p_classes")
        for e in classification_errors(st.session_state.p_classes):
            c2.error(e)
        st.text_area("Additional legal instructions (optional)", key="p_instructions", height=90,
                     placeholder="e.g. Draft for a meeting through video conferencing; include e-voting notes. Do not type names, CIN, DIN or amounts.",
                     help="This text may be sent to AI, so it must not contain company or person details.")
        probs = privacy_problems(st.session_state.p_instructions)
        if probs:
            st.error("Remove " + "; ".join(probs) + " from the instructions. Company details are entered in Step 4.")
    with st.container(border=True):
        st.markdown(f"**{ev['label']}** — what the application will prepare")
        st.markdown(pills(ev["sections"][:4]), unsafe_allow_html=True)
        st.caption("Next, the application works out the approvals, resolutions, forms and deadlines. "
                   "You do not need to choose the meeting or resolution type yourself.")
    nav_buttons(None, 2, next_help="Fix the classification or instructions first.")

# ================================================================== STEP 2
elif cur == 2:
    st.subheader(f"Step 2 · Compliance roadmap — {ev['label']}")
    rm0 = build_roadmap(ev, st.session_state.p_classes, answers())
    qs = roadmap_questions(ev, rm0)
    with st.container(border=True):
        st.markdown("**A few questions to determine statutory applicability**")
        cols = st.columns(2)
        for i, q in enumerate(qs):
            k = f"p_q_{ev['key']}_{q['key']}"
            init(k, q["default"])
            with cols[i % 2]:
                if q["kind"] == "select":
                    st.selectbox(q["text"], q["options"], key=k, help=q["help"] or None)
                else:
                    st.radio(q["text"], q["options"], key=k, horizontal=True, help=q["help"] or None)

    if st.session_state.rm_custom and st.session_state.rm_custom_for != base_inputs_sig():
        st.session_state.rm_custom = None
        st.info("Your answers changed, so the roadmap was recalculated. Re-apply any manual edits.")
    rm = current_roadmap()
    st.session_state.roadmap = rm

    with st.container(border=True):
        st.markdown("**Recommended approvals**")
        k1, k2, k3, k4, k5 = st.columns(5)
        kpi(k1, "Board approval", "Required" if rm["board_required"] else "Not required")
        kpi(k2, "Members' approval", "Required" if rm["members_required"] else "Not required")
        kpi(k3, "Resolution type", rm["resolution_type"])
        kpi(k4, "General meeting", rm["meeting"])
        kpi(k5, "Unanimous Board approval", "Required" if rm["unanimous"].startswith("Required") else "Not required")
        st.write("")
        st.markdown("**Statutory provisions**")
        st.markdown(pills(rm["sections"]), unsafe_allow_html=True)
        st.markdown(pills(rm["rules"], "ok"), unsafe_allow_html=True)

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            st.markdown("**MCA forms and filing deadlines**")
            if rm["forms"]:
                st.dataframe(pd.DataFrame([{"Form": r["form"], "Purpose": r["purpose"], "Due": r["due"]} for r in roc_rows(rm)]),
                             hide_index=True, use_container_width=True)
            else:
                st.caption("No ROC e-form filing required.")
        with st.container(border=True):
            st.markdown("**Statutory registers to be updated**")
            for x in rm["registers"]:
                st.markdown(f"- {x}")
        with st.container(border=True):
            st.markdown("**Supporting documents and attachments**")
            for x in rm["attachments"]:
                st.markdown(f"- {x}")
    with c2:
        with st.container(border=True):
            st.markdown("**Prior approvals and conditions**")
            for x in rm["prior"] or ["None identified."]:
                st.markdown(f"- {x}")
            if rm["exemptions"]:
                st.markdown("**Applicable exemptions**")
                for x in rm["exemptions"]:
                    st.markdown(f"- {x}")
            if rm["notes"]:
                st.markdown("**Points to note**")
                for x in rm["notes"]:
                    st.markdown(f"- {x}")
        with st.container(border=True):
            st.markdown("**Post-resolution compliance**")
            for x in rm["post"]:
                st.markdown(f"- {x}")

    with st.expander("✏️ Modify the roadmap"):
        fk = base_inputs_sig()[:8]
        with st.form(f"rm_edit_{fk}"):
            a1, a2, a3, a4 = st.columns(4)
            b_req = a1.selectbox("Board approval", ["Required", "Not required"], index=0 if rm["board_required"] else 1)
            m_req = a2.selectbox("Members' approval", ["Required", "Not required"], index=0 if rm["members_required"] else 1)
            rtype = a3.selectbox("Resolution type", RESOLUTION_TYPES,
                                 index=RESOLUTION_TYPES.index(rm["resolution_type"]) if rm["resolution_type"] in RESOLUTION_TYPES else 0)
            mtg = a4.selectbox("General meeting", MEETING_TYPES,
                               index=MEETING_TYPES.index(rm["meeting"]) if rm["meeting"] in MEETING_TYPES else 0)
            unan = st.text_input("Unanimous Board approval", rm["unanimous"])
            edits = {}
            for key, label in ROADMAP_LIST_FIELDS:
                edits[key] = st.text_area(label + " (one per line)", "\n".join(rm[key]), height=100)
            forms_df = st.data_editor(pd.DataFrame(rm["forms"], columns=["form", "purpose", "days", "basis"]), num_rows="dynamic",
                                      use_container_width=True,
                                      column_config={"basis": st.column_config.SelectboxColumn("basis", options=["board", "members", "event"]),
                                                     "days": st.column_config.NumberColumn("days", min_value=0, step=1)})
            if st.form_submit_button("Save changes to roadmap", type="primary"):
                new = copy.deepcopy(rm)
                new.update(board_required=b_req == "Required", members_required=m_req == "Required", resolution_type=rtype,
                           meeting=mtg, unanimous=unan)
                for key, _ in ROADMAP_LIST_FIELDS:
                    new[key] = lines(edits[key])
                new["forms"] = [{"form": str(r["form"]), "purpose": str(r["purpose"] or ""), "days": int(r["days"] or 0),
                                 "basis": r["basis"] or "board"} for r in forms_df.fillna("").to_dict("records") if str(r["form"]).strip()]
                st.session_state.rm_custom, st.session_state.rm_custom_for = new, base_inputs_sig()
                st.rerun()
        if st.session_state.rm_custom and st.button("Reset to the recommended roadmap"):
            st.session_state.rm_custom = None
            st.rerun()

    with st.container(border=True):
        st.markdown(f"**🤖 AI supplementary review — {st.session_state.p_ai_provider if ai_enabled() else 'AI off'}**")
        st.caption("Sends only the event, classification, your answers and this anonymous roadmap.")
        st.button("Ask AI to review the roadmap", on_click=ai_review_roadmap, disabled=not ai_enabled(),
                  help=None if ai_enabled() else "Configure AI in the sidebar.")
        rv = st.session_state.ai_review
        if rv:
            for label, key in (("Additional points", "additional_points"), ("Possible gaps", "possible_gaps"),
                               ("Questions to consider", "questions_to_consider")):
                if rv.get(key):
                    st.markdown(f"**{label}**")
                    for x in rv[key]:
                        st.markdown(f"- {x}")
            if st.button("Add the AI points to the roadmap notes"):
                new = copy.deepcopy(rm)
                for x in (rv.get("additional_points") or []) + (rv.get("possible_gaps") or []):
                    _add(new, "notes", "AI: " + str(x))
                st.session_state.rm_custom, st.session_state.rm_custom_for = new, base_inputs_sig()
                st.rerun()

    with st.container(border=True):
        if roadmap_approved():
            st.success("✅ Roadmap approved. Continue to the document templates.")
        else:
            st.markdown("**Approve the roadmap** to generate the documents. Any later change will need approval again.")
            if st.button("Approve compliance roadmap", type="primary"):
                st.session_state.approved_sig = sig_of(rm)
                st.rerun()
    nav_buttons(1, 3, next_help="Approve the roadmap first.")

# ================================================================== STEP 3
elif cur == 3:
    rm = current_roadmap()
    st.session_state.roadmap = rm
    st.subheader("Step 3 · Generate and review anonymous document templates")
    st.markdown('<div class="privacy">These templates contain only {{PLACEHOLDERS}}. No company information is used here.</div>',
                unsafe_allow_html=True)
    rec = recommended_docs(ev, rm)
    if st.session_state.docs_for != sig_of(rm):
        st.session_state.p_docs = rec
        st.session_state.docs_for = sig_of(rm)
    options = list(DOC_LIBRARY) + list(st.session_state.custom_docs)
    st.session_state.p_docs = [d for d in st.session_state.p_docs if d in options]

    with st.container(border=True):
        st.markdown("**Documents for this corporate event**")
        st.multiselect("Select or deselect documents", options, key="p_docs", format_func=static_title)
        st.caption("Recommended: " + ", ".join(doc_title(k, rm) for k in rec))
        a1, a2 = st.columns([3, 1])
        a1.text_input("Add another document (title)", key="new_doc_title", placeholder="e.g. Intimation to bank")

        def _add_doc():
            t = st.session_state.get("new_doc_title", "").strip()
            if t:
                k = f"custom_{len(st.session_state.custom_docs) + 1}"
                st.session_state.custom_docs[k] = t
                st.session_state.p_docs = list(st.session_state.p_docs) + [k]
                st.session_state.new_doc_title = ""
        a2.button("Add document", on_click=_add_doc, use_container_width=True)

    for k in selected_docs():
        if not st.session_state.get("p_tpl_" + k):
            st.session_state["p_tpl_" + k] = local_template(k, ev, rm)
            st.session_state.tpl_source[k] = "Local template"
            st.session_state.tpl_for[k] = sig_of(rm)
    stale = [k for k in selected_docs() if st.session_state.tpl_for.get(k) != sig_of(rm)]
    if stale:
        st.warning(f"{len(stale)} template(s) were created before the roadmap last changed.")
        st.button("Regenerate them from the updated roadmap", on_click=regenerate_local, args=(stale,))

    with st.container(border=True):
        st.markdown(f"**🤖 Draft with AI — {st.session_state.p_ai_provider if ai_enabled() else 'AI off: configure Gemini in the sidebar'}**")
        st.caption("AI receives the document type, event, classification and the anonymous roadmap only.")
        b1, b2 = st.columns([3, 1])
        st.session_state.p_ai_docs = [d for d in st.session_state.get("p_ai_docs", []) if d in selected_docs()]
        b1.multiselect("Documents to (re)generate with AI", selected_docs(), key="p_ai_docs", format_func=static_title)
        b2.button("Generate with AI", type="primary", disabled=not ai_enabled() or not st.session_state.get("p_ai_docs"),
                  on_click=lambda: ai_generate_docs(list(st.session_state.get("p_ai_docs", []))), use_container_width=True,
                  help=None if ai_enabled() else "Configure AI in the sidebar.")

    with st.container(border=True):
        st.markdown("**Review and edit templates**")
        summary = [{"Document": doc_title(k, rm), "Source": st.session_state.tpl_source.get(k, "Local template"),
                    "Placeholders": len(set(TOKEN_RE.findall(st.session_state.get("p_tpl_" + k, ""))))} for k in selected_docs()]
        st.dataframe(pd.DataFrame(summary), hide_index=True, use_container_width=True)
        if selected_docs():
            init("p_review_doc", selected_docs()[0])
            if st.session_state.p_review_doc not in selected_docs():
                st.session_state.p_review_doc = selected_docs()[0]
            k = st.selectbox("Document", selected_docs(), key="p_review_doc", format_func=static_title)
            st.text_area("Template (you can edit it; keep the {{PLACEHOLDERS}})", key="p_tpl_" + k, height=430)
            toks = sorted(set(TOKEN_RE.findall(st.session_state.get("p_tpl_" + k, ""))))
            st.markdown("Placeholders in this document: " + pills(toks), unsafe_allow_html=True)
            r1, r2, _ = st.columns([1, 1, 2])
            r1.button("Regenerate (local)", on_click=regenerate_local, args=([k],), use_container_width=True)
            r2.button("Regenerate (AI)", on_click=ai_generate_docs, args=([k],), disabled=not ai_enabled(), use_container_width=True)
    nav_buttons(2, 4, next_help="Select at least one document.")

# ================================================================== STEP 4
elif cur == 4:
    rm = current_roadmap()
    st.session_state.roadmap = rm
    st.subheader("Step 4 · Enter company and transaction details")
    st.markdown('<div class="privacy">🔒 Everything entered here stays on this computer, is used only to fill the documents, '
                'and is cleared when you close the app. It is never sent to AI.</div>', unsafe_allow_html=True)
    texts = [st.session_state.get("p_tpl_" + k, "") for k in selected_docs()]
    toks = tokens_needed(texts)
    user_toks = [t for t in toks if t not in ("SIGNATURE_BLOCK", "AUTHORISATION_PHRASE")]
    with st.container(border=True):
        st.markdown("**📥 Import company details from MCA master data**")
        st.caption("Upload the company master data Excel downloaded from the MCA portal (sheets: MasterData, Director Details). "
                   "It fills the company details, directors present, Chairman and signatory. Read locally; never stored or sent to AI.")
        u1, u2 = st.columns([3, 1])
        u1.file_uploader("MCA master data (.xlsx)", type=["xlsx", "XLSX", "xls"], key="mca_upload", label_visibility="collapsed")
        u2.button("Import MCA data", on_click=import_mca, type="primary", use_container_width=True)
        if st.session_state.get("mca_directors"):
            st.markdown("Active directors from MCA: " + pills([f"{d['name']} ({d['din'] or 'no DIN'})" for d in st.session_state.mca_directors], "ok"),
                        unsafe_allow_html=True)
        mc = st.session_state.get("mca_classes")
        if mc and sorted(mc) != sorted(st.session_state.p_classes):
            st.warning(f"MCA data shows the company as: {', '.join(mc)}. In Step 1 you selected: {', '.join(st.session_state.p_classes)}. "
                       "The classification affects the forms and exemptions.")
            st.button("Use the MCA classification (re-approve the roadmap)", on_click=apply_mca_classification)
    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        c1.button("🧪 Fill Sample Dummy Company Data", on_click=fill_sample, args=(toks,), use_container_width=True)
        c2.download_button("⬇️ Download Excel template", excel_template(toks), "Company_Profile_Template.xlsx",
                           "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", use_container_width=True)
        with c3:
            st.file_uploader("Import company profile (Excel)", type=["xlsx"], key="xl_upload", label_visibility="collapsed")
            st.button("⬆️ Import from Excel", on_click=import_excel, use_container_width=True)
        st.caption("Or use the app's own Excel template for meeting and transaction details. Files are read locally and not stored.")

    groups = {"A": [], "B": [], "C": [], "D": [], "E": []}
    for t in user_toks:
        groups[field_spec(t)[0]].append(t)
    if "SIGNATURE_BLOCK" in toks and not groups["D"]:
        groups["D"] = []
    order = list(STANDARD_FIELDS)
    for g in "ABCD":
        groups[g].sort(key=lambda t: order.index(t) if t in order else 999)

    needs_d = "SIGNATURE_BLOCK" in toks or "AUTHORISATION_PHRASE" in toks
    for g in "ABCDE":
        if not groups[g] and not (g == "D" and needs_d):
            continue
        with st.container(border=True):
            st.markdown(f"**{GROUP_TITLES[g]}**")
            dopts = director_options()
            if g == "D" and "AUTHORISATION_PHRASE" in toks:
                st.markdown("*Who is authorised by the resolution* (to sign forms, file e-forms and implement the decision)")
                init("p_auth_mode", AUTH_MODES[0])
                init("p_auth_people", "")
                st.radio("Authorised person(s)", AUTH_MODES, key="p_auth_mode", horizontal=True)
                if st.session_state.p_auth_mode != AUTH_MODES[0]:
                    if dopts:
                        st.multiselect("Choose from the directors", [d["name"] for d in dopts], key="authpick", on_change=pick_authorised)
                    st.text_area("Authorised person(s) — one per line: Name, DIN or membership no., Designation", key="p_auth_people", height=80)
                    if not auth_people():
                        st.error("Enter at least one authorised person.")
                st.caption("Resolution wording: “FURTHER RESOLVED THAT " + TOKEN_RE.sub("…", _auth_phrase()) + " to …”")
                st.divider()
            if g == "D" and "SIGNATURE_BLOCK" in toks:
                st.markdown("*Who signs the documents* (certified true copies, notices, letters)")
                init("p_sig_mode", "Single signatory")
                init("p_sig_count", 1)
                st.radio("Signatories", ["Single signatory", "Multiple signatories"], key="p_sig_mode", horizontal=True)
                if st.session_state.p_sig_mode == "Multiple signatories":
                    if st.session_state.p_sig_count < 2:
                        st.session_state.p_sig_count = 2
                    st.selectbox("Number of signatories", [2, 3, 4], key="p_sig_count")
                else:
                    st.session_state.p_sig_count = 1
                for i in range(1, int(st.session_state.p_sig_count) + 1):
                    if dopts:
                        st.selectbox(f"Signatory {i} — pick from the directors (optional)", [""] + [d["name"] for d in dopts],
                                     key=f"sigpick_{i}", on_change=pick_signatory, args=(i,))
                    s1, s2, s3 = st.columns(3)
                    for col, suf, lab in ((s1, "name", "Name"), (s2, "desig", "Designation"), (s3, "id", "DIN or membership number")):
                        init(f"p_sig_{i}_{suf}", "Director" if suf == "desig" else "")
                        col.text_input(f"Signatory {i} — {lab}", key=f"p_sig_{i}_{suf}")
                    v = str(st.session_state.get(f"p_sig_{i}_id", "")).strip()
                    if v and "secretary" not in str(st.session_state.get(f"p_sig_{i}_desig", "")).lower() and not DIN_RE.fullmatch(v):
                        s3.error("DIN should be 8 digits.")
            if g == "E" and st.session_state.get("mca_directors"):
                for t in groups[g]:
                    if t.endswith("_NAME") and t[:-5] + "_DIN" in groups[g]:
                        prefix = t[:-5]
                        st.selectbox(f"Pick {field_spec(t)[1].lower()} from the MCA director list (optional)",
                                     [""] + [d["name"] for d in st.session_state.mca_directors],
                                     key=f"mca_pick_{prefix}", on_change=pick_mca_director, args=(prefix,))
            cols = st.columns(2)
            for i, t in enumerate(groups[g]):
                field_widget(t, cols[i % 2])

    user_toks = [t for t in user_toks if t != "AUTHORISATION_PHRASE"]
    filled = sum(1 for t in user_toks if has(t)) + (1 if "SIGNATURE_BLOCK" in toks and "{{" not in _sig_block() else 0) \
        + (1 if "AUTHORISATION_PHRASE" in toks and "{{" not in _auth_phrase() else 0)
    total = len(user_toks) + (1 if "SIGNATURE_BLOCK" in toks else 0) + (1 if "AUTHORISATION_PHRASE" in toks else 0)
    st.progress(filled / total if total else 1.0, text=f"Details completed: {filled} of {total}")
    nav_buttons(3, 5, next_label="Preview documents")

# ================================================================== STEP 5
elif cur == 5:
    rm = current_roadmap()
    st.session_state.roadmap = rm
    st.subheader("Step 5 · Final preview and professional review")
    docs = selected_docs()
    autos = {k: fill_text(st.session_state.get("p_tpl_" + k, ""), rm) for k in docs}
    for k in docs:
        if "p_fin_" + k not in st.session_state:
            st.session_state["p_fin_" + k] = autos[k]
            st.session_state.final_auto[k] = autos[k]
    edited = [k for k in docs if st.session_state["p_fin_" + k] != st.session_state.final_auto.get(k)]
    affected = [k for k in docs if autos[k] != st.session_state.final_auto.get(k)]

    if affected:
        with st.container(border=True):
            st.warning(f"Company, meeting or template details have changed. {len(affected)} document(s) can be updated.")
            clash = [k for k in affected if k in edited]
            overwrite = False
            if clash:
                overwrite = st.checkbox("Also overwrite these manually edited documents: " + ", ".join(doc_title(k, rm) for k in clash))

            def _update(ow=overwrite):
                for k in affected:
                    if k in edited and not ow:
                        continue
                    st.session_state["p_fin_" + k] = autos[k]
                    st.session_state.final_auto[k] = autos[k]
                flash("Documents updated with the latest details.")
            st.button("Update all affected documents", on_click=_update, type="primary")

    status = {k: unresolved(st.session_state["p_fin_" + k]) for k in docs}
    ready = [k for k in docs if not status[k]]
    with st.container(border=True):
        k1, k2, k3 = st.columns(3)
        kpi(k1, "Documents", len(docs))
        kpi(k2, "Ready for export", f"{len(ready)} of {len(docs)}")
        kpi(k3, "Manually edited", len(edited))
        st.progress(len(ready) / len(docs) if docs else 0.0, text="Document readiness")
        missing = sorted({t for v in status.values() for t in v})
        if missing:
            st.error("Missing information: " + ", ".join(missing_label(t) for t in missing) + ". Complete it in Step 4.")
            st.button("Go to Step 4 to complete the details", on_click=go, args=(4,))

    t1, t2, t3 = st.tabs(["📄 Documents", "🗓️ Meeting, references and deadlines", "🎨 Formatting"])
    with t1:
        init("p_preview_doc", docs[0])
        if st.session_state.p_preview_doc not in docs:
            st.session_state.p_preview_doc = docs[0]
        st.caption("Status: " + " · ".join(("✅ " if not status[x] else "⚠️ ") + static_title(x) for x in docs))
        k = st.selectbox("Select document", docs, key="p_preview_doc", format_func=static_title)
        if status[k]:
            st.markdown("Unresolved: " + pills(status[k], "warn"), unsafe_allow_html=True)
        st.text_area("Final content (editable)", key="p_fin_" + k, height=480)

        def _reset(key=k):
            st.session_state["p_fin_" + key] = autos[key]
            st.session_state.final_auto[key] = autos[key]
        st.button("Reset this document to the automatically filled version", on_click=_reset)
        st.caption("Add or remove documents in Step 3. Text formatting markup: # title, ## heading, | table |, @@SIG signature.")
    with t2:
        c1, c2 = st.columns(2)
        with c1:
            with st.container(border=True):
                st.markdown("**Meeting details**")
                for t in ("BOARD_MEETING_DATE", "BOARD_MEETING_TIME", "BOARD_MEETING_VENUE", "BOARD_MEETING_MODE"):
                    if rm["board_required"]:
                        field_widget(t)
                if rm["members_required"]:
                    for t in ("MEMBERS_MEETING_DATE", "MEMBERS_MEETING_TIME", "MEMBERS_MEETING_VENUE", "MEMBERS_MEETING_MODE"):
                        field_widget(t)
                st.caption("After changing these, use 'Update all affected documents' above.")
        with c2:
            with st.container(border=True):
                st.markdown("**Statutory references**")
                st.markdown(pills(rm["sections"]) + pills(rm["rules"], "ok"), unsafe_allow_html=True)
                st.markdown("**Filing deadlines**")
                rows = roc_rows(rm)
                if rows:
                    st.dataframe(pd.DataFrame(rows).rename(columns={"form": "Form", "purpose": "Purpose", "due": "Due"}),
                                 hide_index=True, use_container_width=True)
                else:
                    st.caption("No ROC e-form filing required.")
            with st.container(border=True):
                st.markdown("**Minutes and certified true copies**")
                st.caption("These remain drafts until you confirm that the meeting was held, the resolution passed and the proceedings verified.")
                if rm["board_required"]:
                    init("p_confirm_board", False)
                    st.checkbox("The Board meeting has taken place, the resolution was passed and the proceedings are verified.", key="p_confirm_board")
                if rm["members_required"]:
                    init("p_confirm_members", False)
                    st.checkbox("The general meeting has taken place, the resolution was passed and the proceedings are verified.", key="p_confirm_members")
    with t3:
        c1, c2, c3 = st.columns(3)
        c1.number_input("Font size (pt)", 9.0, 14.0, step=0.5, key="p_fmt_font_size")
        c2.number_input("Line spacing", 1.0, 2.0, step=0.05, key="p_fmt_line_spacing")
        c3.selectbox("Signature alignment", ["Left", "Right"], key="p_fmt_sig_align")
        m1, m2, m3, m4 = st.columns(4)
        m1.number_input("Top margin (cm)", 1.0, 6.0, step=0.1, key="p_fmt_margin_top")
        m2.number_input("Bottom margin (cm)", 1.0, 6.0, step=0.1, key="p_fmt_margin_bottom")
        m3.number_input("Left margin (cm)", 1.0, 6.0, step=0.1, key="p_fmt_margin_left")
        m4.number_input("Right margin (cm)", 1.0, 6.0, step=0.1, key="p_fmt_margin_right")
        l1, l2 = st.columns(2)
        l1.toggle("Pre-printed letterhead mode (no company header)", key="p_fmt_letterhead")
        if st.session_state.p_fmt_letterhead:
            l2.number_input("Top margin for letterhead (inches)", 0.5, 4.0, step=0.1, key="p_fmt_letterhead_top_in")
        st.caption("Paper: A4 · Font: Times New Roman · Body text justified.")
    nav_buttons(4, 6, next_label="Download")

# ================================================================== STEP 6
elif cur == 6:
    rm = current_roadmap()
    st.subheader("Step 6 · Download final documents")
    docs = selected_docs()
    fmt = current_fmt()
    company = {"name": fmt_value("COMPANY_NAME") or "", "cin": fmt_value("CIN") or "",
               "ro": fmt_value("REGISTERED_OFFICE") or "", "email": fmt_value("COMPANY_EMAIL") or ""}
    finals = {k: st.session_state.get("p_fin_" + k) or fill_text(st.session_state.get("p_tpl_" + k, ""), rm) for k in docs}
    blocked = [k for k in docs if unresolved(finals[k])]

    def is_draft(k):
        d = DOC_LIBRARY.get(k, {}).get("draft")
        return (d == "board" and not st.session_state.get("p_confirm_board")) or \
               (d == "members" and not st.session_state.get("p_confirm_members"))

    def fname(k):
        cname = slug(re.sub(r"(?i)\b(private limited|limited|pvt\.? ltd\.?)\b", "", company["name"]), 30) or "Company"
        return f"{cname}_{slug(ev['label'], 28)}_{slug(doc_title(k, rm), 40)}{'_DRAFT' if is_draft(k) else ''}.docx"

    def item(k):
        return {"text": finals[k], "header": DOC_LIBRARY.get(k, {}).get("header", True), "draft": is_draft(k)}

    if blocked:
        st.error("Export is blocked for these documents because placeholders remain unresolved: "
                 + ", ".join(doc_title(k, rm) for k in blocked) + ". Complete the details in Step 4 or edit them in Step 5.")
    drafts = [k for k in docs if is_draft(k)]
    if drafts:
        st.info("Marked DRAFT until the meeting is confirmed in Step 5: " + ", ".join(doc_title(k, rm) for k in drafts))

    ok_docs = [k for k in docs if k not in blocked]
    files = {k: build_docx([item(k)], fmt, company) for k in ok_docs}

    with st.container(border=True):
        st.markdown("**Complete documentation kit**")
        c1, c2 = st.columns(2)
        if not blocked and ok_docs:
            combined = build_docx([item(k) for k in ok_docs], fmt, company)
            c1.download_button("📘 Download all as one combined Word file", combined,
                               f"{fname(ok_docs[0]).split('_')[0]}_{slug(ev['label'], 28)}_Complete_Kit.docx",
                               "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                               type="primary", use_container_width=True)
            zbuf = io.BytesIO()
            with zipfile.ZipFile(zbuf, "w", zipfile.ZIP_DEFLATED) as z:
                for k in ok_docs:
                    z.writestr(fname(k), files[k])
            c2.download_button("🗂️ Download all Word files as ZIP", zbuf.getvalue(),
                               f"{fname(ok_docs[0]).split('_')[0]}_{slug(ev['label'], 28)}_Documents.zip", "application/zip",
                               type="primary", use_container_width=True)
        else:
            c1.button("📘 Combined Word file", disabled=True, use_container_width=True)
            c2.button("🗂️ ZIP of all Word files", disabled=True, use_container_width=True)

    with st.container(border=True):
        st.markdown("**Checklists**")
        c1, c2 = st.columns(2)
        for col, k in ((c1, "roc_checklist"), (c2, "post_checklist")):
            if k in files:
                col.download_button(f"✅ {doc_title(k, rm)}", files[k], fname(k),
                                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                    use_container_width=True, key=f"chk_{k}")
            else:
                col.caption(f"{doc_title(k, rm)}: not selected or not ready.")

    with st.container(border=True):
        st.markdown("**Individual documents (editable Word format)**")
        cols = st.columns(3)
        for i, k in enumerate(docs):
            with cols[i % 3]:
                if k in files:
                    st.download_button(("📝 " if is_draft(k) else "📄 ") + doc_title(k, rm), files[k], fname(k),
                                       "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                                       use_container_width=True, key=f"dl_{k}")
                else:
                    st.button("⚠️ " + doc_title(k, rm), disabled=True, use_container_width=True, key=f"bl_{k}")

    with st.container(border=True):
        st.markdown("**Start a new corporate event**")
        keep = st.radio("Company information", ["Retain the current company profile for another event",
                                                "Clear all company information and start fresh"], key="new_event_choice")
        st.button("Start New Corporate Event", type="primary",
                  on_click=reset_session, args=(keep.startswith("Retain"),))
    nav_buttons(5, None)
