"""Trial balance layouts: identify what each column of any ERP file is (tags), then build the standard TB.

Standard TB (stored): GL Code, GL Name, ERP Group, GL Type, Opening, Period Dr, Period Cr, CY Closing,
PY Opening, PY Period Dr, PY Period Cr, PY Closing.  Balances are signed: debit +, credit -.
Rules per year: opening = Opening Balance, else Opening Dr - Opening Cr; period = Period Dr / Cr, else Period Net;
closing = Closing Balance, else Closing Dr - Closing Cr, else opening + debits - credits.
Missing opening with closing and period known = closing - debits + credits."""
import re
from datetime import datetime
from itertools import combinations

import pandas as pd

from .utils import clean_str, num

STD_COLS = ["GL Code", "GL Name", "ERP Group", "GL Type", "Opening", "Period Dr", "Period Cr", "CY Closing",
            "PY Opening", "PY Period Dr", "PY Period Cr", "PY Closing"]
AMOUNT_COLS = ["Opening", "Period Dr", "Period Cr", "CY Closing", "PY Opening", "PY Period Dr", "PY Period Cr", "PY Closing"]
YEAR_COLS = {"CY": ("Opening", "Period Dr", "Period Cr", "CY Closing"), "PY": ("PY Opening", "PY Period Dr", "PY Period Cr", "PY Closing")}


def all_tags(tbc):
    """Every selectable column identifier, in display order."""
    ident = [t["tag"] for t in tbc["identity"]]
    cy = [a["tag"] for a in tbc["amounts"]]
    return ident + cy + ["PY " + t for t in cy] + [t["tag"] for t in tbc["other"]]


def amount_spec(tbc, tag):
    py = tag.startswith("PY ")
    base = tag[3:] if py else tag
    a = next((x for x in tbc["amounts"] if x["tag"] == base), None)
    return (a, "PY" if py else "CY") if a else (None, None)


def signed_amount(x):
    """Reads '1,234.00', '1,234.00-', '(1,234)', '1234 Cr', '1234 Dr', '₹ 1,234' - returns a signed number (Cr negative)."""
    if isinstance(x, (int, float)) and not (isinstance(x, float) and pd.isna(x)):
        return float(x)
    s = clean_str(x).replace("₹", "").replace("Rs.", "").replace("INR", "").replace("\u00a0", " ").strip()
    if re.fullmatch(r"\(?-?\d{1,3}(?:[. ]\d{3})*,\d{1,2}\)?-?(?:\s*(?:cr|dr|c|d)\.?)?", s, re.I):
        s = s.replace(".", "").replace(" ", "").replace(",", ".")  # decimal comma (1.234,56 / 1 234,56 / 12,5)
    s = s.replace(",", "").replace(" ", "") if re.fullmatch(r"[\d,.\s()\-]+(?:cr|dr|c|d)?\.?", s, re.I) else s.replace(",", "")
    if not s or s in ("-", "--"):
        return 0.0
    neg = False
    if s.endswith("-"):
        neg, s = True, s[:-1].strip()
    if s.startswith("(") and s.endswith(")"):
        neg, s = True, s[1:-1].strip()
    m = re.match(r"^(-?[\d.]+)\s*(cr|dr|c|d)?\.?$", s.lower())
    if not m:
        return num(s)
    try:
        v = float(m.group(1))
    except ValueError:
        return 0.0
    if m.group(2) in ("cr", "c"):
        neg = True
    return -abs(v) if neg else v


def _is_py(header, tbc):
    h = f" {header.lower()} "
    return any(mk in h for mk in tbc["py_markers"])


def _date_in(header):
    for pat, f in ((r"(\d{1,2})[./-](\d{1,2})[./-](\d{4})", "dmy"), (r"(\d{4})[./-](\d{1,2})[./-](\d{1,2})", "ymd")):
        m = re.search(pat, header)
        if m:
            a, b, c = (int(g) for g in m.groups())
            try:
                return datetime(c, b, a) if f == "dmy" else datetime(a, b, c)
            except ValueError:
                return None
    m = re.search(r"(20\d{2})\s*[-/]\s*(\d{2,4})", header)
    if m:
        return datetime(int(m.group(1)) + 1, 3, 31)
    return None


def detect(columns, tbc, sample=None):
    """Best guess of a tag for every column. sample: DataFrame used to spot text vs numbers. Returns {column: tag}."""
    tags, used = {}, set()
    low = {c: str(c).strip().lower() for c in columns}
    pool = tbc["identity"] + [dict(a, tag=a["tag"]) for a in tbc["amounts"]] + [o for o in tbc["other"] if o["synonyms"]]

    def match(col, exact):
        h = low[col]
        hp = h
        for mk in tbc["py_markers"]:
            hp = f" {hp} ".replace(mk, " ").strip()
        for spec in pool:
            for syn in spec["synonyms"]:
                ok = (hp == syn) if exact else (syn in hp and len(syn) > 2)
                if ok and not any(n in h for n in spec.get("not_contains", [])):
                    return spec["tag"]
        return None
    for exact in (True, False):
        for c in columns:
            if c in tags:
                continue
            t = match(c, exact)
            if not t:
                continue
            is_amt = any(a["tag"] == t for a in tbc["amounts"])
            if is_amt and _is_py(c, tbc):
                t = "PY " + t
            if t in used and t not in ("Ignore",):
                continue
            tags[c], used = t, used | {t}
    # two dated balance columns (e.g. "31.03.2026" and "31.03.2025"): later = current year, earlier = previous year
    dated = sorted([(d, c) for c in columns if (d := _date_in(str(c))) and tags.get(c) in (None, "Closing Balance")], reverse=True)
    if len(dated) >= 2:
        tags[dated[0][1]] = "Closing Balance"
        tags[dated[1][1]] = "PY Closing Balance"
    # plain Debit / Credit with no opening and no closing columns = a Dr/Cr closing trial balance (Tally style)
    has = set(tags.values())
    if not has & {"Opening Balance", "Opening Dr", "Opening Cr", "Closing Balance", "Closing Dr", "Closing Cr", "Period Net"}:
        for c, t in list(tags.items()):
            if t in ("Period Dr", "Period Cr"):
                tags[c] = t.replace("Period", "Closing")
    # a numeric column cannot be the name / group
    if sample is not None and len(sample):
        for c, t in list(tags.items()):
            if t in ("GL Name", "ERP Group"):
                vals = sample[c].astype(str).str.replace(",", "").str.strip()
                if vals.str.fullmatch(r"-?[\d.]+").mean() > 0.8:
                    tags.pop(c)
        # a name column must tell accounts apart: one repeated value (SAP "Ledger" = 0L) is not the account name
        share = tbc.get("name_min_distinct_share", 0.5)
        for tag in ("GL Name",):
            cur = next((c for c, t in tags.items() if t == tag), None)
            def distinct(c):
                v = sample[c].astype(str).str.strip()
                v = v[v.ne("") & v.ne("nan")]
                return v.nunique() / max(len(v), 1) if len(v) else 0
            if cur is not None and distinct(cur) >= share:
                continue
            syns = next(s["synonyms"] for s in tbc["identity"] if s["tag"] == tag)
            cands = [c for c in columns if (c not in tags or c == cur) and c != cur and any(x in low[c] for x in syns)
                     and sample[c].astype(str).str.contains(r"[A-Za-z]").mean() > 0.8 and distinct(c) >= share]
            if cur is not None:
                tags[cur] = "Ignore"
            if cands:
                tags[max(cands, key=distinct)] = tag
        # two name columns (SAP short text 20 chars / long text): the fuller one is the account name
        cur = next((c for c, t in tags.items() if t == "GL Name"), None)
        if cur is not None:
            syns = next(s["synonyms"] for s in tbc["identity"] if s["tag"] == "GL Name")
            mlen = lambda c: sample[c].astype(str).str.len().mean()  # noqa: E731
            alt = [c for c in columns if c != cur and tags.get(c, "Ignore") == "Ignore" and any(x in low[c] for x in syns)
                   and sample[c].astype(str).str.contains(r"[A-Za-z]").mean() > 0.8 and mlen(c) > mlen(cur)]
            if alt:
                tags[cur], tags[max(alt, key=mlen)] = "Ignore", "GL Name"
    for c in columns:
        tags.setdefault(c, "Ignore")
    return tags


def normalise_code(code, strip_zeros=False):
    c = clean_str(code).replace(" ", "")
    if re.fullmatch(r"\d+\.0", c):
        c = c[:-2]
    if strip_zeros and c.isdigit():
        c = c.lstrip("0") or "0"
    return c


def build_tb(raw, tags, tbc, *, strip_zeros=False, filter_col=None, filter_values=None, as_year=None):
    """raw: DataFrame (text cells). tags: {column: tag}. as_year: 'PY' = treat untagged-year amounts as previous year (separate PY file).
    Returns (standard TB DataFrame, info dict with messages, row issues and which parts were supplied)."""
    msgs, issues = [], []
    df = raw.copy()
    if filter_col and filter_values:
        vals = [v.strip() for v in filter_values]
        df = df[df[filter_col].astype(str).str.strip().isin(vals)]
        msgs.append(f"Kept {filter_col} = {', '.join(vals)}: {len(df)} rows")
    inv = {}
    for c, t in tags.items():
        if t and t != "Ignore":
            if as_year == "PY" and amount_spec(tbc, t)[1] == "CY":
                t = "PY " + t
            inv.setdefault(t, []).append(c)
    names_as_codes = "GL Code" not in inv and "GL Name" in inv
    if names_as_codes:  # Tally: ledgers have no code - the ledger name is the code
        inv["GL Code"] = inv["GL Name"]
        msgs.append("No GL code column - ledger names are used as codes")
    if "GL Code" not in inv:
        raise ValueError("Tag one column as 'GL Code' (or 'GL Name' for files without codes).")
    code = df[inv["GL Code"][0]].map(lambda x: normalise_code(x, strip_zeros))
    name = df[inv["GL Name"][0]].map(clean_str) if "GL Name" in inv else code
    group = df[inv["ERP Group"][0]].map(clean_str) if "ERP Group" in inv else pd.Series("", index=df.index)
    credit_vals = {v.upper() for v in tbc["indicator_credit_values"]}
    ind = df[inv["Dr/Cr indicator"][0]].astype(str).str.strip().str.upper() if "Dr/Cr indicator" in inv else None

    def col(tag):
        if tag not in inv:
            return None
        s = sum(df[c].map(signed_amount) for c in inv[tag])
        spec, _ = amount_spec(tbc, tag)
        if spec["kind"] in ("dr", "cr"):
            return s.abs()
        if ind is not None:
            return s.abs() * ind.map(lambda x: -1.0 if x in credit_vals else 1.0)
        return s
    out = pd.DataFrame({"GL Code": code.values, "GL Name": name.values, "ERP Group": group.values})
    out["GL Type"] = "ERP"
    supplied = {}
    for y, pre in (("CY", ""), ("PY", "PY ")):
        o_b, o_d, o_c = col(pre + "Opening Balance"), col(pre + "Opening Dr"), col(pre + "Opening Cr")
        p_d, p_c, p_n = col(pre + "Period Dr"), col(pre + "Period Cr"), col(pre + "Period Net")
        c_b, c_d, c_c = col(pre + "Closing Balance"), col(pre + "Closing Dr"), col(pre + "Closing Cr")
        zero = pd.Series(0.0, index=df.index)
        opening = o_b if o_b is not None else ((o_d if o_d is not None else zero) - (o_c if o_c is not None else zero)
                                               if (o_d is not None or o_c is not None) else None)
        if p_d is not None or p_c is not None:
            pdr, pcr = (p_d if p_d is not None else zero), (p_c if p_c is not None else zero)
        elif p_n is not None:
            pdr, pcr = p_n.clip(lower=0), (-p_n).clip(lower=0)
        else:
            pdr = pcr = None
        closing = c_b if c_b is not None else ((c_d if c_d is not None else zero) - (c_c if c_c is not None else zero)
                                               if (c_d is not None or c_c is not None) else None)
        has_p = pdr is not None
        if closing is None and opening is not None and has_p:
            closing = opening + pdr - pcr
            msgs.append(f"{y}: closing worked out as opening + debits - credits")
        if opening is None and closing is not None and has_p:
            opening = closing - pdr + pcr
            msgs.append(f"{y}: opening worked out as closing - debits + credits")
        supplied[y] = {"opening": opening is not None, "period": has_p, "closing": closing is not None}
        oc, dc, cc, kc = YEAR_COLS[y]
        out[oc] = (opening if opening is not None else zero).round(2).values
        out[dc] = (pdr if has_p else zero).round(2).values
        out[cc] = (pcr if has_p else zero).round(2).values
        out[kc] = (closing if closing is not None else zero).round(2).values
        if opening is not None and has_p and closing is not None:
            diff = (out[oc] + out[dc] - out[cc] - out[kc]).round(2)
            for i in diff.index[diff.abs() > 0.5]:
                issues.append(("Error", f"{y} row {i + 1} ({out.at[i, 'GL Code']}): opening + Dr - Cr = "
                                        f"{out.at[i, oc] + out.at[i, dc] - out.at[i, cc]:,.2f} but closing = {out.at[i, kc]:,.2f}"))
    pre = tuple(tbc.get("skip_name_prefixes", []))
    names_l = out["GL Name"].str.lower().str.strip()
    stars = ~out["GL Code"].str.contains(r"[0-9A-Za-z]", regex=True) & (out["GL Code"] != "")
    if stars.any():  # SAP ALV totals: '*', '**', '***'
        msgs.append(f"{int(stars.sum())} SAP total row(s) marked * left out")
        out = out[~stars].reset_index(drop=True)
        names_l = out["GL Name"].str.lower().str.strip()
    cand = ([True] * len(out)) if names_as_codes else (~out["GL Code"].str.contains(r"\d")).tolist()
    stop = names_l.str.startswith(pre).tolist()
    if any(stop) and any(cand) and len(out) <= 20000:
        # a total row lets us tell a flat list from one with group rows: the ledgers alone must add up to it
        cols = [c for c in AMOUNT_COLS if c in out.columns]
        tot_i = max(i for i, x in enumerate(stop) if x)
        target = out.loc[tot_i, cols].astype(float)
        body = [i for i in range(len(out)) if not stop[i]]

        def adds_up(drop):
            return ((out.loc[[i for i in body if i not in drop], cols].astype(float).sum() - target).abs() <= 0.05 * max(len(body), 1)).all()
        if not adds_up(set()):
            done = False
            # a group with one ledger looks exactly like two equal ledgers in a row: try those few ways and keep the one that adds up
            vec = out[cols].astype(float).values
            singles = [i for i in body[:-1] if cand[i] and abs(vec[i]).sum() > 0.005 and (abs(vec[i] - vec[i + 1]) <= 0.011).all()]
            tries = [set()] + [set(c) for k in range(1, len(singles) + 1) for c in combinations(singles, k)] if len(singles) <= 10 else [set(), set(singles)]
            for allow in tries:
                grp, parent = group_rows(out, cand, stop, allow, tbc.get("known_group_names", []))
                if grp and adds_up(grp):
                    gname = out["GL Name"].tolist()
                    for k, pidx in parent.items():
                        if k not in grp and not out.at[k, "ERP Group"]:
                            out.at[k, "ERP Group"] = gname[pidx]
                    ex = ", ".join(gname[g] for g in sorted(grp)[:3])
                    msgs.append(f"{len(grp)} group row(s) recognised (e.g. {ex}) - their ledgers are imported under the group name, "
                                "the group totals are left out; the ledgers add up to the file's total")
                    out = out.drop(index=sorted(grp)).reset_index(drop=True)
                    done = True
                    break
            if not done:
                issues.append(("Error", "The rows do not add up to the file's total - it seems to contain group or sub-total rows that could not be "
                                        "told apart from ledgers. Export the trial balance ledger-wise (Tally: F5 Ledger-wise) or remove the group rows."))
    skip = set(tbc["skip_codes"])
    tot = out["GL Name"].str.lower().str.strip().str.startswith(pre) & ((out["GL Code"] == out["GL Name"]) | ~out["GL Code"].str.contains(r"\d"))
    if tot.any():
        msgs.append(f"{int(tot.sum())} total / sub-total row(s) left out (e.g. '{out.loc[tot, 'GL Name'].iloc[0]}')")
    keep = (out["GL Code"] != "") & (~out["GL Code"].str.lower().isin(skip)) & (~out["GL Name"].str.lower().isin(skip)) & ~tot
    out = out[keep]
    sci = out["GL Code"].str.fullmatch(r"\d(?:\.\d+)?E\+?\d+", case=False)
    if sci.any():
        issues.append(("Error", f"{int(sci.sum())} GL code(s) look damaged by Excel (e.g. {out.loc[sci, 'GL Code'].iloc[0]}): format the code column "
                                "as Text in the ERP export, or save as CSV, and import again"))
    dup = out["GL Code"].duplicated(keep=False)
    if dup.any():
        ex = ", ".join(out.loc[dup, "GL Code"].unique()[:3])
        msgs.append(f"{int(out['GL Code'].duplicated().sum())} duplicate GL row(s) added together (e.g. {ex}) - several company codes or "
                    "repeated lines; check the totals")
        agg = {c: "first" for c in ("GL Name", "ERP Group", "GL Type")} | {c: "sum" for c in AMOUNT_COLS}
        out = out.groupby("GL Code", as_index=False, sort=False).agg(agg)
    out = out.reset_index(drop=True)[STD_COLS]
    for y, k in (("CY", "CY Closing"), ("PY", "PY Closing")):
        if supplied[y]["closing"] or supplied[y]["period"]:
            d = round(out[k].sum(), 2)
            if abs(d) > 0.5:
                issues.append(("Error", f"{y} closing balances do not net to zero (difference {d:,.2f})"))
            else:
                msgs.append(f"{y}: {len(out)} GLs, nets to zero")
    return out, {"messages": msgs, "issues": issues, "supplied": supplied}


def merge(tb, new, years, replace=True):
    """Merge an imported standard TB into the current one for the given years ('CY', 'PY' or both).
    replace=True clears those years' amounts for GLs not in the new file."""
    tb = tb.copy()
    cols = [c for y in years for c in YEAR_COLS[y]]
    if replace:
        tb.loc[tb["GL Type"] != "Presentation", cols] = 0.0
    idx = {g: i for i, g in zip(tb.index, tb["GL Code"])}
    add = []
    for _, r in new.iterrows():
        if r["GL Code"] in idx:
            i = idx[r["GL Code"]]
            tb.loc[i, cols] = [float(r[c]) for c in cols]
            for c in ("GL Name", "ERP Group"):
                if r[c] and not str(tb.at[i, c]).strip():
                    tb.at[i, c] = r[c]
        else:
            row = {c: 0.0 for c in AMOUNT_COLS} | {"GL Code": r["GL Code"], "GL Name": r["GL Name"], "ERP Group": r["ERP Group"], "GL Type": "ERP"}
            row.update({c: float(r[c]) for c in cols})
            add.append(row)
    if add:
        tb = pd.concat([tb, pd.DataFrame(add)], ignore_index=True)
    return tb[STD_COLS], len(add)


def upgrade(tb):
    """Older TB layouts (Opening Dr/Cr, Group) -> standard layout."""
    tb = tb.copy()
    if "Opening Dr" in tb.columns and "Opening" not in tb.columns:
        tb["Opening"] = tb["Opening Dr"].map(num) - tb["Opening Cr"].map(num)
    if "Group" in tb.columns and "ERP Group" not in tb.columns:
        tb["ERP Group"] = tb["Group"]
    for c in STD_COLS:
        if c not in tb.columns:
            tb[c] = "ERP" if c == "GL Type" else ("" if c in ("GL Code", "GL Name", "ERP Group") else 0.0)
    tb["GL Type"] = tb["GL Type"].replace("", "ERP")
    return tb[STD_COLS]


def guess_header_row(rows, tbc, limit=25):
    """rows: list of lists (first lines of the sheet, no header). The heading row is the one whose cells best match known column names.
    A 'Debit / Credit' line under merged headings belongs to the row above it (two-row heading) - the row above is returned."""
    words = {w.lower() for w in tbc.get("sub_heading_words", ["debit", "credit", "dr", "cr"])}
    best, best_i = -1, 0
    for i, r in enumerate(rows[:limit]):
        cells = [str(x).strip() for x in r if str(x).strip() and str(x).strip().lower() != "nan"]
        if len(cells) < 2:
            continue
        if i > 0 and sum(c.lower() in words for c in cells) >= max(2, len(cells) - 1):
            above = [str(x).strip() for x in rows[i - 1] if str(x).strip() and str(x).strip().lower() != "nan"]
            if len(above) >= 2:
                score = sum(t != "Ignore" for t in detect(above, tbc).values()) + len(cells)
                if score > best:
                    best, best_i = score, i - 1
                continue
        tags = detect(cells, tbc)
        score = sum(t != "Ignore" for t in tags.values())
        if score > best:
            best, best_i = score, i
    return best_i + 1


def group_rows(out, cand, stop, allow_single=(), known=(), max_scan=3000):
    """Rows that are group totals followed by their members (Tally 'detailed' trial balance; SAP financial statement versions).
    A group's amounts equal the sum of the rows directly under it (members, or sub-groups counted once). Returns {group row: parent row}
    for groups and {member row: parent group row} so each ledger can carry its group's name."""
    cols = [c for c in AMOUNT_COLS if c in out.columns]
    vec = [tuple(float(x) for x in row) for row in out[cols].itertuples(index=False)]
    names = [str(x).strip().lower() for x in out["GL Name"]]
    known = {k.lower() for k in known}
    n, memo, parent = len(vec), {}, {}

    def same(a, b):
        return all(abs(x - y) <= 0.011 for x, y in zip(a, b))

    def try_group(i):
        if i in memo:
            return memo[i]
        memo[i] = None
        if not cand[i] or not any(abs(x) > 0.005 for x in vec[i]):
            return None
        acc, p, kids = [0.0] * len(cols), i + 1, []
        while p < n and not stop[p] and p - i <= max_scan:
            e = try_group(p)
            kids.append(p)
            acc = [a + b for a, b in zip(acc, vec[p])]
            p = (e + 1) if e is not None else p + 1
            if same(acc, vec[i]) and (len(kids) >= 2 or names[i] in known or i in allow_single):
                memo[i] = p - 1
                for k in kids:
                    parent.setdefault(k, i)
                return p - 1
        return None
    groups, i = set(), 0
    while i < n:
        e = try_group(i)
        if e is not None:
            groups.add(i)
            j = i + 1
            while j <= e:  # nested groups inside this one
                if memo.get(j) is not None:
                    groups.add(j)
                j += 1
            i = e + 1
        else:
            i += 1
    return groups, parent


def reimport_report(old, new, years, cutoff=85):
    """What an updated trial balance changes: new GLs, GLs no longer in the file (their balances become zero), names that
    changed, and likely renumbered GLs (a gone GL and a new GL with very similar names)."""
    from rapidfuzz import fuzz
    old = old[old["GL Type"] != "Presentation"] if "GL Type" in old else old
    cols = [c for y in years for c in YEAR_COLS[y]]
    had = old[(old[cols].abs().sum(axis=1) > 0)] if len(old) else old
    oc, nc = set(old["GL Code"]), set(new["GL Code"])
    gone = had[~had["GL Code"].isin(nc)][["GL Code", "GL Name"]].to_dict("records")
    added = new[~new["GL Code"].isin(oc)][["GL Code", "GL Name"]].to_dict("records")
    names = dict(zip(old["GL Code"], old["GL Name"]))
    renamed = [{"GL Code": r["GL Code"], "Before": names[r["GL Code"]], "After": r["GL Name"]} for _, r in new.iterrows()
               if r["GL Code"] in names and str(r["GL Name"]).strip() and str(names[r["GL Code"]]).strip().lower() != str(r["GL Name"]).strip().lower()]
    moved = []
    for g in gone:
        best = max(added, key=lambda a: fuzz.token_sort_ratio(str(g["GL Name"]).lower(), str(a["GL Name"]).lower()), default=None)
        if best and fuzz.token_sort_ratio(str(g["GL Name"]).lower(), str(best["GL Name"]).lower()) >= cutoff:
            moved.append({"Old code": g["GL Code"], "New code": best["GL Code"], "Name": best["GL Name"]})
    return {"gone": gone, "added": added, "renamed": renamed, "moved": moved}
