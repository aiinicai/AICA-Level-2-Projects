"""
Pseudonymisation layer: client identifiers are replaced with tokens before any
text is sent to an AI model, and restored in the AI's answer afterwards.

One CaseVault is used for the whole case (form + all attachments), so the same
company is COMPANY_1 everywhere. That is what lets the AI compare documents
without seeing who the client is.

What gets masked
  * Known entities taken from the form itself: company name, charge holder,
    signatories, registered address  (fuzzy matched, so OCR variants match too)
  * Pattern-based identifiers: CIN, LLPIN, PAN, GSTIN, DIN, IFSC, Udyam no.,
    e-mail, phone, account / loan numbers, PIN codes
  * Amounts -> AMT_n (same value => same token; numeric comparisons are done
    locally in Python on the real figures, never by the AI)
  * Person names after honorifics (Mr / Mrs / Ms / Shri / Smt / Kind Attention)
Dates are kept: they carry no identity on their own and the AI needs them.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from .normalise import all_amounts, norm_name, similarity

PATTERNS: list[tuple[str, str]] = [
    ("EMAIL", r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b"),
    ("GSTIN", r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b"),
    ("CIN", r"\b[LU]\d{5}[A-Z]{2}\d{4}[A-Z]{3}\d{6}\b"),
    ("LLPIN", r"\b[A-Z]{3}-\d{4}\b"),
    ("PAN", r"\b[A-Z]{3}[ABCFGHLJPTK][A-Z]\d{4}[A-Z]\b"),
    ("UDYAM", r"\bUDYAM-[A-Z]{2}-\d{2}-\d{7}\b"),
    ("DIN", r"(?i)\b(?:DIN|DPIN|Director Identification Number)\s*(?:No\.?|Number)?\s*[:\-]?\s*(\d{8})\b"),
    ("IFSC", r"\b[A-Z]{4}0[A-Z0-9]{6}\b"),
    ("PHONE", r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)"),
    ("ACCOUNT", r"(?i)(?:a/?c|account|loan)\s*(?:no\.?|number|#)?\s*[:\-]?\s*([0-9X*]{8,20})"),
    ("PIN", r"(?<!\d)[1-8]\d{2}\s?\d{3}(?!\d)"),
]
HONORIFIC_NAME = re.compile(
    r"\b(?:Mr|Mrs|Ms|Miss|Shri|Sri|Smt|Dr|Kind Attention)\.?[ \t]*:?[ \t]+((?:[A-Z][A-Za-z.]+[ \t]?){1,4})")
ORG_RX = re.compile(r"\b(?:[A-Z][A-Za-z&.'-]*\s+){1,5}(?i:Private\s+Limited|Pvt\.?\s*Ltd\.?|Limited|Ltd\.?|LLP)\b")
ROLE_NAME_RX = re.compile(
    r"(?i:\b(director|relative|employee|promoter|shareholder|member|partner|proprietor|guarantor)s?)"
    r"\s*(?:of the company\s*)?[-:–(]\s*((?:[A-Z][a-z]+\.?\s+){0,3}[A-Z][a-z]+)")
# lines listing people: names on the same and following lines are masked
PEOPLE_HEADER = re.compile(
    r"(?i)(directors?|promoters?|guarantors?|proprietor|partners?|authori[sz]ed signator(?:y|ies)|"
    r"designated partners?)\b")
PERSONISH = re.compile(r"^[;|:,.\s]*((?:[A-Z][A-Za-z.]{1,20}[ \t]+){1,3}[A-Z][A-Za-z.]{1,20})(?![_\w])[\s;|,.]*$")


_STOP = {"BY", "THE", "OF", "FOR", "AND", "ON", "IN", "TO", "AT", "LTD", "LIMITED"}
_NOT_FIRST_NAMES = {"LOAN", "LOANS", "FROM", "DIRECTOR", "DIRECTORS", "PROMOTER", "PROMOTERS", "MESSRS", "DEAR",
                    "SIR", "MADAM", "SHRI", "SMT", "MR", "MRS", "MS", "DR", "ACCOUNT", "UNSECURED", "SECURED",
                    "ADVANCE", "ADVANCES", "PAYABLE", "CAPITAL", "DEPOSIT", "DEPOSITS", "GROUP", "TOTAL", "WITH",
                    "MIS", "NAME", "THIS", "THAT", "CASH", "TERM", "WORKING", "EMERGENCY", "PERSONAL", "CORPORATE",
                    "CREDIT", "GUARANTEE", "BANK", "FACILITY", "LIMIT", "SECURITY", "SANCTION", "INTEREST", "NOTE"}

_GENERIC_PLACE = re.compile(
    r"(?i)^(india|kolkata|mumbai|delhi|new delhi|chennai|bengaluru|bangalore|hyderabad|pune|"
    r"west bengal|maharashtra|tamil nadu|karnataka|telangana|kerala|odisha|unit \w+|\d+(st|nd|rd|th)? floor)$")


@dataclass
class CaseVault:
    """Holds the real <-> token mapping for one case. Never leaves the machine."""
    forward: dict[str, str] = field(default_factory=dict)      # real text -> token
    reverse: dict[str, str] = field(default_factory=dict)      # token -> real text
    entities: dict[str, list[str]] = field(default_factory=dict)  # token -> known spellings
    counters: dict[str, int] = field(default_factory=dict)
    trusted: set = field(default_factory=set)                   # tokens from the form / user list

    def add_trusted(self, kind: str, real: str) -> str | None:
        """A name the user or the form supplied: its words are also masked where they appear alone."""
        tok = self.add_entity(kind, real)
        if tok:
            self.trusted.add(tok)
        return tok

    # ---------------------------------------------------------- registration
    def _new(self, kind: str) -> str:
        self.counters[kind] = self.counters.get(kind, 0) + 1
        return f"{kind}_{self.counters[kind]}"

    def add_address(self, real: str) -> str | None:
        """Addresses are masked whole and also by their distinctive parts
        (building / street names), so OCR'd or reformatted copies still match."""
        tok = self.add_entity("ADDRESS", real)
        if tok:
            for part in re.split(r"[,\n]", real):
                part = part.strip()
                if len(part) >= 6 and re.search(r"[A-Za-z]{4}", part) and not _GENERIC_PLACE.match(part):
                    if part not in self.entities[tok]:
                        self.entities[tok].append(part)
        return tok

    def add_entity(self, kind: str, real: str, threshold: float = 88.0) -> str | None:
        """Register a name (company, bank, person, address). Fuzzy-merges variants."""
        real = re.sub(r"\s+", " ", (real or "")).strip()
        if kind == "PERSON":
            words = real.split()
            while words and words[-1].upper().strip(".") in _STOP:
                words.pop()
            real = " ".join(words)
            if len(words) < 1 or re.search(r"[A-Z]+_\d|\bPERSON\b", real):
                return None
        if len(real) < 3:
            return None
        for tok, spellings in self.entities.items():
            if tok.startswith(kind) and any(similarity(real, s) >= threshold for s in spellings):
                if real not in spellings:
                    spellings.append(real)
                self.forward[real] = tok
                return tok
        tok = self._new(kind)
        self.entities[tok] = [real]
        self.forward[real] = tok
        self.reverse[tok] = real
        return tok

    def _token_for_value(self, kind: str, value: str) -> str:
        key = f"{kind}:{value}"
        if key not in self.forward:
            tok = self._new(kind)
            self.forward[key] = tok
            self.reverse[tok] = value
        return self.forward[key]

    # ---------------------------------------------------------------- masking
    def mask(self, text: str) -> str:
        if not text:
            return ""
        out = text
        # 1. known entities, longest spellings first, tolerant of line breaks / spacing
        spellings = sorted(((s, t) for t, ss in self.entities.items() for s in ss),
                           key=lambda x: -len(x[0]))
        for s, tok in spellings:
            out = _flex_sub(s, tok, out)
            # also the normalised form (e.g. "PVT LTD" vs "PRIVATE LIMITED")
            n = norm_name(s)
            if n and n != s.upper():
                out = _flex_sub(n, tok, out)
        # 2. fuzzy pass on lines: OCR variants of known names
        out = self._fuzzy_lines(out)
        # 2b. people listed under Directors / Promoters / Guarantors headings
        out = self._mask_people_lists(out)
        # 2c. other organisations recognised by their legal suffix (Delta Holdings Pvt Ltd,
        #     Bothra Shipping Services Pvt Ltd ...) - before 2d so a group company gets its OWN token
        def _org(m):
            t = m.group(0)
            core = re.sub(r"(?i)\b(private|pvt|limited|ltd|llp|the)\b\.?", " ", t).strip(" .,&")
            if re.search(r"[A-Z]+_\d", t) or len(core) < 3:
                return t
            return self.add_entity("ORG", t.strip()) or t
        out = ORG_RX.sub(_org, out)
        # 2d. residual distinctive words of known names (split lines, stamps, partial OCR, family names)
        out = self._mask_residual_words(out)
        # 2e. people named after a role word ("Loan from director - Arjun Mehta")
        def _role(m):
            tok = self.add_entity("PERSON", m.group(2))
            return m.group(0).replace(m.group(2), tok) if tok else m.group(0)
        out = ROLE_NAME_RX.sub(_role, out)
        # 3. person names after honorifics
        def _hon(m):
            name = m.group(1).strip()
            tok = self.add_trusted("PERSON", name)
            if not tok:
                return m.group(0)
            return m.group(0).replace(self.reverse.get(tok, name) if self.reverse.get(tok, "") in name else name, tok)
        out = HONORIFIC_NAME.sub(_hon, out)
        out = self._mask_residual_words(out)       # surnames of people found in steps 2b / 3
        # 4. structured identifiers
        for kind, rx in PATTERNS:
            def rep(m, kind=kind):
                val = m.group(1) if m.groups() else m.group(0)
                return m.group(0).replace(val, self._token_for_value(kind, val))
            if kind == "PIN":
                # in table rows ("a | b | c") a bare 6-digit number is an amount, not a PIN code
                out = "\n".join(ln if " | " in ln else re.sub(rx, rep, ln) for ln in out.split("\n"))
            else:
                out = re.sub(rx, rep, out)
        # 5. amounts (value-based tokens: same figure -> same token)
        out = self._mask_amounts(out)
        return out

    def _fuzzy_lines(self, text: str) -> str:
        names = [(s, t) for t, ss in self.entities.items()
                 for s in ss if len(s) > 8 and len(s.split()) >= 2]
        if not names:
            return text
        lines = text.split("\n")
        for i, ln in enumerate(lines):
            for s, tok in names:
                words = lines[i].split()
                k = len(s.split())
                best = None
                for size in (k - 1, k, k + 1):
                    if size < 2:
                        continue
                    for j in range(0, max(0, len(words) - size + 1)):
                        chunk = " ".join(words[j:j + size])
                        if re.search(r"[A-Z]+_\d", chunk):
                            continue
                        sc = similarity(chunk, s)
                        if sc >= 88 and (best is None or sc > best[0]):
                            best = (sc, chunk)
                if best:
                    lines[i] = lines[i].replace(best[1], tok)
        return "\n".join(lines)

    def _mask_residual_words(self, text: str) -> str:
        """Words of a known name that survive the whole-name passes (e.g. BOTHRA in 'AJIT CHAND BOTHRA'
        when the company is 'RAVI CHAND BOTHRA SONS') get a neutral NAME_x token - NOT the company's
        token - so the AI does not mistake a director or group company for the company itself."""
        from .leak_guard import distinctive_words
        words = set()
        for tok, spellings in self.entities.items():
            # only names from the form or listed by the user - not organisations / people detected in the text
            if not tok.startswith(("COMPANY", "LENDER")) and tok not in self.trusted:
                continue
            for sp in spellings:
                words.update(w.upper() for w in distinctive_words(sp))
        for w in sorted(words, key=len, reverse=True):
            rx = rf"(?<![A-Za-z0-9_]){re.escape(w)}(?![A-Za-z0-9_])"
            if re.search(rx, text, flags=re.I):
                tok = self._token_for_value("NAME", w.title())
                text = re.sub(rx, tok, text, flags=re.I)
        # a capitalised first name right before NAME tokens is part of a person's name
        def person(m):
            first = m.group(1)
            from .leak_guard import _COMMON
            if first.upper().strip(".") in _STOP or first.upper() in _NOT_FIRST_NAMES or first.upper() in _COMMON:
                return m.group(0)
            real = " ".join([first] + [self.reverse.get(t, t) for t in m.group(2).split()])
            tok = self.add_entity("PERSON", real)
            return tok or m.group(0)
        text = re.sub(r"\b([A-Z][A-Za-z]{2,}\.?)((?:\s+NAME_\d+)+)\b", person, text)
        return text

    def _mask_people_lists(self, text: str) -> str:
        lines = text.split("\n")
        active = 0
        for i, ln in enumerate(lines):
            m = PEOPLE_HEADER.search(ln)
            if m:
                active = 6                      # look at this line and the next few
                tail = ln[m.end():]
                for name in re.findall(r"((?:[A-Z][A-Za-z.]{1,20}[ \t]+){1,3}[A-Z][A-Za-z.]{1,20})(?![_\w])", tail):
                    if name.isupper():
                        tok = self.add_trusted("PERSON", name)
                        if tok:
                            lines[i] = lines[i].replace(name, tok)
                continue
            if active:
                pm = PERSONISH.match(ln)
                if pm and pm.group(1).isupper():
                    tok = self.add_trusted("PERSON", pm.group(1))
                    if tok:
                        lines[i] = ln.replace(pm.group(1), tok)
                        active -= 1
                        continue
                active = 0
        return "\n".join(lines)

    def _mask_amounts(self, text: str) -> str:
        rx = re.compile(r"(?<![A-Za-z0-9_])(?:(?:rs\.?|inr|₹)\s*)?\d[\d,]*(?:\.\d+)?(?:\s*(?:crores?|cr|lakhs?|lacs?|million|mn))?(?:\s*/-)?",
                        re.I)

        def rep(m):
            s = m.group(0)
            digits = re.sub(r"\D", "", s.split(".")[0])
            has_unit = re.search(r"(?i)rs|inr|₹|cr|lakh|lac|million|mn", s)
            if len(digits) < 5 and not has_unit:       # small numbers, clause nos., years
                return s
            if re.fullmatch(r"(19|20)\d{2}", digits):
                return s
            vals = all_amounts(s, min_value=0)
            if not vals:
                return s
            return self._token_for_value("AMT", f"{vals[0]:.2f}")
        text = rx.sub(rep, text)
        # amounts written in words: "(Rupees Five Crore only)"
        wrx = re.compile(r"(?i)\b(?:rupees|rs\.?|inr)\s+((?:(?:and|"
                         r"zero|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|thirteen|fourteen|"
                         r"fifteen|sixteen|seventeen|eighteen|nineteen|twenty|thirty|forty|fifty|sixty|seventy|"
                         r"eighty|ninety|hundred|thousand|lakhs?|lacs?|crores?|million|billion)[\s-]*)+)(?:only)?")

        def wrep(m):
            from .normalise import words_to_amount
            v = words_to_amount(m.group(1))
            return self._token_for_value("AMT", f"{v:.2f}") + " (in words)" if v else m.group(0)
        return wrx.sub(wrep, text)

    # -------------------------------------------------------------- unmasking
    def unmask(self, text: str) -> str:
        if not text:
            return text
        for tok in sorted(self.reverse, key=lambda t: -len(t)):
            real = self.reverse[tok]
            if tok.startswith("AMT_"):
                from .normalise import fmt_inr
                real = fmt_inr(float(real))
            text = re.sub(rf"\b{re.escape(tok)}\b", real, text)
        return text

    def table(self) -> list[dict]:
        """Mapping for the on-screen transparency view (stays local)."""
        rows = []
        for tok, real in self.reverse.items():
            rows.append({"token": tok, "real value": real,
                         "variants matched": ", ".join(self.entities.get(tok, [])[1:])})
        return rows


_ALT = {
    "PRIVATE": r"(?:PRIVATE|PVT|PRIV|P)", "LIMITED": r"(?:LIMITED|LTD)", "AND": r"(?:AND|&)",
    "CO": r"(?:CO|COMPANY)", "COMPANY": r"(?:COMPANY|CO)",
}
_SUFFIX = {"PRIVATE", "LIMITED", "LLP"}


def _flex_sub(phrase: str, token: str, text: str) -> str:
    """Replace `phrase` tolerating punctuation, line breaks, PVT/PRIVATE, LTD/LIMITED, &/AND,
    and an omitted legal suffix ("HDFC Bank" matches "HDFC BANK LIMITED")."""
    toks = norm_name(phrase).split()
    if not toks:
        return text
    core = list(toks)
    while len(core) > 1 and core[-1] in _SUFFIX:
        core.pop()
    parts = [_ALT.get(t, re.escape(t)) for t in core]
    sep = r"[\s,.()&/-]*"
    suffix = r"(?:" + sep + r"(?:PRIVATE|PVT|PRIV|P)\.?)?(?:" + sep + r"(?:LIMITED|LTD|LLP)\.?)?"
    rx = re.compile(r"(?<![A-Za-z0-9])(?:M\s*[/I1]\s*S\.?\s+)?" + sep.join(parts) + suffix + r"(?![A-Za-z0-9])", re.I)
    if len(core) == 1 and len(core[0]) < 5:      # too short to mask safely on its own
        return text
    return rx.sub(token, text)
