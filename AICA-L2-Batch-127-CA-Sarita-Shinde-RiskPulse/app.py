"""RiskPulse Forensic Engine. Run with:  streamlit run app.py"""
import time
from datetime import date
from pathlib import Path

import pandas as pd
import streamlit as st

from riskpulse import engine, graphs, loader, pwa, report, theme
from riskpulse import config
from riskpulse.config import COMPANY, CURRENCIES, DEPTH_NAMES, Params, cur
from riskpulse.engine import mny

st.set_page_config(page_title="RiskPulse Forensic Engine", page_icon="📡", layout="wide")
HERE = Path(__file__).parent
PAGES = ["① Load & register", "② Forensic run", "③ Cases", "④ Alerts", "⑤ Register update", "⑥ Audit programme", "⑦ Reports"]
RC = {"Low": "#D6F0EA", "Medium": "#FFF3C8", "High": "#FFE0C2", "Critical": "#F8C9CF"}
st.markdown(theme.CSS, unsafe_allow_html=True)
st.markdown("<style>.stApp{background:linear-gradient(180deg,#F1F8FA 0%,#FFFFFF 38%)}</style>", unsafe_allow_html=True)

S = st.session_state
for k, v in dict(book=None, file_log=[], cycles=[], registers=[], plans=[], reg_dec={}, aud_dec={}, changes=[], history=[],
                 approver="Head of Internal Audit", reports=None).items():
    S.setdefault(k, v)
if S.get("goto"):
    S["page"] = S.pop("goto")

# ------------------------------------------------------------------ sidebar
with st.sidebar:
    st.markdown('<div class="rp-brand"><b>Risk<i>Pulse</i></b><span>Risk register in. Forensic depth set by risk. Findings back into the register. Audit programme refreshed.</span></div>', unsafe_allow_html=True)
    page = st.radio("Navigate", PAGES, key="page", label_visibility="collapsed")
    st.success("🔒 Runs on this computer only.\nNo data is sent anywhere. No AI is used at run time.")
    with st.expander("Rules and parameters"):
        currency = st.selectbox("Currency label", CURRENCIES, help="A display label only. The demo amounts are dummy and are not converted.")
        config.CUR["code"] = currency
        po_limit = st.number_input(f"PO approval limit ({cur()})", 1000, 200000, 10000, 500)
        band = st.slider("'Just below the limit' starts at (% of limit)", 70, 99, 90)
        window = st.number_input("Days between documents that keep a burst together", 1, 60, 14)
        wo = st.number_input(f"Large write-off threshold ({cur()})", 500, 100000, 5000, 500)
        mat = st.number_input(f"Materiality ({cur()})", 1000, 1000000, 25000, 1000)
        rec = st.number_input("Personal records that count as material", 100, 1000000, 1000, 100)
        notify = st.number_input("Breach notification window (hours)", 24, 240, 72, 24, help="Set this to your regulator's rule.")
        asof = st.date_input("Review date", date(2025, 12, 31))
        st.caption("Changes apply the next time a cycle runs.")
    params = Params(as_of=asof, po_limit=float(po_limit), near_band=band / 100, burst_window_days=int(window),
                    dup_window_days=int(window), writeoff_threshold=float(wo), materiality=float(mat), records_material=int(rec),
                    notify_hours=int(notify), currency=currency)
    if st.button("Start over"):
        for k in [k for k in S.keys() if k not in ("page",)]:
            del S[k]
        S["goto"] = PAGES[0]
        st.rerun()
    st.caption("Fictional demo data. Findings are indicators for inquiry, not conclusions about any person. "
               "The tool proposes; the risk owner and the CA decide.")

# ------------------------------------------------------------------ helpers
cycles = S.cycles
loaded, ran = S.book is not None, bool(cycles)
reg_changed = bool(S.changes) or any(d["status"] == "Approved" for d in S.reg_dec.values())
aud_changed = len(cycles) > 1 or any(v == "Approved" for v in S.aud_dec.values())
flags = [loaded, loaded, ran, ran, reg_changed, aud_changed]
names = ["1 Risk register", "2 Depth set by risk", "3 Forensic tests", "4 Findings & alerts", "5 Register update", "6 Audit programme"]
first_todo = next((i for i, f in enumerate(flags) if not f), None)
chips = "".join(f'<span class="rp-chip {"rp-done" if f else "rp-now" if i == first_todo else "rp-todo"}">{"✓ " if f else ""}{n}</span>' for i, (n, f) in enumerate(zip(names, flags)))
_k = None
if cycles:
    _cy = cycles[-1]
    _k = [("Cycle", _cy.n), ("Tests", f"{sum(t['ran'] for t in _cy.tests_run)}/{len(_cy.tests_run)}"), ("Cases", len(_cy.cases)),
          (f"Exposure {_cy.params.currency}", f"{sum(c['exposure'] for c in _cy.cases):,.0f}"), ("Records", f"{sum(c['records'] for c in _cy.cases):,}")]
_hero = theme.hero_html(kpis=_k)      # our own, trusted HTML: an animated map; nothing is loaded from the internet
if hasattr(st, "iframe"):
    st.iframe(_hero, height=236)
else:                                  # older Streamlit versions
    import streamlit.components.v1 as components
    components.html(_hero, height=236)
st.markdown(f'<div class="rp-loop">{chips}</div>', unsafe_allow_html=True)


def summarize(cy):
    return dict(n=cy.n, tests=cy.tests_run, flagged=sum(f["status"] == "flagged" for f in cy.findings),
                cleared=sum(f["status"] == "cleared" for f in cy.findings), cases=len(cy.cases), exposure=sum(c["exposure"] for c in cy.cases),
                records=sum(c["records"] for c in cy.cases))


def clear_widget_keys():
    for k in [k for k in S.keys() if str(k).startswith(("w_rd_", "w_rn_", "w_ad_"))]:
        del S[k]


def run_cycle_ui(reg, plan, n):
    with st.status(f"RiskPulse cycle {n} is running…", expanded=True) as status:
        def prog(step, detail):
            st.write(f"**{step}**: {detail}")
            time.sleep(0.6)
        cy = engine.run_cycle(S.book, reg, plan, params, n, prog)
        time.sleep(0.5)
        status.update(label=f"Cycle {n} complete: {len(cy.cases)} cases, {sum(f['status'] == 'flagged' for f in cy.findings)} findings flagged", state="complete", expanded=False)
    S.cycles.append(cy)
    S.history.append(summarize(cy))
    S.reg_dec, S.aud_dec, S.reports = {}, {}, None
    clear_widget_keys()
    S.view_cycle = n
    time.sleep(0.7)
    S["goto"] = PAGES[1]
    st.rerun()


def effective_register(cy):
    ids = {r for r, d in S.reg_dec.items() if d["status"] == "Approved"}
    return engine.apply_register(cy.register, cy.reg_proposals, ids, S.approver, params.as_of, cy.n, cy.tests_run)


def audit_props(cy):
    eff, _ = effective_register(cy)
    return engine.propose_audit(cy.plan, eff, cy.cases, params)


SETTLED_MSG = ("**Settled.** Cycle {n} has nothing left to approve: the register and the audit programme already reflect the evidence, "
               "so the loop stops here. Next: ⑦ Reports to produce the workpaper, or Start over to run the demo again.")


LOOP_NOTE = ("Where you are: cycle {n}. Order of work: ⑤ approve the register changes, ⑥ approve the programme changes, then press Apply to run cycle {m}. "
             "With the demo data and everything approved, the loop settles at cycle 3 and the app tells you when to stop.")


def to_reports():
    S["goto"] = PAGES[6]


def settled(cy):
    """True when there is nothing left to approve: no register change and no programme change is proposed."""
    return (not [p for p in cy.reg_proposals if p["action"] in ("Raise", "Cool")]
            and not [a for a in audit_props(cy) if a["action"] in ("Change", "Add")])


def advance():
    cy = S.cycles[-1]
    reg_next, log = effective_register(cy)
    props = engine.propose_audit(cy.plan, reg_next, cy.cases, params)
    plan_next = engine.apply_audit(cy.plan, props, {a for a, s in S.aud_dec.items() if s == "Approved"})
    S.changes = S.changes + log
    S.registers.append(reg_next)
    S.plans.append(plan_next)
    run_cycle_ui(reg_next, plan_next, cy.n + 1)


def pick_cycle():
    if len(cycles) == 1:
        return cycles[0]
    if S.get("view_cycle") not in [c.n for c in cycles]:
        S.view_cycle = cycles[-1].n
    n = st.radio("Show cycle", [c.n for c in cycles], horizontal=True, key="view_cycle")
    return next(c for c in cycles if c.n == n)


def rating_style(t, cols):
    return t.style.map(lambda v: f"background:{RC.get(v, '')};font-weight:700;text-align:center" if v in RC else "", subset=cols)


def need_cycle():
    if not cycles:
        st.info("Load the company on page ① and run cycle 1 first.")
        return True
    return False


# ------------------------------------------------------------------ KPI strip
if cycles:
    cy, prev = cycles[-1], (cycles[-2] if len(cycles) > 1 else None)
    h, hp = summarize(cy), (summarize(prev) if prev else None)
    k = st.columns(7)
    k[0].metric("Cycle", cy.n)
    k[1].metric("Tests that ran", f"{sum(t['ran'] for t in cy.tests_run)} / {len(cy.tests_run)}",
                (f"{sum(t['ran'] for t in cy.tests_run) - sum(t['ran'] for t in prev.tests_run):+d}" if prev else None), delta_color="off")
    k[2].metric("Findings flagged", h["flagged"], f"{h['flagged'] - hp['flagged']:+d}" if hp else None, delta_color="off")
    k[3].metric("Cleared with a reason", h["cleared"], f"{h['cleared'] - hp['cleared']:+d}" if hp else None, delta_color="off")
    k[4].metric("Connected cases", h["cases"], f"{h['cases'] - hp['cases']:+d}" if hp else None, delta_color="off")
    k[5].metric(f"Exposure ({cy.params.currency})", f"{h['exposure']:,.0f}", f"{h['exposure'] - hp['exposure']:+,.0f}" if hp else None, delta_color="inverse")
    k[6].metric("Personal records involved", f"{h['records']:,}", f"{h['records'] - hp['records']:+,}" if hp else None, delta_color="off")

# ================================================================== ① LOAD & REGISTER
if page == PAGES[0]:
    st.subheader("Step 1 · Load the data and read the risk register")
    st.write("One Excel workbook holds the risk register, the audit programme and the company's HR, finance, IT and operations records. "
             "It stays on this computer; Python reads it in place.")
    mode = st.radio("Source", ["Demo company (fictional)", "A workbook on this computer"], horizontal=True)
    path = HERE / "demo_data" / "northgate_dummy_data.xlsx"
    if mode.startswith("A workbook"):
        path = Path(st.text_input("Path to the .xlsx workbook", str(path)))
    else:
        st.markdown(f"**{COMPANY}**: makes and trades industrial goods · 62 employees · 40 vendors · 24 data sheets · calendar 2025 · amounts in {cur()} (label only)")
    if st.button("▶  Load", type="primary"):
        try:
            book, log = loader.load_path(path)
            bad = loader.check_sheets(book)
        except Exception as e:
            st.error(f"Could not read the workbook: {e}")
            bad, book = ["unreadable"], None
        if bad and book is not None:
            for b in bad:
                st.error(b)
        elif book is not None:
            for k in [k for k in S.keys() if k not in ("page",)]:
                del S[k]
            S.book, S.file_log = book, log
            S.registers, S.plans = [engine.prepare_register(book["Risks"])], [book["AuditPlan"].assign(base_hours=book["AuditPlan"].hours, status="Planned")]
            for k, v in dict(cycles=[], reg_dec={}, aud_dec={}, changes=[], history=[], approver="Head of Internal Audit", reports=None).items():
                S[k] = v
            st.rerun()
    if S.book is not None:
        reg = S.registers[-1]
        st.markdown(f"##### Risk register (version {len(S.registers)})")
        st.markdown(theme.rating_summary_html(reg), unsafe_allow_html=True)
        st.markdown(theme.register_html(reg), unsafe_allow_html=True)
        a, b = st.columns([1, 1])
        a.plotly_chart(graphs.fig_heatmap(reg, None, "Where the risks sit now"), key="heat0", config={"displayModeBar": False})
        with b:
            st.markdown("##### The register decides how deep the tests go")
            st.markdown("- **Low** residual risk → **Baseline**: single-source known red-flag tests, annually\n"
                        "- **Medium** → **Standard**: two sources joined, quarterly\n"
                        "- **High / Critical** → **Deep**: three or more sources joined to find behavioural, cross-source patterns, monthly\n\n"
                        "Every risk keeps its baseline tests, so a low rating never means *no* testing.")
            st.caption("Rating bands: Low 1-7 · Medium 8-14 · High 15-19 · Critical 20-25 (likelihood x impact).")
        st.markdown("##### Test plan: which tests this register will run")
        rows = engine.plan_tests(reg)
        pt = pd.DataFrame([dict(Test=r["test"], Type=r["kind"], Name=r["name"], Risk=r["risk"], Depth=r["depth_name"], Joins=", ".join(r["sources"]),
                                Plan="Runs" if r["run"] else f"Held back until the risk reaches {r['depth_name']} depth") for r in rows])
        st.dataframe(pt.style.map(lambda v: "background:#cdebd7" if v == "Runs" else "background:#fff1b8" if str(v).startswith("Held") else "", subset=["Plan"]), hide_index=True)
        with st.expander("Data sheets and fingerprints"):
            fl = pd.DataFrame(S.file_log)
            st.dataframe(fl.assign(sha256=fl.sha256.str[:16] + "…"), hide_index=True)
        if not cycles:
            if st.button("▶  Run forensic cycle 1", type="primary"):
                run_cycle_ui(S.registers[-1], S.plans[-1], 1)
        else:
            st.success("Cycle 1 has run. Open ② Forensic run.")

# ================================================================== ② FORENSIC RUN
elif page == PAGES[1]:
    st.subheader("Step 2 · The forensic run")
    if not need_cycle():
        cy = pick_cycle()
        prev = next((c for c in cycles if c.n == cy.n - 1), None)
        prev_sigs = {f["sig"] for f in prev.findings} if prev else set()
        with st.expander("The six agents, and what each one did in this cycle", expanded=True):
            done = {s: d for s, d in cy.agent_log}
            ag = pd.DataFrame([dict(Step=i, Agent=a, Job=j, **{"What it did in this cycle": done.get(a, "")}) for i, (a, j) in enumerate(engine.AGENTS, 1)])
            st.dataframe(ag, hide_index=True)
            st.caption("Each agent follows fixed rules, so any result can be re-performed. None of them is an AI model.")
        st.write("The risk register set each risk's depth. Only tests allowed at that depth ran. "
                 + ("Deeper tests that were held back in the earlier cycle have now run." if prev else ""))
        tt = pd.DataFrame([dict(Test=t["test"], Type=t["kind"], Name=t["name"], Risk=t["risk"], Depth=t["depth_name"], Ran="✔" if t["ran"] else "held back",
                                Flagged=t["flagged"] if t["ran"] else None, Cleared=t["cleared"] if t["ran"] else None, Joins=", ".join(t["sources"])) for t in cy.tests_run])
        st.dataframe(tt.style.map(lambda v: "background:#cdebd7;text-align:center" if v == "✔" else "background:#eef0f3;color:#8a97a3;text-align:center" if v == "held back" else "", subset=["Ran"]), hide_index=True)
        fl_ = [f for f in cy.findings if f["status"] == "flagged"]
        n_ctrl = sum(f["kind"] == "Control signal" for f in fl_)
        st.markdown(f"##### Findings: {n_ctrl} control signals and {len(fl_) - n_ctrl} forensic indicators flagged")
        st.caption("A control signal shows where a control is missing or did not operate. A forensic indicator shows what the data says happened. "
                   "Together they tell you where the door was unlocked and whether anyone walked through.")
        show = st.radio("Show", ["Flagged", "Cleared (with reasons)", "All"], horizontal=True)
        fs = [f for f in cy.findings if show == "All" or (show == "Flagged") == (f["status"] == "flagged")]
        ft = pd.DataFrame([dict(ID=f["id"], Test=f["test"], Type=f["kind"], Risk=f["risk"], Depth=DEPTH_NAMES[f["depth"]], Severity=f["sev"], Status=f["status"],
                                New="new" if prev and f["sig"] not in prev_sigs and f["status"] == "flagged" else "", Seen=f["detail"],
                                Reason=f["reason"]) for f in fs])
        if len(ft):
            st.dataframe(ft.style.map(lambda v: "background:#f6c1c1" if v == 3 else "background:#ffd9b8" if v == 2 else "", subset=["Severity"])
                         .map(lambda v: "background:#cdebd7" if v == "cleared" else "", subset=["Status"]), hide_index=True, height=420)
        else:
            st.info("Nothing to show.")
        if cy.observations:
            with st.expander(f"{len(cy.observations)} minor observations (low severity, below materiality, not connected to anything else)"):
                for o in cy.observations:
                    st.markdown(f"- **{o['id']}**: " + " ".join(f["detail"] for f in o["findings"]))
        if cy.n == 1 and not prev:
            st.info("Open ③ Cases to see what the findings connect to. Then ⑤ Register update to see what RiskPulse proposes.")

# ================================================================== ③ CASES
elif page == PAGES[2]:
    st.subheader("Step 3 · Cases: findings connected by shared accounts, vendors and people")
    if not need_cycle():
        cy = pick_cycle()
        prev = next((c for c in cycles if c.n == cy.n - 1), None)
        prev_sigs = {f["sig"] for f in prev.findings} if prev else set()
        st.write("A single test sees one slice. RiskPulse links findings that share an account, vendor or acting person, so several small signals become one story. "
                 "Approvers are shown but do not link cases on their own.")
        labels = {c["id"]: f"{c['id']} · {c['title']} · {mny(c['exposure'])}" + (f" · {c['records']:,} records" if c["records"] else "") + f" · risks {', '.join(c['risks'])}" for c in cy.cases}
        if S.get("case_pick") not in labels:
            S.case_pick = next(iter(labels))
        pick = st.radio("Choose a case", list(labels), format_func=labels.get, key="case_pick")
        c = next(x for x in cy.cases if x["id"] == pick)
        sev = {3: ("#c8283a", "HIGH SEVERITY"), 2: ("#d9a400", "MODERATE")}.get(c["sev"], ("#7a8793", "LOW"))
        st.markdown(f"""<div class="rp-card {'rp-red' if c['sev'] >= 3 else 'rp-amber'}"><span class="rp-badge" style="background:{sev[0]};color:#fff">{sev[1]}</span><span class="rp-badge" style="background:#eef1f5;color:#1F3864;border:1px solid #c9d1d9">{c['pattern'].upper()}</span>
<div class="rp-amt">{mny(c['exposure']) if c['exposure'] or not c['records'] else f"{c['records']:,} personal records"}</div>{f"<b>{c['records']:,} personal records involved</b> · " if c['records'] and c['exposure'] else ""}<b>{c['headline']}</b><br><small>{c['summary']}</small></div>""", unsafe_allow_html=True)
        st.markdown("##### What the evidence says (oldest first)")
        for f in sorted(c["findings"], key=lambda f: (f["dates"][0] if f["dates"] else pd.Timestamp("2100-01-01"), f["test"])):
            col = {1: "#2e9d5b", 2: "#d9a400", 3: "#c8283a"}[f["depth"]] if False else {1: "#7a8793", 2: "#2a6fb0", 3: "#1F3864"}[f["depth"]]
            new = '<span class="rp-badge" style="background:#e8742a;color:#fff">NEW AT THIS DEPTH</span>' if prev and f["sig"] not in prev_sigs else ""
            kind = ('<span class="rp-badge" style="background:#eef1f5;color:#5b6670;border:1px solid #c9d1d9">control signal</span>' if f["kind"] == "Control signal"
                    else '<span class="rp-badge" style="background:#fbe6e8;color:#8a1c24;border:1px solid #e9b8bd">forensic indicator</span>')
            st.markdown(f'<span class="rp-badge" style="background:{col};color:#fff">{f["test"]} · {DEPTH_NAMES[f["depth"]]}</span>{kind}{new} {f["detail"]}', unsafe_allow_html=True)
        st.markdown("##### Who and what is connected")
        st.plotly_chart(graphs.fig_network(c), key=f"net_{cy.n}_{pick}", config={"displayModeBar": False})
        tl = graphs.fig_timeline(c)
        if tl is not None:
            st.markdown("##### Timeline: activity against approver leave")
            st.plotly_chart(tl, key=f"tl_{cy.n}_{pick}", config={"displayModeBar": False})
        with st.expander("Questions for management", expanded=True):
            for i, q in enumerate(c["questions"], 1):
                st.markdown(f"{i}. {q}")
        with st.expander("Next audit steps"):
            for i, q in enumerate(c["steps"], 1):
                st.markdown(f"{i}. {q}")
        if prev is None and any(t["ran"] is False for t in cy.tests_run):
            st.caption("Some deeper tests have not run yet because the register rates their risks below Deep. See ⑤ Register update.")

# ================================================================== ④ ALERTS
elif page == PAGES[3]:
    st.subheader("Step 4 · Alerts")
    if not need_cycle():
        cy = pick_cycle()
        st.write("Alerts go to a local log on this computer. They are not emailed, so no data leaves it.")
        c = st.columns(4)
        for col, lv in zip(c, ["CRITICAL", "HIGH", "DUE", "GAP"]):
            col.metric(lv.title(), sum(a["level"] == lv for a in cy.alerts))
        at = pd.DataFrame([dict(Date=a["date"].strftime("%d %b %Y"), Level=a["level"], Risk=a["risk"], Case=a["case"], Message=a["message"]) for a in cy.alerts])
        cs = {"CRITICAL": "#f6c1c1", "HIGH": "#ffd9b8", "DUE": "#fff1b8", "GAP": "#e6eaef"}
        st.dataframe(at.style.map(lambda v: f"background:{cs.get(v, '')};font-weight:700" if v in cs else "", subset=["Level"]), hide_index=True)
        st.caption("CRITICAL/HIGH: connected cases. DUE: testing frequency set by the risk's depth has lapsed. GAP: no automated test exists for the risk.")
        st.download_button("⬇ Alert log (text file)", engine.alert_log_text(cy), f"riskpulse_alerts_cycle{cy.n}.log", "text/plain")

# ================================================================== ⑤ REGISTER UPDATE
elif page == PAGES[4]:
    st.subheader("Step 5 · From findings back into the risk register")
    if not need_cycle():
        cy = cycles[-1]
        st.caption(LOOP_NOTE.format(n=cycles[-1].n, m=cycles[-1].n + 1))
        st.info("**Independence.** RiskPulse proposes; it never rewrites the register. Each change goes to the risk owner and the Head of Internal Audit "
                "for a decision, with the reason and the evidence, and is logged.")
        S.setdefault("w_approver", S.approver)

        def set_approver():
            S.approver = S.w_approver
        st.text_input("Approver (name or role recorded in the change log)", key="w_approver", on_change=set_approver)
        props = cy.reg_proposals

        def dec_cb(rid):
            S.reg_dec[rid] = {"status": S[f"w_rd_{rid}"], "note": S.get(f"w_rn_{rid}", "")}

        def approve_all():
            for p in props:
                if p["action"] in ("Raise", "Cool"):
                    S.reg_dec[p["risk_id"]] = {"status": "Approved", "note": S.get(f"w_rn_{p['risk_id']}", "Agreed with risk owner")}
                    S[f"w_rd_{p['risk_id']}"] = "Approved"
        eff, _ = effective_register(cy)
        st.plotly_chart(graphs.fig_heatmap(cy.register, eff, f"Cycle {cy.n}: current rating to proposed rating (approved changes only)"), key=f"heat_{cy.n}", config={"displayModeBar": False})
        st.markdown("##### Proposals")
        changed = [p for p in props if p["action"] in ("Raise", "Cool")]
        st.button(f"Approve all {len(changed)} proposed changes", on_click=approve_all)
        for p in props:
            with st.container(border=True):
                a, b = st.columns([3, 2])
                tag = {"Raise": "🔺 Raise", "Cool": "🔻 Cool", "No change": "➖ No change", "Not covered": "⚠ Not covered"}[p["action"]]
                a.markdown(f"**{p['risk_id']} · {p['risk']}**  \nOwner: {p['owner']} · {tag}  \n"
                           f"Score {p['score']} ({p['rating']}) → **{p['new_score']} ({p['new_rating']})**, depth {p['depth_name']} → {p['new_depth_name']}")
                a.caption("; ".join(p["reasons"]) + (f"  Evidence: {', '.join(p['finding_ids'][:8])}" if p["finding_ids"] and p["action"] in ("Raise", "Cool") else ""))
                if p["action"] in ("Raise", "Cool"):
                    d = S.reg_dec.get(p["risk_id"], {})
                    S.setdefault(f"w_rd_{p['risk_id']}", d.get("status", "Pending"))
                    S.setdefault(f"w_rn_{p['risk_id']}", d.get("note", ""))
                    b.selectbox("Decision", ["Pending", "Approved", "Rejected"], key=f"w_rd_{p['risk_id']}", on_change=dec_cb, args=(p["risk_id"],))
                    b.text_input("Note", key=f"w_rn_{p['risk_id']}", on_change=dec_cb, args=(p["risk_id"],))
        n_app = sum(d["status"] == "Approved" for d in S.reg_dec.values())
        n_aud5 = sum(v == "Approved" for v in S.aud_dec.values())
        st.markdown("---")
        if settled(cy):
            st.success(SETTLED_MSG.format(n=cy.n))
            st.button("Go to ⑦ Reports", on_click=to_reports, type="primary", key="rep5")
        else:
            st.write(f"**{n_app} register change(s) approved.** Next: ⑥ Audit programme, then run the next cycle so the deeper tests can run.")
            if st.button(f"▶  Apply approved changes and run cycle {cy.n + 1}", type="primary", disabled=(n_app + n_aud5) == 0, key="adv5"):
                advance()
            if n_app + n_aud5 == 0:
                st.caption("This button switches on once you approve at least one change above.")
        if S.changes:
            st.markdown("##### Register change log")
            cl = pd.DataFrame(S.changes)
            st.dataframe(cl.assign(date=cl.date.dt.strftime("%d %b %Y"))[["cycle", "risk_id", "action", "score_from", "score_to", "rating_from", "rating_to", "approved_by", "date", "reason"]], hide_index=True)
        if len(S.history) > 1:
            st.markdown("##### Loop so far")
            st.dataframe(pd.DataFrame(report.history_rows(S.history)), hide_index=True)

# ================================================================== ⑥ AUDIT PROGRAMME
elif page == PAGES[5]:
    st.subheader("Step 6 · The audit programme refreshes from residual risk")
    if not need_cycle():
        cy = cycles[-1]
        props = audit_props(cy)
        st.write("Priority, timing and effort follow the approved risk ratings. Special reviews are added for severe connected cases. "
                 "Low-risk areas are pushed later, never dropped: they keep their annual baseline test.")
        st.caption(LOOP_NOTE.format(n=cy.n, m=cy.n + 1))
        pend = [p for p in cy.reg_proposals if p["action"] in ("Raise", "Cool") and S.reg_dec.get(p["risk_id"], {}).get("status", "Pending") == "Pending"]
        if pend:
            st.warning(f"{len(pend)} register proposal(s) on page ⑤ are still pending, so the programme below follows the current ratings only. "
                       "Approve them on page ⑤ to see every programme change.")

        def aud_cb(aid):
            S.aud_dec[aid] = S[f"w_ad_{aid}"]

        def aud_all():
            for a in props:
                if a["action"] in ("Change", "Add"):
                    S.aud_dec[a["audit_id"]] = "Approved"
                    S[f"w_ad_{a['audit_id']}"] = "Approved"
        todo = [a for a in props if a["action"] in ("Change", "Add")]
        hours_now = sum(a["hrs_from"] for a in props)
        hours_new = sum(a["hrs_to"] for a in props if a["action"] != "Change" and a["action"] != "Add" or S.aud_dec.get(a["audit_id"]) == "Approved") + \
            sum(a["hrs_from"] for a in props if a["action"] == "Change" and S.aud_dec.get(a["audit_id"]) != "Approved")
        c = st.columns(3)
        c[0].metric("Engagements to change or add", len(todo))
        c[1].metric("Hours in the programme now", f"{hours_now:,}")
        c[2].metric("Hours after approved changes", f"{hours_new:,}", f"{hours_new - hours_now:+,}", delta_color="off")
        n_ok = sum(S.aud_dec.get(a["audit_id"]) == "Approved" for a in todo)
        if not todo:
            if not settled(cy):
                st.info("Approve register changes on page ⑤ first; the programme follows the approved ratings.")
        elif n_ok < len(todo):
            st.info(f"**{len(todo) - n_ok} programme change(s) are waiting for your decision.** Press **Approve all {len(todo)}** below (or decide one by one in the list), "
                    "then press Apply at the bottom of this page.")
        st.button(f"Approve all {len(todo)}", on_click=aud_all)
        for a in props:
            with st.container(border=True):
                x, y = st.columns([4, 1.4])
                tag = {"Change": "✏ Change", "Add": "➕ Add", "No change": "➖ No change"}[a["action"]]
                moves = (f"Quarter {a['q_from']} → **{a['q_to']}** · Priority {a['prio_from']} → **{a['prio_to']}** · Hours {a['hrs_from']} → **{a['hrs_to']}**"
                         if a["action"] != "No change" else f"{a['q_to']} · {a['prio_to']} · {a['hrs_to']} h")
                x.markdown(f"**{a['audit_id']} · {a['title']}**  \n{tag} · {a['risk_id']} {a['rating']}  \n{moves}")
                x.caption(a["reason"])
                if a["action"] in ("Change", "Add"):
                    S.setdefault(f"w_ad_{a['audit_id']}", S.aud_dec.get(a["audit_id"], "Pending"))
                    y.selectbox("Decision", ["Pending", "Approved", "Rejected"], key=f"w_ad_{a['audit_id']}", on_change=aud_cb, args=(a["audit_id"],))
        gaps = [p for p in cy.reg_proposals if p["action"] == "Not covered"]
        if gaps:
            st.warning("Coverage gaps (no automated test, manual audit only): " + "; ".join(f"{p['risk_id']} {p['risk']}" for p in gaps))
        n_reg = sum(d["status"] == "Approved" for d in S.reg_dec.values())
        n_aud = sum(v == "Approved" for v in S.aud_dec.values())
        if settled(cy):
            st.success(SETTLED_MSG.format(n=cy.n))
            st.button("Go to ⑦ Reports", on_click=to_reports, type="primary", key="rep6")
        else:
            if st.button(f"▶  Apply approved changes and run cycle {cy.n + 1}", type="primary", disabled=(n_reg + n_aud) == 0, key="adv6"):
                advance()
            if n_reg + n_aud == 0:
                st.caption("This button switches on once you approve at least one register change (page ⑤) or programme change (above).")

# ================================================================== ⑦ REPORTS
elif page == PAGES[6]:
    st.subheader("Step 7 · Reports")
    if not need_cycle():
        cy = cycles[-1]
        st.write("An Excel workpaper with live formulas, a Word memo for the Audit Committee, a self-contained HTML dashboard and a CSV. "
                 "All are created on this computer.")
        if st.button("Prepare reports", type="primary"):
            eff, _ = effective_register(cy)
            props = engine.propose_audit(cy.plan, eff, cy.cases, params)
            state = dict(reg_dec={k: (v["status"], v["note"]) for k, v in S.reg_dec.items()}, aud_props=props, aud_dec=dict(S.aud_dec),
                         changes=S.changes, approver=S.approver, file_log=S.file_log, history=S.history, reg_before=cy.register, reg_after=eff)
            with st.spinner("Building…"):
                S.reports = dict(xlsx=report.excel_bytes(cy, state), docx=report.docx_bytes(cy, state), html=report.html_bytes(cy, state),
                                 csv=report.csv_bytes(cy), log=engine.alert_log_text(cy), pocket=pwa.payload_js(pwa.build_payload(S.cycles)))
        if S.reports:
            r = S.reports
            c = st.columns(6)
            c[0].download_button("📊 Excel workpaper", r["xlsx"], f"RiskPulse_workpaper_cycle{cy.n}.xlsx", "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
            c[1].download_button("📝 Word memo", r["docx"], f"RiskPulse_memo_cycle{cy.n}.docx", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")
            c[2].download_button("🌐 HTML dashboard", r["html"], f"RiskPulse_dashboard_cycle{cy.n}.html", "text/html")
            c[3].download_button("📈 CSV for Bricks", r["csv"], f"RiskPulse_findings_cycle{cy.n}.csv", "text/csv")
            c[4].download_button("🔔 Alert log", r["log"], f"riskpulse_alerts_cycle{cy.n}.log", "text/plain")
            c[5].download_button("📱 Pocket app data", r["pocket"], "riskpulse_data.js", "text/javascript")
            st.caption("The HTML dashboard is one self-contained page. The pocket app data refreshes the installable offline web app: copy riskpulse_data.js into the pwa/data folder "
                       "(or run export_pwa_data.py). The CSV is ready for a dashboard in The Bricks.")
