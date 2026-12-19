"""Document categories and rule-based classification patterns."""
from __future__ import annotations

import re

CATEGORIES = [
    "Income Tax Return", "ITR acknowledgement", "Income Tax notice", "GST return", "GST notice",
    "GST registration certificate", "Tax invoice", "Credit note", "Debit note", "Bank statement",
    "Financial statements", "Audit report", "TDS certificate", "PAN document", "Agreement",
    "Incorporation document", "Correspondence", "Other documents",
]
UNCLASSIFIED = "Unclassified"

SHORT_CODES = {
    "Income Tax Return": "ITR", "ITR acknowledgement": "ITR-Ack", "Income Tax notice": "IT-Notice",
    "GST return": "GST-Return", "GST notice": "GST-Notice", "GST registration certificate": "GST-RegCert",
    "Tax invoice": "Invoice", "Credit note": "CreditNote", "Debit note": "DebitNote",
    "Bank statement": "BankStatement", "Financial statements": "FinancialStatements",
    "Audit report": "AuditReport", "TDS certificate": "TDS-Cert", "PAN document": "PAN",
    "Agreement": "Agreement", "Incorporation document": "Incorporation", "Correspondence": "Letter",
    "Other documents": "Other", UNCLASSIFIED: "UNCLASSIFIED",
}

# (pattern, weight). A total score >= STRONG_RULE_SCORE with a clear margin is a "strong" rule match.
RULES: dict[str, list[tuple[str, int]]] = {
    "ITR acknowledgement": [(r"\bITR[\s\-]?V\b", 4), (r"acknowledg(?:e)?ment\s+(?:number|no)", 1),
                            (r"income\s+tax\s+return\s+acknowledg", 4), (r"verification\s+form", 1)],
    "Income Tax Return": [(r"\bITR[\s\-]?[1-7]\b", 3), (r"computation\s+of\s+(?:total\s+)?income", 3),
                          (r"return\s+of\s+income", 3), (r"gross\s+total\s+income", 1)],
    "Income Tax notice": [(r"\bnotice\b.{0,60}(?:u/s|under\s+section)\s*(?:143|148|142|139|156|245|271|274)", 4),
                          (r"income\s+tax\s+department", 1), (r"intimation\s+u/s\s*143\(1\)", 4),
                          (r"\bassessing\s+officer\b", 1), (r"\bDIN\b", 1)],
    "GST return": [(r"\bGSTR[\s\-]?(?:1|3B|9|9C|4|2A|2B)\b", 4), (r"return\s+period", 1),
                   (r"outward\s+(?:taxable\s+)?supplies", 1), (r"input\s+tax\s+credit", 1)],
    "GST notice": [(r"\b(?:ASMT|DRC|REG|RFD)[\s\-]?\d{2}\b", 4), (r"show\s+cause\s+notice", 3),
                   (r"section\s+(?:73|74|61|65)\s+of\s+the\s+(?:CGST|central\s+goods)", 3)],
    "GST registration certificate": [(r"\bREG[\s\-]?06\b", 4), (r"registration\s+certificate", 3),
                                     (r"certificate\s+of\s+registration", 2)],
    "Tax invoice": [(r"\btax\s+invoice\b", 3), (r"\bHSN\b|\bSAC\b", 1), (r"\binvoice\s+(?:no|number)\b", 1),
                    (r"place\s+of\s+supply", 1)],
    "Credit note": [(r"\bcredit\s+note\b", 4)],
    "Debit note": [(r"\bdebit\s+note\b", 4)],
    "Bank statement": [(r"statement\s+of\s+account", 3), (r"\bbank\s+statement\b", 3),
                       (r"opening\s+balance", 1), (r"closing\s+balance", 1), (r"\bIFSC\b", 1)],
    "Financial statements": [(r"balance\s+sheet\s+as\s+at", 3), (r"statement\s+of\s+profit\s+and\s+loss", 3),
                             (r"cash\s+flow\s+statement", 2), (r"notes\s+to\s+(?:the\s+)?financial\s+statements", 2)],
    "Audit report": [(r"independent\s+auditor'?s?\s+report", 4), (r"\bform\s+(?:no\.?\s*)?3C[ABD]\b", 4),
                     (r"tax\s+audit\s+report", 4), (r"report\s+on\s+the\s+audit", 2)],
    "TDS certificate": [(r"\bform\s+(?:no\.?\s*)?16A?\b", 4), (r"certificate\s+under\s+section\s+203", 4),
                        (r"tax\s+deducted\s+at\s+source", 2)],
    "PAN document": [(r"permanent\s+account\s+number", 3), (r"\bPAN\s+(?:card|allotment)", 3)],
    "Agreement": [(r"\bagreement\b", 2), (r"this\s+(?:deed|agreement)\s+is\s+(?:made|entered)", 4),
                  (r"witnesseth|in\s+witness\s+whereof", 3), (r"\blease\s+deed\b", 3)],
    "Incorporation document": [(r"certificate\s+of\s+incorporation", 4), (r"memorandum\s+of\s+association", 4),
                               (r"articles\s+of\s+association", 4), (r"\bCIN\b|\bLLPIN\b", 1)],
    "Correspondence": [(r"\bdear\s+(?:sir|madam|client)", 2), (r"\byours\s+(?:faithfully|sincerely|truly)\b", 2),
                       (r"\bsubject\s*:", 1)],
}
STRONG_RULE_SCORE = 4
_COMPILED = {cat: [(re.compile(p, re.I | re.S), w) for p, w in pats] for cat, pats in RULES.items()}


def rule_scores(text: str) -> tuple[dict[str, int], dict[str, list[str]]]:
    scores, matches = {}, {}
    head = text[:20000]
    for cat, pats in _COMPILED.items():
        s, hits = 0, []
        for rx, w in pats:
            m = rx.search(head)
            if m:
                s += w
                hits.append(m.group(0)[:40])
        if s:
            scores[cat], matches[cat] = s, hits
    return scores, matches


def rule_classify(text: str) -> tuple[str | None, int, list[str], str]:
    """Return (category or None, score, matched snippets, explanation)."""
    scores, matches = rule_scores(text)
    if not scores:
        return None, 0, [], "no rule matched"
    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    top, top_s = ranked[0]
    second_s = ranked[1][1] if len(ranked) > 1 else 0
    # Specific document types that legitimately mention generic words get precedence
    if top_s >= STRONG_RULE_SCORE and top_s - second_s >= 2:
        return top, top_s, matches[top], "strong rule match"
    return None, top_s, matches[top], f"weak/ambiguous rule signal (top: {top} {top_s}, next {second_s})"
