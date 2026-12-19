"""The {fields} that wording can use, with plain names for people who are not programmers: 'Revenue from operations
(current year)' instead of {pl_rev}. Names come from config/fields.json, the statement layout and the company fields."""
import difflib
import json
import re
from pathlib import Path

from .utils import clean_str

FIELD = re.compile(r"\{([a-z0-9_]+)\}")
_CFG = json.loads((Path(__file__).resolve().parent.parent / "config" / "fields.json").read_text(encoding="utf-8"))


def _line_labels(cfg):
    out = {}
    for st in cfg["layout"]["statements"].values():
        for it in st["items"]:
            if it.get("code"):
                out[it["code"].lower()] = re.sub(r"\s*\(.*?\)\s*$", "", it["label"]).replace("{fy_end_long}", "").strip(" -:")
    for sec in cfg["cashflow"]["sections"]:
        for r in sec.get("rows", []):
            if r.get("code"):
                out[r["code"].lower()] = r["label"]
    return out


def catalogue(cfg, ctx):
    """[{key, label, group, value}] for every field available now, in group order."""
    fixed, lines = _CFG["fixed"], _line_labels(cfg)
    groups = _CFG["groups"]
    out = []
    for k, v in sorted(ctx.items()):
        if k in fixed:
            label, group = fixed[k]
        else:
            base, absv = (k[4:], True) if k.startswith("abs_") else (k, False)
            yr = "previous year" if base.endswith("_py") else "current year"
            code = base[:-3] if base.endswith("_py") else base
            group = next((g for p, g in _CFG["prefix_groups"].items() if code.startswith(p)), None)
            if group is None:
                group = "Company" if not any(ch.isdigit() for ch in str(v)) else "Other"
                label = code.replace("_", " ").capitalize()
            else:
                name = lines.get(code, code.replace("_", " ").capitalize())
                label = f"{name} ({yr}{', ' + _CFG['abs_word'] if absv else ''})"
        out.append({"key": k, "label": label, "group": group, "value": clean_str(v)})
    out.sort(key=lambda f: (groups.index(f["group"]) if f["group"] in groups else 99, f["label"].lower(), f["key"] not in fixed))
    seen, uniq = set(), []
    for f in out:  # the same thing under two names (e.g. registered office): list it once
        if (f["label"], f["value"]) not in seen:
            seen.add((f["label"], f["value"]))
            uniq.append(f)
    return uniq


def label_map(cfg, ctx):
    return {f["key"]: f["label"] for f in catalogue(cfg, ctx)}


def unknown(text, ctx):
    """Fields in the text that do not exist, each with the closest real one (for a typing mistake)."""
    bad = []
    for k in FIELD.findall(str(text or "")):
        if k not in ctx:
            m = difflib.get_close_matches(k, list(ctx), n=1, cutoff=0.6)
            bad.append((k, m[0] if m else ""))
    return bad
