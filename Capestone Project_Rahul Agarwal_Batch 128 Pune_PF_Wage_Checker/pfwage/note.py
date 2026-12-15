"""The management note: a fixed template (AI off) or an AI draft (AI on).

The AI only ever receives aggregate figures plus any context text the user
types, and that text is masked first. Employee rows are never sent.
"""
from __future__ import annotations

import ipaddress
import json
import re
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlparse

import requests

from . import rules

PROMPT_FILE = Path(__file__).resolve().parent.parent / "prompts" / "management_note_prompt.txt"

PROVIDERS: dict[str, dict[str, object]] = {
    "Local model - LM Studio": {"base_url": "http://localhost:1234/v1", "model": "", "local": True},
    "Local model - Ollama": {"base_url": "http://localhost:11434/v1", "model": "", "local": True},
    "OpenAI API (paid)": {"base_url": "https://api.openai.com/v1", "model": "", "local": False},
    "Google Gemini API": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai", "model": "", "local": False,
    },
}

Section = tuple[str, list[str]]


class AIError(RuntimeError):
    """Raised with a message that is safe to show the user (no keys, no payload)."""


def inr(value: Decimal | float | int) -> str:
    """Indian digit grouping: 1234567.8 -> 'Rs 12,34,567.80'."""
    amount = Decimal(str(value)).quantize(Decimal("0.01"))
    sign = "-" if amount < 0 else ""
    whole, frac = f"{abs(amount):.2f}".split(".")
    if len(whole) > 3:
        head, tail = whole[:-3], whole[-3:]
        groups = []
        while len(head) > 2:
            groups.insert(0, head[-2:])
            head = head[:-2]
        if head:
            groups.insert(0, head)
        whole = ",".join(groups + [tail])
    return f"{sign}Rs {whole}.{frac}"


def inr0(value: Decimal | float | int) -> str:
    """Whole-rupee version for headline tiles: 'Rs 30,901'."""
    return inr(Decimal(str(value)).quantize(Decimal("1")))[:-3]


def _n(count: object, singular: str, plural: str) -> str:
    return f"{count} {singular if count == 1 else plural}"


def facts(summary: dict[str, object]) -> dict[str, object]:
    """Aggregate figures only - the complete list of what an AI may see."""
    keys = (
        "wage_month", "split_month", "period_labels", "employees", "contributing", "add_back_count",
        "add_back_total", "newly_covered", "compliance_gap", "eps_enrolment", "excluded", "age_58",
        "total_remittance", "employer_cost_old", "employer_cost_new", "employer_cost_change",
        "gratuity_old", "gratuity_new", "gratuity_increase", "gratuity_increase_vested",
        "gratuity_capped", "valuation_date",
    )
    out: dict[str, object] = {}
    for key in keys:
        value = summary.get(key)
        out[key] = inr(value) if isinstance(value, Decimal) else value
    return out


def template_note(summary: dict[str, object]) -> list[Section]:
    s = summary
    change = s["employer_cost_change"]
    sections: list[Section] = [
        ("Purpose", [
            f"This note summarises the review of the salary register for {s['wage_month']} against the "
            "Code on Social Security, 2020 (definition of wages in s.2(88)) and the PF wage ceiling of "
            "Rs 25,000 notified by S.O. 5109(E) with effect from 17 September 2026.",
        ]),
        ("Key findings", [
            f"- {s['employees']} employees reviewed; {s['contributing']} contribute to EPF for this month.",
            f"- {_n(s['add_back_count'], 'employee has', 'employees have')} excluded allowances above 50% of pay; "
            f"{inr(s['add_back_total'])} in total is added back to wages.",
            f"- {_n(s['newly_covered'], 'employee earning', 'employees earning')} above Rs 15,000 but within Rs 25,000 "
            f"{'is' if s['newly_covered'] == 1 else 'are'} newly covered "
            "and must be enrolled from 17 September 2026.",
            f"- {_n(s['eps_enrolment'], 'PF member is', 'PF members are')} eligible for EPS but not enrolled.",
            f"- {_n(s['compliance_gap'], 'employee is', 'employees are')} not enrolled although wages are within the old "
            "Rs 15,000 ceiling - this points to a past default to review.",
            f"- {_n(s['excluded'], 'employee remains', 'employees remain')} excluded because wages exceed the ceiling.",
            f"- Total remittance for the month (employee + employer, with administration charges): "
            f"{inr(s['total_remittance'])}.",
        ]),
        ("Cost impact", [
            f"- Employer contribution cost moves from {inr(s['employer_cost_old'])} (pre-Code basic wages, "
            f"Rs 15,000 ceiling) to {inr(s['employer_cost_new'])} - a change of {inr(change)} for the month"
            + (". September 2026 is a transition month; run October 2026 or later for a yearly estimate."
               if s.get("split_month") else f", about {inr(Decimal(str(change)) * 12)} a year if the pattern continues."),
            f"- Estimated gratuity liability (non-actuarial, valuation date {s['valuation_date']}) rises from "
            f"{inr(s['gratuity_old'])} to {inr(s['gratuity_new'])}, an increase of {inr(s['gratuity_increase'])}, "
            f"of which {inr(s['gratuity_increase_vested'])} relates to vested employees.",
            "- Under Ind AS 19 the increase is past service cost and is expensed immediately. Under AS 15, "
            "the vested portion is expensed immediately (ICAI ASB FAQs on the New Labour Codes). "
            "An actuarial valuation is needed for the accounts.",
        ]),
        ("Actions recommended", [
            "- Enrol the newly covered employees in EPF, EPS and EDLI from 17 September 2026.",
            "- Enrol eligible PF members in EPS and correct their contribution split.",
            "- Review the past default for unenrolled employees within the old ceiling with the PF consultant.",
            "- Update payroll so PF is computed on wages under s.2(88), including the 50% add-back.",
            "- Do not reduce wages or benefits because of the higher contribution (s.124 of the Code); "
            "take advice before changing salary structures.",
            "- Share the gratuity estimate with the actuary for the year-end valuation.",
        ]),
        ("Assumptions and limits", [
            "- Wages are taken from the salary register as given; pay components are classified as shown in "
            "the working paper.",
            "- Employer PF contribution is not counted in the 50% test unless stated in the working paper.",
            "- EDLI wages are capped at the ceiling for each period; EPFO's FAQ table shows a different figure "
            "for one higher-wage scenario.",
            "- This is a review aid prepared from synthetic or client-provided data. It is not a legal opinion.",
        ]),
    ]
    if s.get("split_month"):
        sections[1][1].append(
            f"- The ceiling changed during the month, so wages were split into "
            f"{' and '.join(s['period_labels'])}, filed as one ECR (EPFO FAQ Q7, Q9)."
        )
    return sections


def load_prompt() -> str:
    return PROMPT_FILE.read_text(encoding="utf-8")


def build_messages(summary: dict[str, object], masked_context: str) -> list[dict[str, str]]:
    payload = {"figures": facts(summary), "reviewer_context": masked_context.strip()}
    return [
        {"role": "system", "content": load_prompt()},
        {"role": "user", "content": json.dumps(payload, indent=2, default=str)},
    ]


def is_local_endpoint(base_url: str) -> bool:
    host = (urlparse(base_url).hostname or "").lower()
    if host == "localhost":
        return True
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def check_endpoint(base_url: str) -> None:
    parsed = urlparse(base_url)
    if parsed.scheme not in ("http", "https") or not parsed.hostname:
        raise AIError("The AI address must start with https:// (or http:// for a model on this computer).")
    if parsed.scheme == "http" and not is_local_endpoint(base_url):
        raise AIError("Only a model on this computer may use http://. Cloud services must use https://.")


_HINTS = {
    400: ("The request was refused - usually a wrong model name or an API key that was not accepted "
          "(Google answers 400 for both). Click 'Find available models': if a list appears, the key is fine "
          "and you can pick a model from it."),
    401: "The API key was not accepted. Check it was copied in full.",
    403: "The key is not allowed to use this API or model. Check the key's project and permissions.",
    404: "That model name was not found. Click 'Find available models' and pick one.",
    429: "Rate limit or quota reached (free tiers have low limits). Wait a minute and try again.",
}


def key_mismatch_warning(base_url: str, api_key: str) -> str | None:
    """Spot a key pasted under the wrong provider before it is sent anywhere."""
    key = (api_key or "").strip()
    host = (urlparse(base_url).hostname or "").lower()
    if not key:
        return None
    if host.endswith("openai.com") and not key.startswith("sk-"):
        return ("This does not look like an OpenAI key (those start with 'sk-'). "
                "If it is a Google Gemini key, choose 'Google Gemini API' as the provider.")
    if host.endswith("googleapis.com") and key.startswith("sk-"):
        return "This looks like an OpenAI key ('sk-'). Choose 'OpenAI API' as the provider, or paste your Gemini key."
    return None


def _headers(api_key: str) -> dict[str, str]:
    headers = {"Content-Type": "application/json"}
    if api_key:
        # Keys pasted with a space or line break at either end are refused by the provider.
        headers["Authorization"] = f"Bearer {api_key.strip()}"
    return headers


def _quota_hint(text: str) -> str:
    """Read Google's quota message: a limit of 0 means this model has no free allowance at all."""
    model = re.search(r"model:\s*([\w.\-]+)", text)
    retry = re.search(r"retry in\s*([\d.]+)\s*s", text, re.I)
    name = f" '{model.group(1)}'" if model else ""
    if re.search(r"limit:\s*0\b", text):
        return (f"This key has no free allowance for the model{name}. Waiting will not help: click 'Find available "
                "models' and pick an older Flash or a Flash-Lite model, enable billing, or use a local model.")
    if retry:
        return f"Free-tier limit reached{name or ''}. Try again in about {round(float(retry.group(1)))} seconds."
    return ""


def _error_from(response: "requests.Response", api_key: str) -> AIError:
    """A safe, useful message: status, the provider's own reason, and a hint. Never the key."""
    detail = ""
    try:
        body = response.json()
        if isinstance(body, list) and body:
            body = body[0]
        error = body.get("error", body) if isinstance(body, dict) else {}
        detail = str(error.get("message", "")) if isinstance(error, dict) else str(error)
    except (ValueError, AttributeError, TypeError):
        detail = (getattr(response, "text", "") or "")[:300]
    full = " ".join(detail.split())
    detail = full[:300]
    if api_key and api_key.strip():
        detail = detail.replace(api_key.strip(), "[key hidden]")
    # Providers sometimes echo a partly starred key (e.g. "AQ.Ab8R****E-1w"): hide that too.
    detail = re.sub(r"\S*\*{4,}\S*", "[key hidden]", detail)
    status = response.status_code
    hint = _HINTS.get(status, "The service had a problem; try again shortly." if status >= 500 else "")
    if status == 429:
        hint = _quota_hint(full) or hint
    parts = [f"The AI service returned status {status}."]
    if detail:
        parts.append(f"It said: {detail}")
    if hint:
        parts.append(hint)
    return AIError(" ".join(parts))


_NOT_CHAT = ("embedding", "embed", "image", "imagen", "tts", "audio", "veo", "aqa", "whisper", "dall-e",
             "moderation", "transcribe", "realtime", "search")


def list_models(base_url: str, api_key: str, timeout: int = 30) -> list[str]:
    """Ask an OpenAI-compatible service which chat models this key can use."""
    check_endpoint(base_url)
    if not is_local_endpoint(base_url) and not (api_key or "").strip():
        raise AIError("Enter the API key first.")
    try:
        response = requests.get(base_url.rstrip("/") + "/models", headers=_headers(api_key), timeout=timeout)
    except requests.RequestException as exc:
        raise AIError("Could not reach the AI service. Check the address and that it is running.") from exc
    if response.status_code != 200:
        raise _error_from(response, api_key)
    try:
        items = response.json()["data"]
        ids = [str(item["id"]) for item in items]
    except (ValueError, KeyError, TypeError) as exc:
        raise AIError("The AI service sent its model list in an unexpected format.") from exc
    ids = [i[len("models/"):] if i.startswith("models/") else i for i in ids]
    chat = sorted({i for i in ids if not any(word in i.lower() for word in _NOT_CHAT)})
    if not chat:
        raise AIError("No chat models are available to this key.")
    return chat


def call_chat(base_url: str, api_key: str, model: str, messages: list[dict[str, str]], timeout: int = 90) -> str:
    """Send one chat request to an OpenAI-compatible endpoint and return the reply text."""
    check_endpoint(base_url)
    if not model:
        raise AIError("Choose a model: click 'Find available models' and pick one.")
    if not is_local_endpoint(base_url) and not (api_key or "").strip():
        raise AIError("An API key is needed for a cloud AI service.")
    try:
        response = requests.post(
            base_url.rstrip("/") + "/chat/completions",
            json={"model": model.strip(), "messages": messages, "temperature": 0.2},
            headers=_headers(api_key),
            timeout=timeout,
        )
    except requests.RequestException as exc:
        raise AIError("Could not reach the AI service. Check the address and that it is running.") from exc
    if response.status_code != 200:
        raise _error_from(response, api_key)
    try:
        return response.json()["choices"][0]["message"]["content"].strip()
    except (ValueError, KeyError, IndexError, TypeError, AttributeError) as exc:
        raise AIError("The AI service sent a reply in an unexpected format.") from exc


def parse_sections(text: str) -> list[Section]:
    """Turn a markdown-ish reply ('## Heading' lines) into sections."""
    sections: list[Section] = []
    heading, lines = "Draft", []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("#"):
            if lines:
                sections.append((heading, lines))
            heading, lines = line.lstrip("#").strip() or "Section", []
        elif line:
            lines.append("- " + line[2:].strip() if line[:2] in ("* ", "- ") else line)
    if lines:
        sections.append((heading, lines))
    return sections


def sources_section() -> Section:
    return ("Sources", [f"- {topic}: {source}" for topic, source in rules.SOURCES])
