"""Redaction: mask identifiers locally before any text can reach an LLM, restore afterwards."""
import re

DEFAULT_OPTS = {"pan": True, "aadhaar": True, "phone": True, "email": True, "account": True,
                "ifsc": True, "upi": True, "gstin": True, "party_names": True}

_PATTERNS = [
    ("EMAIL", "email", re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+")),
    ("UPI", "upi", re.compile(r"(?<![\w.])[A-Za-z0-9._\-]{2,}@[A-Za-z][A-Za-z0-9]{2,}\b")),
    ("GSTIN", "gstin", re.compile(r"\b\d{2}[A-Z]{5}\d{4}[A-Z][1-9A-Z]Z[0-9A-Z]\b")),
    ("PAN", "pan", re.compile(r"\b[A-Z]{5}\d{4}[A-Z]\b")),
    ("IFSC", "ifsc", re.compile(r"\b[A-Z]{4}0[A-Z0-9]{6}\b")),
    ("AADHAAR", "aadhaar", re.compile(r"(?<![\d])\d{4}\s\d{4}\s\d{4}(?![\d])")),
    ("PHONE", "phone", re.compile(r"(?<![\d.])(?:\+91[\s\-]?|0)?[6-9]\d{9}(?![\d])")),
    ("ACCT", "account", re.compile(r"(?<![\d.,/\-])\d{9,18}(?![\d]|\.\d)")),
]


class Redactor:
    def __init__(self, opts=None, party_names=()):
        self.opts = {**DEFAULT_OPTS, **(opts or {})}
        self.names = sorted({n.strip() for n in party_names if n and len(n.strip()) >= 4},
                            key=len, reverse=True)
        self.map = {}      # token -> original
        self._rev = {}     # (type, original) -> token
        self._count = {}

    def _tok(self, typ, val):
        key = (typ, val)
        if key in self._rev:
            return self._rev[key]
        n = self._count.get(typ, 0) + 1
        self._count[typ] = n
        t = f"[{typ}_{n}]"
        self._rev[key] = t
        self.map[t] = val
        return t

    def mask(self, text):
        out = text
        if self.opts.get("party_names"):
            for nm in self.names:
                out = re.sub(re.escape(nm), lambda m: self._tok("PARTY", m.group(0)), out, flags=re.I)
        for typ, opt, rx in _PATTERNS:
            if not self.opts.get(opt):
                continue
            out = rx.sub(lambda m, t=typ: self._tok(t, m.group(0)), out)
        return out

    def summary(self):
        s = {}
        for t in self.map:
            k = t[1:].rsplit("_", 1)[0]
            s[k] = s.get(k, 0) + 1
        return s

    def restore(self, obj):
        if isinstance(obj, str):
            for tok in sorted(self.map, key=len, reverse=True):
                obj = obj.replace(tok, self.map[tok])
            return obj
        if isinstance(obj, list):
            return [self.restore(x) for x in obj]
        if isinstance(obj, dict):
            return {k: self.restore(v) for k, v in obj.items()}
        return obj
