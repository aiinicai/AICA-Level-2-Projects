"""
compliance_page.py - Streamlit screen for Module 2: Compliance Applicability.

Flow: choose client -> enter facts for the financial year -> run the rule engine ->
review each result -> CA approves or overrides (with remarks).
All legal logic is in compliance_engine.py + compliance_rules/rules.json.
"""
from datetime import date, datetime

import pandas as pd
import streamlit as st

import compliance_engine as engine
import compliance_store as store
import database

ICON = {
    engine.APPLICABLE: "🟢",
    engine.NOT_APPLICABLE: "⚪",
    engine.VERIFY: "🟠",
    engine.INSUFFICIENT: "🔴",
}
YES_NO = ["Unknown", "Yes", "No"]


def _fmt_date(iso):
    """ISO date text -> dd-mm-yyyy."""
    try:
        return datetime.strptime(iso, "%Y-%m-%d").strftime("%d-%m-%Y")
    except (TypeError, ValueError):
        return iso or "-"


def _facts_form(client_id: int, financial_year: str, rules_doc: dict) -> None:
    """Facts the CA must supply because they are not in the approved profile."""
    stored = store.get_facts(client_id, financial_year)
    with st.expander(f"Facts entered by the CA for {financial_year}", expanded=True):
        st.caption("These are not in the extracted profile. Leave a fact as Unknown / blank if it is "
                   "not known: the engine will then say 'Insufficient information' instead of guessing.")
        with st.form(f"facts_form_{client_id}_{financial_year}"):
            entered = {}
            for fact in rules_doc["facts"]:
                key, label, kind = fact["key"], fact["label"], fact["type"]
                current = stored.get(key)
                if kind == "date":
                    known = st.checkbox(f"{label} is known", value=bool(current), key=f"k_{key}")
                    default = date.today()
                    if current:
                        try:
                            default = datetime.strptime(current, "%Y-%m-%d").date()
                        except ValueError:
                            pass
                    chosen = st.date_input(label, value=default, format="DD/MM/YYYY",
                                           help=fact.get("help"), key=f"v_{key}")
                    entered[key] = chosen.isoformat() if known else None
                elif kind == "boolean":
                    index = {"true": 1, "false": 2}.get(str(current).lower(), 0)
                    answer = st.selectbox(label, YES_NO, index=index, help=fact.get("help"),
                                          key=f"v_{key}")
                    entered[key] = {"Yes": "true", "No": "false"}.get(answer)
                else:
                    text = st.text_input(label, value=current or "", help=fact.get("help"),
                                         key=f"v_{key}")
                    text = text.strip().replace(",", "")
                    if text:
                        try:
                            float(text)
                        except ValueError:
                            st.warning(f"'{text}' is not a number; it will be ignored.")
                            text = ""
                    entered[key] = text or None
            entered_by = st.text_input("Name of the CA entering these facts", key="facts_by")
            submitted = st.form_submit_button("Save facts")
        if submitted:
            try:
                store.save_facts(client_id, financial_year, entered, entered_by)
                st.success("Facts saved.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def _decision_controls(item: dict, client_id: int) -> None:
    """CA decision on one assessed rule."""
    st.markdown(f"**CA decision:** {item['ca_status']}"
                + (f" - remarks: {item['ca_remarks']}" if item["ca_remarks"] else ""))
    with st.form(f"decision_{item['id']}"):
        choice = st.selectbox("Decision", ["Approved", "Overridden: Applicable",
                                           "Overridden: Not applicable"], key=f"d_{item['id']}",
                              help="'Approved' accepts the engine result. An override needs remarks.")
        remarks = st.text_area("Remarks (mandatory for an override)", key=f"r_{item['id']}")
        who = st.text_input("Reviewing CA name", key=f"w_{item['id']}")
        if st.form_submit_button("Save decision"):
            try:
                store.record_decision(item["id"], client_id, choice, who, remarks)
                st.success("Decision saved and logged.")
                st.rerun()
            except ValueError as error:
                st.error(str(error))


def _rule_register(rule_map: dict, rules_doc: dict) -> None:
    """Rules in use, with a CA verification status per rule."""
    with st.expander("Rule register (rules.json) and CA verification of rules"):
        st.caption(rules_doc.get("disclaimer", ""))
        st.caption(f"Rule set version: {rules_doc.get('rule_set_version')}")
        for rule in rules_doc["rules"]:
            info = rule_map[rule["rule_id"]]
            cols = st.columns([4, 2, 2])
            cols[0].write(f"**{rule['rule_id']}** - {rule['name']}  \n"
                          f"{rule['legislation']}, {rule['section']}")
            cols[1].write(info["status"] + (f" by {info['verified_by']} ({info['verified_at']})"
                                            if info["verified_by"] else ""))
            if info["status"] != "CA verified":
                with cols[2].popover("Mark verified"):
                    who = st.text_input("CA name", key=f"rv_{rule['rule_id']}")
                    st.caption("Confirm only after checking the rule against the primary legal text.")
                    if st.button("Confirm", key=f"rvb_{rule['rule_id']}"):
                        try:
                            store.set_rule_verification(info["db_id"], "CA verified", who)
                            st.rerun()
                        except ValueError as error:
                            st.error(str(error))
            sources = rule.get("sources", [])
            if sources:
                st.caption("Sources: " + "; ".join(f"{s['title']} ({s['url']})" for s in sources))


def page_compliance() -> None:
    clients = database.list_clients()
    if not clients:
        st.warning("No clients registered yet.")
        return
    try:
        rules_doc = engine.load_rules()
        store.init_store()
        rule_map = store.sync_rules(rules_doc)
    except Exception as error:  # a broken rules.json must not crash the app
        st.error(f"Could not load the compliance rules ({type(error).__name__}): {error}")
        return

    labels = {f"{c['client_name']} [ID {c['id']}]": c["id"] for c in clients}
    client_id = labels[st.selectbox("Client", list(labels))]
    profile = database.get_current_profile(client_id)
    if not profile:
        st.warning("This client has no CA-approved profile yet. Approve one in AI Document Extraction first.")
        return

    financial_year = profile["financial_year"] or ""
    if not engine.fy_start_year(financial_year):
        st.error("The approved profile has no readable financial year (e.g. 'FY 2025-26'). "
                 "Correct it by re-running extraction.")
        return
    st.write(f"**Approved profile:** {financial_year}, approved by {profile['approved_by']} "
             f"on {profile['approved_at']}")
    st.caption("The assessment uses only the CA-approved profile and the facts below.")

    _facts_form(client_id, financial_year, rules_doc)

    if st.button("▶ Run applicability assessment", type="primary"):
        try:
            facts = store.get_facts(client_id, financial_year)
            evaluation = engine.evaluate_all(profile, facts, rules_doc)
            count = store.save_assessment(client_id, profile["profile_id"], evaluation, rule_map)
            st.success(f"Assessment saved: {count} rules evaluated. CA review is still pending.")
        except Exception as error:
            st.error(f"The assessment could not be completed ({type(error).__name__}).")

    items = store.list_assessments(profile["profile_id"])
    if not items:
        st.info("No assessment yet. Save the facts and click 'Run applicability assessment'.")
        _rule_register(rule_map, rules_doc)
        return

    counts = pd.Series([i["outcome"] for i in items]).value_counts()
    cols = st.columns(4)
    for col, outcome in zip(cols, engine.OUTCOMES):
        col.metric(f"{ICON[outcome]} {outcome}", int(counts.get(outcome, 0)))
    pending = sum(1 for i in items if i["ca_status"] == "Pending CA review")
    st.caption(f"{pending} of {len(items)} results are awaiting CA review. Last assessed: "
               f"{items[0]['assessed_at']}.")
    st.warning("Indicative only. Each result is a rule-based aid and needs CA approval; "
               "all rules are 'Pending' CA verification until you mark them verified.")

    # Summary table: all results and statutory due dates visible without expanding
    summary = []
    for item in items:
        d = item["details"]
        summary.append({
            "Rule": item["rule_id"],
            "Compliance": item["name"],
            "Outcome": f"{ICON.get(item['outcome'], '')} {item['outcome']}",
            "Statutory due date": _fmt_date(d.get("statutory_due_date")) if d.get("statutory_due_date")
                                  else (d.get("due_date_note") or "-") if item["outcome"] == engine.APPLICABLE else "-",
            "CA review": item["ca_status"],
        })
    st.dataframe(pd.DataFrame(summary), hide_index=True)
    st.caption("Statutory due dates only. Internal CA target dates are tracked separately in the Tracker.")

    for item in items:
        details = item["details"]
        due = details.get("statutory_due_date")
        title = (f"{ICON.get(item['outcome'], '')} {item['rule_id']} - {item['name']}: {item['outcome']}"
                 + (f" | Due {_fmt_date(due)}" if due else ""))
        with st.expander(title):
            st.write(f"**Provision:** {item['legislation']}, {item['section']}")
            st.write(f"**Rule version:** {item['rule_version']} | **Rule CA status:** {item['rule_status']}")
            if item["rule"].get("threshold_text"):
                st.write(f"**Threshold / test:** {item['rule']['threshold_text']}")
            st.markdown("**Why this result**")
            for line in details.get("reason_lines", []):
                st.text(line)
            for note in details.get("flags", []) + details.get("annotations", []):
                st.info(note)
            if item["missing"]:
                st.error("Information missing: " + "; ".join(str(m) for m in item["missing"]))
            if details.get("inputs"):
                st.markdown("**Information used**")
                st.dataframe(pd.DataFrame([{"Item": k, "Value": v}
                                           for k, v in details["inputs"].items()]),
                             hide_index=True)
            if details.get("statutory_due_date") or details.get("due_date_note"):
                st.write(f"**Statutory due date:** {_fmt_date(details.get('statutory_due_date'))}")
                if details.get("due_date_note"):
                    st.caption(details["due_date_note"])
            if item["rule"].get("notes"):
                st.caption(f"Notes: {item['rule']['notes']}")
            _decision_controls(item, client_id)

    _rule_register(rule_map, rules_doc)