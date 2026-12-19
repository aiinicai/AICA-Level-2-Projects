"""Presentation tools for summarised trial balances: split a GL across rows, presentation GLs, opposite-balance detector.
Every tool works through balanced adjustment entries (RJE this year, PYR previous year) so the audit trail stays complete."""
import re
from datetime import date

import pandas as pd

from .tb_layout import AMOUNT_COLS


def next_no(adj, kind):
    nums = [int(m.group(1)) for x in adj["Adj No"] if (m := re.fullmatch(rf"{kind}-(\d+)", str(x)))]
    return f"{kind}-{(max(nums) + 1) if nums else 1:02d}"


def presentation_code(tb, gl):
    used = set(tb["GL Code"])
    n = 1
    while f"{gl}-P{n}" in used:
        n += 1
    return f"{gl}-P{n}"


def _line(no, kind, gl, desc, net, reason):
    return {"Adj No": no, "Type": kind, "Date": date.today().isoformat(), "GL Code": gl, "Description": desc,
            "Debit": round(max(net, 0.0), 2), "Credit": round(max(-net, 0.0), 2), "Reason": reason}


def split_gl(pack, gl, parts, mapper, reason="Split for presentation", captions=None):
    """parts: [(map_id, amount_cy, amount_py)] - signed amounts (same sign as the GL balance) moved from the GL to new presentation GLs
    mapped to map_id. Returns the updated sheets {TB, Mapping, Adjustments}."""
    tb, mp, adj = pack["TB"].copy(), pack["Mapping"].copy(), pack["Adjustments"].copy()
    row = tb[tb["GL Code"] == gl]
    if row.empty:
        raise ValueError(f"GL {gl} is not in the trial balance")
    name = row.iloc[0]["GL Name"]
    leaves = {x["id"]: x for x in mapper.leaves}
    lines, new_tb, new_map = {"RJE": [], "PYR": []}, [], []
    for mid, a_cy, a_py in parts:
        if mid not in leaves:
            raise ValueError(f"Unknown mapping row {mid}")
        code = presentation_code(pd.concat([tb, pd.DataFrame(new_tb)]) if new_tb else tb, gl)
        lab = leaves[mid]["row"]
        new_tb.append({c: 0.0 for c in AMOUNT_COLS} | {"GL Code": code, "GL Name": f"{name} - {lab}", "ERP Group": row.iloc[0]["ERP Group"],
                                                       "GL Type": "Presentation"})
        new_map.append({"GL Code": code, "Map ID": mid})
        for kind, amt in (("RJE", a_cy), ("PYR", a_py)):
            if round(amt or 0, 2):
                lines[kind] += [(code, f"{name} - {lab}", amt), (gl, name, -amt)]
    tb = pd.concat([tb, pd.DataFrame(new_tb)], ignore_index=True)
    keep = mp[["GL Code", "Map ID"]]
    mp = mapper.to_mapping(pd.concat([keep, pd.DataFrame(new_map)], ignore_index=True), captions)
    for kind, ls in lines.items():
        if ls:
            no = next_no(adj, kind)
            adj = pd.concat([adj, pd.DataFrame([_line(no, kind, g, d, n, reason) for g, d, n in ls])], ignore_index=True)
    return {"TB": tb, "Mapping": mp, "Adjustments": adj}


def add_presentation_gl(pack, name, map_id, mapper, captions=None):
    """A GL that exists only in the app (zero balances); amounts reach it through adjustments."""
    tb = pack["TB"].copy()
    n = 1
    while f"PRES-{n:03d}" in set(tb["GL Code"]):
        n += 1
    code = f"PRES-{n:03d}"
    tb = pd.concat([tb, pd.DataFrame([{c: 0.0 for c in AMOUNT_COLS} | {"GL Code": code, "GL Name": name, "ERP Group": "", "GL Type": "Presentation"}])],
                   ignore_index=True)
    mp = mapper.to_mapping(pd.concat([pack["Mapping"][["GL Code", "Map ID"]], pd.DataFrame([{"GL Code": code, "Map ID": map_id}])], ignore_index=True), captions)
    return {"TB": tb, "Mapping": mp}, code


def opposite_balances(R, cfg):
    """GLs whose balance sits on the side Schedule III presents elsewhere (e.g. debtors in credit, bank overdraft)."""
    out = []
    leaves = {x["id"]: x for x in cfg["master"]["leaves"]}
    tb = R.tb
    contra = tuple(x.lower() for x in cfg["reclass"].get("contra_rows_start_with", []))
    is_contra = tb["Sub-head"].astype(str).str.lower().str.startswith(contra) if contra else pd.Series(False, index=tb.index)
    for rule in cfg["reclass"]["rules"]:
        g = tb[(tb["Line Code"] == rule["line"]) & ~is_contra & (tb["GL Type"] != "Presentation")]  # app-made GLs are already presented
        for _, r in g.iterrows():
            for y, col in (("CY", "Final CY"), ("PY", "Final PY")):
                v = r[col]
                if (rule["when"] == "credit" and v < -0.5) or (rule["when"] == "debit" and v > 0.5):
                    tgt = leaves.get(rule["target_map_id"], {})
                    out.append({"GL Code": r["GL Code"], "GL Name": r["GL Name"], "Year": y, "Balance": round(v, 2), "Now in": r["Sub-head"],
                                "Move to": f"{rule['target_map_id']} · {tgt.get('row', '')}", "target": rule["target_map_id"], "Reason": rule["reason"]})
    # one suggestion per GL with both years' amounts
    merged = {}
    for o in out:
        m = merged.setdefault(o["GL Code"], {**o, "CY": 0.0, "PY": 0.0})
        m[o["Year"]] = o["Balance"]
    return [dict(m, Balance=None, Year=None) for m in merged.values()]


def fix_opposite(pack, item, mapper, captions=None):
    """Move the whole opposite balance (both years) to the target row."""
    return split_gl(pack, item["GL Code"], [(item["target"], item.get("CY", 0.0) or 0.0, item.get("PY", 0.0) or 0.0)], mapper,
                    reason=f"Opposite balance: {item['Reason']}", captions=captions)


def presentation_review(pack):
    """Presentation GLs carried from last year - to be reviewed (not silently re-used)."""
    tb = pack["TB"]
    return tb[(tb["GL Type"] == "Presentation") & (tb["PY Closing"].abs() > 0.005)]
