"""Generic indirect-method cash flow builder driven by config/layouts/cashflow_indirect.json."""


def wc_lines(layout):
    out = []
    for st in layout["statements"].values():
        for it in st["items"]:
            if it.get("type") == "line" and it.get("cf_wc"):
                out.append(it)
    return out


def build_cf_rows(cf_cfg, layout, get, show_wc=lambda code: True):
    """get(kind, code, row) -> value. kind in line/subhead/wc/input/opening.
    Returns list of rows: {kind, code, label, value}."""
    rows, net = [], 0.0
    for sec in cf_cfg["sections"]:
        rows.append({"kind": "section", "code": sec["code"], "label": sec["label"], "value": None})
        running = 0.0
        for r in sec["rows"]:
            if r.get("type") == "heading":
                rows.append({"kind": "heading", "code": "", "label": r["label"], "value": None})
            elif r.get("type") == "subtotal":
                rows.append({"kind": "subtotal", "code": r["code"], "label": r["label"], "value": running})
            elif r.get("source") == "wc":
                for it in wc_lines(layout):
                    if not show_wc(it["code"]):
                        continue
                    prefix = r["asset_prefix"] if it["nature"] == "debit" else r["liability_prefix"]
                    label = it.get("cf_label") or it["label"][0].lower() + it["label"][1:]
                    label = f"{prefix} {label}"
                    v = get("wc", it["code"], it)
                    running += v
                    rows.append({"kind": "row", "code": "WC:" + it["code"], "label": label, "value": v})
            else:
                v = get(r["source"], r["code"], r)
                running += v
                rows.append({"kind": "row", "code": r["code"], "label": r["label"], "value": v})
        rows.append({"kind": "total", "code": sec["code"], "label": sec["total_label"], "value": running})
        net += running
    opening = get("opening", cf_cfg["opening_cash_code"], None)
    rows.append({"kind": "net", "code": "CF_NET", "label": cf_cfg["net_label"], "value": net})
    rows.append({"kind": "row", "code": "CF_OPEN", "label": cf_cfg["opening_label"], "value": opening})
    rows.append({"kind": "close", "code": "CF_CLOSE", "label": cf_cfg["closing_label"], "value": net + opening})
    return rows
