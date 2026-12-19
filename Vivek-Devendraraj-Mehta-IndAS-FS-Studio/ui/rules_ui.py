"""Custom mapping rules: the rule editor (conditions builder with a live preview) and the rules list."""
import copy
import uuid

import pandas as pd
from nicegui import ui

from engine.rules import applicable, describe, rule_ok, test_rules

from .components import card, confirm, empty, grid, num_col, text_col
from .dialogs import leaf_detail, leaf_options
from .state import STATE


def _spec():
    return STATE.cfg["mapping_rules"]


def _tb():
    return STATE.pack["TB"] if STATE.has else pd.DataFrame(columns=["GL Code", "GL Name", "ERP Group", "CY Closing", "PY Closing"])


def rule_editor(rule=None, on_saved=None):
    """Create or edit one rule. Fields and operators are the ones in config/mapping_rules.json."""
    sp = _spec()
    new = rule is None or not rule.get("name")
    r = copy.deepcopy(rule) if rule else {"id": uuid.uuid4().hex[:8], "name": "", "enabled": True, "priority": 100, "scope": "company" if STATE.has else "all",
                                         "company_id": STATE.cid, "match": "all", "conditions": [], "target": "", "notes": ""}
    if not r["conditions"]:
        r["conditions"] = [{"field": next(iter(sp["fields"])), "op": "", "value": "", "value2": ""}]
    opts = leaf_options()
    with ui.dialog().props("persistent") as d, ui.card().classes("w-[980px] max-w-[96vw]"):
        with ui.row().classes("w-full items-center"):
            ui.label("New mapping rule" if new else "Edit mapping rule").classes("text-lg font-semibold")
            ui.space()
            en = ui.switch("Rule is on", value=r.get("enabled", True))
        with ui.row().classes("w-full gap-3 no-wrap"):
            nm = ui.input("Rule name", value=r.get("name", "")).props("outlined dense").classes("flex-1")
            pr = ui.number("Priority (lower runs first)", value=r.get("priority", 100), min=1, step=1).props("outlined dense").classes("w-52")
            sc = ui.select(sp["scopes"], value=r.get("scope", "all"), label="Applies to").props("outlined dense").classes("w-52")
        ui.label("Conditions").classes("font-semibold mt-1")
        with ui.row().classes("items-center gap-2"):
            mt = ui.toggle({"all": "All must match (AND)", "any": "Any may match (OR)"}, value=r.get("match", "all")).props("no-caps dense")
        rows_box = ui.column().classes("w-full gap-1")
        ui.label("Then map to").classes("font-semibold mt-2")
        tg = ui.select(opts, value=r.get("target") or None, with_input=True, label="Search the master rows").props(
            "outlined dense options-dense use-input input-debounce=150").classes("w-full")
        info = ui.column().classes("w-full card gap-1 p-2")
        info.set_visibility(bool(r.get("target")))
        tg.on_value_change(lambda e: (info.set_visibility(bool(e.value)), leaf_detail(info, e.value)))
        if r.get("target"):
            leaf_detail(info, r["target"])
        notes = ui.input("Notes (optional)", value=r.get("notes", "")).props("outlined dense").classes("w-full")
        prev = ui.column().classes("w-full gap-1")

        def ops_for(field):
            kind = sp["fields"].get(field, {}).get("kind")
            return {k: v["label"] for k, v in sp["operators"].items() if kind in v["kinds"]}

        def draw_rows():
            rows_box.clear()
            with rows_box:
                for i, c in enumerate(r["conditions"]):
                    with ui.row().classes("w-full items-center gap-2 no-wrap"):
                        ui.label("IF" if i == 0 else ("AND" if mt.value == "all" else "OR")).classes("w-10 text-xs font-bold text-slate-500")
                        f = ui.select(list(sp["fields"]), value=c.get("field")).props("outlined dense").classes("w-52")
                        ops = ops_for(c.get("field"))
                        if c.get("op") not in ops:
                            c["op"] = next(iter(ops), "")
                        o = ui.select(ops, value=c.get("op")).props("outlined dense").classes("w-48")
                        if sp["operators"].get(c.get("op"), {}).get("help"):
                            o.tooltip(sp["operators"][c["op"]]["help"])
                        nvals = sp["operators"].get(c.get("op"), {}).get("values", 1)
                        hint = f"several? separate with {sp.get('list_separator', '|')}" if sp["operators"].get(c.get("op"), {}).get("list") else ""
                        v1 = ui.input(value=c.get("value", ""), placeholder="from" if nvals == 2 else "value").props("outlined dense").classes("flex-1")
                        if hint:
                            v1.tooltip(hint)
                        v1.set_visibility(nvals >= 1)
                        v2 = ui.input(value=c.get("value2", ""), placeholder="to").props("outlined dense").classes("w-40")
                        v2.set_visibility(nvals == 2)
                        ui.button(icon="close", on_click=lambda i=i: (r["conditions"].pop(i), draw_rows(), preview())).props("flat round dense").tooltip(
                            "Remove condition")
                        f.on_value_change(lambda e, c=c: (c.update(field=e.value, op=""), draw_rows(), preview()))
                        o.on_value_change(lambda e, c=c: (c.update(op=e.value), draw_rows(), preview()))
                        v1.on("blur", lambda e, c=c, v1=v1: (c.update(value=v1.value), preview()))
                        v1.on("keydown.enter", lambda e, c=c, v1=v1: (c.update(value=v1.value), preview()))
                        v2.on("blur", lambda e, c=c, v2=v2: (c.update(value2=v2.value), preview()))
                ui.button("Add condition", icon="add", on_click=lambda: (r["conditions"].append(
                    {"field": next(iter(sp["fields"])), "op": "", "value": "", "value2": ""}), draw_rows())).props("flat dense no-caps")

        def current():
            out = dict(r)
            out.update(name=(nm.value or "").strip(), enabled=en.value, priority=int(pr.value or 100), scope=sc.value,
                       company_id=STATE.cid if sc.value == "company" else None, match=mt.value, target=tg.value or "", notes=notes.value or "")
            return out

        def preview():
            prev.clear()
            if not STATE.has:
                return
            cur = current()
            tb = _tb()
            hits = [row for _, row in tb.iterrows() if rule_ok(cur, row.to_dict(), STATE.cfg)]
            with prev:
                ui.label(f"Matches {len(hits)} of {len(tb)} GLs in this company").classes("font-semibold text-sm")
                for row in hits[:8]:
                    ui.label(f"{row['GL Code']} · {row['GL Name']}").classes("hint")
                if len(hits) > 8:
                    ui.label(f"… and {len(hits) - 8} more").classes("hint")
        mt.on_value_change(lambda: (draw_rows(), preview()))
        draw_rows()
        preview()

        def save():
            cur = current()
            if not cur["name"]:
                ui.notify("Give the rule a name", type="warning")
                return
            if not cur["target"]:
                ui.notify("Choose the row to map to", type="warning")
                return
            if not any(c.get("op") for c in cur["conditions"]):
                ui.notify("Add at least one condition", type="warning")
                return
            rules = STATE.rules()
            old = next((x for x in rules if x.get("id") == cur["id"]), None)
            rules = [x for x in rules if x.get("id") != cur["id"]] + [cur]
            STATE.save_rules(rules, "Edit" if old else "Add", cur["name"], describe(old, STATE.cfg, opts) if old else "", describe(cur, STATE.cfg, opts))
            d.close()
            ui.notify("Rule saved", type="positive")
            if on_saved:
                on_saved()
            if STATE.has:  # a new or changed rule is applied straight away - the user sees every GL it changes first
                from .pages.mapping import reapply_dialog
                reapply_dialog(lambda: None)

        def delete():
            rules = [x for x in STATE.rules() if x.get("id") != r["id"]]
            STATE.save_rules(rules, "Delete", r.get("name", ""), describe(r, STATE.cfg, opts), "")
            d.close()
            if on_saved:
                on_saved()
        with ui.row().classes("w-full justify-between mt-2"):
            if not new:
                ui.button("Delete rule", icon="delete_outline", on_click=lambda: confirm("Delete this rule?", "GLs already mapped keep their mapping.",
                                                                                       delete, "Delete", danger=True)).props("flat no-caps color=negative")
            else:
                ui.element("div")
            with ui.row():
                ui.button("Cancel", on_click=d.close).props("flat")
                ui.button("Save rule", icon="check", on_click=save).props("unelevated color=primary")
    d.open()


def rules_panel():
    """List of rules with on/off, order, matches; add / edit / duplicate / delete / test."""
    opts = leaf_options()
    box = ui.column().classes("w-full gap-3")

    def draw():
        box.clear()
        rules = sorted(STATE.rules(), key=lambda r: (r.get("priority") or 9999))
        tb = _tb()
        with box:
            with ui.row().classes("w-full items-center gap-2"):
                ui.button("Add rule", icon="add", on_click=lambda: rule_editor(None, draw)).props("unelevated color=primary no-caps")
                ui.button("Test all rules", icon="science", on_click=test_dialog).props("flat no-caps").set_enabled(STATE.has and bool(rules))
                ui.space()
                ui.label("Rules run in priority order; the first rule that matches a GL wins.").classes("hint")
            if not rules:
                empty("rule", "No custom rules yet", "Add one here, or tick GLs on Map TB and choose 'Make a rule from ticked GLs'.")
                return
            for r in rules:
                mine = r.get("scope") == "all" or r.get("company_id") == STATE.cid
                n = sum(1 for _, row in tb.iterrows() if rule_ok(r, row.to_dict(), STATE.cfg)) if STATE.has and mine else None
                with ui.row().classes("w-full todo-row no-wrap items-center gap-3"):
                    sw = ui.switch(value=r.get("enabled", True)).props("dense")
                    sw.on_value_change(lambda e, r=r: toggle(r, e.value))
                    with ui.column().classes("flex-1 gap-0 min-w-0"):
                        with ui.row().classes("items-center gap-2"):
                            ui.label(f"{r.get('priority', '')}.").classes("hint")
                            ui.label(r.get("name", "")).classes("font-semibold")
                            ui.html(f'<span class="pill mute">{_spec()["scopes"].get(r.get("scope", "all"), "")}</span>', sanitize=False)
                            if n is not None:
                                ui.html(f'<span class="pill {"ok" if n else "warn"}">{n} GL{"s" if n != 1 else ""} match</span>', sanitize=False)
                        ui.label(describe(r, STATE.cfg, opts)).classes("hint truncate")
                    ui.button(icon="arrow_upward", on_click=lambda r=r: move(r, -1)).props("flat round dense").tooltip("Run earlier")
                    ui.button(icon="arrow_downward", on_click=lambda r=r: move(r, 1)).props("flat round dense").tooltip("Run later")
                    ui.button(icon="edit", on_click=lambda r=r: rule_editor(r, draw)).props("flat round dense").tooltip("Edit")
                    ui.button(icon="content_copy", on_click=lambda r=r: rule_editor(dict(copy.deepcopy(r), id=uuid.uuid4().hex[:8],
                                                                                          name=f"{r.get('name', '')} (copy)"), draw)).props(
                        "flat round dense").tooltip("Duplicate")

    def toggle(r, on):
        rules = STATE.rules()
        for x in rules:
            if x.get("id") == r.get("id"):
                x["enabled"] = on
        STATE.save_rules(rules, "Switch on" if on else "Switch off", r.get("name", ""))
        draw()

    def move(r, step):
        rules = sorted(STATE.rules(), key=lambda x: (x.get("priority") or 9999))
        i = next(k for k, x in enumerate(rules) if x.get("id") == r.get("id"))
        j = max(0, min(len(rules) - 1, i + step))
        rules[i], rules[j] = rules[j], rules[i]
        for k, x in enumerate(rules, start=1):
            x["priority"] = k * 10
        STATE.save_rules(rules, "Reorder", r.get("name", ""))
        draw()
    draw()
    return box


def test_dialog():
    rules = applicable(STATE.rules(), STATE.cid)
    opts = leaf_options()
    hits, conflicts, bad = test_rules(rules, _tb(), STATE.cfg, set(opts))
    hits["Target"] = hits["Target"].map(lambda m: opts.get(m, m))
    with ui.dialog() as d, ui.card().classes("w-[1000px] max-w-[96vw]"):
        ui.label("Rule test on this company").classes("text-lg font-semibold")
        if bad:
            ui.html(f'<span class="pill err">Target row no longer exists: {", ".join(bad)}</span>', sanitize=True)
        if len(conflicts):
            ui.label(f"{len(conflicts)} GL(s) match rules pointing to different rows - the first rule wins").classes("text-amber-700 font-semibold")
            grid(conflicts, [text_col("GL Code", width=140), text_col("Rules", flex=1), text_col("Wins", width=200)], height=min(80 + 33 * len(conflicts), 220))
        else:
            ui.html('<span class="pill ok">✔ No conflicts</span>', sanitize=False)
        grid(hits, [text_col("Rule", width=200), text_col("GL Code", width=130), text_col("GL Name", flex=1), text_col("Target", flex=1)], height=380)
        ui.button("Close", on_click=d.close).props("flat").classes("self-end")
    d.open()


_ = (card, num_col)
