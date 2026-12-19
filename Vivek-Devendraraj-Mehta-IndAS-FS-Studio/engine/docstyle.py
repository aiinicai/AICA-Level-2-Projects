"""Per-company document settings that live in the input pack (so they are versioned, compared, rolled forward and
saved in layout templates): wording (Doc_Text), look (Doc_Style) and the report set (Report_Set)."""
import re

import pandas as pd

from .utils import clean_str, long_date, num


def slug(s):
    return re.sub(r"[^a-z0-9]+", "_", str(s).lower()).strip("_")


def doc_ctx(R):
    """Placeholders for document wording: the statement values (R.ctx) plus every Company field by its name in lower case with
    underscores ({registered_office}, {auditor_udin} ...), plus long-form dates and the unit in lower case."""
    ctx = dict(R.ctx or {})
    for k, v in (R.company or {}).items():
        ctx.setdefault(slug(k), clean_str(v))
        if "date" in k.lower():
            ctx.setdefault(slug(k) + "_long", long_date(v))
    ctx.setdefault("unit_lower", str(R.unit or "").lower())
    ctx.setdefault("currency", R.currency or "")
    return ctx


def _kv(pack, sheet):
    df = pack.get(sheet)
    if df is None or not len(df):
        return {}
    return {clean_str(k): v for k, v in zip(df.iloc[:, 0], df.iloc[:, 1]) if clean_str(k)}


def texts(pack, cfg):
    """Fixed wording: defaults from config/doc_texts.json, then this company's changes."""
    base = {k: v for k, v in cfg["doc_texts"].items() if not k.startswith("_")}
    for k, v in _kv(pack, "Doc_Text").items():
        if not k.startswith("lbl:") and str(v).strip():
            base[k] = str(v)
    return base


def label_overrides(pack):
    """Your wording for table labels: Doc_Text keys 'lbl:<standard text>'."""
    return {k[4:]: str(v) for k, v in _kv(pack, "Doc_Text").items() if k.startswith("lbl:") and str(v).strip()}


def set_text(pack, key, value):
    """Returns the new Doc_Text sheet (value '' = back to standard)."""
    df = pack.get("Doc_Text", pd.DataFrame(columns=["Key", "Text"])).copy()
    df = df[df["Key"] != key]
    if str(value).strip():
        df = pd.concat([df, pd.DataFrame([{"Key": key, "Text": value}])], ignore_index=True)
    return df.reset_index(drop=True)


def style(pack, cfg):
    th = cfg["doc_themes"]
    over = _kv(pack, "Doc_Style")
    name = clean_str(over.get("theme")) or th["default"]
    s = dict(th["themes"].get(name, th["themes"][th["default"]]))
    for k, v in over.items():
        if k == "theme" or k not in th["settings"]:
            continue
        kind = th["settings"][k]["type"]
        if kind == "number":
            v = num(v) or s.get(k)
        elif kind == "switch":
            v = str(v).strip().lower() in ("yes", "true", "1", "on")
        if v not in ("", None):
            s[k] = v
    s["theme"] = name
    return s


def set_style(pack, values):
    """values: {key: value}; theme change clears individual settings (they belong to the old theme)."""
    df = pack.get("Doc_Style", pd.DataFrame(columns=["Key", "Value"])).copy()
    if "theme" in values:
        df = df.iloc[0:0]
    for k, v in values.items():
        df = df[df["Key"] != k]
        df = pd.concat([df, pd.DataFrame([{"Key": k, "Value": "Yes" if v is True else ("No" if v is False else v)}])], ignore_index=True)
    return df.reset_index(drop=True)


def report_set(pack, cfg):
    """The company's report set (rows the company does not have yet come from config, in their default place)."""
    rs = cfg["report_set"]
    defaults = pd.DataFrame(rs["rows"])
    defaults["Order"] = range(1, len(defaults) + 1)
    have = pack.get("Report_Set")
    if have is None or not len(have):
        df = defaults
    else:
        df = have.copy()
        missing = defaults[~defaults["Key"].isin(df["Key"])]
        df = pd.concat([df, missing], ignore_index=True)
    for c in ("Include", "Source", "Numbering", "Style", "In index"):
        df[c] = df[c].map(clean_str)
    for c in ("Pages", "Start", "Order"):
        df[c] = df[c].map(num)
    df["Attachment"] = df.get("Attachment", "").map(clean_str) if "Attachment" in df else ""
    return df.sort_values("Order", kind="stable").reset_index(drop=True)


def roman(n, upper=False):
    vals = [(1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"),
            (4, "iv"), (1, "i")]
    out, n = "", int(n)
    for v, s in vals:
        while n >= v:
            out, n = out + s, n - v
    return out.upper() if upper else out


def page_label(n, sty):
    return roman(n, sty == "I") if sty in ("i", "I") else str(n)
