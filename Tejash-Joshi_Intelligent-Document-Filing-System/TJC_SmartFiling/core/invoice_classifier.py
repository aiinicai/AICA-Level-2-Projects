"""Party-role analysis of invoices and purchase/sales determination.

The same invoice is a SALES invoice for the supplier and a PURCHASE invoice for the buyer. Roles are read
from party labels ("Bill to", "Buyer", "Supplier", ...). The letterhead (text before the first label) is
treated as the supplier only when an explicit buyer label exists - and that is recorded as weaker,
layout-based evidence. The first GSTIN in a document is never assumed to be the supplier's.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from utils.validation_utils import find_gstins

BUYER, SUPPLIER, SHIP_TO = "buyer", "supplier", "ship_to"

_LABELS = [
    (r"details\s+of\s+receiver", BUYER), (r"details\s+of\s+recipient", BUYER), (r"bill(?:ed)?\s*to", BUYER),
    (r"buyer(?:'s)?(?:\s+details)?", BUYER), (r"sold\s*to", BUYER), (r"invoice\s*to", BUYER),
    (r"customer\s*(?:name|details)?", BUYER), (r"recipient(?:'s)?", BUYER), (r"receiver", BUYER),
    (r"party\s*(?:name|details)", BUYER), (r"name\s+of\s+(?:the\s+)?(?:buyer|customer)", BUYER),
    (r"details\s+of\s+consignee", SHIP_TO), (r"consignee", SHIP_TO), (r"ship(?:ped)?\s*to", SHIP_TO),
    (r"delivery\s*address", SHIP_TO),
    (r"details\s+of\s+supplier", SUPPLIER), (r"supplier(?:'s)?(?:\s+details)?", SUPPLIER), (r"seller(?:'s)?", SUPPLIER),
    (r"sold\s*by", SUPPLIER), (r"vendor", SUPPLIER), (r"billed\s*from", SUPPLIER), (r"bill\s*from", SUPPLIER),
    (r"dispatch(?:ed)?\s*from", SUPPLIER), (r"name\s+of\s+(?:the\s+)?supplier", SUPPLIER),
]
_LABEL_RX = re.compile(r"(?im)(?:^|(?<=[\s(\[|:]))(" + "|".join(f"(?:{p})" for p, _ in _LABELS) + r")\s*(?:\)|:|-|\n|$)")
COPY_MARK_RX = r"(?i)\b(?:original|duplicate|triplicate|quadruplicate|extra\s*copy|copy)\s+for\s*$"
_COPY_MARK = re.compile(COPY_MARK_RX)
_ROLE_OF = [(re.compile(p, re.I), r) for p, r in _LABELS]
_SKIP_NAME = re.compile(r"(tax\s*invoice|invoice|original|duplicate|triplicate|gstin|state|address|phone|mobile|email|"
                        r"e-mail|pan|place\s*of\s*supply|^\W*$|^\d)", re.I)


@dataclass
class Party:
    role: str                 # buyer | supplier | ship_to
    basis: str                # 'label' | 'layout'
    label: str
    gstins: list[str] = field(default_factory=list)
    name: str = ""
    section_text: str = ""
    start: int = 0

    def describe(self) -> str:
        g = ",".join(self.gstins) or "no GSTIN"
        return f"{self.role} [{self.basis}: {self.label}] {self.name or '?'} ({g})"


def _role_for(label: str) -> str:
    for rx, role in _ROLE_OF:
        if rx.fullmatch(label.strip()):
            return role
    return BUYER


def _is_copy_marker(text: str, start: int, end: int) -> bool:
    """True for copy markers like "ORIGINAL FOR RECIPIENT" / "TRIPLICATE FOR SUPPLIER". Layout extraction can put
    the two parts on different lines, so a label standing alone on its line also counts when one of the previous
    three lines ends with "... FOR"."""
    if _COPY_MARK.search(text[max(0, start - 30):start]):
        return True
    ls = text.rfind("\n", 0, start) + 1
    le = text.find("\n", end)
    alone = not text[ls:start].strip() and not text[end:le if le >= 0 else len(text)].strip(" :")
    if not alone:
        return False
    prev = text[max(0, ls - 250):ls].splitlines()[-3:]
    return any(_COPY_MARK.search(l.rstrip()) for l in prev)


def _guess_name(section: str) -> str:
    for line in section.splitlines()[:6]:
        s = re.sub(r"^\s*(?:name|m/s\.?|ms\.?|messrs\.?)\s*[:\-]?\s*", "", line.strip(), flags=re.I).strip(" :-|")
        s = re.split(r"\s{3,}|\t", s)[0].strip(" :-|")   # stop at a column gap (text of the next column)
        if len(s) >= 3 and not _SKIP_NAME.search(s):
            return s[:80]
    return ""


def extract_parties(text: str, max_section: int = 600) -> list[Party]:
    labels = []
    for m in _LABEL_RX.finditer(text):
        lab = m.group(1)
        # copy markers such as "ORIGINAL FOR RECIPIENT" / "TRIPLICATE FOR SUPPLIER" are not party sections
        if _is_copy_marker(text, m.start(1), m.end(1)):
            continue
        labels.append((m.start(1), m.end(), _role_for(lab), lab.strip()))
    # merge labels sitting next to each other, e.g. "Buyer (Bill to)", "Details of Receiver (Billed to)"
    merged = []
    for lab in labels:
        if merged and lab[0] - merged[-1][1] <= 12:
            p = merged[-1]
            merged[-1] = (p[0], lab[1], p[2], p[3] + " / " + lab[3])
        else:
            merged.append(lab)
    parties: list[Party] = []
    for i, (s, e, role, lab) in enumerate(merged):
        nxt = merged[i + 1][0] if i + 1 < len(merged) else len(text)
        sec = text[e: min(nxt, e + max_section)]
        parties.append(Party(role, "label", lab, [g for g, _ in find_gstins(sec)], _guess_name(sec), sec, s))
    has_buyer = any(p.role == BUYER for p in parties)
    has_supplier = any(p.role == SUPPLIER for p in parties)
    first = merged[0][0] if merged else len(text)
    head = text[:first]
    if has_buyer and not has_supplier and head.strip():
        parties.insert(0, Party(SUPPLIER, "layout", "letterhead (before buyer details)",
                                [g for g, _ in find_gstins(head)], _guess_name(head), head[:max_section * 2], 0))
    return parties


@dataclass
class InvoiceDecision:
    category: str | None          # purchase_invoice | sales_invoice | None
    client_id: int | None
    direction: str = ""           # Purchase | Sales
    counterparty_name: str = ""
    counterparty_gstin: str = ""
    error_code: str = ""          # E001 / E004 when undecidable
    reason: str = ""
    layout_based: bool = False
    evidence: list[str] = field(default_factory=list)


def decide_invoice(parties: list[Party], party_matches: dict[int, list], same_client_policy: str = "review") -> InvoiceDecision:
    """party_matches: index into parties -> list of ClientMatch (only verified-capable matches)."""
    sup_idx = [i for i, p in enumerate(parties) if p.role == SUPPLIER]
    buy_idx = [i for i, p in enumerate(parties) if p.role == BUYER]
    ev = [p.describe() for p in parties]

    def best(idx_list):
        out = {}
        for i in idx_list:
            for m in party_matches.get(i, []):
                if m.client_id not in out or m.score > out[m.client_id].score:
                    out[m.client_id] = m
        return out
    sup = best(sup_idx)
    buy = best(buy_idx)
    if not parties:
        return InvoiceDecision(None, None, error_code="E001", reason="No party labels (Bill to / Buyer / Supplier) found", evidence=ev)
    if len(sup) > 1 or len(buy) > 1:
        return InvoiceDecision(None, None, error_code="E004", reason="Several clients match the same party", evidence=ev)
    if sup and buy:
        s_id, b_id = next(iter(sup)), next(iter(buy))
        if s_id == b_id:
            return InvoiceDecision(None, s_id, error_code="E004",
                                   reason="Supplier and buyer are registrations of the same client - possible branch/internal transaction",
                                   evidence=ev)
        return InvoiceDecision(None, None, error_code="E004",
                               reason="Both supplier and buyer are existing clients - ownership confirmation required", evidence=ev)

    def counter(idx_list):
        for i in idx_list:
            p = parties[i]
            if p.name or p.gstins:
                return p.name, (p.gstins[0] if p.gstins else "")
        return "", ""
    if sup:
        cid = next(iter(sup))
        layout = any(parties[i].basis == "layout" for i in sup_idx if party_matches.get(i))
        n, g = counter(buy_idx)
        return InvoiceDecision("sales_invoice", cid, "Sales", n, g, layout_based=layout,
                               reason="Client is the supplier", evidence=ev)
    if buy:
        cid = next(iter(buy))
        n, g = counter(sup_idx)
        return InvoiceDecision("purchase_invoice", cid, "Purchase", n, g, reason="Client is the buyer", evidence=ev)
    return InvoiceDecision(None, None, error_code="E001", reason="Neither supplier nor buyer matches a client", evidence=ev)
