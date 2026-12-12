"""Page 3: cleaning rules - value maps (STATUS), aliases (departments), text case, tolerance."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from core.clean import raw_key
from core.config import ConfigError, save_rules
from core.models import FieldType
from ui.state import Workspace, get_ws
from ui.theme import hero

CASES = ["as_is", "upper", "title", "lower"]


def render() -> None:
    """Render the cleaning-rules page."""
    ws = get_ws()
    hero("Cleaning rules",
         "Standardise text before consolidation: value maps (e.g. STATUS 1 → Active), "
         "aliases for spelling variants, text case and the amount tolerance for checks.",
         "Step 3 of 4")
    if not ws.sources:
        st.info("Upload files first.")
        return
    state = ws.ensure_mapping()
    rules = ws.rules.model_copy(deep=True)
    text_fields = [f for f in state.fields if f.dtype == FieldType.TEXT and not f.ignored and not f.sensitive]

    c1, c2, c3 = st.columns([1, 1, 2])
    rules.amount_tolerance = c1.number_input(
        "Amount tolerance (Rs)", min_value=0.0, value=float(rules.amount_tolerance), step=0.5,
        help="Differences up to this amount are accepted in gross / deduction / net checks.")
    rules.flag_negative = c2.toggle("Flag negative amounts", value=rules.flag_negative)
    c3.caption(f"Rules are saved per profile in your user folder (`rules/{ws.profile_name}.json`) and apply "
               "to every consolidation run.")

    tabs = st.tabs(["Value maps", "Aliases", "Text case"])
    labels = {f.id: f.label for f in text_fields}
    with tabs[0]:
        st.caption("Map raw codes to meaningful values. Every value seen in the files is listed; a value "
                   "without a mapping is flagged as a warning during validation.")
        default = "STATUS" if "STATUS" in labels else next(iter(labels), None)
        fid = st.selectbox("Field", list(labels), format_func=labels.get,
                           index=list(labels).index(default) if default in labels else 0, key="vm_field")
        if fid:
            rules.value_maps[fid] = _map_editor(ws, fid, rules.value_maps.get(fid, {}), "Mapped value", f"vm_{fid}",
                                                fill_same=False)
            if not rules.value_maps[fid]:
                rules.value_maps.pop(fid)
    with tabs[1]:
        st.caption("Merge spelling variants into one standard value (case-insensitive). Leave the standard "
                   "value blank to keep a value as it is.")
        default = "DEPARTMENT" if "DEPARTMENT" in labels else next(iter(labels), None)
        fid = st.selectbox("Field", list(labels), format_func=labels.get,
                           index=list(labels).index(default) if default in labels else 0, key="al_field")
        if fid:
            rules.aliases[fid] = _map_editor(ws, fid, rules.aliases.get(fid, {}), "Standard value", f"al_{fid}",
                                             fill_same=False)
            if not rules.aliases[fid]:
                rules.aliases.pop(fid)
    with tabs[2]:
        st.caption("Text is always trimmed and repeated spaces collapsed. Optionally change the case.")
        df = pd.DataFrame([{"Field id": f.id, "Field": f.label, "Case": rules.text_case.get(f.id, "as_is")}
                           for f in text_fields])
        ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["Field id", "Field"],
                            column_config={"Case": st.column_config.SelectboxColumn(options=CASES)},
                            key="case_editor")
        rules.text_case = {r["Field id"]: r["Case"] for _, r in ed.iterrows() if r["Case"] != "as_is"}

    changed = _comparable(rules) != _comparable(ws.rules)
    b1, b2 = st.columns([1, 4])
    if b1.button("💾 Save rules", type="primary", disabled=not changed):
        try:
            save_rules(rules)
            ws.rules = rules
            st.success("Rules saved. Re-run consolidation to apply them.")
        except ConfigError as exc:
            st.error(str(exc))
    if changed:
        b2.caption("Unsaved changes.")


def _comparable(rules) -> dict:
    """Rules as a dict with empty per-field maps removed, so an empty entry is not a change."""
    d = rules.model_dump()
    for k in ("value_maps", "aliases"):
        d[k] = {f: m for f, m in d[k].items() if m}
    return d


def _observed(ws: Workspace, fid: str) -> pd.DataFrame:
    """Distinct raw values of a field across all sources with counts."""
    counts: dict[str, int] = {}
    state = ws.mapping
    for s in ws.ordered_sources():
        cols = [c for c in state.cell(s.source_id, fid).source_cols if c in s.table.data.columns]
        for c in cols:
            for v in s.table.data[c].dropna():
                k = raw_key(v)
                if k:
                    counts[k] = counts.get(k, 0) + 1
    return pd.DataFrame(sorted(counts.items()), columns=["Raw value", "Rows"])


def _map_editor(ws: Workspace, fid: str, current: dict[str, str], target: str, key: str,
                fill_same: bool) -> dict[str, str]:
    obs = _observed(ws, fid)
    cur = {k.strip().casefold(): v for k, v in current.items()}
    rows = [{"Raw value": r["Raw value"], "Rows": int(r["Rows"]),
             target: cur.get(r["Raw value"].casefold(), r["Raw value"] if fill_same else "")}
            for _, r in obs.iterrows()]
    seen = {r["Raw value"].casefold() for r in rows}
    rows += [{"Raw value": k, "Rows": 0, target: v} for k, v in current.items() if k.strip().casefold() not in seen]
    df = pd.DataFrame(rows, columns=["Raw value", "Rows", target])
    st.caption(f"{len(obs)} distinct value(s) found in the loaded files.")
    ed = st.data_editor(df, hide_index=True, width="stretch", disabled=["Raw value", "Rows"], key=key,
                        height=min(36 * (len(df) + 1) + 4, 520))
    return {str(r["Raw value"]): str(r[target]).strip() for _, r in ed.iterrows()
            if r[target] is not None and str(r[target]).strip()}
