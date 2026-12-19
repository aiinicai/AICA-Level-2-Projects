"""What changed: between two copies of an input sheet (for the audit trail) and between two versions of a year
(inputs, figures on the statements and notes, texts) for the version comparison."""
import re

import pandas as pd

from .utils import clean_str, fmt

KEY_CANDIDATES = ("GL Code", "Adj No", "Field", "Key", "Map ID", "Form ID", "Line Code", "Name", "Code", "ID", "Question", "Section")


def _key_cols(df):
    for k in KEY_CANDIDATES:
        if k in df.columns:
            return [k]
    return [df.columns[0]] if len(df.columns) else []


NUMERIC = re.compile(r"-?\d[\d,]*(\.\d+)?")


def _label(v):
    if v is None or (isinstance(v, float) and pd.isna(v)) or v is pd.NA:
        return ""
    if isinstance(v, (int, float)) and not isinstance(v, bool):  # 5 and 5.0 are the same value
        return fmt(float(v), 2, blank_zero=False, brackets=False)
    t = clean_str(v)
    if NUMERIC.fullmatch(t):  # a number typed as text in Excel reads the same as the number
        return fmt(float(t.replace(",", "")), 2, blank_zero=False, brackets=False)
    return t


def _keyed(df, keys):
    df = df.reset_index(drop=True).copy()
    if not len(df):
        return df.set_index(pd.Index([], dtype=object, name="_k"))
    if not keys:
        df["_k"] = df.index.astype(str)
    else:
        base = df[keys].map(_label).agg(" · ".join, axis=1)
        df["_k"] = base + df.groupby(base).cumcount().map(lambda n: "" if n == 0 else f" #{n + 1}")
    return df.set_index("_k")


def sheet_changes(old, new, limit=None):
    """List of dicts: Item, Field, Before, After, Kind (Changed / Added / Removed)."""
    old = old if old is not None else pd.DataFrame()
    new = new if new is not None else pd.DataFrame()
    keys = [k for k in _key_cols(new if len(new.columns) else old) if k in old.columns and k in new.columns] or _key_cols(new)
    a, b = _keyed(old, [k for k in keys if k in old.columns]), _keyed(new, keys)
    out = []
    for k in b.index.difference(a.index, sort=False):
        out.append({"Item": k, "Field": "(row)", "Before": "", "After": "added", "Kind": "Added"})
    for k in a.index.difference(b.index, sort=False):
        out.append({"Item": k, "Field": "(row)", "Before": "present", "After": "removed", "Kind": "Removed"})
    cols = [c for c in b.columns if c in a.columns]
    for k in b.index.intersection(a.index, sort=False):
        ra, rb = a.loc[k], b.loc[k]
        if isinstance(ra, pd.DataFrame) or isinstance(rb, pd.DataFrame):
            continue
        for c in cols:
            x, y = _label(ra[c]), _label(rb[c])
            if x != y:
                out.append({"Item": k, "Field": c, "Before": x, "After": y, "Kind": "Changed"})
                if limit and len(out) >= limit:
                    return out
    return out


def _snip(a, b, width=70):
    """Long texts: only the part around the first difference, so the audit trail stays readable."""
    if len(a) <= width * 2 and len(b) <= width * 2:
        return a, b
    i = next((k for k, (x, y) in enumerate(zip(a, b)) if x != y), min(len(a), len(b)))
    j = 0
    while j < min(len(a), len(b)) - i and a[-1 - j] == b[-1 - j]:
        j += 1
    s0 = max(0, i - width // 2)
    ea, eb = max(i, len(a) - j) + width // 2, max(i, len(b) - j) + width // 2
    return (("…" if s0 else "") + a[s0:ea] + ("…" if ea < len(a) else ""), ("…" if s0 else "") + b[s0:eb] + ("…" if eb < len(b) else ""))


def audit_summary(old, new, limit=25):
    """(summary, before text, after text) for one save, short enough to read in the audit trail."""
    ch = sheet_changes(old, new)
    if not ch:
        return "no change", "", ""
    n = {k: sum(1 for c in ch if c["Kind"] == k) for k in ("Changed", "Added", "Removed")}
    summary = ", ".join(f"{v} {k.lower()}" for k, v in n.items() if v)
    show = [dict(c, Before=_snip(c["Before"], c["After"])[0], After=_snip(c["Before"], c["After"])[1]) for c in ch[:limit]]
    more = f"\n… and {len(ch) - limit} more" if len(ch) > limit else ""
    before = "\n".join(f"{c['Item']} · {c['Field']}: {c['Before']}" for c in show if c["Kind"] != "Added") + (more if n["Changed"] else "")
    after = "\n".join(f"{c['Item']} · {c['Field']}: {c['After']}" for c in show if c["Kind"] != "Removed") + (more if n["Changed"] else "")
    return summary, before, after


def compare_packs(a, b, sheets=None):
    """Input differences between two versions, sheet by sheet."""
    rows = []
    for s in sheets or sorted(set(a) | set(b)):
        if s == "Audit_Trail":
            continue
        for c in sheet_changes(a.get(s), b.get(s)):
            rows.append({"Area": s} | c)
    return pd.DataFrame(rows, columns=["Area", "Item", "Field", "Before", "After", "Kind"])


def compare_figures(Ra, Rb, tol=0.0049):
    """Statement lines and note rows (in the presentation unit) whose current- or previous-year figure differs between two builds."""
    def flat(R):
        d = {}
        if not R:
            return d
        for key, st in (R.statements or {}).items():
            for r in st["rows"]:
                if r.get("code"):
                    d[(st.get("sheet") or key, r["label"])] = (r.get("CY") or 0, r.get("PY") or 0)
        for code, ln in (R.lines or {}).items():
            for s in ln.get("subs", []):
                d[(f"Note - {ln['item'].get('label', code)}", s.get("label", ""))] = (s.get("CY") or 0, s.get("PY") or 0)
        return d
    fa, fb = flat(Ra), flat(Rb)
    out = []
    for k in list(dict.fromkeys(list(fa) + list(fb))):
        va, vb = fa.get(k, (0, 0)), fb.get(k, (0, 0))
        for i, yr in enumerate(("Current year", "Previous year")):
            x, y = float(va[i] or 0), float(vb[i] or 0)
            if abs(x - y) > tol:
                out.append({"Where": k[0], "Item": k[1], "Year": yr, "Before": x, "After": y, "Change": round(y - x, 6)})
    return pd.DataFrame(out, columns=["Where", "Item", "Year", "Before", "After", "Change"])
