"""Privacy rules: what must never be captured.

Everything here is pure Python so it can be unit-tested on any OS.

Honest limits (see ARCHITECTURE.md):
  * Screenshots are raw pixels. We cannot blur arbitrary on-screen secrets;
    we avoid capturing known-sensitive windows/fields instead.
  * Keyboard capture is COUNT ONLY. Key identities are never read or stored.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

from .config import Config

EXCLUDED_TITLE_PLACEHOLDER = "[excluded]"

# Built in and ALWAYS applied, in addition to config.json: windows whose title looks
# like banking / card / PIN / OTP / payment are never screenshotted.
ALWAYS_EXCLUDED_TITLE_PATTERNS = (
    r"(?i)net[\s-]?banking", r"(?i)\b(internet|online|mobile|corporate) banking",
    r"(?i)\b(debit|credit|atm) cards?\b", r"(?i)\b(cvv|cvc|mpin|upi pin|atm pin)\b",
    r"(?i)\b(hdfc|icici|sbi|axis|kotak|yes|pnb|bob|idfc|indusind|canara|union) bank\b",
    r"(?i)\b(send|transfer) money\b", r"(?i)\b(fund|money) transfer\b",
    r"(?i)scheduled transfers?", r"(?i)\bbeneficiar(y|ies)\b", r"(?i)\b(neft|rtgs|imps)\b",
    r"(?i)manage limit", r"(?i)additional verification", r"(?i)\bpayment (gateway|page|options?)\b",
    r"(?i)secure (payment|checkout)", r"(?i)(sign|log) ?in to .*bank",
)

BROWSER_PROCESSES = frozenset({"chrome.exe", "msedge.exe", "firefox.exe", "brave.exe",
                               "opera.exe", "vivaldi.exe", "iexplore.exe"})

# Web sites that are never screenshotted (matched against the domain only).
ALWAYS_EXCLUDED_DOMAIN_PATTERNS = (
    r"bank", r"netbanking",
    r"(^|\.)(onlinesbi|sbi|hdfc|icici|axisbank|kotak|pnb|idfc|indusind|canara)[a-z]*\.(com|in|co\.in)$",
    r"(^|\.)(paytm|phonepe|razorpay|payu|payumoney|ccavenue|billdesk|paypal|stripe|npci|bhimupi)\.",
)

_CARD = re.compile(r"\b(?:\d[ -]?){13,19}\b")
_LONG_DIGITS = re.compile(r"\d{9,}")
_EMAIL = re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")


def mask_text(text: str) -> str:
    """Hide card-like numbers, long digit runs (account/Aadhaar/PAN-style
    numbers) and e-mail addresses in window titles / UI labels."""
    if not text:
        return text
    text = _CARD.sub("[number]", text)
    text = _LONG_DIGITS.sub("[number]", text)
    text = _EMAIL.sub("[email]", text)
    return text


@lru_cache(maxsize=64)
def _compile(patterns: tuple[str, ...]) -> tuple[re.Pattern[str], ...]:
    return tuple(re.compile(p) for p in patterns)


def is_excluded(process_name: str, title: str, cfg: Config) -> bool:
    """True if this window must not be captured (only its time is recorded)."""
    pname = (process_name or "").strip().lower()
    if pname and pname in {p.strip().lower() for p in cfg.excluded_processes}:
        return True
    for pat in _compile(ALWAYS_EXCLUDED_TITLE_PATTERNS + tuple(cfg.excluded_title_patterns)):
        if pat.search(title or ""):
            return True
    return False


@dataclass
class UiInfo:
    """Description of the focused UI element (from Windows UI Automation)."""
    name: str = ""
    control_type: str = ""
    class_name: str = ""
    automation_id: str = ""
    is_password: bool = False


def ui_is_sensitive(ui: UiInfo | None, cfg: Config) -> bool:
    """True if the focused control looks like a secret-entry field."""
    if ui is None:
        return False
    if ui.is_password:
        return True
    label = " ".join((ui.name, ui.automation_id, ui.class_name))
    for pat in _compile(ALWAYS_EXCLUDED_TITLE_PATTERNS + tuple(cfg.excluded_title_patterns)):
        if pat.search(label):
            return True
    return False


def safe_ui_detail(ui: UiInfo | None) -> dict[str, str] | None:
    if ui is None:
        return None
    return {
        "name": mask_text(ui.name)[:120],
        "control_type": ui.control_type[:60],
        "class_name": ui.class_name[:80],
        "automation_id": ui.automation_id[:80],
    }


# ------------------------------------------------------------------ browser address
def extract_domain(value: str | None) -> str | None:
    """Domain from the browser address-bar text. Path, query and port are discarded
    here, so they can never be stored. Returns None for typed search text."""
    if not value:
        return None
    v = value.strip().lower()
    if not v or " " in v:
        return None
    v = re.sub(r"^[a-z][a-z0-9+.-]*://", "", v)
    v = re.split(r"[/?#]", v, maxsplit=1)[0].split("@")[-1].split(":")[0].strip(".")
    if "." not in v or not re.fullmatch(r"[a-z0-9.-]+", v):
        return None
    return v


def domain_is_sensitive(domain: str | None, cfg: Config) -> bool:
    if not domain:
        return False
    for pat in _compile(ALWAYS_EXCLUDED_DOMAIN_PATTERNS):
        if pat.search(domain):
            return True
    for entry in cfg.excluded_domains:
        e = entry.strip().lower().lstrip(".")
        if e and (domain == e or domain.endswith("." + e)):
            return True
    return False


# ------------------------------------------------------------------ screen text (OCR)
_LUHN_CANDIDATE = re.compile(r"(?<!\d)(?:\d[ -]?){12,18}\d(?!\d)")
_MASKED_CARD = re.compile(r"(?<!\d)\d{4}[\s-]?[\d*xX\u2022]{4}[\s-]?[\d*xX\u2022]{4}[\s-]?\d{4}(?!\d)")
_SENSITIVE_WORDS = re.compile(
    r"(?i)\b(cvv|cvc|mpin|upi pin|atm pin|pin|otp|one[- ]time (?:password|pin)|password|"
    r"passcode|card number|expiry date|valid thru|security code|net ?banking|ifsc|"
    r"account number)\b")


def luhn_ok(digits: str) -> bool:
    nums = [int(c) for c in digits if c.isdigit()]
    if not 13 <= len(nums) <= 19:
        return False
    total = 0
    for i, n in enumerate(reversed(nums)):
        if i % 2:
            n *= 2
            if n > 9:
                n -= 9
        total += n
    return total % 10 == 0


def ocr_is_sensitive(text: str | None) -> bool:
    """True if the text on screen looks like card data, a PIN/OTP/password prompt
    or banking details. Conservative: a false alarm only drops one screenshot."""
    if not text:
        return False
    if _SENSITIVE_WORDS.search(text):
        return True
    if any(set(m.group()) & set("*xX\u2022") for m in _MASKED_CARD.finditer(text)):
        return True
    return any(luhn_ok(m.group()) for m in _LUHN_CANDIDATE.finditer(text))


_STOP = frozenset("""this that with from have your will what when where which their there about
into more than then them they were been also only other some such over just like make page
click here home menu search login sign back next previous cancel submit close open save
file edit view help window new""".split())


def ocr_terms(text: str | None, limit: int = 80) -> list[str]:
    """Bag of distinct lowercase words (no digits, no e-mails, no order) kept for
    process classification. Never the full text."""
    if not text:
        return []
    text = _EMAIL.sub(" ", text)
    counts: dict[str, int] = {}
    for w in re.findall(r"[A-Za-z][A-Za-z'-]{3,24}", text):
        w = w.lower()
        if w not in _STOP:
            counts[w] = counts.get(w, 0) + 1
    ranked = sorted(counts, key=lambda k: (-counts[k], k))
    return ranked[:limit]


_DIGIT_RUN = re.compile(r"\d{3,}")


def action_label(name: str | None) -> str | None:
    """A control's visible NAME, kept only if it looks like a caption (a button or field
    label) and not like data: 2-30 characters, no long digit runs, no '@', no quote/brace
    characters, nothing that looks like card/PIN/password text. Typed values are never read;
    this check also guards against programs that put the value in the name."""
    t = " ".join((name or "").split())
    if not 2 <= len(t) <= 30 or _DIGIT_RUN.search(t) or any(c in t for c in '@{}"\\'):
        return None
    if ocr_is_sensitive(t) or luhn_ok(t):
        return None
    return t
