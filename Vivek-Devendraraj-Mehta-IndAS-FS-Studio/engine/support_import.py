"""Supporting reports -> schedules: fixed asset register -> PPE movement, open items -> Schedule III ageing.
Column words, buckets and categories come from config/support_imports.json."""
import re

import pandas as pd

from .importer import preview_rows, read_raw
from .utils import num, to_date


def _find(columns, words):
    low = {c: str(c).strip().lower() for c in columns}
    for w in words:  # exact first, then contained
        for c in columns:
            if low[c] == w:
                return c
    for w in words:
        for c in columns:
            if w in low[c]:
                return c
    return None


def header_row(data, name, sheet, spec):
    """First row (1-based) holding at least two of the kind's column words."""
    words = [w for ws in spec["fields"].values() for w in ws]
    for i, row in enumerate(preview_rows(data, name, sheet, 25), 1):
        cells = [str(x).strip().lower() for x in row if str(x).strip()]
        if sum(any(w == c or (len(w) > 4 and w in c) for w in words) for c in cells) >= 2:
            return i
    return 1


def read_report(data, name, sheet, spec):
    raw = read_raw(data, name, sheet, header_row(data, name, sheet, spec))
    cols = {}
    used = set()
    for f, words in spec["fields"].items():
        c = _find([x for x in raw.columns if x not in used], words)
        if c is not None:
            cols[f] = c
            used.add(c)
    return raw, cols


def ppe_rows(raw, cols, spec, year, classify):
    """classify(class name) -> the PPE sub-head used in the trial balance mapping (so the schedule ties to the books);
    False = not a PPE class (skipped); None = keep the name as it is."""
    if "Asset Class" not in cols:
        raise ValueError("No asset class column found")
    skip = re.compile(spec.get("skip_rows_matching", "^$"), re.I)
    out = {}
    for _, r in raw.iterrows():
        name = str(r[cols["Asset Class"]]).strip()
        if not name or name.lower() == "nan" or skip.search(name):
            continue
        cls = classify(name)
        if cls is False:  # belongs to another note (e.g. capital work-in-progress) - not a PPE class
            continue
        cls = cls or name
        row = out.setdefault(cls, {"Year": year, "Asset Class": cls} | {k: 0.0 for k in
                                                                         ("Gross Opening", "Additions", "Disposals", "Dep Opening", "Dep For Year", "Dep On Disposals")})
        for f in row:
            if f in cols and f not in ("Year", "Asset Class"):
                v = num(r[cols[f]])
                row[f] += abs(v) if spec.get("positive", True) else v
        if "Transfers" in cols:
            row[spec.get("transfers_into", "Additions")] += num(r[cols["Transfers"]])
    return pd.DataFrame(list(out.values()))


def ageing_rows(raw, cols, spec, year, as_at):
    if "Amount" not in cols:
        raise ValueError("No amount column found")
    if not any(k in cols for k in ("Due date", "Days overdue", "Document date")):
        raise ValueError("No due date, overdue days or document date column found")
    amt = raw[cols["Amount"]].map(num)
    sign = -1 if amt.median() < 0 else 1
    as_at = pd.Timestamp(as_at)
    cats = spec["categories"]
    msme_yes = re.compile(spec.get("msme_yes", "^yes$"), re.I)
    msme_no = re.compile(spec.get("msme_no", "^(no|n|)$"), re.I)
    yes = re.compile(r"^(yes|y|true|1)$", re.I)
    out, basis = {}, set()
    for i, r in raw.iterrows():
        a = amt[i] * sign
        if not a:
            continue
        if "Due date" in cols and to_date(r[cols["Due date"]]):
            days = (as_at - pd.Timestamp(to_date(r[cols["Due date"]]))).days
            basis.add("due date")
        elif "Days overdue" in cols and str(r[cols["Days overdue"]]).strip():
            days = int(num(r[cols["Days overdue"]]))
            basis.add("days overdue")
        else:
            d = to_date(r[cols["Document date"]]) if "Document date" in cols else None
            if not d:
                continue
            days = (as_at - pd.Timestamp(d)).days
            basis.add("document date")
        disputed = "Disputed" in cols and bool(yes.match(str(r[cols["Disputed"]]).strip()))
        if "MSME" in cols:
            v = str(r[cols["MSME"]]).strip()
            msme = bool(msme_yes.search(v)) and not msme_no.search(v)
            key = ("msme_disputed" if disputed else "msme") if msme else ("disputed" if disputed else "default")
        else:
            imp = "Credit impaired" in cols and bool(yes.match(str(r[cols["Credit impaired"]]).strip()))
            key = ("disputed_impaired" if imp else "disputed") if disputed else ("impaired" if imp else "default")
        cat = cats.get(key, cats["default"])
        bucket = next(b[0] for b in spec["buckets"] if (b[1] is None or days >= b[1]) and (b[2] is None or days <= b[2]))
        row = out.setdefault(cat, {"Year": year, "Category": cat} | {b[0]: 0.0 for b in spec["buckets"]})
        row[bucket] += a
    order = list(cats.values())
    df = pd.DataFrame(sorted(out.values(), key=lambda x: order.index(x["Category"]) if x["Category"] in order else 99))
    return df, basis


def replace_year(existing, new, year):
    keep = existing[existing["Year"].astype(str).str.upper() != year] if len(existing) else existing
    return pd.concat([keep, new.reindex(columns=existing.columns)], ignore_index=True)
