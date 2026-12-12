"""Header normalisation and the qualifier hard rule.

A header such as ``"Basic (R)"`` is split into

* ``base``       -> ``"BASIC"``            (upper case, punctuation -> space)
* ``compact``    -> ``"BASIC"``            (base without spaces)
* ``qualifiers`` -> ``frozenset({"R"})``   (text inside () or [])

Two headers whose compact bases are equal but whose qualifiers differ are
*different fields* and must never be merged (BASIC(R) vs BASIC). The helper
:func:`qualifier_conflict` enforces that rule for automatic and manual mapping.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Iterable, Optional

_QUALIFIER_RE = re.compile(r"\(([^()]*)\)|\[([^\[\]]*)\]")
_NON_ALNUM_RE = re.compile(r"[^A-Z0-9]+")


@dataclass(frozen=True)
class NormHeader:
    """Normalised view of a column header."""

    original: str
    base: str
    compact: str
    qualifiers: frozenset[str]

    @property
    def key(self) -> str:
        """Stable key used by templates: compact base + sorted qualifiers."""
        if self.qualifiers:
            return f"{self.compact}|{','.join(sorted(self.qualifiers))}"
        return self.compact


def _clean_token(text: str) -> str:
    return _NON_ALNUM_RE.sub(" ", text.upper()).strip()


def normalize_header(header: Any) -> NormHeader:
    """Normalise a header for matching. Accepts any cell value."""
    original = "" if header is None else str(header).strip()
    quals: set[str] = set()
    for m in _QUALIFIER_RE.finditer(original):
        q = _clean_token(m.group(1) if m.group(1) is not None else m.group(2))
        q = q.replace(" ", "")
        if q:
            quals.add(q)
    stripped = _QUALIFIER_RE.sub(" ", original)
    base = re.sub(r"\s+", " ", _clean_token(stripped))
    return NormHeader(original, base, base.replace(" ", ""), frozenset(quals))


def qualifier_conflict(
    column: NormHeader, field_label_norm: NormHeader, field_qualifiers: Iterable[str]
) -> Optional[str]:
    """Return a reason string if mapping ``column`` to the field is forbidden.

    Rules (any one blocks the mapping):

    1. The column carries qualifiers that differ from the field's qualifiers
       (``HRA(R)`` can never feed ``HRA``).
    2. The column and the field share the same base but differ in qualifiers
       (``BASIC`` can never feed ``BASIC(R)``).

    A column without qualifiers may feed a qualified field with a *different*
    base (``Basic Rate`` -> ``BASIC(R)``), because that is an explicit renaming,
    not a merge of rate and earned columns.
    """
    fq = frozenset(q.upper() for q in field_qualifiers)
    if column.qualifiers and column.qualifiers != fq:
        return (
            f"'{column.original}' has qualifier {sorted(column.qualifiers)} but the field "
            f"has {sorted(fq) or 'none'}: rate/qualified columns are never merged."
        )
    if column.compact == field_label_norm.compact and column.qualifiers != fq:
        return (
            f"'{column.original}' and '{field_label_norm.original}' differ only by a "
            "qualifier such as (R); they are different fields."
        )
    return None


def slugify(text: str) -> str:
    """Make a stable field id from a label: ``'Basic (R)'`` -> ``'BASIC_R'``."""
    n = normalize_header(text)
    parts = [n.base.replace(" ", "_")] + sorted(n.qualifiers)
    slug = "_".join(p for p in parts if p)
    return slug or "FIELD"


_BANK_ACCOUNT = [re.compile(p) for p in (
    r"^(EMP|EMPLOYEE|STAFF)?(BANK)?(SB|SAVINGS?|SALARY|SAL)?(ACCOUNT|ACCT|ACC)(NO|NUMBER|NUM|NBR)?$",
    r"^(EMP|EMPLOYEE|STAFF)?(BANK)?(SB|SAVINGS?|SALARY|SAL)?AC(NO|NUMBER|NUM|NBR)$",
    r"^BANKAC$",
)]

# Words that make a "... name" heading something other than a person's name.
_NOT_PERSON = ("BANK", "BRANCH", "DEPT", "DEPARTMENT", "COMPANY", "LOCATION", "DESIGNATION", "CENTER",
               "CENTRE", "COST", "PROJECT", "GRADE", "UNIT", "DIVISION", "SITE", "CITY", "STATE", "FILE",
               "SHEET", "SCHEME", "ESTABLISHMENT", "EMPLOYER", "ORGANI", "CLIENT", "VENDOR", "HOSPITAL",
               "ENTITY", "BUSINESS", "REGION", "ZONE", "CATEGORY", "TYPE", "MONTH", "PERIOD", "COMPONENT",
               "HEAD", "FUND", "PAYROLL", "PROFILE", "FIELD", "COLUMN")


def looks_like_bank_account(header: Any) -> bool:
    """True for bank-account headings: Account, A/c No, Bank Account Number, Acct No, SB A/c ...

    Used on top of a profile's own patterns, so a bank account column is masked
    whatever profile is chosen.
    """
    c = normalize_header(header).compact
    return bool(c) and any(p.match(c) for p in _BANK_ACCOUNT)


def looks_like_person_name(header: Any) -> bool:
    """True for headings that hold a person's name: Name, EMP_NAME, Employee Name, Payee Name ...

    Bank name, department name, location name and the like are not person names.
    """
    n = normalize_header(header)
    if not (n.compact.endswith("NAME") or "NAME" in n.base.split()):
        return False
    return not any(w in n.compact for w in _NOT_PERSON)


def mask_value(value: Any, keep: int = 4) -> Any:
    """Mask a sensitive value, keeping the last ``keep`` characters."""
    if value is None:
        return value
    s = str(value).strip()
    if s in ("", "nan", "None", "NaT"):
        return value
    if s.endswith(".0") and s[:-2].isdigit():
        s = s[:-2]
    if len(s) <= keep:
        return "X" * len(s)
    return "X" * (len(s) - keep) + s[-keep:]
