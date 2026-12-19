"""Reviewer tools: line-by-line variance review against last year, and a consistency check of the wording against the figures."""
import re

from .docstyle import doc_ctx
from .fields import unknown
from .utils import clean_str, fmt, long_date

MONTHS = "January|February|March|April|May|June|July|August|September|October|November|December"
DATE_RE = re.compile(rf"\b(\d{{1,2}})(?:st|nd|rd|th)?\s+({MONTHS}),?\s+(\d{{4}})\b", re.I)
NUM_RE = re.compile(r"(?<![\w.])(\d{1,3}(?:,\d{2,3})+(?:\.\d+)?|\d+\.\d+)(?![\w.])")


# ---------------------------------------------------------------- variance review
def variance_rows(R, pack, cfg):
    """Every Balance Sheet and P&L line: CY, PY, change, %, whether it needs a comment, and the comment saved."""
    vr = cfg["settings"].get("variance_review", {})
    pct, share = float(vr.get("pct", 10)), float(vr.get("min_share", 0.5))
    com = {}
    vc = pack.get("Variance_Comments")
    if vc is not None and len(vc):
        com = {clean_str(a): clean_str(b) for a, b in zip(vc["Line"], vc["Comment"])}
    out = []
    for key, st in R.statements.items():
        rows = [r for r in st["rows"] if r.get("kind") in ("line", "total") and isinstance(r.get("CY"), (int, float))]
        base = max([abs(r.get("CY") or 0) for r in rows if r["kind"] == "total"] or [1.0]) or 1.0  # total assets / total income
        for r in rows:
            cy, py = float(r.get("CY") or 0), float(r.get("PY") or 0)
            ch = cy - py
            p = (ch / abs(py) * 100) if py else (100.0 if cy else 0.0)
            need = r["kind"] == "line" and abs(p) > pct and abs(ch) > base * share / 100 and not R.first_year
            out.append({"Statement": st.get("sheet", key), "Line": r["label"], "Note": r.get("note") or "", "Total": r["kind"] == "total",
                        "CY": cy, "PY": py, "Change": ch, "Change %": round(p, 1) if py else None,
                        "Needs comment": need, "Comment": com.get(r["label"], "")})
    return out


# ---------------------------------------------------------------- consistency
def _texts(pack):
    """(where, text) for every piece of wording the user can edit."""
    out = []
    for sheet, col, title in (("Narratives", "Text", "Title"), ("Board_Report", "Content", "Section"), ("Disclosures", "Text", "Title"), ("Doc_Text", "Text", "Key")):
        df = pack.get(sheet)
        if df is None or not len(df) or col not in df.columns:
            continue
        hid = df["Hidden"].astype(str).str.lower().eq("yes") if "Hidden" in df.columns else None
        for i, r in df.iterrows():
            if hid is not None and hid.loc[i]:
                continue
            t = clean_str(r.get(col))
            if t:
                out.append((f"{sheet.replace('_', ' ')} · {clean_str(r.get(title))}", t))
    return out


def _figures(R):
    vals = set()
    for st in R.statements.values():
        for r in st["rows"]:
            for y in ("CY", "PY"):
                if isinstance(r.get(y), (int, float)):
                    vals.add(round(abs(r[y]), 2))
    for ln in R.lines.values():
        for s in ln.get("subs", []):
            for y in ("CY", "PY"):
                if isinstance(s.get(y), (int, float)):
                    vals.add(round(abs(s[y]), 2))
    for v in R.ctx.values():
        try:
            vals.add(round(abs(float(str(v).replace(",", ""))), 2))
        except ValueError:
            pass
    return vals


def consistency(R, pack, cfg):
    """[{Where, Issue, Found, Suggestion}] - wording that disagrees with the figures or the year."""
    ctx = doc_ctx(R)
    figs = _figures(R)
    unit_words = [w for w in {clean_str(R.unit).lower(), clean_str(R.unit).lower().rstrip("s"), clean_str(R.currency)} if w]
    fy, py = R.fy_end, R.py_end
    good_years = {d.year for d in (fy, py) if d}
    out = []
    for where, text in _texts(pack):
        for k, near in unknown(text, ctx):
            out.append({"Where": where, "Issue": "Unknown field", "Found": "{" + k + "}",
                        "Suggestion": f"Did you mean {{{near}}}?" if near else "Remove it or pick one from Insert field"})
        if fy:
            for m in DATE_RE.finditer(text):
                d, mon, y = int(m.group(1)), m.group(2).lower(), int(m.group(3))
                if d == fy.day and mon == long_date(fy).split()[1].lower() and y not in good_years:  # a year-end date from another year
                    out.append({"Where": where, "Issue": "Year-end date from another year", "Found": m.group(0),
                                "Suggestion": f"Use {{fy_end_long}} ({long_date(fy)}) or {{py_end_long}} so it moves with the year"})
        low = text.lower()
        for m in NUM_RE.finditer(text):
            around = low[max(0, m.start() - 12): m.end() + 14]
            if not any(w and w in around for w in unit_words):
                continue  # only amounts written with the currency or the reporting unit
            v = round(float(m.group(1).replace(",", "")), 2)
            if v not in figs and not any(abs(v - f) <= 0.011 for f in figs):
                out.append({"Where": where, "Issue": "Amount not found in the statements", "Found": m.group(0),
                            "Suggestion": "Check the figure, or insert it as a field so it always matches"})
    return out


def summary_text(R, n_var, n_con):
    return f"{n_var} line(s) need a comment · {n_con} wording issue(s) · amounts in {R.currency} {R.unit}" if R else ""


__all__ = ["variance_rows", "consistency", "fmt"]
