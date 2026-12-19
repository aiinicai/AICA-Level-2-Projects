"""Shared library (all companies): custom mapping rows, custom face line items and custom note / disclosure formats.
Stored in the local database; merged into the configuration at run time so every screen, the engine and all outputs use them."""
import copy
import re

KIND_ROW, KIND_LINE, KIND_FORM, KIND_EDIT = "lib_row", "lib_line", "lib_form", "lib_edit"
EDIT_FIELDS = ("row", "keywords", "line_code", "hidden", "cf_class", "flow", "detail", "description", "order", "tax_class")
# worked out from the statement line and cash flow row on every load (always consistent with what the statements do - never typed)
DERIVED = ("cnc", "cf_section", "socie_column", "socie_movement")


def _items(store, kind):
    return [store.get_template(kind, n) for n in store.templates(kind)]


def in_scope(item, cid=None, fy=None):
    """A library item applies to a company when it is for all companies, for that company, or for a list that includes it -
    and only from the year it was made in (earlier years keep the mapping and notes they were prepared with)."""
    if not item:
        return False
    comps = item.get("companies")
    if comps is None and item.get("company"):
        comps = [item["company"]]
    if comps is not None and cid is not None and cid not in comps:
        return False
    start = (item.get("from") or {}).get(str(cid)) if cid is not None else None
    if start and fy and str(fy)[:10] < str(start)[:10]:
        return False
    to = item.get("to") or {}
    end = to.get(str(cid), to.get("*")) if cid is not None else to.get("*")
    return not (end and (fy is None or str(fy)[:10] >= str(end)[:10]))  # deleted / retired from that year onwards


def edit_target(name):
    """'row:N12.03|2' -> 'row:N12.03' (several scoped edits of one item can exist side by side)."""
    return name.split("|", 1)[0]


def effective_cfg(base, store, cid=None, fy=None, extra=None):
    """extra: {kind: [items]} not yet saved (impact preview of a change)."""
    cfg = copy.deepcopy(base)
    extra = extra or {}
    def merged(k):  # an unsaved item replaces the saved one with the same id (preview of a change or deletion)
        key = "code" if k == KIND_LINE else "id"
        out = {x.get(key): x for x in _items(store, k) if x}
        out.update({x.get(key): x for x in extra.get(k, [])})
        return list(out.values())
    items = {k: merged(k) for k in (KIND_LINE, KIND_ROW, KIND_FORM)}
    lines = [x for x in items[KIND_LINE] if in_scope(x, cid, fy)]
    rows = [r for r in items[KIND_ROW] if in_scope(r, cid, fy)]
    forms = [f for f in items[KIND_FORM] if in_scope(f, cid, fy)]
    lay = cfg["layout"]
    custom_notes = {}
    edits = [(n, store.get_template(KIND_EDIT, n)) for n in store.templates(KIND_EDIT)] + [(e["_key"], e) for e in extra.get(KIND_EDIT, [])]
    edits = sorted([(edit_target(n), e) for n, e in edits if in_scope(e, cid, fy)], key=lambda x: str(x[1].get("_ts", "")))
    _apply_edits(cfg, edits)
    # 1. custom face line items (inserted after an existing line, added to the same totals)
    for ln in lines:
        items = lay["statements"][ln["statement"]]["items"]
        pos = next((i for i, it in enumerate(items) if it.get("code") == ln["insert_after"]), None)
        if pos is None:
            continue
        prev = items[pos]
        item = {"type": "line", "code": ln["code"], "label": ln["label"], "nature": ln["nature"], "custom": True}
        if prev.get("group"):
            item["group"] = prev["group"]
        if ln.get("cf_wc"):
            item["cf_wc"] = True
        items.insert(pos + 1, item)
        for it in items:
            if it.get("type") == "total" and ln["insert_after"] in [f.lstrip("-") for f in it["formula"]]:
                sign = "-" if f"-{ln['insert_after']}" in it["formula"] else ""
                it["formula"].append(sign + ln["code"])
        lay["notes"][ln["code"]] = {"title": ln.get("note_title") or ln["label"]}
        custom_notes[ln["code"]] = ("C" + ln["code"].split("CUST")[-1] if "CUST" in ln["code"] else ln["code"], ln.get("note_title") or ln["label"])
    # 2. custom mapping rows
    face = {it["code"]: it for s in lay["statements"].values() for it in s["items"] if it.get("type") == "line"}
    note_title = {x["line_code"]: (x["note_id"], x["note"]) for x in cfg["master"]["leaves"]}
    note_title.update(custom_notes)
    for r in rows:
        if r["line_code"] not in face:
            continue
        nid, ntitle = note_title.get(r["line_code"], (r["id"].split(".")[0], face[r["line_code"]].get("label")))
        dlab = {"Gross": "Gross", "Accumulated depreciation": "Acc. depreciation"}.get(r.get("detail", ""), "")
        cfg["master"]["leaves"].append({
            "id": r["id"], "section": "Custom", "note_id": nid, "note": ntitle, "line_code": r["line_code"], "face_line": face[r["line_code"]]["label"],
            "row": r["row"], "detail": r.get("detail", ""), "normal": "Dr" if face[r["line_code"]]["nature"] == "debit" else "Cr",
            "label": f"{r['id']} · {r['row']}" + (f" › {dlab}" if dlab else "") + f"  ·  {ntitle}  (custom)",
            "keywords": r.get("keywords", ""), "examples": r.get("examples", ""), "description": r.get("description", "Custom row"), "custom": True,
            **{k: r[k] for k in ("cf_section", "cnc", "tax_class", "socie_column", "socie_movement", "cf_class") if r.get(k)}})
    # 3. custom note / disclosure formats (+ optional checklist question)
    for f in forms:
        f = dict(f)
        if f.get("question_text"):
            qid = "Q_" + f["id"]
            cfg["forms"]["questions"].append({"id": qid, "section": "Custom", "question": f["question_text"], "help": "Custom note / disclosure",
                                              "default": "Yes"})
            f["question"] = qid
        else:
            f["question"] = f.get("question") or ""
        f["custom"] = True
        cfg["forms"]["forms"].append(f)
    derive_attributes(cfg)
    return cfg


def next_id(prefix, existing):
    n = 1
    while f"{prefix}{n:02d}" in existing:
        n += 1
    return f"{prefix}{n:02d}"


def slug(s):
    return re.sub(r"[^A-Z0-9]+", "_", str(s).upper()).strip("_")[:24]


def new_row_id(cfg, line_code):
    """Custom row id under the note of that line, e.g. N12.C01."""
    leaves = cfg["master"]["leaves"]
    nid = next((x["note_id"] for x in leaves if x["line_code"] == line_code), "C" + line_code.split("CUST")[-1])
    existing = {x["id"] for x in leaves}
    return next_id(f"{nid}.C", existing)


def new_line_code(cfg, statement):
    existing = {it.get("code") for s in cfg["layout"]["statements"].values() for it in s["items"]}
    return next_id(f"{statement}_CUST", existing)


def new_form_id(cfg, title):
    existing = {f["id"] for f in cfg["forms"]["forms"]}
    base = "LC_" + slug(title)
    return base if base not in existing else next_id(base + "_", existing)


def _apply_edits(cfg, edits):
    """Edits of standard (and own) items, kept apart from the shipped files so 'Reset to standard' just deletes the edit.
    Keys: 'row:<map id>' (mapping row), 'note:<note id>' (note title), 'form:<form id>' (disclosure title / switching question)."""
    leaves = cfg["master"]["leaves"]
    face = {it["code"]: it for s in cfg["layout"]["statements"].values() for it in s["items"] if it.get("type") == "line"}
    by_line = {}
    for x in leaves:
        by_line.setdefault(x["line_code"], x)
    for key, e in (edits.items() if isinstance(edits, dict) else edits):
        kind, _, ident = key.partition(":")
        if kind == "row":
            x = next((x for x in leaves if x["id"] == ident), None)
            if not x:
                continue
            for f in EDIT_FIELDS:
                if f in e and f != "line_code":
                    x[f] = e[f]
            if e.get("line_code") and e["line_code"] in face and e["line_code"] != x["line_code"]:
                tgt = by_line.get(e["line_code"])
                x.update(line_code=e["line_code"], face_line=face[e["line_code"]]["label"],
                         normal="Dr" if face[e["line_code"]]["nature"] == "debit" else "Cr")
                if tgt:
                    x.update(note_id=tgt["note_id"], note=tgt["note"], section=tgt["section"])
            x["label"] = f"{x['id']} · {x['row']}" + (f" › {x['detail']}" if x.get("detail") else "") + f"  ·  {x['note']}" + ("  (edited)" if e else "")
        elif kind == "note":
            for x in leaves:
                if x["note_id"] == ident and e.get("title"):
                    x["note"] = e["title"]
                    grp = face.get(x["line_code"], {}).get("note_group") or x["line_code"]
                    cfg["layout"]["notes"].setdefault(grp, {})["title"] = e["title"]
        elif kind == "form":
            f = next((f for f in cfg["forms"]["forms"] if f["id"] == ident), None)
            if f and e.get("retired"):
                cfg["forms"]["forms"].remove(f)
            elif f:
                f.update({k: v for k, v in e.items() if k in ("title", "question", "attach_to", "text", "columns", "rows", "ties", "kind", "when",
                                                               "ref")})
    cfg["master"]["leaves"] = sorted([x for x in leaves if not x.get("hidden")],
                                     key=lambda x: (x["note_id"], float(x.get("order", 0) or 0)))
    # keep the original order where no order was set (stable sort on note only)


def derive_attributes(cfg):
    """Current / non-current, cash flow section and SOCIE column / movement of every mapping row, worked out from the layouts:
    the section total that contains the row's line (settings: section_totals), the cash flow row chosen for it, and the equity part."""
    from .cashflow import wc_lines
    lay = cfg["layout"]
    sect = {}
    for s in lay["statements"].values():
        for it in s["items"]:
            if it.get("type") == "total":
                for f in it.get("formula", []):
                    sect.setdefault(f.lstrip("-"), it["code"])
    lab = cfg["settings"].get("section_totals", {})
    wc = {it["code"] for it in wc_lines(lay)}
    cf_lab = {r["code"]: sec["label"].split(".", 1)[-1].strip() for sec in cfg["cashflow"]["sections"] for r in sec["rows"] if r.get("code")}
    cash = cfg["cashflow"].get("cash_line")
    for x in cfg["master"]["leaves"]:
        ln = x["line_code"]
        part = lab.get(sect.get(ln, ""), "")
        x["cnc"] = "Not applicable (P&L)" if ln.startswith("PL_") else (part or "Outside current / non-current")
        if ln.startswith("PL_OCI"):
            x["cf_section"] = "Not a cash flow (OCI)"
        elif x.get("cf_class"):
            x["cf_section"] = f"{cf_lab.get(x['cf_class'], '')} - {x['cf_class']}".strip(" -")
        elif ln.startswith("PL_"):
            x["cf_section"] = "Operating - through profit before tax"
        elif ln == cash:
            x["cf_section"] = "Cash and cash equivalents"
        elif ln in wc:
            x["cf_section"] = "Operating - working capital"
        elif part == "Equity":
            x["cf_section"] = "Equity - through SOCIE / financing"
        else:
            x["cf_section"] = "Investing / financing / non-cash - by movement"
        x["socie_column"] = x["row"] if part == "Equity" else ""
        x["socie_movement"] = x.get("detail", "") if part == "Equity" else ""
