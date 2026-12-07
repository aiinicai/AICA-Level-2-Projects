"""Maps extracted parties / bank narrations to existing Tally ledgers. Learns from corrections."""
from .utils import name_similarity, norm_name

PARTY_GROUPS = ("sundry creditors", "sundry debtors")
AUTO_SCORE, SUGGEST_SCORE = 0.93, 0.62


class Mapper:
    def __init__(self, db, settings):
        self.db, self.s = db, settings
        self.refresh()

    def refresh(self):
        self.ledgers = self.db.ledgers()
        self.by_name = {l["name"].lower(): l["name"] for l in self.ledgers}
        self.by_gstin = {}
        for l in self.ledgers:
            if l["gstin"]:
                self.by_gstin.setdefault(l["gstin"].upper(), l["name"])

    def exists(self, name):
        return bool(name) and name.lower() in self.by_name

    def canonical(self, name):
        return self.by_name.get((name or "").lower(), name)

    def suggest(self, name, gstin="", groups=PARTY_GROUPS, top=5):
        """-> list of (ledger, score)."""
        out = []
        for l in self.ledgers:
            if groups and l["parent"].lower() not in groups and not any(g in l["parent"].lower() for g in groups):
                continue
            sc = max(name_similarity(name, l["name"]), name_similarity(name, l["alias"]) if l["alias"] else 0)
            if sc >= SUGGEST_SCORE:
                out.append((l["name"], round(sc, 3)))
        return sorted(out, key=lambda x: -x[1])[:top]

    def match_party(self, name, gstin=""):
        """-> (ledger or '', score, how)"""
        g = (gstin or "").upper()
        if g and g in self.by_gstin:
            return self.by_gstin[g], 1.0, "GSTIN"
        key = g or norm_name(name)
        m = self.db.get_mapping("party", key)
        if m:
            return m, 1.0, "learned"
        if name and self.exists(name):
            return self.canonical(name), 1.0, "exact"
        sug = self.suggest(name)
        if sug and sug[0][1] >= AUTO_SCORE:
            return sug[0][0], sug[0][1], "fuzzy"
        return "", (sug[0][1] if sug else 0.0), "none"

    def learn_party(self, name, gstin, ledger):
        self.db.set_mapping("party", (gstin or "").upper() or norm_name(name), ledger)

    def purchase_ledger_for(self, inv):
        g = (inv.get("supplier_gstin") or "").upper()
        m = self.db.get_mapping("purchase", g or norm_name(inv.get("supplier_name")))
        return m or self.s.get("purchase_ledger") or "Purchases"

    def learn_purchase(self, inv, ledger):
        self.db.set_mapping("purchase", (inv.get("supplier_gstin") or "").upper() or norm_name(inv.get("supplier_name")), ledger)

    # ---- bank
    def bank_ledger(self, account_no):
        return self.s.get("bank_ledgers", {}).get(account_no) or self.s.get("default_bank_ledger") or ""

    def bank_key(self, t):
        return norm_name(t.get("party") or "") or norm_name(" ".join((t.get("narration") or "").split()[:3]))

    def suggest_bank_ledger(self, t):
        """-> (ledger, how)"""
        kind, narr = t.get("kind"), (t.get("narration") or "").lower()
        key = self.bank_key(t)
        if key:
            m = self.db.get_mapping("bank", key)
            if m:
                return m, "learned"
        for r in self.db.mappings("rule"):
            if r["key"] and r["key"].lower() in narr:
                return r["ledger"], "rule"
        if kind == "CHARGES":
            return self.s.get("bank_charges_ledger", ""), "kind"
        if kind == "INTEREST":
            return self.s.get("interest_ledger", ""), "kind"
        if kind == "CASH":
            return self.s.get("cash_ledger", ""), "kind"
        if t.get("party"):
            sug = self.suggest(t["party"], groups=None)
            if sug and sug[0][1] >= 0.8:
                return sug[0][0], "fuzzy"
        return "", "none"

    def learn_bank(self, t, ledger):
        k = self.bank_key(t)
        if k:
            self.db.set_mapping("bank", k, ledger)
