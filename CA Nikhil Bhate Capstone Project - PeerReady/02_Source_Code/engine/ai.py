"""
AI layer – three jobs only, all reviewable by the user before scoring:
  1. map QC-manual text to checklist items (with evidence quotes)
  2. classify engagement-file document names into standard evidence types
  3. draft the narrative executive summary from computed findings (numbers are
     passed in; the model is told not to alter them)

Engines (chosen in the sidebar):
  offline  – deterministic keyword engine (default; nothing leaves the computer, no credits)
  gemini   – Google Gemini with a Google AI Studio key (optional)
If an AI call fails (no credits, network, bad JSON) the keyword engine is used and the user is told.
"""
from __future__ import annotations

import json
import re

DOC_TYPES = {
    # order matters – first match wins
    "eqcr": r"\bEQCR\b|quality reviewer",
    "signed_report": r"report.*signed|signed.*(report|certificate)",
    "udin": r"\bUDIN\b",
    "engagement_letter": r"\bEL_|engagement\s+(ltr|letter)|letter of engagement",
    "independence_decl": r"indep",
    "representation_letter": r"\bMRL\b|rep(resentation)?\s+letter|written representations",
    "partner_review": r"review\s+(notes|sign|points)|\bEP review",
    "planning_memo": r"planning|strategy|audit plan",
    "risk_assessment": r"\bRA_|risk|ROMM|understanding entity",
    "materiality": r"materiality|PM\s*&\s*OM",
    "file_assembly": r"archive|file assembly",
}
DOC_TYPE_LABELS = {
    "engagement_letter": "Engagement letter", "independence_decl": "Independence declaration",
    "planning_memo": "Planning memorandum", "risk_assessment": "Risk assessment", "materiality": "Materiality",
    "representation_letter": "Management representation letter", "partner_review": "Partner review sign-off",
    "eqcr": "EQCR sign-off", "file_assembly": "File assembly / archival", "signed_report": "Signed report",
    "udin": "UDIN record", "other": "Other working paper",
}



# --------------------------------------------------------------------------
# Provider plumbing
# --------------------------------------------------------------------------
def describe(ai: dict | None) -> str:
    if not ai or ai.get("provider", "offline") == "offline":
        return "offline keyword engine"
    return f"Gemini ({ai.get('model')})"


def _active(ai):
    return bool(ai) and ai.get("provider", "offline") != "offline"


def _parse_json(text: str):
    """Models sometimes wrap JSON in prose or code fences – extract it."""
    t = text.strip()
    t = re.sub(r"^```(?:json)?|```$", "", t, flags=re.M).strip()
    try:
        return json.loads(t)
    except json.JSONDecodeError:
        m = re.search(r"(\[.*\]|\{.*\})", t, flags=re.S)
        if not m:
            raise
        return json.loads(m.group(1))


def _gemini(prompt: str, ai: dict, json_mode: bool, temperature: float) -> str:
    from google import genai  # lazy import: not needed offline
    client = genai.Client(api_key=ai["api_key"])
    cfg = {"temperature": temperature}
    if json_mode:
        cfg["response_mime_type"] = "application/json"
    return client.models.generate_content(model=ai.get("model", "gemini-2.5-flash"), contents=prompt, config=cfg).text


def ask(prompt: str, ai: dict, json_mode=True, temperature=0.0):
    out = _gemini(prompt, ai, json_mode, temperature)
    return _parse_json(out) if json_mode else out.strip()


# --------------------------------------------------------------------------
# 1. QC manual mapping
# --------------------------------------------------------------------------
def map_manual_keywords(sections, items):
    """Deterministic engine: >=2 keyword hits = Present, 1 = Partial, 0 = Missing.
    Evidence is quoted from the section with the most hits."""
    out = []
    for it in items:
        kws = [k.lower() for k in it["keywords"]]
        hits_all, best = set(), (0, "", "")
        for head, body in sections:
            low = body.lower()
            found = [k for k in kws if k in low]
            hits_all |= set(found)
            if len(found) > best[0]:
                i = low.find(found[0])
                s = low.rfind(".", 0, i) + 1
                e = low.find(".", i)
                best = (len(found), head, body[s:(e + 1 if e > 0 else len(body))].strip())
        n = len(hits_all)
        status = "Present" if n >= 2 else "Partial" if n else "Missing"
        out.append(dict(id=it["id"], status=status, section=best[1], evidence=best[2][:300],
                        method=f"keyword ({n}/{len(kws)} terms)"))
    return out


def _manual_prompt(sections, items):
    manual = "\n\n".join(f"### {h}\n{b}" for h, b in sections)
    req = [{"id": i["id"], "requirement": i["question"]} for i in items]
    return f"""You are assisting an ICAI peer reviewer. Read the firm's Quality Control manual and,
for EACH requirement, decide whether the manual contains a policy that addresses it.
Return a JSON list of objects {{"id", "status", "section", "evidence"}} where
status is "Present" (clearly addressed), "Partial" (mentioned but incomplete) or "Missing";
section is the manual heading; evidence is a SHORT verbatim quote (max 40 words) from the manual,
or "" if Missing. Do not invent text that is not in the manual.

REQUIREMENTS:
{json.dumps(req, indent=1)}

QC MANUAL:
{manual}
"""


def map_manual_ai(sections, items, ai):
    data = ask(_manual_prompt(sections, items), ai)
    if isinstance(data, dict):                       # some models wrap the list
        data = next((v for v in data.values() if isinstance(v, list)), [])
    by_id = {str(d.get("id")): d for d in data if isinstance(d, dict)}
    fallback = {m["id"]: m for m in map_manual_keywords(sections, items)}
    text = " ".join(b for _, b in sections).lower()
    out = []
    for it in items:
        d = by_id.get(it["id"])
        if d is None:                                 # model skipped it -> keyword result, flagged
            out.append(dict(fallback[it["id"]], method=fallback[it["id"]]["method"] + " · AI gave no answer"))
            continue
        st = d.get("status", "Missing")
        st = st if st in ("Present", "Partial", "Missing") else "Missing"
        ev = str(d.get("evidence", ""))[:300]
        method = f"AI – {describe(ai)}"
        # guard against invented quotes: evidence must appear in the manual
        probe = re.sub(r"\s+", " ", ev.lower())[:60].strip(' ."')
        if st != "Missing" and probe and probe not in re.sub(r"\s+", " ", text):
            method += " · ⚠ quote not found in manual – verify"
        out.append(dict(id=it["id"], status=st, section=str(d.get("section", "")), evidence=ev, method=method))
    return out


def map_manual(sections, items, ai: dict | None = None):
    if _active(ai):
        try:
            return map_manual_ai(sections, items, ai), None
        except Exception as e:  # network / quota / parsing – fall back, but tell the user
            return map_manual_keywords(sections, items), f"AI call failed ({e.__class__.__name__}: {str(e)[:120]}); keyword engine used."
    return map_manual_keywords(sections, items), None


# --------------------------------------------------------------------------
# 2. Document classification
# --------------------------------------------------------------------------
def classify_keywords(names):
    res = {}
    for n in names:
        res[n] = "other"
        for t, pat in DOC_TYPES.items():
            if re.search(pat, n, re.I):
                res[n] = t
                break
    return res


def classify_ai(names, ai):
    prompt = f"""Classify each audit working-paper file name into exactly one evidence type.
Allowed types: {list(DOC_TYPE_LABELS)}.
Use "other" for routine working papers (trial balance, confirmations, vouching etc.).
Return a JSON object mapping each file name to its type.
FILE NAMES: {json.dumps(sorted(set(names)))}"""
    data = ask(prompt, ai)
    kw = classify_keywords(names)
    return {n: (data.get(n) if isinstance(data, dict) and data.get(n) in DOC_TYPE_LABELS else kw[n]) for n in names}


def classify_documents(names, ai: dict | None = None):
    names = list(names)
    if _active(ai):
        try:
            return classify_ai(names, ai), None
        except Exception as e:
            return classify_keywords(names), f"AI call failed ({e.__class__.__name__}: {str(e)[:120]}); keyword engine used."
    return classify_keywords(names), None


# --------------------------------------------------------------------------
# 3. Narrative summary
# --------------------------------------------------------------------------
def template_summary(firm, overall, band, el_scores, n_gaps, n_high, top):
    lines = [
        f"{firm} scored {overall:.0f}/100 on the pre-peer-review readiness assessment, "
        f"which falls in the band \"{band}\".",
        f"The assessment identified {n_gaps} gap(s), of which {n_high} are high severity.",
        "Weakest areas: " + ", ".join(f"{k} ({v:.0f})" for k, v in el_scores[:3]) + ".",
    ]
    if top:
        lines.append("Priority actions: " + "; ".join(t.rstrip(". ") for t in top[:4]) + ".")
    lines.append("Findings are based on the documents supplied and the checklist configuration; "
                 "they are a self-assessment aid and not a peer review opinion.")
    return " ".join(lines)


def ai_summary(payload: dict, ai: dict):
    prompt = f"""Write a concise executive summary (150-220 words, plain professional English,
Indian CA firm context) for a pre-peer-review readiness report. Use ONLY the facts and numbers
in the JSON. Do not change, round or add numbers. Do not give a peer review opinion; state that
this is a self-assessment aid. End with the three most important actions.
JSON: {json.dumps(payload, default=str)}"""
    return ask(prompt, ai, json_mode=False, temperature=0.2)
