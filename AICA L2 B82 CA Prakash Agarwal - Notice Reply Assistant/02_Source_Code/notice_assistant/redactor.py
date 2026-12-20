"""Masks taxpayer identifiers before any text is sent to an AI service.

v2: a MaskBook keeps one list of masked items for the whole case, so the same
GSTIN or name gets the same token in every file. The CA can switch any item
off (unmask), add items by hand (manual mask), and preview the result before
anything is sent. Tokens are swapped back for the real values on the CA's own
computer when the AI's answer comes back.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field, asdict

PATTERNS = [
    ("GSTIN", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("PAN", re.compile(r"\b[A-Z]{3}[ABCFGHJLPT][A-Z]\d{4}[A-Z]\b")),
    ("AADHAAR", re.compile(r"\b[2-9]\d{3}\s?\d{4}\s?\d{4}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b")),
    ("MOBILE", re.compile(r"(?<![\d,])(?:\+91[\s-]?)?[6-9]\d{4}\s?\d{5}(?![\d,])")),
]
MANUAL_KINDS = ["NAME", "ADDRESS", "BANK", "OTHER"]


@dataclass
class Entity:
    kind: str
    value: str
    token: str
    enabled: bool = True
    source: str = "auto"  # auto / manual


def _boundary_regex(value: str, ignore_case: bool) -> re.Pattern:
    left = r"(?<![A-Za-z0-9])" if value[:1].isalnum() else ""
    right = r"(?![A-Za-z0-9])" if value[-1:].isalnum() else ""
    return re.compile(left + re.escape(value) + right, re.I if ignore_case else 0)


@dataclass
class MaskBook:
    entities: list[Entity] = field(default_factory=list)

    # ------------------------------------------------------------ building
    def _next_token(self, kind: str) -> str:
        n = sum(1 for e in self.entities if e.kind == kind) + 1
        return f"[{kind}_{n}]"

    def find(self, value: str) -> Entity | None:
        for e in self.entities:
            if e.value.lower() == value.lower():
                return e
        return None

    def add(self, kind: str, value: str, source: str = "auto", enabled: bool = True) -> Entity:
        value = value.strip()
        existing = self.find(value)
        if existing:
            if source == "manual":
                existing.enabled = True
            return existing
        ent = Entity(kind, value, self._next_token(kind), enabled, source)
        self.entities.append(ent)
        return ent

    def scan(self, text: str) -> list[Entity]:
        """Detect identifiers in one file and add them to the book. Returns those found."""
        found = []
        for kind, rx in PATTERNS:
            for m in rx.finditer(text):
                found.append(self.add(kind, m.group(0)))
        return list({id(e): e for e in found}.values())

    def remove(self, value: str) -> None:
        self.entities = [e for e in self.entities if not (e.value == value and e.source == "manual")]

    def set_enabled(self, value: str, enabled: bool) -> None:
        e = self.find(value)
        if e:
            e.enabled = enabled

    # ------------------------------------------------------------ using
    def present_in(self, text: str) -> list[Entity]:
        return [e for e in self.entities if _boundary_regex(e.value, e.source == "manual").search(text)]

    def mask(self, text: str) -> str:
        for e in sorted((e for e in self.entities if e.enabled), key=lambda e: len(e.value), reverse=True):
            text = _boundary_regex(e.value, e.source == "manual").sub(e.token, text)
        return text

    def restore(self, text: str) -> str:
        for e in sorted(self.entities, key=lambda e: len(e.token), reverse=True):
            text = text.replace(e.token, e.value)
        return text

    def count_in(self, masked_text: str) -> int:
        return sum(1 for e in self.entities if e.enabled and e.token in masked_text)

    # ------------------------------------------------------------ storage
    def to_list(self) -> list[dict]:
        return [asdict(e) for e in self.entities]

    @classmethod
    def from_list(cls, rows: list[dict]) -> "MaskBook":
        return cls([Entity(**r) for r in rows])


# ---------------------------------------------------------------- v1 compatibility


@dataclass
class Redaction:
    masked_text: str
    mapping: dict[str, str] = field(default_factory=dict)  # token -> original

    @property
    def count(self) -> int:
        return len(self.mapping)

    def restore(self, text: str) -> str:
        for token in sorted(self.mapping, key=len, reverse=True):
            text = text.replace(token, self.mapping[token])
        return text


def redact(text: str, extra_terms: list[str] | None = None, mapping: dict[str, str] | None = None) -> Redaction:
    """One-shot masking (auto patterns plus listed names), kept for simple use and tests."""
    book = MaskBook()
    for token, value in (mapping or {}).items():
        kind = token.strip("[]").rsplit("_", 1)[0]
        book.entities.append(Entity(kind, value, token, True, "manual" if kind == "NAME" else "auto"))
    for term in sorted({t.strip() for t in (extra_terms or []) if len(t.strip()) >= 3}, key=len, reverse=True):
        book.add("NAME", term, source="manual")
    book.scan(text)
    masked = book.mask(text)
    used = {e.token: e.value for e in book.entities if e.token in masked}
    return Redaction(masked, {**(mapping or {}), **used})
