"""Custom mapping rules. Which fields can be tested, which operators exist, their labels and the list separator all come from
config/mapping_rules.json - the code only knows how to evaluate a condition. A rule = conditions (all must hold) -> one master row.

Rule record (stored per PC, scope 'all' or one company):
  {"id", "name", "enabled", "priority", "scope": "all" | "company", "company_id", "match": "all",
   "conditions": [{"field", "op", "value", "value2"}], "target": Map ID, "notes"}
"""
import re
import uuid
from collections import Counter
from os.path import commonprefix

import pandas as pd

from .utils import clean_str, num


def spec(cfg):
    return cfg["mapping_rules"]


def _items(v, sep):
    return [x.strip().lower() for x in str(v or "").split(sep) if x.strip()]


def _code_num(code):
    c = str(code).strip().lstrip("0") or "0"
    return int(c) if c.isdigit() else None


# ---- the logic of each operator (kept in code; which ones are offered, and their labels, come from config) ----
def _between(x, a, b, kind):
    """Amounts: numeric. Codes: 'from' is filled with 0s and 'to' with 9s to the code's length, so 1000-1999 also covers
    1000000-1999999 and 0072-0072999999 covers every code starting 0072 (leading zeros kept)."""
    if kind == "amount":
        return num(a) <= num(x) <= num(b)
    x, a, b = str(x).strip(), str(a).strip(), str(b).strip()
    if x.isdigit() and a.isdigit() and b.isdigit():
        def inside(x, a, b):
            n = len(x)
            return len(a) <= n and len(b) <= n and a.ljust(n, "0") <= x <= b.ljust(n, "9")
        # SAP reports show 10-digit codes with leading zeros (0011000000) while rules are often written as 11000000
        return inside(x, a, b) or inside(x.lstrip("0"), a.lstrip("0"), b.lstrip("0"))
    return a.lower() <= x.lower() <= b.lower()


def _starts(x, c, kind, sep):
    x = str(x).strip().lower()
    xs = x.lstrip("0") if kind == "code" and x.isdigit() else x
    return any(x.startswith(i) or xs.startswith(i.lstrip("0") if kind == "code" and i.isdigit() else i) for i in _items(c.get("value"), sep))


OPS = {
    "between": lambda x, c, kind, sep: _between(x, c.get("value"), c.get("value2"), kind),
    "starts_with": _starts,
    "ends_with": lambda x, c, kind, sep: any(str(x).strip().lower().endswith(i) for i in _items(c.get("value"), sep)),
    "equals": lambda x, c, kind, sep: str(x).strip().lower() in _items(c.get("value"), sep) or (
        kind == "code" and str(x).strip().lstrip("0") in [i.lstrip("0") for i in _items(c.get("value"), sep)]),
    "contains_any": lambda x, c, kind, sep: any(i in str(x).lower() for i in _items(c.get("value"), sep)),
    "contains_all": lambda x, c, kind, sep: all(i in str(x).lower() for i in _items(c.get("value"), sep)),
    "contains_word": lambda x, c, kind, sep: any(re.search(rf"(?<![a-z0-9]){re.escape(i)}(?![a-z0-9])", str(x).lower())
                                                 for i in _items(c.get("value"), sep)),
    "not_contains": lambda x, c, kind, sep: not any(i in str(x).lower() for i in _items(c.get("value"), sep)),
    "is_debit": lambda x, c, kind, sep: num(x) > 0,
    "is_credit": lambda x, c, kind, sep: num(x) < 0,
    "greater": lambda x, c, kind, sep: num(x) > num(c.get("value")),
    "less": lambda x, c, kind, sep: num(x) < num(c.get("value")),
}


def condition_ok(cond, row, cfg):
    sp = spec(cfg)
    f = sp["fields"].get(cond.get("field"))
    op = cond.get("op")
    if not f or op not in OPS or op not in sp["operators"] or f["kind"] not in sp["operators"][op]["kinds"]:
        return False
    return bool(OPS[op](row.get(f["column"], ""), cond, f["kind"], sp.get("list_separator", "|")))


def rule_ok(rule, row, cfg):
    conds = [c for c in rule.get("conditions", []) if c.get("field") and c.get("op")]
    if not conds:
        return False
    hits = [condition_ok(c, row, cfg) for c in conds]
    return any(hits) if rule.get("match") == "any" else all(hits)


def describe(rule, cfg, labels=None):
    """IF GL name contains any of 'gratuity | leave' AND ... THEN Provision for employee benefits"""
    sp = spec(cfg)
    parts = []
    for c in rule.get("conditions", []):
        op = sp["operators"].get(c.get("op"), {})
        v = "" if op.get("values", 1) == 0 else (f" {c.get('value', '')} and {c.get('value2', '')}" if op.get("values") == 2 else f" '{c.get('value', '')}'")
        parts.append(f"{c.get('field', '?')} {op.get('label', c.get('op', '?'))}{v}")
    joiner = " OR " if rule.get("match") == "any" else " AND "
    tgt = (labels or {}).get(rule.get("target"), rule.get("target", ""))
    return f"IF {joiner.join(parts) or '(no condition)'} THEN {tgt}"


def upgrade(rules, cfg):
    """Rules saved by version 4 (Type / From / To / Pattern) become condition rules - nothing is lost."""
    sp = spec(cfg)
    out = []
    for i, r in enumerate(rules or []):
        if "conditions" in r:
            out.append(r)
            continue
        lt = sp.get("legacy_types", {}).get(r.get("Type", ""))
        if not lt:
            continue
        cond = {"field": lt["field"], "op": lt["op"], "value": r.get("From") if lt["op"] == "between" else r.get("Pattern", ""),
                "value2": r.get("To") if lt["op"] == "between" else ""}
        out.append({"id": uuid.uuid4().hex[:8], "name": f"{r.get('Type')} rule {i + 1}", "enabled": True, "priority": num(r.get("Priority")) or i + 1,
                    "scope": "all", "company_id": None, "match": "all", "conditions": [cond], "target": clean_str(r.get("Map ID", "")), "notes": ""})
    return out


def applicable(rules, cid):
    """Enabled rules for this company, lowest priority number first."""
    rs = [r for r in rules if r.get("enabled", True) and (r.get("scope", "all") == "all" or r.get("company_id") == cid)]
    return sorted(rs, key=lambda r: (num(r.get("priority")) or 9999))


def first_match(rules, row, cfg):
    for r in rules:
        if rule_ok(r, row, cfg):
            return r
    return None


def test_rules(rules, tb, cfg, valid_ids=None):
    """Which GLs each rule matches, and GLs matched by rules that point to different rows (conflicts - the first one wins)."""
    hits, per_gl = [], {}
    for _, row in tb.iterrows():
        r = row.to_dict()
        for rule in rules:
            if rule_ok(rule, r, cfg):
                hits.append({"Rule": rule.get("name", ""), "GL Code": r["GL Code"], "GL Name": r.get("GL Name", ""), "Target": rule.get("target", "")})
                per_gl.setdefault(r["GL Code"], []).append(rule)
    conflicts = [{"GL Code": g, "Rules": " → ".join(x.get("name", "") for x in rs), "Wins": rs[0].get("name", "")}
                 for g, rs in per_gl.items() if len({x.get("target") for x in rs}) > 1]
    bad = [r.get("name", "") for r in rules if valid_ids is not None and r.get("target") not in valid_ids]
    return (pd.DataFrame(hits, columns=["Rule", "GL Code", "GL Name", "Target"]),
            pd.DataFrame(conflicts, columns=["GL Code", "Rules", "Wins"]), bad)


def suggest_rule(rows, target, cfg):
    """A starting rule from GLs the user already mapped to the same row: their common code prefix, else the code range,
    plus words their names share. rows = list of dicts with GL Code / GL Name."""
    sp = spec(cfg)
    s2 = sp.get("suggest_from_selection", {})
    codes = [clean_str(r["GL Code"]) for r in rows]
    conds = []
    pre = commonprefix(codes)
    if len(rows) > 1 and len(pre) >= int(s2.get("min_prefix", 2)):
        conds.append({"field": _field_of(sp, "GL Code"), "op": "starts_with", "value": pre, "value2": ""})
    elif len(rows) > 1 and all(_code_num(c) is not None for c in codes):
        conds.append({"field": _field_of(sp, "GL Code"), "op": "between", "value": min(codes, key=_code_num), "value2": max(codes, key=_code_num)})
    stop = set(s2.get("stop_words", []))
    words = Counter()
    for r in rows:
        words.update({w for w in re.findall(r"[a-z][a-z/&.]+", str(r.get("GL Name", "")).lower()) if len(w) >= int(s2.get("min_word_length", 4)) and w not in stop})
    common = [w for w, n in words.most_common() if n == len(rows)][:3]
    if common and not conds:
        conds.append({"field": _field_of(sp, "GL Name"), "op": "contains_all", "value": sp.get("list_separator", "|").join(common), "value2": ""})
    elif not conds and len(rows) == 1:
        conds.append({"field": _field_of(sp, "GL Code"), "op": "equals", "value": codes[0], "value2": ""})
    return {"id": uuid.uuid4().hex[:8], "name": "", "enabled": True, "priority": 100, "scope": "company", "company_id": None, "match": "all",
            "conditions": conds, "target": target, "notes": ""}


def _field_of(sp, column):
    return next((k for k, v in sp["fields"].items() if v["column"] == column), column)
