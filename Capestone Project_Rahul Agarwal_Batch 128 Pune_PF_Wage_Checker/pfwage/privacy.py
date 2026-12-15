"""Local masking ("Smart Task Tool"): swap personal data for placeholders before
anything goes to an AI service, and put the real values back afterwards.

Detection runs entirely on this computer. The placeholder table never leaves it.
Placeholders look like PERSON_1, PAN_1, PHONE_1 so the AI is unlikely to reword them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

# Order matters: GSTIN contains a PAN, an e-mail looks like a UPI ID, and a bank
# account number after 'A/c' can look like a UAN or Aadhaar.
_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("PAN", re.compile(r"\b[A-Z]{3}[PCHFATBLJG][A-Z]\d{4}[A-Z]\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("UPI", re.compile(r"\b[\w.-]{2,}@[A-Za-z]{2,}\b")),
    ("IFSC", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")),
    ("ACCOUNT", re.compile(r"(?i)\b(?:a/c|ac|acct|account)\s*(?:no\.?|number)?\s*[:#-]?\s*(\d{9,18})\b")),
    ("UAN", re.compile(r"\b1\d{11}\b")),
    ("AADHAAR", re.compile(r"\b[2-9]\d{3}[ -]?\d{4}[ -]?\d{4}\b")),
    ("PHONE", re.compile(r"(?<![\w+])(?:\+91[\s-]?|0)?[6-9]\d{9}(?!\d)")),
)

TOKEN_RE = re.compile(r"\b([A-Z]+)_(\d{1,4})\b")
# Placeholders the AI has reworded, e.g. "Person 1", "PERSON-1", "person_1".
_ALTERED_RE = re.compile(r"\b(person|pan|phone|email|uan|aadhaar|gstin|upi|ifsc|account|org|tag)[ -](\d{1,4})\b", re.I)

HONORIFICS = ("mr", "mrs", "ms", "miss", "dr", "shri", "smt", "kumari", "km")


def _norm(text: str) -> str:
    words = re.sub(r"[.,]", " ", text).split()
    while words and words[0].lower() in HONORIFICS:
        words = words[1:]
    return " ".join(words).upper()


@dataclass
class Pseudonymiser:
    """Consistent, reversible masking for one session."""

    _by_value: dict[tuple[str, str], str] = field(default_factory=dict)
    _by_token: dict[str, str] = field(default_factory=dict)
    _counters: dict[str, int] = field(default_factory=dict)
    _terms: list[tuple[re.Pattern[str], str, str]] = field(default_factory=list)

    def token_for(self, category: str, value: str) -> str:
        key = (category, _norm(value) if category not in ("PHONE", "AADHAAR", "UAN", "ACCOUNT")
               else re.sub(r"\D", "", value)[-10:])
        if key not in self._by_value:
            self._counters[category] = self._counters.get(category, 0) + 1
            token = f"{category}_{self._counters[category]}"
            self._by_value[key] = token
            self._by_token[token] = value
        return self._by_value[key]

    def add_terms(self, values: list[str], category: str = "PERSON") -> None:
        """Always mask these words or phrases (employee names, user-tagged text).

        Matching ignores case and extra spaces and only matches whole words, so
        'Punam JJkai' also catches 'PUNAM  JJKAI' but not 'Punamji'.
        """
        category = re.sub(r"[^A-Z]", "", str(category).upper()) or "TAG"
        known = {(c, _norm(v)) for _, c, v in self._terms}
        for value in values:
            value = (value or "").strip()
            words = _norm(value).split()
            if not words or len(value) < 3 or (category, _norm(value)) in known:
                continue
            known.add((category, _norm(value)))
            pattern = re.compile(r"(?<!\w)" + r"[\s.]+".join(map(re.escape, words)) + r"(?!\w)", re.I)
            self._terms.append((pattern, category, value))
        # Longest phrases first so 'Raka Joshi' wins over 'Raka'.
        self._terms.sort(key=lambda item: len(item[2]), reverse=True)

    def _term_regex(self) -> re.Pattern[str] | None:
        if not self._terms:
            return None
        if getattr(self, "_compiled_for", None) != len(self._terms):
            parts = [f"(?P<t{i}>{pattern.pattern})" for i, (pattern, _, _) in enumerate(self._terms)]
            self._compiled = re.compile("|".join(parts), re.I)
            self._compiled_for = len(self._terms)
        return self._compiled

    def mask(self, text: str) -> str:
        if not text:
            return text
        combined = self._term_regex()
        if combined is not None:
            # One pass, left to right, so placeholders are numbered in order of appearance.
            def swap_term(match: re.Match[str]) -> str:
                _, category, value = self._terms[int(match.lastgroup[1:])]
                return self.token_for(category, value)

            text = combined.sub(swap_term, text)
        for category, pattern in _PATTERNS:
            if pattern.groups:
                text = pattern.sub(
                    lambda m, c=category: m.group(0).replace(m.group(1), self.token_for(c, m.group(1))), text
                )
            else:
                text = pattern.sub(lambda m, c=category: self.token_for(c, m.group(0)), text)
        return text

    def restore(self, text: str) -> tuple[str, list[str]]:
        """Put real values back. Returns (text, problems found)."""
        problems: list[str] = []
        for match in _ALTERED_RE.finditer(text):
            problems.append(f"Placeholder may have been reworded: '{match.group(0)}' - check manually.")

        def swap(match: re.Match[str]) -> str:
            token = match.group(0)
            if token in self._by_token:
                return self._by_token[token]
            if match.group(1) in self._counters or match.group(1) in ("PERSON", "PAN", "PHONE", "EMAIL"):
                problems.append(f"Unknown placeholder '{token}' in the AI answer - it may be invented.")
            return token

        return TOKEN_RE.sub(swap, text), problems

    @property
    def table(self) -> list[dict[str, str]]:
        """Placeholder table for the on-screen review. Never send this anywhere."""
        return [{"Placeholder": t, "Real value": v} for t, v in self._by_token.items()]

    def leaks(self, text: str) -> list[str]:
        """Real values still present in `text` (used as a final check before sending)."""
        found = [v for v in self._by_token.values() if v and v.lower() in text.lower()]
        found += [value for pattern, _, value in self._terms if pattern.search(text)]
        found += [f"{category} pattern" for category, pattern in _PATTERNS if pattern.search(text)]
        return sorted(set(found))
