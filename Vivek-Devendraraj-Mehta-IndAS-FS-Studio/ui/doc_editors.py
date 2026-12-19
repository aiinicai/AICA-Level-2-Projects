"""Editors opened by clicking anything in the financial statements preview (Document Studio, full document or one note).
open_edit(meta, after) picks the right one: wording, table labels, face lines, note rows, notes, disclosures, paragraphs,
schedule data, signatories, cover, company details, or - for a number - where it comes from."""
import pandas as pd
from nicegui import ui

from engine.docstyle import doc_ctx, label_overrides, set_style, set_text, style, texts
from engine.richtext import from_editor, plain, to_editor

from .components import card, grid, num_col, text_col, upload
from .dialogs import face_lines
from .disc_editor import disclosure_editor
from .editors import sheet_editor
from .shell import refresh
from .state import STATE

TOOLBAR = [["bold", "italic", "underline"], ["unordered"], ["undo", "redo"], ["removeFormat"]]


# ------------------------------------------------------------------ note settings helpers (face labels, note titles / text, review)
def ns_get(key, col):
    ns = STATE.pack["Note_Settings"]
    m = ns[ns["Key"] == key]
    return m.iloc[0][col] if len(m) else ""


def ns_set(updates, what):
    """updates: {key: {col: value}}"""
    ns = STATE.pack["Note_Settings"].copy()
    for key, vals in updates.items():
        if not (ns["Key"] == key).any():
            ns = pd.concat([ns, pd.DataFrame([{"Key": key, "Face Label": "", "Note Title": "", "Note Text": "", "Status": "", "Reviewer Comment": ""}])],
                           ignore_index=True)
        for c, v in vals.items():
            ns.loc[ns["Key"] == key, c] = v
    STATE.save("Note_Settings", ns, "Edit", what)
    refresh()


def rename_row(line, old, new):
    """Rename a note row caption: mapping sub-head + caption override (kept for future mapping); linked schedules follow."""
    if not new or new == old:
        return
    mp = STATE.pack["Mapping"].copy()
    m = (mp["Line Code"] == line) & (mp["Sub-head"] == old)
    mids = mp.loc[m, "Map ID"].unique().tolist()
    mp.loc[m, "Sub-head"] = new
    sheets = {"Mapping": mp}
    keys = STATE.cfg["layout"]["keys"]
    eq = STATE.cfg["layout"]["equity"]
    if line == keys["ppe"] and len(STATE.pack["PPE_Movement"]) and (STATE.pack["PPE_Movement"]["Asset Class"] == old).any():
        pm = STATE.pack["PPE_Movement"].copy()
        pm.loc[pm["Asset Class"] == old, "Asset Class"] = new
        sheets["PPE_Movement"] = pm
    if line == eq["other_equity_line"] and len(STATE.pack["Equity_Movements"]):
        em = STATE.pack["Equity_Movements"].copy()
        col = "Component" if "Component" in em.columns else em.columns[0]
        if (em[col] == old).any():
            em.loc[em[col] == old, col] = new
            sheets["Equity_Movements"] = em
    STATE.save_many(sheets, "Edit", f"Row caption '{old}' → '{new}'")
    ns_set({f"ROW:{mid}": {"Face Label": new} for mid in mids if mid}, f"Caption '{new}'")
    STATE.db.save_mapping_master(STATE.cid, STATE.pack["Mapping"].merge(STATE.pack["TB"][["GL Code", "GL Name"]], on="GL Code", how="left"))
    refresh()


# ------------------------------------------------------------------ building blocks
def _field_ctx():
    from engine.fields import catalogue
    ctx = doc_ctx(STATE.R) if STATE.R else {}
    cat = catalogue(STATE.cfg, ctx)
    return ctx, cat, {f["key"]: f["label"] for f in cat}


def field_picker(on_pick):
    """Searchable list of fields in plain words, grouped (Company, Dates, Balance sheet amounts ...), with today's value."""
    ctx, cat, _ = _field_ctx()
    with ui.dialog() as d, ui.card().classes("w-[760px] max-w-[96vw]"):
        ui.label("Insert a field").classes("text-lg font-semibold")
        ui.label("A field is filled in automatically from Company & people and the figures - it always shows the latest value.").classes("hint")
        q = ui.input(placeholder="Type what you need: company name, year-end, revenue, auditor …").props("outlined dense autofocus clearable").classes("w-full")
        box = ui.column().classes("w-full max-h-[52vh] overflow-auto gap-0")

        def show():
            box.clear()
            words = [w for w in (q.value or "").lower().split() if w]
            hits = [f for f in cat if all(w in (f["label"] + " " + f["key"] + " " + f["group"]).lower() for w in words)]
            if not words:
                hits = [f for f in hits if f["group"] in ("Company", "Dates", "Auditor and signing", "Presentation")] + \
                       [f for f in hits if f["group"] not in ("Company", "Dates", "Auditor and signing", "Presentation") and "(current year)" in f["label"]][:25]
            grp = None
            with box:
                for f in hits[:120]:
                    if f["group"] != grp:
                        grp = f["group"]
                        ui.label(grp).classes("text-xs font-bold text-slate-500 uppercase mt-2")
                    with ui.row().classes("w-full outline-item no-wrap").on("click", lambda f=f: (d.close(), on_pick(f["key"]))):
                        ui.label(f["label"]).classes("flex-1 text-sm")
                        ui.label(str(f["value"])[:40]).classes("hint")
                if not hits:
                    ui.label("Nothing found - try another word").classes("hint p-3")
        q.on_value_change(show)
        show()
        ui.button("Close", on_click=d.close).props("flat").classes("self-end")
    d.open()


class FieldEditor:
    """Formatted text editor where {fields} appear as readable chips ('Company name'), with Insert field, 'Show values'
    and a check for misspelt fields. .text() gives the stored text."""

    def __init__(self, text, toolbar, height):
        self.ctx, _, self.labels = _field_ctx()
        self.ed = ui.editor(value=to_editor(text, self.labels, self.ctx)).props(f"min-height={height}").classes("w-full fs-field-editor")
        self.ed._props["toolbar"] = toolbar
        self.ed.update()
        self.ed.on("keyup", self._key, ["key"])
        with ui.row().classes("w-full items-center gap-2"):
            ui.button("Insert field", icon="data_object", on_click=lambda: field_picker(self.insert)).props("outline dense no-caps color=primary").tooltip(
                "Company name, dates, amounts … - or type {")
            self.sw = ui.switch("Show values", on_change=lambda e: self.ed.set_value(to_editor(self.text(), self.labels, self.ctx, e.value)))
            ui.space()
            self.warn = ui.label("").classes("text-xs text-red-700")
        self.check()

    def _key(self, e):
        if (e.args or {}).get("key") == "{":
            self.ed.run_method("runCmd", "delete")
            field_picker(self.insert)

    def insert(self, key):
        """Typed in as {code} at the cursor (reliable in every browser), then shown as a chip."""
        self.ed.run_method("runCmd", "insertText", "{" + key + "} ")
        ui.timer(0.5, self._rechip, once=True)

    def _rechip(self):
        self.ed.set_value(to_editor(self.text(), self.labels, self.ctx, self.sw.value))
        self.check()

    def text(self):
        return from_editor(self.ed.value)

    def check(self):
        from engine.fields import unknown
        bad = unknown(self.text(), self.ctx)
        self.warn.text = ("Unknown field: " + ", ".join(f"{{{k}}}" + (f" - did you mean '{self.labels.get(m, m)}'?" if m else "") for k, m in bad)) if bad else ""
        return bad


def text_box(label, text, on_click):
    """Read-only view of a text with its fields as chips; click (or the button) to edit it in the formatted editor."""
    ctx, _, labels = _field_ctx()
    ui.label(label).classes("text-xs font-semibold text-slate-500")
    with ui.column().classes("w-full card p-2 gap-0 cursor-pointer").on("click", on_click):
        ui.html(to_editor(text, labels, ctx) or '<span class="hint">Empty - click to write</span>', sanitize=False).classes("text-sm w-full")
    ui.button("Edit text", icon="edit", on_click=on_click).props("flat dense no-caps")


def edit_text_value(title, text, on_save):
    rich_dialog(title, text, on_save, hint="Blue fields (e.g. Company name) are filled in automatically. Start a list with the bullet button.")


def rich_editor(html, toolbar, height):
    """Quasar editor with our toolbar (bold, italic, underline, bullets)."""
    ed = ui.editor(value=html).props(f"min-height={height}").classes("w-full")
    ed._props["toolbar"] = toolbar
    ed.update()
    return ed


def rich_dialog(title, value, on_save, default=None, hint=None, single_line=False):
    """Formatted text editor (bold / italic / underline / bullets). default: the standard wording (Reset button)."""
    with ui.dialog().props("persistent") as d, ui.card().classes("w-[900px] max-w-[96vw]"):
        ui.label(title).classes("text-lg font-semibold")
        if hint:
            ui.label(hint).classes("hint")
        fe = FieldEditor(value, [["bold", "italic", "underline"]] if single_line else TOOLBAR, "3rem" if single_line else "9rem")
        if default is not None:
            ui.button("Standard wording", icon="restart_alt", on_click=lambda: fe.ed.set_value(to_editor(default, fe.labels, fe.ctx))).props(
                "flat no-caps").tooltip(plain(default)[:200])

        def save():
            v = fe.text()
            if single_line:
                v = " ".join(v.split("\n"))
            d.close()
            on_save(v)
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def line_dialog(title, value, on_save, default=None, hint=None):
    with ui.dialog() as d, ui.card().classes("w-[640px]"):
        ui.label(title).classes("text-lg font-semibold")
        if hint:
            ui.label(hint).classes("hint")
        i = ui.input(value=value).props("outlined autofocus").classes("w-full")
        i.on("keydown.enter", lambda: (d.close(), on_save(i.value)))
        with ui.row().classes("w-full justify-end gap-2"):
            if default is not None:
                ui.button("Standard wording", icon="restart_alt", on_click=lambda: i.set_value(default)).props("flat no-caps")
            ui.space()
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", icon="check", on_click=lambda: (d.close(), on_save(i.value))).props("unelevated color=primary")
    d.open()


def _save_text(key, value, default):
    v = "" if plain(value).strip() == plain(default).strip() else value
    STATE.save("Doc_Text", set_text(STATE.pack, key, v), "Wording", key)
    refresh()


def edit_text_key(key, after):
    default = STATE.cfg["doc_texts"].get(key, "")
    cur = texts(STATE.pack, STATE.cfg).get(key, default)
    rich_dialog("Change the wording", cur, lambda v: (_save_text(key, v, default), after()), default=default,
                hint="Used everywhere this sentence is printed. Blue fields (e.g. Company name) are filled in automatically.")


def edit_label(std, after):
    cur = label_overrides(STATE.pack).get(std, std)

    def save(v):
        v = (v or "").strip()
        STATE.save("Doc_Text", set_text(STATE.pack, f"lbl:{std}", "" if v == std else v), "Wording", f"Label '{std}' → '{v}'")
        refresh()
        after()
    line_dialog("Change this wording", cur, save, default=std, hint=f"Standard: '{std}'. Changes every table where this exact wording appears.")


def edit_sheet(sheet, after):
    spec = STATE.cfg["schema"]["sheets"].get(sheet)
    if not spec:
        return
    with ui.dialog() as d, ui.card().classes("w-[1200px] max-w-[97vw]"):
        with ui.row().classes("w-full items-center"):
            ui.label(f"Data behind this table · {sheet.replace('_', ' ')}").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="close", on_click=lambda: (d.close(), after())).props("flat round dense")
        ui.label(spec.get("help", "")).classes("hint")
        sheet_editor(sheet, height=460, wide=("Explanation", "Particulars", "Category"), after=after)
        ui.button("Done", on_click=lambda: (d.close(), after())).props("unelevated color=primary").classes("self-end")
    d.open()


def edit_company(after, fields=None):
    groups = STATE.cfg["schema"]["company_groups"]
    co = STATE.company()
    vals = {}
    with ui.dialog() as d, ui.card().classes("w-[860px] max-w-[96vw]"):
        ui.label("Company details").classes("text-lg font-semibold")
        with ui.column().classes("w-full max-h-[62vh] overflow-auto gap-1"):
            for g, fs in groups.items():
                if fields and not any(f in fields for f in fs):
                    continue
                ui.label(g).classes("font-semibold mt-2")
                with ui.grid(columns=2).classes("w-full gap-2"):
                    for f in fs:
                        vals[f] = ui.input(f, value=str(co.get(f, "") or "")).props("outlined dense")

        def save():
            df = STATE.pack["Company"].copy()
            changed = []
            for f, w in vals.items():
                if str(w.value or "") != str(co.get(f, "") or ""):
                    if (df["Field"] == f).any():
                        df.loc[df["Field"] == f, "Value"] = w.value
                    else:
                        df = pd.concat([df, pd.DataFrame([{"Field": f, "Value": w.value}])], ignore_index=True)
                    changed.append(f)
            if changed:
                STATE.save("Company", df, "Edit", ", ".join(changed))
                refresh()
            d.close()
            after()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def edit_signatures(after):
    keys = [k for k in STATE.cfg["doc_texts"] if k.startswith("sign.")]
    T = texts(STATE.pack, STATE.cfg)
    with ui.dialog() as d, ui.card().classes("w-[1100px] max-w-[97vw]"):
        with ui.row().classes("w-full items-center"):
            ui.label("Signatures").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="close", on_click=lambda: (d.close(), after())).props("flat round dense")
        with ui.tabs().props("dense align=left").classes("w-full") as tb:
            a = ui.tab("Who signs")
            b = ui.tab("Wording")
            c = ui.tab("Auditor, place and date")
        with ui.tab_panels(tb, value=a).classes("w-full"):
            with ui.tab_panel(a).classes("p-0"):
                ui.label("Tick 'Signs FS' / 'Signs Board Report'; Order sets the sequence.").classes("hint")
                sheet_editor("People", height=360, selects={"Signs FS": ["Yes", "No"], "Signs Board Report": ["Yes", "No"],
                                                            "Role": STATE.cfg["schema"].get("people_roles", [])}, after=after)
            with ui.tab_panel(b).classes("p-0 gap-1"):
                for k in keys:
                    with ui.row().classes("w-full todo-row no-wrap items-center"):
                        ui.label(T.get(k, "")).classes("flex-1 text-sm")
                        ui.button(icon="edit", on_click=lambda k=k: edit_text_key(k, lambda: (d.close(), after()))).props("flat round dense")
            with ui.tab_panel(c).classes("p-0"):
                ui.button("Edit auditor, place and date of signing", icon="edit",
                          on_click=lambda: (d.close(), edit_company(after, ["Auditor Firm", "Place of Signing"]))).props("flat no-caps")
    d.open()


def edit_cover(after):
    st = style(STATE.pack, STATE.cfg)
    with ui.dialog() as d, ui.card().classes("w-[760px]"):
        ui.label("Cover page").classes("text-lg font-semibold")
        for k, lab in (("cover.title", "Title"), ("cover.subtitle", "Subtitle"), ("cover.cin", "CIN line"), ("cover.address", "Address line")):
            with ui.row().classes("w-full todo-row no-wrap items-center"):
                ui.label(lab).classes("w-28 hint")
                ui.label(texts(STATE.pack, STATE.cfg).get(k, "")).classes("flex-1 text-sm")
                ui.button(icon="edit", on_click=lambda k=k: (d.close(), edit_text_key(k, after))).props("flat round dense")
        cs = ui.select(STATE.cfg["doc_themes"]["settings"]["cover_style"]["options"], value=st.get("cover_style"), label="Layout").props("outlined dense")
        cs.on_value_change(lambda e: (STATE.save("Doc_Style", set_style(STATE.pack, {"cover_style": e.value}), "Look", f"Cover {e.value}"), after()))
        ui.label("Logo (PNG or JPG, shown on the cover)").classes("font-semibold mt-2")
        logo_upload(lambda: (d.close(), after()))
        ui.button("Done", on_click=lambda: (d.close(), after())).props("unelevated color=primary").classes("self-end")
    d.open()


def logo_upload(after):
    import base64

    def got(name, data):
        if len(data) > 1_500_000:
            ui.notify("Logo is too large - use an image under 1.5 MB", type="warning")
            return
        kind = "png" if name.lower().endswith(".png") else "jpeg"
        STATE.save("Doc_Style", set_style(STATE.pack, {"logo": f"data:image/{kind};base64," + base64.b64encode(data).decode()}), "Look", f"Logo {name}")
        ui.notify("Logo added", type="positive")
        after()
    with ui.row().classes("w-full items-center gap-2"):
        upload("Logo image", got, ".png,.jpg,.jpeg")
        if style(STATE.pack, STATE.cfg).get("logo"):
            ui.button("Remove logo", icon="delete_outline", on_click=lambda: (STATE.save("Doc_Style", set_style(STATE.pack, {"logo": ""}), "Look",
                                                                                         "Logo removed"), after())).props("flat no-caps color=negative")


def number_source(meta):
    """Where a number on the statements / notes comes from: the GLs behind it, with their adjustments."""
    R = STATE.R
    tb = R.tb
    if meta.get("codes"):
        rows = tb[tb["Line Code"].isin(meta["codes"])]
        title = "Total of the note"
    elif meta.get("line"):
        rows = tb[(tb["Line Code"] == meta["line"]) & (tb["Sub-head"] == meta.get("label"))]
        title = meta.get("label", "")
    else:
        code = meta.get("code", "")
        lines = {code} | set(_parts(code))
        rows = tb[tb["Line Code"].isin(lines)]
        title = next((it["label"] for _, it in face_lines() if it["code"] == code), code)
    amt = [c for c in ("CY Closing", "Adj CY", "Final CY", "PY ERP", "Adj PY", "Final PY") if c in rows.columns]
    cols = [c for c in ("GL Code", "GL Name", "Sub-head") if c in rows.columns] + amt
    div = float(R.div or 1)
    rows = rows[cols].copy()
    for c in amt:
        rows[c] = rows[c].astype(float) / div
    if len(rows) > 1:
        tot = {c: rows[c].sum() for c in amt} | {"GL Code": "", "GL Name": "Total", "Sub-head": ""}
        rows = pd.concat([rows, pd.DataFrame([tot])], ignore_index=True)
    with ui.dialog() as d, ui.card().classes("w-[1150px] max-w-[97vw]"):
        ui.label(f"Where this number comes from · {title}").classes("text-lg font-semibold")
        ui.label(f"Amounts in {R.currency} {str(R.unit).lower()}").classes("hint")
        ui.label("Figures come from the trial balance through the mapping. To change one, correct the mapping, post an adjustment "
                 "(it keeps Excel, Word, PDF and the casting in agreement) or change the data in the trial balance.").classes("hint")
        if not len(rows):
            ui.label("This line is a total or is calculated from other lines.").classes("hint")
        else:
            grid(rows, [text_col("GL Code", width=115), text_col("GL Name", flex=2, tooltipField="GL Name"), text_col("Sub-head", width=150)] +
                 [num_col(c, width=105, d=int(R.dec if R.dec is not None else 2)) for c in amt], height=min(110 + 33 * len(rows), 430),
                 row_class="p => p.data['GL Name'] === 'Total' ? 'font-bold' : ''")
        with ui.row().classes("w-full gap-2"):
            gl = rows["GL Code"].iloc[0] if len(rows) else ""
            ui.button("Post an adjustment", icon="edit_note", on_click=lambda: ui.navigate.to("/adjustments")).props("unelevated color=primary no-caps")
            ui.button("Change the mapping", icon="account_tree", on_click=lambda: ui.navigate.to("/map")).props("flat no-caps")
            ui.button("Open in trial balance", icon="table_view", on_click=lambda: ui.navigate.to(f"/tb?gl={gl}")).props("flat no-caps")
            ui.space()
            ui.button("Close", on_click=d.close).props("flat")
    d.open()


def _parts(code, seen=None):
    """Lines that add up into a total line (from the layout's formulas, totals of totals included)."""
    seen = seen or set()
    out = []
    for st in STATE.cfg["layout"]["statements"].values():
        for it in st["items"]:
            if it.get("code") == code and it.get("type") == "total":
                for p in it.get("formula", []):
                    p = str(p).lstrip("+-")
                    if p not in seen:
                        seen.add(p)
                        out += [p] + _parts(p, seen)
    return out


def note_dialog(key, after):
    n = next((n for n in STATE.R.notes if n["group"] == key), None)
    if not n:
        return
    std = STATE.cfg["layout"]["notes"].get(key, {}).get("title") or n["title"]
    with ui.dialog() as d, ui.card().classes("w-[900px] max-w-[96vw]"):
        ui.label(f"Note {n['no']}").classes("text-lg font-semibold")
        t = ui.input("Note title", value=ns_get(key, "Note Title") or n["title"]).props("outlined dense").classes("w-full")
        ui.label("Text below the table").classes("font-semibold")
        fe = FieldEditor(ns_get(key, "Note Text"), TOOLBAR, "7rem")
        with ui.row().classes("w-full gap-2"):
            stt = ui.select(["Draft", "Prepared", "Reviewed"], value=ns_get(key, "Status") or "Draft", label="Review status").props("outlined dense").classes("w-44")
            cm = ui.input("Reviewer comment", value=ns_get(key, "Reviewer Comment")).props("outlined dense").classes("flex-1")

        def save():
            ns_set({key: {"Note Title": "" if t.value == std else t.value, "Note Text": fe.text(), "Status": stt.value,
                          "Reviewer Comment": cm.value}}, f"Note {n['no']}")
            d.close()
            after()
        with ui.row().classes("w-full justify-between"):
            ui.button("Open in Document Studio", icon="open_in_new", on_click=lambda: ui.navigate.to(f"/studio?sec=notes&item={key}")).props("flat no-caps")
            with ui.row():
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Save", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def para_dialog(sheet, ix, after):
    df = STATE.pack[sheet]
    if ix not in df.index:
        return
    tcol, xcol = ("Title", "Text") if sheet == "Narratives" else ("Section", "Content")
    with ui.dialog() as d, ui.card().classes("w-[920px] max-w-[96vw]"):
        ui.label("Edit paragraph").classes("text-lg font-semibold")
        t = ui.input("Title", value=df.at[ix, tcol]).props("outlined dense").classes("w-full")
        fe = FieldEditor(df.at[ix, xcol], TOOLBAR, "12rem")
        if sheet == "Board_Report":
            ui.label("[[FINANCIAL_SUMMARY]] and [[DRS]] on their own line insert automatic content.").classes("hint")

        def save():
            d2 = STATE.pack[sheet].copy()
            d2.at[ix, tcol], d2.at[ix, xcol] = t.value, fe.text()
            STATE.save(sheet, d2, "Edit", f"{t.value}")
            refresh()
            d.close()
            after()
        with ui.row().classes("w-full justify-end gap-2"):
            ui.button("Cancel", on_click=d.close).props("flat")
            ui.button("Save", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def disc_dialog(ix, after):
    with ui.dialog() as d, ui.card().classes("w-[1000px] max-w-[97vw]"):
        with ui.row().classes("w-full items-center"):
            ui.label("Disclosure").classes("text-lg font-semibold")
            ui.space()
            ui.button(icon="close", on_click=lambda: (d.close(), after())).props("flat round dense")
        with ui.column().classes("w-full max-h-[70vh] overflow-auto"):
            disclosure_editor(int(ix), on_change=after)
        ui.button("Done", on_click=lambda: (d.close(), after())).props("unelevated color=primary").classes("self-end")
    d.open()


def ratio_dialog(name, after):
    """Reason for a ratio's change: required above the threshold, allowed for any ratio."""
    R = STATE.R
    r = next((x for x in R.ratios if x["name"] == name), None)
    if not r:
        return
    thr = STATE.cfg["settings"]["ratio_variance_threshold_pct"]
    df = STATE.pack["Ratio_Explanations"]
    cur = next((str(e) for n, e in zip(df["Ratio"], df["Explanation"]) if str(n).strip() == name), "")
    with ui.dialog() as d, ui.card().classes("w-[720px]"):
        ui.label(f"Reason for the change · {name}").classes("text-lg font-semibold")
        var = "n/a" if r["variance"] is None else f"{r['variance']:.2f}%"
        ui.label(f"Current year {r['CY']} · previous year {r['PY']} · change {var}. "
                 + (f"Above {thr}% - Schedule III requires a reason." if r["needs_reason"] else f"Within {thr}% - a reason is optional.")).classes("hint")
        t = ui.textarea("Reason", value=cur).props("outlined autogrow autofocus").classes("w-full")

        def save():
            d2 = STATE.pack["Ratio_Explanations"]
            d2 = d2[d2["Ratio"].astype(str).str.strip() != name]
            if (t.value or "").strip():
                d2 = pd.concat([d2, pd.DataFrame([{"Ratio": name, "Explanation": t.value.strip()}])], ignore_index=True)
            STATE.save("Ratio_Explanations", d2, "Edit", f"Ratio reason: {name}")
            refresh()
            d.close()
            after()
        with ui.row().classes("w-full justify-between"):
            ui.button("Change 'Not applicable' wording", on_click=lambda: (d.close(), edit_text_key("ratios.not_applicable", after))).props("flat no-caps")
            with ui.row():
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Save", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def open_edit(meta, after):
    """Dispatch a click in the preview to the right editor; after() redraws the preview."""
    if STATE.locked:
        ui.notify("This year is Final and locked - unlock it in Versions & backups to change it", type="warning")
        return
    k = (meta or {}).get("k")
    if k == "txt":
        edit_text_key(meta["key"], after)
    elif k == "lbl":
        edit_label(meta["key"], after)
    elif k == "face":
        code = meta.get("code")
        it = next((it for _, it in face_lines() if it["code"] == code), None)
        if it:
            line_dialog("Face line wording", ns_get(code, "Face Label") or it["label"],
                        lambda v: (ns_set({code: {"Face Label": "" if v == it["label"] else v}}, f"Face label {code}"), after()), default=it["label"],
                        hint="As printed on the face of the statement and as the note's line heading.")
    elif k == "row":
        line_dialog("Note row caption", meta.get("label", ""), lambda v: (rename_row(meta["line"], meta["label"], (v or "").strip()), after()),
                    hint="Renames this row in the note (the GLs mapped to it follow).")
    elif k == "note":
        note_dialog(meta.get("key"), after)
    elif k == "disc":
        disc_dialog(meta.get("ix"), after)
    elif k == "nar":
        para_dialog("Narratives", int(meta.get("ix")), after)
    elif k == "br":
        para_dialog("Board_Report", int(meta.get("ix")), after)
    elif k == "sheet":
        edit_sheet(meta.get("sheet"), after)
    elif k == "num":
        number_source(meta)
    elif k == "company":
        edit_company(after)
    elif k == "sign":
        edit_signatures(after)
    elif k == "cover":
        edit_cover(after)
    elif k == "layout":
        ui.navigate.to("/layout")
    elif k == "ratio":
        ratio_dialog(meta.get("name"), after)


_ = card
