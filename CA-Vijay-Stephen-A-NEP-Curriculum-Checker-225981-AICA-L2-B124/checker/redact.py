"""PasteGuard-style local masking of college and personal details.

Runs on the computer that runs the app; nothing is sent to any outside service.
It is pattern-based, so always read the report once before sharing it.
"""
import re

PATTERNS = [
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(\.[\w-]+)+")),
    ("WEBSITE", re.compile(r"(https?://|www\.)\S*?\.(ac\.in|edu\.in|edu)\b\S*", re.I)),
    ("PHONE", re.compile(r"(?<![\w-])(\+91[\s-]?)?([6-9]\d{4}[\s-]?\d{5}|0\d{2,4}[\s-]\d{6,8})(?![\w-])")),
    ("PERSON", re.compile(r"\b(Dr|Prof|Mr|Mrs|Ms|Rev|Fr|Sr)\.[ \t]*(?:[A-Z]\.[ \t]*)*[A-Z][a-z]+(?:[ \t]+[A-Z][a-z]*\.?)*")),
    ("PINCODE", re.compile(r"(?<=[-\u2013 ])[1-9]\d{2}\s?\d{3}\b(?=\s*(\.|,|$|India|Tamil))", re.M)),
]
COLLEGE = re.compile(
    r"\b(?:(?:St\.|[A-Z][\w'&.-]*)[ \t]+){1,7}(?:College|University|Institute)\b"
    r"(?:[ \t]+(?:of|for)(?:[ \t]+(?:and[ \t]+)?[A-Z][\w&]*){1,5})?(?:[ \t]*\(Autonomous\))?"
)
# Phrases that look like a college name but are not one
NOT_A_COLLEGE = ("university grants",)


def mask(text, extra_terms=()):
    """Return (masked_text, counts)."""
    counts = {}

    def sub(label, pattern, value):
        def repl(match):
            if label == "COLLEGE" and any(n in match.group(0).lower() for n in NOT_A_COLLEGE):
                return match.group(0)
            counts[label] = counts.get(label, 0) + 1
            return f"[{label}]"
        return pattern.sub(repl, value)

    for term in extra_terms:
        if term.strip():
            text = sub("COLLEGE", re.compile(re.escape(term.strip()), re.I), text)
    for label, pattern in PATTERNS:
        text = sub(label, pattern, text)
    return sub("COLLEGE", COLLEGE, text), counts
