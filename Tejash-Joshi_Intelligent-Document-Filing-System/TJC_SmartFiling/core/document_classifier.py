"""Rule-based document classification. Rules live in config/document_rules.json."""
from __future__ import annotations

import re
from dataclasses import dataclass, field

from database.database_manager import load_rules


@dataclass
class Classification:
    category: str | None
    label: str
    group: str
    score: float
    confidence: float           # 0..1
    evidence: list[str] = field(default_factory=list)
    runner_up: str | None = None
    runner_up_score: float = 0.0
    rule: dict | None = None
    ambiguous: bool = False


class DocumentClassifier:
    def __init__(self, rules: dict | None = None):
        self.rules = rules or load_rules("document_rules.json")
        d = self.rules.get("defaults", {})
        self.min_score = d.get("min_score", 6)
        self.margin = d.get("margin", 2)
        self.header_chars = d.get("header_chars", 700)
        self.header_boost = d.get("header_boost", 1.5)
        self.categories = self.rules["categories"]
        self._compiled = []
        for c in self.categories:
            kws = [(k.lower(), float(w), re.compile(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])"))
                   for k, w in c.get("keywords", [])]
            negs = [(k.lower(), float(w), re.compile(r"(?<![a-z0-9])" + re.escape(k.lower()) + r"(?![a-z0-9])"))
                    for k, w in c.get("negative", [])]
            pats = [(p, float(w), re.compile(p, re.I)) for p, w in c.get("patterns", [])]
            self._compiled.append((c, kws, negs, pats))

    def by_id(self, cat_id: str) -> dict | None:
        for c in self.categories:
            if c["id"] == cat_id:
                return c
        return None

    def labels(self) -> dict[str, str]:
        return {c["id"]: c["label"] for c in self.categories}

    def classify(self, text: str, filename: str = "", learned: list[tuple[str, str]] | None = None) -> Classification:
        low = re.sub(r"[ \t]+", " ", text.lower())
        head = low[: self.header_chars]
        scored = []
        for c, kws, negs, pats in self._compiled:
            score = 0.0
            ev = []
            for k, w, rx in kws:
                if rx.search(low):
                    s = w * (self.header_boost if (w > 0 and rx.search(head)) else 1.0)
                    score += s
                    ev.append(f"'{k}'({s:+.1f})")
            for p, w, rx in pats:
                if rx.search(text):
                    score += w
                    ev.append(f"/{p}/({w:+.1f})")
            for k, w, rx in negs:
                if rx.search(low):
                    score -= w
                    ev.append(f"not '{k}'(-{w:.1f})")
            scored.append((score, c, ev))
        # learned phrases (user-verified corrections) add a strong signal
        for phrase, cat_id in learned or []:
            if phrase and phrase.lower() in low:
                for i, (s, c, ev) in enumerate(scored):
                    if c["id"] == cat_id:
                        scored[i] = (s + 8, c, ev + [f"learned phrase '{phrase}'(+8)"])
        scored.sort(key=lambda t: t[0], reverse=True)
        best_s, best_c, best_ev = scored[0]
        second_s, second_c = (scored[1][0], scored[1][1]) if len(scored) > 1 else (0.0, None)
        need = best_c.get("min_score", self.min_score)
        if best_s < need:
            return Classification(None, "Unknown", "", best_s, 0.0, [f"best guess {best_c['label']} {best_s:.1f} < {need}"] + best_ev,
                                  best_c["id"], best_s, None)
        ambiguous = (best_s - second_s) < self.margin
        conf = max(0.0, min(1.0, (best_s - need) / max(need, 1) * 0.5 + 0.5)) * (0.6 if ambiguous else 1.0)
        return Classification(best_c["id"], best_c["label"], best_c["group"], best_s, round(conf, 2), best_ev,
                              second_c["id"] if second_c else None, second_s, best_c, ambiguous)
