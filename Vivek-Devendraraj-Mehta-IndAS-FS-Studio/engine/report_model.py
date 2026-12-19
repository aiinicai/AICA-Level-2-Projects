"""Builds one neutral document model (list of blocks) used by the Word, PDF and on-screen renderers.

Fixed wording comes from config/doc_texts.json (a company may change any of it: Doc_Text sheet), the order of reports and
their page numbering from the Report_Set sheet, the look from Doc_Style. Every block and table cell carries 'edit'
information so the preview can open the right editor when it is clicked."""
import re
from datetime import timedelta

import pandas as pd

from .docstyle import doc_ctx, label_overrides, report_set, style, texts
from .utils import fill, fmt, long_date

SECTIONS = ["Cover", "Board's Report", "Management Responsibility Statement", "Balance Sheet",
            "Statement of Profit and Loss", "Statement of Changes in Equity", "Statement of Cash Flows", "Notes"]


def _f(R, v, d=None):
    nf = R.get("numfmt") or {}
    s = fmt(v, R.dec if d is None else d, blank_zero=nf.get("zero", "-") != "0.00", brackets=nf.get("brackets", True))
    return "" if s == "-" and nf.get("zero") == "blank" else s


def _T(R, key, **extra):
    """Fixed wording (company's own or standard) with placeholders filled."""
    t = (R.get("doc_texts") or {}).get(key, "")
    return fill(t, dict(R.get("doc_ctx") or R.ctx or {}, **extra))


def _tx(R, key, **kw):
    """A paragraph block of fixed wording that can be clicked to change it."""
    return dict(t="p", text=_T(R, key), edit={"k": "txt", "key": key}, **kw)


def _paras(text, ctx, **kw):
    return [dict(t="p", text=line.strip(), **kw) for line in fill(text, ctx).split("\n") if line.strip()]


def _lc(s):
    return s[:1].lower() + s[1:]


def _cols(*spec):
    return [{"w": w, "align": a} for w, a in spec]


def stmt_head(R, title, title_key=None):
    return {"t": "stmt_head", "company": R.company.get("Company Name", ""), "title": fill(title, R.ctx), "unit_note": _T(R, "unit_note"),
            "edit": {"k": "txt", "key": title_key} if title_key else {"k": "company"}, "unit_edit": {"k": "txt", "key": "unit_note"}}


SIGN_LINE = "______________________________"


def signature(R, board_only=False, with_cfo=True, pack=None):
    """Signature blocks from the People sheet (Signs FS / Signs Board Report). A line is printed above each name for signing."""
    co = R.company
    people = R.get("people")
    right = [_T(R, "sign.board_for"), co.get("Company Name", "")]
    flag = "Signs Board Report" if board_only and not with_cfo else "Signs FS"
    if people is not None and len(people):
        for _, p in people.sort_values("Order").iterrows():
            if str(p.get(flag, "")).strip().lower() not in ("yes", "y", "true", "1"):
                continue
            idt = f"{p['ID Type']}: {p['ID Number']}" if str(p.get("ID Number", "")).strip() else ""
            right += ["", "", SIGN_LINE, p["Name"], p["Designation"] or p["Role"]] + ([idt] if idt else [])
    left = [] if board_only else [_T(R, "sign.auditor_ref"), _T(R, "sign.auditor_for"), _T(R, "sign.auditor_ca"), _T(R, "sign.auditor_frn"), "", "",
                                  SIGN_LINE, co.get("Audit Partner", ""), _T(R, "sign.partner"), _T(R, "sign.membership")] + (
                                      [_T(R, "sign.udin")] if str(co.get("Auditor UDIN", "")).strip() else [])
    foot = [_T(R, "sign.place"), _T(R, "sign.date")]
    return {"t": "sign", "left": left, "right": right, "foot": foot, "edit": {"k": "sign"}}


def statement_table(R, key):
    st = R.statements[key]
    head = [["Particulars", "Note", R.period_labels[key]["CY"], R.period_labels[key]["PY"]]]
    rows = []
    for r in st["rows"]:
        lab = (f"{r['ref']}  " if r.get("ref") else "") + r["label"]
        if r["kind"] == "heading":
            rows.append({"cells": [lab, "", "", ""], "style": "heading" if r["level"] == 1 else "bold", "lbl": r["label"]})
        elif r["kind"] == "group":
            rows.append({"cells": [r["label"], "", "", ""], "style": "group", "indent": 1, "lbl": r["label"]})
        elif r["kind"] == "total":
            rows.append({"cells": [lab, "", _f(R, r["CY"]), _f(R, r["PY"])], "style": "grand" if r.get("style") == "grand" else "total",
                         "lbl": r["label"], "num": {"k": "num", "code": r.get("code", "")}})
        else:
            d = 2 if r["kind"] == "eps" else None
            rows.append({"cells": [lab, str(r["note"] or ""), _f(R, r["CY"], d), _f(R, r["PY"], d)], "indent": r.get("indent", 0) + 1,
                         "edit": {"k": "face", "code": r.get("code", "")}, "num": {"k": "num", "code": r.get("code", "")}})
    return {"t": "table", "cols": _cols((0.56, "L"), (0.08, "C"), (0.18, "R"), (0.18, "R")), "header": head, "rows": rows,
            "font_scale": 0.84 if len(rows) > 52 else 0.88, "compact": True}


def socie_blocks(R):
    so, ctx = R.socie, R.ctx
    py_start = (R.py_end.replace(year=R.py_end.year - 1) + timedelta(days=1)) if R.py_end else None
    o_lbl = _T(R, "socie.balance_at", date=long_date(py_start)) if py_start else _T(R, "socie.no_change")
    pyc, cyc = _T(R, "socie.balance_at", date=ctx["py_end_long"]), _T(R, "socie.balance_at", date=ctx["fy_end_long"])
    src = {"k": "sheet", "sheet": "Equity_Movements"}
    blocks = [dict(t="h2", text=_T(R, "socie.esc"), edit={"k": "txt", "key": "socie.esc"})]
    nochg = _T(R, "socie.no_change")
    pri, rst = set(so.get("prior_labels", [])), so.get("restated_label", "")

    def esc_part(opening, moves):
        out, run = [], opening
        for m, v in moves:
            out.append({"cells": [m, _f(R, v)], "indent": 1})
            run += v
            if m in pri and rst:
                out.append({"cells": [rst, _f(R, run)], "style": "bold"})
        return out or [{"cells": [nochg, _f(R, 0)], "indent": 1}]
    rows = [{"cells": [o_lbl, _f(R, so["esc_open_py"])], "style": "bold"}]
    rows += esc_part(so["esc_open_py"], so["esc_moves"]["PY"])
    rows.append({"cells": [pyc, _f(R, so["esc_close_py"])], "style": "total"})
    rows += esc_part(so["esc_close_py"], so["esc_moves"]["CY"])
    rows.append({"cells": [cyc, _f(R, so["esc_calc_cy"])], "style": "grand"})
    blocks.append({"t": "table", "cols": _cols((0.7, "L"), (0.3, "R")), "header": [["Particulars", "Amount"]], "rows": rows, "src": src})
    comps = so["components"]
    n = len(comps) + 2
    lw = 0.24
    cw = (1 - lw) / (n - 1)
    cols = _cols((lw, "L"), *[(cw, "R")] * (n - 1))

    def line(label, vals, style=None, indent=0):
        return {"cells": [label] + [_f(R, vals[c]) for c in comps] + [_f(R, sum(vals[c] for c in comps))], "style": style, "indent": indent}

    def oe_part(opening, moves):
        out, run = [], dict(opening)
        for m, v in moves:
            out.append(line(m, v, indent=1))
            run = {c: run[c] + v[c] for c in comps}
            if m in pri and rst:
                out.append(line(rst, run, "bold"))
        return out
    rows = [line(o_lbl, so["open_py"], "bold")]
    rows += oe_part(so["open_py"], so["mv_py"])
    rows.append(line(pyc, so["close_py"], "total"))
    rows += oe_part(so["close_py"], so["mv_cy"])
    rows.append(line(cyc, so["close_cy"], "grand"))
    blocks += [dict(t="h2", text=_T(R, "socie.oe"), edit={"k": "txt", "key": "socie.oe"}),
               {"t": "table", "cols": cols, "header": [["Particulars"] + comps + ["Total"]], "rows": rows, "font_scale": 0.78, "src": src}]
    return blocks


def cashflow_table(R):
    style = {"section": "heading", "heading": "group", "subtotal": "total", "total": "total", "net": "grand", "close": "grand"}
    rows = []
    for r in R.cashflow:
        cells = [r["label"], "" if r["CY"] is None else _f(R, r["CY"]), "" if r["PY"] is None else _f(R, r["PY"])]
        rows.append({"cells": cells, "style": style.get(r["kind"]), "indent": 1 if r["kind"] == "row" and r["code"] not in ("CF_OPEN",) else 0,
                     "lbl": r["label"]})
    return {"t": "table", "cols": _cols((0.64, "L"), (0.18, "R"), (0.18, "R")),
            "header": [["Particulars", R.period_labels["PL"]["CY"], R.period_labels["PL"]["PY"]]], "rows": rows, "font_scale": 0.92, "compact": True,
            "src": {"k": "sheet", "sheet": "CF_Inputs"}}


def note_blocks(R, n, pack):
    key = n["statement"]
    head = [["Particulars", R.period_labels[key]["CY"], R.period_labels[key]["PY"]]]
    out = [{"t": "h2", "text": f"{n['no']}. {n['title']}", "edit": {"k": "note", "key": n["group"]}}]
    if n["special"] != "eps":
        rows = []
        multi = len(n["codes"]) > 1
        for code in n["codes"]:
            ln = R.lines[code]
            live = [x for x in ln["subs"] if abs(x["CY"]) > 0 or abs(x["PY"]) > 0]
            if multi and len(live) == 1:
                v = R["values"][code]
                rows.append({"cells": [live[0]["label"], _f(R, v["CY"]), _f(R, v["PY"])], "indent": 1,
                             "edit": {"k": "row", "line": code, "label": live[0]["label"], "note": n["group"]},
                             "num": {"k": "num", "line": code, "label": live[0]["label"]}})
                continue
            if multi:
                rows.append({"cells": [ln["item"]["label"], "", ""], "style": "bold", "edit": {"k": "face", "code": code}})
            for s in ln["subs"]:
                if abs(s["CY"]) > 0 or abs(s["PY"]) > 0:
                    rows.append({"cells": [s["label"], _f(R, s["CY"]), _f(R, s["PY"])], "indent": 1,
                                 "edit": {"k": "row", "line": code, "label": s["label"], "note": n["group"]},
                                 "num": {"k": "num", "line": code, "label": s["label"]}})
            v = R["values"][code]
            tl = "Total" if not multi else f"Total - {ln['item']['label'].split(':')[-1].strip()}"
            rows.append({"cells": [tl, _f(R, v["CY"]), _f(R, v["PY"])], "style": "total", "lbl": "Total", "num": {"k": "num", "code": code}})
        if multi:
            rows.append({"cells": ["Total", _f(R, sum(R["values"][c]["CY"] for c in n["codes"])), _f(R, sum(R["values"][c]["PY"] for c in n["codes"]))],
                         "style": "grand", "lbl": "Total", "num": {"k": "num", "codes": list(n["codes"])}})
        out.append({"t": "table", "cols": _cols((0.64, "L"), (0.18, "R"), (0.18, "R")), "header": head, "rows": rows})
    sp = n["special"]
    if n.get("text"):
        out += _paras(n["text"], R.ctx, small=True, edit={"k": "note", "key": n["group"]})
    if sp == "ppe" and any(R.ppe.values()):
        out += ppe_blocks(R)
    elif sp == "ageing":
        for ag in R.ageing:
            if ag["group"] == n["group"]:
                out += ageing_blocks(R, ag)
    elif sp == "share_capital":
        out += share_blocks(R)
    elif sp == "eps":
        out += eps_blocks(R)
    for i, a in enumerate(R.note_attachments.get(n["group"], []), 1):
        ed = {"k": "disc", "ix": a.get("ix")}
        out += [{"t": "p", "text": f"{n['no']}.{i} {fill(a['title'], R.ctx)}", "bold": True, "edit": ed}] + _paras(a["text"], R.ctx, edit=ed)
        if a.get("table"):
            out.append(dict(custom_table(a["table"]), edit=ed))
    return out


def custom_table(tbl):
    cols, rows = tbl.get("columns", []), tbl.get("rows", [])
    n = max(len(cols), 1)
    w0 = 0.5 if n <= 3 else 0.34 if n <= 5 else 0.26
    rest = (1 - w0) / max(n - 1, 1)

    def numeric(i):
        allv = [str(r[i]).strip() for r in rows if i < len(r) and str(r[i]).strip()]
        vals = [v for v in allv if v != "-"]
        if allv and not vals:
            return True  # a column of dashes is an empty amount column
        return bool(vals) and sum(bool(re.fullmatch(r"\(?-?[\d,]+(\.\d+)?\)?%?", v)) for v in vals) >= len(vals) / 2
    spec = [(w0, "L")] + [(rest, "R" if numeric(i) else "L") for i in range(1, n)]
    body = []
    for r in rows:
        cells = [("" if c is None else str(c)) for c in list(r) + [""] * (n - len(r))][:n]
        low = cells[0].lower()
        style = "total" if low.startswith("total") or low.startswith("closing") or low.startswith("obligation at the end") \
            or low.startswith("income tax expense recognised") or low.startswith("net debt") and "ratio" not in low else None
        body.append({"cells": cells, "style": style})
    return {"t": "table", "cols": _cols(*spec), "header": [cols], "rows": body, "font_scale": 0.92 if n > 3 else 1}


def ppe_blocks(R):
    """Illustrative (Big 4) layout: asset classes as columns, movements as rows, comparative year first."""
    classes = [r["class"] for r in (R.ppe["CY"] or R.ppe["PY"])]
    if not classes:
        return []
    by = {y: {r["class"]: r for r in R.ppe[y]} for y in ("CY", "PY")}

    def row(label, y, key, style=None, sign=1, indent=1):
        vals = [sign * by[y][c][key] if c in by[y] else 0.0 for c in classes]
        return {"cells": [label] + [_f(R, v) for v in vals] + [_f(R, sum(vals))], "style": style, "indent": 0 if style else indent}
    py0 = R.py_end.replace(year=R.py_end.year - 1) if R.py_end else None
    d0 = f"At {long_date(py0)}" if py0 else "Opening"
    dpy, dcy = f"At {R.ctx['py_end_long']}", f"At {R.ctx['fy_end_long']}"
    rows = [{"cells": ["Gross carrying amount"] + [""] * (len(classes) + 1), "style": "heading"}]
    has_py = bool(R.ppe["PY"])
    if has_py:
        rows += [row(d0, "PY", "Gross Opening", "bold"), row("Additions", "PY", "Additions"), row("Disposals", "PY", "Disposals", sign=-1),
                 row(dpy, "PY", "Gross Closing", "total")]
    else:
        rows.append(row(dpy, "CY", "Gross Opening", "bold"))
    rows += [row("Additions", "CY", "Additions"), row("Disposals", "CY", "Disposals", sign=-1), row(dcy, "CY", "Gross Closing", "total"),
             {"cells": ["Accumulated depreciation"] + [""] * (len(classes) + 1), "style": "heading"}]
    if has_py:
        rows += [row(d0, "PY", "Dep Opening", "bold"), row("Charge for the year", "PY", "Dep For Year"),
                 row("Eliminated on disposals", "PY", "Dep On Disposals", sign=-1), row(dpy, "PY", "Dep Closing", "total")]
    rows += [row("Charge for the year", "CY", "Dep For Year"), row("Eliminated on disposals", "CY", "Dep On Disposals", sign=-1),
             row(dcy, "CY", "Dep Closing", "total"), {"cells": ["Net carrying amount"] + [""] * (len(classes) + 1), "style": "heading"},
             row(dcy, "CY", "Net", "grand")]
    if has_py:
        rows.append(row(dpy, "PY", "Net", "grand"))
    n = len(classes) + 1
    w0 = 0.24
    return [_tx(R, "ppe.title", bold=True),
            {"t": "table", "cols": _cols((w0, "L"), *[((1 - w0) / n, "R")] * n), "header": [["Particulars"] + classes + ["Total"]],
             "rows": rows, "font_scale": 0.8 if n > 6 else 0.88, "src": {"k": "sheet", "sheet": "PPE_Movement"}}]


def ageing_blocks(R, ag):
    out = []
    for y in ("CY", "PY"):
        yr = ag["years"][y]
        if not yr["rows"]:
            continue
        rows = [{"cells": [r["category"]] + [_f(R, v) for v in r["values"]] + [_f(R, r["total"])]} for r in yr["rows"]]
        rows.append({"cells": ["Total"] + [_f(R, sum(r["values"][i] for r in yr["rows"])) for i in range(len(ag["buckets"]))] + [_f(R, yr["total"])],
                     "style": "total"})
        n = len(ag["buckets"]) + 1
        out += [{"t": "p", "text": f"{ag['title']} - {_lc(R.period_labels['BS'][y])} {_T(R, 'ageing.suffix')}", "bold": True,
                 "edit": {"k": "txt", "key": "ageing.suffix"}},
                {"t": "table", "cols": _cols((0.28, "L"), *[(0.72 / n, "R")] * n), "header": [["Particulars"] + ag["buckets"] + ["Total"]],
                 "rows": rows, "font_scale": 0.85, "src": {"k": "sheet", "sheet": ag.get("sheet", "")}}]
    return out


def share_blocks(R):
    sc, cur = R.share_capital, R.currency
    fv = fmt(sc["face_value"], 2, blank_zero=False)
    ex = {"authorised_shares": fmt(sc["authorised_shares"], 0), "face_value": fv, "shares_cy": fmt(sc["shares"]["CY"], 0),
          "shares_py": fmt(sc["shares"]["PY"], 0), "currency": cur}
    out = []
    rows = [{"cells": [_T(R, "share.authorised", **ex), _f(R, sc["authorised_amount"]), _f(R, sc["authorised_amount"])],
             "edit": {"k": "txt", "key": "share.authorised"}},
            {"cells": [_T(R, "share.issued", **ex), _f(R, sc["issued_amount"]["CY"]), _f(R, sc["issued_amount"]["PY"])], "style": "total",
             "edit": {"k": "txt", "key": "share.issued"}}]
    out += [_tx(R, "share.title", bold=True),
            {"t": "table", "cols": _cols((0.64, "L"), (0.18, "R"), (0.18, "R")),
             "header": [["Particulars", R.period_labels["BS"]["CY"], R.period_labels["BS"]["PY"]]], "rows": rows, "src": {"k": "company"}}]
    big = [h for h in sc["holders"] if h["pct_CY"] > 5 or h["pct_PY"] > 5]
    if big:
        rows = [{"cells": [h["name"], fmt(h["CY"], 0), f"{h['pct_CY']:.2f}%", fmt(h["PY"], 0), f"{h['pct_PY']:.2f}%"]} for h in big]
        out += [_tx(R, "share.holders_title", bold=True),
                {"t": "table", "cols": _cols((0.4, "L"), (0.15, "R"), (0.15, "R"), (0.15, "R"), (0.15, "R")),
                 "header": [["Name of shareholder", "No. of shares (CY)", "% holding (CY)", "No. of shares (PY)", "% holding (PY)"]], "rows": rows,
                 "src": {"k": "sheet", "sheet": "Shareholding"}}]
    pro = [h for h in sc["holders"] if h["promoter"]]
    if pro:
        rows = [{"cells": [h["name"], fmt(h["CY"], 0), f"{h['pct_CY']:.2f}%", f"{h['change']:+.2f}%"]} for h in pro]
        out += [_tx(R, "share.promoters_title", bold=True),
                {"t": "table", "cols": _cols((0.46, "L"), (0.18, "R"), (0.18, "R"), (0.18, "R")),
                 "header": [["Promoter name", "No. of shares", "% of total shares", "% change during the year"]], "rows": rows,
                 "src": {"k": "sheet", "sheet": "Shareholding"}}]
    out.append(dict(t="p", text=_T(R, "share.rights", **ex), small=True, edit={"k": "txt", "key": "share.rights"}))
    return out


def eps_blocks(R):
    co, k = R.company, R.layout_keys
    rows = [{"cells": [f"Profit for the year ({R.currency} {R.unit.lower()})", _f(R, R['values'][k['pat']]['CY']), _f(R, R['values'][k['pat']]['PY'])]},
            {"cells": ["Weighted average number of equity shares - basic", fmt(float(co.get("Weighted Average Shares CY") or 0), 0), fmt(float(co.get("Weighted Average Shares PY") or 0), 0)]},
            {"cells": ["Weighted average number of equity shares - diluted", fmt(float(co.get("Diluted Weighted Average Shares CY") or 0), 0), fmt(float(co.get("Diluted Weighted Average Shares PY") or 0), 0)]}]
    for it_code, lab in (("PL_EPS_BASIC", "Basic earnings per share"), ("PL_EPS_DILUTED", "Diluted earnings per share")):
        if it_code in R["values"]:
            rows.append({"cells": [f"{lab} ({R.currency})", fmt(R['values'][it_code]['CY'], 2), fmt(R['values'][it_code]['PY'], 2)], "style": "total"})
    rows.append({"cells": [f"Face value per share ({R.currency})", fmt(float(co.get('Face Value per Share') or 0), 2), fmt(float(co.get('Face Value per Share') or 0), 2)]})
    return [{"t": "table", "cols": _cols((0.64, "L"), (0.18, "R"), (0.18, "R")),
             "header": [["Particulars", R.period_labels["PL"]["CY"], R.period_labels["PL"]["PY"]]], "rows": rows, "src": {"k": "company"}}]


def ratio_blocks(R, thr):
    rows = []
    for r in R.ratios:
        f = (lambda v: "N.A." if v is None else f"{v:,.2f}{'%' if r['unit'] == '%' else ''}")
        why = str(r.get("explanation") or "").strip() or (_T(R, "ratios.missing") if r["needs_reason"] else _T(R, "ratios.not_applicable"))
        ed = {"k": "ratio", "name": r["name"]}
        rows.append({"cells": [r["name"], r["num_label"], r["den_label"], f(r["CY"]), f(r["PY"]),
                               "N.A." if r["variance"] is None else f"{r['variance']:.2f}%", why],
                     "cell_edit_override": [None, None, None, None, None, None, ed]})
    return [{"t": "h2", "text": f"{R.ratio_note_no}. {_T(R, 'ratios.title')}", "edit": {"k": "txt", "key": "ratios.title"}},
            {"t": "table", "cols": _cols((0.15, "L"), (0.15, "L"), (0.15, "L"), (0.09, "R"), (0.09, "R"), (0.09, "R"), (0.28, "L")),
             "header": [["Ratio", "Numerator", "Denominator", "Current year", "Previous year", "Variance", _T(R, "ratios.reason_head", threshold=thr)]],
             "rows": rows, "font_scale": 0.8, "src": {"k": "sheet", "sheet": "Ratio_Explanations"}}]


# ------------------------------------------------------------------------------------------------ the whole document
def prepare(R, pack, cfg):
    """Puts the company's wording, look and number format on R (used by every block builder)."""
    st = style(pack, cfg)
    R["doc_style"] = st
    R["doc_texts"] = texts(pack, cfg)
    R["doc_ctx"] = doc_ctx(R)
    R["numfmt"] = {"brackets": str(st.get("negatives", "(")).startswith("("), "zero": st.get("zero", "-")}
    R["layout_keys"] = cfg["layout"]["keys"]
    return st


def plan(pack, cfg, sections=None):
    """Ordered list of what goes in the set: [{key, report, kind: app|reserve|attach, section (app name), pages, numbering, start,
    style, index, attachment}]. sections (names) = only those app sections (previews / partial exports)."""
    rs = report_set(pack, cfg)
    app = cfg["report_set"]["app_sections"]
    out = []
    for _, r in rs.iterrows():
        if sections is not None:
            if r["Key"] in app and app[r["Key"]] in sections:
                out.append(_plan_row(r, app))
            continue
        if str(r["Include"]).lower() != "yes":
            continue
        out.append(_plan_row(r, app))
    return out


def _plan_row(r, app):
    src = str(r["Source"]).lower()
    kind = "app" if r["Key"] in app and src.startswith("app") else ("attach" if src.startswith("attach") and r.get("Attachment") else "reserve")
    return {"key": r["Key"], "report": r["Report"], "kind": kind, "section": app.get(r["Key"], r["Report"]), "pages": int(r["Pages"] or 0),
            "numbering": r["Numbering"] or "Continue", "start": int(r["Start"] or 1), "style": r["Style"] or "1",
            "index": str(r["In index"]).lower() == "yes", "attachment": r.get("Attachment", "")}


def build_document(R, pack, cfg, sections=None):
    """sections: None = the company's report set (Report set & pages); a list of section names = only those (preview / partial)."""
    st = prepare(R, pack, cfg)
    ctx, co = R.ctx, R.company
    nar = pack["Narratives"].copy()
    nar = nar[nar.get("Hidden", pd.Series("", index=nar.index)).astype(str).str.lower() != "yes"]
    nar["Type"] = nar["Type"].str.strip().str.lower()
    nar = nar.sort_values(["Type", "Order"])
    L = cfg["layout"]["statements"]
    plan_rows = plan(pack, cfg, sections)

    def board():
        br = pack["Board_Report"].sort_values("Order")
        br = br[br.get("Hidden", pd.Series("", index=br.index)).astype(str).str.lower() != "yes"]
        blocks = [{"t": "doc_title", "text": _T(R, "board.title"), "edit": {"k": "txt", "key": "board.title"}}]
        for i, (bix, r) in enumerate(br.iterrows(), 1):
            content = str(r["Content"] or "")
            ed = {"k": "br", "ix": bix}
            blocks.append({"t": "h2", "text": f"{i}. {r['Section']}", "edit": ed})
            for part in content.split("\n"):
                if part.strip() == "[[FINANCIAL_SUMMARY]]":
                    k, v = cfg["layout"]["keys"], R["values"]
                    items = cfg["layout"].get("board_summary") or [
                        ["Revenue from operations", "revenue"], ["Other income", "other_income"], ["Total income", "total_income"],
                        ["Total expenses", "total_expenses"], ["Profit before tax", "pbt"], ["Tax expense", "tax"], ["Profit for the year", "pat"],
                        ["Other comprehensive income", "oci"], ["Total comprehensive income", "tci"]]
                    rows = [{"cells": [lab, _f(R, v[k[kk]]["CY"]), _f(R, v[k[kk]]["PY"])], "style": "total" if kk in ("pat", "tci") else None,
                             "num": {"k": "num", "code": k[kk]}} for lab, kk in items]
                    blocks.append({"t": "table", "cols": _cols((0.6, "L"), (0.2, "R"), (0.2, "R")),
                                   "header": [[f"Particulars ({R.currency} {R.unit.lower()})", R.ctx["fy_label"] or "Current year", "Previous year"]],
                                   "rows": rows, "edit": ed})
                elif part.strip() == "[[DRS]]":
                    for dix, d in nar[nar["Type"] == "drs"].iterrows():
                        blocks += _paras(f"{d['Title']} {d['Text']}", ctx, indent=1, edit={"k": "nar", "ix": dix})
                elif part.strip():
                    blocks += _paras(part, ctx, edit=ed)
        blocks.append(signature(R, board_only=True, with_cfo=False))
        return blocks

    def mrs():
        blocks = []
        for mix, m in nar[nar["Type"] == "mrs"].iterrows():
            blocks += [{"t": "doc_title", "text": fill(m["Title"], ctx), "edit": {"k": "nar", "ix": mix}}] + _paras(m["Text"], ctx, edit={"k": "nar", "ix": mix})
        if blocks:
            blocks.append(signature(R, board_only=True))
        return blocks

    def notes():
        blocks = [stmt_head(R, _T(R, "notes.title"), "notes.title")]
        for cix, c in nar[nar["Type"] == "corporate"].iterrows():
            blocks += [{"t": "h2", "text": f"1. {fill(c['Title'], ctx)}", "edit": {"k": "nar", "ix": cix}}] + _paras(c["Text"], ctx, edit={"k": "nar", "ix": cix})
        pol = nar[nar["Type"] == "policy"]
        if len(pol):
            blocks.append({"t": "h2", "text": f"2. {_T(R, 'notes.policies')}", "edit": {"k": "txt", "key": "notes.policies"}})
            for i, (pix, p) in enumerate(pol.iterrows(), 1):
                ed = {"k": "nar", "ix": pix}
                blocks += [{"t": "p", "text": f"2.{i} {fill(p['Title'], ctx)}", "bold": True, "edit": ed}] + _paras(p["Text"], ctx, edit=ed)
        for n in R.notes:
            blocks.append({"t": "group", "blocks": note_blocks(R, n, pack), "note": n["no"], "title": n["title"]})
        blocks.append({"t": "group", "blocks": ratio_blocks(R, cfg["settings"]["ratio_variance_threshold_pct"]), "note": R.ratio_note_no,
                       "title": _T(R, "ratios.title")})
        for d in R.disclosure_notes:
            ed = {"k": "disc", "ix": d.get("ix")}
            nb = [{"t": "h2", "text": f"{d['no']}. {fill(d['title'], ctx)}", "edit": ed}] + _paras(d["text"], ctx, edit=ed)
            if d.get("table"):
                nb.append(dict(custom_table(d["table"]), edit=ed))
            blocks.append({"t": "group", "blocks": nb, "note": d["no"], "title": fill(d["title"], ctx)})
        if R.get("first_year"):
            blocks.insert(1, _tx(R, "first_year.note", small=True))
        if R.get("short_period"):
            sp = R["short_period"]
            blocks.insert(1, dict(t="p", text=_T(R, "period.note", period_start_long=long_date(sp["start"]), period_months=sp["months"]), small=True,
                                  edit={"k": "txt", "key": "period.note"}))
        blocks.append(signature(R))
        return blocks

    def cover():
        return [{"t": "cover", "company": co.get("Company Name", ""), "title": _T(R, "cover.title"), "subtitle": _T(R, "cover.subtitle"),
                 "lines": [x for x in (_T(R, "cover.cin"), _T(R, "cover.address")) if x.strip(": ")], "logo": st.get("logo", ""),
                 "edit": {"k": "cover"}}]

    makers = {
        "cover": cover,
        "index": lambda: [{"t": "index", "title": _T(R, "index.title"), "page_word": _T(R, "index.page"),
                           "entries": [{"key": p["key"], "title": p["report"]} for p in plan_rows if p["index"]],
                           "notes": str(cfg["report_set"].get("index_notes", "Yes")).lower() == "yes", "edit": {"k": "layout"}}],
        "board": board, "mrs": mrs,
        "bs": lambda: [stmt_head(R, L["BS"]["title"]), statement_table(R, "BS"), _tx(R, "stmt.footer", small=True), signature(R)],
        "pl": lambda: [stmt_head(R, L["PL"]["title"]), statement_table(R, "PL"), _tx(R, "stmt.footer", small=True), signature(R)],
        "socie": lambda: [stmt_head(R, _T(R, "socie.title"), "socie.title")] + socie_blocks(R) + [signature(R)],
        "cf": lambda: [stmt_head(R, cfg["cashflow"]["title"]), cashflow_table(R), _tx(R, "cf.method", small=True), signature(R)],
        "notes": notes,
    }
    doc = [{"t": "doc", "style": st}]
    for p in plan_rows:
        sec = {"t": "section", "text": "" if p["key"] in ("cover", "index") else p["report"], "key": p["key"], "numbering": p["numbering"],
               "start": p["start"], "style": p["style"], "index": p["index"], "report": p["report"]}
        if p["kind"] == "app":
            body = makers[p["key"]]()
            if not body:
                continue
        else:
            body = [{"t": "reserved", "key": p["key"], "report": p["report"], "pages": max(p["pages"], 1), "attachment": p["attachment"],
                     "kind": p["kind"], "title": _T(R, "reserved.title", report=p["report"]), "text": _T(R, "reserved.text", report=p["report"]),
                     "edit": {"k": "layout"}}]
        if len(doc) > 1:
            doc.append({"t": "pb"})
        doc.append(sec)
        doc.extend(body)
    if R.get("first_year"):
        _drop_py(doc, {R.period_labels[k]["PY"] for k in R.period_labels} | {"Previous year", "PY"})
    finalize(doc, R, pack)
    return doc


def finalize(blocks, R, pack):
    """Your wording for table labels (Doc_Text 'lbl:' keys) and click-to-edit information for every cell."""
    over = label_overrides(pack)
    for b in blocks:
        t = b.get("t")
        if t == "group":
            finalize(b["blocks"], R, pack)
            continue
        if t != "table":
            continue
        b["head_std"] = [list(h) for h in b["header"]]
        b["header"] = [[over.get(str(c), c) for c in h] for h in b["header"]]
        b["head_edit"] = [[{"k": "lbl", "key": str(c)} if str(c).strip() and not re.search(r"\d{4}", str(c)) else None for c in h] for h in b["head_std"]]
        own = b.get("edit") if (b.get("edit") or {}).get("k") in ("disc", "br") else None
        src = b.get("src") or own
        for r in b["rows"]:
            cells = r["cells"]
            if not cells:
                continue
            std = r.get("lbl") or cells[0]
            if not r.get("edit"):
                if r.get("lbl") and r["lbl"] in over:
                    cells[0] = cells[0].replace(r["lbl"], over[r["lbl"]])
                elif std in over:
                    cells[0] = over[std]
            first = r.get("edit") or own or ({"k": "lbl", "key": std} if str(std).strip() else None)
            r["cell_edit"] = [first] + [(r.get("num") or src) if str(c).strip() else None for c in cells[1:]]
            for i, e in enumerate(r.get("cell_edit_override") or []):
                if e:
                    r["cell_edit"][i] = e


def _drop_py(blocks, py_heads):
    """First financial year: comparatives are not applicable, so previous-year columns are removed from every table."""
    for b in blocks:
        if b.get("t") == "group":
            _drop_py(b["blocks"], py_heads)
        elif b.get("t") == "table" and b.get("header") and str(b["header"][-1][-1]).strip() in py_heads and len(b["cols"]) > 2:
            w = b["cols"][-1]["w"]
            b["cols"] = b["cols"][:-1]
            b["cols"][0]["w"] += w
            b["header"] = [h[:-1] for h in b["header"]]
            for r in b["rows"]:
                if isinstance(r, dict) and len(r.get("cells", [])) > len(b["cols"]):
                    r["cells"] = r["cells"][:-1]
                elif isinstance(r, list) and len(r) > len(b["cols"]):
                    r.pop()
