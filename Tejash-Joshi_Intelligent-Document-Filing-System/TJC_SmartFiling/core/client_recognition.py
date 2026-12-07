"""Match document information against the Client Master.

Hierarchy and base scores (configurable threshold, default 80 for automatic filing):
  GSTIN 100 | PAN/TAN 95 | PAN embedded in an unknown GSTIN 85 | verified bank account 90 |
  legal name 80 | trade name 75 | alias 70 | address +5 (supporting only) | fuzzy name <= 60 (never auto).
Only VERIFIED identifiers are used for strong matches; names of unverified clients still produce
suggestions but the match is flagged `verified=False` so it cannot be filed automatically.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from database.database_manager import Database
from utils.validation_utils import canonical_name, core_name, digits_only, pan_from_gstin

SCORES = {"GSTIN": 100, "PAN": 95, "TAN": 95, "PAN_IN_GSTIN": 85, "BANK_ACCOUNT": 90,
          "LEGAL_NAME": 80, "TRADE_NAME": 75, "ALIAS": 70, "FOLDER_NAME": 70, "FUZZY": 60}
STRONG = {"GSTIN", "PAN", "TAN", "PAN_IN_GSTIN", "BANK_ACCOUNT", "LEGAL_NAME", "TRADE_NAME", "ALIAS", "FOLDER_NAME"}
MIN_NAME_LEN = 5


@dataclass
class ClientMatch:
    client_id: int
    client_name: str
    score: float
    method: str
    verified: bool
    evidence: list[str] = field(default_factory=list)

    @property
    def strong(self) -> bool:
        return self.method in STRONG


class RecognitionIndex:
    """In-memory index of active clients, rebuilt per batch."""

    def __init__(self, db: Database):
        self.db = db
        self.clients: dict[int, dict] = {}
        self.by_kind: dict[str, dict[str, set[int]]] = {k: {} for k in ("GSTIN", "PAN", "TAN", "BANK_ACCOUNT")}
        self.names: list[tuple[str, int, str]] = []   # (canonical name, client id, method)
        self.addresses: dict[int, list[str]] = {}
        self.rebuild()

    def rebuild(self) -> None:
        self.clients = {r["id"]: dict(r) for r in self.db.query("SELECT * FROM clients WHERE status='Active'")}
        for k in self.by_kind:
            self.by_kind[k] = {}
        self.names = []
        self.addresses = {}
        for r in self.db.query("SELECT * FROM client_identifiers WHERE verified=1 AND removed_at IS NULL"):
            if r["client_id"] not in self.clients:
                continue
            if r["kind"] in self.by_kind:
                self.by_kind[r["kind"]].setdefault(r["value"], set()).add(r["client_id"])
            elif r["kind"] == "ALIAS":
                self._add_name(r["value"], r["client_id"], "ALIAS")
            elif r["kind"] == "ADDRESS":
                self.addresses.setdefault(r["client_id"], []).append(canonical_name(r["value"]))
        for cid, c in self.clients.items():
            if c["legal_name"]:
                self._add_name(c["legal_name"], cid, "LEGAL_NAME")
            if c["trade_name"]:
                self._add_name(c["trade_name"], cid, "TRADE_NAME")
            if c["folder_name"] and canonical_name(c["folder_name"]) != canonical_name(c["legal_name"] or ""):
                self._add_name(c["folder_name"], cid, "FOLDER_NAME")
        self.names.sort(key=lambda t: len(t[0]), reverse=True)

    def _add_name(self, name: str, cid: int, method: str) -> None:
        cn = canonical_name(name)
        if len(cn) >= MIN_NAME_LEN:
            self.names.append((cn, cid, method))

    def name_of(self, cid: int) -> str:
        c = self.clients.get(cid) or {}
        return c.get("folder_name") or c.get("legal_name") or f"#{cid}"

    def is_verified(self, cid: int) -> bool:
        return (self.clients.get(cid) or {}).get("verification_status") == "Verified"


class ClientRecognizer:
    def __init__(self, index: RecognitionIndex, header_chars: int = 2500):
        self.ix = index
        self.header_chars = header_chars

    # ---- primitives -----------------------------------------------------
    def _id_matches(self, gstins=(), pans=(), tans=(), accounts=()) -> dict[int, ClientMatch]:
        out: dict[int, ClientMatch] = {}

        def add(cid, method, ev):
            sc = SCORES[method]
            # identifiers are verified=1 rows; client-level verification is still required for auto filing
            m = out.get(cid)
            if m is None:
                out[cid] = ClientMatch(cid, self.ix.name_of(cid), sc, method, self.ix.is_verified(cid), [ev])
            else:
                m.evidence.append(ev)
                if sc > m.score:
                    m.score, m.method = sc, method
        for g in gstins:
            hit = self.ix.by_kind["GSTIN"].get(g)
            if hit:
                for cid in hit:
                    add(cid, "GSTIN", f"GSTIN {g} matches client")
            else:
                p = pan_from_gstin(g)
                for cid in self.ix.by_kind["PAN"].get(p, ()):
                    add(cid, "PAN_IN_GSTIN", f"PAN inside GSTIN {g} matches client (other registration)")
        for p in pans:
            for cid in self.ix.by_kind["PAN"].get(p, ()):
                add(cid, "PAN", f"PAN {p[:2]}xxxx{p[-4:]} matches client")
        for t in tans:
            for cid in self.ix.by_kind["TAN"].get(t, ()):
                add(cid, "TAN", f"TAN {t[:2]}xxxx{t[-4:]} matches client")
        for a in accounts:
            for cid in self.ix.by_kind["BANK_ACCOUNT"].get(digits_only(a), ()):
                add(cid, "BANK_ACCOUNT", f"Bank account ending {a[-4:]} matches client")
        return out

    def _name_matches(self, text: str, cap: float | None = None, where: str = "") -> dict[int, ClientMatch]:
        canon = " " + canonical_name(text) + " "
        found: list[tuple[str, int, str]] = []
        for cn, cid, method in self.ix.names:
            if f" {cn} " in canon:
                found.append((cn, cid, method))
        # drop a name contained in a longer matched name of a DIFFERENT client ("Shree Ent" vs "Shree Ent Pvt Ltd")
        keep = [f for f in found if not any(o[1] != f[1] and len(o[0]) > len(f[0]) and f" {f[0]} " in f" {o[0]} " for o in found)]
        out: dict[int, ClientMatch] = {}
        for cn, cid, method in keep:
            sc = SCORES[method] if cap is None else min(SCORES[method], cap)
            if cid not in out or sc > out[cid].score:
                ev = f"{method.replace('_', ' ').title()} '{cn.title()}' found{where}"
                out[cid] = ClientMatch(cid, self.ix.name_of(cid), sc, method if cap is None else "NAME_OUTSIDE_HEADER",
                                       self.ix.is_verified(cid), [ev])
        return out

    def _fuzzy(self, text: str) -> list[ClientMatch]:
        try:
            from rapidfuzz import fuzz
        except ImportError:
            return []
        cand = core_name(text)
        if len(cand) < MIN_NAME_LEN:
            return []
        res = []
        seen = set()
        for cn, cid, method in self.ix.names:
            if cid in seen:
                continue
            core = core_name(cn)
            if len(core) < MIN_NAME_LEN:
                continue
            r = fuzz.token_set_ratio(core, cand) if len(cand) < 200 else fuzz.partial_ratio(core, cand)
            if r >= 88:
                seen.add(cid)
                res.append(ClientMatch(cid, self.ix.name_of(cid), round(SCORES["FUZZY"] * r / 100, 1), "FUZZY",
                                       self.ix.is_verified(cid), [f"Fuzzy name similarity {r:.0f}% with '{cn.title()}'"]))
        return res

    @staticmethod
    def _merge(*dicts: dict[int, ClientMatch]) -> dict[int, ClientMatch]:
        out: dict[int, ClientMatch] = {}
        for d in dicts:
            for cid, m in d.items():
                if cid not in out:
                    out[cid] = ClientMatch(m.client_id, m.client_name, m.score, m.method, m.verified, list(m.evidence))
                else:
                    o = out[cid]
                    o.evidence += m.evidence
                    if m.score > o.score:
                        o.score, o.method = m.score, m.method
                    else:
                        o.score = min(100, o.score + 5)  # independent corroboration
        return out

    def _address_boost(self, matches: dict[int, ClientMatch], text: str) -> None:
        canon = canonical_name(text)
        for cid, m in matches.items():
            for a in self.ix.addresses.get(cid, []):
                if len(a) > 12 and a in canon:
                    m.score = min(100, m.score + 5)
                    m.evidence.append("Registered address found")
                    break

    # ---- public API ------------------------------------------------------
    def match_party(self, party) -> list[ClientMatch]:
        ids = self._id_matches(gstins=party.gstins)
        names = self._name_matches(party.name + "\n" + party.section_text[:300], where=f" in {party.role} details")
        merged = self._merge(ids, names)
        self._address_boost(merged, party.section_text)
        if not merged and party.name:
            for m in self._fuzzy(party.name):
                merged[m.client_id] = m
        for m in merged.values():
            m.evidence = [f"[{party.role}/{party.basis}] {e}" for e in m.evidence]
        return sorted(merged.values(), key=lambda m: m.score, reverse=True)

    def match_document(self, text: str, info, identity: str = "subject") -> list[ClientMatch]:
        """Non-invoice documents. Identifiers/names are read from the document header region, because
        documents like GSTR-2A or ledgers list many other parties further down."""
        head = text[: self.header_chars]
        from utils.validation_utils import find_gstins, find_pans, find_tans
        if identity == "account":
            ids = self._id_matches(accounts=info.account_numbers,
                                   gstins=[g for g, _ in find_gstins(head)], pans=[p for p, _ in find_pans(head)])
        elif identity == "subject":
            ids = self._id_matches(gstins=[g for g, _ in find_gstins(head)], pans=[p for p, _ in find_pans(head)],
                                   tans=[t for t, _ in find_tans(head)])
        else:  # header_name: identifiers in header still count
            ids = self._id_matches(gstins=[g for g, _ in find_gstins(head)], pans=[p for p, _ in find_pans(head)])
        if identity == "account":
            # bank statements belong to the main account holder: joint holders / nominees never decide the client
            holder = getattr(info, "account_holder", "") or ""
            if holder:
                names_head = self._name_matches(holder, where=" as main account holder")
            else:
                clean = "\n".join(ln for ln in head[:1500].splitlines()
                                  if not re.search(r"(?i)joint\s*holder|second\s*holder|nominee", ln))
                names_head = self._name_matches(clean, where=" in document header")
            ids_merged = self._merge(ids, names_head)
            self._address_boost(ids_merged, head)
            return sorted(ids_merged.values(), key=lambda m: m.score, reverse=True)
        names_head = self._name_matches(head[:1500], where=" in document header")
        names_rest = self._name_matches(text[1500:20000], cap=60, where=" in document body")
        merged = self._merge(ids, names_head, {k: v for k, v in names_rest.items() if k not in names_head})
        self._address_boost(merged, head)
        if not merged:
            for m in self._fuzzy(head[:600]):
                merged[m.client_id] = m
        return sorted(merged.values(), key=lambda m: m.score, reverse=True)


def decide_single(matches: list[ClientMatch], threshold: float, require_verified: bool = True):
    """Return (client_match | None, error_code, reason, auto_ok)."""
    if not matches:
        return None, "E001", "No client identifier or name found", False
    strong = [m for m in matches if m.score >= threshold and m.strong]
    if len(strong) > 1:
        return None, "E004", "Several clients match: " + ", ".join(m.client_name for m in strong[:4]), False
    top = matches[0]
    if len(matches) > 1 and matches[1].score >= top.score - 5 and not strong:
        return top, "E004", "Several clients match with similar scores", False
    if not strong:
        return top, "E017", f"Best match {top.client_name} scored {top.score:.0f} via {top.method} (below threshold or weak evidence)", False
    m = strong[0]
    if require_verified and not m.verified:
        return m, "E017", f"Client {m.client_name} is not verified in the Client Master", False
    return m, "", "", True
