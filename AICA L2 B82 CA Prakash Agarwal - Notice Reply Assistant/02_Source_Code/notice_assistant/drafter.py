"""Builds the issue analysis and the reply draft - with AI, or offline from a template."""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime

from . import prompts
from .extractor import format_inr
from .llm import call_llm, parse_json_reply
from .redactor import MaskBook

OFFLINE = "Offline (no AI - rule-based draft)"


@dataclass
class AuditEntry:
    timestamp: str
    step: str
    provider: str
    model: str
    identifiers_masked: int
    characters_sent: int
    masked_prompt_preview: str = ""

    def as_dict(self) -> dict:
        return self.__dict__.copy()


@dataclass
class Position:
    issue: str
    stance: str = "Not decided"  # Dispute / Accept / Partly accept / Not decided
    explanation: str = ""
    documents: str = ""


@dataclass
class EngineSettings:
    provider: str = OFFLINE
    api_key: str = ""
    model: str = ""
    base_url: str = ""
    book: MaskBook | None = None  # None = masking switched off


# ---------------------------------------------------------------- shared helpers


def facts_block(facts, rule, deadline) -> str:
    lines = [
        f"Law: {facts.law}",
        f"Notice type: {rule['title'] if rule else 'Not identified'}",
        f"Legal basis (per knowledge base): {rule['legal_basis'] if rule else 'Not identified'}",
        f"Reference number: {facts.reference_no or 'Not found'}",
        f"DIN: {facts.din or 'Not found in the notice'}",
        f"Notice date: {facts.notice_date.strftime('%d.%m.%Y') if facts.notice_date else 'Not found'}",
        f"Reply due by: {deadline.due_date.strftime('%d.%m.%Y') if deadline.due_date else 'Not found'}",
        f"GSTIN(s): {', '.join(facts.gstins) or '-'}",
        f"PAN(s): {', '.join(facts.pans) or '-'}",
        f"Financial year(s): {', '.join(facts.financial_years) or '-'}",
        f"Assessment year(s): {', '.join(facts.assessment_years) or '-'}",
        f"Sections cited: {', '.join(facts.sections) or '-'}",
        f"Rules cited: {', '.join(facts.rules) or '-'}",
        f"Largest amount mentioned: {format_inr(facts.largest_amount)}",
    ]
    return "\n".join(lines)


def _audit(step, settings: EngineSettings, masked_prompt: str, masked_count: int) -> AuditEntry:
    return AuditEntry(
        timestamp=datetime.now().strftime("%d.%m.%Y %H:%M:%S"),
        step=step,
        provider=settings.provider,
        model=settings.model or "-",
        identifiers_masked=masked_count,
        characters_sent=len(masked_prompt) if settings.provider != OFFLINE else 0,
        masked_prompt_preview=masked_prompt[:1500] if settings.provider != OFFLINE else "",
    )


def _mask_all(texts: list[str], settings: EngineSettings):
    """Masks several texts with the case's MaskBook (one consistent token map)."""
    if settings.book is None:
        return texts, None
    return [settings.book.mask(t) for t in texts], settings.book


def _ask(settings: EngineSettings, system: str, prompt: str, max_tokens: int) -> str:
    return call_llm(settings.provider, settings.api_key, settings.model, system, prompt,
                    max_tokens=max_tokens, base_url=settings.base_url)


# ---------------------------------------------------------------- analysis


def offline_analysis(facts, rule) -> dict:
    issues = []
    for i, para in enumerate(facts.candidate_issues, start=1):
        issues.append(
            {
                "no": i,
                "issue": para,
                "amount": None,
                "provision": None,
                "documents_needed": ["[DOCUMENTS - TO BE IDENTIFIED BY THE CA]"],
                "possible_lines_of_reply": [],
            }
        )
    if not issues:
        issues.append(
            {
                "no": 1,
                "issue": "Issues could not be picked out automatically. Please type the issue(s) raised in the notice.",
                "amount": None,
                "provision": None,
                "documents_needed": [],
                "possible_lines_of_reply": [],
            }
        )
    flags = []
    if not facts.din:
        flags.append("No DIN found in the notice text - check whether a DIN is quoted on the document.")
    if facts.mentions_it_act_2025:
        flags.append("The notice refers to the Income-tax Act, 2025 - the knowledge base maps 1961 Act sections; verify the provisions.")
    return {
        "summary": (
            f"{rule['title']} under the {facts.law} law." if rule else f"{facts.law} notice (type not identified)."
        )
        + " Offline mode: issues below are the numbered paragraphs that mention a discrepancy.",
        "issues": issues,
        "missing_information": [],
        "red_flags": flags,
    }


def analyse(notice_text: str, facts, rule, deadline, settings: EngineSettings):
    if settings.provider == OFFLINE:
        return offline_analysis(facts, rule), _audit("Analysis", settings, "", 0)

    (masked_notice, masked_facts), red = _mask_all([notice_text, facts_block(facts, rule, deadline)], settings)
    prompt = prompts.ANALYSE_PROMPT.format(facts=masked_facts, notice=masked_notice)
    raw = _ask(settings, prompts.SYSTEM_PROMPT, prompt, 3000)
    if red:
        raw = red.restore(raw)
    result = parse_json_reply(raw)
    result.setdefault("issues", [])
    result.setdefault("missing_information", [])
    result.setdefault("red_flags", [])
    return result, _audit("Analysis", settings, prompt, red.count_in(prompt) if red else 0)


# ---------------------------------------------------------------- drafting


def positions_block(positions: list[Position]) -> str:
    rows = []
    for i, p in enumerate(positions, start=1):
        rows.append(
            f"Issue {i}: {p.issue}\n"
            f"  Client's stand: {p.stance}\n"
            f"  Explanation: {p.explanation.strip() or '[NOT PROVIDED]'}\n"
            f"  Documents available: {p.documents.strip() or '[NOT PROVIDED]'}"
        )
    return "\n\n".join(rows) or "[NO ISSUES LISTED]"


def issue_heading(issue: str, limit: int = 110) -> str:
    """Short heading for an issue: the label before a colon, else the first words."""
    issue = issue.strip()
    if ":" in issue[:80]:
        return issue.split(":", 1)[0].strip()
    if len(issue) <= limit:
        return issue
    return issue[:limit].rsplit(" ", 1)[0].rstrip(",;.") + " ..."


def offline_draft(facts, rule, deadline, positions: list[Position], tone: str) -> str:
    gstin = facts.gstins[0] if facts.gstins else "[GSTIN]"  # first GSTIN = addressee
    pan = facts.pans[0] if facts.pans else "[PAN]"
    reg_line = f"GSTIN: {gstin}" if facts.law == "GST" else f"PAN: {pan}"
    if facts.financial_years:
        period = "F.Y. " + ", ".join(facts.financial_years)
    elif facts.assessment_years:
        period = "A.Y. " + ", ".join(facts.assessment_years)
    else:
        period = "[PERIOD]"
    n_date = facts.notice_date.strftime("%d.%m.%Y") if facts.notice_date else "[DATE OF NOTICE]"
    title = rule["title"] if rule else "[NATURE OF NOTICE]"
    reply_form = rule["reply_form"] if rule else "[REPLY FORM]"

    out = [
        "To,",
        "[DESIGNATION OF THE PROPER OFFICER / ASSESSING OFFICER]",
        "[OFFICE ADDRESS / WARD / CIRCLE]",
        "",
        "From,",
        "[TAXPAYER NAME]",
        reg_line,
        "[ADDRESS]",
        "",
        f"**Subject:** Reply to {title} for the period {period} - filed in {reply_form}",
        "",
        f"**Reference:** Notice No. {facts.reference_no or '[REFERENCE NO.]'} dated {n_date}"
        + (f", DIN {facts.din}" if facts.din else ", DIN [DIN]"),
        "",
        "Respected Sir/Madam,",
        "",
        f"We acknowledge receipt of the above notice dated {n_date}. With reference to the same, we respectfully "
        "submit our reply as under.",
        "",
        "## Preliminary submissions",
        "",
        "1. This reply is submitted without prejudice to the rights and contentions of the taxpayer, and we "
        "reserve the right to file additional submissions and documents at a later stage.",
        "2. Nothing stated in this reply may be treated as an admission of any liability, except where it is "
        "expressly accepted below.",
        "",
        "## Issue-wise reply",
        "",
    ]
    docs = []
    for i, p in enumerate(positions, start=1):
        out.append(f"### Issue {i}: {issue_heading(p.issue)}")
        out.append("")
        if p.stance == "Accept":
            out.append(
                "The taxpayer accepts the observation on this point. "
                + (p.explanation.strip() or "[DETAILS OF PAYMENT / REVERSAL, WITH CHALLAN NO. AND DATE]")
            )
        elif p.stance == "Partly accept":
            out.append(
                "The taxpayer accepts the observation in part. "
                + (p.explanation.strip() or "[PORTION ACCEPTED, PORTION DISPUTED AND REASONS - TO BE ADDED]")
            )
        elif p.stance == "Dispute":
            out.append(
                "The observation on this point is respectfully not accepted. "
                + (p.explanation.strip() or "[CLIENT'S EXPLANATION AND SUPPORTING FIGURES - TO BE ADDED]")
            )
        else:
            out.append(
                "With regard to this point, we respectfully submit as under. "
                + (p.explanation.strip() or "[CLIENT'S EXPLANATION AND SUPPORTING FIGURES - TO BE ADDED]")
            )
        out.append("")
        if p.documents.strip():
            docs.extend(d.strip() for d in p.documents.replace(";", "\n").split("\n") if d.strip())

    out += ["## Documents enclosed", ""]
    if docs:
        out += [f"{i}. {d}" for i, d in enumerate(docs, start=1)]
    else:
        out += ["1. [LIST OF DOCUMENTS ENCLOSED]"]
    out += [
        "",
        "## Prayer",
        "",
        "In view of the above submissions, we humbly request that the explanation be accepted and the "
        "proceedings be dropped. Should your goodself still propose any adverse view, we request that an "
        "opportunity of personal hearing be granted before any order is passed.",
        "",
        "Yours faithfully,",
        "",
        "[AUTHORISED SIGNATORY]",
        "[DESIGNATION]",
        "Date: [DATE]",
        "Place: [PLACE]",
    ]
    if tone == "Firm":
        out.insert(out.index("## Prayer") + 2, "We further submit that the proposal is not sustainable in law or on facts.")
        out.insert(out.index("## Prayer") + 3, "")
    return "\n".join(out)


def draft(notice_text: str, facts, rule, deadline, positions: list[Position], tone: str,
          instructions: str, settings: EngineSettings, skill: str = ""):
    if settings.provider == OFFLINE:
        return offline_draft(facts, rule, deadline, positions, tone), _audit("Draft", settings, "", 0)

    (masked_notice, masked_facts, masked_pos, masked_instr), red = _mask_all(
        [notice_text, facts_block(facts, rule, deadline), positions_block(positions), instructions or "None"],
        settings,
    )
    prompt = prompts.DRAFT_PROMPT.format(
        notice_title=rule["title"] if rule else "Not identified",
        reply_form=rule["reply_form"] if rule else "As applicable",
        law=facts.law,
        tone=tone,
        facts=masked_facts,
        positions=masked_pos,
        instructions=masked_instr,
        notice=masked_notice,
    )
    system = prompts.SYSTEM_PROMPT
    if skill.strip():
        system += prompts.SKILL_WRAPPER.format(skill=skill.strip())
    raw = _ask(settings, system, prompt, 6000)
    text = red.restore(raw) if red else raw
    step = "Draft (with skill)" if skill.strip() else "Draft"
    return text.strip(), _audit(step, settings, prompt, red.count_in(prompt) if red else 0)


def review_checklist(draft_text: str, facts, deadline) -> list[tuple[str, bool]]:
    """Simple checks shown before download."""
    import re

    placeholders = re.findall(r"\[[A-Z][A-Z0-9 ,./'&()\-₹]{2,}\]", draft_text)
    return [
        ("All [PLACEHOLDERS] filled in", len(placeholders) == 0),
        ("No masked tokens left (e.g. [GSTIN_1])", not re.search(r"\[(GSTIN|PAN|NAME|AADHAAR|EMAIL|MOBILE)_\d+\]", draft_text)),
        ("Reference / DIN quoted", bool(facts.din and facts.din in draft_text) or bool(facts.reference_no and facts.reference_no in draft_text)),
        ("Personal hearing requested", "hearing" in draft_text.lower()),
        ("Reply due date not passed", deadline.status not in ("OVERDUE", "UNKNOWN")),
    ]


def placeholders_in(draft_text: str) -> list[str]:
    import re

    return sorted(set(re.findall(r"\[[A-Z][A-Z0-9 ,./'&()\-₹]{2,}\]", draft_text)))


def audit_json(entries: list[AuditEntry]) -> str:
    return json.dumps([e.as_dict() for e in entries], indent=2, ensure_ascii=False)
