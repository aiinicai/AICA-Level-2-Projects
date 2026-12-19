"""Note builder: create or edit a note / disclosure in five steps - what and where (with its impact on the statements),
structure (rows, where each figure comes from, their attributes), when it appears, live preview, save.
Built-in notes are edited as overrides (Reset to standard deletes the override); own notes live in the Library."""
import html

from nicegui import ui

from engine.coa import cf_options
from engine.library import KIND_EDIT, KIND_FORM, KIND_LINE, KIND_ROW, new_form_id, new_line_code, new_row_id

from .dialogs import face_lines, line_label
from .shell import refresh
from .state import STATE

TYPES = {"account": "Account-based (amounts from GLs)", "table": "Input table", "movement": "Movement schedule",
         "ageing": "Ageing schedule", "text": "Text only", "policy": "Accounting policy"}
COLS = {"table": "Particulars, Current year, Previous year", "movement": "Particulars, Opening balance, Additions, Utilised / reversed, Closing balance",
        "ageing": "Particulars, < 1 year, 1-2 years, 2-3 years, > 3 years, Total", "account": "Particulars, Current year, Previous year",
        "text": "", "policy": ""}
SOURCES = ["Accounts (mapped GLs)", "Typed in", "Linked to a statement line", "Total of rows above"]


def impact_of(kind, line_code, wc=False, cf_codes=()):
    """What a note feeds, worked out from where it sits - never typed."""
    if kind != "account":
        return ["Notes / disclosures"]
    if not line_code:
        return []
    out = []
    if line_code.startswith("PL_OCI"):
        out += ["OCI", "Total comprehensive income", "Changes in equity (OCI)"]
    elif line_code.startswith("PL_"):
        out += ["Profit and Loss", "Profit before tax", "Cash flow (operating, through profit)", "EPS"]
    else:
        out += ["Balance Sheet"]
        if any(cf_codes):
            out += ["Cash flow rows " + ", ".join(sorted({c for c in cf_codes if c}))]
        out += ["Cash flow (working capital)"] if wc else (["Cash flow (by movement)"] if not any(cf_codes) else [])
        if line_code in ("BS_ESC", "BS_OE", "BS_IEE"):
            out += ["Changes in equity"]
    return out + ["Note table", "Casting checks", "Excel / Word / PDF"]


def note_builder(form=None, after=None):
    """form: an existing note form (built-in or own) to edit, or None to create."""
    cfg = STATE.cfg
    edit = form is not None
    own = bool(form and form.get("custom"))
    lines = {it["code"]: line_label(it["code"]) for _, it in face_lines()}
    cfo = cf_options(cfg)
    cf_code = {v: k for k, v in cfo.items()}
    notes = {n["group"]: f"Inside note {n['no']}. {n['title']}" for n in (STATE.R.notes if STATE.R else [])}
    st = {"rows": [], "type": (form or {}).get("kind") or ("movement" if form and "Opening" in " ".join(form.get("columns", [])) else "table")}
    if form:
        for r in form.get("rows", []):
            cell = r[1] if len(r) > 1 else ""
            src = SOURCES[2] if str(cell).startswith("=") else (SOURCES[3] if str(r[0]).lower().startswith("total") else SOURCES[1])
            st["rows"].append({"Row": r[0], "Source": src, "Link": str(cell)[4:] if src == SOURCES[2] else "", "Keywords": "", "Cash flow": ""})
    with ui.dialog() as d, ui.card().classes("w-[1100px] max-w-[96vw] gap-1"):
        ui.label(("Edit" if edit else "Create") + " a note or disclosure" + (f" · {form['title']}" if edit else "")).classes("text-lg font-semibold")
        with ui.stepper().props("vertical flat animated").classes("w-full") as sp:
            # ---------- 1. what and where ----------
            with ui.step("What and where", icon="category"):
                with ui.row().classes("w-full gap-3 no-wrap"):
                    kind = ui.select(TYPES, value=st["type"] if st["type"] in TYPES else "table", label="Type").props("outlined dense").classes("w-80")
                    title = ui.input("Title (as printed)", value=(form or {}).get("title", "")).props("outlined dense").classes("flex-1")
                place = ui.select({"": "Separate note (after the account notes)", "_policy": "Under accounting policies"} | notes,
                                  value=(form or {}).get("attach_to", ""), label="Placement").props("outlined dense").classes("w-full")
                acct = ui.column().classes("w-full gap-2")
                with acct:
                    mode = ui.toggle({"existing": "Rows under an existing line", "new": "New face line"}, value="existing").props("no-caps")
                    exist_line = ui.select(lines, label="Statement line", with_input=True).props("outlined dense").classes("w-full").tooltip(
                        "The rows print in this line's note and add to its amount")
                    newbox = ui.row().classes("w-full gap-3 items-center")
                    with newbox:
                        stmt = ui.toggle({"BS": "Balance Sheet", "PL": "Profit and Loss"}, value="BS").props("no-caps")
                        new_line = ui.input("New face line (as printed)").props("outlined dense").classes("flex-1")
                        after_line = ui.select(lines, label="Place it after", with_input=True).props("outlined dense").classes("w-96")
                        nature = ui.toggle({"debit": "Debit (asset / expense)", "credit": "Credit (liability / income)"}, value="debit").props("no-caps")
                        wc = ui.switch("Working-capital item in the cash flow", value=True)
                imp_row = ui.row().classes("w-full gap-1 items-center")

                def target_line():
                    if kind.value != "account":
                        return ""
                    return exist_line.value if mode.value == "existing" else (after_line.value or "")

                def draw_impact():
                    imp_row.clear()
                    with imp_row:
                        ui.label("Feeds").classes("text-sm font-semibold").tooltip("Worked out from the type and the statement line")
                        for x in impact_of(kind.value, target_line(), mode.value == "new" and wc.value,
                                           [cf_code.get(r["Cash flow"], "") for r in st["rows"]]):
                            ui.html(f'<span class="pill mute">{html.escape(x)}</span>', sanitize=False)
                nno = ui.label().classes("hint")

                def kind_changed():
                    acct.set_visibility(kind.value == "account" and not edit)
                    newbox.set_visibility(mode.value == "new")
                    place.set_visibility(kind.value != "account")
                    R = STATE.R
                    if kind.value == "account":
                        nno.text = ("Prints inside the note of the chosen line" if mode.value == "existing" else
                                    "Prints as a new account note, numbered in Balance Sheet / P&L order")
                    elif place.value:
                        nno.text = "Prints inside the chosen note"
                    else:
                        nno.text = f"Prints as note {len(R.notes) + len(R.disclosure_notes) + 1}" if R else ""
                    draw_impact()
                for w_ in (kind, place, mode, exist_line, after_line, wc):
                    w_.on_value_change(kind_changed)
                kind_changed()
                with ui.stepper_navigation():
                    ui.button("Next", on_click=sp.next).props("unelevated color=primary no-caps")
            # ---------- 2. structure ----------
            with ui.step("Rows and columns", icon="table_rows"):
                cols_in = ui.input("Columns (comma separated)", value=", ".join((form or {}).get("columns", [])) or COLS[kind.value]).props(
                    "outlined dense").classes("w-full")
                kind.on_value_change(lambda: (not edit) and cols_in.set_value(COLS[kind.value]))
                ui.label("Rows - where each figure comes from, and how it flows into the statements").classes("hint")
                rows_box = ui.column().classes("w-full gap-1")

                def match(kw):
                    """GLs of the open year whose name contains any keyword (a|b) - the same words auto-mapping uses next time."""
                    words = [w.strip().lower() for w in str(kw or "").split("|") if w.strip()]
                    if not words or STATE.R is None:
                        return []
                    tb = STATE.R.tb
                    return [f"{g} {n}" for g, n in zip(tb["GL Code"], tb["GL Name"]) if any(w in str(n).lower() for w in words)]

                def amounts(kw):
                    words = [w.strip().lower() for w in str(kw or "").split("|") if w.strip()]
                    if not words or STATE.R is None:
                        return None
                    tb = STATE.R.tb
                    m = tb["GL Name"].astype(str).str.lower().map(lambda n: any(w in n for w in words))
                    return tb.loc[m, "Final CY"].sum() / STATE.R.div, tb.loc[m, "Final PY"].sum() / STATE.R.div

                def draw_rows():
                    rows_box.clear()
                    with rows_box:
                        for i, r in enumerate(st["rows"]):
                            with ui.row().classes("w-full gap-1 no-wrap items-center"):
                                ui.input(value=r["Row"], placeholder="Row caption", on_change=lambda e, r=r: r.__setitem__("Row", e.value)).props(
                                    "dense outlined").classes("w-56")
                                ui.select(SOURCES, value=r["Source"], on_change=lambda e, r=r: (r.__setitem__("Source", e.value), draw_rows())).props(
                                    "dense outlined").classes("w-52")
                                if r["Source"] == SOURCES[0]:
                                    ui.input(value=r["Keywords"], placeholder="GL name words a|b",
                                             on_change=lambda e, r=r: r.__setitem__("Keywords", e.value)).on(
                                        "blur", lambda: draw_rows()).props("dense outlined").classes("w-56")
                                    ui.select(list(cfo.values()), value=r["Cash flow"] or None, label="Cash flow row",
                                              on_change=lambda e, r=r: (r.__setitem__("Cash flow", e.value or ""), draw_impact())).props(
                                        "dense outlined").classes("w-64").tooltip("Blank = by statement line (working capital or by movement)")
                                    hits = match(r["Keywords"])
                                    ui.label(f"{len(hits)} GL(s) match").classes("hint").tooltip(", ".join(hits[:12]) or "Type words from the GL names")
                                elif r["Source"] == SOURCES[2]:
                                    ui.select(lines, value=r["Link"] or None, label="Statement line", with_input=True,
                                              on_change=lambda e, r=r: r.__setitem__("Link", e.value or "")).props("dense outlined").classes("w-96")
                                ui.button(icon="arrow_upward", on_click=lambda i=i: move(i, -1)).props("flat dense round size=sm")
                                ui.button(icon="delete_outline", on_click=lambda i=i: (st["rows"].pop(i), draw_rows())).props("flat dense round size=sm")

                def move(i, dlt):
                    j = i + dlt
                    if 0 <= j < len(st["rows"]):
                        st["rows"][i], st["rows"][j] = st["rows"][j], st["rows"][i]
                        draw_rows()

                def add_row():
                    st["rows"].append({"Row": "", "Source": SOURCES[0] if kind.value == "account" else SOURCES[1], "Link": "", "Keywords": "",
                                       "Cash flow": ""})
                    draw_rows()
                draw_rows()
                ui.button("Add row", icon="add", on_click=add_row).props("flat dense no-caps")
                with ui.stepper_navigation():
                    ui.button("Next", on_click=sp.next).props("unelevated color=primary no-caps")
                    ui.button("Back", on_click=sp.previous).props("flat no-caps")
            # ---------- 3. when it appears ----------
            with ui.step("When it appears", icon="rule"):
                q0 = next((q for q in cfg["forms"]["questions"] if q["id"] == (form or {}).get("question")), None)
                when = ui.toggle({"always": "Always", "question": "When a checklist answer is Yes"},
                                 value="question" if (form is None or q0) else "always").props("no-caps")
                qtext = ui.input("Checklist question", value=(q0 or {}).get("question", (form or {}).get("question_text", ""))).props("outlined dense").classes("w-full")
                ref = ui.input("Reference (Ind AS / Schedule III paragraph)", value=(q0 or {}).get("ref", "")).props("outlined dense").classes("w-full")
                text = ui.textarea("Text before the table (placeholders like {company_name} allowed)", value=(form or {}).get("text", "")).props(
                    "outlined dense").classes("w-full")
                with ui.row().classes("w-full gap-2 no-wrap items-center"):
                    tie0 = ((form or {}).get("ties") or [{}])[0]
                    tie = ui.switch("Tie a cell to the books", value=bool(tie0))
                    tie_row = ui.input("Row", value=tie0.get("row", "Total")).props("outlined dense").classes("w-40")
                    tie_col = ui.input("Column", value=tie0.get("col", "")).props("outlined dense").classes("w-44")
                    tie_line = ui.select(lines, value=tie0.get("expr") if tie0.get("expr") in lines else None, label="Must equal", with_input=True).props(
                        "outlined dense").classes("flex-1")
                with ui.stepper_navigation():
                    ui.button("Preview", on_click=lambda: (sp.next(), preview())).props("unelevated color=primary no-caps")
                    ui.button("Back", on_click=sp.previous).props("flat no-caps")
            # ---------- 4. preview ----------
            with ui.step("Preview", icon="visibility"):
                pv = ui.html("", sanitize=False).classes("w-full")

                def nature_of(code):
                    if mode.value == "new":
                        return nature.value
                    it = next((it for s_ in STATE.cfg["layout"]["statements"].values() for it in s_["items"] if it.get("code") == code), {})
                    return it.get("nature", "debit")

                def preview():
                    cols = [c.strip() for c in cols_in.value.split(",") if c.strip()]
                    n = len(STATE.R.notes) + 1 if STATE.R else 1
                    h = f"<div style='font-family:Georgia,serif;font-size:13px'><b>{n}. {html.escape(title.value or 'Title')}</b>"
                    if text.value:
                        h += f"<p style='margin:6px 0'>{html.escape(text.value)}</p>"
                    if cols and kind.value not in ("text", "policy"):
                        h += "<table style='border-collapse:collapse;width:100%;margin-top:6px'><tr>" + "".join(
                            f"<th style='border-bottom:1px solid #333;text-align:{'left' if i == 0 else 'right'};padding:3px 6px'>{html.escape(c)}</th>"
                            for i, c in enumerate(cols)) + "</tr>"
                        for r in st["rows"]:
                            bold = r["Source"] == SOURCES[3]
                            cells = []
                            for i in range(1, len(cols)):
                                v = "–"
                                if r["Source"] == SOURCES[2] and r["Link"] and STATE.R:
                                    y = "CY" if i == 1 else "PY"
                                    v = f"{STATE.R['values'].get(r['Link'], {}).get(y, 0):,.2f}" if i <= 2 else "–"
                                elif r["Source"] == SOURCES[0] and i <= 2:
                                    a_ = amounts(r["Keywords"])
                                    if a_ is not None:
                                        sgn = -1 if (kind.value == "account" and STATE.cfg and nature_of(target_line()) == "credit") else 1
                                        v = f"{a_[i - 1] * sgn:,.2f}"
                                cells.append(v)
                            h += "<tr>" + f"<td style='padding:3px 6px;{'font-weight:bold' if bold else ''}'>{html.escape(r['Row'])}</td>" + "".join(
                                f"<td style='text-align:right;padding:3px 6px'>{c}</td>" for c in cells) + "</tr>"
                        h += "</table>"
                    imp = ", ".join(impact_of(kind.value, target_line(), mode.value == "new" and wc.value, [cf_code.get(r["Cash flow"], "") for r in st["rows"]]))
                    h += f"<p style='color:#64748b;font-size:11px;margin-top:8px'>Feeds: {html.escape(imp)} · " + (
                        f"Shown when: {html.escape(qtext.value)}" if when.value == "question" else "Always shown") + "</p></div>"
                    pv.content = h
                with ui.stepper_navigation():
                    ui.button("Next", on_click=sp.next).props("unelevated color=primary no-caps")
                    ui.button("Back", on_click=sp.previous).props("flat no-caps")
            # ---------- 5. save ----------
            with ui.step("Save", icon="save"):
                comps = {c["id"]: c["name"] for c in STATE.db.companies()}
                with ui.row().classes("w-full items-center gap-3"):
                    scope = ui.toggle({"this": "This company", "selected": "Selected companies", "all": "All companies"}, value="this").props("no-caps")
                    pick = ui.select(comps, multiple=True, value=[STATE.cid] if STATE.cid else [], label="Companies").props(
                        "outlined dense use-chips").classes("flex-1")
                pick.set_visibility(False)
                scope.on_value_change(lambda: pick.set_visibility(scope.value == "selected"))
                ui.label("Current year and later years only · earlier years unchanged").classes("hint")
                remap = ui.switch("Map the matching GLs of this year to the new rows now", value=True).tooltip(
                    "Account-based rows: GLs whose names contain the row's words move to the new row (asks about comparatives if needed)")
                ui.label("Every change is recorded in the audit trail. Built-in notes keep their standard version - 'Reset to standard' brings it back.").classes("hint")

                def save():
                    t = (title.value or "").strip()
                    if not t:
                        ui.notify("Enter a title (step 1)", type="warning")
                        return
                    cols = [c.strip() for c in cols_in.value.split(",") if c.strip()]
                    ties = [{"row": tie_row.value, "col": tie_col.value or (cols[1] if len(cols) > 1 else ""), "expr": tie_line.value,
                             "label": f"{t}: {tie_row.value} = {line_label(tie_line.value).split('  (')[0]}"}] if tie.value and tie_line.value else []

                    def cells(r):
                        if r["Source"] == SOURCES[2] and r["Link"]:
                            return [r["Row"]] + [f"={'CY' if i == 1 else 'PY'}:{r['Link']}" if i <= 2 else "" for i in range(1, len(cols))]
                        return [r["Row"]] + [""] * (len(cols) - 1)
                    rows = [cells(r) for r in st["rows"] if r["Row"].strip()]
                    from .change_flow import apply as apply_change, stamp, targets
                    sc = None if scope.value == "all" else ([STATE.cid] if scope.value == "this" else list(pick.value or []))
                    if sc == []:
                        ui.notify("Pick at least one company", type="warning")
                        return
                    tg = targets(sc)
                    company = None
                    attach = "" if place.value == "_policy" else place.value
                    if kind.value == "account" and not edit:
                        if mode.value == "existing":
                            if not exist_line.value:
                                ui.notify("Choose the statement line (step 1)", type="warning")
                                return
                            code = exist_line.value
                        else:
                            if not (new_line.value or "").strip() or not after_line.value:
                                ui.notify("Enter the face line and where it goes (step 1)", type="warning")
                                return
                            code = new_line_code(cfg, stmt.value)
                            STATE.db.save_template(KIND_LINE, code, stamp({"code": code, "label": new_line.value.strip(), "statement": stmt.value,
                                                                           "insert_after": after_line.value, "nature": nature.value, "note_title": t,
                                                                           "cf_wc": bool(wc.value) and stmt.value == "BS"}, sc, tg))
                            STATE.library_changed()
                        if not any(r["Row"].strip() and r["Keywords"].strip() for r in st["rows"]):
                            ui.notify("Add at least one row with GL name words (step 2)", type="warning")
                            return
                        pairs = {}
                        for r in st["rows"]:
                            if not r["Row"].strip():
                                continue
                            rid = new_row_id(STATE.cfg, code)
                            for h in match(r["Keywords"]):
                                pairs.setdefault(h.split(" ", 1)[0], rid)
                            STATE.db.save_template(KIND_ROW, rid, stamp({"id": rid, "line_code": code, "row": r["Row"].strip(), "detail": "",
                                                                         "keywords": r["Keywords"], "examples": "", "description": f"Row of {t}",
                                                                         "cf_class": cf_code.get(r["Cash flow"], "")}, sc, tg))
                            STATE.library_changed()
                        if remap.value and pairs and STATE.has and not STATE.locked:
                            from .pages.mapping import set_maps
                            set_maps(pairs, "Note builder")
                    else:
                        data = {"title": t, "attach_to": attach, "text": (text.value or "").strip(), "columns": cols, "rows": rows, "ties": ties,
                                "kind": kind.value, "when": when.value, "ref": ref.value}
                        if edit and not own:  # built-in: kept as a scoped edit of the standard note (current and later years)
                            apply_change([(KIND_EDIT, f"form:{form['id']}", data)], sc, {}, f"Note '{t}' edited")
                        else:  # own note: new, or the edited copy (current and later years)
                            fid = form["id"] if edit else new_form_id(cfg, t)
                            new_f = data | {"id": fid, "question_text": qtext.value.strip() if when.value == "question" else ""}
                            old_f = STATE.db.get_template(KIND_FORM, fid) if edit else None
                            # an edited own note keeps its scope; printed years keep their own copy of the text and table
                            STATE.db.save_template(KIND_FORM, fid, (old_f | new_f) if old_f else stamp(new_f, sc, tg))
                        if edit and STATE.has and not STATE.locked and (sc is None or STATE.cid in sc):  # this year's copy follows the new layout
                            import json as _json
                            dd = STATE.pack["Disclosures"].copy()
                            for ix in dd.index[dd["Form ID"] == form["id"]]:
                                dd.at[ix, "Title"], dd.at[ix, "Text"] = t, data["text"]
                                try:
                                    old_t = _json.loads(dd.at[ix, "Table"]) if str(dd.at[ix, "Table"]).strip() else {}
                                except ValueError:
                                    old_t = {}
                                typed = {r_[0]: r_[1:] for r_ in old_t.get("rows", []) if any(str(c).strip() for c in r_[1:])}
                                new_rows = [[r_[0]] + (typed.get(r_[0], r_[1:]) + [""] * len(cols))[:len(cols) - 1] for r_ in rows]
                                dd.at[ix, "Table"] = _json.dumps({"columns": cols, "rows": new_rows}) if cols else ""
                            STATE.save("Disclosures", dd, "Note builder", f"Layout of '{t}' updated")
                        STATE.library_changed()
                    STATE.db.log(STATE.yid, "Library", "Edit" if edit else "Add", f"Note '{t}' ({TYPES.get(kind.value, kind.value)})", "", "", STATE.cid)
                    if STATE.has:
                        STATE.sync_forms()
                    refresh()
                    d.close()
                    ui.notify(f"'{t}' saved", type="positive")
                    after and after()
                with ui.stepper_navigation():
                    ui.button("Save", icon="check", on_click=save).props("unelevated color=primary no-caps")
                    ui.button("Back", on_click=sp.previous).props("flat no-caps")
        with ui.row().classes("w-full justify-end"):
            ui.button("Cancel", on_click=d.close).props("flat no-caps")
    d.open()
