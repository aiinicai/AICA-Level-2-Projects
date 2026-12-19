"""Where a mapping row flows: statement, face line, note, row, linked schedule, cash flow classification."""


def flows(cfg, notes=None):
    """{map_id: {Statement, Face line, Note, Note row, Schedule, Cash flow}}. notes: R.notes (adds note numbers)."""
    fl = cfg["flows"]
    items = {it["code"]: (st, it) for st, s in cfg["layout"]["statements"].items() for it in s["items"] if it.get("type") == "line"}
    note_no = {}
    for n in notes or []:
        for c in n["codes"]:
            note_no[c] = n["no"]
    out = {}
    for lf in cfg["master"]["leaves"]:
        code = lf["line_code"]
        st, it = items.get(code, ("", {}))
        kind = "OCI" if code.startswith("PL_OCI") else ("BS_wc" if it.get("cf_wc") else st or "BS")
        d = fl["lines"].get(code) or fl["default"].get(kind, {})
        no = note_no.get(code)
        out[lf["id"]] = {"Statement": {"BS": "Balance Sheet", "PL": "Profit and Loss"}.get(st, st) if kind != "OCI" else "Other comprehensive income",
                         "Face line": it.get("label", lf.get("face_line", "")),
                         "Note": f"{no}. {lf['note']}" if no else lf["note"],
                         "Note row": lf["row"] + (f" › {lf['detail']}" if lf.get("detail") else ""),
                         "Schedule": d.get("schedule", ""), "Cash flow": d.get("cash_flow", "")}
    return out
