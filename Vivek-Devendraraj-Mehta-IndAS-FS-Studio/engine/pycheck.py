"""Previous-year cross-check: compare this year's comparatives with last year's reported statements.

Sources of last year's figures (best first):
  'app'      - last year's final statements prepared in this app (final TB after adjustments)  -> GL-level and row-level checks
  'reported' - PY_Reported sheet (note rows as printed, reporting units) when last year was prepared elsewhere -> row-level check
Each difference gets a likely reason and a decision. Default decision: align to last year's reported figures (comparatives must
agree to the audited statements); any other choice needs a reason and is logged."""
from datetime import date

import pandas as pd
from rapidfuzz import fuzz, process

from .adjust import next_no

DECISIONS = ["Align to last year's reported figures", "Use uploaded TB", "Use uploaded TB - regrouping", "Correction of an error (Ind AS 8)",
             "Reclassification impracticable (Ind AS 1.42)"]
ALIGN = DECISIONS[0]
REGROUPED = "Regrouped by this year's previous-year entry"


def _row_values(R, year, div):
    """{map_id: amount in rupees, signed as presented (positive for the row's normal balance)}"""
    col = "Final CY" if year == "CY" else "Final PY"
    out = {}
    for mid, g in R.tb[R.tb["Map ID"] != ""].groupby("Map ID"):
        out[mid] = g[col].sum()
    return out


def compare(R, prior_R, reported, cfg):
    """R: this year's build. prior_R: last year's build (or None). reported: PY_Reported sheet (or empty).
    Returns dict(source, gl=[...], rows=[...], mapping=[...], opening=[...], tol)."""
    tol_units = cfg["settings"].get("py_check_tolerance_units", 1)
    tol_rs = tol_units * (10 ** -R.dec) * R.div
    res = {"source": None, "gl": [], "rows": [], "mapping": [], "opening": [], "tol": tol_rs}
    tb = R.tb
    if prior_R is not None:
        res["source"] = "app"
        prev = prior_R.tb.set_index("GL Code")
        cur = tb.set_index("GL Code")
        prev_adj = prev["Adj CY"]
        gone = [g for g in prev.index if g not in cur.index and abs(prev.at[g, "Final CY"]) > tol_rs]
        new = [g for g in cur.index if g not in prev.index and abs(cur.at[g, "Final PY"]) > tol_rs]
        names_new = {g: cur.at[g, "GL Name"] for g in new}
        rg_types = [t for t, v in cfg["schema"]["adjustment_types"].items() if v.get("regrouping")]
        rg_adj = R.adjustments[R.adjustments["Type"].isin(rg_types)] if len(R.adjustments) else R.adjustments
        rg_net = rg_adj.groupby("GL Code")["Net"].sum() if len(rg_adj) else pd.Series(dtype=float)
        for g in sorted(set(prev.index) | set(cur.index), key=str):
            ours = float(cur.at[g, "Final PY"]) if g in cur.index else 0.0
            theirs = float(prev.at[g, "Final CY"]) if g in prev.index else 0.0
            d = round(ours - theirs, 2)
            if abs(d) <= tol_rs:
                continue
            if abs(float(rg_net.get(g, 0.0)) - d) <= 0.5 and abs(d) > 0.5:
                nos = ", ".join(sorted(set(rg_adj.loc[rg_adj["GL Code"] == g, "Adj No"].astype(str))))
                reason = f"{REGROUPED} ({nos})"
            elif g in prev.index and abs(round(-float(prev_adj.get(g, 0.0)), 2) - d) <= 0.5 and abs(prev_adj.get(g, 0.0)) > 0.5:
                reason = "Last year's audit / management adjustment not posted in the ERP"
            elif g in gone:
                hit = process.extractOne(prev.at[g, "GL Name"], names_new, scorer=fuzz.token_sort_ratio) if names_new else None
                reason = (f"Not in this upload - renumbered as {hit[2]} ({hit[0]})?" if hit and hit[1] >= 80 else "Not in this upload (closed or renumbered?)")
            elif g in new:
                reason = "New GL - not in last year's TB"
            elif abs(d) < 1:
                reason = "Rounding"
            else:
                reason = "Unexplained - check the uploaded TB"
            res["gl"].append({"Level": "GL", "Key": f"GL:{g}", "Description": f"{g} · {(cur.at[g, 'GL Name'] if g in cur.index else prev.at[g, 'GL Name'])}",
                              "Ours": ours, "Reported": theirs, "Difference": d, "Reason": reason})
        # rows: comparatives per note row vs last year's reported row (reporting units)
        mine, theirs = _row_values(R, "PY", R.div), _row_values(prior_R, "CY", prior_R.div)
        leaves = {x["id"]: x for x in cfg["master"]["leaves"]}
        for mid in sorted(set(mine) | set(theirs)):
            a, b = round(mine.get(mid, 0.0) / R.div, R.dec), round(theirs.get(mid, 0.0) / R.div, R.dec)
            if abs(a - b) >= tol_units * 10 ** -R.dec:
                res["rows"].append({"Level": "Row", "Key": f"ROW:{mid}", "Description": f"{mid} · {leaves.get(mid, {}).get('row', mid)}",
                                    "Ours": a, "Reported": b, "Difference": round(a - b, R.dec), "Reason": "Follows the GL differences above"})
        # mapping changes = regrouping of comparatives
        pm = prior_R.tb.set_index("GL Code")["Map ID"]
        for g, mid in tb.set_index("GL Code")["Map ID"].items():
            if g in pm.index and pm[g] and mid and pm[g] != mid and abs(cur.at[g, "Final PY"]) > tol_rs:
                res["mapping"].append({"Level": "Mapping", "Key": f"MAP:{g}", "Description": f"{g} · {cur.at[g, 'GL Name']}: {pm[g]} → {mid}",
                                       "Ours": float(cur.at[g, "Final PY"]), "Reported": float(cur.at[g, "Final PY"]), "Difference": 0.0,
                                       "Reason": "Mapping changed this year - comparatives regrouped"})
        # opening balances vs last year's final closing
        if R.tb_detail:
            booked = [k for k, v in cfg["schema"]["adjustment_types"].items() if v.get("year") == "CY" and v.get("booked_in_erp", True)]
            for g in cur.index:
                if g in prev.index and cur.at[g, "GL Type"] != "Presentation":
                    o = float(cur.at[g, "Opening"])
                    f = float(prev.at[g, "CY Closing"]) + sum(float(prev.at[g, f"{k} adj"]) for k in booked if f"{k} adj" in prev.columns)
                    is_pl = str(prev.at[g, "Line Code"]).startswith("PL_")
                    if not is_pl and abs(o - f) > 0.5:
                        res["opening"].append({"GL Code": g, "GL Name": cur.at[g, "GL Name"], "Opening (ERP)": o, "Last year's final": f,
                                               "Difference": round(f - o, 2)})
    elif reported is not None and len(reported) and reported["Amount"].abs().sum() > 0:
        res["source"] = "reported"
        mine = _row_values(R, "PY", R.div)
        leaves = {x["id"]: x for x in cfg["master"]["leaves"]}
        items = {it["code"]: it for s in cfg["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
        for _, r in reported.iterrows():
            mid = str(r["Map ID"]).strip()
            if mid not in leaves:
                continue
            sign = 1 if items.get(leaves[mid]["line_code"], {}).get("nature", "debit") == "debit" else -1
            a = round(mine.get(mid, 0.0) * sign / R.div, R.dec)
            b = round(float(r["Amount"]), R.dec)
            if abs(a - b) >= tol_units * 10 ** -R.dec:
                res["rows"].append({"Level": "Row", "Key": f"ROW:{mid}", "Description": f"{mid} · {leaves[mid]['row']}", "Ours": a, "Reported": b,
                                    "Difference": round(a - b, R.dec), "Reason": "Differs from last year's printed figure"})
    return res


def merge_decisions(res, current):
    """Differences found now + decisions already taken (kept by key). Returns the PY_Decisions sheet."""
    old = {r["Key"]: r for _, r in current.iterrows()} if len(current) else {}
    rows = []
    for item in res["gl"] + res["rows"] + res["mapping"]:
        o = old.get(item["Key"], {})
        rg = str(item.get("Reason", "")).startswith(REGROUPED)
        default = "Use uploaded TB - regrouping" if item["Level"] == "Mapping" or rg else ""
        rows.append({**item, "Decision": o.get("Decision", "") or default,
                     "Comment": o.get("Comment", "") or (item["Reason"] if rg else ""), "Decided On": o.get("Decided On", "")})
    cols = ["Level", "Key", "Description", "Ours", "Reported", "Difference", "Reason", "Decision", "Comment", "Decided On"]
    return pd.DataFrame(rows, columns=cols)


def unresolved(dec):
    """Differences still without a decision. With GL-level checks, row differences follow from the GLs and need no separate decision."""
    if dec is None or not len(dec):
        return 0
    blank = dec["Decision"].astype(str).str.strip() == ""
    gl_level = (dec["Level"] == "GL").any()
    return int((blank & ((dec["Level"] != "Row") if gl_level else True)).sum())


def alignment_entry(pack, dec, res, R, cfg):
    """PYA entry that makes the comparatives equal last year's reported figures for every difference decided 'Align'.
    GL level (last year in the app): exact. Row level (reported figures only): posted to presentation GLs per row."""
    adj = pack["Adjustments"]
    pick = set(dec.loc[dec["Decision"] == ALIGN, "Key"])
    lines = []
    if res["source"] == "app":
        for it in res["gl"]:
            if it["Key"] in pick:
                g = it["Key"][3:]
                lines.append((g, it["Description"].split(" · ", 1)[-1], round(it["Reported"] - it["Ours"], 2)))
    else:
        for it in res["rows"]:
            if it["Key"] in pick:
                mid = it["Key"][4:]
                lines.append((f"PYA-{mid}", f"Previous year alignment - {it['Description'].split(' · ', 1)[-1]}",
                              round((it["Reported"] - it["Ours"]) * R.div * _sign(mid, cfg), 2)))
    if not lines:
        return None, "Nothing decided as 'Align'."
    imbalance = round(sum(n for _, _, n in lines), 2)
    if abs(imbalance) > 0.5 and res["source"] == "app":
        return None, (f"The selected differences do not balance (net {imbalance:,.2f}). Align all differences of an entry together "
                      f"- usually 'Align all'.")
    if abs(imbalance) > 0.5:  # printed figures are rounded: put the small remainder on the largest line
        big = max(range(len(lines)), key=lambda i: abs(lines[i][2]))
        g, d, n = lines[big]
        lines[big] = (g, d, round(n - imbalance, 2))
    no = next_no(adj, "PYA")
    today = date.today().isoformat()
    rows = [{"Adj No": no, "Type": "PYA", "Date": today, "GL Code": g, "Description": d, "Debit": max(n, 0.0), "Credit": max(-n, 0.0),
             "Reason": "Align comparatives to last year's reported figures"} for g, d, n in lines if round(n, 2)]
    return pd.concat([adj, pd.DataFrame(rows)], ignore_index=True), f"{no}: {len(rows)} lines aligned"


def _sign(mid, cfg):
    lf = next((x for x in cfg["master"]["leaves"] if x["id"] == mid), None)
    items = {it["code"]: it for s in cfg["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
    return 1 if lf is None or items.get(lf["line_code"], {}).get("nature", "debit") == "debit" else -1


def opening_entry(pack, res, R, cfg):
    """MJE carrying last year's unposted adjustments into this year: balance-sheet GLs to last year's final closing,
    the profit effect to retained earnings."""
    if not res["opening"]:
        return None, "Opening balances agree with last year's final closing."
    eqc = cfg["layout"]["equity"]
    re_gl = R.tb[(R.tb["Line Code"] == eqc["other_equity_line"]) & (R.tb["Sub-head"] == eqc["profit_subhead"])]["GL Code"]
    if re_gl.empty:
        return None, "Map a retained earnings GL first (Other equity › retained earnings)."
    lines = [(o["GL Code"], o["GL Name"], o["Difference"]) for o in res["opening"] if o["GL Code"] != re_gl.iloc[0]]
    plug = -round(sum(n for _, _, n in lines), 2)
    lines.append((re_gl.iloc[0], "Retained earnings - last year's adjustments", plug))
    adj = pack["Adjustments"]
    no = next_no(adj, "MJE")
    rows = [{"Adj No": no, "Type": "MJE", "Date": date.today().isoformat(), "GL Code": g, "Description": d, "Debit": max(n, 0.0),
             "Credit": max(-n, 0.0), "Reason": "Carry forward last year's adjustments not posted in the ERP"} for g, d, n in lines if round(n, 2)]
    return pd.concat([adj, pd.DataFrame(rows)], ignore_index=True), f"{no}: {len(rows)} lines"

