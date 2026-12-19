"""Mapping engine on the Universal FS Master.
The order in which sources are tried, which are switched on, their labels and the matching thresholds come from
settings ("mapping"); custom rules come from engine/rules.py. Returns one Map ID (master row) per GL plus source, confidence
and - for a rule - the rule's name."""
import re

import pandas as pd
from rapidfuzz import fuzz, process

from . import rules as rule_engine
from .utils import clean_str


def _match_len(keywords, name):
    best = 0
    for k in str(keywords).split("|"):
        k = k.strip().lower()
        if k and re.search(r"(?<![a-z0-9])" + re.escape(k), name):
            best = max(best, len(k))
    return best


def source_labels(cfg):
    return cfg["settings"]["mapping"]["source_labels"]


class Mapper:
    def __init__(self, cfg):
        self.cfg = cfg
        self.ms = cfg["settings"]["mapping"]
        self.dep_words = re.compile(self.ms["accumulated_depreciation_pattern"], re.I)
        self.leaves = cfg["master"]["leaves"]
        self.by_id = {x["id"]: x for x in self.leaves}
        self.by_fields = {(x["line_code"], x["row"], x["detail"]): x["id"] for x in self.leaves}
        self.twin = {}
        for x in self.leaves:
            if x["detail"] == "Gross":
                d = next((y for y in self.leaves if y["note_id"] == x["note_id"] and y["row"] == x["row"] and y["detail"] == "Accumulated depreciation"), None)
                if d:
                    self.twin[x["id"]] = d["id"]

    def id_for(self, row):
        mid = clean_str(row.get("Map ID", ""))
        if mid in self.by_id:
            return mid
        return self.by_fields.get((clean_str(row.get("Line Code", "")), clean_str(row.get("Sub-head", "")), clean_str(row.get("Detail", ""))), "")

    def keyword(self, name, side=None):
        """side: 'BS' or 'PL' limits the search to that statement (the ledger's group says which)."""
        low = name.lower()
        dep = bool(self.dep_words.search(low))
        idx = self._kw_index(dep, side)
        best, best_rank, hit = 0, 10 ** 9, ""
        rx, owners = idx
        if rx is None:
            return "", 0
        for i in range(len(low)):
            m = rx.match(low, i)
            if not m:
                continue
            k = m.group(1)
            L, rank, lid = owners[k]
            if L > best:  # equal length: the word that comes first in the name wins ("FD - HDFC Bank" is a deposit, not a bank account)
                best, best_rank, hit = L, rank, lid
        if dep and hit in self.twin:
            hit = self.twin[hit]
        return hit, best

    def _kw_index(self, dep, side=None):
        """One compiled pattern of every keyword (longest first) -> the earliest master row that owns it. Same result as testing
        each row in turn, a hundred times faster on large trial balances."""
        cache = self.__dict__.setdefault("_kw_cache", {})
        key = (dep, side)
        if key in cache:
            return cache[key]
        owners = {}
        for rank, x in enumerate(self.leaves):
            if x["detail"] == "Accumulated depreciation" or (dep and x["id"] not in self.twin):
                continue
            if side and not str(x["line_code"]).startswith(side):
                continue
            for k in str(x["keywords"]).split("|"):
                k = k.strip().lower()
                if k and k not in owners:
                    owners[k] = (len(k), rank, x["id"])
        if not owners:
            cache[key] = (None, {})
            return cache[key]
        alts = "|".join(re.escape(k) for k in sorted(owners, key=len, reverse=True))
        cache[key] = (re.compile(r"(?<![a-z0-9])(" + alts + ")"), owners)
        return cache[key]

    def side_of(self, group):
        """'PL' / 'BS' when the ledger's group fixes the statement, else None."""
        gg = self.ms.get("group_guide", {})
        g = clean_str(group).lower()
        if g in {x.lower() for x in gg.get("pl_groups", [])}:
            return "PL"
        if g in {x.lower() for x in gg.get("bs_groups", [])}:
            return "BS"
        for w, side in gg.get("side_markers", {}).items():
            if w in g:
                return side
        return None

    def similar(self, name, cutoff=None):
        """Fuzzy match of the GL name against each row's typical GL names (handles spelling variants and abbreviations)."""
        if not name:
            return ""
        if not hasattr(self, "_examples"):
            self._examples = {}
            for x in self.leaves:
                if x["detail"] == "Accumulated depreciation":
                    continue
                for e in [x["row"]] + [s.strip() for s in str(x.get("examples", "")).replace(";", ",").split(",") if s.strip()]:
                    self._examples.setdefault(e.lower(), x["id"])
        cutoff = self.ms.get("similar_name_cutoff", 86) if cutoff is None else cutoff
        hit = process.extractOne(name.lower(), list(self._examples), scorer=fuzz.token_set_ratio, score_cutoff=cutoff)
        return self._examples[hit[0]] if hit else ""

    def suggest(self, tb, saved=None, template=None, rules=None):
        """rules: already filtered to this company (rules.applicable)."""
        saved_map = {str(r["GL Code"]): self.id_for(r) for _, r in (saved if saved is not None else pd.DataFrame()).iterrows()}
        tmpl_map = {str(r["GL Code"]): self.id_for(r) for _, r in (template if template is not None else pd.DataFrame()).iterrows()}
        rules = [r for r in (rules or []) if r.get("target") in self.by_id]
        conf = self.ms.get("source_confidence", {})
        on = self.ms.get("source_enabled", {})
        medium = self.ms.get("keyword_medium_score", 8)

        def try_source(src, code, name, row):
            if src == "Saved" and saved_map.get(code):
                return saved_map[code], ""
            if src == "Template" and tmpl_map.get(code):
                return tmpl_map[code], ""
            if src == "Rule" and rules:
                hit = rule_engine.first_match(rules, row, self.cfg)
                if hit:
                    tgt = hit["target"]
                    if self.dep_words.search(name.lower()) and tgt in self.twin:
                        tgt = self.twin[tgt]  # an accumulated depreciation GL goes to the depreciation twin of the asset row
                    return tgt, hit.get("name", "")
            grp = clean_str(row.get("ERP Group", ""))
            side = self.side_of(grp)
            if src == "Party group" and grp:
                tgt = self.ms.get("group_guide", {}).get("party_groups", {}).get(grp.lower())
                if isinstance(tgt, dict):
                    tgt = tgt.get("debit" if float(row.get("CY Closing", 0) or row.get("PY Closing", 0) or 0) >= 0 else "credit")
                if tgt in self.by_id:
                    return tgt, ""
            if src == "Keyword":
                k, score = self.keyword(name, side)
                if k:
                    return k, "Medium" if score >= medium else "Low"
            if src == "ERP group" and grp:
                k, _ = self.keyword(grp, side)
                if k:
                    return k, ""
            if src == "Similar name":
                k = self.similar(name)
                if k and (not side or str(self.by_id[k]["line_code"]).startswith(side)):
                    return k, ""
            return None
        out = []
        for _, t in tb.iterrows():
            row = t.to_dict()
            code, name = str(t["GL Code"]), clean_str(t["GL Name"])
            mid = src = cf = rule = ""
            for s in self.ms.get("source_order", []):
                if not on.get(s, True):
                    continue
                res = try_source(s, code, name, row)
                if res:
                    mid, src = res[0], s
                    rule = res[1] if s == "Rule" else ""
                    cf = res[1] if s == "Keyword" else conf.get(s, "Low")
                    break
            out.append({"GL Code": code, "GL Name": name, "CY Closing": t.get("CY Closing", 0.0), "PY Closing": t.get("PY Closing", 0.0),
                        "Map ID": mid, "Source": src, "Confidence": cf, "Rule": rule})
        return pd.DataFrame(out, columns=["GL Code", "GL Name", "CY Closing", "PY Closing", "Map ID", "Source", "Confidence", "Rule"])

    def to_mapping(self, df, caption_overrides=None):
        """Converts GL -> Map ID into the engine's Mapping sheet (ordered by master order so notes print in master order)."""
        caption_overrides = caption_overrides or {}
        order = {x["id"]: i for i, x in enumerate(self.leaves)}
        rows = []
        for _, r in df.iterrows():
            lf = self.by_id.get(clean_str(r["Map ID"]))
            src = clean_str(r.get("Source", "")) if "Source" in df.columns else ""
            if lf:
                rows.append({"GL Code": r["GL Code"], "Map ID": lf["id"], "Line Code": lf["line_code"],
                             "Sub-head": caption_overrides.get(lf["id"], lf["row"]), "Detail": lf["detail"], "Source": src, "_o": order[lf["id"]]})
            else:
                rows.append({"GL Code": r["GL Code"], "Map ID": "", "Line Code": "", "Sub-head": "", "Detail": "", "Source": "", "_o": 10 ** 6})
        return pd.DataFrame(rows).sort_values("_o", kind="stable").drop(columns="_o").reset_index(drop=True)
